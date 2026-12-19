"""The installer's decisions, without touching the system."""

import contextlib
import io
import os
import pathlib
import subprocess
import sys
import tempfile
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


class OldSetup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_files_and_the_argument_where_it_was_written(self):
        name = setup.edge_hw.FIRMWARE_NAME
        dracut = self.root / "90-xeneon-edge-edid.conf"
        dracut.write_text("install_items+=...\n")
        grub = self.root / "grub"
        grub.write_text(f'GRUB_CMDLINE_LINUX="rhgb quiet drm.edid_firmware=DP-3:edid/{name}"\n')
        cmdline = self.root / "cmdline"
        cmdline.write_text(f"root=UUID=x drm.edid_firmware=DP-3:edid/{name}\n")
        self.assertEqual(
            setup.old_setup([dracut, self.root / "missing.conf"],
                            [grub, cmdline, self.root / "unreadable"], self.root / "none"),
            [str(dracut), f"drm.edid_firmware=DP-3:edid/{name}"])

    def test_boot_entries_only_with_grubby(self):
        # Bazzite: an older deployment's ostree entry, from setting it up by
        # hand, is not install's to remove (testing/REPORT-bazzite-2.md).
        name = setup.edge_hw.FIRMWARE_NAME
        entries = self.root / "entries"
        entries.mkdir()
        (entries / "ostree-1.conf").write_text(f"options rhgb drm.edid_firmware=DP-1:edid/{name}\n")
        self.assertEqual(setup.old_setup([], [], entries, which=lambda c: None), [])
        self.assertEqual(setup.old_setup([], [], entries, which=lambda c: f"/usr/bin/{c}"),
                         [f"drm.edid_firmware=DP-1:edid/{name}"])

    def test_someone_elses_argument_is_not_ours(self):
        grub = self.root / "grub"
        grub.write_text('GRUB_CMDLINE_LINUX="drm.edid_firmware=HDMI-A-1:edid/tv.bin"\n')
        self.assertEqual(setup.old_setup([], [grub], self.root / "none"), [])


class Packages(unittest.TestCase):
    def which(self, *present):
        return lambda name: f"/usr/bin/{name}" if name in present else None

    def test_package_manager(self):
        self.assertEqual(setup.package_manager(self.which("dnf", "rpm"), ostree=False), "dnf")
        self.assertEqual(setup.package_manager(self.which("apt-get"), ostree=False), "apt")
        self.assertEqual(setup.package_manager(self.which("pacman"), ostree=False), "pacman")
        self.assertIsNone(setup.package_manager(self.which("zypper"), ostree=False))

    def test_image_based_systems_layer_with_rpm_ostree(self):
        # Bazzite has a dnf that refuses to install (testing/REPORT-bazzite.md, 3.7).
        self.assertEqual(setup.package_manager(self.which("dnf", "rpm-ostree"), ostree=True),
                         "rpm-ostree")
        self.assertEqual(setup.packages_for(["cage", "gdbus"], "rpm-ostree"),
                         (["cage", "glib2"], []))
        self.assertEqual(setup.install_command("rpm-ostree", ["cage"]),
                         ["sudo", "rpm-ostree", "install", "cage"])

    def test_rpm_ostree_is_not_run_here(self):
        # Layered packages only arrive with the next boot.
        with self.assertRaisesRegex(setup.SetupError, "(?s)rpm-ostree install cage.*restart"):
            setup.add_packages(None, ["cage"], "rpm-ostree", dry_run=False)

    def test_a_dry_run_only_says_so(self):
        for manager in ("rpm-ostree", "dnf"):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                setup.add_packages(None, ["cage"], manager, dry_run=True)
            self.assertIn(f"sudo {manager} install", out.getvalue())

    def test_what_each_provides(self):
        self.assertEqual(setup.packages_for(["cage", "gcc"], "apt"),
                         (["cage", "build-essential"], []))
        self.assertEqual(setup.packages_for(["gcc", "gi"], "pacman"),
                         (["gcc", "python-gobject"], []))
        self.assertEqual(setup.packages_for(["gi"], "dnf"), (["python3-gobject"], []))

    def test_desktop_tools_are_not_installed_here(self):
        self.assertEqual(setup.packages_for(["cage", "kwriteconfig6", "gnome-shell"], "dnf"),
                         (["cage"], ["kwriteconfig6", "gnome-shell"]))
        # No known package manager: everything is left to the user.
        self.assertEqual(setup.packages_for(["cage"], None), ([], ["cage"]))

    def test_the_command(self):
        self.assertEqual(setup.install_command("pacman", ["cage", "gcc"]),
                         ["sudo", "pacman", "-S", "--needed", "--noconfirm", "cage", "gcc"])
        self.assertEqual(setup.install_command("apt", ["cage"])[:3],
                         ["sudo", "apt-get", "install"])


