#!/usr/bin/python3 -I
"""Run the Edge Dashboard kiosk on the Xeneon Edge as a device, not a monitor.

The Edge's EDID is overridden at boot (see README.md) so the kernel marks the
panel non-desktop. KWin then keeps it out of the desktop entirely, the way it
treats a VR headset, and offers it for DRM leasing instead. This takes that
lease and runs the unmodified kiosk inside cage, a single-app Wayland
compositor, on it.

    edge_device.py kiosk -- CMD...   run CMD on the Edge (edge-kiosk.service)
    edge_device.py check             lease the Edge once and report what it sees
    edge_device.py lock-watch        the Edge while the session is locked (see lock_watch)
    edge_device.py screenshot [--delay SECONDS] [FILE]
                                     save a PNG of what cage shows (see screenshot)

Standard library only. It speaks the Wayland wire protocol for
wp_drm_lease_device_v1 (wayland-protocols, staging) and
zwlr_screencopy_manager_v1 (wlr-protocols) itself.
"""

import array
import datetime
import fcntl
import json
import mmap
import os
import pathlib
import select
import signal
import socket
import struct
import subprocess
import sys
import time
import urllib.request
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
# -I leaves the script's own folder off the module path.
sys.path.insert(0, HERE)
import edge_hw  # noqa: E402
import edge_mutter  # noqa: E402


def installed_settings():
    """EDGE_* from the kiosk drop-in edge_setup.py writes, for check and the
    other commands run by hand, outside the unit."""
    config = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    path = os.path.join(config, "systemd", "user", "edge-kiosk.service.d",
                        "10-edge-device.conf")
    settings = {}
    try:
        with open(path) as f:
            for line in f:
                key, sep, value = line.strip().partition("=")
                name, sep2, val = value.partition("=")
                if sep and sep2 and key == "Environment" and name.startswith("EDGE_"):
                    settings[name] = val
    except OSError:
        pass
    return settings


_installed = installed_settings()
# The Edge's connector (DP-3, HDMI-A-1): set by the installer in the units,
# otherwise the one the running kernel's EDID override names.
CONNECTOR = (os.environ.get("EDGE_CONNECTOR") or _installed.get("EDGE_CONNECTOR")
             or edge_hw.active_override())
# How the Edge is kept out of the desktop: "edid", the kernel's EDID override
# (KDE, Hyprland), or "mutter", GNOME's own for-lease setting (edge_mutter.py).
METHOD = os.environ.get("EDGE_METHOD") or _installed.get("EDGE_METHOD", "edid")
SHIM = os.path.join(HERE, "lease_shim.so")
KIOSK_UNIT = "edge-kiosk.service"
# The dashboard's backend, for its lock screen settings.
DASHBOARD = os.environ.get("EDGE_DASHBOARD_URL", "http://127.0.0.1:8765")
# While locked, how often the schedule is looked at again.
LOCK_RECHECK_SECONDS = 30
#: lock-watch's exit status when nothing says when the session locks. Its unit
#: does not restart on it (RestartPreventExitStatus in edge_setup.py).
NO_LOCK_SOURCE = 3

# How often to look again at whether the Edge is an ordinary monitor (the EDID
# override not active, after a boot or because it was cleared), while waiting
# for it and while cage runs on it. It is a read of sysfs, so it is cheap.
DESKTOP_RECHECK_SECONDS = 5
# With METHOD "mutter", how often GNOME's display settings may be applied
# again when it has the Edge set for lease but does not offer it (it stops
# after a suspend).
REAPPLY_SECONDS = 30
# Run the old way, the kiosk is stopped for the lease this soon after the
# override is active again; again a read of sysfs.
DEVICE_RECHECK_SECONDS = 2
# How long the desktop gets to set the Edge up as a monitor before the kiosk
# runs the old way on it: KDE takes it, then applies its saved layout, which
# takes the output away for a moment, and a window placed in between showed
# on the main screen for that moment.
FALLBACK_SETTLE_SECONDS = 4
# How long cage, or the kiosk run the old way, gets to stop after SIGTERM
# before it is killed.
CAGE_STOP_SECONDS = 10
# The same once the compositor has revoked the lease. cage has nothing left to
# drive then, and it can hang on the vanished connector ("Failed to disable
# CRTC") until killed. On a CachyOS laptop that was every replug: the Edge
# drops out for half a second right after connecting, so KWin revokes the
# lease as soon as it is granted.
CAGE_REVOKED_STOP_SECONDS = 2
# How long the Edge may read as switched off under cage before the kiosk starts
# again on a new lease (see edge_switched_off()).
SWITCHED_OFF_SECONDS = 10
# How long GNOME must keep the Edge switched off before the launcher sets it
# for lease again. Saving in GNOME Settings brings up GNOME's "Keep these
# display settings?" prompt, which puts the old settings back by itself after
# 20 s; a config applied before it is answered could be kept or undone with it.
RESTORE_SETTLE_SECONDS = 25
# How long to wait before asking again when the compositor offers the Edge and
# then refuses to lease it: GNOME just after a replug, while it still sets the
# output up.
LEASE_RETRY_SECONDS = 2


def log(message):
    print(message, flush=True)


# -- Wayland ---------------------------------------------------------------

class LeaseRefused(Exception):
    pass


#: How long the compositor gets to confirm that a lease has ended.
GIVE_BACK_SECONDS = 2


