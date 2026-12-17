"""The record of one drawn window: every widget with every field, a capture, and what the
recogniser read back.
"""
import os
import re
import time

from product.derivation import offsets
from product.engine import geometry, onscreen, recorded, widgettree
from product.model import records
from product.reading import livewindow
from tools import ocr, windowgrab
from tools.ck3 import gamecontrol, harvestrecord, roundguard


def header(game: gamecontrol.Game, baseline: set[str]) -> harvestrecord.Header:
    """What every record of one round shares, read now: when, the build, the date, the bare
    screen, the player and the derivation."""
    player, player_name = records.player(game.pid)
    return {'measured': time.strftime('%Y-%m-%d %H:%M'), 'exe': offsets.build_key(),
            'game_date': roundguard.game_date(game.tree()), 'baseline': sorted(baseline),
            'player': player, 'player_name': player_name,
            'fields': {k: v for k, v in game.fields.items() if isinstance(v, int)}}


def capture(pid: int, name: str) -> harvestrecord.Capture:
    """The window as pixels and everything the recogniser reads in it, refused when smaller than the
    drawing area.

    Six of 26 captures came back at 1280x800 on 7 December 2026 while the tree stood at 1920x1200."""
    image, width, height = windowgrab.grab(pid)
    if (width, height) != onscreen.drawing_area():
        raise SystemExit(f'the capture of {name} is {width}x{height} where the drawing area is '
                         f"{'x'.join(map(str, onscreen.drawing_area()))}, so it is not kept")
    path = os.path.join(harvestrecord.OUT, name + '.jpg')
    image.convert('RGB').save(path, 'JPEG', quality=70)
    lines = ocr.read_image(image)
    return {'capture': os.path.basename(path), 'size': [width, height],
            'recognised': [{'rect': [line[0], line[1], line[2], line[3]], 'text': line[4]}
                           for line in lines]}


def _flat(text: str) -> str:
    return re.sub(r'[^a-z0-9]', '', text.lower())


def confirmed(tree: list[recorded.Harvested], clipped: set[str], lines: list[harvestrecord.Recognised],
              size: list[int]) -> tuple[int, int, int]:
    """(text boxes that should be on screen, how many the recogniser reads back, how many lie outside
    the drawing area), a witness the round measures as it runs.

    On 24 August 2026 the console stood over the left third and `character_window` confirmed 0
    of its 33 boxes."""
    width_limit, height_limit = size
    by_address = {w['address']: w for w in tree}
    boxes = seen = offscreen = 0
    for w in tree:
        if w['class'] not in widgettree.TEXT_CLASSES or not w['text'] or w['address'] in clipped:
            continue
        want = _flat(widgettree.strip_markup(w['text']))
        x, y, width, height = w['screen_rect']
        if not want or width <= 0 or height <= 0:
            continue
        # A hidden box is no more a miss than one at alpha zero.
        if not onscreen.shown_in_record(w, by_address):
            continue
        if x < 0 or y < 0 or x + width > width_limit or y + height > height_limit:
            offscreen += 1
            continue
        boxes += 1
        for line in lines:
            lx, ly, lw, lh = line['rect']
            if lx < x + width and x < lx + lw and ly < y + height and y < ly + lh:
                got = _flat(line['text'])
                if got and (got in want or want in got):
                    seen += 1
                    break
    return boxes, seen, offscreen


def beside(address: int, nodes: widgettree.Nodes, scales: geometry.Scales,
           classes: dict[int, str | None]) -> harvestrecord.Beside:
    """What only the harvest keeps of a widget."""
    return {'own_rect': list(nodes[address][1:5]), 'scale': list(scales[address]),
            'clipped': geometry.is_clipped(nodes, address, scales, classes)}


def settled(nodes: widgettree.Nodes, address: int) -> widgettree.Nodes:
    """The tree with the window at `address` as it stands once it stopped moving, an animation taken
    as it stands and a window that keeps changing stopping the round."""
    below, moving = widgettree.settled(address, 0.5, 10)
    if moving:
        if not widgettree.animation(moving):
            raise SystemExit(f'{address:x} was still moving after {len(moving)} reads')
        print(f'   {len(moving[-1])} widgets below {address:x} never stand still: an animation, recorded as it stands')
    return widgettree.grafted(nodes, address, below)


def record_window(game: gamecontrol.Game, name: str, nodes: widgettree.Nodes, header: harvestrecord.Header, route: str,
                  attempts: int, file: str | None, started: float, views: list[str]) -> harvestrecord.Record:
    """Everything this project can read of one drawn window, plus a capture, leaving it open."""
    windows = [a for a, k in nodes.items() if k[0] in game.window_classes]
    named = [a for a in windows if nodes[a][6] == name]
    address = onscreen.drawn_one(nodes, named, name)
    nodes = settled(nodes, address)
    tree, scales, classes = livewindow.window_tree(game, nodes, address)
    others = {one['address']: beside(int(one['address'], 16), nodes, scales, classes) for one in tree}
    seconds = round(time.time() - started, 1)
    # The console is how most of these windows were opened, and it is drawn over the left third
    # of the screen while it stands open. Leaving it there costs nothing in the tree and everything
    # in the capture, so it goes away for the length of the picture and comes back exactly as it
    # was - the baseline was taken in one console state and `close_window` compares against it.
    console = game.console_open(nodes)
    if console:
        game.set_console(False, nodes)
    picture = capture(game.pid, name)
    if console:
        game.set_console(True)
    boxes, seen, offscreen = confirmed(tree, {a for a, kept in others.items() if kept['clipped']}, picture['recognised'], picture['size'])
    return {**header, 'window': name, 'opened': True, 'attempts': attempts, 'file': file,
            'route': route, 'views': views, 'address': f'{address:x}', 'widgets': len(tree),
            'tree_size': len(nodes), 'seconds': seconds, 'tree': tree, 'beside': others, **picture,
            'boxes': boxes, 'confirmed': seen, 'offscreen': offscreen}
