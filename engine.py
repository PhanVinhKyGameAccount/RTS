"""Reusable, memory-bounded runtime primitives for the next game project.

The Pygame prototype owns its loop in ``script.Game`` and composes this core
through ``game_engine.GameEngine``. This module remains reusable by future
projects: call ``EngineCore.frame`` from the app's loop, keep simulation work in
fixed updates, and keep rendering/input in the application layer.

Recommended starting limits target a desktop RTS/colony game:

* 60 render FPS with a 30 Hz fixed simulation step.
* At most five catch-up updates per rendered frame to prevent a spiral of death.
* A 96 MiB LRU budget for cached assets (not a promise about total process RAM).
* 32x32 byte-backed terrain chunks and sparse prop IDs.
* Explicit entity/particle limits for gameplay systems and an enforced event cap.

Pygame is optional here. Surface sizes are measured when a Pygame Surface is
passed to ``ResourceCache``, but the runtime primitives work without importing
Pygame.
"""

from __future__ import annotations

import math
import sys
from collections import OrderedDict, deque
from dataclasses import dataclass
from typing import Callable, TypeVar, cast

T = TypeVar("T")
UpdateCallback = Callable[[float], None]
RenderCallback = Callable[[float], None]
EventHandler = Callable[[object], None]
SystemCallback = Callable[[float], None]


@dataclass(frozen=True)
class EngineConfig:
	"""Central, validated runtime and memory limits.

	``max_entities`` and ``max_particles`` are caps for application-owned
	collections; ``EngineCore`` does not own those collections.
	"""

	window_width: int = 1280
	window_height: int = 720
	target_fps: int = 60
	simulation_hz: int = 30
	max_frame_seconds: float = 0.25
	max_catch_up_steps: int = 5
	chunk_size: int = 32
	active_chunk_radius: int = 2
	resource_cache_mb: int = 96
	max_cached_resources: int = 256
	max_entities: int = 2_000
	max_particles: int = 512
	max_queued_events: int = 256

	def __post_init__(self) -> None:
		positive_values = {
			"window_width": self.window_width,
			"window_height": self.window_height,
			"target_fps": self.target_fps,
			"simulation_hz": self.simulation_hz,
			"max_catch_up_steps": self.max_catch_up_steps,
			"chunk_size": self.chunk_size,
			"resource_cache_mb": self.resource_cache_mb,
			"max_cached_resources": self.max_cached_resources,
			"max_entities": self.max_entities,
			"max_particles": self.max_particles,
			"max_queued_events": self.max_queued_events,
		}
		invalid = [
			name
			for name, value in positive_values.items()
			if not isinstance(value, int) or isinstance(value, bool) or value <= 0
		]
		if invalid:
			raise ValueError(f"Engine limits must be positive: {', '.join(invalid)}")
		if not math.isfinite(self.max_frame_seconds) or self.max_frame_seconds <= 0:
			raise ValueError("max_frame_seconds must be positive.")
		if not isinstance(self.active_chunk_radius, int) or self.active_chunk_radius < 0:
			raise ValueError("active_chunk_radius cannot be negative.")

	@property
	def fixed_delta_seconds(self) -> float:
		return 1.0 / self.simulation_hz

	@property
	def resource_cache_bytes(self) -> int:
		return self.resource_cache_mb * 1024 * 1024


@dataclass(frozen=True)
class FrameStats:
	"""Timing results for one rendered frame."""

	simulation_steps: int
	interpolation_alpha: float
	simulated_seconds: float
	dropped_seconds: float


