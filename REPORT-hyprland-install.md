# Hyprland install test (HANDOFF-hyprland.md), Omarchy laptop, 2026-12-10

Dell XPS 14, Omarchy 4.6.0-1, Hyprland 0.57.2 (hyprland.lua), Intel xe (pantherlake), Edge on DP-1 (card0). Kernels: linux-omarchy 7.3.6-15 (booted) and linux-ptl 7.2.3. cage 0.3.1-1 (wlroots0.20 0.20.2), Qt/PySide6 6.12.1, limine 12.11.3, mkinitcpio 42.2, plymouth 26.134.222 (theme omarchy).
edgedash-device `hyprland`: 8edaf6e at the start, 677fbd7 at the end. Edge Dash: test/device-mode-round, from the clone at ~/Projects/EdgeDisplayWidgets-test: a3a5db1 at the start, 9b9f45b at the end. The Arch package's system units stay; the clone's user units override them.

## Summary

| Area | Result |
|---|---|
| Step 0, clean start | pass. No leftovers. cage and gcc were already installed, so the installer offered no packages. |
| Edge Dash: window rule | pass. window-rule.sh wrote edge-dashboard.lua; require("edge-dashboard") resolves under Omarchy's package.path. Focus A/B: with the rule the kiosk doesn't take focus; without it, it does. |
| Edge Dash: heartbeat strip | pass on Qt 6.12.1. |
| Edge Dash: laptop without the Edge | pass. "waiting in a window", an ordinary tile (a full tile when alone at login); plugging in goes full screen on DP-1. |
| Edge Dash: placement | FAIL at first (tiled with the bar, focus pulled; see 2). Pass with 62b4725. |
| Edge Dash: window-mode touch | FAIL (known since round 1). Pass with 70cab44, then 9b9f45b (Lua lookup by description). |
| Step 1, install | pass. The dry-run plan says "through Limine and mkinitcpio". sudo asked once, limine-update rebuilt both UKIs, status all yes. ce1dc5b restarts the kiosk after the code window. |
| Step 2, after reboot | pass. The Edge stayed dark through boot and login. Leased, cage 2560x720, dashboard placed ~1.1 s after the session started. Not in hyprctl monitors. cage holds event19 only. Touch passes all three checks. |
| Step 3, lock / suspend / replug | pass. Unlock to dashboard 1.1 s; wake and unlock to dashboard 1.03 s (Hyprland offers DP-1 again after wake); replug 0.5 s, the same cage, no restart. |
| Step 4, fallback both ways | pass. To window mode ~8.2 s (3 s RestartSec plus the 4 s check), full screen with 62b4725. Back to device 0.2 s after replug, NRestarts 0. |
| Step 5, recovery look | pass. `e` opens the entry editor with drm.edid_firmware visible, Esc leaves it. The pre-install snapshot (2026-12-09 14:26:18) is listed. |
| Step 6, uninstall | pass. sudo once, limine-update rebuilt both, status clear. The "running kernel" line was wrong; fixed in 677fbd7 (not re-checked, as the reboot cleared the argument). |
| Boot with override | 1 hang in 5 boots, before LUKS (see 6). |
| Plug-in in window mode | full screen yes, but focus and cursor are pulled to the Edge on about 5 of 8 plug-ins (see 9). Open. |

## Findings, in order

1. **Code window left the kiosk tiled** (REPORT-omarchy round 1, still on a3a5db1). After a dry run's code window the kiosk was fs 0, tiled 2024x526 on DP-1. ce1dc5b (try-restart after confirm()) restarts it, but the restart then hit 2.
2. **Kiosk never full screen at start with two screens, and it pulled focus (fixed 62b4725).** Only seen once the Lua rule really loaded: round 1's edge-dashboard.conf was never read by hyprland.lua. With no_initial_focus, a window asking for full screen before map lands tiled on DP-1, warps the cursor and takes keyboard focus. The user saw the dashboard with Omarchy's bar on it. Bare QRasterWindow repro under app id edge-dashboard:
   - full screen before map: tiled 1005x526, focus pulled
   - show only: tiled on eDP-1, setScreen ignored
   - show and full screen in one turn: like full screen before map
   - show, full screen after 300 ms: full screen on the *laptop*
   - show, then after 100 ms or more setScreen, setGeometry and full screen: fs 2048x576 on DP-1, focus and cursor stay. At 0 ms it fails.
   - Without the rule (app id fstest), full screen before map works; Qt.Tool|Frameless makes no difference.

   62b4725 does that (frameSwapped plus 100 ms). Verified: a restart via the fallback launcher showed a ~130 ms tile on eDP-1 (the terminal reflowed 1502 to 729 and back), then fs2 on DP-1, focus and cursor unchanged. 4A fallback: 120 ms at most, the same.
