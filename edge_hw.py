"""The Edge as the kernel sees it: connectors, EDIDs and the touchscreen.

Standard library only, and no side effects on import, so the installer, the
root half, the boot service and the tests can all use it.

    edge_hw.py find                    connected outputs, as JSON
    edge_hw.py make CONNECTOR FILE     write the non-desktop EDID for CONNECTOR
    edge_hw.py check FILE              exit 0 if FILE is a non-desktop Edge EDID
    edge_hw.py touch                   the Edge's touch devices, as JSON
    edge_hw.py apply [--live] [CONNECTOR]
                                       (root) put the override in place and have
                                       the kernel read the Edge's EDID again
    edge_hw.py clear [--live]          (root) take it away again

apply without --live is what the boot service runs, before any login. With
--live, as install runs it, the desktop is told to look again, so the Edge
switches over with the desktop running.
"""

import glob
import json
import os
import sys
import time
import uuid

SYSFS_DRM = "/sys/class/drm"
SYSFS_INPUT = "/sys/class/input"
EDID_PARAM = "/sys/module/drm/parameters/edid_firmware"
FIRMWARE_PATH_PARAM = "/sys/module/firmware_class/parameters/path"
#: The file name the override goes by, in FIRMWARE_DIR/edid.
FIRMWARE_NAME = "xeneon-edge-nondesktop.bin"
#: The folder the kernel is told to look in first for firmware
#: (firmware_class.path): /usr/lib/firmware is read-only on image-based
#: systems such as Bazzite, and /etc is writable everywhere.
FIRMWARE_DIR = "/etc/firmware"
OVERRIDE = f"{FIRMWARE_DIR}/edid/{FIRMWARE_NAME}"
#: The connector the Edge was last seen on, for a boot without it plugged in.
STATE = "/var/lib/xeneon-edge/connector"
#: Our own uevents carry this, as SYNTH_ARG_XENEONEDGE=1, and the hotplug
#: udev rule marks them HOTPLUG=1. Letters and digits only: the kernel
#: refuses a key with anything else in it.
UEVENT_TAG = "XENEONEDGE"
#: How long a compositor gets to drop the Edge before it comes back.
DROP_SECONDS = 3.0
#: How long after setting the parameters to look again for an Edge that was
#: not there: long enough for an EDID read begun before them to finish.
RECHECK_SECONDS = 0.5
#: How long the boot service waits for the GPU driver's connectors, in tenths.
WAIT_TENTHS = 100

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


def connector_dir(name, root=SYSFS_DRM):
    """The sysfs folder of connector `name` (card1-DP-1 for DP-1), or None."""
    for path in sorted(glob.glob(os.path.join(root, f"card*-{name}"))):
        if os.path.basename(path).partition("-")[2] == name:
            return path
    return None


def edid_of(name, root=SYSFS_DRM):
    """The EDID the kernel currently shows for connector `name`."""
    path = connector_dir(name, root)
    return _read(os.path.join(path, "edid"), "rb") if path else b""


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


# -- the override in the running kernel (root) ---------------------------------------
#
# Nothing on the kernel command line and nothing in the initramfs: the boot
# service sets both parameters before any login and has the GPU driver read
# the Edge's EDID again (testing/REPORT-bazzite-probe.md). The GPU driver's
# first look, earlier in the boot, still sees the Edge as a monitor, so it
# shows the boot splash for a moment.

def edid_param_value(current, connector=None):
    """drm.edid_firmware's value with our entry for `connector`, or with ours
    taken out when connector is None.

    The parameter is a comma-separated list of CONNECTOR:FILE, or FILE for
    every connector. Other entries stay, except one for `connector` itself,
    where the Edge's has to be the only one.
    """
    kept = []
    for item in current.replace("\0", "").strip().split(","):
        conn, sep, file = item.partition(":")
        ours = (file if sep else item).endswith("/" + FIRMWARE_NAME)
        if item and not ours and not (sep and conn == connector):
            kept.append(item)
    if connector:
        kept.append(f"{connector}:edid/{FIRMWARE_NAME}")
    return ",".join(kept)


def firmware_path_free(current):
    """Whether firmware_class.path is unset, or already ours."""
    return current.replace("\0", "").strip().rstrip("/") in ("", FIRMWARE_DIR)


def _log(message):
    print(message, flush=True)


class Kernel:
    """The files apply() and clear() read and write, under `root` (a fake
    one in the tests), and how they wait."""

    def __init__(self, root=""):
        self.drm = root + SYSFS_DRM
        self.edid_param = root + EDID_PARAM
        self.path_param = root + FIRMWARE_PATH_PARAM
        self.override = root + OVERRIDE
        self.state = root + STATE

    def read(self, path):
        return _read(path)

    def set(self, path, value):
        """Write a sysfs file. An empty value goes as one NUL byte: a
        parameter only changes on a write, and an empty one writes nothing."""
        with open(path, "w") as f:
            f.write(value or "\0")

    def uevent(self, card):
        """A change event for the GPU, which has a compositor read its
        connectors again."""
        self.set(os.path.join(self.drm, card, "uevent"), f"change {uuid.uuid4()} {UEVENT_TAG}=1")

    def sleep(self, seconds):
        time.sleep(seconds)

    def save(self, path, data):
        """A file of ours, replaced whole, its folder made if need be."""
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".new"
        with open(tmp, "wb") as f:
            f.write(data)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)


def wait_for_connectors(kernel, name):
    """At boot, until the GPU driver has its connectors up: `name` if known,
    and past the kernel's first "unknown"; otherwise any."""
    for _ in range(WAIT_TENTHS):
        if name:
            path = connector_dir(name, kernel.drm)
            if path and kernel.read(os.path.join(path, "status")).strip() not in ("", "unknown"):
                return True
        elif glob.glob(os.path.join(kernel.drm, "card*-*")):
            return True
        kernel.sleep(0.1)
    return False


