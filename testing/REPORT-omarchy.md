# Edge device mode on Omarchy (Hyprland): test report

Tested 2026-12-09 on the user's laptop, following HANDOFF-omarchy.md, with you answering questions and pushing two fixes to `omarchy-test` during the test. Short version: **device mode works on Hyprland as it is** (override, lease, cage, touch, screenshots, unplug, suspend). Five things need work for a port: the lock watcher (no usable ScreenSaver), the lease that Hyprland never revokes (breaks the fallback), the `input` group (fixed in dcf0ab9, verified here), the live parameter clear (`printf ''` is a no-op, also on KDE), and the boot side (Limine, UKI, mkinitcpio). The Edge's serial number is redacted everywhere.

## 1. Environment
- Dell XPS 14 (DA14260, BIOS 1.3.1), Omarchy 4.6.0, kernel 7.2.3-arch1-1-ptl (linux-ptl; linux-omarchy 7.3.6 also installed)
- Hyprland 0.57.2 (11cbc6c), aquamarine 0.16.0, Lua config (~/.config/hypr/hyprland.lua), uwsm 0.27.2
- cage 0.3.1, wlroots0.20 0.20.2, Mesa 26.3.1 (iris), PySide6 6.12.1, Edge Dash 1.9.0-1 (upstream release package)
- GPU: Intel Panther Lake Arc B390, driver xe, single card0 (DP-1, DP-2, DP-3, eDP-1)
- Edge: USB-C direct, Corsair's cable, no power adapter; connector DP-1, which stayed DP-1 through every replug and the suspend. The user should note which physical port this is.
- Bootloader: Limine 12.11.3 with UKIs (limine-mkinitcpio-hook, limine-snapper-sync), Secure Boot off
- The user is in group `input` (Omarchy setup); see section 3
Setup detour: the first try gave USB only (USB 2.0 hub and HID, touch controller appearing and dropping, DP all disconnected, Edge dark). Both cable and port then changed and it worked. Confirmed after the test: the first cable. The non-Corsair cable gave no signal on DP-1, the port that works with Corsair's cable, so it cannot carry DP alt mode; the port was never the problem. Side note, not the cause: "ucsi_acpi USBC000:00: error -ETIMEDOUT: PPM init failed" at boot; /sys/class/typec empty.

## 2. Phase by phase
- 0 inventory: ok. CONFIG_DRM_LOAD_EDID_FIRMWARE=y, Intel xe, no NVIDIA.
- 1 install: works. drm_info is drm-info in Arch now. Kiosk as a window: "kiosk: placed on DP-1 2048x576" (auto scale 1.25), fills the Edge. Touch only acts while the pointer is on the Edge. 29 tests OK.
- 2 checks: as expected. Dry run: "Missing commands: grubby, dracut, lsinitrd, kscreen-doctor." (kwriteconfig6/kreadconfig6 present, from kconfig 6.32.) identify.py: "shown DP-1", user saw 417 full screen on the Edge.
- 3 override, live: works. edge_hw find: DP-1 nondesktop true, active_override DP-1. drm_info: connector 521 "non-desktop" = 1. No firmware errors, Edge dark. `hyprctl monitors` drops DP-1, `monitors all` keeps it disabled (0x0, x/y -1). Hyprland's log says nothing about non-desktop or leasing.
- 4 lease: WORKS. wp_drm_lease_device_v1 v1, /dev/dri/card0, connector 521 DP-1. check: "offered for leasing: ['DP-1']", "leased through /dev/dri/card0: 1 CRTC, 1 connector".
- 5 cage via kiosk unit: WORKS. "leased DP-1 through /dev/dri/card0", cage "Modesetting with 2560x720 @ 60.266 Hz", "kiosk: placed on DP-1 2560x720", dashboard on the Edge. Expected harmless lines seen, plus 2x "eglQueryDevicesEXT EGL_BAD_ALLOC" (harmless). Shim unchanged for the lease. But cage opened every input device (section 3).
- 6 touch: works with dcf0ab9. Before: touches went to the dashboard AND the laptop screen. Hyprland off live via `hyprctl eval 'hl.device(...)'`: touch stays on the Edge. udev rule: user:tyler:rw- on the multitouch node only (correct, adds nothing with the input group).
- 7 lock: FAILS (watcher); signal found. Dashboard up and usable while locked; lock-watch never fires. Use hyprland_lock_notifier_v1.
- 8.1 screenshot: works. 2560x720 PNG, image/png on the clipboard, notification (no thumbnail).
- 8.2 unplug: works, differently. Lease NOT revoked. cage "'DP-1' disconnected", "Turning off"; kiosk "target display gone: DP-1, hiding until it is back"; replug: cage "'DP-1' connected", modeset, "target display appeared: DP-1". Same cage process.
- 8.3 suspend: works. Omarchy locks before sleep; cage untouched across s2idle; dashboard and touch fine after unlock.
- 8.4 fallback: FAILS, section 5.

