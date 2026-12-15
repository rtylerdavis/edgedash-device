#!/usr/bin/python3 -I
"""Find out whether device mode could work on this computer, without installing it.

    ./edge_probe.py          a report: read-only, no password, takes seconds
    ./edge_probe.py try      a live try, about two minutes, then everything back

For computers nobody has tried yet, above all with the Edge on an NVIDIA
card. Both print a report to paste into an issue. Nothing is sent anywhere,
and serial numbers, the computer's name and your user name are left out.

The live try takes the same steps as device mode, one at a time, and says
where it stops:

    1. the graphics driver takes the Edge for something that is no desktop screen
    2. the desktop lets go of it and offers it for leasing
    3. the lease is granted
    4. a picture shows on the Edge
    5. touch arrives
    6. everything goes back

It installs nothing. What it needs lies in /run, which is memory, so a restart
clears it whatever happens. An admin helper (sudo) sets it up and takes it
back as soon as this program ends, however it ends, and after five minutes in
any case. Only the Edge is touched, and it refuses to start when the Edge is
the only screen.

It does ask the graphics driver for something unusual. Save your work first:
should the screen freeze for more than five minutes, restart the computer.

Standard library only; the picture needs the PySide6 that Edge Dash uses.
"""

import contextlib
import glob
import os
import pathlib
import platform
import queue
import re
import secrets
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

HERE = pathlib.Path(__file__).resolve().parent
# -I leaves the script's own folder off the module path.
sys.path.insert(0, str(HERE))
import edge_hw  # noqa: E402

#: Everything the helper makes: memory, gone with a restart.
RUN_DIR = "/run/xeneon-edge-probe"
RULES = ("71-xeneon-edge-touch.rules", "72-xeneon-edge-hotplug.rules")
RUN_RULES = "/run/udev/rules.d"
#: The helper takes everything back after this long, whatever we are doing.
HELPER_SECONDS = 300
#: How long each step may take before it counts as failed.
OFFER_SECONDS = 15
LEASE_SECONDS = 10
#: With no word that the lease is over, before the display settings change.
SETTLE_SECONDS = 3
FRAME_SECONDS = 15
ANSWER_SECONDS = 45
TAP_SECONDS = 30
#: Tried in turn until a picture shows: what helps says where the fault lies.
PICTURES = (
    ("as device mode draws it", {}, {}),
    ("without buffer modifiers", {"WLR_DRM_NO_MODIFIERS": "1"}, {}),
    ("drawn by the processor alone", {"WLR_RENDERER": "pixman"}, {"QT_QUICK_BACKEND": "software"}),
)
#: The steps, for those a try did not get to.
STEPS = ("the driver marks the Edge as no desktop screen", "the desktop offers it for leasing",
         "the lease is granted", "a picture shows on the Edge", "touch arrives")
GNOME_STEP = "GNOME sets the Edge for lease"
#: Kernel lines worth having in the report.
KERNEL_LINES = re.compile(r"nvidia|edid|\[drm|drm:|amdgpu|i915|\bxe \d|lockdown", re.I)
REPORT_URL = "https://github.com/rtylerdavis/edgedash-device/issues"


class Stop(Exception):
    """The try cannot go on; the message says why."""


class TooLong(Exception):
    pass


def say(text=""):
    print(text, flush=True)


def output(cmd, timeout=10):
    """A command's output, or "" when it is missing or fails."""
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                              check=False).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def read(path):
    try:
        return pathlib.Path(path).read_text(errors="replace").replace("\0", "").strip()
    except OSError:
        return ""


@contextlib.contextmanager
def limit(seconds):
    """Interrupt what blocks (a compositor that never answers) with TooLong."""
    def ring(_signum, _frame):
        raise TooLong
    before = signal.signal(signal.SIGALRM, ring)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)


# -- what must not be in a report ------------------------------------------------------

