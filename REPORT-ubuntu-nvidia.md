# Edge device mode on Ubuntu 26.04 (GNOME, Intel + NVIDIA): test report

Tested 2026-12-09 on the user's Dell Precision 3581, following HANDOFF-ubuntu-nvidia.md, with you pushing fixes to `omarchy-test` during the test (5acd74d, f8adaf5, 03144fa, d1e1152, 3b9b7ab). Short version: **device mode works on GNOME on the Intel GPU**: override, lease, cage, touch with the grab, lock, idle blank and unplug. **Suspend does not**: after any suspend, Mutter 50.1 stops offering the Edge for leasing until it is physically replugged or the user logs in again. Nothing in software brings it back (experiments B, C and the combo). The NVIDIA path can't be tested on this laptop: it is Optimus-only, with no port on the RTX 2000 and no MUX in the BIOS. GNOME Shell crashed once (19:15:59). No serial numbers or EDID bytes appear anywhere in this report.

## 1. Environment
- Dell Precision 3581, BIOS 1.26.0. Ubuntu 26.04.1 LTS, kernel 7.0.0-48-generic, CONFIG_DRM_LOAD_EDID_FIRMWARE=y.
- GNOME Shell 50.1, Mutter 50.1 (libmutter-18-0 50.1-0ubuntu2.2), Wayland.
- GPUs:
  - Intel Raptor Lake-P Iris Xe, i915, card1 (0000:00:02.0). It drives every output: eDP-1, DP-1, DP-2, HDMI-A-1.
  - NVIDIA RTX 2000 Ada Laptop (AD107GLM), PCI "3D controller", card2 (0000:01:00.0), with no connectors at all. Driver 620.73.04 with the OPEN kernel modules; nvidia_drm modeset=Y, fbdev=Y; prime-select on-demand.
- BIOS graphics: no Hybrid Graphics, discrete-only or "Discrete Graphics Controller Direct Output Mode" option. The only related setting is adaptive C-states for discrete graphics. Dell's 3581 External Display Connection Guide gives the same display counts for the iGPU, A500, A1000 and RTX 2000 Ada models. A Dell Community post from a 3581 RTX 2000 Ada owner says the outputs are on the Intel CPU, and that Optimus "could not be overruled". So the laptop is Optimus-only, and NVIDIA KMS can't be tested on it.
- The Edge: DP-2 on card1 (connector id 535), through USB-C. Its touch controller is 27c0:0859: event18 multitouch, event19 mouse emulation.
- cage 0.2.1, wlroots 0.19.2, Mesa 26.2.4 (iris), PySide6 6.10.2 / Qt 6.10.2 (Ubuntu packages), Edge Dash 1.9.0.
- Secure Boot on, with lockdown in integrity mode. Boots through shim and GRUB. Hibernation is restricted by lockdown; suspend (s2idle) works.
- Groups: adm cdrom sudo dip plugdev users lpadmin lxd. No `input`, `video` or `render`.

