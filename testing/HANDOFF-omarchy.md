# Handoff: test Edge device mode on Omarchy (Hyprland)

You are Claude Code on the user's laptop, which runs Omarchy (Arch Linux with
Hyprland). This file comes from a Claude session on the user's desktop
(Fedora 45, KDE Plasma 6, AMD), where device mode works. Nothing for the
Xeneon Edge is installed on this laptop yet: not Edge Dash, not this
repository, not cage.

Your job: get Edge Dash running here, then try each layer of device mode by
hand, find out which ones work on Hyprland as they are, and write down what
a Hyprland and Arch port would need. A working port is not the goal of this
session; an accurate report is.

Read this whole file before running anything. Once the repository is cloned
(Phase 1), read `README.md`, `edge_device.py`, `edge_hw.py`, `edge_setup.py`,
`root-setup.sh` and `lease_shim.c` before Phase 2.

## Rules for this session

- **No em dashes or en dashes**, in files, commit messages or replies. The
  user does not want them. Use a comma, colon, parentheses or a new sentence.
- **Nothing in the boot path.** Do not touch the kernel command line, the
  bootloader, mkinitcpio or snapshots. Everything below uses the kernel's
  live EDID parameter instead, which a reboot clears. Phase 9 only looks at
  the boot side and writes it down.
- **sudo:** you cannot type the user's password. For each sudo command, show
  the user the exact command, ask them to run it in another terminal, then
  check the result yourself.
- **The user's eyes and hands are part of the test.** Several steps need the
  Edge unplugged and plugged back in, or a look at what it shows. Ask, and
  wait for the answer.
- **No EDID in the repository, the notes, the report or the chat.** A
  monitor's EDID carries its serial number. Keep the override file in
  `~/edge-test/`, never in the clone, and do not print hex dumps of it.
- **Run from a terminal inside the Hyprland session**, not over SSH: the
  scripts need `WAYLAND_DISPLAY` and the session bus.
- **Code changes** only to get past a blocker, and only if the user agrees.
  Put them on a branch named `omarchy-test`, keep them small, follow the
  commit message style in `git log`, and do not push unless the user asks.
- Keep notes as you go in `~/edge-test/notes.md`. The report is described at
  the end.

## Asking the desktop session

The Claude session on the desktop that wrote this file is named
**`edgedash-device-4b`**. It has the full history of how device mode was
built and why. With Remote Control on in both sessions, you can message it.

- At the start, run `ListAgents`. If `edgedash-device-4b` is not listed, ask
  the user to run `/remote-control` in both sessions, then list again. If it
  still does not show, carry on with this file alone; it is meant to be
  enough.
- Message it when you are stuck on something this file and the code do not
  answer: why something is done the way it is, how a log line looked on KDE,
  whether a result is expected. Ask one specific question per message, with
  the evidence (command, output, versions). Keep going on anything that does
  not depend on the answer.
- Do not send EDID bytes, and do not send anything the user would not want on
  the desktop.
- When the report is done, send it there too (the file's contents, or the
  commit if the user had you push it), as well as telling the user.

## What device mode is

1. **EDID override.** The kernel loads a copy of the Edge's EDID with one
   extra DisplayID block saying "head-mounted VR"
   (`drm.edid_firmware=<connector>:edid/xeneon-edge-nondesktop.bin`). The
   kernel then sets the connector's `non-desktop` property. This part is in
   the kernel and should not care about the compositor.
2. **The compositor leaves it alone.** KWin keeps non-desktop outputs out of
   the desktop and offers them for leasing (`wp_drm_lease_device_v1`).
   Hyprland is reported to implement that protocol too, but how it treats a
   non-desktop output has not been checked. **This is the first big unknown.**
3. **cage on the lease.** `edge_device.py kiosk` takes the lease and runs cage
   on it with `lease_shim.so` preloaded: cage's open of the DRM device gets
   the lease fd, and the `non-desktop` property is hidden from wlroots. The
   Edge Dash kiosk runs inside cage unchanged.
