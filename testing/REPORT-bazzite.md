# Edge device mode on Bazzite (KDE): test report, round 1 (by hand)

Tested 2026-12-14 on the user's Dell Pro 16 Plus, following testing/HANDOFF-bazzite.md, with the desktop session coordinating. Nothing was installed with `edge_setup.py install`. Every system change was made by hand: the override file, `firmware_class.path`, `rpm-ostree kargs`, `rpm-ostree initramfs-etc` and the touch rule. The Edge's EDID, its serial numbers and KWin's output UUIDs are left out everywhere.

**Short version: device mode works on Bazzite, live and from boot, through `rpm-ostree`, with no surprises in the boot path.**
- **Kernel arguments:** `rpm-ostree kargs --append` takes both arguments in one call.
- **The EDID file at boot:** `rpm-ostree initramfs-etc --track` puts it into the initramfs. amdgpu loads from there and probes DP-1 before switch root. The two commands stack on one staged deployment; neither drops the other's change.
- **Where the file lives:** `/usr/lib/firmware` is read-only, so it goes under `/etc/firmware`, with `firmware_class.path=/etc/firmware`. That works live and from boot.
- **Packages:** cage 0.3.1 and gcc 16 are already in the Bazzite image, so nothing needs layering.
- **The only package gap:** Edge Dash's install.sh offers `rpm-ostree install uv && systemctl reboot` for uv, where `brew install uv` needs no reboot.
- **Behaviour:** lease, touch, lock, suspend and replug all behave as on Fedora KDE. The login screen (Plasma Login Manager) leaves the Edge black.
- **New:**
  - amdgpu logs three `dpcd_set_link_settings` errors on every hotplug of the Edge. They're harmless.
  - The round's two rpm-ostree reboots pushed out the user's previous-image rollback.

## 1. Environment

- **Machine:** Dell Pro 16 Plus PB16255, BIOS 1.9.3.
- **GPU:** AMD Krackan (Radeon 840M/860M), driver amdgpu, one card (card1: eDP-1, DP-1..6, HDMI-A-1). The Edge is on DP-1 every time. No NVIDIA.
- **System:**
  - Bazzite 45.20261207 (Kinoite), image `ostree-image-signed:docker://ghcr.io/ublue-os/bazzite:stable`. Plain `bazzite`, not `-deck` or `-gnome`.
  - Fedora 45. Kernel 7.3.6-ogc4.1.fc45, with CONFIG_DRM_LOAD_EDID_FIRMWARE=y.
- **Desktop:** Plasma 6.8.4 and KWin 6.8.4, KDE Wayland session.
- **Login screen:** Plasma Login Manager 6.8.4 (plasmalogin.service); SDDM is not installed.
- **Boot tooling:**
  - rpm-ostree 2026.3. Boots through ostree's own BLS entries; **no grubby**.
  - dracut and lsinitrd are present. The initramfs (`/usr/lib/modules/<kver>/initramfs.img`, 255 MB) is mode 0600, so `lsinitrd` needs sudo.
  - **amdgpu.ko, i915.ko and xe.ko are all in the initramfs**, so the EDID file has to be in there too.
- **Security:** SELinux Enforcing. Secure Boot disabled.
- `firmware_class.path` was empty and `/etc/firmware` did not exist.
- **Packages:**
  - In the image (not layered): cage 0.3.1 (`cage -v`; `--version` is rejected), wlroots 0.20.2, gcc 16.2.1, Mesa 26.3.1, gdbus, kscreen-doctor, kwriteconfig6, distrobox.
  - Missing: toolbox, uv. Homebrew is present.
- The user is in `wheel`, not `input`.
- **Repositories:** edgedash-device main at a491d62. Edge Dash test/device-mode-round at a8d17f2.

## 2. Step by step, with timings

### 0. Up to date, inventory

- `ujust update`: "No changes in" the image; brew and flatpak had nothing to update. With nothing staged, the reboot was skipped (agreed with the desktop session). `rpm-ostree upgrade --check`: no updates.
- Deployments at the start: 45.20261207 booted, 45.20261125 as the rollback. No layered packages, no initramfs-etc.
- No stop condition: EDID firmware support is `y`, AMD not NVIDIA, and the image is the KDE desktop one.

### 1. This repository and Edge Dash (window mode)