class LeaseClient:
    """A minimal Wayland client for wp_drm_lease_device_v1.

    KWin keeps a lease only while the client that holds it stays connected,
    so one of these lives as long as the compositor running on the Edge.
    """

    def __init__(self):
        path = os.path.join(os.environ["XDG_RUNTIME_DIR"],
                            os.environ.get("WAYLAND_DISPLAY", "wayland-0"))
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM | socket.SOCK_CLOEXEC)
        self.sock.connect(path)
        self.buf = b""
        self.fds = []
        self.next_id = 2
        self.types = {1: "wl_display"}
        self.done_callbacks = set()
        self.devices = {}       # object id -> the GPU's sysfs device, or None
        self.connectors = {}    # object id -> {"device", "name", "description", "withdrawn"}
        self.leases = {}        # object id -> {"fd", "finished"}
        self.registry = self.new_id("wl_registry")
        self.send(1, 1, struct.pack("I", self.registry))     # wl_display.get_registry
        self.roundtrip()   # globals arrive, lease devices get bound
        self.roundtrip()   # the devices' connector lists arrive

    def close(self):
        self.sock.close()

    def new_id(self, interface):
        oid, self.next_id = self.next_id, self.next_id + 1
        self.types[oid] = interface
        return oid

    @staticmethod
    def string(s):
        b = s.encode() + b"\0"
        return struct.pack("I", len(b)) + b + b"\0" * (-len(b) % 4)

    @staticmethod
    def parse_string(payload, off=0):
        (n,) = struct.unpack_from("I", payload, off)
        return payload[off + 4: off + 4 + n - 1].decode(errors="replace")

    def send(self, obj, opcode, payload=b""):
        self.sock.sendall(struct.pack("II", obj, ((8 + len(payload)) << 16) | opcode) + payload)

    def roundtrip(self):
        cb = self.new_id("wl_callback")
        self.send(1, 0, struct.pack("I", cb))                 # wl_display.sync
        while cb not in self.done_callbacks:
            self.dispatch()
        self.done_callbacks.discard(cb)

    def dispatch(self, timeout=None):
        """Handle whatever arrives within timeout seconds (None blocks)."""
        readable, _, _ = select.select([self.sock], [], [], timeout)
        if not readable:
            return
        fds = array.array("i")
        data, anc, _, _ = self.sock.recvmsg(65536, socket.CMSG_SPACE(28 * fds.itemsize))
        if not data:
            raise ConnectionError("the compositor closed the Wayland connection")
        for level, kind, cdata in anc:
            if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                fds.frombytes(cdata[: len(cdata) - len(cdata) % fds.itemsize])
        self.fds.extend(fds)
        self.buf += data
        while len(self.buf) >= 8:
            obj, word = struct.unpack_from("II", self.buf)
            size = word >> 16
            if len(self.buf) < size:
                break
            self.handle(obj, word & 0xFFFF, self.buf[8:size])
            self.buf = self.buf[size:]

    def handle(self, obj, op, p):
        kind = self.types.get(obj)
        if kind == "wl_display":
            if op == 0:                                       # error
                eobj, code = struct.unpack_from("II", p)
                raise RuntimeError(f"Wayland protocol error on {self.types.get(eobj)} "
                                   f"{eobj}, code {code}: {self.parse_string(p, 8)}")
        elif kind == "wl_callback":
            self.done_callbacks.add(obj)
        elif kind == "wl_registry" and op == 0:              # global
            (name,) = struct.unpack_from("I", p)
            if self.parse_string(p, 4) == "wp_drm_lease_device_v1":
                dev = self.new_id("wp_drm_lease_device_v1")
                self.send(self.registry, 0, struct.pack("I", name)
                          + self.string("wp_drm_lease_device_v1") + struct.pack("II", 1, dev))
                self.devices[dev] = None
        elif kind == "wp_drm_lease_device_v1":
            if op == 0:                                       # drm_fd: which GPU it is
                fd = self.fds.pop(0)
                self.devices[obj] = gpu_of_fd(fd)
                os.close(fd)
            elif op == 1:                                     # connector, server-allocated id
                (cid,) = struct.unpack_from("I", p)
                self.types[cid] = "wp_drm_lease_connector_v1"
                self.connectors[cid] = {"device": obj, "withdrawn": False}
        elif kind == "wp_drm_lease_connector_v1":
            info = self.connectors[obj]
            if op == 0:
                info["name"] = self.parse_string(p)
            elif op == 1:
                info["description"] = self.parse_string(p)
            elif op == 4:                                     # withdrawn
                info["withdrawn"] = True
                self.send(obj, 0)                             # destroy
        elif kind == "wp_drm_lease_v1":
            if op == 0:                                       # lease_fd
                self.leases[obj]["fd"] = self.fds.pop(0)
            elif op == 1:                                     # finished
                self.leases[obj]["finished"] = True

    def find(self, name, gpu=None):
        """The offered connector called name, or None.

        Connector names are unique only within a GPU, and after a crash
        GNOME's compositor was seen offering the Edge's connector on the
        other GPU's lease device too, where leasing it fails
        (testing/REPORT-ubuntu-nvidia.md). Given gpu (see gpu_of_card()), an offer
        from a device known to be another GPU does not count.
        """
        for cid, info in self.connectors.items():
            if info.get("name") != name or info["withdrawn"]:
                continue
            offered_by = self.devices.get(info["device"])
            if gpu is None or offered_by is None or offered_by == gpu:
                return cid
        return None

    def lease(self, conn):
        req = self.new_id("wp_drm_lease_request_v1")
        self.send(self.connectors[conn]["device"], 0, struct.pack("I", req))  # create_lease_request
        self.send(req, 0, struct.pack("I", conn))                             # request_connector
        lease = self.new_id("wp_drm_lease_v1")
        self.leases[lease] = {"fd": None, "finished": False}
        self.send(req, 1, struct.pack("I", lease))                            # submit
        while self.leases[lease]["fd"] is None:
            if self.leases[lease]["finished"]:
                raise LeaseRefused(f"the compositor refused to lease "
                                   f"{self.connectors[conn].get('name')}")
            self.dispatch()
        return lease, self.leases[lease]["fd"]

    def give_back(self, lease, seconds=GIVE_BACK_SECONDS):
        """End the lease and wait for the compositor to say it has. Whether it did.

        Call it before the lease's fd is closed. Closing the fd ends the lease
        in the kernel, and then GNOME's own attempt to revoke it fails. Up to
        51 at least, GNOME lets go of its hold on the GPU with every attempt,
        failed ones included, and tries again when its display settings change
        before it has noticed that the lease is gone. One hold too few, and
        gnome-shell aborts in meta_kms_impl_device_hold_fd. That took a whole
        session down on 2026-12-15 (GNOME 50.1).
        """
        info = self.leases[lease]
        try:
            # Once only: a signal can bring a second call into the first.
            if not info.get("given_back"):
                info["given_back"] = True
                self.send(lease, 0)                           # destroy
            cb = self.new_id("wl_callback")
            self.send(1, 0, struct.pack("I", cb))             # wl_display.sync
            deadline = time.monotonic() + seconds
            while cb not in self.done_callbacks:
                left = deadline - time.monotonic()
                if left <= 0:
                    return False
                self.dispatch(left)
        except (OSError, RuntimeError, LookupError, struct.error):
            return False                                      # the compositor is gone
        return True


# -- running on the lease ----------------------------------------------------

def gpu_of_fd(fd):
    """The sysfs device of the GPU a DRM fd is open on, or None."""
    try:
        st = os.fstat(fd)
        return os.path.realpath(
            f"/sys/dev/char/{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}/device")
    except OSError:
        return None


def gpu_of_card(card, root=edge_hw.SYSFS_DRM):
    """The sysfs device of a card (card1), comparable with gpu_of_fd()."""
    return os.path.realpath(os.path.join(root, card, "device")) if card else None


def edge_card(name, connectors=None):
    """The card (card1) with the Edge on its connector called name, or None."""
    if connectors is None:
        connectors = edge_hw.connectors()
    for c in connectors:
        if c["name"] == name and c["connected"] and c["edge"]:
            return c["card"]
    return None


def card_path(fd):
    st = os.fstat(fd)
    name = os.path.basename(os.path.realpath(
        f"/sys/dev/char/{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}"))
    return f"/dev/dri/{name}"


def edge_is_desktop_output(connectors=None):
    """True when the Edge is plugged in as an ordinary monitor.

    The kernel settles that, not the desktop: without the EDID override the
    Edge's connector is not marked non-desktop, and then every compositor
    uses it as a monitor. On the Omarchy test (testing/REPORT-omarchy.md) the kernel's
    flag and Hyprland's monitor list agreed every time, both ways, also right
    after a replug. Unplugged, the Edge is neither. Any connector counts, so
    an Edge moved to another port is found too.
    """
    if connectors is None:
        connectors = edge_hw.connectors()
    if METHOD == "mutter":
        return mutter_says(edge_mutter.in_layout, connectors)
    return any(c["connected"] and c["edge"] and not c["nondesktop"] for c in connectors)


def edge_moved_to(connectors=None):
    """The connector a plugged-in Edge is on when that is not CONNECTOR, or None.

    Device mode is set up for one connector: the drop-in names it, GNOME's
    monitors.xml keeps it for lease by its name, and the EDID override is
    given per connector. An Edge that comes back on another one is an
    ordinary monitor there until install moves device mode along, or, with
    the EDID override, until the next boot, when the boot service moves the
    override with it.
    """
    if connectors is None:
        connectors = edge_hw.connectors()
    found = [c["name"] for c in connectors if c["connected"] and c["edge"]]
    if not found or CONNECTOR in found:
        return None
    return found[0]


