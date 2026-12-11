# Edge device mode on CachyOS (Hyprland): test report

Tested 2026-12-10 on the user's Dell Latitude 9430, following HANDOFF-cachyos.md, with the desktop session answering questions and pushing fixes during the test. The Edge's serial number and the machine id are redacted everywhere.

**Short version: device mode works on CachyOS Hyprland, from boot to uninstall.** The Limine path that was worked out on Omarchy carries over. Where it differs:
- No UKIs and no kms hook. The status report has been fixed for this.
- CachyOS's Hyprland config enables window swallowing. That hid the installer's terminal, and it's fixed in the installer.
- CachyOS's login screen (noctalia-greeter) runs its own compositor, which ignores non-desktop. A documented one-line greeter setting fixes it.
- The fallback replug hit a Hyprland bug: an HPD bounce made Hyprland disconnect most of its clients. The dead Xwayland that followed then hung the stock kiosk (an Edge Dash robustness issue).

## 1. Environment

- Dell Latitude 9430 (BIOS 1.39.1), Intel Alder Lake-UP3 Iris Xe, driver i915, single card1 (eDP-1, DP-1, DP-2, HDMI-A-1). The Edge is on DP-1 every time.
- CachyOS rolling, kernel 7.3.8-1-cachyos (and linux-cachyos-lts 6.18.67 installed), CONFIG_DRM_LOAD_EDID_FIRMWARE=y.
- Hyprland 0.57.2, aquamarine 0.16.0, Lua config (hyprland.lua and config/*.lua, CachyOS's default), uwsm 0.27.3. Shell: noctalia 5.7.0. Greeter: greetd 0.10.3 + noctalia-greeter 1.7.2.
- cage 0.3.1, wlroots0.20 0.20.2, Mesa 26.3.2, pyside6 / qt6-base 6.12.1.
- Boot:
  - limine 12.11.3, limine-mkinitcpio-hook 1.41.0, limine-snapper-sync 1.33.1, mkinitcpio 42.2.
  - `ENABLE_UKI=no` and `ENABLE_VERIFICATION=yes` in /etc/limine-entry-tool.conf.
  - ESP at /boot (vfat, fmask 0077, so not readable as a user).
  - Secure Boot off. No disk encryption (btrfs).
- mkinitcpio HOOKS: base systemd autodetect microcode modconf block keyboard sd-vconsole plymouth filesystems, + sd-btrfs-overlayfs. **No kms hook.**
- The user is not in the `input` group; the touch udev rule covers that.
- Edge Dash: test/device-mode-round, 9b9f45b, then ae4c1e8, then 05d28ab during the round. edgedash-device: hyprland, ea3eed1 to 2420337.

## 2. Step by step, with timings

### 0. Inventory

ok.
- limine-update, mkinitcpio and lsinitcpio are present.
- `command -v mkinitcpio` is /usr/local/bin/mkinitcpio, a wrapper from limine-mkinitcpio-hook. It runs /usr/bin/mkinitcpio, and with -p or -P it asks whether to run limine-mkinitcpio. It never appeared during the install or the uninstall, because limine-update calls /usr/bin/mkinitcpio directly.
- /etc/default/limine has `KERNEL_CMDLINE[default]+=...` and is loaded after /etc/limine-entry-tool.d/*.conf. Both use +=, and they combined correctly.

### 1. Edge Dash (window mode)

- **install.sh:** see section 3.1 for the packaging findings. With the packages, it exits 0:
  - "PySide6 of the system: fits".
  - The settings window binary was downloaded.
  - The Lua window rule was written; the `require("edge-dashboard")` line was added by hand as the script asked. `hyprctl configerrors` is empty.
- **Heartbeat strip:** works (qt6-base 6.12.1).
- **Placement:** works.
  - Full screen (fs 2) on DP-1.
  - Right after install, before the rule was loaded, the kiosk had the focus. With the rule loaded, a restarted kiosk leaves the focus on the laptop.
  - ae4c1e8 is verified: "placed on DP-1" logged once per start, and no libpyside disconnect warning.
- **Scale:** Hyprland auto-scaled the Edge to 1.6 (1600x450 logical). The layout was fine but crowded. With 05d28ab the module sets scale 1:
  - DP-1 is 2560x720 at 1.00, and "placed on DP-1 2560x720".
  - The named rule beats CachyOS's catch-all. The require line comes after config.monitors.
  - The reload that applied it moved the cursor; the Edge's geometry changed, which is expected.
- **Touch (hyprland.lua binding):** works. A tap on the Edge moves the focus from the laptop's Alacritty to edge-dashboard (18:40:55 to 18:41:18). It still works after a replug (18:49:54).
- **Laptop without the Edge:** works, the same as Omarchy.
  - "no output matching '2560x720' yet; waiting in a window". It's an ordinary tile: full when alone, halved when Alacritty opens.
  - Replug: "target display appeared: DP-1", then full screen, with the focus kept.
- **Replug (window mode, scale 1):** works. Gone at 18:49:38, appeared at 18:49:45, placed at 18:49:46. The focus and the workspaces were unchanged.
- **Suspend (Edge as a monitor), once:** works. Still fs 2 on DP-1 afterwards, with no "moved the window" line.

### 2. Install device mode

- **Dry run:**
  - The first try was cancelled. The code window had swallowed the terminal (see 3.2), so the prompt couldn't be seen.
  - With swallowing off, the plan was right: copy to ~/.local/share/edge-device and build lease_shim.so, the kiosk drop-in for DP-1, edge-lock-watch.service, and `sudo root-setup.sh install DP-1` "through Limine and mkinitcpio".
  - No warnings; Hyprland + limine counts as tried.
- **Install (e762bf9, with swallowing on):**
  - The terminal stayed visible: the code window had swallowing=0x0 and the terminals hidden=False. The code was typed in the terminal: "Confirmed".
  - It offered and installed `cage` with pacman: `sudo pacman -S --needed --noconfirm cage`, with snapper pre/post snapshots 11 and 12. cage's post-install message says it needs polkit or seatd; polkit 128 is installed, and that was enough.
  - sudo asked once for the root part.
  - limine-update rebuilt both kernels' initramfs with 90-xeneon-edge-edid.conf, into /boot/<machine-id>/<kernel>/initramfs, and updated limine.conf. Exit 0.
- **Boot check (sudo, read only):**
  - Both limine.conf entries end with `drm.edid_firmware=DP-1:edid/xeneon-edge-nondesktop.bin`.
  - module_path is `boot():/<machine-id>/linux-cachyos{,-lts}/initramfs#<blake2b>`.
  - The EDID is in both live images. **i915 is in no image** (no kms hook), so it loads from the root filesystem, where the EDID file also is.
  - /boot/initramfs-linux-cachyos{,-lts}.img are stale mkinitcpio preset images. limine-update doesn't refresh them.
- **status:** the "EDID in" lines were wrong at first (see 3.3). Fixed in 07718e7 and 2420337; then "EDID in linux-cachyos/initramfs: yes", and the same for -lts.

### 3. Device mode at work

- **Boot:**
  - The laptop showed its usual boot screen (plymouth). No disk password (not encrypted).
  - The Edge stayed dark through boot. The greeter lit it as a monitor (3.4), until it was pinned.
- **Lease:** "leased DP-1 through /dev/dri/card1", then cage, then "placed on DP-1 2560x720" about 3 s after login. `hyprctl monitors` lists only eDP-1.
- **Touch:** works, with nothing reaching the laptop. cage holds only /dev/input/event20.
- **Lock and unlock:** works.
  - The watcher logs "watching the screen locker (hyprland_lock_notifier_v1)" and "watching for suspends (logind's PrepareForSleep)".
  - The Edge goes off before the laptop blanks. It's back on unlock: stopped at 21:27:13, started at 21:27:21, then leased and placed within 1 s.
- **Suspend and wake (s2idle), twice:** works.
  - The locker locks first, so the watcher logs "screen locked or blanked: kiosk stopped" about 2 s before the suspend, and no separate "suspending" line.
  - After wake and unlock: "unlocked: kiosk started", then leased and placed within 1 s by the log. The user timed about 3.5 s until visible.
- **Unplug and replug:** works, about 2 s.
  - The replug bounced in cage (appeared, gone, appeared at 21:30:13-14).
  - The same cage kept the lease.
- **EBUSY:** cage logged "connector DP-1: Atomic commit failed: Device or resource busy" four times: 21:24:03, 21:25:52, 21:27:22 (0.7 s after a cage start) and 21:30:22 (8 s after a replug). Nothing visible came of it.

### 4. Fallback

- **Clearing the override, then a replug:** the desktop session broke (3.5), and the old-way kiosk hung with no window (3.6).
  - The launcher did the right thing: "the Edge is an ordinary monitor now (EDID override not active); stopping cage", then "running the kiosk the old way" 4 s later.
- **Setting it back, then a replug:** works.
  - The Edge connected once, with no bounce. "lease granted".
  - "the Edge is a device again (EDID override active); stopping the kiosk, to run it on the lease", then leased and placed about 2 s after the USB came up. That includes switching from the hung kiosk.
  - No client errors.

### 5. Recovery path (look only)

- `e` in Limine's menu opens the editor, and the entry's line ends with the xeneon argument.
- Snapshots are listed, including two from before the root part (cage's pacman pre/post, about 7 pm).
- Their entries boot limine_history copies with no EDID and no argument.

### 6. Uninstall (Edge plugged in)

- sudo asked once. limine-update rebuilt both images without the drop-in.
- status afterwards (both in the uninstall's own output and in a separate run): every item no, "EDID in linux-cachyos{,-lts}/initramfs: no", "running kernel has it: yes, until the next boot", touch rule no. Exit 0, "Removed. Reboot, and the Edge is an ordinary monitor again."
- Reboot with the Edge in:
  - The Edge lit for about 4 to 5 s after plymouth (an ordinary monitor again), then went dark at the greeter (the pin was kept).
  - After login: the kiosk is fs 2 on DP-1 at 2560x720, the focus is on the laptop's Alacritty, workspaces 1-3 are on eDP-1, and workspace 4 is on DP-1.
  - A tap moved the focus to edge-dashboard at 21:54:58. Pass.

## 3. Findings

### 3.1 Edge Dash install.sh on a fresh Arch or CachyOS (Edge Dash)

The exact output on a fresh system:

```
==> Checking what is here
!!  'uv' not found. sudo pacman -S uv
```

It stops there.
- Also missing were pyside6, python-yaml, qt6-websockets, qt6-webengine and webkit2gtk-4.1.
- With pyside6 absent, the script silently falls back to the roughly 700 MB PyPI PySide6, without H.264. The pacman hint only shows when a system PySide6 exists but can't load.
- Suggestion: list everything up front, and name the Arch packages before falling back to PyPI.
- Also: on Hyprland it prints "KDE menu cache rebuilt" (harmless).

(Not ours: the first pacman run failed because mirror6.krfoss.org serves a 22 KB HTML 404 for uv's .sig. pacman aborts rather than trying the next mirror. Worked around by commenting that mirror out.)

### 3.2 Code window swallowed the terminal (fixed, e762bf9)

- CachyOS's config/misc.lua sets `enable_swallow = true` and `swallow_regex = "(kitty|ghostty|[Kk]onsole|Alacritty|gnome-terminal|xfce[0-9]?-terminal)"`.
- identify.py's window, a child of the terminal, swallowed it: the terminal was hidden, an empty tile was left, and the prompt was invisible. The first dry run got cancelled that way.
- Fixed by starting the code window with setsid -f. Verified with swallowing on.

### 3.3 status checked the wrong initramfs files (fixed, 07718e7 + 2420337)

- Without UKIs, the images Limine boots are /boot/<machine-id>/<kernel>/initramfs (no dash). The first fix's `initramfs-*` matched only the stale preset images, and said "no".
- The fix reads limine.conf's module_path lines. The second fix strips the `#<hash>` that ENABLE_VERIFICATION appends.

### 3.4 The greeter uses the Edge as a monitor (CachyOS config note)

- noctalia-greeter's own wlroots compositor (/usr/bin/noctalia-greeter-compositor) ignores non-desktop. At the login screen the Edge was an ordinary monitor, laid out first, and the password field showed on it.
- Fix, from noctalia-greeter's docs (configuration.md, troubleshooting.md): add to /var/lib/noctalia-greeter/greeter.toml (root:root 0644)

  ```
  [output]
  name = "eDP-1"
  ```

  For a desktop, use the main screen's name, from `noctalia-greeter outputs --details`.
- Tested: the greeter's journal then lists only eDP-1 ("1 target output(s)"), and the Edge stays black through boot and login. Device mode is unaffected (leased about 3 s after login).
- The pin also keeps the greeter off the Edge after the uninstall. The user kept it.

### 3.5 Hyprland drops clients on an output that's added and removed at once (Hyprland bug)

- Trigger: the fallback replug with the override cleared, while cage still held the old lease.
- The Edge's HPD bounced. Aquamarine: connected, modeset, disconnected ("Cannot commit a disconnected output"), connected, modeset, within about a second at 21:32:06-07.
- At 21:32:07.12-.13 Hyprland logged "error in client communication" for:
  - xdg-desktop-portal-gtk
  - alacritty (both windows, the user's terminal and Claude's)
  - xdg-desktop-portal-hyprland
  - the noctalia shell (bar and Super+Space launcher)
  - Xwayland
  - its own pid
- The clients logged `wl_registry#2: error 0: global wl_output (74) is unavailable`. Hyprland posts a protocol error to a client that binds a wl_output global already removed. Usual practice is wl_global_remove first and destroy later, so this looks like an upstream Hyprland bug.
- Hyprland itself survived. What the user saw: their terminal went full screen, then both screens showed only wallpaper, with no bar and no launcher.
- Recovery: `systemctl --user restart xdg-desktop-portal-hyprland` and `hyprctl dispatch 'hl.dsp.exec_cmd("noctalia")'`. Xwayland only came back with a new Hyprland session.
- The redacted excerpt is in ~/edge-test/hyprland-bounce.log on the laptop.
- Omarchy's fallback replugs never bounced. Setting the override back (connect only, no bounce) caused no errors.

### 3.6 The stock kiosk hangs when Xwayland is dead (Edge Dash)

- After 3.5, "running the kiosk the old way" never opened a window. That was the case at 21:32:15 and again after a restart at 21:40:50.
- gdb (main thread): `XOpenDisplay`, then `xcb_connect_to_fd`, blocked in poll. It's called from `av_hwdevice_ctx_create` in Qt's FFmpeg multimedia plugin, while constructing `QSoundEffect` (QQuickSoundEffect in a Repeater).
- DISPLAY=:0, and Hyprland still held /tmp/.X11-unix/X0 with no Xwayland behind it, so the connect never returns.
- Not the portal: it hung the same way with the portal back.
- Ideas: a lazy QSoundEffect, or DISPLAY unset under Wayland. The second needs its own test, because of Chromium's VA-API.

### 3.7 CachyOS Hyprland config notes (docs)

- `MONITOR1 = ""` (config/variables.lua). config/workspaces.lua makes workspaces 1-3 persistent with `monitor = MONITOR1`.
  - Every `hyprctl reload` re-homes them onto whichever monitor has the focus. That happened twice with the focus on the Edge: after the install, and at window-rule.sh's reload. The user's terminals ended up behind the full-screen kiosk, and the user thought Alacritty had crashed.
  - While workspace 1 showed on DP-1, the kiosk dropped to fs 0 until it was restarted.
  - The fix is the user's: set MONITOR1 to the laptop's output. At login it was fine; workspaces 1-3 were on eDP-1.
- config/monitors.lua has one catch-all with `scale = "auto"`, which gave the Edge 1.6 before 05d28ab.
- With hyprland.lua, `hyprctl dispatch` takes Lua. `moveworkspacetomonitor 1 eDP-1` is a syntax error; use e.g. `hyprctl dispatch "hl.dsp.window.move({ workspace = '5', window = 'pid:N' })"`. `hyprctl keyword` is an "unknown request"; options can be set with `hyprctl dispatch "hl.config({ misc = { enable_swallow = false } })"` (it prints a dispatcher error but applies).
- After the install, the code window keeps the focus on DP-1 when it closes. A window opened next lands on the Edge behind the kiosk (a known quirk, install only).

## 4. Edge Dash fixes on test/device-mode-round

| Fix | Result |
|---|---|
| Heartbeat strip | works |
| Placement full screen on the Edge, focus kept | works (with the rule loaded; ae4c1e8 single placement verified) |
| Laptop without the Edge waits in a window, goes full screen on plug-in | works |
| hyprland.lua window rule + touch binding (9b9f45b) | works, survives replug |
| Edge at scale 1 (05d28ab) | works |
| Staying on the Edge across a suspend (window mode) | works (1 cycle) |
| Fallback to the old-way kiosk | launcher right; kiosk hung on a dead Xwayland (3.6) |

## 5. Smaller observations

- Kiosk log "kiosk: running: 4 Seiten, 12 Widgets" is in German under LANG=en_US.UTF-8.
- Every start logs: `Failed to register with host portal ... Connection already associated with an application ID`.
- At login: "Ignoring dummy output ... Dummy Output" (PipeWire not ready yet) and "QSoundEffect: playback of this format is not supported on the selected audio device".
- cage, every start:
  - "Skipping /dev/dri/card1: failed to get read-only DRM FD" and "Failed to create wlr_drm_lease_manager_v1" (info).
  - "Input device wch.cn TouchScreen cannot be mapped to an output device". Touch works anyway.
- The test changed nothing in the user's config beyond:
  - `require("edge-dashboard")` appended to hyprland.lua (backup: ~/edge-test/hyprland.lua.bak).
  - The greeter pin (backup: /var/lib/noctalia-greeter/greeter.toml.before-edge-test).
  - The disabled mirror6.krfoss.org lines in the CachyOS mirrorlists.
- Logs, on the laptop: ~/edge-test/ (notes.md, install*.log, dry-run.log, uninstall.log, status-*.log, check-boot.log, kiosk-hang-bt.txt, hyprland-bounce.log).
