#!/bin/bash
# Root half of the Edge device setup. edge_setup.py runs it; see README.md.
#   sudo bash root-setup.sh install CONNECTOR   make the Edge on CONNECTOR a device, now and at every boot
#   sudo bash root-setup.sh uninstall           undo all of it; the Edge is an ordinary monitor again now
#   sudo bash root-setup.sh status              show what is in place
#   sudo bash root-setup.sh touch-install       only the touch udev rule (GNOME, which
#   sudo bash root-setup.sh touch-uninstall     keeps the Edge out of the desktop itself)
#   sudo bash root-setup.sh touch-status
#
# A boot service puts the EDID override in place before any login: it points
# the kernel at the override file (firmware_class.path, drm.edid_firmware) and
# has the GPU driver read the Edge's EDID again (edge_hw.py apply;
# testing/REPORT-bazzite-probe.md). Nothing goes on the kernel command line
# or into the initramfs, so it is the same with any boot loader, and on
# image-based systems such as Bazzite.
#
# Older versions put the override on the kernel command line, through grubby
# and dracut (Fedora) or Limine and mkinitcpio (Omarchy, CachyOS). install
# and uninstall remove what those left.
set -euo pipefail

HERE="$(dirname "$(readlink -f "$0")")"
NAME=xeneon-edge-nondesktop.bin
# The service's own copy of edge_hw.py, which root owns, unlike the one in
# your home folder.
LIB=/usr/local/lib/xeneon-edge
SERVICE=xeneon-edge-device.service
UNIT=/etc/systemd/system/$SERVICE
FW_DIR=/etc/firmware
FW=$FW_DIR/edid/$NAME
STATE_DIR=/var/lib/xeneon-edge
UDEV_RULE=/etc/udev/rules.d/71-xeneon-edge-touch.rules
HOTPLUG_RULE=/etc/udev/rules.d/72-xeneon-edge-hotplug.rules
HW=(python3 -I "$HERE/edge_hw.py")
# What older versions made.
OLD_FW=/usr/lib/firmware/edid/$NAME
DRACUT_CONF=/etc/dracut.conf.d/90-xeneon-edge-edid.conf
MKINITCPIO_CONF=/etc/mkinitcpio.conf.d/90-xeneon-edge-edid.conf
LIMINE_CONF=/etc/limine-entry-tool.d/90-xeneon-edge.conf
KVER="$(uname -r)"

[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }

# The connector's GPU driver (amdgpu, i915, xe), for the status report.
driver_of() {
    local dir card
    [ -n "$1" ] || return 0
    for dir in /sys/class/drm/card*-"$1"; do
        [ -e "$dir" ] || continue
        card="${dir##*/}"
        basename "$(readlink -f "/sys/class/drm/${card%%-*}/device/driver")"
        return 0
    done
}

# A directory install made, once uninstall has emptied it. Not one a package
# owns (mkinitcpio's conf.d, dracut's): the package manager keeps track of
# those.
remove_empty_dir() {
    local dir="$1"
    if [ ! -d "$dir" ] || [ -n "$(ls -A "$dir")" ]; then return 0; fi
    if command -v pacman >/dev/null && pacman -Qqo "$dir" >/dev/null 2>&1; then return 0; fi
    if command -v rpm >/dev/null && rpm -qf "$dir" >/dev/null 2>&1; then return 0; fi
    rmdir "$dir"
}

# SELinux labels from the policy (Fedora, Bazzite), as for files a package
# puts there.
restore_labels() {
    if command -v selinuxenabled >/dev/null && selinuxenabled; then
        restorecon -R "$@"
    fi
}

unit_text() {
    cat <<EOF
# Written by edgedash-device's root-setup.sh, and removed by its uninstall.
[Unit]
Description=Xeneon Edge as a device: its EDID override, in place before any login
Documentation=https://github.com/rtylerdavis/edgedash-device
# The login screen and autologins wait for systemd-user-sessions.service, so
# the desktop finds the Edge non-desktop from its start.
Before=systemd-user-sessions.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/bin/python3 -I $LIB/edge_hw.py apply

[Install]
WantedBy=multi-user.target
EOF
}

