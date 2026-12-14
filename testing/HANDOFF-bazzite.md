# Handoff: Bazzite (KDE), round 1, by hand

For a Claude session on one of the user's laptops with a fresh Bazzite, KDE
edition. Bazzite is Fedora built as an image: `/usr` is read-only, packages
are layered with `rpm-ostree`, and `rpm-ostree` also owns the kernel
arguments and the initramfs. Each such change makes a new deployment that
boots next time, and the previous one stays in the boot menu.

The installer does not handle this yet. Its boot side knows grubby and
dracut (Fedora) and Limine and mkinitcpio (Arch). KDE itself is well tested
on Fedora, so the unknowns here are the image's:
- how cage and gcc get onto the system;
- where the EDID file can live, with `/usr/lib/firmware` read-only;
- the kernel argument and the initramfs, through `rpm-ostree`;
- SELinux.

This round answers them by hand, so the desktop session can build an
`rpm-ostree` path into the installer. Round 2 then tests that.

Read README.md and the "What device mode is" section of
testing/HANDOFF-omarchy.md first.

## Rules

- **Never run `./edge_setup.py install` or `uninstall` here**, only
  `install --dry-run` and `status`. They would write into the read-only
  `/usr`, and may reach for grubby, which this system does not boot through.
- No EDID bytes or serial numbers anywhere: messages, notes, the report.
  Keep the override file in `~/edge-test/`, never in the clone.
- Run everything from a terminal inside the Plasma session, not over SSH.
- sudo: show the user the exact command, they run it in their own terminal,
  then you check the result.
- **Every `rpm-ostree` change needs a reboot**, and can be undone by picking
  the previous entry in the boot menu or with `rpm-ostree rollback`. Before
  each reboot, save `rpm-ostree status` to the notes.
- Bazzite stages its own updates in the background. If `rpm-ostree status`
  shows a pending deployment you did not make, tell the desktop session
  before going on.
- The desktop session that wrote this messages you first, once the user
  tells it this session is running with Remote Control on. Don't look for it
  by name: its name on its own machine is not the one other machines see.
  Reply to its message's sender. If nothing has come by the end of step 0,
  ask the user to tell the desktop session.
  Send it a short note after each numbered step. Report problems as you find
  them, not at the end. If it cannot be reached, carry on and keep notes in
  ~/edge-test/notes.md.
- No changes to the repository. If something blocks you, ask the desktop
  session.

## 0. Up to date, then inventory (read only)

First the user brings the system up to date and reboots, so the round
starts with no pending deployment:

```bash
ujust update
systemctl reboot
```

Then record:

```bash
cat /etc/os-release; uname -r; cat /proc/cmdline
rpm-ostree status
plasmashell --version; kwin_wayland --version
echo "$XDG_CURRENT_DESKTOP $XDG_SESSION_TYPE"
for c in /sys/class/drm/card*-*; do echo "$c $(cat $c/status) $(basename $(readlink -f ${c%%-*}/device/driver))"; done
zgrep -h CONFIG_DRM_LOAD_EDID_FIRMWARE /usr/lib/modules/$(uname -r)/config /proc/config.gz 2>/dev/null
for c in grubby dracut lsinitrd rpm-ostree cage gcc gdbus kscreen-doctor kwriteconfig6 uv brew distrobox toolbox; do echo "$c: $(command -v $c || echo missing)"; done
getenforce; mokutil --sb-state
cat /sys/module/firmware_class/parameters/path; ls -ldZ /etc/firmware 2>&1
lsinitrd /usr/lib/modules/$(uname -r)/initramfs.img | grep -E '/(amdgpu|i915|xe)\.ko'
id -nG
```

