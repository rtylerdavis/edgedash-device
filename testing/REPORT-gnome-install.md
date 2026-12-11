# GNOME install test (HANDOFF-gnome.md), Ubuntu 26.04 laptop, 2026-12-10

GNOME 50.1, Intel i915 (Edge on DP-2, card1) plus NVIDIA RTX 2000 Ada. cage 0.2.1-1,
libwlroots-0.19 0.19.2-1, Qt 6.10. edgedash-device `hyprland` f0a055e at the start, da9309b at the end.
Edge Dash: test/device-mode-round, 8468150 at the start, ec8c20f at the end. Run from the clone.

## Summary

| Area | Result |
|---|---|
| Step 0, clean start | pass. No monitors.xml at all at the start. The Edge was unplugged at first. |
| Edge Dash: install check | "fits" path only (qml6 modules already present): `PySide6 of the system: fits` |
| Edge Dash: heartbeat strip | pass (dot, seq, uptime, clock) |
| Edge Dash: window placement | pass at first (hot-plug: `target display appeared` → `placed on DP-2`). Broken by a4ae9ca; pass again with ec8c20f |
| Edge Dash: logout | pass. No TransactionIsDestructive, no portal timeouts, apps open at once |
| Step 1, install | FAIL at first (cage crash loop), pass with a4ae9ca. Lock watcher not started (fixed in 95596b9) |
| Step 2, lock / idle / suspend | pass. 2 s / 2 s / 2 s in the log (~4 s felt) after unlock, no replug |
| Step 3, replug | pass. One uncaught LeaseRefused (fixed in df81d5e); retry seen working |
| Step 3, logout/login | pass. Dashboard up ~2 s after login; GDM shows the Edge plain grey |
| Step 4, fallback | launcher side pass. Temporary unlease under cage: Mutter can't drive DP-2 (EINVAL until hotplug). Saved unlease: pass |
| GNOME Settings > Displays | FAIL at first (drops the for-lease setting, Edge stuck). Pass with a308e6f + da9309b (restore in 30 s, install re-saves) |
| Step 5, uninstall | run 1 clean, run 2 clean |

## Findings, in order

1. **cage 0.2.1 assertion (fixed a4ae9ca, then refined in ec8c20f).** 5e402e8 (Main.qml `visible: false`) made place() call showFullScreen()
   on an unmapped window. cage aborted: `wlr_xdg_surface_schedule_configure: Assertion 'surface->initialized' failed`, then `cage exited with -6`, in a loop (8+).
   Nested repro, minimal PySide6 Window under cage:
   - visible:false + showFullScreen(): assertion, rc 134
   - visible:true + showFullScreen(): ok
   - visible:false + show(); showFullScreen(): ok
   - visible:false + setWindowStates(FullScreen); setVisible(True): assertion
   - visible:false + show(); singleShot(0, showFullScreen): ok

   Not on Fedora (cage 0.3.1, wlroots 0.20).
2. **a4ae9ca regressed GNOME placement.** In the fallback the window went full screen on eDP-1, while the log said `placed on DP-2`.
   Fixed in ec8c20f (show() first only when there is a single screen). Re-check passes (saved unlease, live on the Edge).
3. **Lock watcher not started by install** on GNOME (no reboot on that path). Fixed in 95596b9. The 2nd install started it at once.
4. **status:** `eDP-1 ?` became "(no model name in its EDID)"; status without a terminal now prints the sudo command (95596b9).
5. **Misleading "replug" line after a wake** (other-GPU offer right after reapply). Fixed in 217bb48. The transient
   "only from another GPU" line still appears for a moment during restores (the NVIDIA double offer, mutter-2).
6. **`git pull` doesn't update the installed launcher.** Files were copied by hand once. `./edge_setup.py update` was added in 514eea5 and works (no sudo).
7. **LeaseRefused right after a replug** (2 of 3 replugs): an uncaught traceback on the old launcher. With df81d5e:
   `the compositor refused to lease DP-2; asking again`, leased 3 s later.
