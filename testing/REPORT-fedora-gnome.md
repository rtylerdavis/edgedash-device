# Edge device mode on Fedora Workstation (GNOME): test report

Tested 2026-12-14 on the user's Dell Latitude 5550, a fresh Fedora 45 Workstation, following HANDOFF-fedora-gnome.md. The desktop session answered questions and pushed fixes during the test. The Edge's serial number and EDID are redacted everywhere.

**Short version: device mode works on stock Fedora GNOME, from install to uninstall, with no boot changes and no SELinux denials.** GNOME 51.2 behaves better than Ubuntu's 50.1 in one place and worse in another:
- **Better:** after a suspend, GNOME kept offering the Edge for lease. The launcher's re-apply workaround never had to run (2 of 2 suspends).
- **Worse:** taking the Edge out of the lease while cage still holds it now freezes the Edge even with the *saved* form, and a replug no longer recovers it (finding 3.3). Uninstall's order (kiosk stopped first) is clean, so users don't hit this.
- **New:** moving the Edge to the laptop's other USB-C port left it dark, because GNOME kept the old port's for-lease config. Fixed during the round (868790a).
- **Edge Dash:** `install.sh` fails on Fedora's uv, which won't download a Python by itself (3.1). The new GNOME touch binding and the 100 % scale fix both work.

## 1. Environment

- Dell Latitude 5550. Intel Meteor Lake-P [8086:7d45], i915, one card (card1: eDP-1, DP-1, DP-2, HDMI-A-1). No NVIDIA.
- The Edge on one USB-C cable (DP alt mode, typec altmode svid ff01; no Thunderbolt tunnel). The two USB-C ports give two connectors: usb 3-2 = DP-2, usb 3-1 = DP-1.
- Fedora Linux 45 (Workstation Edition), kernel 7.3.8-300.fc45.x86_64. GNOME Shell 51.2 (mutter 51.2-1, gdm 51.2-1), Wayland.
- SELinux enforcing. The user is not in the `input` group (the touch rule's uaccess covers it).
- cage 0.3.1-2.fc45 and wlroots 0.20.2-2.fc45 (installed by the device-mode installer), Mesa 26.2.8, qt6-qtbase 6.12.1, python3-gobject 3.58.1.
- Edge Dash: test/device-mode-round, 79eb85a at the start, a8d17f2 at the end. edgedash-device: main, 12c8598 at the start, 868790a at the end.
- At the start: `cage` and `gcc` not installed. Neither is `script`: Fedora puts it in `util-linux-script`, which Workstation doesn't install (the handoff now says so, 5a2148e).

## 2. Step by step, with timings

### 0. Inventory

ok. The Edge was unplugged at first and came up on DP-2 when plugged in.

### 1. Edge Dash (window mode)

- **install.sh:** three runs.
  1. `!! 'uv' not found. sudo dnf install uv` → uv-0.13.13-4.fc45 installed.
  2. Failed at "Python dependencies": `No interpreter found for Python 3.13 ... Python downloads are set to 'manual', use 'uv python install 3.13'` (3.1).
  3. After `uv python install 3.13` (CPython 3.13.18, no sudo): exit 0. "no recent PySide6 on the system, installing one for the kiosk (about 700 MB)", so PyPI's PySide6. It named no dnf package for it (python3-pyside6 isn't installed).
  - Notes it printed: GNOME without an AppIndicator extension shows no tray icon; the kiosk window appears in the overview.
- **Window rule lines**, as printed:
  ```
  ==> Window rule
  !!  GNOME under Wayland offers no way to keep a window out of the overview.
  !!  The kiosk window will appear there; on X11 it would not.
  ==> touchscreen bound to the Edge
  ==> restart the kiosk for the rule to apply: systemctl --user restart edge-kiosk
  ```
  The grep check prints 1. `window-rule.sh` again: `touchscreen: already bound to the Edge`.
