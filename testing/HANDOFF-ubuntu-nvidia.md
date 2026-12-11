# Handoff: test Edge device mode on Ubuntu (GNOME) with an NVIDIA GPU

You are Claude Code on the user's laptop: Ubuntu 26.04 LTS with GNOME on
Wayland, freshly installed, with an NVIDIA workstation GPU (likely next to an
Intel or AMD one). This file comes from the Claude session on the user's
desktop (Fedora 45, KDE Plasma 6, AMD), where device mode is installed and in
use. Nothing for the Xeneon Edge is installed on this laptop yet.

Device mode has been tried twice so far: on that desktop (KDE, amdgpu), and by
hand on an Omarchy laptop (Hyprland, Intel xe). That second test is written up
in `REPORT-omarchy.md` in this repository; read it, it answers many questions
before you have them. This laptop adds two unknowns:

1. **NVIDIA.** The whole approach starts with a kernel EDID override
   (`drm.edid_firmware`). NVIDIA's driver reads monitor EDIDs through its own
   modesetting layer, not through the kernel's DRM helpers that apply the
   override, so the override is likely ignored on a connector the NVIDIA GPU
   drives. Nobody has checked. **Finding that out is the main point of this
   test.** It may well end at Phase 3, and that is a useful result.
2. **GNOME (Mutter).** A third compositor. Mutter supports the leasing
   protocol since GNOME 47 and offers non-desktop outputs for lease, but
   neither the lease, the lock signal nor touch handling has been tried with
   it.

Your job: get Edge Dash running here, try each layer of device mode by hand,
and write down what works, what does not, and why. A working port is not the
goal; an accurate report is.

Read this whole file first. Once the repository is cloned (Phase 1), read
`README.md`, `REPORT-omarchy.md`, `edge_device.py`, `edge_hw.py`,
`edge_setup.py`, `root-setup.sh` and `lease_shim.c` before Phase 2.

## Rules for this session

- **No em dashes or en dashes**, in files, commit messages or replies. The
  user does not want them. Use a comma, colon, parentheses or a new sentence.
- **Nothing in the boot path.** Do not touch GRUB, the kernel command line,
  initramfs-tools, the NVIDIA driver choice (`prime-select`, driver
  packages) or the BIOS. Everything below uses the kernel's live EDID
  parameter, which a reboot clears. Phase 9 only looks at the boot side.
  Where a step suggests a BIOS or driver change, it is the user's decision,
  asked for plainly.
- **sudo:** you cannot type the user's password. For each sudo command, show
  the user the exact command, ask them to run it in another terminal, then
  check the result yourself.
- **The user's eyes and hands are part of the test.** Several steps need the
  Edge unplugged and plugged back in, or a look at what it shows. Ask, and
  wait for the answer.
- **No EDID in the repository, the notes, the report or the chat, and no
  serial numbers.** A monitor's EDID carries its serial number, and some
  compositors put it in the lease connector's description (Hyprland did).
  Keep the override file in `~/edge-test/`, never in the clone, and do not
  print hex dumps of it.
- **Run from a terminal inside the GNOME session**, not over SSH: the scripts
  need `WAYLAND_DISPLAY` and the session bus.
- **Code changes** only to get past a blocker, and only if the user agrees. Put
  them on a new local branch, keep them small, follow the commit message
  style in `git log`, and do not push unless the user asks.
- The user keeps clones under `~/Projects`, so the clone goes to
  `~/Projects/edgedash-device`.
- Keep notes as you go in `~/edge-test/notes.md`. The report is described at
  the end.

## Asking the desktop session

The desktop session that wrote this file is named **`edgedash-device-4b`**.
It has the history of how device mode was built and of the Omarchy test.
With Remote Control on in both sessions, you can message it.

- At the start, run `ListAgents`. The desktop session may show under another
  name over Remote Control. If you cannot tell which one it is, send one
  short message to the likeliest Remote Control session asking whether it is
  `edgedash-device-4b`. If nothing fits, ask the user to run
  `/remote-control` in both sessions. If it still cannot be reached, carry on
  with this file alone; it is meant to be enough.
- Message it when you are stuck on something this file and the code do not
  answer. Ask one specific question per message, with the evidence (command,
  output, versions). Keep going on anything that does not depend on the
  answer.
