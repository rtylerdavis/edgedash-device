#!/usr/bin/python3 -I
"""Set up the Xeneon Edge as a device for Edge Dash, or take that back.

    ./edge_setup.py install [--dry-run] [--unsupported]
    ./edge_setup.py uninstall
    ./edge_setup.py check [--json]
    ./edge_setup.py status
    ./edge_setup.py update

check says whether device mode can work on this computer, and why not if it
cannot. It only reads, needs no password and opens no window, so another
program can call it; --json is for that (README.md, "For other programs").

update copies a newer checkout's launcher over the installed one and
restarts it, with no root part: after a git pull, for example.

install finds the Edge by its EDID, shows a code full screen on it and asks
for that code, so nothing changes until a person has seen which screen it
is. --dry-run stops after that and prints what install would do.
--unsupported skips the distribution, desktop and GPU checks, for testing
elsewhere.

On KDE and Hyprland the Edge is kept out of the desktop by an EDID override,
which a boot service puts in place before any login, with nothing on the
kernel command line or in the initramfs; install and uninstall switch the
Edge over at once. On GNOME 48 and later GNOME's own for-lease setting does
it, with no root part but the touch rule (edge_mutter.py).

Standard library only, and on GNOME PyGObject. See README.md.
"""

import json
import os
import pathlib
import secrets
import select
import shlex
import shutil
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
# -I leaves the script's own folder off the module path.
sys.path.insert(0, str(HERE))
import edge_hw  # noqa: E402
import edge_mutter  # noqa: E402
from edge_reasons import Reason  # noqa: E402

DATA = pathlib.Path(os.environ.get("XDG_DATA_HOME") or pathlib.Path.home() / ".local" / "share")
CONFIG = pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config")
TARGET = DATA / "edge-device"
UNIT_DIR = CONFIG / "systemd" / "user"
DROPIN = UNIT_DIR / "edge-kiosk.service.d" / "10-edge-device.conf"
LOCK_UNIT_NAME = "edge-lock-watch.service"
LOCK_UNIT = UNIT_DIR / LOCK_UNIT_NAME
KIOSK_UNIT = "edge-kiosk.service"

#: What install copies into TARGET; lease_shim.so is built there.
FILES = ("edge_device.py", "edge_hw.py", "edge_mutter.py", "edge_reasons.py",
         "edge_setup.py", "identify.py", "lease_shim.c", "root-setup.sh", "71-xeneon-edge-touch.rules",
         "72-xeneon-edge-hotplug.rules", "README.md")
DESKTOPS = {"kde": "KDE Plasma", "hyprland": "Hyprland", "gnome": "GNOME"}
#: Where the boot service has been tried, as desktop and GPU driver. Before
#: it, the override went on the kernel command line, which KDE and Hyprland
#: ran with on amdgpu, i915 and xe (testing/).
SERVICE_TRIED = {("kde", "amdgpu"), ("kde", "i915"), ("hyprland", "amdgpu"), ("hyprland", "xe")}
#: The service's copy of edge_hw.py (root-setup.sh's LIB).
SERVICE_HW = pathlib.Path("/usr/local/lib/xeneon-edge/edge_hw.py")
#: What older versions set up for the kernel command line, which install
#: replaces with the boot service (root-setup.sh's remove_old).
OLD_SETUP = (pathlib.Path("/usr/lib/firmware/edid") / edge_hw.FIRMWARE_NAME,
             pathlib.Path("/etc/dracut.conf.d/90-xeneon-edge-edid.conf"),
             pathlib.Path("/etc/mkinitcpio.conf.d/90-xeneon-edge-edid.conf"),
             pathlib.Path("/etc/limine-entry-tool.d/90-xeneon-edge.conf"))
#: Where older versions also wrote the kernel argument, through grubby.
OLD_CMDLINES = (pathlib.Path("/etc/kernel/cmdline"), pathlib.Path("/etc/default/grub"))
BOOT_ENTRIES = pathlib.Path("/boot/loader/entries")
#: Commands each desktop needs (gdbus for the lock watcher's signals).
COMMANDS = {"kde": ("cage", "gcc", "gdbus", "kwriteconfig6", "kreadconfig6", "sudo", "systemctl"),
            "hyprland": ("cage", "gcc", "gdbus", "sudo", "systemctl"),
            "gnome": ("cage", "gcc", "gdbus", "gnome-shell", "sudo", "systemctl"),
            None: ("cage", "gcc", "gdbus", "sudo", "systemctl")}
