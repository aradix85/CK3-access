"""A window of the running game as a record: the game as a reader holds it, and the widgets of
one drawn window in the shape the harvest writes them and the pairing reads them.

This is the product side of the live tree. The reader stands on it, and so does every round that
looks into an open window; the actions on the game - the console, the bare screen - are
`gamecontrol.Game`, which builds on the `Game` here.
"""
from product.derivation import derive, windowflags
from product.engine import geometry, hotkeys, onscreen, recorded, widgettree

# A live window is read once two walks of it this many seconds apart are the same, and after this
# many walks as it stands (`record`).
STILL = 0.1
STILL_WALKS = 40
# Up to this many letters a text is a label, whose line end only lays it out, "Guest" over "Purohit
# Farhang"; a longer one has paragraphs, effects or requirements, each a line of its own (measured
# 16 December 2026 on Ghur, a feast and a decision).
LABEL = 40


class Game:
    """The running game as a reader holds it: the field offsets of this build, the root of the
    widget tree and the classes that are a window."""

    def __init__(self, pid: int, player: bool = False) -> None:
        """`player` is the reader starting: a derivation asks the player for F1 instead of
        pressing it (`windowflags.visibility_fields`)."""
        self.pid = pid
        self.fields, self.root, self.why = derive.fields_for(pid, player=player)
        self.window_classes = windowflags.window_classes_of(pid)

    def tree(self) -> widgettree.Nodes:
        """The whole tree from the root that was looked up once.

        Looking the root up every round cost fifty seconds a window (23 August 2026)."""
        return widgettree.widgets(self.root)


def widget_record(nodes: widgettree.Nodes, address: int, depth: int, index: int, scales: geometry.Scales,
                  classes: dict[int, str | None], flags: dict[int, int], alphas: dict[int, float],
                  switches: tuple[dict[int, int], dict[int, int]],
                  shortcuts: dict[int, str]) -> recorded.Harvested:
    """One widget with the fields a reader takes of it (`recorded.Harvested`), text only from a text box
    or an input field.

    On other classes the text offset holds other bytes, and an input field keeps what was typed at
    that same offset (24 August and 20 September 2026)."""
    parent, name, text = nodes[address][5:]
    screen_x, screen_y = geometry.screen_pos(nodes, address, scales)
    drawn_width, drawn_height = geometry.screen_size(nodes, address, scales)
    kind = classes[address]
    return {'address': f'{address:x}', 'parent': f'{parent:x}', 'depth': depth, 'index': index,
            'class': kind, 'name': name, 'text': text if kind in widgettree.TEXT_CLASSES else None,
            'screen_rect': [screen_x, screen_y, drawn_width, drawn_height],
            'alpha': alphas.get(address), 'state': flags.get(address),
            'checked': switches[0].get(address), 'frame': switches[1].get(address),
            'shortcut': shortcuts.get(address)}


def widget_records(nodes: widgettree.Nodes, family: list[tuple[int, int, int]], scales: geometry.Scales,
                   classes: dict[int, str | None]) -> list[recorded.Harvested]:
    """Every widget of a window's family (`widgettree.subtree`) as a record holds it, its state byte,
    alpha, switch and shortcut asked of the game in one round each."""
    addresses = [a for a, _, _ in family]
    flags = onscreen.flags_for(addresses)      # every widget: it says drawn and it says usable
    alphas = onscreen.alphas_for(addresses)
    switches = onscreen.switches_for(addresses, classes)
    shortcuts = hotkeys.names_for(addresses, classes)
    return [widget_record(nodes, a, d, i, scales, classes, flags, alphas, switches, shortcuts)
            for a, d, i in family]


def window_tree(game: Game, nodes: widgettree.Nodes, address: int) -> tuple[list[recorded.Harvested], geometry.Scales,
                                                                           dict[int, str | None]]:
    """The widgets of the window at `address` as the reader takes them, for the reader and the harvest
    alike, with the scales and classes of the window and of everything above it.

    The harvest built its own and kept no line ends: the encyclopedia was 2523 lines there and 4869
    in the reader (17 December 2026, Ghur played)."""
    family = widgettree.subtree(nodes, address)
    # **Ask the scales for this window, not for the whole tree.** They come back four hundred
    # addresses per channel question, so over eighty-seven thousand nodes that is two hundred
    # questions where two will do - and on a keystroke that was most of the wait. What
    # `screen_pos` walks is this subtree plus the chain from the window up to the root, so that is
    # what is asked for, and the whole chain: a scale that was never asked for stops `screen_pos`
    # with a KeyError.
    needed = {a for a, _, _ in family}
    walk = address
    while walk in nodes:
        needed.add(walk)
        walk = nodes[walk][5]
    scales = geometry.scales_for(needed)
    classes = widgettree.class_map(game.pid, {a: nodes[a][0] for a in needed})
    tree = widget_records(nodes, family, scales, classes)
    keep_line_ends(tree, game.fields['text'])
    return tree, scales, classes


def keep_line_ends(tree: list[recorded.Harvested], field: int) -> None:
    """Gives every text longer than a label its own line ends, which the walk of the tree gives as spaces."""
    long = {int(one['address'], 16): one for one in tree if len(widgettree.strip_markup(one['text'] or '')) > LABEL}
    for at, text in widgettree.strings(long, field).items():
        long[at]['text'] = text


def record(game: Game, window: str, address: int | None = None,
           nodes: widgettree.Nodes | None = None) -> tuple[recorded.Record, widgettree.Nodes, geometry.Scales,
                                                        dict[int, str | None]]:
    """The widgets of the window that is drawn right now, in the shape the pairing reads them.

    The chain cannot use a harvested record: the buttons inside a window sit at addresses of this
    moment, and half of them are rows built from data that was not there when the harvest ran.

    **Hand in the address when you already know which object you mean.** A name is not unique among
    drawn windows: two events stack, both called `character_event`, and `onscreen.drawn_one` then
    refuses rather than guess - which is right, and leaves the caller stuck if it threw away what
    it knew. The draw order says which is on top, so a caller that worked that out passes the
    address.

    **Hand in the tree as well when you already have one.** A caller that picked the window out of
    the drawn set has just walked it; walking it again costs seconds and cannot see anything new.

    **The window is read once it stands still** (`widgettree.settled`), and that walk of it takes
    its place in the tree: a window is drawn before its layout has run. Read from the key that
    opens it, five windows of five said other lines than a second later: no line at all in
    `rite_creation_window` and the encyclopedia, 9 of 22 in the realm window, "3 skills" for 5 in
    the character window, the council without its title (measured 9 December 2026 on Ghur
    played, 1.21.1.1). An animation is read as it stands, and so is a window that is still
    changing when the walks run out: a player hears what is there.
    """
    nodes = nodes if nodes is not None else game.tree()
    if address is None:
        named = [a for a, k in nodes.items() if k[0] in game.window_classes and k[6] == window]
        if not named:
            raise SystemExit(f'{window} is not in the tree at all')
        address = onscreen.drawn_one(nodes, named, window)
    below, _ = widgettree.settled(address, STILL, STILL_WALKS)
    nodes = widgettree.grafted(nodes, address, below)
    tree, scales, classes = window_tree(game, nodes, address)
    return {'tree': tree}, nodes, scales, classes
