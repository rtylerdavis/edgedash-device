"""The Edge as the kernel sees it: connectors, EDIDs and the touchscreen.

Standard library only, and no side effects on import, so the installer, the
root half and the tests can all use it.

    edge_hw.py find                    connected outputs, as JSON
    edge_hw.py make CONNECTOR FILE     write the non-desktop EDID for CONNECTOR
    edge_hw.py check FILE              exit 0 if FILE is a non-desktop Edge EDID
    edge_hw.py touch                   the Edge's touch devices, as JSON
"""

import glob
import json
import os
import sys

SYSFS_DRM = "/sys/class/drm"
SYSFS_INPUT = "/sys/class/input"
EDID_PARAM = "/sys/module/drm/parameters/edid_firmware"
#: The file name the override goes by, in /usr/lib/firmware/edid.
FIRMWARE_NAME = "xeneon-edge-nondesktop.bin"

HEADER = bytes.fromhex("00ffffffffffff00")
#: What the Edge reports: Corsair's PNP id, and the model name descriptor.
EDGE_VENDOR = "CRX"
EDGE_MODEL = "XENEON EDGE"
EDGE_PRODUCT = 0xED00
#: The touch controller in the Edge (WCH), as USB vendor and product ids.
TOUCH_IDS = ("27c0", "0859")

# The DisplayID 2.0 section that marks a display as a VR headset. The kernel
# sets the connector's non-desktop property when the first section's primary
# use case is head-mounted VR or AR (drm_edid.c, update_displayid_info), and
# it only looks at the use case while walking data blocks, so the section
# carries one: a vendor-specific block with a non-VESA, non-AMD OUI, which
# everything else that parses the EDID ignores.
DISPLAYID_TAG = 0x70
PRIMARY_USE_HMD_VR = 0x07
PRIMARY_USE_HMD_AR = 0x08
_VENDOR_BLOCK = bytes([0x7E, 0x00, 0x03, 0x00, 0x00, 0x00])   # tag, revision, length, OUI


class EdidError(ValueError):
    pass


def _check(edid):
    if len(edid) < 128 or len(edid) % 128 or edid[:8] != HEADER:
        raise EdidError("not an EDID")
    for i in range(0, len(edid), 128):
        if sum(edid[i:i + 128]) % 256:
            raise EdidError(f"bad checksum in block {i // 128}")


def identity(edid):
    """Vendor, product code and model name from the base block."""
    _check(edid)
    word = (edid[8] << 8) | edid[9]
    vendor = "".join(chr(((word >> shift) & 31) + 64) for shift in (10, 5, 0))
    product = edid[10] | (edid[11] << 8)
    name = ""
    for off in (54, 72, 90, 108):
        d = edid[off:off + 18]
        if d[:3] == b"\0\0\0" and d[3] == 0xFC:
            name = d[5:].split(b"\n")[0].decode("ascii", "replace").strip()
    return {"vendor": vendor, "product": product, "name": name}


def is_edge(edid):
    try:
        ident = identity(edid)
    except EdidError:
        return False
    return ident["vendor"] == EDGE_VENDOR and (
        EDGE_MODEL in ident["name"].upper() or ident["product"] == EDGE_PRODUCT)


def _extensions(edid):
    return [edid[i:i + 128] for i in range(128, len(edid), 128)]


def is_nondesktop(edid):
    """Whether a DisplayID section declares the display a headset."""
    return any(ext[0] == DISPLAYID_TAG and ext[3] in (PRIMARY_USE_HMD_VR, PRIMARY_USE_HMD_AR)
               for ext in _extensions(edid))


def make_nondesktop(edid):
    """The EDID with one more extension: a DisplayID section saying VR headset."""
    _check(edid)
    if any(ext[0] == DISPLAYID_TAG for ext in _extensions(edid)):
        raise EdidError("already has a DisplayID extension")
    section = bytearray([0x20, len(_VENDOR_BLOCK), PRIMARY_USE_HMD_VR, 0x00]) + _VENDOR_BLOCK
    section.append((-sum(section)) % 256)                # section checksum
    ext = bytearray(128)
    ext[0] = DISPLAYID_TAG
    ext[1:1 + len(section)] = section
    ext[127] = (-sum(ext[:127])) % 256
    out = bytearray(edid)
    out[126] += 1                                        # one more extension block
    out[127] = (-sum(out[:127])) % 256
    out += ext
    _check(out)
    return bytes(out)


