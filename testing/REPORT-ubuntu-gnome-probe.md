# The probe on GNOME: a crash, its cause, and the retest

Tested 2026-12-15 on the Dell Precision 3581: Ubuntu 26.04.1, GNOME Shell 50.1, cage 0.2.1, the Edge on DP-1 of the Intel GPU, an NVIDIA card without connectors beside it. Device mode was not installed. Short version: **the first live try (88ff74a) crashed GNOME. With the fix (5c1e624) both runs were clean.**

## 1. The crash (88ff74a)

| Time | What |
|---|---|
| 16:53:42.090 | the probe's helper starts; GNOME sets the Edge for lease, offers it and grants the lease |
| 16:53:43.540 | cage aborts with the first picture, and again at 44.234 and 44.838 with the other two |
| 16:53:44.885 | gnome-shell: "Failed to revoke DRM lease on /dev/dri/card1: Failed to revoke lease: No such file or directory" |
| 16:53:44.926 | the same line again |
| 16:53:44.933 | gnome-shell: "meta-kms-impl-device.c:2431:meta_kms_impl_device_hold_fd: assertion failed: (priv->device_file)", signal 6 |
| 16:54:01 | the login screen |

Nothing was left behind: no for-lease setting saved, /run clean, and the dashboard back on the Edge after the login.

**Why cage aborted:** the test picture asked for full screen before its window was mapped. Reproduced in an ubuntu:26.04 container, and fixed in 668ab26.

**Why GNOME crashed,** from reading Mutter 50.1:
- A lease takes one hold on the GPU's file. `meta_kms_impl_device_revoke_lease()` drops one with every attempt, failed ones included.
- `meta_drm_lease_revoke()` keeps a lease whose revoke failed, so it can be revoked again.
- The probe closed the lease's fd, which ended the lease in the kernel. The first revoke, as the probe's client went away, failed. The probe put the display settings back at once, and that brought the second.
- One hold too few, and Mutter closed the file while still using it.

The code is the same in 51.0 and on main. It also fits the crash of 2026-12-09 (REPORT-ubuntu-nvidia.md, section 6), where the revoke failed at the suspend, rather than the NVIDIA card suspected there.

## 2. The fix (5c1e624)

`LeaseClient.give_back()` ends the lease over Wayland while its fd is still open, and waits for GNOME's answer. Only then is the fd closed and anything else changed. The probe and the launcher both use it.

## 3. The retest (5c1e624)

| | Run 1, in full | Run 2, Ctrl+C at the number |
|---|---|---|
| Set for lease, offered, leased | yes, 0.1 s | yes, 0.0 s |
| Picture | yes, first frame after 0.7 s | not reached |
| Touch | yes | not reached |
| Put back | yes | yes |
| Dashboard placed again | 1.2 s after its start | 1.3 s after its start |

- gnome-shell kept running, with the same pid throughout, and there were no new crash files.
- "Failed to revoke": 0. "Page flip failed": 0. No libmutter or kernel graphics lines.
- The Edge came back at 1920,0 and 100%, as before. monitors.xml was not touched.
- The user saw no flicker on the laptop's screen and no "Keep Changes" question.

## 4. Not covered

- cage did not abort this time, so the crash's exact sequence was not repeated. The order in which the lease ends was the cause, and that was covered twice.
- The launcher's use of `give_back()`: install, stop and uninstall on GNOME, and a stop on KDE and Hyprland.