def edid_serials(edid):
    """The serial numbers an EDID carries, in the forms logs print them."""
    if len(edid) < 128:
        return set()
    found = set()
    number = int.from_bytes(edid[12:16], "little")
    if number > 9999:
        found |= {str(number), f"{number:08x}", f"{number:08X}", f"0x{number:08x}"}
    for off in (54, 72, 90, 108):
        d = edid[off:off + 18]
        if d[:3] == b"\0\0\0" and d[3] == 0xFF:
            text = d[5:].split(b"\n")[0].decode("ascii", "replace").strip()
            if len(text) > 3:
                found.add(text)
    return found


def private_words():
    """What to replace, longest first: serials, names, the home folder."""
    words = {}
    for path in glob.glob(os.path.join(edge_hw.SYSFS_DRM, "card*-*", "edid")):
        with contextlib.suppress(OSError):
            words.update(dict.fromkeys(edid_serials(pathlib.Path(path).read_bytes()), "<serial>"))
    words[str(pathlib.Path.home())] = "~"
    words[platform.node()] = words[platform.node().partition(".")[0]] = "<computer>"
    words[os.environ.get("USER", "")] = "<user>"
    return {w: r for w, r in words.items() if len(w) > 2 and w not in ("root", "localhost")}


def scrub(text, words):
    for word in sorted(words, key=len, reverse=True):
        # Whole words only: a short user name is part of other words.
        text = re.sub(rf"(?<![\w]){re.escape(word)}(?![\w])", words[word], text, flags=re.I)
    text = re.sub(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", "<uuid>",
                  text, flags=re.I)
    text = re.sub(r"\b(?:[0-9a-f]{2}:){5}[0-9a-f]{2}\b", "<address>", text, flags=re.I)
    return re.sub(r"\b(?!127\.)(?:\d{1,3}\.){3}\d{1,3}(?=[:/\s]|$)", "<address>", text)


# -- the report ------------------------------------------------------------------------

def cage_lines(log):
    """What matters of cage's log: errors, what it runs on, and the app's own
    complaints. Not the lists of extensions, nor what a lease always brings:
    no master to drop, and every input device refused but the touchscreen."""
    out = []
    for line in log.splitlines():
        quiet = re.search(r"\[(INFO|DEBUG)\]", line)
        if (quiet and not re.search(r"GL (vendor|renderer):", line)) or re.search(
                r"Permission denied|drop master|lease_manager|read-only DRM FD", line):
            continue
        if line.strip():
            out.append(line[:300])
    return out


def counted(lines):
    """Repeated lines once, with how often they came."""
    seen = {}
    for line in lines:
        seen[line] = seen.get(line, 0) + 1
    return [line + (f"  ({n} times)" if n > 1 else "") for line, n in seen.items()]



def nvidia_module(version_text):
    """"open", "closed" or None, from /proc/driver/nvidia/version."""
    if not version_text:
        return None
    return "open" if "open kernel module" in version_text.lower() else "closed"


def nvidia_version(version_text):
    found = re.search(r"\b(\d{3}\.\d+(?:\.\d+)?)\b", version_text)
    return found.group(1) if found else None


def cards():
    """The graphics cards: driver, PCI ids and, where lspci is there, the name."""
    found = []
    for path in sorted(glob.glob(os.path.join(edge_hw.SYSFS_DRM, "card[0-9]*"))):
        name = os.path.basename(path)
        if "-" in name:
            continue
        device = os.path.join(path, "device")
        slot = os.path.basename(os.path.realpath(device))
        title = output(["lspci", "-s", slot]).partition(": ")[2]
        found.append({"card": name, "driver": os.path.basename(
                          os.path.realpath(os.path.join(device, "driver"))),
                      "ids": f"{read(device + '/vendor')[2:]}:{read(device + '/device')[2:]}",
                      "boot": read(device + "/boot_vga") == "1", "title": title})
    return found