class FixedStepClock:
	"""Accumulate real time into bounded, deterministic simulation steps."""

	def __init__(
		self,
		step_seconds: float,
		max_frame_seconds: float = 0.25,
		max_steps_per_frame: int = 5,
	) -> None:
		if (
			not math.isfinite(step_seconds)
			or not math.isfinite(max_frame_seconds)
			or step_seconds <= 0
			or max_frame_seconds <= 0
			or max_steps_per_frame <= 0
		):
			raise ValueError("Clock step, frame clamp, and step limit must be positive.")
		self.step_seconds = step_seconds
		self.max_frame_seconds = max_frame_seconds
		self.max_steps_per_frame = max_steps_per_frame
		self.accumulator = 0.0
		self.simulated_seconds = 0.0

	def advance(self, real_delta: float, paused: bool = False) -> FrameStats:
		if not math.isfinite(real_delta) or real_delta < 0:
			raise ValueError("Frame delta must be finite and non-negative.")
		if paused:
			return FrameStats(
				simulation_steps=0,
				interpolation_alpha=self.accumulator / self.step_seconds,
				simulated_seconds=self.simulated_seconds,
				dropped_seconds=0.0,
			)

		clamped_delta = min(real_delta, self.max_frame_seconds)
		dropped = real_delta - clamped_delta
		self.accumulator += clamped_delta
		available_steps = int((self.accumulator + 1e-12) / self.step_seconds)
		steps = min(available_steps, self.max_steps_per_frame)
		self.accumulator = max(0.0, self.accumulator - steps * self.step_seconds)
		self.simulated_seconds += steps * self.step_seconds

		if available_steps > steps:
			dropped_steps = int((self.accumulator + 1e-12) / self.step_seconds)
			dropped += dropped_steps * self.step_seconds
			self.accumulator = max(
				0.0,
				self.accumulator - dropped_steps * self.step_seconds,
			)

		alpha = min(1.0, max(0.0, self.accumulator / self.step_seconds))
		return FrameStats(steps, alpha, self.simulated_seconds, dropped)


@dataclass(frozen=True)
class CacheStats:
	items: int
	bytes_used: int
	byte_budget: int
	hits: int
	misses: int
	evictions: int


@dataclass(frozen=True)
class _CacheEntry:
	value: object
	size_bytes: int


class ResourceCache:
	"""Main-thread LRU cache with explicit byte and item ceilings.

	Unknown object sizes are not guessed. Pass ``size_bytes`` for custom
	resources; bytes-like values and Pygame surfaces are measured automatically.
	Eviction releases the cache's reference, while owners may still retain their
	own references to a resource.
	"""

	def __init__(self, byte_budget: int, max_items: int = 256) -> None:
		if byte_budget <= 0 or max_items <= 0:
			raise ValueError("Cache limits must be positive.")
		self.byte_budget = byte_budget
		self.max_items = max_items
		self._items: OrderedDict[str, _CacheEntry] = OrderedDict()
		self._bytes_used = 0
		self._hits = 0
		self._misses = 0
		self._evictions = 0

	def get(self, key: str) -> object | None:
		entry = self._items.get(key)
		if entry is None:
			self._misses += 1
			return None
		self._items.move_to_end(key)
		self._hits += 1
		return entry.value

	def put(self, key: str, value: object, size_bytes: int | None = None) -> bool:
		if not key:
			raise ValueError("Cache keys cannot be empty.")
		if value is None:
			raise ValueError("None cannot be stored as a cached resource.")
		size = self._measure_size(value) if size_bytes is None else size_bytes
		if size is None:
			return False
		if not isinstance(size, int) or size < 0:
			raise ValueError("Resource size must be a non-negative integer.")
		if size > self.byte_budget:
			return False

		previous = self._items.pop(key, None)
		if previous is not None:
			self._bytes_used -= previous.size_bytes
		self._items[key] = _CacheEntry(value, size)
		self._bytes_used += size
		self._evict_to_budget()
		return key in self._items

	def get_or_load(
		self,
		key: str,
		loader: Callable[[], T],
		size_bytes: int | None = None,
	) -> T:
		cached = self.get(key)
		if cached is not None:
			return cast(T, cached)
		value = loader()
		self.put(key, value, size_bytes)
		return value

	def remove(self, key: str) -> bool:
		entry = self._items.pop(key, None)
		if entry is None:
			return False
		self._bytes_used -= entry.size_bytes
		return True

	def clear(self) -> None:
		self._items.clear()
		self._bytes_used = 0

	def stats(self) -> CacheStats:
		return CacheStats(
			items=len(self._items),
			bytes_used=self._bytes_used,
			byte_budget=self.byte_budget,
			hits=self._hits,
			misses=self._misses,
			evictions=self._evictions,
		)

	def _evict_to_budget(self) -> None:
		while (
			self._items
			and (
				self._bytes_used > self.byte_budget
				or len(self._items) > self.max_items
			)
		):
			_, entry = self._items.popitem(last=False)
			self._bytes_used -= entry.size_bytes
			self._evictions += 1

	@staticmethod
	def _measure_size(value: object) -> int | None:
		if isinstance(value, (bytes, bytearray, memoryview)):
			return value.nbytes if isinstance(value, memoryview) else len(value)
		memory_bytes = getattr(value, "memory_bytes", None)
		if callable(memory_bytes):
			memory_bytes = memory_bytes()
		if isinstance(memory_bytes, int) and memory_bytes >= 0:
			return memory_bytes
		get_pitch = getattr(value, "get_pitch", None)
		get_height = getattr(value, "get_height", None)
		if callable(get_pitch) and callable(get_height):
			return int(get_pitch()) * int(get_height())
		return None


