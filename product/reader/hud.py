"""What the game keeps on the HUD beside its windows: the clock at the bottom, the icons in the top bar.

Product side: the reader asks these, so nothing here loads a measuring tool. They stood in the
harvest and the watcher until 12 December 2026, which the reader may not load
(`tests\\test_lean_route.py`); no function changed in what it does.
"""
from product.engine import click, geometry, onscreen, widgettree

# The two rows of the top bar that carry `action_icon`s: the requests and results, and in front of
# them the warnings (read in hud.gui and hud_notification_templates.gui, 4 November 2026).
REQUESTS, WARNINGS = 'diplomatic_items', 'alert_items'
CLOCK = 'pause_play_icons'      # the icons of the clock at the bottom, which only a play has


def clock(nodes: widgettree.Nodes) -> int | None:
    """The icons of the clock at the bottom, or None out of a play: the main menu has no HUD."""
    return next((a for a, k in nodes.items() if k[6] == CLOCK), None)


def running(nodes: widgettree.Nodes) -> bool:
    """Is the clock running, by the pause icon, the first child of `CLOCK`, drawn only while it
    runs?"""
    bar = clock(nodes)
    return bool(onscreen.shown(nodes, [next(a for a, k in nodes.items() if k[5] == bar)]))


def stopped_by_hand(nodes: widgettree.Nodes) -> bool:
    """Is the clock stopped the way a space stops it, by the icon drawn while it stands by hand, the
    second child of the widget two levels above `tutorial_highlight_bottom_right_bar`, which a
    message that pauses also shows?

    A space turned that icon on and off, also with an event standing, whose own stop lasts only
    until it is answered (5 November 2026, Harold)."""
    named = next(a for a, k in nodes.items() if k[6] == 'tutorial_highlight_bottom_right_bar')
    bar = nodes[nodes[named][5]][5]
    return bool(onscreen.shown(nodes, [[a for a, k in nodes.items() if k[5] == bar][1]]))


def icons_in(nodes: widgettree.Nodes, row: str) -> list[int]:
    """Every `action_icon` drawn in one row of the top bar, left to right: `REQUESTS` for the
    requests and results, `WARNINGS` for the warnings in front of them, which name their icons the
    same."""
    rows = {a for a, k in nodes.items() if k[6] == row}
    icons = []
    for address, node in nodes.items():
        if node[6] != 'action_icon':
            continue
        above = node[5]
        while above in nodes and above not in rows:
            above = nodes[above][5]
        if above in rows:
            icons.append(address)
    drawn = onscreen.shown(nodes, icons)
    return [a for a in icons if a in drawn]


def inside(nodes: widgettree.Nodes, address: int) -> bool:
    """Does the middle of this widget lie within the frame of every ancestor that cuts off its
    children (`onscreen.CLIPS`), erring towards out of reach where the game draws a little past it?"""
    chain = []
    above = nodes[address][5]
    while above in nodes:
        chain.append(above)
        above = nodes[above][5]
    # The scales of the widget and its ancestors, which is all a place on screen is worked out
    # from. Asked for the whole tree, each icon of the top bar cost 0.87 second and the bare
    # screen took seven to read (measured 12 December 2026 on Harold, 88000 widgets).
    scales = geometry.scales_for([address, *chain])
    x, y = click.middle(address, nodes, scales)
    flags = onscreen.flags_for(chain)
    for clipping in chain:
        if flags[clipping] & onscreen.CLIPS:
            cx, cy = geometry.screen_pos(nodes, clipping, scales)
            cw, ch = geometry.screen_size(nodes, clipping, scales)
            if not (cx <= x < cx + cw and cy <= y < cy + ch):
                return False
    return True
