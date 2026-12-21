"""The probe: what it says, what it leaves out, and that it puts things back."""

import contextlib
import io
import os
import pathlib
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import edge_hw as hw  # noqa: E402
import edge_probe as probe  # noqa: E402
from test_apply import FakeKernel  # noqa: E402
from test_hw import block_checksum, fake_edid  # noqa: E402

OPEN = "NVRM version: NVIDIA UNIX Open Kernel Module for x86_64  620.73.04  Release Build  (x)"
CLOSED = "NVRM version: NVIDIA UNIX x86_64 Kernel Module  580.95.05  Tue Sep  1 2026"


def facts(**changes):
    edge = {"name": "DP-3", "card": "card1", "driver": "nvidia", "connected": True,
            "edge": True, "nondesktop": False}
    f = {"commit": "abc", "os": "CachyOS", "image": False, "kernel": "7.3.8", "kind": "kde",
         "session": "wayland", "desktop": "KDE", "compositor": "kwin 6.8.4", "cards": [],
         "edges": [edge], "others": [{"name": "DP-1"}], "nvidia": "620.73.04",
         "nvidia_module": "open", "nvidia_modeset": "Y", "override": True, "override_now": "",
         "path_now": "", "lockdown": "none", "selinux": "none",
         "tools": {"cage": True, "gcc": True, "gdbus": True, "sudo": True}, "cage": "",
         "python": "/usr/bin/python3", "pyside": "6.12.1", "gi": None, "touch": True,
         "installed": None, "lease_gpus": ["0000:01:00.0"], "lease_offers": []}
    return {**f, **changes}


class Private(unittest.TestCase):
    def test_serials_in_every_form(self):
        edid = bytearray(fake_edid(extensions=0))
        edid[12:16] = (305419896).to_bytes(4, "little")
        edid[72:90] = b"\0\0\0\xff\0" + b"AB12CD34EF\n  "
        found = probe.edid_serials(bytes(block_checksum(edid)))
        self.assertEqual(found, {"305419896", "12345678", "0x12345678", "AB12CD34EF"})
        self.assertEqual(probe.edid_serials(fake_edid()), set())

    def test_scrub(self):
        words = {"AB12CD34EF": "<serial>", "/home/sam": "~", "box": "<computer>", "sam": "<user>"}
        text = ("box kernel: monitor ab12cd34ef in /home/sam/x for sam at 10.0.0.7:80, "
                "00:11:22:aa:bb:cc, 01234567-89ab-cdef-0123-456789abcdef")
        self.assertEqual(probe.scrub(text, words),
                         "<computer> kernel: monitor <serial> in ~/x for <user> at <address>:80, "
                         "<address>, <uuid>")

    def test_scrub_leaves_the_rest(self):
        text = "nvidia 620.73.04, kernel 7.3.6-300.fc45, 0000:01:00.0, sandbox same 127.0.0.1"
        self.assertEqual(probe.scrub(text, {"box": "<computer>", "sam": "<user>"}), text)


class Facts(unittest.TestCase):
    def test_which_nvidia_module(self):
        self.assertEqual((probe.nvidia_module(OPEN), probe.nvidia_version(OPEN)), ("open", "620.73.04"))
        self.assertEqual((probe.nvidia_module(CLOSED), probe.nvidia_version(CLOSED)),
                         ("closed", "580.95.05"))
        self.assertIsNone(probe.nvidia_module(""))

    def test_nothing_in_the_way(self):
        self.assertEqual(probe.blockers(facts()), [])
        # GNOME needs no override from the kernel.
        self.assertEqual(probe.blockers(facts(kind="gnome", override=False, gi=True)), [])

    def test_never_the_only_screen(self):
        (why,) = probe.blockers(facts(others=[]))
        self.assertIn("only screen", why)

    def test_reasons(self):
        for change, words in (({"edges": []}, "No Xeneon Edge"), ({"session": "x11"}, "Wayland"),
                              ({"kind": None, "desktop": "sway"}, "sway"),
                              ({"override": False}, "CONFIG_DRM"), ({"installed": "edid"}, "uninstall"),
                              ({"lease_gpus": []}, "lend out"), ({"path_now": "/x"}, "in use"),
                              ({"lease_gpus": None, "lease_offers": "no answer"}, "no answer"),
                              ({"pyside": ""}, "PySide6"), ({"gi": False, "kind": "gnome"}, "PyGObject")):
            self.assertTrue(any(words in why for why in probe.blockers(facts(**change))), change)

    def test_the_report_says_why_not(self):
        text = probe.report(facts(others=[]))
        self.assertIn("live try:    not possible\n  - The Edge is the only screen.", text)
        self.assertIn("nvidia:      620.73.04, open kernel module, modeset Y", text)


