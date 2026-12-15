# Bazzite (KDE), round 2: the installer with the boot service

Tested 2026-12-14 on the laptop from [REPORT-bazzite.md](REPORT-bazzite.md) and [REPORT-bazzite-probe.md](REPORT-bazzite-probe.md), branch `boot-service` at be4bfa8, following [HANDOFF-bazzite-2.md](HANDOFF-bazzite-2.md). Bazzite 45.20261207, kernel 7.3.6-ogc4.1.fc45, amdgpu, KDE Plasma on Wayland, SELinux enforcing. The Edge is on DP-1 (card1), and on DP-2 for step 6. The user ran install and uninstall. No EDID bytes, serials or output UUIDs are included, and home folder paths are shortened to `~`.

**Short version: the installer works end to end on Bazzite.** Install and uninstall both switched the Edge live, with no reboot or replug. The boot service put it in device mode on all three boots with the Edge plugged in, on either port, and handled the boot without it. Uninstall left nothing behind.

- **Cost at boot:** 0.21 to 0.23 s (the probe took 1.01 s).
- **Touch:** worked after every step.
- **rpm-ostree:** nothing staged, deployments unchanged throughout.
- **Found:** a wrong line in the install plan, uninstall leaving the Edge dark if sudo is cancelled (by reading), and KWin delaying suspend by about 5 s in device mode.
- **Not covered:** an image update (none was available), and the fixes made during the round.

## 1. Steps

| Step | Result |
|---|---|
| 0. Clean start | pass |
| 1. Dry run | pass, with one wrong plan line (3.1) |
| 2. Install, live | pass |
| 3. From boot | pass |
| 4. Replug and suspend | pass, slow suspend (3.3) |
| 5. Boot without the Edge | pass |
| 6. Another port, and back | pass |
| 7. Uninstall, live, and a reboot | pass |
| 8. Image update | not run: `rpm-ostree upgrade --check` found no update |

### Install, live (step 2)

| Time | Event |
|---|---|
| 22:39:35.15 | root part starts |
| :36.04 | DP-1 off; "No EDID found on connector: DP-1" twice |
| :39.06 to :39.11 | service started: "non-desktop already", as `apply --live` had just switched it |
| :39.27 | leased |
| :39.91 | dashboard placed, 2560x720: 3.9 s after the off |
| :42.54 | touchscreen in cage, after its USB device re-enumerated |

The user: "very quick between it going dark and coming back in device mode. touch works as expected." kscreen-doctor then listed only eDP-1.

Installer output, from the confirmation on:
```
Confirmed.
Created symlink '~/.config/systemd/user/graphical-session.target.wants/edge-lock-watch.service' → '~/.config/systemd/user/edge-lock-watch.service'.
Now the root part; sudo asks for your password.
the Edge on DP-1 is non-desktop now
boot service:            enabled, active
service's edge_hw.py:    same as ~/.local/share/edge-device
Edge last seen on:       DP-1
GPU driver:              amdgpu
override file:           /etc/firmware/edid/xeneon-edge-nondesktop.bin
firmware_class.path:     '/etc/firmware'
live parameter:          'DP-1:edid/xeneon-edge-nondesktop.bin'
touch udev rule:         yes
hotplug udev rule:       yes
older versions' setup:   none
the service this boot:
  Starting xeneon-edge-device.service - Xeneon Edge as a device: its EDID override, in place before any login...
  the Edge on DP-1 is non-desktop already
  Finished xeneon-edge-device.service - Xeneon Edge as a device: its EDID override, in place before any login.

Done. The Edge is a device now, with the dashboard on it; no reboot needed.
```

### Boots (steps 3, 5 and 6)

Seconds since boot, except the last two rows.

| | Step 3, DP-1 | Step 5, no Edge | Step 6, DP-2 | Step 6, back on DP-1 |
|---|---|---|---|---|
| Service starts | 6.719 | 7.084 | 7.348 | 7.372 |
| Service finished | 6.951 | 7.122 | 7.558 | 7.583 |
| systemd-user-sessions starts | 7.867 | 8.185 | 8.437 | 8.444 |
| Service's log | DP-1 non-desktop now | not plugged in, override set for DP-1 | DP-2 non-desktop now | DP-1 non-desktop now |
| Session opened to dashboard placed | 3.0 s | - | 3.8 s | 2.9 s |
| USB plug to dashboard placed | - | 3.6 s | - | - |

