# edgedash-device

Run [Edge Dash](https://github.com/LabRaTox/EdgeDisplayWidgets) on the
Corsair Xeneon Edge as a device of its own, instead of as a monitor in your
desktop.

As a monitor, the Edge is part of the desktop: the cursor wanders onto it,
windows can open there, it sits in the screen layout, and its touchscreen
moves the desktop pointer. As a device, the desktop leaves it alone, the way
it leaves a VR headset alone. Only the dashboard runs on it, and touches go
straight to the dashboard.

![A locked PC, with the Xeneon Edge below the main monitor showing a lock screen of its own: the time, and the weather with its forecast](docs/images/lock-screen.jpg)

*The PC is locked, and the Edge shows a lock screen of its own. That lock
screen is a branch of Edge Dash, not in its releases yet.*

This is a companion to Edge Dash, not part of it, and not affiliated with
Corsair. Xeneon is a trademark of Corsair.

## Why

- **Touch stays on the Edge.** As a monitor, a tap gives the dashboard the
  keyboard focus, so it takes it from the window you are typing in, and on
  some desktops the tap lands on another screen. As a device, touch goes to
  the dashboard alone.
- **Nothing else ends up on it:** no pointer, no stray windows, no
  workspaces.
- **The desktop leaves its picture alone.** GNOME and Hyprland scaled the
  Edge to 125 % and 160 % by themselves, and a suspend moved the dashboard to
  another screen. As a device it is always 2560x720 at 100 %.
- **It can stay useful while the PC is locked.** The desktop's lock screen
  does not cover it, so the dashboard can show a lock screen of its own. By
  default the Edge goes dark instead.
- **The desktop behaves as if it were not there:** the screen layout and the
  display settings show only your real monitors.

What it costs: the desktop can no longer take screenshots of the Edge. A
[command](#screenshots) does it instead, and as an Edge Dash quick action
it is one tap. On KDE a suspend takes about 5 s longer.

## Support

**A preview.** It is in daily use on one machine and has been tested on the
setups below, each with a real Edge. Expect rough edges on anything else.

| Setup | Graphics | Comes up by itself | Switches live | Touch | Lock | Suspend | Replug | Notes | Report |
|---|---|:-:|:-:|:-:|:-:|:-:|:-:|---|---|
| **Fedora 45**, KDE Plasma 6.8 | AMD | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | [KDE](docs/setups.md#kde-plasma), [Fedora](docs/setups.md#fedora) | [report](testing/REPORT-fedora-desktop-boot-service.md) |
| **Fedora 45**, Hyprland 0.57 | AMD | ✅ | ² | ✅ | ² | ² | ² | [Hyprland](docs/setups.md#hyprland), [Fedora](docs/setups.md#fedora) | [report](testing/REPORT-fedora-hyprland.md) |
| **Bazzite 45**, KDE Plasma 6.8 | AMD | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | [KDE](docs/setups.md#kde-plasma), [Bazzite](docs/setups.md#bazzite) | [report](testing/REPORT-bazzite-2.md) |
| **CachyOS**, KDE Plasma 6.8 | Intel | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | [KDE](docs/setups.md#kde-plasma), [CachyOS](docs/setups.md#cachyos) | [report](testing/REPORT-cachyos-boot-service.md) |
| **CachyOS**, KDE Plasma 6.8 | AMD | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | [KDE](docs/setups.md#kde-plasma), [CachyOS](docs/setups.md#cachyos) | [Heiko's](https://github.com/LabRaTox/EdgeDisplayWidgets/issues/14#issuecomment-7921233101) |
| **CachyOS**, KDE Plasma 6.8 | **NVIDIA** | ✅ | ✅ | ✅ | ✅ | ✅ | ² | [NVIDIA](docs/setups.md#nvidia), [KDE](docs/setups.md#kde-plasma) | [Heiko's](https://github.com/LabRaTox/EdgeDisplayWidgets/issues/14#issuecomment-7921233101) |
| **CachyOS**, Hyprland 0.57 | AMD | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | [Hyprland](docs/setups.md#hyprland), [CachyOS](docs/setups.md#cachyos) | [report](testing/REPORT-cachyos-desktop.md) |
| **CachyOS**, Hyprland 0.57 | Intel | ✅ ¹ | ¹ | ✅ | ✅ | ✅ | ✅ | [Hyprland](docs/setups.md#hyprland), [CachyOS](docs/setups.md#cachyos) | [report](testing/REPORT-cachyos-hyprland.md) |
| **Omarchy 4.6**, Hyprland 0.57 | Intel | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | [Hyprland](docs/setups.md#hyprland), [Omarchy](docs/setups.md#omarchy) | [report](testing/REPORT-omarchy-boot-service.md) |
| **Ubuntu 26.04**, GNOME 50 | Intel | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | [GNOME](docs/setups.md#gnome), [Ubuntu](docs/setups.md#ubuntu) | [report](testing/REPORT-ubuntu-gnome-recheck.md) |
| **Fedora 45**, GNOME 51 | Intel | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | [GNOME](docs/setups.md#gnome), [Fedora](docs/setups.md#fedora) | [report](testing/REPORT-fedora-gnome.md) |
| GNOME or Hyprland | **NVIDIA** | not tried, [help wanted](docs/setups.md#help-try-it) | | | | | | [NVIDIA](docs/setups.md#nvidia) | |
| **CachyOS**, GNOME | | not tried | | | | | | [GNOME](docs/setups.md#gnome) | |

- **Comes up by itself:** after a reboot or a login, with no replug.
- **Switches live:** install and uninstall, with no reboot and no replug.
- **Lock:** the Edge goes dark or shows Edge Dash's own lock screen, and the
  dashboard is back after the unlock.
- ¹ Tested with an older version, which needed a reboot to switch. The current
  one has been tried with Hyprland on Omarchy.
- ² Not tried on this setup yet.

Secure Boot can stay on: it was on for the Fedora KDE, the CachyOS Hyprland desktop and the Ubuntu rounds
([notes](docs/setups.md#secure-boot)). All reports, with timings, are in
[testing/](testing/).

The installer works on **KDE Plasma and Hyprland** on any distribution with
systemd, and on **GNOME 48 or later** on any distribution. It does not touch
the boot loader, so image-based systems such as Bazzite work the same way. It
stops on other desktops unless you pass `--unsupported`, and on a kernel built
without EDID override support.

## How it works

1. **EDID override.** The kernel loads a copy of the Edge's own EDID with
   one extra DisplayID block that says "head-mounted VR", and then marks
   that connector non-desktop. A small root service,
   `xeneon-edge-device.service`, sets this up at every boot before any
   login. It builds the override from the EDID on the Edge's connector,
   points the kernel at it (`firmware_class.path` and `drm.edid_firmware`,
   set at run time), and has the GPU driver read the Edge's EDID again, by
   forcing the connector on and handing it back to the driver's own
   detection. The desktop starts after that and finds the Edge non-desktop.
   Install and uninstall do the same with the desktop running, and tell
   the desktop to look again, so the Edge switches over at once.
   On GNOME there is no override: GNOME's own for-lease setting takes the
   Edge out of the layout instead, saved in `~/.config/monitors.xml`, with no
   root and no boot changes.
2. **DRM lease.** KDE keeps non-desktop outputs out of the desktop and offers
   them for leasing instead (the `wp_drm_lease_device_v1` Wayland protocol),
   and GNOME does the same with the monitors set for lease.
   `edge_device.py` takes that lease when the kiosk starts.
3. **cage on the lease.** [cage](https://github.com/cage-kiosk/cage), a
   single-app Wayland compositor, runs on the leased output with the
   unchanged Edge Dash kiosk inside. `lease_shim.so`, preloaded into cage
   only, points cage's device open at the lease and hides the non-desktop
   flag, which cage would otherwise honour by refusing to draw.
4. **Touch.** A udev rule lets your user read the Edge's touchscreen, so cage
   reads it directly. The shim takes the touchscreen for cage alone (an
   exclusive grab), so touches on the dashboard never reach the desktop,
   while the desktop keeps the touchscreen for when the Edge is an ordinary
   monitor. The shim refuses cage every other input device, even ones your
   user may open (members of the `input` group may open all of them), so the
   dashboard never gets the keyboard or the touchpad.
5. **Locking.** The desktop's lock screen cannot cover a leased output, so a
   small watcher stops the kiosk when the session locks (the Edge goes dark)
   and starts it on unlock. It learns of locks from Hyprland's lock
   notifications where the compositor offers them, and otherwise from
   `org.freedesktop.ScreenSaver` (KDE) or `org.gnome.ScreenSaver` (GNOME).
   It also stops the kiosk as a suspend begins, holding the suspend back a
   moment through logind until it has, and starts it again after the resume.
   Should the desktop switch the Edge off under the kiosk all the same
   (GNOME does when it blanks its screens), the kiosk starts again on a new
   lease after a few seconds.

## Requirements

- KDE Plasma or Hyprland on a system with systemd and a kernel built with
  `CONFIG_DRM_LOAD_EDID_FIRMWARE` (Fedora's, Arch's and Bazzite's are), or
  GNOME 48 or later on any distribution, in a Wayland session
- Edge Dash installed, with its kiosk (`edge-kiosk.service`) running on the
  Edge as an ordinary monitor
- cage and a C compiler, and on GNOME PyGObject. The installer offers to
  install whichever are missing with dnf, apt or pacman, showing the command
  and asking first. On image-based systems such as Bazzite it shows the
  `rpm-ostree install` command instead, which takes a reboot before you run
  it again. Everything else it uses comes with the system, such as
  kwriteconfig6 with KDE
- The Edge connected for picture (DisplayPort or USB-C) and for touch (the
  same USB-C cable, or its USB cable). A USB-C cable has to carry video: the
  one that comes with the Edge does, but many others carry only USB 2.0,
  which gives touch and no picture.

## Install

```bash
git clone https://github.com/rtylerdavis/edgedash-device.git
cd edgedash-device
./edge_setup.py install --dry-run   # optional: everything up to the changes
./edge_setup.py install
```

Or take a numbered release from the
[releases page](https://github.com/rtylerdavis/edgedash-device/releases):
download the archive and `SHA256SUMS`, check it with `sha256sum -c SHA256SUMS`,
unpack it, and run the same commands in its folder.

The installer:

1. checks the system, offers to install the packages it needs that are
   missing, and finds the Edge among the connected displays by its EDID;
2. **shows a three-digit code full screen on the display it found**, and asks
   you to type that code. If the code shows up on another screen, or on none,
   press Enter to cancel: nothing has changed at that point. It also checks
   by itself that the window landed on the right screen;
3. copies its files to `~/.local/share/edge-device` and builds the shim there;
4. writes the systemd units (and switches KDE's use of the touchscreen back
   on, if an older version of this switched it off);
5. runs `root-setup.sh` with sudo for the system part. It builds the
   override from the EDID on that connector, refusing anything that is not
   a Xeneon Edge, installs the boot service, and switches the Edge over: it
   goes dark for a moment as the desktop lets go of it, and the dashboard
   comes up on it as a device.

No reboot is needed. From then on, the Edge shows the boot splash for a
moment at boot, then stays dark until you log in, when the dashboard comes
up on it.

On GNOME, step 5 is different. `root-setup.sh` only installs the touch
rule, and then GNOME is asked to set the Edge for lease.
**GNOME asks whether to keep the display settings: choose Keep Changes**,
or it puts them back by itself after about 20 seconds. The dashboard then moves
onto the Edge as a device.

### What it changes

| Where | What |
|---|---|
| `~/.local/share/edge-device/` | the scripts and `lease_shim.so` |
| `~/.config/systemd/user/edge-kiosk.service.d/10-edge-device.conf` | runs Edge Dash's kiosk through the launcher; its own command is kept |
| `~/.config/systemd/user/edge-lock-watch.service` | the lock watcher |
| `~/.config/kcminputrc` | only if an older version switched the Edge's touchscreen off for KDE: switched back on |
| `/etc/firmware/edid/xeneon-edge-nondesktop.bin` | the EDID the kernel loads |
| `/etc/systemd/system/xeneon-edge-device.service` | the boot service, enabled |
| `/usr/local/lib/xeneon-edge/edge_hw.py` | the service's code: a copy root owns |
| `/var/lib/xeneon-edge/connector` | the connector the Edge was last seen on |
| `/etc/udev/rules.d/71-xeneon-edge-touch.rules` | touchscreen access for your user |
| `/etc/udev/rules.d/72-xeneon-edge-hotplug.rules` | marks the display change events install and uninstall send as a hotplug, which Hyprland needs before it looks again |
| kernel parameters, at run time | `firmware_class.path=/etc/firmware` and `drm.edid_firmware=<connector>:edid/xeneon-edge-nondesktop.bin`, set by the service; nothing on the kernel command line |

On GNOME, the touch rule is the only one of those rows, and
`~/.config/monitors.xml`, GNOME's own display settings, keeps the Edge set
for lease. Nothing else outside your home folder changes.

Edge Dash's own installation is not touched, and the drop-in survives
reinstalling it.

## If something goes wrong

At every boot the service checks the EDID on the connector and gives the
override to a Xeneon Edge only; any other display is left alone. If the
service fails, the Edge stays an ordinary
monitor and the dashboard runs on it as a window, the old way. Its log says
why:

```bash
journalctl -b -u xeneon-edge-device
```

To turn it off, run `./edge_setup.py uninstall`, or
`sudo systemctl disable xeneon-edge-device` and reboot. For one boot
without it, press `e` on the entry in the boot menu and add
`systemd.mask=xeneon-edge-device.service` to the kernel command line.

Within one boot the override stays with the port the Edge was on: another
display plugged into that port before the next boot gets it too, and stays
out of the desktop. Plug the Edge back in, or reboot.

## Moving the Edge to another port

Plug it into the new port. At the next boot the service finds it there and
moves the override with it, and the launcher leases it there. To switch over
at once instead, run `./edge_setup.py install` again: on the new port the
Edge is an ordinary monitor until then, so the code is shown there. On GNOME
the for-lease setting belongs to the port, so run install again there.

GNOME keeps the setting for each set of monitors, and moving on leaves the
old port's in place: back in the old port, the Edge is still set for lease
there. The launcher leases it on whichever port it is offered, so device
mode works in both, and `status` names the old one. Uninstall says when the
old port's setting is left: plug the Edge in there and switch it on in
Settings > Displays.

## Uninstall

```bash
./edge_setup.py uninstall     # from the clone, or from ~/.local/share/edge-device
```

The Edge goes back into the desktop at once, as an ordinary monitor, and the
dashboard runs on it as a window again. On GNOME, GNOME asks again whether
to keep the display settings, with the Edge back in the layout at 100%.

## Updating

After a `git pull`, the installed launcher in `~/.local/share/edge-device`
is still the old one. Copy the new one over it and restart the kiosk with:

```bash
./edge_setup.py update
```

It leaves the root part alone (the boot service and its copy of
`edge_hw.py`, and the udev rules), so it needs no sudo. If the service's
copy is older, it says so: then, or if `root-setup.sh` or the rules
changed, run `install` again.

From a release, unpack the new one and run `./edge_setup.py install` in it.
With the Edge a device already it asks for no code, and it updates the root
part too.

## Checking on it

```bash
./edge_setup.py check      # can device mode work here, and why not if it can't
./edge_setup.py status
journalctl -b -u xeneon-edge-device
journalctl --user -u edge-kiosk -u edge-lock-watch -b
python3 -I ~/.local/share/edge-device/edge_device.py check   # with the kiosk stopped
```

Every lock should log `switched <connector> off` in the kiosk log. `could not
switch <connector> off` means the Edge kept its last frame.

The lock watcher's log names what it follows, such as `watching the screen
locker (org.freedesktop.ScreenSaver)`. If nothing on the desktop says when
the session locks, it logs a `WARNING` and stops, and `edge-lock-watch`
shows as failed: then the Edge stays on, and the dashboard usable, while the
session is locked. Please open an issue with that log.

On GNOME, after a suspend, `GNOME has <connector> set for lease but does not
offer it; applying its display settings again` is expected (see the
[GNOME notes](docs/setups.md#gnome)).

Harmless lines in the kiosk log: `Failed to drop master`, `failed to get
read-only DRM FD`, `Failed to create wlr_drm_lease_manager_v1`, and the Xwayland
socket errors.

## For other programs

With `--json`, another program, such as Edge Dash's settings window, can
check, install and uninstall device mode, with no terminal. It has to run in
the user's session, where `XDG_CURRENT_DESKTOP` and `XDG_SESSION_TYPE` are
set, which a systemd user service has too.

### Can it work here?

`./edge_setup.py check --json` only reads, needs no password and opens no
window. It exits with 0 whenever there is an answer, whichever it is, and
prints:

| Field | |
|---|---|
| `format` | 1, for install and uninstall too. New fields, reasons and steps don't change it |
| `version` | this release, such as `0.1.0` |
| `possible` | whether `install` would go ahead |
| `installed` | whether device mode is installed |
| `installed_version` | the installed copy's release, or null: not installed, or from before 0.1.0 |
| `reasons` | why it isn't possible, all that were found |
| `notes` | what hasn't been tried yet with this setup; it doesn't stop the install |
| `packages` | what the install would add: their `names`, the `command`, and whether it needs a `restart` first |
| `desktop` | `kde`, `gnome`, `hyprland` or null |
| `connector`, `driver` | where the Edge is connected, such as `DP-3` and `amdgpu`, or null |

Each reason and note has a fixed `id` and its `text` in `en` and `de`, so a
program can show one it doesn't know yet:

```json
{"id": "nvidia", "text": {"en": "The Edge is connected to an NVIDIA graphics card. ...", "de": "..."}}
```

The texts are in `edge_reasons.py`.

### Install and uninstall

`./edge_setup.py install --json` and `./edge_setup.py uninstall --json` print
what happens as it happens, one JSON object per line. `event` says what kind
it is:

| `event` | |
|---|---|
| `step` | something is under way, or the desktop asks something: show the `text` |
| `code` | the Edge shows the code: show the `text`, ask for the code, and write it to the installer's input as one line. It comes again after a wrong code, three tries in all: start again with an empty field. An empty line cancels, and so does closing the input |
| `typing` | someone types the code on the Edge itself: show the `digits` so far in the field for the code |
| `done` | the end, and it worked: show the `text`, and the `notes` if there are any |
| `failed` | the end, and it did not: show the `reasons`. `command` is one to run in a terminal instead, as a list, or empty |
| `log` | a `line` of what went on underneath, in English: for a details view or a bug report |

```json
{"event": "step", "id": "password", "text": {"en": "The desktop now asks ...", "de": "..."}}
{"event": "code", "id": "code", "text": {"en": "A code now fills your Xeneon Edge ...", "de": "..."}}
{"event": "step", "id": "switching", "text": {"en": "Setting up the Edge ...", "de": "..."}}
{"event": "done", "id": "installed", "text": {"en": "Done. ...", "de": "..."}, "notes": []}
```

Like the reasons, steps and endings have an `id` and a `text` in `en` and
`de`. The last line is always `done` (exit code 0) or `failed` (1). Leave out
an `event` you don't know: a later version may have more.

- **The password** is asked for by the desktop's own password window, through
  `pkexec`: once, before anything changes, and neither program sees it.
  Declined, nothing has changed. That one answer starts `root-helper.sh`,
  which can add the packages from the check, do the root part of install and
  uninstall, and nothing else, and which ends with the installer. A desktop
  with no password window running, as on some minimal Hyprland setups, gets
  `failed` with the command for a terminal.
- **Packages** the check lists are installed without another question, so show
  them before someone starts the install. Where they need a restart first
  (`rpm-ostree`), install stops and says so.
- **The code can also be typed on the Edge itself** where the code's window
  gets the keyboard: on GNOME, and on Hyprland when the focus was on the
  Edge. Each key arrives as `typing`, and after
  Enter the next `step` follows without an answer from you. `--lang=de` shows the words under the code in German.
- **After the code it finishes what it began,** even when nobody reads its
  output any more. A service that starts it should do so in a scope of its
  own (`systemd-run --user --scope`), or a restart of that service ends it
  half way.
- On GNOME, the `keep-changes` step has to be answered in GNOME's own window
  within about 20 seconds.
- After `failed`, run the check again: if `installed` is true, something is
  in place already, and uninstall takes it back.
- `install --json --dry-run` goes as far as the code, with no password, and
  changes nothing.

### From a release

A program that sets up device mode for its users, as Edge Dash's settings
window is meant to, should take a numbered release rather than `main`:

1. Download `edgedash-device-<version>.tar.gz` from
   `https://github.com/rtylerdavis/edgedash-device/releases/download/v<version>/`.
2. Compare its SHA-256 with the one the program carries in its own code. Each
   release lists it, and so does `SHA256SUMS` beside the archive, but only a
   value kept in the program itself guards against a changed download.
3. Unpack it into a folder of its own. It makes `edgedash-device-<version>/`;
   run `python3 edge_setup.py check --json` there, then `install --json`.

When `check --json` gives an `installed_version` older than the release's
`version`, `install --json` from the release updates the installed copy. With
the Edge a device already it asks for no code: after the password it goes on
to `switching` and ends with `done`, id `updated`. Uninstall works from the
unpacked release or from the installed copy in `~/.local/share/edge-device`.

The archive is `git archive` of the release's tag (`tools/release.sh`), so
it can be built again from the tag and compared.

## Screenshots

The desktop cannot see the Edge any more, so Spectacle cannot capture it.
cage offers the wlroots screencopy protocol instead:

```bash
python3 -I ~/.local/share/edge-device/edge_device.py screenshot [--delay SECONDS] [FILE]
```

Without `FILE` the PNG goes to `~/Pictures/Edge/`. It also goes on the
clipboard, and a notification says where it is. As an Edge Dash quick
action with `--delay 3`, it misses the tile's own flash and leaves time to
swipe to the page you want.

## Locking and quiet hours

By default the Edge goes dark while the session is locked. If your Edge Dash
has a `lock_screen` setting that is switched on, the kiosk keeps running and
shows that lock screen itself. While the session is locked, the watcher keeps
the file `$XDG_RUNTIME_DIR/edge-device/locked` for it to go by, since not every
desktop sends a signal. Apart from that the watcher only applies the quiet hours:
then the Edge goes dark after `quiet_off_minutes` of being locked, and comes
back when they end.

## Caveats

What is particular to a desktop, a distribution or a GPU is in the
[notes per setup](docs/setups.md).

- If the Edge ever turns up as an ordinary monitor (the boot service off
  or failed, or on GNOME the for-lease setting off), the kiosk runs the old
  way, as a window, and goes back onto the lease by
  itself once the Edge is a device again (after a replug, or the next boot).
  Touch on the Edge as an ordinary monitor follows the desktop's own
  touchscreen setting, which may point it at another screen.
- The desktop no longer controls the Edge's brightness.
- At boot the GPU driver sees the Edge as a monitor before the service
  runs, so it shows the boot screens for a moment.
- A system snapshot or an older deployment from before the install boots
  without the service, and the dashboard then runs as a window.
- One Edge per computer.
- The shim depends on how cage opens its device. A new cage or wlroots
  version could need a change to it.

## Development

```bash
python3 -I -m unittest discover -s tests
```

The tests use made-up EDIDs and a fake sysfs. They never touch the real
hardware, and no real EDID belongs in this repository: a monitor's EDID
carries its serial number.

## License

MIT