def reprobe(kernel, connector, live):
    """Have the kernel read the EDID on `connector` again, with the override
    as it now stands.

    Forcing the connector on makes the GPU driver read the EDID again
    (amdgpu, which keeps the one it read at plug-in, included), and detect
    hands the connector back to the driver's own detection. At boot that is
    all, as the desktop starts later. Live, the desktop has to see the Edge
    go and come back, or it keeps it as it was (KWin does): off and a
    uevent first, and a uevent at the end.
    """
    path = connector_dir(connector, kernel.drm)
    status = os.path.join(path, "status")
    card = os.path.basename(path).partition("-")[0]
    try:
        if live:
            kernel.set(status, "off")
            kernel.uevent(card)
            kernel.sleep(DROP_SECONDS)
        kernel.set(status, "on")
    finally:
        kernel.set(status, "detect")
    if live:
        kernel.uevent(card)


def apply(kernel, live=False, connector=None, log=_log):
    """Put the override in place for the Edge where it is plugged in (not
    plugged in, where it was last seen), and have the kernel read it.

    Only a Xeneon Edge gets it: the override is built each time from the EDID
    on the Edge's connector, and a connector with another display on it gets
    nothing. `connector`, from install, must have the Edge on it. 0 when the
    Edge is non-desktop now or not plugged in, 1 when it could not be done.
    """
    path_now = kernel.read(kernel.path_param).strip()
    if not firmware_path_free(path_now):
        log(f"firmware_class.path is set to {path_now!r} by something else, and the "
            "override needs it; the Edge stays an ordinary monitor")
        return 1
    saved = kernel.read(kernel.state).strip() or None
    want = connector or saved
    if not wait_for_connectors(kernel, want):
        log(f"no {'connector ' + want if want else 'connectors'} after {WAIT_TENTHS // 10} s; "
            "going on with what there is")
    found = [c for c in connectors(kernel.drm) if c["connected"] and c["edge"]]
    if connector and connector not in [c["name"] for c in found]:
        log(f"refusing: no Xeneon Edge on {connector}")
        return 1
    edge = next((c for c in found if c["name"] == want), found[0] if found else None)
    if len(found) > 1:
        log(f"more than one Xeneon Edge is connected; this handles the one on {edge['name']}")

    if edge:
        name = edge["name"]
        try:
            override = make_nondesktop(strip_nondesktop(edid_of(name, kernel.drm)))
        except EdidError as e:
            log(f"cannot build the override from the EDID on {name}: {e}")
            return 1
        if _read(kernel.override, "rb") != override:
            kernel.save(kernel.override, override)
        if name != saved:
            kernel.save(kernel.state, (name + "\n").encode())
    else:
        other = next((c for c in connectors(kernel.drm)
                      if c["name"] == want and c["connected"]), None)
        if not want or not os.path.exists(kernel.override):
            log("no Xeneon Edge plugged in, and none seen before; nothing to do")
            return 0
        if other:
            log(f"{want} has another display on it ({other['model'] or 'no name'}), not the "
                "Edge; no override")
            kernel.set(kernel.edid_param, edid_param_value(kernel.read(kernel.edid_param)))
            return 0
        name = want

    kernel.set(kernel.path_param, FIRMWARE_DIR)
    kernel.set(kernel.edid_param, edid_param_value(kernel.read(kernel.edid_param), name))
    if edge is None:
        # One that comes up after this point gets the override by itself. One
        # whose EDID was being read just before has its own, so look again: on
        # the developer's desktop the Edge drops off as the GPU driver starts
        # and is back 2 to 8 s later, once 0.1 s before the service ran.
        kernel.sleep(RECHECK_SECONDS)
        if any(c["connected"] and c["edge"] for c in connectors(kernel.drm)):
            return apply(kernel, live, connector, log)
        log(f"the Edge is not plugged in; its override is set for {name}, for when it is")
        return 0
    if edge["nondesktop"]:
        log(f"the Edge on {name} is non-desktop already")
        return 0
    reprobe(kernel, name, live)
    if is_nondesktop(edid_of(name, kernel.drm)):
        log(f"the Edge on {name} is non-desktop now")
        return 0
    log(f"the Edge on {name} did not take the override now; a replug should do it")
    return 1


def clear(kernel, live=False, log=_log):
    """Take the override out of the running kernel, and an Edge that has it
    back into the desktop. The files stay; root-setup.sh removes them.
    0 when no Edge is left non-desktop, 1 otherwise."""
    kernel.set(kernel.edid_param, edid_param_value(kernel.read(kernel.edid_param)))
    if kernel.read(kernel.path_param).strip().rstrip("/") == FIRMWARE_DIR:
        kernel.set(kernel.path_param, "")
    status = 0
    for edge in connectors(kernel.drm):
        if not (edge["connected"] and edge["edge"] and edge["nondesktop"]):
            continue
        reprobe(kernel, edge["name"], live)
        if is_nondesktop(edid_of(edge["name"], kernel.drm)):
            log(f"the Edge on {edge['name']} is still non-desktop; a replug should end that")
            status = 1
        else:
            log(f"the Edge on {edge['name']} is an ordinary monitor again")
    return status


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
    if argv[1:2] in (["apply"], ["clear"]):
        live = "--live" in argv[2:]
        rest = [a for a in argv[2:] if a != "--live"]
        if argv[1] == "apply" and len(rest) <= 1:
            return apply(Kernel(), live, rest[0] if rest else None)
        if argv[1] == "clear" and not rest:
            return clear(Kernel(), live)
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
