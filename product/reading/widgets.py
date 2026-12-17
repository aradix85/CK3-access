"""The widgets of a window beside their source in the gui files, and which of them a player has."""

from product.disk import guibuild, guifiles, guimap, guiparse
from product.engine import geometry, hotkeys, onscreen, recorded, widgettree
from product.reading import pairing
from product.voice import wording


def models(node: guibuild.Node, chain: tuple[str, ...] = (),
           out: dict[int, tuple[str, ...]] | None = None) -> dict[int, tuple[str, ...]]:
    """Per widget on disk, the data models of the repeated containers above it, outermost first,
    leaving out what hangs under a tooltip widget, which the game builds only on hover.

    With tooltips `council_window` expands to 120,109 nodes against 23,699 without."""
    if node['type'] == 'tooltipwidget':
        return out if out is not None else {}
    if out is None:
        out = {}
    for key, value in node['attrs']:
        if key == 'datamodel':
            if value is None:
                raise guiparse.GuiError(f"a datamodel without a value, in a {node['type']}")
            chain = chain + (value,)
    out[id(node)] = chain
    for child in node['children']:
        models(child, chain, out)
    return out


FIXED_GRID = 'FixedGridBox'       # builds only the rows in view, and fills their widgets again


def live_order(by_parent: dict[str, list[recorded.Harvested]], top: recorded.Harvested,
               source_of: dict[int, guibuild.Node | None]) -> list[recorded.Harvested]:
    """The live widgets depth first in child order, the order the game draws them in, but the items
    of a fixed grid, and of any grid that fills row by row (`flipdirection`), by their place.

    The game builds these in another order: 13 of the 16 harvested grids with more than one row and
    column did not stand row by row, and once it has used the rows of a list again that was scrolled,
    the ninth came before the first (16 December 2026, the character finder)."""
    out: list[recorded.Harvested] = []
    work = [top]
    while work:
        node = work.pop()
        out.append(node)
        children = by_parent.get(node['address'], [])
        source = source_of.get(id(node))
        if source is not None and guibuild.attribute(source, 'flipdirection') == 'yes':
            children = sorted(children, key=lambda item: (round(item['screen_rect'][1]), item['screen_rect'][0]))
        elif node['class'] == FIXED_GRID:
            children = sorted(children, key=lambda item: (round(item['screen_rect'][0]), item['screen_rect'][1]))
        work += reversed(children)
    return out


def fills(source: guibuild.Node | None, words: dict[str, str]) -> str | None:
    """The data function the gui file puts in this widget, itself or through the localisation key
    it writes there, whose text the game shows in its place.

    Over the 271 harvested windows 922 bare numbers had a key whose text carries the data function,
    such as `LAW_CHANGE_WINDOW_NUM_APPROVE`, and none a key that names another key (15 December 2026)."""
    if source is None:
        return None
    value = guibuild.written(source)
    value = words.get(value, value) if value else None
    return value if value and '[' in value else None


def appears(source: guibuild.Node | None) -> bool:
    """Does the gui file raise this widget's alpha when the mouse enters it, so that it is there
    for the mouse at an alpha of zero?

    Of the 45 states `_mouse_enter` in the gui files of 1.21.1.1, 10 raise alpha, among them
    the months of the income chart of a trade route (13 December 2026)."""
    return source is not None and any(
        child['type'] == 'state' and ('name', '_mouse_enter') in child['attrs']
        and any(key == 'alpha' and float(value or 0) > 0 for key, value in child['attrs'])
        for child in source['children'])


