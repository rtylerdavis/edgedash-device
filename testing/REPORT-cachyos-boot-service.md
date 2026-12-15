# CachyOS (KDE), the boot service on Intel i915, and moving an older setup to it

Tested 2026-12-15 on the Dell Latitude 9430 from [REPORT-cachyos-hyprland.md](REPORT-cachyos-hyprland.md) and [REPORT-cachyos-kde.md](REPORT-cachyos-kde.md), following [HANDOFF-cachyos-boot-service.md](HANDOFF-cachyos-boot-service.md). CachyOS (rolling), KDE Plasma and KWin 6.8.4, kernel 7.3.8-1-cachyos, Intel i915 (Alder Lake), Limine 12.11.3 with mkinitcpio 42.2, no unified kernel images, cage 0.3.1, Secure Boot disabled. The old setup came from `main` at ec76e28; everything after it ran on `boot-service` at 87d08d6. Edge Dash was updated from 05d28ab to 38c36b2 after step 1. The Edge is on DP-1 (card1). The user ran install and uninstall. No EDID bytes, serials or output UUIDs are included.

**Short version: the installer works end to end with KDE on i915.** The boot service made the Edge a device on both boots that relied on it. Install and uninstall both switched the Edge live, with no reboot or replug. Installing over the old Limine setup removed all of it. The one fault found is in Edge Dash: its touch binding fails if it is set while the Edge is a device (3.1).

The handoff's four questions:

- **Intel i915: yes.** Forcing the connector on makes i915 read the EDID again. "the Edge on DP-1 is non-desktop now" was logged on both boots and in the live install.
- **KDE on Intel, live and from boot: yes.** KDE let go of the Edge and took it back without a replug, and came up without it on both boots.
- **Moving the older setup over without unified kernel images: yes.** Both drop-ins and the old firmware file are gone. No Limine entry has the argument, and no image has the override.
- **sudo's password before the code window: yes.** After `sudo -k`, the prompt came before the code. The user: "much smoother process with the password first."

## 1. Steps

| Step | Result |
|---|---|
| 0. Inventory | the Edge was unplugged at first; with it plugged in, case B |
| 1. The old setup, from `main` | pass |
| Edge Dash update, between steps 1 and 2 | done, 05d28ab to 38c36b2 |
| 2. Branch and dry run | pass |
| 3. Install over the old setup | pass |
| 4. From boot, service only | pass |
| 5. Uninstall, live | pass; touch landed on the laptop until the binding was set again (3.1) |
| 6. Install, live, password first | pass |
| 7. Reboot, replug, lock, suspend | pass |
| 8. Leave it as the user wants | the user left the choice to the desktop session, as this is a test machine: uninstalled, testing the Edge Dash fix on the way (6) |

### Inventory (step 0)

- Nothing of either setup: no drop-ins, argument, service or kiosk drop-in, and both parameters empty. `/etc/limine-entry-tool.d` and `/usr/lib/firmware/edid` were there but empty.
- **The small window at boot** that the user had noticed: the Edge was unplugged. The kiosk started at 12:30:02 and logged "no output matching '2560x720' yet; waiting in a window".
- Plugged in at 12:33:23, it was placed at :23.524, lost DP-1 at :23.659, and was placed again at :24.928. DP-1 was 2560x720 at scale 1.
- Touch on the Edge landed on the laptop's screen (Edge Dash 05d28ab).

### The old setup (step 1)

- The dry run's plan said "through Limine and mkinitcpio".
- After the reboot: the argument on `/proc/cmdline`, only eDP-1 in kscreen-doctor, the dashboard on the leased DP-1. Touch worked.

### The Edge Dash update

With the Edge as a device: fast-forward to 38c36b2, `scripts/window-rule.sh`, kiosk restart (DP-1 off at 12:38:26.987, placed at :28.011). The script said "touchscreen bound to the Edge (DP-1)"; see 3.1. Touch in device mode still worked.

### Dry run (step 2)

As the handoff expects: the note about Hyprland on xe and KDE on amdgpu, "already set up as a device; this updates the files", no code window, and a plan line naming both drop-ins and the old firmware file.

### Install over the old setup (step 3)

About 21 s by the user's prompt, password included, exit 0.

