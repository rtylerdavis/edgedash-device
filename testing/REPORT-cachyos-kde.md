# Edge device mode on CachyOS (KDE Plasma): test report

Tested 2026-12-12 on the user's Dell Latitude 9430, following HANDOFF-cachyos.md, with the desktop session answering questions and pushing one fix during the test. No EDID bytes, serial numbers or machine ids appear here.

**Short version: device mode works on CachyOS KDE Plasma with Limine and mkinitcpio, from boot to uninstall.** This is the first KDE + Limine round, and the path from the Omarchy and CachyOS Hyprland rounds carries over unchanged. In detail:
- The installer's warning "KDE Plasma with Limine and mkinitcpio has not been tried yet" can now go.
- Plasma Login Manager respects non-desktop, so the Edge stays dark at the login screen. CachyOS Hyprland's greeter didn't.
- Replugs in device mode were slow, about 17 s with "no signal" first. KWin offers the Edge, then takes the lease back 0.3 to 0.5 s later, and cage then hung until the launcher's 10 s kill. Fixed during the round (a9d6fbf, kill after 2 s once the lease is revoked): now 9 to 11 s, with no "no signal" screen.
- In window mode, KWin gives the kiosk the keyboard focus on every restart and replug. A KWin `acceptfocus=false` rule fixes it, at the cost of typing into the kiosk; tested by hand. Focus stealing prevention (`fsplevel`) does not.
- Not Edge related, but worth a README line: a kernel argument typed into /boot/limine.conf by hand is lost the next time a pacman hook regenerates it. Device mode's /etc/limine-entry-tool.d drop-in survives this.

## 1. Environment

- Dell Latitude 9430 (BIOS 1.39.1), Intel Alder Lake Iris Xe, driver i915, single card1 (eDP-1, DP-1, DP-2, HDMI-A-1). The Edge is on DP-1 every time.
- CachyOS rolling, kernel 7.3.8-1-cachyos (and linux-cachyos-lts 6.18.67 installed), CONFIG_DRM_LOAD_EDID_FIRMWARE=y.
- Kernel command line carries `i915.enable_psr=0` (the user's fix for this Latitude's redraw glitches), in /etc/default/limine; see 3.4.
- KDE Plasma 6.8.4 (kwin, plasma-workspace, xdg-desktop-portal-kde 6.8.4), Wayland session. Login: plasma-login-manager 6.8.4.
- KF6 6.32.0, KDE Gear 26.12.0, qt6-base 6.12.1-2.1, Mesa 26.3.2. These came with a `pacman -Syu` at the start of the round; the kernel was unchanged.
- cage 0.3.1, wlroots0.20 0.20.2 (installed by edge_setup.py install).
- Boot:
  - limine 12.11.3, limine-mkinitcpio-hook 1.41.0, limine-snapper-sync 1.33.1, mkinitcpio 42.2.
  - No UKIs. ESP at /boot (vfat, fmask 0077).
  - Secure Boot off. No disk encryption (btrfs, snapper).
- mkinitcpio HOOKS: base systemd autodetect microcode modconf block keyboard sd-vconsole plymouth filesystems, plus sd-btrfs-overlayfs from limine-snapper-sync. No kms hook.
- The user is not in the `input` group, which is the intended case.
- Edge Dash: test/device-mode-round at 05d28ab. Its kiosk uses PyPI's PySide6 6.12.1 in .venv-kiosk (see 3.5).
- edgedash-device: main, b699bb8, then a9d6fbf from step 3 on.

## 2. Step by step, with timings

### 0. Inventory

ok, the same boot tooling as the Hyprland round.
- limine-update, lsinitcpio and mkinitcpio are present; `command -v mkinitcpio` is limine-mkinitcpio-hook's /usr/local/bin wrapper, as before.
- /etc/limine-entry-tool.d did not exist yet; install created it.
- /boot is root-only; status reads it through sudo.

### 1. Edge Dash (window mode)

- **Before install.sh:**
  - At the first plug-in, KDE asked how to use the new monitor; the user chose "change nothing". It did not ask again at any later replug, in either mode.
  - install.sh stopped at once: `'uv' not found. sudo pacman -S uv`. `pacman -S uv` then failed because the sync database was two days old and the repos had moved from uv 0.13.14 to 0.13.15. The krfoss mirrors answer the missing .sig with a 22 KB 404 page, so pacman reports "Maximum file size exceeded" and doesn't try the next mirror. That looked like a mirror fault at first. `pacman -Syu uv` fixed it (51 packages, no kernel). This isn't Edge related.
