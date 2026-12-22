"""Game-specific managers composed around the reusable runtime core."""

from collections.abc import Callable

import pygame

from api import Building, Entity, WorldMap
from draw import GameUI
from engine import EngineConfig, EngineCore, FixedStepClock


class UnitManager:
	def __init__(self, entities: list[Entity], max_units: int) -> None:
		self.entities = entities
		self.max_units = max_units

	def create(
		self,
		role: str,
		team_name: str,
		color: tuple[int, int, int],
		speed: float,
	) -> Entity:
		return Entity(
			speed=speed,
			color=color,
			team_name=team_name,
			sprite_key=role,
			role=role,
		)

	def can_add(self) -> bool:
		return len(self.entities) < self.max_units

	def add(self, entity: Entity) -> bool:
		if not self.can_add():
			return False
		self.entities.append(entity)
		return True

	def by_team(self, team_name: str) -> list[Entity]:
		return [entity for entity in self.entities if entity.team_name == team_name]

	def remove_dead(self) -> set[Entity]:
		dead = {entity for entity in self.entities if entity.hp <= 0}
		if dead:
			self.entities[:] = [entity for entity in self.entities if entity not in dead]
		return dead


class BuildingManager:
	def __init__(self, world: WorldMap, entities: list[Entity]) -> None:
		self.world = world
		self.entities = entities

	def place(
		self,
		cell: tuple[int, int],
		kind: str,
		team_name: str,
		completed: bool = True,
	) -> Building | None:
		if not self.world.place_building(
			cell, kind, self.entities, team_name, completed
		):
			return None
		return self.world.buildings[cell]

	def remove(self, cell: tuple[int, int]) -> Building | None:
		building = self.world.building_at(cell)
		if building is None or not self.world.remove_building(cell):
			return None
		return building

	def by_team(self, team_name: str) -> list[Building]:
		return [
			building
			for building in self.world.buildings.values()
			if building.team_name == team_name
		]


class FunctionManager:
	def __init__(self) -> None:
		self._handlers: dict[str, Callable[[], None]] = {}

	def register(self, action: str, handler: Callable[[], None]) -> None:
		if action in self._handlers:
			raise ValueError(f"Action already registered: {action}")
		self._handlers[action] = handler

	def execute(self, action: str) -> None:
		handler = self._handlers.get(action)
		if handler is None:
			raise KeyError(f"Unknown game action: {action}")
		handler()


class GameEngine:
	def __init__(
		self,
		world: WorldMap,
		entities: list[Entity],
		title_font: pygame.font.Font,
		label_font: pygame.font.Font,
		simulation_hz: int = 30,
		max_units: int = 100,
	) -> None:
		self.core = EngineCore(
			EngineConfig(simulation_hz=simulation_hz, max_entities=max_units)
		)
		self.units = UnitManager(entities, max_units)
		self.buildings = BuildingManager(world, entities)
		self.functions = FunctionManager()
		self.ui = GameUI(title_font, label_font)

	@property
	def clock(self) -> FixedStepClock:
		return self.core.clock

	def update(self, dt: float, game_update: Callable[[float], None]) -> None:
		game_update(dt)
		self.core.systems.update(dt)
