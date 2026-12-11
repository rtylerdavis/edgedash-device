"""The installer's decisions, without touching the system."""

import os
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import edge_setup as setup  # noqa: E402


def conn(name, connected=True, edge=False, nondesktop=False, model=""):
    return {"name": name, "card": "card0", "driver": "amdgpu", "connected": connected,
            "edge": edge, "nondesktop": nondesktop, "model": model}


class KioskCommand(unittest.TestCase):
    UNIT = """\
[Unit]
Description=Edge Dashboard kiosk window

[Service]
WorkingDirectory=/home/u/.local/share/edge-dashboard/app
ExecStart=/usr/bin/python3 -m qml_kiosk.main
Restart=on-failure
"""

    def test_reads_the_command(self):
        self.assertEqual(setup.kiosk_exec(self.UNIT), "/usr/bin/python3 -m qml_kiosk.main")

    def test_the_last_one_wins_and_prefixes_go(self):
        unit = self.UNIT + "ExecStart=\nExecStart=-/opt/venv/bin/python -m qml_kiosk.main\n"
        self.assertEqual(setup.kiosk_exec(unit), "/opt/venv/bin/python -m qml_kiosk.main")

    def test_none_without_a_command(self):
        self.assertIsNone(setup.kiosk_exec("[Service]\nExecStart=\n"))

    def test_kiosk_python(self):
        self.assertEqual(setup.kiosk_python("/usr/bin/python3 -m qml_kiosk.main"), "/usr/bin/python3")
        self.assertEqual(setup.kiosk_python("/home/u/app/.venv/bin/python -m x"),
                         "/home/u/app/.venv/bin/python")
        self.assertEqual(setup.kiosk_python("/usr/bin/edge-kiosk"), "/usr/bin/python3")
        self.assertEqual(setup.kiosk_python('"unbalanced'), "/usr/bin/python3")


class FindEdge(unittest.TestCase):
    def test_a_fresh_edge(self):
        edge, already = setup.find_edge(
            [conn("DP-1", model="OFFICE"), conn("DP-3", edge=True, model="XENEON EDGE")], None)
        self.assertEqual(edge["name"], "DP-3")
        self.assertFalse(already)

    def test_already_set_up(self):
        _, already = setup.find_edge([conn("DP-3", edge=True, nondesktop=True)], "DP-3")
        self.assertTrue(already)

    def test_moved_to_another_port_needs_confirming_again(self):
        edge, already = setup.find_edge(
            [conn("DP-3", connected=False), conn("DP-2", edge=True)], "DP-3")
        self.assertEqual(edge["name"], "DP-2")
        self.assertFalse(already)

    def test_no_edge(self):
        with self.assertRaisesRegex(setup.SetupError, "DP-1 \\(OFFICE\\)"):
            setup.find_edge([conn("DP-1", model="OFFICE"), conn("DP-3", connected=False, edge=True)], None)

    def test_two_edges(self):
        with self.assertRaisesRegex(setup.SetupError, "More than one"):
            setup.find_edge([conn("DP-1", edge=True), conn("DP-3", edge=True)], None)


class Units(unittest.TestCase):
    def test_dropin(self):
        text = setup.dropin_text("DP-3", "/usr/bin/python3 -m qml_kiosk.main",
                                 pathlib.Path("/home/u/.local/share/edge-device"))
        self.assertIn("Environment=EDGE_CONNECTOR=DP-3\n", text)
        self.assertIn("ExecStart=\nExecStart=/usr/bin/python3 -I "
                      "/home/u/.local/share/edge-device/edge_device.py kiosk -- "
                      "/usr/bin/python3 -m qml_kiosk.main\n", text)

    def test_lock_watcher_is_not_restarted_without_a_lock_signal(self):
        import edge_device
        self.assertIn(f"RestartPreventExitStatus={edge_device.NO_LOCK_SOURCE}\n",
                      setup.lock_unit_text())

    def test_paths_with_spaces_are_quoted(self):
        text = setup.lock_unit_text(pathlib.Path("/home/a b/.local/share/edge-device"))
        self.assertIn('ExecStart=/usr/bin/python3 -I "/home/a b/.local/share/edge-device/'
                      'edge_device.py" lock-watch', text)

    def test_no_dashes(self):
        # The house style: plain sentences, no em or en dashes, in anything shipped.
        for path in ROOT.iterdir():
            if path.suffix in (".py", ".sh", ".md", ".c", ".rules"):
                text = path.read_text()
                self.assertNotIn("—", text, path.name)
                self.assertNotIn("–", text, path.name)


class BootSide(unittest.TestCase):
    def which(self, *present):
        return lambda name: f"/usr/bin/{name}" if name in present else None

    def test_fedora(self):
        self.assertEqual(setup.boot_side(self.which("grubby", "dracut", "lsinitrd")), "fedora")

    def test_limine_with_mkinitcpio(self):
        # Omarchy (testing/REPORT-omarchy.md section 3).
        self.assertEqual(
            setup.boot_side(self.which("limine-update", "mkinitcpio", "lsinitcpio")), "limine")

    def test_half_a_setup_is_none(self):
        self.assertIsNone(setup.boot_side(self.which("grubby", "mkinitcpio")))
        self.assertIsNone(setup.boot_side(self.which()))


class Packages(unittest.TestCase):
    def which(self, *present):
        return lambda name: f"/usr/bin/{name}" if name in present else None

    def test_package_manager(self):
        self.assertEqual(setup.package_manager(self.which("dnf", "rpm")), "dnf")
        self.assertEqual(setup.package_manager(self.which("apt-get")), "apt")
        self.assertEqual(setup.package_manager(self.which("pacman")), "pacman")
        self.assertIsNone(setup.package_manager(self.which("zypper")))

    def test_what_each_provides(self):
        self.assertEqual(setup.packages_for(["cage", "gcc"], "apt"),
                         (["cage", "build-essential"], []))
        self.assertEqual(setup.packages_for(["gcc", "gi"], "pacman"),
                         (["gcc", "python-gobject"], []))
        self.assertEqual(setup.packages_for(["gi"], "dnf"), (["python3-gobject"], []))

    def test_desktop_and_boot_tools_are_not_installed_here(self):
        self.assertEqual(setup.packages_for(["cage", "grubby", "gnome-shell"], "dnf"),
                         (["cage"], ["grubby", "gnome-shell"]))
        # No known package manager: everything is left to the user.
        self.assertEqual(setup.packages_for(["cage"], None), ([], ["cage"]))

    def test_the_command(self):
        self.assertEqual(setup.install_command("pacman", ["cage", "gcc"]),
                         ["sudo", "pacman", "-S", "--needed", "--noconfirm", "cage", "gcc"])
        self.assertEqual(setup.install_command("apt", ["cage"])[:3],
                         ["sudo", "apt-get", "install"])


class Identify(unittest.TestCase):
    def test_a_missing_screen_is_reported(self):
        try:
            import PySide6  # noqa: F401
        except ImportError:
            self.skipTest("no PySide6")
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
        result = subprocess.run(
            [sys.executable, "-I", str(ROOT / "identify.py"), "--connector", "DP-99",
             "--code", "123", "--timeout", "3"],
            capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(result.returncode, 3)
        self.assertEqual(result.stdout.strip(), "missing")


if __name__ == "__main__":
    unittest.main()
