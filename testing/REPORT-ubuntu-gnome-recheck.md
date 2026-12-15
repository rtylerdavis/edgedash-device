# Ubuntu (GNOME), a recheck after the installer's changes

Tested 2026-12-15 on the Dell Precision 3581 from [REPORT-ubuntu-nvidia.md](REPORT-ubuntu-nvidia.md) and [REPORT-gnome-install.md](REPORT-gnome-install.md), following [HANDOFF-ubuntu-gnome-recheck.md](HANDOFF-ubuntu-gnome-recheck.md). Ubuntu 26.04.1, GNOME Shell 50.1 on Wayland, kernel 7.0.0-48-generic, cage 0.2.1, Secure Boot enabled. Intel i915 (Raptor Lake-P) drives the Edge; there is an NVIDIA RTX 2000 Ada beside it. edgedash-device was on `main` at 54d63ff. Edge Dash was updated from ec8c20f to 1436e4a (`test/device-mode-round`) in step 1. **The Edge is on the laptop's other port this time, DP-1** (DP-2 in the earlier rounds). The user ran install and uninstall. No EDID bytes or serials are included.

**Short version: every step passed.** GNOME 50 dropped the Edge after both suspends, and the launcher's workaround brought it back both times with no replug, 2.1 and 3.1 s after unlock. Edge Dash's update fixed touch on the Edge as an ordinary monitor. Declining GNOME's question during uninstall put device mode back. Only wording slips were found (section 3).

The changes the handoff lists:

| Change | Result |
|---|---|
| The password first | works, for install and both uninstalls |
| The code can be typed on the Edge | works. The code window had the focus and the user typed there. Typing it in the terminal was not recorded |
| Uninstall always starts the kiosk again | works: declined, with the lock watcher back on, and completed. Other ways of stopping half way were not tried |
| Edge Dash binds the touchscreen on GNOME | works, and the binding lasted through install, logout and uninstall |
| Edge Dash sets the Edge to 100 % | works, from 125 %, and it was still 100 % after uninstall |

## 1. Steps

| Step | Result |
|---|---|
| 0. Inventory | nothing installed, as expected; DP-1 at 125 % |
| 1. Edge Dash, the Edge as a monitor | pass |
| 2. Install, password first | pass |
| 3. Device mode at work | pass |
| 4. Uninstall, declined and then kept | pass |
| 5. Leave it as the user wants | the user left the choice to the desktop session, as this is a test machine: uninstalled |

### Inventory (step 0)

- No drop-in, lock watcher, installed files or touch rule, and no `<forlease>` in monitors.xml. The user is not in the `input` group.
- The kiosk ran from `~/Projects/EdgeDisplayWidgets-test`, with no local changes. It was placed on DP-1 at 2048x576, which is the Edge at 125 %.

### Edge Dash, with the Edge as an ordinary monitor (step 1)

- **Before the update,** touch on the Edge affected only the laptop's screen (the user's test, passed on by the desktop session).
- **First run of window-rule.sh, 15:17:38:** "touchscreen bound to the Edge" and "scale: the Edge set from 1.25 to 100 %". The user chose Keep Changes.
- **Kiosk restart:** placed on DP-1 2560x720 at 15:18:18.
- **After,** the user tapped the dashboard: touch landed only on it.
- **Second run:** "already bound to the Edge" and "the Edge is at 100 % already". The check for XENEON EDGE in GNOME's setting gave 1.

### Install (step 2)

- **Dry run:** the plan named the files, the kiosk drop-in, the lock watcher, the touch rule and GNOME's for-lease setting. Nothing about a boot service, an override or an older setup.
- **Install, after `sudo -k`:** in order, "sudo may ask for your password now, before anything changes or shows", the password prompt, the code full screen on DP-1, the touch rule with no second prompt, GNOME's question (Keep Changes), and "Done. GNOME keeps DP-1 out of the desktop and the dashboard runs on it; no reboot needed." The user confirmed that the password came first.

| Time | Event |
|---|---|
| 15:21:21.347 | DP-1 gone from the desktop |
| :23.807 | kiosk started on the new setup |
| :24.062 | leased |
| :25.669 | dashboard placed, 4.3 s after DP-1 went |

- Status: method mutter, the Edge set for lease, no monitors.xml warning. Both units active.
- None of `xeneon-edge-device.service`, `/etc/firmware` and `72-xeneon-edge-hotplug.rules` exists in the system.

