# Handoff: test the Hyprland install on the Omarchy laptop

For the Claude session on the Omarchy laptop (Dell XPS 14, Omarchy 4.6,
Hyprland 0.57, Intel xe, the Edge on DP-1), which ran HANDOFF-omarchy.md.
The `hyprland` branch now installs device mode on Omarchy: the EDID
override goes in through a Limine drop-in and a mkinitcpio drop-in,
rebuilt by `limine-update`, as section 3 of REPORT-omarchy.md worked out by
hand. This checks the real install, end to end, with a reboot.

## Rules

As before:
- No EDID bytes or serial numbers anywhere: messages, notes, the report.
  Hyprland's lease connector description carries the serial, so don't
  print `wayland-info` output whole.
- Anything that needs sudo beyond the steps below goes to the user first.
- Send the desktop session (`edgedash-device-4b`) a short note after each
  numbered step. Report problems as you find them, not at the end.
- When the desktop session pushes a fix during the test, `git pull` and then
  `./edge_setup.py update`. The drop-in runs the copy in
  `~/.local/share/edge-device`, not the clone, and `update` refreshes it
  without the root part.

## Edge Dash fixes to check

Edge Dash itself comes from the test branch of the user's fork, which has
six fixes for upstream PRs and issues. Install it from a clone, not from the
release (if a release is installed, this re-renders its units to point at the
clone):

```bash
git clone -b test/device-mode-round https://github.com/rtylerdavis/EdgeDisplayWidgets ~/Projects/EdgeDisplayWidgets-test
~/Projects/EdgeDisplayWidgets-test/scripts/install.sh
```

Do this before device mode's own install, which reads the kiosk's command
from Edge Dash's unit.

On Arch, if Edge Dash came as a package, its units are system-wide; the
clone's user units take precedence. Two of the fixes apply here:
- **Laptop without the Edge:** with Edge Dash as an ordinary window (before
  device mode is installed, or after the uninstall), unplug the Edge, reboot
  and log in. The kiosk must not cover the laptop's screen; it waits in a
  small window (`no output matching ... waiting in a window`). Plug the Edge
  in: it goes full screen on the Edge.
- **Window rule:** `install.sh` runs `scripts/window-rule.sh`. With
  `hyprland.lua` it should write `~/.config/hypr/edge-dashboard.lua` and ask
  for `require("edge-dashboard")` in `hyprland.lua`. Add that line, run
  `hyprctl reload`, and check `hyprctl configerrors` is empty. Then
  `systemctl --user restart edge-kiosk`: the kiosk window should not take the
  focus from the window you were typing in.
- Also note whether the heartbeat strip shows (Qt 6.12 here; the `goto` fix
  is for 6.10).

## 0. Start clean

- `git fetch && git checkout hyprland && git pull` in ~/Projects/edgedash-device.
- Nothing from the earlier tests should be left over. Check:
  - no drop-in in `~/.config/systemd/user/edge-kiosk.service.d/`;
  - none of these files: `/usr/lib/firmware/edid/xeneon-edge-nondesktop.bin`,
    `/etc/udev/rules.d/71-xeneon-edge-touch.rules`,
    `/etc/limine-entry-tool.d/90-xeneon-edge.conf`,
    `/etc/mkinitcpio.conf.d/90-xeneon-edge-edid.conf`;
  - no `drm.edid_firmware` in `/proc/cmdline`.
  If any of the files is there, tell the desktop session before going on.
- The Edge is an ordinary monitor with the stock dashboard on it.
- Don't install packages by hand: the installer offers to install what is
  missing (cage, gcc) with pacman and asks first. Note whether it offered
  anything, and whether that worked.

## 1. Install

- `./edge_setup.py install --dry-run`: the plan's last line should say
  "through Limine and mkinitcpio", with no KDE touch step and no warning
  about Hyprland with Limine.
- `./edge_setup.py install`:
  - the code shows on the Edge and the user types it;
  - sudo asks once, and `limine-update` rebuilds the boot images (both
    kernels).
- `sudo bash ~/.local/share/edge-device/root-setup.sh status` should show:
  - boot side limine;
  - both drop-ins;
  - the argument in limine.conf;
  - EDID in each UKI's initramfs;
  - the live parameter set.
- Reboot.

## 2. After the reboot

- The Edge stays dark through boot and login, then the dashboard comes up on
  it as a device.
- Check:
  - the kiosk log: `leased DP-1 through /dev/dri/card0`;
  - root-setup.sh status: the running kernel has the argument;
  - `hyprctl monitors` doesn't list DP-1.
- Touch:
  - it works on the dashboard;
  - taps don't reach the laptop (the shim's grab, new since your test);
  - the touchpad and keyboard don't act on the dashboard;
  - cage holds only the multitouch node.

## 3. Lock, suspend, replug

- **Lock and unlock:** lock-watch logs `watching the screen locker
  (hyprland_lock_notifier_v1)` and `watching for suspends`. The Edge goes dark
  on lock and comes back on unlock.
- **Suspend and wake:** lock-watch logs `suspending: kiosk stopped` before
  the suspend and `resumed` or `unlocked` after. Does Hyprland offer DP-1
  again after wake (unlike GNOME)? Note the time to the dashboard.
- **Unplug and replug:** Hyprland keeps the lease, and cage follows the replug.

## 4. Fallback, both ways

- Clear the live parameter (`printf '\0' | sudo tee
  /sys/module/drm/parameters/edid_firmware >/dev/null`), then replug. The
  launcher stops cage, waits about 4 s, and runs the stock dashboard on DP-1
  as a window.
- Set it again (`printf '%s' 'DP-1:edid/xeneon-edge-nondesktop.bin' | sudo tee
  /sys/module/drm/parameters/edid_firmware >/dev/null`) and replug. Within
  about 2 s the launcher logs `the Edge is a device again` and leases it, with
  no restart.

## 5. Recovery path (look only)

README's "If a monitor goes dark" says for Omarchy: in Limine's menu, boot a
snapshot from before the install, or press `e` on the entry, delete the
argument, and press F10. At one reboot, ask the user to check, without
booting anything changed:
- whether pressing `e` opens an editor on the entry (then Esc out);
- whether a snapshot from before the install is listed.
Report what the keys really are if they differ.

## 6. Uninstall

- `./edge_setup.py uninstall`: sudo asks once and `limine-update` rebuilds.
  `root-setup.sh status` then shows nothing left.
- Reboot. The Edge is an ordinary monitor with the stock dashboard.
- Send the desktop session a short report with timings and anything that
  surprised you.