- **Heartbeat strip:** works (qt6-qtbase 6.12.1).
- **Placement:** works. `placed on DP-2 2048x576` (GNOME auto-scaled the Edge to 1.25, as on Ubuntu). "Looks perfect."
- **Touch:** works. Taps land only on the Edge, at the far left and far right too, with no effect on the laptop. **A tap gives the kiosk window the keyboard focus** (GNOME has no rule to refuse it). This is the first time touch has reached the Edge on GNOME; on Ubuntu it went to the laptop.
- **Logout and login:** works. Units started at 10:55:39; placed at 10:55:41. Apps open at once, with 0 TransactionIsDestructive and no portal timeouts. Touch is still bound. GNOME opens in the Activities overview at login, with the kiosk in it.
- **Laptop without the Edge (reboot):** works. `no output matching '2560x720' yet; waiting in a window`. On plug-in:
  ```
  11:03:53.07 kiosk: target display appeared: DP-2
  11:03:53.13 kiosk: placed on DP-2 2048x576
  11:03:53.31 kiosk: the desktop moved the window to eDP-1; placing it on DP-2 again
  11:03:53.32 kiosk: placed on DP-2 2048x576
  ```
  Mutter moved it once, and the re-place fix put it back unseen (~2 s felt).
- **Suspends (Edge as a monitor):** 2 of 2 work. 13 s and 10 s long. The kiosk logged nothing, and Mutter never moved it. Short suspends only; Ubuntu's addendum move came after hour-long ones.

### 2. Install device mode

- **Dry run:** no warnings. `Device mode needs packages that are not installed: cage, gcc. install would offer to run: sudo dnf install -y cage gcc`. Found the Edge on DP-2 (i915); the code showed on DP-2. The plan names GNOME's for-lease setting and no boot changes.
- **Install:**
  - It offered `sudo dnf install -y cage gcc` (10 packages, 47 MiB). dnf: `Warning: A pending offline transaction initiated by ... dnf5daemon-server will be invalidated`: **GNOME Software's queued offline update was cancelled** (3.5).
  - The code showed on DP-2 and was confirmed.
  - sudo asked once (for dnf); the touch rule reused it.
  - GNOME asked Keep Changes; the user kept them.
  - No reboot:
    ```
    11:08:29.86 kiosk: target display gone: DP-2, hiding until it is back
    11:08:32.52 watching the screen locker (org.gnome.ScreenSaver)
    11:08:32.61 leased DP-2 through /dev/dri/card1
    11:08:33.74 kiosk: placed on DP-2 2560x720
    ```
    That's about 4 s from the for-lease apply. The lock watcher was active at once. On the lease the dashboard is at 100 %.
- **status:** method mutter, `DP-2 XENEON EDGE, set for lease in GNOME`, no monitors.xml warning. `touch-status`: `touch udev rule: yes`.
- **SELinux:** `sudo ausearch -m avc -ts recent` at 11:10, covering the install: `<no matches>`. No AVC lines in the journal all round.

### 3. Device mode at work

- **Lease and touch:** cage's only input is event18 (`wch.cn TouchScreen`). Its fds are card1 (the lease) and renderD128. Touch works only on the Edge, and **no focus is taken** in device mode.
- **Lock and unlock:** works.
  ```
  11:10:53.88 switched DP-2 off
  11:10:53.92 screen locked or blanked: kiosk stopped
  11:11:08.55 unlocked: kiosk started
  11:11:08.76 leased DP-2 through /dev/dri/card1
  11:11:09.91 kiosk: placed on DP-2 2560x720
  ```
  The Edge stays dark while the laptop shows the lock screen. It's back 1.4 s after unlock (2-3 s felt).
- **Idle blank** (idle-delay 60, lock-enabled false, then restored to 300 and true): works. Blanked at 11:12:47.84, woken at 11:13:01.25, placed at 02.60 (1.4 s).
- **Suspend and wake:** 2 of 2 work, with no replug and **no re-apply**:
  ```
  11:13:52.79 suspending: kiosk stopped
  (s2idle 11:13:53.85 to 11:14:04.69)
  11:14:08.23 unlocked: kiosk started
  11:14:08.44 leased DP-2 through /dev/dri/card1
  11:14:09.57 kiosk: placed on DP-2 2560x720
  ```
  The second was the same: 1.6 s from unlock to placed. There was no `GNOME has DP-2 set for lease but does not offer it` line, and gnome-shell logged no `An output named 'lease-DP-2' already exists` at all (Ubuntu logged one at each resume). GNOME 51 keeps offering the Edge after a resume, at least on a single-GPU laptop (3.4).
- **Unplug and replug:** see 3.2 for the first try, which used the other port. After moving device mode to DP-1, 3 of 3 replugs into the same port work. From the hub appearing to placed: 1.8 s, 1.9 s and 2.2 s. No refused leases, 0 Atomic commit failures, and no focus taken.
- **Logout and login (device mode):** works.
  - GDM shows the Edge plain grey, as on Ubuntu. A tap on the Edge brings up the password box.
  - **GDM maps the Edge's touch onto the laptop's screen:** a tap where the laptop's bottom-right accessibility icon sits opened the accessibility menu on the laptop. GDM has its own settings, without the user's binding.
  - Login: units at 11:26:01.91, leased at 11:26:03.34, placed at 11:26:04.67 (2.8 s, "very quickly").
