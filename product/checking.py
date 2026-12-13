"""Checking a stored derivation against the running game, and finding again alone the fields
a start can.
"""
import struct
from collections.abc import Iterable

from product import (
    channel,
    hotkeys,
    layout,
    offsets,
    onscreen,
    search,
    textfields,
    widgettree,
    windowflags,
)


def _sample(nodes: Iterable[int], root: int) -> list[int]:
    """Spread across memory, so that one odd pool does not decide the outcome."""
    how_many: int = 200
    addresses = sorted(nodes)
    step = max(1, len(addresses) // how_many)
    choice = addresses[::step][:how_many]
    if root not in choice:
        choice.append(root)
    return choice


def _child_check(fields: offsets.Fields, root: int) -> tuple[int, int]:
    """(parents tested, misses) of the rule that a parent's child list holds exactly the widgets
    naming it as parent, reading only the two fields it tests.

    A whole object read from a root 816 bytes before unreadable memory failed, and a good
    derivation was turned down (4 October 2026)."""
    how_many: int = 20
    need = max(fields['children'] + 8, fields['count'] + 4)
    todo = [root]
    tested, misses = 0, 0
    while todo and tested < how_many:
        parent = todo.pop(0)
        b = channel.read(parent, need)
        if b is None:
            continue
        items = int.from_bytes(b[fields['children']:fields['children'] + 8], 'little')
        count = int.from_bytes(b[fields['count']:fields['count'] + 4], 'little')
        if not items or count == 0 or count * 8 > channel.READ_MOST:
            continue
        block = channel.read(items, count * 8)
        if block is None:
            misses += 1
            continue
        children = [int.from_bytes(block[i:i + 8], 'little') for i in range(0, len(block), 8)]
        for child in children:
            back = channel.read(child + fields['parent'], 8)
            if back is None or int.from_bytes(back, 'little') != parent:
                misses += 1
        todo.extend(children)
        tested += 1
    return tested, misses


def verify(fields: offsets.Fields, root: int, nodes: dict[int, int], pid: int) -> list[str]:
    """The defects of the stored derivation against the running game, on a sample, each found by a
    prediction that needs no eyesight; empty when it holds."""
    chunks, _ = search.chunks_of(_sample(nodes, root), _span(fields))
    window_width, window_height = onscreen.window_size(pid)
    defects: list[str] = []

    tested, misses = _child_check(fields, root)
    if tested < 5:
        defects.append('too few parents with children found to test against')
    elif misses:
        defects.append(f'child list and parent field contradict each other in {int(misses)} places')

    # The root is read for itself, with only the bytes this needs: in the sample it can fall out
    # unreadable, and this check then stood down without a word (4 October 2026, see _child_check).
    b, h = layout.pair(channel.read_known(root, fields['size'] + 8), fields['size'])
    if not layout.in_proportion(b, h, window_width, window_height):
        defects.append('the root is out of proportion with the drawing area '
                       f'({b:.0f}x{h:.0f} against window {int(window_width)}x{int(window_height)})')

    names = {t for t in (textfields.cstring(b, fields['name']) for b in chunks.values()) if t}
    if not textfields.gui_names(names, textfields.gui_text()):
        defects.append(f'fewer than {textfields.GUI_NAMES:.0%} of {len(names)} names appear in the gui files')

    defects.extend(_position_check(fields, nodes))
    defects.extend(_visibility_check(fields, chunks, nodes, pid))
    return defects


def _span(fields: offsets.Fields) -> int:
    """How much of an object a recheck reads: up to the end of the furthest field it tests."""
    return max(fields['parent'] + 8, fields['position'] + 8, fields['size'] + 8, fields['name'] + 32,
               fields.get('alpha', 0) + 4)


SHORTCUT_SAMPLE = 1500      # so many buttons the place of a shortcut is looked for on
SHORTCUT_NAMES = 10         # and so many different bindings they have to name there


def shortcut_field(buttons: list[int], bindings: set[str]) -> int | None:
    """Where a button holds the name of its shortcut: the one place where every string over
    the sample is a binding and at least `SHORTCUT_NAMES` differ, or None.

    On Harold, 1.21.1.1, only +824 passed, 2977 of 20983 buttons holding 160 different
    bindings there (12 December 2026)."""
    size, _ = search.object_size(buttons)
    chunks, _ = search.chunks_of(buttons[::max(1, len(buttons) // SHORTCUT_SAMPLE)], size)
    found: list[int] = []
    for offset in range(0, size - 32, 8):
        names = {text for text in (textfields.cstring(chunk, offset) for chunk in chunks.values()) if text}
        if len(names) >= SHORTCUT_NAMES and names <= bindings:
            found.append(offset)
    return found[0] if len(found) == 1 else None


def shortcut_place(fields: offsets.Fields, nodes: dict[int, int], pid: int) -> str:
    """Checks where a button keeps its shortcut, finds it again alone when the stored place
    fails, and publishes it; what happened as a clause, empty when it held."""
    buttons = [a for a, kind in widgettree.class_map(pid, nodes).items() if kind in hotkeys.BUTTONS]
    bindings = set(hotkeys.bound())
    if 'shortcut' in fields:
        names = set(hotkeys.names_at(buttons, fields['shortcut']).values())
        if names and names <= bindings:
            hotkeys.use_place(fields['shortcut'])
            return ''
    place = shortcut_field(buttons, bindings)
    hotkeys.use_place(place)
    if place is None:
        return ('; no button says its key: no single place in a button holds names the shortcut file binds, '
                f'among {len(buttons)} buttons')
    fields['shortcut'] = place
    offsets.store(fields)
    return f'; a button keeps the name of its shortcut at +0x{place:03X}'


def switch_defect(fields: offsets.Fields, nodes: dict[int, int], pid: int) -> str | None:
    """Why the places of a switch do not hold on this game, or None: every check button holds
    0 or 1 with both present, and draws the frame that byte plus one.

    Both held on 524 of 524 check buttons on 11 December 2026."""
    if 'checked' not in fields:
        return None
    checks = [a for a, kind in widgettree.class_map(pid, nodes).items() if kind == onscreen.CHECK_BUTTON]
    checked = channel.field_for(checks, fields['checked'])
    if set(checked.values()) != {0, 1}:
        return (f"the {len(checked)} check buttons hold {sorted(set(checked.values()))[:6]} at "
                f"+0x{fields['checked']:03X}, not 0 on some and 1 on others")
    pictures = channel.field_for(checks, fields['picture'], 8)
    frames = channel.field_for(set(pictures.values()), fields['button_frame'], 4)
    wrong = sum(1 for a, bit in checked.items() if frames.get(pictures.get(a, 0)) != bit + 1)
    if wrong:
        return f'{wrong} of the {len(checked)} check buttons draw another frame than their byte says'
    return None


def _position_check(fields: offsets.Fields, nodes: Iterable[int]) -> list[str]:
    """Is the stored position offset still a position, with many different values and the
    children of one parent not stacked on one spot?

    Without this check three wrong position offsets passed `verify`, +0x280 holding 29
    values over a thousand widgets against 886."""
    how_many: int = 800
    chunks, _ = search.chunks_of(list(nodes)[:how_many], _span(fields))
    if not chunks:
        return ['nothing could be read from the tree to check the position offset against']
    holds, distinct, families = layout.position_like(chunks, fields['parent'], fields['position'])
    if not holds:
        return [(f"position at +0x{fields['position']:03X} does not behave like one: {int(distinct)} distinct values, {'no' if families is None else f'{families:.2f}'} of families "
                 'spread their children')]
    return []


def _scale_check(fields: offsets.Fields, nodes: dict[int, int], root: int) -> list[str]:
    """Is the stored scale offset still the own scale, the scale from above beside it being the
    product of the parent's two on the widgets of a sample?"""
    if 'scale' not in fields:
        return ['no scale offset in the stored derivation']
    parents = {a: p for a, p in channel.field_for(_sample(nodes, root), fields['parent'], 8).items()
               if p in nodes}
    scales = onscreen.scales_for(set(parents) | set(parents.values()))
    pairs = [(scales[a][1], scales[p][0] * scales[p][1]) for a, p in parents.items()
             if a in scales and p in scales]
    held = sum(1 for above, expected in pairs if abs(above - expected) < 1e-4)
    if len(pairs) < 20 or held < 0.99 * len(pairs):
        return [(f"the scale at +0x{fields['scale']:03X} does not behave like one: the scale from "
                 f"above is the product of the parent's in {held} of {len(pairs)} widgets")]
    return []


def found_alone(fields: offsets.Fields, root: int, nodes: dict[int, int], pid: int) -> str:
    """Finds again alone, in seconds, the text of a text box and the scale where they moved; what
    it found as a clause, empty when both hold."""
    moved = ''
    if _text_check(fields, nodes, pid):
        fields['text'] = textfields.text_field(textfields.text_boxes_of(nodes, pid), textfields.localization_text(), fields['name'])
        moved += f"; the text moved to +0x{fields['text']:03X}"
    if _scale_check(fields, nodes, root):
        fields['scale'] = layout.scale_from_tree(fields, nodes, pid)
        offsets.publish(fields)
        moved += f"; the scale found at +0x{fields['scale']:03X}"
    return moved


def _visibility_check(fields: offsets.Fields, chunks: dict[int, bytes], nodes: dict[int, int],
                      pid: int) -> list[str]:
    """Rechecks the two visibility offsets without touching the game: alpha a fraction on
    every widget, and the flag a small bit pattern with the hiding bit on some window.

    On ordinary widgets the offset of the flag holds something else (24 August 2026)."""
    if 'alpha' not in fields or 'flag' not in fields:
        return ['no visibility offsets in the stored derivation']
    # Publish the candidate before testing it: `flags_for` reads the offset from there, and this is
    # the one under test. If it turns out wrong, `fields_for` derives again and publishes that.
    offsets.publish(fields)
    defects: list[str] = []
    alphas = [struct.unpack_from('<f', b, fields['alpha'])[0] for b in chunks.values()]
    if not alphas or any(a < 0.0 or a > 1.0 for a in alphas) or 1.0 not in alphas:
        defects.append('alpha at +0x{:03X} is not a fraction across the sample'.format(fields['alpha']))

    window_classes = windowflags.window_classes_of(pid)
    windows = [a for a, vtable in nodes.items() if vtable in window_classes][:400]
    values = list(onscreen.flags_for(windows).values())
    if not values:
        defects.append('no window object could be read at +0x{:03X}'.format(fields['flag']))
    elif any(v & ~0x3F for v in values):
        defects.append('the window flag at +0x{:03X} carries bits it never carries ({})'.format(fields['flag'], sorted({f'0x{v:02X}' for v in values})[:6]))
    elif not any(v & onscreen.HIDDEN for v in values):
        defects.append('not one window carries the bit that hides at +0x{:03X}, among {} windows'.format(fields['flag'], len(values)))
    return defects


def _text_check(fields: offsets.Fields, nodes: dict[int, int], pid: int) -> list[str]:
    """Do the text boxes of the tree still hold texts at the stored text offset?

    On 1.21.0.3 the text boxes of Harold held no string at +0x390, where 1.20 kept the text,
    and 32 distinct texts at +0x450 (21 November 2026)."""
    blocks = channel.readmany([a + fields['text'] for a in textfields.text_boxes_of(nodes, pid)], 32)
    texts = {t for t in (textfields.cstring(b, 0) for b in blocks.values()) if t}
    if len(texts) < 5:
        return [f"the text boxes hold {len(texts)} distinct texts at +0x{fields['text']:03X}"]
    return []
