"""GNOME's for-lease setting: the layouts sent to Mutter, and the launcher's
questions, on made-up GetCurrentState answers."""

import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import edge_device as dev  # noqa: E402
import edge_mutter as mutter  # noqa: E402
import edge_setup as setup  # noqa: E402

LAPTOP = ("eDP-1", "BOE", "0x0bca", "")
EDGE = ("DP-2", "CRX", "XENEON EDGE", "SERIAL")


def mode(name, width, height, current=False, preferred=True):
    props = {}
    if current:
        props["is-current"] = True
    if preferred:
        props["is-preferred"] = True
    return (name, width, height, 60.0, 1.0, [1.0, 1.25], props)


def state(edge_in_layout=True, edge_for_lease=False, scale=1.0, layout_mode=1):
    monitors = [
        (LAPTOP, [mode("1920x1200@60", 1920, 1200, current=True)], {}),
        (EDGE, [mode("2560x720@60", 2560, 720, current=edge_in_layout)],
         {"is-for-lease": True} if edge_for_lease else {}),
    ]
    logical = [(0, 0, scale, 0, True, [LAPTOP], {})]
    if edge_in_layout:
        logical.append((round(1920 / scale), 0, 1.25, 0, False, [EDGE], {}))
    return (7, monitors, logical, {"layout-mode": layout_mode})


class Layouts(unittest.TestCase):
    def test_questions(self):
        self.assertFalse(mutter.is_for_lease(state(), "DP-2"))
        self.assertTrue(mutter.is_for_lease(state(False, True), "DP-2"))
        self.assertIsNone(mutter.is_for_lease(state(), "HDMI-A-1"))
        self.assertTrue(mutter.in_layout(state(), "DP-2"))
        self.assertFalse(mutter.in_layout(state(False, True), "DP-2"))
        self.assertEqual(mutter.for_lease_specs(state(False, True)), [EDGE])

    def test_out_of_the_layout(self):
        self.assertEqual(mutter.layout_without(state(), "DP-2"),
                         [(0, 0, 1.0, 0, True, [("eDP-1", "1920x1200@60", {})])])

    def test_the_rest_keeps_a_primary(self):
        s = state()
        s = (s[0], s[1], [(0, 0, 1.0, 0, False, [LAPTOP], {}),
                          (1920, 0, 1.0, 0, True, [EDGE], {})], s[3])
        self.assertTrue(mutter.layout_without(s, "DP-2")[0][4])

    def test_back_at_100_percent_to_the_right(self):
        self.assertEqual(mutter.layout_with(state(False, True), "DP-2")[-1],
                         (1920, 0, 1.0, 0, False, [("DP-2", "2560x720@60", {})]))

    def test_to_the_right_of_a_scaled_screen(self):
        # Logical layout: positions in scaled pixels.
        self.assertEqual(mutter.layout_with(state(False, True, scale=1.25), "DP-2")[-1][0], 1536)
        # Physical layout: in device pixels, whatever the scale.
        self.assertEqual(
            mutter.layout_with(state(False, True, scale=1.25, layout_mode=2), "DP-2")[-1][0], 1920)


SAVED = """<monitors version="2">
  <configuration>
    <logicalmonitor><x>0</x><y>0</y><primary>yes</primary>
      <monitor><monitorspec><connector>eDP-1</connector></monitorspec></monitor>
    </logicalmonitor>
    <forlease><monitorspec><connector>DP-2</connector></monitorspec></forlease>
  </configuration>
  <configuration>
    <logicalmonitor><x>0</x><y>0</y><primary>yes</primary>
      <monitor><monitorspec><connector>eDP-1</connector></monitorspec></monitor>
    </logicalmonitor>
    <disabled><monitorspec><connector>HDMI-1</connector></monitorspec></disabled>
  </configuration>
</monitors>"""


class SwitchedOff(unittest.TestCase):
    def test_what_settings_leaves(self):
        # GNOME Settings saved a change: the Edge neither in the layout nor for lease.
        self.assertTrue(mutter.switched_off(state(False, False), "DP-2"))
        self.assertFalse(mutter.switched_off(state(False, True), "DP-2"))
        self.assertFalse(mutter.switched_off(state(), "DP-2"))
        self.assertFalse(mutter.switched_off(state(), "HDMI-A-1"))   # unknown

    def test_saved_for_lease_in_the_configuration_for_these_monitors(self):
        self.assertTrue(mutter.saved_for_lease(SAVED, "DP-2", ["eDP-1", "DP-2"]))
        # Another set of monitors has its own configuration.
        self.assertFalse(mutter.saved_for_lease(SAVED, "DP-2", ["eDP-1", "DP-2", "HDMI-1"]))
        saved_by_settings = SAVED.replace(
            "<forlease><monitorspec><connector>DP-2</connector></monitorspec></forlease>",
            "<disabled><monitorspec><connector>DP-2</connector></monitorspec></disabled>")
        self.assertFalse(mutter.saved_for_lease(saved_by_settings, "DP-2", ["eDP-1", "DP-2"]))
        self.assertFalse(mutter.saved_for_lease("not xml", "DP-2", ["eDP-1", "DP-2"]))


