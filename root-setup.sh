#!/bin/bash
# Root half of the Edge device setup. edge_setup.py runs it; see README.md.
#   sudo bash root-setup.sh install CONNECTOR   make the Edge on CONNECTOR non-desktop from boot on
#   sudo bash root-setup.sh uninstall           undo all of it (a reboot then finishes)
#   sudo bash root-setup.sh status [CONNECTOR]  show what is in place
#   sudo bash root-setup.sh touch-install       only the touch udev rule (GNOME, which
#   sudo bash root-setup.sh touch-uninstall     keeps the Edge out of the desktop itself)
#   sudo bash root-setup.sh touch-status
#
# The boot side comes in two kinds, chosen by the tools present:
#   fedora  grubby for the kernel argument, dracut for the initramfs
#   limine  Limine's entry tool for the argument, mkinitcpio for the initramfs,
#           both rebuilt by limine-update (Omarchy; testing/REPORT-omarchy.md section 3)
set -euo pipefail

HERE="$(dirname "$(readlink -f "$0")")"
NAME=xeneon-edge-nondesktop.bin
FW=/usr/lib/firmware/edid/$NAME
DRACUT_CONF=/etc/dracut.conf.d/90-xeneon-edge-edid.conf
MKINITCPIO_CONF=/etc/mkinitcpio.conf.d/90-xeneon-edge-edid.conf
LIMINE_CONF=/etc/limine-entry-tool.d/90-xeneon-edge.conf
UDEV_RULE=/etc/udev/rules.d/71-xeneon-edge-touch.rules
KVER="$(uname -r)"
INITRD=/boot/initramfs-$KVER.img
HW=(python3 -I "$HERE/edge_hw.py")

[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }

if command -v grubby >/dev/null && command -v dracut >/dev/null; then
    BOOT=fedora
elif command -v limine-update >/dev/null && command -v mkinitcpio >/dev/null; then
    BOOT=limine
else
    BOOT=none
fi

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

# A directory install made, once uninstall has emptied it. Not one a package
# owns (mkinitcpio's conf.d, dracut's): the package manager keeps track of
# those.
remove_empty_dir() {
    local dir="$1"
    [ -d "$dir" ] && [ -z "$(ls -A "$dir")" ] || return 0
    if command -v pacman >/dev/null && pacman -Qqo "$dir" >/dev/null 2>&1; then return 0; fi
    if command -v rpm >/dev/null && rpm -qf "$dir" >/dev/null 2>&1; then return 0; fi
    rmdir "$dir"
}

# -- fedora: grubby and dracut ---------------------------------------------------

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

fedora_install() {
    printf '# Xeneon Edge EDID override, see %s/README.md\ninstall_items+=" %s "\n' \
        "$HERE" "$FW" > "$DRACUT_CONF"
    remove_arg
    add_arg "$1"
    rebuild_initramfs
}

fedora_uninstall() {
    remove_arg
    rm -f "$DRACUT_CONF"
    rebuild_initramfs
}

fedora_status() {
    local arg="$1" connector="$2" driver="$3"
    has() { [ -n "$connector" ] && grep -qF -- "$arg" "$1" 2>/dev/null && echo yes || echo no; }
    echo "arguments on the system: $(all_args | tr '\n' ' ')"
    echo "in $INITRD: $(lsinitrd "$INITRD" 2>/dev/null | grep -qF "edid/$NAME" && echo yes || echo no)"
    if [ -n "$driver" ]; then
        echo "$driver in initramfs:  $(lsinitrd "$INITRD" 2>/dev/null | grep -q "/$driver.ko" && echo yes || echo no)"
    fi
    echo "default boot entry:      $(grubby --info=DEFAULT 2>/dev/null | grep -qF -- "$arg" && [ -n "$connector" ] && echo yes || echo no)"
    echo "/etc/kernel/cmdline:     $(has /etc/kernel/cmdline)"
    echo "/etc/default/grub:       $(has /etc/default/grub)"
}

# -- limine: Limine's entry tool and mkinitcpio ------------------------------------

# The kms hook loads the GPU driver inside the initramfs here too, so the
# file goes in through mkinitcpio's FILES. limine-update rebuilds every
# kernel's image (UKI) with it and writes the argument into Limine's entries.
limine_install() {
    mkdir -p "$(dirname "$MKINITCPIO_CONF")" "$(dirname "$LIMINE_CONF")"
    printf '# Xeneon Edge EDID override, see %s/README.md\nFILES+=(%s)\n' \
        "$HERE" "$FW" > "$MKINITCPIO_CONF"
    printf '# Xeneon Edge EDID override, see %s/README.md\nKERNEL_CMDLINE[default]+=" %s"\n' \
        "$HERE" "$1" > "$LIMINE_CONF"
    echo "rebuilding the boot entries and images (limine-update, takes a minute)"
    limine-update
}

limine_uninstall() {
    rm -f "$MKINITCPIO_CONF" "$LIMINE_CONF"
    remove_empty_dir "$(dirname "$LIMINE_CONF")"
    echo "rebuilding the boot entries and images (limine-update, takes a minute)"
    limine-update
}

limine_connector() {
    grep -oE "drm\.edid_firmware=[A-Za-z0-9-]+:" "$LIMINE_CONF" 2>/dev/null |
        head -1 | sed -E 's/^drm\.edid_firmware=([^:]+):$/\1/' || true
}