- **install.sh** (~18 s plus the PySide6 download): exit 0, with one point: `the settings window is missing a library. sudo pacman -S webkit2gtk-4.1`. It named the right pacman package; the user installed it.
  - "no recent PySide6 on the system, installing one for the kiosk (about 700 MB)": PyPI wheel; see 3.5.
  - The KWin rule was written for app id edge-dashboard and KWin reloaded. Both services were running.
- **Heartbeat strip:** works. Clock and connection dot are live (qt6-base 6.12.1-2.1, PySide6 6.12.1 from PyPI).
- **Placement:** full screen on the Edge ("placed on DP-1 2560x720" ~1 s after start). The first start did not take the focus. A restart does; see 3.2.
- **Global shortcuts:** on the first start, KDE's GlobalShortcuts portal dialog for Edge Dash's three page keys appeared on the Edge, on top of the kiosk, without the focus. The user found it minutes later; see 3.3. Tapping OK didn't work (touch goes to the laptop), so the user clicked it with the mouse. After that, Ctrl+Alt+PgDn (Fn+Ctrl+Alt+Down on this keyboard) turns pages.
- **Laptop without the Edge:** unplugged, rebooted and logged in. "no output matching '2560x720' yet; waiting in a window": a small centred window on the laptop. ok.
  - At the replug it went full screen on the Edge at once, with no popup. The focus left the terminal, which is the accepted window-mode case.
  - Log: placed 13:38:21.894, "target display gone" 70 ms later, back and placed again 1.3 s later. It's the same KWin bounce as in 3.1.
- **Touch in window mode:** taps on the Edge land on the laptop's screen. That's KDE's default touchscreen mapping, already on the upstream docs list.
- Suspend across window mode is a GNOME item; skipped.

### 2. Install device mode

