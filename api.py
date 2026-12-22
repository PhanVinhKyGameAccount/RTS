"""World grid, pathfinding, entity locomotion, and camera behavior."""

from __future__ import annotations

import heapq
import math
import random
from time import perf_counter
from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import count

from economy import (
	ITEM_DEFINITIONS,
	Inventory,
	ProductionQueue,
	ResourceLedger,
	Storage,
)

try:
	import pygame
except ImportError as exc:
	raise SystemExit("Cần cài pygame trước: python -m pip install pygame") from exc

from data import (
	BUILDING_COSTS,
	BUILDING_TYPES,
	TERRAIN_COST,
	TILE_SIZE,
	generate_noise_map,
	generate_props,
	load_map_rows,
)

Cell = tuple[int, int]
_MAP_REVISIONS = count()


@dataclass
class TrainingOrder:
	role: str
	duration_seconds: float
	remaining_seconds: float
	retry_seconds: float = 0.0

	@property
	def progress(self) -> float:
		return 1.0 - self.remaining_seconds / self.duration_seconds


@dataclass
class WorkerOrder:
	kind: str
	target: Cell


@dataclass
class Building:
	kind: str
	name: str
	cell: Cell
	color: tuple[int, int, int]
	width: int
	height: int
	team_name: str = "Team 1"
	progress: float = 1.0
	hp: float = 500.0
	max_hp: float = 500.0
	training_queue: list[TrainingOrder] = field(default_factory=list)
	attack_alert_remaining: float = 0.0
	last_attacked_by: str | None = None
	required_materials: dict[str, int] = field(default_factory=dict)
	delivered_materials: dict[str, int] = field(default_factory=dict)
	reserved_materials: dict[str, int] = field(default_factory=dict)
	storage: Storage | None = None
	production_queue: ProductionQueue = field(default_factory=ProductionQueue)

	@property
	def complete(self) -> bool:
		return self.progress >= 1.0 and all(
			self.delivered_materials.get(item, 0) >= amount
			for item, amount in self.required_materials.items()
		)

	def materials_ready(self) -> bool:
		return all(
			self.delivered_materials.get(item, 0) >= amount
			for item, amount in self.required_materials.items()
		)

	def deliver_reserved_materials(self) -> None:
		for item, amount in self.reserved_materials.items():
			if amount:
				self.delivered_materials[item] = (
					self.delivered_materials.get(item, 0) + amount
				)
		self.reserved_materials.clear()

	def take_damage(self, amount: float, attacker_team: str | None = None) -> None:
		if amount < 0:
			raise ValueError("Damage cannot be negative.")
		self.hp = max(0.0, self.hp - amount)
		if amount > 0 and attacker_team is not None:
			self.attack_alert_remaining = 8.0
			self.last_attacked_by = attacker_team


@dataclass
class Empire:
	team_name: str
	color: tuple[int, int, int]
	is_player: bool
	base_cell: Cell
	resources: dict[str, int]
	storage: Storage = field(default_factory=lambda: Storage(capacity=5000))

	def __post_init__(self) -> None:
		self.resources = ResourceLedger(self.resources)
		for item, amount in self.resources.items():
			if item in self.storage.accepted_items and amount > 0:
				accepted = self.storage.add(item, amount)
				if accepted != amount:
					raise ValueError("Initial empire resources exceed storage capacity.")

	def can_afford(self, cost: dict[str, int]) -> bool:
		for item, amount in cost.items():
			if item not in ITEM_DEFINITIONS:
				raise ValueError(f"Unknown resource: {item}")
			if isinstance(amount, bool) or not isinstance(amount, int) or amount < 0:
				raise ValueError("Resource costs must be non-negative integers.")
		return all(self.resources.get(resource, 0) >= amount for resource, amount in cost.items())

	def spend(self, cost: dict[str, int]) -> bool:
		if not self.can_afford(cost):
			return False
		for resource, amount in cost.items():
			self.resources.adjust(resource, -amount)
			self.storage.remove(resource, amount)
		return True

	def deposit_inventory(self, inventory: Inventory, item: str, amount: int) -> int:
		accepted = inventory.transfer_to(self.storage, item, amount)
		self.resources[item] = self.resources.get(item, 0) + accepted
		return accepted


