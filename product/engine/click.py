"""A click on a widget of the running game, and the questions it asks first.

A posted click lands on whatever lies at its point, not on the widget that was meant. So before
one goes out: is the widget visible, inside the frame of its list, of a size, with its middle in
the drawing area, not hidden by the game anywhere up its chain, and not under a window drawn over
it. This is the product side of clicking: the reader presses with it, and so does every round of
the measuring tools.

`game_classes` is where the window classes of this run are loaded (`windowflags.window_classes_of`); a
caller sets it once before it asks, as it sets the offsets through `derive.fields_for`, and a
question asked before that stops.
"""
from product.engine import channel, geometry, onscreen, widgettree
from product.voice import wording

game_classes: set[int] | None = None


def window_classes() -> set[int]:
    if game_classes is None:
        raise SystemExit('the window classes are not known yet: set click.game_classes first, '
                         'from windowflags.window_classes_of(pid)')
    return game_classes


def on_screen(address: int, nodes: widgettree.Nodes, scales: geometry.Scales,
              classes: dict[int, str | None], hover: bool = False) -> str | None:
    """Why this widget cannot be clicked, or None when it can. `hover`: it appears when the mouse
    enters it, so its own alpha of zero does not stand in the way (`onscreen.is_visible`).

    **Alpha is not the same question as drawn, and that difference nearly cost a stray click.**
    Measured 28 August 2026: all three widgets named `create_faith` pass the alpha and the size
    test from a bare screen, and all three hang inside a window whose flag byte is 0x18 - shut.
    A click at that point does not reach them; it lands on whatever really lies there, which is the
    map. So the nearest window ancestor has to be drawn as well.

    The four cheap tests come first and the channel questions last, because the disambiguation
    below runs this over every widget carrying a name - one of them 225 times: the state byte along
    the chain (0x08 on the widget or any ancestor, the nearest window included, is the game hiding
    it), and then `window_above`, whether a later window lies over the middle.

    **The edges come from the running game, and until 1 September 2026 they did not.** 1600x900
    stood here as a constant. The drawing area became 1920x1200 that day, after which every
    widget past x1600 or y900 was turned down as "off screen" - a sentence that reads like a
    measurement while being an assumption. `load_button` on the front end sits at 845,931 and was
    refused by it. `onscreen.drawing_area` asks Windows once per run instead. **And it is the middle
    that has to be on screen, where the click goes, not the whole rectangle:** the three peace terms
    tabs of the war overview reach 7 points past the bottom of 1200 and were refused until
    23 October 2026, while their middle opened the terms. **The frame of a list asks the same of the
    middle** (`geometry.middle_clipped`), since 10 December 2026.
    """
    if not onscreen.is_visible(nodes, address, hover):
        return wording.say('click_not_visible')
    if geometry.middle_clipped(nodes, address, scales, classes):
        return wording.say('click_scrolled_away')
    x, y = geometry.screen_pos(nodes, address, scales)
    width, height = geometry.screen_size(nodes, address, scales)
    if width <= 0 or height <= 0:
        return wording.say('click_no_size')
    screen_width, screen_height = onscreen.drawing_area()
    if not (0 <= x + width / 2 < screen_width and 0 <= y + height / 2 < screen_height):
        return wording.say('click_off_screen')
    # **The game hides a widget with 0x08 in its state byte, on itself or on an ancestor, and leaves
    # alpha up** - a window as much as a button (`onscreen.flags_for`). One question for the chain.
    chain = []
    node = address
    while node in nodes:
        chain.append(node)
        node = nodes[node][5]
    if not onscreen.shown(nodes, [address]):
        return wording.say('click_hidden')
    above = window_above(address, chain, nodes, scales)
    if above is not None:
        return wording.say('click_covered', window=above)
    return None


# The drawn windows of one tree that catch clicks, and every widget's place among its siblings,
# worked out once per tree: (which tree, sibling index, windows).
_above: tuple[tuple[int, int], dict[int, int], list[int], geometry.Scales] | None = None


def window_above(address: int, chain: list[int], nodes: widgettree.Nodes, scales: geometry.Scales) -> str | None:
    """A drawn window later in the tree whose rectangle holds this widget's middle, or None.

    **Later in the tree is drawn on top**: measured 21 September 2026 - of two event windows the
    one at path (0, 8, 0), in the layer `top`, caught a click meant for the one at (0, 7, 0) in the
    layer `events` - and the modding wiki says the same of the order in a file.
    **The window's rectangle stands in for what really catches a
    click**, which the wiki gives as: a visible widget that is not `alwaystransparent`, inside its
    window unless that window has `allow_outside`. Asking that of the gui files means aligning the
    window first, seconds per click; the rectangle predicts both measured cases - the full-screen
    event caught the click, and an `alwaystransparent` icon of the other event, lying outside its
    window, let one through. Its two blind spots: a see-through widget inside a window makes this
    refuse a click that would land, and a child outside a window with `allow_outside` that does
    catch is missed. A drawn window that lets the mouse through (0x20) never counts: the planner and
    `layer_window` cover the whole screen that way. The drawn windows, the order and the scales of
    those windows are worked out once per tree: the caller's scales cover the window it presses in,
    and a window over it needs its own: with the steppe event standing over the administration
    window, 23 October 2026, this stopped on a scale it had not asked for.
    """
    global _above
    key = (id(nodes), len(nodes))
    if _above is None or _above[0] != key:
        siblings: dict[int, int] = {}
        counts: dict[int, int] = {}
        for a, node in nodes.items():
            siblings[a] = counts.get(node[5], 0)
            counts[node[5]] = siblings[a] + 1
        classes = window_classes()
        windows = [a for a, node in nodes.items() if node[0] in classes]
        catching = [a for a, flag in onscreen.shown(nodes, windows).items()
                    if not flag & onscreen.PASSES_CLICKS]
        up: set[int] = set()
        for a in catching:
            while a in nodes:
                up.add(a)
                a = nodes[a][5]
        _above = (key, siblings, catching, geometry.scales_for(list(up)))
    _, index, drawn, window_scales = _above

    def path(a: int) -> tuple[int, ...]:
        out = []
        while a in nodes:
            out.append(index[a])
            a = nodes[a][5]
        return tuple(reversed(out))

    x, y = geometry.screen_pos(nodes, address, scales)
    width, height = geometry.screen_size(nodes, address, scales)
    px, py = x + width / 2, y + height / 2
    mine, own = path(address), set(chain)
    for win in drawn:
        if win in own or path(win) <= mine:
            continue
        wx, wy = geometry.screen_pos(nodes, win, window_scales)
        ww, wh = geometry.screen_size(nodes, win, window_scales)
        if wx <= px < wx + ww and wy <= py < wy + wh:
            return nodes[win][6] or wording.say('click_a_window')
    return None


def middle(address: int, nodes: widgettree.Nodes, scales: geometry.Scales) -> tuple[int, int]:
    """The point a click on this widget goes to."""
    x, y = geometry.screen_pos(nodes, address, scales)
    width, height = geometry.screen_size(nodes, address, scales)
    return int(x + width / 2), int(y + height / 2)


def press(address: int, nodes: widgettree.Nodes, scales: geometry.Scales,
          classes: dict[int, str | None], right: bool = False) -> str | None:
    """Click the middle of a widget, with the right button when `right`, but only if it is really
    on screen. None, or why not."""
    reason = on_screen(address, nodes, scales, classes)
    if reason:
        return reason
    x, y = middle(address, nodes, scales)
    channel.ask(f"{'rmouse' if right else 'mouse'} {int(x)} {int(y)}")
    return None
