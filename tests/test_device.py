"""The launcher's decisions about the Edge, without touching the system."""

import pathlib
import signal
import socket
import struct
import subprocess
import sys
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import edge_device as dev  # noqa: E402

_method = dev.METHOD


def setUpModule():
    # The launcher reads the installed drop-in; these are about the EDID way.
    dev.METHOD = "edid"


def tearDownModule():
    dev.METHOD = _method


def conn(name, connected=True, edge=False, nondesktop=False, dpms="On"):
    return {"name": name, "card": "card0", "driver": "xe", "connected": connected,
            "dpms": dpms, "edge": edge, "nondesktop": nondesktop, "model": ""}


class DesktopOutput(unittest.TestCase):
    def test_the_edge_as_a_device_is_not_a_desktop_output(self):
        self.assertFalse(dev.edge_is_desktop_output(
            [conn("eDP-1"), conn("DP-1", edge=True, nondesktop=True)]))

    def test_without_the_override_it_is(self):
        self.assertTrue(dev.edge_is_desktop_output(
            [conn("eDP-1"), conn("DP-1", edge=True)]))

    def test_unplugged_it_is_neither(self):
        # Unplugged, the kernel shows no EDID, so the flag reads false too.
        self.assertFalse(dev.edge_is_desktop_output(
            [conn("eDP-1"), conn("DP-1", connected=False)]))
        self.assertFalse(dev.edge_is_desktop_output(
            [conn("DP-1", connected=False, edge=True)]))

    def test_on_another_port_too(self):
        self.assertTrue(dev.edge_is_desktop_output(
            [conn("DP-1", connected=False), conn("DP-2", edge=True)]))

    def test_other_monitors_do_not_count(self):
        self.assertFalse(dev.edge_is_desktop_output([conn("eDP-1"), conn("HDMI-A-1")]))


class MovedTo(unittest.TestCase):
    def setUp(self):
        self._connector = dev.CONNECTOR
        dev.CONNECTOR = "DP-2"

    def tearDown(self):
        dev.CONNECTOR = self._connector

    def test_on_its_own_connector_it_has_not_moved(self):
        self.assertIsNone(dev.edge_moved_to(
            [conn("DP-1", connected=False), conn("DP-2", edge=True)]))

    def test_on_another_connector_that_one_is_named(self):
        # A Meteor Lake laptop's USB-C port gave the Edge DP-1 after a replug,
        # where device mode was set up for DP-2 (Fedora round).
        self.assertEqual(dev.edge_moved_to(
            [conn("eDP-1"), conn("DP-1", edge=True), conn("DP-2", connected=False)]), "DP-1")

    def test_unplugged_or_another_monitor_is_not_a_move(self):
        self.assertIsNone(dev.edge_moved_to([conn("eDP-1"), conn("DP-1", connected=False)]))
        self.assertIsNone(dev.edge_moved_to([conn("eDP-1"), conn("HDMI-A-1")]))


class FollowMoved(unittest.TestCase):
    class Client:
        def __init__(self, offered):
            self.offered = offered

        def find(self, name, gpu=None):
            return 7 if name in self.offered else None

    def setUp(self):
        self._connector, self._connectors, self._log = (
            dev.CONNECTOR, dev.edge_hw.connectors, dev.log)
        dev.CONNECTOR = "DP-1"
        self.logged = []
        dev.log = self.logged.append

    def tearDown(self):
        dev.CONNECTOR, dev.edge_hw.connectors, dev.log = (
            self._connector, self._connectors, self._log)

    def plug(self, name):
        dev.edge_hw.connectors = lambda: [conn("eDP-1"), conn(name, edge=True)]

    def test_offered_on_the_old_port_it_is_leased_there(self):
        # Fedora round: install moved device mode to DP-1, and GNOME still
        # kept the Edge for lease on DP-2, its old port.
        self.plug("DP-2")
        self.assertTrue(dev.follow_moved_edge(self.Client({"DP-2"})))
        self.assertEqual(dev.CONNECTOR, "DP-2")
        self.assertIn("install moves device mode to DP-2", self.logged[0])

    def test_not_offered_there_it_waits_as_before(self):
        self.plug("DP-2")
        self.assertFalse(dev.follow_moved_edge(self.Client(set())))
        self.assertEqual(dev.CONNECTOR, "DP-1")

    def test_on_its_own_connector_nothing_changes(self):
        self.plug("DP-1")
        self.assertFalse(dev.follow_moved_edge(self.Client({"DP-1"})))
        self.assertEqual(dev.CONNECTOR, "DP-1")
        self.assertEqual(self.logged, [])