def compositor(kind):
    command = {"kde": ["kwin_wayland", "--version"], "gnome": ["gnome-shell", "--version"],
               "hyprland": ["hyprctl", "version"]}.get(kind)
    return (output(command).splitlines() or [""])[0] if command else ""


def lease_offers():
    """The GPUs the desktop offers leasing on, and the connectors it offers
    now, or a reason why it cannot say."""
    import edge_device
    try:
        with limit(5):
            client = edge_device.LeaseClient()
            gpus = [os.path.basename(d or "?") for d in client.devices.values()]
            names = [i.get("name") for i in client.connectors.values() if not i["withdrawn"]]
            client.close()
    except TooLong:
        return None, "the desktop did not answer"
    except (OSError, KeyError, RuntimeError, ConnectionError) as e:
        return None, f"{type(e).__name__}: {e}"
    return gpus, names


def facts():
    """What decides whether device mode can run here. Read-only."""
    import edge_setup
    release = dict(line.partition("=")[::2] for line in read("/etc/os-release").splitlines())
    kind = edge_setup.desktop()
    connectors = edge_hw.connectors()
    edges = [c for c in connectors if c["connected"] and c["edge"]]
    nvidia = read("/proc/driver/nvidia/version")
    unit = edge_setup.kiosk_unit_file()
    command = edge_setup.kiosk_exec(unit.read_text()) if unit else None
    python = edge_setup.kiosk_python(command) if command else "/usr/bin/python3"
    pyside = output([python, "-c", "import PySide6.QtQuick as q, PySide6; print(PySide6.__version__)"])
    gpus, offers = lease_offers()
    return {
        "commit": output(["git", "-C", str(HERE), "describe", "--always", "--dirty"]) or "unknown",
        "os": release.get("PRETTY_NAME", "unknown").strip('"'),
        "image": edge_setup.OSTREE_BOOTED.exists(),
        "kernel": platform.release(),
        "kind": kind, "session": os.environ.get("XDG_SESSION_TYPE", "unknown"),
        "desktop": os.environ.get("XDG_CURRENT_DESKTOP", "unknown"),
        "compositor": compositor(kind),
        "cards": cards(), "edges": edges,
        "others": [c for c in connectors if c["connected"] and not c["edge"]],
        "nvidia": nvidia_version(nvidia), "nvidia_module": nvidia_module(nvidia),
        "nvidia_modeset": read("/sys/module/nvidia_drm/parameters/modeset"),
        "override": pathlib.Path(edge_hw.EDID_PARAM).exists(),
        "override_now": read(edge_hw.EDID_PARAM), "path_now": read(edge_hw.FIRMWARE_PATH_PARAM),
        "lockdown": re.sub(r".*\[(\w+)\].*", r"\1", read("/sys/kernel/security/lockdown")) or "unknown",
        "selinux": output(["getenforce"]) or "none",
        "tools": {t: bool(shutil.which(t)) for t in ("cage", "gcc", "gdbus", "sudo")},
        "cage": output(["cage", "-v"]), "python": python, "pyside": pyside,
        "gi": bool(output(["/usr/bin/python3", "-c", "import gi; print(1)"])) if kind == "gnome" else None,
        "touch": bool(edge_hw.touch_devices()),
        "installed": edge_setup.installed_method(),
        "lease_gpus": gpus, "lease_offers": offers,
    }


