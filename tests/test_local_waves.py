"""Offline tests for the bounded queue. Times are monotonic seconds."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_waves import LocalWaveQueue


class LocalWaveQueueTests(unittest.TestCase):
    def test_first_immediate_next_at_fifteen_seconds(self):
        queue = LocalWaveQueue(range(7), 5)
        queue.stage(100)
        self.assertEqual(queue.take(100), list(range(5)))
        queue.stage(114.99)
        self.assertEqual(queue.waiting, 0)
        self.assertIsNone(queue.take(114.99))
        queue.stage(115)
        self.assertEqual(queue.take(115), [5, 6])
        self.assertFalse(queue)

    def test_full_local_queue_keeps_excess_input_in_order(self):
        queue = LocalWaveQueue(range(211), 5)
        queue.stage(0)
        taken = queue.take(0)
        for step in range(1, 42):
            queue.stage(step * 15)
            self.assertEqual(queue.waiting, min(step, 40))
        self.assertEqual(len(queue), 206)
        self.assertEqual(queue.waiting, 40)
        now = 630
        while queue:
            queue.stage(now)
            taken.extend(queue.take(now))
            self.assertIsNone(queue.take(now))
            self.assertIsNone(queue.take(now + 14.99))
            self.assertLessEqual(queue.waiting, 40)
            now += 15
        self.assertEqual(taken, list(range(211)))

    def test_backlog_cannot_override_cooldown(self):
        queue = LocalWaveQueue(range(15), 5)
        queue.stage(0)
        queue.take(0)
        queue.stage(15)
        queue.stage(30)
        queue.defer_until(42)
        self.assertEqual(queue.delay(30), 12)
        self.assertIsNone(queue.take(41.9))
        self.assertEqual(queue.take(42), list(range(5, 10)))
        self.assertIsNone(queue.take(56.9))
        self.assertEqual(queue.take(57), list(range(10, 15)))

    def test_appended_item_keeps_position_and_waits_after_idle(self):
        queue = LocalWaveQueue(["a", "b"], 2)
        queue.stage(0)
        queue.append("c")
        self.assertEqual(queue.take(0), ["a", "b"])
        queue.stage(15)
        self.assertEqual(queue.take(15), ["c"])
        queue.append("d")
        queue.stage(18)
        self.assertIsNone(queue.take(18))
        queue.stage(30)
        self.assertEqual(queue.take(30), ["d"])
        self.assertFalse(queue)


if __name__ == "__main__":
    unittest.main()