## 2. Phase by phase
- **0 inventory:** done. Every port is on card1/i915; the NVIDIA card has no connectors.
- **1 install:** works, after adding packages. Missing: cage, drm-info, wayland-utils, evtest, socat, wl-clipboard (all available as packages). Edge Dash's install.sh says "PySide6 of the system: fits", but the kiosk fails until `qml6-module-qtquick{,-controls,-dialogs,-effects,-layouts,-shapes,-window,-templates} qml6-module-qtcore qml6-module-qtmultimedia python3-pyside6.qtwebenginequick` are installed. That is an upstream bug (section 7).
- **2 checks:** as expected. identify.py showed 417 on the Edge. The stock kiosk logs "placed on DP-2 2048x576" but appears on eDP-1 (upstream bug, section 7). Unit tests: 41, later 49, all OK.
- **3 override, live:** works. find: DP-2 nondesktop true, active_override DP-2. drm_info: non-desktop = 1. Mutter drops DP-2 from GetCurrentState entirely. Redone twice after reboots, with the same result.
- **4 lease:** works. Mutter advertises one wp_drm_lease_device_v1 per GPU (card2 and card1). The description is "CRX XENEON EDGE", with no serial (unlike Hyprland). check: "leased through /dev/dri/card1: 1 CRTC, 1 connector". There is a double offer at startup (section 4).
- **5 cage through the kiosk unit:** works. "leased DP-2 through /dev/dri/card1", "Modesetting with 2560x720 @ 60.266 Hz", "placed on DP-2 2560x720". EBUSY commits: see section 6.
- **6 touch:** works with 5acd74d. Before the fix, GNOME read event18 while cage ran: taps clicked laptop windows and 4-finger gestures moved them. `evtest --grab` on event18 alone shut GNOME out, and event19 stays silent on touch. With the shim's grab, the user confirmed touch stays on the Edge and nothing reaches the laptop.
- **7 lock:** works with f8adaf5. Before the fix, Mutter switched DP-2 off about 0.5 s after org.gnome.ScreenSaver ActiveChanged(true) and never back on, and cage then failed every commit with EINVAL. Now lock-watch on org.gnome.ScreenSaver stops and starts the kiosk (section 5).
- **8.1 screenshot:** works. A 2560x720 PNG, and image/png on the clipboard. The Heartbeat bar is empty (upstream `goto` bug).
- **8.2 unplug:** works. Mutter revokes the lease about 3 s after the unplug, as KWin does. The kiosk restarts, waits, and leases again on replug. The dashboard came back by itself.
- **8.3 suspend:** FAILS (section 5). The Edge stays dark after resume until a physical replug.
- **8.4 fallback:** works for the launcher, but the window lands on the wrong output. With the parameter cleared and a replug: "the compositor revoked the lease; stopping cage", a restart, "waiting for the compositor to offer DP-2", then 5 s later "the Edge is an ordinary monitor (EDID override not active); running the kiosk the old way" and "placed on DP-2 2048x576". The window appeared on eDP-1 (upstream Main.qml bug). Nothing flashed. Touch went to the laptop screen, because the GNOME touch mapping was unset by then.
- **9 boot side:** section 8.

## 3. NVIDIA
- The override is moot here: no output is wired to the RTX 2000, and the BIOS has no MUX. Phase 3b was not needed.
- PRIME offload still works throughout, including with experiment A. Settings, started with "Launch using Discrete Graphics Card", held /dev/nvidia0, nvidiactl, nvidia-modeset and renderD129.
- cage opens renderD129 once at startup but renders on iris. GNOME itself keeps the dGPU awake (runtime_status active with or without cage).

## 4. GNOME: lease offers
- **Single offer after a live override:** when GNOME starts with the Edge as an ordinary monitor and the override is applied live, DP-2 is offered only on the card1 lease device.
- **Double offer at startup:** when Mutter starts with DP-2 already non-desktop (every relogin while the override is on, and every boot of an installed setup), DP-2 is offered on BOTH lease devices, card2 listed first. check: `['DP-2 (0000:01:00.0)', 'DP-2 (0000:00:02.0)']`. A lease request through card2 fails: "Failed to create lease from connector list: Failed to find connector 535 (/dev/dri/card2)". Fixed on our side by d1e1152, which leases only from the GPU the connector is wired to (verified in the double-offer state).
- **Experiment A:** the udev tag `mutter-device-ignore` on the NVIDIA card. After a relogin Mutter logs "Ignoring DRM device '/dev/dri/card2'", there is one lease device, and DP-2 is offered once. Offload still works. A does NOT fix the resume problem.
- **The sticky TAGS:** after the rule was removed, reloaded and triggered, card2's CURRENT_TAGS lost the tag, but TAGS (every tag since the device appeared) kept it, and Mutter still ignored card2 after a relogin. Only the reboot undid it. Anyone undoing such a rule needs a reboot.
- **Unplug:** Mutter revokes the lease. On a replug it offers DP-2 again; the uevents carry HOTPLUG=1 and CONNECTOR=535.
- **The lock signal to use:** org.gnome.ScreenSaver (GetActive, ActiveChanged), and logind PrepareForSleep for suspend. org.freedesktop.ScreenSaver answers NotSupported and never signals. LockedHint follows only the lock, not idle blanking.
- **Touch:** GNOME reads the Edge's touchscreen while cage runs; the shim's grab (5acd74d) fixes it. In window mode, GNOME maps the touchscreen to eDP-1 unless the serial-keyed mapping `org.gnome.desktop.peripherals.touchscreen:/org/gnome/desktop/peripherals/touchscreens/27c0:0859/ output = ['CRX','XENEON EDGE',<serial>]` is set. `['DP-2']` is rejected ("must have at least 3 values"), and an empty serial is accepted but never matches.

