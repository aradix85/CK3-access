"""The widget tree of the running game, as the channel walks it: every widget with its place, its
name and its text, and the class it is.

`derive` finds the field offsets this walk runs on, and `onscreen` says what of the tree is drawn
and where.
"""
import re
import sys
import time
from collections.abc import Iterable

from tools.ck3 import channel, memory, vtablemap
from tools.nvda import speech

# One widget as the tree walk gives it: vtable, x and y relative to the parent, width, height,
# parent address, name, text. The tree maps the address of each widget to this.
Widget = tuple[int, float, float, float, float, int, str, str]
Nodes = dict[int, Widget]
# The classes whose text field is their own. On any other widget the same offset reads the
# neighbour, because text boxes come out of one pool back to back - so filter on class before
# believing a text.
TEXT_CLASSES = ('Textbox', 'Editbox')


def widgets(root: int) -> Nodes:
    """The whole tree with fields attached: address -> (vtable, x, y, width, height, parent, name, text).

    x and y are relative to the parent; use `onscreen.screen_pos` for the place on screen. The text
    is only valid on a text box - on other classes you are reading the neighbour from the same
    pool. So filter on vtable before believing the text.

    **The order of this dict is the engine's own child order, and it is the only copy of it.** The
    DLL walks each widget's child list in index order and this keeps the lines as they arrive, so
    the children of a parent come out in the order the game draws them - which is what decides
    which of two drawn widgets lies on top. Nothing else records it: the parent offset says who the
    parent is, never in which place. Rebuild children from this dict and do not sort them.
    """
    nodes: Nodes = {}
    missing: list[tuple[str, str]] = []
    for line in channel.ask(f'tree {root:x}', timeout=60).split('\n'):
        d = line.split('\t')
        if d[0] == 'w':
            nodes[int(d[1], 16)] = (int(d[2], 16), float(d[3]), float(d[4]), float(d[5]),
                                    float(d[6]), int(d[7], 16), d[8], d[9])
        elif d[0] == 'missing':
            missing.append((d[1], d[2]))
    missing = _believed(nodes, missing)
    # Whatever the walk lost it says on a `missing` line - a node or child list it could not read,
    # a child count nobody believes, a widget whose reading an exception broke off, a name or text it
    # could not read or had to cut short - so say so:
    # on 1.20.0.3 a walk that skipped such nodes in silence lost the decisions window and its 526
    # widgets. Spoken once per address, because the reader asks for the toast container every round
    # and a node that stays unreadable would otherwise be said every 400 ms.
    if missing:
        print(f"tree from {root:x}: {len(missing)} places lost: {'; '.join(f'{address} {why}{_lost_where(nodes, int(address, 16))}' for address, why in missing[:5])}", file=sys.stderr, flush=True)
        new = {address for address, _ in missing} - _MISSING_SAID
        if new:
            _MISSING_SAID.update(new)
            speech.failure('reading the game', 'part of the screen could not be read and is left out',
                           'so what you hear may be incomplete; report it with the game version')
    return nodes


# So many walks in a row that moved exactly the same widgets are an animation, not a layout.
ANIMATION = 4


def settled(root: int, pause: float, walks: int) -> tuple[Nodes, list[set[int]]]:
    """The widgets from `root` down once they stand still: two walks `pause` seconds apart that
    are the same in every field and in order. Returns that walk and an empty list; where it did
    not come to rest, the last walk and, per walk, the widgets that differed from the walk before.

    **A window is drawn before its layout has run.** `rite_creation_window`, reached by its chain
    on Ghur played, was recorded with "Marriage Doctrines" at y 389 where the screen had it at 914,
    and the recogniser confirmed 2 of its 41 text boxes; a second later the tree put it at 911, and
    it stayed there (measured 22 October 2026, twice).

    **A widget that never stops is an animation, not a layout.** The icon of an empty building slot
    in a nomad's domicile bobs a few points up and down for as long as the window stands, and that
    stopped a chain round on Saru (measured 12 November 2026). So the wait also ends once
    `ANIMATION` walks in a row moved exactly the same widgets (`animation`), and after `walks`
    walks whatever moved; the caller reads the list to tell which it was.
    """
    before = widgets(root)
    moving: list[set[int]] = []
    for _ in range(walks):
        time.sleep(pause)
        now = widgets(root)
        if list(now.items()) == list(before.items()):
            return now, []
        moving.append({a for a in now.keys() | before.keys() if now.get(a) != before.get(a)})
        before = now
        if animation(moving):
            break
    return before, moving