#: The packages that provide what device mode itself needs, by package
#: manager. "gi" is PyGObject, which GNOME's path imports. Desktop tools
#: (KDE's, GNOME's) are the system's, not installed here.
PACKAGES = {
    "dnf": {"cage": "cage", "gcc": "gcc", "gdbus": "glib2", "gi": "python3-gobject"},
    "apt": {"cage": "cage", "gcc": "build-essential", "gdbus": "libglib2.0-bin",
            "gi": "python3-gi"},
    "pacman": {"cage": "cage", "gcc": "gcc", "gdbus": "glib2", "gi": "python-gobject"},
}
PACKAGES["rpm-ostree"] = PACKAGES["dnf"]
INSTALL_COMMANDS = {
    "dnf": ["sudo", "dnf", "install", "-y"],
    "apt": ["sudo", "apt-get", "install", "-y"],
    "pacman": ["sudo", "pacman", "-S", "--needed", "--noconfirm"],
    "rpm-ostree": ["sudo", "rpm-ostree", "install"],
}
#: There since boot on image-based systems (Bazzite, Fedora Atomic), where
#: dnf cannot install and packages are layered with rpm-ostree.
OSTREE_BOOTED = pathlib.Path("/run/ostree-booted")
#: GNOME's for-lease setting came with GNOME 48.
GNOME_MIN = 48
MONITORS_XML = CONFIG / "monitors.xml"
#: How long GNOME's "keep these display settings?" may wait for an answer.
KEEP_SECONDS = 40
#: GPU drivers it has been tried with; nvidia is refused, others warned about.
DRIVERS_TRIED = {"amdgpu", "i915", "xe"}
#: The shape of what `check --json` prints. A new field or a new reason does
#: not change it; a field that goes away or means something else does.
CHECK_FORMAT = 1
#: How long the code window may take to appear.
IDENTIFY_START_SECONDS = 20
CODE_ATTEMPTS = 3


class SetupError(Exception):
    pass


def say(message=""):
    print(message, flush=True)


def run(cmd, check=True, **kwargs):
    return subprocess.run(cmd, check=check, text=True, **kwargs)


# -- what is there ---------------------------------------------------------------

def kiosk_unit_file():
    out = run(["systemctl", "--user", "show", "-P", "FragmentPath", KIOSK_UNIT],
              check=False, capture_output=True).stdout.strip()
    return pathlib.Path(out) if out and pathlib.Path(out).is_file() else None


def kiosk_exec(unit_text):
    """Edge Dash's own command for the kiosk, from its unit file.

    The installer fills it in (the system Python, or a virtualenv of its own),
    so it is read rather than assumed. systemd's prefixes (-, @, +, !, :)
    belong to the line, not to the command, and are dropped.
    """
    command = None
    for line in unit_text.splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and key.strip() == "ExecStart":
            command = value.strip() or None
    if not command:
        return None
    return command.lstrip("-@+!:")


def kiosk_python(command):
    """The Python the kiosk runs with, which has PySide6 for the code window."""
    try:
        first = shlex.split(command)[0]
    except (ValueError, IndexError):
        first = ""
    if os.path.basename(first).startswith("python"):
        return first
    return "/usr/bin/python3"


def desktop(current=None):
    """"kde", "gnome", "hyprland" or None, from XDG_CURRENT_DESKTOP
    (ubuntu:GNOME too)."""
    names = (current if current is not None
             else os.environ.get("XDG_CURRENT_DESKTOP", "")).upper().split(":")
    for name, kind in (("KDE", "kde"), ("GNOME", "gnome"), ("HYPRLAND", "hyprland")):
        if name in names:
            return kind
    return None


def old_setup(files=OLD_SETUP, cmdlines=OLD_CMDLINES, entries=BOOT_ENTRIES, which=shutil.which):
    """What an older version set up for the kernel command line: its files,
    and the argument where it wrote it (grubby's boot entries, where they
    can be read, /etc/kernel/cmdline and /etc/default/grub), the places
    root-setup.sh's remove_old looks. Not the running kernel's: that keeps
    it until the next boot, removed or not.

    Boot entries only with grubby, which older versions wrote them with: on
    rpm-ostree systems they are ostree's, one per deployment, and a by-hand
    setup's argument in an older deployment is not install's to remove."""
    found = [str(path) for path in files if path.exists()]
    cmdlines = list(cmdlines)
    if which("grubby"):
        cmdlines += sorted(pathlib.Path(entries).glob("*.conf"))
    for path in cmdlines:
        try:
            words = path.read_text().replace('"', " ").split()
        except OSError:
            continue
        found += [w for w in words if w.startswith("drm.edid_firmware=")
                  and w.endswith("/" + edge_hw.FIRMWARE_NAME) and w not in found]
    return found


def gnome_version(text):
    """The major version in `gnome-shell --version`, or None."""
    for word in text.split():
        major = word.split(".")[0]
        if major.isdigit():
            return int(major)
    return None


def package_manager(which=shutil.which, ostree=None):
    """"dnf", "apt", "pacman" or "rpm-ostree", whichever this system uses,
    or None."""
    if ostree is None:
        ostree = OSTREE_BOOTED.exists()
    if ostree:
        # Bazzite's dnf is a wrapper that refuses to install.
        return "rpm-ostree" if which("rpm-ostree") else None
    for name, command in (("dnf", "dnf"), ("apt", "apt-get"), ("pacman", "pacman")):
        if which(command):
            return name
    return None


def packages_for(missing, manager):
    """The packages that provide the missing items, and the items no package
    here provides."""
    known = PACKAGES.get(manager, {})
    packages = []
    for item in missing:
        if item in known and known[item] not in packages:
            packages.append(known[item])
    return packages, [item for item in missing if item not in known]


def install_command(manager, packages):
    return INSTALL_COMMANDS[manager] + packages