@dataclass
class ResourceNode:
	kind: str
	size: str
	hp: float
	max_hp: float


class Entity:
	"""Movable world entity with smooth movement between grid waypoints."""

	def __init__(
		self,
		position: tuple[float, float] = (218, 218),
		size: tuple[int, int] = (36, 36),
		speed: float = 240.0,
		color: tuple[int, int, int] = (40, 220, 100),
		team_name: str = "Team 1",
		sprite_key: str = "villager",
		role: str | None = None,
	) -> None:
		if speed <= 0:
			raise ValueError("Entity speed must be positive.")
		self.position = pygame.Vector2(position)
		self.size = size
		self.speed = speed
		self.color = color
		self.team_name = team_name
		self.sprite_key = sprite_key
		self.role = role or sprite_key
		self.max_hp = {"villager": 65.0, "soldier": 125.0, "archer": 80.0}.get(
			self.role, 100.0
		)
		self.hp = self.max_hp
		self.attack_damage = {"villager": 4.0, "soldier": 20.0, "archer": 13.0}.get(
			self.role, 0.0
		)
		self.attack_range = {"villager": 36.0, "soldier": 58.0, "archer": 220.0}.get(
			self.role, 0.0
		)
		self.attack_interval = {"villager": 1.0, "soldier": 0.8, "archer": 1.1}.get(
			self.role, 1.0
		)
		self.accuracy = {"archer": 0.82}.get(self.role, 1.0)
		self.attack_cooldown = 0.0
		self.attack_animation_remaining = 0.0
		self.attack_animation_duration = 0.28
		self.facing = pygame.Vector2(1, 0)
		self.work_cooldown = 0.0
		self.regeneration_delay_remaining = 0.0
		self.task_kind: str | None = None
		self.task_target: Cell | None = None
		self.task_queue: list[WorkerOrder] = []
		self.worker_job: str | None = None
		self.auto_task = True
		self.task_repath_timer = 0.0
		self.enforce_empire_range = True
		self.inventory = Inventory()
		self.job_failure_reason: str | None = None
		self.task_failure_attempts = 0
		self.failed_jobs: dict[tuple[str, Cell], float] = {}
		self.attack_target: Entity | None = None
		self.attack_order_manual = False
		self.attack_building: Building | None = None
		self.combat_repath_timer = 0.0
		self.ai_timer = 0.0
		self.squad_id: int | None = None
		self.patrol_enabled = False
		self.patrol_zone_index: int | None = None
		self.patrol_waypoint_index = 0
		self.patrol_repath_timer = 0.0
		self.path: list[Cell] = []
		self.goal: Cell | None = None
		self.goal_position: pygame.Vector2 | None = None
		self.movement_group: set[Entity] | None = None
		self.blocked_time = 0.0
		self.moving = False
		self.selected = True

	def take_damage(self, amount: float) -> None:
		if amount < 0:
			raise ValueError("Damage cannot be negative.")
		if amount == 0:
			return
		self.hp = max(0.0, self.hp - amount)
		self.regeneration_delay_remaining = 4.0

	@property
	def rect(self) -> pygame.Rect:
		return pygame.Rect(
			round(self.position.x - self.size[0] / 2),
			round(self.position.y - self.size[1] / 2),
			self.size[0],
			self.size[1],
		)


@dataclass
class Projectile:
	start: pygame.Vector2
	end: pygame.Vector2
	target: Entity | Building
	damage: float
	hits: bool
	duration_seconds: float
	arc_height: float
	team_name: str = "Team 1"
	elapsed_seconds: float = 0.0

	@property
	def progress(self) -> float:
		return min(1.0, self.elapsed_seconds / self.duration_seconds)

	def position_at(self, progress: float | None = None) -> pygame.Vector2:
		t = self.progress if progress is None else min(1.0, max(0.0, progress))
		position = self.start.lerp(self.end, t)
		position.y -= 4 * self.arc_height * t * (1 - t)
		return position