limine_status() {
    local arg="$1" conf uki tmp
    echo "Limine drop-in:          $([ -f "$LIMINE_CONF" ] && echo "$LIMINE_CONF" || echo no)"
    echo "mkinitcpio drop-in:      $([ -f "$MKINITCPIO_CONF" ] && echo "$MKINITCPIO_CONF" || echo no)"
    conf="$(find /boot -maxdepth 4 -name limine.conf 2>/dev/null | head -1)"
    echo "in ${conf:-limine.conf}: $([ -n "$conf" ] && grep -qF -- "$arg" "$conf" && echo yes || echo no)"
    if command -v objcopy >/dev/null; then
        for uki in /boot/EFI/Linux/*.efi; do
            [ -e "$uki" ] || continue
            tmp="$(mktemp)"
            objcopy -O binary --only-section=.initrd "$uki" "$tmp" 2>/dev/null || true
            echo "EDID in ${uki##*/}: $(lsinitcpio "$tmp" 2>/dev/null | grep -qF "edid/$NAME" && echo yes || echo no)"
            rm -f "$tmp"
        done
    fi
    # Without unified kernel images (ENABLE_UKI=no, as on CachyOS) the boot
    # entries name their initramfs images in limine.conf, as module_path
    # relative to the partition limine.conf is on; mkinitcpio's own
    # /boot/initramfs-*.img are not what Limine boots there. Snapshot
    # entries' older copies are left out.
    [ -n "$conf" ] || return 0
    local root label
    root="$(findmnt -n -o TARGET --target "$conf" 2>/dev/null || echo /boot)"
    limine_modules "$conf" | grep -vi history | sort -u |
        while IFS= read -r img; do
            # The kernel's folder and the file; the folder above is the
            # machine id, which needs no showing.
            label="${img%/*}"
            label="${label##*/}/${img##*/}"
            if [ ! -f "$root$img" ]; then
                echo "EDID in $label: missing file"
                continue
            fi
            echo "EDID in $label: $(lsinitcpio "$root$img" 2>/dev/null | grep -qF "edid/$NAME" && echo yes || echo no)"
        done
}

# module_path lines of a limine.conf, as paths on its partition:
# "module_path: boot():/abc/linux/initramfs" (Limine 8 and later) or
# "MODULE_PATH=boot:///abc/linux/initramfs" (older), without the "#<hash>"
# that ENABLE_VERIFICATION adds (CachyOS).
limine_modules() {
    grep -iE '^[[:space:]]*module_path[[:space:]]*[:=]' "$1" |
        sed -E 's/^[[:space:]]*[Mm][Oo][Dd][Uu][Ll][Ee]_[Pp][Aa][Tt][Hh][[:space:]]*[:=][[:space:]]*//; s#^boot\(\):##; s#^boot://##; s/#.*$//; s/[[:space:]]+$//'
}

# -- the commands ------------------------------------------------------------------

case "${1:-status}" in
    install)
        CONNECTOR="${2:-}"
        [[ "$CONNECTOR" =~ ^[A-Za-z]+(-[A-Za-z]+)*-[0-9]+$ ]] ||
            { echo "usage: $0 install CONNECTOR (such as DP-3)"; exit 2; }
        [ "$BOOT" != none ] ||
            { echo "neither grubby and dracut (Fedora) nor limine-update and mkinitcpio found"; exit 1; }
        # Built here from what the kernel shows on that connector, so nothing
        # but a Xeneon Edge can get the override.
        tmp="$(mktemp)"
        trap 'rm -f "$tmp"' EXIT
        "${HW[@]}" make "$CONNECTOR" "$tmp" ||
            { echo "refusing: no Xeneon Edge on $CONNECTOR"; exit 1; }
        install -D -m 0644 "$tmp" "$FW"
        install -m 0644 "$HERE/71-xeneon-edge-touch.rules" "$UDEV_RULE"
        udevadm control --reload
        "${BOOT}_install" "drm.edid_firmware=$CONNECTOR:edid/$NAME"
        # Live too, so replugging the Edge picks it up before the next boot.
        printf '%s' "$CONNECTOR:edid/$NAME" > /sys/module/drm/parameters/edid_firmware
        bash "$0" status "$CONNECTOR" ;;
    uninstall)
        [ "$BOOT" = none ] || "${BOOT}_uninstall"
        rm -f "$FW" "$UDEV_RULE"
        remove_empty_dir "$(dirname "$FW")"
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
            case "$BOOT" in
                fedora) CONNECTOR="$(all_args | head -1 | sed -E 's/^drm\.edid_firmware=([^:]+):.*/\1/')" ;;
                limine) CONNECTOR="$(limine_connector)" ;;
            esac
        fi
        ARG="drm.edid_firmware=$CONNECTOR:edid/$NAME"
        DRIVER="$(driver_of "$CONNECTOR")"
        echo "boot side:               $BOOT"
        echo "connector:               ${CONNECTOR:-none}"
        echo "GPU driver:              ${DRIVER:-unknown}"
        echo "firmware file:           $([ -f "$FW" ] && echo yes || echo no)"
        [ "$BOOT" = none ] || "${BOOT}_status" "$ARG" "$CONNECTOR" "$DRIVER"
        # After an uninstall no connector is known any more, but the running
        # kernel keeps the argument until the next boot.
        RUNNING="$(grep -o 'drm\.edid_firmware=[^ ]*' /proc/cmdline | grep -F -- "edid/$NAME" | head -1)"
        if [ -n "$CONNECTOR" ] && grep -qF -- "$ARG" /proc/cmdline; then
            RUNNING=yes
        elif [ -n "$RUNNING" ] && [ -z "$CONNECTOR" ]; then
            RUNNING="yes, until the next boot"
        elif [ -n "$RUNNING" ]; then
            RUNNING="for another connector: ${RUNNING#drm.edid_firmware=}"
        else
            RUNNING=no
        fi
        echo "running kernel has it:   $RUNNING"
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
