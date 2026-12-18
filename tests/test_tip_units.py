"""A picture whose meaning is only in its tooltip is a unit, said by the title of the game's tooltip
when the reader stands on it, the title being what the screen shows on top of that tooltip.

Measured 13 December 2026 on Harold: the traits of the character window said their names, Arbitrary
and Skilled Tactician, and a portrait the name of its character, once the tooltip was read in the
order of the screen and its title was its first line that is not a bare number."""
import pytest

from product.disk import guibuild
from product.engine import recorded
from product.reader import reader
from product.reading import filetips, labels, reading, tooltip, units, widgets
from product.voice import speech


def _widget(address: str, parent: str, kind: str, name: str = '', text: str | None = None,
            shortcut: str | None = None) -> recorded.Harvested:
    rect = [100.0, 100.0, 40.0, 40.0]
    node: recorded.Harvested = {'address': address, 'parent': parent, 'depth': 0, 'index': 0, 'class': kind, 'name': name,
                               'text': text, 'screen_rect': rect, 'alpha': 1.0,
                               'state': 0}
    if shortcut:
        node['shortcut'] = shortcut
    return node


def _source(*children: guibuild.Node, **attrs: str) -> guibuild.Node:
    return {'type': 'icon', 'attrs': list(attrs.items()), 'children': list(children)}


WORDS = {'TRAIT_TT': 'Trait: $NAME$', 'TOGGLE_CHART': "Toggle the chart\nShows this route's income",
         'SAVE_TT': '@warning_icon! Achievements unavailable\nAchievements have been disabled'}


def _words(node: recorded.Harvested, source: guibuild.Node, *more: recorded.Harvested,
           tipped: frozenset[str] = frozenset()) -> tuple[str, str | None] | None:
    tree = [_widget('top', '', 'Window'), *more, node]
    by_address = {one['address']: one for one in tree}
    source_of: dict[int, guibuild.Node | None] = {id(node): source}
    texted = widgets.holding_text({'tree': tree}, by_address)
    return filetips.tip_words(node, by_address, source_of, texted, set(tipped), WORDS, {})


def test_a_picture_with_a_tooltip_of_its_own_is_a_unit() -> None:
    trait = _widget('trait', 'top', 'Icon', name='normal_trait')
    assert _words(trait, _source(tooltip='TRAIT_TT')) == ('normal trait', None)        # the game fills it in
    assert _words(trait, _source(tooltip='TOGGLE_CHART')) == ('Toggle the chart', "Toggle the chart\nShows this route's income")
    unnamed = _widget('portrait', 'top', '.?AVCGuiPortraitButton')
    widget: guibuild.Node = {'type': 'tooltipwidget', 'attrs': [], 'children': []}
    assert _words(unnamed, _source(widget)) == ('icon', None)
    assert _words(unnamed, _source()) is None                                           # no tooltip: nothing


def test_an_empty_text_box_is_no_picture_and_an_empty_input_field_is_one() -> None:
    """Without a spouse the council writes the name of that seat as colour codes around nothing, and the
    reader said its widget, title (17 December 2026, Ghur); a text of one icon is a picture, and into an
    empty input field a player types."""
    for nothing in ('', '\x15E; \x15!'):
        assert _words(_widget('title', 'top', 'Textbox', name='title', text=nothing), _source(tooltip='TRAIT_TT')) is None
    icon = _widget('popular', 'top', 'Textbox', name='popular', text='\x16tenet_popularity:2!')
    assert _words(icon, _source(tooltip='TRAIT_TT')) == ('popular', None)
    assert _words(_widget('filter', 'top', 'Editbox', name='filter', text=''), _source(tooltip='TRAIT_TT')) == ('filter', None)


