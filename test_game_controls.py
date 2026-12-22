import os
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from data import TILE_SIZE
from api import Entity
from draw import (
	actionbar_rects,
	draw_cell_inspector,
	draw_actionbar,
	draw_debug_panel,
	selected_avatar_groups,
	selection_panel_rect,
	worker_assignment_buttons,
	draw_world,
)
from game_engine import BuildingManager, FunctionManager, UnitManager
from loadprob import TileSet
from script_patrol import PatrolManager
from script import Game


class GameControlTests(unittest.TestCase):
	@classmethod
	def setUpClass(cls) -> None:
		pygame.init()
		pygame.display.set_mode((900, 650))

	@classmethod
	def tearDownClass(cls) -> None:
		pygame.quit()

	def setUp(self) -> None:
		self.game = Game()
		self.game.scene = "game"

	def test_clicking_a_squad_member_selects_the_whole_squad(self) -> None:
		units = self.game.entities[:2]
		for unit in units:
			unit.selected = True
		self.game._create_group()
		members = self.game.groups[units[0].squad_id]
		for unit in self.game.entities:
			unit.selected = False

		position = units[0].rect.center
		self.game._finish_left_gesture(position, 0)
		self.assertTrue(all(unit.selected for unit in members))

		self.game._finish_left_gesture(position, pygame.KMOD_SHIFT)
		self.assertTrue(all(not unit.selected for unit in members))

	def test_wasd_pan_moves_the_camera(self) -> None:
		class PressedKeys:
			def __getitem__(self, key: int) -> bool:
				return key == pygame.K_d

		with patch("pygame.key.get_pressed", return_value=PressedKeys()):
			self.assertTrue(self.game._scroll_camera_by_keys(0.1))
		self.assertGreater(self.game.world.camera_x, 0)
		self.assertTrue(self.game.world.camera_manual)

	def test_villager_idle_and_run_frames_are_loaded_and_inspectable(self) -> None:
		animations = self.game.tiles.entity_animations["villager"]
		self.assertEqual(len(animations["idle"]), 1)
		self.assertEqual(len(animations["run"]), 2)

		surface = pygame.Surface(self.game.screen.get_size())
		cell = next(iter(self.game.world.props))
		mouse = (cell[0] * 50, cell[1] * 50)
		rect = draw_cell_inspector(
			surface,
			self.game.world,
			self.game.entities,
			(self.game.world.camera_x, self.game.world.camera_y),
			mouse,
			self.game.hint_font,
		)
		self.assertIsNotNone(rect)

	def test_stuck_units_cancel_invalid_paths_and_remain_idle(self) -> None:
		unit = self.game.player
		blocked_cell = next(
			cell for cell, kind in self.game.world.props.items() if kind == "tree"
		)
		unit.path = [blocked_cell]
		unit.goal = blocked_cell
		unit.goal_position = pygame.Vector2(
			(blocked_cell[0] + 0.5) * TILE_SIZE,
			(blocked_cell[1] + 0.5) * TILE_SIZE,
		)
		unit.moving = True

		self.game.world._update_entity(unit, 1 / 30, [unit])

		self.assertFalse(unit.path)
		self.assertIsNone(unit.goal)
		self.assertFalse(unit.moving)

	def test_workers_resume_their_assigned_job_after_manual_orders(self) -> None:
		self.game._rebalance_worker_assignments("Team 1")
		worker = next(
			unit
			for unit in self.game.entities
			if unit.team_name == "Team 1" and unit.role == "villager"
		)
		assigned_job = worker.worker_job
		assert assigned_job is not None
		other_kind = "rock" if assigned_job == "wood" else "tree"
		target = next(
			cell
			for cell, node in self.game.world.resources.items()
			if node.kind == other_kind
		)

		self.game._queue_worker_order(worker, "gather", target)
		self.assertFalse(worker.auto_task)
		self.assertEqual(worker.worker_job, assigned_job)
		self.game._finish_worker_order(worker)

		self.assertTrue(worker.auto_task)
		self.assertEqual(worker.worker_job, assigned_job)
		self.assertIsNone(worker.task_target)

	def test_selection_hud_groups_duplicate_units_and_fits_bottom_panel(self) -> None:
		villagers = [
			unit
			for unit in self.game.entities
			if unit.team_name == "Team 1" and unit.role == "villager"
		][:2]
		for unit in self.game.entities:
			unit.selected = False
		for unit in villagers:
			unit.selected = True

		groups = selected_avatar_groups(self.game.entities)
		self.assertEqual(len(groups[("villager", "Team 1")]), 2)
		panel = selection_panel_rect(self.game.screen.get_size())
		self.assertGreaterEqual(panel.height, 150)
		self.assertLessEqual(panel.height, 200)
		self.game._draw_game()
		self.assertIn(("villager", "Team 1"), self.game.engine.ui.avatar_buttons)
		villagers[1].selected = False
		button = self.game.engine.ui.avatar_buttons[("villager", "Team 1")]
		self.game._finish_left_gesture(button.center, 0)
		self.assertTrue(all(unit.selected for unit in villagers))

	def test_actionbar_exposes_actions_by_selected_role_and_debug_toggle(self) -> None:
		surface = pygame.Surface((900, 650))
		font = self.game.hint_font
		villager_actions = actionbar_rects(
			surface, font, "unit", False, "line", selected_roles={"villager"}
		)
		self.assertIn("build_menu", villager_actions)
		self.assertNotIn("build_house", villager_actions)
		self.assertNotIn("patrol", villager_actions)
		self.assertIn("debug", villager_actions)
		self.assertIn("only_villagers", villager_actions)
		self.assertIn("only_soldiers", villager_actions)

		military_actions = actionbar_rects(
			surface, font, "unit", False, "line", selected_roles={"soldier"}
		)
		self.assertIn("attack_mode", military_actions)
		self.assertIn("patrol", military_actions)
		self.assertNotIn("build_house", military_actions)

	def test_villager_build_menu_shows_affordability_and_pack_icons(self) -> None:
		surface = pygame.Surface((900, 650))
		buttons = draw_actionbar(
			surface,
			self.game.hint_font,
			"unit",
			False,
			"line",
			selected_roles={"villager"},
			build_menu_open=True,
			resources={"wood": 100, "stone": 100},
			building_sprites=self.game.tiles.building_sprites,
			actionbar_icons=self.game.tiles.actionbar_icons,
		)
		house = buttons["build_house"]
		affordable_border = surface.get_at((house.centerx, house.y + 1))
		base_buttons = actionbar_rects(
			surface,
			self.game.hint_font,
			"unit",
			False,
			"line",
			selected_roles={"villager"},
		)
		self.assertFalse(
			any(
				buttons["build_menu_panel"].colliderect(rect)
				for rect in base_buttons.values()
			)
		)

		surface.fill((20, 40, 60))
		draw_actionbar(
			surface,
			self.game.hint_font,
			"unit",
			False,
			"line",
			selected_roles={"villager"},
			build_menu_open=True,
			resources={"wood": 0, "stone": 0},
			building_sprites=self.game.tiles.building_sprites,
			actionbar_icons=self.game.tiles.actionbar_icons,
		)
		unaffordable_border = surface.get_at((house.centerx, house.y + 1))

		self.assertGreater(affordable_border.g, affordable_border.r)
		self.assertGreater(unaffordable_border.r, unaffordable_border.g)
		self.assertIsNotNone(self.game.tiles.actionbar_icons["build_menu"])
		self.assertIsNotNone(self.game.tiles.actionbar_icons["attack_mode"])

	def test_build_menu_rejects_unaffordable_choice_and_accepts_affordable_one(self) -> None:
		villager = next(unit for unit in self.game.entities if unit.role == "villager")
		for unit in self.game.entities:
			unit.selected = False
		villager.selected = True
		empire = self.game.world.empires["Team 1"]
		empire.resources.update(wood=0, stone=0)

		self.game._dispatch_action("build_menu")
		self.assertTrue(self.game.engine.ui.build_menu_open)
		buttons = self.game.engine.ui.actionbar_rects(
			self.game.screen,
			"unit",
			self.game.teleport_mode,
			self.game.formation_mode,
			None,
			{"villager"},
			self.game.combat_stance,
			self.game.debug_panel_enabled,
		)
		self.game._finish_left_gesture(buttons["build_barracks"].center, 0)
		self.assertIsNone(self.game.building_mode)
		self.assertIn("gỗ 55", self.game.status)
		self.assertTrue(self.game.engine.ui.build_menu_open)

		empire.resources.update(wood=100, stone=100)
		buttons = self.game.engine.ui.actionbar_rects(
			self.game.screen,
			"unit",
			self.game.teleport_mode,
			self.game.formation_mode,
			None,
			{"villager"},
			self.game.combat_stance,
			self.game.debug_panel_enabled,
		)
		self.game._finish_left_gesture(buttons["build_house"].center, 0)
		self.assertEqual(self.game.building_mode, "house")
		self.assertFalse(self.game.engine.ui.build_menu_open)

	def test_actionbar_panels_are_translucent(self) -> None:
		surface = pygame.Surface((900, 650))
		background = (20, 40, 60)
		surface.fill(background)
		buttons = draw_actionbar(
			surface, self.game.hint_font, None, False, "line"
		)
		pixel = surface.get_at((buttons["debug"].x + 3, buttons["debug"].y + 3))
		self.assertNotEqual(pixel[:3], background)
		self.assertNotEqual(pixel[:3], (238, 242, 247))
		surface.fill(background)
		rect = draw_debug_panel(
			surface, self.game.hint_font, ("Debug overlay",), top=10
		)
		pixel = surface.get_at((rect.x + 3, rect.y + 3))
		self.assertNotEqual(pixel[:3], background)
		self.assertNotEqual(pixel[:3], (238, 242, 247))

	def test_role_buttons_select_only_villagers_or_soldiers(self) -> None:
		self.game._dispatch_action("only_soldiers")
		selected = [unit for unit in self.game.entities if unit.selected]
		self.assertTrue(selected)
		self.assertTrue(all(unit.role == "soldier" for unit in selected))
		self.assertIsNone(self.game.selected_building)

		self.game._dispatch_action("only_villagers")
		selected = [unit for unit in self.game.entities if unit.selected]
		self.assertTrue(selected)
		self.assertTrue(all(unit.role == "villager" for unit in selected))

	def test_offscreen_enemy_animation_assets_remain_unloaded(self) -> None:
		player = self.game.player
		player.selected = True
		offscreen_enemy = Entity(
			position=(5000, 3500),
			team_name="Team 2",
			sprite_key="archer",
			role="archer",
		)
		offscreen_enemy.selected = False
		self.game.entities = [player, offscreen_enemy]
		self.assertEqual(len(self.game.tiles.entity_animations), 0)

		self.game._draw_game()

		self.assertIn("villager", self.game.tiles.entity_animations)
		self.assertNotIn("archer", self.game.tiles.entity_animations)

	def test_tile_assets_are_lazy_and_terrain_chunks_evict_offscreen_regions(self) -> None:
		tiles = TileSet()
		self.assertFalse(tiles.props)
		self.assertFalse(tiles.entity_animations)
		self.assertFalse(tiles.building_sprites)

		tiles.props.get("small_tree")
		self.assertEqual(set(tiles.props), {"small_tree"})
		surface = pygame.Surface((400, 400))
		draw_world(surface, self.game.world, tiles)
		self.assertTrue(tiles._terrain_chunks)

		self.game.world.camera_x = 2000
		self.game.world.camera_y = 1500
		draw_world(surface, self.game.world, tiles)
		self.assertTrue(
			all(
				chunk_x >= 4 and chunk_y >= 2
				for _, chunk_x, chunk_y in tiles._terrain_chunks
			)
		)

	def test_debug_and_patrol_buttons_dispatch_their_actions(self) -> None:
		self.game._draw_game()
		debug = self.game.engine.ui.actionbar_rects(
			self.game.screen,
			"unit",
			self.game.teleport_mode,
			self.game.formation_mode,
			None,
			{"villager"},
			self.game.combat_stance,
			self.game.debug_panel_enabled,
		)["debug"]
		self.game._finish_left_gesture(debug.center, 0)
		self.assertTrue(self.game.debug_panel_enabled)

		for unit in self.game.entities:
			unit.selected = unit.role == "soldier" and unit.team_name == "Team 1"
		self.game._dispatch_action("patrol")
		soldier = next(unit for unit in self.game.entities if unit.selected)
		self.assertTrue(soldier.patrol_enabled)
		self.game._dispatch_action("patrol")
		self.assertFalse(soldier.patrol_enabled)

	def test_patrol_route_stays_inside_a_zone_covering_empire_buildings(self) -> None:
		manager = PatrolManager()
		buildings = self.game.engine.buildings.by_team("Team 1")
		zones = manager.zones_for(self.game.world, "Team 1", buildings)
		self.assertTrue(zones)
		covered = {
			cell for zone in zones for cell in zone.building_cells
		}
		self.assertEqual(covered, {building.cell for building in buildings})

		unit = next(
			unit
			for unit in self.game.entities
			if unit.team_name == "Team 1" and unit.role == "soldier"
		)
		self.assertTrue(manager.assign_zone(unit, zones))
		unit.patrol_enabled = True
		manager.update_unit(unit, self.game.world, self.game.entities, zones)
		zone = zones[unit.patrol_zone_index]
		self.assertIn(unit.goal, zone.waypoints)
		self.assertNotIn(unit.goal, zone.blocked_cells)
		self.assertTrue(all(cell not in zone.blocked_cells for cell in unit.path))

	def test_game_engine_composes_gameplay_managers(self) -> None:
		self.assertIsInstance(self.game.engine.units, UnitManager)
		self.assertIsInstance(self.game.engine.buildings, BuildingManager)
		self.assertIsInstance(self.game.engine.functions, FunctionManager)
		self.assertIs(self.game.entities, self.game.engine.units.entities)
		self.assertEqual(
			len(self.game.engine.buildings.by_team("Team 1")),
			sum(
				building.team_name == "Team 1"
				for building in self.game.world.buildings.values()
			),
		)

	def test_starting_a_game_generates_a_new_map(self) -> None:
		old_seed = self.game.world.seed
		self.game.scene = "menu"
		event = pygame.event.Event(
			pygame.MOUSEBUTTONDOWN,
			{
				"button": 1,
				"pos": (self.game.width // 2, self.game.height * 42 // 100),
			},
		)
		self.game._handle_event(event)

		self.assertNotEqual(self.game.world.seed, old_seed)
		self.assertGreaterEqual(len(self.game.world.empires), 2)
		self.assertEqual(self.game.scene, "game")

	def test_seeded_empires_are_reproducible_and_separated(self) -> None:
		first = Game(seed=314)
		second = Game(seed=314)
		first_settlements = {
			name: empire.base_cell for name, empire in first.world.empires.items()
		}
		second_settlements = {
			name: empire.base_cell for name, empire in second.world.empires.items()
		}
		self.assertEqual(first_settlements, second_settlements)
		self.assertGreaterEqual(len(first.world.empires), 2)
		player_base = first.world.empires["Team 1"].base_cell
		minimum_distance = max(
			12,
			min(max(map(len, first.world.rows)), len(first.world.rows)) * 0.38,
		)
		for team_name, cell in first_settlements.items():
			if team_name != "Team 1":
				self.assertGreaterEqual(
					pygame.Vector2(cell).distance_to(player_base), minimum_distance
				)
		self.assertTrue(
			{"villager", "soldier", "archer"}
			<= {unit.role for unit in first.entities if unit.team_name == "Team 1"}
		)

	def test_starting_buildings_have_space_and_remain_near_their_empire(self) -> None:
		for empire in self.game.world.empires.values():
			buildings = [
				building
				for building in self.game.world.buildings.values()
				if building.team_name == empire.team_name
			]
			self.assertTrue(
				all(
					max(
						abs(building.cell[0] - empire.base_cell[0]),
						abs(building.cell[1] - empire.base_cell[1]),
					)
					<= 12
					for building in buildings
				)
			)
			for index, first in enumerate(buildings):
				for second in buildings[index + 1 :]:
					gap_x = max(
						first.cell[0] - (second.cell[0] + second.width),
						second.cell[0] - (first.cell[0] + first.width),
						0,
					)
					gap_y = max(
						first.cell[1] - (second.cell[1] + second.height),
						second.cell[1] - (first.cell[1] + first.height),
						0,
					)
					self.assertGreaterEqual(max(gap_x, gap_y), 1)

	def test_opponent_assigns_workers_and_queues_villager_training(self) -> None:
		team_name = next(
			name for name, empire in self.game.world.empires.items() if not empire.is_player
		)
		self.game._rebalance_worker_assignments(team_name)
		workers = [
			unit
			for unit in self.game.entities
			if unit.team_name == team_name and unit.role == "villager"
		]
		available_jobs = {
			"wood" if node.kind == "tree" else "stone"
			for node in self.game.world.resources.values()
		}
		self.assertEqual(
			{worker.worker_job for worker in workers if worker.worker_job is not None},
			available_jobs,
		)

		self.game._update_opponent_ai(0)
		town_center = next(
			building
			for building in self.game.world.buildings.values()
			if building.team_name == team_name and building.kind == "town_center"
		)
		self.assertTrue(
			any(order.role == "villager" for order in town_center.training_queue)
		)

	def test_worker_orders_queue_and_advance_in_order(self) -> None:
		worker = self.game.player
		wood_cell = next(
			cell for cell, node in self.game.world.resources.items() if node.kind == "tree"
		)
		stone_cell = next(
			cell for cell, node in self.game.world.resources.items() if node.kind == "rock"
		)
		self.game._queue_worker_order(worker, "gather", wood_cell)
		self.game._queue_worker_order(worker, "gather", stone_cell)

		self.assertEqual(worker.task_target, wood_cell)
		self.assertEqual(len(worker.task_queue), 1)
		self.game._finish_worker_order(worker)
		self.assertEqual(worker.task_target, stone_cell)
		self.assertFalse(worker.auto_task)
		self.game._finish_worker_order(worker)
		self.assertTrue(worker.auto_task)
		self.assertIsNone(worker.task_target)

	def test_player_workers_are_evenly_distributed_and_panel_adjusts_quota(self) -> None:
		self.game._rebalance_worker_assignments("Team 1")
		workers = [
			unit
			for unit in self.game.entities
			if unit.team_name == "Team 1" and unit.role == "villager"
		]
		counts = {
			job: sum(worker.worker_job == job for worker in workers)
			for job in ("wood", "stone", "build")
		}
		assigned = [count for count in counts.values() if count]
		self.assertEqual(sum(counts.values()), len(workers))
		self.assertLessEqual(max(assigned) - min(assigned), 1)

		button = worker_assignment_buttons(
			self.game.screen.get_size(), self.game.hint_font
		)[("wood", 1)]
		self.game._finish_left_gesture(button.center, 0)
		self.assertIsNotNone(self.game.worker_job_quotas)
		assert self.game.worker_job_quotas is not None
		self.assertEqual(self.game.worker_job_quotas["wood"], counts["wood"] + 1)

	def test_player_combat_stance_and_building_defense(self) -> None:
		soldier = next(
			unit
			for unit in self.game.entities
			if unit.team_name == "Team 1" and unit.role == "soldier"
		)
		enemy = next(
			unit
			for unit in self.game.entities
			if unit.team_name != "Team 1" and unit.role == "soldier"
		)
		soldier.position = pygame.Vector2(500, 500)
		enemy.position = pygame.Vector2(540, 500)
		self.game.entities = [soldier, enemy]

		self.game._update_combat(0.1)
		self.assertIsNone(soldier.attack_target)
		self.assertEqual(enemy.hp, enemy.max_hp)

		self.game.combat_stance = "aggressive"
		soldier.ai_timer = 0
		self.game._update_combat(0.1)
		self.assertIs(soldier.attack_target, enemy)
		self.assertLess(enemy.hp, enemy.max_hp)

		self.game.combat_stance = "defensive"
		soldier.attack_target = None
		soldier.attack_order_manual = False
		enemy.attack_building = next(
			building
			for building in self.game.world.buildings.values()
			if building.team_name == "Team 1" and building.kind == "town_center"
		)
		enemy.attack_building.take_damage(1, enemy.team_name)
		self.game._update_combat(0.1)
		self.assertIs(soldier.attack_target, enemy)

	def test_opponent_ai_balances_development_defense_and_attacks(self) -> None:
		ai = self.game.opponent_ai
		resources = {"food": 100, "wood": 80, "stone": 50}
		self.assertEqual(ai.choose_posture(4, 2, resources, False), "develop")
		self.assertEqual(ai.choose_posture(4, 2, resources, True), "defend")
		self.assertEqual(ai.choose_posture(6, 4, resources, False), "attack")

		enemy = next(
			unit for unit in self.game.entities if unit.team_name != "Team 1"
		)
		player_unit = self.game.player
		enemy.position = pygame.Vector2(100, 100)
		player_unit.position = pygame.Vector2(700, 100)
		self.assertFalse(ai.can_engage(enemy, player_unit, "develop"))
		self.assertTrue(ai.can_engage(enemy, player_unit, "attack"))

	def test_attack_approach_uses_one_path_search(self) -> None:
		soldier = next(
			unit
			for unit in self.game.entities
			if unit.team_name == "Team 1" and unit.role == "soldier"
		)
		enemy = next(
			unit
			for unit in self.game.entities
			if unit.team_name != "Team 1" and unit.role == "soldier"
		)
		soldier.position = pygame.Vector2(100, 100)
		enemy.position = pygame.Vector2(400, 100)
		self.game.entities = [soldier, enemy]
		path = [(x, 2) for x in range(3, 9)]
		with patch.object(self.game.world, "find_path", return_value=path) as find_path:
			self.assertTrue(self.game._move_into_attack_range(soldier, enemy))

		find_path.assert_called_once()
		self.assertEqual(soldier.goal, (7, 2))
		assert soldier.goal_position is not None
		self.assertLessEqual(soldier.goal_position.distance_to(enemy.position), soldier.attack_range)

	def test_archery_range_trains_a_team_archer(self) -> None:
		building = next(
			building
			for building in self.game.world.buildings.values()
			if building.team_name == "Team 1" and building.kind == "archery_range"
		)
		before = len(self.game.entities)
		self.game.selected_building = building.cell
		self.game._run_action("train_archer")
		self.assertEqual(len(building.training_queue), 1)
		self.assertEqual(len(self.game.entities), before)
		for _ in range(320):
			self.game._update_training(1 / self.game.ticks_per_second)
		archers = [unit for unit in self.game.entities[before:] if unit.role == "archer"]
		self.assertEqual(len(archers), 1)
		self.assertEqual(archers[0].team_name, "Team 1")
		self.assertFalse(building.training_queue)

	def test_archer_projectile_has_a_parabolic_flight_and_delayed_damage(self) -> None:
		archer = next(
			unit
			for unit in self.game.entities
			if unit.team_name == "Team 1" and unit.role == "archer"
		)
		target = next(unit for unit in self.game.entities if unit.team_name != "Team 1")
		archer.position = pygame.Vector2(500, 500)
		target.position = pygame.Vector2(700, 500)
		target.hp = 50
		self.game.entities = [archer, target]
		archer.accuracy = 1.0

		self.game._launch_arrow(archer, target)
		projectile = self.game.projectiles[0]
		midpoint = projectile.position_at(0.5)
		self.assertLess(midpoint.y, (projectile.start.y + projectile.end.y) / 2)
		self.game._draw_game()

		self.game._update_projectiles(projectile.duration_seconds / 2)
		self.assertEqual(target.hp, 50)
		self.game._update_projectiles(projectile.duration_seconds / 2)
		self.assertEqual(target.hp, 50 - archer.attack_damage)
		self.assertFalse(self.game.projectiles)

	def test_inaccurate_arrow_can_miss_without_applying_damage(self) -> None:
		archer = next(
			unit
			for unit in self.game.entities
			if unit.team_name == "Team 1" and unit.role == "archer"
		)
		target = next(unit for unit in self.game.entities if unit.team_name != "Team 1")
		archer.position = pygame.Vector2(500, 500)
		target.position = pygame.Vector2(700, 500)
		self.game.entities = [archer, target]
		archer.accuracy = 0.0

		self.game._launch_arrow(archer, target)
		self.assertFalse(self.game.projectiles[0].hits)
		self.game._update_projectiles(2)

		self.assertEqual(target.hp, target.max_hp)
		self.assertFalse(self.game.projectiles)

	def test_player_unit_regenerates_only_after_damage_delay(self) -> None:
		unit = self.game.player
		unit.take_damage(10)
		damaged_hp = unit.hp

		self.game._update_regeneration(4.0)
		self.assertEqual(unit.hp, damaged_hp)
		self.game._update_regeneration(0.5)
		self.assertEqual(unit.hp, damaged_hp + 3.0)

	def test_formation_order_locks_camera_at_its_current_position(self) -> None:
		unit = self.game.player
		unit.selected = True
		camera_before = (self.game.world.camera_x, self.game.world.camera_y)
		destination = unit.position + pygame.Vector2(100, 0)

		self.game._command_selected(
			self.game.world.cell_at(destination),
			False,
			target_position=destination,
		)

		self.assertTrue(self.game.world.camera_manual)
		self.assertEqual(
			(self.game.world.camera_x, self.game.world.camera_y),
			camera_before,
		)

	def test_group_formation_assigns_non_overlapping_walkable_slots(self) -> None:
		units = [
			unit
			for unit in self.game.entities
			if unit.team_name == "Team 1"
		][:4]
		blocked_cell = next(iter(self.game.world.props))
		center = pygame.Vector2(
			(blocked_cell[0] + 0.5) * TILE_SIZE,
			(blocked_cell[1] + 0.5) * TILE_SIZE,
		)

		targets = self.game._group_targets(
			units, center, (1, 0), 120, teleport=False
		)

		self.assertEqual(len(targets), len(units))
		positions = [position for _, position in targets]
		rects = []
		for unit, position in zip(units, positions):
			self.assertTrue(self.game.world.terrain_occupiable(unit, position))
			rect = pygame.Rect(
				round(position.x - unit.size[0] / 2),
				round(position.y - unit.size[1] / 2),
				unit.size[0],
				unit.size[1],
			)
			for other in rects:
				self.assertFalse(
					rect.inflate(6, 6).colliderect(other.inflate(6, 6))
				)
			rects.append(rect)

	def test_villager_harvests_and_delivers_a_resource_node(self) -> None:
		worker = next(
			unit
			for unit in self.game.entities
			if unit.team_name == "Team 1" and unit.role == "villager"
		)
		cell, node = next(iter(self.game.world.resources.items()))
		for unit in self.game.entities:
			unit.selected = False
		worker.selected = True
		self.assertTrue(
			self.game._issue_context_order(
				cell,
				((cell[0] + 0.5) * TILE_SIZE, (cell[1] + 0.5) * TILE_SIZE),
			)
		)
		worker.position = pygame.Vector2(
			(cell[0] + 0.5) * TILE_SIZE - 20,
			(cell[1] + 0.5) * TILE_SIZE,
		)
		self.game.entities = [worker]
		empire = self.game.world.empires["Team 1"]
		material = "wood" if node.kind == "tree" else "stone"
		before = empire.resources[material]

		for _ in range(1200):
			self.game.world.update_entities(self.game.entities, 0.1)
			self.game._update_workers(0.1)
			if (
				cell not in self.game.world.resources
				and worker.inventory.total == 0
				and empire.resources[material] > before
			):
				break

		self.assertNotIn(cell, self.game.world.resources)
		self.assertGreater(empire.resources[material], before)
		self.assertEqual(worker.inventory.total, 0)

	def test_manual_gather_order_can_target_resources_outside_empire_range(self) -> None:
		worker = self.game.player
		for unit in self.game.entities:
			unit.selected = unit is worker
		cell = next(
			cell
			for cell in self.game.world.resources
			if not self.game.world.is_cell_within_empire_range("Team 1", cell)
		)

		self.assertTrue(
			self.game._issue_context_order(
				cell,
				((cell[0] + 0.5) * TILE_SIZE, (cell[1] + 0.5) * TILE_SIZE),
			)
		)
		self.game._update_workers(0.1)

		self.assertEqual(worker.task_target, cell)
		self.assertEqual(worker.task_kind, "gather")
		self.assertFalse(worker.auto_task)
		self.assertTrue(worker.path)
		self.assertTrue(
			any(
				not self.game.world.is_cell_within_empire_range(worker.team_name, path_cell)
				for path_cell in worker.path
			)
		)

	def test_automatic_gather_assignments_remain_inside_empire_range(self) -> None:
		self.game._rebalance_worker_assignments("Team 1")
		gatherers = [
			unit
			for unit in self.game.entities
			if unit.team_name == "Team 1"
			and unit.role == "villager"
			and unit.task_kind == "gather"
			and unit.auto_task
		]

		self.assertTrue(gatherers)
		self.assertTrue(
			all(
				worker.task_target is not None
				and self.game.world.is_cell_within_empire_range(
					worker.team_name, worker.task_target
				)
				for worker in gatherers
			)
		)

	def test_worker_work_toggle_and_priority_apply_to_automatic_jobs(self) -> None:
		worker = next(
			unit
			for unit in self.game.entities
			if unit.team_name == "Team 1" and unit.role == "villager"
		)
		self.game.set_worker_job_priority(worker, "wood", 1)
		self.assertEqual(self.game.job_system.priority_for(worker, "wood"), 1)
		self.game.set_worker_work_enabled(worker, "wood", False)

		self.assertFalse(self.game.job_system.is_enabled(worker, "wood"))
		if worker.worker_job == "wood":
			self.assertIsNone(worker.task_target)

	def test_villager_finishes_a_construction_site(self) -> None:
		base = self.game.world.empires["Team 1"].base_cell
		worker = next(
			unit
			for unit in self.game.entities
			if unit.team_name == "Team 1" and unit.role == "villager"
		)
		site = None
		for radius in range(1, 15):
			for y in range(base[1] - radius, base[1] + radius + 1):
				for x in range(base[0] - radius, base[0] + radius + 1):
					cell = (x, y)
					if max(abs(x - base[0]), abs(y - base[1])) != radius:
						continue
					if self.game.world.place_building(
						cell,
						"house",
						self.game.entities,
						"Team 1",
						completed=False,
					):
						site = self.game.world.buildings[cell]
						break
				if site is not None:
					break
			if site is not None:
				break
		self.assertIsNotNone(site)
		assert site is not None
		for unit in self.game.entities:
			unit.selected = False
		worker.selected = True
		self.assertTrue(
			self.game._issue_context_order(
				site.cell,
				((site.cell[0] + 0.5) * TILE_SIZE, (site.cell[1] + 0.5) * TILE_SIZE),
			)
		)
		worker.position = pygame.Vector2(
			(site.cell[0] - 0.5) * TILE_SIZE,
			(site.cell[1] + 0.5) * TILE_SIZE,
		)
		self.game.entities = [worker]

		self.game._update_workers(8.0)

		self.assertTrue(site.complete)
		self.assertEqual(site.hp, site.max_hp)

	def test_construction_waits_for_materials_and_can_be_cancelled(self) -> None:
		base = self.game.world.empires["Team 1"].base_cell
		worker = next(
			unit
			for unit in self.game.entities
			if unit.team_name == "Team 1" and unit.role == "villager"
		)
		site = None
		for radius in range(1, 15):
			for y in range(base[1] - radius, base[1] + radius + 1):
				for x in range(base[0] - radius, base[0] + radius + 1):
					cell = (x, y)
					if max(abs(x - base[0]), abs(y - base[1])) != radius:
						continue
					if self.game.world.place_building(
						cell,
						"house",
						self.game.entities,
						"Team 1",
						completed=False,
					):
						site = self.game.world.buildings[cell]
						break
				if site is not None:
					break
			if site is not None:
				break
		self.assertIsNotNone(site)
		assert site is not None
		worker.position = pygame.Vector2(
			(site.cell[0] - 0.5) * TILE_SIZE,
			(site.cell[1] + site.height / 2) * TILE_SIZE,
		)
		self.game.entities = [worker]
		worker.auto_task = True
		self.game.world.empires["Team 1"].resources.update(wood=0, stone=0)
		self.game._queue_worker_order(worker, "build", site.cell)

		self.game._update_workers(8.0)

		self.assertFalse(site.complete)
		self.assertEqual(site.progress, 0)
		self.assertEqual(worker.job_failure_reason, "missing_materials")
		self.assertTrue(self.game._cancel_construction(site))
		self.assertNotIn(site.cell, self.game.world.buildings)

	def test_workshop_production_updates_the_resource_ledger(self) -> None:
		base = self.game.world.empires["Team 1"].base_cell
		workshop = None
		for radius in range(1, 15):
			for y in range(base[1] - radius, base[1] + radius + 1):
				for x in range(base[0] - radius, base[0] + radius + 1):
					cell = (x, y)
					if max(abs(x - base[0]), abs(y - base[1])) != radius:
						continue
					if self.game.world.place_building(
						cell, "workshop", self.game.entities, "Team 1"
					):
						workshop = self.game.world.buildings[cell]
						break
				if workshop is not None:
					break
			if workshop is not None:
				break
		self.assertIsNotNone(workshop)
		assert workshop is not None
		empire = self.game.world.empires["Team 1"]
		initial_wood = empire.resources["wood"]
		self.assertTrue(self.game._queue_recipe(workshop, "planks"))
		self.assertEqual(empire.resources["wood"], initial_wood - 2)
		workshop.production_queue.set_mode("repeat")

		self.game._update_production(6.0)
		self.assertEqual(empire.resources["planks"], 2)
		self.assertEqual(empire.resources["wood"], initial_wood - 6)
		self.game._update_production(3.0)
		self.assertEqual(empire.resources["planks"], 3)
		self.assertFalse(workshop.production_queue.orders)

	def test_soldier_deals_damage_to_an_enemy_unit(self) -> None:
		attacker = next(
			unit
			for unit in self.game.entities
			if unit.team_name == "Team 1" and unit.role == "soldier"
		)
		target = next(
			unit
			for unit in self.game.entities
			if unit.team_name != "Team 1" and unit.role == "soldier"
		)
		attacker.position = pygame.Vector2(500, 500)
		target.position = pygame.Vector2(550, 500)
		target.hp = 10
		for unit in self.game.entities:
			unit.selected = False
		attacker.selected = True
		self.assertTrue(self.game._issue_context_order((11, 10), target.position))
		self.game.entities = [attacker, target]

		self.game._update_combat(1 / self.game.ticks_per_second)
		self.game._remove_dead_entities()

		self.assertNotIn(target, self.game.entities)

	def test_regenerating_map_recreates_the_seeded_empires(self) -> None:
		self.game.seed_buffer = "9031"
		with patch.object(
			self.game.world, "regenerate", wraps=self.game.world.regenerate
		) as regenerate:
			self.game._regenerate_map()
		regenerate.assert_called_once()

		self.assertEqual(self.game.world.seed, 9031)
		self.assertGreaterEqual(len(self.game.world.empires), 2)
		self.assertEqual(
			{unit.team_name for unit in self.game.entities},
			set(self.game.world.empires),
		)
		class PressedKeys:
			def __getitem__(self, key: int) -> bool:
				return key == pygame.K_d

		with patch("pygame.key.get_pressed", return_value=PressedKeys()):
			self.assertTrue(self.game._scroll_camera_by_keys(0.1))
		self.assertTrue(self.game.world.camera_manual)

	def test_simulation_uses_a_fixed_tps_step(self) -> None:
		stats = self.game.simulation_clock.advance(1 / self.game.ticks_per_second)
		self.assertEqual(stats.simulation_steps, 1)

	def test_render_handles_empires_roles_health_and_scaled_trees(self) -> None:
		self.game._draw_game()


if __name__ == "__main__":
	unittest.main()
