"""Why device mode cannot work on a computer, or what is untried about it.

Each has a fixed id, and its text in English and German. `edge_setup.py check
--json` hands out both languages, so that a program which shows them, such as
a settings window, shows new ones without knowing them first. The installer
prints the English ones.
"""

#: id: (English, German). The {names} are filled in by whoever finds it.
TEXTS = {
    # These stop the install.
    "root": (
        "Run this as yourself, not with sudo; it asks for sudo when it needs it.",
        "Bitte ohne sudo starten; es fragt selbst nach sudo, wenn es das braucht."),
    "no-wayland": (
        "This needs a Wayland session: the Edge is leased from the compositor.",
        "Das braucht eine Wayland-Sitzung: Der Edge wird vom Compositor ausgeliehen."),
    "desktop-untried": (
        "Only KDE Plasma, Hyprland and GNOME have been tried so far.",
        "Bisher sind nur KDE Plasma, Hyprland und GNOME erprobt."),
    "kernel-no-override": (
        "This kernel cannot load an EDID override (it was built without "
        "CONFIG_DRM_LOAD_EDID_FIRMWARE).",
        "Dieser Kernel kann keine geänderte EDID laden (er wurde ohne "
        "CONFIG_DRM_LOAD_EDID_FIRMWARE gebaut)."),
    "no-systemd": (
        "The EDID override is put in place by a systemd service, and this system does "
        "not run systemd.",
        "Die geänderte EDID richtet ein systemd-Dienst ein, und dieses System läuft "
        "nicht mit systemd."),
    "gnome-too-old": (
        "GNOME {needed} or later is needed for its for-lease setting.",
        "Nötig ist GNOME {needed} oder neuer, wegen der Einstellung „for-lease“."),
    "missing-commands": (
        "Missing commands: {names}.",
        "Diese Befehle fehlen: {names}."),
    "no-edge-dash": (
        "Edge Dash's {unit} was not found; install Edge Dash first.",
        "{unit} von Edge Dash wurde nicht gefunden; bitte zuerst Edge Dash installieren."),
    "no-display": (
        "No Xeneon Edge among the connected displays (connected: none). Is it plugged in "
        "for picture?",
        "Kein Xeneon Edge unter den angeschlossenen Bildschirmen (angeschlossen: keine). "
        "Ist sein Bildkabel eingesteckt?"),
    "no-edge": (
        "No Xeneon Edge among the connected displays (connected: {shown}). Is it plugged "
        "in for picture?",
        "Kein Xeneon Edge unter den angeschlossenen Bildschirmen (angeschlossen: {shown}). "
        "Ist sein Bildkabel eingesteckt?"),
    "several-edges": (
        "More than one Xeneon Edge is connected; this handles one.",
        "Es ist mehr als ein Xeneon Edge angeschlossen; unterstützt wird nur einer."),
    "nvidia": (
        "The Edge hangs off an NVIDIA GPU; leasing from NVIDIA's driver has not been tried.",
        "Der Edge hängt an einer NVIDIA-Grafikkarte; das Ausleihen vom NVIDIA-Treiber ist "
        "noch nicht erprobt."),
    # These do not.
    "driver-untried": (
        "The Edge's GPU uses {driver}, which has not been tried.",
        "Die Grafikkarte, an der der Edge hängt, nutzt {driver}; das ist noch nicht erprobt."),
    "service-untried": (
        "The boot service that puts the EDID override in place has been tried with {tried} "
        "so far.",
        "Der Startdienst, der die geänderte EDID einrichtet, ist bisher erprobt mit: {tried}."),
}


class Reason:
    """One of TEXTS, with its {names} filled in. str() is the English text."""

    def __init__(self, key, **values):
        self.key, self.values = key, values
        self.english, self.german = (text.format(**values) for text in TEXTS[key])

    def __str__(self):
        return self.english

    def __repr__(self):
        return f"Reason({self.key!r}, {self.values!r})"

    def as_dict(self):
        return {"id": self.key, "text": {"en": self.english, "de": self.german}}
