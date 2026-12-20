"""An install and uninstall started by another program, with --json.

root-helper.sh runs for real here, but everything it and the installer start
is a stand-in: PATH holds nothing else, and root-setup.sh is one too.
"""

import ast
import contextlib
import io
import json
import os
import pathlib
import shutil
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

#: Each writes its name and arguments to $CALLS.
LOG = '#!/bin/bash\necho "${0##*/} $*" >> "$CALLS"\n'
PKEXEC = LOG + '''\
case "$ANSWER" in
    dismissed) echo "Error executing command as another user: Request dismissed"; exit 126 ;;
    refused) echo "Error executing command as another user: Not authorized"; exit 127 ;;
    no-agent) echo "Error executing command as another user: No authentication agent found."
              exit 127 ;;
esac
shift
exec "$@"
'''
#: The kiosk is running unless $KIOSK says otherwise.
SYSTEMCTL = LOG + '''\
[ "$2" = is-active ] && { echo "${KIOSK:-active}"; exit 0; }
echo "systemctl says hello"
'''
ROOT_SETUP = LOG + 'echo "the root part, $1"\nexit "${ROOT_EXIT:-0}"\n'
#: Like identify.py: says where it is, and stays until its input closes.
IDENTIFY = '''\
import os
import sys
with open(os.environ["CALLS"], "a") as f:
    f.write("identify.py\\n")
with open(__file__ + ".args", "w") as f:
    f.write("\\n".join(sys.argv[1:]))
print("shown DP-3", flush=True)
if os.path.exists(__file__ + ".says"):
    print(open(__file__ + ".says").read(), flush=True)
sys.stdin.read()
'''


class Computer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = pathlib.Path(tmp.name)
        self.bin, self.here = self.home / "bin", self.home / "download"
        self.calls_file = self.home / "calls"
        self.bin.mkdir()
        self.here.mkdir()
        for name in setup.FILES:
            shutil.copy2(ROOT / name, self.here / name)
        (self.here / "root-setup.sh").write_text(ROOT_SETUP)
        (self.here / "identify.py").write_text(IDENTIFY)
        for name in ("bash", "dirname", "readlink"):
            (self.bin / name).symlink_to(shutil.which(name))
        self.program("pkexec", PKEXEC)
        self.program("systemctl", SYSTEMCTL)
        self.program("gcc", LOG)
        for name in ("dnf", "apt-get", "pacman"):
            self.program(name, LOG)
        self.program("sudo", LOG + '[ "$1" = -v ] || exec "$@"\n')
        self.env = {"PATH": str(self.bin), "CALLS": str(self.calls_file), "HOME": str(self.home),
                    "XDG_DATA_HOME": str(self.home / "data"),
                    "XDG_CONFIG_HOME": str(self.home / "config"), "ANSWER": "yes"}

    def program(self, name, text):
        (self.bin / name).write_text(text)
        (self.bin / name).chmod(0o755)

    def calls(self, *names):
        """What was started, in order; only these programs if any are named."""
        if not self.calls_file.exists():
            return []
        return [line for line in self.calls_file.read_text().splitlines()
                if not names or line.split()[0] in names]


class Helper(Computer):
    def ask(self, *lines):
        result = subprocess.run(["/bin/bash", str(self.here / "root-helper.sh")],
                                input="".join(f"{line}\n" for line in lines),
                                capture_output=True, text=True, env=self.env, timeout=30)
        self.assertEqual(result.stderr, "")
        return result.stdout.splitlines()

    def test_nothing_asked_nothing_done(self):
        self.assertEqual(self.ask(), ["ready"])
        self.assertEqual(self.calls(), [])

    def test_one_after_the_other(self):
        self.assertEqual(self.ask("install DP-3", "touch-install"), [
            "ready", ": the root part, install", "exit 0",
            ": the root part, touch-install", "exit 0"])
        self.assertEqual(self.calls(), ["root-setup.sh install DP-3",
                                        "root-setup.sh touch-install"])

    def test_the_exit_code_of_the_root_part(self):
        self.env["ROOT_EXIT"] = "3"
        self.assertEqual(self.ask("uninstall")[-1], "exit 3")

    def test_anything_else_is_refused(self):
        for line in ("status", "install", "install DP-3 DP-4", "install ../x", "install $(id)",
                     "install DP-3; id", "uninstall now", "bash", "packages", "packages dnf",
                     "packages dnf vim", "packages dnf cage vim", "packages zypper cage",
                     "packages dnf --repo=x cage", "*"):
            with self.subTest(line):
                answer = self.ask(line)
                self.assertEqual(answer[-1], "exit 2", answer)
                self.assertTrue(answer[1].startswith(": refused: "), answer)
                self.assertEqual(self.calls(), [])

    def test_the_packages_are_the_installers(self):
        for manager, packages in setup.PACKAGES.items():
            if manager == "rpm-ostree":
                continue
            with self.subTest(manager):
                self.calls_file.unlink(missing_ok=True)
                names = list(packages.values())
                self.assertEqual(self.ask(f"packages {manager} {' '.join(names)}")[-1], "exit 0")
                self.assertEqual(self.calls()[-1].split(),
                                 setup.install_command(manager, names)[1:])
        self.assertEqual(self.ask("packages rpm-ostree cage")[-1], "exit 2")


