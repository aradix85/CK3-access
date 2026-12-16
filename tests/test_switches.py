"""The state of a switch, without the game: where it is derived from, and how it is said.

Measured 11 December 2026 on Ghur played, 1.21.1.1: a check button keeps 0 or 1 in one byte and
draws frame 1 or 2 with it, an icon holds the frame its gui file writes behind the pointer to its
picture, and a second byte runs together with a number behind another pointer without being the
state - which is why the pointer is anchored first.
"""
import pytest

from product.disk import guibuild
from product.engine import onscreen, recorded
from product.reading import buttons, controls, reading, units
from tools.ck3 import readout, switches

PICTURE, ICON_FRAME, BUTTON_FRAME, CHECKED = 200, 228, 284, 300


def widget(pointer: int, size: int = switches.SPAN) -> bytearray:
    own = bytearray(size)
    own[PICTURE:PICTURE + 8] = pointer.to_bytes(8, 'little')
    return own


def picture(place: int, frame: int) -> bytes:
    far = bytearray(switches.FAR)
    far[8:12] = (1).to_bytes(4, 'little')               # a place that always holds 1
    far[place:place + 4] = frame.to_bytes(4, 'little')
    return bytes(far)


def icons(frames: list[int]) -> tuple[dict[int, int], dict[int, bytes], dict[int, bytes]]:
    literal = {0x1000 + n: frame for n, frame in enumerate(frames)}
    memory = {0x20000 + 0x1000 * n: picture(ICON_FRAME, frame) for n, frame in enumerate(frames)}
    own = {address: bytes(widget(0x20000 + 0x1000 * n)) for n, address in enumerate(literal)}
    return literal, own, memory


def test_the_picture_is_the_pointer_behind_which_every_icon_holds_its_literal_frame() -> None:
    literal, own, memory = icons([1, 2, 3, 4, 5] * 12)
    assert switches.anchor(literal, own, lambda addresses: {a: memory[a] for a in addresses}) == (PICTURE, ICON_FRAME)


def test_icons_that_all_name_one_frame_anchor_nothing() -> None:
    literal, own, memory = icons([1] * 60)
    with pytest.raises(SystemExit, match='too few'):
        switches.anchor(literal, own, lambda addresses: {a: memory[a] for a in addresses})


def checks(states: list[int], shadow: bool) -> tuple[dict[int, bytes], dict[int, bytes]]:
    own: dict[int, bytes] = {}
    far: dict[int, bytes] = {}
    for n, state in enumerate(states):
        chunk = widget(0x30000 + n, 512)
        chunk[CHECKED] = state
        chunk[CHECKED - 3] = n % 2                       # a byte that is 0 or 1 and is not the state
        behind = bytearray(picture(BUTTON_FRAME, state + 1))
        if shadow:
            behind[400:404] = (n % 2 + 1).to_bytes(4, 'little')
        own[n], far[n] = bytes(chunk), bytes(behind)
    return own, far


def test_checked_is_the_one_byte_that_runs_with_the_frame() -> None:
    assert switches.switch_place(*checks([1, 1, 0, 1, 0, 0, 1], shadow=False)) == (CHECKED, BUTTON_FRAME)


def test_two_pairs_that_run_together_are_refused() -> None:
    with pytest.raises(SystemExit, match='2 pairs'):
        switches.switch_place(*checks([1, 1, 0, 1, 0, 0, 1], shadow=True))


def test_no_state_is_read_while_the_places_are_unknown() -> None:
    onscreen.use_switches(None, None, None)
    assert onscreen.switches_for([1, 2], {1: 'CheckButton', 2: 'PushButton'}) == ({}, {})


def unit(text: str, rect: list[float], side: str | None = None, chosen: bool = False) -> units.Unit:
    return {'text': text, 'model': None, 'models': (), 'rows': (), 'fills': None, 'name': '', 'state': None,
            'explain': None, 'address': text, 'parent': 'grid', 'rect': rect, 'label_side': side, 'chosen': chosen}


def test_a_check_button_joins_the_text_on_its_line_whichever_side_it_stands() -> None:
    found = [unit('Show nudity', [620, 885, 250, 33]), unit('checked', [875, 888, 24, 24], controls.EITHER),
             unit('not checked', [100, 940, 24, 24], controls.EITHER), unit('Raid', [130, 938, 80, 30]),
             unit('checked', [875, 1100, 24, 24], controls.EITHER)]
    said = [line['say'] for line in reading.sentences(found, 'no such window')]
    assert said == ['Show nudity, checked', 'Raid, not checked', 'checked']


def test_a_choice_and_a_number_join_the_label_on_their_left_and_no_other() -> None:
    found = [unit('Autosave Interval', [620, 295, 250, 33]), unit('Every year', [870, 295, 200, 32], controls.LEFT),
             unit('Pan Speed', [620, 596, 250, 33]), unit('50%', [1180, 599, 30, 21], controls.LEFT),
             unit('Select Saved Filter', [100, 700, 200, 32], controls.LEFT), unit('Delete preset', [320, 700, 120, 32])]
    said = [line['say'] for line in reading.sentences(found, 'no such window')]
    assert said == ['Autosave Interval, Every year', 'Pan Speed, 50%', 'Select Saved Filter', 'Delete preset']


