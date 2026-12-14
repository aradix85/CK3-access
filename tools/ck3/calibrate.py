"""Calibration: does what we read out of the game match what the save says, each source apart, so
that after a patch the broken one shows.

Usage:
    python -m tools.ck3.calibrate <pid> [<number of characters>] [<save>]

The answer key is the newest manual save, or the one named by any part of its name. Recognition is
held against the widget tree, the game model against the save over characters spread across the
whole database; the fields of `answerkey.RECOMPUTED_ON_LOAD` need a save written from the state
now loaded, and are reported apart.
"""
import os
import struct
import sys

from product.derivation import derive, textfields
from product.engine import channel, geometry, onscreen, widgettree
from product.model import records
from product.model.records import BEHIND, BLOCK, names_of, records_for, value_of
from product.voice import terminal
from tools.ck3 import modelcheck, savegame
from tools.ck3.answerkey import RECOMPUTED_ON_LOAD, REFRESHED_BY_MONTH, answer_key, to_fixed


def text_boxes(nodes: widgettree.Nodes) -> list[int]:
    """The addresses of the text boxes, found through the vtable whose texts stand in the
    localization files, which differs per build."""
    translation = textfields.localization_text()
    hit: dict[int, int] = {}
    for vtable, *_, text in nodes.values():
        clean = widgettree.strip_markup(text)
        if len(clean) > 3 and clean in translation:
            hit[vtable] = hit.get(vtable, 0) + 1
    if not hit:
        raise SystemExit('not a single widget text appears in the localization files')
    best = max(hit, key=hit.__getitem__)
    return [a for a, w in nodes.items() if w[0] == best and w[7].strip()]


def _flat(text: str) -> str:
    """For comparison: widget text glues markup fragments together without a space."""
    return ''.join(text.split()).lower()


def test_ocr(pid: int, nodes: widgettree.Nodes, addresses: list[int]) -> tuple[int, int, int, list[str]]:
    """Reads every text box on screen and puts it beside the widget text, counting a box only where
    a reading of the whole screen witnesses the same text over it.

    By alpha alone 23 of 63 boxes were those of a covered window (29 July 2026)."""
    from tools import boxreader, ocr, windowgrab
    screenshot, _box_width, _high = windowgrab.grab(pid)
    lines = ocr.read_image(screenshot)

    ok, total, covered = 0, 0, 0
    misses: list[str] = []
    scales = geometry.scales_for(list(nodes))
    for address in addresses:
        _vtable, _dx, _dy, width, height, _parent, _name, text = nodes[address]
        if width < 4 or height < 4 or not onscreen.is_visible(nodes, address):
            continue
        x, y = geometry.screen_pos(nodes, address, scales)
        width, height = geometry.screen_size(nodes, address, scales)
        x, y, b, h = int(x), int(y), int(width), int(height)
        truth = widgettree.strip_markup(text)
        witness = [r for r in lines
                   if not (x + b < r[0] or r[0] + r[2] < x or y + h < r[1] or r[1] + r[3] < y)
                   and _flat(truth) in _flat(r[4])]
        if not witness:
            covered += 1
            continue
        read_text, confidence = boxreader.read_box_conf(screenshot, x, y, b, h)
        total += 1
        if _flat(read_text) == _flat(truth):
            ok += 1
        elif len(misses) < 5:
            misses.append(f'{truth!r} read as {read_text!r} (confidence {confidence:.2f})')
    return ok, total, covered, misses