def follow_moved_edge(client):
    """Lease the Edge on the connector it is on when that one is offered too.

    GNOME keeps its for-lease setting per set of monitors, so after install
    moved device mode to another port, the Edge back in the old one is still
    set for lease there, and nothing took the lease: the Edge stayed dark
    (Fedora round). Whatever the compositor offers for leasing is kept out of
    the desktop, so an Edge offered on another connector is device mode's to
    take. CONNECTOR follows it for this run; the next one starts from the
    drop-in again. True when it moved.
    """
    global CONNECTOR
    moved = edge_moved_to()
    if moved is None or client.find(moved, gpu_of_card(edge_card(moved))) is None:
        return False
    log(f"the Edge is on {moved} and offered for leasing there, while device mode is "
        f"set up for {CONNECTOR}; leasing it on {moved}. ./edge_setup.py install "
        f"moves device mode to {moved}")
    CONNECTOR = moved
    return True


def how_kept_out(on):
    """What keeps the Edge out of the desktop, for the log."""
    if METHOD == "mutter":
        return "set for lease in GNOME" if on else "not set for lease in GNOME"
    return "EDID override active" if on else "EDID override not active"


_mutter_error = None


def mutter_which(question, connectors):
    """The first plugged-in Edge's connector for which GNOME answers
    question(state, connector) with yes, or None.

    With METHOD "mutter" the kernel's flag stays off, so whether the Edge is
    a monitor or set for lease is GNOME's to say. None when it cannot be
    asked; that is logged once.
    """
    global _mutter_error
    names = [c["name"] for c in connectors if c["connected"] and c["edge"]]
    if not names:
        return None
    try:
        state = edge_mutter.current_state()
    except edge_mutter.MutterError as e:
        if str(e) != _mutter_error:
            log(f"cannot ask GNOME about the Edge: {e}")
            _mutter_error = str(e)
        return None
    _mutter_error = None
    return next((name for name in names if question(state, name)), None)


def mutter_says(question, connectors):
    return mutter_which(question, connectors) is not None


def edge_switched_off_in_gnome(connectors=None):
    """With METHOD "mutter", the connector of an Edge GNOME neither shows nor
    offers for lease, as a change in Settings > Displays leaves it."""
    if METHOD != "mutter":
        return None
    if connectors is None:
        connectors = edge_hw.connectors()
    return mutter_which(edge_mutter.switched_off, connectors)


def restore_for_lease():
    """Set an Edge that GNOME has switched off for lease again, not saved.

    Saving any change in GNOME Settings > Displays drops the for-lease
    setting and saves the Edge as switched off. Device mode is what was
    installed, and the Edge as a monitor would be in the layout, so it is
    set for lease again; install saves it again.
    """
    off = edge_switched_off_in_gnome()
    if off is None:
        return False
    log(f"GNOME has {off} switched off and not set for lease; waiting "
        f"{RESTORE_SETTLE_SECONDS} s for its Keep Changes prompt to be over")
    time.sleep(RESTORE_SETTLE_SECONDS)
    if edge_switched_off_in_gnome() != off:
        return False
    log(f"{off} is still switched off, as saving a change in GNOME Settings > Displays "
        "leaves it; setting it for lease again, not saved (./edge_setup.py install saves it)")
    try:
        edge_mutter.set_for_lease(off, True)
    except edge_mutter.MutterError as e:
        log(f"could not set {off} for lease: {e}")
    return True


DRM_IOCTL_MODE_GETRESOURCES = 0xC04064A0
DRM_IOCTL_MODE_SETCRTC = 0xC06864A2


def edge_switched_off(name, connectors=None):
    """Whether the connector `name` has a monitor plugged in and is switched off.

    While cage runs it keeps its output on, so off means the compositor
    that leased it out switched it off: GNOME's does that to every output,
    the leased one included, when it blanks its screens (lock or idle), and
    never switches it back on, so cage fails every commit and never recovers
    (testing/REPORT-ubuntu-nvidia.md). Unplugged does not count: Hyprland keeps the
    lease then, and cage picks the Edge up again on the replug.
    """
    if connectors is None:
        connectors = edge_hw.connectors()
    return any(c["name"] == name and c["connected"] and c["dpms"] == "Off"
               for c in connectors)


def lease_crtcs(fd):
    """The CRTC ids a lease grants (a lease fd shows only its own objects)."""
    res = bytearray(64)
    fcntl.ioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, res)
    count = struct.unpack_from("4I", res, 32)[1]
    ids = array.array("I", [0] * count)
    res = bytearray(struct.pack("4Q4I4I", 0, ids.buffer_info()[0], 0, 0,
                                0, count, 0, 0, 0, 0, 0, 0))
    fcntl.ioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, res)
    return list(ids)


def blank(fd):
    """Switch the leased output off, so the Edge loses its picture.

    On some GPUs handing the lease back does not do this: the last frame cage
    drew stays on screen, frozen, until the next lease. On others the Edge
    goes dark by itself. Call only once cage is gone, or it would draw again.
    """
    try:
        for crtc in lease_crtcs(fd):
            fcntl.ioctl(fd, DRM_IOCTL_MODE_SETCRTC,
                        struct.pack("QIIIIIII", 0, 0, crtc, 0, 0, 0, 0, 0) + bytes(68))
    except OSError as e:
        log(f"could not switch {CONNECTOR} off: {e}")
        return
    log(f"switched {CONNECTOR} off")


def stop_child(child, what, seconds=CAGE_STOP_SECONDS):
    """SIGTERM, and SIGKILL if child has not gone within seconds.

    cage was once seen to take longer than that once KWin had revoked the
    lease (the Edge unplugged, the kiosk inside trying to reconnect, see
    QT_WAYLAND_RECONNECT below); without a kill the launcher died of the
    timeout.
    """
    child.terminate()
    try:
        child.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        log(f"{what} did not stop within {seconds} s; killing it")
        child.kill()
        child.wait()


def edge_is_device(connectors=None):
    """Whether an Edge is plugged in and kept out of the desktop: the EDID
    override active, or with METHOD "mutter", set for lease in GNOME."""
    if connectors is None:
        connectors = edge_hw.connectors()
    if METHOD == "mutter":
        return mutter_says(edge_mutter.is_for_lease, connectors)
    return any(c["connected"] and c["edge"] and c["nondesktop"] for c in connectors)


def run_ordinary(cmd):
    """The kiosk the old way, as a window, until the Edge is a device again.

    The launcher stays in charge rather than exec the kiosk: once the
    override is active again (set again, then a replug) it stops the kiosk
    and returns None, for kiosk() to lease the Edge. If the kiosk exits
    first, its exit code.
    """
    child = subprocess.Popen(cmd)

    def stop(signum, _frame):
        stop_child(child, "the kiosk")
        sys.exit(0 if signum == signal.SIGTERM else 128 + signum)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    pidfd = os.pidfd_open(child.pid)
    while True:
        readable, _, _ = select.select([pidfd], [], [], DEVICE_RECHECK_SECONDS)
        if readable:
            return child.wait()
        if edge_is_device():
            log(f"the Edge is a device again ({how_kept_out(True)}); "
                "stopping the kiosk, to run it on the lease")
            stop_child(child, "the kiosk")
            os.close(pidfd)
            signal.signal(signal.SIGTERM, signal.SIG_DFL)
            signal.signal(signal.SIGINT, signal.SIG_DFL)
            return None


