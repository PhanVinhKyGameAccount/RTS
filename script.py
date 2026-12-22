"""Game loop and input handling."""

import math
import random

import pygame

from ai import OpponentAI
from economy import BUILDING_RECIPES, ITEM_DEFINITIONS, RECIPES
from api import (
	Building,
	Empire,
	Entity,
	Projectile,
	TrainingOrder,
	WorkerOrder,
	WorldMap,
)
from data import (
	BUILDING_COSTS,
	BUILDING_TYPES,
	FORMATION_TYPES,
	ROLE_LABELS,
	TILE_SIZE,
	UNIT_COSTS,
	UNIT_TRAINING_SECONDS,
	load_settings,
)
from jobs import JobSystem, WorkJob
from draw import (
	controls_panel_rect,
	draw_buildings,
	draw_button,
	draw_cell_inspector,
	draw_controls_panel,
	draw_debug_panel,
	draw_debug_visuals,
	draw_drag_box,
	draw_entity,
	draw_map_editor,
	draw_minimap,
	draw_menu,
	draw_order_preview,
	draw_props,
	draw_projectile,
	draw_status_panel,
	draw_worker_assignment_panel,
	map_editor_rects,
	minimap_rect,
	status_panel_layout,
	draw_world,
	worker_assignment_buttons,
	worker_assignment_panel_rect,
)
from loadprob import TileSet, load_font
from game_engine import GameEngine
from script_patrol import PatrolManager


