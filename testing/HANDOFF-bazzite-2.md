# Handoff: Bazzite (KDE), round 2, the installer with the boot service

For the Claude session on the Bazzite laptop from round 1
([REPORT-bazzite.md](REPORT-bazzite.md)) and the boot-service test
([REPORT-bazzite-probe.md](REPORT-bazzite-probe.md)).

The installer no longer puts the override on the kernel command line. A
root service, `xeneon-edge-device.service`, does it before any login: it
builds the override from the EDID on the Edge's connector, sets
`firmware_class.path` and `drm.edid_firmware` at run time, and forces the
connector `on`, then `detect`, as in the probe's Part B. Install and
uninstall do the same live, with `off` and a tagged change event first, as
in the probe's Part A, so neither needs a reboot. Nothing goes through
rpm-ostree, so no deployment is staged.

This round runs that installer for real: install, a reboot, the cases the
service has to handle, and uninstall. Read README.md first; its How it
works, What it changes and If something goes wrong sections are new.

## Rules

- The user runs `./edge_setup.py install` and `uninstall` in their own
  terminal: they show a code on the Edge to type, and ask for sudo. You
  run everything else, and `status`, which tells you the sudo command for
  its root part when it cannot ask. Other sudo lines: show the user the
  exact command, they run it, then you check.
- No EDID bytes, serial numbers or output UUIDs anywhere: messages, notes,
  the report.
- Run everything from a terminal inside the Plasma session, not over SSH.
- Before each reboot, save `rpm-ostree status` to the notes. It should not
  change in this round; say so if it does.
- If Bazzite stages an update you did not ask for, tell the desktop session
  before going on.
- Send the desktop session a short note after each numbered step, and
  report problems as you find them. If it cannot be reached, carry on and
  keep notes in ~/edge-test/notes.md.
- No changes to the repository. If something blocks you, ask the desktop
  session. If a step leaves the Edge or the laptop's screen in a state you
  cannot get out of, stop and ask; `./edge_setup.py uninstall` is the way
  back.

## 0. The branch, and a clean start (read only)

```bash
cd ~/Projects/edgedash-device
git fetch && git checkout boot-service && git pull
git log --oneline -1
```

Then confirm round 1 and the probe left nothing behind:

```bash
cat /proc/cmdline
rpm-ostree status
ls -la /etc/firmware /usr/local/lib/xeneon-edge /var/lib/xeneon-edge 2>&1
ls /etc/systemd/system/xeneon-edge-device.service /etc/udev/rules.d/ 2>&1
cat /sys/module/firmware_class/parameters/path /sys/module/drm/parameters/edid_firmware
ls ~/.config/systemd/user/edge-kiosk.service.d/ 2>&1
systemctl --user status edge-kiosk --no-pager | head -5
```

Expected: no arguments of ours, nothing in those places, both parameters
empty, no drop-in, and the kiosk running as an ordinary window on the Edge.

## 1. Dry run

```bash
./edge_setup.py install --dry-run
```

It shows the code on the Edge first. Record the whole output. Expect no
package offer (cage and gcc are in the image), no note about the boot
service being untried (KDE on amdgpu is where it was tried), no line about
an older version's setup, and a plan that names the override file, the
service and both udev rules.

## 2. Install, live

The user runs `./edge_setup.py install` and types the code. Ask them to
watch the Edge during the root part, and note the time they start it.

Record:
- the installer's whole output, including the root part's status block;
- what the Edge did, and for how long: it should go dark while the desktop
  lets go of it (about 3 s), then show the dashboard as a device once the
  installer restarts the kiosk, a few seconds later;
- the last line: "Done. The Edge is a device now, with the dashboard on
  it; no reboot needed."

Then check:

```bash
./edge_setup.py status
systemctl status xeneon-edge-device --no-pager
journalctl -b -u xeneon-edge-device -o short-precise --no-pager
journalctl --user -u edge-kiosk -b --since "-5min" --no-pager | tail -20
kscreen-doctor -o | grep -E '^Output'
ls -lZ /etc/firmware /etc/firmware/edid /usr/local/lib/xeneon-edge /var/lib/xeneon-edge
cat /var/lib/xeneon-edge/connector
ls -l /etc/systemd/system/multi-user.target.wants/xeneon-edge-device.service
sudo ausearch -m avc -ts recent | grep -v -e brew -e tuned
journalctl -k -b --since "-5min" --no-pager | grep -i -e edid -e dpcd
rpm-ostree status
```

Expect: the service enabled and active, its log saying the Edge is
non-desktop, kscreen-doctor listing only eDP-1, the kiosk leased and
placed. Then touch: taps and swipes land on the dashboard, nothing on the
laptop.

## 3. From boot

Reboot. The user notes what the Edge shows and for how long, from the
boot menu to the dashboard.

```bash
journalctl -b -u xeneon-edge-device -o short-monotonic --no-pager
journalctl -b -o short-monotonic --no-pager | grep -E 'Switching root|xeneon-edge|systemd-user-sessions|plasmalogin' | head
cat /proc/cmdline
```

Record the timing as in the probe's Part B table. The service no longer
sleeps, so it should take well under a second. Then the kiosk log, touch,
and AVCs since boot.

## 4. Replug and suspend

As in the probe: unplug the Edge for 5 s and plug it back, then suspend and
wake once. Record the kiosk's lease and placement times each way.

## 5. A boot without the Edge

Shut down, unplug the Edge, boot and log in. The service's log should say
the Edge is not plugged in and its override is set for the connector it
was last on. Then plug the Edge in: it should come up as a device with the
dashboard, with no second step. Record the time from plug to dashboard.

## 6. Optional: another port

Only if the laptop has a second port that carries video, and the user is
happy to move the cable. Plug the Edge into the other port and reboot. The
service should find it there: its log names the new connector,
`/var/lib/xeneon-edge/connector` changes, and the dashboard leases it there
(`status` notes that the drop-in still names the old one). Then move it
back and reboot once more.

## 7. Uninstall, live

The user runs `./edge_setup.py uninstall`, watching the Edge.

Record the output and what the Edge did: it should come back as an
ordinary monitor with the dashboard as a window on it, with no reboot. Last
line: "Removed. The Edge is an ordinary monitor again."

Then check that nothing is left:

```bash
./edge_setup.py status
ls -la /etc/firmware /usr/local/lib/xeneon-edge /var/lib/xeneon-edge 2>&1
ls /etc/systemd/system/xeneon-edge-device.service /etc/systemd/system/multi-user.target.wants/ /etc/udev/rules.d/ 2>&1
cat /sys/module/firmware_class/parameters/path /sys/module/drm/parameters/edid_firmware
kscreen-doctor -o | grep -E '^Output'
```

Reboot once more: the Edge stays an ordinary monitor, the service is gone,
and nothing failed (`systemctl --failed`).

## 8. Optional: an image update

If `rpm-ostree upgrade --check` shows an update, and the user wants it:
install again (step 2), then `rpm-ostree upgrade`, reboot, and check the
service ran as in step 3. The setup lives in `/etc`, `/var` and
`/usr/local` (`/var/usrlocal`), which an update keeps. Uninstall again
afterwards if the user wants the laptop clean.

## 9. Report

Write `~/edge-test/REPORT-bazzite-2.md` in the shape of
REPORT-bazzite-probe.md:
- environment, briefly, and the branch's commit;
- each step, with timings, the installer's output, and what the user saw;
- the SELinux labels from step 2 and any denials;
- anything that surprised you, and what is still in place.

Send it to the desktop session in full.