- unittest: 90 tests, OK, 1 skipped ("no PySide6": the host has no system PySide6).
- **Dry run #1** (exit 1, before Edge Dash):
  ```
  The EDID override is set up with grubby and dracut (Fedora) or with Limine and mkinitcpio (Omarchy), and neither was found.
  Edge Dash's edge-kiosk.service was not found; install Edge Dash first.
  ```
  It found no boot side, and offered no package command (cage and gcc are already there), so there was no wrong `dnf install` to catch.
- **Plugging the Edge in** brought up KDE's new-display popup (the user chose "make no changes"). On later replugs it didn't appear again.
- **Edge Dash install.sh, first run:** stopped at `!!  'uv' not found. rpm-ostree install uv && systemctl reboot` (see 3.1). `brew install uv` gave uv 0.13.15 with no reboot.
- **Second run:** exit 0. No packages asked for, so **step 1 needed no reboot at all.**
  - uv fetched CPython 3.13.18 itself into ~/.local/share/uv/python. The host's python3 is 3.15.2. The download wasn't refused, unlike Fedora's own uv.
  - "no recent PySide6 on the system, installing one for the kiosk (about 700 MB)": PyPI PySide6 6.12.1 in `.venv-kiosk`.
  - Window rule step:
    ```
    KWin rule written for app id 'edge-dashboard' (1 rule(s) total)
    KWin reloaded
    touchscreen bound to the Edge (DP-1)
    scale: the Edge is at 100 % already
    ```
  - Kiosk: "kiosk: placed on DP-1 2560x720". The dashboard fills the Edge, and the heartbeat strip shows its clock and connection dot.
- **Touch (window mode):**
  - Taps reach the Edge, not the laptop. System Settings > Touchscreen shows the Edge as the target.
  - `window-rule.sh` run again: "touchscreen: already bound to the Edge (DP-1)".
  - kcminputrc: `[Libinput][10176][2137][wch.cn TouchScreen]` with one key, `OutputUuid=<uuid>`. It matches DP-1's UUID in kscreen-doctor.
  - After a logout and login, touch still reaches the Edge.
- **Scale "set" path, the first time on real KDE:**
  - The user set DP-1 to 125 % in System Settings (kscreen-doctor: Scale 1.25).
  - `window-rule.sh`: "scale: the Edge set from 1.25 to 100 %", and kscreen-doctor shows Scale 1. Run again: "scale: the Edge is at 100 % already". The dashboard fills the Edge.
  - The first of those runs also said "touchscreen bound" rather than "already bound"; see 3.3.
- **Touch through display changes:** KWin's `outputName` stayed "DP-1" through a 125 % apply, a 100 % apply and a replug, and taps landed where touched, at both ends, after each.
- **Dry run #2** (exit 1): only the boot-side line. Edge Dash, cage and gcc are all found.

### 2. Shim and helpers

- `gcc -shared -fPIC -O2 -Wall ... lease_shim.c -ldl`: clean, no warnings.
- `edge_hw.py find`: DP-1, card1, amdgpu, edge true, nondesktop false, model XENEON EDGE.
- `edge_hw.py touch`: one device, "wch.cn TouchScreen", 10176/2137.

### 3. The override, live

- `edge_hw.py make DP-1 ~/edge-test/xeneon-edge-nondesktop.bin` (384 bytes); `check` ok.
- The user ran the `install -D`, `firmware_class.path` and `edid_firmware` lines with no errors. Then an unplug, a 5 s wait and a plug in.
- `edge_hw.py find`: DP-1 nondesktop **true**, active_override DP-1. kscreen-doctor lists only eDP-1.
- The kernel prints no line for a successful EDID load. On the plug, amdgpu logged three `*ERROR* dpcd_set_link_settings ... core_link_write_dpcd failed` lines (DOWNSPREAD_CTRL, LANE_COUNT_SET, LINK_BW_SET); see 3.2.
- Labels: `/etc/firmware` is `etc_t`. The file is `system_u:object_r:cpucontrol_conf_t:s0`, the policy's own label for /etc/firmware/*. See 3.4.
- `ausearch -m avc -ts recent`: nothing Edge-related. Only xdm_t denials on brew at login (section 4).
- With nothing drawing on it, the Edge went to standby and its touch controller left USB a few seconds later. It came back on the next modeset, as on Omarchy and Ubuntu.

