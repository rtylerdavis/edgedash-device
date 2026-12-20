"""When the lock watcher keeps the Edge on."""

import datetime
import os
import pathlib
import select
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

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


class ScreenSaverLines(unittest.TestCase):
    def test_states_from_gdbus_monitor(self):
        lines = [b"/ScreenSaver: org.freedesktop.ScreenSaver.ActiveChanged (true,)",
                 b"/ScreenSaver: org.freedesktop.ScreenSaver.SomethingElse ()",
                 b"/ScreenSaver: org.freedesktop.ScreenSaver.ActiveChanged (false,)"]
        self.assertEqual(dev.screensaver_states(lines), [True, False])
        self.assertEqual(dev.screensaver_states([]), [])

    def test_gnome_has_its_own(self):
        lines = [b"/org/gnome/ScreenSaver: org.gnome.ScreenSaver.ActiveChanged (true,)",
                 b"/org/gnome/ScreenSaver: org.gnome.ScreenSaver.WakeUpScreen ()",
                 b"/org/gnome/ScreenSaver: org.gnome.ScreenSaver.ActiveChanged (false,)"]
        self.assertEqual(dev.screensaver_states(lines, dev.GnomeScreenSaverLock.name),
                         [True, False])
        # Each source reads only its own interface.
        self.assertEqual(dev.screensaver_states(lines), [])


def message(obj, op, payload=b""):
    return struct.pack("II", obj, ((8 + len(payload)) << 16) | op) + payload


class FakeHyprland(threading.Thread):
    """Just enough of a compositor: globals, sync, and the lock notifier."""

    def __init__(self, sock, interfaces, locked_at_start=False):
        super().__init__(daemon=True)
        self.sock, self.interfaces, self.locked_at_start = sock, interfaces, locked_at_start
        self.registry = self.notifier = self.notification = None

    def run(self):
        buf = b""
        while True:
            try:
                data = self.sock.recv(4096)
            except OSError:
                return
            if not data:
                return
            buf += data
            while len(buf) >= 8:
                obj, word = struct.unpack_from("II", buf)
                size, op = word >> 16, word & 0xFFFF
                if len(buf) < size:
                    break
                p, buf = buf[8:size], buf[size:]
                if obj == 1 and op == 1:                          # get_registry
                    self.registry = struct.unpack_from("I", p)[0]
                    for name, interface in enumerate(self.interfaces, 1):
                        self.sock.sendall(message(self.registry, 0, struct.pack("I", name)
                                                  + dev.LeaseClient.string(interface)
                                                  + struct.pack("I", 1)))
                elif obj == 1 and op == 0:                        # sync
                    self.sock.sendall(message(struct.unpack_from("I", p)[0], 0, b"\0" * 4))
                elif obj == self.registry and op == 0:            # bind: new_id last
                    self.notifier = struct.unpack_from("I", p, len(p) - 4)[0]
                elif obj == self.notifier and op == 1:            # get_lock_notification
                    self.notification = struct.unpack_from("I", p)[0]
                    if self.locked_at_start:
                        self.sock.sendall(message(self.notification, 0))

    def send_event(self, locked):
        self.sock.sendall(message(self.notification, 0 if locked else 1))


class HyprlandLock(unittest.TestCase):
    def connect(self, interfaces, locked_at_start=False):
        ours, theirs = socket.socketpair()
        self.addCleanup(theirs.close)
        fake = FakeHyprland(theirs, interfaces, locked_at_start)
        fake.start()
        return dev.HyprlandLock(sock=ours), fake

    def read_states(self, lock, count):
        states = []
        while len(states) < count:
            ready, _, _ = select.select([lock], [], [], 5)
            self.assertTrue(ready, "no event within 5 s")
            states += lock.read()
        return states

    def test_locks_and_unlocks(self):
        lock, fake = self.connect(["wl_compositor", "hyprland_lock_notifier_v1", "wl_shm"])
        self.addCleanup(lock.sock.close)
        self.assertFalse(lock.locked)
        fake.send_event(True)
        fake.send_event(False)
        fake.send_event(True)
        self.assertEqual(self.read_states(lock, 3), [True, False, True])

    def test_already_locked(self):
        lock, _ = self.connect(["hyprland_lock_notifier_v1"], locked_at_start=True)
        self.addCleanup(lock.sock.close)
        self.assertTrue(lock.locked)

    def test_a_compositor_without_it(self):
        with self.assertRaises(LookupError):
            self.connect(["wl_compositor", "wp_drm_lease_device_v1"])

    def test_the_compositor_going_away(self):
        lock, fake = self.connect(["hyprland_lock_notifier_v1"])
        self.addCleanup(lock.sock.close)
        # shutdown(), not just close(): the fake's thread is blocked reading
        # it, and a close alone would not end the connection.
        fake.sock.shutdown(socket.SHUT_RDWR)
        ready, _, _ = select.select([lock], [], [], 5)
        self.assertTrue(ready)
        self.assertIsNone(lock.read())


