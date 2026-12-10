"""The launcher's decisions about the Edge, without touching the system."""

import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import edge_device as dev  # noqa: E402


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


class SwitchedOff(unittest.TestCase):
    def test_on_is_fine(self):
        self.assertFalse(dev.edge_switched_off("DP-2", [conn("DP-2", edge=True, nondesktop=True)]))

    def test_off_while_plugged_in(self):
        # GNOME's lock blanks the leased output too (REPORT-ubuntu-nvidia.md).
        self.assertTrue(dev.edge_switched_off(
            "DP-2", [conn("eDP-1"), conn("DP-2", edge=True, nondesktop=True, dpms="Off")]))

    def test_unplugged_does_not_count(self):
        self.assertFalse(dev.edge_switched_off(
            "DP-2", [conn("DP-2", connected=False, dpms="Off")]))

    def test_only_its_own_connector(self):
        self.assertFalse(dev.edge_switched_off(
            "DP-2", [conn("eDP-1", dpms="Off"), conn("DP-2", edge=True, nondesktop=True)]))
        self.assertFalse(dev.edge_switched_off("DP-2", [conn("DP-21", dpms="Off")]))


if __name__ == "__main__":
    unittest.main()