# -- what older versions left ----------------------------------------------------------

# Every copy of the old kernel argument, whichever connector it names.
old_args() {
    {
        if command -v grubby >/dev/null; then grubby --info=ALL 2>/dev/null || true; fi
        cat /etc/kernel/cmdline /etc/default/grub 2>/dev/null || true
    } | grep -oE "drm\.edid_firmware=[A-Za-z0-9-]+:edid/$NAME" | sort -u || true
}

old_leftovers() {
    local f
    old_args
    for f in "$OLD_FW" "$DRACUT_CONF" "$MKINITCPIO_CONF" "$LIMINE_CONF"; do
        if [ -e "$f" ]; then echo "$f"; fi
    done
}

remove_old() {
    local a rebuild=""
    for a in $(old_args); do
        if command -v grubby >/dev/null; then grubby --update-kernel=ALL --remove-args="$a"; fi
        if [ -f /etc/kernel/cmdline ]; then sed -i "s| $a||; s|$a ||; s|$a||" /etc/kernel/cmdline; fi
        if [ -f /etc/default/grub ]; then sed -i "s| $a||" /etc/default/grub; fi
    done
    if [ -f "$DRACUT_CONF" ]; then
        rm -f "$DRACUT_CONF"
        rebuild=dracut
    fi
    if [ -f "$MKINITCPIO_CONF" ] || [ -f "$LIMINE_CONF" ]; then
        rm -f "$MKINITCPIO_CONF" "$LIMINE_CONF"
        remove_empty_dir "$(dirname "$LIMINE_CONF")"
        rebuild=limine
    fi
    if [ -f "$OLD_FW" ]; then
        rm -f "$OLD_FW"
        remove_empty_dir "$(dirname "$OLD_FW")"
    fi
    case "$rebuild" in
        dracut)
            echo "rebuilding the initramfs without the older version's file (dracut, may take a minute)"
            dracut -f --kver "$KVER" ;;
        limine)
            echo "rebuilding the boot entries and images without the older version's setup (limine-update, may take a minute)"
            limine-update ;;
    esac
}

remove_old_if_any() {
    if [ -n "$(old_leftovers)" ]; then
        echo "removing what an older version set up on the kernel command line:"
        old_leftovers | sed 's/^/  /'
        remove_old
    fi
}

# -- the commands ------------------------------------------------------------------

