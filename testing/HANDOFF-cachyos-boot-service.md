# Handoff: CachyOS (KDE), the boot service on Intel i915, and moving an older setup to it

For a Claude session on the user's Dell Latitude 9430 with CachyOS, the
laptop from [REPORT-cachyos-hyprland.md](REPORT-cachyos-hyprland.md) and
[REPORT-cachyos-kde.md](REPORT-cachyos-kde.md): KDE Plasma, Intel i915,
Limine with mkinitcpio and no unified kernel images (`ENABLE_UKI=no`,
`ENABLE_VERIFICATION`), no kms hook, Plasma Login Manager.

The installer no longer puts the override on the kernel command line. A
root service, `xeneon-edge-device.service`, does it before any login: it
builds the override from the EDID on the Edge's connector, sets
`firmware_class.path` and `drm.edid_firmware` at run time, and forces the
connector `on`, then `detect`, which makes the GPU driver read the EDID
again. Install and uninstall do the same live, with `off` and a tagged
change event for the GPU first, so the desktop lets go of the Edge and
takes it back without a reboot. It passed with KDE on amdgpu
([REPORT-bazzite-2.md](REPORT-bazzite-2.md)) and with Hyprland on Intel xe,
where installing it also moved the older Limine setup over
([REPORT-omarchy-boot-service.md](REPORT-omarchy-boot-service.md)).

New here:
- **Intel i915:** does forcing the connector on make i915 read the EDID
  again? The service's log says "non-desktop now" if it does.
- **KDE on Intel,** live and from boot.
- **Moving the older setup over without unified kernel images:** the
  Limine and mkinitcpio drop-ins and the old firmware file should go, and
  `limine-update` should rebuild the initramfs images and entries without
  them.
- **sudo's password before the code window,** which no round has seen
  yet: step 6 makes sudo forget the password first.

Read README.md first; its How it works, What it changes and If something
goes wrong sections are new.

## Rules

- The user runs `./edge_setup.py install` and `uninstall` in their own
  terminal: they show a code on the Edge to type, and ask for sudo. You
  run everything else. For other sudo lines, show the user the exact
  command; they run it, then you check.
- No EDID bytes, serial numbers or output UUIDs anywhere: messages, notes,
  the report.
- Run everything from a terminal inside the Plasma session, not over SSH.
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

Run this before checking out anything:

```bash
cd ~/Projects/edgedash-device
git status --short; git branch --show-current; git log --oneline -1
git fetch
uname -r; cat /proc/cmdline
plasmashell --version; kwin_wayland --version; pacman -Q limine mkinitcpio cage 2>&1
bootctl status 2>/dev/null | grep -i 'secure boot'
for c in /sys/class/drm/card*-*; do echo "$c $(cat $c/status) $(basename $(readlink -f ${c%%-*}/device/driver))"; done
cat /sys/module/firmware_class/parameters/path /sys/module/drm/parameters/edid_firmware
ls -la /etc/limine-entry-tool.d /etc/mkinitcpio.conf.d /usr/lib/firmware/edid 2>&1
ls /etc/firmware /etc/systemd/system/xeneon-edge-device.service 2>&1
ls ~/.config/systemd/user/edge-kiosk.service.d/ 2>&1
kscreen-doctor -o | grep -E '^Output'
systemctl --user status edge-kiosk --no-pager | head -5
git -C ~/Projects/EdgeDisplayWidgets-test log --oneline -1 2>/dev/null || ls ~/Projects
```

Tell the desktop session which of these it is:
- **A:** the old setup is installed: `90-xeneon-edge.conf` in
  /etc/limine-entry-tool.d, `drm.edid_firmware=...:edid/xeneon-edge-nondesktop.bin`
  in `/proc/cmdline`, and the Edge not in `kscreen-doctor -o`. Go to step 2.
- **B:** nothing is installed, and the Edge is plugged in as an ordinary
  monitor with the dashboard as a window on it. Do step 1 first.
- Anything else, the Edge unplugged included: stop and describe it.

Also say which Edge Dash checkout the kiosk runs from and at which commit.

## 1. Only for B: the old setup, from main

So that moving an older setup over gets tested, install the version before
the boot service, from `main`:

```bash
git checkout main && git pull && git log --oneline -1
```

The user runs `./edge_setup.py install --dry-run` (the plan should say
"through Limine and mkinitcpio"), then `./edge_setup.py install`, and
reboots. After the reboot, check that the argument is in `/proc/cmdline`,
the Edge is not in `kscreen-doctor -o`, and the dashboard is leased on it.

## Edge Dash, while the Edge is a device

If the Edge Dash checkout is behind `origin/test/device-mode-round`,
update it now, while the Edge is a device:
1. fast-forward it;
2. re-run `scripts/window-rule.sh`;
3. restart the kiosk.
Record both commits. If it has local changes, stop and ask instead.

## 2. The branch, and a dry run

```bash
git checkout boot-service && git pull && git log --oneline -1    # ff538d6 or later
```

The user runs `./edge_setup.py install --dry-run`. The Edge is a device
already, so there is no code window. Record the whole output. Expect a
note that the boot service has been tried with KDE Plasma on amdgpu and
Hyprland on xe so far, and a plan line to remove an older version's setup
naming the two drop-ins and `/usr/lib/firmware/edid/xeneon-edge-nondesktop.bin`.

## 3. Install over the old setup