def lease_env(fd, path, shim=None):
    """The environment cage runs in on a lease, and the arguments for env(1)
    that keep what is cage's alone from the app inside it."""
    hidden = {
        "EDGE_LEASE_FD": str(fd),
        "EDGE_LEASE_PATH": path,
        "LD_PRELOAD": shim or SHIM,
        # The shim lets cage open this touchscreen and no other input device.
        "EDGE_TOUCH_IDS": ":".join(edge_hw.TOUCH_IDS),
        "LIBSEAT_BACKEND": "noop",          # open devices directly; no seat to take over
        "WLR_BACKENDS": "drm,libinput",     # not the nested Wayland backend
        "WLR_DRM_DEVICES": path,
        "WLR_LIBINPUT_NO_DEVICES": "1",     # the touchscreen only powers up with a picture
    }
    # Not QT_WAYLAND_RECONNECT either, which Plasma sets for every app: inside
    # cage the kiosk then tried to reconnect instead of exiting, cage waited
    # for it, and the kiosk crashed once cage was killed. A new cage brings
    # a new kiosk anyway.
    env = {k: v for k, v in os.environ.items()
           if k not in ("WAYLAND_DISPLAY", "DISPLAY", "QT_WAYLAND_RECONNECT")}
    env.update(hidden)
    # The kiosk itself gets none of the above; cage sets its WAYLAND_DISPLAY.
    return env, [arg for key in hidden for arg in ("-u", key)]


def run_on_lease(client, conn, cmd):
    lease, fd = client.lease(conn)
    path = card_path(fd)
    # Not the connector's description: Hyprland puts the monitor's serial
    # number in it, and this log is what people paste into issues.
    log(f"leased {CONNECTOR} through {path}")

    env, unset = lease_env(fd, path)
    child = subprocess.Popen(["cage", "-d", "--", "env", *unset, *cmd], env=env, pass_fds=(fd,))
    # fd stays open here so the output can be switched off once cage is gone.

    def stop_cage(seconds=CAGE_STOP_SECONDS):
        stop_child(child, "cage", seconds)

    def stop(signum, _frame):
        stop_cage()
        blank(fd)
        client.give_back(lease)
        # SIGTERM is systemd stopping the unit, the lock watcher included: a
        # clean exit, or the unit would show as failed after every stop.
        sys.exit(0 if signum == signal.SIGTERM else 128 + signum)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    pidfd = os.pidfd_open(child.pid)
    off_since = None
    while True:
        readable, _, _ = select.select([client.sock, pidfd], [], [], DESKTOP_RECHECK_SECONDS)
        if pidfd in readable:
            code = child.wait()
            log(f"cage exited with {code}")
            blank(fd)
            client.give_back(lease)
            return code
        if client.sock in readable:
            client.dispatch(0)
        # Both of these exit non-zero, so systemd starts us again; the new run
        # waits for the Edge, or runs the kiosk the old way.
        if client.leases[lease]["finished"]:
            # KWin revokes the lease when the Edge is unplugged or switched
            # off. Hyprland keeps it, and cage follows the replug itself.
            log("the compositor revoked the lease; stopping cage")
            stop_cage(CAGE_REVOKED_STOP_SECONDS)
            return 1
        if edge_is_desktop_output():
            # The override is gone (cleared, then a replug) and the desktop
            # drives the Edge as a monitor while cage still holds the lease:
            # on Hyprland the two then fight over it, a frame each. No
            # blank(): the output is the desktop's now.
            log(f"the Edge is an ordinary monitor now ({how_kept_out(False)}); "
                "stopping cage")
            stop_cage()
            return 1
        # Off for a while, not just once: cage's first modeset may still be
        # on its way.
        if not edge_switched_off(CONNECTOR):
            off_since = None
        elif off_since is None:
            off_since = time.monotonic()
        elif time.monotonic() - off_since >= SWITCHED_OFF_SECONDS:
            log(f"the compositor switched {CONNECTOR} off under cage; "
                "stopping cage, to start again on a new lease")
            stop_cage()
            client.give_back(lease)
            return 1


def kiosk(cmd):
    if not CONNECTOR:
        log("no connector set (EDGE_CONNECTOR, or an active EDID override); "
            "running the kiosk the old way")
        os.execvp(cmd[0], cmd)
    client = None
    waiting = None
    reapplied = None
    restored = None
    while True:
        # Before every look at what is offered for leasing, so the kiosk never
        # takes a lease on an Edge the desktop already uses as a monitor.
        if edge_is_desktop_output():
            if client is not None:
                client.close()
                client = None
            time.sleep(FALLBACK_SETTLE_SECONDS)
            if not edge_is_desktop_output():
                continue
            moved = edge_moved_to()
            if moved:
                how = (f"./edge_setup.py install moves device mode to {moved}"
                       if METHOD == "mutter" else
                       f"the boot service moves the override to {moved} at the next "
                       "boot, and ./edge_setup.py install moves device mode there now")
                log(f"the Edge is on {moved} now, and device mode is set up for "
                    f"{CONNECTOR}; running the kiosk the old way. {how}")
            else:
                log(f"the Edge is an ordinary monitor ({how_kept_out(False)}); "
                    "running the kiosk the old way")
            code = run_ordinary(cmd)
            if code is not None:
                return code
            waiting = None
            continue
        if client is None:
            client = LeaseClient()
        if follow_moved_edge(client):
            waiting = None
        conn = client.find(CONNECTOR, gpu_of_card(edge_card(CONNECTOR)))
        if conn is not None:
            try:
                return run_on_lease(client, conn, cmd)
            except LeaseRefused as e:
                now = f"{e}; asking again"
                if now != waiting:
                    log(now)
                    waiting = now
                client.close()
                client = None
                time.sleep(LEASE_RETRY_SECONDS)
                continue
        if METHOD == "mutter" and (
                restored is None or time.monotonic() - restored >= REAPPLY_SECONDS) and (
                restore_for_lease()):
            # The restore is an apply too; no second one right behind it.
            restored = reapplied = time.monotonic()
            continue
        if METHOD == "mutter" and (
                reapplied is None or time.monotonic() - reapplied >= REAPPLY_SECONDS) and (
                kept := mutter_which(edge_mutter.is_for_lease, edge_hw.connectors())):
            # Set for lease but not offered: GNOME after a suspend. Applying
            # its display settings again makes it offer the Edge again
            # (testing/REPORT-ubuntu-nvidia.md section 10).
            log(f"GNOME has {kept} set for lease but does not offer it; "
                "applying its display settings again")
            try:
                edge_mutter.reapply()
            except edge_mutter.MutterError as e:
                log(f"could not apply GNOME's display settings again: {e}")
            reapplied = time.monotonic()
        if client.find(CONNECTOR) is not None:
            # GNOME after a resume (testing/REPORT-ubuntu-nvidia.md). With GNOME's
            # for-lease setting, applying it again above brings the right
            # offer, usually within the second.
            now = (f"the compositor offers {CONNECTOR} only from another GPU, where it "
                   "cannot be leased; " + (
                       "waiting for its offer from the Edge's GPU" if METHOD == "mutter"
                       else "replugging the Edge brings the right offer back"))
        else:
            now = f"waiting for the compositor to offer {CONNECTOR} for leasing"
        if now != waiting:
            log(now)
            waiting = now
        client.dispatch(DESKTOP_RECHECK_SECONDS)