def on_screen(node: recorded.Harvested, by_address: dict[str, recorded.Harvested],
              area: tuple[int, int], hover: bool = False) -> bool:
    """Is this widget there for a player: in view by itself or by its scroll area
    (`geometry.visible_in_record`), and shown along its parent chain (`onscreen.shown_in_record`),
    with `hover` when its gui file shows it as the mouse enters (`appears`)?

    A scroll area counts as a whole, her decision of 27 October 2026, since before it the
    2805 characters of `debug.1000` on Ghur were silent but for the title and options."""
    part = geometry.visible_in_record(node, by_address, area)
    # A text the game gave no height yet is still said: it may have none of its own.
    if any(left < 0 or (left == 0 and own > 0) for left, own in zip(part[2:], node['screen_rect'][2:], strict=True)):
        return False
    return onscreen.shown_in_record(node, by_address, hover)


EXPANDED: dict[str, guibuild.Node] = {}


def expansion(window: str, table: guifiles.Table, local: guifiles.LocalTable,
              known: guimap.Known) -> guibuild.Node:
    """The window as the gui files describe it, expanded once and then kept, since the files do
    not change while the game runs.

    Expanding the character window took 1.9 of the 2.8 seconds of a read (20 September 2026)."""
    if window not in EXPANDED:
        EXPANDED[window] = guimap.window(window, table, local, known)
    return EXPANDED[window]


def rows_of(node: recorded.Harvested, by_address: dict[str, recorded.Harvested],
            source_of: dict[int, guibuild.Node | None]) -> tuple[str, ...]:
    """The row this unit stands in per list around it, outermost first, as live addresses, a list
    whose widget the alignment did not pair left out."""
    rows: list[str] = []
    below, walk = node, by_address.get(node['parent'])
    while walk is not None:
        source = source_of.get(id(walk))
        if source is not None and any(key == 'datamodel' for key, _ in source['attrs']):
            rows.append(below['address'])
        below, walk = walk, by_address.get(walk['parent'])
    return tuple(reversed(rows))


def holding_text(record: recorded.Record, by_address: dict[str, recorded.Harvested]) -> set[str]:
    """Every widget that holds text, itself or below it."""
    out: set[str] = set()
    for node in record['tree']:
        if widgettree.strip_markup(node['text'] or '').strip():
            above = node['address']
            while above in by_address and above not in out:
                out.add(above)
                above = by_address[above]['parent']
    return out


def sources(window: str, tables: guimap.Tables,
            record: recorded.Record) -> tuple[dict[int, tuple[str, ...]], dict[int, guibuild.Node | None]]:
    """(per widget on disk the lists around it, per live widget of the record its source on disk):
    the window as the gui files describe it, laid beside the widgets the game built."""
    table, local, known, root = tables
    tree = expansion(window, table, local, known)
    return models(tree), {id(built): source
                          for source, built, _ in pairing.pairs(window, table, local, known, root, record, tree)}


def button_of(node: recorded.Harvested, by_address: dict[str, recorded.Harvested]) -> recorded.Harvested | None:
    """The button a widget stands on: itself, or the nearest button at most `BUTTON_ABOVE` layouts
    above its parent."""
    walk: recorded.Harvested | None = node
    for _ in range(BUTTON_ABOVE + 2):
        if walk is None or walk['class'] in hotkeys.BUTTONS:
            return walk
        walk = by_address.get(walk['parent'])
    return None


def around(button: recorded.Harvested, by_address: dict[str, recorded.Harvested]) -> list[str]:
    """Where a widget that belongs to a button hangs: under the button itself, under its parent,
    or under the parent's parent."""
    above = by_address.get(button['parent'])
    return [button['address'], button['parent']] + ([above['parent']] if above is not None else [])


BUTTON_ABOVE = 3        # a text sits in its button, or at most this many layouts below it


def state_word(state: int, crossed: bool = False) -> str | None:
    """`unavailable` in front of a line whose button the game has switched off, 0x02 in the
    state byte, or has drawn its red cross on (`ticks.crossed`), or nothing.

    The save button of the save dialog went from 0x00 to 0x06 and back as its name field was
    emptied and filled (20 September 2026)."""
    return wording.say('line_unavailable') if crossed or state & onscreen.SWITCHED_OFF else None
