"""Game settings, terrain data, and deterministic map generation."""

from __future__ import annotations

import math
import random
from pathlib import Path

from building_editor import BUILDING_SIZES

ROOT = Path(__file__).resolve().parent
TILE_SIZE = 50
DEFAULT_SIZE = (1000, 720)
COLORS = {
	"grass": (75, 155, 75),
	"dirt": (139, 94, 60),
	"sand": (218, 196, 128),
	"water": (55, 125, 190),
}
TILE_TYPES = {"0": "dirt", "1": "grass", "2": "sand", "3": "water"}
TERRAIN_COST = {"0": 1.25, "1": 1.0, "2": 1.6, "3": 2.5}
BUILDING_TYPES: dict[str, tuple[str, tuple[int, int, int], tuple[int, int]]] = {
	"house": ("Nhà", (190, 125, 75), BUILDING_SIZES["house"]),
	"barracks": ("Doanh trại", (145, 90, 75), BUILDING_SIZES["barracks"]),
	"archery_range": ("Trại cung thủ", (155, 155, 165), BUILDING_SIZES["archery_range"]),
	"town_center": ("Đại bản doanh", (185, 145, 75), BUILDING_SIZES["town_center"]),
	"workshop": ("Xưởng chế tác", (145, 125, 90), BUILDING_SIZES["workshop"]),
}
BUILDING_COSTS = {
	"house": {"wood": 30},
	"barracks": {"wood": 55, "stone": 15},
	"archery_range": {"wood": 45, "stone": 25},
	"town_center": {"wood": 100, "stone": 60},
	"workshop": {"wood": 60, "stone": 25},
}
UNIT_COSTS = {
	"villager": {"food": 20},
	"soldier": {"food": 25, "wood": 10},
	"archer": {"food": 20, "wood": 15},
}
UNIT_TRAINING_SECONDS = {
	"villager": 5.0,
	"soldier": 8.0,
	"archer": 10.0,
}
ROLE_LABELS = {
	"villager": "Dân",
	"soldier": "Lính",
	"archer": "Cung thủ",
}
FORMATION_TYPES = {
	"line": "Thẳng",
	"box_filled": "Hộp đặc",
	"box_hollow": "Hộp rỗng",
	"arrow": "Mũi tên",
	"column": "Cột",
}


def find_project_file(relative_path: str) -> Path | None:
	candidates = (
		ROOT / relative_path,
		ROOT.parent / relative_path,
		ROOT.parent / "PyThon-main" / "Scripts" / relative_path,
		ROOT.parent / "PyThon-main" / relative_path,
	)
	return next((path for path in candidates if path.is_file()), None)


def load_settings() -> tuple[int, int, tuple[int, int, int]]:
	values: dict[str, str] = {}
	settings_path = find_project_file("Data/Game/Settings.txt")
	if settings_path:
		try:
			for line in settings_path.read_text(encoding="utf-8").splitlines():
				if "=" in line:
					key, value = line.split("=", 1)
					values[key.strip()] = value.strip()
		except OSError:
			pass

	try:
		width = max(640, int(values.get("GameWidth", DEFAULT_SIZE[0])))
		height = max(480, int(values.get("GameHeight", DEFAULT_SIZE[1])))
	except ValueError:
		width, height = DEFAULT_SIZE

	named_colors = {
		"black": (0, 0, 0),
		"white": (255, 255, 255),
		"blue": (0, 0, 255),
		"gray": (128, 128, 128),
	}
	raw_color = values.get("GameFill", "25, 28, 38")
	try:
		channels = tuple(int(part.strip()) for part in raw_color.split(","))
		if len(channels) != 3 or any(not 0 <= channel <= 255 for channel in channels):
			raise ValueError
		color = (channels[0], channels[1], channels[2])
	except ValueError:
		color = named_colors.get(raw_color.lower(), (25, 28, 38))
	return width, height, color