def offer_packages(packages, manager, dry_run):
    """Install the packages device mode needs, once the user agrees."""
    command = install_command(manager, packages)
    say(f"Device mode needs packages that are not installed: {', '.join(packages)}.")
    if manager == "rpm-ostree":
        # Layered packages arrive with the next boot, so this run cannot go on.
        if dry_run:
            say(f"install would stop and ask you to run: {' '.join(command)}, and reboot")
            return
        raise SetupError(f"On this image-based system, add them with:\n  {' '.join(command)}\n"
                         "then reboot and run this again.")
    if dry_run:
        say(f"install would offer to run: {' '.join(command)}")
        return
    say(f"  {' '.join(command)}")
    try:
        answer = input("Install them now? [y/N] ").strip().lower()
    except EOFError:
        answer = ""
    if answer not in ("y", "yes"):
        raise SetupError(f"Install them yourself with: {' '.join(command)}\n"
                         "then run this again.")
    try:
        run(command)
    except subprocess.CalledProcessError as e:
        hint = " Running sudo apt update first may help." if manager == "apt" else ""
        raise SetupError(f"Installing the packages failed (exit {e.returncode}).{hint}") from e


def preflight(unsupported):
    """Reasons that stop the install, ones that do not, the desktop ("kde",
    "gnome", "hyprland", or None with --unsupported), and the packages to
    offer."""
    errors, warnings = [], []
    if os.geteuid() == 0:
        errors.append(Reason("root"))
    if os.environ.get("XDG_SESSION_TYPE") != "wayland":
        errors.append(Reason("no-wayland"))
    kind = desktop()
    if kind is None:
        (warnings if unsupported else errors).append(Reason("desktop-untried"))
    missing = [c for c in COMMANDS[kind] if shutil.which(c) is None]
    if kind != "gnome" and not pathlib.Path(edge_hw.EDID_PARAM).exists():
        errors.append(Reason("kernel-no-override"))
    if kind != "gnome" and not pathlib.Path("/run/systemd/system").is_dir():
        errors.append(Reason("no-systemd"))
    if kind == "gnome" and "gnome-shell" not in missing:
        version = gnome_version(run(["gnome-shell", "--version"], check=False,
                                    capture_output=True).stdout)
        if version is None or version < GNOME_MIN:
            errors.append(Reason("gnome-too-old", needed=GNOME_MIN))
    if kind == "gnome" and run(["/usr/bin/python3", "-c", "import gi"], check=False,
                               capture_output=True).returncode != 0:
        missing.append("gi")
    manager = package_manager()
    packages, others = packages_for(missing, manager)
    if others:
        names = ["PyGObject" if item == "gi" else item for item in others]
        errors.append(Reason("missing-commands", names=", ".join(names)))
    if kiosk_unit_file() is None:
        errors.append(Reason("no-edge-dash", unit=KIOSK_UNIT))
    return errors, warnings, kind, (packages, manager)


def find_edge(connectors, active):
    """The Edge's connector, and whether our override is already on it."""
    edges = [c for c in connectors if c["connected"] and c["edge"]]
    if not edges:
        shown = ", ".join(c["name"] + (f" ({c['model']})" if c["model"] else "")
                          for c in connectors if c["connected"])
        raise SetupError(Reason("no-edge", shown=shown) if shown else Reason("no-display"))
    if len(edges) > 1:
        raise SetupError(Reason("several-edges"))
    edge = edges[0]
    return edge, bool(edge["nondesktop"] and active == edge["name"])


def graphics(kind, driver, unsupported):
    """Reasons about the GPU the Edge is on: ones that stop the install, and
    ones that do not."""
    errors, warnings = [], []
    if driver == "nvidia" and not unsupported:
        errors.append(Reason("nvidia"))
    elif driver not in DRIVERS_TRIED:
        warnings.append(Reason("driver-untried", driver=driver))
    if not errors and kind != "gnome" and (kind, driver) not in SERVICE_TRIED:
        warnings.append(Reason("service-untried", tried=", ".join(
            f"{DESKTOPS[k]} ({d})" for k, d in sorted(SERVICE_TRIED))))
    return errors, warnings


# -- the confirmation ----------------------------------------------------------------

class Lines:
    """Whole lines from a file descriptor, without the read-ahead that hides
    lines from select()."""

    def __init__(self, fd):
        self.fd, self.pending, self.closed = fd, b"", False

    def read(self):
        chunk = os.read(self.fd, 4096)
        if not chunk:
            self.closed = True
        self.pending += chunk
        *lines, self.pending = self.pending.split(b"\n")
        return [line.decode(errors="replace").strip() for line in lines]