class SudoFirst(unittest.TestCase):
    """Bazzite round 2: uninstall stopped the kiosk before sudo asked, so a
    cancelled prompt would have left the Edge dark."""

    def setUp(self):
        self.calls = []
        self.real_run, self.real_dropin = setup.run, setup.DROPIN
        setup.DROPIN = pathlib.Path("/nonexistent/10-edge-device.conf")

    def tearDown(self):
        setup.run, setup.DROPIN = self.real_run, self.real_dropin

    def fake(self, code):
        def run(cmd, check=True, **kwargs):
            self.calls.append(cmd)
            return subprocess.CompletedProcess(cmd, code)
        setup.run = run

    def test_a_cancelled_prompt_changes_nothing(self):
        self.fake(1)
        with self.assertRaisesRegex(setup.SetupError, "Nothing was changed"), \
                contextlib.redirect_stdout(io.StringIO()):
            setup.uninstall(setup.Sudo())
        self.assertEqual(self.calls, [["sudo", "-v"]])

    def test_sudo_goes_first(self):
        self.fake(0)
        with contextlib.redirect_stdout(io.StringIO()):
            setup.Sudo().start()
        self.assertEqual(self.calls, [["sudo", "-v"]])


class UninstallDeclined(unittest.TestCase):
    """GNOME's Keep Changes declined: device mode stays, lock watcher included."""

    NAMES = ("run", "DROPIN", "LOCK_UNIT", "TARGET", "gnome_edge_for_lease", "keep_gnome_setting")

    def setUp(self):
        self.real = {name: getattr(setup, name) for name in self.NAMES}
        self.tmp = tempfile.TemporaryDirectory()
        root = pathlib.Path(self.tmp.name)
        # Nothing of the real setup is within reach: uninstall deletes files.
        setup.DROPIN = root / "edge-kiosk.service.d" / "10-edge-device.conf"
        setup.LOCK_UNIT = root / "edge-lock-watch.service"
        setup.TARGET = root / "edge-device"
        setup.DROPIN.parent.mkdir()
        setup.DROPIN.write_text(setup.dropin_text("DP-2", "/usr/bin/true", method="mutter"))
        setup.LOCK_UNIT.write_text("[Unit]\n")
        self.calls = []

        def run(cmd, check=True, **kwargs):
            self.calls.append(" ".join(cmd))
            return subprocess.CompletedProcess(cmd, 0)

        def declined(connector, on):
            raise setup.SetupError("Keep Changes was not chosen")

        setup.run = run
        setup.gnome_edge_for_lease = lambda: "DP-2"
        setup.keep_gnome_setting = declined

    def tearDown(self):
        for name, value in self.real.items():
            setattr(setup, name, value)
        self.tmp.cleanup()

    def test_the_lock_watcher_and_the_kiosk_come_back(self):
        with self.assertRaises(setup.SetupError), contextlib.redirect_stdout(io.StringIO()):
            setup.uninstall(setup.Sudo())
        self.assertTrue(setup.DROPIN.exists())
        self.assertTrue(setup.LOCK_UNIT.exists())
        self.assertEqual(self.calls[-2:], [
            f"systemctl --user enable --now {setup.LOCK_UNIT_NAME}",
            f"systemctl --user start {setup.KIOSK_UNIT}"])
        self.assertFalse(any("root-setup.sh" in call for call in self.calls))


class Identify(unittest.TestCase):
    def test_every_key_is_told(self):
        try:
            from PySide6 import QtTest  # noqa: F401
        except ImportError:
            self.skipTest("no PySide6")
        script = """if True:
            import sys
            sys.path.insert(0, sys.argv[1])
            import identify
            from PySide6.QtCore import Qt
            from PySide6.QtGui import QGuiApplication
            from PySide6.QtTest import QTest
            app = QGuiApplication(["x"])
            window = identify.CodeWindow("417")
            window.show()
            K = Qt.Key
            for key in (K.Key_Backspace, K.Key_4, K.Key_A, K.Key_2, K.Key_Backspace, K.Key_1,
                        K.Key_7, K.Key_Return, K.Key_Return, K.Key_3, K.Key_Backspace):
                QTest.keyClick(window, key)
            """
        result = subprocess.run([sys.executable, "-I", "-c", script, str(ROOT)], text=True,
                                capture_output=True, timeout=30,
                                env=dict(os.environ, QT_QPA_PLATFORM="offscreen"))
        self.assertEqual(result.stdout.splitlines(), [
            "typing 4", "typing 42", "typing 4", "typing 41", "typing 417", "typed 417",
            "typing 3", "typing"], result.stderr)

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
