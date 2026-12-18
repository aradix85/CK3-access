"""The explain key says the game's own tooltip, a line without text says its tooltip, and the key
pressed again goes on through the concepts the text names.

Measured 12 December 2026 on Harold (1.21.1.1) with the game in front: each of nine icons of the
top bar gave its tooltip 0.13 second after the hover point moved onto it, and behind another
window a posted move does not land, so what stands under the tooltip root is then the tooltip of
somewhere else. A text is read from memory with its line ends, so the first line of a tooltip is
its title. A concept is a link in that text, and its name and explanation stand on disk: 844 of
the 921 explanations the files give whole stood word for word in the harvested encyclopedia.
"""
import pytest

from product.disk import concepts
from product.engine import channel, click, gamewindow, widgettree
from product.reader import reader
from product.reading import labels, reading, tooltip
from product.voice import speech

WORDS = {'game_concept_vassal': 'Vassal', 'game_concept_liege': 'Liege', 'game_concept_ruler': 'Ruler',
         'game_concept_obligations': 'Obligations',
         'game_concept_vassal_desc': 'A $game_concept_vassal$ is a [ruler|E] sworn to a #bold [liege|E]#!.\\n\\nSo it is.',
         'game_concept_liege_desc': 'The one a [vassal|E] is sworn to.',
         'game_concept_subject_obligations_desc': 'They pay [GetPlayer.GetTaxes] a month.'}
ALIASES = {'vassal': 'vassal', 'liege': 'liege', 'ruler': 'ruler', 'subject_obligations': 'subject_obligations',
           'obligations': 'subject_obligations'}


def standing(monkeypatch: pytest.MonkeyPatch, line: reading.Line, shown: list[str],
             named: tuple[str, ...] = (), text: str = '') -> reader.Reader:
    """A reader on one line with this text in memory, whose widget shows this tooltip in the game,
    naming these concepts."""
    monkeypatch.setattr(reader.Reader, 'tip', lambda _self, _line, _ground=None: tooltip.Tip(shown, list(named)))
    monkeypatch.setattr(reader.Reader, 'whole', lambda _self, _line: text)
    monkeypatch.setattr(reader.Reader, 'places', lambda _self: {})
    monkeypatch.setattr(labels, 'words_table', lambda: WORDS)
    monkeypatch.setattr(concepts, 'ALIASES', ALIASES)
    found = reader.Reader.__new__(reader.Reader)
    found.lines, found.at, found.window, found.ground = [line], 0, 'council_window', None
    return found


def test_the_tooltip_of_the_game_goes_before_the_one_the_files_predict(monkeypatch: pytest.MonkeyPatch,
                                                                      heard: speech.Recorder) -> None:
    line: reading.Line = {'say': 'Gold 92', 'explain': 'Your [gold|E] and what it grows by'}
    standing(monkeypatch, line, ['Gold: 92', '+7.5 a month']).explain()
    standing(monkeypatch, line, []).explain()
    standing(monkeypatch, {'say': 'Council', 'explain': None}, []).explain()
    assert heard.spoken == ['Gold: 92, +7.5 a month', 'Your [gold|E] and what it grows by', 'no tooltip here']


def test_the_key_pressed_again_goes_through_the_concepts_and_stops_after_the_last(monkeypatch: pytest.MonkeyPatch,
                                                                                 heard: speech.Recorder) -> None:
    found = standing(monkeypatch, {'say': 'Taxes', 'explain': None}, ['Vassal Taxes'],
                     ('vassal', 'no_such_concept', 'obligations'))
    for _ in range(4):
        found.explain()
    assert heard.spoken == ['Vassal Taxes', 'Vassal: A Vassal is a Ruler sworn to a Liege. So it is.',
                            'Obligations: its explanation is only in the game']     # a data function only the game fills in
    found.said()        # the line said again, as after a step or Ctrl+Left
    found.explain()
    assert heard.spoken[-1] == 'Vassal Taxes'


def test_a_word_only_the_game_can_explain_says_its_own_tooltip(monkeypatch: pytest.MonkeyPatch,
                                                               heard: speech.Recorder) -> None:
    """Of the second line of a text only its own words, a concept the files explain without a hover, one
    they leave to the game and a character by the tooltip on the word, and no word twice."""
    text = ('\x15TOOLTIP:GAME_CONCEPT,ruler Ruler\x15!\n\x15TOOLTIP:GAME_CONCEPT,obligations Obligations\x15! of a '
            '\x15TOOLTIP:GAME_CONCEPT,vassal Vassal\x15!, \x15TOOLTIP:CHARACTER,7 \x15L Earl Godwine\x15!\x15!, '
            '\x15TOOLTIP:GAME_CONCEPT,vassal Vassals\x15!')
    tips = {1: ['Subject Obligations', '5 a month'], 3: ['Earl Godwine of Wessex, 60', '+20']}
    monkeypatch.setattr(reader.Reader, 'word', lambda _self, at: tooltip.Tip(tips[at], []))
    words = {**WORDS, 'game_concept_subject_obligations': 'Subject Obligations'}
    found = standing(monkeypatch, {'say': 'Obligations of', 'explain': None, 'paragraph': 1}, [], text=text)
    monkeypatch.setattr(labels, 'words_table', lambda: words)
    for _ in range(3):
        found.explain()
    assert heard.spoken == ['Subject Obligations, 5 a month',      # no tooltip of its own: the first word at once
                            'Vassal: A Vassal is a Ruler sworn to a Liege. So it is.', 'Earl Godwine of Wessex, 60, +20']
    tips[1] = ['Council', 'Opens the council']      # the place was missed: another tooltip is not its own
    found.said()
    found.explain()
    assert heard.spoken[-1] == 'Obligations: its explanation is only in the game'