def check():
    if not CONNECTOR:
        log("no connector set (EDGE_CONNECTOR, or an active EDID override)")
        return 1
    if METHOD == "mutter":
        try:
            state = edge_mutter.current_state()
            log(f"GNOME: {CONNECTOR} set for lease: {edge_mutter.is_for_lease(state, CONNECTOR)}, "
                f"in the layout: {edge_mutter.in_layout(state, CONNECTOR)}")
        except edge_mutter.MutterError as e:
            log(f"cannot ask GNOME: {e}")
    client = LeaseClient()
    offered = [f"{i.get('name')} ({os.path.basename(client.devices[i['device']] or '?')})"
               for i in client.connectors.values() if not i["withdrawn"]]
    log(f"offered for leasing: {offered or 'nothing'}")
    conn = client.find(CONNECTOR, gpu_of_card(edge_card(CONNECTOR)))
    if conn is None:
        log(f"desktop output: {edge_is_desktop_output()}")
        return 1
    lease, fd = client.lease(conn)
    res = bytearray(64)
    fcntl.ioctl(fd, 0xC04064A0, res)    # DRM_IOCTL_MODE_GETRESOURCES
    _, crtcs, conns, _ = struct.unpack_from("4I", res, 32)
    log(f"leased through {card_path(fd)}: {crtcs} CRTC, {conns} connector")
    client.give_back(lease)
    return 0


# -- lock handling -------------------------------------------------------------

def lock_settings():
    """The dashboard's `lock_screen` settings, or None when it cannot say.

    None counts as "off": with the backend down, the Edge goes dark on lock as
    it always did, rather than leaving the dashboard up.
    """
    try:
        with urllib.request.urlopen(f"{DASHBOARD}/api/settings", timeout=3) as response:
            settings = json.load(response).get("lock_screen")
    except (OSError, ValueError):
        return None
    return settings if isinstance(settings, dict) else None


def _minutes(text):
    hours, minutes = str(text).split(":")
    return int(hours) * 60 + int(minutes)


def quiet_since(now, settings):
    """When the quiet hours `now` falls in began, or None outside them.

    Quiet hours may run across midnight (23:00 to 08:00); equal start and
    end mean there are none.
    """
    try:
        start, end = _minutes(settings["quiet_start"]), _minutes(settings["quiet_end"])
    except (KeyError, TypeError, ValueError):
        return None
    if start == end:
        return None
    at = now.hour * 60 + now.minute
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    began = midnight + datetime.timedelta(minutes=start)
    if start < end:
        return began if start <= at < end else None
    if at >= start:
        return began
    if at < end:
        return began - datetime.timedelta(days=1)
    return None


def wants_picture(locked, locked_since, now, settings):
    """Whether the Edge should be on.

    Unlocked: yes. Locked without the lock screen: no, it goes dark as it
    always has. Locked with it: yes, except in quiet hours once the session
    has been locked for `quiet_off_minutes` (counted from the lock, or from
    the start of the quiet hours if it was locked before them).
    """
    if not locked:
        return True
    if not settings or settings.get("enabled") is not True:
        return False
    began = quiet_since(now, settings)
    if began is None:
        return True
    try:
        off_after = datetime.timedelta(minutes=max(0, int(settings.get("quiet_off_minutes", 30))))
    except (TypeError, ValueError):
        off_after = datetime.timedelta(minutes=30)
    return now < max(locked_since, began) + off_after


def screensaver_states(lines, interface="org.freedesktop.ScreenSaver"):
    """The lock states in lines from gdbus monitor, oldest first.

    "/ScreenSaver: org.freedesktop.ScreenSaver.ActiveChanged (true,)"
    """
    states = []
    for raw in lines:
        line = raw.decode(errors="replace") if isinstance(raw, bytes) else raw
        if f"{interface}.ActiveChanged " in line:
            states.append("(true" in line)
    return states


class ScreenSaverLock:
    """Locks from org.freedesktop.ScreenSaver, through gdbus (KDE).

    Owning the name is not enough: Omarchy's shell owns it with only Inhibit
    and UnInhibit, so it never says anything about locks. GetActive has to
    answer.
    """

    name = "org.freedesktop.ScreenSaver"
    path = "/ScreenSaver"

    def __init__(self):
        # Unbuffered and split in read(): select() cannot see lines a file
        # object has already read ahead, so a lock arriving together with
        # another line would wait for the next one. Started before asking for
        # the state, so a lock in between is not missed.
        self.monitor = subprocess.Popen(
            ["gdbus", "monitor", "--session", "--dest", self.name],
            stdout=subprocess.PIPE, bufsize=0)
        self.pending = b""
        result = subprocess.run(
            ["gdbus", "call", "--session", "--dest", self.name, "--object-path", self.path,
             "--method", f"{self.name}.GetActive"],
            capture_output=True, text=True)
        answer = result.stdout.strip()
        if result.returncode != 0 or answer not in ("(true,)", "(false,)"):
            self.monitor.kill()
            self.monitor.wait()
            raise LookupError((result.stderr.strip() or answer or "no answer").splitlines()[0])
        self.locked = answer == "(true,)"

    def fileno(self):
        return self.monitor.stdout.fileno()

    def read(self):
        """The lock states that arrived, oldest first; None once gdbus is gone."""
        chunk = os.read(self.fileno(), 4096)
        if not chunk:
            return None
        *lines, self.pending = (self.pending + chunk).split(b"\n")
        return screensaver_states(lines, self.name)


class GnomeScreenSaverLock(ScreenSaverLock):
    """Locks from org.gnome.ScreenSaver, GNOME Shell's own interface.

    GNOME answers GetActive on org.freedesktop.ScreenSaver with NotSupported,
    and says nothing there; this one has the same GetActive and
    ActiveChanged. It goes active on lock and on an idle blank without a lock
    alike, about half a second before GNOME switches every screen off, the
    Edge included (see edge_switched_off()); stopping the kiosk then and
    starting it on a new lease when it goes inactive is what brings the
    Edge back (testing/REPORT-ubuntu-nvidia.md).
    """

    name = "org.gnome.ScreenSaver"
    path = "/org/gnome/ScreenSaver"