class ChunkedGrid:
	"""Sparse, byte-backed tile grid with a separate sparse prop layer.

	Terrain IDs occupy one byte per allocated tile. A chunk is allocated only
	when a tile is written; props are stored as compact integer IDs keyed by a
	flat cell index, never as sprite surfaces or heavyweight per-cell objects.
	"""

	def __init__(
		self,
		width: int,
		height: int,
		chunk_size: int = 32,
		default_tile: int = 0,
	) -> None:
		if width <= 0 or height <= 0 or chunk_size <= 0:
			raise ValueError("Grid dimensions and chunk size must be positive.")
		self._validate_id(default_tile, "default_tile")
		self.width = width
		self.height = height
		self.chunk_size = chunk_size
		self.default_tile = default_tile
		self._chunks: dict[tuple[int, int], bytearray] = {}
		self._props: dict[int, int] = {}

	def get_tile(self, x: int, y: int) -> int:
		self._validate_position(x, y)
		chunk = self._chunks.get(self._chunk_key(x, y))
		if chunk is None:
			return self.default_tile
		return chunk[self._local_index(x, y)]

	def set_tile(self, x: int, y: int, tile_id: int) -> None:
		self._validate_position(x, y)
		self._validate_id(tile_id, "tile_id")
		key = self._chunk_key(x, y)
		chunk = self._chunks.get(key)
		if chunk is None:
			chunk = bytearray([self.default_tile]) * (self.chunk_size * self.chunk_size)
			self._chunks[key] = chunk
		chunk[self._local_index(x, y)] = tile_id

	def get_prop(self, x: int, y: int) -> int | None:
		self._validate_position(x, y)
		return self._props.get(y * self.width + x)

	def set_prop(self, x: int, y: int, prop_id: int | None) -> None:
		self._validate_position(x, y)
		if prop_id is None:
			self._props.pop(y * self.width + x, None)
			return
		self._validate_id(prop_id, "prop_id")
		self._props[y * self.width + x] = prop_id

	def loaded_chunks(self) -> tuple[tuple[int, int], ...]:
		return tuple(self._chunks)

	def loaded_chunks_near(self, x: int, y: int, radius: int) -> tuple[tuple[int, int], ...]:
		self._validate_position(x, y)
		if not isinstance(radius, int) or radius < 0:
			raise ValueError("Chunk radius must be a non-negative integer.")
		center_x, center_y = self._chunk_key(x, y)
		return tuple(
			(center_x + offset_x, center_y + offset_y)
			for offset_y in range(-radius, radius + 1)
			for offset_x in range(-radius, radius + 1)
			if (center_x + offset_x, center_y + offset_y) in self._chunks
		)

	def memory_bytes(self) -> int:
		"""Estimate current Python storage, including dict and chunk overhead."""
		size = sys.getsizeof(self._chunks) + sys.getsizeof(self._props)
		for key, chunk in self._chunks.items():
			size += sys.getsizeof(key) + sys.getsizeof(chunk)
		for key, prop_id in self._props.items():
			size += sys.getsizeof(key) + sys.getsizeof(prop_id)
		return size

	def _chunk_key(self, x: int, y: int) -> tuple[int, int]:
		return x // self.chunk_size, y // self.chunk_size

	def _local_index(self, x: int, y: int) -> int:
		local_x = x % self.chunk_size
		local_y = y % self.chunk_size
		return local_y * self.chunk_size + local_x

	def _validate_position(self, x: int, y: int) -> None:
		if x < 0 or x >= self.width or y < 0 or y >= self.height:
			raise IndexError(f"Grid cell out of range: ({x}, {y})")

	@staticmethod
	def _validate_id(value: int, name: str) -> None:
		if not isinstance(value, int) or not 0 <= value <= 255:
			raise ValueError(f"{name} must be an integer from 0 to 255.")