| Time | Event |
|---|---|
| 12:40:30.085 to .139 | service: "non-desktop already" |
| :46.676 | DP-1 off, as the kiosk restarts |
| :46.848 | leased |
| :47.671 | dashboard placed |

- `limine-update` rebuilt linux-cachyos-lts and linux-cachyos with only `10-limine-snapper-sync.conf`.
- Status: "older versions' setup: none", and a line that the running kernel keeps the argument until the next boot.
- The two folders named in step 0 are gone as well, which is deliberate: an older install created them, and nothing else owns them.
- **limine.conf:** 0 lines with `edid_firmware`. The 8 snapshots listed are from December 11 and 12, before step 1, so a snapshot that carries the argument was not tested.
- **Images:** 0 xeneon files in linux-cachyos, linux-cachyos-lts and the four `limine_history` images. All six were readable.

### From boot (steps 4 and 7)

Step 4, in seconds since boot, with nothing of ours on the command line:

| | Step 4 (12:42:29) |
|---|---|
| Switching root | 2.247 |
| i915 initialized | 3.192 |
| i915 framebuffer | 3.292 |
| Service starts | 14.500 |
| "non-desktop now" | 14.607 |
| Service finished | 14.612 |
| systemd-user-sessions starts | 15.558 |
| plasmalogin | 15.785 |
| Kiosk started | 24.490 |
| Leased | 24.667 |
| Dashboard placed | 26.080 |

- **What the user saw in step 4:** "there was a very brief flash during the loading spin and then it went black again on the lock screen, pretty much as expected." They did not mention the Limine menu.
- Nothing about the EDID from i915 in the kernel log.
- **Step 7's boot:** "non-desktop now" at 12:50:10.425, user sessions from :11.098, kiosk started at :32.072, leased at :32.241, placed at :33.714. The user put the wait for the dashboard at about 5 s, the longest of step 7.

### Uninstall, live (step 5)

8 s by the prompt, exit 0.

| Time | Event |
|---|---|
| 12:44:56.881 | DP-1 off, as the kiosk stops |
| :57.484 | service stopped |
| :57.83 | first tagged event, `HOTPLUG=1` |
| 12:45:00.96 | second tagged event, `HOTPLUG=1` |
| :01.895 | kiosk started |
| :02.535 | dashboard placed as a window |

The udev times are converted from monotonic ones (148.305 and 151.437), so they are good to about 0.1 s.

- **From off to the dashboard:** 5.7 s. The user saw about 5 s of dark.
- DP-1 came back at 1463,0, 2560x720, scale 1.
- **Nothing left:** override, service, state, udev rules, drop-in, lock watcher and installed files are gone, and both parameters are empty.

### Install, live (step 6)

After `sudo -k`. The log runs from 12:47:22 to :35, exit 0. In order: "sudo may ask for your password now, before anything changes or shows", the password prompt, the code on DP-1.

| Time | Event |
|---|---|
| 12:47:30.857 | root part starts |
| :31.85 | first tagged event, `HOTPLUG=1` (monotonic 302.331) |
| :31.888 | DP-1 gone from KDE |
| :34.907 to .996 | service: "non-desktop already" |
| :34.95 | second tagged event, `HOTPLUG=1` (monotonic 305.432) |
| :35.267 | leased |
| :36.215 | dashboard placed, 4.3 s after DP-1 went |
| :37.164 | touchscreen's USB device back |

- The user typed the code with the Edge's window in focus. Where the pointer was is not known.
- The last line was "Done. The Edge is a device now, with the dashboard on it; no reboot needed." Touch worked.

### Replug, lock, suspend (step 7)

| | From | Dashboard placed |
|---|---|---|
| Replug, same port | USB back, 12:50:49.705 | 7.4 s later |
| Lock | kiosk started on unlock, 12:51:18.801 | 1.0 s later |
| Suspend | kiosk started on unlock after the wake, 12:51:51.585 | 1.0 s later |

- **Replug: KWin does revoke the lease again just after offering it.** Leased at :50.559, revoked at :50.850, 0.29 s later. The kiosk then exited, restarted at :56.108, leased at :56.216 and was placed at :57.092. That second try is most of the 7.4 s.
- **Lock:** DP-1 off at 12:51:07.541, as the kiosk stopped.
- **Suspend: 5.2 s from request to sleep,** as on Bazzite. Requested at 12:51:30.154, DP-1 off at :30.275, kiosk stopped at :30.298. At :35.356 logind logged that KWin's delay lock was still active and "inhibitor timeout is reached", with s2idle at :35.400. Awake again at :48.947.
- The user: "all tests went as expected. touch and device mode continue to work as desired."