def _interpolation_coordinates(length: int, scale: int) -> list[tuple[int, float]]:
	coordinates = []
	for value in range(length):
		fraction = (value % scale) / scale
		fraction = fraction * fraction * (3 - 2 * fraction)
		coordinates.append((value // scale, fraction))
	return coordinates


def generate_noise_map(
	width: int = 120,
	height: int = 90,
	seed: int = 42,
	river_width: float = 1.5,
	lake_count: int = 4,
) -> list[str]:
	if width < 1 or height < 1:
		raise ValueError("Map dimensions must be positive.")
	if river_width < 0:
		raise ValueError("River width cannot be negative.")
	if lake_count < 0:
		raise ValueError("Lake count cannot be negative.")

	rng = random.Random(seed)
	scales = (24, 12, 6)
	weights = (0.62, 0.26, 0.12)
	layers: list[list[list[float]]] = []
	for scale in scales:
		grid_width = (width + scale - 1) // scale + 1
		grid_height = (height + scale - 1) // scale + 1
		layers.append([
			[rng.random() for _ in range(grid_width)]
			for _ in range(grid_height)
		])
	coordinates = [
		(
			_interpolation_coordinates(width, scale),
			_interpolation_coordinates(height, scale),
		)
		for scale in scales
	]

	lake_rng = random.Random(seed ^ 0x5EED)
	lakes = [
		(
			lake_rng.uniform(width * 0.08, width * 0.92),
			lake_rng.uniform(height * 0.08, height * 0.92),
			lake_rng.uniform(width * 0.035, width * 0.065),
			lake_rng.uniform(height * 0.045, height * 0.08),
		)
		for _ in range(lake_count)
	]
	lake_x_distances = [
		[((x - lake[0]) / lake[2]) ** 2 for x in range(width)]
		for lake in lakes
	]
	lake_y_distances = [
		[((y - lake[1]) / lake[3]) ** 2 for y in range(height)]
		for lake in lakes
	]
	river_centers = [
		height * 0.52
		+ height * 0.07 * math.sin(x / (width * 0.09))
		+ height * 0.025 * math.sin(x / (width * 0.027))
		for x in range(width)
	]
	rows: list[str] = []
	for y in range(height):
		row: list[str] = []
		layer_y_coordinates = [axis[1][y] for axis in coordinates]
		for x in range(width):
			value = 0.0
			for index, layer in enumerate(layers):
				grid_x, fraction_x = coordinates[index][0][x]
				grid_y, fraction_y = layer_y_coordinates[index]
				top = (
					layer[grid_y][grid_x] * (1 - fraction_x)
					+ layer[grid_y][grid_x + 1] * fraction_x
				)
				bottom = (
					layer[grid_y + 1][grid_x] * (1 - fraction_x)
					+ layer[grid_y + 1][grid_x + 1] * fraction_x
				)
				value += weights[index] * (
					top * (1 - fraction_y) + bottom * fraction_y
				)

			river_distance = abs(y - river_centers[x])
			water = river_distance < river_width
			shore = river_distance < river_width + 1.2
			for index in range(len(lakes)):
				lake_distance = (
					lake_x_distances[index][x] + lake_y_distances[index][y]
				)
				if lake_distance < 0.72:
					water = True
					shore = True
				elif lake_distance < 1.12:
					shore = True
			if water:
				row.append("3")
			elif shore:
				row.append("2")
			elif value < 0.22:
				row.append("3")
			elif value < 0.29:
				row.append("2")
			elif value < 0.58:
				row.append("1")
			else:
				row.append("0")
		rows.append("".join(row))
	return rows


def generate_props(
	rows: list[str],
	seed: int,
	tree_density: float = 0.055,
	rock_density: float = 0.018,
) -> dict[tuple[int, int], str]:
	if not 0 <= tree_density <= 0.35:
		raise ValueError("Tree density must be between 0 and 0.35.")
	if not 0 <= rock_density <= 0.2:
		raise ValueError("Rock density must be between 0 and 0.2.")

	rng = random.Random(seed ^ 0xA11CE)
	props: dict[tuple[int, int], str] = {}
	for y, row in enumerate(rows):
		for x, tile in enumerate(row):
			if tile not in ("0", "1"):
				continue
			value = rng.random()
			if value < tree_density:
				props[(x, y)] = "tree"
			elif value < tree_density + rock_density:
				props[(x, y)] = "rock"
	return props


def load_map_rows(filename: str = "Map1.txt") -> list[str]:
	map_path = find_project_file(f"Data/Game/Maps/{filename}")
	if map_path:
		try:
			rows = [
				line.strip()
				for line in map_path.read_text(encoding="utf-8").splitlines()
				if line.strip()
			]
			if rows and all(rows):
				return rows
		except OSError:
			pass
	return generate_noise_map()