class HyprlandLock:
    """Locks from Hyprland's hyprland_lock_notifier_v1 (hyprland-protocols).

    Hyprland sends locked and unlocked whenever a client takes or lets go of
    ext-session-lock, so it works whatever the locker is. On Omarchy it is the
    only lock signal there is: no ScreenSaver.GetActive, and logind's
    LockedHint stays false (testing/REPORT-omarchy.md). Version 1: the notifier's
    requests are destroy (0) and get_lock_notification (1, new_id); the
    notification's events are locked (0) and unlocked (1), with no arguments.
    """

    name = "hyprland_lock_notifier_v1"

    def __init__(self, sock=None):
        if sock is None:
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM | socket.SOCK_CLOEXEC)
            try:
                sock.connect(os.path.join(os.environ["XDG_RUNTIME_DIR"],
                                          os.environ.get("WAYLAND_DISPLAY", "wayland-0")))
            except (OSError, KeyError):
                sock.close()
                raise
        self.sock = sock
        self.buf = b""
        self.next_id = 2
        self.types = {1: "wl_display"}
        self.done_callbacks = set()
        self.globals = {}       # interface -> registry name
        self.states = []
        try:
            registry = self.new_id("wl_registry")
            self.send(1, 1, struct.pack("I", registry))           # wl_display.get_registry
            self.roundtrip()
            if self.name not in self.globals:
                raise LookupError("the compositor does not offer it")
            notifier = self.new_id(self.name)
            self.send(registry, 0, struct.pack("I", self.globals[self.name])
                      + LeaseClient.string(self.name) + struct.pack("II", 1, notifier))
            self.send(notifier, 1, struct.pack("I", self.new_id("hyprland_lock_notification_v1")))
            self.roundtrip()
        except BaseException:
            self.sock.close()
            raise
        # The watcher starts with the session, unlocked. Should the compositor
        # say "locked" for a session that is locked already, it is here.
        self.locked = bool(self.states) and self.states[-1]
        self.states = []

    def new_id(self, interface):
        oid, self.next_id = self.next_id, self.next_id + 1
        self.types[oid] = interface
        return oid

    def send(self, obj, opcode, payload=b""):
        self.sock.sendall(struct.pack("II", obj, ((8 + len(payload)) << 16) | opcode) + payload)

    def roundtrip(self):
        cb = self.new_id("wl_callback")
        self.send(1, 0, struct.pack("I", cb))                     # wl_display.sync
        while cb not in self.done_callbacks:
            readable, _, _ = select.select([self.sock], [], [], 5)
            if not readable:
                raise TimeoutError("the compositor did not answer")
            self.feed(self.sock.recv(65536))
        self.done_callbacks.discard(cb)

    def feed(self, data):
        if not data:
            raise ConnectionError("the compositor closed the Wayland connection")
        self.buf += data
        while len(self.buf) >= 8:
            obj, word = struct.unpack_from("II", self.buf)
            size = word >> 16
            if len(self.buf) < size:
                break
            self.handle(obj, word & 0xFFFF, self.buf[8:size])
            self.buf = self.buf[size:]

    def handle(self, obj, op, p):
        kind = self.types.get(obj)
        if kind == "wl_display" and op == 0:                      # error
            eobj, code = struct.unpack_from("II", p)
            raise RuntimeError(f"Wayland protocol error on {self.types.get(eobj)} "
                               f"{eobj}, code {code}: {LeaseClient.parse_string(p, 8)}")
        if kind == "wl_callback":
            self.done_callbacks.add(obj)
        elif kind == "wl_registry" and op == 0:                   # global
            (name,) = struct.unpack_from("I", p)
            self.globals.setdefault(LeaseClient.parse_string(p, 4), name)
        elif kind == "hyprland_lock_notification_v1" and op in (0, 1):
            self.states.append(op == 0)                           # locked, unlocked

    def fileno(self):
        return self.sock.fileno()

    def read(self):
        """The lock states that arrived, oldest first; None once Hyprland is gone."""
        try:
            self.feed(self.sock.recv(65536))
        except ConnectionError:
            return None
        states, self.states = self.states, []
        return states


def sleep_states(lines):
    """PrepareForSleep in lines from gdbus monitor, oldest first: True as a
    suspend begins, False after the resume.

    "/org/freedesktop/login1: org.freedesktop.login1.Manager.PrepareForSleep (true,)"
    """
    states = []
    for raw in lines:
        line = raw.decode(errors="replace") if isinstance(raw, bytes) else raw
        if "org.freedesktop.login1.Manager.PrepareForSleep " in line:
            states.append("(true" in line)
    return states


class SleepWatch:
    """Suspends and resumes, from logind, with a delay lock that buys time.

    As a suspend begins GNOME switches every screen off, the Edge included,
    and its lock signal comes only some 40 ms before the freeze
    (testing/REPORT-ubuntu-nvidia.md): too late to stop the kiosk. logind says
    PrepareForSleep first and then waits, up to InhibitDelayMaxSec (5 s by
    default), for everyone holding a delay lock. The lock is systemd-inhibit
    running cat: release() closes cat's input once the kiosk is stopped,
    and take() starts another after the resume. Should this process die,
    cat sees the end of its input too, so the lock never outlives it.
    """

    name = "logind's PrepareForSleep"

    def __init__(self):
        self.monitor = subprocess.Popen(
            ["gdbus", "monitor", "--system", "--dest", "org.freedesktop.login1",
             "--object-path", "/org/freedesktop/login1"],
            stdout=subprocess.PIPE, bufsize=0)
        self.pending = b""
        self.inhibitor = None
        self.take()

    def take(self):
        if self.inhibitor is not None and self.inhibitor.poll() is None:
            return
        self.inhibitor = subprocess.Popen(
            ["systemd-inhibit", "--what=sleep", "--mode=delay", "--who=edge-device",
             "--why=Stops the Edge's kiosk before the suspend", "cat"],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        try:
            self.inhibitor.wait(timeout=0.5)
        except subprocess.TimeoutExpired:
            return
        error = self.inhibitor.stderr.read().decode(errors="replace").strip()
        self.inhibitor = None
        log(f"no delay lock on suspend ({error or 'systemd-inhibit failed'}); "
            "a suspend may switch the Edge off before the kiosk is stopped")

    def release(self):
        if self.inhibitor is not None:
            self.inhibitor.stdin.close()
            try:
                self.inhibitor.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.inhibitor.kill()
                self.inhibitor.wait()
            self.inhibitor = None

    def close(self):
        self.release()
        self.monitor.kill()
        self.monitor.wait()

    def fileno(self):
        return self.monitor.stdout.fileno()

    def read(self):
        """The states that arrived, oldest first; None once gdbus is gone."""
        chunk = os.read(self.fileno(), 4096)
        if not chunk:
            return None
        *lines, self.pending = (self.pending + chunk).split(b"\n")
        return sleep_states(lines)


def sleep_watch():
    """A SleepWatch, or None when logind cannot be watched."""
    try:
        return SleepWatch()
    except OSError as e:
        log(f"not watching for suspends: {e}")
        return None


def lock_source():
    """What says when the session locks, or None.

    Hyprland's notifications first: where the compositor offers them they
    are right whatever the locker is. Then the ScreenSaver interface, the
    freedesktop one (KDE) and GNOME's.
    """
    for kind in (HyprlandLock, ScreenSaverLock, GnomeScreenSaverLock):
        try:
            return kind()
        except (OSError, KeyError, LookupError, RuntimeError) as e:
            log(f"no lock signal from {kind.name}: {e}")
    return None


def locked_file():
    """The file that is there while the session is locked, for the dashboard."""
    return pathlib.Path(os.environ["XDG_RUNTIME_DIR"], "edge-device", "locked")


def tell_locked(locked):
    """Keep locked_file() up to date.

    The dashboard's own lock screen goes by it. It could ask the desktop, but
    not every desktop says it there: with hyprlock next to Noctalia, only
    Hyprland itself knows, and the kiosk inside cage cannot ask Hyprland.
    """
    try:
        path = locked_file()
        path.parent.mkdir(mode=0o700, exist_ok=True)
        if locked:
            path.touch()
        else:
            path.unlink(missing_ok=True)
    except (OSError, KeyError) as e:
        log(f"cannot tell the dashboard about the lock: {e}")


def lock_watch():
    """The Edge while the session is locked: dark, or the lock screen on a schedule.

    On a lease the Edge is outside the compositor, so the lock screen no
    longer covers it and the dashboard, Quick Action tiles included, would
    stay usable. When nothing here says when the session locks (see
    lock_source()), this says so loudly and exits with NO_LOCK_SOURCE rather
    than look as if it were watching.

    With the dashboard's lock screen off (or its backend unreachable), the
    kiosk is stopped on lock: that switches the Edge's output off (see
    blank()) and releases the lease, and the Edge goes to standby.

    With it on, the kiosk keeps running and shows the lock screen itself (it
    follows the screen locker and locked_file(), and unloads the dashboard).
    This then only applies the quiet hours: there, once the session has been
    locked for the set time, the kiosk is stopped as above; when they end
    with the session still locked, it is started again, on the lock screen.

    Whatever the lock screen setting, the kiosk is also stopped as a suspend
    begins (see SleepWatch) and started again after the resume, once the
    rules above want it.
    """
    def systemctl(*args):
        return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True)

    stopped_by_us = None        # why, while the kiosk is stopped by us
    locked = False
    asleep = False
    locked_since = datetime.datetime.now()

    def apply():
        nonlocal stopped_by_us
        now = datetime.datetime.now()
        settings = lock_settings() if locked else None
        on = not asleep and wants_picture(locked, locked_since, now, settings)
        if not on and stopped_by_us == "suspending" and not asleep:
            # Awake again but still to stay off: the lock is the reason now.
            stopped_by_us = ("quiet hours" if (settings or {}).get("enabled")
                             else "screen locked or blanked")
        if not on and not stopped_by_us:
            if systemctl("is-active", "--quiet", KIOSK_UNIT).returncode == 0:
                systemctl("stop", KIOSK_UNIT)
                # GNOME's screensaver goes active on an idle blank too.
                stopped_by_us = ("suspending" if asleep
                                 else "quiet hours" if (settings or {}).get("enabled")
                                 else "screen locked or blanked")
                log(f"{stopped_by_us}: kiosk stopped")
        elif on and stopped_by_us:
            systemctl("start", "--no-block", KIOSK_UNIT)
            log({"suspending": "resumed", "quiet hours": "quiet hours over"}.get(
                stopped_by_us, "unlocked") + ": kiosk started")
            stopped_by_us = None

    source = lock_source()
    if source is None:
        log("WARNING: nothing here says when the session locks, so the Edge would stay on, "
            "and the dashboard usable, while the session is locked. Not watching; see "
            "'Checking on it' in README.md.")
        return NO_LOCK_SOURCE
    locked = source.locked
    tell_locked(locked)
    apply()
    log(f"watching the screen locker ({source.name})")
    sleep = sleep_watch()
    if sleep is not None:
        log(f"watching for suspends ({sleep.name})")
    while True:
        # While locked the schedule is looked at again now and then; unlocked
        # there is nothing to wait for but the next lock.
        watched = [source] if sleep is None else [source, sleep]
        ready, _, _ = select.select(watched, [], [], LOCK_RECHECK_SECONDS if locked else None)
        if not ready:
            apply()
            continue
        if sleep in ready:
            states = sleep.read()
            if states is None:
                log(f"{sleep.name} went away; not watching for suspends any more")
                sleep.close()
                sleep = None
            for now_asleep in states or ():
                asleep = now_asleep
                if asleep:
                    apply()
                    sleep.release()
                else:
                    sleep.take()
                    apply()
        if source not in ready:
            continue
        states = source.read()
        if states is None:
            break
        for now_locked in states:
            if now_locked and not locked:
                locked_since = datetime.datetime.now()
            locked = now_locked
            tell_locked(locked)
            apply()
    log(f"{source.name} went away")
    if sleep is not None:
        sleep.close()
    return 1


