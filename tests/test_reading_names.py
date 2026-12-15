"""The name a bare number gets from the data function that fills it, and how a row folds the
lists it carries, without the game.

Measured 10 December 2026 over the harvest: the war overview said its losses as "not zero 0", a
cost in the men-at-arms view as "is valid", the strength of a faction member as "int 2703", and a
marriage candidate with five skills and one ally as "6 skill items".
"""
from typing import cast

import pytest

from product.disk import guibuild
from product.engine import onscreen, recorded
from product.reading import filetips, labels, reading, screenrules, units, widgets


@pytest.mark.parametrize(('call', 'name'), [
    ("[Select_CString(NotZero(WarSide.GetBattleLosses), '#n', '#low')] [WarSide.GetBattleLosses|*1]",
     'battle losses'),
    (('[Select_CString( MenAtArmsTypeView.GetSelectedTitle.IsValid, '
      'MenAtArmsType.GetTitleRegimentCostString( GetPlayer ), MenAtArmsType.GetCostString( GetPlayer ) )]'),
     'title regiment cost'),
    ("[CharacterListItem.GetInt('military_strength')]", 'military strength'),
    ('[HoldingView.CalcNumOccupiedBuildSlots|V]/[HoldingView.EstimateTotalNumAvailableBuildSlots]',
     'num occupied build slots'),
    ('[House.CalculateHouseCurrentMilitaryStrength]', 'house current military strength'),
    ('[SettingValue.GetFormatedValue]', 'setting value'),
    ('[GetDataModelSize(LedgerWindow.GetWars)]', 'wars'),
    ('[Faith.GetIssueCount]', 'issue count'),
])
def test_a_number_is_named_after_what_it_is_and_not_after_how_it_is_chosen(call: str, name: str) -> None:
    assert labels.name_of(call) == name


@pytest.mark.parametrize(('call', 'name'), [
    # A call on an object goes before a bare call around it; a number written with its type
    # names nothing. It said "(int32)0" in the holding view (12 December 2026, Harold).
    (("[GetColoredValueString( Multiply_CFixedPoint( TradeMarketRealmNeed.GetTotalUnmet, '(CFixedPoint)-1' ), "
      "'trade', '(int32)0' )]"), 'total unmet'),
    # An icon in front of the value is no value, and the key a call takes says which.
    ("[prowess_i][Character.GetSkill( 'prowess' )]", 'prowess'),
    ("[MenAtArmsType.GetStat( GetPlayer, Province.Self, Title.Self, 'damage' )]", 'damage'),
    # A count keeps the name of what it counts, an object handed in is no value, and neither is a
    # name that builds a key.
    ("[GetNumberOfValidInteractionsWithFilter(Character.Self, 'accolade')]",
     'number of valid interactions with filter'),
    (("[FaithWindow.GetNumberOfValidInteractionsWithFilter( Character.Self, ConcatIfNeitherEmpty( "
      "'interaction_category_', PdxGuiWidget.AccessParent.GetName ) )]"), 'number of valid interactions with filter'),
    ("[GetTabItemsCount('family')]", 'family'),
    # A call without arguments keeps its chain whole, and a lookup by place says nothing of the
    # value: they said "make scope" and "succession order by index" (15 December 2026).
    ("[Character.MakeScope().ScriptValue( 'governor_efficiency_presented' )|V0]", 'governor efficiency presented'),
    ('[AppointmentCandidateCharacterList.GetSuccessionOrderByIndex( CharacterListItem.GetIndex )|0]',
     'succession order'),
])
def test_the_value_is_what_an_object_gives_and_its_own_key_says_which(call: str, name: str) -> None:
    assert labels.name_of(call) == name