def blockers(f):
    """Why the live try cannot run here, as a list; empty when it can."""
    out = []
    if not f["edges"]:
        out.append("No Xeneon Edge is connected for picture. Is it plugged in and switched on?")
    if len(f["edges"]) > 1:
        out.append("More than one Xeneon Edge is connected; leave one.")
    if f["edges"] and not f["others"]:
        out.append("The Edge is the only screen. The try takes it away from the desktop for a "
                   "while, so connect another monitor first.")
    if f["session"] != "wayland":
        out.append("This is no Wayland session, and only Wayland desktops lend out screens.")
    if f["kind"] is None:
        out.append(f"The desktop ({f['desktop']}) is none of KDE Plasma, GNOME and Hyprland.")
    if f["kind"] not in (None, "gnome") and not f["override"]:
        out.append("The kernel was built without EDID override support "
                   "(CONFIG_DRM_LOAD_EDID_FIRMWARE).")
    if f["lease_gpus"] is None:
        out.append(f"The desktop could not be asked about leasing ({f['lease_offers']}).")
    elif not f["lease_gpus"]:
        out.append("The desktop does not offer to lend out screens (wp_drm_lease_device_v1).")
    if f["installed"]:
        out.append("Device mode is installed here already. To try it anyway, take it off first: "
                   "./edge_setup.py uninstall")
    elif f["path_now"]:
        out.append("firmware_class.path is in use by something else.")
    elif any(e["nondesktop"] for e in f["edges"]):
        out.append("The Edge is kept out of the desktop already, by something else.")
    missing = [t for t, there in f["tools"].items() if not there]
    if f["gi"] is False:
        missing.append("PyGObject (python3-gi, python3-gobject or python-gobject)")
    if not f["pyside"]:
        missing.append("PySide6 (Edge Dash brings it)")
    if missing:
        out.append("Missing: " + ", ".join(missing) + ".")
    return out


def describe(f):
    lines = [f"probe:       {f['commit']}",
             f"system:      {f['os']}{' (image-based)' if f['image'] else ''}, kernel {f['kernel']}",
             f"desktop:     {f['desktop']}, {f['session']}" + (f", {f['compositor']}" if f["compositor"] else "")]
    for c in f["cards"]:
        here = [e["name"] for e in f["edges"] if e["card"] == c["card"]]
        lines.append(f"{c['card']}:       {c['driver']} [{c['ids']}] {c['title']}"
                     + (", drives the boot screen" if c["boot"] else "")
                     + (f"  <- the Edge, on {here[0]}" if here else ""))
    if f["nvidia"]:
        lines.append(f"nvidia:      {f['nvidia']}, {f['nvidia_module']} kernel module"
                     + (f", modeset {f['nvidia_modeset']}" if f["nvidia_modeset"] else ""))
    if not f["edges"]:
        lines.append("the Edge:    not connected")
    lines.append(f"screens:     {len(f['edges'])} Edge, {len(f['others'])} other")
    lines.append(f"touch:       {'the Edge touchscreen is there' if f['touch'] else 'no Edge touchscreen found'}")
    lines.append("leasing:     " + (f"offered on {len(f['lease_gpus'])} GPU(s)" if f["lease_gpus"]
                                    else "not offered" if f["lease_gpus"] is not None
                                    else str(f["lease_offers"])))
    lines.append(f"kernel:      EDID override {'possible' if f['override'] else 'not possible'}, "
                 f"lockdown {f['lockdown']}, SELinux {f['selinux']}")
    lines.append("tools:       " + ", ".join(
        f"{t} {'yes' if there else 'MISSING'}" for t, there in f["tools"].items())
        + f", {f['cage'] or 'cage version unknown'}, PySide6 {f['pyside'] or 'MISSING'}")
    lines.append(f"device mode: {f['installed'] or 'not installed'}")
    return lines


# -- the admin helper ------------------------------------------------------------------

