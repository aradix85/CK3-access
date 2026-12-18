"""What the watch says came by itself, without the game: each kind once, and a clock that stops
only when nothing else explains it.

Measured 12 December 2026 on Harold (1.21.1.1): a request is an `action_icon` without text in a row
whose own count of children goes from 0 to 1, a court event a text box under the court button, a
message without a kind a title in the feed, and none of them grows a layer.
"""
import types

import pytest

from product.engine import channel, onscreen, widgettree
from product.reader import hud, notices, reader, readerbase
from product.reading import reading, tooltip, topwindow
from product.voice import speech


class Game:
    """A game that is never asked: every question of the watch is answered here."""
    pid = 0

    def tree(self) -> dict[int, tuple[int, float, float, float, float, int, str, str]]:
        return {}


def watch(monkeypatch: pytest.MonkeyPatch, rounds: list[tuple[set[str], bool, bool, int, list[str]]],
          icons: list[int], inside: set[int]) -> notices.Watch:
    """A watch whose places hold `rounds`, one tuple a question: (windows drawn, the clock runs,
    the court counter shows, children of the request row, the feed's text); the first is what
    stood when it was based."""
    state = iter(rounds)
    now = [next(state)]
    found = notices.Watch.__new__(notices.Watch)
    found.game = Game()     # type: ignore[assignment]
    found.requests, found.settling = 0, 0
    monkeypatch.setattr(notices.Watch, 'drawn_now', lambda _self: now[0][:3])
    monkeypatch.setattr(notices.Watch, 'row_counts', lambda _self: {1: now[0][3]})
    monkeypatch.setattr(notices.Watch, 'feed_text', lambda _self: now[0][4])
    monkeypatch.setattr(notices.Watch, 'look', lambda _self, nodes: setattr(_self, 'nodes', nodes))
    monkeypatch.setattr(hud, 'icons_in', lambda _nodes, _row: icons)
    monkeypatch.setattr(hud, 'inside', lambda _nodes, icon: icon in inside)
    found.rebase()
    found.step = lambda: now.__setitem__(0, next(state))   # type: ignore[attr-defined]
    return found


def kinds(found: notices.Watch) -> list[tuple[str, str, int]]:
    found.step()    # type: ignore[attr-defined]
    return [(notice.kind, notice.text, notice.hidden) for notice in found.poll()]


def test_nothing_came_when_nothing_changed(monkeypatch: pytest.MonkeyPatch) -> None:
    still: tuple[set[str], bool, bool, int, list[str]] = ({'layer_window'}, True, False, 0, [])
    assert kinds(watch(monkeypatch, [still, still], [], set())) == []


def test_a_window_the_game_shows_is_named_once(monkeypatch: pytest.MonkeyPatch) -> None:
    found = watch(monkeypatch, [({'layer_window'}, True, False, 0, []),
                                ({'layer_window', notices.MESSAGE}, False, False, 0, []),
                                ({'layer_window', notices.MESSAGE}, False, False, 0, [])], [], set())
    # The message stopped the clock as well; the window says it, so the clock adds nothing.
    assert kinds(found) == [('window', notices.MESSAGE, 0)]
    assert kinds(found) == []


def test_the_main_menu_has_no_clock_and_no_top_bar(monkeypatch: pytest.MonkeyPatch) -> None:
    """Exit to Desktop stopped the reader with a sentence of failure as the game let go of the
    map: the watch looked for the clock of the HUD, which the main menu does not have
    (13 December 2026, Andronikos)."""
    menu = {10: (1, 0.0, 0.0, 1920.0, 1200.0, 0, 'achievement_popup_window', '')}
    found = notices.Watch.__new__(notices.Watch)
    found.game = types.SimpleNamespace(tree=lambda: menu, window_classes={1}, pid=0)    # type: ignore[assignment]
    found.parts = {}
    monkeypatch.setattr(widgettree, 'class_map', lambda _pid, _kinds: {})
    monkeypatch.setattr(onscreen, 'shown', lambda _nodes, addresses: dict.fromkeys(addresses, 0))
    found.look(menu)
    assert found.pause_icon is None
    assert found.drawn_now() == ({'achievement_popup_window'}, False, False)
    assert found.bar() == ([], menu)


