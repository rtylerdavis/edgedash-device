# Handoff: test device mode on Fedora Workstation (GNOME)

For a Claude session on one of the user's laptops with a fresh Fedora
Workstation: stock GNOME, GDM and SELinux, the way most Fedora users have
it. The aim is the same tested list as the other rounds, for Edge Dash's
maintainer. Device mode on GNOME uses GNOME's own for-lease setting, with no
boot changes (testing/REPORT-ubuntu-nvidia.md section 10). Ubuntu's GNOME
round (testing/REPORT-gnome-install.md) found most of what GNOME does
differently; this round shows whether stock GNOME on Fedora behaves the
same.

Read README.md, testing/REPORT-gnome-install.md and
testing/REPORT-ubuntu-nvidia.md section 10 first. They answer most
questions.

## Rules

- No EDID bytes or serial numbers anywhere: messages, notes, the report.
  GNOME's monitor specs and `monitors.xml` carry the Edge's serial, so don't
  print them whole.
- Run everything from a terminal inside the desktop session, not over SSH.
- Anything that needs sudo beyond the steps below goes to the user first.
- The desktop session that wrote this messages you first, once the user
  tells it this session is running with Remote Control on. Don't look for it
  by name: its name on its own machine is not the one other machines see.
  Reply to its message's sender. If nothing has come by the end of step 0,
  ask the user to tell the desktop session.
  Send it a short note after each numbered step. Report problems as you find
  them, not at the end. If it cannot be reached, carry on and keep notes in
  ~/edge-test/notes.md.
- The installer needs a real terminal: it asks for the code shown on the
  Edge, sudo asks for the password, and GNOME asks to keep the display
  settings. Claude Code's `!` gives it no input, so the user runs `install`
  and `uninstall` in a terminal, under `script -q ~/edge-test/<name>.log` so
  you can read what happened. Fedora Workstation comes without `script`:
  it is in `util-linux-script`.
- When the desktop session pushes a fix during the test, `git pull` and then
  `./edge_setup.py update`. The drop-in runs the copy in
  `~/.local/share/edge-device`, not the clone, and `update` refreshes it
  without the root part. Edge Dash fixes need a `git pull` in its clone and
  a kiosk restart.

## 0. Inventory (read only)

Send the desktop session a summary of:
- `cat /etc/os-release`, `uname -r`, `gnome-shell --version`, and `echo
  $XDG_CURRENT_DESKTOP $XDG_SESSION_TYPE`;
- each connected connector with its GPU driver: `for c in
  /sys/class/drm/card*-*; do echo "$c $(cat $c/status)
  $(basename $(readlink -f ${c%%-*}/device/driver))"; done`;
- `getenforce` (SELinux), and whether the user is in the `input` group;
- whether `cage`, `gcc` and `python3-gobject` are installed (`rpm -q`).

If the Edge hangs off an NVIDIA GPU, stop and tell the desktop session: the
installer refuses that, and it would be a separate round.

## 1. Edge Dash from the fixes' test branch

With the Edge plugged in as an ordinary monitor:

```bash
git clone -b test/device-mode-round https://github.com/rtylerdavis/EdgeDisplayWidgets ~/Projects/EdgeDisplayWidgets-test
~/Projects/EdgeDisplayWidgets-test/scripts/install.sh
```

`install.sh` names the dnf packages it needs. Install them with the user's
OK and run it again; note exactly what it named, and whether it used
Fedora's PySide6 or fell back to PyPI's. Then check, and report each as
works or not:
- **Heartbeat strip:** its clock and connection dot show (note `rpm -q
  qt6-qtbase`).
- **Placement:** the kiosk lands full screen on the Edge, not on the laptop's
  screen.
- **Touch:** the installer's "Window rule" step now binds the Edge's
  touchscreen to the Edge, which is new and untried on GNOME. It should log
  `touchscreen bound to the Edge`, and a tap on the dashboard should reach
  it, not the laptop's screen (on Ubuntu touch went to the laptop). GNOME
  keeps the binding with the Edge's serial, so check it without printing it:
  `gsettings get
  org.gnome.desktop.peripherals.touchscreen:/org/gnome/desktop/peripherals/touchscreens/27c0:0859/
  output | grep -c 'XENEON EDGE'` prints 1. `scripts/window-rule.sh` run
  again says `already bound`. Log out and in: touch still reaches the Edge.
  If the step logged anything else, send the desktop session its lines.
- **Laptop without the Edge:** unplug the Edge, reboot and log in. The kiosk
  must not cover the laptop's screen; it waits in a small window. Plug the
  Edge in again, and it goes full screen there.
- **Staying on the Edge across suspends:** with the Edge as an ordinary
  monitor, suspend and wake the laptop two or three times. The kiosk must
  stay full screen on the Edge. If GNOME moves it, the kiosk log says `the
  desktop moved the window to ...; placing it on ... again` and it goes back.
