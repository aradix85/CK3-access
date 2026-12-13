"""Derives the field offsets of a widget object from the running game, and rechecks the stored
ones at every start.
"""
from collections.abc import Iterable

from product import (
    checking,
    layout,
    offsets,
    onscreen,
    search,
    speech,
    textfields,
    vtablemap,
    windowflags,
    wording,
)


def derive_all(pid: int) -> tuple[offsets.Fields, set[int]]:
    """Every field derived from a full scan, once per build, with the widgets the scan found to
    hold the tree against."""
    addresses, skips_of_scan = search.scan(0, 0)
    left_out = search.skipped(skips_of_scan)
    if not addresses:
        raise SystemExit('the scan found no widget at all; is the game already showing a screen? '
                         f'It {left_out or "skipped nothing"}')
    chunks, failed = search.chunks_of(addresses, layout.base_size(pid, addresses))
    if not chunks:
        raise SystemExit(f'the scan found {len(addresses)} widgets and not one of them can be read')
    width, height = onscreen.window_size(pid)

    f_parent = layout.parent_field(chunks, set(addresses))
    children_of = layout.children_from_parents(chunks, f_parent, set(addresses))
    f_count = layout.count_field(chunks, children_of)
    f_children = layout.child_field(chunks, children_of)
    roots = [a for a, b in chunks.items()
               if int.from_bytes(b[f_parent:f_parent + 8], 'little') not in addresses]
    f_size = layout.size_field(chunks, roots, width, height)
    f_position = layout.pos_field(chunks, f_parent, f_size)
    f_name = textfields.name_field(chunks, textfields.gui_text())
    f_text = textfields.text_field(textfields.text_boxes_of(addresses, pid), textfields.localization_text(), f_name)

    return ({'key': offsets.build_key(), 'parent': f_parent, 'children': f_children, 'count': f_count,
             'position': f_position, 'size': f_size, 'name': f_name, 'text': f_text,
             'objects': len(addresses), 'unreadable': failed, 'roots': len(roots), 'skipped': left_out},
            set(addresses))


def all_in_scan(nodes: Iterable[int], scanned: set[int], left_out: str) -> None:
    """Stops when a widget of the tree is missing from the full scan, which skips the channel's
    own stacks and memory without a cache.

    On two saves of 1.20 that memory held no vtable of a class in the exe (4 October 2026)."""
    missing = set(nodes) - scanned
    if missing:
        raise SystemExit(f'{len(missing)} widgets of the tree are not in the full scan, which '
                         f'{left_out or "skipped nothing"}; if the game was not paused, pause it and '
                         'start again, and otherwise the scan skips memory the game now uses')


def position_from_tree(pid: int, fields: offsets.Fields) -> tuple[offsets.Fields, int, dict[int, int]]:
    """The position field derived again from the live tree, which decides over the scan,
    with the root and the tree it walked.

    On 24 August 2026 the scan said +0x280 and the tree +0x118, which the recogniser
    confirms."""
    nodes: int = 1000
    offsets.configure_channel(fields)
    root, walked = search.quick_root(fields, pid)
    chunks, _ = search.chunks_of(list(walked)[:nodes], layout.base_size(pid, walked))
    from_tree = layout.pos_field(chunks, fields['parent'], fields['size'])
    if from_tree != fields['position']:
        print('position: the scan said +0x{:03X}, the tree says +0x{:03X}; the tree decides'.format(fields['position'], from_tree))
    out = fields.copy()
    out['position'] = from_tree
    return out, root, walked


def fields_for(pid: int, recheck: bool = True, player: bool = False) -> tuple[offsets.Fields, int, str]:
    """The path walked at every start, returning the fields, the root of the tree and what
    happened: the stored derivation rechecked unless `recheck` is off, a moved text or scale
    found alone, and everything derived again only when another check fails.

    Deriving everything took five minutes and twenty seconds on 1.21.0.3, too long for a player
    (her words, 21 November 2026)."""
    vtablemap.configure(pid)          # vtables first, or no scan finds anything
    onscreen.use_screen(pid)          # and the drawing area, which every geometric answer needs
    fields = offsets.kept()
    if fields:
        same = fields['key'] == offsets.build_key()
        offsets.configure_channel(fields)               # the walk below runs on these, not on defaults
        offsets.publish(fields)
        try:
            root, nodes = search.quick_root(fields, pid)
        except SystemExit:
            if same:
                raise
            root, nodes = 0, {}                 # the places of another build find no tree on this one
        if nodes and not recheck:
            return fields, root, 'stored derivation, not rechecked'
        defects = checking.verify(fields, root, nodes, pid) if nodes else ['no tree at the places of the last build']
        if not defects:
            moved = checking.found_alone(fields, root, nodes, pid)
            if moved or not same:
                fields['key'] = offsets.build_key()
                offsets.store(fields)
                offsets.configure_channel(fields)
            switch = checking.switch_defect(fields, nodes, pid)
            if switch:
                onscreen.use_switches(None, None, None)
                moved += f'; no switch says its state: {switch}'
            moved += checking.shortcut_place(fields, nodes, pid)
            return fields, root, ('stored derivation holds' if same else
                                  'the derivation of the last build holds on this one') + moved
        reason = 'stored derivation fails: ' + '; '.join(defects)
        # Both sentences say to press nothing: a window opened while the scan runs builds widgets the
        # scan never saw, and `all_in_scan` stops there. Measured 24 November 2026 on 1.21.0.3: the
        # player pressed F1 before she was asked, and 743 widgets of the tree were not in the scan.
        # No fault, so no sentence of failure: what it knew no longer holds, also in the main
        # menu, where nothing is loaded to check it against, and it finds its way again. The old
        # sentence was "long, ugly and crooked" (her words, 13 December 2026).
        if same:
            speech.output(wording.say('places_moved'))
    else:
        reason = 'no derivation for this version of the game'
    if not fields or not same:
        speech.output(wording.say('game_changed'))
    fields, scanned = derive_all(pid)
    fields, root, nodes = position_from_tree(pid, fields)
    all_in_scan(nodes, scanned, fields.get('skipped', ''))
    fields['scale'] = layout.scale_from_tree(fields, nodes, pid)
    fields, note = windowflags.with_visibility(pid, fields, root, player)
    offsets.store(fields)
    offsets.configure_channel(fields)
    offsets.publish(fields)
    note += checking.shortcut_place(fields, nodes, pid)
    left_out = f"; the scan {fields['skipped']}" if fields.get('skipped') else ''
    return fields, root, reason + ' - derived again' + note + left_out
