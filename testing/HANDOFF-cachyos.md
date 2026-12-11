# Handoff: test device mode on CachyOS

For a Claude session on the user's Dell Latitude with a fresh CachyOS,
installed with Limine as the bootloader. The aim is a tested list of the
most used CachyOS desktops for Edge Dash's maintainer: KDE Plasma (the
default), GNOME and Hyprland. Run this once per desktop, starting with
whichever is installed now. Each run writes its own report.

The `main` branch of this repository installs device mode three ways:
- **KDE and Hyprland:** the EDID override, put in through a Limine drop-in
  and a mkinitcpio drop-in and rebuilt by `limine-update`. This was worked
  out on Omarchy (testing/REPORT-omarchy.md section 3), which uses the same Limine
  tools that CachyOS should have.
- **GNOME 48 and later:** GNOME's own for-lease setting, with no boot changes
  (testing/REPORT-ubuntu-nvidia.md section 10).

Read README.md, testing/REPORT-omarchy.md and testing/REPORT-ubuntu-nvidia.md first. They
answer most questions.

## Rules

- No EDID bytes or serial numbers anywhere: messages, notes, the report.
  Hyprland's lease connector description carries the serial, so don't print
  `wayland-info` output whole.
- Run everything from a terminal inside the desktop session, not over SSH.
- Anything that needs sudo beyond the steps below goes to the user first.
- The desktop session that wrote this is `edgedash-device-4b` on its own
  machine. From another machine it shows under its Remote Control title
  instead, so if `ListAgents` has no `edgedash-device-4b`, ask the user which
  session it is. Once it has messaged you, reply to that message's sender.
  Send it a short note after each numbered step. Report problems as you find
  them, not at the end. If it cannot be reached, carry on and keep notes in
  ~/edge-test/notes.md.
- The installer needs a real terminal: it asks for the code shown on the
  Edge, and sudo asks for the password. Claude Code's `!` gives it no input,
  so the user runs `install` and `uninstall` in a terminal, under `script -q
  ~/edge-test/<name>.log` so you can read what happened.
- When the desktop session pushes a fix during the test, `git pull` and then
  `./edge_setup.py update`. The drop-in runs the copy in
  `~/.local/share/edge-device`, not the clone, and `update` refreshes it
  without the root part.

## 0. Inventory (read only)

Send the desktop session a summary of:
- `cat /etc/os-release`, `uname -r`, and the desktop (`echo
  $XDG_CURRENT_DESKTOP $XDG_SESSION_TYPE`);
- whether the kernel loads EDID files (`zcat /proc/config.gz | grep
  DRM_LOAD_EDID`, or the same in `/usr/lib/modules/$(uname -r)/config`);
- the boot side: `command -v limine-update mkinitcpio lsinitcpio`, and
  `ls -d /etc/limine-entry-tool.d /etc/default/limine /boot/limine.conf
  /boot/EFI/Linux 2>/dev/null`;
- Secure Boot: `bootctl status 2>/dev/null | grep -i secure`;
- each connected connector with its GPU driver: `for c in
  /sys/class/drm/card*-*; do echo "$c $(cat $c/status)
  $(basename $(readlink -f ${c%%-*}/device/driver))"; done`;
- whether the user is in the `input` group (`id -nG`).

**Stop and wait for an answer** if `limine-update`, `mkinitcpio` or
`lsinitcpio` is missing on KDE or Hyprland. CachyOS may set Limine up
differently from Omarchy, and the desktop session would then add CachyOS's
variant first. GNOME does not depend on the boot side.

## 1. Edge Dash from the fixes' test branch

Edge Dash comes from the test branch of the user's fork, which carries the
fixes for upstream from the Ubuntu and Omarchy rounds. With the Edge plugged in, install it:

```bash
git clone -b test/device-mode-round https://github.com/rtylerdavis/EdgeDisplayWidgets ~/Projects/EdgeDisplayWidgets-test
~/Projects/EdgeDisplayWidgets-test/scripts/install.sh
```

`install.sh` names the pacman packages it needs. Install them with the
user's OK and run it again. Then check, and report each as works or not:
- **Heartbeat strip:** its clock and connection dot show (note the Qt
  version, `pacman -Q qt6-base`).
- **Placement:** the kiosk lands full screen on the Edge, not on the laptop's
  screen, and the focus stays where it was. On Hyprland it shows tiled on
  the laptop for about a tenth of a second first, then moves; that is
  expected (testing/REPORT-hyprland-install.md, finding 2).
- **Laptop without the Edge:** unplug the Edge, reboot and log in. The kiosk
  must not cover the laptop's screen. It waits in a small window. Plug the
  Edge in again, and it goes full screen there. Do this one now, before
  device mode is installed.
- **On Hyprland:** `install.sh` runs `scripts/window-rule.sh`. Note which
  config Hyprland uses (`hyprland.conf` or `hyprland.lua`), whether the
  script wrote the matching file, and add the line it asks for. Then check
  `hyprctl configerrors` is empty, and that a restarted kiosk does not take
  the focus. With `hyprland.lua` the module also binds the Edge's
  touchscreen to the Edge: in window mode, a tap on the Edge must reach the
  dashboard (`hyprctl activewindow` turns to edge-dashboard), not the laptop.
  Known and accepted: plugging the Edge in while the kiosk runs as a window
  can pull the focus to it.
- **On GNOME:** log out and in with `edge-dashboard.service` running. Apps
  should open at once, with no portal timeouts in the journal.