def confirm(connector, python):
    """Show a code on `connector` and have the person type it."""
    code = str(secrets.randbelow(900) + 100)
    cmd = [python, "-I", str(HERE / "identify.py"), "--connector", connector, "--code", code]
    # Not a child of this terminal: Hyprland with window swallowing (CachyOS's
    # default) hides the terminal a new window comes from, and with it this
    # prompt. setsid -f leaves the window to whoever adopts orphans. It is
    # ended by closing its input, not as a child.
    setsid = shutil.which("setsid")
    if setsid:
        cmd = [setsid, "-f", *cmd]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL)
    window = Lines(proc.stdout.fileno())
    try:
        shown = False
        while not shown:
            ready, _, _ = select.select([proc.stdout], [], [], IDENTIFY_START_SECONDS)
            if not ready:
                raise SetupError("The code window did not appear.")
            for line in window.read():
                if line.startswith("shown "):
                    shown = True
                elif line == "missing":
                    raise SetupError(f"The desktop has no screen called {connector}, so the "
                                     "code cannot be shown on it.")
                elif line.startswith("elsewhere "):
                    raise SetupError(f"The code window landed on {line.split()[1]} instead of "
                                     f"{connector}; stopping rather than risk the wrong screen.")
            if window.closed and not shown:
                raise SetupError(f"The code window could not start ({python} needs PySide6).")

        say(f"A code is now showing full screen on {connector}.")
        say("Look at your Xeneon Edge and type the code you see there, then Enter.")
        say("If the code window took the keyboard, as it does on some desktops, type it there "
            "instead; either works.")
        say("If the code is on another screen, or on none, just press Enter to cancel.")
        stdin = Lines(sys.stdin.fileno())
        attempts = 0
        while attempts < CODE_ATTEMPTS:
            ready, _, _ = select.select([sys.stdin, proc.stdout], [], [])
            answers = []
            if sys.stdin in ready:
                answers += stdin.read()
                if stdin.closed:
                    return False
            if proc.stdout in ready:
                for line in window.read():
                    if line == "cancelled":
                        return False
                    if line.startswith("typed "):
                        answers.append(line.split()[1])
                if window.closed:
                    return False
            for answer in answers:
                if answer in ("", "q"):
                    return False
                if answer == code:
                    return True
                attempts += 1
                if attempts < CODE_ATTEMPTS:
                    say("That is not the code on the screen. Try again, or Enter to cancel.")
        return False
    finally:
        try:
            proc.stdin.close()
        except OSError:
            pass
        # Gone once its output closes; a few seconds at most.
        deadline = time.monotonic() + 5
        while not window.closed and time.monotonic() < deadline:
            ready, _, _ = select.select([proc.stdout], [], [], deadline - time.monotonic())
            if not ready:
                break
            window.read()
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        # Hyprland takes full screen from the kiosk on the Edge for the code
        # window and does not give it back (testing/REPORT-omarchy.md); restarted, it
        # places itself again. Not before the code is answered: a kiosk that
        # took full screen back would cover the code.
        run(["systemctl", "--user", "try-restart", KIOSK_UNIT], check=False,
            capture_output=True)


# -- what install writes -----------------------------------------------------------------

def systemd_quote(path):
    text = str(path)
    return f'"{text}"' if any(ch in text for ch in ' "\\\'') else text


def dropin_text(connector, command, target=TARGET, method="edid"):
    launcher = systemd_quote(target / "edge_device.py")
    how = ("GNOME's for-lease setting" if method == "mutter" else "the EDID override")
    return f"""\
# Written by edge_setup.py: run the Edge Dash kiosk on the Xeneon Edge as a
# device, on a DRM lease inside cage. If the Edge turns up as an ordinary
# monitor ({how} not active), the launcher runs the original command.
# Undo with: {target / 'edge_setup.py'} uninstall
[Unit]
# While the Edge is unplugged the launcher waits rather than exiting, but a
# revoked lease exits non-zero; restart without ever giving up.
StartLimitIntervalSec=0

[Service]
Environment=EDGE_CONNECTOR={connector}
""" + (f"Environment=EDGE_METHOD={method}\n" if method != "edid" else "") + f"""\
ExecStart=
ExecStart=/usr/bin/python3 -I {launcher} kiosk -- {command}
"""


def dropin_settings(text):
    """The Environment= settings in a drop-in written by dropin_text()."""
    settings = {}
    for line in text.splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and key == "Environment":
            name, sep, val = value.partition("=")
            if sep:
                settings[name] = val
    return settings


def installed_method():
    """"mutter" or "edid" for what install set up, None if nothing."""
    try:
        return dropin_settings(DROPIN.read_text()).get("EDGE_METHOD", "edid")
    except OSError:
        return None


def lock_unit_text(target=TARGET):
    return f"""\
[Unit]
Description=The Xeneon Edge while the session is locked (edge-device)
# On a DRM lease the Edge is outside the desktop, so the lock screen does not
# cover it. Stopping the kiosk releases the lease and the Edge goes dark.
Documentation=file://{target / 'README.md'}
After=graphical-session.target
PartOf=graphical-session.target

[Service]
Type=simple
Environment=PYTHONUNBUFFERED=1
ExecStart=/usr/bin/python3 -I {systemd_quote(target / 'edge_device.py')} lock-watch
Restart=on-failure
RestartSec=3
# Nothing says when the session locks (edge_device.NO_LOCK_SOURCE); restarting
# would not change that. The unit stays failed, with the reason in its log.
RestartPreventExitStatus=3

[Install]
WantedBy=graphical-session.target
"""


def touch_group(device):
    return ["--file", "kcminputrc", "--group", "Libinput", "--group", str(device["vendor"]),
            "--group", str(device["product"]), "--group", device["name"]]