def animation(moving: list[set[int]]) -> bool:
    """Did the last `ANIMATION` walks of `settled` each move exactly the same widgets?"""
    return len(moving) >= ANIMATION and all(moved == moving[-1] for moved in moving[-ANIMATION:])


def grafted(nodes: Nodes, root: int, below: Nodes) -> Nodes:
    """`nodes` with everything from `root` down replaced by `below`, a later walk from `root`.

    `below` comes in where `root` stood: the order of the dict is the draw order (`widgets`), so
    the window keeps its place among its siblings, and its own widgets the order of their walk.
    """
    children: dict[int, list[int]] = {}
    for address, widget in nodes.items():
        children.setdefault(widget[5], []).append(address)
    old = {root}
    stack = [root]
    while stack:
        found = children.get(stack.pop(), [])
        old.update(found)
        stack.extend(found)
    out: Nodes = {}
    for address, widget in nodes.items():
        if address == root:
            out.update(below)
        elif address not in old and address not in below:
            out[address] = widget
    return out


def subtree(nodes: Nodes, root: int) -> list[tuple[int, int, int]]:
    """Every widget below this window, breadth first, with the depth and the sibling index kept.

    **Do not sort the children.** The order the engine keeps them in is the draw order, and it is
    the only thing that says which of two drawn widgets lies on top - the rule that decides which
    of a stack of event windows is the one to read. It arrives here for free: the channel walks the
    child list in the engine's own order and `widgets` keeps the lines in that order, so
    the children of a parent come out of `nodes` already sorted the way the game holds them.

    This used to sort by address, which throws that away and replaces it with the order the objects
    happen to sit in memory. Measured 26 August 2026: two instances of the same header template came
    out with their buttons in a different order, and a comparison against the gui files scored 69
    per cent where the truth is either near zero or near one hundred. Address order correlates with
    build order without being it, which is the worst kind of wrong - it looks like a result.

    No depth limit: every widget has one parent and the walk starts at the window, so it ends by
    itself, and a limit of 40 left anything deeper out without a word.
    """
    children: dict[int, list[int]] = {}
    for address, k in nodes.items():
        children.setdefault(k[5], []).append(address)
    out: list[tuple[int, int, int]] = []
    todo = [(root, 0, 0)]
    while todo:
        address, depth, index = todo.pop(0)
        out.append((address, depth, index))
        todo.extend((child, depth + 1, position)
                    for position, child in enumerate(children.get(address, [])))
    return out


# The addresses as the DLL writes them on a `missing` line, in hex text.
_MISSING_SAID: set[str] = set()
# Per game process, the vtables of `TEXT_CLASSES` where that process loaded them.
_TEXT_VTABLES: dict[int, set[int]] = {}


