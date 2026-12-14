"""What of the widget tree is on screen, and where: the state byte and alpha that decide whether a
widget is drawn, the frame of a list that clips it, the drawing area, and the scales and anchors
that turn a place in the tree into a point on the screen.

The scale offset, the two visibility offsets and the drawing area belong to a run:
`derive.fields_for` publishes them through `use_fields` and `use_screen`, and every question here
stops loudly until it has.
"""
import pathlib
import struct
from collections.abc import Iterable

from product.disk import guifiles, guiparse
from product.engine import channel, gamewindow, recorded, widgettree

# Per widget: its own scale, and the scale that reaches it from above.
Scales = dict[int, tuple[float, float]]
# Per window name: does the centring correction apply in x, and in y.
Anchors = dict[str, tuple[bool, bool]]


def window_size(pid: int) -> tuple[int, int]:
    """The drawing area of the game window, live from Windows.

    Not from `pdx_settings.txt`: that file is only written on exit and therefore does not know the
    GUI scale of this moment.
    """
    hwnd, _, _ = gamewindow.window_of(pid)
    return gamewindow.client_size(hwnd)


ALPHA: int | None = None
WINDOW_FLAG: int | None = None
SCALE: int | None = None
DRAWING_AREA: tuple[int, int] | None = None


def use_screen(pid: int) -> tuple[int, int]:
    """Publish the drawing area of this run, because it is not a property of the build.

    Asked once and remembered: it is fixed while the game runs - the size is set in
    `pdx_settings.txt` while the game is shut - and `on_screen` asks for it per widget, one of
    them 225 times in a single round. Like the two offsets above it starts as None and stays
    loud when unset: a guessed screen size rejects perfectly good widgets with the words "off
    screen", which reads exactly like a measurement and is not one. That is what 1600x900
    written into `click.on_screen` did once the drawing area became 1920x1200.
    """
    global DRAWING_AREA
    DRAWING_AREA = window_size(pid)
    return DRAWING_AREA


def drawing_area() -> tuple[int, int]:
    if DRAWING_AREA is None:
        raise SystemExit('the drawing area is not known yet: call use_screen(pid) first, or '
                         'derive.fields_for(pid), which does it')
    return DRAWING_AREA


def use_fields(alpha: int | None, flag: int | None, scale: int | None) -> None:
    """Publish the two visibility offsets and the scale offset for this build, as the derivation
    holds them.

    `flags_for`, `is_visible` and `scales_for` need an offset but are called per widget, so passing
    the field dictionary down every call site would be noise. They read these three instead, and
    `derive.fields_for` sets them. They start as None on purpose: a wrong offset here reads as
    "nothing is visible", which is indistinguishable from a game that has not drawn anything yet,
    so the failure has to be loud and immediate rather than a plausible empty list.
    """
    global ALPHA, WINDOW_FLAG, SCALE
    ALPHA, WINDOW_FLAG, SCALE = alpha, flag, scale


def _offset(which: str) -> int:
    value = {'alpha': ALPHA, 'flag': WINDOW_FLAG, 'scale': SCALE}[which]
    if value is None:
        raise SystemExit(f'the {which} offset is not known yet: call derive.fields_for(pid) first, '
                         'which derives it or reads it back from the stored derivation')
    return value


PICTURE: int | None = None
BUTTON_FRAME: int | None = None
CHECKED: int | None = None
CHECK_BUTTON = 'CheckButton'
BUTTONS = ('PushButton', CHECK_BUTTON)      # the classes whose picture keeps its frame at `BUTTON_FRAME`


def use_switches(picture: int | None, button_frame: int | None, checked: int | None) -> None:
    """Publish where a button keeps the frame it draws and a check button whether it is checked, as
    the derivation holds them (`tools\\ck3\\switches.py`).

    All three are None on a build they were not derived on, and after a start whose check turned
    them down. Then no widget says a state: that is silence, where a wrong offset would say
    `checked` of a box that is not.
    """
    global PICTURE, BUTTON_FRAME, CHECKED
    PICTURE, BUTTON_FRAME, CHECKED = picture, button_frame, checked