- Send it short results at the milestones: after Phase 0, Phase 3 (did the
  override take?), Phase 4 (is the Edge offered for leasing?), and the
  report at the end.

## Lessons from the earlier tests

- **The cable.** A USB-C cable with only USB 2.0 wires gives the Edge's USB
  side (hub, touch controller) and no picture. Use the cable that came with
  the Edge. If the Edge shows up in `lsusb` but no DRM connector reads
  `connected`, suspect the cable first.
- **The `input` group.** A user in `input` can open every keyboard and
  touchpad, and before the fix cage did, so the dashboard got every
  keystroke. The shim now refuses cage everything but the Edge's
  touchscreen. Check `id -nG` anyway and note it; Phase 5 verifies the shim.
- **Clearing the live parameter** needs a NUL byte:
  `printf '\0' | sudo tee /sys/module/drm/parameters/edid_firmware >/dev/null`.
  An empty write changes nothing, and `echo` would write a newline that the
  kernel takes as a file name. Never use echo for it.
- **Unplugging:** KWin revokes the lease when the Edge is unplugged; Hyprland
  keeps it and cage follows the replug itself. Note which Mutter does.
- **The fallback** (the Edge back as an ordinary monitor while cage runs) is
  now detected from the kernel's flag; on Hyprland it worked without
  flashing. Phase 8 checks it on GNOME.

## What device mode is (short)

1. **EDID override.** The kernel loads a copy of the Edge's EDID with one
   extra DisplayID block saying "head-mounted VR"
   (`drm.edid_firmware=<connector>:edid/xeneon-edge-nondesktop.bin`) and sets
   the connector's `non-desktop` property.
2. **The compositor leaves it alone** and offers it for leasing
   (`wp_drm_lease_device_v1`).
3. **cage on the lease.** `edge_device.py kiosk` takes the lease and runs cage
   with `lease_shim.so` preloaded (device open pointed at the lease,
   `non-desktop` hidden from wlroots, input devices other than the Edge's
   touchscreen refused). The Edge Dash kiosk runs inside cage unchanged.
4. **Touch.** A udev rule gives the user's session the Edge's touchscreen. The
   desktop must stop reading it too: KDE has a per-device switch, Hyprland
   `hl.device(...)`; GNOME has none that we know of (Phase 6).
5. **Locking.** The lock screen cannot cover a leased output, so
   `edge_device.py lock-watch` stops the kiosk on lock. It takes locks from
   Hyprland's `hyprland_lock_notifier_v1`, else from
   `org.freedesktop.ScreenSaver` when `GetActive` answers, else it logs a
   WARNING and exits 3. GNOME is untried (Phase 7).

The Edge: 2560x720, PNP id `CRX` (hwdata calls it "Cyrix Corporation"),
model name `XENEON EDGE`. Touch controller USB `27c0:0859`, two input devices
named "wch.cn TouchScreen": the multitouch one and a mouse emulation one.

## Phase 0: inventory (read only)

```bash
cat /etc/os-release; uname -r; cat /proc/cmdline
gnome-shell --version; dpkg-query -W 'libmutter-*' 2>/dev/null
echo "$XDG_CURRENT_DESKTOP $XDG_SESSION_TYPE $WAYLAND_DISPLAY $XDG_SESSION_ID"
lspci -k | grep -EA3 'VGA|3D|Display'
ls /sys/class/drm/
for c in /sys/class/drm/card*-*; do echo "$c $(cat $c/status) $(basename $(readlink -f ${c%%-*}/device/driver 2>/dev/null))"; done
nvidia-smi; cat /proc/driver/nvidia/version
modinfo -F license nvidia                     # "Dual MIT/GPL" means the open kernel modules
cat /sys/module/nvidia_drm/parameters/modeset /sys/module/nvidia_drm/parameters/fbdev 2>/dev/null
prime-select query 2>/dev/null
grep CONFIG_DRM_LOAD_EDID_FIRMWARE /boot/config-$(uname -r)
mokutil --sb-state 2>/dev/null
id -nG
systemctl --user is-active graphical-session.target
systemctl --user show-environment | grep -E 'WAYLAND_DISPLAY|XDG_CURRENT_DESKTOP'
```

Stop and report if `CONFIG_DRM_LOAD_EDID_FIRMWARE` is not `y`. Ask the user
whether the BIOS has a graphics mode switch (Hybrid versus Discrete, or a
MUX switch) and which mode it is in; just record it. Send the desktop
session a short summary.