### Device mode at work (step 3)

The user confirmed touch after the install, both suspends, the replug and the login.

| | From | Dashboard placed |
|---|---|---|
| Lock | unlock, 15:23:19.527 | 1.9 s later |
| Suspend 1 | unlock, 15:24:57.015 | 2.1 s later |
| Suspend 2 | unlock, 15:26:45.924 | 3.1 s later |
| Replug, same port | USB back, 15:28:20.196 | 3.0 s later |
| Logout and login | kiosk started, 15:30:13.268 | 2.7 s later (7.7 s after the session opened) |

- **Lock:** the Edge went dark and the dashboard came back. Edge Dash's own lock screen did not appear; the user believes it is not configured here.
- **Suspend:** both times the kiosk stopped before the kernel's suspend entry. Both times the log then had "GNOME has DP-1 set for lease but does not offer it; applying its display settings again", and the lease came 0.21 and 0.26 s after that line.
- **Replug:** unplugged at 15:28:11.49. GNOME revoked the lease at :15.373, 3.9 s later, and the kiosk exited and was restarted at :18.742. It waited for the offer, leased at :21.512 and was placed at :23.189. No lease was refused this time.
- **Logout:** the Edge showed nothing, with its backlight on. **Login:** the dashboard came up by itself, leased at the first try, without the suspend workaround.
- **window-rule.sh in device mode, 15:31:22:** the binding had the same hash before and after. It said "touchscreen: already bound to the Edge" and "scale: the Edge is not among GNOME's screens, so its scale was left alone". The kiosk kept its lease.

### Uninstall (step 4)

**Declined (Revert).** The password came first, then GNOME's question, then: "GNOME put the display settings back, so Keep Changes was not chosen. Run this again and choose Keep Changes."

| Time | Event |
|---|---|
| 15:32:24.377 | lock watcher, then kiosk, stopping |
| :24.566 | DP-1 off |
| :29.638 | lock watcher started, the kiosk right after |
| :29.816 | leased |
| :31.402 | dashboard placed, 6.8 s after DP-1 went off |

Both units were active, the lock watcher was enabled, and the files, the touch rule and `<forlease>` were still there. No replug was needed, and touch worked. A lock afterwards turned the Edge dark, and the dashboard was back 1.9 s after unlock. The lock watcher coming back is the fix in 9d5e49b.

**Completed (Keep Changes).** The password came first, with no second prompt. "Removed. The Edge is an ordinary monitor again."

- DP-1 off at 15:34:04.675, kiosk started at :09.421, placed as a window at :10.607, 2560x720. That is 5.9 s.
- Status says not installed, step 0's `ls` line finds none of the files, and monitors.xml has no `<forlease>`.
- Touch on the dashboard worked without running window-rule.sh again, and the binding had the same hash as in step 3.

## 2. New on this laptop

- **A real password prompt followed by the code window, on GNOME.** Until now only the CachyOS round (KDE) had seen the two together.
- The Edge on DP-1.
- A declined uninstall, with device mode put back.

## 3. Findings

1. **The code text names only Hyprland.** On GNOME too the code window took the focus, but the text says "If the code window took the keyboard (Hyprland gives it the focus), type it there instead". Fixed in 8b55549, after the round.
2. **Edge Dash: window-rule.sh mixes its units:** "the Edge set from 1.25 to 100 %". The KDE path has the same slip. To be fixed in Edge Dash.

## 4. Smaller things

- **`script` needs `-f`.** Without it the log stayed empty until the `script` session ended. Added to the handoff.
- **gnome-shell logged "An output named 'lease-DP-1' already exists"** once, at 15:33:13.075, three times over in one line, as the lease was taken after an unlock. REPORT-gnome-install.md has the same message for DP-2. No effect was seen.
- **Touchscreen USB:** after the replug it dropped and came back once more at 15:28:26, 3 s after the dashboard was placed. Touch worked afterwards.

## 5. Still in place

- Device mode is uninstalled: no files, units, touch rule or for-lease setting left. The dashboard runs as a window on the Edge, an ordinary monitor on DP-1 at 100 %.
- Edge Dash at 1436e4a on `test/device-mode-round`, with the touchscreen bound to the Edge.
- The clone, on `main` at 54d63ff with no changes.
- The notes and logs in ~/edge-test.