## 2. New on this laptop

- **The password before the code window** (9aa7104) is now tested with a real prompt and a code window together, which REPORT-omarchy-boot-service.md 3.3 left open.

## 3. Findings

1. **Edge Dash: window-rule.sh reports a touch binding that KWin did not keep.** Edge Dash 38c36b2, from dc55d3f's `map_touch_kwin`.
   - 12:38, the Edge a device: the script said "touchscreen bound to the Edge (DP-1)".
   - After step 5's uninstall: KWin's `outputName` for the touchscreen was empty, kcminputrc had `OutputUuid=` with no value, and touch landed on the laptop.
   - 12:46:07, the Edge a monitor: the same script again. `outputName` was "DP-1", `OutputUuid` was set and matched DP-1, and the user confirmed that touch landed on the Edge.
   - Cause: the script looks for the connector in sysfs only and takes busctl's exit status as success, so it sets a screen KWin does not have. kcminputrc was not looked at between the two runs, so that KWin emptied it at 12:38 is inferred.
   - Fixed during the round in Edge Dash 075c76d (`fix/touch-mapping`), merged into `test/device-mode-round` as 1436e4a: it binds only when kscreen-doctor lists the connector, and reads `outputName` back after setting it. Tried at the end of the round (section 6).
   - The handoff's order, updating Edge Dash while the Edge is a device, leads straight into this.
   - A good binding survived step 6's switch to device mode: kcminputrc still had an `OutputUuid` after it.
2. **The service starts late on this laptop.** i915 had the Edge as an ordinary monitor for about 11.4 s in step 4 before the service ran. The service waits for basic.target, and sysinit.target came 12.0 s into userspace. `systemd-analyze blame` has drm-cards-wait.service at 10.9 s and boot.mount at 10.6 s. drm-cards-wait is a generated unit of this system, not ours; why it takes that long was not looked into. User sessions started at 14.8 to 15.9 s on the three boots before as well. The service still finished about 1 s before the login screen's units started.

## 4. Smaller things

- **A kernel warning in the replug,** at 12:50:52.690: `typec_altmode_update_active` in drivers/usb/typec/class.c:311, from ucsi's poll worker. It came once, and the previous eight boots have none. The Edge worked afterwards. It is in the kernel's Type-C code; whether the replug alone causes it was not tested.
- **A later hotplug event** without our tag came 9.9 s after the second tagged one in step 5 and 10.0 s after it in step 6, as on Omarchy.
- **Touchscreen USB:** it drops and comes back when the Edge switches, and cage picked it up every time. At the first plug-in it came back about 3.9 s after the kiosk's final placement.

## 5. Still in place

- Device mode is uninstalled: no files, service, rules or state left, and both parameters empty.
- Edge Dash at 1436e4a on `test/device-mode-round`, with the touchscreen bound to the Edge.
- The clone, on `boot-service` at 87d08d6 with no changes, and the notes, logs and check scripts in ~/edge-test.

## 6. Addendum: the Edge Dash touch fix (1436e4a)

`OutputUuid` was compared by hash only, and had the same hash at every check below.

| | Edge | Result |
|---|---|---|
| Before the update | device | `OutputUuid` set, `outputName` empty |
| 12:56:43, window-rule.sh at 1436e4a | device | "Plasma does not show the Edge as a screen, so it was not bound; run this script again with the Edge as a monitor"; `OutputUuid` unchanged |
| Kiosk restart | device | placed at 12:56:44.941; `OutputUuid` unchanged |
| Uninstall, 12:57:33 to :38, exit 0 | monitor | DP-1 off at :33.483, placed as a window at :39.265, 5.8 s; `outputName` "DP-1" by itself, `OutputUuid` unchanged |
| Tap test, before any script | monitor | taps land on the Edge (user) |
| 12:58:03, window-rule.sh again | monitor | "touchscreen: already bound to the Edge (DP-1)", "scale: the Edge is at 100 % already"; `OutputUuid` unchanged |
