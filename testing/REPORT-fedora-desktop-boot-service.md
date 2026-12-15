# Fedora desktop (KDE), the boot service with Secure Boot on, and moving the grubby setup to it

Tested 2026-12-15 on the developer's own desktop, which has run device mode daily since the first version. Fedora 45, KDE Plasma and KWin 6.8.4, SDDM 0.21.0, kernel 7.3.6-300.fc45, cage 0.3.1, SELinux enforcing. **Secure Boot on, kernel lockdown `[integrity]`.** Two AMD GPUs (amdgpu): the main monitor is on the graphics card (card1, DP-1), and the Edge is alone on the processor's graphics (card0, DP-3). Installed from `boot-service` at 1f89662, then again from edc13a9. There was no handoff: the session that develops this repository ran on the same machine, and the user ran every install, uninstall and sudo line. No EDID bytes, serials or output UUIDs are included.

**Short version: everything works with Secure Boot on,** from boot and live, and installing over the older grubby and dracut setup removed all of it. Two things were new: the Edge stays lit but empty at the login screen (3.1), and it can come back from the GPU driver's start at the very moment the service runs (3.2).

## 1. Steps

| Step | Result |
|---|---|
| Dry run over the old setup | pass: no code window, all three parts of the old setup listed |
| Install over the old setup | pass |
| First restart | pass, by the "not plugged in" path (3.2); the computer started twice (3.3) |
| Second restart | pass: the service switched the Edge itself |
| Uninstall, live | pass |
| Install, live, with the code window | pass |
| Touch, as a monitor and as a device | pass (user) |
| Replug, lock, suspend | pass |

### Install over the old setup

- **Before:** `drm.edid_firmware=DP-3:...` on all 4 boot entries (three kernels and the rescue entry), in `/etc/kernel/cmdline` and in `/etc/default/grub`; the dracut drop-in; the file in `/usr/lib/firmware/edid`.
- **After:** 0 boot entries with the argument. Both settings files lost the argument and nothing else. The drop-in, the file and its folder are gone.
- dracut rebuilt the running kernel's image only. The other kernels' images keep the file, which nothing reads without the argument; they go as Fedora removes old kernels.
- `lsinitrd` still lists two files named xeneon: the two udev rules, which dracut copies from `/etc/udev/rules.d`. They do nothing there.
- The Edge stayed a device throughout.

### From boot

Seconds since the kernel started, with nothing of ours on the command line:

| | First restart | Second restart |
|---|---|---|
| GPU driver up, the Edge drops off | 6.6 | 6.7 |
| The Edge back (its touch controller on USB) | 14.93 | 8.305 |
| Service starts | 8.354 | 8.379 |
| Service's log | not plugged in, override set for DP-3 | DP-3 non-desktop now |
| Service finished | 8.386 | 8.413 |
| SDDM starts | 15.234 | 15.367 |
| Login | 32.43 | 40.16 |
| Leased | 34.80 | 42.05 |
| Dashboard placed | 35.55 | 42.83 |

About 3 s from login to dashboard. The second restart is the one that tests forcing the connector `on`, then `detect`, from boot under lockdown.

### Live, replug, lock, suspend

| | Time | Dashboard placed |
|---|---|---|
| Uninstall | DP-3 off 14:18:55.654 | 4.0 s later, as a window |
| Install | connector off 14:19:24.17 | 3.7 s later, as a device |
| Replug | USB back 14:20:41.454 | 1.1 s later |
| Suspend | awake 14:21:41.908 | 1.2 s later |

- **Replug:** KWin did not take the lease back this time, unlike on the CachyOS laptop.
- **Lock:** this machine has Edge Dash's `lock_screen` setting on, so the kiosk kept running and showed that lock screen, after the lock and after the suspend (user).
- **Suspend:** 5.2 s from the request to sleep, with KWin's delay lock running into logind's limit, as on the other KDE machines.

## 2. Secure Boot and SELinux

- Nothing the service or the installer does is blocked under lockdown: the two kernel parameters, the connector's `status`, the uevents, and loading the override from `/etc/firmware`.
- No SELinux denials on either boot or in the live switches. The override file is cpucontrol_conf_t, as on Bazzite.

## 3. Findings

1. **The Edge is lit but empty at the login screen,** on both restarts, from about 2 s after SDDM starts until the lease at login. The backlight is on and nothing shows (user). On the last three boots with the old setup it went dark at 17.6 s and stayed dark. Likely cause, not proven: the Edge is the only display on its GPU. The console took it as a monitor before the service ran, and the greeter's KWin has no screen on that GPU, so nothing turns it off. On the laptops, where the Edge shares the GPU with the built-in screen, it goes dark. In the README's caveats (edc13a9).
2. **The Edge drops off as the GPU driver starts,** for 1.6 s on one boot and 8.3 s on the other; the old setup's boots show it too. On the first restart the service ran in that gap and set the override for later, which worked. On the second the Edge was back 0.07 s before the service started. An Edge whose EDID was being read just as the parameters were set would have kept its own and stayed a monitor for that boot. Not seen, found by reading; since 9fc8dd5 the service looks again half a second after setting them.
3. **The first restart started the computer twice.** At POST the user saw a blue box with a Y/N question, something about training and the TPM, then about 10 s of black and a second POST. Linux logged nothing from the first start. The firmware took 50.8 s, against 19.8 s on the second restart, which was clean. The TPM was not cleared (its counters run on), and the memory still runs at its rated speed. Most likely the board trained its memory again. The box came up before the computer reads anything the installer changes, and the installer touches neither the TPM nor any firmware setting.

## 4. Still in place

Device mode, installed from edc13a9, in daily use.