- **Logout:** log out and in with `edge-dashboard.service` running. Apps
  should open at once, with no portal timeouts or `TransactionIsDestructive`
  in the journal.

## 2. Install device mode

```bash
git clone https://github.com/rtylerdavis/edgedash-device ~/Projects/edgedash-device
cd ~/Projects/edgedash-device
./edge_setup.py install --dry-run
./edge_setup.py install
```

- **Dry run:** the plan should name GNOME's for-lease setting and no boot
  changes. Note any warnings, and the packages it offers (dnf).
- **Install:**
  - The code shows on the Edge; the user types it in the terminal.
  - sudo asks once, for the touch rule.
  - GNOME asks whether to keep the display settings; the user chooses Keep
    Changes.
  - The dashboard moves onto the Edge with no reboot, and the lock watcher
    is active at once (`systemctl --user is-active edge-lock-watch`).
- `./edge_setup.py status` shows method mutter, the Edge "set for lease in
  GNOME", and no warning about monitors.xml.
- SELinux: `sudo ausearch -m avc -ts recent` (or `journalctl -b | grep -i
  avc`) should show no denials for cage, the kiosk or the shim. Note any.

## 3. Device mode at work

- **Lease:** the kiosk log (`journalctl --user -u edge-kiosk -b`) shows
  `leased <connector> through /dev/dri/cardN` and `placed on`.
- **Touch:** it works on the dashboard, and taps don't reach the laptop's
  screen. cage holds only the touchscreen node (`ls -l /proc/$(pgrep -x
  cage)/fd | grep input`).
- **Lock and unlock:** the Edge goes dark on lock and comes back on unlock.
  The lock watcher's log names org.gnome.ScreenSaver.
- **Idle blank:** set `org.gnome.desktop.session idle-delay` to 60 and
  `org.gnome.desktop.screensaver lock-enabled` to false, wait, wake, then
  restore both. The Edge goes dark with the laptop and comes back.
- **Suspend and wake:** the lock watcher logs `suspending: kiosk stopped`.
  After waking and unlocking, the kiosk log shows `GNOME has <connector> set
  for lease but does not offer it; applying its display settings again`,
  then the lease, with **no replug**. Note the time.
- **Unplug and replug,** two or three times: the dashboard comes back. A
  refused lease right after a replug is expected and retried (`the
  compositor refused to lease ...; asking again`).
- **Logout and login:** the dashboard comes up on the Edge after login. Note
  what the GDM login screen shows on the Edge, and where touches on it go.
- **cage's `Atomic commit failed: Device or resource busy`:** short bursts
  after GNOME changes its screens are known and harmless. Note them; report
  a steady run, or any flicker.

## 4. Fallback and GNOME Settings

The installer's own helper switches the Edge, saved, with GNOME's Keep
Changes prompt each time (the user answers it):

```bash
cd ~/.local/share/edge-device
python3 -c 'import edge_mutter; edge_mutter.set_for_lease("DP-x", False, persistent=True)'   # an ordinary monitor
python3 -c 'import edge_mutter; edge_mutter.set_for_lease("DP-x", True, persistent=True)'    # for lease again
```

Replace DP-x with the Edge's connector. Don't use the unsaved form
(`persistent=False`) while the dashboard is on the lease: GNOME then cannot
draw on the Edge until a replug, a known GNOME bug
(testing/REPORT-gnome-install.md, finding 8).

- **To an ordinary monitor:** after about 4 s the launcher runs the kiosk
  the old way, full screen on the Edge (not on the laptop). Touch should
  reach the dashboard, through the binding from step 1.
- **Back to the lease:** the launcher logs `the Edge is a device again` and
  leases it within a few seconds.
- **GNOME Settings:** with the dashboard on the lease, change the laptop
  screen's scale in Settings > Displays and choose Keep Changes. The Edge
  freezes, and about 30 s later the launcher sets it for lease again (`... is
  still switched off ...; setting it for lease again, not saved`) and the
  dashboard is back. `status` then warns that monitors.xml lost it, and
  `./edge_setup.py install` (in a terminal) saves it again without a code.
  Set the scale back the same way, and install once more.

## 5. Uninstall and report

- `./edge_setup.py uninstall` in a terminal. GNOME asks to keep the display
  settings again; Keep Changes. No reboot.
- Then confirm: `status` shows nothing left, and the Edge is an ordinary
  monitor with the dashboard full screen on it.
- Write `~/edge-test/REPORT-fedora-gnome.md` in the shape of
  testing/REPORT-cachyos-hyprland.md:
  - environment;
  - each step, with timings;
  - the Edge Dash fixes, as works or not;
  - anything that surprised you, and anything that differed from Ubuntu's
    GNOME round.
- Send it to the desktop session in full.