4. **Touch.** A udev rule lets the user's session open the touchscreen, so
   cage reads it directly. KDE's own use of it is switched off, so touches do
   not also move the desktop cursor.
5. **Locking.** The lock screen cannot cover a leased output. `edge_device.py
   lock-watch` follows `org.freedesktop.ScreenSaver` on the session bus and
   stops the kiosk on lock (the Edge goes dark), starting it on unlock.

The Edge: 2560x720, Corsair PNP id `CRX`, model name `XENEON EDGE`. Its touch
controller is USB `27c0:0859` and shows up as two input devices: the
multitouch one (the udev rule covers only this one) and a mouse emulation
one.

## What is KDE or Fedora specific in the code

| Piece | Where | On KDE and Fedora | Hyprland and Arch counterpart (to confirm) |
|---|---|---|---|
| installer checks | `edge_setup.py` `COMMANDS`, `preflight()` | needs grubby, dracut, lsinitrd, kscreen-doctor, kwriteconfig6, kreadconfig6 | missing commands stop it even with `--unsupported`; expected, do not install KDE tools to get past it |
| kernel argument | `root-setup.sh` `add_arg`, `remove_arg` | grubby, `/etc/kernel/cmdline`, `/etc/default/grub` | Omarchy's bootloader (believed to be Limine with `/etc/default/limine`; verify) |
| EDID in the initramfs | `root-setup.sh` | dracut `install_items`, lsinitrd | mkinitcpio `FILES=()`, lsinitcpio |
| "is the Edge an ordinary monitor?" | `edge_device.py` `edge_is_desktop_output()` | `kscreen-doctor -j` | without kscreen-doctor this returns False, so the fallback never fires; candidates are the kernel's own non-desktop flag (any desktop) or `hyprctl monitors -j` (Phase 8) |
| desktop stops reading touch | `edge_setup.py` `touch_group()` | kwriteconfig6 into kcminputrc | a Hyprland `device` block with `enabled = false` |
| lock state | `edge_device.py` `lock_watch()` | `org.freedesktop.ScreenSaver` GetActive and ActiveChanged | unknown: hyprlock and hypridle may not provide it; candidates are logind's `LockedHint` (any desktop that sets it) and Hyprland's `hyprland-lock-notify-v1` (Phase 7) |
| code window on the Edge | `identify.py` | Qt `setScreen` then full screen; KWin honours it | does Hyprland? (Phase 2) |
| screenshot notification | `edge_device.py` `screenshot()` | `x-kde-urls` hint | mako ignores unknown hints; harmless |

Some log lines say "KWin" where any compositor is meant. That is cosmetic.

## Phase 0: inventory (read only)

Record the answers in your notes:

```bash
cat /etc/os-release; uname -r; cat /proc/cmdline
hyprctl version
pacman -Qs 'hypr|aquamarine|uwsm|mako|cage|wlroots|pyside6'
lspci -k | grep -EA3 'VGA|3D|Display'
ls /sys/class/drm/
zgrep CONFIG_DRM_LOAD_EDID_FIRMWARE /proc/config.gz
echo "$XDG_CURRENT_DESKTOP $XDG_SESSION_TYPE $WAYLAND_DISPLAY $XDG_SESSION_ID"
systemctl --user is-active graphical-session.target
systemctl --user show-environment | grep -E 'WAYLAND_DISPLAY|XDG_CURRENT_DESKTOP'
bootctl status 2>/dev/null | head -20; ls /boot /etc/default/limine 2>/dev/null
```

Stop and report if:

- `CONFIG_DRM_LOAD_EDID_FIRMWARE` is not `y`: the override cannot work.
- the Edge's connector belongs to an NVIDIA GPU (you see this in Phase 2).
  Hybrid laptops often wire the USB-C ports to the NVIDIA card. The override
  has not been tried with NVIDIA's driver and the installer refuses it.

## Phase 1: install what is needed