## Phase 1: install what is needed

1. **This repository** is private: `rtylerdavis/edgedash-device`, branch
   `omarchy-test`, which carries the fixes from the Omarchy test. Install
   `gh` and `git` if missing (the user runs `sudo apt install gh git`), have
   the user run `gh auth login` if needed, then
   `gh repo clone rtylerdavis/edgedash-device ~/Projects/edgedash-device -- -b omarchy-test`.
2. **Packages** (the user runs it):
   `sudo apt install cage build-essential drm-info wayland-utils evtest socat`.
   If a name differs on this release, find it with `apt search` and note it.
3. **Edge Dash**, from upstream. On Ubuntu its README's route is its own
   script. Download it to `~/edge-test/get.sh`
   (`curl -fsSL https://raw.githubusercontent.com/LabRaTox/EdgeDisplayWidgets/main/scripts/get.sh -o ~/edge-test/get.sh`),
   read it, tell the user what it will do, and run it with `bash` only once
   the user agrees. It may name system packages to install with apt. Ubuntu
   26.04 is newer than the releases Edge Dash lists; note anything that
   does not fit.
4. **Baseline.** With the Edge plugged in as an ordinary monitor (Corsair
   cable), the dashboard should fill it. Ask the user to confirm, including
   touch. On GNOME the kiosk window shows in the overview; that is known
   upstream behaviour. If Edge Dash does not work as an ordinary monitor,
   sort that out first.
5. **Tests:** `cd ~/Projects/edgedash-device && python3 -I -m unittest discover -s tests`
   (41 tests pass on the desktop; one is skipped without PySide6).
6. **The shim**, built in the clone:
   `gcc -shared -fPIC -O2 -Wall -o lease_shim.so lease_shim.c -ldl`

## Phase 2: find the Edge, and which GPU drives it

```bash
cd ~/Projects/edgedash-device
python3 -I edge_hw.py find      # the Edge has "edge": true; note its name, card and driver
python3 -I edge_hw.py touch
./edge_setup.py install --dry-run --unsupported
```

**The driver column decides the rest of the test.** If the Edge's connector
belongs to `i915`, `xe` or `amdgpu`, the NVIDIA GPU is not in the picture path
and the test runs like the Omarchy one, with GNOME as the new part. If it
belongs to `nvidia`, Phase 3 is the real question. Write down which physical
port the Edge is on. If the laptop has ports on both GPUs (often HDMI on one,
USB-C on the other), note which port goes to which GPU; the user may want to
try the other one later.

The dry run is expected to stop at missing commands (and on NVIDIA the
installer refuses anyway). Record the output. Then the code window, with the
kiosk's own Python (from `systemctl --user cat edge-kiosk.service`,
`ExecStart`):

```bash
<kiosk python> -I identify.py --connector DP-1 --code 417 --timeout 30   # the Edge's connector
```

Expected: `shown DP-1` and the user sees 417 full screen on the Edge.

`DP-1` stands for the Edge's connector below; use the real one.

## Phase 3: the override, live

```bash
mkdir -p ~/edge-test
python3 -I edge_hw.py make DP-1 ~/edge-test/xeneon-edge-nondesktop.bin
python3 -I edge_hw.py check ~/edge-test/xeneon-edge-nondesktop.bin && echo ok
systemctl --user stop edge-kiosk.service
```

The user runs:

```bash
sudo install -D -m 0644 ~/edge-test/xeneon-edge-nondesktop.bin /usr/lib/firmware/edid/xeneon-edge-nondesktop.bin
printf '%s' 'DP-1:edid/xeneon-edge-nondesktop.bin' | sudo tee /sys/module/drm/parameters/edid_firmware >/dev/null
```

Then the user unplugs the Edge, waits five seconds and plugs it back in.

```bash
python3 -I edge_hw.py find          # the Edge: "nondesktop": true; "active_override": "DP-1"
drm_info | grep -n -i non-desktop   # 1 on the Edge's connector
journalctl -k -b | grep -iE 'edid|firmware' | tail -20   # errors only; success is not logged
```

Ask the user what the Edge shows. Dark is the expected result when the
override takes.

