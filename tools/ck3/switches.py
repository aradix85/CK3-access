r"""Derives where a switch keeps its state: the frame a button draws and the byte of a check button.

Two steps, and no click (measured 11 December 2026 on Ghur played, 1.21.1.1,
`brief\zichtbaarheid.md`):
  1. the pointer from a widget to what it draws is anchored to the gui files: an icon whose file
     writes `frame` as a number holds that number behind one pointer, at one place (`anchor`);
  2. behind that same pointer there is, over every check button of the tree, exactly one pair of
     an own byte that is 0 or 1 and a number that is 1 or 2 which run together (`switch_place`).
Without the first step the second is not unique: another byte runs together with a number behind
four other pointers, and it is not the state.

The places go into `reports\fields.json` beside the others; every start rechecks them with the
predictions of step two (`checking.switch_defect`). This module is the research side and is not on
the reader's route.

Usage:  python -m tools.ck3.switches <pid>     with a game loaded; it opens the character window
"""
import collections
import sys
import time
from collections.abc import Callable

from product.derivation import checking, offsets, search, windowflags
from product.disk import guimap
from product.engine import channel, onscreen, widgettree
from product.reading import livewindow, pairing, widgets

SPAN = 1024         # how far into an icon the pointer is looked for
FAR = 512           # and how far behind a pointer the frame
ICONS = 50          # at least this many icons with a literal frame,
FRAMES = 3          # naming at least this many different frames
POINTER = range(0x10000, 1 << 47)


def literal_frames(paired: list[pairing.Paired]) -> dict[int, int]:
    """Icon -> the frame its gui file writes as a number. Hidden ones count: the frame is set when
    the icon is built, not when it is drawn."""
    found: dict[int, int] = {}
    for source, built, _ in paired:
        if source is None or built['class'] != 'Icon':
            continue
        frames = [str(value).strip() for key, value in source['attrs'] if key == 'frame']
        if frames and frames[-1].isdigit():
            found[int(built['address'], 16)] = int(frames[-1])
    return found


def anchor(literal: dict[int, int], own: dict[int, bytes],
           behind: Callable[[list[int]], dict[int, bytes]]) -> tuple[int, int]:
    """(where a widget points at what it draws, where an icon keeps its frame behind that).

    `own` is the first `SPAN` bytes of every icon in `literal`, and `behind` reads `FAR` bytes at
    each of a list of addresses. The place has to hold the literal frame of every icon, and no
    other place may come near: a place that always holds 1 matches every icon whose frame is 1,
    which is why the icons have to name several frames. On 11 December 2026: 1137 of 1137 at the
    place, 417 at the next.
    """
    if len(literal) < ICONS or len(set(literal.values())) < FRAMES:
        raise SystemExit(f'{len(literal)} icons with a literal frame, naming {len(set(literal.values()))} '
                         f'different frames: too few to anchor on')
    hits: collections.Counter[tuple[int, int]] = collections.Counter()
    for offset in range(0, SPAN - 8, 8):
        pointers = {a: int.from_bytes(own[a][offset:offset + 8], 'little') for a in literal}
        if not all(pointer in POINTER for pointer in pointers.values()):
            continue
        far = behind(sorted(set(pointers.values())))
        for place in range(0, FAR - 4, 4):
            hits[(offset, place)] = sum(
                1 for a, frame in literal.items()
                if pointers[a] in far and int.from_bytes(far[pointers[a]][place:place + 4], 'little') == frame)
    ranked = hits.most_common(2)
    if not ranked or ranked[0][1] < len(literal) or (len(ranked) > 1 and ranked[1][1] == ranked[0][1]):
        raise SystemExit(f'no single place holds the literal frame of all {len(literal)} icons: {ranked}')
    return ranked[0][0]