class Run(Computer):
    """install and uninstall in this process, with the hardware made up."""

    def go(self, *args, typed="", packages=(), kind="hyprland", nondesktop=False, patches=()):
        """The events, with typed as the other program's answers; None for
        one that says nothing and keeps the line open."""
        out = io.StringIO()
        unit = self.home / "edge-kiosk.service"
        unit.write_text(f"[Service]\nExecStart={sys.executable} -m qml_kiosk.main\n")
        target = self.home / "data" / "edge-device"
        units = self.home / "config" / "systemd" / "user"
        (units / "edge-kiosk.service.d").mkdir(parents=True, exist_ok=True)

        def connectors():
            switched = " install " in (self.calls("root-setup.sh") or [""])[-1]
            return [{"name": "DP-3", "card": "card0", "driver": "amdgpu", "connected": True,
                     "edge": True, "nondesktop": nondesktop or switched, "model": "XENEON EDGE"}]

        found = [([], [], kind, (list(packages), "dnf")), ([], [], kind, ([], "dnf"))]
        read, write = os.pipe()
        with contextlib.ExitStack() as stack:
            if typed is None:
                stack.callback(os.close, write)
            else:
                os.write(write, typed.encode())
                os.close(write)
            stack.enter_context(mock.patch.dict(os.environ, self.env, clear=True))
            stack.enter_context(mock.patch.multiple(
                setup, front=setup.Terminal(), HERE=self.here, TARGET=target,
                DROPIN=units / "edge-kiosk.service.d" / "10-edge-device.conf",
                LOCK_UNIT=units / setup.LOCK_UNIT_NAME, MONITORS_XML=self.home / "monitors.xml",
                preflight=mock.Mock(side_effect=found), kiosk_unit_file=lambda: unit,
                old_setup=lambda: []))
            stack.enter_context(mock.patch.multiple(
                setup.edge_hw, connectors=connectors, touch_devices=lambda: [],
                active_override=lambda: "DP-3" if nondesktop else None))
            stack.enter_context(mock.patch.object(setup.secrets, "randbelow", lambda n: 317))
            stack.enter_context(mock.patch.object(sys, "stdin", stack.enter_context(
                os.fdopen(read))))
            stack.enter_context(mock.patch.object(sys, "argv", ["edge_setup.py", *args]))
            for patch in patches:
                stack.enter_context(patch)
            stack.enter_context(contextlib.redirect_stdout(out))
            self.code = setup.main(["edge_setup.py", *args])
        self.target, self.units = target, units
        if "--json" not in args:
            return out.getvalue()
        self.events = [json.loads(line) for line in out.getvalue().splitlines()]
        return [(e["event"], e.get("id")) for e in self.events if e["event"] != "log"]

    def failed(self):
        return [reason["id"] for reason in self.events[-1]["reasons"]]

    def test_install(self):
        self.assertEqual(self.go("install", "--json", typed="111\n417\n"), [
            ("step", "password"), ("code", "code"), ("code", "wrong-code"),
            ("step", "switching"), ("done", "installed")])
        self.assertEqual(self.code, 0)
        self.assertEqual(self.calls("pkexec", "root-setup.sh", "sudo"), [
            f"pkexec --disable-internal-agent /bin/bash {self.here / 'root-helper.sh'}",
            "root-setup.sh install DP-3"])
        self.assertTrue((self.target / "root-helper.sh").exists())
        self.assertIn("EDGE_CONNECTOR=DP-3",
                      (self.units / "edge-kiosk.service.d" / "10-edge-device.conf").read_text())
        # What the programs print is in the log, between the events.
        log = [e["line"] for e in self.events if e["event"] == "log"]
        self.assertIn("systemctl says hello", log)
        self.assertIn("the root part, install", log)

    def test_the_dashboard_is_out_of_the_way_while_the_code_shows(self):
        # Full screen on the Edge as a window, it covered the code window on
        # Hyprland (CachyOS desktop, 2026-12-20).
        kiosk = f"systemctl --user {{}} {setup.KIOSK_UNIT}".format
        for typed, ending in (("417\n", "installed"), ("\n", "cancelled")):
            with self.subTest(ending):
                self.calls_file.unlink(missing_ok=True)
                self.go("install", "--json", typed=typed)
                order = self.calls("systemctl", "identify.py", "root-setup.sh")
                shown = order.index("identify.py")
                self.assertEqual(order[shown - 1:shown + 2],
                                 [kiosk("stop"), "identify.py", kiosk("start")])
                switched = order[shown + 2:]
                if ending == "installed":
                    self.assertLess(switched.index("root-setup.sh install DP-3"),
                                    switched.index(kiosk("restart")))
                else:
                    self.assertEqual(self.failed(), ["cancelled"])
                    self.assertEqual([c for c in switched if setup.KIOSK_UNIT in c], [])

    def test_a_dashboard_that_was_not_running_is_not_started(self):
        self.env["KIOSK"] = "inactive"
        self.go("install", "--json", typed="\n")
        self.assertEqual([c for c in self.calls("systemctl") if setup.KIOSK_UNIT in c],
                         [f"systemctl --user is-active {setup.KIOSK_UNIT}"])

    def test_the_code_typed_on_the_edge_is_seen_live(self):
        (self.here / "identify.py.says").write_text(
            "typing 1\ntyping\ntyping 4\ntyping 42\ntyped 42\n"
            "typing 4\ntyping 41\ntyping 417\ntyped 417\n")
        self.assertEqual([e for e, _ in self.go("install", "--json", typed=None)], [
            "step", "code", *["typing"] * 4, "code", *["typing"] * 3, "step", "done"])
        self.assertEqual([e["digits"] for e in self.events if e["event"] == "typing"],
                         ["1", "", "4", "42", "4", "41", "417"])

    def test_a_reinstall_needs_no_code(self):
        self.assertEqual(self.go("install", "--json", nondesktop=True), [
            ("step", "password"), ("step", "switching"), ("done", "updated")])

    def test_cancelled(self):
        for typed in ("", "\n", "1\n2\n3\n"):
            with self.subTest(typed):
                self.assertEqual(self.go("install", "--json", typed=typed)[-1][0], "failed")
                self.assertEqual((self.failed(), self.code), (["cancelled"], 1))
                self.assertEqual(self.calls("root-setup.sh", "gcc"), [])
                self.assertFalse(self.target.exists())

    def test_packages_go_first_with_the_same_password(self):
        self.assertEqual(self.go("install", "--json", typed="417\n", packages=["cage"]), [
            ("step", "password"), ("step", "packages"), ("code", "code"),
            ("step", "switching"), ("done", "installed")])
        self.assertEqual([c.split()[0] for c in self.calls("pkexec", "dnf", "root-setup.sh")],
                         ["pkexec", "dnf", "root-setup.sh"])

    def test_packages_that_do_not_install(self):
        self.program("dnf", LOG + 'echo "no network"\nexit 1\n')
        self.go("install", "--json", typed="417\n", packages=["cage"])
        self.assertEqual(self.failed(), ["packages-failed"])
        self.assertEqual(self.events[-1]["command"], ["sudo", "dnf", "install", "-y", "cage"])
        self.assertIn({"event": "log", "line": "no network"}, self.events)

    def test_no_password_changes_nothing(self):
        for answer, reason in (("dismissed", "password-declined"), ("refused", "password-refused"),
                               ("no-agent", "no-password-window")):
            for command in ("install", "uninstall"):
                with self.subTest(answer=answer, command=command):
                    self.env["ANSWER"] = answer
                    self.calls_file.unlink(missing_ok=True)
                    self.go(command, "--json", typed="417\n")
                    self.assertEqual((self.failed(), self.code), ([reason], 1))
                    self.assertEqual([c.split()[0] for c in self.calls()], ["pkexec"])

    def test_without_a_password_window_the_terminal_command(self):
        self.env["ANSWER"] = "no-agent"
        self.go("install", "--json", "--lang=de")
        self.assertEqual(self.events[-1]["command"],
                         [str(self.here / "edge_setup.py"), "install"])
        (self.bin / "pkexec").unlink()
        self.assertEqual(self.go("install", "--json"), [("failed", None)])
        self.assertEqual(self.failed(), ["no-password-window"])

    def test_a_root_part_that_fails(self):
        self.env["ROOT_EXIT"] = "1"
        self.go("install", "--json", typed="417\n")
        self.assertEqual(self.failed(), ["step-failed"])
        self.assertIn("root-helper.sh install DP-3 (exit 1)",
                      self.events[-1]["reasons"][0]["text"]["en"])

    def test_a_helper_that_is_gone_is_no_success(self):
        for before in ("exit 0\n", "read -r line\nexit 0\n"):
            with self.subTest(before):
                self.program("pkexec", LOG + "echo ready\n" + before)
                self.go("install", "--json", typed="417\n")
                self.assertEqual(self.failed(), ["step-failed"])
                self.assertIn("ended early", self.events[-1]["reasons"][0]["text"]["en"])

    def test_a_crash_still_ends(self):
        self.go("install", "--json", typed="417\n", patches=[
            mock.patch.object(setup, "copy_files", side_effect=ZeroDivisionError("oops"))])
        self.assertEqual((self.failed(), self.code), (["unexpected"], 1))
        self.assertTrue(any("ZeroDivisionError" in e.get("line", "") for e in self.events))

    def test_a_dry_run(self):
        self.assertEqual(self.go("install", "--json", "--dry-run", typed="417\n"),
                         [("code", "code"), ("done", "dry-run")])
        self.assertEqual(self.calls("pkexec", "root-setup.sh", "gcc"), [])
        self.assertFalse(self.target.exists())

    def test_the_hint_on_the_edge_in_the_language_asked_for(self):
        for args, lang in (((), "en"), (("--lang=en",), "en"), (("--lang=de",), "de")):
            self.go("install", "--json", "--dry-run", *args)
            given = (self.here / "identify.py.args").read_text()
            self.assertIn(Reason("code-hint").as_dict()["text"][lang], given)

    def test_gnome_asks_to_keep_the_settings(self):
        def kept(*args, **kwargs):
            (self.home / "monitors.xml").write_text("<monitors/>")

        self.assertEqual(self.go("install", "--json", typed="417\n", kind="gnome", patches=[
            mock.patch.object(setup, "gnome_for_lease", side_effect=[False, True]),
            mock.patch.object(setup.edge_mutter, "set_for_lease", side_effect=kept),
            mock.patch.object(setup.time, "sleep")]), [
                ("step", "password"), ("code", "code"), ("step", "switching"),
                ("step", "keep-changes"), ("done", "installed-gnome")])
        self.assertEqual(self.calls("root-setup.sh"), ["root-setup.sh touch-install"])

    def test_nobody_reading_does_not_stop_it(self):
        read, write = os.pipe()
        os.close(read)
        with os.fdopen(write, "w") as out:
            events = setup.Events(out)
            events.step("switching")
            events.say("still here")
            # What is left in the buffer fails once more when it closes.
            os.dup2(os.open(os.devnull, os.O_WRONLY), out.fileno())

    def test_a_terminal_still_gets_sudo_and_plain_text(self):
        # Their output would go to the terminal the tests run in.
        self.program("systemctl", LOG)
        (self.here / "root-setup.sh").write_text(LOG)
        with mock.patch("builtins.input", return_value="y"):
            text = self.go("install", typed="417\n", packages=["cage"])
        self.assertEqual(self.code, 0)
        self.assertIn("type the code you see there, then Enter.", text)
        self.assertTrue(text.endswith("\n\nDone. The Edge is a device now, with the dashboard on "
                                      "it; no reboot needed.\n"), text)
        self.assertNotIn("--hint", (self.here / "identify.py.args").read_text())
        self.assertEqual(self.calls("pkexec", "sudo", "dnf", "root-setup.sh"), [
            "sudo dnf install -y cage", "dnf install -y cage", "sudo -v",
            f"sudo bash {self.target / 'root-setup.sh'} install DP-3",
            "root-setup.sh install DP-3"])
        text = self.go("uninstall")
        self.assertTrue(text.endswith("\n\nRemoved. The Edge is an ordinary monitor again.\n"))
        self.assertEqual(self.calls("pkexec", "sudo")[-2:], [
            "sudo -v", f"sudo bash {self.here / 'root-setup.sh'} uninstall"])

    def test_uninstall_after_install(self):
        self.go("install", "--json", typed="417\n")
        self.calls_file.unlink()
        self.assertEqual(self.go("uninstall", "--json"), [
            ("step", "password"), ("step", "removing"), ("done", "removed")])
        self.assertEqual(self.events[-1]["notes"], [])
        self.assertFalse(self.target.exists())
        order = [c for c in self.calls("pkexec", "systemctl", "root-setup.sh")]
        self.assertTrue(order[0].startswith("pkexec "))
        self.assertIn(f"systemctl --user stop {setup.KIOSK_UNIT}", order)
        self.assertLess(order.index(f"systemctl --user stop {setup.KIOSK_UNIT}"),
                        order.index("root-setup.sh uninstall"))