# -- screenshot ---------------------------------------------------------------

# wl_shm formats a screencopy buffer comes in; cage offers XRGB8888.
SHM_XRGB8888, SHM_ARGB8888 = 1, 0
SHM_XBGR8888, SHM_ABGR8888 = 0x34324258, 0x34324241
SCREENCOPY_TIMEOUT = 5


def cage_socket():
    """The Wayland socket cage serves the kiosk on, or None.

    cage takes the first free wayland-N, so the name depends on what started
    first (cage can get wayland-0 and KWin wayland-1). cage hands
    it to the kiosk in WAYLAND_DISPLAY; read it there.
    """
    def pgrep(*args):
        return subprocess.run(["pgrep", "-u", str(os.getuid()), *args],
                              capture_output=True, text=True).stdout.split()
    for cage in pgrep("-x", "cage"):
        for child in pgrep("-P", cage):
            try:
                with open(f"/proc/{child}/environ", "rb") as f:
                    env = f.read().split(b"\0")
            except OSError:
                continue
            for item in env:
                if item.startswith(b"WAYLAND_DISPLAY="):
                    return item.split(b"=", 1)[1].decode()
    return None


class ScreencopyClient:
    """A minimal Wayland client for zwlr_screencopy_manager_v1, talking to cage."""

    def __init__(self, display):
        path = os.path.join(os.environ["XDG_RUNTIME_DIR"], display)
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM | socket.SOCK_CLOEXEC)
        self.sock.connect(path)
        self.buf = b""
        self.next_id = 2
        self.types = {1: "wl_display"}
        self.done_callbacks = set()
        self.globals = {}       # interface -> (name, version)
        self.frame = {}
        self.registry = self.new_id("wl_registry")
        self.send(1, 1, struct.pack("I", self.registry))     # wl_display.get_registry
        self.roundtrip()

    def close(self):
        self.sock.close()

    def new_id(self, interface):
        oid, self.next_id = self.next_id, self.next_id + 1
        self.types[oid] = interface
        return oid

    def send(self, obj, opcode, payload=b"", fd=None):
        msg = struct.pack("II", obj, ((8 + len(payload)) << 16) | opcode) + payload
        if fd is None:
            self.sock.sendall(msg)
        else:
            self.sock.sendmsg([msg], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [fd]))])

    def bind(self, interface, version):
        name, offered = self.globals[interface]
        oid = self.new_id(interface)
        self.send(self.registry, 0, struct.pack("I", name) + LeaseClient.string(interface)
                  + struct.pack("II", min(version, offered), oid))
        return oid

    def roundtrip(self):
        cb = self.new_id("wl_callback")
        self.send(1, 0, struct.pack("I", cb))                 # wl_display.sync
        while cb not in self.done_callbacks:
            self.dispatch()
        self.done_callbacks.discard(cb)

    def dispatch(self):
        readable, _, _ = select.select([self.sock], [], [], SCREENCOPY_TIMEOUT)
        if not readable:
            raise TimeoutError(f"cage did not answer within {SCREENCOPY_TIMEOUT} s")
        data = self.sock.recv(65536)
        if not data:
            raise ConnectionError("cage closed the Wayland connection")
        self.buf += data
        while len(self.buf) >= 8:
            obj, word = struct.unpack_from("II", self.buf)
            size = word >> 16
            if len(self.buf) < size:
                break
            self.handle(obj, word & 0xFFFF, self.buf[8:size])
            self.buf = self.buf[size:]

    def handle(self, obj, op, p):
        kind = self.types.get(obj)
        if kind == "wl_display":
            if op == 0:                                       # error
                eobj, code = struct.unpack_from("II", p)
                raise RuntimeError(f"Wayland protocol error on {self.types.get(eobj)} "
                                   f"{eobj}, code {code}: {LeaseClient.parse_string(p, 8)}")
        elif kind == "wl_callback":
            self.done_callbacks.add(obj)
        elif kind == "wl_registry" and op == 0:              # global
            (name,) = struct.unpack_from("I", p)
            interface = LeaseClient.parse_string(p, 4)
            (n,) = struct.unpack_from("I", p, 4)
            (version,) = struct.unpack_from("I", p, 8 + n + (-n % 4))
            self.globals.setdefault(interface, (name, version))
        elif kind == "zwlr_screencopy_frame_v1":
            if op == 0:                                       # buffer: format, width, height, stride
                self.frame["shm"] = struct.unpack_from("IIII", p)
            elif op == 1:                                     # flags
                self.frame["y_invert"] = bool(struct.unpack_from("I", p)[0] & 1)
            elif op == 2:                                     # ready
                self.frame["ready"] = True
            elif op == 3:                                     # failed
                self.frame["failed"] = True
            elif op == 6:                                     # buffer_done (v3)
                self.frame["buffer_done"] = True

    def capture(self):
        """The output as (width, height, rows of RGB bytes), top row first.

        The image is the output's buffer as cage draws it, before any output
        transform. The Edge runs untransformed (2560x720); a rotated output
        would come out sideways.
        """
        for need in ("wl_shm", "wl_output", "zwlr_screencopy_manager_v1"):
            if need not in self.globals:
                raise RuntimeError(f"cage does not offer {need}")
        shm = self.bind("wl_shm", 1)
        output = self.bind("wl_output", 1)       # cage on the lease has the one output
        manager = self.bind("zwlr_screencopy_manager_v1", 3)
        version = min(3, self.globals["zwlr_screencopy_manager_v1"][1])

        frame = self.new_id("zwlr_screencopy_frame_v1")
        self.send(manager, 0, struct.pack("IiI", frame, 0, output))   # capture_output, no cursor
        # From version 3 every buffer type is announced before buffer_done.
        while not (self.frame.get("buffer_done") if version >= 3 else "shm" in self.frame):
            self.dispatch()
        if "shm" not in self.frame:
            raise RuntimeError("cage offered no shared-memory buffer to copy into")
        fmt, width, height, stride = self.frame["shm"]
        if fmt not in (SHM_XRGB8888, SHM_ARGB8888, SHM_XBGR8888, SHM_ABGR8888):
            raise RuntimeError(f"unexpected pixel format {fmt:#x}")

        size = stride * height
        fd = os.memfd_create("edge-screenshot", os.MFD_CLOEXEC)
        try:
            os.ftruncate(fd, size)
            pool = self.new_id("wl_shm_pool")
            self.send(shm, 0, struct.pack("Ii", pool, size), fd=fd)               # create_pool
            buffer = self.new_id("wl_buffer")
            self.send(pool, 0, struct.pack("IiiiiI", buffer, 0, width, height, stride, fmt))
            self.send(frame, 0, struct.pack("I", buffer))                          # copy
            while not (self.frame.get("ready") or self.frame.get("failed")):
                self.dispatch()
            if self.frame.get("failed"):
                raise RuntimeError("cage refused the capture")
            with mmap.mmap(fd, size, prot=mmap.PROT_READ) as pixels:
                # Little-endian XRGB8888 lies in memory as B, G, R, X; XBGR8888 as R, G, B, X.
                r, b = (2, 0) if fmt in (SHM_XRGB8888, SHM_ARGB8888) else (0, 2)
                rows = []
                for y in range(height):
                    line = pixels[y * stride: y * stride + width * 4]
                    rgb = bytearray(width * 3)
                    rgb[0::3], rgb[1::3], rgb[2::3] = line[r::4], line[1::4], line[b::4]
                    rows.append(bytes(rgb))
        finally:
            os.close(fd)
        if self.frame.get("y_invert"):
            rows.reverse()
        return width, height, rows