def compare(pid: int, save_path: str, count: int = 400) -> tuple[
        dict[str, tuple[int, int]], int, int, list[str], int]:
    """Every derived field of many characters laid beside the save, with per field how often memory
    and save agree."""
    model, _starts, blocks = records._layout(pid)
    slots = blocks * BLOCK
    rows = answer_key(save_path)
    handles = sorted(rows)[::max(1, len(rows) // count)][:count]
    good, wrong = records_for(pid, handles)
    pointers = {p['pointer'] for p in model.get('indirect', {}).values()}
    blocks_read: dict[int, tuple[dict[int, int], dict[int, bytes]]] = {}
    for pointer in pointers:
        targets = {h: struct.unpack_from('<Q', c, pointer)[0] for h, c in good.items()}
        blocks_read[pointer] = (targets, channel.readmany(sorted(set(targets.values())), BEHIND))

    counters: dict[str, tuple[int, int]] = {}
    misses: list[str] = []
    names = names_of(good, model['name']['offset']) if 'name' in model else {}
    for handle, chunk in good.items():
        live: dict[str, int | float | str] = {}
        if handle in names:
            live['name'] = names[handle]
        for field, offset in model['fields'].items():
            live[field] = struct.unpack_from('<i', chunk, offset)[0]
        for field, place in model.get('indirect', {}).items():
            targets, chunks = blocks_read[place['pointer']]
            block = chunks.get(targets[handle])
            if block is not None:
                live[field] = value_of(block, place['offset'], place['form'])
        for field, text in rows[handle].items():
            if text is None or field not in live or live[field] is None:
                continue
            behind = model.get('indirect', {}).get(field)
            form = behind['form'] if behind else 'int32'
            if field == 'name':
                # The record holds the name in the form the save writes, `SU_rI_` and not `Sūrī`,
                # for all 73 substituted names of 400 characters (29 August 2026).
                agrees = live[field] == text
            elif form.startswith('fixed'):
                agrees = live[field] == to_fixed(text)
            elif '.' in text:
                continue
            else:
                agrees = live[field] == int(text)
            ok, total = counters.get(field, (0, 0))
            counters[field] = (ok + (1 if agrees else 0), total + 1)
            if not agrees and len(misses) < 5:
                misses.append(f'{field} of character {int(handle)}: memory {live[field]}, save {text}')
    return counters, len(good), wrong, misses, slots


def main(pid: int, count: int = 400, *, save: str | None = None) -> None:
    # The answer key is the newest readable save unless one is named by any part of its name; for
    # `RECOMPUTED_ON_LOAD` it has to be written from the state now loaded.
    path = savegame.named(save) if save else savegame.newest_readable_save()
    print(f'answer key: {os.path.basename(path)}')

    _, root, _ = derive.fields_for(pid)
    nodes = widgettree.widgets(root)
    print(f'widget tree: {len(nodes)} nodes')

    ok, total, covered, misses = test_ocr(pid, nodes, text_boxes(nodes))
    print(f'recognition against widget tree: {int(ok)} of {int(total)} confirmed boxes '
          f'({int(covered)} rejected: covered or not drawn)')
    for line in misses:
        print(f'   {line}')

    counters, read, wrong, misses, places = compare(pid, path, count)
    blocks = places // records.BLOCK
    print(f'game model: {int(read)} characters read across {int(blocks)} blocks, {int(wrong)} slots reused or unreadable')
    for field, (g, t) in sorted(counters.items()):
        why = ('   recomputed on load' if field in RECOMPUTED_ON_LOAD
               else '   refreshed by month' if field in REFRESHED_BY_MONTH else '')
        print(f'   {field!s:<24} {int(g)} of {int(t)}{why}')
    for line in misses:
        print(f'   {line}')
    # Which field moved; one recomputed on load or refreshed by month points at the answer key or
    # the state instead, and is called out apart.
    shifted = [f'{f} ({int(t - g)} wrong)' for f, (g, t) in sorted(counters.items())
               if g < t and f not in RECOMPUTED_ON_LOAD + REFRESHED_BY_MONTH]
    stale = [f'{f} ({int(t - g)} wrong)' for f, (g, t) in sorted(counters.items())
             if g < t and f in RECOMPUTED_ON_LOAD]
    young = [f'{f} ({int(t - g)} wrong)' for f, (g, t) in sorted(counters.items())
             if g < t and f in REFRESHED_BY_MONTH]
    print('   %s' % ('fields that disagree with the save: ' + ', '.join(shifted) if shifted
                     else 'every field that survives a load agrees with the save'))
    if young:
        print("   refreshed on each character's own day of the month, so on a state that has not run a "
              'month this points at the state rather than at a moved field: {}'.format(', '.join(young)))
    if stale:
        print('   these are recomputed around loading, so this points at the answer key rather '
              'than at a moved field: {}'.format(', '.join(stale)))
        print('   write a save from the state now loaded and hand that one in instead')
    defects = modelcheck.check(pid)
    print('   the derivation itself %s'
          % ('holds against the running game' if not defects else 'has defects: '
             + '; '.join(defects)))


if __name__ == '__main__':
    terminal.utf8()
    given = sys.argv[1:]
    named = given.pop() if given and not given[-1].isdigit() else None
    main(int(given[0]), *[int(a) for a in given[1:]], save=named)