def switch_place(own: dict[int, bytes], far: dict[int, bytes]) -> tuple[int, int]:
    """(the byte of a check button that says checked, where a button keeps its frame behind its
    picture).

    `own` is every check button's own bytes and `far` the bytes behind its picture. Exactly one
    pair of an own byte that is 0 on some and 1 on others, and a number behind that is 1 on some
    and 2 on others, may run together on every check button.
    """
    size = min(len(chunk) for chunk in own.values())
    bits = [o for o in range(size) if {chunk[o] for chunk in own.values()} == {0, 1}]
    frames = [p for p in range(0, FAR - 4, 4)
              if {int.from_bytes(far[a][p:p + 4], 'little') for a in own} == {1, 2}]
    pairs = [(o, p) for o in bits for p in frames
             if all(int.from_bytes(far[a][p:p + 4], 'little') == own[a][o] + 1 for a in own)]
    if len(pairs) != 1:
        raise SystemExit(f'{len(pairs)} pairs of a byte and a frame run together over {len(own)} check buttons, '
                         f'where one has to: {pairs[:6]}')
    return pairs[0]


def derive_places(game: livewindow.Game) -> tuple[int, int, int, int]:
    """(picture, icon frame, button frame, checked) of the running game, with the character window
    opened for its icons and shut again."""
    channel.ask(f'sendkey {windowflags.KEY}')
    for _ in range(20):
        time.sleep(0.5)
        nodes = game.tree()
        windows = [a for a, k in nodes.items() if k[0] in game.window_classes and k[6] == windowflags.SUBJECT]
        if onscreen.shown(nodes, windows):
            break
    else:
        raise SystemExit(f'{windowflags.SUBJECT} did not open on its key, so there are no icons to anchor on')
    record, nodes, _, _ = livewindow.record(game, windowflags.SUBJECT, None, nodes)
    table, local, known, root = guimap.tables()
    paired = pairing.pairs(windowflags.SUBJECT, table, local, known, root, record,
                           widgets.expansion(windowflags.SUBJECT, table, local, known))
    literal = literal_frames(paired)
    picture, icon_frame = anchor(literal, channel.readmany(literal, SPAN),
                                 lambda addresses: channel.readmany(addresses, FAR))
    print(f'{len(literal)} icons with a literal frame: a widget points at its picture at +{picture}, '
          f'and an icon keeps its frame at +{icon_frame} behind it')

    classes = widgettree.class_map(game.pid, {a: k[0] for a, k in nodes.items()})
    checks = [a for a, kind in classes.items() if kind == onscreen.CHECK_BUTTON]
    size, _ = search.object_size(checks)
    own = channel.readmany(checks, size)
    pictures = {a: int.from_bytes(chunk[picture:picture + 8], 'little') for a, chunk in own.items()}
    behind = channel.readmany(set(pictures.values()), FAR)
    far = {a: behind[pointer] for a, pointer in pictures.items()}
    checked, button_frame = switch_place(own, far)
    print(f'{len(own)} check buttons: checked is the byte at +{checked}, and a button keeps its frame '
          f'at +{button_frame} behind its picture')
    channel.ask('sendkey 27')
    return picture, icon_frame, button_frame, checked


def renew(game: livewindow.Game) -> str:
    """Derive the four places on the running game, store them, and say whether they moved."""
    fields = game.fields
    before = (fields.get('picture'), fields.get('icon_frame'), fields.get('button_frame'), fields.get('checked'))
    now = derive_places(game)
    fields['picture'], fields['icon_frame'], fields['button_frame'], fields['checked'] = now
    defect = checking.switch_defect(fields, {a: k[0] for a, k in game.tree().items()}, game.pid)
    if defect:
        raise SystemExit(f'derived, and the check of every start turns it down: {defect}')
    offsets.store(fields)
    return ('the four places of a switch stand where they stood' if now == before else
            f'the places of a switch are {now}, where they were {before}') + ', and the check of every start holds'


if __name__ == '__main__':
    print(renew(livewindow.Game(int(sys.argv[1]))))