class EventBus:
	"""Queued, decoupled system events with a strict pending-event limit."""

	def __init__(self, max_pending: int = 256) -> None:
		if max_pending <= 0:
			raise ValueError("max_pending must be positive.")
		self.max_pending = max_pending
		self._queue: deque[tuple[str, object]] = deque()
		self._subscribers: dict[str, list[EventHandler]] = {}

	def subscribe(self, event_type: str, handler: EventHandler) -> None:
		if not event_type:
			raise ValueError("Event type cannot be empty.")
		self._subscribers.setdefault(event_type, []).append(handler)

	def unsubscribe(self, event_type: str, handler: EventHandler) -> bool:
		handlers = self._subscribers.get(event_type)
		if handlers is None or handler not in handlers:
			return False
		handlers.remove(handler)
		if not handlers:
			del self._subscribers[event_type]
		return True

	def emit(self, event_type: str, payload: object) -> None:
		if not event_type:
			raise ValueError("Event type cannot be empty.")
		if len(self._queue) >= self.max_pending:
			raise OverflowError("Event queue is full; dispatch events before emitting more.")
		self._queue.append((event_type, payload))

	def dispatch(self, max_events: int | None = None) -> int:
		if max_events is not None and max_events < 0:
			raise ValueError("max_events cannot be negative.")
		limit = len(self._queue) if max_events is None else max_events
		processed = 0
		while self._queue and processed < limit:
			event_type, payload = self._queue.popleft()
			for handler in tuple(self._subscribers.get(event_type, ())):
				handler(payload)
			processed += 1
		return processed

	@property
	def pending(self) -> int:
		return len(self._queue)


@dataclass
class _ScheduledSystem:
	interval_seconds: float
	callback: SystemCallback
	accumulator: float = 0.0


class SystemScheduler:
	"""Run slower simulation systems at independent, bounded frequencies."""

	def __init__(self) -> None:
		self._systems: dict[str, _ScheduledSystem] = {}

	def register(
		self,
		name: str,
		interval_seconds: float,
		callback: SystemCallback,
	) -> None:
		if not name or name in self._systems:
			raise ValueError(f"System name must be unique and non-empty: {name!r}")
		if not math.isfinite(interval_seconds) or interval_seconds <= 0:
			raise ValueError("System interval must be finite and positive.")
		self._systems[name] = _ScheduledSystem(interval_seconds, callback)

	def remove(self, name: str) -> bool:
		return self._systems.pop(name, None) is not None

	def update(self, delta_seconds: float) -> int:
		if not math.isfinite(delta_seconds) or delta_seconds < 0:
			raise ValueError("System delta must be finite and non-negative.")
		calls = 0
		for system in tuple(self._systems.values()):
			system.accumulator += delta_seconds
			due_intervals = int((system.accumulator + 1e-12) / system.interval_seconds)
			if due_intervals == 0:
				continue
			elapsed = due_intervals * system.interval_seconds
			system.accumulator = max(0.0, system.accumulator - elapsed)
			system.callback(elapsed)
			calls += 1
		return calls


class EngineCore:
	"""Coordinate fixed updates, rendering, resource limits, and event delivery."""

	def __init__(self, config: EngineConfig | None = None) -> None:
		self.config = config or EngineConfig()
		self.clock = FixedStepClock(
			self.config.fixed_delta_seconds,
			self.config.max_frame_seconds,
			self.config.max_catch_up_steps,
		)
		self.resources = ResourceCache(
			self.config.resource_cache_bytes,
			self.config.max_cached_resources,
		)
		self.events = EventBus(self.config.max_queued_events)
		self.systems = SystemScheduler()

	def create_grid(
		self,
		width: int,
		height: int,
		default_tile: int = 0,
	) -> ChunkedGrid:
		return ChunkedGrid(
			width,
			height,
			chunk_size=self.config.chunk_size,
			default_tile=default_tile,
		)

	def active_chunks(self, grid: ChunkedGrid, x: int, y: int) -> tuple[tuple[int, int], ...]:
		return grid.loaded_chunks_near(x, y, self.config.active_chunk_radius)

	def frame(
		self,
		real_delta: float,
		update: UpdateCallback,
		render: RenderCallback,
		paused: bool = False,
	) -> FrameStats:
		stats = self.clock.advance(real_delta, paused)
		for _ in range(stats.simulation_steps):
			update(self.config.fixed_delta_seconds)
			self.systems.update(self.config.fixed_delta_seconds)
		self.events.dispatch(self.config.max_queued_events)
		render(stats.interpolation_alpha)
		return stats