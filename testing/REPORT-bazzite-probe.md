# Bazzite: can a boot service replace the kernel arguments and the initramfs?

Tested 2026-12-14 on the same laptop and versions as [REPORT-bazzite.md](REPORT-bazzite.md): amdgpu, kernel 7.3.6-ogc4.1.fc45, Plasma and KWin 6.8.4, Plasma Login Manager 6.8.4, SELinux enforcing. The Edge is on DP-1 (card1). The user ran every sudo line. No EDID bytes, serials or output UUIDs are included.

**Short version: yes, on amdgpu.** A small root service that runs before the login screen puts the Edge in device mode with no kernel arguments, no initramfs change and no replug.
- **What makes amdgpu read the override:** writing `on`, then `detect`, to the connector's sysfs `status`. `detect` alone does nothing.
- **Cost at boot:** 1.0 s, nearly all of it a `sleep 1` that a run-time check suggests isn't needed. The Edge shows the boot splash for about 2 s.
- **Live switching also works,** in both directions, with no replug or reboot. KWin has to see the connector go away and come back.
- **Not covered:** one machine, one connector, one boot. i915, xe, NVIDIA and other compositors are untested.

## 1. Part A: live

Setup: the override in /etc/firmware/edid, `firmware_class.path=/etc/firmware` and `drm.edid_firmware=DP-1:edid/xeneon-edge-nondesktop.bin`, all set at run time. `S` is /sys/class/drm/card1-DP-1/status and `U` is /sys/class/drm/card1/uevent.

| Step | Kernel non-desktop | KWin |
|---|---|---|
| Parameters set, nothing else | false | unchanged |
| Method 1: `detect` > S | false | unchanged |
| Method 2: `on` > S, 1 s, `detect` > S | **true** | unchanged, the Edge didn't flicker |
| then `change` > U | true | no reaction, nothing offered for leasing |
| `off`, 3 s, `on`, 1 s, `detect` > S | true | no reaction; the kernel sent no uevent |
| `off` > S, `change` > U, 3 s, `on` > S, 1 s, `detect` > S, `change` > U | true | **drops DP-1 and offers it for leasing** |
| `\0` into edid_firmware, then the same sequence | false | **DP-1 is a desktop output again** |

- **After the switch in:** the Edge was dark, kscreen-doctor listed only eDP-1, and `edge_device.py check` said "leased through /dev/dri/card1: 1 CRTC, 1 connector". The kiosk itself was not run on the lease in this part.
- **After the switch back:** the kiosk logged "target display appeared: DP-1" and "placed on DP-1 2560x720". The dashboard filled the Edge and taps landed on it.
- **Why KWin needs the `off` half (inferred, not read in its source):** it seems to keep an output whose connector stays connected without checking non-desktop again. A missing HOTPLUG property is not the reason: KWin's binaries don't contain that string, and our uevents, which lack it, worked in the last two rows.
- **"No EDID found on connector: DP-1"** is logged at `off` and at a probe while off. It did not appear at `on` or `detect`.
- Method 3 (debugfs) wasn't needed.

## 2. Part B: from boot

Script, run by a oneshot unit with `Before=display-manager.service` and `WantedBy=graphical.target`, through `/usr/bin/sh`:
```
#!/bin/sh
set -eu
c=/sys/class/drm/card1-DP-1
i=0; while [ ! -e "$c/status" ] && [ $i -lt 100 ]; do sleep 0.1; i=$((i+1)); done
echo "edge-probe: waited $((i*100)) ms, before: $(cat $c/status)"
printf '%s' /etc/firmware > /sys/module/firmware_class/parameters/path
printf '%s' 'DP-1:edid/xeneon-edge-nondesktop.bin' > /sys/module/drm/parameters/edid_firmware
echo on > $c/status
sleep 1
echo detect > $c/status
echo "edge-probe: after: $(cat $c/status)"
```
The touch rule and the kiosk drop-in were set up as in round 1, step 4.

