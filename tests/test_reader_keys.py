"""Which key does what in the key loop, with the modifiers the hook reports.

The hook names a key with what is held: ctrl+up is another key than up, so it stays with the game
and counts as a key of the game. A modifier going down on its own is passed over: read again on
every ctrl, the reader started the window anew each time NVDA was silenced.
"""
import pytest

from product.engine import channel, hotkeys, onscreen
from product.reader import reader, readerbase, readerkeys, screenkeys
from product.reading import buttons, reading, tooltip
from product.voice import speech


class Quiet:
    """A watch over what arrives by itself, on a game where nothing does."""

    def poll(self) -> list[object]:
        return []


def after(monkeypatch: pytest.MonkeyPatch, *keys: int, helping: bool = False,
          own: dict[int, str] | None = None) -> list[str]:
    """What the loop did with these keys, on a reader that is on and stands on nothing; `own` are
    the keys the window on top shares with the main screen."""
    done: list[str] = []
    answers = iter(['\n'.join(f'key\t{key}' for key in keys)])

    def ask(_command: str, **_how: float) -> str:
        answer = next(answers, None)
        if answer is None:
            raise channel.Gone    # the keys are handed out: the loop ends as it does with the game
        return answer

    monkeypatch.setattr(channel, 'ask', ask)
    monkeypatch.setattr(reader.Reader, 'toast', lambda _self: None)
    monkeypatch.setattr(reader.Reader, 'counts', lambda _self: {})
    monkeypatch.setattr(reader.Reader, 'move', lambda _self, step: done.append(f'move {step}'))
    monkeypatch.setattr(reader.Reader, 'game_key', lambda _self: done.append('read again'))
    monkeypatch.setattr(reader.Reader, 'press', lambda _self: done.append('press'))
    monkeypatch.setattr(reader.Reader, 'adjust', lambda _self, step: done.append(f'adjust {step}'))
    monkeypatch.setattr(reader.Reader, 'explain', lambda _self: done.append('explain'))
    monkeypatch.setattr(reader.Reader, 'jump', lambda _self, step: done.append(f'jump {step}'))
    monkeypatch.setattr(reader.Reader, 'back', lambda _self: done.append('back'))
    monkeypatch.setattr(reader.Reader, 'help', lambda _self: done.append('help'))
    monkeypatch.setattr(reader.Reader, 'own_key', lambda _self, code: done.append(f'own {code}'))
    found = reader.Reader.__new__(reader.Reader)
    found.on, found.toast_said, found.counted, found.helping, found.own = True, None, {}, helping, own or {}
    found.watch = Quiet()   # type: ignore[assignment]
    with pytest.raises(channel.Gone):
        reader.loop(found)
    return done


def test_the_arrows_move(monkeypatch: pytest.MonkeyPatch) -> None:
    assert after(monkeypatch, readerkeys.DOWN, readerkeys.UP) == ['move 1', 'move -1']


def test_an_arrow_with_alt_is_a_key_of_the_game(monkeypatch: pytest.MonkeyPatch) -> None:
    assert after(monkeypatch, hotkeys.ALT | readerkeys.UP) == ['read again']


def test_ctrl_with_an_arrow_jumps_explains_and_goes_back(monkeypatch: pytest.MonkeyPatch) -> None:
    assert after(monkeypatch, hotkeys.CTRL | readerkeys.DOWN, hotkeys.CTRL | readerkeys.UP, hotkeys.CTRL | readerkeys.RIGHT,
                 hotkeys.CTRL | readerkeys.LEFT) == ['jump 1', 'jump -1', 'explain', 'back']


def test_enter_presses_also_with_ctrl_or_shift_and_left_and_right_step(monkeypatch: pytest.MonkeyPatch) -> None:
    assert after(monkeypatch, readerkeys.ENTER, hotkeys.CTRL | readerkeys.ENTER, hotkeys.SHIFT | readerkeys.ENTER,
                 readerkeys.LEFT, readerkeys.RIGHT) == ['press', 'press', 'press', 'adjust -1', 'adjust 1']

