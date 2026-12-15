# Omarchy (Hyprland), the boot service, and moving an older setup to it

Tested 2026-12-14 on the Dell XPS 14 from [REPORT-omarchy.md](REPORT-omarchy.md) and [REPORT-hyprland-install.md](REPORT-hyprland-install.md), following [HANDOFF-omarchy-boot-service.md](HANDOFF-omarchy-boot-service.md). Omarchy 4.6.1, Hyprland 0.57.2, kernel 7.3.6-17-omarchy, Intel xe (Panther Lake), Limine 12.11.3 with mkinitcpio 42.2 and unified kernel images, LUKS, Secure Boot disabled. The old setup came from `main` at ec76e28; everything after it ran on `boot-service` at 9aa7104. The Edge is on DP-1 (card0). The user ran install and uninstall. No EDID bytes, serials or output UUIDs are included, and home folder paths are shortened to `~`.

**Short version: the installer works end to end on Omarchy.** The boot service made the Edge a device on both boots that relied on it. Install and uninstall both switched the Edge live under Hyprland, with no reboot or replug. Installing over the old Limine setup removed all of it.

The handoff's three questions:

- **Intel xe: yes.** Forcing the connector on makes xe read the EDID again. The service logged "the Edge on DP-1 is non-desktop now" on both boots, in 0.07 and 0.11 s.
- **Hyprland, live: yes.** Both tagged events carried `HOTPLUG=1` in the uninstall and in the install, and Hyprland let go of the Edge and took it back.
- **Moving an older setup over: yes.** The Limine and mkinitcpio drop-ins and the old firmware file are gone, `limine-update` ran once, and neither boot image nor any Limine entry has the override.

Also:

- **Touch:** worked after every step the user checked (4, 6 and 7).
- **Suspend:** 0.68 s from request to s2idle in device mode, so no 5 s delay as on KDE.
- **Not covered:** a real sudo prompt followed by the code window (3.3), and three fixes made during the round (3).

## 1. Steps

| Step | Result |
|---|---|
| 0. Inventory | neither A nor B at first: nothing installed, and the Edge unplugged. With it plugged in, a plain B |
| 1. The old setup, from `main` | pass |
| Edge Dash update, between steps 1 and 2 | done, 9b9f45b to 38c36b2 |
| 2. Branch and dry run | pass, one wording point (3.1) |
| 3. Install over the old setup | pass |
| 4. From boot, service only | pass |
| 5. Uninstall, live | pass; the focus jumped (3.4) |
| 6. Install, live | pass; sudo didn't prompt (3.3) |
| 7. Reboot, replug, lock, suspend | pass |
| 8. Leave it as the user wants | device mode kept |

### Inventory (step 0)

- The laptop was on `hyprland` at 60c6303, with no drop-ins, argument, service or kiosk drop-in, and both parameters empty.
- `/usr/lib/firmware/edid` was there but empty, probably from an earlier uninstall.
- With the Edge plugged in: an ordinary monitor, 2560x720 at scale 1.25, with the dashboard full screen on it at 2048x576.

### The Edge Dash update

The user noticed the 125 % scale. Omarchy's monitors.lua gives every monitor 1.25, and the Edge Dash checkout was 12 commits behind, without 3d7da6b (the Edge at scale 1 on Hyprland). With the Edge as a device, at 23:25:44 to :52:

- fast-forward from 9b9f45b to 38c36b2, then `scripts/window-rule.sh`, which reloaded Hyprland, then a kiosk restart
- edge-dashboard.lua now has `hl.monitor({ output = monitor.name, mode = "preferred", position = "auto", scale = 1 })`
- no config errors. Step 5 then showed it working: the Edge came back at scale 1.

### Install over the old setup (step 3)

The output had, in order: the note that the service was only tried on KDE and amdgpu, sudo's password, "The Edge on DP-1 is already set up as a device; this updates the files.", "the Edge on DP-1 is non-desktop already", the three old files being removed, `limine-update`, the root status, and "Updated." No code window.

| Time | Event |
|---|---|
| 23:27:25.24 to :25.27 | service: "non-desktop already" |
| :28, :34 | boot images written for linux-ptl and linux-omarchy |
| :34.60 | kiosk stopped |
| :34.66 | leased |
| :35.59 | dashboard placed, 2560x720 |

- **Old setup:** both drop-ins and `/usr/lib/firmware/edid` are gone. The root status says "older versions' setup: none", and that the running kernel keeps the argument until the next boot.
- **limine.conf,** readable here without sudo: 0 lines with `edid_firmware`. None of the 5 snapshot entries has it either; the newest is from 13:21, before step 1.
- **Boot images:** no `edid_firmware` in either command line, and no xeneon file in either initramfs.
- `limine-update` took about 9 s; the installer says a minute.

### From boot (steps 4 and 7)

Seconds since boot, with nothing of ours on the command line:

| | Step 4 (23:29:30) | Step 7 (23:37:26) |
|---|---|---|
| Service starts | 12.148 | 10.992 |
| "non-desktop now" | 12.218 | 11.101 |
| Service finished | 12.222 | 11.105 |
| systemd-user-sessions starts | 12.223 | 11.107 |
| Session opened | 12.633 | 11.772 |
| Hyprland starting | 13.314 | 12.616 |
| Dashboard placed | 17.275 | 16.63 |

- **What the user saw in step 4:** Limine went by too fast to see on either screen. The disk unlock screen was on both the Edge and the laptop, then the Edge went black at the lock screen. "It is annoying, but again, I think it's a worthwhile trade off to simplify the onboarding."
- The user reported no hang before the LUKS prompt.
- The kernel log has no "edid" line and nothing from the re-read.

### Uninstall, live (step 5)