class SwitchedOff(unittest.TestCase):
    def test_on_is_fine(self):
        self.assertFalse(dev.edge_switched_off("DP-2", [conn("DP-2", edge=True, nondesktop=True)]))

    def test_off_while_plugged_in(self):
        # GNOME's lock blanks the leased output too (testing/REPORT-ubuntu-nvidia.md).
        self.assertTrue(dev.edge_switched_off(
            "DP-2", [conn("eDP-1"), conn("DP-2", edge=True, nondesktop=True, dpms="Off")]))

    def test_unplugged_does_not_count(self):
        self.assertFalse(dev.edge_switched_off(
            "DP-2", [conn("DP-2", connected=False, dpms="Off")]))

    def test_only_its_own_connector(self):
        self.assertFalse(dev.edge_switched_off(
            "DP-2", [conn("eDP-1", dpms="Off"), conn("DP-2", edge=True, nondesktop=True)]))
        self.assertFalse(dev.edge_switched_off("DP-2", [conn("DP-21", dpms="Off")]))


class Device(unittest.TestCase):
    def test_the_edge_with_the_override_is(self):
        self.assertTrue(dev.edge_is_device(
            [conn("eDP-1"), conn("DP-1", edge=True, nondesktop=True)]))

    def test_an_ordinary_or_unplugged_edge_is_not(self):
        self.assertFalse(dev.edge_is_device([conn("DP-1", edge=True)]))
        self.assertFalse(dev.edge_is_device([conn("DP-1", connected=False, edge=True,
                                                  nondesktop=True)]))
        self.assertFalse(dev.edge_is_device([conn("HDMI-A-1", nondesktop=True)]))   # a headset


class Ordinary(unittest.TestCase):
    """run_ordinary() with real child processes and a fake Edge."""

    def setUp(self):
        for name, value in (("DEVICE_RECHECK_SECONDS", 0.05), ("log", lambda _m: None)):
            self.addCleanup(setattr, dev, name, getattr(dev, name))
            setattr(dev, name, value)
        for sig in (signal.SIGTERM, signal.SIGINT):
            self.addCleanup(signal.signal, sig, signal.getsignal(sig))

    def test_the_kiosk_exiting_is_passed_on(self):
        self.addCleanup(setattr, dev, "edge_is_device", dev.edge_is_device)
        dev.edge_is_device = lambda connectors=None: False
        self.assertEqual(dev.run_ordinary(["sh", "-c", "exit 3"]), 3)

    def test_back_to_the_lease_once_the_edge_is_a_device(self):
        checks = []
        self.addCleanup(setattr, dev, "edge_is_device", dev.edge_is_device)
        dev.edge_is_device = lambda connectors=None: checks.append(1) or len(checks) > 2
        started = time.monotonic()
        self.assertIsNone(dev.run_ordinary(["sleep", "30"]))
        self.assertLess(time.monotonic() - started, 5)
        self.assertEqual(len(checks), 3)


class StopChild(unittest.TestCase):
    """stop_child() with a real child that ignores SIGTERM, like a hung cage."""

    def setUp(self):
        self.logged = []
        self.addCleanup(setattr, dev, "log", dev.log)
        dev.log = self.logged.append

    def test_killed_after_the_given_seconds(self):
        child = subprocess.Popen(
            [sys.executable, "-c", "import signal, time; "
             "signal.signal(signal.SIGTERM, signal.SIG_IGN); print('ready', flush=True); "
             "time.sleep(30)"], stdout=subprocess.PIPE, text=True)
        self.addCleanup(child.stdout.close)
        self.assertEqual(child.stdout.readline().strip(), "ready")
        started = time.monotonic()
        dev.stop_child(child, "cage", 0.3)
        self.assertLess(time.monotonic() - started, 3)
        self.assertEqual(child.returncode, -signal.SIGKILL)
        self.assertEqual(self.logged, ["cage did not stop within 0.3 s; killing it"])

    def test_a_child_that_stops_is_not_killed(self):
        child = subprocess.Popen(["sleep", "30"])
        dev.stop_child(child, "cage", 5)
        self.assertEqual(child.returncode, -signal.SIGTERM)
        self.assertEqual(self.logged, [])

    def test_a_revoked_lease_waits_less(self):
        self.assertLess(dev.CAGE_REVOKED_STOP_SECONDS, dev.CAGE_STOP_SECONDS)


