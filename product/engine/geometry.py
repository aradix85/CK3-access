"""Where a widget of the tree lies on screen and how large it is drawn: the scales, the anchors of a
scaled container, and the frame of a list that clips it.
"""
import pathlib
import struct
from collections.abc import Iterable

from product.disk import guifiles, guiparse
from product.engine import channel, onscreen, recorded, widgettree

# Per widget: its own scale, and the scale that reaches it from above.
Scales = dict[int, tuple[float, float]]
# Per window name: does the centring correction apply in x, and in y.
Anchors = dict[str, tuple[bool, bool]]
Box = tuple[float, float, float, float]      # x, y, width, height on the drawing area


def scales_for(addresses: Iterable[int]) -> Scales:
    """Per widget (own scale, scale from above), the two side by side and read in one round.

    The scale from above was the product of the own scales of every ancestor for all 2437 nodes of
    the main menu (23 August 2026)."""
    at = onscreen.offset('scale')
    out: Scales = {}
    for address, value in channel.readmany((a + at for a in addresses), 8).items():
        own, above = struct.unpack('<ff', value)
        out[address - at] = (own, above)
    return out


def _scale_of(scales: Scales, address: int) -> tuple[float, float]:
    """The scale pair of one node, or a hard stop, since a node taken as 1.0 places everything
    under a scaled container wrong.

    So the six buttons of the main menu came out 110 points too far left (24 August 2026)."""
    pair = scales.get(address)
    if pair is None:
        raise KeyError(f'no scale for {address:x}: ask scales_for for the whole tree, not only the widgets '
                       'you are placing - screen_pos needs every parent as well')
    return pair


def screen_pos(nodes: widgettree.Nodes, address: int, scales: Scales) -> tuple[float, float]:
    """The place on screen: the own position plus that of every parent, each times the scale from
    above, plus `size x (1 - own scale) / 2` for each scaled container above it on an axis it hangs
    centred on (`scale_anchors`).

    Against the recogniser the median difference was half a point on the main and pause menus
    (24 August 2026)."""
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
    """Per scaled container, by its own name or the nearest name above it, whether the centring
    correction applies in x and in y, from the `parentanchor` beside its `scale` in the gui files.

    Five files scaled on 23 August 2026: the main menu and the bookmarks on `center`, the pause menu
    on `left|vcenter`, and the ruler designer only in x."""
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


def moves(kind: str | None) -> bool:
    """Does a widget of this class show a part of what it holds, the rest a scroll or a drag away: a
    scroll area, or a zoom area, the dynasty tree?"""
    return bool(kind) and ('Scroll' in str(kind) or kind == 'ZoomArea')


def frame(nodes: widgettree.Nodes, address: int, scales: Scales,
          classes: dict[int, str | None]) -> Box | None:
    """The box of the nearest scroll or zoom area with a size above a widget (`moves`), or None."""
    p = nodes[address][5]
    while p in nodes:
        if moves(classes.get(p)):
            ax, ay = screen_pos(nodes, p, scales)
            aw, ah = screen_size(nodes, p, scales)
            if aw > 1 and ah > 1:
                return ax, ay, aw, ah
        p = nodes[p][5]
    return None


def is_clipped(nodes: widgettree.Nodes, address: int, scales: Scales, classes: dict[int, str | None]) -> bool:
    """Is this widget scrolled out of view inside a list, not wholly in the box of the nearest scroll
    area above it, which `classes` recognises?

    Alpha does not clip: seven rows of the decisions view below their frame carried alpha 1.0
    (24 August 2026)."""
    box = frame(nodes, address, scales, classes)
    if box is None:
        return False
    x, y = screen_pos(nodes, address, scales)
    width, height = screen_size(nodes, address, scales)
    ax, ay, aw, ah = box
    return not (ax - 1 <= x and ay - 1 <= y and x + width <= ax + aw + 1 and y + height <= ay + ah + 1)


def middle_clipped(nodes: widgettree.Nodes, address: int, scales: Scales, classes: dict[int, str | None]) -> bool:
    """Does the middle of this widget lie outside the frame of its list, so that it has to be brought in?"""
    box = frame(nodes, address, scales, classes)
    if box is None:
        return False
    x, y = middle(rect(nodes, address, scales))
    ax, ay, aw, ah = box
    return not (ax <= x < ax + aw and ay <= y < ay + ah)


def rect(nodes: widgettree.Nodes, address: int, scales: Scales) -> Box:
    """Where a widget lies on screen and how large it is drawn."""
    return (*screen_pos(nodes, address, scales), *screen_size(nodes, address, scales))


def middle(box: Box) -> tuple[float, float]:
    return box[0] + box[2] / 2, box[1] + box[3] / 2


def overlap(one: Box, other: Box) -> Box:
    """What two rectangles share, its width or height below zero where they lie apart."""
    x, y = max(one[0], other[0]), max(one[1], other[1])
    return x, y, min(one[0] + one[2], other[0] + other[2]) - x, min(one[1] + one[3], other[1] + other[3]) - y


def visible(nodes: widgettree.Nodes, address: int, scales: Scales) -> Box | None:
    """The part of a widget a player sees and a click reaches, inside the drawing area and the frame of
    every ancestor that cuts off its children (`onscreen.CLIPS`), or None when there is none.

    Of two court positions with 11 of their 220 points in view a click on those opened the position,
    and one on the rest the encyclopedia or the clock under it (17 December 2026, Ghur)."""
    box = overlap(rect(nodes, address, scales), (0, 0, *onscreen.drawing_area()))
    above = []
    walk = nodes[address][5]
    while walk in nodes:
        above.append(walk)
        walk = nodes[walk][5]
    for holder, flag in onscreen.flags_for(above).items():
        if flag & onscreen.CLIPS:
            box = overlap(box, rect(nodes, holder, scales))
    return box if min(box[2:]) > 1 else None


def visible_in_record(node: recorded.Harvested, by_address: dict[str, recorded.Harvested], area: tuple[int, int]) -> Box:
    """`visible` for a widget as a record holds it, all that a scroll or zoom area holds counting as that
    area, since a player can bring it in."""
    def box_of(one: recorded.Harvested) -> Box:
        x, y, width, height = one['screen_rect']
        return x, y, width, height

    box = box_of(node)
    above = by_address.get(node['parent'])
    while above is not None:
        if moves(above['class']) and min(above['screen_rect'][2:]) > 1:
            if min(box[2:]) < 0:
                return box              # cut off inside the list, and so wherever the list is turned to
            box = box_of(above)
        elif (above['state'] or 0) & onscreen.CLIPS:
            box = overlap(box, box_of(above))
        above = by_address.get(above['parent'])
    return overlap(box, (0, 0, *area))


def scroll_box(node: recorded.Harvested, by_address: dict[str, recorded.Harvested]) -> list[float] | None:
    """The rectangle of the nearest scroll or zoom area above the widget, or None outside any:
    `frame`, for a widget as a record holds it."""
    above = by_address.get(node['parent'])
    while above is not None:
        if moves(above['class']) and above['screen_rect'][2] > 1 and above['screen_rect'][3] > 1:
            return above['screen_rect']
        above = by_address.get(above['parent'])
    return None
