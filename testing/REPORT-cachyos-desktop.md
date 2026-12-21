# CachyOS desktop, Hyprland on AMD: the installer without a terminal

On 2026-12-20, on the developer's own desktop (the machine in [REPORT-fedora-desktop-boot-service.md](REPORT-fedora-desktop-boot-service.md) and [REPORT-fedora-hyprland.md](REPORT-fedora-hyprland.md)), right after a fresh CachyOS install. It was the first real run of `install --json` and `uninstall --json`, the way another program would call them ("For other programs" in the README): from the branch install-from-app (e22b7bc) at first, then tell-the-dashboard (493ca5f, then 03e8984). There was no handoff; the times are from the journal. No EDID bytes, serials, output UUIDs or machine ids are included.

**Short version: device mode works on CachyOS with Hyprland on amdgpu, from a fresh install to an uninstall and back.** The installer added the missing package itself, asked for the password once in the desktop's own window, and took the code typed on the Edge. One bug came up in the second install: the code window opened behind the dashboard. It is fixed in 03e8984 and the rerun passed.

## 1. Environment

- AMD Ryzen 7 9800X3D. Two AMD GPUs (amdgpu): the main monitor on the graphics card (card1, DP-1), the Edge alone on the processor's graphics (card2, DP-3).
- CachyOS, kernel 7.3.9-2-cachyos, systemd 262.2, systemd-boot, Secure Boot on (own keys), LUKS with btrfs, snapper snapshots.
- Hyprland 0.57.2 (Lua config, CachyOS's default, started through uwsm 0.27.3), noctalia 5.8.0 as the shell, hyprlock 0.9.8 and hypridle 0.1.8 for locking. Login: greetd 0.10.3 with noctalia-greeter 1.7.3.
- cage 0.3.1 (installed by the installer), wlroots0.20 0.20.3, Mesa 26.3.2, qt6-base and pyside6 6.12.1.
- Edge Dash 1.9.1, with the kiosk and backend of a local branch: 1.9.1 plus the fixes merged for 1.9.2, and Edge Dash's lock screen setting on.

## 2. What was seen

| | Result |
|---|---|
| `install --json`, first | pass: one password window, cage added by the installer, the code typed on the Edge came through live |
| Restart | pass: a device before the login, dashboard up by itself |
| Touch | pass (user) |
| Lock | pass: the Edge shows Edge Dash's lock screen while the session is locked |
| Quiet hours | pass: kiosk stopped at 02:34, started again at 08:00 |
| Suspend | pass |
| Replug | pass |
| `uninstall --json` | pass |
| `install --json`, second | the code window was hidden; fixed (section 3.1), then pass |

### First install, 01:25

- Events in order: `step password`, `step packages`, `code`, `typing` 8, 88, 884, `step switching`, `done installed`. 62 lines, every one valid JSON.
- One password window (pkexec, Noctalia's agent), before anything changed. cage was not installed beforehand on purpose; the installer added it with the same password.
- The code was typed on the Edge, and each digit showed in the terminal as it was typed.
- Switched at 01:26:10.41 (the dashboard, a window until then, saw DP-3 go); leased at 01:26:13.39, placed at 2560x720 at 01:26:13.96.

### Restart, 01:56

| | Time |
|---|---|
| Boot service: "the Edge on DP-3 is non-desktop now" | 01:56:22.25 |
| Login | 01:56:29.99 |
| Leased | 01:56:31.69 |
| Dashboard placed | 01:56:32.54 |

No retries, no restarts of the kiosk, no crashes. The login screen showed on both monitors (section 3.3).

### Lock, suspend, replug

| | From | Edge |
|---|---|---|
| Lock, before the lock screen setting was on | locked 01:29:22.33 | kiosk stopped, the Edge dark; unlocked 01:29:25.69, dashboard placed 0.6 s later |
| Lock, with the lock screen setting | lock | Edge Dash's lock screen at once (user) |
| Suspend | requested 15:52:40.32 | kiosk stopped 0.14 s later, asleep 0.15 s after the request |
| Wake | 15:53:03.70 | kiosk placed 1.1 s later, showing the lock screen; dashboard back at the unlock |
| Unplug | DP-3 gone 15:53:52.97 | kiosk hidden 0.09 s later |
| Plug back | DP-3 back 15:53:58.78 | placed 0.24 s later, the same cage, no new lease |

- **Suspend:** no delay on Hyprland, unlike the 5 s on KDE.
- **Replug:** the Edge's touch controller reconnected once more by itself 4 s after the plug-in, and once after the wake. Touch kept working (user).

### Uninstall and the second install

- **`uninstall --json`, 16:03:** the lock watcher and the kiosk stopped at 16:03:16.4 to 16:03:16.6, the boot service at 16:03:16.78. The dashboard was placed as a window at 16:03:20.62, and once more at 16:03:23.44 after Hyprland took the Edge in. Hyprland scaled the Edge to 1.6 (1600x450); Edge Dash's touch and scale change for Hyprland (its issue #19) is not in 1.9.1.
- **`install --json`, 16:03:48 and again 16:04:23:** the password was taken, then both runs hung at the code (section 3.1). The first was stopped with Ctrl+C, the second ended by itself when the code window timed out. Neither changed anything.
- **`install --json` with 03e8984, 16:08:** password at 16:08:45.02, kiosk stopped at 16:08:45.03 and the code window shown; code typed in the terminal; kiosk started again at 16:08:48.63, the Edge switched at 16:08:49.35; boot service at 16:08:52.25 ("non-desktop already"), leased at 16:08:52.33, placed at 2560x720 at 16:08:52.90.

## 3. Findings

### 3.1 The code window behind the dashboard (fixed, 03e8984)

- After the uninstall the dashboard runs full screen on the Edge as an ordinary window, with the focus left on the main monitor.
- The code window opened on the Edge's workspace as a tile, not full screen and without the focus, behind the full screen dashboard. Nobody could see the code, and the installer waited for it.
- Hyprland gives a new window on a screen without the focus neither the focus nor full screen. The first install most likely worked because Edge Dash 1.9.1's kiosk takes the focus when it starts (the user saw it do so), so the code window got the focus too and Hyprland took full screen from the kiosk, as in [REPORT-omarchy.md](REPORT-omarchy.md). The kiosk of the local branch no longer takes the focus, and every Hyprland user will have that with Edge Dash 1.9.2.
- **Fix:** the installer stops the kiosk before the code window opens and starts it again when the code is answered, whatever the answer. A kiosk that was not running is left stopped. Two new tests; both fail without the fix.
- With the fix the code window is still a tile rather than full screen, for the same reason, but alone on the workspace it fills the Edge. The focus stays on the terminal, so the code is typed there.
- **Correction, 2026-12-21:** the screen without the focus was not the reason. Hyprland opens a window as a tile and without the focus while a layer with the keyboard is in front (`Window.cpp`, "check LS focus grab"), and the password window, just answered, still was. Reproduced in a nested Hyprland 0.57.2 with a stand-in panel: with it the code window stays a tile, without it it is full screen, whichever screen has the focus. The code window now asks for full screen again until it has it, which works in both cases.
- Hyprland also moves the pointer to the middle of the Edge when the code window opens there. In a run on 2026-12-21 the pointer's 256x256 layer was a black square over the code until the mouse moved. The code window now hides the pointer.

### 3.2 Not device mode: hyprlock locking after the wake

hypridle ran the lock command before the suspend and let the suspend go at the same moment, so hyprlock only locked after the wake, and the desktop showed for a moment. hypridle waits for the lock by itself only when `lock_cmd` is hyprlock; here it was a script that starts hyprlock. `inhibit_sleep = 3` in hypridle's `general` section fixed it. The Edge was not affected: the lock watcher stops the kiosk on logind's signal, whatever the lock screen does.

### 3.3 The login screen on both monitors

As on the CachyOS laptop ([REPORT-cachyos-hyprland.md](REPORT-cachyos-hyprland.md)), noctalia-greeter showed the login on DP-1 and on the Edge. The pin in [docs/setups.md](../docs/setups.md#cachyos) was not applied for this round.