8. **Temporary unlease while cage holds the lease:** the launcher falls back correctly (~4 s), but gnome-shell logs
   continuous `Page flip failed` / `Direct scanout page flip failed: drmModeAtomicCommit: Invalid argument` (769+ lines).
   The Edge keeps cage's last frame. A reapply stops the errors, but Mutter gives up on DP-2 and moves the window to eDP-1.
   Only a hotplug resets it, and that also discards the temporary config. A Mutter draft.
9. **GNOME Settings > Displays drops the for-lease setting.** Any saved change (the eDP-1 scale) rewrites monitors.xml with the Edge
   disabled and not for lease. The Edge freezes and the launcher waited forever. Fixed: a308e6f (restore after 25 s, not saved;
   30 s change-to-live in both runs) and da9309b (install re-saves without a code; before that it failed with
   "The desktop has no screen called DP-2"). Re-saving didn't revoke the lease (one EINVAL at the apply).
10. **Touch in the fallback** goes to the laptop panel (Mutter maps it to the built-in panel); the edgedash-7 topic.

## Observations

- `qt.qpa.services: Failed to register with host portal ... Connection already associated with an application ID` on every kiosk start (GNOME only); no effect seen.
- gnome-shell `An output named 'lease-DP-2' already exists`: at resume, at reapply, and 6x at logout.
- cage `atomic.c:81 connector DP-2: Atomic commit failed: Device or resource busy`, in short bursts after a desktop modeset, then it stops; no flicker:
  wake 1 (+6.4 s), replug 2: 2 (+5.5 s), replug 3: 0, login 5 (+2.6, +3.1, +3.3, +6.0, +8.1 s).
- Suspend: unlock to `placed on DP-2` 2 s in the log, ~4 s felt by the user.
- Replug on the new launcher: ~1 s after the Edge's ~5 s Corsair splash.
- gnome-shell `meta_window_set_stack_position_no_sync: assertion 'window->stack_position >= 0' failed` around Settings and install; harmless.
- Edge Dash: edge-dashboard exits 130 on every stop (upstream, also on Fedora). At login, a dbus_next traceback:
  `org.kde.StatusNotifierItem does not have property IconAccessibleDesc` (GNOME tray); the tray icon still registered.
- lock_screen check skipped: this Edge Dash build doesn't have the setting.
- The dry-run plan said "write and enable" the lock watcher; it now also says it starts it (bef1a6a).
- `!` in Claude Code gives no stdin, so install's code prompt has to be run in a real terminal.

## End state

Uninstalled (run 2, 13:04): status "not installed", no files, no drop-in, no lock watcher, no touch rule, no forlease in monitors.xml.
DP-2 in the layout at (1920,0), 2560x720, scale 1.0. The stock dashboard runs on the Edge as a window (`placed on DP-2`, 13:04:34).

## Addendum: the stock kiosk moved to the laptop screen across suspends

With device mode uninstalled, the laptop idled into suspend three times (13:21:04 to 14:02:07, 14:17:07 to 15:17:56,
15:32:56 to 16:26:59). Afterwards the stock dashboard was full screen on eDP-1, and the Edge showed the desktop as an
ordinary monitor. The kiosk was the same process (placed on DP-2 at 13:04:34) and logged no `kiosk:` lines since:
no `target display gone`, no re-place. The layout was unchanged (eDP-1 at (0,0) primary, DP-2 at (1920,0)).

So the window moved without the kiosk noticing. Most likely Mutter re-homed it to the primary when DP-2 dropped out or
came back late around a resume, while Qt still had a screen called DP-2, so screenRemoved and screenAdded never fired.
This is a gap in the Edge Dash placement fix (ordinary-window mode), not device mode. A fix could place the window again
after a resume (logind PrepareForSleep false) or when the window's screen changes (QWindow::screenChanged). Not tested
further.
