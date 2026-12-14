"""Where a click lands in a recorded window: the buttons that take one, in draw order, and their rows."""
from typing import TypedDict

from product.engine import geometry, onscreen, recorded, widgettree

# A widget of an open window that the files say reaches a goal, with why it cannot be pressed.
Spot = TypedDict('Spot', {
    'address': int, 'rect': list[float], 'class': str | None, 'name': str,
    'fires': list[str], 'also_does': list[str], 'why_not': str | None})
# A button that can take a click: its draw order, its rectangle on screen, and the widget.
Clickable = tuple[tuple[int, ...], float, float, float, float, recorded.Harvested]


def draw_order(record: recorded.Record) -> dict[str, tuple[int, ...]]:
    """Address -> its path of sibling numbers from the window down, the drawing order, by which a
    later sibling lies above an earlier one."""
    by_address = {w['address']: w for w in record['tree']}
    order: dict[str, tuple[int, ...]] = {}

    def path_of(address: str) -> tuple[int, ...]:
        if address in order:
            return order[address]
        widget = by_address.get(address)
        if widget is None or widget['parent'] not in by_address:
            order[address] = (widget['index'],) if widget else ()
        else:
            order[address] = path_of(widget['parent']) + (widget['index'],)
        return order[address]

    for widget in record['tree']:
        path_of(widget['address'])
    return order


def clickable_map(record: recorded.Record, acting: set[str]) -> list[Clickable]:
    """The buttons of a window that take a click, drawn and with an onclick of their own, each with
    its draw order and the part of it inside the frame of its list.

    On the ledger a click on a child without an onclick still switched the category of the tab
    under it, ten of ten (30 August 2026)."""
    order = draw_order(record)
    by_address = {widget['address']: widget for widget in record['tree']}
    out: list[Clickable] = []
    for widget in record['tree']:
        kind = widget['class'] or ''
        if 'Button' not in kind and 'Checkbox' not in kind:
            continue
        if widget['address'] not in acting:
            continue
        x, y, width, height = widget['screen_rect']
        box = geometry.scroll_box(widget, by_address)
        if box is not None:
            right, bottom = min(x + width, box[0] + box[2]), min(y + height, box[1] + box[3])
            x, y = max(x, box[0]), max(y, box[1])
            width, height = right - x, bottom - y
        if width <= 0 or height <= 0:
            continue
        if not onscreen.shown_in_record(widget, by_address):
            continue
        out.append((order[widget['address']], x, y, width, height, widget))
    out.sort(key=lambda row: row[0])
    return out


def lands_on(buttons: list[Clickable], point: tuple[int, int]) -> recorded.Harvested | None:
    """Which widget handles a click at this point: of the buttons that take one there, the one drawn last."""
    best = None
    for _, x, y, width, height, widget in buttons:
        if x <= point[0] < x + width and y <= point[1] < y + height:
            best = widget
    return best


def reachable_point(buttons: list[Clickable], widget_address: int, rect: list[float]) -> tuple[int, int] | None:
    """The point on this widget nearest its middle that a click reaches, inside the drawing area,
    or None when it is covered everywhere.

    The top left corner of a vacant court position opened nothing where its middle opened
    `appoint_court_position_view` (22 October 2026, Ghur played)."""
    step: int = 6
    x, y, width, height = rect
    screen_width, screen_height = onscreen.drawing_area()
    middle = (x + width / 2, y + height / 2)
    points = sorted(((int(x + offset_x), int(y + offset_y))
                     for offset_y in range(2, int(height) - 1, step)
                     for offset_x in range(2, int(width) - 1, step)
                     if 0 <= x + offset_x < screen_width and 0 <= y + offset_y < screen_height),
                    key=lambda p: (p[0] - middle[0]) ** 2 + (p[1] - middle[1]) ** 2)
    for point in points:
        top = lands_on(buttons, point)
        if top is not None and int(top['address'], 16) == widget_address:
            return point
    return None


def shows(record: recorded.Record, address: int, text: str) -> bool:
    """Does the widget at `address`, or one below it, show `text`, case and markup aside?"""
    under = below(record, address)
    wanted = text.lower()
    return any(wanted in widgettree.strip_markup(widget['text'] or '').lower()
               for widget in record['tree'] if int(widget['address'], 16) in under)


def below(record: recorded.Record, address: int) -> set[int]:
    """The widget at `address` and every widget under it."""
    out = {address}
    for widget in record['tree']:       # parents before children, breadth first
        if int(widget['parent'], 16) in out:
            out.add(int(widget['address'], 16))
    return out


def grouped(record: recorded.Record, address: int, group: str, candidates: set[int]) -> bool:
    """Is the widget at `address` the only one of `candidates` in the nearest group above it that shows
    `group`?

    Every category of the interaction menu ends in an expander saying "2 more...", told apart by
    the category name six levels up (29 October 2026)."""
    parent = {int(w['address'], 16): int(w['parent'], 16) for w in record['tree']}
    walk = parent[address]
    while walk in parent:
        if shows(record, walk, group):
            return len(candidates & below(record, walk)) == 1
        walk = parent[walk]
    return False
