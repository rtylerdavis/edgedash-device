"""The boot service's part, apply() and clear(), on a fake sysfs whose kernel
reads the EDID again when the connector is forced on, as amdgpu does."""

import os
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import edge_hw as hw  # noqa: E402
from test_hw import fake_edid  # noqa: E402

OURS = f"edid/{hw.FIRMWARE_NAME}"
OFFICE = fake_edid(vendor="ABC", name="OFFICE MONITOR")


class FakeKernel(hw.Kernel):
    """Records what is written. Forcing a connector on reads its EDID again:
    the override when drm.edid_firmware names that connector and the file is
    there, the display's own otherwise."""

    def __init__(self, root):
        super().__init__(root)
        self.root = root
        self.displays = {}          # connector: the display's own EDID
        self.log = []               # ("status", connector, value), ("uevent", card), ("sleep", s)
        self.refuse_on = False
        for path in (self.edid_param, self.path_param):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            pathlib.Path(path).write_text("\n")
        os.makedirs(self.drm, exist_ok=True)

    def plug(self, card, name, edid=None, status="connected"):
        path = pathlib.Path(self.drm) / f"{card}-{name}"
        path.mkdir(exist_ok=True)
        (path / "status").write_text(status + "\n")
        (path / "edid").write_bytes(edid or b"")
        (pathlib.Path(self.drm) / card).mkdir(exist_ok=True)
        (pathlib.Path(self.drm) / card / "uevent").write_text("")
        if edid:
            self.displays[name] = edid

    def param(self):
        return pathlib.Path(self.edid_param).read_text().replace("\0", "").strip()

    def firmware_path(self):
        return pathlib.Path(self.path_param).read_text().replace("\0", "")

    def set(self, path, value):
        name = os.path.basename(os.path.dirname(path)).partition("-")[2]
        if os.path.basename(path) == "status":
            self.log.append(("status", name, value))
            if value == "on" and self.refuse_on:
                raise OSError("Input/output error")
            if value == "on":
                override = os.path.exists(self.override) and any(
                    item == f"{name}:{OURS}" for item in self.param().strip().split(","))
                edid = (pathlib.Path(self.override).read_bytes() if override
                        else self.displays[name])
                (pathlib.Path(os.path.dirname(path)) / "edid").write_bytes(edid)
            return
        if os.path.basename(path) == "uevent":
            self.log.append(("uevent", os.path.basename(os.path.dirname(path)), value.split()[2]))
            return
        super().set(path, value)

    def sleep(self, seconds):
        self.log.append(("sleep", seconds))

    def edid(self, name):
        return hw.edid_of(name, self.drm)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.kernel = FakeKernel(self.tmp.name)
        self.messages = []

    def tearDown(self):
        self.tmp.cleanup()

    def apply(self, live=False, connector=None):
        return hw.apply(self.kernel, live, connector, log=self.messages.append)

    def clear(self, live=False):
        return hw.clear(self.kernel, live, log=self.messages.append)

    def status_writes(self):
        return [entry for entry in self.kernel.log if entry[0] != "sleep"]


class ParamValue(unittest.TestCase):
    def test_ours_added_and_taken_out(self):
        self.assertEqual(hw.edid_param_value("\n", "DP-1"), f"DP-1:{OURS}")
        self.assertEqual(hw.edid_param_value(f"DP-1:{OURS}\n"), "")
        self.assertEqual(hw.edid_param_value("\0"), "")

    def test_others_stay(self):
        self.assertEqual(hw.edid_param_value("HDMI-A-1:edid/tv.bin", "DP-1"),
                         f"HDMI-A-1:edid/tv.bin,DP-1:{OURS}")
        self.assertEqual(hw.edid_param_value(f"HDMI-A-1:edid/tv.bin,DP-1:{OURS}"),
                         "HDMI-A-1:edid/tv.bin")

    def test_moving_replaces_ours(self):
        self.assertEqual(hw.edid_param_value(f"DP-1:{OURS}", "DP-2"), f"DP-2:{OURS}")

    def test_the_edges_connector_has_only_ours(self):
        self.assertEqual(hw.edid_param_value("DP-1:edid/other.bin", "DP-1"), f"DP-1:{OURS}")

    def test_firmware_path(self):
        for value, free in (("", True), ("\n", True), ("\0", True), ("/etc/firmware\n", True),
                            ("/etc/firmware/", True), ("/opt/firmware\n", False)):
            self.assertEqual(hw.firmware_path_free(value), free, value)


