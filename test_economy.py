import unittest

from economy import (
	ITEM_DEFINITIONS,
	Inventory,
	ProductionQueue,
	RECIPES,
	ResourceLedger,
	Storage,
)


class EconomyTests(unittest.TestCase):
	def test_inventory_transfer_respects_capacity_without_losing_items(self) -> None:
		source = Inventory(capacity=20, items={"wood": 12})
		destination = Inventory(capacity=5)

		transferred = source.transfer_to(destination, "wood", 9)

		self.assertEqual(transferred, 5)
		self.assertEqual(source.items["wood"], 7)
		self.assertEqual(destination.items["wood"], 5)
		self.assertEqual(source.total + destination.total, 12)

	def test_inventory_splits_aggregated_counts_into_valid_stacks(self) -> None:
		inventory = Inventory(capacity=250, items={"wood": 230})

		self.assertEqual(inventory.stacks("wood"), (100, 100, 30))
		self.assertEqual(ITEM_DEFINITIONS["wood"].category, "material")

	def test_storage_filter_and_capacity_are_enforced(self) -> None:
		source = Inventory(capacity=20, items={"wood": 8, "stone": 4})
		storage = Storage(capacity=6, accepted_items={"wood"})

		self.assertEqual(storage.store_from(source, "stone", 4), 0)
		self.assertEqual(storage.store_from(source, "wood", 8), 6)
		self.assertEqual(source.items, {"wood": 2, "stone": 4})
		self.assertEqual(storage.items, {"wood": 6})

	def test_resource_ledger_rejects_negative_and_unknown_balances(self) -> None:
		ledger = ResourceLedger({"wood": 3})

		with self.assertRaises(ValueError):
			ledger.adjust("wood", -4)
		with self.assertRaises(ValueError):
			ledger.update({"stone": -1})
		with self.assertRaises(ValueError):
			ledger["gold"] = 1
		self.assertEqual(ledger, {"wood": 3})

	def test_production_queue_reserves_inputs_and_waits_for_output_space(self) -> None:
		inventory = Inventory(capacity=3, items={"wood": 2, "stone": 1})
		queue = ProductionQueue()
		self.assertTrue(queue.enqueue(RECIPES["planks"], inventory))
		self.assertFalse(queue.enqueue(RECIPES["planks"], inventory))
		self.assertEqual(inventory.items, {"stone": 1})

		self.assertEqual(queue.update(3.0, inventory), 1)
		self.assertEqual(inventory.items, {"stone": 1, "planks": 1})
		self.assertFalse(queue.orders)

	def test_production_mode_and_invalid_recipe_amounts_are_validated(self) -> None:
		queue = ProductionQueue()
		with self.assertRaises(ValueError):
			queue.set_mode("invalid")
		with self.assertRaises(ValueError):
			Inventory().add("wood", -1)

	def test_repeat_mode_repeats_until_inputs_run_out(self) -> None:
		inventory = Inventory(capacity=20, items={"wood": 6})
		queue = ProductionQueue()
		queue.set_mode("repeat")
		self.assertTrue(queue.enqueue(RECIPES["planks"], inventory))

		self.assertEqual(queue.update(6.0, inventory), 2)
		self.assertEqual(inventory.items, {"planks": 2})
		self.assertEqual(queue.update(3.0, inventory), 1)
		self.assertEqual(inventory.items, {"planks": 3})
		self.assertFalse(queue.orders)


if __name__ == "__main__":
	unittest.main()