| Time | Event |
|---|---|
| 3.681 s | amdgpu initialized, in the initramfs, without the override |
| 4.008 s | Switching root |
| 7.318 s | edge-probe starts ("waited 0 ms, before: connected") |
| 8.331 s | edge-probe finished, exit 0 ("after: connected") |
| 8.504 s | systemd-user-sessions.service starts |
| 8.538 s | plasmalogin.service starts |

- **After login:** /proc/cmdline had none of our arguments, and the booted deployment tracked no files. DP-1 non-desktop, only eDP-1 in kscreen-doctor. Kiosk leased at 21:42:46, placed at 21:42:47, no replug.
- **On the Edge (user):** the Dell/Bazzite splash for about 2 s after the bootloader, dark with the backlight off at the login screen, then the dashboard as soon as they logged in.
- **Kernel log:** no "No EDID found" and no dpcd errors at boot.
- **SELinux:** nothing from the unit or the firmware load. Only tuned_t (mac_admin, twice) and the known brew denials.
- **Touch:** works at both ends, nothing on the laptop.
- **Replug:** USB back 21:45:15.1, leased :17.8, placed :18.4. The service didn't run again; the kernel still applied the override.
- **Suspend:** kiosk stopped and DP-1 off at 21:45:38, s2idle :43 to :52, leased and placed at :56 after the unlock. Still non-desktop.
- **Without the pause:** `on` then `detect` with no `sleep` flipped non-desktop both ways (override cleared: false; restored: true). This was at run time, with the kiosk on the lease, which didn't notice. A boot without the pause is untested.
- **Ordering:** plasmalogin.service and getty@tty1.service both have systemd-user-sessions.service in After, so `Before=systemd-user-sessions.service` should cover both. Not booted with that line.

## 3. Notes for the installer

- **SELinux:** round 1's firmware_load caution (REPORT-bazzite.md, 3.4) now covers the boot load too. The file is read after the policy is loaded, not from the initramfs. Nothing was denied here.
- **Names:** the test hard-codes card1 and DP-1. Card numbers can differ between machines, so the service should look the connector up.
- **rpm-ostree:** nothing was staged, so this costs no deployment and no rollback entry, unlike the kargs path.
- **Correction to round 1:** the three `dpcd_set_link_settings` errors appear on every hotplug of the Edge (5 of 5 that day), including two before any override existed. The override doesn't cause them. Fixed in REPORT-bazzite.md, 3.2.

## 4. A tagged uevent that udev marks as a hotplug

For compositors that act only on change events carrying HOTPLUG=1 (wlroots, and probably Aquamarine; not KWin). A temporary rule:
```
ACTION=="change", SUBSYSTEM=="drm", ENV{SYNTH_ARG_EDGEPROBE}=="1", ENV{HOTPLUG}="1"
```
then `echo "change <a fresh UUID> EDGEPROBE=1" > /sys/class/drm/card1/uevent`.
- **Key names:** `EDGE_PROBE=1` was refused with "Invalid argument", and no event was sent; `EDGEPROBE=1` was accepted. Use letters and digits only.
- **Result:** udev's event for card1 carried both `SYNTH_ARG_EDGEPROBE=1` and `HOTPLUG=1`. It had no CONNECTOR property. KWin re-read the connectors and nothing changed.
- **Not tested:** whether wlroots or Aquamarine act on it. The property is added by udev, so they would have to listen to udev's events rather than the kernel's.
- The rule file is removed.

## 5. Undo

- Drop-in, unit, script, override file, touch rule and the /etc/firmware and /etc/edge-test directories removed. Reboot at 21:49.
- **After it:** no arguments of ours, firmware_class.path empty, no override, no failed units. The kiosk is placed on DP-1 2560x720 as an ordinary window. The user: the dashboard fills the Edge, and taps and swipes land where expected.
- The test machine's copy of the override is deleted.