def test_the_keys_of_the_game_in_one_round_are_read_once_and_before_a_key_of_the_reader(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only the last state is there to read: two keys of the game that came while the reader was
    busy are one read, and it comes before the arrow that followed them."""
    f4 = 115
    assert after(monkeypatch, f4, hotkeys.ALT | readerkeys.UP, readerkeys.DOWN, f4) == ['read again', 'move 1', 'read again']


def test_escape_is_always_the_games(monkeypatch: pytest.MonkeyPatch) -> None:
    """The game needs Escape for its pause menu, so the reader never keeps it, also not in its
    help, which any key of the game leaves (her decision, 13 December 2026)."""
    escape = 27
    assert after(monkeypatch, escape) == ['read again']
    assert after(monkeypatch, escape, helping=True) == ['read again']
    asked: list[str] = []

    def ask(command: str, **_how: float) -> str:
        asked.append(command)
        return ''

    monkeypatch.setattr(channel, 'ask', ask)
    found = reader.Reader.__new__(reader.Reader)
    found.on, found.lines, found.at, found.claimed, found.own = True, [{'say': 'Council', 'explain': None}], 0, [], {}
    found.claim()
    found.helping = True
    found.claim()
    assert not any(str(escape) in command.split() for command in asked)


def test_a_key_the_window_shares_with_the_main_screen_presses_the_button_of_the_window(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """In the activity planner Alt+T is the travel option and on the main screen the culture
    window, and the game opens the culture window. The window on top goes first: the reader
    keeps the key and presses the button of the window; while its help is shown the key is the
    game's again, and leaves the help."""
    monkeypatch.setattr(hotkeys, '_BOUND', {'travel_option': 'alt+t', 'hud_culture': 'alt+T', 'close_window': 'ESCAPE',
                                            'pause': 'SPACE', 'confirm': 'RETURN', 'go_back_3': 'mb4'})
    alt_t = hotkeys.ALT | ord('T')
    mine = {'travel_option': 'a1', 'close_window': 'a2', 'confirm': 'a3', 'go_back_3': 'a4'}
    assert screenkeys.shared_keys(mine, {'hud_culture', 'pause', 'confirm', 'go_back_3'}) == {alt_t: 'a1'}
    assert screenkeys.shared_keys(mine, {'pause'}) == {}
    assert after(monkeypatch, alt_t, own={alt_t: 'a1'}) == [f'own {alt_t}']
    assert after(monkeypatch, alt_t) == ['read again']
    assert after(monkeypatch, alt_t, own={alt_t: 'a1'}, helping=True) == ['read again']
    asked: list[str] = []

    def ask(command: str, **_how: float) -> str:
        asked.append(command)
        return ''

    monkeypatch.setattr(channel, 'ask', ask)
    found = reader.Reader.__new__(reader.Reader)
    found.on, found.lines, found.at, found.claimed, found.own = True, [], 0, [], {alt_t: 'a1'}
    found.claim()
    assert str(alt_t) in asked[0].split()


def test_a_jump_lands_on_the_start_of_a_group_and_stops_at_the_ends(monkeypatch: pytest.MonkeyPatch,
                                                                    heard: speech.Recorder) -> None:
    monkeypatch.setattr(reader.Reader, 'claim', lambda _self: None)
    found = reader.Reader.__new__(reader.Reader)
    found.lines = [{'say': name, 'explain': None} for name in ('Council', 'Purohit', 'Souzan', 'Chancellor', 'Abdallah')]
    found.stops, found.at = [0, 1, 3], 2
    found.jump(-1)          # from inside a group to its first line
    found.jump(-1)          # and from there to the group before
    found.jump(-1)          # nothing before the first
    found.jump(1)
    found.jump(1)
    found.jump(1)           # nothing after the last
    assert heard.spoken == ['Purohit', 'Council', 'Purohit', 'Chancellor']


def claims(monkeypatch: pytest.MonkeyPatch, line: reading.Line) -> list[str]:
    """What the reader asks the hook to keep from the game while it stands on this line."""
    asked: list[str] = []

    def ask(command: str, **_how: float) -> str:
        asked.append(command)
        return ''

    monkeypatch.setattr(channel, 'ask', ask)
    found = reader.Reader.__new__(reader.Reader)
    found.on, found.lines, found.at, found.claimed, found.own = True, [line], 0, [], {}
    found.claim()
    found.claim()       # the same list is not sent twice
    return asked


def test_left_and_right_are_claimed_only_on_a_line_with_a_value_to_step(monkeypatch: pytest.MonkeyPatch) -> None:
    plain = claims(monkeypatch, {'say': 'Show nudity, checked', 'explain': None, 'act': {'press': 'box'}})
    slider = claims(monkeypatch, {'say': 'Pan Speed, 50%', 'explain': None, 'act': {'lower': 'a', 'higher': 'b'}})
    # In the order of keys.json, the key that works while the reader is off first.
    always = {readerkeys.TOGGLE, readerkeys.HELP, readerkeys.UP, readerkeys.DOWN, *readerkeys.PRESS, readerkeys.EXPLAIN, readerkeys.BACK,
              readerkeys.WHERE, *readerkeys.CONTEXT, readerkeys.JUMP_UP, readerkeys.JUMP_DOWN, *readerkeys.codes_of('explore'),
              *readerkeys.codes_of('switch', 1), *readerkeys.codes_of('switch', -1)}
    assert plain[0].startswith(f'swallow {readerkeys.TOGGLE} ') and len(plain) == 1
    assert {int(code) for code in plain[0].split()[1:]} == always
    assert {int(code) for code in slider[0].split()[1:]} == always | {readerkeys.LEFT, readerkeys.RIGHT}


def test_shift_with_an_arrow_is_claimed_only_while_the_map_grid_is_open(monkeypatch: pytest.MonkeyPatch) -> None:
    """Elsewhere it is the game's, which may move the map with it."""
    walking = {code for code, key in readerkeys.BOUND.items() if key.get('grid')}
    assert walking == {hotkeys.SHIFT | arrow for arrow in (readerkeys.UP, readerkeys.DOWN, readerkeys.LEFT, readerkeys.RIGHT)} | {
        hotkeys.CTRL | hotkeys.SHIFT | arrow for arrow in (readerkeys.UP, readerkeys.DOWN, readerkeys.LEFT, readerkeys.RIGHT)}
    asked: list[str] = []

    def ask(command: str, **_how: float) -> str:
        asked.append(command)
        return ''
    monkeypatch.setattr(channel, 'ask', ask)
    found = reader.Reader.__new__(reader.Reader)
    found.on, found.lines, found.at, found.claimed, found.own = True, [{'say': 'Oxford', 'explain': None}], 0, [], {}
    found.claim()
    found.cursor = (9, 33)
    found.claim()
    closed, opened = ({int(code) for code in command.split()[1:]} for command in asked)
    assert not walking & closed and walking <= opened and opened - walking == closed
    assert not walking & hotkeys.KEPT


def test_right_opens_the_items_of_a_row_under_it_and_left_folds_them_away(monkeypatch: pytest.MonkeyPatch,
                                                                           heard: speech.Recorder) -> None:
    """The menu of interactions folds each category's interactions into its row: "Diplomacy, 4
    interactions" (measured 13 December 2026 on Harold). One row is open at a time."""
    monkeypatch.setattr(reader.Reader, 'claim', lambda _self: None)
    found = reader.Reader.__new__(reader.Reader)
    diplomacy: reading.Line = {'say': 'Diplomacy, 2 interactions', 'explain': None, 'inner': [
        {'say': 'Declare War', 'explain': None, 'address': 'a1'},
        {'say': 'Arrange Marriage', 'explain': None, 'address': 'a2'}]}
    personal: reading.Line = {'say': 'Personal, 2 interactions', 'explain': None, 'inner': [
        {'say': 'Sway', 'explain': None, 'address': 'b1'}, {'say': 'Send Gift', 'explain': None, 'address': 'b2'}]}
    found.lines, found.at, found.stops = [{'say': 'Stigand', 'explain': None}, diplomacy, personal], 1, [0, 1, 2]
    found.fold(1)
    assert [line['say'] for line in found.lines][1:4] == ['Diplomacy, 2 interactions', 'Declare War', 'Arrange Marriage']
    assert found.at == 2 and found.stops == [0, 1, 4]
    found.fold(1)                       # Right on an item: nothing
    found.at = 4
    found.fold(1)                       # Personal opens, and Diplomacy closes
    assert [line['say'] for line in found.lines] == ['Stigand', 'Diplomacy, 2 interactions',
                                                     'Personal, 2 interactions', 'Sway', 'Send Gift']
    assert found.at == 3 and found.stops == [0, 1, 2]
    found.at = 4
    found.fold(-1)                      # Left on an item: back to its row, closed
    assert len(found.lines) == 3 and found.at == 2
    found.fold(-1)                      # Left on a closed row: nothing
    assert heard.spoken == ['Declare War', 'Sway', 'Personal, 2 interactions']


def test_every_key_of_the_file_is_one_the_reader_can_spell_and_call() -> None:
    assert len(readerkeys.BOUND) == len(readerkeys.KEYS)        # no two keys of the file are the same key
    for key in readerkeys.KEYS:
        assert callable(getattr(reader.Reader, key['action'])) and readerkeys.does(key)


def test_the_help_says_the_window_the_keys_of_its_buttons_and_the_keys_of_the_reader(monkeypatch: pytest.MonkeyPatch,
                                                                                 heard: speech.Recorder) -> None:
    monkeypatch.setattr(reader.Reader, 'claim', lambda _self: None)
    keys: list[buttons.Keyed] = [
        {'keys': 'Escape', 'count': 1, 'what': 'closes the window', 'address': 'a1', 'named': False},
        {'keys': 'Ctrl+2', 'count': 1, 'what': 'Succession', 'address': 'a2', 'named': True}]
    monkeypatch.setattr(buttons, 'keyed_buttons', lambda *_what: keys)
    monkeypatch.setattr(onscreen, 'drawing_area', lambda: (1920, 1200))
    found = reader.Reader.__new__(reader.Reader)
    found.window, found.at, found.lines = 'council_window', 3, [{'say': 'Council', 'explain': None}] * 5
    found.record, found.tables = {'tree': []}, None     # type: ignore[assignment]
    found.help()
    said = [line['say'] for line in found.lines]
    assert said[:4] == ['Help for Council', 'Keys of the game here:', 'Escape: closes the window', 'Ctrl+2: Succession']
    assert said[4] == 'Keys of the reader:' and 'Down: goes to the next line' in said
    assert found.stops == [0, 1, 4] and found.at == 0 and found.helping
    assert heard.spoken == ['Help for Council']
    # a key is a line on its button, and one the game did not name asks the game's tooltip
    assert [line.get('address') for line in found.lines[2:4]] == ['a1', 'a2']
    monkeypatch.setattr(reader.Reader, 'tip', lambda _self, _line: tooltip.Tip(['Close', 'Closes this window'], []))
    found.at = 2
    assert found.said() == 'Escape: Close'
    found.at = 3
    assert found.said() == 'Ctrl+2: Succession'


def test_the_help_of_the_bare_screen_says_the_keys_of_the_main_screen(monkeypatch: pytest.MonkeyPatch,
                                                                     heard: speech.Recorder) -> None:
    monkeypatch.setattr(reader.Reader, 'claim', lambda _self: None)
    keys: list[buttons.Keyed] = [{'keys': 'F4', 'count': 1, 'what': 'council window', 'address': 'a', 'named': True}]
    monkeypatch.setattr(screenkeys, 'main_screen_keys', lambda _game, _tables: (keys, ({}, {}, {})))
    found = reader.Reader.__new__(reader.Reader)
    found.window, found.at, found.lines = readerbase.MAP, 0, [{'say': 'Oxford', 'explain': None}]
    found.game = found.tables = None       # type: ignore[assignment]
    found.help()
    assert [line['say'] for line in found.lines][:4] == ['Help for the map and the top bar', 'Keys of the game here:',
                                                        'F4: council window', 'Keys of the reader:']
    assert heard.spoken == ['Help for the map and the top bar']
