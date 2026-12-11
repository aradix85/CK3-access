"""The state of a switch, without the game: where it is derived from, and how it is said.

Measured 11 December 2026 on Ghur played, 1.21.1.1: a check button keeps 0 or 1 in one byte and
draws frame 1 or 2 with it, an icon holds the frame its gui file writes behind the pointer to its
picture, and a second byte runs together with a number behind another pointer without being the
state - which is why the pointer is anchored first.
"""
import pytest

from tools.ck3 import onscreen, reading, switches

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


def unit(text: str, rect: list[float], switch: bool = False, chosen: bool = False) -> reading.Unit:
    return {'text': text, 'model': None, 'models': (), 'rows': (), 'fills': None, 'name': '', 'state': None,
            'explain': None, 'address': text, 'parent': 'grid', 'rect': rect, 'switch': switch, 'chosen': chosen}


def test_a_check_button_joins_the_text_on_its_line_whichever_side_it_stands() -> None:
    found = [unit('Show nudity', [620, 885, 250, 33]), unit(reading.CHECKED, [875, 888, 24, 24], switch=True),
             unit(reading.UNCHECKED, [100, 940, 24, 24], switch=True), unit('Raid', [130, 938, 80, 30]),
             unit(reading.CHECKED, [875, 1100, 24, 24], switch=True)]
    said = [line['say'] for line in reading.sentences(found, 'no such window')]
    assert said == ['Show nudity, checked', 'Raid, not checked', 'checked']


def test_a_text_on_a_button_that_is_down_says_selected() -> None:
    assert reading.spoken(unit('Game', [600, 150, 240, 48], chosen=True)) == 'Game, selected'
    assert reading.spoken(unit('Graphics', [840, 150, 240, 48])) == 'Graphics'
