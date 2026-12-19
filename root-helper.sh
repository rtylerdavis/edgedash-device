#!/bin/bash
# The root part for an install without a terminal. edge_setup.py --json starts
# it with pkexec, so the desktop's own password window asks, once, before
# anything changes. It then waits for what to do, one command per line:
#
#   packages MANAGER NAME...    add packages device mode needs, only those below
#   install CONNECTOR           these four are root-setup.sh's
#   uninstall
#   touch-install
#   touch-uninstall
#
# and nothing else. It prints "ready" at the start, and after each command its
# output, every line after ": ", and then "exit CODE". It ends when its input
# closes, so it never outlives the installer waiting for something to do.
#
# A command runs to its end even if the installer is gone by then: its output
# is kept until then, rather than written to a pipe nobody reads.
set -uo pipefail

HERE="$(dirname "$(readlink -f "$0")")"

refuse() {
    echo "refused: $*"
    return 2
}

# edge_setup.py's PACKAGES and INSTALL_COMMANDS, which tests/test_json.py
# holds this against. Not rpm-ostree: there packages arrive with a restart.
packages() {
    local manager="${1:-}" name
    shift || true
    [ $# -gt 0 ] || { refuse "no packages named"; return; }
    for name in "$@"; do
        case "$name" in
            cage|gcc|build-essential|glib2|libglib2.0-bin|python3-gobject|python3-gi|python-gobject) ;;
            *) refuse "package $name"; return ;;
        esac
    done
    case "$manager" in
        dnf) dnf install -y "$@" ;;
        apt)
            export DEBIAN_FRONTEND=noninteractive
            # On a new Ubuntu the package lists are often too old to install from.
            apt-get update || true
            apt-get install -y "$@" ;;
        pacman) pacman -S --needed --noconfirm "$@" ;;
        *) refuse "package manager $manager" ;;
    esac
}

perform() {
    case "$*" in
        uninstall|touch-install|touch-uninstall) bash "$HERE/root-setup.sh" "$1" ;;
        "install "*)
            if [ $# -eq 2 ] && [[ "$2" =~ ^[A-Za-z]+(-[A-Za-z]+)*-[0-9]+$ ]]; then
                bash "$HERE/root-setup.sh" install "$2"
            else
                refuse "$*"
            fi ;;
        "packages "*) packages "${@:2}" ;;
        *) refuse "$*" ;;
    esac
}

echo ready
while IFS= read -r line; do
    read -ra words <<< "$line"
    [ "${#words[@]}" -gt 0 ] || continue
    code=0
    output="$(perform "${words[@]}" 2>&1 </dev/null)" || code=$?
    if [ -n "$output" ]; then
        while IFS= read -r out; do printf ': %s\n' "$out"; done <<< "$output"
    fi
    echo "exit $code"
done
