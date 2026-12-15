"""Lines up the children a gui file declares with the children the game built, on class and order
alone, so that a name is free to score the result.

Over six windows 6477 of 6584 named live widgets came out on their own name (27 August 2026).
"""
from product.disk import guibuild, guifiles
from product.engine import recorded

# Which gui type becomes which C++ class, derived over the 178 harvested windows of 27 August 2026:
# 7299 names that occur once live and resolve to one root on disk, 24 roots, each pointing at one
# class. Everything absent is a property block, which never reaches the tree in memory. Keyed by
# `str | None` because that is what `guifiles.Root` gives back for a node without a type.
CLASS_OF: dict[str | None, str] = {
    'icon': 'Icon', 'game_button': 'PushButton', 'vbox': 'VBoxLayout',
    'textbox': 'Textbox', 'widget': 'Widget', 'hbox': 'HBoxLayout', 'window': 'Window',
    'scrollarea': 'ScrollArea', 'editbox': 'Editbox', 'fixedgridbox': 'FixedGridBox',
    'flowcontainer': 'FlowContainer', 'container': 'Container', 'scrollbar': 'ScrollBar',
    'button_group': 'ButtonGroup', 'checkbutton': 'CheckButton',
    'progressbar': 'ProgressBar', 'dropDown': 'Dropdown', 'margin_widget': 'MarginWidget',
    'dynamicgridbox': 'DynamicGridBox', 'cameracontrolwidget': 'CameraControl',
    'overlappingitembox': 'OverlappingItemBox', 'zoomarea': 'ZoomArea',
    'portrait_button': '.?AVCGuiPortraitButton'}


def widget_children(node: guibuild.Node, root: guifiles.Root) -> list[guibuild.Node]:
    """The children of a node that can reach the live tree in file order, leaving out the tooltips
    the engine builds only on hover, with the scrollbar of a scroll area and the text a button
    carries in `buttonText` last, where the engine puts them.

    With the scrollbar first the ledger lost the source of eleven category buttons and all below
    them (30 August 2026); with `buttonText` where the file writes it, the 0x20 bit of the texts
    under 153 harvested buttons fitted that order on none and the order with it last on 147
    (15 December 2026)."""
    widgets, own_text = _children(node, root)
    if root(node['type']) == 'scrollarea' and len(widgets) > 1:
        widgets.sort(key=lambda child: root(child['type']) == 'scrollbar')
    return widgets + own_text


def _children(node: guibuild.Node, root: guifiles.Root) -> tuple[list[guibuild.Node], list[guibuild.Node]]:
    """(the widgets under a node through blocks that are not widgets, those of them a `buttonText`
    block brings), each in file order."""
    widgets: list[guibuild.Node] = []
    own_text: list[guibuild.Node] = []
    for child in node['children']:
        if child['type'] == 'tooltipwidget':
            continue
        if root(child['type']) in CLASS_OF:
            widgets.append(child)
            continue
        inner, text = _children(child, root)
        (own_text if child['type'] == guibuild.BUTTON_TEXT else widgets).extend(inner)
        own_text += text
    return widgets, own_text


def item_templates(node: guibuild.Node, root: guifiles.Root) -> set[int]:
    """Which of `widget_children(node)` a data model repeats: the widgets written inside an `item`
    block, by their id, whose repeat costs less (`REPEAT` against `REPEAT_OTHER`).

    On cost alone the header row of the treasury budget won over its item row, and six numbers
    landed on the header's keys (11 December 2026)."""
    out: set[int] = set()
    for child in node['children']:
        if child['type'] == 'tooltipwidget' or root(child['type']) in CLASS_OF:
            continue
        if child['type'] == 'item':
            out |= {id(inner) for inner in widget_children(child, root)}
        else:
            out |= item_templates(child, root)
    return out


PAIR, MISMATCH, REPEAT, REPEAT_OTHER, LIVE_ONLY, DISK_ONLY = 0.0, 3.0, 0.3, 0.4, 2.0, 1.0

# What wins when two moves cost the same: a real correspondence, a repeat before a gap, and a
# widget the game did not build before one the files do not describe. Left to `min`, the alphabet
# of the labels decided, and renaming them moved 34 texts between the tallies.
ORDER = {'pair': 0, 'repeat': 1, 'disk': 2, 'live': 3}


Row = list[tuple[guibuild.Node | None, recorded.Harvested]]

RESTACK = '[PdxGuiWidget.StackTop]'


def restacks(node: guibuild.Node) -> bool:
    """Does this widget put itself on top of its siblings when one of its states runs?"""
    return any(child['type'] == 'state' and any(value == RESTACK for _, value in child['attrs'])
               for child in node['children'])


def align_children(disk: list[guibuild.Node], live: list[recorded.Harvested], root: guifiles.Root,
                   items: frozenset[int] = frozenset()) -> Row:
    """The children of one widget aligned in file order, or with a widget that calls
    `PdxGuiWidget.StackTop` moved behind its siblings where that fits the live row better, file
    order winning a tie.

    In file order 669 of 1806 widgets of the holding view landed on a disk block once a district
    was pressed (2 December 2026)."""
    cost, out = align_row(disk, live, root, items)
    moved = True
    while moved:
        moved = False
        for child in [node for node in disk if restacks(node)]:
            behind = [node for node in disk if node is not child] + [child]
            again = align_row(behind, live, root, items)
            if again[0] < cost:
                disk, (cost, out), moved = behind, again, True
                break
    return out


def align_row(disk: list[guibuild.Node], live: list[recorded.Harvested], root: guifiles.Root,
              items: frozenset[int] = frozenset()) -> tuple[float, Row]:
    """Two rows of children laid against each other on class and order alone, with what it cost:
    a pair, a disk node the game did not build, a live node the files do not describe, which comes
    back paired with None, or one more live row of a template, cheaper for a node of `items`."""
    n, m = len(disk), len(live)
    cost = [[0.0] * (m + 1) for _ in range(n + 1)]
    came: list[list[str | None]] = [[None] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        cost[i][0], came[i][0] = cost[i - 1][0] + DISK_ONLY, 'disk'
    for j in range(1, m + 1):
        cost[0][j], came[0][j] = cost[0][j - 1] + LIVE_ONLY, 'live'
    for i in range(1, n + 1):
        on_disk = CLASS_OF.get(root(disk[i - 1]['type']))
        for j in range(1, m + 1):
            same = on_disk == live[j - 1]['class']
            again = REPEAT if id(disk[i - 1]) in items else REPEAT_OTHER
            best = min((cost[i - 1][j - 1] + (PAIR if same else MISMATCH), ORDER['pair'], 'pair'),
                       (cost[i - 1][j] + DISK_ONLY, ORDER['disk'], 'disk'),
                       (cost[i][j - 1] + (again if same else LIVE_ONLY),
                        ORDER['repeat' if same else 'live'], 'repeat' if same else 'live'))
            cost[i][j], came[i][j] = best[0], best[2]
    out: Row = []
    i, j = n, m
    while i or j:
        step = came[i][j]
        if step == 'pair':
            out.append((disk[i - 1], live[j - 1]))
            i -= 1
            j -= 1
        elif step == 'repeat':
            out.append((disk[i - 1], live[j - 1]))
            j -= 1
        elif step == 'disk':
            i -= 1
        else:
            out.append((None, live[j - 1]))
            j -= 1
    return cost[n][m], list(reversed(out))