class Apply(Base):
    def test_at_boot(self):
        self.kernel.plug("card1", "DP-1", fake_edid())
        self.kernel.plug("card1", "eDP-1", OFFICE)
        self.assertEqual(self.apply(), 0)
        self.assertTrue(hw.is_nondesktop(self.kernel.edid("DP-1")))
        self.assertFalse(hw.is_nondesktop(self.kernel.edid("eDP-1")))
        self.assertEqual(self.kernel.param(), f"DP-1:{OURS}")
        self.assertEqual(self.kernel.firmware_path(), hw.FIRMWARE_DIR)
        self.assertEqual(pathlib.Path(self.kernel.override).read_bytes(),
                         hw.make_nondesktop(fake_edid()))
        self.assertEqual(pathlib.Path(self.kernel.state).read_text(), "DP-1\n")
        # No compositor yet: no off, no uevents.
        self.assertEqual(self.kernel.log, [("status", "DP-1", "on"), ("status", "DP-1", "detect")])

    def test_live_the_desktop_sees_it_go_and_come_back(self):
        self.kernel.plug("card1", "DP-1", fake_edid())
        self.assertEqual(self.apply(live=True, connector="DP-1"), 0)
        self.assertEqual(self.kernel.log, [
            ("status", "DP-1", "off"), ("uevent", "card1", f"{hw.UEVENT_TAG}=1"),
            ("sleep", hw.DROP_SECONDS),
            ("status", "DP-1", "on"), ("status", "DP-1", "detect"),
            ("uevent", "card1", f"{hw.UEVENT_TAG}=1")])
        self.assertTrue(hw.is_nondesktop(self.kernel.edid("DP-1")))

    def test_already_non_desktop_is_left_alone(self):
        self.kernel.plug("card1", "DP-1", fake_edid())
        self.apply()
        self.kernel.log.clear()
        self.assertEqual(self.apply(live=True), 0)
        self.assertEqual(self.kernel.log, [])
        self.assertIn("the Edge on DP-1 is non-desktop already", self.messages)

    def test_the_override_is_built_from_the_display_not_from_itself(self):
        # The kernel shows the override once it is in place; the file built
        # from that is the same one.
        self.kernel.plug("card1", "DP-1", hw.make_nondesktop(fake_edid()))
        self.kernel.displays["DP-1"] = fake_edid()
        self.assertEqual(self.apply(), 0)
        self.assertEqual(pathlib.Path(self.kernel.override).read_bytes(),
                         hw.make_nondesktop(fake_edid()))

    def test_it_follows_the_edge_to_another_port(self):
        self.kernel.plug("card1", "DP-1", fake_edid())
        self.apply()
        self.kernel.plug("card1", "DP-1", status="disconnected")
        self.kernel.plug("card1", "DP-2", fake_edid())
        self.assertEqual(self.apply(), 0)
        self.assertEqual(self.kernel.param(), f"DP-2:{OURS}")
        self.assertEqual(pathlib.Path(self.kernel.state).read_text(), "DP-2\n")
        self.assertTrue(hw.is_nondesktop(self.kernel.edid("DP-2")))

    def unplugged_at_a_new_boot(self):
        self.kernel.plug("card1", "DP-1", fake_edid())
        self.apply()
        pathlib.Path(self.kernel.edid_param).write_text("\n")
        pathlib.Path(self.kernel.path_param).write_text("\n")
        self.kernel.plug("card1", "DP-1", status="disconnected")
        self.kernel.log.clear()
        self.messages.clear()

    def test_not_plugged_in_it_waits_on_the_last_port(self):
        self.unplugged_at_a_new_boot()
        self.assertEqual(self.apply(), 0)
        self.assertEqual(self.kernel.param(), f"DP-1:{OURS}")
        self.assertEqual(self.status_writes(), [])

    def comes_up_during_the_wait(self, name):
        """The Edge, with its own EDID, read just before the parameters."""
        def sleep(seconds):
            self.kernel.log.append(("sleep", seconds))
            if seconds == hw.RECHECK_SECONDS:
                self.kernel.plug("card1", name, fake_edid())
        self.kernel.sleep = sleep

    def test_an_edge_that_comes_up_meanwhile_is_not_missed(self):
        self.unplugged_at_a_new_boot()
        self.comes_up_during_the_wait("DP-1")
        self.assertEqual(self.apply(), 0)
        self.assertTrue(hw.is_nondesktop(self.kernel.edid("DP-1")))
        self.assertEqual(self.status_writes(),
                         [("status", "DP-1", "on"), ("status", "DP-1", "detect")])
        self.assertEqual(self.messages, ["the Edge on DP-1 is non-desktop now"])

    def test_nor_on_another_port(self):
        self.unplugged_at_a_new_boot()
        self.comes_up_during_the_wait("DP-2")
        self.assertEqual(self.apply(), 0)
        self.assertEqual(self.kernel.param(), f"DP-2:{OURS}")
        self.assertTrue(hw.is_nondesktop(self.kernel.edid("DP-2")))

    def test_another_display_on_the_last_port_gets_nothing(self):
        self.kernel.plug("card1", "DP-1", fake_edid())
        self.apply()
        self.kernel.plug("card1", "DP-1", OFFICE)
        self.kernel.log.clear()
        self.assertEqual(self.apply(), 0)
        self.assertEqual(self.kernel.param(), "")
        self.assertEqual(self.kernel.log, [])
        self.assertFalse(hw.is_nondesktop(self.kernel.edid("DP-1")))

    def test_nothing_seen_yet_does_nothing(self):
        self.kernel.plug("card1", "DP-1", OFFICE)
        self.assertEqual(self.apply(), 0)
        self.assertEqual(self.kernel.param(), "")
        self.assertFalse(os.path.exists(self.kernel.override))

    def test_install_refuses_a_connector_without_the_edge(self):
        self.kernel.plug("card1", "DP-1", OFFICE)
        self.kernel.plug("card1", "DP-2", fake_edid())
        self.assertEqual(self.apply(live=True, connector="DP-1"), 1)
        self.assertEqual(self.kernel.param(), "")
        self.assertFalse(os.path.exists(self.kernel.override))
        self.assertEqual(self.kernel.log, [])

    def test_someone_elses_firmware_path_stops_it(self):
        self.kernel.plug("card1", "DP-1", fake_edid())
        pathlib.Path(self.kernel.path_param).write_text("/opt/firmware\n")
        self.assertEqual(self.apply(), 1)
        self.assertEqual(self.kernel.param(), "")
        self.assertFalse(os.path.exists(self.kernel.override))

    def test_other_overrides_stay(self):
        self.kernel.plug("card1", "DP-1", fake_edid())
        pathlib.Path(self.kernel.edid_param).write_text("HDMI-A-1:edid/tv.bin\n")
        self.apply()
        self.assertEqual(self.kernel.param(), f"HDMI-A-1:edid/tv.bin,DP-1:{OURS}")

    def test_a_late_gpu_is_waited_for(self):
        pathlib.Path(self.kernel.state).parent.mkdir(parents=True)
        pathlib.Path(self.kernel.state).write_text("DP-1\n")
        pathlib.Path(self.kernel.override).parent.mkdir(parents=True)
        pathlib.Path(self.kernel.override).write_bytes(hw.make_nondesktop(fake_edid()))
        self.assertEqual(self.apply(), 0)
        self.assertEqual(self.kernel.log.count(("sleep", 0.1)), hw.WAIT_TENTHS)
        self.assertEqual(self.kernel.param(), f"DP-1:{OURS}")

    def test_detect_follows_even_when_on_fails(self):
        self.kernel.plug("card1", "DP-1", fake_edid())
        self.kernel.refuse_on = True
        with self.assertRaises(OSError):
            self.apply()
        self.assertEqual(self.kernel.log[-1], ("status", "DP-1", "detect"))