- **Dry run:**
  - Warning: "KDE Plasma with Limine and mkinitcpio has not been tried yet" (expected).
  - It would offer `sudo pacman -S --needed --noconfirm cage`; gcc was already there.
  - The code showed on the Edge (DP-1, i915) and the user typed it. The plan names the Limine + mkinitcpio path, the kiosk drop-in, edge-lock-watch, KDE touchscreen re-enable, and root-setup.sh install DP-1.
  - Without a terminal (from Claude's shell) the dry run cancels at the code prompt and changes nothing. That's correct, but it means even `--dry-run` needs a person at the Edge.
- **Install** (~32 s):
  - cage offered and accepted. Pulled libliftoff, seatd, wayland-protocols 1.50, wlroots0.20 0.20.2, xcb-util-errors, cage 0.3.1.
  - Under `--noconfirm`, pacman still printed two provider prompts (libliftoff, seatd; cachyos-extra-v3 vs extra) and took the default. Cosmetic.
  - cage's post-install text about choosing polkit or seatd needed nothing.
  - The code showed on the Edge, the user typed it, and it was confirmed.
  - sudo asked once, for pacman; the root part reused it. limine-update rebuilt the initramfs of both kernels, each with `90-xeneon-edge-edid.conf`.
  - Snapper took snapshots 13 and 14 around the cage install.
- **status:** boot side limine, DP-1, i915, firmware file yes, both drop-ins, in /boot/limine.conf yes, EDID in linux-cachyos and linux-cachyos-lts initramfs yes, running kernel no, live parameter set, touch udev rule yes.
- The Limine drop-in uses `KERNEL_CMDLINE[default]+=`, so the PSR argument in /etc/default/limine stayed. Both were on /proc/cmdline after the reboot.

### 3. Device mode at work

- **Boot:** the usual boot screen and no hang. There is no disk prompt because the disk isn't encrypted. The Edge stays dark through boot and through Plasma Login Manager, then shows the dashboard at login.
- **Lease:** unit start 13:45:17.228, `leased DP-1 through /dev/dri/card1` at 17.455, QML "placed on DP-1" at 18.911. kscreen-doctor lists only eDP-1.
- **Touch:** works on the dashboard and not on the laptop. cage holds only /dev/input/event20.
  - cage logs libseat "Permission denied" for five other input nodes, and "TouchScreen cannot be mapped to an output device" (info). All harmless.
- **Lock watcher:** "no lock signal from hyprland_lock_notifier_v1", then "watching the screen locker (org.freedesktop.ScreenSaver)" and "watching for suspends (logind's PrepareForSleep)".
- **Kiosk restart:** the focus stays in the terminal, in contrast to window mode. Leased +0.14 s, placed +0.95 s.
- **Lock and unlock:** the Edge goes dark at once ("screen locked or blanked: kiosk stopped"). Unlock 13:48:24.305, leased .427, placed 25.252. User: ~2 s.
- **Suspend and wake:** "suspending: kiosk stopped" at 13:48:46.977, and the Edge goes dark at once. s2idle entry 52.073, exit 57.015. Unlock 59.915, leased 13:49:00.018, placed 00.848. User: ~3 s after unlock.
- **Unplug and replug:** works, slowly before the fix; see 3.1. No KDE popup, and the focus stays in the terminal.

  | replug | lease → revoked | cage stop | lease → placed | user, plug → dashboard |
  |---|---|---|---|---|
  | 1 (b699bb8) | 0.29 s | killed at 10 s | 14.4 s | ~12 s, "no signal" first |
  | 2 (b699bb8) | 0.49 s | killed at 10 s | 14.7 s | ~17 s, "no signal" first |
  | 3 (b699bb8) | 0.46 s | killed at 10 s | 14.5 s | ~17 s, "no signal" first |
  | 4 (a9d6fbf) | 0.46 s | killed at 2 s | 6.4 s | 9 to 11 s with the Corsair splash, no "no signal" |
  | 5 (a9d6fbf) | 0.29 s | killed at 2 s | 6.9 s | 9 to 11 s, no "no signal" |

### 4. Fallback, both ways

- **Override cleared live, then replug:** "the Edge is an ordinary monitor (EDID override not active); running the kiosk the old way" at 13:56:06.597, placed 07.216.
  - The stock kiosk runs as a window, full screen on the Edge.
  - There was no KDE popup. The focus left the terminal (3.2), and taps land on the laptop's screen.
- **Override set back, then replug:** "the Edge is a device again (EDID override active); stopping the kiosk, to run it on the lease" at 13:57:26.766, leased 26.791, placed 27.769.
  - No bounce this time. User: ~7 s from plug-in, ~2 s after the Corsair splash.

### 5. Recovery path (look only)

At the first reboot after install:
- **Snapshots:** Limine's menu lists snapshots, the newest #14 at ~13:42. It was taken after the cage install and before the root part, so it is a valid pre-override snapshot.
- **Editor:** `e` on the entry opens Limine's editor, which shows `drm.edid_firmware=DP-1:...`. Esc left it without booting anything changed.

### 6. Uninstall (Edge plugged in)

- `./edge_setup.py uninstall` (sudo, limine-update), then a reboot.
- `root-setup.sh status`: connector none, every item no, live parameter ''. /proc/cmdline carries only i915.enable_psr=0. edge_setup status: "not installed", lock watcher not-found, kiosk drop-in no.
- The kiosk is back in window mode, full screen on DP-1. Touch goes to the laptop.
- Leftovers:
  - Two empty directories, /etc/limine-entry-tool.d and /usr/lib/firmware/edid (no package owns either).
  - cage and its dependencies stay installed.

## 3. Findings

### 3.1 KWin bounces the lease on every hotplug, and cage then hangs (fixed in this repo, a9d6fbf)

- In device mode, after a replug KWin offers DP-1 and the launcher leases it. KWin then revokes the lease 0.3 to 0.5 s later: 5 of 5 replugs here, against about 1 in 10 on the desktop session's machine.
- cage then fails to tear down: "Unable to get gamma lut size", "connector DP-1: Atomic commit failed: No such file or directory" twice, and "Failed to disable CRTC 272". It doesn't exit, so the launcher waited its full 10 s ("cage did not stop within 10 s; killing it"). The unit exited 1, and systemd restarted it ~3.2 s later. The next lease holds.
- Window mode shows the same bounce: "target display gone" 70 ms after "placed", then back 1.3 s later.
- **Fix (a9d6fbf):** after a revoke, cage gets 2 s before SIGKILL; normal stops keep 10 s. Verified with two replugs: lease → placed went from 14.5 s to 6.4 to 6.9 s, and the Edge no longer shows "no signal".
- What's left of the delay is mostly systemd's RestartSec. The desktop session will look at a shorter RestartSec in the drop-in after the round.
- The re-arm after the step 4B fallback did not bounce.

### 3.2 In window mode, the kiosk takes the keyboard focus on every restart and replug (Edge Dash, KDE)

- `systemctl --user restart edge-kiosk`, and every replug in window mode, move the keyboard focus to the kiosk. The first start by install.sh did not.
- The kiosk never asks for activation (no requestActivate or raise in shell/qml_kiosk), so KWin is activating a newly mapped window.
- The KWin rule from window-rule.sh only sets skippager, skipswitcher and skiptaskbar. Hyprland gets `no_initial_focus`; KDE gets nothing equivalent.
- Tried by hand after the uninstall, adding each to the rule group in kwinrulesrc, then `qdbus6 org.kde.KWin /KWin reconfigure`, then a restart and a replug:
  - `fsplevel=4`, `fsplevelrule=2` (focus stealing prevention forced to Extreme): **no effect**. Restart and replug still take the focus.
  - `acceptfocus=false`, `acceptfocusrule=2` (what `EDGE_KIOSK_NO_FOCUS=1` writes): **works**. Restart and replug leave the focus in the terminal.
    - Mouse clicks, swipes and buttons on the kiosk still work, and typing goes on in the terminal right after clicking the kiosk.
    - The known cost: no typing into the kiosk. Edge Dash has text input (the notes widget, for one), which is why window-rule.sh keeps `EDGE_KIOSK_NO_FOCUS` off by default. The user's current pages have no text field, so this wasn't tested.
- **Conclusion:** on KDE, `acceptfocus` works at the cost of keyboard input into the kiosk; `fsplevel` does nothing. It's on the upstream list that way.
- The original kwinrulesrc was restored afterwards.
- In device mode none of this applies. The kiosk is inside cage, KWin never sees a window, and the focus stayed put on restart, unlock and replug.

### 3.3 The first-run GlobalShortcuts dialog lands on the Edge (Edge Dash, KDE, window mode)

- At the first start, backend/shortcuts.py calls BindShortcuts (next-page, previous-page, first-page: Ctrl+Alt+PgDn/PgUp/Home) with no parent window. xdg-desktop-portal-kde put its dialog on the Edge, on top of the full-screen kiosk. It didn't take the focus, so the user only noticed it minutes later.
- The cause isn't settled: the kiosk did not have the focus at the time. The remaining candidates are KWin's active output following the pointer (its position at the time is unknown) and the portal choosing a parent from the app id.
- Touch couldn't reach the dialog (3.2's touch mapping), so it needed the mouse.
- It's a one-time dialog; later starts find the keys bound in kglobalshortcutsrc. With device mode installed before the first start, the Edge isn't a KDE output, so the dialog should land on the laptop. That wasn't reproduced.