1. **This repository.** It is private:
   `https://github.com/rtylerdavis/edgedash-device`. If `gh auth status`
   says not logged in, ask the user to run `gh auth login`. Then
   `gh repo clone rtylerdavis/edgedash-device ~/edgedash-device`. If that
   is not possible, ask the user to copy the repository over.
2. **Packages** (the user runs it):
   `sudo pacman -S --needed cage base-devel drm-info wayland-utils`.
   drm_info (package drm-info) shows connector properties; wayland-utils has `wayland-info`.
3. **Edge Dash**, from upstream, the way its README says for Arch:
   - download the package from the latest release:
     `gh release download -R LabRaTox/EdgeDisplayWidgets -p '*x86_64.pkg.tar.zst' -D ~/edge-test`
   - the user runs `sudo pacman -U ~/edge-test/edge-dashboard-*-x86_64.pkg.tar.zst`
   - `systemctl --user enable --now edge-dashboard.service edge-kiosk.service`
   - `edge-dashboard-window-rule`, which writes a Hyprland window rule
     snippet and says how to source it. Ask the user before editing their
     Hyprland config.

   The user's own fork of Edge Dash has a lock screen feature that upstream
   lacks. It is not needed here.
4. **Baseline.** With the Edge plugged in as an ordinary monitor, the
   dashboard should fill it. Ask the user to confirm, and to confirm touch
   works on it. If Edge Dash does not work as an ordinary monitor, sort that
   out first: device mode builds on it.
5. **Tests:** `cd ~/edgedash-device && python3 -I -m unittest discover -s tests`
   (29 tests pass on the desktop).
6. **The shim**, built in the clone, where the launcher looks for it:
   `gcc -shared -fPIC -O2 -Wall -o lease_shim.so lease_shim.c -ldl`

## Phase 2: find the Edge, try the installer's checks

```bash
cd ~/edgedash-device
python3 -I edge_hw.py find      # the Edge has "edge": true; note its name, card and driver
python3 -I edge_hw.py touch     # the touch devices, usually two
./edge_setup.py install --dry-run --unsupported
```

The dry run is expected to stop at `Missing commands: ...`. Record the exact
output.

Then try the code window on its own, because the installer's confirmation
step rests on it. The kiosk's Python has PySide6; with the Arch package the
kiosk runs `/usr/bin/edge-kiosk`, which means `/usr/bin/python3`:

```bash
/usr/bin/python3 -I identify.py --connector DP-1 --code 417 --timeout 30   # the Edge's connector
```

Expected: a line `shown DP-1` and the user sees 417 full screen on the Edge.
`elsewhere ...`, or the code on the laptop's own screen, is a finding.
Escape closes the window.

For the rest of this file, `DP-1` stands for the Edge's connector. Use the
real one.

## Phase 3: take the Edge out of the desktop, live

```bash
mkdir -p ~/edge-test
python3 -I edge_hw.py make DP-1 ~/edge-test/xeneon-edge-nondesktop.bin
python3 -I edge_hw.py check ~/edge-test/xeneon-edge-nondesktop.bin && echo ok
systemctl --user stop edge-kiosk.service
```

The user runs:

```bash
sudo install -D -m 0644 ~/edge-test/xeneon-edge-nondesktop.bin /usr/lib/firmware/edid/xeneon-edge-nondesktop.bin
printf '%s' 'DP-1:edid/xeneon-edge-nondesktop.bin' | sudo tee /sys/module/drm/parameters/edid_firmware
```

Then ask the user to unplug the Edge, wait five seconds and plug it back in.
Check:

```bash
python3 -I edge_hw.py find          # the Edge: "nondesktop": true; "active_override": "DP-1"
hyprctl monitors all -j             # the Edge should be gone from this list
drm_info | grep -n -i non-desktop   # 1 on the Edge's connector
```

Also read the Hyprland log
(`$XDG_RUNTIME_DIR/hypr/$HYPRLAND_INSTANCE_SIGNATURE/hyprland.log`) for what
it said about the new output. Ask the user what the Edge shows; dark is
expected.