### 4. Device mode, live

- `EDGE_CONNECTOR=DP-1 edge_device.py check`: "offered for leasing: ['DP-1 (0000:c5:00.0)']", then "leased through /dev/dri/card1: 1 CRTC, 1 connector".
- **Kiosk on the lease** (drop-in written the installer's way, restart at 19:56:11.9):
  - "leased DP-1 through /dev/dri/card1".
  - cage modeset 2560x720@60.266. "kiosk: placed on DP-1 2560x720" at 19:56:12, under 1 s.
  - Only the harmless lines in the log. No dpcd errors on the lease modeset. No AVCs.
  - The touch controller was back on USB 1.2 s after the modeset.
- **Before the touch rule:**
  - cage got Permission denied on the touchscreen.
  - Touches on the Edge acted on the laptop screen, because KWin had emptied `outputName` once DP-1 left the desktop. That's expected, and the rule fixes it.
- **Touch rule:**
  - Installed (`udev_rules_t`). event16 got `user:tyler:rw`; the mouse-emulation node got none.
  - After a kiosk restart, cage opened the touchscreen and was refused every other device. It logged, at INFO, "Input device wch.cn TouchScreen cannot be mapped to an output device".
  - Taps and swipes work, both ends included, and **nothing reaches the laptop screen**.
- **Lock** (lock-watch by hand):
  - The watcher logged "watching the screen locker (org.freedesktop.ScreenSaver)" and "watching for suspends (logind's PrepareForSleep)".
  - Meta+L: "screen locked or blanked: kiosk stopped", then "switched DP-1 off", and the Edge went dark.
  - Unlock: "unlocked: kiosk started". Leased and placed within 1 s.
- **Replug** (unplug at 19:59:28):
  - "the compositor revoked the lease; stopping cage". The unit exited 1, restarted and logged "waiting for the compositor to offer DP-1 for leasing".
  - Plug: USB was back at 19:59:37, the dpcd errors repeated at :39, leased at :40, placed at :41. About 4 s from plug to dashboard.

### 5. From boot, through rpm-ostree (the main question)

Commands (user, with sudo), timed:

| Command | Time | Output |
|---|---|---|
| `rpm-ostree kargs --append=firmware_class.path=/etc/firmware --append=drm.edid_firmware=DP-1:edid/xeneon-edge-nondesktop.bin` | 13.8 s | Staging deployment... done |
| `rpm-ostree initramfs-etc --track=/etc/firmware/edid/xeneon-edge-nondesktop.bin` | 20.0 s | Checking out tree fc161b7... Writing OSTree commit... Staging deployment... done |

- **Before the reboot:**
  - One staged deployment, with `InitramfsEtc: /etc/firmware/edid/xeneon-edge-nondesktop.bin`.
  - `rpm-ostree kargs` (pending) has both arguments.
  - The second command built on the first's staged deployment. **Nothing was lost.**
  - initramfs-etc doesn't rebuild the initramfs. It adds the file as an overlay to a new commit (bec10d9 on base fc161b7).
- **Reboot (about 20:02):**
  - At shutdown the Edge went black before the laptop's screen.
  - It stayed black through boot and **through the login screen**, until login.
- **After login:**
  - `/proc/cmdline` has both arguments, and the booted deployment shows InitramfsEtc.
  - `edge_hw.py find`: DP-1 nondesktop true, active_override DP-1.
  - The kernel loaded the EDID from the initramfs:

    | Time | Kernel log |
    |---|---|
    | 3.385 s | amdgpu Display Core init |
    | 3.657 s | DP-1 PSR line |
    | 3.683 s | `[drm] Initialized amdgpu` |
    | 3.732 s | `Switching root.` |

    So amdgpu probed DP-1 **inside the initramfs**, and the overlay copy is what applied.
  - No dpcd errors at boot.
  - Boot AVCs: none Edge-related. There were init_t netlink getattr, tuned_t chcon mac_admin twice, and xdm_t on brew.
  - Kiosk: leased at 20:02:59, placed at 20:03:00, **with no replug**. The user: the dashboard was up within 5 s of signing in.
  - Touch works, with nothing on the laptop. The kcminputrc binding is unchanged through device mode (compared by hash).
  - Lock and unlock: as in step 4.
  - **Suspend (s2idle) and wake:**
    - "suspending: kiosk stopped", then "switched DP-1 off".
    - After the resume, KDE's lock screen was up, and the watcher started the kiosk at the unlock ("unlocked: kiosk started").
    - The user: the dashboard was back 2 to 3 s after waking.
- `rpm-ostree upgrade --check`: no updates available. **The test that an image update keeps the kargs and the tracked file was not possible.** It's left for round 2.

### 6. Shim without gcc on the host

Skipped: gcc is in Bazzite's image, so there was nothing to save. It would matter on plain Kinoite or Aurora, which may have neither cage nor gcc.

### 7. Undo

- Drop-in removed, `daemon-reload`.
- The user ran these (with sudo):
  ```
  rpm-ostree kargs --delete=firmware_class.path=/etc/firmware --delete=drm.edid_firmware=DP-1:edid/xeneon-edge-nondesktop.bin
  rpm-ostree initramfs-etc --untrack=/etc/firmware/edid/xeneon-edge-nondesktop.bin
  rm /etc/firmware/edid/xeneon-edge-nondesktop.bin /etc/udev/rules.d/71-xeneon-edge-touch.rules
  rmdir /etc/firmware/edid /etc/firmware
  udevadm control --reload
  ```
  - `kargs --delete` printed "Checking out tree fc161b7... Writing OSTree commit... Staging deployment... Pruned images: 0 (layers: 102) Freed: 3.4 GB".
  - `--untrack` printed "Staging deployment... Freed: 120.0 kB".
  - The staged deployment is the plain base commit fc161b7, with no InitramfsEtc and clean kargs.
- **After the reboot (about 20:09):**
  - `/proc/cmdline` is clean, and the booted deployment tracks no files.
  - The Edge is an ordinary monitor (nondesktop false, no active override). "kiosk: placed on DP-1 2560x720". The user: the dashboard fills the Edge edge to edge. Touch works and takes the focus, as expected in window mode.
- **Login check (before anything else ran):**
  - The touch node had moved to event7, and `outputName` was **""**.
  - Taps at both ends still landed on the Edge.
  - The kcminputrc hash was unchanged, and its OutputUuid matches DP-1.
  - `window-rule.sh` once: "touchscreen bound to the Edge (DP-1)", "scale: the Edge is at 100 % already". After it, `outputName` is "DP-1".
- `~/edge-test/xeneon-edge-nondesktop.bin` deleted.

## 3. Findings

### 3.1 Edge Dash install.sh offers rpm-ostree for uv (Edge Dash)

`pkg_hint` sends every ostree system to `rpm-ostree install ... && systemctl reboot`. For uv, Bazzite, Aurora and Bluefin all ship Homebrew, and `brew install uv` installs it with no reboot. Brew's uv also downloads Python 3.13 itself, which Fedora's packaged uv refuses. Suggest: on an ostree system with `brew` on PATH, offer `brew install uv`.

### 3.2 dpcd_set_link_settings errors on hotplug (amdgpu, new)

```
amdgpu 0000:c5:00.0: [drm] *ERROR* dpcd_set_link_settings:1123: core_link_write_dpcd (DP_DOWNSPREAD_CTRL) failed
... :1128: ... (DP_LANE_COUNT_SET) failed
... :1156: ... (DP_LINK_BW_SET) failed
```
- When they appear: on every hotplug of the Edge, 1 to 2 s after the plug-in. That includes the plug-ins at 19:40 and 19:51, when the Edge was an ordinary monitor and no override existed, so the override is not the cause.
- When they don't: on lease modesets, at boot, or on suspend and resume.
- No earlier round had them, including CachyOS KDE on Intel. Nothing visible came of them, and the Edge always lit up.

### 3.3 KWin's outputName reads empty after login, but the binding holds

- After a login (and after the Edge leaves the desktop), KWin's `org.kde.KWin.InputDevice.outputName` for the touchscreen reads "".
- KWin still maps touch from kcminputrc's `OutputUuid`: taps land on the Edge before anything rebinds it.
- **Ruled out:** display-config applies (125 % and 100 %) and window-mode replugs don't empty it.
- So `window-rule.sh`'s "touchscreen bound" after a login is a harmless rebind. It does mean the script can't tell "unbound" from "bound through kcminputrc". A user who bound the Edge's touchscreen to another output on purpose would have it overwritten after a login.
- KWin's D-Bus device exposes no other property for the saved binding (introspected). Comparing against the kcminputrc group's `OutputUuid` would avoid the overwrite.
- **Fixed during the round** in Edge Dash dc55d3f (fix/touch-mapping, test/device-mode-round 38c36b2): with `outputName` empty, `window-rule.sh` reads `OutputUuid` and finds its connector among the `kscreen-doctor -o` outputs. It leaves a binding to another screen alone, and sets the Edge again when the binding names it. Verified here:
  - With `outputName` "DP-1": "touchscreen: already bound to the Edge (DP-1)".
  - After a logout and login (`outputName` "", kcminputrc hash unchanged): "touchscreen: already bound to the Edge (DP-1)", where the old script said "touchscreen bound". Afterwards `outputName` is "DP-1", the hash is unchanged, and taps at both ends land on the Edge.
  - The lookup by hand gives DP-1. `kscreen-doctor -o` lists only connected outputs here.
  - The branch for another screen was tested with stubs only.

### 3.4 SELinux and /etc/firmware

- The file under /etc/firmware gets the policy's `cpucontrol_conf_t` label (the microcode path), and no relabel is needed.
- The live load works today only because Fedora 45's policy doesn't define `system/firmware_load` (the boot log says "Permission firmware_load in class system not defined in policy"), and unknown permissions are allowed.
- **If a later policy defines it, loads from `cpucontrol_conf_t` could be denied.**
- The first load at boot comes from the initramfs, before the policy is loaded, so it isn't affected. Every probe after boot reads /etc/firmware/edid under the policy, so **replugs after boot** would be.

### 3.5 The round cost the previous-image rollback (rpm-ostree)

- ostree keeps the booted deployment and one rollback, and each rpm-ostree change pushes the oldest entry out. The step 5 reboot left [step 5 deployment, plain 45.20261207], so **the previous image, 45.20261125, is gone**. Its 102 layers were pruned by the undo's `kargs --delete` (3.4 GB freed).
- After the undo reboot, the only rollback is the step 5 deployment. Its boot entry still has both kargs and the tracked initramfs copy, so booting it gives device mode at first probe. But it has no /etc/firmware file:
  - each deployment has its own /etc;
  - the step 5 deployment was the booted one during the undo, so its /etc is the one the user's `rm` changed;
  - the staged deployment's /etc was merged from it at shutdown.

  So replugs after booting the rollback would find no file.
- **For the installer:** say that an install and an uninstall each cost a deployment, and suggest `sudo ostree admin pin <index>` beforehand to keep a known-good one. The two install commands already stack onto one staging.

### 3.6 Commands that worked (for the installer's rpm-ostree path)

Install (root):
```
install -D -m 0644 <override> /etc/firmware/edid/xeneon-edge-nondesktop.bin
rpm-ostree kargs --append=firmware_class.path=/etc/firmware --append=drm.edid_firmware=<CONNECTOR>:edid/xeneon-edge-nondesktop.bin
rpm-ostree initramfs-etc --track=/etc/firmware/edid/xeneon-edge-nondesktop.bin
install -m 0644 71-xeneon-edge-touch.rules /etc/udev/rules.d/71-xeneon-edge-touch.rules
udevadm control --reload && udevadm trigger --subsystem-match=input --action=change
systemctl reboot
```
Live, without a reboot (optional, as in step 3):
```
printf '%s' /etc/firmware > /sys/module/firmware_class/parameters/path
printf '%s' '<CONNECTOR>:edid/xeneon-edge-nondesktop.bin' > /sys/module/drm/parameters/edid_firmware
```
then a replug.

Uninstall (root):
```
rpm-ostree kargs --delete=firmware_class.path=/etc/firmware --delete=drm.edid_firmware=<CONNECTOR>:edid/xeneon-edge-nondesktop.bin
rpm-ostree initramfs-etc --untrack=/etc/firmware/edid/xeneon-edge-nondesktop.bin
rm /etc/firmware/edid/xeneon-edge-nondesktop.bin /etc/udev/rules.d/71-xeneon-edge-touch.rules
rmdir /etc/firmware/edid /etc/firmware      # only if the installer created /etc/firmware
udevadm control --reload
systemctl reboot
```
Checks:
- `rpm-ostree status -v` shows `InitramfsEtc:` under the staged deployment.
- `rpm-ostree kargs` shows the pending kargs.
- After the boot, `/proc/cmdline` and the `InitramfsEtc` of the booted deployment.
- Reading the initramfs (`lsinitrd`) needs root.

Detection: `/run/ostree-booted` exists, and there's no grubby. `rpm-ostree kargs` and `initramfs-etc` both work through polkit for wheel too, but the round used sudo.

### 3.7 rpm-ostree details for the backend (asked after the round, read only)

- **kargs options** in rpm-ostree 2026.3:
  - `--append-if-missing=KEY=VALUE` and `--delete-if-present=KEY=VALUE`. The help says the first checks only the KEY. So when `drm.edid_firmware` already names another connector, it would do nothing: a move to another port needs `--replace=KEY=VALUE=NEWVALUE`, or a delete and an append. Untested.
  - Also `--replace`, `--deploy-index`, `--import-proc-cmdline`, `--unchanged-exit-77` and `--reboot`.
  - There is no `--dry-run`.
- **initramfs-etc options:** `--track`, `--untrack`, `--untrack-all`, `--force-sync` ("Deploy a new tree with the latest tracked /etc files"), `--unchanged-exit-77` and `--reboot`. A changed override file needs `--force-sync`, since the tracked copy is taken when a deployment is made.
- **`rpm-ostree initramfs-etc` with no arguments**, as the user, prints "No tracked files." and exits 0. Its output with files tracked wasn't seen.
- **`rpm-ostree status --json`:**
  - Each deployment has `booted`, `staged` and `pinned`.
  - The tracked files are under `initramfs-etc`, a list of paths. The key is missing entirely when nothing is tracked.
  - After the undo: booted `(True, False, False, None)`, and the rollback `(False, False, False, ['/etc/firmware/edid/xeneon-edge-nondesktop.bin'])`.
  - Kernel arguments are not in it; `rpm-ostree kargs` prints them.
- **dnf on Bazzite:**
  - `/usr/bin/dnf` (dnf5 5.4.9.0), `dnf5` and `pkexec` all exist.
  - `/usr/bin/dnf` is a Bazzite wrapper. For `install`, `in`, `remove` or `rm` it prints "ERROR: Fedora Atomic images utilize rpm-ostree instead (and is discouraged to use).", opens Bazzite's software docs in the browser, and exits 1. It passes those through only inside a container or with a usroverlay.
  - So `command -v dnf` succeeds, and a `dnf install` offer would fail. The installer has to check `/run/ostree-booted` before it looks for dnf, and offer `rpm-ostree install ...` with a reboot instead.

## 4. Smaller observations

- **Bazzite oddity:** at every login, Plasma Login Manager's `wayland-session` (xdm_t) is denied `execute`/`getattr` on /var/home/linuxbrew/.linuxbrew/Homebrew/bin/brew (home_root_t). That's the profile's brew shellenv. Not ours.
- KDE's new-display popup came up on the first plug of the Edge only.
- The touch controller drops off USB and comes back around every kiosk start and stop, and whenever the Edge has no picture. It returns 1 to 2 s after a modeset.
- The kernel's USB log prints the Edge's and the touch controller's USB serials in plain text. They're left out here.
- `kscreen-doctor -o | grep -A12 DP-1` also matches eDP-1, and kscreen-doctor prints each output's UUID, the same value as kcminputrc's OutputUuid.
- The test handoff's "82 tests" is stale: 90 now.

## 5. What is still in place

- Edge Dash (test/device-mode-round, 38c36b2 after the follow-up in 3.3), installed in window mode, with its KWin rule and the kcminputrc touch binding to the Edge.
- uv 0.13.15 from Homebrew, and uv's CPython 3.13.18.
- cage and gcc: part of the image, nothing layered.
- `lease_shim.so` built in the edgedash-device clone (untracked).
- The rollback deployment is the step 5 one, with the override kargs and the tracked file; see 3.5.
- ~/edge-test: notes.md, step0-inventory.txt, the dry runs, lock-watch logs, introspect-event16.txt (deviceGroupId masked), touchprop.sh, this report. No EDID file.