def test_a_text_written_as_a_key_is_filled_by_the_data_function_of_its_localisation() -> None:
    """The gui file of the voting window writes a key whose text carries the number, as the game
    shows it: it said "17" and says "number of approvers 17" (15 December 2026)."""
    words = {'LAW_CHANGE_WINDOW_NUM_APPROVE': '@law_approve_icon! #P [LawChangeWindow.GetNumberOfApprovers]#!',
             'CANCEL': 'Cancel'}
    approve: guibuild.Node = {'type': 'text_single', 'attrs': [('text', 'LAW_CHANGE_WINDOW_NUM_APPROVE')], 'children': []}
    fills = widgets.fills(approve, words)
    assert fills == words['LAW_CHANGE_WINDOW_NUM_APPROVE']
    assert labels.label_of(fills) == 'number of approvers'
    assert widgets.fills({'type': 'text_single', 'attrs': [('text', 'CANCEL')], 'children': []}, words) is None
    assert widgets.fills({'type': 'text_single', 'attrs': [('text', '[Character.GetGold|0]')], 'children': []},
                         words) == '[Character.GetGold|0]'


def test_a_concept_names_a_number_by_the_own_words_of_its_data_function() -> None:
    """`SkillItem.GetValue` says only value, so Skill, its kind, names it, but not which skill, and
    the title before the number in the game's tooltip goes first; Prowess names `GetProwess` itself.

    A tooltip on the number is asked either way (15 December 2026)."""
    assert labels.own_name('[SkillItem.GetValue]') == (None, 'SkillItem')
    assert labels.label_of('[SkillItem.GetValue]') == 'Skill'
    assert not labels.names_itself('[SkillItem.GetValue]')
    assert labels.names_itself('[Character.GetProwess|0]')
    assert not labels.names_itself('[Character.GetMilitaryStrengthText]')     # no concept
    tipped: guibuild.Node = {'type': 'text_single', 'attrs': [('tooltip', 'SKILL_TT')], 'children': []}
    number = cast(recorded.Harvested, {'address': 'n', 'parent': ''})
    source_of: dict[int, guibuild.Node | None] = {id(number): tipped}
    assert filetips.names_number(number, {'n': number}, source_of, {})
    assert not filetips.names_number(number, {'n': number}, {id(number): None}, {})


def test_a_value_is_named_by_the_concept_of_the_game_in_its_language(monkeypatch: pytest.MonkeyPatch) -> None:
    """Where the words of a data function name a concept of the game, the concept says it, in the
    language the game is set to; elsewhere the words themselves."""
    assert labels.label_of('[Character.GetGold|0]') == 'Gold'
    assert labels.label_of('[WarItem.GetWarScore]') == 'War Score'
    assert labels.label_of("[Character.GetSkill( 'prowess' )]") == 'Prowess'
    assert labels.label_of('[Character.GetMilitaryStrengthText]') == 'military strength'      # no concept
    words = {**labels.words_table(), 'game_concept_gold': 'Oro'}
    monkeypatch.setattr(labels, 'words_table', lambda: words)
    assert labels.label_of('[Character.GetGold|0]') == 'Oro'


def unit(text: str, lists: tuple[str, ...], rows: tuple[str, ...], fills: str | None = None) -> units.Unit:
    return {'text': text, 'model': lists[-1], 'models': lists, 'rows': rows, 'fills': fills, 'name': '',
            'state': None, 'explain': None, 'address': 'unit ' + text, 'parent': rows[-1]}


def test_a_row_folds_each_of_its_lists_by_itself() -> None:
    candidates, skills, allies = '[List.GetCandidates]', '[Candidate.GetSkills]', '[Candidate.GetAllies]'
    found = [unit('Anna', (candidates,), ('a',)),
             unit('Diplomacy', (candidates, skills), ('a', 'a1')),
             unit('Martial', (candidates, skills), ('a', 'a2')),
             unit('854', (candidates, allies), ('a', 'a3'), '[Character.GetMilitaryStrengthText]'),
             unit('Bea', (candidates,), ('b',))]
    lines = reading.sentences(found, 'no such window')
    said = [line['say'] for line in lines]
    assert 'Anna, 2 Skills, military strength 854' in said     # skills is a concept of the game, the rest not
    assert 'Bea' in said
    # The items of a counted list go with the row, for the reader to open under it; one said in
    # full needs none.
    anna = next(line for line in lines if line['say'].startswith('Anna'))
    assert [item['say'] for item in anna.get('inner', [])] == ['Diplomacy', 'Martial']
    assert [item['address'] for item in anna.get('inner', [])] == ['unit Diplomacy', 'unit Martial']


