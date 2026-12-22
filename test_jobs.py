import unittest
from dataclasses import dataclass

from jobs import JobSystem, WorkJob


@dataclass(eq=False)
class Worker:
	role: str = "villager"


class JobSystemTests(unittest.TestCase):
	def test_exclusive_reservation_has_single_owner_and_releases(self) -> None:
		system = JobSystem()
		first, second = Worker(), Worker()
		job = WorkJob("wood", (3, 4))

		self.assertTrue(system.reserve(first, job, now=0))
		self.assertFalse(system.reserve(second, job, now=0))
		self.assertTrue(system.is_reserved_by_other(second, "wood", (3, 4)))
		self.assertEqual(system.release(first), job)
		self.assertTrue(system.reserve(second, job, now=1))

	def test_reservations_expire_and_preferences_gate_automatic_jobs(self) -> None:
		system = JobSystem()
		worker = Worker()
		job = WorkJob("stone", (2, 1))
		system.set_priority(worker, "stone", 4)
		self.assertEqual(system.priority_for(worker, "stone"), 4)
		system.set_enabled(worker, "stone", False)
		self.assertFalse(system.reserve(worker, job, now=0))
		self.assertTrue(system.reserve(worker, job, now=0, respect_toggle=False))
		system.release(worker)

		system.set_enabled(worker, "stone", True)
		self.assertTrue(system.reserve(worker, job, now=0, timeout_seconds=2))
		self.assertEqual(system.expire(1.9), ())
		self.assertEqual(system.expire(2), (worker,))
		self.assertIsNone(system.assigned_job(worker))

	def test_jobs_reject_invalid_priorities_and_roles(self) -> None:
		system = JobSystem()
		worker = Worker(role="soldier")
		with self.assertRaises(ValueError):
			WorkJob("wood", (0, 0), priority=5)
		with self.assertRaises(ValueError):
			system.set_priority(worker, "wood", 0)
		self.assertFalse(system.reserve(worker, WorkJob("wood", (0, 0)), now=0))


if __name__ == "__main__":
	unittest.main()