class Game:
	@property
	def entities(self) -> list[Entity]:
		if hasattr(self, "engine"):
			return self.engine.units.entities
		return self._entities

	@entities.setter
	def entities(self, entities: list[Entity]) -> None:
		self._entities = entities
		if hasattr(self, "engine"):
			self.engine.units.entities = entities
			self.engine.buildings.entities = entities

	def __init__(self, seed: int = 42) -> None:
		pygame.init()
		_, _, self.background = load_settings()
		display = pygame.display.Info()
		self.width = max(640, display.current_w)
		self.height = max(480, display.current_h)
		self.screen = pygame.display.set_mode((self.width, self.height), pygame.NOFRAME)
		pygame.display.set_caption("Tile World")
		self.clock = pygame.time.Clock()
		self.ticks_per_second = 30
		self.font = load_font(36, bold=True)
		self.small_font = load_font(24)
		self.hint_font = load_font(17)
		self.tiles = TileSet()
		self.world = WorldMap(seed=seed)
		self.combat_rng = random.Random(seed ^ 0xA22E2)
		self.job_system = JobSystem()
		self.job_time = 0.0
		self.opponent_ai = OpponentAI()
		self.patrol = PatrolManager()
		self.opponent_ai_postures: dict[str, str] = {}
		self._entities: list[Entity] = []
		self.projectiles: list[Projectile] = []
		self.engine = GameEngine(
			self.world,
			self._entities,
			self.small_font,
			self.hint_font,
			simulation_hz=self.ticks_per_second,
			max_units=100,
		)
		self.simulation_clock = self.engine.clock
		self.player = self._generate_empires()
		self.combat_stance = "defensive"
		self.worker_job_quotas: dict[str, int] | None = None
		self.worker_assignment_timer = 0.0
		self.opponent_ai_timers: dict[str, float] = {}
		self.scene = "menu"
		self.running = True
		self.status = "Kéo trái: chọn | Chuột phải: bỏ chọn | Kéo phải: di chuyển"
		self.selected_building: tuple[int, int] | None = None
		self.teleport_mode = False
		self.building_mode: str | None = None
		self.formation_mode = "line"
		self.selection_drag_start: tuple[int, int] | None = None
		self.selection_drag_end: tuple[int, int] | None = None
		self.order_drag_start: tuple[int, int] | None = None
		self.order_drag_end: tuple[int, int] | None = None
		self.order_drag_world_start: tuple[float, float] | None = None
		self.debug_panel_enabled = False
		self.debug_grid_enabled = False
		self.debug_paths_enabled = False
		self.debug_hitboxes_enabled = False
		self.debug_inspector_enabled = False
		self.groups: dict[int, set[Entity]] = {}
		self.next_group_id = 1
		self.map_editor_open = False
		self.seed_editing = False
		self.seed_buffer = str(self.world.seed)
		for action in (
			"stop",
			"formation",
			"teleport",
			"deselect",
			"info",
			"train_worker",
			"train_soldier",
			"train_archer",
			"demolish",
			"empty",
			"build_menu",
			"build_house",
			"build_barracks",
			"build_archery_range",
			"build_workshop",
			"craft_planks",
			"production_mode",
			"attack_mode",
			"patrol",
			"debug",
			"only_villagers",
			"only_soldiers",
		):
			self.engine.functions.register(
				action, lambda action=action: self._dispatch_action(action)
			)

	def _generate_empires(self) -> Entity:
		rng = random.Random(self.world.seed ^ 0xE91A)
		map_width = max(map(len, self.world.rows))
		map_height = len(self.world.rows)
		base_width, base_height = BUILDING_TYPES["town_center"][2]
		blocked_prefix = [[0] * (map_width + 1) for _ in range(map_height + 1)]
		for y, row in enumerate(self.world.rows):
			for x in range(map_width):
				blocked = (
					x >= len(row)
					or row[x] == "3"
					or (x, y) in self.world.props
				)
				blocked_prefix[y + 1][x + 1] = (
					int(blocked)
					+ blocked_prefix[y][x + 1]
					+ blocked_prefix[y + 1][x]
					- blocked_prefix[y][x]
				)

		def footprint_is_open(x: int, y: int) -> bool:
			right, bottom = x + base_width, y + base_height
			return (
				blocked_prefix[bottom][right]
				- blocked_prefix[y][right]
				- blocked_prefix[bottom][x]
				+ blocked_prefix[y][x]
				== 0
			)

		candidates = [
			(x, y)
			for y in range(1, max(1, map_height - base_height))
			for x in range(1, max(1, map_width - base_width))
			if footprint_is_open(x, y)
		]
		if not candidates:
			raise ValueError("Map too nhỏ hoặc không có đất trống để lập đế chế.")
		rng.shuffle(candidates)

		team_count = min(rng.randint(2, 4), len(candidates))
		settlements = [candidates[0]]
		minimum_distance = max(12.0, min(map_width, map_height) * 0.38)
		for _ in range(1, team_count):
			settlement = next(
				(
					cell
					for cell in candidates
					if cell not in settlements
					and all(
						math.dist(cell, existing) >= minimum_distance
						for existing in settlements
					)
				),
				None,
			)
			if settlement is None:
				break
			settlements.append(settlement)

		team_colors = (
			(55, 190, 85),
			(220, 75, 65),
			(75, 135, 235),
			(235, 175, 55),
		)
		player: Entity | None = None
		for index, cell in enumerate(settlements):
			team_name = f"Team {index + 1}"
			empire = Empire(
				team_name,
				team_colors[index],
				index == 0,
				cell,
				{"wood": 180, "stone": 100, "food": 160},
			)
			self.world.empires[team_name] = empire
			if self.engine.buildings.place(cell, "town_center", team_name) is None:
				raise RuntimeError(f"Unable to place starting base for {team_name}.")

			self._place_starting_buildings(cell, team_name)
			for _ in range(rng.randint(3, 4)):
				unit = self._spawn_initial_unit(cell, team_name, team_colors[index], "villager")
				if player is None:
					player = unit
			self._spawn_initial_unit(cell, team_name, team_colors[index], "soldier")
			self._spawn_initial_unit(cell, team_name, team_colors[index], "archer")

		if player is None:
			raise RuntimeError("Unable to create the player's starting villager.")
		return player

	def _place_starting_buildings(self, base: tuple[int, int], team_name: str) -> None:
		rng = random.Random(self.world.seed ^ sum((i + 1) * ord(ch) for i, ch in enumerate(team_name)))
		for kind in ("house", "barracks", "archery_range"):
			self._place_empire_building(base, kind, team_name, rng, completed=True)

	def _place_empire_building(
		self,
		base: tuple[int, int],
		kind: str,
		team_name: str,
		rng: random.Random,
		completed: bool,
	) -> Building | None:
		_, _, (width, height) = BUILDING_TYPES[kind]
		cells = [
			(base[0] + dx, base[1] + dy)
			for dy in range(-10, 11)
			for dx in range(-10, 11)
			if 2 <= max(abs(dx), abs(dy)) <= 10
		]
		rng.shuffle(cells)
		cells.sort(key=lambda cell: max(abs(cell[0] - base[0]), abs(cell[1] - base[1])))
		for cell in cells:
			if math.dist(cell, base) > 12:
				continue
			too_close = False
			for existing in self.world.buildings.values():
				if existing.team_name != team_name:
					continue
				gap_x = max(
					existing.cell[0] - (cell[0] + width),
					cell[0] - (existing.cell[0] + existing.width),
					0,
				)
				gap_y = max(
					existing.cell[1] - (cell[1] + height),
					cell[1] - (existing.cell[1] + existing.height),
					0,
				)
				if gap_x == 0 and gap_y == 0:
					too_close = True
					break
			if too_close:
				continue
			building = self.engine.buildings.place(
				cell, kind, team_name, completed=completed
			)
			if building is not None:
				return building
		return None

	def _spawn_initial_unit(
		self,
		base: tuple[int, int],
		team_name: str,
		color: tuple[int, int, int],
		role: str,
	) -> Entity:
		unit = self.engine.units.create(
			role,
			team_name,
			color,
			{"villager": 200.0, "soldier": 220.0, "archer": 190.0}[role],
		)
		for radius in range(1, 12):
			cells = [
				(base[0] + dx, base[1] + dy)
				for dy in range(-radius, radius + 1)
				for dx in range(-radius, radius + 1)
				if max(abs(dx), abs(dy)) == radius
			]
			for cell in cells:
				if not math.isfinite(self.world.terrain_cost(cell)):
					continue
				position = pygame.Vector2(
					(cell[0] + 0.5) * TILE_SIZE,
					(cell[1] + 0.5) * TILE_SIZE,
				)
				if not self.world.can_occupy(unit, position, self.entities):
					continue
				unit.position = position
				unit.selected = not self.entities and role == "villager"
				if not self.engine.units.add(unit):
					raise RuntimeError("The unit limit prevents initial unit creation.")
				return unit
		raise RuntimeError(f"No free spawn tile near {team_name}'s base.")

	def _formation_offsets(
		self,
		units: list[Entity],
		facing: tuple[int, int],
		drag_length: float,
	) -> list[pygame.Vector2]:
		direction = pygame.Vector2(facing)
		if direction.length_squared() > 0:
			forward = direction.normalize()
		else:
			forward = pygame.Vector2(1, 0)
		lateral = pygame.Vector2(-forward.y, forward.x)
		count = len(units)
		local_slots: list[tuple[float, float]] = []

		if self.formation_mode in ("line", "column"):
			local_slots = [
				(index - (count - 1) / 2, 0)
				if self.formation_mode == "line"
				else (0, index - (count - 1) / 2)
				for index in range(count)
			]
			span = max(1.0, count - 1.0)
		elif self.formation_mode in ("box_filled", "box_hollow"):
			columns = max(1, math.ceil(math.sqrt(count)))
			rows = max(1, math.ceil(count / columns))
			if self.formation_mode == "box_hollow" and count > 1:
				columns = max(2, columns)
				rows = max(2, rows)
				while 2 * columns + 2 * rows - 4 < count:
					if columns <= rows:
						columns += 1
					else:
						rows += 1
				cells = [
					(column, row)
					for row in range(rows)
					for column in range(columns)
					if row in (0, rows - 1) or column in (0, columns - 1)
				]
			else:
				cells = [(index % columns, index // columns) for index in range(count)]
			local_slots = [
				(column - (columns - 1) / 2, row - (rows - 1) / 2)
				for column, row in cells[:count]
			]
			span = max(1.0, columns - 1.0)
		elif self.formation_mode == "arrow":
			local_slots = [(0, 0)]
			row = 1
			while len(local_slots) < count:
				lateral_slots = [-row, row]
				lateral_slots.extend(
					value for distance in range(1, row) for value in (-distance, distance)
				)
				lateral_slots.append(0)
				local_slots.extend((-row, value) for value in lateral_slots)
				row += 1
			local_slots = local_slots[:count]
			span = max(1.0, max(abs(slot[1]) for slot in local_slots) * 2)
		else:
			raise ValueError(f"Unknown formation type: {self.formation_mode}")

		minimum_spacing = max(max(unit.size) for unit in units) + 6
		spacing = max(minimum_spacing, drag_length / span) if drag_length > 0 else minimum_spacing
		return [
			(
				forward * (forward_steps * spacing)
				+ lateral * (lateral_steps * spacing)
			)
			for forward_steps, lateral_steps in local_slots
		]

	def _building_approach(
		self,
		building: Building,
		click_position: pygame.Vector2,
		group_size: int,
	) -> tuple[tuple[int, int], pygame.Vector2] | None:
		left, top = building.cell
		right = left + building.width - 1
		bottom = top + building.height - 1
		max_radius = max(3, math.ceil(math.sqrt(group_size)) + 2)
		candidates: list[tuple[float, tuple[int, int], pygame.Vector2]] = []
		for radius in range(1, max_radius + 1):
			edge_left, edge_right = left - radius, right + radius
			edge_top, edge_bottom = top - radius, bottom + radius
			cells = {
				*((x, edge_top) for x in range(edge_left, edge_right + 1)),
				*((x, edge_bottom) for x in range(edge_left, edge_right + 1)),
				*((edge_left, y) for y in range(edge_top + 1, edge_bottom)),
				*((edge_right, y) for y in range(edge_top + 1, edge_bottom)),
			}
			for cell in cells:
				if not math.isfinite(self.world.terrain_cost(cell)):
					continue
				position = pygame.Vector2(
					(cell[0] + 0.5) * TILE_SIZE,
					(cell[1] + 0.5) * TILE_SIZE,
				)
				candidates.append((position.distance_squared_to(click_position), cell, position))
		if not candidates:
			return None
		_, cell, position = min(candidates, key=lambda candidate: candidate[0])
		return cell, position

	def _nearest_walkable_target(
		self,
		origin: tuple[int, int],
		click_position: pygame.Vector2,
	) -> tuple[tuple[int, int], pygame.Vector2] | None:
		for radius in range(1, 9):
			candidates: list[tuple[float, tuple[int, int], pygame.Vector2]] = []
			for y in range(origin[1] - radius, origin[1] + radius + 1):
				for x in range(origin[0] - radius, origin[0] + radius + 1):
					if max(abs(x - origin[0]), abs(y - origin[1])) != radius:
						continue
					cell = (x, y)
					if not math.isfinite(self.world.terrain_cost(cell)):
						continue
					position = pygame.Vector2(
						(cell[0] + 0.5) * TILE_SIZE,
						(cell[1] + 0.5) * TILE_SIZE,
					)
					candidates.append(
						(position.distance_squared_to(click_position), cell, position)
					)
			if candidates:
				_, cell, position = min(candidates, key=lambda candidate: candidate[0])
				return cell, position
		return None

	def _group_targets(
		self,
		units: list[Entity],
		center: pygame.Vector2,
		facing: tuple[int, int],
		drag_length: float,
		teleport: bool,
	) -> list[tuple[tuple[int, int], pygame.Vector2]]:
		offsets = self._formation_offsets(units, facing, drag_length)
		ideal_positions = [center + offset for offset in offsets]
		direction = pygame.Vector2(facing)
		if direction.length_squared() == 0:
			direction = pygame.Vector2(1, 0)
		forward = direction.normalize()
		lateral = pygame.Vector2(-forward.y, forward.x)
		if self.formation_mode in ("line", "column"):
			primary_axis = forward if self.formation_mode == "line" else lateral
			secondary_axis = lateral if self.formation_mode == "line" else forward
			unit_order = sorted(
				range(len(units)),
				key=lambda index: (
					units[index].position.dot(primary_axis),
					units[index].position.dot(secondary_axis),
				),
			)
			slot_order = sorted(
				range(len(ideal_positions)),
				key=lambda index: ideal_positions[index].dot(primary_axis),
			)
			ordered_positions: list[pygame.Vector2 | None] = [None] * len(units)
			for unit_index, slot_index in zip(unit_order, slot_order):
				ordered_positions[unit_index] = ideal_positions[slot_index]
			ideal_positions = [position for position in ordered_positions if position is not None]
		selected = set(units)
		static_entities = [entity for entity in self.entities if entity not in selected]
		candidate_offsets = [(0, 0)]
		for radius in range(10, 121, 10):
			ring = [
				(dx, dy)
				for dx in range(-radius, radius + 1, 10)
				for dy in (-radius, radius)
			]
			ring.extend(
				(dx, dy)
				for dy in range(-radius + 10, radius, 10)
				for dx in (-radius, radius)
			)
			candidate_offsets.extend(
				sorted(ring, key=lambda offset: offset[0] ** 2 + offset[1] ** 2)
			)

		def overlaps(
			unit: Entity,
			position: pygame.Vector2,
			other: Entity,
			other_position: pygame.Vector2,
		) -> bool:
			return (
				abs(position.x - other_position.x)
				< (unit.size[0] + other.size[0]) / 2 + 3
				and abs(position.y - other_position.y)
				< (unit.size[1] + other.size[1]) / 2 + 3
			)

		targets: list[tuple[tuple[int, int], pygame.Vector2]] = []
		for unit, ideal in zip(units, ideal_positions):
			occupied = [
				(entity, entity.position)
				for entity in static_entities
			]
			if teleport:
				occupied.extend(
					(entity, entity.position)
					for entity in units
					if entity is not unit
				)
			occupied.extend(
				(other, target[1])
				for other, target in zip(units, targets)
			)

			placement = None
			for dx, dy in candidate_offsets:
				point = ideal + pygame.Vector2(dx, dy)
				cell = self.world.cell_at(point)
				position = self.world.position_in_cell(unit, cell, point)
				if not self.world.terrain_occupiable(unit, position):
					continue
				if any(overlaps(unit, position, other, other_position) for other, other_position in occupied):
					continue
				placement = (cell, position)
				break
			if placement is None:
				return []
			targets.append(placement)
		return targets

	def _command_selected(
		self,
		goal: tuple[int, int],
		teleport: bool,
		facing: tuple[int, int] = (0, 0),
		target_position: tuple[float, float] | None = None,
	) -> None:
		selected = [entity for entity in self.entities if entity.selected]
		if not selected:
			self.status = "Chọn ít nhất một đơn vị trước."
			return
		click_position = (
			pygame.Vector2(target_position)
			if target_position is not None
			else pygame.Vector2((goal[0] + 0.5) * TILE_SIZE, (goal[1] + 0.5) * TILE_SIZE)
		)
		building = self.world.building_at(goal)
		if building is not None:
			approach = self._building_approach(building, click_position, len(selected))
		elif not math.isfinite(self.world.terrain_cost(goal)):
			approach = self._nearest_walkable_target(goal, click_position)
		else:
			approach = (goal, click_position)
		if approach is None:
			self.status = "Không tìm thấy vị trí đi được gần điểm đích."
			return
		goal, center = approach
		self.world.selected = goal
		targets = self._group_targets(
			selected,
			center,
			facing,
			pygame.Vector2(facing).length(),
			teleport,
		)
		if len(targets) != len(selected):
			self.status = "Không đủ chỗ để xếp đội hình gần vị trí đích."
			return
		self.world.camera_manual = True
		moving_units = set(selected)
		success = True
		out_of_range = False
		for entity, (destination, destination_position) in zip(selected, targets):
			entity.patrol_enabled = False
			entity.patrol_zone_index = None
			if teleport:
				success = self.world.teleport(
					entity, destination, self.entities, destination_position
				) and success
			else:
				if (
					entity.role == "villager"
					and not self.world.is_within_empire_range(
						entity.team_name, destination_position
					)
				):
					out_of_range = True
					success = False
					continue
				success = self.world.request_move(
					entity,
					destination,
					self.entities,
					destination_position,
					moving_units,
				) and success
		if success:
			self.status = "Đã dịch chuyển đội hình." if teleport else "Đã nhận lệnh di chuyển đội hình."
		elif out_of_range:
			self.status = (
				"Dân chỉ có thể di chuyển trong phạm vi "
				f"{self.world.villager_max_range_tiles} ô quanh đế chế."
			)
		else:
			self.status = "Vị trí bị chặn hoặc không thể đi tới."

	def _issue_context_order(
		self,
		cell: tuple[int, int],
		world_position: tuple[float, float],
	) -> bool:
		selected = [entity for entity in self.entities if entity.selected]
		if not selected:
			return False
		clicked_entity = next(
			(
				entity
				for entity in reversed(self.entities)
				if entity.rect.collidepoint(world_position)
			),
			None,
		)
		if clicked_entity is not None and clicked_entity.team_name != selected[0].team_name:
			attackers = [unit for unit in selected if unit.role != "villager"]
			for unit in attackers:
				unit.patrol_enabled = False
				unit.patrol_zone_index = None
				unit.task_kind = None
				unit.task_target = None
				unit.task_queue.clear()
				unit.attack_target = clicked_entity
				unit.attack_order_manual = True
				unit.attack_building = None
				unit.combat_repath_timer = 0.0
				unit.path.clear()
			if attackers:
				self.status = f"{len(attackers)} đơn vị đang tấn công {clicked_entity.team_name}."
				return True

		building = self.world.building_at(cell)
		if building is not None and building.team_name != selected[0].team_name:
			attackers = [unit for unit in selected if unit.role != "villager"]
			for unit in attackers:
				unit.patrol_enabled = False
				unit.patrol_zone_index = None
				unit.task_kind = None
				unit.task_target = None
				unit.task_queue.clear()
				unit.attack_target = None
				unit.attack_order_manual = True
				unit.attack_building = building
				unit.combat_repath_timer = 0.0
				unit.path.clear()
			if attackers:
				self.status = f"Đội hình đang tấn công {building.name}."
				return True

		if building is not None and building.team_name == selected[0].team_name:
			workers = [unit for unit in selected if unit.role == "villager"]
			if not building.complete and workers:
				if not self.world.is_cell_within_empire_range(
					workers[0].team_name, building.cell
				):
					self.status = "Công trình nằm ngoài phạm vi hoạt động của dân."
					return True
				for worker in workers:
					self._queue_worker_order(worker, "build", building.cell)
				self.status = f"Dân đang xây {building.name}."
				return True

		if cell in self.world.resources:
			workers = [unit for unit in selected if unit.role == "villager"]
			if workers:
				for worker in workers:
					self._queue_worker_order(worker, "gather", cell)
				resource = self.world.resources[cell]
				name = "cây" if resource.kind == "tree" else "đá"
				self.status = f"Dân đang khai thác {name} tại {cell}."
				return True
		return False

	def _move_to_near_cell(
		self,
		entity: Entity,
		target_cell: tuple[int, int],
		entities: list[Entity],
		building: Building | None = None,
		enforce_empire_range: bool | None = None,
	) -> bool:
		if building is None:
			left, top = target_cell
			right, bottom = left, top
		else:
			left, top = building.cell
			right = left + building.width - 1
			bottom = top + building.height - 1

		candidate_cells = {
			(x, y)
			for y in range(top - 1, bottom + 2)
			for x in range(left - 1, right + 2)
			if x in (left - 1, right + 1) or y in (top - 1, bottom + 1)
		}
		blocked = {
			self.world.cell_at(other.position)
			for other in entities
			if other is not entity and other is not entity.attack_target
		}
		start = self.world.cell_at(entity.position)
		options: list[tuple[int, tuple[int, int]]] = []
		if enforce_empire_range is None:
			enforce_empire_range = entity.role == "villager"
		allowed_cell = None
		if entity.role == "villager" and enforce_empire_range:
			allowed_cell = lambda cell: self.world.is_cell_within_empire_range(
				entity.team_name, cell
			)
		for cell in candidate_cells:
			if cell in blocked or not math.isfinite(self.world.terrain_cost(cell)):
				continue
			if allowed_cell is not None and not allowed_cell(cell):
				continue
			center = pygame.Vector2(
				(cell[0] + 0.5) * TILE_SIZE,
				(cell[1] + 0.5) * TILE_SIZE,
			)
			if building is None:
				target_center = pygame.Vector2(
					(target_cell[0] + 0.5) * TILE_SIZE,
					(target_cell[1] + 0.5) * TILE_SIZE,
				)
				if center.distance_to(target_center) > TILE_SIZE * 1.15:
					continue
			path = self.world.find_path(start, cell, blocked, allowed_cell)
			if path is not None:
				options.append((len(path), cell))
		if not options:
			return False
		_, destination = min(options)
		if entity.path and entity.goal == destination:
			return True
		return self.world.request_move(
			entity,
			destination,
			entities,
			enforce_empire_range=enforce_empire_range,
		)

	def _move_into_attack_range(self, entity: Entity, target: Entity) -> bool:
		target_cell = self.world.cell_at(target.position)
		start = self.world.cell_at(entity.position)
		blocked = {
			self.world.cell_at(other.position)
			for other in self.entities
			if other is not entity and other is not target
		}
		path = self.world.find_path(start, target_cell, blocked)
		if path is None:
			return False
		destination_index = next(
			(
				index
				for index, cell in enumerate(path)
				if pygame.Vector2(
					(cell[0] + 0.5) * TILE_SIZE,
					(cell[1] + 0.5) * TILE_SIZE,
				).distance_to(target.position)
				<= entity.attack_range
			),
			None,
		)
		if destination_index is None:
			return False
		destination = path[destination_index]
		if entity.path and entity.goal == destination:
			return True
		entity.path = path[: destination_index + 1]
		entity.goal = destination
		entity.goal_position = pygame.Vector2(
			(destination[0] + 0.5) * TILE_SIZE,
			(destination[1] + 0.5) * TILE_SIZE,
		)
		entity.blocked_time = 0.0
		return True

	def _simulate_tick(self, dt: float) -> None:
		self.job_time += dt
		self.job_system.expire(self.job_time)
		self.world.reset_path_request_budget()
		self.world.update_entities(self.entities, dt)
		for building in self.world.buildings.values():
			building.attack_alert_remaining = max(
				0.0, building.attack_alert_remaining - dt
			)
		for entity in self.entities:
			entity.attack_animation_remaining = max(
				0.0, entity.attack_animation_remaining - dt
			)
		self._update_opponent_ai(dt)
		self._update_worker_assignments(dt)
		self._update_workers(dt)
		self._update_training(dt)
		self._update_production(dt)
		self._update_combat(dt)
		self._update_patrols(dt)
		self._update_projectiles(dt)
		self._update_regeneration(dt)
		self._remove_dead_entities()

	def _update_opponent_ai(self, dt: float) -> None:
		for team_name, empire in self.world.empires.items():
			if empire.is_player:
				continue
			remaining = max(0.0, self.opponent_ai_timers.get(team_name, 0.0) - dt)
			if remaining > 0:
				self.opponent_ai_timers[team_name] = remaining
				continue
			self.opponent_ai_timers[team_name] = 1.0

			team_units = self.engine.units.by_team(team_name)
			workers = sum(unit.role == "villager" for unit in team_units)
			buildings = self.engine.buildings.by_team(team_name)
			military_count = sum(
				unit.role in ("soldier", "archer") for unit in team_units
			)
			base_position = self._empire_base_position(team_name)
			under_attack = any(
				building.attack_alert_remaining > 0 for building in buildings
			)
			player_near_base = base_position is not None and any(
				unit.team_name == "Team 1"
				and unit.role in ("soldier", "archer")
				and unit.position.distance_squared_to(base_position) <= 420.0**2
				for unit in self.entities
			)
			self.opponent_ai_postures[team_name] = self.opponent_ai.choose_posture(
				workers,
				military_count,
				empire.resources,
				under_attack or player_near_base,
			)
			queued_roles = [
				order.role
				for building in buildings
				for order in building.training_queue
			]
			house_count = sum(building.kind == "house" for building in buildings)
			incomplete_house = any(
				building.kind == "house" and not building.complete
				for building in buildings
			)
			desired_houses = max(1, math.ceil(workers / 5))
			if (
				workers >= 5
				and house_count < desired_houses
				and not incomplete_house
				and empire.resources.get("wood", 0) >= BUILDING_COSTS["house"]["wood"]
			):
				seed = self.world.seed ^ sum(
					(i + 1) * ord(ch) for i, ch in enumerate(team_name)
				) ^ len(buildings)
				site = self._place_empire_building(
					empire.base_cell,
					"house",
					team_name,
					random.Random(seed),
					completed=False,
				)
				if site is not None:
					empire.spend(BUILDING_COSTS["house"])
					site.reserved_materials = dict(BUILDING_COSTS["house"])

			team_units = self.engine.units.by_team(team_name)
			soldiers = sum(unit.role == "soldier" for unit in team_units)
			archers = sum(unit.role == "archer" for unit in team_units)
			role = self.opponent_ai.choose_training_role(
				workers,
				soldiers,
				archers,
				queued_roles,
				empire.resources,
				any(building.kind == "barracks" and building.complete for building in buildings),
				any(
					building.kind == "archery_range" and building.complete
					for building in buildings
				),
			)
			if role is None or not self.engine.units.can_add():
				continue
			building_kind = {
				"villager": "town_center",
				"soldier": "barracks",
				"archer": "archery_range",
			}[role]
			training_building = next(
				(
					building
					for building in buildings
					if building.kind == building_kind
					and building.complete
					and len(building.training_queue) < 5
				),
				None,
			)
			cost = UNIT_COSTS[role]
			if training_building is not None and empire.spend(cost):
				duration = UNIT_TRAINING_SECONDS[role]
				training_building.training_queue.append(
					TrainingOrder(role, duration, duration)
				)

	def _empire_base_position(self, team_name: str) -> tuple[float, float] | None:
		building = next(
			(
				item
				for item in self.engine.buildings.by_team(team_name)
				if item.kind == "town_center"
			),
			None,
		)
		if building is not None:
			return (
				(building.cell[0] + building.width / 2) * TILE_SIZE,
				(building.cell[1] + building.height / 2) * TILE_SIZE,
			)
		empire = self.world.empires.get(team_name)
		if empire is None:
			return None
		return (
			(empire.base_cell[0] + 0.5) * TILE_SIZE,
			(empire.base_cell[1] + 0.5) * TILE_SIZE,
		)

	def _update_worker_assignments(self, dt: float) -> None:
		self.worker_assignment_timer = max(0.0, self.worker_assignment_timer - dt)
		if self.worker_assignment_timer > 0:
			return
		self.worker_assignment_timer = 0.75
		for team_name in self.world.empires:
			self._rebalance_worker_assignments(team_name)

	def _rebalance_worker_assignments(self, team_name: str) -> None:
		workers = [
			unit
			for unit in self.entities
			if unit.team_name == team_name
			and unit.role == "villager"
			and unit.auto_task
			and not unit.task_queue
		]
		if not workers:
			return
		jobs = []
		if any(
			node.kind == "tree"
			and self.world.is_cell_within_empire_range(team_name, cell)
			for cell, node in self.world.resources.items()
		) and any(self.job_system.is_enabled(worker, "wood") for worker in workers):
			jobs.append("wood")
		if any(
			node.kind == "rock"
			and self.world.is_cell_within_empire_range(team_name, cell)
			for cell, node in self.world.resources.items()
		) and any(self.job_system.is_enabled(worker, "stone") for worker in workers):
			jobs.append("stone")
		if any(
			building.team_name == team_name
			and not building.complete
			and self.world.is_cell_within_empire_range(team_name, building.cell)
			for building in self.world.buildings.values()
		) and any(self.job_system.is_enabled(worker, "build") for worker in workers):
			jobs.append("build")
		if not jobs:
			for worker in workers:
				if worker.worker_job is not None:
					self.job_system.release(worker)
					worker.worker_job = None
					worker.task_kind = None
					worker.task_target = None
					worker.path.clear()
			return

		quotas = (
			self.worker_job_quotas
			if team_name == "Team 1"
			else None
		)
		weights = [max(0, quotas.get(job, 0)) for job in jobs] if quotas else [1] * len(jobs)
		if not sum(weights):
			weights = [1] * len(jobs)
		total_weight = sum(weights)
		exact_counts = [len(workers) * weight / total_weight for weight in weights]
		counts = [int(value) for value in exact_counts]
		for index in sorted(
			range(len(jobs)),
			key=lambda item: exact_counts[item] - counts[item],
			reverse=True,
		)[: len(workers) - sum(counts)]:
			counts[index] += 1
		assignment: list[str] = []
		while len(assignment) < len(workers):
			for job, count in zip(jobs, counts):
				assigned = assignment.count(job)
				if assigned < count:
					assignment.append(job)
			if not any(assignment.count(job) < count for job, count in zip(jobs, counts)):
				break
		remaining_counts = dict(zip(jobs, counts))
		assignment = []
		for worker in workers:
			eligible = [
				job
				for job in jobs
				if self.job_system.is_enabled(worker, job)
				and remaining_counts.get(job, 0) > 0
			]
			if not eligible:
				eligible = [
					job for job in jobs if self.job_system.is_enabled(worker, job)
				]
			if not eligible:
				assignment.append("")
				continue
			job = min(
				eligible,
				key=lambda kind: (
					self.job_system.priority_for(worker, kind),
					-jobs.index(kind),
				),
			)
			assignment.append(job)
			remaining_counts[job] = max(0, remaining_counts.get(job, 0) - 1)

		claimed_resources = {
			worker.task_target
			for worker in self.entities
			if worker.team_name == team_name
			and worker.role == "villager"
			and worker.task_kind == "gather"
			and worker.task_target in self.world.resources
		}
		for worker, job in zip(workers, assignment):
			if not job:
				self.job_system.release(worker)
				worker.worker_job = None
				worker.task_kind = None
				worker.task_target = None
				worker.path.clear()
				continue
			if worker.worker_job != job:
				self.job_system.release(worker)
				worker.job_failure_reason = None
				worker.task_failure_attempts = 0
				worker.task_kind = None
				worker.task_target = None
				worker.path.clear()
				worker.worker_job = job
			if job == "build":
				buildings = [
					building
					for building in self.world.buildings.values()
					if (
						building.team_name == team_name
						and not building.complete
						and worker.failed_jobs.get(("build", building.cell), 0.0)
						<= self.job_time
						and self.world.is_cell_within_empire_range(
							team_name, building.cell
						)
					)
				]
				if buildings and (
					worker.task_kind != "build"
					or worker.task_target not in self.world.buildings
					or self.world.buildings[worker.task_target].complete
					or not self.world.is_cell_within_empire_range(
						team_name, worker.task_target
					)
				):
					building = min(
						buildings,
						key=lambda item: worker.position.distance_squared_to(
							((item.cell[0] + item.width / 2) * TILE_SIZE,
							(item.cell[1] + item.height / 2) * TILE_SIZE)
						),
					)
					worker.task_kind = "build"
					worker.task_target = building.cell
					worker.path.clear()
				if worker.task_kind == "build" and worker.task_target is not None:
					self.job_system.reserve(
						worker,
						WorkJob(
							"build",
							worker.task_target,
							self.job_system.priority_for(worker, "build"),
							exclusive=False,
						),
						self.job_time,
					)
			else:
				resource_kind = "tree" if job == "wood" else "rock"
				current = self.world.resources.get(worker.task_target)
				if (
					current is not None
					and current.kind == resource_kind
					and worker.task_target is not None
					and self.world.is_cell_within_empire_range(
						team_name, worker.task_target
					)
				):
					claimed_resources.add(worker.task_target)
					self.job_system.reserve(
						worker,
						WorkJob(
							job,
							worker.task_target,
							self.job_system.priority_for(worker, job),
						),
						self.job_time,
					)
					continue
				options = [
					cell
					for cell, node in self.world.resources.items()
					if (
						node.kind == resource_kind
						and cell not in claimed_resources
						and not self.job_system.is_reserved_by_other(worker, job, cell)
						and worker.failed_jobs.get((job, cell), 0.0) <= self.job_time
						and self.world.is_cell_within_empire_range(team_name, cell)
					)
				]
				if options:
					cell = min(
						options,
						key=lambda target: worker.position.distance_squared_to(
							((target[0] + 0.5) * TILE_SIZE,
							(target[1] + 0.5) * TILE_SIZE)
						),
					)
					worker.task_kind = "gather"
					worker.task_target = cell
					worker.path.clear()
					claimed_resources.add(cell)
					self.job_system.reserve(
						worker,
						WorkJob(
							job,
							cell,
							self.job_system.priority_for(worker, job),
						),
						self.job_time,
					)
				else:
					self.job_system.release(worker)
					worker.task_kind = None
					worker.task_target = None

	def _worker_assignment_counts(self) -> tuple[dict[str, int], dict[str, int]]:
		active = {"wood": 0, "stone": 0, "build": 0}
		queued = {"wood": 0, "stone": 0, "build": 0}

		def job_for_order(kind: str, target: tuple[int, int]) -> str | None:
			if kind == "build":
				return "build"
			node = self.world.resources.get(target)
			if node is None:
				return None
			return "wood" if node.kind == "tree" else "stone"

		for worker in self.entities:
			if worker.team_name != "Team 1" or worker.role != "villager":
				continue
			job = worker.worker_job
			if job is None and worker.task_kind is not None and worker.task_target is not None:
				job = job_for_order(worker.task_kind, worker.task_target)
			if job in active:
				active[job] += 1
			for order in worker.task_queue:
				job = job_for_order(order.kind, order.target)
				if job in queued:
					queued[job] += 1
		return active, queued

	def _worker_queue_preview(self) -> str:
		selected = [
			worker
			for worker in self.entities
			if worker.team_name == "Team 1"
			and worker.role == "villager"
			and worker.selected
		]
		if len(selected) != 1:
			return ""
		worker = selected[0]

		def label_for(kind: str, target: tuple[int, int]) -> str:
			if kind == "build":
				return "xây"
			if kind == "haul":
				return "chở"
			node = self.world.resources.get(target)
			if node is None:
				return "khai thác"
			return "gỗ" if node.kind == "tree" else "đá"

		items: list[str] = []
		if worker.task_kind is not None and worker.task_target is not None:
			items.append(label_for(worker.task_kind, worker.task_target))
		elif worker.worker_job is not None:
			items.append({"wood": "gỗ", "stone": "đá", "build": "xây"}[worker.worker_job])
		items.extend(label_for(order.kind, order.target) for order in worker.task_queue)
		if not items:
			return "rảnh"
		visible = items[:4]
		if len(items) > len(visible):
			visible.append(f"+{len(items) - len(visible)}")
		return " → ".join(visible)

	def _adjust_worker_job_quota(self, job: str, delta: int) -> None:
		if self.worker_job_quotas is None:
			active, _ = self._worker_assignment_counts()
			self.worker_job_quotas = active
		self.worker_job_quotas[job] = max(
			0, self.worker_job_quotas.get(job, 0) + delta
		)
		self._rebalance_worker_assignments("Team 1")
		self.status = "Đã cập nhật tỷ lệ phân công dân."

	def set_worker_work_enabled(
		self,
		worker: Entity,
		job: str,
		enabled: bool,
	) -> None:
		if worker not in self.entities or worker.role != "villager":
			raise ValueError("Work settings require an active villager.")
		if job not in ("wood", "stone", "build", "haul"):
			raise ValueError(f"Unknown worker job: {job}")
		self.job_system.set_enabled(worker, job, enabled)
		if not enabled and worker.auto_task and worker.worker_job == job:
			worker.worker_job = None
			worker.task_kind = None
			worker.task_target = None
			worker.path.clear()
		self._rebalance_worker_assignments(worker.team_name)

	def set_worker_job_priority(
		self,
		worker: Entity,
		job: str,
		priority: int,
	) -> None:
		if worker not in self.entities or worker.role != "villager":
			raise ValueError("Work settings require an active villager.")
		if job not in ("wood", "stone", "build", "haul"):
			raise ValueError(f"Unknown worker job: {job}")
		self.job_system.set_priority(worker, job, priority)
		self._rebalance_worker_assignments(worker.team_name)

	def _queue_worker_order(
		self,
		worker: Entity,
		kind: str,
		target: tuple[int, int],
	) -> None:
		order = WorkerOrder(kind, target)
		if order == WorkerOrder(worker.task_kind or "", worker.task_target or (-1, -1)):
			return
		if order in worker.task_queue:
			return
		if worker.auto_task:
			self.job_system.release(worker)
			worker.job_failure_reason = None
			worker.task_failure_attempts = 0
			worker.task_kind = kind
			worker.task_target = target
			worker.task_queue.clear()
			worker.auto_task = False
			worker.path.clear()
			self._reserve_worker_order(worker, kind, target, respect_toggle=False)
			return
		if worker.task_kind is None:
			worker.job_failure_reason = None
			worker.task_failure_attempts = 0
			worker.task_kind = kind
			worker.task_target = target
			worker.path.clear()
			self._reserve_worker_order(worker, kind, target, respect_toggle=False)
		else:
			worker.task_queue.append(order)

	def _reserve_worker_order(
		self,
		worker: Entity,
		kind: str,
		target: tuple[int, int],
		respect_toggle: bool = True,
	) -> None:
		if kind == "gather":
			node = self.world.resources.get(target)
			job_kind = "wood" if node is None or node.kind == "tree" else "stone"
		else:
			job_kind = kind
		self.job_system.reserve(
			worker,
			WorkJob(
				job_kind,
				target,
				self.job_system.priority_for(worker, job_kind),
				exclusive=kind == "gather" and respect_toggle,
			),
			self.job_time,
			respect_toggle=respect_toggle,
		)

	def _finish_worker_order(self, worker: Entity) -> None:
		self.job_system.release(worker)
		worker.path.clear()
		worker.goal = None
		worker.goal_position = None
		if worker.task_queue:
			order = worker.task_queue.pop(0)
			worker.task_kind = order.kind
			worker.task_target = order.target
			self._reserve_worker_order(
				worker, order.kind, order.target, respect_toggle=False
			)
			return
		worker.task_kind = None
		worker.task_target = None
		worker.auto_task = True
		worker.task_failure_attempts = 0

	def _record_worker_path_failure(self, worker: Entity) -> None:
		worker.job_failure_reason = (
			"path_budget_exhausted"
			if self.world.path_requests_this_tick >= self.world.max_path_requests_per_tick
			else "unreachable"
		)
		worker.task_failure_attempts += 1
		if worker.task_failure_attempts < 3 or worker.task_target is None:
			return
		if worker.task_kind == "haul":
			cell = self.world.cell_at(worker.position)
			for item, amount in tuple(worker.inventory.items.items()):
				self.world.drop_item(cell, item, amount)
				worker.inventory.remove(item, amount)
		job_kind = worker.task_kind
		if job_kind == "gather":
			node = self.world.resources.get(worker.task_target)
			job_kind = "wood" if node is None or node.kind == "tree" else "stone"
		worker.failed_jobs[(job_kind or "", worker.task_target)] = self.job_time + 5.0
		self._finish_worker_order(worker)

	def _begin_worker_haul(self, worker: Entity) -> None:
		storage_buildings = [
			building
			for building in self.world.buildings.values()
			if building.team_name == worker.team_name
			and building.complete
			and building.storage is not None
		]
		if not storage_buildings:
			cell = self.world.cell_at(worker.position)
			for item, amount in tuple(worker.inventory.items.items()):
				self.world.drop_item(cell, item, amount)
				worker.inventory.remove(item, amount)
			self._finish_worker_order(worker)
			return
		building = min(
			storage_buildings,
			key=lambda item: worker.position.distance_squared_to(
				((item.cell[0] + item.width / 2) * TILE_SIZE,
				(item.cell[1] + item.height / 2) * TILE_SIZE)
			),
		)
		self.job_system.release(worker)
		worker.task_kind = "haul"
		worker.task_target = building.cell
		worker.auto_task = False
		worker.path.clear()
		worker.goal = None
		worker.goal_position = None
		self.job_system.reserve(
			worker,
			WorkJob(
				"haul",
				building.cell,
				self.job_system.priority_for(worker, "haul"),
				exclusive=False,
			),
			self.job_time,
			respect_toggle=False,
		)

	def _update_training(self, dt: float) -> None:
		for building in self.world.buildings.values():
			if not building.complete or not building.training_queue:
				continue
			order = building.training_queue[0]
			if order.remaining_seconds > 0:
				order.remaining_seconds = max(0.0, order.remaining_seconds - dt)
				continue
			order.retry_seconds = max(0.0, order.retry_seconds - dt)
			if order.retry_seconds > 0:
				continue
			if self._complete_training(building, order):
				building.training_queue.pop(0)
			else:
				order.retry_seconds = 0.5

	def _queue_recipe(self, building: Building, recipe_name: str) -> bool:
		recipe = RECIPES.get(recipe_name)
		if (
			recipe is None
			or building.team_name != "Team 1"
			or not building.complete
			or recipe_name not in BUILDING_RECIPES.get(building.kind, ())
		):
			return False
		empire = self.world.empires.get(building.team_name)
		if empire is None or not empire.can_afford(recipe.inputs):
			return False
		if not building.production_queue.enqueue(recipe, empire.storage):
			return False
		for item, amount in recipe.inputs.items():
			empire.resources.adjust(item, -amount)
		return True

	def _update_production(self, dt: float) -> None:
		for building in self.world.buildings.values():
			if not building.complete or not building.production_queue.orders:
				continue
			empire = self.world.empires.get(building.team_name)
			if empire is None:
				continue
			before = empire.storage.items.copy()
			building.production_queue.update(dt, empire.storage)
			for item in ITEM_DEFINITIONS:
				delta = empire.storage.items.get(item, 0) - before.get(item, 0)
				if delta:
					empire.resources.adjust(item, delta)

	def _complete_training(self, building: Building, order: TrainingOrder) -> bool:
		if not self.engine.units.can_add():
			return False
		role = order.role
		speed = {"villager": 200.0, "soldier": 265.0, "archer": 225.0}[role]
		empire = self.world.empires.get(building.team_name)
		if empire is None:
			return False
		unit = self.engine.units.create(role, building.team_name, empire.color, speed)
		left, top = building.cell
		right = left + building.width - 1
		bottom = top + building.height - 1
		for radius in range(1, 9):
			cells: set[tuple[int, int]] = set()
			for x in range(left - radius, right + radius + 1):
				cells.add((x, top - radius))
				cells.add((x, bottom + radius))
			for y in range(top - radius + 1, bottom + radius):
				cells.add((left - radius, y))
				cells.add((right + radius, y))
			for cell in sorted(
				cells,
				key=lambda position: (
					abs(position[0] - (left + right) / 2)
					+ abs(position[1] - (top + bottom) / 2)
				),
			):
				if not math.isfinite(self.world.terrain_cost(cell)):
					continue
				unit.position = pygame.Vector2(
					(cell[0] + 0.5) * TILE_SIZE,
					(cell[1] + 0.5) * TILE_SIZE,
				)
				if not self.world.can_occupy(unit, unit.position, self.entities):
					continue
				unit.selected = False
				if not self.engine.units.add(unit):
					return False
				self.status = f"{building.name}: đã hoàn thành {ROLE_LABELS[role].lower()}."
				return True
		return False

	def _update_projectiles(self, dt: float) -> None:
		in_flight: list[Projectile] = []
		for projectile in self.projectiles:
			projectile.elapsed_seconds = min(
				projectile.duration_seconds,
				projectile.elapsed_seconds + dt,
			)
			if projectile.progress < 1:
				in_flight.append(projectile)
				continue
			if not projectile.hits:
				continue
			target = projectile.target
			if isinstance(target, Entity):
				if target in self.entities and target.hp > 0:
					target.take_damage(projectile.damage)
			elif self.world.buildings.get(target.cell) is target:
				target.take_damage(projectile.damage, projectile.team_name)
				if target.hp == 0:
					self._destroy_building(target)
		self.projectiles = in_flight

	def _destroy_building(self, building: Building) -> None:
		self.engine.buildings.remove(building.cell)
		for entity in self.entities:
			if entity.attack_building is building:
				entity.attack_building = None
				entity.attack_order_manual = False
			if entity.role == "villager" and entity.task_target == building.cell:
				self._finish_worker_order(entity)
		if self.selected_building == building.cell:
			self.selected_building = None

	def _cancel_construction(self, building: Building) -> bool:
		if building.complete or self.world.buildings.get(building.cell) is not building:
			return False
		empire = self.world.empires.get(building.team_name)
		refund = dict(building.reserved_materials)
		for item, amount in building.delivered_materials.items():
			refund[item] = refund.get(item, 0) + amount
		if empire is not None:
			for item, amount in refund.items():
				accepted = empire.storage.add(item, amount)
				empire.resources[item] = empire.resources.get(item, 0) + accepted
				if accepted < amount:
					self.world.drop_item(building.cell, item, amount - accepted)
		for entity in self.entities:
			if entity.task_kind == "build" and entity.task_target == building.cell:
				self._finish_worker_order(entity)
		self.engine.buildings.remove(building.cell)
		if self.selected_building == building.cell:
			self.selected_building = None
		return True

	def _update_regeneration(self, dt: float) -> None:
		for entity in self.entities:
			if entity.team_name != "Team 1" or entity.hp >= entity.max_hp:
				continue
			if entity.regeneration_delay_remaining > 0:
				entity.regeneration_delay_remaining = max(
					0.0, entity.regeneration_delay_remaining - dt
				)
				continue
			entity.hp = min(entity.max_hp, entity.hp + 6.0 * dt)

	def _update_workers(self, dt: float) -> None:
		incomplete = [
			building
			for building in self.world.buildings.values()
			if not building.complete
		]
		for worker in self.entities:
			if worker.role != "villager":
				continue
			worker.task_repath_timer = max(0.0, worker.task_repath_timer - dt)
			self.job_system.refresh(worker, self.job_time)
			if worker.task_kind is None and worker.auto_task and worker.worker_job == "build":
				available = [
					building
					for building in incomplete
					if (
						building.team_name == worker.team_name
						and worker.failed_jobs.get(("build", building.cell), 0.0)
						<= self.job_time
						and self.world.is_cell_within_empire_range(
							worker.team_name, building.cell
						)
					)
				]
				if available:
					target = min(
						available,
						key=lambda item: worker.position.distance_squared_to(
							((item.cell[0] + item.width / 2) * TILE_SIZE,
							(item.cell[1] + item.height / 2) * TILE_SIZE)
						),
					)
					worker.task_kind = "build"
					worker.task_target = target.cell
			if worker.task_target is None:
				continue

			if worker.task_kind == "gather":
				node = self.world.resources.get(worker.task_target)
				if node is None:
					worker.job_failure_reason = "target_missing"
					self._finish_worker_order(worker)
					continue
				if worker.position.distance_to(
					((worker.task_target[0] + 0.5) * TILE_SIZE,
					(worker.task_target[1] + 0.5) * TILE_SIZE)
				) > TILE_SIZE * 1.15:
					if not worker.path and worker.task_repath_timer == 0:
						moved = self._move_to_near_cell(
							worker,
							worker.task_target,
							self.entities,
							enforce_empire_range=worker.auto_task,
						)
						if moved:
							worker.task_failure_attempts = 0
						else:
							self._record_worker_path_failure(worker)
						worker.task_repath_timer = 0.5
					continue
				self.job_system.refresh(worker, self.job_time)
				worker.path.clear()
				worker.goal = None
				worker.goal_position = None
				worker.work_cooldown -= dt
				if worker.work_cooldown <= 0:
					node.hp = max(0.0, node.hp - 12.0)
					worker.work_cooldown += 0.65
					if node.hp == 0:
						material = "wood" if node.kind == "tree" else "stone"
						amount = {"small": 18, "large": 38, "ancient": 65}.get(
							node.size, 30
						)
						carried = worker.inventory.add(material, amount)
						if carried < amount:
							self.world.drop_item(worker.task_target, material, amount - carried)
						self.world.remove_prop(worker.task_target)
						for unit in self.entities:
							if (
								unit.task_kind == "gather"
								and unit.task_target == worker.task_target
							):
								if unit is worker and worker.inventory.total:
									self._begin_worker_haul(worker)
								else:
									self._finish_worker_order(unit)
			elif worker.task_kind == "haul":
				building = self.world.buildings.get(worker.task_target)
				if (
					building is None
					or building.team_name != worker.team_name
					or not building.complete
					or building.storage is None
				):
					worker.job_failure_reason = "storage_unavailable"
					self._begin_worker_haul(worker)
					continue
				if not worker.path and worker.task_repath_timer == 0:
					moved = self._move_to_near_cell(
						worker,
						building.cell,
						self.entities,
						building,
						enforce_empire_range=False,
					)
					if moved:
						worker.task_failure_attempts = 0
					else:
						self._record_worker_path_failure(worker)
					worker.task_repath_timer = 0.5
				left = building.cell[0] * TILE_SIZE
				top = building.cell[1] * TILE_SIZE
				right = (building.cell[0] + building.width) * TILE_SIZE
				bottom = (building.cell[1] + building.height) * TILE_SIZE
				dx = max(left - worker.position.x, 0, worker.position.x - right)
				dy = max(top - worker.position.y, 0, worker.position.y - bottom)
				if math.hypot(dx, dy) <= TILE_SIZE * 0.75:
					empire = self.world.empires.get(worker.team_name)
					if empire is None:
						worker.job_failure_reason = "missing_empire"
						continue
					for item, amount in tuple(worker.inventory.items.items()):
						accepted = empire.deposit_inventory(worker.inventory, item, amount)
						if accepted < amount:
							self.world.drop_item(building.cell, item, amount - accepted)
							worker.inventory.remove(item, amount - accepted)
					self._finish_worker_order(worker)
			elif worker.task_kind == "build":
				building = self.world.buildings.get(worker.task_target)
				if building is None or building.team_name != worker.team_name:
					worker.job_failure_reason = "target_missing"
					self._finish_worker_order(worker)
					continue
				if building.complete:
					self._finish_worker_order(worker)
					continue
				if not worker.path and worker.task_repath_timer == 0:
					moved = self._move_to_near_cell(
						worker,
						building.cell,
						self.entities,
						building,
						enforce_empire_range=worker.auto_task,
					)
					if moved:
						worker.task_failure_attempts = 0
					else:
						self._record_worker_path_failure(worker)
					worker.task_repath_timer = 0.5
				left = building.cell[0] * TILE_SIZE
				top = building.cell[1] * TILE_SIZE
				right = (building.cell[0] + building.width) * TILE_SIZE
				bottom = (building.cell[1] + building.height) * TILE_SIZE
				dx = max(left - worker.position.x, 0, worker.position.x - right)
				dy = max(top - worker.position.y, 0, worker.position.y - bottom)
				if math.hypot(dx, dy) <= TILE_SIZE * 0.75:
					worker.path.clear()
					worker.goal = None
					worker.goal_position = None
					building.deliver_reserved_materials()
					empire = self.world.empires.get(worker.team_name)
					for item, required in building.required_materials.items():
						missing = required - building.delivered_materials.get(item, 0)
						if missing <= 0 or empire is None:
							continue
						if empire.spend({item: missing}):
							building.delivered_materials[item] = (
								building.delivered_materials.get(item, 0) + missing
							)
					if not building.materials_ready():
						worker.job_failure_reason = "missing_materials"
						continue
					worker.job_failure_reason = None
					building.progress = min(1.0, building.progress + dt / 8.0)
					building.hp = max(1.0, building.max_hp * building.progress)
					if building.complete:
						building.hp = building.max_hp
						self._finish_worker_order(worker)

	def _launch_arrow(self, archer: Entity, target: Entity | Building) -> None:
		if isinstance(target, Entity):
			target_position = target.position.copy()
		else:
			target_position = pygame.Vector2(
				(target.cell[0] + target.width / 2) * TILE_SIZE,
				(target.cell[1] + target.height / 2) * TILE_SIZE,
			)
		distance = archer.position.distance_to(target_position)
		hits = self.combat_rng.random() < archer.accuracy
		end = target_position.copy()
		if not hits:
			spread = max(18.0, (1.0 - archer.accuracy) * 120.0)
			angle = self.combat_rng.uniform(0.0, math.tau)
			radius = self.combat_rng.uniform(12.0, spread)
			end.x += math.cos(angle) * radius
			end.y += math.sin(angle) * radius
		self.projectiles.append(
			Projectile(
				archer.position.copy(),
				end,
				target,
				archer.attack_damage,
				hits,
				max(0.18, min(1.0, distance / 520.0)),
				max(24.0, min(90.0, distance * 0.18)),
				archer.team_name,
			)
		)

	def _update_combat(self, dt: float) -> None:
		alerted_building_cells = {
			building.cell
			for building in self.world.buildings.values()
			if building.team_name == "Team 1" and building.attack_alert_remaining > 0
		}
		defenders = [
			enemy
			for enemy in self.entities
			if enemy.team_name != "Team 1"
			and enemy.attack_building is not None
			and enemy.attack_building.cell in alerted_building_cells
		]
		for unit in self.entities:
			if (
				unit.role not in ("soldier", "archer")
				and unit.attack_target is None
				and unit.attack_building is None
			):
				continue
			unit.ai_timer = max(0.0, unit.ai_timer - dt)
			unit.combat_repath_timer = max(0.0, unit.combat_repath_timer - dt)
			if unit.team_name == "Team 1" and not unit.attack_order_manual:
				if self.combat_stance == "defensive":
					defense_target = min(
						defenders,
						key=lambda enemy: unit.position.distance_squared_to(enemy.position),
						default=None,
					)
					if unit.attack_target is not defense_target:
						unit.path.clear()
						unit.attack_target = defense_target
				elif unit.attack_target is None and unit.ai_timer == 0:
					unit.attack_target = self.opponent_ai.choose_target(
						unit, self.entities
					)
					unit.ai_timer = 0.75
			building_target = unit.attack_building
			if building_target is not None:
				if (
					building_target.cell not in self.world.buildings
					or building_target.team_name == unit.team_name
				):
					unit.attack_building = None
				else:
					if not unit.path and unit.combat_repath_timer == 0:
						self._move_to_near_cell(
							unit, building_target.cell, self.entities, building_target
						)
						unit.combat_repath_timer = 0.75
					left = building_target.cell[0] * TILE_SIZE
					top = building_target.cell[1] * TILE_SIZE
					right = (building_target.cell[0] + building_target.width) * TILE_SIZE
					bottom = (building_target.cell[1] + building_target.height) * TILE_SIZE
					dx = max(left - unit.position.x, 0, unit.position.x - right)
					dy = max(top - unit.position.y, 0, unit.position.y - bottom)
					building_center = pygame.Vector2(
						(building_target.cell[0] + building_target.width / 2) * TILE_SIZE,
						(building_target.cell[1] + building_target.height / 2) * TILE_SIZE,
					)
					facing = building_center - unit.position
					if facing.length_squared() > 0:
						unit.facing = facing.normalize()
					if math.hypot(dx, dy) <= unit.attack_range:
						unit.path.clear()
						unit.goal = None
						unit.goal_position = None
						unit.attack_cooldown = max(0.0, unit.attack_cooldown - dt)
						if unit.attack_cooldown == 0:
							if unit.role == "archer":
								self._launch_arrow(unit, building_target)
							else:
								building_target.take_damage(
									unit.attack_damage, unit.team_name
								)
								unit.attack_animation_remaining = (
									unit.attack_animation_duration
								)
							unit.attack_cooldown = unit.attack_interval
							if building_target.hp == 0:
								self._destroy_building(building_target)
								for attacker in self.entities:
									if attacker.attack_building is building_target:
										attacker.attack_building = None
					continue

			target = unit.attack_target
			if target not in self.entities or (
				target is not None and target.team_name == unit.team_name
			) or (
				target is not None
				and unit.team_name != "Team 1"
				and not self.opponent_ai.can_engage(
					unit,
					target,
					self.opponent_ai_postures.get(unit.team_name, "develop"),
					self._empire_base_position(unit.team_name),
				)
			):
				unit.attack_target = None
				unit.attack_order_manual = False
				target = None
			if target is None and unit.attack_building is None and unit.ai_timer == 0:
				if unit.team_name != "Team 1" or self.combat_stance == "aggressive":
					posture = self.opponent_ai_postures.get(
						unit.team_name, "develop"
					)
					unit.attack_target = self.opponent_ai.choose_target(
						unit,
						self.entities,
						posture,
						self._empire_base_position(unit.team_name),
					)
					target = unit.attack_target
				unit.ai_timer = 0.75
			if target is None:
				continue
			distance = unit.position.distance_to(target.position)
			if distance <= unit.attack_range:
				unit.path.clear()
				unit.goal = None
				unit.goal_position = None
				unit.attack_cooldown = max(0.0, unit.attack_cooldown - dt)
				if unit.attack_cooldown == 0:
					facing = target.position - unit.position
					if facing.length_squared() > 0:
						unit.facing = facing.normalize()
					if unit.role == "archer":
						self._launch_arrow(unit, target)
					else:
						target.take_damage(unit.attack_damage)
						unit.attack_animation_remaining = (
							unit.attack_animation_duration
						)
					unit.attack_cooldown = unit.attack_interval
			elif not unit.path:
				if unit.combat_repath_timer == 0:
					self._move_into_attack_range(unit, target)
					unit.combat_repath_timer = 0.75

	def _update_patrols(self, dt: float = 0.0) -> None:
		active_teams = {
			unit.team_name for unit in self.entities if unit.patrol_enabled
		}
		if not active_teams:
			return
		zones_by_team = {
			team_name: self.patrol.zones_for(
				self.world,
				team_name,
				self.engine.buildings.by_team(team_name),
			)
			for team_name in active_teams
		}
		for unit in self.entities:
			if unit.patrol_enabled:
				self.patrol.update_unit(
					unit,
					self.world,
					self.entities,
					zones_by_team.get(unit.team_name, ()),
					dt,
				)

	def _toggle_patrol_for_selected(self) -> None:
		units = [
			unit for unit in self.entities
			if unit.selected
			and unit.team_name == "Team 1"
			and unit.role in ("soldier", "archer")
		]
		if not units:
			self.status = "Chọn lính hoặc cung thủ để bật tuần tra."
			return
		enable = not all(unit.patrol_enabled for unit in units)
		zones = self.patrol.zones_for(
			self.world,
			"Team 1",
			self.engine.buildings.by_team("Team 1"),
		)
		if enable and not zones:
			self.status = "Chưa có công trình để xác định vùng tuần tra."
			return
		for unit in units:
			unit.path.clear()
			unit.goal = None
			unit.goal_position = None
			unit.patrol_repath_timer = 0.0
			unit.patrol_enabled = enable
			if enable:
				self.patrol.assign_zone(unit, zones)
			else:
				unit.patrol_zone_index = None
		self.status = (
			f"Đã bật tuần tra cho {len(units)} đơn vị."
			if enable else f"Đã tắt tuần tra cho {len(units)} đơn vị."
		)

	def _remove_dead_entities(self) -> None:
		dead = self.engine.units.remove_dead()
		if not dead:
			return
		for unit in dead:
			self.job_system.release(unit)
		for unit in self.entities:
			if unit.attack_target in dead:
				unit.attack_target = None
		for group_id, members in tuple(self.groups.items()):
			members.difference_update(dead)
			if not members:
				del self.groups[group_id]
		if self.player in dead:
			self.player = next(
				(unit for unit in self.entities if unit.team_name == "Team 1"),
				self.entities[0] if self.entities else None,
			)

	@staticmethod
	def _event_modifiers(event: pygame.event.Event) -> int:
		modifiers = getattr(event, "mod", None)
		return pygame.key.get_mods() if modifiers is None else modifiers

	def _finish_left_gesture(
		self,
		position: tuple[int, int],
		modifiers: int,
	) -> None:
		if self.map_editor_open and self._handle_map_editor_click(position):
			return
		for (job, delta), rect in worker_assignment_buttons(
			self.screen.get_size(), self.hint_font
		).items():
			if rect.collidepoint(position):
				self._adjust_worker_job_quota(job, delta)
				return
		if worker_assignment_panel_rect(
			self.screen.get_size(), self.hint_font
		).collidepoint(position):
			return

		selection_kind = (
			"building"
			if self.selected_building is not None
			else "unit" if any(entity.selected for entity in self.entities) else None
		)
		for action, rect in self.engine.ui.actionbar_rects(
			self.screen,
			selection_kind,
			self.teleport_mode,
			self.formation_mode,
			self._selected_building_kind(),
			{entity.role for entity in self.entities if entity.selected},
			self.combat_stance,
			self.debug_panel_enabled,
		).items():
			if rect.collidepoint(position):
				if action == "build_menu_panel":
					return
				self._run_action(action)
				return
		if self.engine.ui.build_menu_open:
			self.engine.ui.build_menu_open = False

		mini = minimap_rect(self.screen.get_size(), self.world)
		if mini.collidepoint(position):
			fraction = (
				(position[0] - mini.x) / mini.width,
				(position[1] - mini.y) / mini.height,
			)
			self.world.pan_camera_to_fraction(fraction, self.screen.get_size())
			self.status = "Đã di chuyển góc nhìn bằng minimap."
			return
		status_rect, _ = status_panel_layout(
			self.hint_font,
			self.status,
			mini.left - 20,
		)
		if status_rect.collidepoint(position):
			return
		if controls_panel_rect(
			self.screen.get_size(), self.world, self.hint_font
		).collidepoint(position):
			return

		for (role, team_name), rect in self.engine.ui.avatar_buttons.items():
			if not rect.collidepoint(position):
				continue
			if role != "building":
				for entity in self.entities:
					entity.selected = (
						entity.role == role and entity.team_name == team_name
					)
				self.selected_building = None
				self.status = f"Đã chọn {team_name} · {ROLE_LABELS.get(role, role)}."
			return
		if self.engine.ui.selection_panel_rect(self.screen).collidepoint(position):
			return

		start = self.selection_drag_start or position
		drag_rect = pygame.Rect(start, (position[0] - start[0], position[1] - start[1]))
		drag_rect.normalize()
		is_drag = drag_rect.width >= 6 or drag_rect.height >= 6

		if self.building_mode is not None:
			cell = self.world.cell_from_screen(position)
			entity_clicked = any(
				entity.rect.move(
					-round(self.world.camera_x),
					-round(self.world.camera_y),
				).collidepoint(position)
				for entity in self.entities
			)
			if not is_drag and not entity_clicked and self.world.building_at(cell) is None:
				kind = self.building_mode
				self.building_mode = None
				self.world.selected = cell
				empire = self.world.empires["Team 1"]
				if not self.world.is_building_within_empire_range(
					empire.team_name, cell, kind
				):
					self.status = (
						"Không thể xây ngoài phạm vi hoạt động của dân "
						f"({self.world.empire_range_tiles} ô tính từ công trình đã hoàn thành)."
					)
					return
				cost = BUILDING_COSTS[kind]
				if not empire.can_afford(cost):
					self.status = f"Thiếu tài nguyên để xây {BUILDING_TYPES[kind][0]}."
				else:
					placement_error = self.world.building_placement_error(
						cell, kind, self.entities
					)
					if placement_error is not None:
						self.status = {
							"water": "Không thể xây trên mặt nước.",
							"occupied_by_unit": "Không thể xây đè lên đơn vị.",
							"blocked": "Footprint bị chặn bởi địa hình, tài nguyên hoặc công trình.",
						}.get(placement_error, "Không thể xây tại ô này.")
					elif self.engine.buildings.place(
						cell, kind, empire.team_name, completed=False
					) is not None:
						empire.spend(cost)
						building = self.world.buildings[cell]
						building.reserved_materials = dict(cost)
						self.status = (
							f"Đã đặt nền {building.name} {building.width}x{building.height}; "
							"giao dân đến xây."
						)
					else:
						self.status = "Không thể xây tại ô này."
				return
			self.building_mode = None

		if self.teleport_mode:
			self._command_selected(
				self.world.cell_from_screen(position),
				True,
				target_position=(
					position[0] + self.world.camera_x,
					position[1] + self.world.camera_y,
				),
			)
			return

		additive = bool(modifiers & pygame.KMOD_SHIFT)
		if not additive:
			for entity in self.entities:
				entity.selected = False

		if is_drag:
			self.selected_building = None
			for entity in self.entities:
				screen_rect = entity.rect.move(
					-round(self.world.camera_x),
					-round(self.world.camera_y),
				)
				if (
					entity.team_name == "Team 1"
					and drag_rect.colliderect(screen_rect)
				):
					entity.selected = True
		else:
			clicked_cell = self.world.cell_from_screen(position)
			clicked_building = self.world.building_at(clicked_cell)
			if clicked_building is not None:
				for entity in self.entities:
					entity.selected = False
				self.selected_building = clicked_building.cell
				self.teleport_mode = False
				self.status = (
					f"Đã chọn {clicked_building.name} "
					f"{clicked_building.width}x{clicked_building.height}."
				)
				return

			clicked = next(
				(
					entity for entity in reversed(self.entities)
					if entity.rect.move(
						-round(self.world.camera_x),
						-round(self.world.camera_y),
					).collidepoint(position)
				),
				None,
			)
			if clicked is not None:
				if clicked.team_name != "Team 1":
					self.selected_building = None
					self.status = f"Đơn vị thuộc {clicked.team_name}."
					return
				self.selected_building = None
				members = self.groups.get(clicked.squad_id) if clicked.squad_id is not None else None
				if members:
					if additive and all(member.selected for member in members):
						for member in members:
							member.selected = False
					else:
						for member in members:
							member.selected = True
				else:
					clicked.selected = not clicked.selected if additive else True
			else:
				self.selected_building = None
				self.world.selected = self.world.cell_from_screen(position)

		count = sum(entity.selected for entity in self.entities)
		self.status = f"Đã chọn {count} đơn vị."

	def _clear_selection(self) -> None:
		for entity in self.entities:
			entity.selected = False
		self.selected_building = None
		self.teleport_mode = False
		self.building_mode = None
		self.status = "Đã bỏ chọn."

	def _create_group(self) -> None:
		selected = {entity for entity in self.entities if entity.selected}
		if len(selected) < 2:
			self.status = "Chọn ít nhất hai đơn vị để tạo đội."
			return
		for group_id, members in tuple(self.groups.items()):
			members.difference_update(selected)
			if not members:
				del self.groups[group_id]
		group_id = self.next_group_id
		self.next_group_id += 1
		self.groups[group_id] = selected
		for entity in selected:
			entity.squad_id = group_id
		self.status = f"Đã tạo đội {group_id} gồm {len(selected)} đơn vị."

	def _select_group(self) -> None:
		selected = [entity for entity in self.entities if entity.selected]
		group_ids = {entity.squad_id for entity in selected if entity.squad_id is not None}
		if len(selected) != 1 or len(group_ids) != 1:
			self.status = "Chọn một đơn vị thuộc đội trước khi nhấn G."
			return
		group_id = next(iter(group_ids))
		members = self.groups.get(group_id)
		if not members:
			self.status = "Đội này không còn thành viên."
			return
		for entity in self.entities:
			entity.selected = entity in members
		self.selected_building = None
		self.status = f"Đã chọn đội {group_id} ({len(members)} đơn vị)."

	def _ungroup_selected(self) -> None:
		selected = {entity for entity in self.entities if entity.selected}
		if not selected:
			self.status = "Chọn đơn vị cần tách khỏi đội."
			return
		removed = 0
		for entity in selected:
			if entity.squad_id is None:
				continue
			members = self.groups.get(entity.squad_id)
			if members is not None:
				members.discard(entity)
				if not members:
					self.groups.pop(entity.squad_id, None)
			entity.squad_id = None
			removed += 1
		self.status = f"Đã tách {removed} đơn vị khỏi đội." if removed else "Đơn vị đã chọn chưa thuộc đội."

	def _adjust_map_setting(self, setting: str, amount: float) -> None:
		if setting == "trees":
			self.world.tree_density = min(0.35, max(0.0, self.world.tree_density + amount))
		elif setting == "rocks":
			self.world.rock_density = min(0.2, max(0.0, self.world.rock_density + amount))
		elif setting == "river":
			self.world.river_width = min(8.0, max(0.0, self.world.river_width + amount))
		elif setting == "lakes":
			self.world.lake_count = min(12, max(0, self.world.lake_count + int(amount)))

	def _handle_map_editor_click(self, position: tuple[int, int]) -> bool:
		buttons = map_editor_rects(self.screen.get_size(), self.hint_font)
		if not buttons["panel"].collidepoint(position):
			return False
		if buttons["seed_edit"].collidepoint(position):
			self.seed_buffer = str(self.world.seed)
			self.seed_editing = True
			self.status = "Nhập seed dạng số, nhấn Enter để xác nhận."
		elif buttons["close"].collidepoint(position):
			self.map_editor_open = False
			self.seed_editing = False
		elif buttons["generate"].collidepoint(position):
			self._regenerate_map()
		else:
			for setting in ("trees", "rocks", "river", "lakes"):
				if buttons[f"{setting}_minus"].collidepoint(position):
					step = {"trees": -0.01, "rocks": -0.005, "river": -0.5, "lakes": -1}
					self._adjust_map_setting(setting, step[setting])
					break
				if buttons[f"{setting}_plus"].collidepoint(position):
					step = {"trees": 0.01, "rocks": 0.005, "river": 0.5, "lakes": 1}
					self._adjust_map_setting(setting, step[setting])
					break
		return True

	def _regenerate_map(self) -> None:
		try:
			seed = int(self.seed_buffer)
		except ValueError:
			self.status = "Seed phải là số nguyên; bản đồ chưa thay đổi."
			return

		self.world.regenerate(
			seed,
			self.world.tree_density,
			self.world.rock_density,
			self.world.river_width,
			self.world.lake_count,
		)
		self.entities.clear()
		self.groups.clear()
		self.projectiles.clear()
		self.job_system.clear()
		self.job_time = 0.0
		self.opponent_ai_timers.clear()
		self.opponent_ai_postures.clear()
		self.worker_assignment_timer = 0.0
		self.worker_job_quotas = None
		self.combat_rng = random.Random(seed ^ 0xA22E2)
		self.next_group_id = 1
		self.player = self._generate_empires()
		self.seed_buffer = str(seed)
		self.seed_editing = False
		self.selected_building = None
		self.building_mode = None
		self.map_editor_open = False
		self.status = (
			f"Đã tạo bản đồ seed {seed} với {len(self.world.empires)} đế chế."
		)

	def _start_new_game(self, seed: int | None = None) -> None:
		if seed is None:
			seed = random.SystemRandom().randrange(0, 2**31)
		if seed == self.world.seed:
			seed += 1
		self.seed_buffer = str(seed)
		self._regenerate_map()
		self.scene = "game"

	def _selected_building_kind(self) -> str | None:
		if self.selected_building is None:
			return None
		building = self.world.building_at(self.selected_building)
		return None if building is None else building.kind

	def _queue_training(self, building: Building, role: str) -> None:
		if not self.engine.units.can_add():
			self.status = "Đã đạt giới hạn 100 đơn vị."
			return
		empire = self.world.empires.get(building.team_name)
		if empire is None or not empire.is_player:
			self.status = "Chỉ có thể tuyển quân từ công trình của người chơi."
			return
		if not building.complete:
			self.status = f"{building.name} đang được xây."
			return
		if len(building.training_queue) >= 5:
			self.status = f"Hàng đợi {building.name} đã đầy (5 đơn vị)."
			return
		cost = UNIT_COSTS[role]
		if not empire.can_afford(cost):
			self.status = f"Thiếu tài nguyên để tạo {ROLE_LABELS[role].lower()}."
			return
		empire.spend(cost)
		duration = UNIT_TRAINING_SECONDS[role]
		building.training_queue.append(
			TrainingOrder(role, duration, duration)
		)
		self.status = (
			f"{building.name}: đã xếp hàng {ROLE_LABELS[role].lower()} "
			f"({duration:.0f} giây)."
		)

	def _run_action(self, action: str) -> None:
		self.engine.functions.execute(action)

	def _dispatch_action(self, action: str) -> None:
		if action not in (
			"build_menu",
			"build_house",
			"build_barracks",
			"build_archery_range",
			"build_workshop",
		):
			self.engine.ui.build_menu_open = False
		if action == "stop":
			for entity in self.entities:
				if entity.selected:
					entity.path.clear()
					entity.goal = None
					entity.goal_position = None
			self.status = "Đã dừng đơn vị được chọn."
		elif action == "formation":
			formation_names = tuple(FORMATION_TYPES)
			current_index = formation_names.index(self.formation_mode)
			self.formation_mode = formation_names[(current_index + 1) % len(formation_names)]
			self.status = f"Đội hình: {FORMATION_TYPES[self.formation_mode]}."
		elif action == "teleport":
			if not any(entity.selected for entity in self.entities):
				self.status = "Chọn ít nhất một đơn vị trước."
				return
			self.teleport_mode = not self.teleport_mode
			self.status = (
				"Chế độ dịch chuyển: nhấn vị trí đích."
				if self.teleport_mode
				else "Đã tắt chế độ dịch chuyển."
			)
		elif action == "deselect":
			self._clear_selection()
		elif action == "build_menu":
			if not any(
				unit.selected
				and unit.role == "villager"
				and unit.team_name == "Team 1"
				for unit in self.entities
			):
				self.status = "Chọn dân của người chơi để mở danh sách công trình."
				return
			self.engine.ui.build_menu_open = not self.engine.ui.build_menu_open
			self.status = (
				"Đã mở danh sách công trình."
				if self.engine.ui.build_menu_open
				else "Đã đóng danh sách công trình."
			)
		elif action == "info" and self.selected_building is not None:
			building = self.world.building_at(self.selected_building)
			if building is not None:
				health = (
					f", HP {building.hp:.0f}/{building.max_hp:.0f}"
					if building.complete and building.hp < building.max_hp
					else ""
				)
				self.status = (
					f"{building.team_name} · {building.name} "
					f"{building.width}x{building.height}{health} — "
					f"tiến độ {building.progress:.0%}, ô {building.cell}."
				)
		elif action in ("train_worker", "train_soldier", "train_archer"):
			building = (
				None
				if self.selected_building is None
				else self.world.building_at(self.selected_building)
			)
			if building is None:
				self.status = "Hãy chọn công trình trước."
			elif building.team_name != "Team 1":
				self.status = "Không thể điều khiển công trình của đội khác."
			elif action == "train_worker" and building.kind in ("house", "town_center"):
				self._queue_training(building, "villager")
			elif action == "train_soldier" and building.kind == "barracks":
				self._queue_training(building, "soldier")
			elif action == "train_archer" and building.kind == "archery_range":
				self._queue_training(building, "archer")
			else:
				self.status = f"{building.name} không có hành động này."
		elif action in ("craft_planks", "production_mode"):
			building = (
				None
				if self.selected_building is None
				else self.world.building_at(self.selected_building)
			)
			if building is None or building.team_name != "Team 1":
				self.status = "Chọn xưởng của người chơi trước."
			elif building.kind != "workshop" or not building.complete:
				self.status = "Chỉ xưởng hoàn thành mới có thể chế tạo."
			elif action == "craft_planks":
				if self._queue_recipe(building, "planks"):
					self.status = "Đã xếp hàng chế ván."
				else:
					self.status = "Không đủ gỗ hoặc hàng đợi chế tạo không hợp lệ."
			else:
				mode = "repeat" if building.production_queue.mode == "once" else "once"
				building.production_queue.set_mode(mode)
				self.status = (
					"Đã bật chế tạo lặp."
					if mode == "repeat"
					else "Đã tắt chế tạo lặp."
				)
		elif action == "demolish" and self.selected_building is not None:
			cell = self.selected_building
			building = self.world.building_at(cell)
			if building is not None and building.team_name != "Team 1":
				self.status = "Không thể tháo dỡ công trình của đội khác."
			elif building is not None and not building.complete and self._cancel_construction(building):
				self.status = f"Đã hủy công trình {building.name}; vật liệu được hoàn lại."
			elif building is not None and self.engine.buildings.remove(cell) is not None:
				self.selected_building = None
				self.status = f"Đã tháo dỡ {building.name}."
		elif action == "empty":
			self.status = "Chọn một đơn vị hoặc công trình để xem chức năng."
		elif action in (
			"build_house",
			"build_barracks",
			"build_archery_range",
			"build_workshop",
		):
			kind = {
				"build_house": "house",
				"build_barracks": "barracks",
				"build_archery_range": "archery_range",
				"build_workshop": "workshop",
			}[action]
			if not any(
				unit.selected and unit.role == "villager" and unit.team_name == "Team 1"
				for unit in self.entities
			):
				self.status = "Chọn dân của người chơi để xây công trình."
				return
			empire = self.world.empires["Team 1"]
			cost = BUILDING_COSTS[kind]
			if not empire.can_afford(cost):
				resource_names = {"wood": "gỗ", "stone": "đá"}
				missing = [
					f"{resource_names[resource]} "
					f"{amount - empire.resources.get(resource, 0)}"
					for resource, amount in cost.items()
					if empire.resources.get(resource, 0) < amount
				]
				self.status = (
					f"Thiếu {' và '.join(missing)} để xây "
					f"{BUILDING_TYPES[kind][0]}."
				)
				return
			self._select_building_kind(kind)
		elif action == "attack_mode":
			self.combat_stance = (
				"aggressive" if self.combat_stance == "defensive" else "defensive"
			)
			self.status = (
				"Lính chủ động: tự tấn công khi thấy địch."
				if self.combat_stance == "aggressive"
				else "Lính phòng thủ: chỉ đánh theo lệnh hoặc bảo vệ công trình."
			)
		elif action == "patrol":
			self._toggle_patrol_for_selected()
		elif action == "debug":
			self.debug_panel_enabled = not self.debug_panel_enabled
			self.status = (
				"Đã bật bảng debug."
				if self.debug_panel_enabled
				else "Đã tắt bảng debug."
			)
		elif action in ("only_villagers", "only_soldiers"):
			role = "villager" if action == "only_villagers" else "soldier"
			self.selected_building = None
			for unit in self.entities:
				unit.selected = unit.team_name == "Team 1" and unit.role == role
			count = sum(unit.selected for unit in self.entities)
			self.status = (
				f"Đã chọn {count} dân."
				if role == "villager"
				else f"Đã chọn {count} lính."
			)

	def _select_building_kind(self, kind: str | None) -> None:
		self.building_mode = kind
		self.engine.ui.build_menu_open = False
		if kind is None:
			self.status = "Đã hủy chế độ xây."
			return
		self.teleport_mode = False
		self.selected_building = None
		name, _, (width, height) = BUILDING_TYPES[kind]
		self.status = f"Chế độ xây: {name} {width}x{height} — nhấn ô đất trống."

	def _handle_event(self, event: pygame.event.Event) -> None:
		if event.type == pygame.QUIT:
			self.running = False
		elif event.type == pygame.VIDEORESIZE:
			self.width, self.height = max(640, event.w), max(480, event.h)
			self.screen = pygame.display.set_mode((self.width, self.height), pygame.NOFRAME)
		elif event.type == pygame.KEYDOWN and self.scene == "game":
			if event.key == pygame.K_F7:
				self.map_editor_open = not self.map_editor_open
				self.seed_editing = False
				self.seed_buffer = str(self.world.seed)
				self.status = "Đã mở chỉnh bản đồ." if self.map_editor_open else "Đã đóng chỉnh bản đồ."
			elif self.seed_editing:
				if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
					try:
						int(self.seed_buffer)
					except ValueError:
						self.status = "Seed phải là số nguyên."
					else:
						self.seed_editing = False
						self.status = "Đã nhận seed; nhấn Tạo lại bản đồ để áp dụng."
				elif event.key == pygame.K_BACKSPACE:
					self.seed_buffer = self.seed_buffer[:-1]
				elif event.key == pygame.K_ESCAPE:
					self.seed_editing = False
				elif event.unicode.isdecimal() and len(self.seed_buffer) < 20:
					self.seed_buffer += event.unicode
				elif event.unicode == "-" and not self.seed_buffer:
					self.seed_buffer = "-"
			elif event.key == pygame.K_ESCAPE:
				if self.building_mode is not None:
					self._select_building_kind(None)
				elif self.teleport_mode:
					self.teleport_mode = False
					self.status = "Đã hủy chế độ dịch chuyển."
				elif self.map_editor_open:
					self.map_editor_open = False
				else:
					self.scene = "menu"
			elif event.key == pygame.K_F3:
				self.debug_panel_enabled = not self.debug_panel_enabled
				self.status = "Đã bật bảng debug." if self.debug_panel_enabled else "Đã tắt bảng debug."
			elif event.key == pygame.K_F4:
				self.debug_grid_enabled = not self.debug_grid_enabled
				self.status = "Lưới debug: bật." if self.debug_grid_enabled else "Lưới debug: tắt."
			elif event.key == pygame.K_F5:
				self.debug_paths_enabled = not self.debug_paths_enabled
				self.status = "Đường đi debug: bật." if self.debug_paths_enabled else "Đường đi debug: tắt."
			elif event.key == pygame.K_F6:
				self.debug_hitboxes_enabled = not self.debug_hitboxes_enabled
				self.status = "Hitbox debug: bật." if self.debug_hitboxes_enabled else "Hitbox debug: tắt."
			elif event.key == pygame.K_F8:
				self.debug_inspector_enabled = not self.debug_inspector_enabled
				self.status = "Inspect ô: bật." if self.debug_inspector_enabled else "Inspect ô: tắt."
			elif event.key == pygame.K_F9:
				self.world.camera_manual = not self.world.camera_manual
				self.status = (
					"Camera đã khóa tại góc nhìn hiện tại."
					if self.world.camera_manual
					else "Camera sẽ theo người chơi."
				)
			elif event.key == pygame.K_v:
				self.combat_stance = (
					"aggressive"
					if self.combat_stance == "defensive"
					else "defensive"
				)
				self.status = (
					"Lính chủ động: tự tấn công khi thấy địch."
					if self.combat_stance == "aggressive"
					else "Lính phòng thủ: chỉ đánh theo lệnh hoặc bảo vệ công trình."
				)
			elif event.key == pygame.K_h:
				self._select_building_kind("house")
			elif event.key == pygame.K_b:
				self._select_building_kind("barracks")
			elif event.key == pygame.K_r:
				self._select_building_kind("archery_range")
			elif event.key == pygame.K_m:
				self._run_action("teleport")
			elif event.key == pygame.K_SPACE:
				self._run_action("stop")
			elif event.key == pygame.K_g:
				modifiers = self._event_modifiers(event)
				if modifiers & pygame.KMOD_CTRL and modifiers & pygame.KMOD_SHIFT:
					self._ungroup_selected()
				elif modifiers & pygame.KMOD_CTRL:
					self._create_group()
				else:
					self._select_group()
			elif event.key in (
				pygame.K_1,
				pygame.K_2,
				pygame.K_3,
				pygame.K_4,
				pygame.K_5,
			):
				formation_modes = tuple(FORMATION_TYPES)
				self.formation_mode = formation_modes[event.key - pygame.K_1]
				self.status = f"Đội hình: {FORMATION_TYPES[self.formation_mode]}."
		elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
			self.running = False
		elif self.scene == "menu" and event.type == pygame.MOUSEBUTTONDOWN:
			if event.button == 1:
				if draw_button(
					self.screen, self.font, "Bắt đầu",
					(self.width // 2, self.height * 42 // 100), event.pos,
				):
					self._start_new_game()
				elif draw_button(
					self.screen, self.font, "Thoát",
					(self.width // 2, self.height * 42 // 100 + 58), event.pos,
				):
					self.running = False
		elif self.scene == "game" and event.type == pygame.MOUSEBUTTONDOWN:
			if event.button == 1:
				self.selection_drag_start = event.pos
				self.selection_drag_end = event.pos
			elif event.button == 3:
				self.order_drag_start = event.pos
				self.order_drag_end = event.pos
				self.order_drag_world_start = (
					event.pos[0] + self.world.camera_x,
					event.pos[1] + self.world.camera_y,
				)
		elif self.scene == "game" and event.type == pygame.MOUSEMOTION:
			if self.selection_drag_start is not None:
				self.selection_drag_end = event.pos
			if self.order_drag_start is not None:
				self.order_drag_end = event.pos
		elif self.scene == "game" and event.type == pygame.MOUSEBUTTONUP:
			if event.button == 1 and self.selection_drag_start is not None:
				self._finish_left_gesture(event.pos, self._event_modifiers(event))
				self.selection_drag_start = None
				self.selection_drag_end = None
			elif (
				event.button == 3
				and self.order_drag_start is not None
				and self.order_drag_world_start is not None
			):
				end = event.pos
				facing = (end[0] - self.order_drag_start[0], end[1] - self.order_drag_start[1])
				if max(abs(facing[0]), abs(facing[1])) < 6:
					selection_kind = (
						"building"
						if self.selected_building is not None
						else "unit" if any(unit.selected for unit in self.entities) else None
					)
					ui_rects = list(
						self.engine.ui.actionbar_rects(
							self.screen,
							selection_kind,
							self.teleport_mode,
							self.formation_mode,
							self._selected_building_kind(),
							{unit.role for unit in self.entities if unit.selected},
							self.combat_stance,
							self.debug_panel_enabled,
						).values()
					)
					cell = self.world.cell_from_screen(end)
					unit_clicked = any(
						unit.rect.move(
							-round(self.world.camera_x),
							-round(self.world.camera_y),
						).collidepoint(end)
						for unit in self.entities
					)
					clicked_ui = (
						minimap_rect(self.screen.get_size(), self.world).collidepoint(end)
						or status_panel_layout(
							self.hint_font,
							self.status,
							minimap_rect(self.screen.get_size(), self.world).left - 20,
						)[0].collidepoint(end)
						or controls_panel_rect(
							self.screen.get_size(), self.world, self.hint_font
						).collidepoint(end)
						or worker_assignment_panel_rect(
							self.screen.get_size(), self.hint_font
						).collidepoint(end)
						or self.engine.ui.selection_panel_rect(self.screen).collidepoint(end)
						or any(rect.collidepoint(end) for rect in ui_rects)
					)
					world_position = (
						end[0] + self.world.camera_x,
						end[1] + self.world.camera_y,
					)
					context_ordered = (
						not clicked_ui
						and self.building_mode is None
						and self._issue_context_order(cell, world_position)
					)
					if (
						clicked_ui
						or self.building_mode is not None
						or not any(unit.selected for unit in self.entities)
					):
						self._clear_selection()
					elif context_ordered:
						pass
					elif unit_clicked:
						self._clear_selection()
					else:
						self._command_selected(
							cell,
							False,
							target_position=world_position,
						)
				else:
					self._command_selected(
						self.world.cell_at(self.order_drag_world_start),
						bool(self._event_modifiers(event) & pygame.KMOD_SHIFT),
						facing,
						self.order_drag_world_start,
					)
				self.order_drag_start = None
				self.order_drag_end = None
				self.order_drag_world_start = None

	def _draw_game(self) -> None:
		self.screen.fill(self.background)
		draw_world(self.screen, self.world, self.tiles)
		draw_props(
			self.screen,
			self.world,
			self.tiles,
			(self.world.camera_x, self.world.camera_y),
		)
		draw_buildings(
			self.screen,
			self.world.buildings,
			(self.world.camera_x, self.world.camera_y),
			self.small_font,
			self.selected_building,
			self.tiles.building_sprites,
			self.hint_font,
		)
		if self.building_mode is not None:
			_, color, (width, height) = BUILDING_TYPES[self.building_mode]
			cell = self.world.cell_from_screen(pygame.mouse.get_pos())
			valid = (
				self.world.is_building_within_empire_range(
					"Team 1", cell, self.building_mode
				)
				and self.world.building_placement_error(
					cell, self.building_mode, self.entities
				) is None
			)
			rect = pygame.Rect(
				round(cell[0] * TILE_SIZE - self.world.camera_x),
				round(cell[1] * TILE_SIZE - self.world.camera_y),
				width * TILE_SIZE,
				height * TILE_SIZE,
			)
			preview = pygame.Surface(rect.size, pygame.SRCALPHA)
			preview.fill((*color, 72))
			pygame.draw.rect(
				preview,
				(45, 205, 95) if valid else (225, 65, 65),
				preview.get_rect(),
				3,
			)
			self.screen.blit(preview, rect)
		camera = (self.world.camera_x, self.world.camera_y)
		viewport = self.screen.get_rect()
		for entity in self.entities:
			screen_rect = entity.rect.move(-round(camera[0]), -round(camera[1]))
			if not viewport.colliderect(screen_rect.inflate(180, 90)):
				continue
			draw_entity(
				self.screen,
				entity,
				camera,
				self.tiles.entity_animations.get(entity.sprite_key),
				self.hint_font,
			)
		for projectile in self.projectiles:
			draw_projectile(
				self.screen,
				projectile,
				(self.world.camera_x, self.world.camera_y),
			)
		if self.selection_drag_start is not None and self.selection_drag_end is not None:
			draw_drag_box(self.screen, self.selection_drag_start, self.selection_drag_end)
		if self.order_drag_start is not None and self.order_drag_end is not None:
			if self.order_drag_world_start is not None:
				destination = (
					round(self.order_drag_world_start[0] - self.world.camera_x),
					round(self.order_drag_world_start[1] - self.world.camera_y),
				)
				draw_order_preview(self.screen, destination, self.order_drag_end)
		patrol_zones = None
		if self.debug_panel_enabled:
			patrol_zones = {
				team_name: self.patrol.zones_for(
					self.world,
					team_name,
					self.engine.buildings.by_team(team_name),
				)
				for team_name in self.world.empires
			}
		draw_debug_visuals(
			self.screen,
			self.world,
			self.entities,
			camera,
			self.hint_font,
			self.debug_grid_enabled,
			self.debug_paths_enabled,
			self.debug_hitboxes_enabled,
			patrol_zones,
		)
		selected_building = (
			None
			if self.selected_building is None
			else self.world.building_at(self.selected_building)
		)
		self.engine.ui.draw_bottom_hud(
			self.screen,
			self.entities,
			selected_building,
			self.tiles.entity_animations,
			self.tiles.building_sprites,
			self.teleport_mode,
			self.formation_mode,
			self.combat_stance,
			self.debug_panel_enabled,
			self.world.empires["Team 1"].resources,
			self.tiles.actionbar_icons,
		)
		mini = draw_minimap(self.screen, self.world, self.screen.get_size(), self.entities)
		active_workers, queued_workers = self._worker_assignment_counts()
		draw_worker_assignment_panel(
			self.screen,
			self.hint_font,
			active_workers,
			queued_workers,
			self.worker_job_quotas,
			self._worker_queue_preview(),
		)
		draw_controls_panel(
			self.screen, self.world, self.hint_font, self.combat_stance
		)
		status_rect = draw_status_panel(self.screen, self.hint_font, self.status, mini.left - 20)
		if self.debug_panel_enabled:
			posture_labels = {
				"develop": "Phát triển",
				"defend": "Phòng thủ",
				"attack": "Tấn công",
			}
			debug_lines = [
				f"TPS: {self.ticks_per_second} | FPS: {self.clock.get_fps():.0f} "
				f"| Unit: {len(self.entities)}",
				f"Đang chọn: {sum(unit.selected for unit in self.entities)}",
				f"Camera: ({self.world.camera_x:.0f}, {self.world.camera_y:.0f})",
				f"Ô: {self.world.selected} | Đội hình: {self.formation_mode}",
				f"Grid F4: {self.debug_grid_enabled} | Paths F5: {self.debug_paths_enabled}",
				f"Hitbox F6: {self.debug_hitboxes_enabled}",
			]
			for team_name, empire in self.world.empires.items():
				if empire.is_player:
					continue
				team_units = [
					unit for unit in self.entities if unit.team_name == team_name
				]
				workers = [unit for unit in team_units if unit.role == "villager"]
				military = [
					unit for unit in team_units if unit.role in ("soldier", "archer")
				]
				job_counts = {
					job: sum(unit.worker_job == job for unit in workers)
					for job in ("wood", "stone", "build")
				}
				posture = self.opponent_ai_postures.get(team_name, "develop")
				active_attacks = sum(
					unit.attack_target is not None or unit.attack_building is not None
					for unit in military
				)
				active_patrols = sum(unit.patrol_enabled for unit in military)
				debug_lines.append(
					f"{team_name}: {posture_labels[posture]} | dân {len(workers)} "
					f"(gỗ{job_counts['wood']}/đá{job_counts['stone']}/xây{job_counts['build']}) "
					f"| quân {len(military)} | đánh {active_attacks} | tuần tra {active_patrols}"
				)
			draw_debug_panel(
				self.screen,
				self.hint_font,
				tuple(debug_lines),
				status_rect.bottom + 6,
			)
		if self.map_editor_open:
			draw_map_editor(
				self.screen,
				self.hint_font,
				self.world,
				self.seed_buffer,
				self.seed_editing,
			)
		if self.debug_inspector_enabled:
			draw_cell_inspector(
				self.screen,
				self.world,
				self.entities,
				(self.world.camera_x, self.world.camera_y),
				pygame.mouse.get_pos(),
				self.hint_font,
			)

	def _scroll_camera_by_keys(self, dt: float) -> bool:
		if self.seed_editing:
			return False
		keys = pygame.key.get_pressed()
		direction = pygame.Vector2(
			int(keys[pygame.K_d]) - int(keys[pygame.K_a]),
			int(keys[pygame.K_s]) - int(keys[pygame.K_w]),
		)
		if direction.length_squared() == 0:
			return False
		direction = direction.normalize() * 600 * dt
		moved = self.world.scroll_camera(
			(direction.x, direction.y),
			self.screen.get_size(),
		)
		if moved:
			self.world.camera_manual = True
		return moved

	def _scroll_camera_at_cursor(
		self,
		dt: float,
		position: tuple[int, int] | None = None,
	) -> bool:
		mouse_x, mouse_y = pygame.mouse.get_pos() if position is None else position
		width, height = self.screen.get_size()
		if not self.screen.get_rect().collidepoint((mouse_x, mouse_y)):
			return False
		selection_kind = (
			"building"
			if self.selected_building is not None
			else "unit" if any(entity.selected for entity in self.entities) else None
		)
		ui_rects = list(
			self.engine.ui.actionbar_rects(
				self.screen,
				selection_kind,
				self.teleport_mode,
				self.formation_mode,
				self._selected_building_kind(),
				{unit.role for unit in self.entities if unit.selected},
				self.combat_stance,
				self.debug_panel_enabled,
			).values()
		)
		ui_rects.append(self.engine.ui.selection_panel_rect(self.screen))
		ui_rects.append(
			controls_panel_rect(self.screen.get_size(), self.world, self.hint_font)
		)
		ui_rects.append(
			worker_assignment_panel_rect(self.screen.get_size(), self.hint_font)
		)
		mini = minimap_rect(self.screen.get_size(), self.world)
		ui_rects.append(mini)
		ui_rects.append(
			status_panel_layout(self.hint_font, self.status, mini.left - 20)[0]
		)
		if any(
			rect.collidepoint((mouse_x, mouse_y))
			for rect in ui_rects
		):
			return False

		edge = 24
		direction = pygame.Vector2(
			int(mouse_x >= width - edge) - int(mouse_x < edge),
			int(mouse_y >= height - edge) - int(mouse_y < edge),
		)
		if direction.length_squared() == 0:
			return False
		direction = direction.normalize() * 480 * dt
		moved = self.world.scroll_camera(
			(direction.x, direction.y),
			self.screen.get_size(),
		)
		if moved:
			self.world.camera_manual = True
		return moved

	def run(self) -> None:
		while self.running:
			real_dt = self.clock.tick(60) / 1000.0
			for event in pygame.event.get():
				self._handle_event(event)

			if self.scene == "menu":
				draw_menu(
					self.screen,
					self.font,
					self.hint_font,
					self.background,
					pygame.mouse.get_pos(),
				)
			else:
				input_dt = min(real_dt, 0.05)
				self._scroll_camera_by_keys(input_dt)
				self._scroll_camera_at_cursor(input_dt)
				timing = self.simulation_clock.advance(real_dt)
				for _ in range(timing.simulation_steps):
					self.engine.update(
						self.simulation_clock.step_seconds,
						self._simulate_tick,
					)
				if not self.world.camera_manual and self.player is not None:
					self.world.update_camera(self.player, self.screen.get_size())
				self._draw_game()
			pygame.display.flip()
		pygame.quit()