class Report(unittest.TestCase):
    LOG = """--- as device mode draws it
00:00:00.027 [INFO] [render/egl.c:370] Supported EGL display extensions: EGL_KHR_create_context_no_error
00:00:00.028 [INFO] [render/gles2/renderer.c:541] GL renderer: NVIDIA GeForce RTX 4070
00:00:00.030 [ERROR] [libinput] event3: opening input device failed (Permission denied).
00:00:00.033 [INFO] [types/wlr_drm_lease_v1.c:593] Skipping /dev/dri/card0: failed to get read-only DRM FD
00:00:00.040 [ERROR] [backend/drm/atomic.c:81] connector DP-3: Atomic commit failed: Invalid argument
qt.qpa.wayland: Failed to initialize graphics backend
"""

    def test_cage_lines(self):
        self.assertEqual([x.split("] ")[-1] for x in probe.cage_lines(self.LOG)],
                         ["--- as device mode draws it", "GL renderer: NVIDIA GeForce RTX 4070",
                          "event3: opening input device failed (Permission denied).",
                          "connector DP-3: Atomic commit failed: Invalid argument",
                          "qt.qpa.wayland: Failed to initialize graphics backend"])

    def test_counted(self):
        self.assertEqual(probe.counted(["a", "b", "a"]), ["a  (2 times)", "b"])

    def attempt(self, **changes):
        a = probe.Try(facts(**changes))
        a.cage_log = self.LOG
        return a

    def test_steps_not_reached_are_named(self):
        a = self.attempt()
        with contextlib.redirect_stdout(io.StringIO()):
            a.step(probe.STEPS[0], True, "3.2 s")
            with self.assertRaises(probe.Stop):
                a.step(probe.STEPS[1], False, "after 15.0 s")
        text = probe.report(a.f, a, ["something stuck"], probe.STEPS[1])
        self.assertIn("""1. the driver marks the Edge as no desktop screen: yes (3.2 s)
2. the desktop offers it for leasing: NO (after 15.0 s)
3. the lease is granted: not reached
4. a picture shows on the Edge: not reached
5. touch arrives: not reached
stopped at: the desktop offers it for leasing
put back: NOT COMPLETELY
  - something stuck""", text)
        self.assertNotIn("EGL_KHR", text)

    def test_gnome_has_its_own_first_step(self):
        a = self.attempt(kind="gnome", gi=True)
        self.assertIn("1. GNOME sets the Edge for lease: not reached", probe.report(a.f, a, [], "x"))


class HandBack(unittest.TestCase):
    def order(self, confirmed):
        """What happens as the try ends, in order."""
        done = []

        class Client:
            def give_back(self, lease):
                done.append(f"give back {lease}")
                return confirmed

        class Device:
            blank = staticmethod(lambda fd: done.append("blank"))

        with mock.patch.object(probe.os, "close", lambda fd: done.append("close")), \
                mock.patch.object(probe.time, "sleep", lambda s: done.append("wait")):
            probe.Try.hand_back(Device, Client(), 9, 5)
        return done

    def test_the_lease_ends_before_its_fd_closes(self):
        self.assertEqual(self.order(True), ["blank", "give back 9", "close"])

    def test_without_an_answer_it_waits(self):
        self.assertEqual(self.order(False), ["blank", "give back 9", "wait", "close"])


