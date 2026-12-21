"""The check another program can call, without looking at the real system."""

import contextlib
import io
import json
import pathlib
import shutil
import string
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import edge_reasons  # noqa: E402
import edge_setup as setup  # noqa: E402
from edge_reasons import Reason  # noqa: E402


def conn(name, driver="amdgpu", edge=False, model="", connected=True):
    return {"name": name, "card": "card0", "driver": driver, "connected": connected,
            "edge": edge, "nondesktop": False, "model": model}


def ids(reasons):
    return [reason["id"] for reason in reasons]


class Texts(unittest.TestCase):
    def test_both_languages_take_the_same_values(self):
        def names(text):
            return {field for _, field, _, _ in string.Formatter().parse(text) if field}
        for key, (english, german) in edge_reasons.TEXTS.items():
            self.assertTrue(english and german, key)
            self.assertNotEqual(english, german, key)
            self.assertEqual(names(english), names(german), key)

    def test_the_installer_shows_the_english_one(self):
        reason = Reason("gnome-too-old", needed=48)
        self.assertEqual(str(reason), reason.as_dict()["text"]["en"])
        self.assertIn("48", reason.as_dict()["text"]["de"])
        self.assertEqual(str(setup.SetupError(Reason("several-edges"))),
                         edge_reasons.TEXTS["several-edges"][0])


class Look(unittest.TestCase):
    def look(self, connectors, kind="kde", errors=(), packages=((), "pacman"), installed=None,
             copy="0.1.0"):
        found = list(errors), [], kind, (list(packages[0]), packages[1])
        with mock.patch.object(setup, "preflight", return_value=found), \
                mock.patch.object(setup.edge_hw, "connectors", return_value=connectors), \
                mock.patch.object(setup.edge_hw, "active_override", return_value=None), \
                mock.patch.object(setup, "installed_method", return_value=installed), \
                mock.patch.object(setup, "installed_version", return_value=copy):
            return setup.look()

    def test_a_tried_setup(self):
        found = self.look([conn("DP-1", model="OFFICE"), conn("DP-3", edge=True)])
        self.assertTrue(found["possible"])
        self.assertEqual((found["reasons"], found["notes"]), ([], []))
        self.assertEqual((found["desktop"], found["connector"], found["driver"]),
                         ("kde", "DP-3", "amdgpu"))
        self.assertFalse(found["installed"])
        self.assertEqual(found["packages"], {"names": [], "command": [], "restart": False})

    def test_tried_and_untried_pairs(self):
        edge = [conn("DP-3", edge=True)]
        self.assertEqual(self.look(edge, kind="hyprland")["notes"], [])
        edge = [conn("DP-3", "xe", edge=True)]
        self.assertEqual(ids(self.look(edge, kind="kde")["notes"]), ["service-untried"])
        self.assertEqual(self.look(edge, kind="gnome")["notes"], [])

    def test_nvidia_on_the_other_monitors_is_fine(self):
        found = self.look([conn("DP-1", "nvidia"), conn("DP-2", "nvidia"),
                           conn("DP-4", "amdgpu", edge=True)])
        self.assertTrue(found["possible"])
        self.assertEqual(found["notes"], [])

    def test_the_edge_on_nvidia_is_a_note(self):
        edge = [conn("DP-1"), conn("DP-4", "nvidia", edge=True)]
        found = self.look(edge)
        self.assertTrue(found["possible"])
        self.assertEqual((ids(found["reasons"]), ids(found["notes"])), ([], ["nvidia"]))
        self.assertEqual(ids(self.look(edge, kind="hyprland")["notes"]),
                         ["nvidia", "service-untried"])
        self.assertEqual(ids(self.look(edge, kind="gnome")["notes"]), ["nvidia"])

    def test_an_untried_driver_is_only_a_note(self):
        found = self.look([conn("DP-1", "nouveau", edge=True)], kind="gnome")
        self.assertTrue(found["possible"])
        self.assertEqual(ids(found["notes"]), ["driver-untried"])

    def test_no_edge(self):
        found = self.look([conn("DP-1", model="OFFICE"), conn("DP-2"),
                           conn("DP-3", edge=True, connected=False)])
        self.assertEqual(ids(found["reasons"]), ["no-edge"])
        self.assertIn("DP-1 (OFFICE), DP-2)", found["reasons"][0]["text"]["de"])
        self.assertIsNone(found["connector"])
        self.assertEqual(ids(self.look([])["reasons"]), ["no-display"])

    def test_every_reason_is_listed(self):
        found = self.look([], errors=[Reason("no-wayland"), Reason("no-edge-dash", unit="x")])
        self.assertEqual(ids(found["reasons"]), ["no-wayland", "no-edge-dash", "no-display"])

    def test_an_untried_desktop_says_so_once(self):
        found = self.look([conn("DP-3", edge=True)], kind=None, errors=[Reason("desktop-untried")])
        self.assertEqual(ids(found["reasons"] + found["notes"]), ["desktop-untried"])

    def test_packages(self):
        edge = [conn("DP-3", edge=True)]
        found = self.look(edge, packages=(["cage"], "pacman"))
        self.assertTrue(found["possible"])
        self.assertEqual(found["packages"], {
            "names": ["cage"], "restart": False,
            "command": ["sudo", "pacman", "-S", "--needed", "--noconfirm", "cage"]})
        self.assertTrue(self.look(edge, packages=(["cage"], "rpm-ostree"))["packages"]["restart"])

    def test_installed(self):
        self.assertTrue(self.look([conn("DP-3", edge=True)], installed="edid")["installed"])

    def test_versions(self):
        edge = [conn("DP-3", edge=True)]
        found = self.look(edge, installed="edid", copy="0.0.9")
        self.assertEqual((found["version"], found["installed_version"]),
                         (setup.VERSION, "0.0.9"))
        # Installed before the numbered releases, or not at all.
        self.assertIsNone(self.look(edge, installed="edid", copy=None)["installed_version"])
        self.assertIsNone(self.look(edge, installed=None)["installed_version"])


