"""The name a bare number gets from the data function that fills it, and how a row folds the
lists it carries, without the game.

Measured 10 December 2026 over the harvest: the war overview said its losses as "not zero 0", a
cost in the men-at-arms view as "is valid", the strength of a faction member as "int 2703", and a
marriage candidate with five skills and one ally as "6 skill items".
"""
import pytest

from tools.ck3 import reading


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
    assert reading.name_of(call) == name


def unit(text: str, lists: tuple[str, ...], rows: tuple[str, ...], fills: str | None = None) -> reading.Unit:
    return {'text': text, 'model': lists[-1], 'models': lists, 'rows': rows, 'fills': fills, 'name': '',
            'state': None, 'explain': None, 'address': 'unit ' + text, 'parent': rows[-1]}


def test_a_row_folds_each_of_its_lists_by_itself() -> None:
    candidates, skills, allies = '[List.GetCandidates]', '[Candidate.GetSkills]', '[Candidate.GetAllies]'
    found = [unit('Anna', (candidates,), ('a',)),
             unit('Diplomacy', (candidates, skills), ('a', 'a1')),
             unit('Martial', (candidates, skills), ('a', 'a2')),
             unit('854', (candidates, allies), ('a', 'a3'), '[Character.GetMilitaryStrengthText]'),
             unit('Bea', (candidates,), ('b',))]
    said = [line['say'] for line in reading.sentences(found, 'no such window')]
    assert 'Anna, 2 skills, military strength 854' in said
    assert 'Bea' in said
