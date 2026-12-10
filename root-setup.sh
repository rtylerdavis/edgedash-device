#!/bin/bash
# Root half of the Edge device setup. edge_setup.py runs it; see README.md.
#   sudo bash root-setup.sh install CONNECTOR   make the Edge on CONNECTOR non-desktop from boot on
#   sudo bash root-setup.sh uninstall           undo all of it (a reboot then finishes)
#   sudo bash root-setup.sh status [CONNECTOR]  show what is in place
#   sudo bash root-setup.sh touch-install       only the touch udev rule (GNOME, which
#   sudo bash root-setup.sh touch-uninstall     keeps the Edge out of the desktop itself)
#   sudo bash root-setup.sh touch-status
set -euo pipefail

HERE="$(dirname "$(readlink -f "$0")")"
NAME=xeneon-edge-nondesktop.bin
FW=/usr/lib/firmware/edid/$NAME
DRACUT_CONF=/etc/dracut.conf.d/90-xeneon-edge-edid.conf
UDEV_RULE=/etc/udev/rules.d/71-xeneon-edge-touch.rules
KVER="$(uname -r)"
INITRD=/boot/initramfs-$KVER.img
HW=(python3 -I "$HERE/edge_hw.py")

[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }

# The connector's GPU driver (amdgpu, i915, xe), for the status report.
driver_of() {
    local dir card
    [ -n "$1" ] || return 0
    for dir in /sys/class/drm/card*-"$1"; do
        [ -e "$dir" ] || continue
        card="${dir##*/}"
        basename "$(readlink -f "/sys/class/drm/${card%%-*}/device/driver")"
        return
    done
}

# The GPU driver reads the EDID as soon as it loads, which on Fedora is
# inside the initramfs, so the file has to be in there and not only on the
# root disk.
rebuild_initramfs() {
    echo "rebuilding $INITRD (takes a minute)"
    dracut -f --kver "$KVER"
}

add_arg() {
    local arg="$1"
    grubby --update-kernel=ALL --args="$arg"
    # New kernels take their command line from here, not from existing entries.
    if [ -f /etc/kernel/cmdline ] && ! grep -qF -- "$arg" /etc/kernel/cmdline; then
        sed -i "1s|\$| $arg|" /etc/kernel/cmdline
    fi
    if [ -f /etc/default/grub ] && ! grep -qF -- "$arg" /etc/default/grub; then
        sed -i "s|^GRUB_CMDLINE_LINUX=\"\(.*\)\"|GRUB_CMDLINE_LINUX=\"\1 $arg\"|" /etc/default/grub
    fi
}

# Every copy of the argument, whichever connector it names, so moving the
# Edge to another port does not leave the old one behind.
all_args() {
    { grubby --info=ALL 2>/dev/null; cat /etc/kernel/cmdline /etc/default/grub 2>/dev/null; } |
        grep -oE "drm\.edid_firmware=[A-Za-z0-9-]+:edid/$NAME" | sort -u || true
}

remove_arg() {
    local a
    for a in $(all_args); do
        grubby --update-kernel=ALL --remove-args="$a"
        [ -f /etc/kernel/cmdline ] && sed -i "s| $a||; s|$a ||; s|$a||" /etc/kernel/cmdline
        [ -f /etc/default/grub ] && sed -i "s| $a||" /etc/default/grub
    done
}

case "${1:-status}" in
    install)
        CONNECTOR="${2:-}"
        [[ "$CONNECTOR" =~ ^[A-Za-z]+(-[A-Za-z]+)*-[0-9]+$ ]] ||
            { echo "usage: $0 install CONNECTOR (such as DP-3)"; exit 2; }
        # Built here from what the kernel shows on that connector, so nothing
        # but a Xeneon Edge can get the override.
        tmp="$(mktemp)"
        trap 'rm -f "$tmp"' EXIT
        "${HW[@]}" make "$CONNECTOR" "$tmp" ||
            { echo "refusing: no Xeneon Edge on $CONNECTOR"; exit 1; }
        install -D -m 0644 "$tmp" "$FW"
        printf '# Xeneon Edge EDID override, see %s/README.md\ninstall_items+=" %s "\n' \
            "$HERE" "$FW" > "$DRACUT_CONF"
        install -m 0644 "$HERE/71-xeneon-edge-touch.rules" "$UDEV_RULE"
        udevadm control --reload
        remove_arg
        add_arg "drm.edid_firmware=$CONNECTOR:edid/$NAME"
        # Live too, so replugging the Edge picks it up before the next boot.
        printf '%s' "$CONNECTOR:edid/$NAME" > /sys/module/drm/parameters/edid_firmware
        rebuild_initramfs
        bash "$0" status "$CONNECTOR" ;;
    uninstall)
        remove_arg
        rm -f "$DRACUT_CONF"
        rebuild_initramfs
        rm -f "$FW" "$UDEV_RULE"
        udevadm control --reload
        # One NUL byte, not an empty string: a parameter in sysfs only changes
        # on a write, and printf '' writes nothing.
        printf '\0' > /sys/module/drm/parameters/edid_firmware
        echo "done; reboot (or replug the Edge) to get it back as a normal monitor"
        bash "$0" status ;;
    status)
        # grep -q stops reading early; with pipefail that would read as "no".
        set +o pipefail
        CONNECTOR="${2:-}"
        if [ -z "$CONNECTOR" ]; then
            CONNECTOR="$(all_args | head -1 | sed -E 's/^drm\.edid_firmware=([^:]+):.*/\1/')"
        fi
        ARG="drm.edid_firmware=$CONNECTOR:edid/$NAME"
        DRIVER="$(driver_of "$CONNECTOR")"
        has() { [ -n "$CONNECTOR" ] && grep -qF -- "$ARG" "$1" 2>/dev/null && echo yes || echo no; }
        echo "connector:               ${CONNECTOR:-none}"
        echo "GPU driver:              ${DRIVER:-unknown}"
        echo "arguments on the system: $(all_args | tr '\n' ' ')"
        echo "firmware file:           $([ -f "$FW" ] && echo yes || echo no)"
        echo "in $INITRD: $(lsinitrd "$INITRD" 2>/dev/null | grep -qF "edid/$NAME" && echo yes || echo no)"
        if [ -n "$DRIVER" ]; then
            echo "$DRIVER in initramfs:  $(lsinitrd "$INITRD" 2>/dev/null | grep -q "/$DRIVER.ko" && echo yes || echo no)"
        fi
        echo "default boot entry:      $(grubby --info=DEFAULT 2>/dev/null | grep -qF -- "$ARG" && [ -n "$CONNECTOR" ] && echo yes || echo no)"
        echo "/etc/kernel/cmdline:     $(has /etc/kernel/cmdline)"
        echo "/etc/default/grub:       $(has /etc/default/grub)"
        echo "running kernel has it:   $(has /proc/cmdline)"
        echo "live parameter:          '$(cat /sys/module/drm/parameters/edid_firmware)'"
        echo "touch udev rule:         $([ -f "$UDEV_RULE" ] && echo yes || echo no)" ;;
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
    *) echo "usage: $0 install CONNECTOR|uninstall|status [CONNECTOR]|touch-install|touch-uninstall|touch-status"
       exit 2 ;;
esac