class Helper(unittest.TestCase):
    """What runs as root, on a fake kernel and fake folders."""

    KEPT = ("FIRMWARE_DIR", "OVERRIDE", "STATE", "Kernel")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = pathlib.Path(self.tmp.name)
        self.hw = {name: getattr(hw, name) for name in self.KEPT}
        self.real = (probe.RUN_RULES, probe.udev, probe.output, sys.stdin)
        self.signals = {n: signal.getsignal(n) for n in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
        probe.RUN_RULES = str(root / "rules.d")
        self.rules_seen = []
        probe.udev = lambda: self.rules_seen.append(sorted(
            p.name for p in pathlib.Path(probe.RUN_RULES).glob("*")))
        probe.output = lambda cmd, timeout=10: "nvidia-drm: hello\nusb 1-2: not this\n"

        def kernel():
            self.kernel = FakeKernel(str(root))
            self.kernel.plug("card1", "DP-3", fake_edid())
            return self.kernel
        hw.Kernel = kernel
        self.read_end, self.write_end = os.pipe()
        sys.stdin = os.fdopen(self.read_end)

    def tearDown(self):
        sys.stdin.close()
        with contextlib.suppress(OSError):
            os.close(self.write_end)
        probe.RUN_RULES, probe.udev, probe.output, sys.stdin = self.real
        for name, value in self.hw.items():
            setattr(hw, name, value)
        for number, handler in self.signals.items():
            signal.signal(number, handler)
        self.tmp.cleanup()

    def run_helper(self, *args, **kwargs):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            probe.helper(*args, **kwargs)
        return out.getvalue().splitlines()

    def test_all_back_when_the_try_ends(self):
        os.close(self.write_end)
        lines = self.run_helper("DP-3", "edid", os.getpid())
        self.assertIn("ready 1", lines)
        self.assertEqual(lines[-1], "reverted 1")
        self.assertLess(lines.index("ready 1"),
                        lines.index("log the Edge on DP-3 is an ordinary monitor again"))
        self.assertEqual(self.kernel.param(), "")
        self.assertEqual(self.kernel.firmware_path(), "")
        self.assertEqual(self.kernel.edid("DP-3"), fake_edid())
        # The rules were there for the switch, and before udev's number 73.
        self.assertEqual(self.rules_seen[0], ["71-probe-xeneon-edge-touch.rules",
                                              "72-probe-xeneon-edge-hotplug.rules"])
        self.assertFalse(pathlib.Path(probe.RUN_RULES).exists())
        self.assertIn("kernel nvidia-drm: hello", lines)
        self.assertFalse(any("not this" in line for line in lines))

    def test_back_when_the_try_is_gone(self):
        gone = subprocess.Popen(["true"])
        gone.wait()
        self.assertEqual(self.run_helper("DP-3", "edid", gone.pid)[-1], "reverted 1")
        self.assertEqual(self.kernel.param(), "")

    def test_back_when_time_is_up(self):
        self.assertEqual(self.run_helper("DP-3", "edid", os.getpid(), seconds=0)[-1], "reverted 1")
        self.assertEqual(self.kernel.param(), "")

    def test_gnome_needs_no_override(self):
        os.close(self.write_end)
        lines = self.run_helper("DP-3", "mutter", os.getpid())
        self.assertIn("ready 1", lines)
        self.assertEqual(lines[-1], "reverted 1")
        self.assertEqual(self.kernel.log, [])


class Lines(unittest.TestCase):
    def test_wait_line(self):
        proc = subprocess.Popen(["sh", "-c", "echo other; echo frame; sleep 0.2; echo tap 5 9"],
                                stdout=subprocess.PIPE)
        self.assertEqual(probe.wait_line(proc, "frame", 5), "")
        self.assertEqual(probe.wait_line(proc, "tap", 5), "5 9")
        self.assertIsNone(probe.wait_line(proc, "tap", 5))
        proc.wait()
        proc.stdout.close()

    def test_limit(self):
        with self.assertRaises(probe.TooLong), probe.limit(0.05):
            signal.pause()


if __name__ == "__main__":
    unittest.main()
