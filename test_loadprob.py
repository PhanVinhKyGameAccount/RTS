import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from loadprob import TileSet


class TileSetAssetTests(unittest.TestCase):
	@classmethod
	def setUpClass(cls) -> None:
		pygame.init()
		pygame.display.quit()

	@classmethod
	def tearDownClass(cls) -> None:
		pygame.quit()

	def test_pack_terrain_and_props_load_without_a_display(self) -> None:
		self.assertIsNone(pygame.display.get_surface())

		tiles = TileSet()

		self.assertTrue(tiles.images["grass"].get_flags() & pygame.SRCALPHA)
		self.assertEqual(len(tiles._terrain_variants["grass"]), 6)
		self.assertEqual(len(tiles.props["tree"]), 4)
		self.assertEqual(len(tiles.props["rock"]), 5)

	def test_building_sprites_accept_game_team_names(self) -> None:
		tiles = TileSet()

		self.assertIsNotNone(tiles.building_sprites["Team 1", "house"])
		self.assertIsNotNone(tiles.building_sprites["Team 2", "barracks"])
		self.assertIsNotNone(tiles.building_sprites["Team 1", "town_center"])


if __name__ == "__main__":
	unittest.main()
