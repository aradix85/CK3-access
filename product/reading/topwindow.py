"""Which windows the running game shows, the one on top first, and that window as its lines."""
import collections
from collections.abc import Callable, Container

from product.disk import guimap
from product.engine import geometry, onscreen, recorded, widgettree
from product.reading import livewindow, reading, units

# The tree a live window was read from, with what a click asks of it (`click.press`).
Ground = tuple[widgettree.Nodes, geometry.Scales, dict[int, str | None]]


def owner(nodes: widgettree.Nodes, address: int, window_classes: set[int]) -> int | None:
    """The named window a drawn window is read as: itself, or the nearest named window above it,
    or None under no named window.

    The building choice of the holding view has no name and was taken for the window on top
    (10 December 2026, Harold)."""
    while address in nodes and not (nodes[address][0] in window_classes and nodes[address][6]):
        address = nodes[address][5]
    return address if address in nodes else None


def stack(pid: int, game: livewindow.Game, nodes: widgettree.Nodes) -> list[tuple[int, str]]:
    """Every window a player sees now as (address, name), the one on top first (`seen`), a nameless
    one read as the named window it hangs in."""
    return seen(pid, nodes, [a for a, k in nodes.items() if k[0] in game.window_classes],
                lambda address: owner(nodes, address, game.window_classes))


def blocks(nodes: widgettree.Nodes, parts: Container[str], window_classes: set[int]) -> list[int]:
    """The widgets of the named blocks of the gui files (`guimap.parts`) that hang in no named
    window, the highest of a chain: what the game builds under the root beside its windows."""
    named = {a for a, k in nodes.items() if k[6] in parts}
    out = []
    for address in named:
        above = nodes[address][5]
        while above in nodes and above not in named and not (nodes[above][0] in window_classes and nodes[above][6]):
            above = nodes[above][5]
        if above not in nodes:
            out.append(address)
    return out


def screens(pid: int, game: livewindow.Game, nodes: widgettree.Nodes, parts: Container[str]) -> list[tuple[int, str]]:
    """The blocks a player sees (`blocks`), as (address, name), the one on top first (`seen`): out of
    a play, with no window drawn, the screen itself is the unit, as the main menu.

    The main menu is the block `mainmenu_panel_bottom` and Load Game `mainmenu_load`, and beside them
    only a window that shows nothing is drawn (14 December 2026, Harold, 1.21.1.1)."""
    return seen(pid, nodes, blocks(nodes, parts, game.window_classes), lambda address: address)


def seen(pid: int, nodes: widgettree.Nodes, candidates: list[int],
         named_as: Callable[[int], int | None]) -> list[tuple[int, str]]:
    """Of `candidates`, those a player sees, as (address, name) of what `named_as` reads each as, the
    one on top first by the draw order, one that lets the mouse through counting only while it shows
    text.

    The menu of interactions lets clicks through over the council window, and was passed over
    while panels went first (13 December 2026, Harold)."""
    drawn = onscreen.shown(nodes, candidates)
    index: dict[int, int] = {}
    seen: collections.Counter[int] = collections.Counter()
    children: collections.defaultdict[int, list[int]] = collections.defaultdict(list)
    for address, node in nodes.items():
        index[address] = seen[node[5]]
        seen[node[5]] += 1
        children[node[5]].append(address)

    def path(address: int) -> tuple[int, ...]:
        out: list[int] = []
        while address in nodes:
            out.append(index[address])
            address = nodes[address][5]
        return tuple(reversed(out))

    def shows_text(top: int) -> bool:
        below: list[int] = []
        walk = [top]
        while walk:
            below.append(walk.pop())
            walk.extend(children[below[-1]])
        kinds = widgettree.class_map(pid, {a: nodes[a][0] for a in below})
        texts = [a for a in below
                 if kinds[a] in widgettree.TEXT_CLASSES and widgettree.strip_markup(nodes[a][7]).strip()]
        return bool(onscreen.shown(nodes, texts))

    solid = [a for a, flag in drawn.items() if not flag & onscreen.PASSES_CLICKS]
    clear = [a for a in drawn if a not in solid and shows_text(a)]
    out: dict[int, tuple[int, ...]] = {}
    for address in solid + clear:
        named = named_as(address)
        if named is not None:
            out[named] = max(out.get(named, ()), path(address))
    return [(address, nodes[address][6]) for address in sorted(out, key=out.__getitem__, reverse=True)]


def live(pid: int, window: str | None = None, game: livewindow.Game | None = None,
         tables: guimap.Tables | None = None, nodes: widgettree.Nodes | None = None, here: int | None = None
         ) -> tuple[str | None, list[reading.Line], recorded.Record | None, Ground | None]:
    """The window on top in the running game, or the one named, as its lines, with the record and
    the tree a click asks (`Ground`), both None when no window is drawn.

    Building `game` or `tables` takes seconds, so a caller that reads more than once hands them in."""
    if game is None:
        game = livewindow.Game(pid)
    if nodes is None:
        nodes = game.tree()
    if window is None:
        found = stack(pid, game, nodes)
        if not found:
            return None, [], None, None
        here, window = found[0]
    record, nodes, scales, classes = livewindow.record(game, window, here, nodes)
    lines = reading.sentences(units.units(window, tables or guimap.tables(), record, onscreen.drawing_area()), window)
    return window, lines, record, (nodes, scales, classes)
