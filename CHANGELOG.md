# Changes

## 0.2.0 (2026-12-21)

- The Edge on an NVIDIA card no longer stops the install. Device mode passed
  there on KDE Plasma with NVIDIA's open kernel module, on one computer so
  far, so the check and the install say that it is little tried.
- cage's log no longer has two `Permission denied` errors for every input
  device but the Edge's touchscreen.
- On Hyprland the code window is full screen again right after the password
  window, where it came up as a tile, and the pointer no longer covers the code.
- `--unsupported` is only needed on a desktop that has not been tried.

## 0.1.0 (2026-12-20)

The first numbered release, for programs that set up device mode from a
release with a checksum (README.md, "From a release").

- The Edge as a device for Edge Dash: on KDE Plasma and Hyprland through an
  EDID override that a boot service puts in place before any login, and on
  GNOME 48 and later through GNOME's own for-lease setting.
- Install and uninstall switch the Edge over at once, with no reboot.
- The lock watcher: while the session is locked the Edge goes dark, or shows
  Edge Dash's own lock screen; the kiosk stops before a suspend; quiet hours.
- `check --json`, `install --json` and `uninstall --json` for other programs,
  with their texts in English and German, and the desktop's own password
  window instead of a terminal.
- `edge_probe.py`, which finds out without installing how far device mode
  gets on a setup nobody has tried.
- Tried on Fedora, Bazzite, CachyOS, Omarchy and Ubuntu, with AMD and Intel
  graphics: see the support table in README.md.
