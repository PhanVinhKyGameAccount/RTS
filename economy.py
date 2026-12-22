"""Item containers, recipes, and small transactional production queues."""

from __future__ import annotations

from dataclasses import dataclass, field


def _validate_amount(amount: int) -> None:
	if isinstance(amount, bool) or not isinstance(amount, int) or amount < 0:
		raise ValueError("Item amounts must be non-negative integers.")


@dataclass(frozen=True)
class ItemDefinition:
	item_id: str
	category: str
	stack_limit: int
	weight: float = 1.0

	def __post_init__(self) -> None:
		if not self.item_id or not self.category:
			raise ValueError("Items require an ID and category.")
		_validate_amount(self.stack_limit)
		if self.stack_limit == 0 or self.weight <= 0:
			raise ValueError("Item stack limits and weight must be positive.")


ITEM_DEFINITIONS = {
	"wood": ItemDefinition("wood", "material", 100),
	"stone": ItemDefinition("stone", "mineral", 100),
	"food": ItemDefinition("food", "food", 100),
	"planks": ItemDefinition("planks", "crafted", 100),
}


class Inventory:
	def __init__(
		self,
		capacity: int = 100,
		items: dict[str, int] | None = None,
	) -> None:
		_validate_amount(capacity)
		self.capacity = capacity
		self.items: dict[str, int] = {}
		for item, amount in (items or {}).items():
			_validate_amount(amount)
			if item not in ITEM_DEFINITIONS:
				raise ValueError(f"Unknown item: {item}")
			self.items[item] = amount
		if self.total > capacity:
			raise ValueError("Initial items exceed inventory capacity.")

	@property
	def total(self) -> int:
		return sum(self.items.values())

	@property
	def available_capacity(self) -> int:
		return self.capacity - self.total

	def stacks(self, item: str) -> tuple[int, ...]:
		if item not in ITEM_DEFINITIONS:
			raise ValueError(f"Unknown item: {item}")
		remaining = self.items.get(item, 0)
		stack_limit = ITEM_DEFINITIONS[item].stack_limit
		stacks: list[int] = []
		while remaining:
			stack = min(remaining, stack_limit)
			stacks.append(stack)
			remaining -= stack
		return tuple(stacks)

	def add(self, item: str, amount: int) -> int:
		_validate_amount(amount)
		if item not in ITEM_DEFINITIONS:
			raise ValueError(f"Unknown item: {item}")
		current = self.items.get(item, 0)
		accepted = min(
			amount,
			self.available_capacity,
		)
		if accepted:
			self.items[item] = current + accepted
		return accepted

	def remove(self, item: str, amount: int) -> int:
		_validate_amount(amount)
		if item not in ITEM_DEFINITIONS:
			raise ValueError(f"Unknown item: {item}")
		removed = min(amount, self.items.get(item, 0))
		if removed:
			remaining = self.items[item] - removed
			if remaining:
				self.items[item] = remaining
			else:
				del self.items[item]
		return removed

	def transfer_to(self, destination: Inventory, item: str, amount: int) -> int:
		_validate_amount(amount)
		available = min(amount, self.items.get(item, 0))
		accepted = destination.add(item, available)
		self.remove(item, accepted)
		return accepted


class ResourceLedger(dict[str, int]):
	def __init__(self, values: dict[str, int] | None = None) -> None:
		super().__init__()
		if values:
			self.update(values)

	def __setitem__(self, item: str, amount: int) -> None:
		if item not in ITEM_DEFINITIONS:
			raise ValueError(f"Unknown item: {item}")
		_validate_amount(amount)
		super().__setitem__(item, amount)

	def update(self, values: dict[str, int] | None = None, **kwargs: int) -> None:
		updates = dict(values or {})
		updates.update(kwargs)
		for item, amount in updates.items():
			if item not in ITEM_DEFINITIONS:
				raise ValueError(f"Unknown item: {item}")
			_validate_amount(amount)
		for item, amount in updates.items():
			self[item] = amount

	def adjust(self, item: str, delta: int) -> None:
		if isinstance(delta, bool) or not isinstance(delta, int):
			raise ValueError("Resource changes must be integers.")
		current = self.get(item, 0)
		if current + delta < 0:
			raise ValueError(f"Insufficient {item} in resource ledger.")
		self[item] = current + delta


