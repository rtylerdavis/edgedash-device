# Handoff: test the GNOME install on the Ubuntu laptop

For the Claude session on the Ubuntu 26.04 laptop (GNOME 50.1, the Edge on
DP-2, Intel i915), which ran HANDOFF-ubuntu-nvidia.md. The `hyprland` branch
now installs device mode on GNOME with GNOME's own for-lease setting (as in
section 10 of REPORT-ubuntu-nvidia.md), with no EDID override and no boot
changes. This checks the real install, end to end.

## Rules

As before:
- No EDID bytes or serial numbers anywhere: messages, notes, the report.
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

On this machine (Qt 6.10, GNOME) four of the fixes apply. Report each as
works or not, with the log line:
- **Install check:** on a clean install without the `qml6-module-*` packages,
  `install.sh` should stop and name them. Install them, run it again, and it
  goes through. On a machine that already has them it just says "fits".
- **Heartbeat strip:** the strip at the edge of the dashboard shows its clock
  and connection dot. Before the fix it was empty on Qt 6.10.
- **Window placement:** with Edge Dash as an ordinary window (before device
  mode is installed, or after the uninstall), the kiosk lands full screen on
  the Edge, not on the laptop's screen.
- **Logout:** log out with `edge-dashboard.service` running (no need to stop
  it any more), then in again. Apps should open at once. The journal should
  show no `TransactionIsDestructive` and no portal timeouts.
- **Staying on the Edge across suspends:** with the Edge as an ordinary monitor
  (before device mode is installed, or after the uninstall), suspend and wake
  the laptop two or three times. The kiosk must stay full screen on the Edge.
  If GNOME moves it, the kiosk log says `the desktop moved the window to ...;
  placing it on ... again` and it goes back.

## 0. Start clean

- `git fetch && git checkout hyprland && git pull` in ~/Projects/edgedash-device.
  The `hyprland` branch has the GNOME code too, plus the installer's package
  prompt.
- Nothing from the earlier tests should be left over. Check:
  - no drop-in in `~/.config/systemd/user/edge-kiosk.service.d/`;
  - no `/etc/udev/rules.d/71-xeneon-edge-touch.rules`;
  - an empty `/sys/module/drm/parameters/edid_firmware`;
  - no for-lease entry in `~/.config/monitors.xml`.
- The Edge is an ordinary monitor with the stock dashboard on it.
- Don't install packages by hand: the installer offers to install what is
  missing (cage, a compiler, PyGObject) with apt and asks first. Note whether
  it offered anything, and whether that worked.

## 1. Install

- `./edge_setup.py install --dry-run`: the plan should name GNOME's steps
  (the touch rule, the for-lease setting, a kiosk restart) and no boot ones.
- `./edge_setup.py install`:
  - the code shows on the Edge and the user types it;
  - sudo asks once, for the touch rule;
  - GNOME's "keep these display settings?" prompt appears, and the user
    chooses Keep Changes;
  - the dashboard ends up on the Edge as a device, with no reboot.
- Then check:
  - `./edge_setup.py status` (method mutter, DP-2 set for lease in GNOME);
  - the kiosk log: `leased DP-2 through /dev/dri/card1`;
  - `~/.config/monitors.xml` has the for-lease entry (don't print the serial);
  - touch works on the dashboard, and taps don't reach the laptop.

## 2. Lock, idle blank, suspend

lock-watch is the installed unit now (`edge-lock-watch.service`).
- **Lock and unlock:** the Edge goes dark and comes back.
- **Idle blank:** set idle-delay to 60 and lock-enabled to false, then restore
  both. The Edge goes dark with the laptop and comes back.
- **The dashboard's own lock screen:** if Edge Dash's `lock_screen` setting
  is on (ask the user), the kiosk keeps running through a lock. GNOME then
  switches every screen off about a second after the lock, the Edge
  included, and only the 10 s switched-off restart brings it back. Expected:
  the Edge dark for about 10 to 12 s, then the dashboard's lock screen.
  Note the gap, and whether GNOME switches it off again while locked.
- **Suspend and wake:** after the unlock the kiosk log should show
  `GNOME has DP-2 set for lease but does not offer it; applying its display
  settings again`, then the lease, with the dashboard back within a few
  seconds and **no replug**. This is the main new behaviour. Note the time
  from the unlock to `placed on DP-2`.

## 3. Replug and login

- **Unplug and replug:** the dashboard comes back by itself.
- **Logout and login:** with `edge-dashboard.service` running, as in the
  Edge Dash logout check above (the test branch fixes the portal race). At
  login the dashboard should come up on the Edge by itself (GNOME offers DP-2 twice at startup; the launcher picks
  card1). Note what the GDM greeter shows on the Edge.

## 4. Fallback

- `python3 ~/edge-test/forlease.py unlease DP-2` (temporary): the kiosk
  should log `the Edge is an ordinary monitor (not set for lease in GNOME)`,
  wait about 4 s, then run the stock dashboard on the Edge as a window.
- `python3 ~/edge-test/forlease.py lease DP-2` (temporary): within about 2 s
  the launcher logs `the Edge is a device again` and leases it again.

## 5. Uninstall

- `./edge_setup.py uninstall`:
  - GNOME's prompt appears again (Keep Changes), and the Edge comes back into
    the layout at 100%;
  - sudo asks once, for the touch rule;
  - the stock dashboard runs on the Edge as a window.
- Then check that `status` shows nothing installed and that monitors.xml has
  no for-lease entry.
- Leave the laptop like that. Send the desktop session a short report with
  timings and anything that surprised you.