- **Step 3:** amdgpu initialized at 3.597 s and root was switched at 3.646 s. The command line had no arguments of ours. The user saw the splash on the Edge for 1 to 2 s, black at the login screen, then the dashboard within 3 s of login.
- **Step 5:** the kiosk waited for DP-1, and the dashboard came up at the plug with no second step.
- **Step 6:** moved with the laptop running, the Edge was an ordinary monitor on the new port, with the dashboard as a window. After a reboot the service found it there, the connector file and `drm.edid_firmware` changed to DP-2, and the launcher leased it there. `status` noted that the drop-in still named DP-1. Moving it back worked the same way.

### Replug and suspend (step 4)

- **Replug:** USB back 22:44:18.44, leased :21.18, placed :21.82, so 3.4 s.
- **Suspend:** the log has two cycles. The Edge went off 0.2 s after each request. After each unlock it was leased in 0.1 s and the dashboard placed in 0.7 s.
- The service didn't run again in either case.

### Uninstall, live (step 7)

| Time | Event |
|---|---|
| 22:56:01.75 | DP-1 off, as the kiosk stops |
| :05.03 | root part starts, after the password |
| :05.82 | connector forced off ("No EDID found" twice) |
| :09.05 | kiosk started |
| :09.44 | dashboard placed as a window, 2560x720 |

- **Dark for 7.7 s,** 4.4 s of it after the password.
- **Output:** "the Edge on DP-1 is an ordinary monitor again", a root status with nothing in place, and "Removed. The Edge is an ordinary monitor again."
- **Nothing left:** the service, override, udev rules, state, drop-in, lock watcher and installed files are gone, with their folders. Both parameters are empty, and uninstall left kcminputrc unchanged.
- **After a reboot:** an ordinary monitor with the dashboard filling it, touch correct (user), no service, no failed units.

## 2. SELinux

| Path | Type |
|---|---|
| /etc/firmware/edid | etc_t |
| the override file in it | cpucontrol_conf_t |
| /usr/local/lib/xeneon-edge/edge_hw.py | lib_t |
| /var/lib/xeneon-edge/connector | var_lib_t |
| the unit | systemd_unit_file_t |
| both udev rules | udev_rules_t |

No denials from the service or the firmware load, only the known tuned and brew ones. These were read from the journal's audit lines, not with `sudo ausearch`, up to and including the boot after the uninstall.

## 3. Findings

Fixes are commits on `boot-service` after be4bfa8. None has been tried on this laptop.

1. **Wrong line in the install plan.** The dry run said it would remove an older version's kernel argument and rebuild the boot images. `old_setup()` had found the argument in the rollback deployment's boot entry, where `root-setup.sh` doesn't look. The real install reported "older versions' setup: none" and did neither. Fixed in e608150.
2. **Uninstall and a cancelled sudo prompt, by reading only.** Uninstall stops the kiosk and removes the drop-in before sudo asks. If sudo fails, the kiosk isn't started again and the Edge stays dark. Fixed in 918480e: install and uninstall run `sudo -v` first, and uninstall always starts the kiosk again.
3. **KWin delays suspend by about 5 s in device mode.** logind logs that kwin_wayland's delay lock is active "but inhibitor timeout is reached". In this day's journal, 4 of 4 suspends in device mode took about 5.1 to 5.2 s from request to s2idle, and 8 of 8 with the Edge as an ordinary monitor took 0.3 to 0.8 s. Two of the four were in round 1 and the probe, so the boot service isn't the cause. The developer's desktop (Fedora KDE) showed it too. Added to the README's caveats in 9cdd42e.
4. **Wording for another port.** `status` and the launcher only named `install` as the way to move device mode, though a reboot does it too. Fixed in 081105b.

## 4. Smaller things

- **Touchscreen USB:** it often drops and comes back once, a few seconds after the Edge lights up. cage picked it up again each time.
- **dpcd_set_link_settings errors:** three at each of the round's four plug-ins (the replug, step 5, and both port moves), as in round 1. None at the install, the uninstall or any boot.
- **One slow shutdown,** the reboot after the uninstall. Plasma took 15.8 s to end the session, against 4.9 to 8.0 s in the day's other measured logouts. The kiosk had ended 5.0 s in, and nothing was logged for the other 10 s. Cause unknown.
- **plasma-startupsound.service** failed once, in step 5 ("canberra: File or data not found"). It looks unrelated.
- **`script` isn't on Bazzite,** so the output was saved with `tee`.

## 5. Still in place

- **The rollback deployment** still has round 1's kernel arguments and tracked override, so booting it would use the old setup. Don't pick it in the boot menu. It should go with the next deployment.
- Edge Dash and Homebrew's uv, as before the round.
- The clone, on `boot-service` at be4bfa8 with no changes, and the notes and logs in ~/edge-test.
