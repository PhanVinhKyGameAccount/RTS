"""Work-job definitions, per-worker preferences, and expiring reservations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Hashable


@dataclass(frozen=True)
class WorkJob:
	kind: str
	target: Hashable
	priority: int = 2
	required_role: str = "villager"
	exclusive: bool = True

	def __post_init__(self) -> None:
		if not self.kind:
			raise ValueError("Job kind cannot be empty.")
		if isinstance(self.priority, bool) or not isinstance(self.priority, int) or not 1 <= self.priority <= 4:
			raise ValueError("Job priority must be between 1 and 4.")


class JobSystem:
	def __init__(self) -> None:
		self._enabled: dict[Hashable, dict[str, bool]] = {}
		self._priorities: dict[Hashable, dict[str, int]] = {}
		self._assignments: dict[Hashable, tuple[WorkJob, float]] = {}
		self._reservations: dict[tuple[str, Hashable], set[Hashable]] = {}

	def set_enabled(self, worker: Hashable, kind: str, enabled: bool) -> None:
		if not kind:
			raise ValueError("Job kind cannot be empty.")
		self._enabled.setdefault(worker, {})[kind] = bool(enabled)
		if not enabled:
			current = self._assignments.get(worker)
			if current is not None and current[0].kind == kind:
				self.release(worker)

	def is_enabled(self, worker: Hashable, kind: str) -> bool:
		return self._enabled.get(worker, {}).get(kind, True)

	def set_priority(self, worker: Hashable, kind: str, priority: int) -> None:
		if isinstance(priority, bool) or not isinstance(priority, int) or not 1 <= priority <= 4:
			raise ValueError("Job priority must be between 1 and 4.")
		self._priorities.setdefault(worker, {})[kind] = priority

	def priority_for(self, worker: Hashable, kind: str) -> int:
		return self._priorities.get(worker, {}).get(kind, 2)

	def reserve(
		self,
		worker: Hashable,
		job: WorkJob,
		now: float,
		timeout_seconds: float = 30.0,
		respect_toggle: bool = True,
	) -> bool:
		if timeout_seconds <= 0:
			raise ValueError("Reservation timeout must be positive.")
		if getattr(worker, "role", None) != job.required_role:
			return False
		if respect_toggle and not self.is_enabled(worker, job.kind):
			return False
		key = (job.kind, job.target)
		owners = self._reservations.get(key, set())
		if job.exclusive and any(owner != worker for owner in owners):
			return False
		self.release(worker)
		self._reservations.setdefault(key, set()).add(worker)
		self._assignments[worker] = (job, now + timeout_seconds)
		return True

	def refresh(self, worker: Hashable, now: float, timeout_seconds: float = 30.0) -> bool:
		current = self._assignments.get(worker)
		if current is None or timeout_seconds <= 0:
			return False
		self._assignments[worker] = (current[0], now + timeout_seconds)
		return True

	def release(self, worker: Hashable) -> WorkJob | None:
		assignment = self._assignments.pop(worker, None)
		if assignment is None:
			return None
		job = assignment[0]
		key = (job.kind, job.target)
		owners = self._reservations.get(key)
		if owners is not None:
			owners.discard(worker)
			if not owners:
				del self._reservations[key]
		return job

	def is_reserved_by_other(self, worker: Hashable, kind: str, target: Hashable) -> bool:
		return any(
			owner != worker
			for owner in self._reservations.get((kind, target), set())
		)

	def assigned_job(self, worker: Hashable) -> WorkJob | None:
		assignment = self._assignments.get(worker)
		return None if assignment is None else assignment[0]

	def expire(self, now: float) -> tuple[Hashable, ...]:
		expired = tuple(
			worker
			for worker, (_, deadline) in self._assignments.items()
			if deadline <= now
		)
		for worker in expired:
			self.release(worker)
		return expired

	def clear(self) -> None:
		self._assignments.clear()
		self._reservations.clear()
		self._enabled.clear()
		self._priorities.clear()