### 3.4 Kernel arguments typed into /boot/limine.conf are lost on update (CachyOS, README note)

- `i915.enable_psr=0` had been added to /boot/limine.conf by hand. After `pacman -Syu`, the limine-snapper-sync hook regenerated limine.conf from /etc/default/limine and dropped it, and the Latitude's redraw glitches came back.
- Fixed with `KERNEL_CMDLINE[default]+=" i915.enable_psr=0"` in /etc/default/limine, then limine-update.
- Device mode's /etc/limine-entry-tool.d drop-in is the durable way, and it combined correctly with the line above.

### 3.5 install.sh takes PyPI's PySide6 silently on Arch and CachyOS (Edge Dash, known)

- `pyside6` was not installed. `system_pyside_fits` failed quietly, and install.sh printed only "no recent PySide6 on the system, installing one for the kiosk (about 700 MB)". It took the PyPI wheel, which has no H.264.
- `KIOSK_PACKAGES_ARCH` ("pyside6 python-yaml qt6-declarative ...") is used only in the `pkg_hint` of the two failure paths (install.sh:181, 193). It's never offered first when there is no system PySide6.
- Already on the upstream list from the Hyprland round. This round kept the PyPI kiosk, as a README user would get it.

### 3.6 A stale pacman database looks like a mirror fault (CachyOS, not Edge)

When a fresh install's database is behind the repos, `pacman -S <pkg>` asks for a file the mirrors no longer have. The krfoss mirrors return a 404 page over 16 KB for the .sig, and pacman fails with "Maximum file size exceeded" instead of moving on. `cachyos-rate-mirrors` ranks those mirrors first. The answer is `pacman -Syu <pkg>`, as Arch expects. A hint in the README's Arch install line, "pacman -Syu" rather than "-S", would save the next person from it.

## 4. Edge Dash fixes on test/device-mode-round

- **Heartbeat strip:** works (qt6-base 6.12.1-2.1).
- **Placement:** works; full screen on the Edge.
- **Focus at placement:** not kept on restart or replug in window mode (3.2). The first start kept it.
- **Laptop without the Edge:** works; small window, then full screen on replug.
- **Window rule:** KWin rule written and KWin reloaded automatically. No line to add by hand on KDE.
- **Global shortcuts:** work after the first-run dialog (3.3).

## 5. Smaller observations

- KDE's new-monitor popup appeared once, at the very first plug-in, and never again, including on the fallback replug in step 4A.
- The kiosk's "running: 4 Seiten, 12 Widgets" log line is hard-coded German (shell/qml_kiosk/bridge.py:567). Already on the upstream list.
- cage's libseat "Permission denied" lines for every non-touch input node look alarming in `journalctl`, but they're the intended effect of not being in the `input` group.
- Plasma Login Manager (KDE's default greeter on CachyOS) respects non-desktop: the Edge stayed dark at the login screen with no extra config, unlike noctalia-greeter on CachyOS Hyprland.
- edge_setup.py's `--dry-run` still shows the code and waits for it, so it can't run unattended.