def helper(connector, method, parent, seconds=HELPER_SECONDS):
    """Runs as root, started by the live try. Sets things up, says "ready",
    and takes everything back once its input closes, the try is gone, or the
    time is up. Ctrl+C in the terminal reaches it too and must not stop it."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    for number in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, lambda *_: sys.exit(1))
    started = time.time()
    # As device mode does it, in memory.
    edge_hw.FIRMWARE_DIR = RUN_DIR
    edge_hw.OVERRIDE = f"{RUN_DIR}/edid/{edge_hw.FIRMWARE_NAME}"
    edge_hw.STATE = f"{RUN_DIR}/connector"
    kernel = edge_hw.Kernel()

    def log(message):
        say(f"log {message}")
    # Their numbers stay: the touch rule has to come before udev's own
    # 73-seat-late.rules, which hands the device to the logged-in user.
    rules = [pathlib.Path(RUN_RULES) / f"{name[:3]}probe-{name[3:]}" for name in RULES]
    made = not pathlib.Path(RUN_RULES).exists()
    try:
        pathlib.Path(RUN_RULES).mkdir(parents=True, exist_ok=True)
        for path, name in zip(rules, RULES, strict=True):
            path.write_text((HERE / name).read_text())
        udev()
        done = method == "mutter" or edge_hw.apply(kernel, True, connector, log) == 0
        say(f"ready {int(done)}")
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if select.select([sys.stdin], [], [], 1)[0] and not os.read(sys.stdin.fileno(), 64):
                break
            if not pathlib.Path(f"/proc/{parent}").exists():
                break
    finally:
        back = 0
        if method != "mutter":
            try:
                back = edge_hw.clear(kernel, True, log)
            except OSError as e:
                log(f"could not take the override back: {e}")
                back = 1
        for path in rules:
            path.unlink(missing_ok=True)
        if made:
            with contextlib.suppress(OSError):
                pathlib.Path(RUN_RULES).rmdir()
        shutil.rmtree(RUN_DIR, ignore_errors=True)
        udev()
        lines = output(["journalctl", "-k", "-o", "cat", "--no-pager", "--since", f"@{int(started)}"])
        for line in [x for x in lines.splitlines() if KERNEL_LINES.search(x)][-40:]:
            say(f"kernel {line}")
        say(f"reverted {int(back == 0)}")


def udev():
    output(["udevadm", "control", "--reload"])
    output(["udevadm", "trigger", "--action=change", "--subsystem-match=input"])


class Helper:
    """The helper from this side: its lines as they come, and its end."""

    def __init__(self, connector, method):
        self.lines = queue.Queue()
        self.kernel, self.log, self.reverted = [], [], None
        self.proc = subprocess.Popen(
            ["sudo", sys.executable, "-I", str(HERE / "edge_probe.py"), "_helper",
             connector, method, str(os.getpid())],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.proc.stdout:
            kind, _, rest = line.rstrip("\n").partition(" ")
            if kind == "kernel":
                self.kernel.append(rest)
            elif kind == "log":
                self.log.append(rest)
            elif kind == "reverted":
                self.reverted = rest == "1"
            else:
                self.lines.put((kind, rest))
        self.lines.put(("ended", ""))

    def ready(self, seconds=30):
        """Whether the driver took it; None when the helper did not get there."""
        try:
            kind, rest = self.lines.get(timeout=seconds)
        except queue.Empty:
            return None
        return rest == "1" if kind == "ready" else None

    def end(self, seconds=40):
        with contextlib.suppress(OSError):
            self.proc.stdin.close()
        try:
            self.proc.wait(seconds)
        except subprocess.TimeoutExpired:
            return False
        return bool(self.reverted)


# -- the live try ------------------------------------------------------------------------

class Try:
    def __init__(self, f):
        self.f = f
        self.edge = f["edges"][0]
        self.connector = self.edge["name"]
        self.method = "mutter" if f["kind"] == "gnome" else "edid"
        self.steps = []         # (number, text, "yes"/"no"/"not reached", detail)
        self.cage_log = ""
        self.units = []
        self.helper = None
        self.before = None      # GNOME's layout, to put back exactly

    def step(self, text, ok, detail=""):
        result = "yes" if ok else "NO"
        self.steps.append((text, result, detail))
        say(f"  {text}: {result}" + (f" ({detail})" if detail else ""))
        if not ok:
            raise Stop(text)

    # Edge Dash's own window would sit on the Edge, and its watcher start it again.
    def stop_kiosk(self):
        for unit in ("edge-lock-watch.service", "edge-kiosk.service"):
            if output(["systemctl", "--user", "is-active", unit]) == "active":
                self.units.insert(0, unit)
                output(["systemctl", "--user", "stop", unit], timeout=20)

    def start_kiosk(self):
        for unit in self.units:
            output(["systemctl", "--user", "start", unit], timeout=20)

    def take_out(self):
        import edge_mutter
        if self.method == "mutter":
            state = edge_mutter.current_state()
            self.before = (edge_mutter.layout_without(state), edge_mutter.for_lease_specs(state))
            edge_mutter.set_for_lease(self.connector, True)
            state = edge_mutter.current_state()
            self.step(GNOME_STEP,
                      edge_mutter.is_for_lease(state, self.connector) is True)

    def put_back(self):
        if self.before:
            import edge_mutter
            edge_mutter.apply(edge_mutter.current_state(), *self.before)

    def offered(self, device):
        """A client that has the Edge on offer, within OFFER_SECONDS."""
        start = time.monotonic()
        while time.monotonic() - start < OFFER_SECONDS:
            try:
                with limit(5):
                    client = device.LeaseClient()
                    conn = client.find(self.connector, device.gpu_of_card(self.edge["card"]))
            except (TooLong, OSError, RuntimeError):
                client = conn = None
            if conn is not None:
                return client, conn, time.monotonic() - start
            if client:
                client.close()
            time.sleep(0.5)
        return None, None, OFFER_SECONDS

    def picture(self, device, fd, folder, label, cage_env, app_env):
        """Run the test picture on the lease. What the person saw, and whether
        touch arrived; the process is gone afterwards."""
        number = str(secrets.randbelow(900) + 100)
        env, unset = device.lease_env(fd, device.card_path(fd), str(folder / "lease_shim.so"))
        env.update(cage_env)
        log_path = folder / "cage.log"
        with open(log_path, "ab") as log:
            log.write(f"--- {label}\n".encode())
            log.flush()
            cage = subprocess.Popen(
                ["cage", "-d", "--", "env", *unset, *(f"{k}={v}" for k, v in app_env.items()),
                 self.f["python"], str(HERE / "probe_screen.py"), number],
                env=env, pass_fds=(fd,), stdout=subprocess.PIPE, stderr=log)
        try:
            start = time.monotonic()
            framed = wait_line(cage, "frame", FRAME_SECONDS)
            took = time.monotonic() - start
            if cage.poll() is not None:
                return False, f"{label}: cage ended with {cage.returncode}", None
            say(f"\n  Look at the Edge. There should be a number and a circle ({label}).")
            typed = ask("  Type the number you see there, or just Enter if you see none: ")
            if typed != number:
                return False, (f"{label}: " + ("a frame was drawn, " if framed else "no frame, ")
                               + ("another number typed" if typed else "nothing seen")), None
            detail = f"{label}, first frame after {took:.1f} s"
            say("  Good. Now tap the circle on the Edge.")
            tapped = wait_line(cage, "tap", TAP_SECONDS)
            return True, detail, tapped
        finally:
            device.stop_child(cage, "cage", 5)
            self.cage_log = log_path.read_text(errors="replace")

    def run(self, folder):
        import edge_device as device
        device.CONNECTOR, device.METHOD = self.connector, self.method
        device.log = lambda message: None
        shim = ["gcc", "-shared", "-fPIC", "-O2", "-o", str(folder / "lease_shim.so"),
                str(HERE / "lease_shim.c"), "-ldl"]
        if subprocess.run(shim, capture_output=True, check=False).returncode:
            raise Stop("the small helper library could not be built with gcc")
        self.stop_kiosk()
        self.helper = Helper(self.connector, self.method)
        start = time.monotonic()
        ready = self.helper.ready()
        if ready is None:
            raise Stop("the admin helper did not start")
        if self.method == "edid":
            now = next((c for c in edge_hw.connectors() if c["name"] == self.connector), None)
            self.step(STEPS[0],
                      bool(ready and now and now["nondesktop"]), f"{time.monotonic() - start:.1f} s")
        else:
            self.take_out()
        client, conn, took = self.offered(device)
        self.step(STEPS[1], client is not None, f"after {took:.1f} s")
        fd = None
        try:
            try:
                with limit(LEASE_SECONDS):
                    lease, fd = client.lease(conn)
                detail = f"{len(device.lease_crtcs(fd))} CRTC, through {device.card_path(fd)}"
            except TooLong:
                detail = "no answer"
            except (device.LeaseRefused, OSError, RuntimeError) as e:
                detail = str(e)
            self.step(STEPS[2], fd is not None, detail)
            tries = []
            for label, cage_env, app_env in PICTURES:
                shown, detail, tapped = self.picture(device, fd, folder, label, cage_env, app_env)
                tries.append(detail)
                if shown:
                    break
                with contextlib.suppress(OSError):
                    client.dispatch(0)
                if client.leases[lease]["finished"]:
                    tries.append("the desktop took the lease back")
                    break
            self.step(STEPS[3], shown, "; ".join(tries))
            self.step(STEPS[4], tapped is not None,
                      f"at {tapped}" if tapped else f"no tap within {TAP_SECONDS} s")
        finally:
            if fd is not None:
                self.hand_back(device, client, lease, fd)
            client.close()

    @staticmethod
    def hand_back(device, client, lease, fd):
        """The Edge dark and the lease over, before anything else changes: see
        LeaseClient.give_back() for what GNOME does otherwise."""
        device.blank(fd)
        if not client.give_back(lease):
            time.sleep(SETTLE_SECONDS)
        os.close(fd)

    def back(self):
        """Everything back, and whether it is. Safe to call at any point."""
        say("\nPutting everything back ...")
        problems = []
        try:
            with limit(20):
                self.put_back()
        except Exception as e:
            problems.append(f"GNOME's display settings: {e or type(e).__name__}")
        if self.helper and not self.helper.end():
            problems.append("the admin helper did not finish; a restart clears the rest")
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            now = next((c for c in edge_hw.connectors() if c["name"] == self.connector), None)
            if now and not now["nondesktop"]:
                break
            time.sleep(0.5)
        else:
            problems.append("the Edge is still kept out of the desktop; a replug or a restart ends that")
        self.start_kiosk()
        return problems


def wait_line(proc, word, seconds):
    """The rest of the first line starting with word, "" if bare, or None."""
    deadline, pending = time.monotonic() + seconds, b""
    while time.monotonic() < deadline:
        ready, _, _ = select.select([proc.stdout], [], [], max(0, deadline - time.monotonic()))
        if not ready:
            return None
        chunk = os.read(proc.stdout.fileno(), 4096)
        if not chunk:
            return None
        *lines, pending = (pending + chunk).split(b"\n")
        for line in lines:
            first, _, rest = line.decode(errors="replace").partition(" ")
            if first == word:
                return rest
    return None


def ask(prompt, seconds=ANSWER_SECONDS):
    """A typed line, or "" when none comes in time."""
    print(prompt, end="", flush=True)
    if not select.select([sys.stdin], [], [], seconds)[0]:
        say("\n  (no answer)")
        return ""
    return sys.stdin.readline().strip()


def report(f, attempt=None, problems=(), stopped=""):
    lines = ["Xeneon Edge device mode probe", "", *describe(f)]
    why = blockers(f)
    lines += ["", "live try:    " + ("possible" if not why else "not possible")]
    lines += [f"  - {reason}" for reason in why]
    if attempt:
        lines += ["", "== The live try" + (" (GNOME's for-lease setting)" if attempt.method == "mutter"
                                            else " (EDID override)")]
        wanted = (GNOME_STEP if attempt.method == "mutter" else STEPS[0], *STEPS[1:])
        done = {text: (result, detail) for text, result, detail in attempt.steps}
        for i, text in enumerate(wanted, 1):
            result, detail = done.get(text, ("not reached", ""))
            lines.append(f"{i}. {text}: {result}" + (f" ({detail})" if detail else ""))
        lines.append(f"stopped at: {stopped}" if stopped else "all steps passed")
        lines.append("put back: " + ("yes" if not problems else "NOT COMPLETELY"))
        lines += [f"  - {p}" for p in problems]
        if attempt.helper and attempt.helper.log:
            lines += ["", "== The admin helper", *attempt.helper.log]
        if attempt.helper and attempt.helper.kernel:
            lines += ["", "== Kernel, during the try", *counted(attempt.helper.kernel)]
        cage = cage_lines(attempt.cage_log)
        if cage:
            lines += ["", "== cage", *cage[-40:]]
    return scrub("\n".join(lines), private_words())


def hand_over(text):
    path = pathlib.Path.home() / "xeneon-edge-probe.txt"
    path.write_text(text + "\n")
    say("\n" + "-" * 72 + f"\n{text}\n" + "-" * 72)
    say(f"\nSaved as ~/{path.name}. Nothing was sent. Read it, and if you are happy with what is in\n"
        f"it, paste it into an issue: {REPORT_URL}")


def live_try(f):
    reasons = blockers(f)
    if reasons:
        hand_over(report(f))
        say("\nThe live try cannot run here:")
        for reason in reasons:
            say(f"  - {reason}")
        return 1
    if not sys.stdin.isatty():
        say("The live try asks questions, so run it in a terminal.")
        return 2
    say(f"""\