def strip_nondesktop(edid):
    """The display's own EDID, from one make_nondesktop() produced.

    The kernel shows the override in sysfs once it is in place, so a second
    install (an update, or another port) starts from that.
    """
    _check(edid)
    # Extension: tag, then the section: version, length, primary use, count,
    # and from byte 5 the data blocks.
    last = edid[-128:]
    if len(edid) == 128 or last[0] != DISPLAYID_TAG or last[3] != PRIMARY_USE_HMD_VR \
            or last[5:5 + len(_VENDOR_BLOCK)] != _VENDOR_BLOCK:
        return bytes(edid)
    out = bytearray(edid[:-128])
    out[126] -= 1
    out[127] = (-sum(out[:127])) % 256
    _check(out)
    return bytes(out)


def _read(path, mode="r"):
    try:
        with open(path, mode) as f:
            return f.read()
    except OSError:
        return b"" if "b" in mode else ""


def connectors(root=SYSFS_DRM):
    """Every connector with what is plugged into it.

    Names are the kernel's (DP-3, HDMI-A-1), the same ones drm.edid_firmware
    and the compositors use.
    """
    found = []
    for path in sorted(glob.glob(os.path.join(root, "card*-*"))):
        card, _, name = os.path.basename(path).partition("-")
        if name.startswith("Writeback"):
            continue
        edid = _read(os.path.join(path, "edid"), "rb")
        driver = os.path.basename(os.path.realpath(os.path.join(root, card, "device", "driver")))
        item = {"name": name, "card": card, "driver": driver,
                "connected": _read(os.path.join(path, "status")).strip() == "connected",
                "dpms": _read(os.path.join(path, "dpms")).strip(),
                "edge": is_edge(edid), "nondesktop": bool(edid) and is_nondesktop(edid),
                "model": ""}
        try:
            item["model"] = identity(edid)["name"] if edid else ""
        except EdidError:
            pass
        found.append(item)
    return found


def edid_of(name, root=SYSFS_DRM):
    """The EDID the kernel currently shows for connector `name`."""
    for path in glob.glob(os.path.join(root, f"card*-{name}")):
        if os.path.basename(path).partition("-")[2] == name:
            return _read(os.path.join(path, "edid"), "rb")
    return b""


def active_override(param=EDID_PARAM):
    """The connector our override is set for in the running kernel, or None.

    The parameter is a comma-separated list of CONNECTOR:FILE, or FILE alone.
    """
    for item in _read(param).strip().split(","):
        conn, sep, file = item.partition(":")
        if sep and file.endswith("/" + FIRMWARE_NAME):
            return conn
    return None


def touch_devices(root=SYSFS_INPUT):
    """The Edge's touch input devices: name and ids as KDE's input config keys them.

    KDE stores per-device settings in kcminputrc under
    [Libinput][<vendor>][<product>][<name>], ids in decimal.
    """
    found = {}
    for dev in sorted(glob.glob(os.path.join(root, "event*", "device"))):
        vendor = _read(os.path.join(dev, "id", "vendor")).strip()
        product = _read(os.path.join(dev, "id", "product")).strip()
        if (vendor, product) != TOUCH_IDS:
            continue
        name = _read(os.path.join(dev, "name")).strip()
        found[name] = {"name": name, "vendor": int(vendor, 16), "product": int(product, 16)}
    return list(found.values())


def main(argv):
    if argv[1:] == ["find"]:
        print(json.dumps({"connectors": connectors(), "active_override": active_override()},
                         indent=1))
        return 0
    if argv[1:2] == ["make"] and len(argv) == 4:
        edid = edid_of(argv[2])
        if not edid:
            print(f"no EDID on {argv[2]}", file=sys.stderr)
            return 1
        original = strip_nondesktop(edid)
        if not is_edge(original):
            print(f"{argv[2]} is not a Xeneon Edge", file=sys.stderr)
            return 1
        with open(argv[3], "wb") as f:
            f.write(make_nondesktop(original))
        return 0
    if argv[1:2] == ["check"] and len(argv) == 3:
        edid = _read(argv[2], "rb")
        try:
            ok = is_edge(edid) and is_nondesktop(edid)
        except EdidError:
            ok = False
        return 0 if ok else 1
    if argv[1:] == ["touch"]:
        print(json.dumps(touch_devices(), indent=1))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
