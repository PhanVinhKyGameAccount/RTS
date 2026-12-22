"""Load tile images, with generated colors as a reliable fallback."""

import warnings
from collections import OrderedDict
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Generic, TypeVar

import pygame

from data import COLORS, TILE_SIZE, TILE_TYPES, find_project_file

if TYPE_CHECKING:
	from api import WorldMap

Key = TypeVar("Key")
Value = TypeVar("Value")


class _LazyAssetMap(dict[Key, Value], Generic[Key, Value]):
	def __init__(self, loader: Callable[[Key], Value]) -> None:
		super().__init__()
		self._loader = loader

	def __missing__(self, key: Key) -> Value:
		value = self._loader(key)
		self[key] = value
		return value

	def get(self, key: Key, default: Value | None = None) -> Value | None:
		try:
			return self[key]
		except KeyError:
			return default


def load_font(size: int, bold: bool = False) -> pygame.font.Font:
	pygame.font.init()
	return pygame.font.SysFont("segoe ui", size, bold=bold)


class TileSet:
	terrain_chunk_size = 8
	max_cached_terrain_chunks = 32

	def __init__(self) -> None:
		self.images: dict[str, pygame.Surface] = {}
		self._terrain_variants: dict[str, tuple[pygame.Surface, ...]] = {}
		self._terrain_chunks: OrderedDict[
			tuple[int, int, int], pygame.Surface
		] = OrderedDict()
		self._prop_sources: dict[str, tuple[pygame.Surface, ...]] = {}
		for name, color in COLORS.items():
			if name == "grass":
				variants = self._load_variants(
					"pack/sprite/Terrain/Ground",
					pattern="Grass*.png",
				)
				if variants:
					self._terrain_variants[name] = tuple(
						pygame.transform.scale(image, (TILE_SIZE, TILE_SIZE))
						for image in variants
					)
			image = (
				self._terrain_variants[name][0]
				if name in self._terrain_variants
				else self._load_image(name)
			)
			if image is None:
				image = pygame.Surface((TILE_SIZE, TILE_SIZE))
				image.fill(color)
				pygame.draw.rect(
					image,
					tuple(max(0, channel - 22) for channel in color),
					image.get_rect(),
					1,
				)
			self.images[name] = image
		self.props: _LazyAssetMap[str, tuple[pygame.Surface, ...]] = _LazyAssetMap(
			self._load_prop_type
		)
		self.entity_animations: _LazyAssetMap[
			str, dict[str, tuple[pygame.Surface, ...]]
		] = _LazyAssetMap(self._load_entity_animation)
		self.building_sprites: _LazyAssetMap[
			tuple[str, str], pygame.Surface | None
		] = _LazyAssetMap(self._load_building_sprite)
		self.actionbar_icons: _LazyAssetMap[
			str, pygame.Surface | None
		] = _LazyAssetMap(self._load_actionbar_icon)

	def retain_visible_terrain_chunks(
		self,
		render_revision: int,
		bounds: tuple[int, int, int, int],
		padding: int = 1,
	) -> None:
		min_x, min_y, max_x, max_y = bounds
		for key in tuple(self._terrain_chunks):
			revision, chunk_x, chunk_y = key
			if (
				revision != render_revision
				or chunk_x < min_x - padding
				or chunk_x > max_x + padding
				or chunk_y < min_y - padding
				or chunk_y > max_y + padding
			):
				del self._terrain_chunks[key]

	def _load_prop_type(self, kind: str) -> tuple[pygame.Surface, ...]:
		if kind == "rock":
			source_kind = "rock"
			size = (34, 30)
		else:
			source_kind = "tree"
			size = {
				"tree": (42, 48),
				"small_tree": (26, 30),
				"large_tree": (62, 70),
				"ancient_tree": (82, 88),
			}.get(kind, (42, 48))
		if source_kind not in self._prop_sources:
			folder = (
				"pack/sprite/Terrain/Tree"
				if source_kind == "tree"
				else "pack/sprite/Terrain/Rock"
			)
			self._prop_sources[source_kind] = self._load_variants(folder)
		return tuple(
			pygame.transform.scale(image, size)
			for image in self._prop_sources[source_kind]
		)

	def _load_entity_animation(
		self,
		sprite_key: str,
	) -> dict[str, tuple[pygame.Surface, ...]]:
		folders = {
			"villager": "pack/sprite/Villager/a1",
			"soldier": "pack/sprite/Soilder/a1",
			"archer": "pack/sprite/Soilder/a2",
		}
		folder = folders.get(sprite_key)
		return {"idle": (), "run": ()} if folder is None else self._load_animation(folder)

	def _load_building_sprite(
		self,
		key: tuple[str, str],
	) -> pygame.Surface | None:
		team, kind = key
		team = team.replace(" ", "")
		folders = {
			"house": "House",
			"barracks": "Barrack",
			"archery_range": "Gunner",
			"town_center": "MainBuild",
		}
		folder = folders.get(kind)
		if folder is None:
			return None
		return self._load_sprite(f"pack/sprite/Building/{team}/{folder}")

	@staticmethod
	def _load_actionbar_icon(action: str) -> pygame.Surface | None:
		icons = {
			"stop": "cancel.png",
			"formation": "select_dots_large.png",
			"teleport": "arrow_up.png",
			"deselect": "cancel.png",
			"info": "search.png",
			"demolish": "axe.png",
			"train_worker": "plant.png",
			"train_soldier": "sword.png",
			"train_archer": "arrow_right.png",
			"build_menu": "hammer.png",
			"attack_mode": "sword.png",
			"patrol": "arrow_right.png",
			"only_villagers": "hand_open_01.png",
			"only_soldiers": "sword.png",
			"debug": "search.png",
		}
		filename = icons.get(action)
		return (
			None
			if filename is None
			else TileSet._load_sprite(f"pack/sprite/UI/{filename}")
		)

	def terrain_chunk(
		self,
		world: WorldMap,
		chunk_x: int,
		chunk_y: int,
	) -> pygame.Surface:
		key = (world.render_revision, chunk_x, chunk_y)
		cached = self._terrain_chunks.get(key)
		if cached is not None:
			self._terrain_chunks.move_to_end(key)
			return cached

		start_x = chunk_x * self.terrain_chunk_size
		start_y = chunk_y * self.terrain_chunk_size
		map_width = max(map(len, world.rows))
		chunk_width = min(self.terrain_chunk_size, map_width - start_x)
		chunk_height = min(self.terrain_chunk_size, len(world.rows) - start_y)
		chunk = pygame.Surface(
			(chunk_width * TILE_SIZE, chunk_height * TILE_SIZE),
			pygame.SRCALPHA,
		)
		for y in range(start_y, start_y + chunk_height):
			row = world.rows[y]
			for x in range(start_x, min(start_x + chunk_width, len(row))):
				self.draw(
					chunk,
					TILE_TYPES.get(row[x], "dirt"),
					((x - start_x) * TILE_SIZE, (y - start_y) * TILE_SIZE),
					variation=(x, y),
				)

		self._terrain_chunks[key] = chunk
		if len(self._terrain_chunks) > self.max_cached_terrain_chunks:
			self._terrain_chunks.popitem(last=False)
		return chunk

	@staticmethod
	@lru_cache(maxsize=16)
	def _load_image(name: str) -> pygame.Surface | None:
		sprite_paths = {
			"grass": "pack/sprite/Terrain/Ground/Grass1.png",
			"dirt": "pack/sprite/Terrain/Ground/Dirt.png",
			"water": "pack/sprite/Terrain/Water/Water.png",
		}
		sprite_path = sprite_paths.get(name)
		if sprite_path is not None:
			image = TileSet._load_sprite(sprite_path)
			if image is not None:
				return pygame.transform.scale(image, (TILE_SIZE, TILE_SIZE))
		for folder in ("Tiles", "tiles"):
			path = find_project_file(f"{folder}/{name.title()}.png")
			if path is None:
				continue
			try:
				image = pygame.image.load(str(path)).copy()
				return pygame.transform.scale(image, (TILE_SIZE, TILE_SIZE))
			except (pygame.error, OSError) as exc:
				warnings.warn(
					f"Could not load tile image {path}: {exc}",
					RuntimeWarning,
					stacklevel=2,
				)
		return None

	@staticmethod
	def _resolve_asset(path: str) -> Path | None:
		asset_path = Path(path)
		if asset_path.is_absolute():
			return asset_path if asset_path.exists() else None

		root = Path(__file__).resolve().parent
		candidates = (
			root / asset_path,
			root.parent / asset_path,
			root.parent / "PyThon-main" / "Scripts" / asset_path,
			root.parent / "PyThon-main" / asset_path,
		)
		return next((candidate for candidate in candidates if candidate.exists()), None)

	@staticmethod
	def _load_sprite(path: str) -> pygame.Surface | None:
		file_path = TileSet._resolve_asset(path)
		if file_path is not None and file_path.is_dir():
			file_path = next(iter(sorted(file_path.glob("*.png"))), None)
		if file_path is None:
			return None
		try:
			return pygame.image.load(str(file_path)).copy()
		except (pygame.error, OSError) as exc:
			warnings.warn(
				f"Could not load sprite {file_path}: {exc}",
				RuntimeWarning,
				stacklevel=2,
			)
			return None

	@staticmethod
	def _load_variants(
		folder: str,
		pattern: str = "*.png",
	) -> tuple[pygame.Surface, ...]:
		path = TileSet._resolve_asset(folder)
		if path is None or not path.is_dir():
			return ()
		images: list[pygame.Surface] = []
		for file_path in sorted(path.glob(pattern)):
			try:
				images.append(pygame.image.load(str(file_path)).copy())
			except (pygame.error, OSError) as exc:
				warnings.warn(
					f"Could not load sprite {file_path}: {exc}",
					RuntimeWarning,
					stacklevel=2,
				)
				continue
		return tuple(images)

	@staticmethod
	def _load_animation(folder: str) -> dict[str, tuple[pygame.Surface, ...]]:
		idle = TileSet._load_variants(folder)
		running = TileSet._load_variants(f"{folder}/run") or idle
		return {"idle": idle, "run": running}

	def draw(
		self,
		surface: pygame.Surface,
		kind: str,
		position: tuple[int, int],
		variation: tuple[int, int] | None = None,
	) -> None:
		surface.fill(COLORS.get(kind, COLORS["dirt"]), (*position, TILE_SIZE, TILE_SIZE))
		variants = self._terrain_variants.get(kind, ())
		if variants and variation is not None:
			x, y = variation
			image = variants[(x * 31 + y * 17) % len(variants)]
		else:
			image = self.images.get(kind, self.images["dirt"])
		surface.blit(image, position)