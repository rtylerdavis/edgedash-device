# Fedora desktop, Hyprland on AMD: three restarts and everyday use

From 2026-12-15 to 2026-12-18 on the developer's own desktop, the one in [REPORT-fedora-desktop-boot-service.md](REPORT-fedora-desktop-boot-service.md), after its owner moved from KDE Plasma to Hyprland. Fedora 45, Hyprland 0.57.2 (Lua config, started through uwsm 0.24.3), SDDM 0.21.0, kernel 7.3.6-300.fc45, cage 0.3.1, SELinux enforcing, Secure Boot on. Two AMD GPUs (amdgpu): the main monitor on the graphics card (card1, DP-1), the Edge alone on the processor's graphics (card0, DP-3). There was no handoff and no planned round: the times are from the journal. No EDID bytes, serials or output UUIDs are included.

**Short version: the boot service and the lease work with Hyprland on amdgpu.** Device mode had been installed under KDE, and Hyprland took it over with no change to it.

## What was seen

| | Result |
|---|---|
| Restart, 3 times | pass: a device before the login, and the dashboard up by itself |
| Touch | pass (user) |
| Everyday use, games included | pass: the same lease for hours at a time |
| Quiet hours, two nights | pass: the kiosk stopped in the evening and leased the Edge again in the morning |

### From boot

| | First | Second | Third |
|---|---|---|---|
| Service's log | not plugged in, override set for DP-3 | DP-3 non-desktop now | not plugged in, override set for DP-3 |
| Login | 23:25:01 | 23:42:52 | 14:17:48 |
| Leased | 23:25:03.57 | 23:42:54.08 | 14:17:50.66 |
| Dashboard placed | 23:25:04.40 | 23:42:54.86 | 14:17:51.43 |

Both of the service's paths came up, as on KDE (section 3.2 of the other report), and both ended with the Edge as a device.

## Not tried

- **Install and uninstall live.** The install was done under KDE. Hyprland switches live on Intel ([REPORT-omarchy-boot-service.md](REPORT-omarchy-boot-service.md)).
- **Suspend and replug.**
- **The Edge going dark at a lock.** The lock watcher follows Hyprland's own lock signal (`hyprland_lock_notifier_v1`), but this desktop has Edge Dash's `lock_screen` setting on, where the kiosk keeps running and shows a lock screen of its own.