Watch for the connector name changing after the replug (USB-C, docks, MST).
The override goes by name; if the name moves, write it down.

To undo (a reboot does it too): the user runs
`printf '\0' | sudo tee /sys/module/drm/parameters/edid_firmware >/dev/null`
(a NUL byte: an empty write changes nothing, and never use echo), then
replugs the Edge.

## Phase 4: the lease

```bash
wayland-info | grep -i -A3 drm_lease
EDGE_CONNECTOR=DP-1 python3 -I edge_device.py check
```

Expected: `offered for leasing: ['DP-1']`, then
`leased through /dev/dri/cardN: 1 CRTC, 1 connector`. The lease ends when the
script exits.

If nothing is offered: is `wp_drm_lease_device_v1` advertised at all? What
does the Hyprland log say about non-desktop or leasing? This is the key
finding of the whole test. If Hyprland does not offer the Edge for leasing,
stop here, clean up, and report; do not try to build another route.

## Phase 5: cage on the lease, through the kiosk unit

Do it the way the installer does: a drop-in on `edge-kiosk.service` that
runs Edge Dash's own command through the launcher. The launcher path points
at the clone, where the shim is.

```bash
cd ~/edgedash-device
EDGE=DP-1 python3 -I - <<'EOF'
import os, pathlib, sys
here = pathlib.Path.cwd()
sys.path.insert(0, str(here))
import edge_setup as s
command = s.kiosk_exec(s.kiosk_unit_file().read_text())
s.DROPIN.parent.mkdir(parents=True, exist_ok=True)
s.DROPIN.write_text(s.dropin_text(os.environ["EDGE"], command, here))
print(s.DROPIN)
print(s.DROPIN.read_text())
EOF
systemctl --user daemon-reload
systemctl --user restart edge-kiosk.service
journalctl --user -u edge-kiosk -b -n 80 --no-pager
```

Expected: `leased DP-1 (...) through /dev/dri/cardN`, cage starting, and the
dashboard on the Edge. Ask the user. Harmless log lines (from the README):
`Failed to drop master`, `failed to get read-only DRM FD`,
`Failed to create wlr_drm_lease_manager_v1`, Xwayland socket errors, and
`Permission denied` for every input device except the touchscreen.

If cage fails, run it in the foreground with a plain client to see why:

```bash
systemctl --user stop edge-kiosk.service
EDGE_CONNECTOR=DP-1 python3 -I edge_device.py kiosk -- alacritty   # or any installed terminal
```

Ctrl+C stops it. Note the cage and wlroots versions; the shim depends on how
cage opens its device.

**Remove the drop-in before any reboot.** Without the live override, the
launcher would wait for a lease forever on Hyprland (see Phase 8) and the
dashboard would not come up at all:

```bash
rm ~/.config/systemd/user/edge-kiosk.service.d/10-edge-device.conf
systemctl --user daemon-reload
```

## Phase 6: touch

1. **Before the rule:** ask the user to tap and swipe on the dashboard.
   Expected: the dashboard does not react (cage cannot open the device), and
   possibly the cursor moves or clicks on the laptop's own screen. Record
   both.
2. **The rule** (the user runs):

   ```bash
   sudo install -m 0644 ~/edgedash-device/71-xeneon-edge-touch.rules /etc/udev/rules.d/71-xeneon-edge-touch.rules
   sudo udevadm control --reload
   sudo udevadm trigger --subsystem-match=input --action=change
   ```

   Find the Edge's event devices
   (`grep -l 27c0 /sys/class/input/event*/device/id/vendor`) and check with
   `getfacl /dev/input/eventN` that the user has `rw` on the multitouch one
   only. Then `systemctl --user restart edge-kiosk.service` and ask the user
   to tap, and swipe between pages.
3. **The desktop's own use of it.** If touches on the Edge also act on the
   laptop's screen, find both Edge devices in `hyprctl devices` and switch
   them off live with `hyprctl keyword 'device[NAME]:enabled' false`. If that
   syntax is refused, look up the current one for this Hyprland version on
   wiki.hypr.land. If it works, the lasting form is a `device { ... }` block
   in the Hyprland config; ask the user before writing it there. Record the
   device names exactly as Hyprland shows them.