| Time | Event |
|---|---|
| 23:32:26.98 | DP-1 off, as the kiosk stops |
| :27.02 | first tagged event, `HOTPLUG=1` |
| :27.36 | service stopped |
| :30.15 | second tagged event, `HOTPLUG=1` |
| :31.06 | kiosk started |
| :31.86 | dashboard placed as a window, 2560x720 |

- **From off to the dashboard:** 4.9 s.
- **Output:** "the Edge on DP-1 is an ordinary monitor again", a root status with nothing in place, and "Removed. The Edge is an ordinary monitor again."
- **Nothing left:** the service, override, udev rules, state, drop-in, lock watcher and installed files are gone, and both parameters are empty.
- The user's terminals stayed on the laptop's screen.

### Install, live (step 6)

| Time | Event |
|---|---|
| 23:34:49.42 | root part starts |
| :49.78 | first tagged event, `HOTPLUG=1` |
| :52.85 | second tagged event, `HOTPLUG=1` |
| :52.87 to :52.96 | service: "non-desktop already" |
| :53.24 | leased |
| :54.75 | dashboard placed, 2560x720, 5.0 s after the first event |
| :55.51 | touchscreen in cage, after its USB device re-enumerated |

The last line was "Done. The Edge is a device now, with the dashboard on it; no reboot needed." Hyprland then listed only eDP-1. The user: "touch and the dashboard are looking good. the wording and experience were perfect."

### Replug, lock, suspend (step 7)

| | From | Dashboard placed |
|---|---|---|
| Replug, same port | USB back, 23:38:30.81 | 1.6 s later |
| Lock | unlock, 23:39:05.00 | 1.0 s later |
| Suspend | unlock after the wake, 23:39:53.40 | 1.0 s later |

- **Replug:** the same cage process carried on, with no new lease.
- **Lock:** the Edge went off as the kiosk stopped.
- **Suspend:** requested at 23:39:30.33, kiosk stopped :30.54, s2idle :31.01. About 16 s asleep.
- The user: "the dashboard showed up within 4 seconds on every test, and touch has been mapped perfectly."

## 2. Tried during the round

- **81a1932,** the code window saying the code can be typed on it: worked in step 6. It came from the user's report on `main` that the code window took the focus and the cursor, so they had to drag the cursor back to the terminal. The cursor warp itself is left as it is.
- **9aa7104,** sudo's password before the code window: in step 3 the prompt came first, but there was no code window. See 3.3.

## 3. Findings

The fixes named here are commits on `boot-service` after 9aa7104, untested on this laptop.

1. **Plan wording.** With the Edge already a device, the dry run still said "the Edge then switches over at once". Fixed in 95ec95e.
2. **"GPU driver: unknown"** in the root status after an uninstall, as no connector is saved then. Fixed in cc32943.
3. **sudo's prompt and the code window, not tested together.** In step 6 sudo still had the uninstall's password, so it didn't prompt, though the installer said it "asks for your password first". The line now says "may ask" (d0b0cc7). Testing the order needs an install with the Edge as a monitor: `sudo -k && ./edge_setup.py install`, the password, then Escape at the code.
4. **The focus jumped to the Edge in step 5,** when it came back as a monitor; the cursor didn't move (user). This looks like finding 9 in REPORT-hyprland-install.md, a race with the kiosk's window, still open. The kiosk started 0.9 s after the second tagged event. A later kiosk restart, with the Edge long settled as a monitor, left the focus alone in 4 s of sampling. That doesn't rule the kiosk's window out.

## 4. Smaller things

- **A later hotplug event.** An untagged `HOTPLUG=1` event came 10.4 s after the second tagged one in step 5, and 10.0 s after it in step 6. Nothing visible came of it. It may be DRM's connector poll; that's unchecked.
- **Touchscreen USB:** it drops and comes back each time the Edge switches, and cage picked it up again every time.
- **cage's "Atomic commit failed: Device or resource busy":** once, on the old setup's boot (23:25:12). None on the two boots with the service.
- **No errors from xe** in the kernel log on any of the day's last four boots.

Edge Dash, not this repository:

- **The kiosk exited by itself at the 13:23 login,** with status 0 after 2.95 s and the Edge unplugged. `Restart=on-failure` doesn't restart that. It didn't happen again with the Edge plugged in. Its log:

  13:23:50.456 Started Edge Dashboard kiosk window (QML on the Xeneon Edge).
  13:23:51.449 kiosk: no output matching '2560x720' yet; waiting in a window. Set EDGE_OUTPUT to the output name to choose one.
  13:23:51.454 kiosk: running: 4 Seiten, 12 Widgets
  13:23:51.573 Failed to register with host portal QDBusError("org.freedesktop.portal.Error.Failed", "Could not register app ID: Connection already associated with an application ID")
  13:23:53.410 edge-kiosk.service: Consumed 972ms CPU time over 2.953s wall clock time, 303.3M memory peak.

- **The libpyside "Failed to disconnect" warning** for `frameSwapped()` at window-mode starts is gone with 38c36b2.
- **The settings window crashes when opened from the tray.** `/usr/bin/edgedash`, from a locally built `edge-dashboard 1.9.0-1` package, uses AVX-512, which this processor doesn't have, and dies with SIGILL at startup. The tray prefers it to the checkout's own build, which opens fine.
- **The weather tile shows an error for 10 minutes after a login.** Its first fetch runs before DNS is up, and the next is a full interval later.

## 5. Still in place

- Device mode, installed from `boot-service` at 9aa7104, as the user wants.
- Edge Dash at 38c36b2 on `test/device-mode-round`.
- The clone, on `boot-service` at 9aa7104 with no changes, and the notes and udev logs in ~/edge-test.