def switches_for(addresses: Iterable[int], classes: dict[int, str | None]) -> tuple[dict[int, int], dict[int, int]]:
    """(check button -> 0 or 1, button -> the frame it draws now); both empty while the places are
    not known.

    The frame stands behind the widget's pointer to what it draws, so it takes two rounds of
    reading. Measured 11 December 2026 on Ghur played, 1.21.1.1: a check button draws frame 1
    unchecked and 2 checked, 524 of 524, and a button whose file gives it `down` draws the down
    frame its file names (`brief\\zichtbaarheid.md`).
    """
    if PICTURE is None or BUTTON_FRAME is None or CHECKED is None:
        return {}, {}
    buttons = [a for a in addresses if classes.get(a) in BUTTONS]
    checked = channel.field_for((a for a in buttons if classes[a] == CHECK_BUTTON), CHECKED)
    pictures = channel.field_for(buttons, PICTURE, 8)
    frames = channel.field_for(set(pictures.values()), BUTTON_FRAME, 4)
    return checked, {a: frames[picture] for a, picture in pictures.items() if picture in frames}


SWITCHED_OFF = 0x02     # `enabled` false on this widget or an ancestor
HIDDEN = 0x08           # a `visible` condition that does not hold, on this widget
PASSES_CLICKS = 0x20    # `alwaystransparent`, or the class default for icons and layouts
CLIPS = 0x40            # cuts its children off at its frame: `scissor`, scroll, edit and zoom areas


def flags_for(addresses: Iterable[int]) -> dict[int, int]:
    """The state byte of many objects. It is a bit pattern, and only `HIDDEN` decides what is drawn.

    **Measured 3 October 2026 on 1.20.0.3, over all 294 named window objects and the gui files, on
    two states with the same outcome;** the harvest of 1.19.0.6 shows the same pattern. The counts
    below are from the first.
    0x08 hides, on any widget, and 0x10 never occurs without it. 0x20 is not about being drawn: it
    is the game letting the mouse through - 3052 of 3052 widgets with `alwaystransparent = yes`
    carry it, 4393 of 4398 with `no` do not, and without the line it follows the class (icons and
    layouts pass clicks, buttons and windows catch them). The root, every layer and the activity
    planner carry it while drawn, which is why "zero is a drawn window" failed on them. 0x04 is
    `enabled = no` on the widget itself (407 of 407), and 0x02 goes with it and is inherited by
    everything below: 549 widgets where it starts all carry 0x04, the 140 that inherit it none.
    0x01 never occurs; 0x40 sits on scroll areas, edit boxes, zoom areas and widgets with `scissor`
    (`CLIPS`).
    """
    return channel.field_for(addresses, _offset('flag'))


def alphas_for(addresses: Iterable[int]) -> dict[int, float]:
    """The alpha of many objects, the way `flags_for` reads the state byte. One that cannot be read
    is missing from the answer."""
    return {address: struct.unpack('<f', value.to_bytes(4, 'little'))[0]
            for address, value in channel.field_for(addresses, _offset('alpha'), 4).items()}


def shown(nodes: widgettree.Nodes, addresses: Iterable[int]) -> dict[int, int]:
    """Of `addresses`, the ones nothing hides, each with its own state byte.

    Hidden means 0x08 on the widget or on any ancestor; a byte that cannot be read is an object
    that went away between the walk and this question, and counts as not shown. This is the one
    place that says whether a window is drawn. Alpha, clipping and the drawing area are separate
    questions (`is_visible`, `is_clipped`, `drawing_area`).
    """
    chains: dict[int, list[int]] = {}
    for address in addresses:
        chain: list[int] = []
        node = address
        while node in nodes:
            chain.append(node)
            node = nodes[node][5]
        chains[address] = chain
    flags = flags_for({a for chain in chains.values() for a in chain})
    return {address: flags[address] for address, chain in chains.items()
            if all(a in flags and not flags[a] & HIDDEN for a in chain)}


def drawn_one(nodes: widgettree.Nodes, candidates: list[int], name: str) -> int:
    """Of several window objects carrying the same name, the one that is actually drawn.

    `GUI.CreateWidget` builds a *new* object while the parked one keeps its name, so the tree holds
    two of them. Taking whichever comes first harvests the empty shell, and the whole window then
    looks like it contains nothing. Measured 24 August 2026 on `army_window`: two objects, both 292
    widgets; the parked one at flag 0x24 carried no text at all and the drawn one at flag 0x00
    carried Army, Always Raid and Commander. A whole round of 178 windows was taken from the wrong
    side of that fork before this was noticed. On 1.20.0.3 the parked one carries 0x18 with alpha
    zero and the new one 0x00, measured 3 October 2026. Drawn is `shown`.
    """
    if len(candidates) == 1:
        return candidates[0]
    drawn = list(shown(nodes, candidates))
    if len(drawn) == 1:
        return drawn[0]
    if not drawn:
        raise SystemExit(f'{name}: {len(candidates)} objects carry this name and none of them is drawn')
    raise SystemExit(f'{name}: {len(candidates)} objects carry this name and {len(drawn)} of them are drawn, so which one holds '
                     'the content cannot be decided here')


