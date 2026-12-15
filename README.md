# edgedash-device

Run [Edge Dash](https://github.com/LabRaTox/EdgeDisplayWidgets) on the
Corsair Xeneon Edge as a device of its own, instead of as a monitor in your
desktop.

As a monitor, the Edge is part of the desktop: the cursor wanders onto it,
windows can open there, it sits in the screen layout, and its touchscreen
moves the desktop pointer. As a device, the desktop leaves it alone, the way
it leaves a VR headset alone. Only the dashboard runs on it, and touches go
straight to the dashboard.

This is a companion to Edge Dash, not part of it, and not affiliated with
Corsair. Xeneon is a trademark of Corsair.

## Status

**A preview.** It is in daily use on one machine and has been tested on the
setups below, each round with fixes along the way. Expect rough edges on
anything not in the table.

| Distribution | Desktop | Graphics | How the Edge is kept out | Result | Report |
|---|---|---|---|---|---|
| Fedora 45 | KDE Plasma 6 | AMD (amdgpu) | EDID override, grubby and dracut | in daily use | |
| Ubuntu 26.04 | GNOME 50 | Intel (i915), NVIDIA hybrid laptop | GNOME's for-lease setting | works | [gnome-install](testing/REPORT-gnome-install.md) |
| Omarchy 4.6 (Arch) | Hyprland 0.57 | Intel (xe) | EDID override, Limine and mkinitcpio | works | [hyprland-install](testing/REPORT-hyprland-install.md) |
| CachyOS | Hyprland 0.57 | Intel (i915) | EDID override, Limine and mkinitcpio | works | [cachyos-hyprland](testing/REPORT-cachyos-hyprland.md) |
| CachyOS | KDE Plasma 6.8 | Intel (i915) | EDID override, Limine and mkinitcpio | works | [cachyos-kde](testing/REPORT-cachyos-kde.md) |
| Fedora 45 Workstation | GNOME 51 | Intel (i915) | GNOME's for-lease setting | works | [fedora-gnome](testing/REPORT-fedora-gnome.md) |
| Bazzite 45 (rpm-ostree) | KDE Plasma 6.8 | AMD (amdgpu) | EDID override, rpm-ostree kargs and initramfs-etc | works by hand; the installer stops there | [bazzite](testing/REPORT-bazzite.md) |

Next to try: CachyOS with GNOME, the installer on Bazzite, and an NVIDIA
card driving the Edge. Earlier rounds, done by hand before the installer
covered them, are in [testing/](testing/).

The installer handles:
- **KDE Plasma and Hyprland** with the EDID override, set up through Fedora's
  grubby and dracut, or through Limine and mkinitcpio (Omarchy, CachyOS);
- **GNOME 48 or later on any distribution**, with GNOME's for-lease setting
  and no boot changes.

Other pairs of desktop and boot setup get a warning. It stops on other
desktops unless you pass `--unsupported`, for the EDID override without one
of the two boot setups, and when an NVIDIA GPU drives the Edge, since
leasing from NVIDIA's driver has not been tried. Bazzite and other
rpm-ostree systems have neither boot setup, so it stops there too; the
commands that work there by hand are in the
[Bazzite report](testing/REPORT-bazzite.md).

## How it works

1. **EDID override at boot.** The kernel loads a copy of the Edge's own EDID
   with one extra DisplayID block that says "head-mounted VR". The kernel
   then marks that connector non-desktop (`drm.edid_firmware` on the kernel
   command line). The file goes into the initramfs too, where the GPU driver
   loads: through dracut on Fedora, through mkinitcpio with Limine (Omarchy,
   CachyOS).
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

- KDE Plasma or Hyprland on a system with Fedora's grubby and dracut or
  with Limine and mkinitcpio, or GNOME 48 or later on any distribution, in a
  Wayland session
- Edge Dash installed, with its kiosk (`edge-kiosk.service`) running on the
  Edge as an ordinary monitor
- cage and a C compiler, and on GNOME PyGObject. The installer offers to
  install whichever are missing with dnf, apt or pacman, showing the command
  and asking first. Everything else it uses comes with the system: grubby
  and dracut with Fedora, limine-update and mkinitcpio with Omarchy and CachyOS,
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
5. runs `root-setup.sh` with sudo for the system part, which builds the
   override from the EDID on that connector itself and refuses anything that
   is not a Xeneon Edge. With Limine (Omarchy, CachyOS) it writes a Limine
   drop-in and a mkinitcpio drop-in, and `limine-update` then rebuilds every
   kernel's boot image with both.

Then reboot. The Edge comes up as a device with the dashboard on it.

On GNOME, step 5 is different and there is no reboot. `root-setup.sh` only
installs the touch rule, and then GNOME is asked to set the Edge for lease.
**GNOME asks whether to keep the display settings: choose Keep Changes**,
or it puts them back by itself after a few seconds. The dashboard then moves
onto the Edge as a device.

### What it changes

| Where | What |
|---|---|
| `~/.local/share/edge-device/` | the scripts and `lease_shim.so` |
| `~/.config/systemd/user/edge-kiosk.service.d/10-edge-device.conf` | runs Edge Dash's kiosk through the launcher; its own command is kept |
| `~/.config/systemd/user/edge-lock-watch.service` | the lock watcher |
| `~/.config/kcminputrc` | only if an older version switched the Edge's touchscreen off for KDE: switched back on |
| `/usr/lib/firmware/edid/xeneon-edge-nondesktop.bin` | the EDID the kernel loads |
| `/etc/dracut.conf.d/90-xeneon-edge-edid.conf` | puts that file in the initramfs, where the GPU driver loads |
| `/etc/udev/rules.d/71-xeneon-edge-touch.rules` | touchscreen access for your user |
| kernel command line | `drm.edid_firmware=<connector>:edid/xeneon-edge-nondesktop.bin`, through grubby, `/etc/kernel/cmdline` and `/etc/default/grub` |

With Limine (Omarchy, CachyOS), the dracut file and the kernel command line
rows are replaced by `/etc/limine-entry-tool.d/90-xeneon-edge.conf` (the
argument) and `/etc/mkinitcpio.conf.d/90-xeneon-edge-edid.conf` (the file in
the initramfs), and `limine-update` rebuilds the boot images. Your own kernel
arguments belong in `/etc/default/limine` the same way: one typed into
`/boot/limine.conf` by hand is lost the next time that file is written
again, which package updates do.


On GNOME, the last four rows are replaced by one: `~/.config/monitors.xml`,
GNOME's own display settings, with the Edge set for lease. Nothing outside
your home folder changes but the touch rule.

Edge Dash's own installation is not touched, and the drop-in survives
reinstalling it.

## If a monitor goes dark

The override belongs to a **connector name** (such as `DP-3`), not to the
Edge. Connector names are numbered across all GPUs in the order they start,
so adding or swapping a graphics card can move them, and the override can
then land on a different monitor. That monitor gets the Edge's EDID and stays
out of the desktop.

To get it back for one boot:

1. While the computer starts, hold Shift or press Esc to show the boot menu
   (Fedora hides it).
2. With the entry highlighted, press `e`.
3. On the line starting with `linux`, delete `drm.edid_firmware=...` up to
   the next space.
4. Press Ctrl+X to boot.

With Limine (Omarchy, CachyOS), its menu shows at boot. Pick a snapshot from
before the install, which boots without the override, or highlight the entry,
press `e`, delete `drm.edid_firmware=...` and press F10 to boot.


Then run `./edge_setup.py install` again to move the override to the Edge's
current connector, or `./edge_setup.py uninstall` to remove it.

## Moving the Edge to another port

Plug it into the new port and run `./edge_setup.py install` again. On the new
port the Edge is an ordinary monitor again, so the code is shown there; the
old kernel argument is replaced. On GNOME the for-lease setting belongs to
the port too, so the same applies.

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

Then reboot. The Edge is an ordinary monitor again. On GNOME there is no
reboot: GNOME asks again whether to keep the display settings, with the Edge
back in the layout at 100%.

## Updating

After a `git pull`, the installed launcher in `~/.local/share/edge-device`
is still the old one. Copy the new one over it and restart the kiosk with:

```bash
./edge_setup.py update
```

It leaves the root part alone (the boot side and the touch rule), so it
needs no sudo and no reboot. If `root-setup.sh` or the touch rule changed,
run `install` again.

## Checking on it

```bash
./edge_setup.py status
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
offer it; applying its display settings again` is expected (see Caveats).

Harmless lines in the kiosk log: `Failed to drop master`, `failed to get
read-only DRM FD`, `Failed to create wlr_drm_lease_manager_v1`, the Xwayland
socket errors, and `Permission denied` for every input device except the
touchscreen (cage is meant not to get them).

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
shows that lock screen itself, and the watcher only applies its quiet hours:
then the Edge goes dark after `quiet_off_minutes` of being locked, and comes
back when they end.

## Caveats

- If the Edge ever turns up as an ordinary monitor (override missing, an
  older kernel picked at boot, or on GNOME the for-lease setting off), the
  kiosk runs the old way, as a window, and goes back onto the lease by
  itself once the Edge is a device again (after a replug, or the next boot).
  Touch on the Edge as an ordinary monitor follows the desktop's own
  touchscreen setting, which may point it at another screen.
- The desktop no longer controls the Edge's brightness.
- On KDE, turning the screens off without locking (idle power-off) leaves
  the Edge on. GNOME says when it blanks its screens, and the Edge goes dark
  with them.
- On GNOME, the login screen does not read your display settings, so it
  shows on the Edge like on any monitor, and it has its own touchscreen
  mapping: on Fedora a tap on the Edge acted on the laptop's screen.
- After a suspend GNOME 50 stops offering the Edge for leasing (a GNOME
  bug; GNOME 51 on Fedora kept offering it). The launcher applies GNOME's
  display settings again, which brings it back within a few seconds.
- **Saving any change in GNOME Settings > Displays drops the for-lease
  setting.** Settings shows the Edge as disabled and saves it that way, so
  device mode would end, with the Edge frozen on its last picture. The
  launcher notices and sets the Edge for lease again, not saved, once
  GNOME's Keep Changes prompt is over, so the dashboard is back about half a
  minute after the change; in that half minute touches on the Edge act on
  the main screen. It does so again at each login.
  `./edge_setup.py status` says when the saved settings have lost it, and
  `./edge_setup.py install` saves it again (choose Keep Changes).
- On GNOME, taking the Edge out of the lease while the dashboard runs on it
  leaves GNOME unable to draw on the Edge (a GNOME bug). On GNOME 50 that
  happened only without saving it, and a replug fixed it; on GNOME 51 it
  happens saved too, and the Edge stays black until it is set for lease
  again. The installer's uninstall stops the dashboard first, so it does
  not run into this.
- On Fedora Workstation, installing cage and gcc with dnf cancels an update
  GNOME Software has queued for the next restart; start it again from
  Software's Updates page.
- After the Edge moves in or out of the desktop (first setup, fallback,
  replugging while the override is off), Plasma can keep a stale screen edge
  and push notification popups half off the screen. Restarting Plasma
  (`systemctl --user restart plasma-plasmashell.service`) or a reboot fixes
  it.
- On Hyprland, with the Edge as an ordinary monitor (device mode off or
  fallen back), plugging the Edge in can pull the focus and the pointer to
  the dashboard, a race with the desktop's own handling of a new monitor
  (seen on Omarchy about 5 times in 8). Device mode never sees it.
- On CachyOS's Hyprland edition, the login screen (noctalia-greeter) runs
  its own compositor, which uses the Edge as a monitor and put the password
  prompt on it. Pin the greeter to your main screen: add
  `[output]` and `name = "eDP-1"` (your screen's name, from
  `noctalia-greeter outputs --details`) to
  `/var/lib/noctalia-greeter/greeter.toml`. With that, the Edge stays black
  at the login screen.
- CachyOS's Hyprland config ties workspaces 1 to 3 to `MONITOR1`, which it
  leaves empty, so whenever the Edge is an ordinary monitor (before the
  install, or in the fallback) a Hyprland reload with the focus on the Edge
  moves those workspaces, and their windows, onto it. Set `MONITOR1` to
  your main screen in `~/.config/hypr/config/variables.lua`.
- With Limine (Omarchy, CachyOS), a snapshot from before the install boots
  without the override, and the kiosk then runs the old way. A snapper
  rollback can leave `/etc` and the boot images out of step: run
  `./edge_setup.py install` again after one.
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