def test_a_post_without_a_person_says_vacant_and_not_its_empty_portrait(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every vacant post of the court said icon twice before its name, for an empty portrait and a plus
    without a tooltip (17 December 2026, Ghur); a click on the name opens the same choice."""
    nobody = '[Not( Character.IsValid )]'
    assert filetips.stands_for_nobody(_source(visible=nobody))
    assert not filetips.stands_for_nobody(_source(visible='[Not( Character.IsAlive )]'))
    assert not filetips.stands_for_nobody(_source(visible='[And( Not(Character.IsValid), Title.IsValid )]'))
    window, plus = _widget('top', '', 'Window'), _widget('plus', 'top', 'PushButton')
    name, below = _widget('name', 'top', 'Textbox', text='Guru'), _widget('below', 'top', 'Textbox', text='Tutor')
    below['screen_rect'] = [100.0, 300.0, 40.0, 20.0]

    def said(condition: str, *texts: recorded.Harvested) -> list[str]:
        tree = [window, plus, *texts]
        sources = {id(plus): _source(visible=condition, tooltip='TRAIT_TT'), **{id(text): _source() for text in texts}}
        monkeypatch.setattr(widgets, 'sources', lambda *_: ({}, sources))
        monkeypatch.setitem(widgets.EXPANDED, 'court_window', _source())
        monkeypatch.setattr(labels, 'words_table', dict)
        for at, one in enumerate(tree[1:]):
            one['depth'], one['index'] = 1, at
        return [reading.spoken(unit) for unit in units.units('court_window', None, {'tree': tree}, (1920, 1200))]   # type: ignore[arg-type]

    assert said(nobody, name) == ['Guru, vacant'] and said('[Character.IsValid]', name) == ['Guru', 'icon']
    assert said(nobody, below) == ['Tutor', 'icon']            # nothing on it says what it is for


def test_a_picture_the_words_of_its_button_or_a_shortcut_or_an_outer_tooltip_say_is_no_unit() -> None:
    button = _widget('button', 'top', 'PushButton')
    words = _widget('words', 'button', 'Textbox', text='Gift Artifact')
    icon = _widget('icon', 'button', 'Icon')
    assert _words(icon, _source(tooltip='TRAIT_TT'), button, words) is None
    close = _widget('close', 'top', 'PushButton', name='button_close', shortcut='close_window')
    assert _words(close, _source(tooltip='TRAIT_TT')) is None                           # in the help
    assert _words(_widget('back', 'top', 'PushButton'), _source(tooltip='TRAIT_TT', shortcut='go_back')) is None
    inner = _widget('inner', 'outer', 'Icon')
    assert _words(inner, _source(tooltip='TRAIT_TT'), _widget('outer', 'top', 'Icon'), tipped=frozenset({'outer'})) is None


def test_a_picture_the_game_puts_on_a_button_with_words_only_at_times_is_a_unit() -> None:
    """The red mark of a save of another version and the mark of achievements turned off stand on
    the row of the save, whose words are its name (14 December 2026, Harold); the files write the
    warning as `@warning_icon!`, which says warning, as the game draws it."""
    row = _widget('row', 'top', 'PushButton')
    name = _widget('name', 'row', 'Textbox', text='autosave_exit')
    mark = _widget('mark', 'row', 'Icon', name='achievements_disabled_icon')
    assert _words(mark, _source(tooltip='SAVE_TT', visible='[Not(SaveGameItem.CanGetAchievements)]'), row, name) == (
        'warning: Achievements unavailable', 'warning: Achievements unavailable\nAchievements have been disabled')
    # the condition on a widget between the picture and its button counts as well
    holder = _widget('holder', 'row', 'Widget')
    ironman = _widget('ironman', 'holder', 'Icon')
    sources: dict[int, guibuild.Node | None] = {id(holder): _source(visible='[SaveGameItem.IsIronmanSave]'),
                                                id(ironman): _source(tooltip='TRAIT_TT')}
    by_address = {one['address']: one for one in (row, name, holder, ironman)}
    assert filetips.at_times(ironman, row, by_address, sources)
    assert not filetips.at_times(holder, row, by_address, {id(holder): _source()})


def test_a_tooltip_reads_as_the_screen_shows_it() -> None:
    """The tooltip of a trait keeps its name last in the tree and shows it on top."""
    rects = {1: (25.0, 505.0, 300.0, 60.0), 2: (298.0, 454.0, 120.0, 20.0), 3: (83.0, 444.0, 150.0, 30.0)}
    assert tooltip.screen_order(rects) == [3, 2, 1]
    row = {1: (200.0, 100.0, 50.0, 20.0), 2: (40.0, 104.0, 100.0, 20.0), 3: (40.0, 140.0, 100.0, 20.0)}
    assert tooltip.screen_order(row) == [2, 1, 3]       # one row from the left, though 1 stands higher
    assert tooltip.title(tooltip.Tip(['+42', 'Queen Ældgyth Ælfgarsdohtor of England', '30'], [])) == (
        'Queen Ældgyth Ælfgarsdohtor of England')
    assert tooltip.title(tooltip.Tip(['+42'], [])) is None


def test_a_line_says_the_title_of_the_tooltip_in_the_place_of_its_stand_in(monkeypatch: pytest.MonkeyPatch,
                                                                          heard: speech.Recorder) -> None:
    monkeypatch.setattr(reader.Reader, 'tip', lambda _self, _line, _ground=None: tooltip.Tip(['Arbitrary', 'Personality Trait'], []))
    found = reader.Reader.__new__(reader.Reader)
    found.lines = [{'say': 'unavailable, normal trait', 'explain': None, 'address': 'a', 'tip': True,
                    'shown': 'normal trait'},
                   {'say': 'warning in the top bar', 'explain': None, 'address': 'b', 'tip': True}]
    found.at = 0
    assert found.said() == 'unavailable, Arbitrary'
    found.at = 1
    assert found.said() == 'Arbitrary'           # no stand-in named: the whole line
    monkeypatch.setattr(reader.Reader, 'tip', lambda _self, _line, _ground=None: tooltip.NONE)
    assert found.said() == 'warning in the top bar'
    assert heard.spoken == []


def test_a_picture_folded_into_a_line_says_its_own_title_there(monkeypatch: pytest.MonkeyPatch) -> None:
    """A trade route said "The Venetian Grain Route, sell amount for good 22.6, icon, 3 Markets, icon"
    on Doge Domenico, and a dynasty legacy "Heroes of Old, icon" (14 December 2026): each picture
    folded into a line is asked by its own widget, from the back, so the line's own picture in front
    keeps its place."""
    titles = {'own': ['Grain'], 'first': ['Wheat'], 'second': ['Venice']}
    monkeypatch.setattr(reader.Reader, 'tip', lambda _self, line, _ground=None: tooltip.Tip(titles[line['address']], []))
    monkeypatch.setattr(reader.Reader, 'tip_on', lambda _self, address, _hover=False, _ground=None: tooltip.Tip(titles[address], []))
    found = reader.Reader.__new__(reader.Reader)
    found.lines = [{'say': 'icon, The Venetian Grain Route, icon, 3 Markets, icon', 'explain': None, 'address': 'own',
                    'tip': True, 'shown': 'icon', 'folded': [('first', 'icon', False), ('second', 'icon', False)]}]
    found.at = 0
    assert found.said() == 'Grain, The Venetian Grain Route, Wheat, 3 Markets, Venice'
    titles['first'] = []        # a tooltip that cannot be read leaves its stand-in, and only its own
    assert found.said() == 'Grain, The Venetian Grain Route, icon, 3 Markets, Venice'
    titles['second'] = ['The Venetian Grain Route']     # a title the line says already: the picture adds nothing
    assert found.said() == 'Grain, The Venetian Grain Route, icon, 3 Markets'


def test_a_number_without_a_name_says_the_title_that_names_it(monkeypatch: pytest.MonkeyPatch) -> None:
    """The skills of the character window said "9, 14, 7, 10, 8", their names only in the tooltip
    of their holder, and the advantage of a commander "character list 20" (13 December 2026), and
    the soldiers of an army "Low Quality 0", the title of their tooltip naming the quality beside
    them, where a later line names them (15 December 2026)."""
    titles = {'skill': ['Diplomacy: 9 (Average)', 'Base: 6'], 'advantage': ['Advantage', 'Leading your own army: +20'],
              'level': ['Level 19'], 'soldiers': ['0', 'Low Quality', 'Total Soldiers: 0/0', '• Levies: 0'],
              'income': ['Vassals', 'Temples in your Domain', '0.8', 'Total:', '3.8'], 'quality': ['0', 'Low Quality'],
              'prowess': ['Prowess: 5 (Poor)', 'Base: 5'], 'tax': ['Vassals', 'Temples in your Domain', '0.8', 'Total:', '3.8']}
    monkeypatch.setattr(reader.Reader, 'tip', lambda _self, line, _ground=None: tooltip.Tip(titles[line['address']], []))
    found = reader.Reader.__new__(reader.Reader)
    found.lines = [{'say': '9', 'explain': None, 'address': 'skill', 'value': '9', 'shown': '9'},
                   {'say': 'unavailable, character list 20', 'explain': None, 'address': 'advantage', 'value': '20',
                    'shown': 'character list 20'},
                   {'say': '9', 'explain': None, 'address': 'level', 'value': '9', 'shown': '9'},
                   {'say': 'soldier count 0', 'explain': None, 'address': 'soldiers', 'value': '0',
                    'shown': 'soldier count 0'},
                   {'say': 'value breakdown 3.8', 'explain': None, 'address': 'income', 'value': '3.8',
                    'shown': 'value breakdown 3.8'},
                   {'say': 'soldier count 0', 'explain': None, 'address': 'quality', 'value': '0',
                    'shown': 'soldier count 0'},
                   {'say': 'Prowess 5', 'explain': None, 'address': 'prowess', 'value': '5', 'shown': 'Prowess 5',
                    'concept': True},
                   {'say': 'Income 3.8', 'explain': None, 'address': 'tax', 'value': '3.8', 'shown': 'Income 3.8',
                    'concept': True}]
    said = []
    for at in range(len(found.lines)):
        found.at = at
        said.append(found.said())
    # the title names the number, or it goes before the number: not 9 for 19, not a part of the
    # breakdown that equals the whole, and a total standing apart under "Total:" names nothing; a
    # title beside the number itself in the tooltip is a neighbour's, and without a later line that
    # names the number its data function says it; a number a concept names takes only a title that
    # names the number itself, "Prowess: 5 (Poor)" for "Prowess 5" (15 December 2026, Doge Domenico)
    assert said == ['Diplomacy: 9 (Average)', 'unavailable, Advantage 20', 'Level 19 9', 'Total Soldiers: 0/0',
                    'Vassals 3.8', 'soldier count 0', 'Prowess: 5 (Poor)', 'Income 3.8']
    assert tooltip.names('Advantage: +20', '+20') and tooltip.names('Gold: 2.0', '2.0')
    assert not tooltip.names('Level 19', '9') and not tooltip.names('Cost 9.5', '9')


def test_the_line_of_a_row_carries_the_pictures_said_in_it() -> None:
    """A list of one entry is said in the line of its row, and so is the picture in that entry."""
    def unit(address: str, text: str, models: tuple[str, ...], rows: tuple[str, ...], tip: bool = False) -> units.Unit:
        found: units.Unit = {'text': text, 'model': models[-1], 'models': models, 'rows': rows, 'fills': None,
                             'name': '', 'state': None, 'explain': None, 'address': address, 'parent': 'top'}
        if tip:
            found['tip'], found['shown'] = True, text
        return found
    legacies = [unit('a', 'Heroes of Old', ('tracks',), ('r1',)), unit('b', 'icon', ('tracks', 'perks'), ('r1', 'p1'), True),
                unit('c', 'Lasting Line', ('tracks',), ('r2',)), unit('d', 'icon', ('tracks', 'perks'), ('r2', 'p2'), True)]
    lines = reading.sentences(legacies, 'dynasty_legacy_window')
    assert [(line['say'], line.get('folded')) for line in lines[1:]] == [
        ('Heroes of Old, icon', [('b', 'icon', False)]), ('Lasting Line, icon', [('d', 'icon', False)])]