- **Staying on the Edge across suspends:** with the Edge as an ordinary monitor
  (before device mode is installed, or after the uninstall), suspend and wake
  the laptop two or three times (on GNOME). The kiosk must stay full screen on the Edge.
  If GNOME moves it, the kiosk log says `the desktop moved the window to ...;
  placing it on ... again` and it goes back.

## 2. Install device mode

```bash
git clone https://github.com/rtylerdavis/edgedash-device ~/Projects/edgedash-device   # if not there yet
cd ~/Projects/edgedash-device
./edge_setup.py install --dry-run
./edge_setup.py install
```

- **Dry run:**
  - Note any warnings. "KDE Plasma with Limine and mkinitcpio has not been
    tried yet" is expected on KDE.
  - The plan should name the right path: Limine and mkinitcpio on KDE and
    Hyprland, GNOME's for-lease setting on GNOME.
- **Install:**
  - The installer may offer to install packages with pacman (cage, gcc). Let
    it, and note what it offered.
  - The code shows on the Edge, and the user types it.
- **KDE and Hyprland:**
  - sudo asks once, and `limine-update` rebuilds the boot images.
  - `sudo bash ~/.local/share/edge-device/root-setup.sh status` should show
    boot side limine, both drop-ins, the argument in limine.conf, and the EDID
    in each boot image's initramfs.
  - Reboot.
- **GNOME:**
  - sudo asks once, for the touch rule.
  - GNOME asks whether to keep the display settings, and the user chooses
    Keep Changes.
  - The dashboard moves onto the Edge with no reboot.

## 3. Device mode at work

- **Boot:** on KDE and Hyprland, the Edge stays dark through boot and login,
  then shows the dashboard as a device. At every boot with the override,
  note whether the laptop shows its usual boot screen and any disk password
  prompt. Omarchy hung once before its disk prompt, with the laptop screen
  off (testing/REPORT-hyprland-install.md, finding 6). If it happens, type the disk
  password blind and press Enter, and note whether it then boots.
- **Lease:** the kiosk log (`journalctl --user -u edge-kiosk -b`) shows
  `leased <connector> through /dev/dri/cardN`. The desktop no longer lists
  the Edge as a monitor.
- **Touch:** it works on the dashboard, and taps don't reach the laptop's
  screen. cage holds only the touchscreen node (`ls -l /proc/$(pgrep -x
  cage)/fd | grep input`).
- **Lock and unlock:** the Edge goes dark on lock and comes back on unlock.
  The lock watcher's log names its source: org.freedesktop.ScreenSaver on
  KDE, hyprland_lock_notifier_v1 on Hyprland, org.gnome.ScreenSaver on GNOME.
- **Suspend and wake:** the lock watcher logs `suspending: kiosk stopped`.
  After waking and unlocking, the dashboard comes back. On GNOME the kiosk
  log should show `applying its display settings again` first. Note the
  time it takes.
- **Unplug and replug:** the dashboard comes back after the replug.

## 4. Fallback, both ways

- **KDE and Hyprland:**
  - Clear the override with `printf '\0' | sudo tee
    /sys/module/drm/parameters/edid_firmware >/dev/null`, then replug. After
    about 4 s the stock kiosk runs on the Edge as a window.
  - Set it back with `printf '%s' '<connector>:edid/xeneon-edge-nondesktop.bin'
    | sudo tee /sys/module/drm/parameters/edid_firmware >/dev/null`, then
    replug. Within about 2 s the launcher logs `the Edge is a device again`
    and leases it.
- **GNOME:** do the same with the for-lease setting, using the helper from
  testing/REPORT-ubuntu-nvidia.md's appendix, saved: `forlease.py unlease DP-x
  --persist` (Keep Changes), then `forlease.py lease DP-x --persist`. Not the
  temporary form while the dashboard is on the lease: GNOME then cannot draw
  on the Edge until a replug, a known GNOME bug (testing/REPORT-gnome-install.md,
  finding 8).
- **GNOME Settings:** with the dashboard on the lease, change the laptop
  screen's scale in Settings > Displays and choose Keep Changes. The Edge
  freezes, and about 30 s later the launcher sets it for lease again and the
  dashboard is back. `status` then warns that the saved settings lost it,
  and `./edge_setup.py install` (in a terminal) saves it again without a
  code. Set the scale back the same way.
- **Touch on the Edge as a window:** it should reach the dashboard on
  Hyprland (the touch binding) and follow the desktop's touchscreen setting
  elsewhere. Note where it goes.

## 5. Recovery path (look only, KDE and Hyprland)

The README says that in Limine's menu you can boot a snapshot from before the
install, or press `e` on the entry, delete the argument, and press F10. At
one reboot, have the user check, without booting anything changed:
- whether `e` opens an editor (then Esc out);
- whether a snapshot from before the install is listed.

## 6. Uninstall and report

- `./edge_setup.py uninstall`.
  - On KDE and Hyprland: sudo and `limine-update`, then a reboot.
  - On GNOME: Keep Changes again, with no reboot.
- Then confirm: `status` shows nothing left, and the Edge is an ordinary
  monitor with the dashboard.
- Write `~/edge-test/REPORT-cachyos-<desktop>.md` in the shape of
  testing/REPORT-omarchy.md:
  - environment;
  - each step, with timings;
  - the Edge Dash fixes, as works or not;
  - anything that surprised you.
- Send it to the desktop session in full.