## 5. Lock, idle blank and suspend timelines
Times are from the journal (short-precise) and a 0.1 to 0.2 s dpms poll.
- **Before the fixes, lock:** LockedHint yes at 19:03:50.259; ActiveChanged(true) at +623 ms; Mutter PowerSaveMode 3 at +984 ms; DP-2 dpms Off at +1.10 s; first EINVAL at 19:03:51.876. DP-2 stayed Off after unlock: 164 EINVAL in 75 s.
- **Before the fixes, idle blank:** ActiveChanged(true) at 19:01:56.183; PowerSaveMode 3 at +514 ms; DP-2 Off at +542 ms; EINVAL at +943 ms. 260 EINVAL; stuck.
- **Lock with f8adaf5:** ActiveChanged(true) at 19:38:55.867, then "session locked: kiosk stopped" and "switched DP-2 off" at 19:38:56; DP-2 Off at 19:38:56.306. Unlock: ActiveChanged(false) at 19:39:10.627, then "session unlocked: kiosk started", a lease on card1 and "placed" at 19:39:11. 0 EINVAL. The user confirmed.
- **Idle blank with f8adaf5 (idle-delay 60, lock off):** ActiveChanged(true) at 19:40:35.261, kiosk stopped, both screens Off at 19:40:35.9. Wake: ActiveChanged(false) at 19:40:45.580, DP-2 On at 19:40:45.984, placed at 19:40:46. 0 EINVAL. The user confirmed. Nit: lock-watch logs "session locked" for an idle blank too.
- **Suspend 1 (19:14:40, before the fixes):** EINVAL started before suspend entry, with 6 EACCES during resume, then EINVAL at ~3/s. The lease wasn't revoked; the Edge stayed dark. A kiosk restart at 19:15:36 waited 22 s for an offer that never came, then gnome-shell crashed at 19:15:59 (section 6).
- **Suspend 2 (19:43, my soak watchdog stopped the kiosk):** logind at 19:43:05.024; both screens Off and one gnome-shell Cursor EINVAL at 05.568; ActiveChanged(true) at 06.144, only 40 ms before PM entry at 06.185. So GNOME's lock signal comes after Mutter's power-off on suspend. After resume, DP-2 was offered only on card2 (startup double-offer state).
- **Suspend 3 (live override, 3b9b7ab hook):** logind at 20:00:19.502; "suspending: kiosk stopped" at 19.510; "switched DP-2 off" at 19.888; both screens Off at 19.906; gnome-shell Cursor EINVAL at 19.978 (70 ms after cage was gone); PM entry at 20.603. After resume, DP-2 was offered on NEITHER device. The kernel kept DP-2 connected, and no hotplug was logged.
- **Suspend 4 (experiment A):** same pattern, 20:17:58.579 to 59.752. After resume, the single lease device offered nothing.
- **Suspend 5 (before experiment C):** 20:48:44.436 to 45.555; offered nowhere after resume.
- **Suspend 6 (no lease at all; kiosk and lock-watch stopped, DP-2 offered beforehand):** logind at 20:54:17.226; gnome-shell Cursor EINVAL at 17.709; PM entry at 18.318; exit at 20:54:33.768. After resume, DP-2 was offered on neither device. This rules out a lost lease-finished event: **Mutter drops the non-desktop connector from its lease offers across any s2idle suspend.**
- **What gets it back:** a physical replug, every time (the waiting launcher then leases by itself within about a second), or a relogin.
- The 3b9b7ab hook does what it should: it stops the kiosk within 10 ms of logind's announcement, before Mutter's power-off. It can't fix the resume drop.

