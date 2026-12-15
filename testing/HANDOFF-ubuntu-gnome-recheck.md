# Handoff: Ubuntu (GNOME), a recheck after the installer's changes

For a Claude session on the user's Dell Precision 3581 with Ubuntu, the
laptop from [REPORT-ubuntu-nvidia.md](REPORT-ubuntu-nvidia.md) and
[REPORT-gnome-install.md](REPORT-gnome-install.md): GNOME 50, the Edge on
the Intel GPU (i915), DP-2 last time. A shorter round than those.

GNOME's path makes no boot changes: the Edge is set for lease in GNOME's own
display settings. That has not changed. What has, since the last GNOME
round, is around it, and only the tests have seen it on GNOME:
- **The password first.** Install and uninstall ask for sudo before
  anything changes, and before the code shows on the Edge.
- **The code can be typed on the Edge too,** and the texts say so.
- **Uninstall always starts the kiosk again,** also when it stops half way,
  with the lock watcher back on in that case.
- **Edge Dash** now binds the Edge's touchscreen to the Edge on GNOME, and
  sets the Edge to 100 %. On this laptop, touch on the Edge as an ordinary
  monitor used to land on the laptop's screen
  (REPORT-gnome-install.md, finding 10).

GNOME 50 also drops the Edge after a suspend, which the launcher works
around. Fedora's GNOME 51 never needed that, so this is the only laptop that
tests it.

Read README.md and REPORT-gnome-install.md first.

## Rules

- **Who runs what:** the user runs `install` and `uninstall` in their own
  terminal, as they ask for a code, a password and GNOME's Keep Changes.
  Have them run under `script -qf ~/edge-test/<name>.log`, so you can read
  what happened. You run everything else. For other sudo lines, show the
  user the exact command; they run it, then you check.
- **No EDID bytes or serial numbers** anywhere: messages, notes, the report.
  GNOME's monitor specs, `monitors.xml` and the touchscreen setting carry the
  Edge's serial, so never print them whole.
- Run everything from a terminal inside the GNOME session, not over SSH.
- No changes to the repository. If something blocks you, ask the desktop
  session. `./edge_setup.py uninstall` is the way back.
- The desktop session messages you first, once the user tells it this
  session is running with Remote Control on. Reply to its message's sender,
  with a short note after each numbered step, and problems as you find them.
  If it cannot be reached, carry on and keep notes in ~/edge-test/notes.md.

## 0. Inventory (read only)

```bash
cd ~/Projects/edgedash-device
git status --short; git branch --show-current; git log --oneline -1
uname -r; gnome-shell --version; echo "$XDG_CURRENT_DESKTOP $XDG_SESSION_TYPE"
dpkg -l cage gcc python3-gi 2>/dev/null | awk '/^ii/ {print $2, $3}'
for c in /sys/class/drm/card*-*; do echo "$c $(cat $c/status) $(basename $(readlink -f ${c%%-*}/device/driver))"; done
id -nG | tr ' ' '\n' | grep -x input || echo "not in the input group"
ls ~/.config/systemd/user/edge-kiosk.service.d/ ~/.config/systemd/user/edge-lock-watch.service ~/.local/share/edge-device /etc/udev/rules.d/71-xeneon-edge-touch.rules 2>&1
grep -c '<forlease>' ~/.config/monitors.xml 2>&1
systemctl --user show -P WorkingDirectory -P ActiveState edge-kiosk
journalctl --user -u edge-kiosk -b --no-pager | tail -5
```

`WorkingDirectory` says which Edge Dash checkout the kiosk runs from. Give
its branch, its commit, and whether it has local changes.

The last round ended uninstalled. Expect no drop-in, lock watcher, installed
files or touch rule, and the dashboard as a window on the Edge. If device
mode is installed, or the Edge is not connected, stop and say so.

## 1. Edge Dash, with the Edge as an ordinary monitor

1. Before updating, the user taps the dashboard: note where the taps land.
2. In the Edge Dash checkout, `git fetch`, then fast-forward to
   `origin/test/device-mode-round` (1436e4a or later). If it has local
   changes, stop and ask.
3. Run `scripts/window-rule.sh` and record its lines. Expect
   `touchscreen bound to the Edge`, or `already bound`, and `scale: the Edge
   is at 100 % already`. If it changed the scale, GNOME asks; the user
   chooses Keep Changes.
4. Run `systemctl --user restart edge-kiosk`. Its log should say `placed on
   DP-2`.
