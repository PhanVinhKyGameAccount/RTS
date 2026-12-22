"""Bounded patrol routes around an empire's buildings."""

import math
from dataclasses import dataclass

from api import Building, Cell, Entity, WorldMap
from data import TILE_SIZE


@dataclass(frozen=True)
class PatrolZone:
	center: tuple[float, float]
	radius: float
	building_cells: tuple[Cell, ...]
	waypoints: tuple[Cell, ...]
	blocked_cells: frozenset[Cell]


class PatrolManager:
	def __init__(self) -> None:
		self._cache: dict[
			str,
			tuple[
				tuple[int, tuple[tuple[Cell, str, int, int], ...]],
				tuple[PatrolZone, ...],
			],
		] = {}

	def zones_for(
		self,
		world: WorldMap,
		team_name: str,
		buildings: list[Building],
	) -> tuple[PatrolZone, ...]:
		team_buildings = tuple(
			sorted(
				(
					building
					for building in buildings
					if building.team_name == team_name
				),
				key=lambda building: building.cell,
			)
		)
		signature = tuple(
			(building.cell, building.kind, building.width, building.height)
			for building in team_buildings
		)
		cache_key = (world.render_revision, signature)
		cached = self._cache.get(team_name)
		if cached is not None and cached[0] == cache_key:
			return cached[1]

		centers = {
			building.cell: (
				building.cell[0] + building.width / 2,
				building.cell[1] + building.height / 2,
			)
			for building in team_buildings
		}
		unvisited = set(centers)
		clusters: list[list[Cell]] = []
		while unvisited:
			first = min(unvisited)
			unvisited.remove(first)
			cluster = [first]
			for cell in cluster:
				nearby = [
					other
					for other in unvisited
					if math.dist(centers[cell], centers[other]) <= 20
				]
				for other in sorted(nearby):
					unvisited.remove(other)
					cluster.append(other)
			clusters.append(sorted(cluster))

		map_height = len(world.rows)
		map_width = max(map(len, world.rows))
		zones: list[PatrolZone] = []
		for cluster in clusters:
			center = (
				sum(centers[cell][0] for cell in cluster) / len(cluster),
				sum(centers[cell][1] for cell in cluster) / len(cluster),
			)
			radius = max(
				10.0,
				max(math.dist(center, centers[cell]) for cell in cluster) + 10.0,
			)
			allowed = {
				(x, y)
				for y, row in enumerate(world.rows)
				for x in range(len(row))
				if math.isfinite(world.terrain_cost((x, y)))
				and math.dist((x + 0.5, y + 0.5), center) <= radius
			}
			waypoints = self._route_waypoints(center, radius, allowed)
			if not waypoints:
				continue
			blocked = frozenset(
				(x, y)
				for y in range(map_height)
				for x in range(map_width)
				if (x, y) not in allowed
			)
			zones.append(
				PatrolZone(
					center,
					radius,
					tuple(cluster),
					waypoints,
					blocked,
				)
			)

		result = tuple(zones)
		self._cache[team_name] = (cache_key, result)
		return result

	@staticmethod
	def _route_waypoints(
		center: tuple[float, float],
		radius: float,
		allowed: set[Cell],
	) -> tuple[Cell, ...]:
		if not allowed:
			return ()
		candidates = sorted(allowed)
		waypoints: list[Cell] = []
		route_radius = radius * 0.65
		for step in range(8):
			angle = step * math.tau / 8
			target = (
				center[0] + math.cos(angle) * route_radius,
				center[1] + math.sin(angle) * route_radius,
			)
			nearest = min(
				candidates,
				key=lambda cell: (
					(cell[0] + 0.5 - target[0]) ** 2
					+ (cell[1] + 0.5 - target[1]) ** 2
				),
			)
			if nearest not in waypoints:
				waypoints.append(nearest)
		return tuple(waypoints)

	def assign_zone(
		self,
		unit: Entity,
		zones: tuple[PatrolZone, ...],
	) -> bool:
		if not zones:
			unit.patrol_enabled = False
			unit.patrol_zone_index = None
			return False
		position = (unit.position.x / TILE_SIZE, unit.position.y / TILE_SIZE)
		unit.patrol_zone_index = min(
			range(len(zones)),
			key=lambda index: math.dist(position, zones[index].center),
		)
		unit.patrol_waypoint_index = 0
		unit.patrol_repath_timer = 0.0
		return True

	def update_unit(
		self,
		unit: Entity,
		world: WorldMap,
		entities: list[Entity],
		zones: tuple[PatrolZone, ...],
		dt: float = 0.0,
	) -> None:
		if (
			not unit.patrol_enabled
			or unit.attack_target is not None
			or unit.attack_building is not None
		):
			return
		unit.patrol_repath_timer = max(0.0, unit.patrol_repath_timer - dt)
		if unit.patrol_repath_timer > 0:
			return
		if not zones:
			unit.patrol_enabled = False
			unit.patrol_zone_index = None
			return
		if unit.patrol_zone_index is None or unit.patrol_zone_index >= len(zones):
			if not self.assign_zone(unit, zones):
				return
		zone_index = unit.patrol_zone_index
		if zone_index is None:
			return
		zone = zones[zone_index]
		if unit.path and unit.goal in zone.waypoints:
			return
		if unit.path:
			return
		if not zone.waypoints:
			return
		index = unit.patrol_waypoint_index % len(zone.waypoints)
		goal = zone.waypoints[index]
		unit.patrol_waypoint_index = (index + 1) % len(zone.waypoints)
		if not world.request_move(
			unit,
			goal,
			entities,
			additional_blocked=zone.blocked_cells,
		):
			unit.patrol_repath_timer = 0.5