class Clear(Base):
    def test_live_back_into_the_desktop(self):
        self.kernel.plug("card1", "DP-1", fake_edid())
        self.apply()
        self.kernel.log.clear()
        self.assertEqual(self.clear(live=True), 0)
        self.assertEqual(self.kernel.param(), "")
        self.assertEqual(self.kernel.firmware_path(), "")
        self.assertEqual(self.kernel.edid("DP-1"), fake_edid())
        self.assertEqual(self.status_writes(), [
            ("status", "DP-1", "off"), ("uevent", "card1", f"{hw.UEVENT_TAG}=1"),
            ("status", "DP-1", "on"), ("status", "DP-1", "detect"),
            ("uevent", "card1", f"{hw.UEVENT_TAG}=1")])

    def test_others_are_left_alone(self):
        self.kernel.plug("card1", "DP-1", OFFICE)
        pathlib.Path(self.kernel.edid_param).write_text(f"HDMI-A-1:edid/tv.bin,DP-2:{OURS}\n")
        pathlib.Path(self.kernel.path_param).write_text("/opt/firmware\n")
        self.assertEqual(self.clear(live=True), 0)
        self.assertEqual(self.kernel.param(), "HDMI-A-1:edid/tv.bin")
        self.assertEqual(self.kernel.firmware_path(), "/opt/firmware\n")
        self.assertEqual(self.kernel.log, [])


class RootSetup(unittest.TestCase):
    def test_same_paths_as_edge_hw(self):
        text = (ROOT / "root-setup.sh").read_text()
        self.assertIn(f"NAME={hw.FIRMWARE_NAME}\n", text)
        self.assertIn(f"FW_DIR={hw.FIRMWARE_DIR}\n", text)
        self.assertIn(f"STATE_DIR={os.path.dirname(hw.STATE)}\n", text)
        rule = (ROOT / "72-xeneon-edge-hotplug.rules").read_text()
        self.assertIn(f'ENV{{SYNTH_ARG_{hw.UEVENT_TAG}}}=="1"', rule)
        self.assertTrue(hw.UEVENT_TAG.isalnum())


if __name__ == "__main__":
    unittest.main()