- **cage's `Atomic commit failed: Device or resource busy`:** 1 line all round (+1.6 s after login). No flicker.

### 4. Fallback and GNOME Settings

- **To an ordinary monitor** (`set_for_lease("DP-1", False, persistent=True)`, Keep): **FAIL**, the Edge froze (3.3). The launcher side was right: `the compositor revoked the lease; stopping cage` → `the Edge is an ordinary monitor ...; running the kiosk the old way` → `placed on DP-1 2560x720` (8 s). But GNOME couldn't drive DP-1, so the Edge kept cage's last frame. Taps went to the invisible window (they took the focus and seemed to do nothing).
  - A re-apply didn't help. A replug left the Edge black. Setting it for lease again brought it back (see 3.3).
- **Back to the lease** (`set_for_lease("DP-1", True, persistent=True)`, Keep): works.
  ```
  11:37:41.37 the Edge is a device again (set for lease in GNOME); stopping the kiosk, to run it on the lease
  11:37:41.41 leased DP-1 through /dev/dri/card1
  11:37:42.58 kiosk: placed on DP-1 2560x720
  ```
  The dashboard was live within a second of Keep, even from the black state.
- **Uninstall order by hand** (`systemctl --user stop edge-kiosk` → `switched DP-1 off`, then the saved switch to an ordinary monitor, Keep): works. Wallpaper and pointer on the Edge, 0 page-flip errors. Set for lease again and the kiosk started: leased, placed.
- **GNOME Settings** (the laptop's scale to 125 % and back, Keep each time): works, twice.
  ```
  11:39:55.52 the compositor revoked the lease; stopping cage
  11:39:58.99 GNOME has DP-1 switched off and not set for lease; waiting 25 s for its Keep Changes prompt to be over
  11:40:24.00 DP-1 is still switched off, as saving a change in GNOME Settings > Displays leaves it; setting it for lease again, not saved (...)
  11:40:24.10 leased DP-1 through /dev/dri/card1
  11:40:25.15 kiosk: placed on DP-1 2560x720
  ```
  - That's ~30 s both times. The Edge froze (no heartbeat), then flashed and came back live.
  - **During the gap, taps on the Edge land on the laptop's screen** (cage is gone, and GNOME maps the touchscreen to eDP-1 while the Edge is disabled).
  - gnome-shell logged one EINVAL pair (`Page flip failed` + `Failed to post KMS update`) at the revoke and one at the re-lease. No steady run.
  - `status` warned `monitors.xml does not keep DP-1 for lease ...`. `./edge_setup.py install` said `The Edge on DP-1 is set for lease, but GNOME's saved display settings no longer keep it so; this saves it again`, with no code and Keep, and the warning was gone. The same again after setting the scale back.

### 5. Uninstall

- `./edge_setup.py uninstall` (Keep), no reboot:
  ```
  touch udev rule:         no
  Removed. The Edge is an ordinary monitor again.
  GNOME still keeps the Edge for lease on DP-2, from another port or set of monitors, so plugged in that way it stays dark. Plug it in that way and switch it on in Settings > Displays, which saves it as an ordinary monitor.
  ```
  - Kiosk: `switched DP-1 off` at 11:44:10.31, then the stock kiosk was `placed on DP-1 2560x720` at 11:44:17.81, full screen at 100 %.
  - **0 page-flip or KMS errors**: the safe order is clean on 51.2.
- `status`: not installed. No files, no shim, no drop-in, no lock watcher, no touch rule.
- The leftover: plugged into the old port, the Edge stayed dark. Settings > Displays showed it switched off; switched on + Keep, it lit up with the dashboard (`target display appeared: DP-2` → `placed on DP-2 2560x720`). monitors.xml then held both port configurations as ordinary monitors at scale 1, with no forlease left.

## 3. Findings

### 3.1 install.sh on Fedora: uv won't download Python 3.13 (Edge Dash)

Fedora's uv package sets `python-downloads = manual`, and Fedora 45's system Python isn't 3.13. So `uv sync --python 3.13` fails, and install.sh names no package for it. `uv python install 3.13` (uv's own hint, no sudo) fixed it; Ubuntu, Omarchy and CachyOS got a uv-managed 3.13 without asking. The desktop session's proposed upstream fix: run `uv python find 3.13` before `uv sync`, and fall back to `uv python install 3.13`. Not changed on the test branch.