def _believed(nodes: Nodes, missing: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """The losses that are losses: all but a text lost - unreadable or cut short - on a widget whose
    class has no text of its own. The DLL reads the text field of every widget, and on another
    class that field holds something else: on 22 October 2026 on Harold the two texts of 262148
    characters cut short were on `construct_progressbar` and `building_progressbar`, all 195 of
    them a `ProgressBar`; on 4 November 2026 on Gyrth a walk of 78,525 widgets held 6121 texts it
    could not read, every one on such a class, most of them a `FlowContainer`, a `ScrollBar` or a
    `ScrollArea`. Nothing believes such a text, so its loss is no loss. A name is the widget's own on
    every class. The classes are looked up once per walk and only when a text is lost, because
    finding them reads the exe once per game."""
    if not any(why.startswith('text ') for _, why in missing):
        return missing
    pid = int(channel.ask('hello').split('\t')[1])
    if pid not in _TEXT_VTABLES:
        base = vtablemap.module_base(pid)
        _TEXT_VTABLES[pid] = {base + rva for name in TEXT_CLASSES for rva in memory.vtables_by_name(name)}
    own = _TEXT_VTABLES[pid]
    return [(address, why) for address, why in missing
            if not why.startswith('text ') or nodes[int(address, 16)][0] in own]


def _lost_where(nodes: Nodes, address: int) -> str:
    """The names from a lost widget up towards its window, so a loss says where it is: the texts cut
    short on 21 October 2026 could not be brought back that afternoon to see which they were."""
    names: list[str] = []
    while address in nodes and len(names) < 6:
        names.append(nodes[address][6] or '-')
        address = nodes[address][5]
    return f" ({' < '.join(names)})" if names else ''


_MARKUP = re.compile('[\x15\x16][^ !]*[ !]?')


def strip_markup(text: str) -> str:
    """Strips the game's markup codes; those do not appear in the localization files.

    Two bytes open a code: 0x15 for colour, tooltips and links, and 0x16 for an icon. Both end at
    a space or an exclamation mark, and the pattern has to stop there instead of running on to the
    next space. Measured 25 August 2026 over the 1466 texts in the harvest: running on eats the
    separator between two codes standing back to back, which glued words together in 117 of them
    (`SucceededIntent`) and swallowed a colon that is on screen (`Aspiration` for `Aspiration:`).
    Both were written down as quirks of the game and were ours. Judged three ways: 179 texts found
    literally in the localization against 175, 883 text boxes confirmed by the recogniser against
    871, and no change at all on the 1296 texts that carry no two codes in a row.

    An icon carries meaning - `warning_icon` heads the 53 texts that hold one - but here it is
    markup like any other. The raw text keeps it for the presentation layer to turn into a word.
    """
    return re.sub(' {2,}', ' ', _MARKUP.sub('', text)).strip()


def strings(addresses: Iterable[int], field: int) -> dict[int, str]:
    """The string each widget holds at `field`, as memory holds it, line ends included; a widget
    whose string cannot be read is missing from the answer. The text of a text box is one, and so
    is the name of the shortcut of a button (`tools\\ck3\\hotkeys.py`).

    The walk of the tree makes a space of every line end, because its answer is one line a widget
    (`read_cstring` in dll\\channel.cpp). So a paragraph, a bullet and the title of a tooltip run
    into what follows them. The string is an MSVC string at `field` in the widget: sixteen bytes
    that are the text itself or a pointer to it, then its length, then its capacity, and a
    capacity of fifteen means the text sits in those sixteen bytes."""
    found: dict[int, str] = {}
    for at, header in channel.readmany([address + field for address in addresses], 32).items():
        length = int.from_bytes(header[16:24], 'little')
        capacity = int.from_bytes(header[24:32], 'little')
        if length > 65536 or capacity < length:
            continue
        data = header[:length] if capacity == 15 else channel.read(int.from_bytes(header[:8], 'little'), length)
        if data is not None:
            found[at - field] = data.decode('utf-8', 'replace')
    return found


def class_map(pid: int, addresses: dict[int, int]) -> dict[int, str | None]:
    """Address -> class name, through the vtable. `addresses` is a dict {address: vtable}, not a list."""
    base = vtablemap.module_base(pid)
    names = {base + rva: name for rva, name in memory.widget_vtables().items()}
    return {address: names.get(vtable) for address, vtable in addresses.items()}
