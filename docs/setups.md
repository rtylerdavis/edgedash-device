# Notes per desktop, distribution and graphics

What is different on each setup, and what to do about it. The
[support matrix](../README.md#support) says what has been tried; the
[reports](../testing/README.md) have the details and timings.

**Desktops:** [KDE Plasma](#kde-plasma), [GNOME](#gnome), [Hyprland](#hyprland), [others](#other-desktops)
**Distributions:** [Fedora](#fedora), [Bazzite](#bazzite), [Ubuntu](#ubuntu), [CachyOS](#cachyos), [Omarchy](#omarchy)
**Hardware:** [graphics](#graphics), [NVIDIA](#nvidia), [Secure Boot](#secure-boot), [the Edge alone on a GPU](#the-edge-alone-on-a-gpu)
**Not listed?** [Help try it](#help-try-it)

| | KDE Plasma and Hyprland | GNOME 48 and later |
|---|---|---|
| The Edge is kept out by | an EDID override, put in place by a root service at every boot | GNOME's own for-lease display setting |
| Boot loader, initramfs, kernel command line | not touched | not touched |
| Root is needed for | the service, the override, two udev rules | one udev rule, for touch |
| During the install | a code on the Edge to confirm the screen | the same, then GNOME's Keep Changes question |
| At the login screen | dark on most machines | on, like any monitor |

## KDE Plasma

- **Suspend takes about 5 s longer.** KWin holds the suspend back to turn
  its screens off and, with the Edge out of the desktop, waits until
  logind's 5 s limit runs out. The Edge goes dark at once all the same. Seen
  on Bazzite, Fedora and CachyOS with KWin 6.8, so it is KWin's.
- **After a replug** KWin can offer the Edge and take it back a moment later.
  The launcher starts again by itself, so the dashboard can take up to about
  10 s instead of one.
- **Turning the screens off without locking** (idle power-off) leaves the
  Edge on.
- **Notifications half off the screen** after the Edge moved in or out of the
  desktop: Plasma can keep a stale screen edge. Restart Plasma
  (`systemctl --user restart plasma-plasmashell.service`) or reboot.

## GNOME

- **Choose Keep Changes** when GNOME asks, at install and at uninstall. It
  puts the settings back by itself after about 20 s, and nothing has changed
  then.
- **Saving any change in Settings > Displays drops the for-lease setting.**
  Settings shows the Edge as disabled and saves it that way, so device mode
  would end, with the Edge frozen on its last picture. The launcher notices
  and sets the Edge for lease again, not saved, once GNOME's question is
  over, so the dashboard is back about half a minute after the change. In
  that half minute touches on the Edge act on the main screen. It does so
  again at each login. `./edge_setup.py status` says when the saved settings
  have lost it, and `./edge_setup.py install` saves it again.
- **GNOME 50 stops offering the Edge after a suspend.** The launcher applies
  GNOME's display settings again, which brings it back 2 to 3 s after the
  unlock. GNOME 51 kept offering it.
- **The login screen uses the Edge** like any monitor, since it does not read
  your display settings, and has its own touchscreen mapping.
- **Don't take the Edge out of the lease by hand** while the dashboard runs
  on it: GNOME then cannot draw on it until a replug (GNOME 50) or until it
  is set for lease again (GNOME 51). Uninstall stops the dashboard first.
- The for-lease setting belongs to the port, and to the set of monitors. See
  [Moving the Edge to another port](../README.md#moving-the-edge-to-another-port).

## Hyprland

- **Installing and uninstalling switch the Edge live** through a udev rule
  that marks the installer's own display events as a hotplug, as Hyprland
  looks again only for those.
- **With the Edge as an ordinary monitor** (before the install, or fallen
  back), plugging it in can pull the focus and the pointer to the dashboard.
  Device mode never sees it.
- With a Lua config (`hyprland.lua`), Edge Dash's window rule needs the Lua
  module from its `scripts/window-rule.sh`. That only matters while the Edge
  is an ordinary monitor.

## Other desktops

The installer stops on them unless you pass `--unsupported`. The desktop
needs Wayland and has to offer non-desktop outputs for leasing
(`wp_drm_lease_device_v1`); Sway and others built on wlroots do, but none has
been tried. X11 sessions are not supported.

## Fedora

- SELinux lets the kernel read the override from `/etc/firmware` today, at
  boot and at every replug. A stricter policy could stop that, and the Edge
  would then stay a monitor ([Bazzite report](../testing/REPORT-bazzite.md),
  3.4). The same goes for Bazzite.
- On Workstation, installing cage and gcc with dnf cancels an update GNOME
  Software has queued for the next restart. Start it again from Software's
  Updates page.
- dracut copies the two udev rules into the next initramfs it builds. They do
  nothing there.

## Bazzite

- cage and gcc are in the image, so nothing is layered and no new deployment
  is made. Should a package be missing, the installer shows the
  `rpm-ostree install` command, which takes a reboot.
- System updates keep the setup, as it lives in `/etc`, `/var` and
  `/usr/local`. Not yet tried, as no update was out during the test.
- A deployment from before the install boots without the service, and the
  dashboard then runs as a window.

## Ubuntu

- Edge Dash needs Ubuntu's QML packages, which its installer does not check
  for in 1.9.1
  ([EdgeDisplayWidgets#13](https://github.com/LabRaTox/EdgeDisplayWidgets/pull/13)
  adds that).
- Ubuntu 26.04 has GNOME 50, so see the suspend note under [GNOME](#gnome).

## CachyOS

- **The Hyprland edition's login screen** (noctalia-greeter) runs its own
  compositor, which uses the Edge as a monitor and put the password prompt on
  it. Pin the greeter to your main screen: add `[output]` and
  `name = "eDP-1"` (your screen's name, from
  `noctalia-greeter outputs --details`) to
  `/var/lib/noctalia-greeter/greeter.toml`.
- **The Hyprland config ties workspaces 1 to 3 to `MONITOR1`,** which it
  leaves empty. While the Edge is an ordinary monitor, a reload with the
  focus on it moves those workspaces there. Set `MONITOR1` to your main
  screen in `~/.config/hypr/config/variables.lua`.
- A snapshot from before the install boots without the service, and the
  dashboard then runs as a window.

## Omarchy

- **With an encrypted disk** the unlock screen shows on the Edge as well,
  since the service only runs after it. The Edge is dark from there until you
  log in.
- Snapshots behave as on CachyOS.

## Graphics

| Driver | |
|---|---|
| amdgpu | tried, with KDE and Hyprland |
| i915 (Intel) | tried, with KDE, GNOME and Hyprland |
| xe (Intel) | tried, with Hyprland |
| nvidia | tried, with KDE, on one computer: see [NVIDIA](#nvidia) |

### NVIDIA

This is about the Edge's own port. A computer with an NVIDIA card is an
ordinary AMD or Intel setup when the Edge is on the processor's graphics.

Heiko, who makes Edge Dash, installed 0.1.0 with the Edge on an RTX 4070 Ti
SUPER: KDE Plasma 6.8 on CachyOS, driver 620.85.02 with NVIDIA's open kernel
module (2026-12-21,
[the results](https://github.com/LabRaTox/EdgeDisplayWidgets/issues/14#issuecomment-7921233101)).
Install and uninstall without a restart, touch, the lock, a suspend and a
restart all worked as on AMD. Not tried yet: a replug, the closed kernel
module, and GNOME or Hyprland. The installer goes ahead and says that this is
little tried.

- **With graphics in the processor as well,** Edge Dash before 1.9.2 draws the
  dashboard there while cage shows it from the NVIDIA card, and opening the
  page overview left pixel errors. From 1.9.2 on it stays on the NVIDIA card.
  Before that, choose NVIDIA in its settings window under System, Display.
- `Flip event timeout` in the kernel log comes from NVIDIA's driver, and shows
  up without device mode too.

If you have the Edge on an NVIDIA card, please tell us how it goes, or
[help try it](#help-try-it) with one of the setups above.

## Help try it

For a computer that is not in the matrix, `edge_probe.py` finds out how far
device mode gets, without installing it. You need the Edge, another monitor,
Edge Dash, and KDE Plasma, GNOME or Hyprland on Wayland.

```bash
git clone https://github.com/rtylerdavis/edgedash-device.git
cd edgedash-device
./edge_probe.py          # a report: read-only, no password
./edge_probe.py try      # a live try, about two minutes
```

**The report** says whether a live try is possible, and why not if it isn't.

**The live try** shows a number on the Edge for you to type, and a circle to
tap, and notes which steps work. Then it puts everything back, also when a
step fails or you press Ctrl+C. It installs nothing: what it needs lies in
memory, so a restart clears it in any case. It asks for your password, and it
leaves your other screens alone.

**Please save your work first.** It asks the graphics driver for something
unusual. Should the screen freeze, wait five minutes, as it goes back by
itself, and if it does not, restart the computer.

Nothing is sent anywhere. The report is saved as `~/xeneon-edge-probe.txt`,
without serial numbers, names or addresses. Read it, then paste it into an
[issue](https://github.com/rtylerdavis/edgedash-device/issues). One that
stops at the first step helps as much as one that gets through.

## Secure Boot

It can stay on. The installer adds no kernel module, and nothing it sets is
blocked by the kernel's lockdown. Tried on Fedora with KDE, where it covers
the boot service, on CachyOS with Hyprland (systemd-boot, own keys), and on
Ubuntu with GNOME.

## The Edge alone on a GPU

On a desktop where the Edge is the only display on its GPU (the processor's
own graphics, with the main monitor on a graphics card), it stays lit but
empty at the login screen, until you log in. Where it shares the GPU with
another screen it goes dark there.

**On Fedora 45 it shows a text login prompt after you log out.** Fedora's new
text console, kmscon, draws on every screen and doesn't skip the ones that
are marked as not part of the desktop. The login screen then covers your
main monitor, but not the Edge. It is harmless and goes away when you log
in. To keep that console on the main graphics card only:

```bash
echo 'gpus=primary' | sudo tee -a /etc/kmscon/kmscon.conf
```

This is [fixed](https://github.com/kmscon/kmscon/pull/671) in kmscon 11.
Once `rpm -q kmscon` shows that version or a later one, you can take the line
out again.

## About the reports

The rounds up to 2026-12-12 used an older version of this installer, which
put the override on the kernel command line and into the initramfs. The boot
service replaced that. Installing over such a setup removes it, which was
tried on Fedora (grubby and dracut), and on Omarchy and CachyOS (Limine and
mkinitcpio).