class SavedAnywhere(unittest.TestCase):
    def test_every_configuration_counts(self):
        # Device mode moved from DP-2 to DP-1: GNOME keeps both sets' configurations.
        moved = SAVED.replace(
            "<disabled><monitorspec><connector>HDMI-1</connector></monitorspec></disabled>",
            "<forlease><monitorspec><connector>DP-1</connector></monitorspec></forlease>")
        self.assertEqual(mutter.saved_for_lease_anywhere(moved), ["DP-1", "DP-2"])
        self.assertEqual(mutter.saved_for_lease_anywhere(SAVED), ["DP-2"])

    def test_only_the_edge(self):
        headset = SAVED.replace(
            "<connector>DP-2</connector>",
            "<connector>DP-2</connector><vendor>VRH</vendor><product>Headset</product>")
        self.assertEqual(mutter.saved_for_lease_anywhere(headset), [])
        edge = SAVED.replace(
            "<connector>DP-2</connector>",
            "<connector>DP-2</connector><vendor>CRX</vendor><product>XENEON EDGE</product>")
        self.assertEqual(mutter.saved_for_lease_anywhere(edge), ["DP-2"])
        self.assertEqual(mutter.saved_for_lease_anywhere("not xml"), [])


class LauncherAsksGnome(unittest.TestCase):
    EDGE_PLUGGED = [{"name": "eDP-1", "connected": True, "edge": False, "nondesktop": False},
                    {"name": "DP-2", "connected": True, "edge": True, "nondesktop": False}]

    def setUp(self):
        for name, value in (("METHOD", "mutter"), ("log", self.logged.append)):
            self.addCleanup(setattr, dev, name, getattr(dev, name))
            setattr(dev, name, value)
        self.addCleanup(setattr, dev.edge_mutter, "current_state", dev.edge_mutter.current_state)
        self.addCleanup(setattr, dev, "_mutter_error", None)

    logged = []

    def answer(self, s):
        dev.edge_mutter.current_state = lambda: s

    def test_a_monitor_or_set_for_lease(self):
        self.answer(state())
        self.assertTrue(dev.edge_is_desktop_output(self.EDGE_PLUGGED))
        self.assertFalse(dev.edge_is_device(self.EDGE_PLUGGED))
        self.answer(state(False, True))
        self.assertFalse(dev.edge_is_desktop_output(self.EDGE_PLUGGED))
        self.assertTrue(dev.edge_is_device(self.EDGE_PLUGGED))

    def test_unplugged_is_neither(self):
        self.answer(state(False, True))
        unplugged = [dict(c, connected=c["name"] != "DP-2") for c in self.EDGE_PLUGGED]
        self.assertFalse(dev.edge_is_device(unplugged))
        self.assertFalse(dev.edge_is_desktop_output(unplugged))

    def test_switched_off_by_settings_is_set_for_lease_again(self):
        applied = []
        self.addCleanup(setattr, dev.edge_mutter, "set_for_lease", dev.edge_mutter.set_for_lease)
        self.addCleanup(setattr, dev, "RESTORE_SETTLE_SECONDS", dev.RESTORE_SETTLE_SECONDS)
        dev.RESTORE_SETTLE_SECONDS = 0
        dev.edge_mutter.set_for_lease = lambda c, on, persistent=False: applied.append(
            (c, on, persistent))
        self.answer(state(False, False))
        self.assertFalse(dev.edge_is_desktop_output(self.EDGE_PLUGGED))
        self.assertFalse(dev.edge_is_device(self.EDGE_PLUGGED))
        self.assertEqual(dev.edge_switched_off_in_gnome(self.EDGE_PLUGGED), "DP-2")
        self.addCleanup(setattr, dev.edge_hw, "connectors", dev.edge_hw.connectors)
        dev.edge_hw.connectors = lambda: self.EDGE_PLUGGED
        self.assertTrue(dev.restore_for_lease())
        self.assertEqual(applied, [("DP-2", True, False)])      # not saved
        # As a monitor, or set for lease, it is left alone.
        for s in (state(), state(False, True)):
            self.answer(s)
            self.assertFalse(dev.restore_for_lease())
        self.assertEqual(len(applied), 1)

    def test_gnome_not_answering_is_neither_and_said_once(self):
        def fail():
            raise mutter.MutterError("no bus")
        dev.edge_mutter.current_state = fail
        self.logged.clear()
        self.assertFalse(dev.edge_is_device(self.EDGE_PLUGGED))
        self.assertFalse(dev.edge_is_desktop_output(self.EDGE_PLUGGED))
        self.assertEqual(len(self.logged), 1)


class Installer(unittest.TestCase):
    def test_desktop(self):
        self.assertEqual(setup.desktop("ubuntu:GNOME"), "gnome")
        self.assertEqual(setup.desktop("GNOME"), "gnome")
        self.assertEqual(setup.desktop("KDE"), "kde")
        self.assertEqual(setup.desktop("Hyprland"), "hyprland")
        self.assertIsNone(setup.desktop("sway"))

    def test_gnome_version(self):
        self.assertEqual(setup.gnome_version("GNOME Shell 50.1\n"), 50)
        self.assertEqual(setup.gnome_version("GNOME Shell 48.rc"), 48)
        self.assertIsNone(setup.gnome_version(""))

    def test_dropin_for_gnome(self):
        text = setup.dropin_text("DP-2", "/usr/bin/python3 -m qml_kiosk.main",
                                 pathlib.Path("/home/u/.local/share/edge-device"), "mutter")
        self.assertIn("GNOME's for-lease setting", text)
        self.assertEqual(setup.dropin_settings(text),
                         {"EDGE_CONNECTOR": "DP-2", "EDGE_METHOD": "mutter"})
        kde = setup.dropin_text("DP-3", "/usr/bin/python3 -m qml_kiosk.main")
        self.assertEqual(setup.dropin_settings(kde), {"EDGE_CONNECTOR": "DP-3"})


if __name__ == "__main__":
    unittest.main()