case "${1:-status}" in
    install)
        CONNECTOR="${2:-}"
        [[ "$CONNECTOR" =~ ^[A-Za-z]+(-[A-Za-z]+)*-[0-9]+$ ]] ||
            { echo "usage: $0 install CONNECTOR (such as DP-3)"; exit 2; }
        [ -e /sys/module/drm/parameters/edid_firmware ] ||
            { echo "this kernel cannot load an EDID override (built without CONFIG_DRM_LOAD_EDID_FIRMWARE)"; exit 1; }
        # Only a Xeneon Edge gets the override: checked here, and by the
        # service again at every boot.
        tmp="$(mktemp)"
        trap 'rm -f "$tmp"' EXIT
        "${HW[@]}" make "$CONNECTOR" "$tmp" ||
            { echo "refusing: no Xeneon Edge on $CONNECTOR"; exit 1; }
        install -D -m 0644 "$HERE/edge_hw.py" "$LIB/edge_hw.py"
        install -D -m 0644 "$tmp" "$FW"
        restore_labels "$FW_DIR"
        install -m 0644 "$HERE/71-xeneon-edge-touch.rules" "$UDEV_RULE"
        install -m 0644 "$HERE/72-xeneon-edge-hotplug.rules" "$HOTPLUG_RULE"
        udevadm control --reload
        # Now, not at the next boot.
        udevadm trigger --action=change --subsystem-match=input
        unit_text > "$UNIT"
        systemctl daemon-reload
        systemctl enable --quiet "$SERVICE"
        # The service runs before the desktop starts; here the desktop is
        # running, so it is told to look again (--live).
        python3 -I "$LIB/edge_hw.py" apply --live "$CONNECTOR" ||
            echo "the Edge did not switch over now (see above)"
        # Only to show it as started; the Edge is as it should be by now.
        systemctl start "$SERVICE" ||
            echo "the service did not start; see: journalctl -b -u $SERVICE"
        remove_old_if_any
        bash "$0" status ;;
    uninstall)
        if [ -f "$UNIT" ]; then systemctl disable --now --quiet "$SERVICE" || true; fi
        rm -f "$UNIT"
        systemctl daemon-reload
        # The Edge back into the desktop now.
        "${HW[@]}" clear --live || echo "replug the Edge, or reboot, to get it back as a monitor"
        rm -f "$FW" "$UDEV_RULE" "$HOTPLUG_RULE" "$STATE_DIR/connector" "$LIB/edge_hw.py"
        remove_empty_dir "$LIB"
        remove_empty_dir "$STATE_DIR"
        remove_empty_dir "$FW_DIR/edid"
        remove_empty_dir "$FW_DIR"
        udevadm control --reload
        udevadm trigger --action=change --subsystem-match=input
        remove_old_if_any
        bash "$0" status ;;
    status)
        # grep -q stops reading early; with pipefail that would read as "no".
        set +o pipefail
        CONNECTOR="$(cat "$STATE_DIR/connector" 2>/dev/null || true)"
        DRIVER="$(driver_of "$CONNECTOR")"
        if [ -f "$UNIT" ]; then
            SERVICE_STATE="$(systemctl is-enabled "$SERVICE" 2>/dev/null || true), $(systemctl is-active "$SERVICE" 2>/dev/null || true)"
        else
            SERVICE_STATE="not installed"
        fi
        if [ ! -f "$LIB/edge_hw.py" ]; then
            COPY=no
        elif cmp -s "$LIB/edge_hw.py" "$HERE/edge_hw.py"; then
            COPY="same as $HERE"
        else
            COPY="differs from $HERE (install again to update it)"
        fi
        echo "boot service:            $SERVICE_STATE"
        echo "service's edge_hw.py:    $COPY"
        echo "Edge last seen on:       ${CONNECTOR:-none}"
        if [ -n "$CONNECTOR" ]; then echo "GPU driver:              ${DRIVER:-unknown}"; fi
        echo "override file:           $([ -f "$FW" ] && echo "$FW" || echo no)"
        echo "firmware_class.path:     '$(cat /sys/module/firmware_class/parameters/path 2>/dev/null || true)'"
        echo "live parameter:          '$(cat /sys/module/drm/parameters/edid_firmware 2>/dev/null || true)'"
        echo "touch udev rule:         $([ -f "$UDEV_RULE" ] && echo yes || echo no)"
        echo "hotplug udev rule:       $([ -f "$HOTPLUG_RULE" ] && echo yes || echo no)"
        LEFT="$(old_leftovers | tr '\n' ' ')"
        echo "older versions' setup:   ${LEFT:-none}"
        RUNNING="$(grep -o 'drm\.edid_firmware=[^ ]*' /proc/cmdline | grep -F -- "edid/$NAME" | head -1 || true)"
        if [ -n "$RUNNING" ]; then
            echo "running kernel's command line has $RUNNING, until the next boot"
        fi
        if [ -f "$UNIT" ]; then
            echo "the service this boot:"
            journalctl -b -u "$SERVICE" -o cat --no-pager 2>/dev/null | tail -n 4 | sed 's/^/  /' || true
        fi ;;
    touch-install)
        install -m 0644 "$HERE/71-xeneon-edge-touch.rules" "$UDEV_RULE"
        udevadm control --reload
        # Now, not at the next boot: there is no reboot on this path.
        udevadm trigger --action=change --subsystem-match=input
        bash "$0" touch-status ;;
    touch-uninstall)
        rm -f "$UDEV_RULE"
        udevadm control --reload
        udevadm trigger --action=change --subsystem-match=input
        bash "$0" touch-status ;;
    touch-status)
        echo "touch udev rule:         $([ -f "$UDEV_RULE" ] && echo yes || echo no)" ;;
    *) echo "usage: $0 install CONNECTOR|uninstall|status|touch-install|touch-uninstall|touch-status"
       exit 2 ;;
esac