## Phase 7: locking

Omarchy locks with hyprlock (through hypridle). The watcher expects
`org.freedesktop.ScreenSaver`, which may not exist here.

```bash
busctl --user status org.freedesktop.ScreenSaver 2>&1 | head -5
gdbus call --session --dest org.freedesktop.ScreenSaver --object-path /ScreenSaver \
    --method org.freedesktop.ScreenSaver.GetActive
wayland-info | grep -i lock_notif
ls /usr/share/hyprland-protocols/protocols/ 2>/dev/null | grep -i lock
```

Two replacements for the ScreenSaver interface are in view, and this phase
should say which one works here:

- **logind's `LockedHint`.** KDE's locker, GNOME and niri set it, so a
  watcher reading it would work on most desktops with no per-desktop code.
  The question is whether anything on Omarchy sets it (the polling loop
  below shows it).
- **Hyprland's `hyprland-lock-notify-v1`.** hypridle learns about locks
  through this Hyprland-only Wayland protocol. If `wayland-info` lists a
  `lock_notif...` global, read its XML (from the `hyprland-protocols`
  package, under `/usr/share/hyprland-protocols/protocols/`) and note its
  interfaces and events. `edge_device.py` already speaks the Wayland wire
  protocol by hand (`LeaseClient`), so a watcher could bind it the same way.
  If time allows and the user agrees, a throwaway script in `~/edge-test/`
  that binds it and prints its events during a lock and unlock is the best
  evidence; do not put it in the repository.

Then start these in the background, each into its own log in `~/edge-test/`:

```bash
python3 -I ~/edgedash-device/edge_device.py lock-watch
gdbus monitor --session --dest org.freedesktop.ScreenSaver
gdbus monitor --system --dest org.freedesktop.login1
socat -u UNIX-CONNECT:"$XDG_RUNTIME_DIR/hypr/$HYPRLAND_INSTANCE_SIGNATURE/.socket2.sock" -
while sleep 1; do echo "$(date +%T) $(loginctl show-session "$XDG_SESSION_ID" -p LockedHint) hyprlock=$(pgrep -x hyprlock >/dev/null && echo yes || echo no)"; done
```

(Install `socat` if it is missing.) Ask the user to lock the session the
usual way, look at the Edge for about 20 seconds (is the dashboard still up,
and does it still take touches?), then unlock. Stop the background jobs and
read the logs.

On KDE the watcher logs `session locked: kiosk stopped`, the kiosk logs
`switched DP-1 off` and the Edge goes dark; on unlock, `session unlocked:
kiosk started`. Record what happened here. If the Edge stayed usable while
locked, say so plainly in the report: Quick Action tiles would run commands
on a locked machine. Then say which signal marks lock and unlock reliably on
Omarchy (ScreenSaver, login1 `Lock`/`Unlock`, `LockedHint`, the hyprlock
process, Hyprland socket2 events), with the log lines that show it.

Optional: Omarchy's hypridle turns screens off after a while. Note whether
the Edge stays on then (on KDE it does; it is a known caveat).

## Phase 8: screenshots and failure paths

1. **Screenshot:** `python3 -I edge_device.py screenshot ~/edge-test/shot.png`.
   Look at the PNG. Also note whether a notification appeared and the image
   is on the clipboard (`wl-paste --list-types`).
2. **Unplug while running:** ask the user to unplug the Edge with the kiosk
   up. Expected in the kiosk log: `KWin revoked the lease; stopping cage`,
   a restart, `waiting for KWin to offer DP-1 for leasing`; after the replug,
   a new lease and the dashboard back. Check the connector name again.
3. **Suspend and resume** (new ground, the desktop never tried it): ask
   first, then `systemctl suspend`; the user wakes the laptop. Does the
   dashboard come back on the Edge? What does the kiosk log say?
