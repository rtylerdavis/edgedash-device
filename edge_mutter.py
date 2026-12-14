"""GNOME's own way to lease a monitor: Mutter's for-lease setting.

Since GNOME 48 Mutter can offer an ordinary monitor for leasing itself
(merge request !4121): ApplyMonitorsConfig takes the property
"monitors-for-lease", a list of monitors that must not be in the layout, and
GetCurrentState says "is-for-lease" for each monitor. On GNOME this takes
the place of the EDID override: no root, no kernel argument, and the setting
lives in ~/.config/monitors.xml. testing/REPORT-ubuntu-nvidia.md section 10.

The functions on GetCurrentState's answer are pure, for the tests; the ones
that talk to Mutter import PyGObject when called, so the rest of the
launcher runs without it.
"""

from xml.etree import ElementTree

DEST = "org.gnome.Mutter.DisplayConfig"
PATH = "/org/gnome/Mutter/DisplayConfig"
METHOD_VERIFY, METHOD_TEMPORARY, METHOD_PERSISTENT = 0, 1, 2
LAYOUT_LOGICAL = 1
#: Transforms that turn a monitor on its side (90 and 270 degrees, flipped or not).
SIDEWAYS = (1, 3, 5, 7)


class MutterError(Exception):
    pass


# -- GetCurrentState's answer ----------------------------------------------------
#
# (serial, monitors, logical_monitors, properties), where a monitor is
# ((connector, vendor, product, serial), modes, properties), a mode is
# (id, width, height, refresh, preferred_scale, supported_scales, properties)
# and a logical monitor is (x, y, scale, transform, primary, specs, properties).

def monitor(state, connector):
    for m in state[1]:
        if m[0][0] == connector:
            return m
    return None


def is_for_lease(state, connector):
    """True or False for a monitor GNOME knows, None for one it does not."""
    m = monitor(state, connector)
    return None if m is None else bool(m[2].get("is-for-lease"))


def in_layout(state, connector):
    return any(spec[0] == connector for lm in state[2] for spec in lm[5])


def switched_off(state, connector):
    """A monitor GNOME knows but neither shows nor offers for lease.

    What GNOME Settings (50) leaves of a for-lease monitor: it shows it as
    disabled, and saving any display change saves it so, without the
    for-lease setting it does not know about.
    """
    return is_for_lease(state, connector) is False and not in_layout(state, connector)


def saved_for_lease(xml_text, connector, connectors):
    """Whether monitors.xml keeps connector for lease in its configuration for
    this set of connectors; GNOME saves one configuration per set of monitors."""
    try:
        root = ElementTree.fromstring(xml_text)
    except ElementTree.ParseError:
        return False
    for config in root.iter("configuration"):
        if {c.text for c in config.iter("connector")} != set(connectors):
            continue
        if any(c.text == connector for f in config.iter("forlease") for c in f.iter("connector")):
            return True
    return False


def saved_for_lease_anywhere(xml_text, model="XENEON EDGE"):
    """The connectors monitors.xml keeps an Edge for lease on, in any of its
    configurations. GNOME saves one per set of monitors, so an Edge set for
    lease on one port stays so for that set after device mode moved to
    another port (Fedora round)."""
    try:
        root = ElementTree.fromstring(xml_text)
    except ElementTree.ParseError:
        return []
    found = set()
    for kept in root.iter("forlease"):
        for spec in kept.iter("monitorspec"):
            product = spec.findtext("product")
            if product is not None and model not in product:
                continue
            if spec.findtext("connector"):
                found.add(spec.findtext("connector"))
    return sorted(found)


def for_lease_specs(state):
    return [tuple(m[0]) for m in state[1] if m[2].get("is-for-lease")]


def _mode(m, current):
    modes = m[1]
    for mode in modes:
        if mode[6].get("is-current" if current else "is-preferred"):
            return mode
    return None if current else modes[0]


def layout_without(state, connector=None):
    """The layout as ApplyMonitorsConfig takes it, without connector."""
    out = []
    for x, y, scale, transform, primary, specs, _ in state[2]:
        entries = []
        for spec in specs:
            if spec[0] == connector:
                continue
            mode = _mode(monitor(state, spec[0]), current=True)
            entries.append((spec[0], mode[0], {}))
        if entries:
            out.append((x, y, scale, transform, primary, entries))
    if out and not any(lm[4] for lm in out):
        out[0] = out[0][:4] + (True,) + out[0][5:]
    return out


def layout_with(state, connector):
    """The layout with connector added at 100% to the right of the rest."""
    out = layout_without(state, connector)
    logical = state[3].get("layout-mode", LAYOUT_LOGICAL) == LAYOUT_LOGICAL
    right = 0
    for x, _y, scale, transform, _primary, entries in out:
        m = monitor(state, entries[0][0])
        mode = next(md for md in m[1] if md[0] == entries[0][1])
        width = mode[2] if transform in SIDEWAYS else mode[1]
        right = max(right, x + (round(width / scale) if logical else width))
    mode = _mode(monitor(state, connector), current=False)
    out.append((right, 0, 1.0, 0, not out, [(connector, mode[0], {})]))
    return out


# -- talking to Mutter -------------------------------------------------------------

def _call(method, args=None, signature=None):
    try:
        from gi.repository import Gio, GLib
    except ImportError as e:
        raise MutterError("PyGObject (python3-gi) is missing") from e
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        params = GLib.Variant(signature, args) if signature else None
        reply = bus.call_sync(DEST, PATH, DEST, method, params, None,
                              Gio.DBusCallFlags.NONE, 5000, None)
    except GLib.Error as e:
        raise MutterError(e.message) from e
    return reply.unpack()


def current_state():
    return _call("GetCurrentState")


def apply(state, logical, for_lease, persistent=False):
    """Apply logical and for_lease, checked first; persistent asks the user.

    A persistent config makes GNOME ask whether to keep the display
    settings, and it goes back by itself unless the user says yes.
    """
    props = {"monitors-for-lease": _variant("a(ssss)", for_lease)}
    for method in (METHOD_VERIFY, METHOD_PERSISTENT if persistent else METHOD_TEMPORARY):
        _call("ApplyMonitorsConfig", (state[0], method, logical, props),
              "(uua(iiduba(ssa{sv}))a{sv})")


def _variant(signature, value):
    try:
        from gi.repository import GLib
    except ImportError as e:
        raise MutterError("PyGObject (python3-gi) is missing") from e
    return GLib.Variant(signature, value)


def set_for_lease(connector, on, persistent=False):
    """Take connector out of the layout and offer it for lease, or put it back."""
    state = current_state()
    m = monitor(state, connector)
    if m is None:
        raise MutterError(f"GNOME does not know a monitor on {connector}")
    others = [s for s in for_lease_specs(state) if s[0] != connector]
    if on:
        apply(state, layout_without(state, connector), others + [tuple(m[0])], persistent)
    else:
        apply(state, layout_with(state, connector), others, persistent)


def reapply():
    """Apply the current config again, unchanged and not saved.

    After a suspend Mutter stops offering its for-lease monitors until its
    connector lists are rebuilt, and applying a config rebuilds them
    (testing/REPORT-ubuntu-nvidia.md section 10, step 8).
    """
    state = current_state()
    apply(state, layout_without(state), for_lease_specs(state))