class Storage(Inventory):
	def __init__(
		self,
		capacity: int = 5000,
		accepted_items: set[str] | frozenset[str] | None = None,
		priority: int = 1,
		items: dict[str, int] | None = None,
	) -> None:
		if isinstance(priority, bool) or not isinstance(priority, int) or not 1 <= priority <= 4:
			raise ValueError("Storage priority must be between 1 and 4.")
		self.accepted_items = (
			frozenset(ITEM_DEFINITIONS)
			if accepted_items is None
			else frozenset(accepted_items)
		)
		unknown = self.accepted_items - ITEM_DEFINITIONS.keys()
		if unknown:
			raise ValueError(f"Unknown storage filters: {sorted(unknown)}")
		self.priority = priority
		super().__init__(capacity, items)
		if any(item not in self.accepted_items for item in self.items):
			raise ValueError("Initial items do not match storage filters.")

	def add(self, item: str, amount: int) -> int:
		if item not in self.accepted_items:
			_validate_amount(amount)
			if item not in ITEM_DEFINITIONS:
				raise ValueError(f"Unknown item: {item}")
			return 0
		return super().add(item, amount)

	def store_from(self, source: Inventory, item: str, amount: int) -> int:
		return source.transfer_to(self, item, amount)


@dataclass(frozen=True)
class Recipe:
	name: str
	inputs: dict[str, int]
	outputs: dict[str, int]
	duration_seconds: float
	station: str = "workshop"

	def __post_init__(self) -> None:
		if not self.name or not self.station or self.duration_seconds <= 0:
			raise ValueError("Recipes require a name, station, and positive duration.")
		if not self.inputs or not self.outputs:
			raise ValueError("Recipes require inputs and outputs.")
		for item_amounts in (self.inputs, self.outputs):
			for item, amount in item_amounts.items():
				if item not in ITEM_DEFINITIONS:
					raise ValueError(f"Unknown recipe item: {item}")
				_validate_amount(amount)
				if amount == 0:
					raise ValueError("Recipe amounts must be positive.")


RECIPES = {
	"planks": Recipe("planks", {"wood": 2}, {"planks": 1}, 3.0, "workshop"),
}
BUILDING_RECIPES = {
	"workshop": frozenset(RECIPES),
}


@dataclass
class ProductionOrder:
	recipe: Recipe
	remaining_seconds: float


@dataclass
class ProductionQueue:
	mode: str = "once"
	orders: list[ProductionOrder] = field(default_factory=list)

	def set_mode(self, mode: str) -> None:
		if mode not in ("once", "repeat"):
			raise ValueError("Production mode must be 'once' or 'repeat'.")
		self.mode = mode

	def enqueue(self, recipe: Recipe, inventory: Inventory) -> bool:
		if any(
			inventory.items.get(item, 0) < amount
			for item, amount in recipe.inputs.items()
		):
			return False
		for item, amount in recipe.inputs.items():
			inventory.remove(item, amount)
		self.orders.append(ProductionOrder(recipe, recipe.duration_seconds))
		return True

	def update(self, dt: float, inventory: Inventory) -> int:
		if dt < 0:
			raise ValueError("Production time cannot be negative.")
		completed = 0
		while self.orders:
			order = self.orders[0]
			if order.remaining_seconds > 0:
				if dt <= 0:
					break
				elapsed = min(dt, order.remaining_seconds)
				order.remaining_seconds -= elapsed
				dt -= elapsed
				if order.remaining_seconds > 0:
					break
			if inventory.available_capacity < sum(order.recipe.outputs.values()):
				break
			for item, amount in order.recipe.outputs.items():
				inventory.add(item, amount)
			completed += 1
			if self.mode == "repeat" and all(
				inventory.items.get(item, 0) >= amount
				for item, amount in order.recipe.inputs.items()
			):
				for item, amount in order.recipe.inputs.items():
					inventory.remove(item, amount)
				order.remaining_seconds = order.recipe.duration_seconds
				if dt <= 0:
					break
				continue
			self.orders.pop(0)
		return completed