## 3. KDE pieces and confirmed counterparts
- installer checks: missing grubby, dracut, lsinitrd, kscreen-doctor. Needed instead: limine-update (or limine-mkinitcpio), lsinitcpio, objcopy (to read a UKI's .initrd), hyprctl. kwriteconfig6 exists, so the KDE touch step would silently write an unused kcminputrc.
- kernel argument: drop-in /etc/limine-entry-tool.d/90-xeneon-edge.conf with `KERNEL_CMDLINE[default]+=" drm.edid_firmware=DP-1:edid/xeneon-edge-nondesktop.bin"`, then `sudo limine-update`. Remove: delete it, limine-update. It lands in limine.conf's cmdline: lines and in each UKI's embedded .cmdline; with SB off the loader's line is what the kernel got. No /etc/kernel/cmdline, no GRUB.
- EDID in the initramfs: needed. The kms hook is on and xe.ko.zst is in the UKI's initramfs. /etc/mkinitcpio.conf.d/90-xeneon-edge-edid.conf with `FILES+=(/usr/lib/firmware/edid/xeneon-edge-nondesktop.bin)`, rebuilt by limine-update. Check: `objcopy -O binary --only-section=.initrd /boot/EFI/Linux/omarchy_<kernel>.efi X && lsinitcpio X | grep edid`. Two kernels, both UKIs rebuilt.
- ordinary-monitor check: read the kernel: connected and edge and not nondesktop. It agreed with Hyprland at every sample. Hyprland's view: DP-1 in `hyprctl monitors -j` (not `all`, which keeps a disabled entry). Make is "Cyrix Corporation", never match on make.
- desktop stops reading touch: `hyprctl keyword 'device[...]:enabled' false` gives "unknown request". Live: `hyprctl eval 'hl.device({ name = "wch.cn-touchscreen-1", enabled = false })'` and the same for "wch.cn-touchscreen" (mouse emulation, under mice; -1 is the multitouch, under touch; the suffix goes by creation order). Any config reload undoes it (seen: Super+L toggles layout here and reloaded), so it must be hl.device({...enabled = false}) in the Lua config. Not written.
- lock state: ScreenSaver is Omarchy's inhibit-only stand-in (no GetActive/ActiveChanged). Use hyprland_lock_notifier_v1.
- code window: works ("shown DP-1"). Side effect: Hyprland un-fullscreens the kiosk window on that workspace and leaves it tiled afterwards.
- screenshot notification: works, x-kde-urls ignored.
- NEW, serial: Hyprland's lease connector description has the serial; KWin's doesn't. Fixed in 3dd20b3, verified. Older journal lines from this test still have it.
- NEW, input devices: with the user in `input`, cage opened event0 (Lid Switch), 1 (Power Button), 2 (Sleep Button), 3 (AT keyboard), 4-7 (Video Bus, Intel HID, Dell WMI hotkeys), 8 and 11 (touchpad), 10 (Dell Privacy), 12 (PS/2 mouse), 13-14 (SoundWire HID), 19 and 20 (both Edge interfaces). User-confirmed: the touchpad moved a cursor on the Edge and its two-finger swipes changed pages; foot running `cat > keys.txt` inside cage recorded arrow keys, letters, Backspaces and Enter that the user typed into windows on the laptop screen. Fixed in dcf0ab9, verified: cage holds only event19; "Permission denied" for all others, including event20; touch works; touchpad inert; keys.txt stayed 0 bytes (deleted). This is a design bug wherever the user is in `input`.
- NEW, Edge Dash window rule: edge-dashboard-window-rule writes ~/.config/hypr/edge-dashboard.conf to be sourced from hyprland.conf, but Hyprland loads hyprland.lua. Upstream issue.

## 4. Locking
- Omarchy 4.6 does not use hyprlock or hypridle. The Omarchy shell (Quickshell) locks with WlSessionLock (ext_session_lock_v1); omarchy-system-lock calls `omarchy-shell lock lock`.
- One lock and unlock, all candidates watched:
  - hyprland_lock_notifier_v1 (throwaway lock_notify.py): 14:00:02.219 locked, 14:00:17.232 unlocked. Before suspend: 14:08:57.672 locked, 14:09:18.195 unlocked.
  - omarchy-shell journal agrees to the ms (session-locked=true, secure=true at .219, unlocked at 14:00:17.231); a log, not an interface.
  - lock-watch: only "watching the screen locker"; GetActive "No such method"; never stopped the kiosk.
  - gdbus ScreenSaver: nothing. gdbus --system login1: nothing at all.
  - LockedHint stayed "no" throughout: Omarchy's locker doesn't set it.
  - socket2: no lock event.
- The dashboard stayed up and usable while locked: Quick Action tiles would run on a locked machine.
- Signal to use: hyprland_lock_notifier_v1 (v1). Notifier: req 0 destroy, req 1 get_lock_notification(new_id hyprland_lock_notification_v1). Notification: req 0 destroy, ev 0 locked, ev 1 unlocked, no args. It fires on ext-session-lock, so it covers any locker on Hyprland. About 40 lines in LeaseClient style. The XML isn't installed; the header is /usr/include/hyprland/protocols/hyprland-lock-notify-v1.hpp.
- Not tested: idle screen-off (Omarchy's shell does idle now).

## 5. Monitor check and fallback
- Kernel flag vs Hyprland, every second over several replugs: agreed every time, both ways (set: nondesktop true and DP-1 gone from `hyprctl monitors`, same sample; cleared: nondesktop false and DP-1 listed 2560x720, same sample). While unplugged the flag is false but the connector is disconnected with no EDID: the condition must be connected and edge and not nondesktop. No disagreement just after a replug (1 s resolution).
- Bug (a), also KDE: `printf '' | sudo tee .../edid_firmware` changes nothing (tee issues no write; sysfs acts only on write). root-setup.sh uninstall's `printf '' > ...` is the same no-op, so "or replug the Edge" is wrong; so are the handoff's Phase 3 undo and Cleanup lines. Works: `printf '\0' | sudo tee /sys/module/drm/parameters/edid_firmware >/dev/null`, which reads back empty. Not echo.
- Bug (b), Hyprland only: the lease is never revoked on unplug. After clearing and replugging, Hyprland enabled DP-1 as a desktop monitor while cage still held the lease and modeset it too: desktop with the dashboard flashing every second, 34+ "connector DP-1: Atomic commit failed: Device or resource busy". The launcher's fallback waits for a revoke that never comes. After `systemctl --user restart edge-kiosk`: "waiting for KWin to offer DP-1 for leasing" forever (no kscreen-doctor), steady desktop, no dashboard. A port needs the launcher to watch the kernel flag while cage runs, stop cage when the Edge turns desktop, and use the same check while waiting.

## 6. Anything else
- Stopping the kiosk leaves the unit "failed" (exit 143 on SIGTERM; same on KDE). SuccessExitStatus=143 in the drop-in fixes it.
- The touch controller leaves USB ~12 s after the Edge goes dark and returns on the next modeset.
- Window mode on Hyprland: touch follows the focused monitor. Likely fix (untested): hl.device({ name = "wch.cn-touchscreen-1", output = "DP-1" }) or input.touchdevice.output (currently "[[Auto]]").
- Edge Dash's GPU widget: "NVML init failed: Driver Not Loaded" on Intel.
- Two "Atomic commit failed: Device or resource busy" in cage during normal running (14:06:32), no visible effect.
- Snapshots: limine-snapper-sync boots snapshots from saved UKIs in /boot/<machine-id>/limine_history/ with their own cmdline. A pre-install snapshot boots without the override (the launcher must fall back). A snapper rollback restores /etc and /usr/lib/firmware and can split them from /boot: rerun the installer after a rollback.

Still in place: branch omarchy-test at dcf0ab9 (your two commits, no local ones), lease_shim.so in the clone; Edge Dash 1.9.0 with its two services enabled; cage, drm-info, wayland-utils; ~/.config/hypr/edge-dashboard.conf (not sourced); empty /usr/lib/firmware/edid/; ~/edge-test (notes, logs with serial redacted, screenshots, lock_notify.py).
Removed: the drop-in, firmware file, udev rule, live parameter (empty), Hyprland device change (hyprctl reload), EDID copy, keys.txt. User confirmed the Edge is an ordinary monitor with the dashboard again.

## 7. Re-test of ef28662

Re-tested 2026-12-09, 14:41 to 14:57, same laptop, Corsair cable on DP-1 (the Edge's USB side behind its own USB 2.0 hub at usb 3-1). Clone at ef28662, `lease_shim.so` rebuilt, `python3 -I -m unittest discover -s tests`: 41 tests OK. `edge_hw.py find`: DP-1 connected, "edge": true. Baseline: stock kiosk "placed on DP-1 2048x576". **A, B and C all work.** One finding for the port (no touch after the fallback, see C), and the ordinary-mode touch mapping from section 6 is now tested and works.

Before the re-test:

- After the reboot for updates the stock kiosk filled the laptop screen. Cause: the Edge was not attached at that boot (DP-1 to DP-3 disconnected, no 1b1c USB device, no Type-C partner; its hub had disconnected at 14:21:14 and 14:22:29, before the reboot). Upstream 1.9.0 (`qml_kiosk/main.py`) goes fullscreen on the only screen when `pick_screen()` finds nothing and EDGE_OUTPUT is unset. Nothing of ours was involved.
- **The user is no longer in `input`.** Omarchy migration `~/.local/share/omarchy/migrations/1787865477.sh` ("Drop the default input group grant, which allowed unprivileged keylogging") ran `gpasswd -d tyler input` at 13:21:05, in the update before the first test. That session kept its old group list until the 14:23 reboot, so the first test ran with `input` and this one without. On current Omarchy the udev rule is needed, as on Fedora; it was installed for this re-test.

**A. Device mode: works.**

- Parameter set, replug: `edge_hw.py find` gives DP-1 "nondesktop": true, "active_override": "DP-1". `hyprctl monitors all` lists DP-1 with disabled=true (the first test saw it gone from the list). User: Edge dark.
- Touch controller came and went (4 s each) while the Edge had no picture, as before; it returned when cage modeset.
- Kiosk log: `leased DP-1 through /dev/dri/card0` (no description), cage "Modesetting with 2560x720 @ 60.266 Hz", `kiosk: placed on DP-1 2560x720`.
- udev rule: event19 (ID_INPUT_TOUCHSCREEN=1) has `user:tyler:rw-`, event20 (ID_INPUT_MOUSE=1) no user ACL. cage's `/proc/<pid>/fd`: only `/dev/input/event19` (plus card0 and renderD128); "Permission denied" for event0 to event18 and event20.
- Hyprland touch off live: `hyprctl eval 'hl.device({ name = "wch.cn-touchscreen-1", enabled = false })'` and the same for `"wch.cn-touchscreen"`, both "ok".
- User: dashboard on the Edge, taps and swipes work, laptop cursor stays still.
- One "connector DP-1: Atomic commit failed: Device or resource busy" at 14:46:34 during normal running, no visible effect (as in the first test). Harmless cage line: "Input device wch.cn TouchScreen cannot be mapped to an output device".

**B. Lock watcher (225891b, 2a4fbf2): works.**

- `python3 -I edge_device.py lock-watch` first line: "watching the screen locker (hyprland_lock_notifier_v1)".
- Lock, 14:47:46: watcher "session locked: kiosk stopped"; kiosk "switched DP-1 off"; systemd "Stopped". User: the Edge went dark at once, its "no signal" message came about 10 s later, then it slept.
- While locked (sampled every second): `is-active`/`is-failed` went deactivating, then **inactive**, never failed.
- Unlock, 14:48:01: watcher "session unlocked: kiosk started"; `leased DP-1 through /dev/dri/card0`; `kiosk: placed on DP-1 2560x720`. User: dashboard back at once and working. cage again held only event19.

**C. Fallback (beef449): works, with a touch gap.**

- `printf '\0' | sudo tee /sys/module/drm/parameters/edid_firmware >/dev/null`: reads back empty (14:49:13). Replug: DP-1 disconnected 14:49:24, connected 14:49:41.
- Kiosk log: 14:49:41 cage "'DP-1' connected", modeset; "kiosk: target display appeared: DP-1"; then **"the Edge is an ordinary monitor now (EDID override not active); stopping cage"**, in the same 1 s sample in which Hyprland listed DP-1 at 2560x720. Then "The Wayland connection broke. Did the Wayland compositor die?", "Main process exited, code=exited, status=1/FAILURE", "Failed with result 'exit-code'"; 14:49:44 "Scheduled restart job, restart counter is at 1"; **"the Edge is an ordinary monitor (EDID override not active); running the kiosk the old way"**; 14:49:45 **"kiosk: placed on DP-1 2048x576"**.
- **0 "Atomic commit failed"** (first test: 34+). User: no flashing or flicker; the dashboard came up at once as an ordinary second monitor.
- The restart goes through a failed result (the kiosk exits 1 when cage goes away). Restart=on-failure covers it; sampled at 1 s the unit read "activating", never "failed".
- **Finding: no touch after the fallback.** The dashboard stayed live (CPU widget, heartbeat seq counting) but ignored taps, because Hyprland's touch for the Edge was still off from A. Live, `hyprctl reload` undoes that. But if an install makes it lasting (`hl.device({ ... enabled = false })` in the Lua config, as section 3 suggests), every fallback leaves the Edge with no touch until someone edits the config. Either the fallback turns Hyprland's touch for the Edge back on (live `hl.device({ name = ..., enabled = true })` before running the old way), or the switch-off stays live-only and the launcher applies it while cage runs.

**Ordinary mode on Hyprland (stock Edge Dash, after cleanup):**

- With Hyprland's touch back on (`hyprctl reload`), touches on the Edge acted on the laptop screen (`input:touchdevice:output` is "[[Auto]]").
- **Touch mapping, now tested:** `hyprctl eval 'hl.device({ name = "wch.cn-touchscreen-1", output = "DP-1" })'` gives "ok". User: touch stays on the Edge and works with the laptop screen focused; the laptop is unaffected. Mapping the multitouch device alone was enough. It survived a replug of the Edge (device re-created). Live only; the lasting form would be the same `hl.device` call in the Lua config, or in Edge Dash's own Hyprland snippet. Not written.
- After the final replug the stock kiosk logged "target display gone: DP-1", "target display appeared: DP-1", "placed on DP-1 2048x576". The window was fullscreen (state 2; workspace 11 `hasfullscreen` true) but the Omarchy bar (`omarchy-bar`, top layer) was drawn over it. `systemctl --user restart edge-kiosk` cleared it. Likely cause: Hyprland hides top-layer surfaces when a window goes fullscreen, and the bar recreated its layer on the new DP-1 after the kiosk was already fullscreen. Not device mode; upstream or Hyprland.

**Cleanup:** drop-in removed (unit back to `/usr/lib/systemd/user/edge-kiosk.service`), kiosk restarted; firmware file and udev rule removed by the user, `udevadm control --reload`; parameter empty; `hyprctl reload`; EDID copy deleted; lock watcher and samplers stopped. User replugged: the Edge is an ordinary monitor with the dashboard (after the kiosk restart above). Still in place: the live touch mapping on DP-1 (until the next Hyprland reload or login); the clone at ef28662 with `lease_shim.so`; logs `~/edge-test/lock-watch-retest.log`, `retest-kiosk-state.log` and `retest-dp1-state.log`.
