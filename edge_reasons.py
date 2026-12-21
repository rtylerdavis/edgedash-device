"""What the installer has to say to someone: why device mode cannot work on a
computer, what is untried about it, and how an install or uninstall goes.

Each has a fixed id, and its text in English and German. `edge_setup.py` with
--json hands out both languages, so that a program which shows them, such as
a settings window, shows new ones without knowing them first. In a terminal
the installer prints the English ones.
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
    # These do not.
    "nvidia": (
        "The Edge is connected to an NVIDIA graphics card. Device mode has worked there, but "
        "only one computer has tried it so far (KDE Plasma, driver 620 with NVIDIA's open "
        "kernel module).",
        "Der Edge hängt an einer NVIDIA-Grafikkarte. Der Gerätemodus hat dort funktioniert, "
        "erprobt ist das bisher aber erst auf einem Computer (KDE Plasma, Treiber 620 mit "
        "NVIDIAs offenem Kernelmodul)."),
    "driver-untried": (
        "The Edge's GPU uses {driver}, which has not been tried.",
        "Die Grafikkarte, an der der Edge hängt, nutzt {driver}; das ist noch nicht erprobt."),
    "service-untried": (
        "The boot service that puts the EDID override in place has been tried with {tried} "
        "so far.",
        "Der Startdienst, der die geänderte EDID einrichtet, ist bisher erprobt mit: {tried}."),

    # What is happening, or what someone has to do now.
    "password": (
        "The desktop now asks for your password, once, before anything changes.",
        "Der Desktop fragt jetzt einmal nach dem Passwort, bevor sich etwas ändert."),
    "packages": (
        "Adding packages that device mode needs: {names}. This can take a few minutes.",
        "Pakete, die der Gerätemodus braucht, werden installiert: {names}. Das kann ein "
        "paar Minuten dauern."),
    "code": (
        "A code now fills your Xeneon Edge ({connector}). Type it here and press Enter. If "
        "nothing appears here when you type, the code's own window has the keyboard: typing "
        "it there works too. If the code is on another screen, or on none, cancel.",
        "Der Xeneon Edge ({connector}) zeigt jetzt einen Code. Bitte hier eintippen und Enter "
        "drücken. Erscheint hier beim Tippen nichts, hat das Fenster mit dem Code die "
        "Tastatur: Dort eintippen geht genauso. Steht der Code auf einem anderen Bildschirm "
        "oder auf keinem, bitte abbrechen."),
    "wrong-code": (
        "That is not the code on the screen. Try again, or cancel.",
        "Das ist nicht der Code auf dem Bildschirm. Bitte noch einmal versuchen oder "
        "abbrechen."),
    "switching": (
        "Setting up the Edge as a device now. It may go dark for a moment.",
        "Der Edge wird jetzt als Gerät eingerichtet. Er kann dabei kurz dunkel werden."),
    "removing": (
        "Turning the Edge back into an ordinary monitor now. It may go dark for a moment.",
        "Der Edge wird jetzt wieder ein normaler Bildschirm. Er kann dabei kurz dunkel "
        "werden."),
    "keep-changes": (
        "GNOME now asks whether to keep the display settings: choose Keep Changes.",
        "GNOME fragt jetzt, ob die Anzeigeeinstellungen beibehalten werden sollen: bitte "
        "„Änderungen beibehalten“ wählen."),
    # Under the code on the Edge, when another program started the install.
    "code-hint": (
        "If this is your Xeneon Edge, type this code and press Enter, here or in the window\n"
        "you came from. This screen then becomes the dashboard device. Escape cancels.",
        "Ist das der Xeneon Edge? Dann diesen Code eintippen und Enter drücken, hier oder im\n"
        "Fenster von vorhin. Dieser Bildschirm wird dann zum Dashboard-Gerät. Escape bricht ab."),

    # How it ended, when it worked.
    "dry-run": (
        "That was a dry run. Nothing was changed.",
        "Das war ein Probelauf. Es wurde nichts geändert."),
    "installed": (
        "Done. The Edge is a device now, with the dashboard on it; no reboot needed.",
        "Fertig. Der Edge ist jetzt ein Gerät und zeigt das Dashboard; ein Neustart ist nicht "
        "nötig."),
    "installed-gnome": (
        "Done. GNOME keeps {connector} out of the desktop and the dashboard runs on it; no "
        "reboot needed.",
        "Fertig. GNOME hält {connector} aus dem Desktop heraus, und das Dashboard läuft "
        "darauf; ein Neustart ist nicht nötig."),
    "installed-later": (
        "Done, but the Edge did not switch over now. It does at the next boot, or when you "
        "replug it.",
        "Fertig, aber der Edge hat noch nicht umgeschaltet. Das tut er beim nächsten Neustart, "
        "oder wenn er aus- und wieder eingesteckt wird."),
    "updated": (
        "Updated.",
        "Aktualisiert."),
    "removed": (
        "Removed. The Edge is an ordinary monitor again.",
        "Entfernt. Der Edge ist wieder ein normaler Bildschirm."),
    "removed-later": (
        "Removed, but the Edge is still a device until you replug it or reboot.",
        "Entfernt, aber der Edge bleibt ein Gerät, bis er aus- und wieder eingesteckt oder der "
        "Computer neu gestartet wird."),
    "gnome-elsewhere": (
        "GNOME still keeps the Edge for lease on {names}, from another port or set of "
        "monitors, so plugged in that way it stays dark. Plug it in that way and switch it on "
        "in Settings > Displays, which saves it as an ordinary monitor.",
        "GNOME hält den Edge noch an {names} zum Ausleihen bereit, von einem anderen Anschluss "
        "oder anderen Bildschirmen. So eingesteckt bleibt er dunkel. Dann hilft: so einstecken "
        "und unter Einstellungen > Bildschirme einschalten, damit GNOME ihn wieder als "
        "normalen Bildschirm speichert."),

    # How it ended, when it did not.
    "cancelled": (
        "Cancelled. Device mode was not set up.",
        "Abgebrochen. Der Gerätemodus wurde nicht eingerichtet."),
    "sudo-declined": (
        "sudo did not go through. Nothing was changed.",
        "sudo hat nicht geklappt. Es wurde nichts geändert."),
    "password-declined": (
        "The password window was closed. Nothing was changed.",
        "Das Passwortfenster wurde geschlossen. Es wurde nichts geändert."),
    "password-refused": (
        "The password did not go through. Nothing was changed.",
        "Die Anmeldung mit dem Passwort hat nicht geklappt. Es wurde nichts geändert."),
    "no-password-window": (
        "This desktop has no password window running (a polkit agent), so nothing was "
        "changed. It works from a terminal: {command}",
        "Auf diesem Desktop läuft kein Passwortfenster (ein Polkit-Agent), daher wurde nichts "
        "geändert. Im Terminal geht es: {command}"),
    "packages-restart": (
        "Device mode needs packages that are not installed: {names}. On this image-based "
        "system they arrive with a restart. Add them with: {command}\nthen restart and run "
        "this again.",
        "Für den Gerätemodus fehlen Pakete: {names}. Auf diesem Image-System kommen sie erst "
        "mit einem Neustart. Hinzufügen mit: {command}\ndanach neu starten und dies noch "
        "einmal ausführen."),
    "packages-failed": (
        "Installing the packages failed: {names}. By hand it is: {command}",
        "Die Pakete ließen sich nicht installieren: {names}. Von Hand geht es mit: {command}"),
    "packages-missing": (
        "The packages are still missing: {names}.",
        "Die Pakete fehlen noch immer: {names}."),
    "no-kiosk-command": (
        "Could not read the kiosk's command from {path}.",
        "Der Befehl des Kiosks ließ sich nicht aus {path} lesen."),
    "code-window-missing": (
        "The code window did not appear. Nothing was changed on the Edge.",
        "Das Fenster mit dem Code ist nicht erschienen. Am Edge wurde nichts geändert."),
    "code-window-failed": (
        "The code window could not start ({python} needs PySide6).",
        "Das Fenster mit dem Code konnte nicht starten ({python} braucht PySide6)."),
    "code-no-screen": (
        "The desktop has no screen called {connector}, so the code cannot be shown on it.",
        "Der Desktop kennt keinen Bildschirm namens {connector}, daher lässt sich der Code "
        "dort nicht zeigen."),
    "code-elsewhere": (
        "The code window landed on {other} instead of {connector}; stopping rather than risk "
        "the wrong screen.",
        "Das Fenster mit dem Code ist auf {other} statt auf {connector} gelandet; hier ist "
        "Schluss, damit es nicht den falschen Bildschirm trifft."),
    "gnome-silent": (
        "Cannot ask GNOME about its displays: {error}",
        "GNOME gibt keine Auskunft über die Bildschirme: {error}"),
    "gnome-refused": (
        "GNOME did not take the display settings: {error}",
        "GNOME hat die Anzeigeeinstellungen nicht angenommen: {error}"),
    "gnome-put-back": (
        "GNOME put the display settings back, so Keep Changes was not chosen. Run this again "
        "and choose Keep Changes.",
        "GNOME hat die Anzeigeeinstellungen zurückgesetzt, „Änderungen beibehalten“ wurde also "
        "nicht gewählt. Bitte noch einmal starten und „Änderungen beibehalten“ wählen."),
    "gnome-not-saved": (
        "GNOME did not save the display settings, so Keep Changes was not chosen. Run this "
        "again and choose Keep Changes.",
        "GNOME hat die Anzeigeeinstellungen nicht gespeichert, „Änderungen beibehalten“ wurde "
        "also nicht gewählt. Bitte noch einmal starten und „Änderungen beibehalten“ wählen."),
    "step-failed": (
        "failed: {command} (exit {code})",
        "Fehlgeschlagen: {command} (Exit-Code {code})"),
    "unexpected": (
        "Something unexpected went wrong: {error}",
        "Etwas Unerwartetes ist schiefgegangen: {error}"),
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