class SleepLines(unittest.TestCase):
    def test_states_from_gdbus_monitor(self):
        lines = [b"/org/freedesktop/login1: org.freedesktop.login1.Manager.PrepareForSleep (true,)",
                 b"/org/freedesktop/login1: org.freedesktop.login1.Manager.SessionNew "
                 b"('3', objectpath '/org/freedesktop/login1/session/_33')",
                 b"/org/freedesktop/login1: org.freedesktop.login1.Manager.PrepareForSleep (false,)"]
        self.assertEqual(dev.sleep_states(lines), [True, False])
        self.assertEqual(dev.sleep_states([]), [])


class FakeSource:
    """Ready while it has batches; read() hands out the next one and notes it."""

    def __init__(self, name, events, locked=False):
        self.r, self.w = os.pipe()
        self.name, self.events, self.locked = name, events, locked
        self.batches = []

    def feed(self, *batches):
        for batch in batches:
            self.batches.append(batch)
            os.write(self.w, b"x")

    def fileno(self):
        return self.r

    def read(self):
        os.read(self.r, 1)
        batch = self.batches.pop(0)
        self.events.append((self.name, batch))
        if not self.batches and self.then:
            self.then()
        return batch

    def take(self):
        self.events.append("take")

    def release(self):
        self.events.append("release")

    def close(self):
        os.close(self.r)
        os.close(self.w)


class Suspend(unittest.TestCase):
    """lock_watch() with fake sources: the sleep batches come first, then the
    lock's, then the lock source goes away and lock_watch() returns."""

    def setUp(self):
        # Never the real one: a dashboard that runs here would follow it.
        runtime = tempfile.TemporaryDirectory()
        self.addCleanup(runtime.cleanup)
        environment = mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": runtime.name})
        environment.start()
        self.addCleanup(environment.stop)

    def watch(self, sleep_batches, lock_batches=(), locked=False, kiosk_active=True):
        events = []
        self.told = []              # was the "locked" file there, at each systemctl call
        lock = FakeSource("lock", events, locked)
        sleep = FakeSource("sleep", events)
        sleep.then = lambda: lock.feed(*lock_batches, None)
        lock.then = None
        sleep.feed(*sleep_batches)

        def fake_run(args, **_kwargs):
            self.told.append((args[2], dev.locked_file().exists()))
            if args[2] != "is-active":
                events.append(args[2])
            return subprocess.CompletedProcess(args, 0 if kiosk_active else 3, "", "")
        for name, value in (("lock_source", lambda: lock), ("sleep_watch", lambda: sleep),
                            ("lock_settings", lambda: None), ("log", lambda _m: None)):
            self.addCleanup(setattr, dev, name, getattr(dev, name))
            setattr(dev, name, value)
        self.addCleanup(setattr, dev.subprocess, "run", dev.subprocess.run)
        dev.subprocess.run = fake_run
        self.assertEqual(dev.lock_watch(), 1)
        return events[:-1]          # without the lock source going away

    def test_stopped_before_and_started_after(self):
        self.assertEqual(self.watch([[True], [False]]),
                         [("sleep", [True]), "stop", "release",
                          ("sleep", [False]), "take", "start"])

    def test_locked_through_the_resume_it_waits_for_the_unlock(self):
        self.assertEqual(self.watch([[True], [False]], [[False]], locked=True),
                         ["stop", ("sleep", [True]), "release", ("sleep", [False]), "take",
                          ("lock", [False]), "start"])

    def test_nothing_to_stop(self):
        self.assertEqual(self.watch([[True, False]], kiosk_active=False),
                         [("sleep", [True, False]), "release", "take"])


class LockedFile(Suspend):
    """The file the dashboard's own lock screen goes by."""

    def test_there_while_locked(self):
        self.watch([[]], [[True], [False]])
        self.assertEqual(self.told, [("is-active", True), ("stop", True), ("start", False)])
        self.assertFalse(dev.locked_file().exists())

    def test_a_session_locked_already(self):
        self.watch([[]], locked=True)
        self.assertEqual(self.told, [("is-active", True), ("stop", True)])
        self.assertTrue(dev.locked_file().exists())

    def test_one_left_behind_goes_away(self):
        dev.locked_file().parent.mkdir()
        dev.locked_file().touch()
        self.watch([[]])
        self.assertFalse(dev.locked_file().exists())

    def test_without_a_place_for_it_the_watcher_goes_on(self):
        del os.environ["XDG_RUNTIME_DIR"]
        with mock.patch.object(dev, "locked_file", side_effect=KeyError("XDG_RUNTIME_DIR")):
            dev.tell_locked(True)


class NoLockSource(unittest.TestCase):
    def test_it_says_so_and_stops(self):
        original = dev.lock_source
        dev.lock_source = lambda: None
        self.addCleanup(setattr, dev, "lock_source", original)
        self.assertEqual(dev.lock_watch(), dev.NO_LOCK_SOURCE)


if __name__ == "__main__":
    unittest.main()
