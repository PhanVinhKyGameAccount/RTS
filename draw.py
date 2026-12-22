"""Rendering helpers for the world, entities, and menu."""

import math
from collections.abc import Mapping
from collections import OrderedDict
from functools import lru_cache

import pygame

from api import Building, Entity, Projectile, WorldMap
from data import (
	BUILDING_COSTS,
	COLORS,
	FORMATION_TYPES,
	ROLE_LABELS,
	TILE_SIZE,
	TILE_TYPES,
)
from loadprob import TileSet
from script_patrol import PatrolZone

TEXT_COLOR = (0, 0, 0)
PANEL_COLOR = (238, 242, 247)
_MINIMAP_TERRAIN_CACHE: OrderedDict[
	tuple[int, tuple[int, int]], pygame.Surface
] = OrderedDict()
_MINIMAP_TERRAIN_CACHE_LIMIT = 8
_BUILD_MENU_ACTIONS = {
	"build_house": "house",
	"build_barracks": "barracks",
	"build_archery_range": "archery_range",
	"build_workshop": "workshop",
}
_BUILDING_LABELS = {
	"house": "Nhà",
	"barracks": "Trại lính",
	"archery_range": "Trại cung",
	"workshop": "Xưởng",
}
_RESOURCE_LABELS = {"wood": "G", "stone": "Đ"}


@lru_cache(maxsize=32)
def _translucent_panel(
	size: tuple[int, int],
	color: tuple[int, int, int],
	alpha: int,
	radius: int,
) -> pygame.Surface:
	panel = pygame.Surface(size, pygame.SRCALPHA)
	pygame.draw.rect(panel, (*color, alpha), panel.get_rect(), border_radius=radius)
	return panel


def _draw_translucent_panel(
	surface: pygame.Surface,
	rect: pygame.Rect,
	alpha: int = 210,
	radius: int = 5,
) -> None:
	surface.blit(
		_translucent_panel(rect.size, PANEL_COLOR, alpha, radius),
		rect.topleft,
	)


@lru_cache(maxsize=1024)
def _render_text(
	font: pygame.font.Font,
	text: str,
	color: tuple[int, int, int] = TEXT_COLOR,
) -> pygame.Surface:
	return font.render(text, True, color)


@lru_cache(maxsize=256)
def _scaled_sprite(
	sprite: pygame.Surface,
	size: tuple[int, int],
) -> pygame.Surface:
	return pygame.transform.scale(sprite, size)