def kde_touch_switched_off(device):
    """Whether kcminputrc has KDE's use of this touchscreen switched off."""
    if shutil.which("kreadconfig6") is None:
        return False
    return run(["kreadconfig6", *touch_group(device), "--key", "Enabled"],
               check=False, capture_output=True).stdout.strip() == "false"


def clear_kde_touch_switch_off(device):
    """Undo the switch-off older versions wrote; nothing else in kcminputrc."""
    if kde_touch_switched_off(device):
        run(["kwriteconfig6", *touch_group(device), "--key", "Enabled", "--delete"],
            check=False)


def gnome_for_lease(connector):
    """Whether GNOME has connector set for lease; SetupError if it cannot say."""
    try:
        return edge_mutter.is_for_lease(edge_mutter.current_state(), connector) is True
    except edge_mutter.MutterError as e:
        raise SetupError(f"Cannot ask GNOME about its displays: {e}") from e


def gnome_saved_for_lease(connector, state):
    """Whether monitors.xml keeps connector for lease for the monitors GNOME
    has now. Saving a change in GNOME Settings drops it, and the launcher's
    restore is not saved."""
    try:
        text = MONITORS_XML.read_text()
    except OSError:
        return False
    return edge_mutter.saved_for_lease(text, connector, [m[0][0] for m in state[1]])


def gnome_edge_for_lease():
    """The connector GNOME has the Edge set for lease on now, or None. Not
    always the drop-in's: GNOME keeps the setting per set of monitors."""
    try:
        state = edge_mutter.current_state()
    except edge_mutter.MutterError as e:
        raise SetupError(f"Cannot ask GNOME about its displays: {e}") from e
    return next((spec[0] for spec in edge_mutter.for_lease_specs(state)
                 if "XENEON EDGE" in spec[2]), None)


def gnome_saved_for_lease_elsewhere(connector=None):
    """The connectors other than connector that monitors.xml keeps the Edge
    for lease on, for other sets of monitors."""
    try:
        text = MONITORS_XML.read_text()
    except OSError:
        return []
    return [n for n in edge_mutter.saved_for_lease_anywhere(text) if n != connector]


def keep_gnome_setting(connector, on, wait=KEEP_SECONDS):
    """Set connector for lease (on) or back in the layout, saved, and wait for
    the user to keep it in GNOME's prompt.

    GNOME asks whether to keep display settings that are saved, and puts
    them back by itself if nobody answers. Kept, it writes monitors.xml.
    """
    before = MONITORS_XML.stat().st_mtime if MONITORS_XML.exists() else 0
    try:
        edge_mutter.set_for_lease(connector, on, persistent=True)
    except edge_mutter.MutterError as e:
        raise SetupError(f"GNOME did not take the display settings: {e}") from e
    say("GNOME now asks whether to keep the display settings: choose Keep Changes.")
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        time.sleep(0.5)
        if gnome_for_lease(connector) != on:
            raise SetupError("GNOME put the display settings back, so Keep Changes was not "
                             "chosen. Run this again and choose Keep Changes.")
        if MONITORS_XML.exists() and MONITORS_XML.stat().st_mtime > before:
            return
    try:
        saved = gnome_saved_for_lease(connector, edge_mutter.current_state())
    except edge_mutter.MutterError:
        saved = True        # cannot tell; the note below says what to check
    if on and not saved:
        # Set for lease before, unsaved: GNOME's undo looks like nothing.
        raise SetupError("GNOME did not save the display settings, so Keep Changes was not "
                         "chosen. Run this again and choose Keep Changes.")
    # No new monitors.xml, but the setting has outlived GNOME's prompt.
    say(f"note: {MONITORS_XML} did not change; check that the Edge stays as it is "
        "after you log in again.")


def sudo_first():
    """sudo's password now, before anything changes, so a cancelled prompt
    leaves everything as it was (and the Edge not dark half way)."""
    say("sudo may ask for your password now, before anything changes or shows.")
    if run(["sudo", "-v"], check=False).returncode != 0:
        raise SetupError("sudo did not go through. Nothing was changed.")


