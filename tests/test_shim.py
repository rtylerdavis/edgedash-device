"""The library cage runs with: which input devices it lets cage see."""

import ctypes.util
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

#: Runs with the shim loaded, as cage does: each device's seat, as libinput asks for it.
SEATS = """
import ctypes, sys
udev = ctypes.CDLL(sys.argv[1], mode=ctypes.RTLD_GLOBAL)
udev.udev_new.restype = udev.udev_device_new_from_syspath.restype = ctypes.c_void_p
shim = ctypes.CDLL(None)
shim.udev_device_get_property_value.restype = ctypes.c_char_p
context = ctypes.c_void_p(udev.udev_new())
for path in sys.argv[2:]:
    device = ctypes.c_void_p(udev.udev_device_new_from_syspath(context, path.encode()))
    print(shim.udev_device_get_property_value(device, b"ID_SEAT"),
          shim.udev_device_get_property_value(device, b"SUBSYSTEM"))
"""


class Shim(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("gcc"):
            raise unittest.SkipTest("no gcc")
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.shim = os.path.join(cls.folder.name, "lease_shim.so")
        # As the installer builds it, and any warning is a failure.
        subprocess.run(["gcc", "-shared", "-fPIC", "-O2", "-Wall", "-Werror", "-o", cls.shim,
                        str(ROOT / "lease_shim.c"), "-ldl"], check=True)

    def seats(self, paths, touch_ids=""):
        udev = ctypes.util.find_library("udev")
        if not udev:
            self.skipTest("no libudev")
        done = subprocess.run([sys.executable, "-I", "-c", SEATS, udev, *paths], check=True,
                              capture_output=True, text=True,
                              env={**os.environ, "LD_PRELOAD": self.shim, "EDGE_TOUCH_IDS": touch_ids})
        self.assertEqual(done.stderr, "")
        return [line.split() for line in done.stdout.splitlines()]

    def test_input_devices_are_on_another_seat(self):
        events = sorted(map(str, pathlib.Path("/sys/class/input").glob("event*")))
        if not events:
            self.skipTest("no input devices here")
        self.assertEqual(self.seats(events), [["b'edge-refused'", "b'input'"]] * len(events))

    def test_other_devices_keep_theirs(self):
        if not os.path.exists("/sys/class/mem/null"):
            self.skipTest("no /dev/null in sysfs")
        self.assertEqual(self.seats(["/sys/class/mem/null"]), [["None", "b'mem'"]])


if __name__ == "__main__":
    unittest.main()