class RefusedLease(unittest.TestCase):
    def test_a_refused_lease_is_asked_for_again(self):
        # GNOME just after a replug: it offers the Edge, then refuses the lease.
        tries = []

        class Client:
            def find(self, name, gpu=None):
                return 7

            def close(self):
                tries.append("closed")

        def run_on_lease(client, conn, cmd):
            tries.append(conn)
            if len(tries) == 1:
                raise dev.LeaseRefused("the compositor refused to lease DP-2")
            return 0

        for name, value in (("CONNECTOR", "DP-2"), ("LeaseClient", Client),
                            ("run_on_lease", run_on_lease), ("LEASE_RETRY_SECONDS", 0),
                            ("edge_is_desktop_output", lambda: False),
                            ("edge_card", lambda c: None), ("gpu_of_card", lambda c: None),
                            ("log", lambda m: None)):
            self.addCleanup(setattr, dev, name, getattr(dev, name))
            setattr(dev, name, value)
        self.assertEqual(dev.kiosk(["true"]), 0)
        self.assertEqual(tries, [7, "closed", 7])


class GiveBack(unittest.TestCase):
    """Ending a lease, against a compositor that is just the socket's other end."""

    def setUp(self):
        self.client = object.__new__(dev.LeaseClient)
        self.client.sock, self.other = socket.socketpair()
        self.addCleanup(self.client.sock.close)
        self.addCleanup(self.other.close)
        self.client.buf, self.client.fds, self.client.next_id = b"", [], 10
        self.client.types = {1: "wl_display", 9: "wp_drm_lease_v1"}
        self.client.done_callbacks = set()
        self.client.leases = {9: {"fd": 5, "finished": False}}

    def requests(self):
        """The (object, opcode) pairs sent so far."""
        data, out = self.other.recv(4096), []
        while data:
            obj, word = struct.unpack_from("II", data)
            out.append((obj, word & 0xFFFF))
            data = data[word >> 16:]
        return out

    def answer(self, callback):
        self.other.sendall(struct.pack("III", callback, 12 << 16, 0))       # wl_callback.done

    def test_waits_for_the_answer(self):
        # GNOME says finished first, as it ends the lease.
        self.other.sendall(struct.pack("II", 9, 8 << 16 | 1))
        self.answer(10)
        self.assertTrue(self.client.give_back(9, 2))
        self.assertEqual(self.requests(), [(9, 0), (1, 0)])     # destroy, then sync

    def test_destroys_once_but_waits_again(self):
        self.answer(10)
        self.assertTrue(self.client.give_back(9, 2))
        self.answer(11)
        self.assertTrue(self.client.give_back(9, 2))
        self.assertEqual(self.requests(), [(9, 0), (1, 0), (1, 0)])

    def test_no_answer(self):
        self.assertFalse(self.client.give_back(9, 0.05))

    def test_the_compositor_is_gone(self):
        self.other.close()
        self.assertFalse(self.client.give_back(9, 2))


class WhichGpu(unittest.TestCase):
    def offers(self, *offers):
        """A LeaseClient with these (name, gpu) offers, without a compositor."""
        client = object.__new__(dev.LeaseClient)
        client.devices, client.connectors = {}, {}
        for n, (name, gpu) in enumerate(offers):
            client.devices[100 + n] = gpu
            client.connectors[200 + n] = {"device": 100 + n, "name": name, "withdrawn": False}
        return client

    def test_the_edge_card(self):
        connectors = [dict(conn("DP-2"), card="card2"),
                      dict(conn("DP-2", edge=True, nondesktop=True), card="card1")]
        self.assertEqual(dev.edge_card("DP-2", connectors), "card1")
        self.assertIsNone(dev.edge_card("DP-1", connectors))

    def test_the_other_gpus_offer_does_not_count(self):
        # After GNOME's crash it offered DP-2 on the NVIDIA card's device first.
        client = self.offers(("DP-2", "/sys/nvidia"), ("DP-2", "/sys/intel"))
        self.assertEqual(client.find("DP-2", "/sys/intel"), 201)
        self.assertIsNone(client.find("DP-2", "/sys/amd"))

    def test_without_a_gpu_to_go_by_the_name_decides(self):
        client = self.offers(("DP-1", "/sys/intel"), ("DP-2", None))
        self.assertEqual(client.find("DP-2"), 201)
        self.assertEqual(client.find("DP-2", "/sys/intel"), 201)   # device unknown
        self.assertEqual(client.find("DP-1"), 200)


if __name__ == "__main__":
    unittest.main()