def install(dry_run, unsupported):
    errors, warnings, kind, (packages, manager) = preflight(unsupported)
    for warning in warnings:
        say(f"warning: {warning}")
    if errors:
        raise SetupError("\n".join(map(str, errors)))
    if packages:
        offer_packages(packages, manager, dry_run)
        if not dry_run:
            errors, _, kind, (packages, manager) = preflight(unsupported)
            if errors or packages:
                raise SetupError("\n".join(map(str, errors)) or "The packages are still missing: "
                                 + ", ".join(packages))
    gnome = kind == "gnome"

    edge, already = find_edge(edge_hw.connectors(), edge_hw.active_override())
    connector, driver = edge["name"], edge["driver"]
    kept_out = already      # a device now, so confirmed at an earlier install
    if gnome:
        try:
            kept_out = gnome_for_lease(connector)
            # Set for lease now is not enough: the launcher sets it again
            # unsaved after GNOME Settings dropped it, and then it is saved again.
            already = kept_out and gnome_saved_for_lease(connector, edge_mutter.current_state())
        except SetupError:
            if not dry_run:
                raise
            kept_out = already = False      # PyGObject still to be installed
    errors, warnings = graphics(kind, driver, unsupported)
    if errors:
        raise SetupError("\n".join(map(str, errors)))
    for warning in warnings:
        say(f"note: {warning}")
    if warnings:
        say("If the Edge is not a device after this, or after the next boot, an issue with "
            "`./edge_setup.py status` is welcome.")
    old = [] if gnome else old_setup()

    command = kiosk_exec(kiosk_unit_file().read_text())
    if not command:
        raise SetupError(f"Could not read the kiosk's command from {kiosk_unit_file()}.")
    touch = edge_hw.touch_devices()

    if not dry_run:
        # Before the code window too: on Hyprland it takes the keyboard and
        # the pointer, so a password prompt after it would mean fetching
        # the pointer back from the Edge first (Omarchy, boot-service round).
        # GNOME gives it the keyboard as well.
        sudo_first()
    if already:
        say(f"The Edge on {connector} is already set up as a device; this updates the files.")
    elif kept_out:
        # Leased, it is no desktop screen to show the code on.
        say(f"The Edge on {connector} is set for lease, but GNOME's saved display settings "
            "no longer keep it so; this saves it again and updates the files.")
    else:
        say(f"Found a Xeneon Edge on {connector} ({driver}).")
        if not confirm(connector, kiosk_python(command)):
            raise SetupError("Cancelled. Nothing was changed.")
        say("Confirmed.")

    plan = [
        f"copy the files to {TARGET} and build lease_shim.so there",
        f"write {DROPIN}, so {KIOSK_UNIT} runs on the Edge (connector {connector})",
        f"write and enable {LOCK_UNIT}" + (", and start it" if gnome else ""),
    ]
    if gnome:
        plan += ["with sudo: root-setup.sh touch-install (the touch udev rule)"]
        if not already:
            plan += [f"set {connector} for lease in GNOME's display settings, saved "
                     "(GNOME asks whether to keep them)"]
        plan += [f"restart {KIOSK_UNIT}"]
    else:
        if kind == "kde":
            plan += ["switch KDE's use of the touchscreen back on, if an older version "
                     "switched it off"]
        plan += [f"with sudo: root-setup.sh install {connector}: the EDID override in "
                 f"{edge_hw.OVERRIDE}, the boot service that puts it in place before any login "
                 "(xeneon-edge-device.service), and the touch and hotplug udev rules"
                 + ("" if already else "; the Edge then switches over at once")]
        if old:
            plan += ["with sudo: remove what an older version set up for the kernel command line "
                     f"({', '.join(old)}), and rebuild the boot images without it"]
        plan += [f"restart {KIOSK_UNIT} and {LOCK_UNIT_NAME}"]
    if dry_run:
        say("Dry run; install would:")
        for step in plan:
            say(f"  - {step}")
        return 0

    copy_files()

    DROPIN.parent.mkdir(parents=True, exist_ok=True)
    DROPIN.write_text(dropin_text(connector, command, method="mutter" if gnome else "edid"))
    LOCK_UNIT.write_text(lock_unit_text())
    run(["systemctl", "--user", "daemon-reload"])
    run(["systemctl", "--user", "enable", LOCK_UNIT_NAME])
    run(["systemctl", "--user", "try-restart", LOCK_UNIT_NAME], check=False)

    if gnome:
        say("Now the touch rule, with sudo.")
        run(["sudo", "bash", str(TARGET / "root-setup.sh"), "touch-install"])
        if not already:
            keep_gnome_setting(connector, True)
        run(["systemctl", "--user", "restart", KIOSK_UNIT])
        # With no reboot to come, the lock watcher would otherwise wait for
        # the next login.
        run(["systemctl", "--user", "restart", LOCK_UNIT_NAME])
        say()
        say(f"Done. GNOME keeps {connector} out of the desktop and the dashboard runs on it; "
            "no reboot needed.")
        return 0

    # Older versions switched KDE's use of the touchscreen off, so touches
    # would not reach the desktop while cage ran. The shim's grab does that
    # now, and with KDE's use left on, touch also works when the Edge falls
    # back to being an ordinary monitor.
    if kind == "kde":
        for device in touch:
            clear_kde_touch_switch_off(device)

    say("Now the root part, with sudo.")
    run(["sudo", "bash", str(TARGET / "root-setup.sh"), "install", connector])
    run(["systemctl", "--user", "restart", KIOSK_UNIT])
    # With no reboot to come, the lock watcher would otherwise wait for the
    # next login.
    run(["systemctl", "--user", "restart", LOCK_UNIT_NAME])

    say()
    now = next((c for c in edge_hw.connectors() if c["name"] == connector), None)
    if now is not None and now["nondesktop"]:
        say("Updated." if already else
            "Done. The Edge is a device now, with the dashboard on it; no reboot needed.")
    else:
        say("Done, but the Edge did not switch over now (see above). It does at the next "
            "boot, or when you replug it.")
    return 0


