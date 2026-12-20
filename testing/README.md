# Testing

How device mode was tried on each setup, and what came of it. The reports
are the evidence behind the README's status table; the handoffs are the
instructions each test followed, written for a Claude Code session on the
test machine that reported back to the one developing this repository.

Edge serial numbers and machine ids are left out of all of them.

| Report | Setup | Handoff |
|---|---|---|
| [REPORT-omarchy.md](REPORT-omarchy.md) | Omarchy 4.6 (Arch), Hyprland 0.57, Intel xe: device mode by hand, before the installer did Hyprland | [HANDOFF-omarchy.md](HANDOFF-omarchy.md) |
| [REPORT-ubuntu-nvidia.md](REPORT-ubuntu-nvidia.md) | Ubuntu 26.04, GNOME 50, Intel i915 (NVIDIA hybrid laptop): by hand, and GNOME's for-lease setting (section 10) | [HANDOFF-ubuntu-nvidia.md](HANDOFF-ubuntu-nvidia.md) |
| [REPORT-gnome-install.md](REPORT-gnome-install.md) | The same Ubuntu laptop, with the installer's GNOME path | [HANDOFF-gnome.md](HANDOFF-gnome.md) |
| [REPORT-hyprland-install.md](REPORT-hyprland-install.md) | The same Omarchy laptop, with the installer's Limine path | [HANDOFF-hyprland.md](HANDOFF-hyprland.md) |
| [REPORT-cachyos-hyprland.md](REPORT-cachyos-hyprland.md) | CachyOS, Hyprland 0.57, Intel i915, Limine without UKIs | [HANDOFF-cachyos.md](HANDOFF-cachyos.md) |
| [REPORT-cachyos-kde.md](REPORT-cachyos-kde.md) | The same CachyOS laptop, KDE Plasma 6.8 | [HANDOFF-cachyos.md](HANDOFF-cachyos.md) |
| [REPORT-fedora-gnome.md](REPORT-fedora-gnome.md) | Fedora 45 Workstation, GNOME 51.2, Intel i915: the installer's GNOME path, and a move between USB-C ports | [HANDOFF-fedora-gnome.md](HANDOFF-fedora-gnome.md) |
| [REPORT-bazzite.md](REPORT-bazzite.md) | Bazzite 45, KDE Plasma 6.8.4, AMD amdgpu: device mode by hand, live and from boot through rpm-ostree kargs and initramfs-etc | [HANDOFF-bazzite.md](HANDOFF-bazzite.md) |
| [REPORT-bazzite-probe.md](REPORT-bazzite-probe.md) | The same Bazzite laptop: a boot service in place of the kernel arguments and the initramfs, and switching live with no replug | (sent as messages) |
| [REPORT-bazzite-2.md](REPORT-bazzite-2.md) | The same Bazzite laptop: the installer with the boot service, live install and uninstall, boots with and without the Edge, and a move between ports | [HANDOFF-bazzite-2.md](HANDOFF-bazzite-2.md) |
| [REPORT-omarchy-boot-service.md](REPORT-omarchy-boot-service.md) | The Omarchy laptop: the boot service on Hyprland and Intel xe, installed over the older Limine setup, and live install and uninstall under Hyprland | [HANDOFF-omarchy-boot-service.md](HANDOFF-omarchy-boot-service.md) |
| [REPORT-cachyos-boot-service.md](REPORT-cachyos-boot-service.md) | The CachyOS laptop: the boot service with KDE on Intel i915, installed over the older Limine setup (no unified kernel images), and sudo's password before the code window | [HANDOFF-cachyos-boot-service.md](HANDOFF-cachyos-boot-service.md) |
| [REPORT-fedora-desktop-boot-service.md](REPORT-fedora-desktop-boot-service.md) | The developer's own desktop, Fedora 45, KDE Plasma 6.8, AMD, in daily use since the first version: the boot service with Secure Boot on, installed over the older grubby and dracut setup | (none: developed and tested on the same machine) |
| [REPORT-fedora-hyprland.md](REPORT-fedora-hyprland.md) | The developer's desktop again, now with Hyprland 0.57 on AMD: three restarts with the boot service, and everyday use | (none: from the journal) |
| [REPORT-cachyos-desktop.md](REPORT-cachyos-desktop.md) | The developer's desktop after a fresh CachyOS install, Hyprland 0.57 on AMD, systemd-boot and Secure Boot: the first real `install --json` and `uninstall --json`, a restart, suspend, replug, and the code window hidden behind the dashboard (fixed) | (none: from the journal) |
| [REPORT-ubuntu-gnome-recheck.md](REPORT-ubuntu-gnome-recheck.md) | The Ubuntu laptop again, GNOME 50: the installer's GNOME path after the boot-service changes, a declined uninstall, and Edge Dash's touch and scale fixes | [HANDOFF-ubuntu-gnome-recheck.md](HANDOFF-ubuntu-gnome-recheck.md) |
| [REPORT-ubuntu-gnome-probe.md](REPORT-ubuntu-gnome-probe.md) | The Ubuntu laptop, GNOME 50: the probe's live try crashed GNOME, why, and the retest with the fix | (none: steps given in the session) |