def node(address: str, parent: str, kind: str) -> recorded.Harvested:
    return {'address': address, 'parent': parent, 'depth': 0, 'index': 0, 'class': kind, 'name': '', 'text': None,
            'own_rect': [0, 0, 0, 0], 'screen_rect': [0, 0, 0, 0], 'scale': [1, 1], 'alpha': 1.0, 'state': 0,
            'clipped': False}


def test_the_choice_of_a_dropdown_is_a_value_and_an_entry_of_an_open_one_is_not() -> None:
    tree = [node('drop', 'row', 'Dropdown'), node('button', 'drop', 'PushButton'), node('choice', 'button', 'Textbox'),
            node('list', 'drop', 'ScrollArea'), node('pick', 'list', 'PushButton'), node('entry', 'pick', 'Textbox'),
            node('row', 'top', 'Container'), node('bar', 'row', 'ScrollBar'), node('number', 'row', 'Textbox'),
            node('down', 'bar', 'PushButton'), node('track', 'bar', 'PushButton'), node('up', 'bar', 'PushButton'),
            node('title', 'top', 'Textbox')]
    for name, x, width in (('down', 870, 20), ('track', 890, 260), ('up', 1150, 20)):
        next(one for one in tree if one['address'] == name)['screen_rect'] = [x, 600, width, 20]
    tree[5]['text'] = 'Every month'
    by_address = {one['address']: one for one in tree}
    by_parent: dict[str, list[recorded.Harvested]] = {}
    for one in tree:
        by_parent.setdefault(one['parent'], []).append(one)
    acts = {name: controls.control(by_address[name], by_address, by_parent) for name in ('choice', 'entry', 'number', 'title')}
    assert acts == {'choice': {'press': 'button', 'opens': 'button', 'dropdown': 'drop'}, 'entry': None,
                    'number': {'lower': 'down', 'higher': 'up'}, 'title': None}
    assert controls.entries({'tree': tree}, 'drop') == [('Every month', 'pick')]


def test_a_group_is_the_largest_box_with_one_cluster_of_lines_in_it() -> None:
    """A council: a title, then two councillors, each a box with name and post and a skill beside it."""
    tree = [node('window', 'top', 'Window'), node('title', 'window', 'Textbox'), node('body', 'window', 'Widget')]
    lines: list[reading.Line] = [{'say': 'Council', 'explain': None, 'address': 'title'}]
    for who in ('a', 'b'):
        tree += [node(who, 'body', 'Widget'), node(who + ' names', who, 'VBoxLayout'),
                 node(who + ' post', who + ' names', 'Textbox'), node(who + ' name', who + ' names', 'Textbox'),
                 node(who + ' skill', who, 'Textbox')]
        lines += [{'say': who + part, 'explain': None, 'address': who + part} for part in (' post', ' name', ' skill')]
    lines.insert(4, {'say': '2 items:', 'explain': None, 'opens': True})      # a list counted inside the second group
    assert reading.stops(lines, {'tree': tree}) == [0, 1, 4]


def source(**attrs: str) -> guibuild.Node:
    return {'type': None, 'attrs': list(attrs.items()), 'children': []}


def task(frame: int | None, glow_state: int, frames: dict[str, str]) -> bool:
    """A button with `down`, a frame and an icon beside it whose `visible` is the same condition."""
    tree = [node('holder', 'top', 'Widget'), node('glow', 'holder', 'Icon'), node('button', 'holder', 'PushButton')]
    tree[1]['state'], tree[2]['frame'] = glow_state, frame
    by_address = {one['address']: one for one in tree}
    source_of: dict[int, guibuild.Node | None] = {id(tree[1]): source(visible='[Task.IsActive]'),
                                                id(tree[2]): source(down='[Task.IsActive]', **frames)}
    return buttons.button_down(tree[2], by_address, {'holder': tree[1:], 'top': tree[:1]}, source_of)


def test_a_button_is_down_by_its_frame_or_where_that_says_nothing_by_the_widget_beside_it() -> None:
    clear = {'upframe': '1', 'downframe': '4'}
    same = {'upframe': '1', 'downframe': '1'}
    assert task(4, onscreen.HIDDEN, clear)              # the frame says it
    assert not task(1, onscreen.HIDDEN, clear)
    assert not task(1, 0, clear)                        # the frame says up, whatever shows beside it
    assert task(1, 0, same)                             # the frame says nothing, the glow is shown
    assert not task(1, onscreen.HIDDEN, same)
    assert task(None, 0, clear)                         # a record from before the frame was read


def test_a_record_from_before_the_state_was_kept_says_so() -> None:
    old: recorded.Harvested = {'address': 'a', 'parent': 'top', 'class': 'PushButton'}  # type: ignore[typeddict-item]
    new: recorded.Harvested = {**old, 'frame': None, 'checked': None}
    newest: recorded.Harvested = {**new, 'shortcut': None}
    assert readout.not_kept({'tree': [old]}) == [readout.NO_STATE, readout.NO_KEYS]  # type: ignore[typeddict-item]
    assert readout.not_kept({'tree': [new]}) == [readout.NO_KEYS]  # type: ignore[typeddict-item]
    assert readout.not_kept({'tree': [newest]}) == []  # type: ignore[typeddict-item]


def test_a_text_on_a_button_that_is_down_says_selected() -> None:
    assert reading.spoken(unit('Game', [600, 150, 240, 48], chosen=True)) == 'Game, selected'
    assert reading.spoken(unit('Graphics', [840, 150, 240, 48])) == 'Graphics'