The user runs `./edge_setup.py install`. sudo may ask for the password
first. The Edge is already a device, so nothing switches live; the root
part runs `limine-update`.

Record the whole output, then:

```bash
./edge_setup.py status
systemctl status xeneon-edge-device --no-pager
journalctl -b -u xeneon-edge-device -o short-precise --no-pager
ls -la /etc/limine-entry-tool.d /etc/mkinitcpio.conf.d /usr/lib/firmware/edid 2>&1
ls -la /etc/firmware/edid /usr/local/lib/xeneon-edge /var/lib/xeneon-edge
cat /sys/module/firmware_class/parameters/path /sys/module/drm/parameters/edid_firmware
```

Then the boot side, which needs the user's sudo (the ESP is not readable
otherwise). Have them run:

```bash
conf=$(sudo find /boot -maxdepth 4 -name limine.conf | head -1); echo "$conf"
sudo grep -n edid_firmware "$conf"
for img in $(sudo grep -ioE 'module_path[[:space:]]*[:=][[:space:]]*boot\(\):[^#[:space:]]+' "$conf" | sed -E 's/.*boot\(\)://' | sort -u); do
  echo "$img: $(sudo lsinitcpio "/boot$img" 2>/dev/null | grep -c xeneon)"
done
```

Expect: the old drop-ins and file gone, the service enabled and active,
status saying "older versions' setup: none". In limine.conf, the main
entries should no longer carry the argument; snapshot entries
(limine-snapper-sync's) keep the command line they were taken with, so
note how many do. The images the main entries name should have 0 xeneon
files; snapshot images may still have one.

## 4. From boot, with the service only

Reboot. The user notes what the Edge shows from the boot menu to the
dashboard (the Limine menu, the boot splash, the login screen).

```bash
cat /proc/cmdline
journalctl -b -u xeneon-edge-device -o short-monotonic --no-pager
journalctl -b -o short-monotonic --no-pager | grep -E 'Switching root|xeneon-edge|systemd-user-sessions|plasmalogin' | head
journalctl -k -b --no-pager | grep -i -e edid -e i915 | head -20
kscreen-doctor -o | grep -E '^Output'
journalctl --user -u edge-kiosk -b --no-pager | tail -20
```

Expect: no argument of ours on the command line, the service's log saying
"the Edge on DP-1 is non-desktop now". If it says "did not take the
override now", stop: that's the i915 question, and the desktop session
needs the kernel log around it. Also expect the Edge not in kscreen-doctor
and the kiosk leased. i915 loads after the root switch here (no kms hook),
so note the order of the i915 start and the service. Then touch: taps land
on the dashboard, nothing on the laptop.

## 5. Uninstall, live, on KDE with Intel

```bash
udevadm monitor --udev --property --subsystem-match=drm > ~/edge-test/udev-uninstall.log 2>&1 &
```

The user runs `./edge_setup.py uninstall`, watching the Edge. Then stop the
recorder (`kill %1`) and record:
- the output, and what the Edge did, with times;
- the tagged events (`grep -E 'SYNTH_ARG_XENEONEDGE|HOTPLUG' ~/edge-test/udev-uninstall.log`);
- `kscreen-doctor -o`: the Edge back as a monitor, at what scale;
- the kiosk's log: the dashboard placed as a window on the Edge;
- `./edge_setup.py status`, and that nothing is left: no `/etc/firmware`,
  `/usr/local/lib/xeneon-edge`, `/var/lib/xeneon-edge`, unit or rules, and
  both parameters empty.

If the Edge stays dark and KDE does not list it, try a replug, note whether
that brings it back, and tell the desktop session before going on.

## 6. Install, live, with the password first

The Edge is an ordinary monitor now, so this install shows the code on it.
First have sudo forget the password, so its prompt really comes before the
code window:

```bash
sudo -k
udevadm monitor --udev --property --subsystem-match=drm > ~/edge-test/udev-install.log 2>&1 &
```

The user runs `./edge_setup.py install`. Expect, in order: "sudo may ask
for your password now, before anything changes or shows", the password
prompt, then the code on the Edge with "type this code and press Enter,
here or in the installer's terminal". Ask the user where the keyboard focus
and the pointer were when the code showed, and where they typed it.

Record the output, the times (Edge dark, leased, placed, touch), the tagged
events, `kscreen-doctor -o` (no Edge), status and the service's log. The
last line should be "Done. The Edge is a device now, with the dashboard on
it; no reboot needed." Then touch.

## 7. Reboot, replug, lock, suspend

Reboot once more and check step 4's list briefly. Then: a replug, a lock
and unlock, and one suspend and wake, with the times from the event to the
dashboard. For the replug, note whether KWin revokes the lease again just
after offering it (REPORT-cachyos-kde.md, 3.1). For the suspend, note the
time from the request to sleep (`journalctl -b -u systemd-logind`): on KDE
it was about 5 s in device mode on Bazzite.

## 8. Leave it as the user wants

Ask the user whether to keep device mode on this laptop. If not, run step
5 again (without the recorder).

## 9. Report

Write `~/edge-test/REPORT-cachyos-boot-service.md` in the shape of
REPORT-omarchy-boot-service.md:
- environment, briefly: CachyOS and Plasma versions, kernel, GPU, Secure
  Boot state, the branch's commit, Edge Dash's commit;
- each step, with timings, the installer's output, and what the user saw;
- the answers to the four questions at the top;
- anything that surprised you, and what is still in place.

Send it to the desktop session in full.