def shown_in_record(node: recorded.Harvested, by_address: dict[str, recorded.Harvested], hover: bool = False) -> bool:
    """`shown` and `is_visible` together, for a widget as a record holds it: nothing up the chain
    hides it or sits at alpha zero, and a byte or alpha that could not be read counts as not drawn.
    With `hover` the widget appears when the mouse enters it, so its own alpha of zero does not
    hide it (`is_visible`).

    The one walk up the parents of a record; the reading rule, the second witness of the harvest
    and the click map ask it here. The click map used to multiply alpha alone, and on the harvest
    of 21 October 2026 (1.20.1.2) that kept 6794 hidden buttons of 12250 as covering what lay
    under them, 1127 in the ledger, whose categories 1.20 hides with the state byte.
    """
    walk: recorded.Harvested | None = node
    while walk is not None:
        state, alpha = walk['state'], walk['alpha']
        if state is None or state & HIDDEN or alpha is None or (alpha <= 0.0 and not (hover and walk is node)):
            return False
        walk = by_address.get(walk['parent'])
    return True


def scroll_box(node: recorded.Harvested, by_address: dict[str, recorded.Harvested]) -> list[float] | None:
    """The rectangle of the nearest scroll area above the widget, or None outside any: `frame`, for
    a widget as a record holds it."""
    above = by_address.get(node['parent'])
    while above is not None:
        if 'Scroll' in (above['class'] or '') and above['screen_rect'][2] > 1 and above['screen_rect'][3] > 1:
            return above['screen_rect']
        above = by_address.get(above['parent'])
    return None


def scales_for(addresses: Iterable[int]) -> Scales:
    """Per widget (own scale, scale from above). The two sit next to each other, so one read round.

    Measured 23 August 2026 across all 2437 nodes of the main menu: the second is exactly the
    product of the own scales of every ancestor, no exceptions. So the engine already works that
    out for us and the parent chain does not need multiplying. Where the pair sits is derived
    (`layout.scale_field`): +0x110 from 1.19 through 1.21.0.3.
    """
    at = _offset('scale')
    out: Scales = {}
    for address, value in channel.readmany((a + at for a in addresses), 8).items():
        own, above = struct.unpack('<ff', value)
        out[address - at] = (own, above)
    return out


def _scale_of(scales: Scales, address: int) -> tuple[float, float]:
    """The scale pair of one node, or a hard stop.

    A missing ancestor used to count as scale 1.0. That is silent and wrong: `screen_pos` walks the
    parent chain, so asking `scales_for` for the text boxes alone leaves every container above them
    at 1.0, the position of a scaled container is added unscaled, and its centring correction never
    fires. Measured 24 August 2026 on the main menu: the frames of the six buttons under the 0.83
    container came out 110 points too far left, the recogniser read half a word, and the score
    looked like a recognition problem. Nothing reported anything. So: ask `scales_for` for the whole
    tree, and if a node is missing, say so here rather than three layers on.
    """
    pair = scales.get(address)
    if pair is None:
        raise KeyError(f'no scale for {address:x}: ask scales_for for the whole tree, not only the widgets '
                       'you are placing - screen_pos needs every parent as well')
    return pair


def screen_pos(nodes: widgettree.Nodes, address: int, scales: Scales) -> tuple[float, float]:
    """The place on screen: the own position plus that of every parent, with the scale applied.

    Five of the 515 gui files scale a full-screen container. The arithmetic, measured 30 July and
    23 August 2026: add up the position of every node times the scale that applies at that point
    (the scale from above), and for each scaled container above it add
    `size x (1 - own scale) / 2`. That is the
    difference between shrinking around the centre and shrinking around the edge - and so it only
    applies on an axis where the container hangs centred. Which axes those are comes from disk, via
    `scale_anchors`; a scaled container it does not know is corrected on both axes, which is a
    choice and not a measurement.

    `scales` comes from `scales_for`; pass it in rather than fetching it per widget, because that
    makes it one channel question per four hundred nodes instead of one per node.

    What remains after this is alignment and not geometry: the recognised word sits centred or left
    in its box, and which of the two differs per widget, so compare per widget on left or on centre
    and not blindly on left edges. Measured that way: main menu 24 words, median 0.5 points; pause
    menu 11 words, median 0.5 points.
    """
    anchors = scale_anchors()
    x = y = 0.0
    first = True
    while address in nodes:
        _, dx, dy, width, height, parent, _, _ = nodes[address]
        own, combined = _scale_of(scales, address)
        x += dx * combined
        y += dy * combined
        if not first and abs(own - 1.0) > 0.0001:
            in_x, in_y = _anchor_for(nodes, address, anchors)
            if in_x:
                x += width * (1.0 - own) / 2.0 * combined
            if in_y:
                y += height * (1.0 - own) / 2.0 * combined
        first = False
        address = parent
    return x, y


