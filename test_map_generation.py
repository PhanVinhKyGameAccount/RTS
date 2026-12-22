import unittest

import pygame

from api import Empire, Entity, WorldMap
from data import BUILDING_TYPES, TILE_SIZE, generate_noise_map, generate_props


class MapGenerationTests(unittest.TestCase):
	def test_seed_reproduces_map_and_changes_terrain(self) -> None:
		first = generate_noise_map(48, 36, seed=17)
		self.assertEqual(first, generate_noise_map(48, 36, seed=17))
		self.assertNotEqual(first, generate_noise_map(48, 36, seed=18))
		self.assertTrue(all(len(row) == 48 for row in first))
		self.assertTrue(all(set(row) <= {"0", "1", "2", "3"} for row in first))

	def test_river_width_and_lake_count_change_water(self) -> None:
		default = generate_noise_map(60, 40, seed=8, river_width=1, lake_count=0)
		more_water = generate_noise_map(60, 40, seed=8, river_width=4, lake_count=3)
		self.assertGreater(
			sum(row.count("3") for row in more_water),
			sum(row.count("3") for row in default),
		)

	def test_props_are_seeded_and_respect_density(self) -> None:
		rows = generate_noise_map(48, 36, seed=23)
		props = generate_props(rows, 23, tree_density=0.15, rock_density=0.08)
		self.assertEqual(props, generate_props(rows, 23, 0.15, 0.08))
		self.assertEqual({}, generate_props(rows, 23, tree_density=0, rock_density=0))
		self.assertIn("tree", props.values())
		self.assertIn("rock", props.values())

	def test_invalid_density_is_rejected(self) -> None:
		with self.assertRaises(ValueError):
			generate_props(["111"], 1, tree_density=0.5)

	def test_units_can_cross_water_at_a_reduced_speed_but_buildings_cannot(self) -> None:
		water_world = WorldMap(
			rows=["13331"],
			tree_density=0,
			rock_density=0,
		)
		land_world = WorldMap(
			rows=["11111"],
			tree_density=0,
			rock_density=0,
		)
		water_unit = Entity(position=(25, 25), speed=240)
		land_unit = Entity(position=(25, 25), speed=240)
		self.assertTrue(water_world.request_move(water_unit, (4, 0), [water_unit]))
		self.assertTrue(land_world.request_move(land_unit, (4, 0), [land_unit]))
		self.assertIn((2, 0), water_unit.path)
		water_world.update_entities([water_unit], 0.5)
		land_world.update_entities([land_unit], 0.5)
		self.assertLess(water_unit.position.x, land_unit.position.x)

		water_building_world = WorldMap(
			rows=["1111111111" for _ in range(10)],
			tree_density=0,
			rock_density=0,
		)
		row = list(water_building_world.rows[2])
		row[2] = "3"
		water_building_world.rows[2] = "".join(row)
		self.assertFalse(
			water_building_world.place_building((2, 2), "house", [])
		)

	def test_villagers_stay_within_their_empire_travel_range(self) -> None:
		world = WorldMap(
			rows=["1" * 45 for _ in range(45)],
			tree_density=0,
			rock_density=0,
		)
		world.empires["Team 1"] = Empire(
			"Team 1",
			(40, 180, 90),
			True,
			(20, 20),
			{},
		)
		base_center = (20.5 * TILE_SIZE, 20.5 * TILE_SIZE)
		villager = Entity(position=base_center, role="villager")
		soldier = Entity(position=base_center, role="soldier")

		self.assertTrue(world.request_move(villager, (35, 20), [villager]))
		self.assertTrue(
			all(
				world.is_within_empire_range(
					"Team 1",
					(
						(cell[0] + 0.5) * TILE_SIZE,
						(cell[1] + 0.5) * TILE_SIZE,
					),
				)
				for cell in villager.path
			)
		)
		self.assertFalse(world.request_move(villager, (38, 20), [villager]))
		self.assertTrue(world.request_move(soldier, (38, 20), [soldier]))

	def test_completed_buildings_expand_automatic_empire_range(self) -> None:
		world = WorldMap(
			rows=["1" * 60 for _ in range(20)],
			tree_density=0,
			rock_density=0,
		)
		world.empires["Team 1"] = Empire(
			"Team 1", (40, 180, 90), True, (5, 5), {"wood": 100}
		)
		house_width = BUILDING_TYPES["house"][2][0]
		expanded_point = (
			(18 + house_width / 2 + 15) * TILE_SIZE,
			5.5 * TILE_SIZE,
		)
		self.assertFalse(world.is_within_empire_range("Team 1", expanded_point))

		self.assertTrue(
			world.place_building((18, 5), "house", [], "Team 1", completed=False)
		)
		blueprint = world.buildings[(18, 5)]
		self.assertFalse(world.is_within_empire_range("Team 1", expanded_point))

		blueprint.delivered_materials = blueprint.required_materials.copy()
		blueprint.progress = 1.0
		self.assertTrue(world.is_within_empire_range("Team 1", expanded_point))

	def test_moving_blocker_causes_a_reroute_without_losing_the_goal(self) -> None:
		world = WorldMap(
			rows=["1" * 7 for _ in range(5)],
			tree_density=0,
			rock_density=0,
		)
		mover = Entity(position=(1.7 * TILE_SIZE, 2.5 * TILE_SIZE))
		mover.path = [(2, 2), (3, 2), (4, 2)]
		mover.goal = (4, 2)
		mover.goal_position = pygame.Vector2(4.5 * TILE_SIZE, 2.5 * TILE_SIZE)
		blocker = Entity(position=(2.5 * TILE_SIZE, 2.5 * TILE_SIZE))
		blocker.path = [(3, 2)]
		blocker.goal = (3, 2)
		blocker.goal_position = pygame.Vector2(3.5 * TILE_SIZE, 2.5 * TILE_SIZE)

		rerouted = False
		for _ in range(50):
			world.update_entities([mover, blocker], 0.1)
			if mover.path and (2, 2) not in mover.path:
				rerouted = True
			if not mover.path and not blocker.path:
				break

		self.assertTrue(rerouted)
		self.assertFalse(mover.path)
		self.assertFalse(blocker.path)
		self.assertLessEqual(
			mover.position.distance_to((4.5 * TILE_SIZE, 2.5 * TILE_SIZE)), 2
		)
		self.assertLessEqual(
			blocker.position.distance_to((3.5 * TILE_SIZE, 2.5 * TILE_SIZE)), 2
		)

	def test_weighted_path_prefers_a_longer_route_over_expensive_terrain(self) -> None:
		world = WorldMap(
			rows=["11111", "12221", "11111"],
			tree_density=0,
			rock_density=0,
		)

		path = world.find_path((0, 1), (4, 1))

		self.assertIsNotNone(path)
		assert path is not None
		self.assertTrue(all(y != 1 or x in (0, 4) for x, y in path))
		self.assertGreater(world.path_search_expansions, 0)
		self.assertGreaterEqual(world.path_search_seconds, 0)

	def test_move_requests_are_bounded_and_path_searches_are_measured(self) -> None:
		world = WorldMap(
			rows=["11111" for _ in range(5)],
			tree_density=0,
			rock_density=0,
		)
		world.max_path_requests_per_tick = 1
		first = Entity(position=(0.5 * TILE_SIZE, 0.5 * TILE_SIZE))
		second = Entity(position=(0.5 * TILE_SIZE, 4.5 * TILE_SIZE))

		self.assertTrue(world.request_move(first, (3, 0), [first, second]))
		self.assertFalse(world.request_move(second, (3, 4), [first, second]))
		self.assertEqual(world.dropped_path_requests, 1)
		self.assertGreater(world.path_search_count, 0)

		world.reset_path_request_budget()
		self.assertTrue(world.request_move(second, (3, 4), [first, second]))


if __name__ == "__main__":
	unittest.main()
