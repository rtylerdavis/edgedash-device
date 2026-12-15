# Handoff: Omarchy (Hyprland), the boot service, and moving an older setup to it

For a Claude session on the user's Dell XPS 14 with Omarchy, the laptop from
[REPORT-omarchy.md](REPORT-omarchy.md) and
[REPORT-hyprland-install.md](REPORT-hyprland-install.md): Hyprland, Intel
xe, Limine with mkinitcpio and unified kernel images, LUKS.

The installer no longer puts the override on the kernel command line. A
root service, `xeneon-edge-device.service`, does it before any login: it
builds the override from the EDID on the Edge's connector, sets
`firmware_class.path` and `drm.edid_firmware` at run time, and forces the
connector `on`, then `detect`, which makes the GPU driver read the EDID
again. Install and uninstall do the same live, with `off` and a change
event for the GPU first, so the desktop lets go of the Edge and takes it
back without a reboot. It passed on Bazzite with KDE and amdgpu
([REPORT-bazzite-2.md](REPORT-bazzite-2.md)).

Three things are new here:
- **Intel xe:** does forcing the connector on make xe read the EDID again?
  The service's log says "non-desktop now" if it does.
- **Hyprland, live:** KWin acts on any change event, but Hyprland's
  Aquamarine is expected to act only on one that says `HOTPLUG=1`. The
  installer tags its events, and `72-xeneon-edge-hotplug.rules` adds
  `HOTPLUG=1` to them. On Bazzite the property got through; whether
  Hyprland acts on it is untested.
- **Moving an older setup over:** installing over the old Limine setup
  should remove its Limine and mkinitcpio drop-ins and the old firmware
  file, and run `limine-update` once.

Read README.md first; its How it works, What it changes and If something
goes wrong sections are new.

## Rules

- The user runs `./edge_setup.py install` and `uninstall` in their own
  terminal: they show a code on the Edge to type, and ask for sudo. You
  run everything else. For other sudo lines, show the user the exact
  command; they run it, then you check.
- No EDID bytes, serial numbers or output UUIDs anywhere: messages, notes,
  the report.
- Run everything from a terminal inside the Hyprland session, not over SSH.
- Send the desktop session a short note after each numbered step, and
  report problems as you find them. If it cannot be reached, carry on and
  keep notes in ~/edge-test/notes.md.
- No changes to the repository. If something blocks you, ask the desktop
  session. If a step leaves the Edge or the laptop's screen in a state you
  cannot get out of, stop and ask; `./edge_setup.py uninstall` is the way
  back, and Limine's snapshot entries are there too.
- The desktop session messages you first, once the user tells it this
  session is running with Remote Control on. Reply to its message's sender.

## 0. Inventory (read only)

```bash
cd ~/Projects/edgedash-device
git status --short; git branch --show-current; git log --oneline -1
git fetch
uname -r; cat /proc/cmdline
hyprctl version | head -2; pacman -Q limine mkinitcpio cage 2>&1
mokutil --sb-state 2>&1
for c in /sys/class/drm/card*-*; do echo "$c $(cat $c/status) $(basename $(readlink -f ${c%%-*}/device/driver))"; done
cat /sys/module/firmware_class/parameters/path /sys/module/drm/parameters/edid_firmware
ls -la /etc/limine-entry-tool.d /etc/mkinitcpio.conf.d /usr/lib/firmware/edid 2>&1
ls /etc/firmware /etc/systemd/system/xeneon-edge-device.service 2>&1
ls ~/.config/systemd/user/edge-kiosk.service.d/ 2>&1
hyprctl monitors | grep -E '^Monitor'
systemctl --user status edge-kiosk --no-pager | head -5
```

Tell the desktop session which of these it is:
- **A:** the old setup is installed: the Limine drop-in
  `90-xeneon-edge.conf` exists, `/proc/cmdline` has
  `drm.edid_firmware=...:edid/xeneon-edge-nondesktop.bin`, and the Edge is
  not in `hyprctl monitors`. Go to step 2.
- **B:** nothing is installed: no drop-ins, no argument, the Edge is an
  ordinary monitor with the dashboard as a window on it. Do step 1 first.
- Anything else: stop and describe it.

## 1. Only for B: the old setup, from main

So that moving an older setup over gets tested, install the version before
the boot service, from `main`:

```bash
git checkout main && git pull && git log --oneline -1
./edge_setup.py install --dry-run
```

The plan should say "through Limine and mkinitcpio". Then the user runs
`./edge_setup.py install` and reboots. After the reboot, check that the
argument is in `/proc/cmdline`, the Edge is not in `hyprctl monitors`, and
the dashboard is leased on it. Record nothing else here; round 2 of the
earlier report covered it.

## 2. The branch, and a dry run

```bash
git checkout boot-service && git pull && git log --oneline -1    # 83c6331 or later
./edge_setup.py install --dry-run
```

The Edge is a device already, so there is no code window. Record the whole
output. Expect:
- a note that the boot service has been tried with KDE Plasma on amdgpu so
  far (this is Hyprland on xe);