def test_out_of_a_play_a_block_that_comes_is_seen_as_a_window(monkeypatch: pytest.MonkeyPatch) -> None:
    """The main menu and Load Game are blocks under the root, `mainmenu_panel_bottom` and
    `mainmenu_load`, and a play has none of them (14 December 2026, Harold); in a play the top
    bar is a block too, and stays the bare screen's."""
    menu = {10: (1, 0.0, 0.0, 1920.0, 1200.0, 0, 'achievement_popup_window', ''),
            11: (2, 0.0, 0.0, 600.0, 900.0, 0, 'mainmenu_load', '')}
    play = {10: (1, 0.0, 0.0, 1920.0, 1200.0, 0, 'layer_window', ''),
            11: (2, 0.0, 0.0, 1920.0, 60.0, 0, 'ingame_topbar', ''),
            12: (2, 0.0, 0.0, 90.0, 30.0, 0, hud.CLOCK, ''), 13: (2, 0.0, 0.0, 30.0, 30.0, 12, '', '')}
    found = notices.Watch.__new__(notices.Watch)
    found.game = types.SimpleNamespace(window_classes={1}, pid=0)    # type: ignore[assignment]
    found.parts = {'mainmenu_load', 'ingame_topbar'}
    monkeypatch.setattr(widgettree, 'class_map', lambda _pid, _kinds: {})
    monkeypatch.setattr(onscreen, 'shown', lambda _nodes, addresses: dict.fromkeys(addresses, 0))
    found.look(menu)
    assert found.drawn_now()[0] == {'achievement_popup_window', 'mainmenu_load'}
    found.look(play)
    assert found.drawn_now()[0] == {'layer_window'}


def test_a_clock_that_stops_with_no_window_new_is_an_event_in_what_stood_open(monkeypatch: pytest.MonkeyPatch) -> None:
    found = watch(monkeypatch, [({'activity_window'}, True, False, 0, []),
                                ({'activity_window'}, False, False, 0, [])], [], set())
    assert kinds(found) == [('clock', '', 0)]


def test_a_request_is_said_with_how_many_lie_out_of_view(monkeypatch: pytest.MonkeyPatch) -> None:
    found = watch(monkeypatch, [(set(), True, False, 0, []), (set(), True, False, 2, []),
                                (set(), True, False, 1, [])], [7, 8], {7})
    assert kinds(found) == [('request', 'request in the top bar', 1)]
    assert kinds(found) == []       # one fewer in the row is one handled, not one that came


def test_a_court_event_and_a_line_in_the_feed_are_said(monkeypatch: pytest.MonkeyPatch) -> None:
    found = watch(monkeypatch, [(set(), False, False, 0, ['Old']), (set(), False, True, 0, ['Old', 'Beacon, it burns']),
                                (set(), False, True, 0, ['Old', 'Beacon, it burns'])], [], set())
    assert kinds(found) == [('court', 'court event waiting', 0), ('feed', 'Beacon, it burns', 0)]
    assert kinds(found) == []