def _anchor_for(nodes: widgettree.Nodes, address: int, anchors: Anchors) -> tuple[bool, bool]:
    """From a scaled container up to the window it hangs in, however far up that is."""
    p = address
    while p in nodes:
        name = nodes[p][6]
        if name in anchors:
            return anchors[name]
        p = nodes[p][5]
    return True, True


_ANCHORS: Anchors | None = None


def _scaled(entries: list[guiparse.Entry], named: str | None, anchors: Anchors) -> None:
    """Every block that scales itself to fit, under its own name or the nearest name above it,
    with the anchor it hangs on itself - not one a child a few lines further down carries."""
    for entry in entries:
        body = entry['body']
        if not body:
            continue
        own = next((e['value'] for e in body if e['key'] == 'name' and e['value']), named)
        if own and any(e['key'] == 'scale' and 'ScaleToFitElement' in (e['value'] or '') for e in body):
            parts = set(next((e['value'] or '' for e in body if e['key'] == 'parentanchor'), '').split('|'))
            anchors[own] = ('center' in parts or 'hcenter' in parts, 'center' in parts or 'vcenter' in parts)
        _scaled(body, own, anchors)


def scale_anchors() -> Anchors:
    """Per scaled container, by its own name or the nearest name above it: does the centring
    correction apply in x, and in y? Read from the gui files, through `guimap`.

    No table of our own: the anchoring sits as `parentanchor` in the block that carries the `scale`
    line, and that is the source that changes along with the game. Measured 23 August 2026 across
    all gui files: five files really scale. The main menu and the bookmarks hang on `center` and
    therefore correct on both axes; `ingame_pausemenu` hangs on `left|vcenter` and corrects only in
    y; the ruler designer on `hcenter` and `bottom|hcenter` respectively, so only in x. In
    `fullscreen_event.gui` the scale line is commented out, so the event window does not scale -
    that is the hard requirement and it falls outside this. Read per block on 21 October 2026, the
    barbershop scales three containers, and only its portrait hangs on `center`: the line reader
    before it took the anchor of a child eight lines down for the whole window.
    """
    global _ANCHORS
    if _ANCHORS is not None:
        return _ANCHORS
    anchors: Anchors = {}
    for _, _, full in guifiles.files():
        text = pathlib.Path(full).read_text(encoding='utf-8-sig', errors='replace')
        if 'ScaleToFitElement' not in text:
            continue
        _scaled(guiparse.parse(text), None, anchors)
    _ANCHORS = anchors
    return anchors


def screen_size(nodes: widgettree.Nodes, address: int, scales: Scales) -> tuple[float, float]:
    """The size as it is drawn: the own size times the own scale times the scale from above."""
    _, _, _, width, height, _, _, _ = nodes[address]
    own, combined = _scale_of(scales, address)
    return width * own * combined, height * own * combined


def is_visible(nodes: widgettree.Nodes, address: int, hover: bool = False) -> bool:
    """Alpha is a property of the whole parent chain: if one ancestor sits at 0 you see nothing,
    while the child itself keeps reporting 1.0. An ancestor that can no longer be read went away
    after the walk, and counts as not shown, as in `shown`.

    **With `hover` the widget's own alpha of zero does not count**: its gui file raises it when the
    mouse enters (`widgets.appears`), so it is there for the mouse, and the mouse reaches it. The
    months of the income chart of a trade route are such buttons, each with a tooltip; the pointer
    on one showed its tooltip (measured 4 December 2026 on Vitale Faliero, 1.21.1)."""
    own = address
    while address in nodes:
        alpha = channel.read(address + _offset('alpha'), 4)
        if alpha is None or (struct.unpack('<f', alpha)[0] == 0.0 and not (hover and address == own)):
            return False
        address = nodes[address][5]
    return True


def is_clipped(nodes: widgettree.Nodes, address: int, scales: Scales, classes: dict[int, str | None]) -> bool:
    """Is this widget scrolled out of view inside a list?

    A third mechanism next to the window flag and alpha, and it had to be measured because the
    other two say nothing about it. Measured 24 August 2026 on the decisions view, a list longer
    than its frame: seven rows sat below the box of their scroll area, down to y 2286 against a
    frame ending at 855, and every one of them carried alpha 1.0. So alpha does not clip, and a
    reader that trusts it reads out rows nobody can see.

    What does decide it is geometry: the nearest ScrollArea above a widget has a box, and a row
    outside that box is not on screen. `classes` is the class map, because the scroll area is
    recognised by its class and not by its name.
    """
    box = frame(nodes, address, scales, classes)
    if box is None:
        return False
    x, y = screen_pos(nodes, address, scales)
    width, height = screen_size(nodes, address, scales)
    ax, ay, aw, ah = box
    return not (ax - 1 <= x and ay - 1 <= y and x + width <= ax + aw + 1 and y + height <= ay + ah + 1)