def encode_png(width, height, rows):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    raw = b"".join(b"\0" + row for row in rows)     # filter type 0 on every row
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6))
            + chunk(b"IEND", b""))


def screenshot_path():
    """A new file in Pictures/Edge, named by the time."""
    try:
        pictures = subprocess.run(["xdg-user-dir", "PICTURES"], capture_output=True,
                                  text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pictures = ""
    folder = pathlib.Path(pictures or pathlib.Path.home() / "Pictures") / "Edge"
    folder.mkdir(parents=True, exist_ok=True)
    stem = datetime.datetime.now().strftime("edge-%Y%m%d-%H%M%S")
    path, n = folder / f"{stem}.png", 2
    while path.exists():
        path, n = folder / f"{stem}-{n}.png", n + 1
    return path


def desktop(command, **kwargs):
    """Run a desktop helper (notify-send, wl-copy) without waiting on its output.

    wl-copy forks a child that serves the clipboard; captured pipes would
    stay open in it and hold this up, so its output goes nowhere.
    """
    try:
        subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=10, check=False, **kwargs)
    except (OSError, subprocess.SubprocessError) as e:
        log(f"{command[0]}: {e}")


def screenshot(args):
    """Save a PNG of what cage shows on the Edge, and put it on the clipboard.

    The Edge is outside KWin, so Spectacle cannot see it; cage offers
    wlr-screencopy instead. Without FILE it goes to Pictures/Edge. The image
    also goes on the desktop clipboard (wl-copy, through KWin), and a desktop
    notification says where it is, or why there is none: run from a Quick
    Action tile, that is the only word of how it went.

    --delay waits first. A tile on the Edge passes a few seconds so the
    capture misses the tile's own flash, and leaves time to swipe to the page
    wanted.
    """
    delay, target = 0.0, None
    it = iter(args)
    for arg in it:
        if arg == "--delay":
            try:
                delay = max(0.0, float(next(it)))
            except (StopIteration, ValueError):
                print("--delay needs a number of seconds", file=sys.stderr)
                return 2
        elif target is None and not arg.startswith("-"):
            target = pathlib.Path(arg)
        else:
            print(__doc__, file=sys.stderr)
            return 2
    time.sleep(delay)

    def failed(reason):
        log(f"no screenshot: {reason}")
        desktop(["notify-send", "-a", "Edge Dash", "-i", "dialog-error",
                 "Edge screenshot failed", reason])
        return 1

    display = cage_socket()
    if display is None:
        return failed("cage is not running on the Edge (kiosk stopped, or running "
                      "as an ordinary window)")
    try:
        client = ScreencopyClient(display)
        try:
            image = encode_png(*client.capture())
        finally:
            client.close()
    except (OSError, RuntimeError) as e:
        return failed(str(e))

    path = target or screenshot_path()
    try:
        path.write_bytes(image)
    except OSError as e:
        return failed(f"could not write {path}: {e}")
    log(str(path))
    desktop(["wl-copy", "--type", "image/png"], input=image)
    # x-kde-urls makes Plasma show the picture in the notification and lets
    # it be dragged from there, as it does for Spectacle's.
    desktop(["notify-send", "-a", "Edge Dash", "-i", "camera-photo",
             "-h", f"string:x-kde-urls:{path.resolve().as_uri()}",
             "Edge screenshot", f"Saved to {path} and copied to the clipboard."])
    return 0


def main(argv):
    if len(argv) >= 4 and argv[1] == "kiosk" and argv[2] == "--":
        return kiosk(argv[3:])
    if argv[1:] == ["check"]:
        return check()
    if argv[1:] == ["lock-watch"]:
        return lock_watch()
    if argv[1:2] == ["screenshot"]:
        return screenshot(argv[2:])
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