def test_a_list_in_a_row_goes_with_the_line_before_it() -> None:
    """A trade route said its markets and the months of its income chart after Remove, the last
    line of its row, with their items mixed under it (13 December 2026, Doge Domenico)."""
    routes, markets, months = '[Trade.GetProfitRoutes]', '[Route.GetMarkets]', '[Route.GetProfitHistoryMonths]'
    found = [unit('Grain Route', (routes,), ('r',)),
             unit('Venice', (routes, markets), ('r', 'm1')),
             unit('Verona', (routes, markets), ('r', 'm2')),
             unit('0', (routes,), ('r',)),
             unit('February', (routes, months), ('r', 'p1')),
             unit('March', (routes, months), ('r', 'p2')),
             unit('Remove', (routes,), ('r',))]
    lines = reading.sentences(found, 'no such window')
    assert [line['say'] for line in lines] == ['Grain Route, 2 Markets', '0, 2 profit history months', 'Remove']
    assert [[item['say'] for item in line.get('inner', [])] for line in lines] == [
        ['Venice', 'Verona'], ['February', 'March'], []]


def test_a_widget_that_appears_under_the_mouse_is_there_at_alpha_zero() -> None:
    """The months of the income chart are buttons at alpha zero that the mouse brings up
    (window_trade.gui, 1.21.1.1): the reading rule counts them, a widget at zero without that
    state stays hidden, and so does one under a parent at zero."""
    enter: guibuild.Node = {'type': 'state', 'attrs': [('name', '_mouse_enter'), ('alpha', '1')], 'children': []}
    month: guibuild.Node = {'type': 'button', 'attrs': [('alpha', '0')], 'children': [enter]}
    assert widgets.appears(month)
    assert not widgets.appears({'type': 'button', 'attrs': [('alpha', '0')], 'children': []})
    assert not widgets.appears(None)
    chart = cast(recorded.Harvested, {'address': 'c', 'parent': '', 'state': 0, 'alpha': 1.0})
    button = cast(recorded.Harvested, {'address': 'b', 'parent': 'c', 'state': 0, 'alpha': 0.0})
    by_address = {'c': chart, 'b': button}
    assert onscreen.shown_in_record(button, by_address, hover=True)
    assert not onscreen.shown_in_record(button, by_address)
    chart['alpha'] = 0.0
    assert not onscreen.shown_in_record(button, by_address, hover=True)


def test_the_end_of_a_list_is_silent_but_under_the_options_of_an_event() -> None:
    """Her decision: a list is announced once and its end is silent, with a closing line under
    the options of an event alone, which `screens\\event.screen` asks for with `close = after`."""
    candidates, options = '[List.GetCandidates]', '[EventWindowData.GetOptions]'
    said = [line['say'] for line in reading.sentences(
        [unit('Anna', (candidates,), ('a',)), unit('Bea', (candidates,), ('b',))], 'no such window')]
    assert said == ['2 candidates:', 'Anna', 'Bea']
    # in any window that shows the options of an event, the three the screen file names or not
    said = [line['say'] for line in reading.sentences(
        [unit('Fight', (options,), ('a',)), unit('Flee', (options,), ('b',))], 'big_event_window')]
    assert said == ['2 options:', 'Fight', 'Flee', 'end of the options']
    assert screenrules.closes("[DataModelSkipLast(EventWindowData.GetOptions, '(int32)1')]")
    assert not screenrules.closes('[EventWindowData.GetOptionsCount]') and not screenrules.closes(candidates)
