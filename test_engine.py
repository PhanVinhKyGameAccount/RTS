import unittest

from engine import ChunkedGrid, EngineConfig, EngineCore, EventBus, FixedStepClock, ResourceCache


class EngineTests(unittest.TestCase):
	def test_config_rejects_unbounded_or_invalid_limits(self) -> None:
		with self.assertRaises(ValueError):
			EngineConfig(resource_cache_mb=0)
		with self.assertRaises(ValueError):
			EngineConfig(active_chunk_radius=-1)

	def test_fixed_clock_caps_catch_up_and_freezes_while_paused(self) -> None:
		clock = FixedStepClock(0.1, max_frame_seconds=1.0, max_steps_per_frame=3)
		stats = clock.advance(0.55)
		self.assertEqual(stats.simulation_steps, 3)
		self.assertAlmostEqual(stats.dropped_seconds, 0.2)
		paused = clock.advance(2.0, paused=True)
		self.assertAlmostEqual(paused.simulated_seconds, 0.3)
		self.assertEqual(paused.simulation_steps, 0)

	def test_resource_cache_evicts_least_recently_used_item(self) -> None:
		cache = ResourceCache(byte_budget=5, max_items=2)
		self.assertTrue(cache.put("a", b"123"))
		self.assertTrue(cache.put("b", b"12"))
		self.assertEqual(cache.get("a"), b"123")
		self.assertTrue(cache.put("c", b"12"))
		self.assertIsNone(cache.get("b"))
		self.assertEqual(cache.get("a"), b"123")
		self.assertEqual(cache.stats().bytes_used, 5)
		self.assertFalse(cache.put("oversized", b"123456"))

	def test_chunked_grid_allocates_only_written_chunks_and_sparse_props(self) -> None:
		grid = ChunkedGrid(128, 96, chunk_size=32, default_tile=1)
		self.assertEqual(grid.loaded_chunks(), ())
		self.assertEqual(grid.get_tile(33, 5), 1)
		grid.set_tile(33, 5, 7)
		grid.set_prop(33, 5, 4)
		self.assertEqual(grid.get_tile(33, 5), 7)
		self.assertEqual(grid.get_prop(33, 5), 4)
		self.assertEqual(grid.loaded_chunks(), ((1, 0),))
		grid.set_prop(33, 5, None)
		self.assertIsNone(grid.get_prop(33, 5))
		with self.assertRaises(IndexError):
			grid.get_tile(128, 0)

	def test_engine_configures_active_chunks_and_system_tick_rates(self) -> None:
		engine = EngineCore(EngineConfig(simulation_hz=10, chunk_size=16, active_chunk_radius=1))
		grid = engine.create_grid(64, 64)
		grid.set_tile(1, 1, 2)
		grid.set_tile(20, 1, 3)
		self.assertEqual(engine.active_chunks(grid, 1, 1), ((0, 0), (1, 0)))

		ai_elapsed: list[float] = []
		engine.systems.register("ai", 0.2, ai_elapsed.append)
		engine.frame(0.25, lambda _: None, lambda _: None)
		self.assertEqual(len(ai_elapsed), 1)
		self.assertAlmostEqual(ai_elapsed[0], 0.2)

	def test_event_bus_is_bounded_and_dispatches_in_order(self) -> None:
		bus = EventBus(max_pending=2)
		received: list[int] = []
		bus.subscribe("test", received.append)
		bus.emit("test", 1)
		bus.emit("test", 2)
		with self.assertRaises(OverflowError):
			bus.emit("test", 3)
		self.assertEqual(bus.dispatch(max_events=1), 1)
		self.assertEqual(received, [1])
		self.assertEqual(bus.dispatch(), 1)
		self.assertEqual(received, [1, 2])

	def test_engine_core_runs_fixed_updates_and_renders_when_paused(self) -> None:
		engine = EngineCore(EngineConfig(simulation_hz=10))
		updates: list[float] = []
		renders: list[float] = []
		stats = engine.frame(0.25, updates.append, renders.append)
		self.assertEqual(len(updates), stats.simulation_steps)
		self.assertEqual(len(updates), 2)
		self.assertAlmostEqual(renders[0], 0.5)

		engine.frame(1.0, updates.append, renders.append, paused=True)
		self.assertEqual(len(updates), 2)
		self.assertEqual(len(renders), 2)


if __name__ == "__main__":
	unittest.main()