3. **Float tried and rejected.** `float = true` stops the reflow (the terminal stayed 1502), but the flash becomes a 2560x720 floating window at (-1024,133), across the whole laptop for ~180 ms. It would also make the "Edge absent" waiting window float over the user's windows. File restored (cmp identical).
4. **Window-mode touch (round 1; fixed in 70cab44, refined in 9b9f45b).** Hyprland holds event19 and event20 when cage isn't running. With input:touchdevice:output "[[Auto]]", touch maps to the focused monitor, so a tap mid-Edge lands mid-laptop on the terminal, which ignores it. The hardware does report taps (read event19 directly via the uaccess ACL). Results, one tap per case after a reload:
   - control (no binding): doesn't reach the kiosk
   - output = "DP-1": works
   - output = "desc:" with the make and model prefix: doesn't
   - output = "desc:" with the full description (serial included, never printed): doesn't, so desc: doesn't work at all for touch
   - Lua lookup: hl.get_monitors(), description contains "XENEON EDGE", hl.device(output = m.name): works

   Make is "Cyrix Corporation" (the PNP-ID name for the Edge's EDID maker code), model "XENEON EDGE", and the serial is the last word of the description. Hyprland names the touch device "wch.cn-touchscreen-1" and the pointer "wch.cn-touchscreen", the same order in 9 adds this boot and in round 1. A binding survives replugs: Hyprland reapplies it to the re-enumerated device. 9b9f45b (touch node only, rebind only on a connector change) verified: rule written, configerrors empty, the reload left focus and cursor alone, and taps reach the kiosk after reload, after hotplug, and after a replug with no rebind. The first tap focuses the kiosk (normal; EDGE_KIOSK_NO_FOCUS is the opt-out). One hyprctl reload ran the module twice, each time with fresh locals; only one monitor.added handler fired afterwards.
5. **status "running kernel has it: no" after uninstall (fixed 677fbd7).** root-setup.sh tested CONNECTOR, which is empty once the drop-in is gone, while /proc/cmdline still had the argument.
6. **Boot hang, seen once.** The boot after the install where the user stopped at the menu, pressed `e`, then Esc, browsed Snapshots, then Enter: the laptop screen went fully off, not backlit, and stayed so for 11+ minutes (no blind passphrase tried). It left no journal, so it stopped before the LUKS unlock. Force-off, then the next boot was fine. 4 other boots with the override were fine: straight through, and through the menu without the editor, twice each. Effective HOOKS: base udev plymouth keyboard autodetect microcode modconf kms keymap consolefont block encrypt filesystems fsck btrfs-overlayfs resume. Plymouth starts before kms, so it hands over from simpledrm to xe after the override applies. Unexplained. The editor path, or plymouth choosing the non-desktop DP-1, are both possible.
7. **Unplug flash in window mode.** Hyprland moved the full-screen kiosk to eDP-1 (fs 1536x960) for 70 ms at most before the kiosk's hide, then the terminal reflowed for 60 ms at most, and active briefly went to org.quickshell. The user didn't notice it (they were looking at the Edge). Cosmetic.
8. **Omarchy bar over the full-screen kiosk after hyprctl reload.** Twice, after reloads with the kiosk fs2 on DP-1: the omarchy-bar and dock layers (level 2) drawn over it. The next re-placement (replug) clears it. Omarchy's shell re-creating its layers on config.reloaded. In normal use, any Hyprland config save would do this.
9. **Plug-in focus steal in window mode: OPEN, a race.** Plugging the Edge into a running window-mode kiosk always ends fs2 on DP-1, but on several replugs focus went to the kiosk and the cursor warped to DP-1's centre (2560,288).
   - Steals: 18:08:21 and 18:11:01 (34900b1, both nodes bound on hotplug); 18:12:35 (touch node only, bound on hotplug); 18:17:10 (9b9f45b, no probe); 18:19:24 (9b9f45b; a Lua probe shows the handler ran with bound=DP-1 and skipped hl.device).
   - No steal: 16:54 (a3a5db1, old rule); 18:14:38 (handler disabled); 18:18:10 (9b9f45b, handler skipped).
   - With the kiosk stopped (18:13:49), a plug-in never moves focus.

   So the earlier "it's the hl.device call" conclusion was wrong; it rested on one sample each way, and 3270775's commit message repeats it.
   Pattern in the 50 ms samples: DP-1 added, then the kiosk re-shown tiled on eDP-1 (hidden at unplug, so 62b4725's map-first path), then 65 to 130 ms later fs2 on DP-1, and focusedmon flips to DP-1 at about that moment. If active then becomes edge-dashboard, the cursor warps. Otherwise Omarchy's reconcile flips focusedmon back to eDP-1 within ~130 ms.
   Omarchy's monitor-workspaces.lua reconcile does `hl.dsp.focus({ monitor = new })` in own_views, and restores the previous focus only `if changed`. The likely cause is a race between that and the kiosk's set_fullscreen landing on the focused monitor.
   Ideas:
   - (a) A Lua guard in the rule module: on monitor.added note hl.get_active_window(); then on hl.on("window.active") for class edge-dashboard within ~1 s with no input, dispatch focus back. The same pattern as Omarchy's reconcile.
   - (b) The kiosk delays its move until focus settles. Fragile.
   - (c) Accept it: once per plug-in, window mode only. Device mode never sees it.

## Notes

- Log noise on each kiosk start: "Failed to register with host portal ... Connection already associated with an application ID" (also on Ubuntu GNOME). install.sh prints "KDE menu cache rebuilt" on Hyprland (cosmetic, upstream). cage: "TouchScreen cannot be mapped to an output device", EGL_BAD_ALLOC x2, "Failed to drop master", no lease manager: all harmless. Kiosk: "metadata already registered".
- The kiosk wasn't restarted by install on Hyprland, and the lock watcher was enabled but only starts at the next login. Both by design.
- hyprctl reload while leased in device mode keeps the lease (same cage PID).
- The waiting window: on tiling Hyprland a lone window fills the workspace. Passes (an ordinary tile, not full screen).
- The left-behind ~/.config/hypr/edge-dashboard.conf from round 1 is untouched. hyprland.lua has the require line at the end (backup hyprland.lua.bak.<ts> beside it).
- State now: device mode uninstalled, the Edge an ordinary monitor with Edge Dash full screen on it, edge-dashboard.lua is 9b9f45b's generated version.