def uninstall():
    method = installed_method()
    settings = dropin_settings(DROPIN.read_text()) if method else {}
    connector = settings.get("EDGE_CONNECTOR")
    sudo_first()
    run(["systemctl", "--user", "disable", "--now", LOCK_UNIT_NAME], check=False,
        capture_output=True)
    # The lease goes back before the Edge is taken into the desktop again
    # (on GNOME at 100%).
    run(["systemctl", "--user", "stop", KIOSK_UNIT], check=False)
    try:
        if method == "mutter":
            leased = gnome_edge_for_lease()
            if leased:
                keep_gnome_setting(leased, False)
        for path in (LOCK_UNIT, DROPIN):
            path.unlink(missing_ok=True)
        try:
            DROPIN.parent.rmdir()
        except OSError:
            pass
        run(["systemctl", "--user", "daemon-reload"])

        if method == "mutter":
            say("Now the touch rule, with sudo.")
            run(["sudo", "bash", str(HERE / "root-setup.sh"), "touch-uninstall"])
        else:
            for device in edge_hw.touch_devices():
                clear_kde_touch_switch_off(device)
            say("Now the root part, with sudo.")
            run(["sudo", "bash", str(HERE / "root-setup.sh"), "uninstall"])
    finally:
        # As a window again, or, if this stopped half way (GNOME's Keep
        # Changes declined), as it was: on the lease, which needs the lock
        # watcher, as no lock screen covers it.
        if LOCK_UNIT.exists():
            run(["systemctl", "--user", "enable", "--now", LOCK_UNIT_NAME], check=False,
                capture_output=True)
        run(["systemctl", "--user", "start", KIOSK_UNIT], check=False)

    for name in (*FILES, "lease_shim.so"):
        (TARGET / name).unlink(missing_ok=True)
    shutil.rmtree(TARGET / "__pycache__", ignore_errors=True)
    try:
        TARGET.rmdir()
    except OSError:
        pass
    say()
    if method == "mutter":
        say("Removed. The Edge is an ordinary monitor again.")
        elsewhere = gnome_saved_for_lease_elsewhere()
        if elsewhere:
            say(f"GNOME still keeps the Edge for lease on {', '.join(elsewhere)}, from "
                "another port or set of monitors, so plugged in that way it stays dark. "
                "Plug it in that way and switch it on in Settings > Displays, which saves "
                "it as an ordinary monitor.")
    elif any(c["connected"] and c["edge"] and c["nondesktop"] for c in edge_hw.connectors()):
        say("Removed, but the Edge is still a device until you replug it or reboot.")
    else:
        say("Removed. The Edge is an ordinary monitor again.")
    return 0


def status():
    def state(*args):
        return run(["systemctl", "--user", *args], check=False, capture_output=True).stdout.strip()

    method = installed_method()
    connector = dropin_settings(DROPIN.read_text()).get("EDGE_CONNECTOR") if method else None
    active = edge_hw.active_override()
    say(f"method:                {method or 'not installed'}"
        + {"mutter": " (GNOME's for-lease setting)", "edid": " (EDID override)"}.get(method, ""))
    say(f"files in {TARGET}:     "
        + ("yes" if all((TARGET / n).exists() for n in FILES) else "no")
        + (", shim built" if (TARGET / "lease_shim.so").exists() else ", no shim"))
    say(f"kiosk drop-in:         {'yes' if DROPIN.exists() else 'no'}")
    say(f"lock watcher:          {state('is-enabled', LOCK_UNIT_NAME) or 'not installed'}, "
        f"{state('is-active', LOCK_UNIT_NAME)}")
    say(f"kiosk:                 {state('is-active', KIOSK_UNIT)}")
    for device in edge_hw.touch_devices():
        if kde_touch_switched_off(device):
            say(f"KDE touch ({device['name']}): switched off by an older version; "
                "install switches it back on")
    try:
        gnome_state = edge_mutter.current_state() if method == "mutter" else None
    except edge_mutter.MutterError as e:
        say(f"cannot ask GNOME: {e}")
        gnome_state = None
    for c in edge_hw.connectors():
        if c["connected"]:
            for_lease = (edge_mutter.is_for_lease(gnome_state, c["name"])
                         if gnome_state else None)
            say(f"{c['name']:<22} {c['model'] or '(no model name in its EDID)'}"
                + (", non-desktop" if c["nondesktop"] else "")
                + (", override active" if c["name"] == active else "")
                + (", set for lease in GNOME" if for_lease else ""))
            if c["edge"] and connector and c["name"] != connector:
                how = ("" if method == "mutter" or c["nondesktop"] else
                       "the boot service moves the override there at the next boot, "
                       "and ")
                say(f"  device mode is set up for {connector}, and the Edge is on "
                    f"{c['name']}: the launcher leases it there if it is offered, and "
                    f"otherwise shows the dashboard as a window; {how}./edge_setup.py "
                    f"install moves device mode to {c['name']}")
            if gnome_state and c["edge"]:
                if edge_mutter.switched_off(gnome_state, c["name"]):
                    say(f"  GNOME has {c['name']} switched off, not set for lease (saving a "
                        "change in Settings > Displays does that); the launcher sets it "
                        "for lease again")
                if for_lease is not None and not gnome_saved_for_lease(c["name"], gnome_state):
                    say(f"  {MONITORS_XML} does not keep {c['name']} for lease, so it is "
                        "lost at the next login until the launcher sets it again; "
                        "./edge_setup.py install saves it")
    # An Edge plugged in on one of them has its own line above.
    here = {c["name"] for c in edge_hw.connectors() if c["connected"] and c["edge"]}
    elsewhere = ([n for n in gnome_saved_for_lease_elsewhere(connector) if n not in here]
                 if gnome_state else [])
    if elsewhere:
        say(f"{MONITORS_XML} also keeps the Edge for lease on {', '.join(elsewhere)}, from "
            "another port or set of monitors; the launcher leases it there too")
    part = ["bash", str(HERE / "root-setup.sh"), "touch-status" if method == "mutter" else "status"]
    if not sys.stdin.isatty() and run(["sudo", "-n", "true"], check=False,
                                      capture_output=True).returncode != 0:
        say("Root part: sudo needs a terminal to ask for the password. In one, run:")
        say("  sudo " + " ".join(shlex.quote(a) for a in part))
        return 0
    say("Root part (sudo asks for your password):")
    return run(["sudo", *part], check=False).returncode