**If the Edge is on NVIDIA and nothing changed** (still `"nondesktop": false`,
still a desktop monitor): that is the likely outcome, and the finding.
Record it precisely, with the driver version and open or proprietary
modules. One more cheap probe, which goes through the same kernel path, so
expect the same answer: the DRM debugfs override. The user runs
`sudo ls /sys/kernel/debug/dri/*/` to find the card's folder with the
connector, then
`sudo sh -c 'cat ~USER/edge-test/xeneon-edge-nondesktop.bin > /sys/kernel/debug/dri/N/DP-1/edid_override'`
(with the real user name and N), then replugs. Undo:
`sudo sh -c 'echo reset > /sys/kernel/debug/dri/N/DP-1/edid_override'`.
If neither takes, send the desktop session the result before going on,
then go to Phase 3b.

To undo the parameter (a reboot does it too): the user runs
`printf '\0' | sudo tee /sys/module/drm/parameters/edid_firmware >/dev/null`
and replugs the Edge.

### Phase 3b (only if the override does not take on NVIDIA)

Two ways forward to look into, each the user's call:

1. **The other GPU.** If the laptop has a port wired to the integrated GPU,
   or a BIOS mode that routes the ports to it, the Edge could run there.
   Find out from `edge_hw.py find` on another port, or from the user. A BIOS
   change means a reboot and is the user's decision; if they make it, repeat
   Phases 2 to 4 in that mode.
2. **Mutter's own lease setting.** Mutter's leasing merge request says
   regular displays can be offered for lease with the
   `MUTTER_DEBUG_LEASE_CONNECTORS` environment variable, without any EDID
   override. Find its exact format (the Mutter source on GNOME's GitLab, or
   `strings` on the installed libmutter). Testing it means logging out and
   back in with the variable set (for example in
   `~/.config/environment.d/`), so ask the user first, and remove it in
   cleanup. Then check only whether the Edge is offered:
   `EDGE_CONNECTOR=DP-1 python3 -I edge_device.py check`. Do not try to run
   cage this way: the launcher would see an ordinary monitor and fall back
   by design. Record whether the offer and the lease work; that tells us if
   a GNOME route exists that does not need the override.

**If no lease is possible on this laptop**, Phases 4, 5 and 8 cannot run.
Still do Phase 6 step 2 (the grab experiment works with the Edge as an
ordinary monitor), Phase 7 (the lock signals; the watcher then stops and
starts the ordinary kiosk, which is harmless) and Phase 9, then clean up
and report.

## Phase 4: the lease

```bash
wayland-info | grep -i -A3 drm_lease
EDGE_CONNECTOR=DP-1 python3 -I edge_device.py check
```

Expected: `offered for leasing: ['DP-1']`, then
`leased through /dev/dri/cardN: 1 CRTC, 1 connector`. Check the connector
description `wayland-info` shows for a serial number; record only whether
it carries one. If nothing is offered while `non-desktop` is 1, that is the
key GNOME finding: say so to the desktop session.

## Phase 5: cage on the lease, through the kiosk unit

As in `HANDOFF-omarchy.md` Phase 5: a drop-in on `edge-kiosk.service` that
runs Edge Dash's command through the launcher from the clone.

```bash
cd ~/Projects/edgedash-device
EDGE=DP-1 python3 -I - <<'EOF'
import os, pathlib, sys
here = pathlib.Path.cwd()
sys.path.insert(0, str(here))
import edge_setup as s
command = s.kiosk_exec(s.kiosk_unit_file().read_text())
s.DROPIN.parent.mkdir(parents=True, exist_ok=True)
s.DROPIN.write_text(s.dropin_text(os.environ["EDGE"], command, here))
print(s.DROPIN)
print(s.DROPIN.read_text())
EOF
systemctl --user daemon-reload
systemctl --user restart edge-kiosk.service
journalctl --user -u edge-kiosk -b -n 80 --no-pager
```

Install the udev rule first if `id -nG` has no `input`, or cage gets no touch
(the user runs):

```bash
sudo install -m 0644 ~/Projects/edgedash-device/71-xeneon-edge-touch.rules /etc/udev/rules.d/71-xeneon-edge-touch.rules
sudo udevadm control --reload
sudo udevadm trigger --subsystem-match=input --action=change
```

Expected: `leased DP-1 through /dev/dri/cardN`, cage modesetting 2560x720,
the dashboard on the Edge. Then check:

- `ls -l /proc/$(pgrep -x cage)/fd | grep /dev/input`: only the Edge's
  multitouch node.
- "Permission denied" in the kiosk log for every other input device (expected).

If the lease is on the NVIDIA card and cage fails or shows nothing, record
cage's errors and versions (`apt policy cage`, and the wlroots library it
links: `ldd $(command -v cage) | grep wlroots`). You may try, one at a time,
an extra `Environment=WLR_RENDERER=vulkan` or
`Environment=WLR_NO_HARDWARE_CURSORS=1` line in the drop-in (test only,
record what changed). If cage fails in a way the shim may cause, run it in
the foreground with a plain Wayland terminal as the client, such as foot
(the user runs `sudo apt install foot`), to see its output:
`EDGE_CONNECTOR=DP-1 python3 -I edge_device.py kiosk -- foot`. Not
gnome-terminal: it opens its windows through a server on GNOME's own
session, not inside cage.

**Remove the drop-in before any reboot**, or the kiosk will wait for a lease
that the boot does not give (Phase 8 covers the fallback):
`rm ~/.config/systemd/user/edge-kiosk.service.d/10-edge-device.conf && systemctl --user daemon-reload`.

## Phase 6: touch

1. Ask the user to tap and swipe on the dashboard. Expected: the dashboard
   reacts. Also ask whether the touches act on the laptop's own screen at
   the same time (GNOME reading the same touchscreen). GNOME has no
   per-device switch we know of to stop that; if you find one (a gsettings
   key, a udev property such as `LIBINPUT_IGNORE_DEVICE`, which would hide
   it from cage too), record it but do not apply it to the user's config.