def widget_record(nodes: widgettree.Nodes, address: int, depth: int, index: int, scales: Scales,
                  classes: dict[int, str | None], flags: dict[int, int],
                  alphas: dict[int, float],
                  switches: tuple[dict[int, int], dict[int, int]],
                  shortcuts: dict[int, str]) -> recorded.Harvested:
    """One widget, with every field this project can read - also the ones nothing uses yet.

    `switches` is what `switches_for` gave for these widgets: `checked` is 0 or 1 on a check button
    and `frame` the frame a button draws, both None on any other widget and while the places are
    not known. A record from before 11 December 2026 has neither key. `shortcuts` is what
    `hotkeys.names_for` gave: `shortcut` is the name of the shortcut a button carries, None on any
    other widget; a record from before 12 December 2026 has no such key.

    **Text from a text box or an input field.** The offset that holds the shown string belongs to
    `Textbox`; on most other classes it lands on something else and comes back as unreadable bytes
    that look like a reading error. Measured 24 August 2026 with a search per widget class for a text
    offset, which found one for `Textbox` and for no other class.
    **`Editbox` was a false negative, and the reason is worth keeping.** That search looked for
    where text *sits*, and an input field nobody has typed into holds nothing, so there was nothing
    to find - an instrument that cannot see a positive result. Measured again on 20 September 2026
    by posting `Zqx` into the character finder's search field and looking for it in the widget's
    own bytes: it sits at the same offset as ordinary widget text, with its length sixteen bytes
    on. So what a player typed is readable, and it reads like any other text.
    Other classes still get null here, with their class recorded, rather than
    noise that a later pass would have to learn to distrust.

    `index` is the widget's place among its parent's children, written down rather than left to the
    order of the records, so that a reader of this file cannot lose it by sorting.
    """
    _vtable, x, y, width, height, parent, name, text = nodes[address]
    screen_x, screen_y = screen_pos(nodes, address, scales)
    drawn_width, drawn_height = screen_size(nodes, address, scales)
    own, above = scales[address]
    kind = classes[address]
    return {'address': f'{address:x}', 'parent': f'{parent:x}', 'depth': depth, 'index': index,
            'class': kind, 'name': name, 'text': text if kind in widgettree.TEXT_CLASSES else None,
            'own_rect': [x, y, width, height],
            'screen_rect': [screen_x, screen_y, drawn_width, drawn_height],
            'scale': [own, above], 'alpha': alphas.get(address),
            'state': flags.get(address),
            'clipped': is_clipped(nodes, address, scales, classes),
            'checked': switches[0].get(address), 'frame': switches[1].get(address),
            'shortcut': shortcuts.get(address)}


def middle_clipped(nodes: widgettree.Nodes, address: int, scales: Scales, classes: dict[int, str | None]) -> bool:
    """Does the middle of this widget, where a click goes, lie outside the frame of its list?

    The question a click asks, where `is_clipped` asks whether the whole widget is in view, which
    the recogniser needs. Measured 10 December 2026 on Harold, 1.21.1.1: the three empty puppet
    portraits of the intrigue window are scaled 1.1 and stick 22 to 37 points out of their scroll
    area, and a click on the middle of each of their two buttons opened the puppet choice, six of
    six, while the whole-widget rule called them not visible."""
    box = frame(nodes, address, scales, classes)
    if box is None:
        return False
    x, y = screen_pos(nodes, address, scales)
    width, height = screen_size(nodes, address, scales)
    ax, ay, aw, ah = box
    return not (ax <= x + width / 2 < ax + aw and ay <= y + height / 2 < ay + ah)


def frame(nodes: widgettree.Nodes, address: int, scales: Scales,
          classes: dict[int, str | None]) -> tuple[float, float, float, float] | None:
    """The box of the nearest scroll area above a widget, or None outside any list. A scroll area
    without a size frames nothing."""
    p = nodes[address][5]
    while p in nodes:
        if 'Scroll' in (classes.get(p) or ''):
            ax, ay = screen_pos(nodes, p, scales)
            aw, ah = screen_size(nodes, p, scales)
            if aw > 1 and ah > 1:
                return ax, ay, aw, ah
        p = nodes[p][5]
    return None