def look():
    """What `check --json` prints: whether device mode can work here, the
    reasons if not, what is untried, and what the install would add."""
    errors, warnings, kind, (packages, manager) = preflight(False)
    edge = None
    try:
        edge, _ = find_edge(edge_hw.connectors(), edge_hw.active_override())
    except SetupError as e:
        errors.append(e.args[0])
    # The desktop's own reason says enough when it is an untried one.
    if edge and kind:
        for found, more in zip((errors, warnings), graphics(kind, edge["driver"], False)):
            found += more
    return {
        "format": CHECK_FORMAT,
        "possible": not errors,
        "installed": installed_method() is not None,
        "reasons": [reason.as_dict() for reason in errors],
        "notes": [reason.as_dict() for reason in warnings],
        "packages": {"names": packages,
                     "command": install_command(manager, packages) if packages else [],
                     "restart": bool(packages) and manager == "rpm-ostree"},
        "desktop": kind,
        "connector": edge["name"] if edge else None,
        "driver": edge["driver"] if edge else None,
    }


def check(as_json):
    """Exit 0 whenever there is an answer, whichever it is."""
    found = look()
    if as_json:
        say(json.dumps(found, indent=2, ensure_ascii=False))
        return 0
    if found["possible"]:
        say(f"Device mode can work on this computer (the Edge on {found['connector']}, "
            f"{found['driver']}, with {DESKTOPS[found['desktop']]}).")
    else:
        say("Device mode cannot work on this computer as it is:")
    for reason in found["reasons"]:
        say(f"  - {reason['text']['en']}")
    for note in found["notes"]:
        say(f"note: {note['text']['en']}")
    if found["packages"]["names"]:
        say(f"The install would add: {', '.join(found['packages']['names'])}"
            + (", which needs a restart first." if found["packages"]["restart"] else "."))
    say(f"Device mode is {'' if found['installed'] else 'not '}installed.")
    return 0


def copy_files():
    """This checkout's files into TARGET, and the shim built there."""
    TARGET.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        shutil.copy2(HERE / name, TARGET / name)
    run(["gcc", "-shared", "-fPIC", "-O2", "-Wall", "-o", str(TARGET / "lease_shim.so"),
         str(TARGET / "lease_shim.c"), "-ldl"])


def update():
    """A newer checkout's files over the installed ones, and the kiosk and lock
    watcher restarted on them. The drop-in and the root part stay as they are."""
    if not DROPIN.exists() or not (TARGET / "edge_device.py").exists():
        raise SetupError("Device mode is not installed here; run install.")
    if HERE.resolve() == TARGET.resolve():
        raise SetupError(f"Run update from a checkout, not from {TARGET}.")
    copy_files()
    LOCK_UNIT.write_text(lock_unit_text())
    run(["systemctl", "--user", "daemon-reload"])
    run(["systemctl", "--user", "restart", KIOSK_UNIT])
    run(["systemctl", "--user", "try-restart", LOCK_UNIT_NAME], check=False)
    say(f"Updated {TARGET} from {HERE} and restarted the kiosk. The root part (boot "
        "service, udev rules) is as it was; if root-setup.sh or the rules changed, run "
        "install again.")
    if installed_method() == "edid" and SERVICE_HW.exists() \
            and SERVICE_HW.read_bytes() != (TARGET / "edge_hw.py").read_bytes():
        say(f"The boot service's copy of edge_hw.py ({SERVICE_HW}) is older: run install "
            "again to update it.")
    return 0


def main(argv):
    args = argv[1:]
    try:
        if args[:1] == ["install"] and set(args[1:]) <= {"--dry-run", "--unsupported"}:
            return install("--dry-run" in args, "--unsupported" in args)
        if args == ["uninstall"]:
            return uninstall()
        if args[:1] == ["check"] and args[1:] in ([], ["--json"]):
            return check("--json" in args)
        if args == ["status"]:
            return status()
        if args == ["update"]:
            return update()
    except SetupError as e:
        say(str(e))
        return 1
    except subprocess.CalledProcessError as e:
        say(f"failed: {' '.join(map(str, e.cmd))} (exit {e.returncode})")
        return 1
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