def draw_world(surface: pygame.Surface, world: WorldMap, tiles: TileSet) -> None:
	width, height = surface.get_size()
	camera_x = int(world.camera_x)
	camera_y = int(world.camera_y)
	start_x = camera_x // TILE_SIZE
	start_y = camera_y // TILE_SIZE
	offset_x = -(camera_x % TILE_SIZE)
	offset_y = -(camera_y % TILE_SIZE)
	columns = (width - offset_x + TILE_SIZE - 1) // TILE_SIZE
	rows = (height - offset_y + TILE_SIZE - 1) // TILE_SIZE

	map_width = max(map(len, world.rows))
	chunk_size = tiles.terrain_chunk_size
	first_chunk_x = max(0, start_x // chunk_size)
	first_chunk_y = max(0, start_y // chunk_size)
	last_chunk_x = min((map_width - 1) // chunk_size, (start_x + columns - 1) // chunk_size)
	last_chunk_y = min(
		(len(world.rows) - 1) // chunk_size,
		(start_y + rows - 1) // chunk_size,
	)
	tiles.retain_visible_terrain_chunks(
		world.render_revision,
		(first_chunk_x, first_chunk_y, last_chunk_x, last_chunk_y),
	)
	for chunk_y in range(first_chunk_y, last_chunk_y + 1):
		for chunk_x in range(first_chunk_x, last_chunk_x + 1):
			chunk = tiles.terrain_chunk(world, chunk_x, chunk_y)
			surface.blit(
				chunk,
				(
					chunk_x * chunk_size * TILE_SIZE - camera_x,
					chunk_y * chunk_size * TILE_SIZE - camera_y,
				),
			)

	selected_x, selected_y = world.selected
	selection_rect = pygame.Rect(
		selected_x * TILE_SIZE - world.camera_x,
		selected_y * TILE_SIZE - world.camera_y,
		TILE_SIZE,
		TILE_SIZE,
	)
	if surface.get_rect().colliderect(selection_rect):
		pygame.draw.rect(surface, (245, 230, 80), selection_rect, 2)


def draw_props(
	surface: pygame.Surface,
	world: WorldMap,
	tiles: TileSet,
	camera: tuple[float, float],
) -> None:
	viewport = surface.get_rect()
	map_width = max(map(len, world.rows))
	start_x = max(0, math.floor(camera[0] / TILE_SIZE) - 2)
	start_y = max(0, math.floor(camera[1] / TILE_SIZE) - 2)
	end_x = min(map_width, math.ceil((camera[0] + viewport.width) / TILE_SIZE) + 2)
	end_y = min(
		len(world.rows),
		math.ceil((camera[1] + viewport.height) / TILE_SIZE) + 2,
	)
	tree_sizes = {"small": "small_tree", "large": "large_tree", "ancient": "ancient_tree"}
	for y in range(start_y, end_y):
		row_end = min(end_x, len(world.rows[y]))
		for x in range(start_x, row_end):
			kind = world.props.get((x, y))
			if kind is None:
				continue
			resource = world.resources.get((x, y))
			size_key = (
				tree_sizes.get(resource.size, "tree")
				if kind == "tree" and resource is not None
				else kind
			)
			image_variants = tiles.props.get(size_key, tiles.props.get(kind, ()))
			if not image_variants:
				continue
			image = image_variants[(x * 31 + y * 17 + world.seed) % len(image_variants)]
			size = image.get_size()
			position = (
				round((x + 0.5) * TILE_SIZE - size[0] / 2 - camera[0]),
				round((y + 1) * TILE_SIZE - size[1] - camera[1]),
			)
			if viewport.colliderect(image.get_rect(topleft=position)):
				surface.blit(image, position)
				if resource is not None and resource.hp < resource.max_hp:
					_draw_health_bar(
						surface,
						pygame.Rect(position[0], position[1], size[0], size[1]),
						resource.hp,
						resource.max_hp,
					)


def draw_entity(
	surface: pygame.Surface,
	entity: Entity,
	camera: tuple[float, float],
	sprites: Mapping[str, tuple[pygame.Surface, ...]] | None = None,
	label_font: pygame.font.Font | None = None,
) -> None:
	rect = entity.rect.move(-round(camera[0]), -round(camera[1]))
	if not surface.get_rect().colliderect(rect.inflate(180, 90)):
		return
	frames = ()
	if sprites is not None:
		animation = "run" if entity.moving and entity.path else "idle"
		frames = sprites.get(animation, ())
	sprite = frames[(pygame.time.get_ticks() // 160) % len(frames)] if frames else None
	if sprite is None:
		pygame.draw.rect(surface, entity.color, rect, border_radius=5)
	else:
		surface.blit(_scaled_sprite(sprite, rect.size), rect.topleft)
	if entity.selected:
		pygame.draw.rect(surface, (255, 245, 120), rect.inflate(6, 6), 2)
	if label_font is not None:
		team_label = f"{entity.team_name} · {ROLE_LABELS.get(entity.role, entity.role)}"
		if entity.squad_id is not None:
			team_label += f" - Đội {entity.squad_id}"
		_draw_team_label(surface, label_font, team_label, rect.centerx, rect.top - 3)
	if entity.hp < entity.max_hp:
		_draw_health_bar(surface, rect, entity.hp, entity.max_hp)
	if entity.attack_animation_remaining > 0 and entity.role == "soldier":
		_draw_attack_arc(surface, entity, rect)
	if entity.path:
		if entity.goal_position is None:
			goal = entity.path[-1]
			goal_position = ((goal[0] + 0.5) * TILE_SIZE, (goal[1] + 0.5) * TILE_SIZE)
		else:
			goal_position = entity.goal_position
		target = (round(goal_position[0] - camera[0]), round(goal_position[1] - camera[1]))
		pygame.draw.circle(surface, (255, 245, 120), target, 8, 2)


def draw_cell_inspector(
	surface: pygame.Surface,
	world: WorldMap,
	entities: list[Entity],
	camera: tuple[float, float],
	mouse: tuple[int, int],
	font: pygame.font.Font,
) -> pygame.Rect | None:
	cell = world.cell_from_screen(mouse)
	x, y = cell
	if y < 0 or y >= len(world.rows) or x < 0 or x >= len(world.rows[y]):
		return None

	terrain = {
		"0": "Đất",
		"1": "Cỏ",
		"2": "Cát",
		"3": "Nước",
	}.get(world.rows[y][x], "Không rõ")
	lines = [f"Ô {cell}", f"Nền: {terrain}"]
	prop = world.props.get(cell)
	if prop is not None:
		lines.append(f"Đặt trên nền: {'Cây' if prop == 'tree' else 'Đá'}")
	building = world.building_at(cell)
	if building is not None:
		state = "hoàn thành" if building.complete else f"xây {building.progress:.0%}"
		lines.append(
			f"Công trình: {building.name} ({building.team_name}) - {state}"
		)
		if building.complete and building.hp < building.max_hp:
			lines.append(f"HP: {building.hp:.0f}/{building.max_hp:.0f}")
		if building.training_queue:
			order = building.training_queue[0]
			lines.append(
				f"Đang tạo: {ROLE_LABELS.get(order.role, order.role)} "
				f"{order.remaining_seconds:.1f}s"
			)
	for entity in entities:
		if world.cell_at(entity.position) == cell:
			role = ROLE_LABELS.get(entity.role, entity.role)
			lines.append(f"Đơn vị: {role} ({entity.team_name})")
			if entity.hp < entity.max_hp:
				lines.append(f"HP: {entity.hp:.0f}/{entity.max_hp:.0f}")
	if prop is not None:
		resource = world.resources.get(cell)
		if resource is not None:
			size_label = {"small": "cây nhỏ", "large": "cây lớn", "ancient": "cổ thụ"}
			name = size_label.get(resource.size, "đá" if prop == "rock" else "cây")
			lines.append(name)
			if resource.hp < resource.max_hp:
				lines.append(f"HP: {resource.hp:.0f}/{resource.max_hp:.0f}")

	rendered = [_render_text(font, line) for line in lines]
	width = max(label.get_width() for label in rendered) + 16
	height = len(rendered) * font.get_linesize() + 10
	rect = pygame.Rect(mouse[0] + 14, mouse[1] + 14, width, height)
	rect.clamp_ip(surface.get_rect().inflate(-8, -8))
	_draw_translucent_panel(surface, rect, alpha=210, radius=4)
	pygame.draw.rect(surface, (70, 85, 100), rect, 1, border_radius=4)
	for index, label in enumerate(rendered):
		surface.blit(label, (rect.x + 8, rect.y + 5 + index * font.get_linesize()))
	return rect


def _draw_team_label(
	surface: pygame.Surface,
	font: pygame.font.Font,
	team_name: str,
	center_x: int,
	bottom: int,
) -> None:
	label = _render_text(font, team_name, (255, 255, 255))
	rect = label.get_rect(midbottom=(center_x, bottom)).inflate(8, 4)
	pygame.draw.rect(surface, (35, 40, 48), rect, border_radius=3)
	surface.blit(label, label.get_rect(center=rect.center))


def _draw_health_bar(
	surface: pygame.Surface,
	rect: pygame.Rect,
	hp: float,
	max_hp: float,
) -> None:
	width = max(20, min(rect.width, 72))
	bar = pygame.Rect(rect.centerx - width // 2, rect.top - 7, width, 4)
	pygame.draw.rect(surface, (40, 35, 35), bar)
	fill = bar.copy()
	fill.width = round(bar.width * max(0.0, min(1.0, hp / max_hp)))
	pygame.draw.rect(surface, (70, 205, 90), fill)


def _draw_progress_bar(
	surface: pygame.Surface,
	rect: pygame.Rect,
	progress: float,
	color: tuple[int, int, int],
) -> None:
	bar = pygame.Rect(rect.left, rect.bottom - 5, rect.width, 5)
	pygame.draw.rect(surface, (35, 35, 40), bar)
	fill = bar.copy()
	fill.width = round(bar.width * max(0.0, min(1.0, progress)))
	pygame.draw.rect(surface, color, fill)


def _draw_attack_arc(
	surface: pygame.Surface,
	entity: Entity,
	rect: pygame.Rect,
) -> None:
	progress = 1.0 - entity.attack_animation_remaining / entity.attack_animation_duration
	center_angle = math.atan2(entity.facing.y, entity.facing.x)
	sweep_start = center_angle - 0.9 + progress * 0.35
	sweep_end = center_angle + 0.9 + progress * 0.35
	arc_rect = rect.inflate(26, 26)
	pygame.draw.arc(
		surface,
		(255, 225, 125),
		arc_rect,
		sweep_start,
		sweep_end,
		3,
	)


def draw_projectile(
	surface: pygame.Surface,
	projectile: Projectile,
	camera: tuple[float, float],
) -> None:
	def screen_position(position: pygame.Vector2) -> tuple[int, int]:
		return round(position.x - camera[0]), round(position.y - camera[1])

	trajectory = [
		screen_position(projectile.position_at(index / 18))
		for index in range(19)
	]
	pygame.draw.lines(surface, (198, 180, 118), False, trajectory, 1)

	position = projectile.position_at()
	progress = projectile.progress
	tangent = projectile.position_at(min(1.0, progress + 0.02)) - projectile.position_at(
		max(0.0, progress - 0.02)
	)
	if tangent.length_squared() == 0:
		tangent = projectile.end - projectile.start
	if tangent.length_squared() == 0:
		tangent = pygame.Vector2(1, 0)
	direction = tangent.normalize()
	perpendicular = pygame.Vector2(-direction.y, direction.x)
	tip = screen_position(position)
	rear = position - direction * 11
	shaft_end = screen_position(rear)
	pygame.draw.line(surface, (112, 78, 42), shaft_end, tip, 3)
	wing = rear - direction * 3
	pygame.draw.line(
		surface, (225, 215, 185), tip, screen_position(wing + perpendicular * 4), 2
	)
	pygame.draw.line(
		surface, (225, 215, 185), tip, screen_position(wing - perpendicular * 4), 2
	)


def map_editor_rects(
	surface_size: tuple[int, int],
	font: pygame.font.Font,
) -> dict[str, pygame.Rect]:
	panel_width = min(390, surface_size[0] - 20)
	panel = pygame.Rect(10, 86, panel_width, 250)
	row_height = font.get_linesize() + 10
	buttons: dict[str, pygame.Rect] = {"panel": panel}
	for index, key in enumerate(("seed", "trees", "rocks", "river", "lakes")):
		y = panel.y + 38 + index * row_height
		if key == "seed":
			buttons["seed_edit"] = pygame.Rect(panel.right - 120, y, 108, row_height - 2)
			continue
		buttons[f"{key}_minus"] = pygame.Rect(panel.right - 78, y, 30, row_height - 2)
		buttons[f"{key}_plus"] = pygame.Rect(panel.right - 42, y, 30, row_height - 2)
	buttons["generate"] = pygame.Rect(panel.x + 12, panel.bottom - 42, 180, 32)
	buttons["close"] = pygame.Rect(panel.right - 100, panel.bottom - 42, 88, 32)
	return buttons


def draw_map_editor(
	surface: pygame.Surface,
	font: pygame.font.Font,
	world: WorldMap,
	seed_buffer: str,
	seed_editing: bool,
) -> dict[str, pygame.Rect]:
	buttons = map_editor_rects(surface.get_size(), font)
	panel = buttons["panel"]
	pygame.draw.rect(surface, PANEL_COLOR, panel, border_radius=6)
	pygame.draw.rect(surface, (70, 85, 100), panel, 1, border_radius=6)
	title = _render_text(font, "Tạo bản đồ (F7)")
	surface.blit(title, (panel.x + 12, panel.y + 8))

	rows = (
		("Seed", seed_buffer if seed_editing else str(world.seed), "seed_edit"),
		("Cây", f"{world.tree_density:.3f}", "trees"),
		("Đá", f"{world.rock_density:.3f}", "rocks"),
		("Độ rộng sông", f"{world.river_width:.1f}", "river"),
		("Số hồ", str(world.lake_count), "lakes"),
	)
	row_height = font.get_linesize() + 10
	for index, (label_text, value, key) in enumerate(rows):
		y = panel.y + 38 + index * row_height
		label = _render_text(font, label_text)
		surface.blit(label, (panel.x + 12, y + 2))
		if key == "seed_edit":
			rect = buttons[key]
			pygame.draw.rect(surface, (255, 255, 255), rect, border_radius=3)
			pygame.draw.rect(surface, (90, 100, 115), rect, 1, border_radius=3)
			value_label = _render_text(font, value + ("|" if seed_editing else ""))
			surface.blit(value_label, value_label.get_rect(center=rect.center))
		else:
			value_label = _render_text(font, value)
			surface.blit(value_label, value_label.get_rect(midright=(panel.right - 86, y + 12)))
			for action, symbol in (("minus", "-"), ("plus", "+")):
				rect = buttons[f"{key}_{action}"]
				pygame.draw.rect(surface, (215, 222, 232), rect, border_radius=3)
				pygame.draw.rect(surface, (90, 100, 115), rect, 1, border_radius=3)
				label = _render_text(font, symbol)
				surface.blit(label, label.get_rect(center=rect.center))

	for key, label_text in (("generate", "Tạo lại bản đồ"), ("close", "Đóng")):
		rect = buttons[key]
		pygame.draw.rect(surface, (215, 222, 232), rect, border_radius=4)
		pygame.draw.rect(surface, (90, 100, 115), rect, 1, border_radius=4)
		label = _render_text(font, label_text)
		surface.blit(label, label.get_rect(center=rect.center))
	return buttons


def draw_button(
	surface: pygame.Surface,
	font: pygame.font.Font,
	text: str,
	center: tuple[int, int],
	mouse: tuple[int, int],
) -> bool:
	label = _render_text(font, text)
	rect = label.get_rect(center=center).inflate(46, 22)
	hovered = rect.collidepoint(mouse)
	pygame.draw.rect(
		surface,
		(190, 210, 235) if hovered else (215, 222, 232),
		rect,
		border_radius=8,
	)
	pygame.draw.rect(surface, (90, 100, 115), rect, 1, border_radius=8)
	surface.blit(label, label.get_rect(center=center))
	return hovered


def _building_menu_layout(
	surface_size: tuple[int, int],
	anchor: pygame.Rect,
	actionbar_top: int,
) -> tuple[dict[str, pygame.Rect], pygame.Rect]:
	card_width = 108
	card_height = 104
	gap = 6
	margin = 6
	menu_width = len(_BUILD_MENU_ACTIONS) * card_width + (
		len(_BUILD_MENU_ACTIONS) - 1
	) * gap
	left = min(
		max(margin, anchor.centerx - menu_width // 2),
		surface_size[0] - menu_width - margin,
	)
	top = max(margin, actionbar_top - card_height - margin * 2)
	options = {
		action: pygame.Rect(
			left + index * (card_width + gap),
			top + margin,
			card_width,
			card_height,
		)
		for index, action in enumerate(_BUILD_MENU_ACTIONS)
	}
	panel = pygame.Rect(
		left,
		top,
		menu_width,
		card_height + margin * 2,
	)
	return options, panel


def actionbar_rects(
	surface: pygame.Surface,
	font: pygame.font.Font,
	selection_kind: str | None,
	teleport_mode: bool,
	formation_mode: str,
	building_kind: str | None = None,
	selected_roles: set[str] | None = None,
	combat_stance: str = "defensive",
	debug_enabled: bool = False,
	build_menu_open: bool = False,
) -> dict[str, pygame.Rect]:
	if selection_kind == "unit":
		actions = [
			("stop", "[Space] Dừng"),
			("formation", f"[1-5] {FORMATION_TYPES[formation_mode]}"),
			("teleport", "[M] Dịch chuyển: " + ("Bật" if teleport_mode else "Tắt")),
			("deselect", "Bỏ chọn"),
		]
		roles = selected_roles or set()
		if "villager" in roles:
			actions.append(("build_menu", "Xây công trình"))
		if roles.intersection({"soldier", "archer"}):
			actions.extend(
				(
					(
						"attack_mode",
						"Chế độ: " + ("Chủ động" if combat_stance == "aggressive" else "Phòng thủ"),
					),
					("patrol", "Tuần tra khu vực"),
				)
			)
	elif selection_kind == "building":
		special_actions = {
			"house": ("train_worker", "Tạo dân"),
			"town_center": ("train_worker", "Tạo dân"),
			"barracks": ("train_soldier", "Tuyển lính"),
			"archery_range": ("train_archer", "Tuyển cung thủ"),
		}
		actions = [("info", "Thông tin")]
		if building_kind == "workshop":
			actions.extend(
				(
					("craft_planks", "Chế ván"),
					("production_mode", "Chế độ lặp"),
				)
			)
		elif building_kind in special_actions:
			actions.append(special_actions[building_kind])
		actions.append(("demolish", "Tháo dỡ"))
	else:
		actions = [("empty", "Chọn đơn vị hoặc công trình")]
	actions.extend(
		(
			("only_villagers", "Chọn dân"),
			("only_soldiers", "Chọn lính"),
		)
	)
	actions.append(("debug", "Debug: " + ("Bật" if debug_enabled else "Tắt")))

	buttons: dict[str, pygame.Rect] = {}
	x, y = 10, surface.get_height() - 44
	max_right = surface.get_width() - 10
	for action, label_text in actions:
		label = _render_text(font, label_text)
		button_width = min(max(100, label.get_width() + 40), max_right - 10)
		if x + button_width > max_right and x > 10:
			x = 10
			y -= 42
		rect = pygame.Rect(x, y, button_width, 36)
		buttons[action] = rect
		x += rect.width + 8
	if build_menu_open and "build_menu" in buttons:
		option_buttons, panel = _building_menu_layout(
			surface.get_size(),
			buttons["build_menu"],
			min(rect.top for rect in buttons.values()),
		)
		buttons.update(option_buttons)
		buttons["build_menu_panel"] = panel
	return buttons


def _draw_building_menu(
	surface: pygame.Surface,
	font: pygame.font.Font,
	buttons: dict[str, pygame.Rect],
	resources: Mapping[str, int],
	building_sprites: Mapping[tuple[str, str], pygame.Surface | None],
) -> None:
	panel = buttons.get("build_menu_panel")
	if panel is None:
		return
	_draw_translucent_panel(surface, panel, alpha=235, radius=7)
	for action, kind in _BUILD_MENU_ACTIONS.items():
		rect = buttons[action]
		cost = BUILDING_COSTS[kind]
		affordable = all(
			resources.get(resource, 0) >= amount
			for resource, amount in cost.items()
		)
		state_color = (35, 185, 90) if affordable else (220, 65, 65)
		pygame.draw.rect(
			surface,
			(*state_color, 55),
			rect,
			border_radius=5,
		)
		pygame.draw.rect(surface, state_color, rect, 2, border_radius=5)

		sprite = building_sprites.get(("Team1", kind))
		if sprite is not None:
			scale = min(36 / sprite.get_width(), 30 / sprite.get_height())
			size = (
				max(1, round(sprite.get_width() * scale)),
				max(1, round(sprite.get_height() * scale)),
			)
			thumbnail = _scaled_sprite(sprite, size).copy()
			tint = pygame.Surface(size, pygame.SRCALPHA)
			tint.fill((*state_color, 120))
			thumbnail.blit(tint, (0, 0))
			thumbnail.set_alpha(round(255 * 0.3))
			surface.blit(
				thumbnail,
				thumbnail.get_rect(center=(rect.centerx, rect.y + 19)),
			)
		else:
			pygame.draw.rect(
				surface,
				(*state_color, 90),
				pygame.Rect(rect.centerx - 12, rect.y + 8, 24, 22),
			)

		title = _render_text(font, _BUILDING_LABELS[kind])
		surface.blit(title, title.get_rect(midtop=(rect.centerx, rect.y + 34)))
		cost_text = " ".join(
			f"{_RESOURCE_LABELS[resource]}{amount}"
			for resource, amount in cost.items()
		)
		cost_label = _render_text(font, cost_text, (45, 50, 58))
		surface.blit(cost_label, cost_label.get_rect(midtop=(rect.centerx, rect.y + 54)))
		status = _render_text(
			font,
			"Đủ" if affordable else "Thiếu",
			state_color,
		)
		surface.blit(status, status.get_rect(midtop=(rect.centerx, rect.y + 74)))


def draw_actionbar(
	surface: pygame.Surface,
	font: pygame.font.Font,
	selection_kind: str | None,
	teleport_mode: bool,
	formation_mode: str,
	building_kind: str | None = None,
	selected_roles: set[str] | None = None,
	combat_stance: str = "defensive",
	debug_enabled: bool = False,
	build_menu_open: bool = False,
	resources: Mapping[str, int] | None = None,
	building_sprites: Mapping[tuple[str, str], pygame.Surface | None] | None = None,
	actionbar_icons: Mapping[str, pygame.Surface | None] | None = None,
) -> dict[str, pygame.Rect]:
	buttons = actionbar_rects(
		surface,
		font,
		selection_kind,
		teleport_mode,
		formation_mode,
		building_kind,
		selected_roles,
		combat_stance,
		debug_enabled,
		build_menu_open,
	)
	labels = {
		"stop": "[Space] Dừng",
		"formation": f"[1-5] {FORMATION_TYPES[formation_mode]}",
		"teleport": "[M] Dịch chuyển: " + ("Bật" if teleport_mode else "Tắt"),
		"deselect": "Bỏ chọn",
		"info": "Thông tin",
		"demolish": "Tháo dỡ",
		"empty": "Chọn đơn vị hoặc công trình",
		"train_worker": "Tạo dân",
		"train_soldier": "Tuyển lính",
		"train_archer": "Tuyển cung thủ",
		"build_menu": "Xây công trình",
		"build_house": "Xây nhà",
		"build_barracks": "Xây trại lính",
		"build_archery_range": "Xây trại cung",
		"build_workshop": "Xây xưởng",
		"craft_planks": "Chế ván",
		"production_mode": "Chế độ lặp",
		"attack_mode": "Chế độ: " + ("Chủ động" if combat_stance == "aggressive" else "Phòng thủ"),
		"patrol": "Tuần tra khu vực",
		"only_villagers": "Chọn dân",
		"only_soldiers": "Chọn lính",
		"debug": "Debug: " + ("Bật" if debug_enabled else "Tắt"),
	}
	if build_menu_open:
		_draw_building_menu(
			surface,
			font,
			buttons,
			resources or {},
			building_sprites or {},
		)
	for action, rect in buttons.items():
		if action == "build_menu_panel" or action in _BUILD_MENU_ACTIONS:
			continue
		_draw_translucent_panel(surface, rect, alpha=215, radius=5)
		pygame.draw.rect(surface, (90, 100, 115), rect, 1, border_radius=5)
		label = _render_text(font, labels[action])
		icon = None if actionbar_icons is None else actionbar_icons.get(action)
		if icon is None:
			surface.blit(label, label.get_rect(center=rect.center))
		else:
			scale = min(22 / icon.get_width(), 22 / icon.get_height())
			size = (
				max(1, round(icon.get_width() * scale)),
				max(1, round(icon.get_height() * scale)),
			)
			image = _scaled_sprite(icon, size)
			surface.blit(image, image.get_rect(midleft=(rect.x + 7, rect.centery)))
			surface.blit(label, label.get_rect(midleft=(rect.x + 35, rect.centery)))
	return buttons


def minimap_rect(
	surface_size: tuple[int, int],
	world: WorldMap,
) -> pygame.Rect:
	map_width = max(map(len, world.rows))
	map_height = len(world.rows)
	scale = min(190 / map_width, 150 / map_height)
	width = max(1, round(map_width * scale))
	height = max(1, round(map_height * scale))
	return pygame.Rect(surface_size[0] - width - 12, 52, width, height)


def controls_panel_rect(
	surface_size: tuple[int, int],
	world: WorldMap,
	font: pygame.font.Font,
) -> pygame.Rect:
	width = min(250, surface_size[0] - 20)
	lines = 16
	height = lines * font.get_linesize() + 16
	minimap = minimap_rect(surface_size, world)
	x = surface_size[0] - width - 12
	y = minimap.bottom + 8
	if y + height > surface_size[1] - 104:
		y = max(10, surface_size[1] - 104 - height)
	return pygame.Rect(x, y, width, height)


def draw_controls_panel(
	surface: pygame.Surface,
	world: WorldMap,
	font: pygame.font.Font,
	combat_stance: str = "defensive",
) -> pygame.Rect:
	rect = controls_panel_rect(surface.get_size(), world, font)
	player_empire = next(
		(empire for empire in world.empires.values() if empire.is_player),
		None,
	)
	economy = (
		"Kho G0 D0 T0"
		if player_empire is None
		else (
			f"Kho G{player_empire.resources['wood']} "
			f"D{player_empire.resources['stone']} "
			f"T{player_empire.resources['food']}"
		)
	)
	lines = (
		"Trái: chọn nhóm",
		"Phải nền: di chuyển",
		"Phải cây/đá: dân khai thác",
		"Phải công trình dở: dân xây",
		"Phải quân địch: tấn công",
		"1-5: chọn đội hình",
		"Ctrl+G / G / Ctrl+Shift+G: đội",
		"WASD: cuộn bản đồ",
		"F9: khóa/mở camera theo người chơi",
		f"V: lính {'chủ động' if combat_stance == 'aggressive' else 'phòng thủ'} | Actionbar: tuần tra",
		"F7: chỉnh map | F8: xem ô dưới chuột",
		"Chọn dân: xây từ Actionbar | H/B/R nhanh | M dịch chuyển",
		"F3 stats | F4 lưới | F5 đường | F6 hitbox",
		f"{economy} | Địch {max(0, len(world.empires) - 1)}",
		f"Ô chọn: {world.selected} | Seed: {world.seed}",
	)
	pygame.draw.rect(surface, PANEL_COLOR, rect, border_radius=5)
	pygame.draw.rect(surface, (90, 100, 115), rect, 1, border_radius=5)
	for index, text in enumerate(lines):
		label = _render_text(font, text)
		surface.blit(label, (rect.x + 8, rect.y + 6 + index * font.get_linesize()))
	return rect


def worker_assignment_panel_rect(surface_size: tuple[int, int], font: pygame.font.Font) -> pygame.Rect:
	width = min(310, surface_size[0] - 20)
	height = font.get_linesize() * 6 + 20
	return pygame.Rect(10, 82, width, height)


def worker_assignment_buttons(
	surface_size: tuple[int, int],
	font: pygame.font.Font,
) -> dict[tuple[str, int], pygame.Rect]:
	panel = worker_assignment_panel_rect(surface_size, font)
	buttons: dict[tuple[str, int], pygame.Rect] = {}
	row_height = font.get_linesize() + 2
	for index, job in enumerate(("wood", "stone", "build")):
		y = panel.y + font.get_linesize() + 8 + index * row_height
		buttons[(job, -1)] = pygame.Rect(panel.right - 62, y, 24, row_height - 1)
		buttons[(job, 1)] = pygame.Rect(panel.right - 32, y, 24, row_height - 1)
	return buttons


def draw_worker_assignment_panel(
	surface: pygame.Surface,
	font: pygame.font.Font,
	active_counts: dict[str, int],
	queued_counts: dict[str, int],
	quotas: dict[str, int] | None,
	queue_preview: str = "",
) -> dict[tuple[str, int], pygame.Rect]:
	panel = worker_assignment_panel_rect(surface.get_size(), font)
	pygame.draw.rect(surface, PANEL_COLOR, panel, border_radius=5)
	pygame.draw.rect(surface, (90, 100, 115), panel, 1, border_radius=5)
	title = "Phân công dân (mặc định: chia đều)"
	label = _render_text(font, title)
	surface.blit(label, (panel.x + 8, panel.y + 4))

	names = {"wood": "Gỗ", "stone": "Đá", "build": "Xây"}
	buttons = worker_assignment_buttons(surface.get_size(), font)
	for job, name in names.items():
		count = active_counts.get(job, 0)
		waiting = queued_counts.get(job, 0)
		quota = "" if quotas is None else f" / mức {quotas.get(job, 0)}"
		row_y = buttons[(job, -1)].y
		text = _render_text(font, f"{name}: {count} +{waiting}{quota}")
		surface.blit(text, (panel.x + 8, row_y + 1))
		for delta, symbol in ((-1, "-"), (1, "+")):
			rect = buttons[(job, delta)]
			pygame.draw.rect(surface, (215, 222, 232), rect, border_radius=3)
			pygame.draw.rect(surface, (90, 100, 115), rect, 1, border_radius=3)
			label = _render_text(font, symbol)
			surface.blit(label, label.get_rect(center=rect.center))
	queue_text = _render_text(
		font, f"Hàng đợi: {queue_preview or 'chọn một dân để xem'}"
	)
	surface.blit(
		queue_text,
		(panel.x + 8, panel.bottom - font.get_linesize() - 4),
	)
	return buttons


def status_panel_layout(
	font: pygame.font.Font,
	text: str,
	max_width: int,
) -> tuple[pygame.Rect, list[str]]:
	max_text_width = max(120, max_width - 16)
	lines: list[str] = []
	current = ""
	for word in text.split():
		candidate = f"{current} {word}".strip()
		if current and font.size(candidate)[0] > max_text_width:
			lines.append(current)
			current = word
		else:
			current = candidate
	if current:
		lines.append(current)

	rendered = [_render_text(font, line) for line in lines]
	width = min(max_width, max((line.get_width() for line in rendered), default=0) + 16)
	height = len(rendered) * font.get_linesize() + 12
	return pygame.Rect(10, 10, width, height), lines


def _minimap_terrain(world: WorldMap, size: tuple[int, int]) -> pygame.Surface:
	key = (world.render_revision, size)
	cached = _MINIMAP_TERRAIN_CACHE.get(key)
	if cached is not None:
		_MINIMAP_TERRAIN_CACHE.move_to_end(key)
		return cached

	map_width = max(map(len, world.rows))
	map_height = len(world.rows)
	map_image = pygame.Surface((map_width, map_height))
	for y, row in enumerate(world.rows):
		for x, tile in enumerate(row):
			map_image.set_at((x, y), COLORS[TILE_TYPES.get(tile, "dirt")])
	scaled = pygame.transform.scale(map_image, size)
	_MINIMAP_TERRAIN_CACHE[key] = scaled
	if len(_MINIMAP_TERRAIN_CACHE) > _MINIMAP_TERRAIN_CACHE_LIMIT:
		_MINIMAP_TERRAIN_CACHE.popitem(last=False)
	return scaled


def draw_status_panel(
	surface: pygame.Surface,
	font: pygame.font.Font,
	text: str,
	max_width: int,
) -> pygame.Rect:
	rect, lines = status_panel_layout(font, text, max_width)
	pygame.draw.rect(surface, PANEL_COLOR, rect, border_radius=4)
	for index, line in enumerate(lines):
		label = _render_text(font, line)
		surface.blit(label, (rect.x + 8, rect.y + 6 + index * font.get_linesize()))
	return rect


def draw_debug_visuals(
	surface: pygame.Surface,
	world: WorldMap,
	entities: list[Entity],
	camera: tuple[float, float],
	font: pygame.font.Font,
	show_grid: bool,
	show_paths: bool,
	show_hitboxes: bool,
	patrol_zones: Mapping[str, tuple[PatrolZone, ...]] | None = None,
) -> None:
	if show_grid:
		overlay = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
		start_x = int(camera[0]) // TILE_SIZE
		start_y = int(camera[1]) // TILE_SIZE
		end_x = math.ceil((camera[0] + surface.get_width()) / TILE_SIZE)
		end_y = math.ceil((camera[1] + surface.get_height()) / TILE_SIZE)
		for y in range(start_y, min(end_y, len(world.rows))):
			for x in range(start_x, min(end_x, len(world.rows[y]))):
				rect = pygame.Rect(
					round(x * TILE_SIZE - camera[0]),
					round(y * TILE_SIZE - camera[1]),
					TILE_SIZE,
					TILE_SIZE,
				)
				if not math.isfinite(world.terrain_cost((x, y))):
					pygame.draw.rect(overlay, (235, 55, 55, 60), rect)
				pygame.draw.rect(overlay, (20, 20, 20, 75), rect, 1)
		surface.blit(overlay, (0, 0))

	if show_paths:
		for entity in entities:
			if not entity.path:
				continue
			points = [
				(
					round(entity.position.x - camera[0]),
					round(entity.position.y - camera[1]),
				)
			]
			for cell in entity.path[:-1]:
				points.append(
					(
						round((cell[0] + 0.5) * TILE_SIZE - camera[0]),
						round((cell[1] + 0.5) * TILE_SIZE - camera[1]),
					)
				)
			if entity.goal_position is not None:
				points.append(
					(
						round(entity.goal_position.x - camera[0]),
						round(entity.goal_position.y - camera[1]),
					)
				)
			if len(points) > 1:
				pygame.draw.lines(surface, (255, 245, 70), False, points, 2)

	if patrol_zones:
		for team_name, zones in patrol_zones.items():
			empire = world.empires.get(team_name)
			color = (100, 170, 255) if empire is None else empire.color
			for index, zone in enumerate(zones, start=1):
				center = (
					round(zone.center[0] * TILE_SIZE - camera[0]),
					round(zone.center[1] * TILE_SIZE - camera[1]),
				)
				radius = round(zone.radius * TILE_SIZE)
				rect = pygame.Rect(
					center[0] - radius,
					center[1] - radius,
					radius * 2,
					radius * 2,
				)
				pygame.draw.ellipse(surface, color, rect, 2)
				for waypoint_index, cell in enumerate(zone.waypoints, start=1):
					point = (
						round((cell[0] + 0.5) * TILE_SIZE - camera[0]),
						round((cell[1] + 0.5) * TILE_SIZE - camera[1]),
					)
					pygame.draw.circle(surface, (255, 240, 100), point, 6, 2)
					pygame.draw.circle(
						surface,
						(255, 255, 255),
						point,
						2,
					)
					label = _render_text(font, f"{team_name} Z{index}.{waypoint_index}")
					surface.blit(label, (point[0] + 7, point[1] - label.get_height()))
		for entity in entities:
			if not entity.patrol_enabled or entity.goal_position is None:
				continue
			start = (
				round(entity.position.x - camera[0]),
				round(entity.position.y - camera[1]),
			)
			end = (
				round(entity.goal_position.x - camera[0]),
				round(entity.goal_position.y - camera[1]),
			)
			pygame.draw.line(surface, (255, 240, 100), start, end, 2)
			pygame.draw.circle(surface, (255, 240, 100), end, 8, 2)

	if show_hitboxes:
		for index, entity in enumerate(entities):
			rect = entity.rect.move(-round(camera[0]), -round(camera[1]))
			pygame.draw.rect(surface, (245, 40, 220), rect, 1)
			label = _render_text(
				font,
				f"U{index} {world.cell_at(entity.position)}",
				(255, 255, 255),
			)
			surface.blit(label, (rect.x, rect.y - label.get_height()))
		for building in world.buildings.values():
			rect = pygame.Rect(
				round(building.cell[0] * TILE_SIZE - camera[0]),
				round(building.cell[1] * TILE_SIZE - camera[1]),
				building.width * TILE_SIZE,
				building.height * TILE_SIZE,
			)
			pygame.draw.rect(surface, (255, 100, 30), rect, 2)


def draw_debug_panel(
	surface: pygame.Surface,
	font: pygame.font.Font,
	lines: tuple[str, ...],
	top: int,
) -> pygame.Rect:
	rendered = [_render_text(font, line) for line in lines]
	width = max((line.get_width() for line in rendered), default=0) + 16
	height = len(rendered) * font.get_linesize() + 12
	rect = pygame.Rect(10, top, min(width, surface.get_width() - 20), height)
	_draw_translucent_panel(surface, rect, alpha=205, radius=4)
	pygame.draw.rect(surface, (90, 100, 115), rect, 1, border_radius=4)
	for index, label in enumerate(rendered):
		surface.blit(label, (rect.x + 8, rect.y + 6 + index * font.get_linesize()))
	return rect


def draw_minimap(
	surface: pygame.Surface,
	world: WorldMap,
	viewport: tuple[int, int],
	entities: list[Entity],
) -> pygame.Rect:
	rect = minimap_rect(surface.get_size(), world)
	map_width = max(map(len, world.rows))
	map_height = len(world.rows)
	pygame.draw.rect(surface, PANEL_COLOR, rect.inflate(6, 6))
	surface.blit(_minimap_terrain(world, rect.size), rect)

	for building in world.buildings.values():
		building_rect = pygame.Rect(
			rect.x + round(building.cell[0] / map_width * rect.width),
			rect.y + round(building.cell[1] / map_height * rect.height),
			max(1, round(building.width / map_width * rect.width)),
			max(1, round(building.height / map_height * rect.height)),
		)
		pygame.draw.rect(surface, (95, 55, 45), building_rect)
	for entity in entities:
		cell_x, cell_y = world.cell_at(entity.position)
		if 0 <= cell_x < map_width and 0 <= cell_y < map_height:
			point = (
				rect.x + min(rect.width - 1, round((cell_x + 0.5) / map_width * rect.width)),
				rect.y + min(rect.height - 1, round((cell_y + 0.5) / map_height * rect.height)),
			)
			surface.set_at(point, entity.color)

	pygame.draw.rect(surface, TEXT_COLOR, rect, 1)

	map_pixel_width = map_width * TILE_SIZE
	map_pixel_height = map_height * TILE_SIZE
	view = pygame.Rect(
		rect.x + round(world.camera_x / map_pixel_width * rect.width),
		rect.y + round(world.camera_y / map_pixel_height * rect.height),
		max(2, round(viewport[0] / map_pixel_width * rect.width)),
		max(2, round(viewport[1] / map_pixel_height * rect.height)),
	)
	view.clamp_ip(rect)
	pygame.draw.rect(surface, (255, 255, 255), view, 2)
	pygame.draw.rect(surface, TEXT_COLOR, view, 1)
	return rect


def draw_buildings(
	surface: pygame.Surface,
	buildings: dict[tuple[int, int], Building],
	camera: tuple[float, float],
	font: pygame.font.Font,
	selected_cell: tuple[int, int] | None = None,
	sprites: Mapping[tuple[str, str], pygame.Surface | None] | None = None,
	label_font: pygame.font.Font | None = None,
) -> None:
	for building in buildings.values():
		x = round(building.cell[0] * TILE_SIZE - camera[0])
		y = round(building.cell[1] * TILE_SIZE - camera[1])
		width = building.width * TILE_SIZE
		height = building.height * TILE_SIZE
		if not surface.get_rect().colliderect(
			pygame.Rect(x, y, width, height).inflate(180, 60)
		):
			continue
		rect = pygame.Rect(x + 5, y + 10, width - 10, height - 14)
		sprite = None
		if sprites is not None:
			team_key = building.team_name.replace(" ", "")
			sprite = sprites.get((team_key, building.kind))
		if sprite is not None:
			surface.blit(_scaled_sprite(sprite, rect.size), rect.topleft)
		else:
			pygame.draw.rect(surface, building.color, rect)
			pygame.draw.rect(surface, (45, 38, 35), rect, 2)
			if building.kind == "archery_range":
				pygame.draw.rect(
					surface,
					(95, 95, 105),
					pygame.Rect(x + width // 3, y + 5, width // 3, 14),
				)
			else:
				pygame.draw.polygon(
					surface,
					(105, 58, 45),
					((x + 4, y + 13), (x + width // 2, y + 1), (x + width - 4, y + 13)),
				)
		name = building.name
		if not building.complete:
			name += f" ({building.progress:.0%})"
		label = _render_text(font, name)
		label_rect = label.get_rect(midbottom=(x + width // 2, y - 2))
		background = label_rect.inflate(6, 4)
		pygame.draw.rect(surface, PANEL_COLOR, background, border_radius=3)
		surface.blit(label, label_rect)
		if not building.complete:
			_draw_progress_bar(surface, rect, building.progress, (235, 190, 75))
		elif building.hp < building.max_hp:
			_draw_health_bar(surface, rect, building.hp, building.max_hp)
		if building.training_queue:
			_draw_progress_bar(
				surface,
				rect,
				building.training_queue[0].progress,
				(95, 175, 235),
			)
		if label_font is not None:
			_draw_team_label(
				surface,
				label_font,
				f"{building.team_name} · {building.name}",
				x + width // 2,
				background.top - 2,
			)
		if building.cell == selected_cell:
			pygame.draw.rect(surface, (255, 220, 30), pygame.Rect(x, y, width, height), 3)


def draw_drag_box(
	surface: pygame.Surface,
	start: tuple[int, int],
	end: tuple[int, int],
) -> None:
	rect = pygame.Rect(start, (end[0] - start[0], end[1] - start[1]))
	rect.normalize()
	rect.width = max(1, rect.width)
	rect.height = max(1, rect.height)
	overlay = pygame.Surface(rect.size, pygame.SRCALPHA)
	overlay.fill((70, 150, 255, 45))
	surface.blit(overlay, rect.topleft)
	pygame.draw.rect(surface, (110, 190, 255), rect, 1)


def draw_order_preview(
	surface: pygame.Surface,
	destination: tuple[int, int],
	direction_end: tuple[int, int],
) -> None:
	delta_x = (direction_end[0] - destination[0]) / 2
	delta_y = (direction_end[1] - destination[1]) / 2
	start = (round(destination[0] - delta_x), round(destination[1] - delta_y))
	end = (round(destination[0] + delta_x), round(destination[1] + delta_y))
	pygame.draw.line(surface, (255, 230, 100), start, end, 2)
	pygame.draw.circle(surface, (255, 230, 100), destination, 7, 2)


def draw_menu(
	surface: pygame.Surface,
	font: pygame.font.Font,
	small_font: pygame.font.Font,
	background: tuple[int, int, int],
	mouse: tuple[int, int],
) -> None:
	width, height = surface.get_size()
	surface.fill(background)
	surface.fill(PANEL_COLOR)
	title = _render_text(font, "Tile World")
	surface.blit(title, title.get_rect(center=(width // 2, height // 4)))
	draw_button(surface, font, "Bắt đầu", (width // 2, height * 42 // 100), mouse)
	draw_button(surface, font, "Thoát", (width // 2, height * 42 // 100 + 58), mouse)
	instructions = (
		"Kéo trái: chọn nhóm | Shift + click: thêm/bớt đơn vị",
		"Click đơn vị trong đội: chọn cả đội | WASD: cuộn bản đồ",
		"Phải nền: di chuyển | Phải cây/đá: khai thác | Phải công trình dở: xây",
		"Phải quân địch: tấn công | Kéo phải: xoay đội hình",
		"V: đổi lính phòng thủ/chủ động | Dân: lệnh mới nối vào hàng đợi",
		"Đội hình: 1 Thẳng | 2 Hộp đặc | 3 Hộp rỗng | 4 Mũi tên | 5 Cột",
		"Ctrl+G: tạo đội | G: chọn đội | Ctrl+Shift+G: tách đội",
		"F7: chỉnh seed, mật độ cây/đá và sông/hồ | F8: inspect ô dưới chuột",
		"M: dịch chuyển rồi click | Shift + kéo phải: dịch chuyển nhóm | Space: dừng",
		"Chọn dân để mở Actionbar xây nhà, trại lính, trại cung thủ",
		"Đưa dân đến nền nhà để hoàn tất | Doanh trại tuyển lính | Trại cung tuyển cung thủ",
		"Seed tạo bản đồ và vị trí các đế chế; đội khác bắt đầu cách xa người chơi",
		"F3: stats | F4: lưới | F5: đường đi | F6: hitbox",
		"ESC: hủy / menu / thoát | Minimap: click pan | rê sát mép: cuộn map",
		"Thanh dưới: avatar theo vai trò và số lượng | Actionbar: chức năng theo chọn",
	)
	wrapped: list[str] = []
	max_width = max(120, width - 40)
	for text in instructions:
		current = ""
		for word in text.split():
			candidate = f"{current} {word}".strip()
			if current and small_font.size(candidate)[0] > max_width:
				wrapped.append(current)
				current = word
			else:
				current = candidate
		if current:
			wrapped.append(current)
	line_spacing = small_font.get_linesize()
	start_y = max(
		height * 60 // 100,
		height - len(wrapped) * line_spacing - 8,
	)
	for index, text in enumerate(wrapped):
		label = _render_text(small_font, text)
		surface.blit(label, label.get_rect(center=(width // 2, start_y + index * line_spacing)))


def selection_panel_rect(surface_size: tuple[int, int]) -> pygame.Rect:
	height = min(200, surface_size[1] - 20)
	return pygame.Rect(10, surface_size[1] - height - 8, surface_size[0] - 20, height)


def selected_avatar_groups(
	entities: list[Entity],
) -> dict[tuple[str, str], list[Entity]]:
	groups: dict[tuple[str, str], list[Entity]] = {}
	for entity in entities:
		if entity.selected:
			groups.setdefault((entity.role, entity.team_name), []).append(entity)
	return groups


def draw_selection_panel(
	surface: pygame.Surface,
	entities: list[Entity],
	building: Building | None,
	entity_animations: Mapping[str, dict[str, tuple[pygame.Surface, ...]]],
	building_sprites: Mapping[tuple[str, str], pygame.Surface | None],
	title_font: pygame.font.Font,
	label_font: pygame.font.Font,
) -> dict[tuple[str, str], pygame.Rect]:
	panel = selection_panel_rect(surface.get_size())
	_draw_translucent_panel(surface, panel, alpha=215, radius=8)
	pygame.draw.rect(surface, (90, 100, 115), panel, 1, border_radius=8)
	buttons: dict[tuple[str, str], pygame.Rect] = {}

	if building is not None:
		title = _render_text(
			title_font,
			f"{building.team_name} · {building.name} "
			f"{building.width}x{building.height}",
		)
		surface.blit(title, (panel.x + 10, panel.y + 5))
		card = pygame.Rect(panel.x + 10, panel.y + 28, 72, 60)
		pygame.draw.rect(surface, (250, 252, 255), card, border_radius=5)
		pygame.draw.rect(surface, (150, 160, 175), card, 1, border_radius=5)
		sprite = building_sprites.get(
			(building.team_name.replace(" ", ""), building.kind)
		)
		if sprite is not None:
			scale = min(44 / sprite.get_width(), 44 / sprite.get_height())
			image = _scaled_sprite(
				sprite,
				(
					max(1, round(sprite.get_width() * scale)),
					max(1, round(sprite.get_height() * scale)),
				),
			)
			surface.blit(image, image.get_rect(center=(card.centerx, card.y + 24)))
		else:
			pygame.draw.rect(
				surface,
				building.color,
				pygame.Rect(card.x + 18, card.y + 10, 36, 34),
			)
		count = _render_text(label_font, "x1")
		surface.blit(count, count.get_rect(topright=(card.right - 3, card.y + 1)))
		buttons[("building", building.team_name)] = card
		return buttons

	groups = selected_avatar_groups(entities)
	total_selected = sum(len(members) for members in groups.values())
	if not total_selected:
		title = _render_text(title_font, "Chọn đơn vị hoặc công trình")
		surface.blit(title, (panel.x + 10, panel.y + 8))
		return buttons

	title = _render_text(
		title_font, f"Đang chọn {total_selected} đơn vị · {len(groups)} loại"
	)
	surface.blit(title, (panel.x + 10, panel.y + 5))
	card_width = 76
	card_height = 60
	first_x = panel.x + 10
	card_y = panel.y + 28
	max_cards = max(1, (panel.width - 20) // card_width)
	sorted_groups = sorted(
		groups.items(),
		key=lambda item: (item[0][1], ROLE_LABELS.get(item[0][0], item[0][0])),
	)
	for index, ((role, team_name), members) in enumerate(sorted_groups[:max_cards]):
		card = pygame.Rect(first_x + index * card_width, card_y, 70, card_height)
		pygame.draw.rect(surface, (250, 252, 255), card, border_radius=5)
		pygame.draw.rect(surface, (150, 160, 175), card, 1, border_radius=5)
		frames = entity_animations.get(members[0].sprite_key, {}).get("idle", ())
		if frames:
			image = _scaled_sprite(frames[0], (36, 36))
			surface.blit(image, image.get_rect(center=(card.centerx, card.y + 22)))
		else:
			pygame.draw.circle(surface, members[0].color, (card.centerx, card.y + 22), 15)
		label = _render_text(label_font, ROLE_LABELS.get(role, role))
		if label.get_width() > card.width - 4:
			label = pygame.transform.scale(
				label, (card.width - 4, label.get_height())
			)
		surface.blit(label, label.get_rect(midtop=(card.centerx, card.y + 40)))
		count = _render_text(label_font, f"x{len(members)}")
		surface.blit(count, count.get_rect(topright=(card.right - 3, card.y + 1)))
		buttons[(role, team_name)] = card

	hidden_groups = len(sorted_groups) - max_cards
	if hidden_groups > 0:
		label = _render_text(label_font, f"+{hidden_groups} loại")
		surface.blit(
			label,
			(panel.right - label.get_width() - 10, card_y + card_height + 3),
		)
	return buttons


class GameUI:
	def __init__(
		self,
		title_font: pygame.font.Font,
		label_font: pygame.font.Font,
	) -> None:
		self.title_font = title_font
		self.label_font = label_font
		self.avatar_buttons: dict[tuple[str, str], pygame.Rect] = {}
		self.build_menu_open = False

	def selection_panel_rect(self, surface: pygame.Surface) -> pygame.Rect:
		return selection_panel_rect(surface.get_size())

	def actionbar_rects(
		self,
		surface: pygame.Surface,
		selection_kind: str | None,
		teleport_mode: bool,
		formation_mode: str,
		building_kind: str | None,
		selected_roles: set[str] | None = None,
		combat_stance: str = "defensive",
		debug_enabled: bool = False,
	) -> dict[str, pygame.Rect]:
		return actionbar_rects(
			surface,
			self.label_font,
			selection_kind,
			teleport_mode,
			formation_mode,
			building_kind,
			selected_roles,
			combat_stance,
			debug_enabled,
			self.build_menu_open,
		)

	def draw_bottom_hud(
		self,
		surface: pygame.Surface,
		entities: list[Entity],
		building: Building | None,
		entity_animations: Mapping[str, dict[str, tuple[pygame.Surface, ...]]],
		building_sprites: Mapping[tuple[str, str], pygame.Surface | None],
		teleport_mode: bool,
		formation_mode: str,
		combat_stance: str = "defensive",
		debug_enabled: bool = False,
		resources: Mapping[str, int] | None = None,
		actionbar_icons: Mapping[str, pygame.Surface | None] | None = None,
	) -> None:
		self.avatar_buttons = draw_selection_panel(
			surface,
			entities,
			building,
			entity_animations,
			building_sprites,
			self.title_font,
			self.label_font,
		)
		selected_roles = {entity.role for entity in entities if entity.selected}
		if "villager" not in selected_roles:
			self.build_menu_open = False
		selection_kind = (
			"building"
			if building is not None
			else "unit" if any(entity.selected for entity in entities) else None
		)
		draw_actionbar(
			surface,
			self.label_font,
			selection_kind,
			teleport_mode,
			formation_mode,
			None if building is None else building.kind,
			selected_roles,
			combat_stance,
			debug_enabled,
			self.build_menu_open,
			resources,
			building_sprites,
			actionbar_icons,
		)