### Experiments B, C and the combo (all in the dropped state, launcher waiting)
- **B, software replug** (`status` off, 2 s, detect): the status read "disconnected" in between. Two uevents went out, "change .../drm/card1", HOTPLUG=1, with no CONNECTOR property. Mutter didn't react and logged nothing.
- **For comparison, a physical replug:** 4 uevents, each HOTPLUG=1 with CONNECTOR=535. Mutter re-offered DP-2.
- **C, a synthetic per-connector hotplug:** a write of `change <uuid> EDGECONNECTOR=535` to card1's uevent file, plus a test udev rule turning SYNTH_ARG_EDGECONNECTOR into HOTPLUG=1 and CONNECTOR=535. The first try failed with -EINVAL, "incorrect uevent action arguments", because synthetic argument keys must be alphanumeric (no underscore). The dry run then gave the expected UDEV event, and Mutter was unaffected. After a suspend it was delivered (HOTPLUG=1, CONNECTOR=535) and Mutter did not re-offer DP-2.
- **The combo** (off, synthetic CONNECTOR event, 2 s, detect, synthetic CONNECTOR event): all four events were delivered, and Mutter did nothing.
- So a physical replug changes something that no uevent reproduces. A root resume hook can't work around it.

## 6. Anything else
- **The GNOME Shell crash (19:15:59), first boot:** "libmutter:ERROR:../src/backends/native/meta-kms-impl-device.c:2431:meta_kms_impl_device_hold_fd: assertion failed: (priv->device_file)", signal 6. Timeline:
  - 19:14:51: resume after suspend 1, with the lease still held and cage getting EINVAL.
  - 19:15:36: kiosk restarted; the old launcher logged "switched DP-2 off" and returned the lease. The new one logged "waiting for the compositor to offer DP-2 for leasing".
  - 22 s later: the abort. GDM came back and the user logged in again; there was no reboot.
  - The likely chain: in the post-resume state, Mutter's KMS device for the connector had no open device file. That fits DP-2 offered through card2, whose device file Mutter normally keeps closed. The crash file under /var/crash was not opened (it holds gnome-shell's memory).
- **The post-crash session:** cage on card1 made Mutter's OWN commits fail ("Page flip failed" / "Cursor update failed: drmModeAtomicCommit: Invalid argument", 128 in 2 min), freezing the laptop screen with eDP-1 dpms still On. A clean relogin cured it: 0 failures over a 3-minute soak and in every later session.
- **Mutter's own EINVAL at suspend:** one "Cursor update failed: drmModeAtomicCommit: Invalid argument" at every suspend, ~0.5 s after logind's announcement, including with no lease and no cage.
- **EBUSY:** "connector DP-2: Atomic commit failed: Device or resource busy" on every cage start (2 to 5 in the first seconds), then about 2 a minute hands-off, 0 during 30 s of laptop pointer motion, and more while the user touches the dashboard (20 in 3 min). It follows the Edge's own redraws, not Mutter. No visible stutter.
- The touch controller leaves USB whenever the Edge is dark, and comes back on the next modeset.
- Stopping the backend leaves edge-dashboard.service "failed" (exit 130).
- A cosmetic handoff nit: the Phase 0 driver loop's `${c%-*}` strips the connector suffix wrongly for names like card1-DP-2.