4. **Fallback to an ordinary monitor:** with the kiosk in device mode, the
   user clears the live parameter and replugs, so the Edge comes back as an
   ordinary monitor. On KDE the launcher notices within 30 seconds and runs
   the kiosk as a window. Here it is expected to keep waiting, because
   kscreen-doctor is missing. Confirm from the log.

   Then check two possible replacements for the kscreen-doctor check:

   - **The kernel's own flag**, which would work on any desktop:
     `python3 -I edge_hw.py find` should now show the Edge with
     `"nondesktop": false`. The idea is that once the kernel no longer marks
     the Edge non-desktop, every compositor treats it as an ordinary
     monitor, so the launcher could read sysfs (`edge_hw.connectors()`)
     instead of asking the desktop. Confirm that the flag and Hyprland agree
     both ways: the flag is false exactly when `hyprctl monitors -j` lists the
     Edge, and true (after setting the parameter again and replugging) when
     it does not. Note any moment where they disagree, such as just after a
     replug.
   - **Hyprland's own view:** `hyprctl monitors -j` lists the Edge by
     connector name or by its 2560x720 size.

## Phase 9: the boot side (look, do not change)

Write down what a lasting install would need on this machine, without
changing anything:

- Which bootloader is in use, where its kernel command line lives and which
  command applies a change (believed to be Limine on Omarchy; check for a
  unified kernel image too).
- Whether the Edge's GPU driver (i915, xe or amdgpu) loads from the
  initramfs: `/etc/mkinitcpio.conf`, `/etc/mkinitcpio.conf.d/`, the `kms`
  hook, and `lsinitcpio` on the current image. If it does, the firmware file
  has to be in the initramfs too (`FILES=(...)`), or the override does not
  apply at boot.
- How Omarchy's snapshots on updates would interact with those changes.

Change none of it unless the user explicitly asks, and then take a snapshot
first.

## Cleanup

A reboot clears the live parameter, but not the files. Do not use
`edge_setup.py uninstall` (the drop-in's comment suggests it): its root half
calls grubby and dracut, which are not here. Undo by hand, in this order:

1. Remove the drop-in (end of Phase 5) if it is still there,
   `systemctl --user daemon-reload`, `systemctl --user restart edge-kiosk.service`.
2. The user runs:

   ```bash
   printf '\0' | sudo tee /sys/module/drm/parameters/edid_firmware >/dev/null
   sudo rm /usr/lib/firmware/edid/xeneon-edge-nondesktop.bin /etc/udev/rules.d/71-xeneon-edge-touch.rules
   sudo udevadm control --reload
   ```

3. Undo any Hyprland `device` change (`hyprctl reload` drops live keywords).
4. `rm ~/edge-test/xeneon-edge-nondesktop.bin`
5. Ask the user to replug the Edge, and confirm it is an ordinary monitor
   with the dashboard on it again.

Edge Dash stays installed unless the user says otherwise.

## The report

Write `~/edge-test/REPORT-omarchy.md` and tell the user where it is; they
will carry it back to the desktop. Keep it short and factual:

1. **Environment:** Omarchy and kernel versions, Hyprland and aquamarine,
   cage and wlroots, the GPU and driver behind the Edge's connector, how the
   Edge is connected (USB-C direct, dock, HDMI plus USB), the bootloader.
2. **One line per phase:** works, partly, or fails, with the log lines that
   show it (never EDID bytes).
3. **For each row of the KDE table above:** the Hyprland or Arch counterpart
   you confirmed, with the exact command or config.
4. **Locking:** what happened on lock, and which signal to use on Omarchy,
   with evidence. Say in particular whether `LockedHint` follows the lock
   here, and what `hyprland-lock-notify-v1` offers.
5. **The monitor check:** whether the kernel's non-desktop flag agreed with
   Hyprland in every case in Phase 8.
6. **Anything else:** surprises, suspend and resume, connector names moving,
   and anything you changed that is still in place (branch, commits, files
   outside the repository, Hyprland config).
