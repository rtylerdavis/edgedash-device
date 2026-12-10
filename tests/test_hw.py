"""EDIDs, connectors and touch devices, on made-up data and a fake sysfs."""

import os
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import edge_hw as hw  # noqa: E402


def block_checksum(block):
    block[127] = (-sum(block[:127])) % 256
    return block


def fake_edid(vendor="CRX", product=0xED00, name="XENEON EDGE", extensions=1):
    """A base block and CTA extensions, as a monitor reports them (no serial)."""
    base = bytearray(128)
    base[:8] = hw.HEADER
    word = 0
    for letter in vendor:
        word = (word << 5) | (ord(letter) - 64)
    base[8], base[9] = word >> 8, word & 0xFF
    base[10], base[11] = product & 0xFF, product >> 8
    base[18], base[19] = 1, 4                              # EDID 1.4
    desc = bytearray(18)
    desc[3] = 0xFC
    desc[5:] = (name.encode() + b"\n").ljust(13, b" ")[:13]
    base[54:72] = desc
    base[126] = extensions
    out = bytes(block_checksum(base))
    for _ in range(extensions):
        cta = bytearray(128)
        cta[0], cta[1] = 0x02, 0x03
        out += bytes(block_checksum(cta))
    return out


class Edid(unittest.TestCase):
    def test_identity(self):
        self.assertEqual(hw.identity(fake_edid()),
                         {"vendor": "CRX", "product": 0xED00, "name": "XENEON EDGE"})

    def test_the_edge_is_recognised_by_name_or_product(self):
        self.assertTrue(hw.is_edge(fake_edid()))
        self.assertTrue(hw.is_edge(fake_edid(product=0x1234)))
        self.assertTrue(hw.is_edge(fake_edid(name="SOMETHING")))
        self.assertFalse(hw.is_edge(fake_edid(vendor="ABC", name="OFFICE MONITOR")))
        self.assertFalse(hw.is_edge(fake_edid(product=0x1234, name="XENEON 27")))
        self.assertFalse(hw.is_edge(b""))
        self.assertFalse(hw.is_edge(b"\0" * 128))

    def test_override_marks_it_a_headset_and_strips_back_exactly(self):
        original = fake_edid()
        override = hw.make_nondesktop(original)
        self.assertEqual(len(override), len(original) + 128)
        self.assertEqual(override[126], original[126] + 1)
        self.assertTrue(hw.is_nondesktop(override))
        self.assertFalse(hw.is_nondesktop(original))
        self.assertTrue(hw.is_edge(override))
        self.assertEqual(hw.strip_nondesktop(override), original)
        self.assertEqual(hw.strip_nondesktop(original), original)

    def test_override_section_is_what_the_kernel_reads(self):
        ext = hw.make_nondesktop(fake_edid())[-128:]
        self.assertEqual(ext[0], hw.DISPLAYID_TAG)
        self.assertEqual(ext[1], 0x20)                       # DisplayID 2.0
        self.assertEqual(ext[3], hw.PRIMARY_USE_HMD_VR)
        section = ext[1:1 + 5 + ext[2]]
        self.assertEqual(sum(section) % 256, 0)              # section checksum
        self.assertEqual(sum(ext) % 256, 0)                  # block checksum

    def test_no_second_displayid(self):
        with self.assertRaises(hw.EdidError):
            hw.make_nondesktop(hw.make_nondesktop(fake_edid()))

    def test_broken_input_is_refused(self):
        bad = bytearray(fake_edid())
        bad[20] ^= 1
        with self.assertRaises(hw.EdidError):
            hw.make_nondesktop(bytes(bad))
        with self.assertRaises(hw.EdidError):
            hw.identity(b"not an edid")


class Sysfs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def card(self, card, driver):
        (self.root / "drivers" / driver).mkdir(parents=True, exist_ok=True)
        (self.root / card / "device").mkdir(parents=True, exist_ok=True)
        os.symlink(self.root / "drivers" / driver, self.root / card / "device" / "driver")

    def connector(self, card, name, edid=b"", connected=True):
        path = self.root / f"{card}-{name}"
        path.mkdir()
        (path / "edid").write_bytes(edid)
        (path / "status").write_text("connected\n" if connected else "disconnected\n")
        (path / "dpms").write_text("On\n" if connected else "Off\n")

    def test_connectors(self):
        self.card("card0", "amdgpu")
        self.card("card1", "i915")
        self.connector("card0", "DP-3", hw.make_nondesktop(fake_edid()))
        self.connector("card0", "HDMI-A-4", connected=False)
        self.connector("card1", "DP-1", fake_edid(vendor="ABC", name="OFFICE MONITOR"))
        self.connector("card1", "Writeback-1")
        found = {c["name"]: c for c in hw.connectors(str(self.root))}
        self.assertEqual(set(found), {"DP-3", "HDMI-A-4", "DP-1"})
        self.assertEqual(found["DP-3"], {"name": "DP-3", "card": "card0", "driver": "amdgpu",
                                         "connected": True, "dpms": "On", "edge": True,
                                         "nondesktop": True, "model": "XENEON EDGE"})
        self.assertFalse(found["HDMI-A-4"]["connected"])
        self.assertEqual(found["DP-1"]["driver"], "i915")
        self.assertFalse(found["DP-1"]["edge"])

    def test_edid_of_matches_the_whole_name(self):
        self.card("card0", "amdgpu")
        self.connector("card0", "DP-1", fake_edid(vendor="ABC"))
        self.connector("card0", "DP-11", fake_edid())
        self.assertTrue(hw.is_edge(hw.edid_of("DP-11", str(self.root))))
        self.assertFalse(hw.is_edge(hw.edid_of("DP-1", str(self.root))))
        self.assertEqual(hw.edid_of("DP-2", str(self.root)), b"")

    def test_active_override(self):
        param = self.root / "edid_firmware"
        for text, expected in (
                (f"DP-3:edid/{hw.FIRMWARE_NAME}", "DP-3"),
                (f"HDMI-A-1:edid/other.bin,DP-2:edid/{hw.FIRMWARE_NAME}\n", "DP-2"),
                ("edid/other.bin", None),
                ("", None)):
            param.write_text(text)
            self.assertEqual(hw.active_override(str(param)), expected, text)
        self.assertIsNone(hw.active_override(str(self.root / "missing")))

    def test_touch_devices(self):
        def device(event, vendor, product, name):
            dev = self.root / event / "device"
            (dev / "id").mkdir(parents=True)
            (dev / "id" / "vendor").write_text(vendor + "\n")
            (dev / "id" / "product").write_text(product + "\n")
            (dev / "name").write_text(name + "\n")
        device("event5", "27c0", "0859", "wch.cn TouchScreen")
        device("event6", "27c0", "0859", "wch.cn TouchScreen")
        device("event7", "046d", "c52b", "Logitech Receiver")
        self.assertEqual(hw.touch_devices(str(self.root)),
                         [{"name": "wch.cn TouchScreen", "vendor": 10176, "product": 2137}])


if __name__ == "__main__":
    unittest.main()