class Command(Computer):
    """As a program of its own: nothing but events on its output."""

    def run_it(self, *args, **env):
        result = subprocess.run([sys.executable, "-I", str(self.here / "edge_setup.py"), *args],
                                stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                env={**self.env, **env}, timeout=60)
        self.assertEqual(result.stderr, "")
        self.assertTrue(result.stdout.isascii())
        return result.returncode, [json.loads(line) for line in result.stdout.splitlines()]

    def test_uninstall(self):
        code, events = self.run_it("uninstall", "--json")
        self.assertEqual((code, events[-1]["event"]), (0, "done"))
        self.assertEqual(self.calls("root-setup.sh"), ["root-setup.sh uninstall"])

    def test_an_install_that_cannot_work(self):
        code, events = self.run_it("install", "--json", XDG_SESSION_TYPE="tty",
                                   XDG_CURRENT_DESKTOP="sway")
        self.assertEqual((code, events[-1]["event"]), (1, "failed"))
        self.assertLessEqual({"no-wayland", "desktop-untried"},
                             {reason["id"] for reason in events[-1]["reasons"]})
        self.assertEqual(self.calls("pkexec", "root-setup.sh"), [])


class Texts(unittest.TestCase):
    def test_the_installer_only_says_what_is_there(self):
        """Every Reason and step by a name TEXTS has, and no plain text where
        another program would get it in English only."""
        tree = ast.parse((ROOT / "edge_setup.py").read_text())
        used = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and node.args:
                name = getattr(node.func, "id", getattr(node.func, "attr", ""))
                if name in ("Reason", "step"):
                    used |= {n.value for n in ast.walk(node.args[0])
                             if isinstance(n, ast.Constant) and isinstance(n.value, str)}
        used.discard("mutter")
        self.assertLessEqual(used - {""}, set(edge_reasons.TEXTS))
        self.assertEqual(set(edge_reasons.TEXTS) - used, set())
        plain = {f.name for f in ast.walk(tree) if isinstance(f, ast.FunctionDef)
                 for node in ast.walk(f)
                 if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "SetupError"
                 and isinstance(node.args[0], (ast.Constant, ast.JoinedStr, ast.BinOp))}
        # update is for a terminal, and so is the packages question.
        self.assertEqual(plain, {"update", "packages"})

    def test_the_readme_lists_the_events(self):
        readme = (ROOT / "README.md").read_text()
        for event in ("step", "code", "typing", "done", "failed", "log"):
            self.assertIn(f"| `{event}` |", readme)


if __name__ == "__main__":
    unittest.main()