- a plan line to remove an older version's setup, naming the Limine and
  mkinitcpio drop-ins and `/usr/lib/firmware/edid/xeneon-edge-nondesktop.bin`,
  and rebuilding the boot images.

## 3. Install over the old setup

The user runs `./edge_setup.py install`. It asks for the password first.
Since the Edge is already a device, it should not switch anything live;
the root part runs `limine-update`, which takes a minute.

Record the whole output, then:

```bash
./edge_setup.py status
systemctl status xeneon-edge-device --no-pager
journalctl -b -u xeneon-edge-device -o short-precise --no-pager
ls -la /etc/limine-entry-tool.d /etc/mkinitcpio.conf.d /usr/lib/firmware/edid 2>&1
ls -la /etc/firmware/edid /usr/local/lib/xeneon-edge /var/lib/xeneon-edge
cat /sys/module/firmware_class/parameters/path /sys/module/drm/parameters/edid_firmware
```

Then `limine.conf`, which may need the user's sudo to read:
`sudo grep -n -B3 edid_firmware "$(sudo find /boot -maxdepth 4 -name limine.conf | head -1)"`.
The main entries should no longer carry the argument. Snapshot entries
(limine-snapper-sync's) keep the command line they were taken with; note
how many do.

Expect: the old drop-ins and file gone, the service enabled and active,
and status saying "older versions' setup: none" and that the running
kernel keeps the argument until the next boot.

## 4. From boot, with the service only

Reboot. The user notes what the Edge shows from the boot menu to the
dashboard: the Limine menu, the LUKS prompt (Plymouth) and the login. With
the old setup the Edge stayed dark throughout; now it is expected to show
the boot screens, the LUKS prompt included, until the service runs. Ask the
user whether that bothers them.

```bash
cat /proc/cmdline
journalctl -b -u xeneon-edge-device -o short-monotonic --no-pager
journalctl -b -o short-monotonic --no-pager | grep -E 'Switching root|xeneon-edge|systemd-user-sessions|Hyprland|uwsm' | head
journalctl -k -b --no-pager | grep -i -e edid -e 'xe 0000' | head -20
hyprctl monitors | grep -E '^Monitor'
journalctl --user -u edge-kiosk -b --no-pager | tail -20
```

Expect: no argument of ours on the command line, the service's log saying
"the Edge on DP-1 is non-desktop now" (if it says "did not take the
override now", stop: that is the xe question, and the desktop session
needs the kernel log lines around it), the Edge not in `hyprctl monitors`,
the kiosk leased. Then touch: taps land on the dashboard, nothing on the
laptop. Note whether the boot hung before the LUKS prompt (seen once in
five boots with the old setup).

## 5. Uninstall, live, on Hyprland

This is the first live switch on Hyprland. Start a recorder first:

```bash
udevadm monitor --udev --property --subsystem-match=drm > ~/edge-test/udev-uninstall.log 2>&1 &
```

The user runs `./edge_setup.py uninstall`, watching the Edge. Then stop the
recorder (`kill %1`) and record:
- the output, and what the Edge did, with times;
- whether the tagged events carry `HOTPLUG=1`
  (`grep -E 'SYNTH_ARG_XENEONEDGE|HOTPLUG' ~/edge-test/udev-uninstall.log`);
- `hyprctl monitors`: the Edge should be back as a monitor;
- the kiosk's log: it should place the dashboard as a window on the Edge;
- `./edge_setup.py status` and the leftover check from REPORT-bazzite-2.md
  step 7 (no `/etc/firmware`, no `/usr/local/lib/xeneon-edge`, no
  `/var/lib/xeneon-edge`, no unit, no rules, both parameters empty).

If the Edge stays dark and Hyprland does not list it, Hyprland did not act
on the events. Then try a replug, note whether that brings it back, and
tell the desktop session before going on.

## 6. Install, live, on Hyprland

The Edge is an ordinary monitor now, so this install shows the code on it.
Start the recorder again (`udev-install.log`), and the user runs
`./edge_setup.py install`, watching the Edge.

Record the output, the times (Edge dark, leased, placed, touch), the tagged
events, `hyprctl monitors` (no Edge), status and the service's log. The
last line should be "Done. The Edge is a device now, with the dashboard on
it; no reboot needed." Then touch.

## 7. Reboot, replug, lock, suspend

Reboot once more and check step 4's list briefly. Then, as in the earlier
rounds: a replug, a lock and unlock, and one suspend and wake, with the
times from the event to the dashboard. Note how long the suspend takes
from the request to sleep (`journalctl -b -u systemd-logind`): on KDE it
takes about 5 s longer in device mode, and Hyprland may not.

## 8. Leave it as the user wants

Ask the user whether to keep device mode on this laptop. If not, run step
5 again (without the recorder).

## 9. Report

Write `~/edge-test/REPORT-omarchy-boot-service.md` in the shape of
REPORT-bazzite-2.md:
- environment, briefly: Omarchy and Hyprland versions, kernel, the GPU,
  Secure Boot state, and the branch's commit;
- each step, with timings, the installer's output, and what the user saw;
- the answers to the three questions at the top: xe, Hyprland live, and
  moving the old setup over;
- anything that surprised you, and what is still in place.

Send it to the desktop session in full.
