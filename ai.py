"""Lightweight deterministic policies for non-player combat units."""

from __future__ import annotations

from collections.abc import Sequence

from api import Entity


class OpponentAI:
	"""Select hostile units while keeping player units under direct control."""

	def __init__(self, player_team: str = "Team 1", player_aggro_range: float = 300.0) -> None:
		self.player_team = player_team
		self.player_aggro_range = player_aggro_range

	def choose_posture(
		self,
		worker_count: int,
		military_count: int,
		resources: dict[str, int],
		threatened: bool,
	) -> str:
		if threatened:
			return "defend"
		attack_threshold = max(4, worker_count // 2)
		if (
			military_count >= attack_threshold
			and resources.get("food", 0) >= 50
			and resources.get("wood", 0) >= 25
		):
			return "attack"
		return "develop"

	def can_engage(
		self,
		unit: Entity,
		target: Entity,
		posture: str,
		base_position: tuple[float, float] | None = None,
	) -> bool:
		if unit.team_name == self.player_team:
			return (
				unit.position.distance_squared_to(target.position)
				<= self.player_aggro_range**2
			)
		if posture == "attack":
			return True
		if posture == "defend":
			return (
				base_position is not None
				and target.position.distance_squared_to(base_position) <= 360.0**2
			)
		return unit.position.distance_squared_to(target.position) <= 240.0**2

	def choose_target(
		self,
		unit: Entity,
		entities: Sequence[Entity],
		posture: str = "attack",
		base_position: tuple[float, float] | None = None,
	) -> Entity | None:
		hostiles = [
			candidate
			for candidate in entities
			if candidate is not unit
			and candidate.team_name != unit.team_name
			and candidate.hp > 0
			and self.can_engage(unit, candidate, posture, base_position)
		]
		if not hostiles:
			return None

		if unit.team_name != self.player_team:
			player_targets = [
				candidate
				for candidate in hostiles
				if candidate.team_name == self.player_team
			]
			if player_targets:
				hostiles = player_targets

		return min(
			hostiles,
			key=lambda candidate: unit.position.distance_squared_to(candidate.position),
			default=None,
		)

	def choose_training_role(
		self,
		worker_count: int,
		soldier_count: int,
		archer_count: int,
		queued_roles: Sequence[str],
		resources: dict[str, int],
		has_barracks: bool,
		has_archery_range: bool,
	) -> str | None:
		queued_workers = queued_roles.count("villager")
		if worker_count + queued_workers < 6 and resources.get("food", 0) >= 20:
			return "villager"

		queued_soldiers = queued_roles.count("soldier")
		queued_archers = queued_roles.count("archer")
		if resources.get("food", 0) < 25:
			return None
		if has_barracks and resources.get("wood", 0) >= 10:
			if soldier_count + queued_soldiers <= archer_count + queued_archers:
				return "soldier"
		if has_archery_range and resources.get("wood", 0) >= 15:
			return "archer"
		if has_barracks and resources.get("wood", 0) >= 10:
			return "soldier"
		return None