## 7. Upstream
**GNOME / Mutter 50.1:**
1. After any s2idle suspend, a non-desktop connector disappears from wp_drm_lease_device_v1, with or without a lease. The kernel keeps it connected. Card-level and per-connector HOTPLUG uevents don't restore it; only a physical replug or a new session does.
2. When Mutter starts with a non-desktop connector present, it offers it on every GPU's lease device, including a GPU that doesn't own it, and lease requests there fail.
3. The meta_kms_impl_device_hold_fd assertion above (crash), most likely from the wrong-device association in item 2 or the resume state of item 1.
4. On suspend, Mutter powers off before org.gnome.ScreenSaver ActiveChanged(true) is sent (40 ms before PM entry), and it switches a leased connector off during power save without switching it back on.
5. One Cursor update EINVAL at every suspend.
6. Touchscreen mapping needs a serial-keyed EDID triple; there is no connector-name form.

**Edge Dash 1.9.0:**
1. Main.qml has `visible: true`, so under Mutter the window maps on the default output and the later setScreen() + showFullScreen() doesn't move it. With visible:false and place() showing it, it lands on the Edge (A/B tested).
2. install.sh's PySide6 check passes without the qml6-module-* runtime packages and python3-pyside6.qtwebenginequick, which Ubuntu ships separately. It should load a tiny QML, or list the packages.
3. QuickActions.qml:221 `function goto(next)` is a parse error on Qt 6.10.2 ("Expected token `identifier'"). QuickActions and QuickActionsButton fail, so Heartbeat.qml:195 fails and the whole Heartbeat bar (connection stats, time) is blank. Fix: rename it (for example goToPage), along with its callers.
4. The portal race at logout, seen twice. The backend (uv, the app's .venv) activates org.freedesktop.portal.Desktop during logout (19:30:49 and 20:13:24.84). gnome-session-restart-dbus then fails with "Transaction for dbus.service/stop is destructive (xdg-desktop-portal.service has 'start' job queued)". The new session keeps the old session bus, and apps wait out 25 s portal timeouts for 1 to 2 minutes. With edge-dashboard.service stopped before the logout: 0 timeouts and no TransactionIsDestructive.
5. A harmless "kiosk: placed on  0x0" (empty name) just before "placed on DP-2 2560x720" after a replug: a transient Qt screen.
6. No window rule for ubuntu:GNOME on Wayland. On GNOME the touchscreen mapping needs the serial-keyed triple (GNOME item 6), so the README needs it per unit.
7. The GPU widget and the StatusNotifierItem "IconAccessibleDesc" DBusError spam are noise only.

## 8. The boot side (Phase 9, look only)
- GRUB: /etc/default/grub (GRUB_CMDLINE_LINUX_DEFAULT="quiet splash") and update-grub. There's no grubby and no /etc/kernel/cmdline. The kernel boots through shim then GRUB with Secure Boot on. A lasting install would add `drm.edid_firmware=DP-2:edid/xeneon-edge-nondesktop.bin` to GRUB_CMDLINE_LINUX_DEFAULT and run update-grub.
- The initramfs: **Ubuntu 26.04 builds it with dracut** (dracut 110-11ubuntu0.1); initramfs-tools isn't installed, so the handoff's hook advice doesn't apply. lsinitrd (sudo; /boot/initrd.img is mode 0600) shows no i915, xe or nvidia GPU modules in the image. i915 loads from the root disk, so the firmware file in /usr/lib/firmware/edid is enough at boot, and no dracut install_items are needed for an Edge on i915.
- NVIDIA: moot on this laptop (no outputs).

## 9. What is still in place
- Branch omarchy-test at 3b9b7ab (your commits, no local ones), with lease_shim.so built in the clone.
- Edge Dash 1.9.0 with its two user units enabled. Its kiosk runs stock: the Edge is an ordinary monitor and the dashboard is on it.
- Packages added for the test: cage, drm-info, wayland-utils, evtest, socat, wl-clipboard, gcc (if newly installed), the qml6-module-* packages and python3-pyside6.qtwebenginequick.
- ~/edge-test: notes, logs and monitors, shot.png. Logs are free of EDID bytes. Kernel journal lines from this boot include the touch controller's USB serial (printed by the kernel on replug); they aren't copied anywhere.
- /var/crash/_usr_bin_gnome-shell.1000.crash (untouched).
- **Removed:** the drop-in, /usr/lib/firmware/edid/xeneon-edge-nondesktop.bin, /etc/udev/rules.d/71-xeneon-edge-touch.rules, both test rules (61-edge-test-mutter-ignore-nvidia, 61-edge-test-synth-hotplug; cleared by a reboot or reload), the live parameter (NUL), ~/edge-test/xeneon-edge-nondesktop.bin. idle-delay and lock-enabled are restored (300, true). The GNOME touchscreen mapping is unset (default).
- The user confirmed after the last replug that the Edge is an ordinary monitor, with the dashboard on it.
- ~/.config/monitors.xml did not exist before the for-lease test (section 10). The test created it, pinning both monitors at scale 1, and it was deleted at the user's request, so GNOME's defaults (the Edge at 1.25) return at the next login.

## 10. Mutter's for-lease setting (no EDID override)
Mutter (GNOME 48 and later, MR !4121) can offer an ordinary monitor for lease itself. ApplyMonitorsConfig takes the property "monitors-for-lease" a(ssss) (connector, vendor, product, serial), the monitor is left out of the logical monitors, and GetCurrentState reports "is-for-lease". This test drove it with ~/edge-test/forlease.py (appendix). The EDID override stayed cleared throughout, and the touch rule wasn't reinstalled.

1. **Baseline** (kiosk stopped, Edge replugged): eDP-1 at (0,0) scale 1.0, DP-2 at (1920,0) scale 1.25, for lease False. wayland-info lists two lease devices, card2 and card1.
2. **Temporary for-lease, mid-session** (`forlease.py lease DP-2`): applied with no replug. DP-2 leaves the layout (current mode None, connector "disabled") and the Edge goes dark while the laptop is fine (the user confirmed). edge_device.py check: **offered once**, `DP-2 (0000:00:02.0)` only, leased through /dev/dri/card1. 0 gnome-shell commit failures.
3. **Kiosk on the lease**: a drop-in with EDGE_CONNECTOR=DP-2 and ExecStart through forlease_kiosk.py (it switches the launcher's desktop-output fallback off, since without an override the kernel's non_desktop flag is 0). The dashboard is on the Edge and the laptop is fine (the user confirmed). There were 0 gnome-shell commit failures over several minutes; the only gnome-shell warning was an unrelated meta_window_set_stack_position_no_sync assertion at startup. cage logged 10 EBUSY atomic commits on DP-2 in its first 5 s, as in the override runs.
4. **Lock** with lock-watch: "screen locked or blanked: kiosk stopped", then "unlocked: kiosk started". The Edge goes dark and comes back (the user confirmed), with no commit failures.
5. **Replug**: Mutter keeps DP-2 for lease. The kiosk logs "target display gone" and "the compositor revoked the lease", re-leases through card1, and the dashboard comes back on the Edge.
6. **Persist** (`lease DP-2 --persist`): "applied and saved". ~/.config/monitors.xml, absent before, is written a few seconds later, holding `<forlease><connector>DP-2</connector></forlease>` plus the monitor spec.
   - At the persistent apply, with cage holding the lease, Mutter logged one "Page flip failed: drmModeAtomicCommit: Invalid argument" with "Failed to post KMS update". The kiosk wasn't affected.
   - Logout (with edge-dashboard.service stopped first, so the logout was clean): **GDM's greeter uses the Edge as an ordinary monitor** (grey background, lit) and **takes its touch**, which brought up the password prompt. The greeter has its own monitor config, so the user's for-lease setting doesn't apply there.
   - Login: DP-2 for lease True from monitors.xml. The kiosk leased it through card1 by itself 3 s into the session, and the dashboard came up on the Edge right away. A check with the kiosk stopped briefly: **offered twice** at login, `['DP-2 (0000:01:00.0)', 'DP-2 (0000:00:02.0)']`, the same as the override at startup. d1e1152 picks card1.
7. **Suspend** with lock-watch: "suspending: kiosk stopped" (launcher: "switched DP-2 off"), then "unlocked: kiosk started". **The Edge stays dark**, the same drop as with the override. The launcher logs "the compositor offers DP-2 only from another GPU". check: only `DP-2 (0000:01:00.0)` is offered; the card1 offer is gone. DP-2 is still for lease True.
   - udev: 18 drm change events, none with HOTPLUG or CONNECTOR.
   - Mutter logged one "Cursor update failed: drmModeAtomicCommit: Invalid argument" about 0.1 s after the launcher switched DP-2 off before the suspend.
   - A replug restores it (HOTPLUG=1, CONNECTOR=535).
8. **Re-apply after resume** (a second suspend, with the same drop): `forlease.py lease DP-2` re-applies the same temporary config (layout and for-lease list unchanged).
   - Right after, check sees `['DP-2 (0000:01:00.0)', 'DP-2 (0000:00:02.0)']` and leases through card1. The kiosk then leased the Edge and placed the dashboard on it within a second of starting.
   - **The card1 offer comes back with no replug and no root**, the Edge never lights up as a desktop monitor, and Mutter logged no error from the re-apply.
   - So lock-watch could call ApplyMonitorsConfig (method 1, the current layout plus monitors-for-lease) on resume, before starting the kiosk, as a user-session workaround in for-lease mode.
9. **Undo**: `unlease DP-2 --persist`. The forlease entry is gone from monitors.xml, the drop-in is removed, and edge-kiosk is restarted stock. The Edge is an ordinary monitor with the dashboard on it (the user confirmed).
   - Every persistent apply (method 2) brings up GNOME's "Keep these display settings?" prompt, which reverts on its own if nobody answers. The unlease's prompt was followed by a flash of both screens, and the stock kiosk landed on eDP-1 again (the Main.qml bug) until it was restarted. An installer should either have the user confirm the prompt, or write monitors.xml and have the user log in again.

How this fits Mutter's code (meta-drm-lease.c, identical in 50.1 and main): meta_drm_lease_manager_resume() only clears is_paused and never rescans, and meta_drm_lease_manager_get_connectors() ignores its device argument. At startup every lease device then gets every for-lease connector (the double offer). On pause the connector is removed from its own device (card1), but card2's stale copy stays, which is the card2-only offer after resume. A monitor config apply rebuilds the lists, which is why the re-apply helps. Neither the resume drop nor the double offer is in the Mutter tracker. The crash in section 6 matches open issue #3318.

For the Edge Dash and launcher side: for-lease mode needs no EDID override, no firmware file, no kernel command line and no root at all. It does need a lasting answer for the desktop-output fallback, which forlease_kiosk.py only patches out for the test. It also needs the resume re-apply, and it leaves the GDM greeter showing the Edge as a monitor.

## Appendix: forlease.py

```python
#!/usr/bin/python3
"""Mark a monitor for lease through Mutter's DisplayConfig (GNOME 48 and later).

  forlease.py show                      monitors and layout, no serial numbers
  forlease.py lease DP-2 [--persist]    take DP-2 out of the layout, offer it for lease
  forlease.py unlease DP-2 [--persist]  put DP-2 back in the layout, to the right

Without --persist the change is temporary (method 1): it is not written to
~/.config/monitors.xml. A monitor's serial number is used in the request but
never printed.
"""

import sys

from gi.repository import Gio, GLib

METHOD_VERIFY, METHOD_TEMPORARY, METHOD_PERSISTENT = 0, 1, 2


def proxy():
    return Gio.DBusProxy.new_for_bus_sync(
        Gio.BusType.SESSION, Gio.DBusProxyFlags.NONE, None,
        "org.gnome.Mutter.DisplayConfig", "/org/gnome/Mutter/DisplayConfig",
        "org.gnome.Mutter.DisplayConfig", None)


def state(p):
    serial, monitors, logical, props = p.call_sync(
        "GetCurrentState", None, Gio.DBusCallFlags.NONE, -1, None).unpack()
    return serial, monitors, logical, props


def current_mode(monitor):
    for mode in monitor[1]:
        if mode[6].get("is-current"):
            return mode
    return None


def preferred_mode(monitor):
    for mode in monitor[1]:
        if mode[6].get("is-preferred"):
            return mode
    return monitor[1][0]


def show(p):
    serial, monitors, logical, props = state(p)
    print(f"layout-mode {props.get('layout-mode')}, config serial {serial}")
    for spec, modes, mprops in monitors:
        mode = current_mode((spec, modes, mprops))
        print(f"monitor {spec[0]}: {spec[1]} {spec[2]}, for lease "
              f"{bool(mprops.get('is-for-lease'))}, current mode "
              f"{mode[0] if mode else None}")
    for x, y, scale, transform, primary, specs, _ in logical:
        print(f"logical ({x},{y}) scale {scale} transform {transform} "
              f"primary {primary}: {[s[0] for s in specs]}")


def apply(p, logical_monitors, for_lease, persist):
    serial = state(p)[0]
    props = {"monitors-for-lease": GLib.Variant("a(ssss)", for_lease)}
    for method in (METHOD_VERIFY, METHOD_PERSISTENT if persist else METHOD_TEMPORARY):
        p.call_sync("ApplyMonitorsConfig",
                    GLib.Variant("(uua(iiduba(ssa{sv}))a{sv})",
                                 (serial, method, logical_monitors, props)),
                    Gio.DBusCallFlags.NONE, -1, None)
    print("applied" + (" and saved" if persist else " (temporary)"))


def layout_without(p, connector):
    """The current layout as ApplyMonitorsConfig wants it, minus connector."""
    serial, monitors, logical, _ = state(p)
    by_name = {m[0][0]: m for m in monitors}
    out = []
    for x, y, scale, transform, primary, specs, _ in logical:
        entries = []
        for spec in specs:
            if spec[0] == connector:
                continue
            mode = current_mode(by_name[spec[0]])
            entries.append((spec[0], mode[0], {}))
        if entries:
            out.append((x, y, scale, transform, primary, entries))
    if out and not any(lm[4] for lm in out):
        out[0] = out[0][:4] + (True,) + out[0][5:]
    return out, by_name


def lease(p, connector, persist):
    logical, by_name = layout_without(p, connector)
    if connector not in by_name:
        sys.exit(f"{connector} is not connected (or not known to GNOME)")
    spec = tuple(by_name[connector][0])
    apply(p, logical, [spec], persist)


def unlease(p, connector, persist):
    logical, by_name = layout_without(p, connector)
    if connector not in by_name:
        sys.exit(f"{connector} is not connected (or not known to GNOME)")
    # In the logical layout mode (1) positions are in scaled pixels; in the
    # physical one (2) in device pixels.
    logical_mode = state(p)[3].get("layout-mode", 1) == 1
    right = 0
    for x, y, scale, transform, primary, entries in logical:
        mode = next(m for m in by_name[entries[0][0]][1] if m[0] == entries[0][1])
        width = mode[2] if transform in (1, 3, 5, 7) else mode[1]
        right = max(right, x + (round(width / scale) if logical_mode else width))
    mode = preferred_mode(by_name[connector])
    logical.append((right, 0, 1.0, 0, False, [(connector, mode[0], {})]))
    apply(p, logical, [], persist)


def main(argv):
    p = proxy()
    if argv[1:] == ["show"]:
        show(p)
        return 0
    if len(argv) >= 3 and argv[1] in ("lease", "unlease"):
        persist = "--persist" in argv[3:]
        (lease if argv[1] == "lease" else unlease)(p, argv[2], persist)
        show(p)
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
```