def test_the_tooltip_of_a_word_the_middle_of_the_text_lies_on_is_not_the_line(monkeypatch: pytest.MonkeyPatch,
                                                                              heard: speech.Recorder) -> None:
    """The middle of six requirements lay on Sunni in the fourth, and the sixth said that faith, under the
    title "Organized Muslim Faith" (17 December 2026, Ghur)."""
    text = '\x15TOOLTIP:GAME_CONCEPT,ruler Ruler\x15!\n\x15TOOLTIP:GAME_CONCEPT,liege Liege\x15!\nnothing more'
    monkeypatch.setattr(click, 'aim', lambda *_: (45, 10))
    monkeypatch.setattr(reader.Reader, 'word', lambda _self, _at: tooltip.NONE)
    for paragraph, say in enumerate(('Ruler', 'Liege', 'nothing more')):
        line: reading.Line = {'say': say, 'explain': None, 'address': 'a1', 'paragraph': paragraph}
        found = standing(monkeypatch, line, ['Organized Muslim Faith'], text=text)
        found.ground = ({}, {}, {})
        monkeypatch.setattr(reader.Reader, 'places', lambda _self: {0: [(0, 0, 90, 20)], 1: [(0, 20, 90, 20)]})
        found.explain()
    assert heard.spoken == ['Ruler: its explanation is only in the game', 'Liege: The one a Vassal is sworn to.', 'no tooltip here']


def test_after_the_words_of_the_line_come_the_concepts_they_name_each_once(monkeypatch: pytest.MonkeyPatch,
                                                                           heard: speech.Recorder) -> None:
    monkeypatch.setattr(concepts, 'ALIASES', {**ALIASES, 'vassal_i': 'vassal'})
    words = {**WORDS, 'game_concept_vassal_i': '@vassal_icon!'}
    found = standing(monkeypatch, {'say': 'Vassal', 'explain': None}, [],
                     text='\x15TOOLTIP:GAME_CONCEPT,vassal_i \x16vassal_icon!\x15! \x15TOOLTIP:GAME_CONCEPT,vassal Vassal\x15!')
    monkeypatch.setattr(concepts, 'ALIASES', {**ALIASES, 'vassal_i': 'vassal'})
    monkeypatch.setattr(labels, 'words_table', lambda: words)
    for _ in range(4):
        found.explain()
    assert heard.spoken == ['Vassal: A Vassal is a Ruler sworn to a Liege. So it is.',
                            'Ruler: its explanation is only in the game', 'Liege: The one a Vassal is sworn to.']


def test_a_line_without_text_says_its_tooltip_or_else_what_kind_it_is(monkeypatch: pytest.MonkeyPatch) -> None:
    icon: reading.Line = {'say': 'warning in the top bar', 'explain': None, 'address': 'a1', 'tip': True}
    # The first line of a tooltip is its title, and that is what the line says.
    assert standing(monkeypatch, icon, ['Heir Unmarried', 'Your Player Heir has no spouse']).said() == 'Heir Unmarried'
    assert standing(monkeypatch, icon, []).said() == 'warning in the top bar'
    # A line with text of its own is not hovered at all: its tooltip waits for the explain key.
    assert standing(monkeypatch, {'say': 'Council', 'explain': None}, ['Opens the council']).said() == 'Council'


def test_a_text_names_its_concepts_in_order_and_once() -> None:
    text = ('\x15E; \x15TOOLTIP:GAME_CONCEPT,vassal Vassals\x15!\x15! pay their '
            '\x15TOOLTIP:GAME_CONCEPT,liege Liege\x15!, and a \x15TOOLTIP:GAME_CONCEPT,vassal Vassal\x15! may not')
    assert concepts.named(text) == ['vassal', 'liege']


def test_behind_another_window_no_tooltip_is_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []

    def ask(command: str, **_how: float) -> str:
        asked.append(command)
        return ''

    monkeypatch.setattr(channel, 'ask', ask)
    monkeypatch.setattr(gamewindow, 'in_front', lambda _pid: False)

    class Game:
        pid = 1

    assert tooltip.at(Game(), 600, 30) == tooltip.NONE     # type: ignore[arg-type]
    assert asked == []


def test_a_text_is_read_from_memory_with_its_line_ends(monkeypatch: pytest.MonkeyPatch) -> None:
    def string(text: bytes, pointer: int = 0) -> bytes:
        """An MSVC string header: the text itself when it fits in fifteen bytes, else a pointer."""
        inline = len(text) <= 15
        start = text.ljust(16, b'\0') if inline else pointer.to_bytes(8, 'little') + bytes(8)
        return start + len(text).to_bytes(8, 'little') + (15 if inline else len(text) + 17).to_bytes(8, 'little')

    long = b'Empty Council Position\nOne of your Council positions is missing a Councillor.'
    headers = {0x1000 + 0x40: string(b'Heir\nUnmarried'), 0x2000 + 0x40: string(long, 0x9000)}
    monkeypatch.setattr(channel, 'readmany', lambda addresses, _count: {a: headers[a] for a in addresses})
    monkeypatch.setattr(channel, 'read', lambda address, count: long[:count] if address == 0x9000 else None)
    assert widgettree.strings([0x1000, 0x2000], 0x40) == {0x1000: 'Heir\nUnmarried', 0x2000: long.decode()}