class WorldMap:
	"""Tile grid with weighted A*, movement validation, and pixel camera."""

	villager_max_range_tiles = 16
	empire_range_tiles = 16

	def __init__(
		self,
		rows: list[str] | None = None,
		seed: int = 42,
		tree_density: float = 0.055,
		rock_density: float = 0.018,
		river_width: float = 1.5,
		lake_count: int = 4,
	) -> None:
		self.rows = rows if rows is not None else load_map_rows()
		if not self.rows or not max(map(len, self.rows)):
			raise ValueError("Map phải có ít nhất một ô.")
		self.seed = seed
		self.render_revision = next(_MAP_REVISIONS)
		self.tree_density = tree_density
		self.rock_density = rock_density
		self.river_width = river_width
		self.lake_count = lake_count
		self.props = (
			generate_props(self.rows, seed, tree_density, rock_density)
			if rows is None
			else {}
		)
		self.resources: dict[Cell, ResourceNode] = {}
		self._initialize_resources(seed)
		self.empires: dict[str, Empire] = {}
		self.camera_x = 0
		self.camera_y = 0
		self.camera_manual = False
		self.selected = (0, 0)
		self.buildings: dict[Cell, Building] = {}
		self.building_cells: dict[Cell, Building] = {}
		self.world_items: dict[Cell, dict[str, int]] = {}
		self.max_path_requests_per_tick = 128
		self.path_requests_this_tick = 0
		self.dropped_path_requests = 0
		self.path_search_count = 0
		self.path_search_expansions = 0
		self.path_search_seconds = 0.0

	def _initialize_resources(self, seed: int) -> None:
		rng = random.Random(seed ^ 0x7AEE)
		self.resources.clear()
		for cell, kind in self.props.items():
			if kind == "tree":
				roll = rng.random()
				if roll < 0.55:
					size, hp = "small", 35.0
				elif roll < 0.9:
					size, hp = "large", 80.0
				else:
					size, hp = "ancient", 140.0
			else:
				size, hp = "rock", 90.0
			self.resources[cell] = ResourceNode(kind, size, hp, hp)

	def remove_prop(self, cell: Cell) -> ResourceNode | None:
		self.props.pop(cell, None)
		return self.resources.pop(cell, None)

	def cell_at(self, position: tuple[float, float] | pygame.Vector2) -> Cell:
		return (
			math.floor(position[0] / TILE_SIZE),
			math.floor(position[1] / TILE_SIZE),
		)

	def cell_from_screen(self, position: tuple[int, int]) -> Cell:
		return self.cell_at((position[0] + self.camera_x, position[1] + self.camera_y))

	def terrain_cost(self, cell: Cell) -> float:
		x, y = cell
		if y < 0 or y >= len(self.rows) or x < 0 or x >= len(self.rows[y]):
			return math.inf
		if cell in self.building_cells or cell in self.props:
			return math.inf
		tile = self.rows[y][x]
		return TERRAIN_COST.get(tile, 1.25)

	def regenerate(
		self,
		seed: int,
		tree_density: float,
		rock_density: float,
		river_width: float,
		lake_count: int,
	) -> None:
		width = max(map(len, self.rows))
		height = len(self.rows)
		rows = generate_noise_map(
			width, height, seed, river_width=river_width, lake_count=lake_count
		)
		props = generate_props(rows, seed, tree_density, rock_density)
		self.rows = rows
		self.render_revision = next(_MAP_REVISIONS)
		self.props = props
		self._initialize_resources(seed)
		self.empires.clear()
		self.seed = seed
		self.tree_density = tree_density
		self.rock_density = rock_density
		self.river_width = river_width
		self.lake_count = lake_count
		self.buildings.clear()
		self.building_cells.clear()
		self.world_items.clear()
		self.camera_x = 0
		self.camera_y = 0
		self.camera_manual = False
		self.selected = (0, 0)

	def nearest_walkable(self, origin: Cell) -> Cell:
		cells = [
			(x, y)
			for y, row in enumerate(self.rows)
			for x in range(len(row))
			if math.isfinite(self.terrain_cost((x, y)))
		]
		if not cells:
			raise ValueError("Map không có ô đi được.")
		return min(
			cells,
			key=lambda cell: abs(cell[0] - origin[0]) + abs(cell[1] - origin[1]),
		)

	def place_building(
		self,
		cell: Cell,
		kind: str,
		entities: list[Entity],
		team_name: str = "Team 1",
		completed: bool = True,
	) -> bool:
		spec = BUILDING_TYPES.get(kind)
		if spec is None:
			raise ValueError(f"Unknown building type: {kind}")
		name, color, (width, height) = spec
		if width < 1 or height < 1:
			raise ValueError(f"Building size must be positive: {kind}")
		if self.building_placement_error(cell, kind, entities) is not None:
			return False
		occupied_cells = {
			(cell[0] + dx, cell[1] + dy)
			for dy in range(height)
			for dx in range(width)
		}
		max_hp = 1500.0 if kind == "town_center" else 500.0
		progress = 1.0 if completed else 0.0
		required_materials = dict(BUILDING_COSTS[kind])
		building = Building(
			kind,
			name,
			cell,
			color,
			width,
			height,
			team_name,
			progress,
			max_hp if completed else 1.0,
			max_hp,
			required_materials=required_materials,
			delivered_materials=(
				required_materials.copy() if completed else {}
			),
			storage=(
				Storage(capacity=1000)
				if kind == "town_center"
				else Storage(capacity=250)
				if kind == "house"
				else None
			),
		)
		self.buildings[cell] = building
		for occupied in occupied_cells:
			self.building_cells[occupied] = building
		return True

	def building_placement_error(
		self,
		cell: Cell,
		kind: str,
		entities: list[Entity],
	) -> str | None:
		spec = BUILDING_TYPES.get(kind)
		if spec is None:
			raise ValueError(f"Unknown building type: {kind}")
		_, _, (width, height) = spec
		if width < 1 or height < 1:
			raise ValueError(f"Building size must be positive: {kind}")
		for y in range(cell[1], cell[1] + height):
			for x in range(cell[0], cell[0] + width):
				occupied = (x, y)
				if not math.isfinite(self.terrain_cost(occupied)):
					return "blocked"
				if self.rows[y][x] == "3":
					return "water"
		occupied_cells = {
			(cell[0] + dx, cell[1] + dy)
			for dy in range(height)
			for dx in range(width)
		}
		if any(self.cell_at(entity.position) in occupied_cells for entity in entities):
			return "occupied_by_unit"
		return None

	def building_at(self, cell: Cell) -> Building | None:
		return self.building_cells.get(cell)

	def remove_building(self, cell: Cell) -> bool:
		building = self.building_at(cell)
		if building is None:
			return False
		self.buildings.pop(building.cell, None)
		for y in range(building.height):
			for x in range(building.width):
				self.building_cells.pop((building.cell[0] + x, building.cell[1] + y), None)
		return True

	def drop_item(self, cell: Cell, item: str, amount: int) -> None:
		if item not in ITEM_DEFINITIONS:
			raise ValueError(f"Unknown item: {item}")
		if isinstance(amount, bool) or not isinstance(amount, int) or amount < 0:
			raise ValueError("Dropped item amount must be a non-negative integer.")
		if amount:
			dropped = self.world_items.setdefault(cell, {})
			dropped[item] = dropped.get(item, 0) + amount

	def position_in_cell(
		self,
		entity: Entity,
		cell: Cell,
		position: tuple[float, float] | pygame.Vector2 | None = None,
	) -> pygame.Vector2:
		center = pygame.Vector2((cell[0] + 0.5) * TILE_SIZE, (cell[1] + 0.5) * TILE_SIZE)
		point = center if position is None else pygame.Vector2(position)
		if self.cell_at(point) != cell:
			point = center
		min_x = cell[0] * TILE_SIZE + entity.size[0] / 2
		max_x = (cell[0] + 1) * TILE_SIZE - entity.size[0] / 2
		min_y = cell[1] * TILE_SIZE + entity.size[1] / 2
		max_y = (cell[1] + 1) * TILE_SIZE - entity.size[1] / 2
		if min_x > max_x or min_y > max_y:
			raise ValueError("Entity must fit inside one map tile.")
		return pygame.Vector2(
			min(max(point.x, min_x), max_x),
			min(max(point.y, min_y), max_y),
		)

	def terrain_occupiable(self, entity: Entity, position: pygame.Vector2) -> bool:
		left = position.x - entity.size[0] / 2
		right = position.x + entity.size[0] / 2
		top = position.y - entity.size[1] / 2
		bottom = position.y + entity.size[1] / 2
		map_width = max(map(len, self.rows)) * TILE_SIZE
		map_height = len(self.rows) * TILE_SIZE
		if left < 0 or top < 0 or right > map_width or bottom > map_height:
			return False
		min_cell_x = math.floor(left / TILE_SIZE)
		max_cell_x = math.floor((right - 1e-6) / TILE_SIZE)
		min_cell_y = math.floor(top / TILE_SIZE)
		max_cell_y = math.floor((bottom - 1e-6) / TILE_SIZE)
		return all(
			math.isfinite(self.terrain_cost((x, y)))
			for y in range(min_cell_y, max_cell_y + 1)
			for x in range(min_cell_x, max_cell_x + 1)
		)

	def is_within_empire_range(
		self,
		team_name: str,
		position: tuple[float, float] | pygame.Vector2,
	) -> bool:
		empire = self.empires.get(team_name)
		if empire is None:
			return True
		point = pygame.Vector2(position)
		max_distance_squared = (self.empire_range_tiles * TILE_SIZE) ** 2
		centers = [
			pygame.Vector2(
				(empire.base_cell[0] + 0.5) * TILE_SIZE,
				(empire.base_cell[1] + 0.5) * TILE_SIZE,
			)
		]
		centers.extend(
			pygame.Vector2(
				(building.cell[0] + building.width / 2) * TILE_SIZE,
				(building.cell[1] + building.height / 2) * TILE_SIZE,
			)
			for building in self.buildings.values()
			if building.team_name == team_name and building.complete
		)
		return any(point.distance_squared_to(center) <= max_distance_squared for center in centers)

	def is_cell_within_empire_range(self, team_name: str, cell: Cell) -> bool:
		return self.is_within_empire_range(
			team_name,
			((cell[0] + 0.5) * TILE_SIZE, (cell[1] + 0.5) * TILE_SIZE),
		)

	def is_building_within_empire_range(
		self,
		team_name: str,
		cell: Cell,
		kind: str,
	) -> bool:
		spec = BUILDING_TYPES.get(kind)
		if spec is None:
			raise ValueError(f"Unknown building type: {kind}")
		width, height = spec[2]
		return all(
			self.is_cell_within_empire_range(team_name, (cell[0] + dx, cell[1] + dy))
			for dy in range(height)
			for dx in range(width)
		)

	def find_path(
		self,
		start: Cell,
		goal: Cell,
		blocked: set[Cell] | None = None,
		allowed_cell: Callable[[Cell], bool] | None = None,
	) -> list[Cell] | None:
		started_at = perf_counter()
		self.path_search_count += 1
		expansions = 0
		if (
			not math.isfinite(self.terrain_cost(goal))
			or (blocked and goal in blocked)
			or (allowed_cell is not None and not allowed_cell(goal))
		):
			self.path_search_seconds += perf_counter() - started_at
			return None
		blocked_cells = blocked or set()
		open_set: list[tuple[float, float, Cell]] = []
		heapq.heappush(open_set, (0.0, 0.0, start))
		came_from: dict[Cell, Cell] = {}
		cost_so_far = {start: 0.0}

		while open_set:
			_, current_cost, current = heapq.heappop(open_set)
			expansions += 1
			if current == goal:
				path: list[Cell] = []
				while current != start:
					path.append(current)
					current = came_from[current]
				path.reverse()
				self.path_search_expansions += expansions
				self.path_search_seconds += perf_counter() - started_at
				return path
			if current_cost > cost_so_far[current]:
				continue

			x, y = current
			for dx, dy in (
				(1, 0), (-1, 0), (0, 1), (0, -1),
				(1, 1), (1, -1), (-1, 1), (-1, -1),
			):
				neighbor = (x + dx, y + dy)
				if neighbor in blocked_cells or (
					allowed_cell is not None and not allowed_cell(neighbor)
				):
					continue
				move_cost = self.terrain_cost(neighbor)
				if not math.isfinite(move_cost):
					continue
				diagonal = dx != 0 and dy != 0
				if diagonal and (
					not math.isfinite(self.terrain_cost((x + dx, y)))
					or not math.isfinite(self.terrain_cost((x, y + dy)))
					or (x + dx, y) in blocked_cells
					or (x, y + dy) in blocked_cells
					or (
						allowed_cell is not None
						and (
							not allowed_cell((x + dx, y))
							or not allowed_cell((x, y + dy))
						)
					)
				):
					continue
				new_cost = cost_so_far[current] + move_cost * (math.sqrt(2) if diagonal else 1)
				if new_cost >= cost_so_far.get(neighbor, math.inf):
					continue
				cost_so_far[neighbor] = new_cost
				came_from[neighbor] = current
				dx_to_goal = abs(goal[0] - neighbor[0])
				dy_to_goal = abs(goal[1] - neighbor[1])
				heuristic = (
					max(dx_to_goal, dy_to_goal)
					+ (math.sqrt(2) - 1) * min(dx_to_goal, dy_to_goal)
				)
				heapq.heappush(open_set, (new_cost + heuristic, new_cost, neighbor))
		self.path_search_expansions += expansions
		self.path_search_seconds += perf_counter() - started_at
		return None

	def reset_path_request_budget(self) -> None:
		self.path_requests_this_tick = 0

	def request_move(
		self,
		entity: Entity,
		goal: Cell,
		entities: list[Entity],
		target_position: tuple[float, float] | pygame.Vector2 | None = None,
		moving_entities: set[Entity] | None = None,
		additional_blocked: set[Cell] | frozenset[Cell] | None = None,
		enforce_empire_range: bool = True,
	) -> bool:
		moving_entities = moving_entities or set()
		entity.movement_group = moving_entities or None
		entity.enforce_empire_range = enforce_empire_range
		if self.path_requests_this_tick >= self.max_path_requests_per_tick:
			self.dropped_path_requests += 1
			self._clear_entity_path(entity)
			return False
		self.path_requests_this_tick += 1
		if not math.isfinite(self.terrain_cost(goal)):
			self._clear_entity_path(entity)
			return False
		blocked = {
			self.cell_at(other.position)
			for other in entities
			if other is not entity and other not in moving_entities
		}
		destination = self.position_in_cell(entity, goal, target_position)
		if not self.terrain_occupiable(entity, destination):
			self._clear_entity_path(entity)
			return False
		if enforce_empire_range and entity.role == "villager" and not self.is_within_empire_range(
			entity.team_name, destination
		):
			self._clear_entity_path(entity)
			return False
		if goal in blocked:
			blocking_entities = [
				other
				for other in entities
				if other is not entity
				and other not in moving_entities
				and self.cell_at(other.position) == goal
			]
			if any(
				destination.x - entity.size[0] / 2 < other.rect.right
				and destination.x + entity.size[0] / 2 > other.rect.left
				and destination.y - entity.size[1] / 2 < other.rect.bottom
				and destination.y + entity.size[1] / 2 > other.rect.top
				for other in blocking_entities
			):
				self._clear_entity_path(entity)
				return False
			blocked.discard(goal)
		if additional_blocked is not None:
			if goal in additional_blocked:
				self._clear_entity_path(entity)
				return False
			blocked.update(additional_blocked)
		allowed_cell = None
		if enforce_empire_range and entity.role == "villager":
			allowed_cell = lambda cell: self.is_cell_within_empire_range(
				entity.team_name, cell
			)
		path = self.find_path(
			self.cell_at(entity.position), goal, blocked, allowed_cell
		)
		if path is None:
			self._clear_entity_path(entity)
			return False
		if not path and (destination - entity.position).length() > 2:
			path = [goal]
		entity.path = path
		entity.goal = goal if path else None
		entity.goal_position = destination if path else None
		entity.blocked_time = 0.0
		entity.moving = False
		return True

	@staticmethod
	def _clear_entity_path(entity: Entity) -> None:
		entity.path.clear()
		entity.goal = None
		entity.goal_position = None
		entity.blocked_time = 0.0
		entity.moving = False
		entity.movement_group = None

	def _repath_around_blockers(self, entity: Entity, entities: list[Entity]) -> bool:
		if entity.goal is None:
			self._clear_entity_path(entity)
			return False

		path = entity.path.copy()
		goal = entity.goal
		goal_position = (
			entity.goal_position.copy()
			if entity.goal_position is not None
			else None
		)
		movement_group = entity.movement_group
		if self.request_move(
			entity,
			goal,
			entities,
			goal_position,
			movement_group,
			enforce_empire_range=entity.enforce_empire_range,
		):
			return True

		entity.path = path
		entity.goal = goal
		entity.goal_position = goal_position
		entity.movement_group = movement_group
		entity.blocked_time = 0.0
		entity.moving = False
		return False

	def teleport(
		self,
		entity: Entity,
		goal: Cell,
		entities: list[Entity],
		target_position: tuple[float, float] | pygame.Vector2 | None = None,
	) -> bool:
		target = self.position_in_cell(entity, goal, target_position)
		if not self.can_occupy(entity, target, entities):
			return False
		entity.position = target
		entity.path.clear()
		entity.goal = None
		entity.goal_position = None
		entity.blocked_time = 0.0
		entity.moving = False
		entity.movement_group = None
		return True

	def can_occupy(
		self,
		entity: Entity,
		position: pygame.Vector2,
		others: list[Entity],
		allow_moving_overlap: bool = False,
	) -> bool:
		if not self.terrain_occupiable(entity, position):
			return False
		left = position.x - entity.size[0] / 2
		right = position.x + entity.size[0] / 2
		top = position.y - entity.size[1] / 2
		bottom = position.y + entity.size[1] / 2
		for other in others:
			if other is entity:
				continue
			if (
				allow_moving_overlap
				and entity.movement_group is not None
				and other.movement_group is entity.movement_group
			):
				continue
			rect = other.rect
			if left < rect.right and right > rect.left and top < rect.bottom and bottom > rect.top:
				return False
		return True

	def update_entities(self, entities: list[Entity], dt: float) -> None:
		for entity in entities:
			self._update_entity(entity, dt, entities)

	def _update_entity(self, entity: Entity, dt: float, entities: list[Entity]) -> None:
		entity.moving = False
		if not entity.path:
			if entity.goal is not None or entity.goal_position is not None:
				self._clear_entity_path(entity)
			return
		remaining = dt
		while entity.path and remaining > 0:
			cell = entity.path[0]
			if entity.goal is not None and entity.goal_position is not None:
				goal_center = pygame.Vector2(
					(entity.goal[0] + 0.5) * TILE_SIZE,
					(entity.goal[1] + 0.5) * TILE_SIZE,
				)
				offset = entity.goal_position - goal_center
			else:
				offset = pygame.Vector2()
			target = pygame.Vector2(
				(cell[0] + 0.5) * TILE_SIZE + offset.x,
				(cell[1] + 0.5) * TILE_SIZE + offset.y,
			)
			delta = target - entity.position
			distance = delta.length()
			if distance <= 2:
				entity.position = target
				entity.path.pop(0)
				if not entity.path:
					entity.goal = None
					entity.goal_position = None
					entity.movement_group = None
					entity.blocked_time = 0.0
				continue

			cost = self.terrain_cost(cell)
			if not math.isfinite(cost):
				if entity.goal is not None:
					if not self._repath_around_blockers(entity, entities):
						self._clear_entity_path(entity)
				else:
					self._clear_entity_path(entity)
				break
			max_step = min(distance, entity.speed * remaining / cost, 5.0)
			forward = delta / distance
			direction = forward
			separation = pygame.Vector2()
			for other in entities:
				if (
					other is entity
					or (
						entity.movement_group is not None
						and other.movement_group is entity.movement_group
					)
				):
					continue
				offset = entity.position - other.position
				nearby = offset.length()
				if 0 < nearby < TILE_SIZE:
					separation += offset.normalize() * ((TILE_SIZE - nearby) / TILE_SIZE)
			if separation.length_squared() > 0:
				combined_direction = forward + separation * 0.8
				if combined_direction.length_squared() == 0:
					direction = forward
				else:
					direction = combined_direction.normalize()
					if direction.dot(forward) < 0.2:
						direction = forward

			if direction.length_squared() > 0:
				entity.facing = direction.normalize()
			candidate = entity.position + direction * max_step
			if (candidate - entity.position).dot(forward) < 0.5:
				candidate = entity.position + forward * max_step
			if not self.can_occupy(entity, candidate, entities, allow_moving_overlap=True):
				candidate = entity.position + forward * max_step
				if not self.can_occupy(entity, candidate, entities, allow_moving_overlap=True):
					entity.blocked_time += remaining
					if entity.goal is not None and entity.blocked_time >= 0.35:
						self._repath_around_blockers(entity, entities)
					elif entity.goal is None:
						self._clear_entity_path(entity)
					break

			if candidate.distance_squared_to(entity.position) <= 0.01:
				entity.blocked_time += remaining
				if entity.goal is not None and entity.blocked_time >= 0.35:
					self._repath_around_blockers(entity, entities)
				elif entity.goal is None:
					self._clear_entity_path(entity)
				break
			entity.position = candidate
			entity.moving = True
			remaining -= max_step * cost / entity.speed
			entity.blocked_time = 0.0

	def update_camera(self, followed: Entity, viewport: tuple[int, int]) -> None:
		viewport_width, viewport_height = viewport
		map_width = max(map(len, self.rows)) * TILE_SIZE
		map_height = len(self.rows) * TILE_SIZE
		max_x = max(0, map_width - viewport_width)
		max_y = max(0, map_height - viewport_height)
		rect = followed.rect
		margin_x = min(150, viewport_width // 3)
		margin_y = min(120, viewport_height // 3)

		screen_right = rect.right - self.camera_x
		screen_left = rect.left - self.camera_x
		if screen_right > viewport_width - margin_x and self.camera_x < max_x:
			self.camera_x = min(max_x, self.camera_x + screen_right - (viewport_width - margin_x))
		elif screen_left < margin_x and self.camera_x > 0:
			self.camera_x = max(0, self.camera_x - (margin_x - screen_left))

		screen_bottom = rect.bottom - self.camera_y
		screen_top = rect.top - self.camera_y
		if screen_bottom > viewport_height - margin_y and self.camera_y < max_y:
			self.camera_y = min(max_y, self.camera_y + screen_bottom - (viewport_height - margin_y))
		elif screen_top < margin_y and self.camera_y > 0:
			self.camera_y = max(0, self.camera_y - (margin_y - screen_top))

	def scroll_camera(
		self,
		delta: tuple[float, float],
		viewport: tuple[int, int],
	) -> bool:
		map_width = max(map(len, self.rows)) * TILE_SIZE
		map_height = len(self.rows) * TILE_SIZE
		max_x = max(0, map_width - viewport[0])
		max_y = max(0, map_height - viewport[1])
		old_position = (self.camera_x, self.camera_y)
		self.camera_x = min(max_x, max(0, self.camera_x + delta[0]))
		self.camera_y = min(max_y, max(0, self.camera_y + delta[1]))
		moved = old_position != (self.camera_x, self.camera_y)
		if moved:
			self.camera_manual = True
		return moved

	def pan_camera_to_fraction(
		self,
		fraction: tuple[float, float],
		viewport: tuple[int, int],
	) -> None:
		map_width = max(map(len, self.rows)) * TILE_SIZE
		map_height = len(self.rows) * TILE_SIZE
		max_x = max(0, map_width - viewport[0])
		max_y = max(0, map_height - viewport[1])
		self.camera_x = min(max_x, max(0, fraction[0] * map_width - viewport[0] / 2))
		self.camera_y = min(max_y, max(0, fraction[1] * map_height - viewport[1] / 2))
		self.camera_manual = True