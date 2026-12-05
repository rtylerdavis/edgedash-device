"""When the lock watcher keeps the Edge on."""

import datetime
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import edge_device as dev  # noqa: E402

D = datetime.datetime


class QuietHours(unittest.TestCase):
    NIGHT = {"quiet_start": "23:00", "quiet_end": "08:00"}

    def test_across_midnight(self):
        self.assertEqual(dev.quiet_since(D(2026, 12, 5, 23, 30), self.NIGHT), D(2026, 12, 5, 23, 0))
        self.assertEqual(dev.quiet_since(D(2026, 12, 6, 7, 59), self.NIGHT), D(2026, 12, 5, 23, 0))
        self.assertIsNone(dev.quiet_since(D(2026, 12, 6, 8, 0), self.NIGHT))
        self.assertIsNone(dev.quiet_since(D(2026, 12, 6, 12, 0), self.NIGHT))

    def test_within_a_day_and_none(self):
        day = {"quiet_start": "13:00", "quiet_end": "14:00"}
        self.assertEqual(dev.quiet_since(D(2026, 12, 5, 13, 30), day), D(2026, 12, 5, 13, 0))
        self.assertIsNone(dev.quiet_since(D(2026, 12, 5, 14, 0), day))
        self.assertIsNone(dev.quiet_since(D(2026, 12, 5, 13, 30),
                                          {"quiet_start": "13:00", "quiet_end": "13:00"}))
        self.assertIsNone(dev.quiet_since(D(2026, 12, 5, 13, 30), {}))


class WantsPicture(unittest.TestCase):
    ON = {"enabled": True, "quiet_start": "23:00", "quiet_end": "08:00", "quiet_off_minutes": 30}

    def test_unlocked_is_always_on(self):
        self.assertTrue(dev.wants_picture(False, D(2026, 12, 5), D(2026, 12, 5, 2, 0), None))

    def test_locked_without_a_lock_screen_goes_dark(self):
        # Upstream Edge Dash has no lock_screen setting: the watcher stops the kiosk.
        now = D(2026, 12, 5, 12, 0)
        self.assertFalse(dev.wants_picture(True, now, now, None))
        self.assertFalse(dev.wants_picture(True, now, now, {"enabled": False}))

    def test_lock_screen_stays_on_until_quiet_hours_have_run_a_while(self):
        locked = D(2026, 12, 5, 22, 0)
        self.assertTrue(dev.wants_picture(True, locked, D(2026, 12, 5, 22, 59), self.ON))
        self.assertTrue(dev.wants_picture(True, locked, D(2026, 12, 5, 23, 29), self.ON))
        self.assertFalse(dev.wants_picture(True, locked, D(2026, 12, 5, 23, 30), self.ON))
        self.assertTrue(dev.wants_picture(True, locked, D(2026, 12, 6, 8, 0), self.ON))

    def test_locked_inside_quiet_hours_counts_from_the_lock(self):
        locked = D(2026, 12, 6, 1, 0)
        self.assertTrue(dev.wants_picture(True, locked, D(2026, 12, 6, 1, 29), self.ON))
        self.assertFalse(dev.wants_picture(True, locked, D(2026, 12, 6, 1, 30), self.ON))


if __name__ == "__main__":
    unittest.main()