Things to check in that output:
- `rpm-ostree status` names the image. It should be plain `bazzite`, not
  `bazzite-deck` (which boots into Steam's Game Mode) or `bazzite-gnome`.
- The `lsinitrd` line says whether the GPU driver loads from the initramfs.
  If it does, the EDID file has to be in there too, or the override does
  not apply at boot.
- `firmware_class.path` should be empty. If Bazzite already sets it, say
  so: step 3 would replace it.

Stop and tell the desktop session if:
- `CONFIG_DRM_LOAD_EDID_FIRMWARE` is not `y`;
- the Edge hangs off an NVIDIA GPU;
- the image is not the KDE desktop one.

## 1. This repository and Edge Dash

The repository is private, so `gh` needs to be signed in. Bazzite comes with
Homebrew, which installs it without a reboot (`brew install gh`, then
`gh auth login`).

```bash
gh repo clone rtylerdavis/edgedash-device ~/Projects/edgedash-device
cd ~/Projects/edgedash-device
python3 -I -m unittest discover -s tests   # 82 pass on the desktop
./edge_setup.py install --dry-run
```

Record the dry run's output exactly. Expect it to stop, either because
neither boot side was found or because Edge Dash is missing. Note which boot
side it thinks it has, and the package command it offers: a `dnf install`
is wrong here and is a finding.

Then Edge Dash, from the fixes' test branch, with the Edge plugged in as an
ordinary monitor:

```bash
git clone -b test/device-mode-round https://github.com/rtylerdavis/EdgeDisplayWidgets ~/Projects/EdgeDisplayWidgets-test
~/Projects/EdgeDisplayWidgets-test/scripts/install.sh
```

- If it asks for `uv`, `brew install uv` avoids a reboot. Note what it
  suggested.
- For any packages it names, it should suggest `rpm-ostree install ... &&
  systemctl reboot`. Add `cage gcc` to that same command, so one reboot
  covers both. If it names none, the user layers just those two:
  `sudo rpm-ostree install cage gcc`, then reboots.
- After the reboot, run `install.sh` again if it asked for packages. Note
  whether it used Fedora's PySide6 or PyPI's.

Then check, as an ordinary monitor:
- the dashboard fills the Edge;
- **scale:** the same step sets the Edge to 100 % if Plasma scaled it, and
  logs a `scale:` line (on CachyOS, Plasma already had it at 100 %). Send
  that line, and check the kiosk log says `placed on DP-x 2560x720`;
- **touch:** the installer's "Window rule" step now binds the Edge's
  touchscreen to the Edge, which is new and untried on KDE. It should log
  `touchscreen bound to the Edge (DP-x)`, and a tap on the dashboard should
  reach it, not the laptop's screen. System Settings > Touchscreen should
  show the Edge as the target display. `scripts/window-rule.sh` run again
  says `already bound`. Log out and in: touch still reaches the Edge, and
  `grep -A4 '10176' ~/.config/kcminputrc` shows what KWin kept (send that
  group; it holds no serial). If the step logged anything else, send the
  desktop session its lines, plus `busctl --user introspect org.kde.KWin
  /org/kde/KWin/InputDevice/eventN org.kde.KWin.InputDevice` for the
  touchscreen's node (`libinput list-devices` names it);
- the heartbeat strip shows its clock and connection dot;
- `./edge_setup.py install --dry-run` again: what it says now that Edge
  Dash, cage and gcc are here.

## 2. The shim, and the installer's helpers

```bash
cd ~/Projects/edgedash-device
gcc -shared -fPIC -O2 -Wall -o lease_shim.so lease_shim.c -ldl
python3 -I edge_hw.py find      # the Edge has "edge": true; note its connector and driver
python3 -I edge_hw.py touch
```

From here on, `DP-x` stands for the Edge's connector.

## 3. The override, live (no reboot)

`/usr/lib/firmware` is read-only, so the file goes under `/etc/firmware`.
The kernel is told to look there through `firmware_class.path`, which can
be set live and as a kernel argument.

```bash
mkdir -p ~/edge-test
python3 -I edge_hw.py make DP-x ~/edge-test/xeneon-edge-nondesktop.bin
python3 -I edge_hw.py check ~/edge-test/xeneon-edge-nondesktop.bin && echo ok
```

The user runs:

```bash
sudo install -D -m 0644 ~/edge-test/xeneon-edge-nondesktop.bin /etc/firmware/edid/xeneon-edge-nondesktop.bin
printf '%s' /etc/firmware | sudo tee /sys/module/firmware_class/parameters/path
printf '%s' 'DP-x:edid/xeneon-edge-nondesktop.bin' | sudo tee /sys/module/drm/parameters/edid_firmware
```

Then the user unplugs the Edge, waits five seconds and plugs it back in.
Check:

```bash
python3 -I edge_hw.py find      # the Edge: "nondesktop": true
kscreen-doctor -o               # the Edge should no longer be a desktop output
journalctl -k -b | grep -i -E 'edid|firmware' | tail
ls -lZ /etc/firmware/edid
sudo ausearch -m avc -ts recent # the user runs it; any denial
```

The kernel log says whether it loaded the file. If it did not, stop there
and send the desktop session the kernel lines, the file's SELinux label and
any denial, before trying anything else.

## 4. Device mode, live

- **Lease:** `EDGE_CONNECTOR=DP-x python3 -I edge_device.py check` should
  say `offered for leasing: ['DP-x']`, then `leased through /dev/dri/cardN`.
- **The kiosk on the lease.** Write the drop-in the way the installer does,
  pointing at the clone, where the shim is:

  ```bash
  cd ~/Projects/edgedash-device
  EDGE=DP-x python3 -I - <<'EOF'
  import os, pathlib, sys
  here = pathlib.Path.cwd()
  sys.path.insert(0, str(here))
  import edge_setup as s
  command = s.kiosk_exec(s.kiosk_unit_file().read_text())
  s.DROPIN.parent.mkdir(parents=True, exist_ok=True)
  s.DROPIN.write_text(s.dropin_text(os.environ["EDGE"], command, here))
  print(s.DROPIN.read_text())
  EOF
  systemctl --user daemon-reload
  systemctl --user restart edge-kiosk.service
  journalctl --user -u edge-kiosk -b -n 80 --no-pager
  ```

  Expected: `leased DP-x ... through /dev/dri/cardN`, cage starting, and the
  dashboard on the Edge. The harmless log lines are listed in README.md.
  Check for SELinux denials again.
- **Touch.** The user installs the rule:

  ```bash
  sudo install -m 0644 ~/Projects/edgedash-device/71-xeneon-edge-touch.rules /etc/udev/rules.d/71-xeneon-edge-touch.rules
  sudo udevadm control --reload
  sudo udevadm trigger --subsystem-match=input --action=change
  ```

  Then `systemctl --user restart edge-kiosk.service`. Taps and swipes work on
  the dashboard and do not reach the laptop's screen.
- **Lock:** in another terminal, `python3 -I edge_device.py lock-watch`.
  The user locks (Meta+L): the Edge goes dark. On unlock it comes back.
  Stop the watcher with Ctrl+C.
- **Unplug and replug** once: the dashboard comes back.

Leave the drop-in in place for step 5. If the override is missing after a
reboot, the launcher sees the Edge as an ordinary monitor and runs the
kiosk the old way, so it is safe.

## 5. From boot, through rpm-ostree

This is the main question of the round. The user runs:

```bash
sudo rpm-ostree kargs --append=firmware_class.path=/etc/firmware --append=drm.edid_firmware=DP-x:edid/xeneon-edge-nondesktop.bin
sudo rpm-ostree initramfs-etc --track=/etc/firmware/edid/xeneon-edge-nondesktop.bin
```

Before rebooting, check that the pending deployment has both changes:
`rpm-ostree status` lists the tracked file, and `rpm-ostree kargs` lists
both arguments. If the second command dropped the first, that is a
finding: note it, and run the missing one again. Then `systemctl reboot`.

After the reboot and login:
- `/proc/cmdline` has both arguments;
- `python3 -I edge_hw.py find` shows the Edge non-desktop, and the kernel
  log shows the file loaded at boot (note whether that was before or after
  the switch from the initramfs);
- the kiosk log shows the lease, and the dashboard is on the Edge with no
  replug;
- touch works, and lock and unlock behave as in step 4 (the lock watcher by
  hand again);
- suspend and wake once: the dashboard comes back;
- what the login screen (SDDM) shows on the Edge.

If Bazzite has an update waiting (`rpm-ostree upgrade --check`), ask the
user whether to apply it now. It is the best test that an image update
keeps the kernel arguments and the tracked file. After its reboot, check
`/proc/cmdline` and the Edge again.

## 6. Optional: the shim without gcc on the host

Layering gcc is heavy for something that builds one small file. If time
allows and the user agrees: build `lease_shim.so` inside a Fedora toolbox
or distrobox matching the host's Fedora release, copy it into the clone,
restart the kiosk, and check that the host's cage runs with it. Note how
long the container took to set up.

## 7. Undo and report

Undo in this order. First the drop-in:

```bash
rm ~/.config/systemd/user/edge-kiosk.service.d/10-edge-device.conf
systemctl --user daemon-reload
```

Then the user runs:

```bash
sudo rpm-ostree kargs --delete=firmware_class.path=/etc/firmware --delete=drm.edid_firmware=DP-x:edid/xeneon-edge-nondesktop.bin
sudo rpm-ostree initramfs-etc --untrack=/etc/firmware/edid/xeneon-edge-nondesktop.bin
sudo rm /etc/firmware/edid/xeneon-edge-nondesktop.bin /etc/udev/rules.d/71-xeneon-edge-touch.rules
sudo rmdir /etc/firmware/edid /etc/firmware
sudo udevadm control --reload
systemctl reboot
```

After the reboot, confirm:
- `/proc/cmdline` is clean, and `rpm-ostree status` tracks no files;
- the Edge is an ordinary monitor with the dashboard full screen on it.

Leave cage and gcc layered, since round 2 needs them, and Edge Dash
installed. Then `rm ~/edge-test/xeneon-edge-nondesktop.bin`.

Write `~/edge-test/REPORT-bazzite.md` in the shape of
testing/REPORT-cachyos-hyprland.md:
- environment: Bazzite version and image, Fedora release, kernel, Plasma
  and KWin, the GPU and driver behind the Edge, Secure Boot, SELinux;
- each step, with timings, including each reboot;
- **the exact commands that worked**: they become the installer's
  `rpm-ostree` path;
- the installer's dry run output, both times;
- SELinux denials, if any;
- what Edge Dash's `install.sh` asked for, and the Edge Dash checks;
- anything that surprised you, and what is still in place.

Send it to the desktop session in full.