Also: install.sh fell back to PyPI's PySide6 (~700 MB) without naming Fedora's `python3-pyside6 qt6-qtmultimedia qt6-qtwebengine`. That's by design, but a Fedora user might prefer the hint.

### 3.2 The Edge on the laptop's other USB-C port (fixed, 868790a)

The first replug in step 3 went into the other USB-C port. The kernel log shows the hub moving from usb 3-2 to 3-1, and the video from DP-2 to DP-1 (plain DP alt mode, no tunnelling). Device mode was pinned to DP-2:
- Before the fix, on the new port (DP-1, not for lease): the launcher logged the misleading `the Edge is an ordinary monitor (not set for lease in GNOME); running the kiosk the old way` and ran window mode. After `install` moved device mode to DP-1 (the README's path, with no mention of the old setup), it worked.
- Before the fix, back on the old port: GNOME applied its saved `[eDP-1 + DP-2 for lease]` configuration (it keys configurations by the connected set), while the launcher waited for DP-1. **The Edge stayed dark**, and the launcher logged `GNOME has DP-1 set for lease but does not offer it; applying its display settings again` every 30 s, naming the unplugged connector. `status` gave no hint. `edge_device.py check` with EDGE_CONNECTOR=DP-2 showed GNOME offering DP-2 and the lease working.
- With 868790a: `the Edge is on DP-2 and offered for leasing there, while device mode is set up for DP-1; leasing it on DP-2. ./edge_setup.py install moves device mode to DP-2`, then leased and placed 2.0 s after the hub appeared, with no focus taken. `status` notes both the connector mismatch and the stale forlease entry. Uninstall names the old port and the fix, which worked (step 5).
- Nit: with the Edge on DP-2 itself, status's "monitors.xml also keeps the Edge for lease on DP-2" reads oddly. (Fixed after the round, 11e67ef.)

### 3.3 Taking the Edge out of the lease under cage freezes it (Mutter, GNOME 51.2)

The saved switch to an ordinary monitor, with the kiosk still on the lease, froze the Edge. On Ubuntu's 50.1 only the unsaved form did this (REPORT-gnome-install.md finding 8).
- gnome-shell: `Page flip failed: drmModeAtomicCommit: Invalid argument` + `Failed to post KMS update` from 11:31:43.86, then `Direct scanout page flip failed: drmModeAtomicCommit: Invalid argument` once the kiosk window was on it. That's ~1,650 lines in 90 s, ~7/s and steady. Also once: `Object MetaBacklightSysfs ... has been already disposed` (brightnessManager.js:263).
- KMS state while frozen (debugfs dri state; no EDID in it):
  ```
  crtc[271]: pipe B   enable=1 active=1   plane_mask=40   mode: "2560x720": 60 138000 ...
  connector[530]: DP-1   crtc=pipe B
  plane[154]: plane 1B   crtc=pipe B   fb=556   allocated by = cage   format=AR24   size=2560x720   crtc-pos=2560x720+0+0
  ```
  1B is the only plane holding a non-GNOME fb (1A: gnome-shell's XR30 1920x1080; cursor A: KMS thread). cage had exited at 11:31:43, but its framebuffer stayed scanned out on pipe B, and every Mutter commit there got EINVAL.
- A re-apply (`edge_mutter.reapply()`) didn't help: one more `Failed to post KMS update`, and the errors went on. Mutter moved the kiosk to eDP-1; the re-place fix put it back on DP-1.
- **A replug didn't recover it** (it did on Ubuntu). The errors stopped, and GNOME showed DP-1 in the layout at 2560x720@60.266 (sysfs connected, enabled, dpms On). But the Edge stayed black with its backlight on, and the pointer didn't appear on it. KMS then:
  ```
  crtc[271]: pipe B   enable=1 active=1   plane_mask=40   mode: "2560x720": 60 ...
  plane[154]: plane 1B   crtc=pipe B   fb=548   allocated by = KMS thread   format=XR24   size=2560x720   crtc-pos=2560x720+0+0
  ```
  GNOME's fb was scanned out, yet the Edge showed black.
- Setting it for lease again brought the dashboard back at once under cage. So the hardware path is fine and the fault is GNOME's state.
- **The uninstall order is clean:** with the kiosk stopped first (`switched DP-1 off`), the saved switch gave 0 errors, and the Edge showed wallpaper and pointer. The same held in the real uninstall. GNOME Settings' revoke under cage gave only one EINVAL pair, because GNOME saves the Edge switched off rather than driving it.
- The desktop session has written this up for a Mutter (or kernel) issue: the lease revoked before cage's framebuffer cleanup can switch the plane off.

### 3.4 No resume drop on GNOME 51.2

Ubuntu's GNOME 50.1 stopped offering the Edge after every suspend, and the launcher had to re-apply. Here 2 of 2 suspends leased on the first try. gnome-shell logged 0 `An output named 'lease-DP-2' already exists`. This points to Mutter having changed, rather than the bug needing Ubuntu's hybrid two-GPU setup (here a single i915 card). The desktop session will check Mutter's history.

### 3.5 dnf cancels GNOME Software's queued offline update

Installing cage and gcc with dnf printed `Warning: A pending offline transaction initiated by the following command will be invalidated: dnf5daemon-server ... To reschedule, run: dnf5daemon-server`. GNOME Software's update, queued for the next reboot, was dropped. Worth a line in the README for Fedora Workstation users: start it again from Software's Updates page.

### 3.6 Touch outside the lease (docs)

- With device mode on, there are two moments when cage doesn't hold the touchscreen. Both go to the laptop's screen:
  - GDM's login screen. A tap at the Edge's bottom right opened the accessibility menu on the laptop.
  - The ~30 s after a GNOME Settings change, until the launcher sets the Edge for lease again.
- In window mode (before install, after uninstall), a tap gives the kiosk window the keyboard focus.

## 4. Edge Dash fixes on test/device-mode-round

| Fix | Result |
|---|---|
| Heartbeat strip | works |
| Placement full screen on the Edge | works, including one Mutter move corrected by the re-place fix |
| Touch bound to the Edge on GNOME (3f52a76) | works: first time on GNOME. Logged `touchscreen bound to the Edge`; grep check 1; `already bound` on re-run; survives logout and the port move; far ends land as aimed |
| Laptop without the Edge waits in a window, goes full screen on plug-in | works |
| Staying on the Edge across suspends (window mode) | works (2 short cycles, no move at all) |
| Logout: no TransactionIsDestructive, no portal timeouts | works |
| The Edge at 100 % on GNOME (e2ac49d) | works: set to 1.25 in Settings; `window-rule.sh` logged `scale: the Edge set from 1.25 to 100 %`, GNOME asked Keep Changes, the dashboard resized live; restart: `placed on DP-2 2560x720`; far-end taps land as aimed |
| install.sh on Fedora | fails without `uv python install 3.13` (3.1) |

## 5. Smaller observations

- Every kiosk start logs `qt.qpa.services: Failed to register with host portal ... Connection already associated with an application ID` (GNOME only), sometimes twice.
- edge-dashboard exits 130 on every stop (known upstream).
- The lock watcher logs `no lock signal from org.freedesktop.ScreenSaver: ... NotSupported` and `no lock signal from hyprland_lock_notifier_v1` before settling on org.gnome.ScreenSaver. That's harmless, but noisy on GNOME.
- gnome-shell `meta_window_set_stack_position_no_sync: assertion 'window->stack_position >= 0' failed` around kiosk starts and replugs (also on Ubuntu).
- The kiosk log "running: 4 Seiten, 12 Widgets" is in German.
- `python3 -I -c "import edge_mutter"` from ~/.local/share/edge-device fails (-I drops the cwd). The handoff's commands use plain `python3 -c`, which works.
- Claude Code's `/terminal-setup` doesn't support Fedora's VTE terminal (Ptyxis); backslash+Enter or Ctrl+J give a new line.
- The test changed nothing in the user's config beyond Edge Dash's own install and gsettings binding, a uv-managed CPython 3.13.18, and the dnf packages uv, util-linux-script, cage and gcc (with deps). idle-delay and lock-enabled were restored. The laptop is back at scale 1.0. The Edge is on DP-2 (usb 3-2) as an ordinary monitor at 100 %, with the stock dashboard on it.
- Logs, on the laptop: ~/edge-test/ (notes.md, edgedash-install-{1,2,3}.log, dryrun.log, install.log, install-dp1.log, install-resave{1,2}.log, uninstall.log, kms-state-frozen.txt, kms-state-black.txt, window-rule-scale.log).