def test_a_wave_of_messages_in_the_feed_is_one_line(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each of them stands in the message log of the game, with its date (18 December 2026, Harold)."""
    found = watch(monkeypatch, [(set(), False, False, 0, ['Old']), (set(), False, False, 0, ['Old', 'Child Born', 'Vassal Died, of age'])],
                  [], set())
    assert kinds(found) == [('feed', '2 new messages, in the message log', 0)]


def test_a_message_that_says_the_same_as_one_in_the_feed_is_said_as_well(monkeypatch: pytest.MonkeyPatch) -> None:
    found = watch(monkeypatch, [(set(), False, False, 0, ['Child Born']), (set(), False, False, 0, ['Child Born', 'Child Born']),
                                (set(), False, False, 0, ['Child Born', 'Child Born'])], [], set())
    assert kinds(found) == [('feed', 'Child Born', 0)]
    assert kinds(found) == []


def test_a_message_of_the_feed_is_its_title_with_its_text(monkeypatch: pytest.MonkeyPatch) -> None:
    below = {1: (0, 0.0, 0.0, 9.0, 9.0, 0, 'message_feed', ''), 2: (0, 0.0, 0.0, 9.0, 9.0, 1, 'title', 'Child Born'),
             3: (0, 0.0, 0.0, 9.0, 9.0, 1, 'date', '15 Sep'), 4: (0, 0.0, 0.0, 9.0, 9.0, 1, 'title', 'Vassal Died'),
             5: (0, 0.0, 0.0, 9.0, 9.0, 1, 'text', 'of age'), 6: (0, 0.0, 0.0, 9.0, 9.0, 1, 'title', 'An icon')}
    monkeypatch.setattr(widgettree, 'widgets', lambda _root: below)
    monkeypatch.setattr(widgettree, 'class_map', lambda _pid, asked: {a: 'Icon' if a == 6 else 'Textbox' for a in asked})
    found = notices.Watch.__new__(notices.Watch)
    found.game, found.feeds = Game(), [1]     # type: ignore[assignment]
    assert found.feed_text() == ['Child Born', 'Vassal Died, of age']


def test_the_clock_is_left_alone_while_a_message_stands_or_it_already_stands(monkeypatch: pytest.MonkeyPatch,
                                                                         heard: speech.Recorder) -> None:
    sent: list[str] = []

    def ask(command: str, **_how: float) -> str:
        sent.append(command)
        return ''

    monkeypatch.setattr(channel, 'ask', ask)
    message = watch(monkeypatch, [({notices.MESSAGE}, True, False, 0, [])], [], set())
    assert message.stop_clock() is False and sent == []
    standing = watch(monkeypatch, [(set(), False, False, 0, [])], [], set())
    assert standing.stop_clock() is True and sent == []
    assert heard.spoken == []

class Stopping:
    """A watch that only counts how often it was asked to stop the clock."""

    def __init__(self) -> None:
        self.stopped = 0

    def stop_clock(self) -> bool:
        self.stopped += 1
        return True

    def rebase(self) -> None:
        pass

    def look(self, _nodes: dict[int, object]) -> None:
        pass


def standing(window: str | None, *says: str) -> reader.Reader:
    """A reader standing in `window` on these lines, without a game."""
    found = reader.Reader.__new__(reader.Reader)
    found.pid, found.game, found.tables = 0, None, None     # type: ignore[assignment]
    found.window, found.at = window, 0
    found.counted, found.parts = {}, {}
    found.lines = [{'say': say, 'explain': None} for say in says]
    found.watch = Stopping()    # type: ignore[assignment]
    return found


def test_a_request_stops_the_clock_and_is_said_where_the_reader_stands(heard: speech.Recorder) -> None:
    found = standing('council_window', 'Council', 'Chancellor')
    found.at = 1
    found.notice(notices.Notice('request', 'request in the top bar', 2))
    found.notice(notices.Notice('request', 'request in the top bar', 1))
    assert heard.spoken == ['request in the top bar, 2 more items out of view; deal with the first ones to bring them in',
                            'request in the top bar, 1 more item out of view; deal with the first ones to bring it in']
    assert heard.cancels == 0       # said between the lines: nothing that was being said is cut off
    assert found.watch.stopped == 2 and found.at == 1     # type: ignore[attr-defined]


def test_a_window_the_game_shows_is_read_from_its_top(monkeypatch: pytest.MonkeyPatch, heard: speech.Recorder) -> None:
    def refresh(self: reader.Reader, **_how: object) -> str | None:
        self.window, self.at = notices.MESSAGE, 0
        self.lines = [{'say': 'New Heir', 'explain': None}, {'say': 'Confirm', 'explain': None}]
        return self.window

    monkeypatch.setattr(reader.Reader, 'refresh', refresh)
    found = standing(None)
    found.notice(notices.Notice('window', notices.MESSAGE))
    assert heard.spoken == ['New Heir']


SAY = {'activity_window': ['A Celebration', 'Guests'], notices.MESSAGE: ['Revelry Inspires Abdallah'],
       'domicile_window': ['5 scene items:', 'Move Estate'], 'build_queue_window': ['Constructions', 'Queue'],
       readerbase.MAP: ['Oxford']}


def stacked(monkeypatch: pytest.MonkeyPatch, *windows: str) -> None:
    """The windows a player sees, the top first, each reading as `SAY` has it."""
    monkeypatch.setattr(reader.Reader, 'counts', lambda _self: {})
    monkeypatch.setattr(reader.Reader, 'claim', lambda _self: None)
    monkeypatch.setattr(reader.Reader, 'windows', lambda _self: ({}, list(enumerate(windows))))
    monkeypatch.setattr(topwindow, 'live', lambda _pid, window, **_how: (
        window, [{'say': say, 'explain': None} for say in SAY[window]], {'window': window}, ({}, {}, {})))
    monkeypatch.setattr(reading, 'stops', lambda _lines, _record: [0])
    monkeypatch.setattr(reader.Reader, 'shared', lambda _self: {})


def test_a_window_that_came_behind_the_one_on_top_is_said_as_behind(monkeypatch: pytest.MonkeyPatch,
                                                                   heard: speech.Recorder) -> None:
    """A message that comes in behind an activity, as on the feast of Ghur (4 December 2026); the
    reader stays on its line, since the window on top is the same."""
    found = standing('activity_window', 'A Celebration', 'Guests')
    found.at = 1
    found.stacked = ((0, 'activity_window'),)
    stacked(monkeypatch, 'activity_window', notices.MESSAGE)
    found.notice(notices.Notice('window', notices.MESSAGE))
    assert heard.spoken == ['behind this window: Revelry Inspires Abdallah']
    assert found.at == 1


def test_a_key_that_opens_a_window_under_the_one_on_top_says_it_behind(monkeypatch: pytest.MonkeyPatch,
                                                                       heard: speech.Recorder) -> None:
    """With the domicile open the comma opens the build queue under it (measured 13 December 2026
    on Andronikos); the labels of the map lie under every window and are never said so."""
    found = standing('domicile_window', '5 scene items:', 'Move Estate')
    found.at = 1
    found.stacked = ((0, 'domicile_window'), (1, readerbase.MAP))
    stacked(monkeypatch, 'domicile_window', 'build_queue_window', readerbase.MAP)
    found.game_key()                # a key of the game: the window on top again from its top
    assert heard.spoken == ['5 scene items:', 'behind this window: Constructions']
    assert found.window == 'domicile_window'


def test_ctrl_tab_goes_down_the_stack_and_back_to_the_top(monkeypatch: pytest.MonkeyPatch,
                                                          heard: speech.Recorder) -> None:
    found = standing('domicile_window', '5 scene items:', 'Move Estate')
    found.stacked = ((0, 'domicile_window'), (1, 'build_queue_window'))
    stacked(monkeypatch, 'domicile_window', 'build_queue_window')
    found.switch(1)
    assert (found.window, found.picked, heard.spoken[-1]) == ('build_queue_window', 'build_queue_window',
                                                              'Constructions, window 2 of 2')
    found.game_key()                # the same window on top: the reader stays where it was switched to
    assert found.window == 'build_queue_window'
    found.switch(1)
    # the colon of a line that counts a list leads to nothing beside the place in the stack
    assert (found.window, found.picked, heard.spoken[-1]) == ('domicile_window', None, '5 scene items, window 1 of 2')
    found.switch(-1)
    assert heard.spoken[-1] == 'Constructions, window 2 of 2'
    stacked(monkeypatch, 'build_queue_window')      # the domicile shut: the queue is on top, and alone
    found.game_key()
    assert (found.window, found.picked) == ('build_queue_window', None)
    found.switch(1)
    assert heard.spoken[-1] == 'Constructions'      # nothing to switch to: no word

def test_the_place_is_kept_only_under_the_same_first_line(monkeypatch: pytest.MonkeyPatch,
                                                          heard: speech.Recorder) -> None:
    shown = [['Enemy Ally Joins War', '22nd of September', 'Confirm']]
    monkeypatch.setattr(reader.Reader, 'counts', lambda _self: {})
    monkeypatch.setattr(reader.Reader, 'claim', lambda _self: None)
    monkeypatch.setattr(topwindow, 'live', lambda *_args, **_how: (
        notices.MESSAGE, [{'say': say, 'explain': None} for say in shown[0]], None, None))
    monkeypatch.setattr(reader.Reader, 'windows', lambda _self: ({}, [(0, notices.MESSAGE)]))
    found = standing(notices.MESSAGE, 'New Heir', '16th of September', 'Confirm')
    found.refresh(asked=False, stay=2)      # Enter on Confirm shut the message, and the next one stands there
    assert (found.at, heard.spoken) == (0, ['Enemy Ally Joins War'])
    found.refresh(asked=False, stay=2)      # the same message still: the place is kept
    assert (found.at, heard.spoken[-1]) == (2, 'Confirm')

def test_on_the_bare_screen_the_top_bar_stands_before_the_labels_of_the_map(monkeypatch: pytest.MonkeyPatch,
                                                                           heard: speech.Recorder) -> None:
    labels: list[reading.Line] = [{'say': 'Oxford', 'explain': None, 'address': 'b1'},
                                  {'say': 'Lunden', 'explain': None, 'address': 'b2'}]
    bar: list[reading.Line] = [{'say': 'warning in the top bar', 'explain': None, 'address': 'a1', 'tip': True}]
    monkeypatch.setattr(reader.Reader, 'counts', lambda _self: {})
    monkeypatch.setattr(reader.Reader, 'claim', lambda _self: None)
    monkeypatch.setattr(reader.Reader, 'tip', lambda _self, _line, _ground=None: tooltip.Tip(['Heir Unmarried'], []))
    monkeypatch.setattr(reader.Reader, 'top_bar', lambda _self: (bar, ({}, {}, {})))
    monkeypatch.setattr(topwindow, 'live', lambda *_args, **_how: (readerbase.MAP, labels, {'window': readerbase.MAP}, ({}, {}, {})))
    monkeypatch.setattr(reader.Reader, 'windows', lambda _self: ({}, [(0, readerbase.MAP)]))
    monkeypatch.setattr(reading, 'stops', lambda _lines, _record: [0])
    found = standing(None)
    found.refresh(asked=True)
    assert [line['say'] for line in found.lines] == ['warning in the top bar', 'Oxford', 'Lunden']
    assert found.stops == [0, 1]            # the bar is one group, the labels the next
    assert heard.spoken == ['Heir Unmarried']       # the icon says its tooltip, not what kind it is

def test_a_screen_the_game_built_anew_is_read_once_it_stands_still(monkeypatch: pytest.MonkeyPatch,
                                                                     heard: speech.Recorder) -> None:
    """Loading a play, four windows a player never sees stood drawn while the tree grew, and went
    once it stood still (14 December 2026, Harold): the reader says only what stood then."""
    small, big = dict.fromkeys(range(3), ()), dict.fromkeys(range(9), ())
    walks = iter([(small, [(0, 'login_window')]), (big, [(0, 'login_window')]), (big, [(1, readerbase.MAP)]),
                  (big, [(1, readerbase.MAP)])])
    monkeypatch.setattr(reader.Reader, 'windows', lambda _self: next(walks))
    monkeypatch.setattr(readerbase, 'STILL', 0)
    monkeypatch.setattr(reader.Reader, 'counts', lambda _self: {1: 3})     # the layers changed
    monkeypatch.setattr(reader.Reader, 'claim', lambda _self: None)
    monkeypatch.setattr(reader.Reader, 'top_bar', lambda _self: ([], ({}, {}, {})))
    monkeypatch.setattr(reader.Reader, 'find_toasts', lambda _self, _nodes: None)
    monkeypatch.setattr(topwindow, 'live', lambda _pid, window, **_how: (
        window, [{'say': say, 'explain': None} for say in SAY.get(window, ['not checked'])], {'window': window}, ({}, {}, {})))
    monkeypatch.setattr(reading, 'stops', lambda _lines, _record: [0])
    found = standing('ingame_pausemenu', 'Resume')
    found.notice(notices.Notice('window', ''))
    assert heard.spoken == ['Oxford']


def test_a_window_the_watch_just_said_is_not_said_again_for_its_own_key(monkeypatch: pytest.MonkeyPatch,
                                                                       heard: speech.Recorder) -> None:
    monkeypatch.setattr(reader.Reader, 'refresh', lambda _self, **_how: _self.window)
    found = standing('council_window', 'Council')
    found.told = True               # the watch saw the window drawn before its key was reported
    found.game_key()
    assert heard.spoken == []
    found.told = False
    found.game_key()                # any other key of the game: where the reader stands is said
    assert heard.spoken == ['Council']