2. **The grab experiment.** This answers an open design question: whether an
   exclusive grab of the Edge's touchscreen keeps the desktop from seeing
   its touches, and whether the mouse emulation device must be held too.
   Stop the kiosk first (`systemctl --user stop edge-kiosk.service`), then:
   - Find the two event nodes: the multitouch one (`ID_INPUT_TOUCHSCREEN=1`
     in `udevadm info /dev/input/eventN`) and the mouse emulation one.
   - The Edge is dark now, so its touch controller may drop off USB after a
     few seconds (seen on Omarchy). For this experiment, restore the Edge as
     an ordinary monitor first (clear the parameter, replug), so it stays
     powered and GNOME uses its touch.
   - The user runs `sudo evtest --grab /dev/input/<multitouch>` in another
     terminal and touches the Edge. Does GNOME still react (cursor, clicks,
     touch on the Edge's screen)?
   - If it does, run `sudo evtest /dev/input/<mouse emulation>` (no grab) and
     touch again: do events show up there? That is the mouse emulation
     path. Then try grabbing both at once (two terminals) and check GNOME
     again.
   - Record exactly which grabs silence GNOME. Ctrl+C ends each evtest.
   Then put device mode back (parameter, replug, start the kiosk) for the
   next phases.

## Phase 7: locking

GNOME locks with its own shell. The watcher tries Hyprland's notifier, then
`org.freedesktop.ScreenSaver` (only if `GetActive` answers), else warns.

```bash
gdbus call --session --dest org.freedesktop.ScreenSaver --object-path /ScreenSaver \
    --method org.freedesktop.ScreenSaver.GetActive
gdbus call --session --dest org.gnome.ScreenSaver --object-path /org/gnome/ScreenSaver \
    --method org.gnome.ScreenSaver.GetActive
loginctl show-session "$XDG_SESSION_ID" -p LockedHint
```

Then start these in the background, each into its own log in `~/edge-test/`:

```bash
python3 -I ~/Projects/edgedash-device/edge_device.py lock-watch
gdbus monitor --session --dest org.freedesktop.ScreenSaver
gdbus monitor --session --dest org.gnome.ScreenSaver
gdbus monitor --system --dest org.freedesktop.login1
while sleep 1; do echo "$(date +%T) $(loginctl show-session "$XDG_SESSION_ID" -p LockedHint)"; done
```

The watcher's first line says which source it took, or gives the WARNING
and exits 3. Before locking, confirm cage holds only the multitouch node
(Phase 5), since the user types a password to unlock. Then the user locks
(Super+L), looks at the Edge for about 20 seconds (dark, or still up and
touchable?), and unlocks. Stop the background jobs and read the logs.

Report what happened and which signals marked lock and unlock reliably:
`org.freedesktop.ScreenSaver`, `org.gnome.ScreenSaver`, logind `Lock` and
`Unlock`, `LockedHint`. Logind's `LockedHint` is the portable candidate
(GNOME is reported to set it); confirm it.

## Phase 8: screenshots and failure paths

1. **Screenshot:** `python3 -I edge_device.py screenshot ~/edge-test/shot.png`.
   Look at the PNG; note the notification and the clipboard
   (`wl-paste --list-types`, from `wl-clipboard` if installed).
2. **Unplug while running:** the user unplugs the Edge with the kiosk up.
   Does Mutter revoke the lease ("the compositor revoked the lease; stopping
   cage", then a restart and "waiting for the compositor to offer DP-1"), or
   keep it with cage following the replug (as on Hyprland)? Then replug:
   the dashboard should come back either way.
3. **Suspend and resume:** ask first, then `systemctl suspend`; the user wakes
   the laptop and unlocks. NVIDIA and suspend have a history: record what
   the kiosk log, cage and the Edge do, and whether the dashboard comes back.
4. **Fallback:** with the kiosk in device mode, the user clears the parameter
   (NUL byte) and replugs. Expected within about 5 seconds of GNOME taking
   the Edge as a monitor: "the Edge is an ordinary monitor now (EDID
   override not active); stopping cage", a restart, "running the kiosk the
   old way", and the stock kiosk placed on the Edge. Ask whether it flashed,
   and count "Atomic commit failed" lines. Check touch afterwards.

## Phase 9: the boot side (look, do not change)

Write down what a lasting install would need here, changing nothing:

- GRUB: `/etc/default/grub` and `update-grub` (no grubby, no
  `/etc/kernel/cmdline` expected); whether the system boots through shim
  and GRUB with Secure Boot on.
- The initramfs: initramfs-tools has no `FILES=`; a hook in
  `/etc/initramfs-tools/hooks/` would copy the firmware file in. Whether it
  is needed depends on whether the Edge's GPU driver loads from the
  initramfs: `lsinitramfs /boot/initrd.img-$(uname -r) | grep -E 'nvidia|i915|xe|amdgpu'`.
  NVIDIA usually loads from the root disk, after the initramfs.
- If the override did not take on NVIDIA, say so here: on that GPU the boot
  side is moot.

## Cleanup

A reboot clears the live parameter, not the files. Do not use
`edge_setup.py uninstall` (its root half calls grubby and dracut). By hand:

1. Remove the drop-in, `systemctl --user daemon-reload`,
   `systemctl --user restart edge-kiosk.service`.
2. The user runs:

   ```bash
   printf '\0' | sudo tee /sys/module/drm/parameters/edid_firmware >/dev/null
   sudo rm -f /usr/lib/firmware/edid/xeneon-edge-nondesktop.bin /etc/udev/rules.d/71-xeneon-edge-touch.rules
   sudo udevadm control --reload
   ```

   and, if the debugfs override was used, resets it (Phase 3).
3. Remove anything set up for Phase 3b (an `environment.d` file), and tell
   the user a logout is needed for that to take effect.
4. `rm ~/edge-test/xeneon-edge-nondesktop.bin`
5. The user replugs the Edge: confirm it is an ordinary monitor with the
   dashboard again.

Edge Dash stays installed unless the user says otherwise.

## The report

Write `~/edge-test/REPORT-ubuntu-nvidia.md` in the same shape as
`REPORT-omarchy.md`, tell the user where it is, and send it to the desktop
session in full:

1. **Environment:** Ubuntu, kernel, GNOME and Mutter, NVIDIA driver
   (version, open or proprietary modules, `modeset`), the other GPU, which
   GPU and port drive the Edge, BIOS graphics mode, cage and wlroots,
   Secure Boot, the user's groups.
2. **One line per phase:** works, partly, or fails, with the log lines that
   show it (never EDID bytes or serials).
3. **NVIDIA:** exactly what the override did, with evidence, and what Phase
   3b found.
4. **GNOME:** lease offered or not, unplug behaviour, the lock signal to
   use, touch (does GNOME read it, and the grab experiment).
5. **The boot side** (Phase 9).
6. **Anything else**, and what is still in place.