class Version(unittest.TestCase):
    def test_the_installed_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = pathlib.Path(tmp)
            self.assertIsNone(setup.installed_version(target))
            (target / "edge_setup.py").write_text('"""An older one."""\nimport os\n')
            self.assertIsNone(setup.installed_version(target))
            shutil.copy2(ROOT / "edge_setup.py", target / "edge_setup.py")
            self.assertEqual(setup.installed_version(target), setup.VERSION)

    def test_the_changelog_has_this_version_first(self):
        sections = [line.split()[1] for line in (ROOT / "CHANGELOG.md").read_text().splitlines()
                    if line.startswith("## ")]
        self.assertEqual(sections[0], setup.VERSION)


class Install(unittest.TestCase):
    """The install stops for the same reasons, before it asks or changes anything."""

    def refused(self, connectors, errors=()):
        with mock.patch.object(setup, "preflight",
                               return_value=(list(errors), [], "kde", ([], "pacman"))), \
                mock.patch.object(setup.edge_hw, "connectors", return_value=connectors), \
                mock.patch.object(setup.edge_hw, "active_override", return_value=None), \
                mock.patch.object(setup, "run", side_effect=AssertionError("ran something")), \
                contextlib.redirect_stdout(io.StringIO()), \
                self.assertRaises(setup.SetupError) as caught:
            setup.install(setup.Sudo(), False, False)
        return str(caught.exception)

    def test_no_edge(self):
        self.assertIn("(connected: DP-1 (OFFICE))", self.refused([conn("DP-1", model="OFFICE")]))

    def test_all_of_them_on_their_own_lines(self):
        self.assertEqual(self.refused([], [Reason("root"), Reason("no-wayland")]).splitlines(),
                         [edge_reasons.TEXTS["root"][0], edge_reasons.TEXTS["no-wayland"][0]])

    def test_everything_it_imports_is_copied(self):
        for name in setup.FILES:
            self.assertTrue((ROOT / name).exists(), name)
        self.assertIn("edge_reasons.py", setup.FILES)


class Check(unittest.TestCase):
    """The whole command, with the programs it starts replaced."""

    def check(self, *args, session="wayland", desktop="KDE"):
        self.calls = []

        def run(cmd, check=True, **kwargs):
            self.calls.append(cmd[0])
            return subprocess.CompletedProcess(cmd, 0, stdout="")

        out = io.StringIO()
        with mock.patch.object(setup, "run", run), \
                mock.patch.dict(setup.os.environ, {"XDG_SESSION_TYPE": session,
                                                   "XDG_CURRENT_DESKTOP": desktop}), \
                mock.patch.object(setup.edge_hw, "connectors",
                                  return_value=[conn("DP-3", edge=True)]), \
                contextlib.redirect_stdout(out):
            self.assertEqual(setup.main(["edge_setup.py", "check", *args]), 0)
        return out.getvalue()

    def test_json_only_and_no_password(self):
        found = json.loads(self.check("--json", session="tty", desktop="sway"))
        self.assertEqual(found["format"], 1)
        self.assertFalse(found["possible"])
        self.assertLessEqual({"no-wayland", "desktop-untried", "no-edge-dash"},
                             set(ids(found["reasons"])))
        self.assertNotIn("sudo", self.calls)

    def test_the_fields_the_readme_promises(self):
        found = json.loads(self.check("--json"))
        self.assertEqual(set(found), {"format", "version", "possible", "installed",
                                      "installed_version", "reasons", "notes",
                                      "packages", "desktop", "connector", "driver"})
        readme = (ROOT / "README.md").read_text()
        for name in found:
            self.assertIn(f"`{name}`", readme)

    def test_for_people(self):
        self.assertIn("cannot work on this computer as it is:\n  - ", self.check())

    def test_unknown_arguments(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(setup.main(["edge_setup.py", "check", "--yaml"]), 2)


if __name__ == "__main__":
    unittest.main()