5. The user taps again, in the middle and at both ends: taps should land on
   the dashboard and nothing on the laptop.
6. Run `scripts/window-rule.sh` again: `already bound to the Edge`.

Check that GNOME kept the binding without printing it. This should give 1:

```bash
gsettings get org.gnome.desktop.peripherals.touchscreen:/org/gnome/desktop/peripherals/touchscreens/27c0:0859/ output | grep -c 'XENEON EDGE'
```

## 2. Install, with the password first

```bash
cd ~/Projects/edgedash-device
git fetch && git checkout main && git pull && git log --oneline -1
```

The desktop session says which commit to expect.

1. The user runs `./edge_setup.py install --dry-run`. The plan should name
   GNOME's for-lease setting and the touch rule, and nothing about a boot
   service, an override or an older version's setup.
2. The user runs `sudo -k`, which makes sudo forget the password, then
   `./edge_setup.py install`, both inside the same `script` session.

Expect, in order:
- "sudo may ask for your password now, before anything changes or shows",
  then the password prompt, with nothing on the Edge yet;
- the code, full screen on the Edge. Ask the user where the keyboard focus
  was, and where they typed it. Both the Edge and the terminal should work;
- no second password prompt;
- GNOME's question; the user chooses Keep Changes;
- "Done. GNOME keeps DP-2 out of the desktop and the dashboard runs on it;
  no reboot needed."

Then:

```bash
./edge_setup.py status
systemctl --user is-active edge-kiosk edge-lock-watch
journalctl --user -u edge-kiosk --since -3min -o short-precise --no-pager | grep -E 'leased|placed|offer|revoked'
ls /etc/systemd/system/xeneon-edge-device.service /etc/firmware /etc/udev/rules.d/72-xeneon-edge-hotplug.rules 2>&1
```

Expect method mutter, the Edge set for lease and no monitors.xml warning,
both units active, and **none of the three files in the last line**: they
belong to the KDE and Hyprland path.

## 3. Device mode at work

Record the time from each event to `placed on` in the kiosk log, and ask
the user whether touch worked each time.

1. **Touch:** taps land on the dashboard, nothing on the laptop.
2. **Lock and unlock:** the Edge goes dark, then the dashboard is back. If
   this Edge Dash has its `lock_screen` setting on, the dashboard keeps
   running and shows its own lock screen instead; say which.
3. **Suspend and wake, twice.** After each unlock, expect `GNOME has DP-2 set
   for lease but does not offer it; applying its display settings again` in
   the kiosk log, then the lease, with no replug.
4. **Replug** into the same port. A refused lease that is asked for again is
   expected.
5. **Logout and login:** the dashboard comes up on the Edge by itself.
6. **window-rule.sh in device mode:** hash the touchscreen binding, run Edge
   Dash's `scripts/window-rule.sh`, and hash it again. The two must match. On
   KDE an older version of this script wiped the binding here.

```bash
gsettings get org.gnome.desktop.peripherals.touchscreen:/org/gnome/desktop/peripherals/touchscreens/27c0:0859/ output | sha256sum
```

## 4. Uninstall, declined first

1. The user runs `./edge_setup.py uninstall`, and at GNOME's question
   chooses **Revert** (or lets it run out). Expect a message that Keep
   Changes was not chosen, and device mode back as it was. Check:
   - `systemctl --user is-active edge-kiosk edge-lock-watch` says active
     twice, and `systemctl --user is-enabled edge-lock-watch` says enabled;
   - the dashboard is on the Edge, through the lease. If the Edge stays black
     or frozen, note what the kiosk log says, replug it, and tell the desktop
     session before going on;
   - a lock still turns the Edge dark.
2. The user runs `./edge_setup.py uninstall` again and chooses Keep Changes.
   The dashboard should come back as a window on the Edge. Check that `status`
   shows nothing left, step 0's `ls` line finds none of its files, and
   `monitors.xml` has no `<forlease>` for the Edge.
3. The user taps the Edge: the binding from step 1 should have held.

## 5. Leave it as the user wants

Ask whether device mode should stay on. If so, the user installs it once
more.

## 6. Report

Write `~/edge-test/REPORT-ubuntu-gnome-recheck.md` in the shape of
REPORT-cachyos-boot-service.md:
- environment, briefly, with both repositories' commits;
- each step, with timings and what the user saw;
- the five changes listed at the top, each as works or not;
- anything that surprised you, and what is still in place.

Send it to the desktop session in full.