This tries device mode on the Xeneon Edge ({f['edges'][0]['name']}, {f['edges'][0]['driver']}) for about two minutes:
the Edge goes dark, shows a test picture, and then everything goes back as it
was. Your other screens are left alone. Nothing is installed.

It asks the graphics driver for something unusual, so please save your work.
Should the screen freeze, wait five minutes: it goes back by itself. If it does
not, restart the computer, which clears everything.
""")
    if ask("Type yes to start: ", 300).lower() != "yes":
        say("Nothing was done.")
        return 0
    say("\nsudo may ask for your password now.")
    if subprocess.run(["sudo", "-v"], check=False).returncode:
        say("sudo did not go through. Nothing was done.")
        return 1
    attempt, stopped, problems = Try(f), "", []
    folder = pathlib.Path(tempfile.mkdtemp(prefix="edge-probe-", dir=os.environ.get("XDG_RUNTIME_DIR")))
    say()
    try:
        attempt.run(folder)
    except Stop as e:
        stopped = str(e)
    except KeyboardInterrupt:
        stopped = "Ctrl+C"
    except Exception as e:
        stopped = f"{type(e).__name__}: {e}"
    finally:
        # A second Ctrl+C must not cut this short.
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        problems = attempt.back()
        shutil.rmtree(folder, ignore_errors=True)
    hand_over(report(f, attempt, problems, stopped))
    if problems:
        say("\nNot everything went back by itself: " + "; ".join(problems))
    else:
        say("\nEverything is back as it was.")
    return 0 if not stopped and not problems else 1


def main(argv):
    args = argv[1:]
    if args[:1] == ["_helper"] and len(args) == 4 and os.geteuid() == 0:
        helper(args[1], args[2], int(args[3]))
        return 0
    if os.geteuid() == 0:
        say("Run this as yourself, not with sudo.")
        return 2
    if not args:
        f = facts()
        hand_over(report(f))
        if not blockers(f):
            say("\nThis computer looks ready for the live try: ./edge_probe.py try")
        return 0
    if args == ["try"]:
        return live_try(facts())
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
