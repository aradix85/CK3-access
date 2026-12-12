"""The place key: which place a line names, from a link or from the gui file and the name, and what
is said of it, one sentence a press.

Measured 12 December 2026 on Harold (1.21.1.1) with real keys: on the holding view of London
"Earldom of Middle Seaxe: in the county of your capital", its de jure titles, four neighbours and
"borders a river"; in the title finder "Kingdom of Toledo, capital Toledo: south of your capital,
1620 kilometres, about 200 days"; on the bare screen "Oxford: west of your capital".
"""
import collections

import pytest

from tools.ck3 import places, reader, reading
from tools.nvda import speech


@pytest.fixture(scope='module')
def atlas() -> places.Places:
    """The places of the game files: building them asks nothing of a game, and the tests that
    would - the player's home, the numbering of a link - put their answer in."""
    return places.Places(0)


def test_the_data_types_say_what_a_name_is_of_and_the_name_of_the_call_does_not() -> None:
    assert places.kind_of('HoldingView.GetCountyTitle.GetNameNoTooltip') == 'Title'
    assert places.kind_of('ProvinceIcon.GetTitle.GetNameNoTierNoTooltip') == 'Title'
    assert places.kind_of('Title.GetName') == 'Title'
    # The call says province and gives a title; the call says location and gives a province.
    assert places.kind_of('HolyOrderCoAIcon.GetLeasedProvince.GetNameNoTierNoTooltip') == 'Title'
    assert places.kind_of('SAIActivityLocationInfo.GetLocation.GetNameNoTooltip') == 'Province'
    assert places.kind_of('HoldingView.GetCountyTitle.GetHolder') is None       # no name call
    assert places.kind_of('HoldingView.GetNoSuchCall.GetName') is None


def test_a_key_is_followed_into_its_sentence_and_the_sentences_it_names() -> None:
    words = {'HEADER': 'The $INNER$ of all', 'INNER': '[TitleViewWindow.GetTitle.GetName]', 'PLAIN': 'Save'}
    assert places.chains('HEADER', words) == ['TitleViewWindow.GetTitle.GetName']
    assert places.chains('[Title.GetName|U] and [Province.GetName]', words) == ['Title.GetName', 'Province.GetName']
    assert places.chains('PLAIN', words) == []
    assert places.chains(None, words) == []


def test_what_is_said_of_a_place() -> None:
    assert places.position('Oxford', 'west', 118.4, 14.6) == 'Oxford: west of your capital, 120 kilometres, about 15 days'
    assert places.de_jure(['e_britannia', 'k_england', 'd_essex'], ['Britannia', 'England', 'Essex']) == (
        'de jure in the duchy of Essex, the kingdom of England, the empire of Britannia')
    assert places.de_jure([], []) is None
    assert places.neighbours(['Surrey', 'Essex']) == '2 neighbouring counties: Essex, Surrey'
    assert places.neighbours([]) == places.NO_NEIGHBOURS
    # How many provinces of a river a county touches is nothing to a player; that it lies on one is.
    assert places.edges(collections.Counter({'river_provinces': 7, 'sea_zones': 2, 'unnamed': 1})) == 'borders a river, the sea'
    assert places.edges(collections.Counter()) is None


def test_a_name_is_found_at_the_end_of_the_text_by_every_name_the_files_give(atlas: places.Places) -> None:
    assert atlas.titles_named('Earldom of Middle Seaxe', 'Title') >= {'c_middlesex'}
    assert atlas.titles_named('Lunden', 'Province') == {'b_london'}
    assert atlas.titles_named('the Fatimid Sultanate', 'Title') == set()


def test_a_name_on_more_than_one_county_is_said_for_each(atlas: places.Places, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(places.Places, 'home', lambda _self: 'c_middlesex')
    source = '[ChangeGHWTargetWindowTitleItem.GetTitle.GetNameNoTooltip]'
    told = atlas.told('Kingdom of Moldavia', source, {})
    heads = [line for line in told if 'of your capital' in line]
    assert len(heads) == 2
    assert heads[0].startswith('Kingdom of Moldavia, kingdom, capital Suceava: east of your capital')
    assert heads[1].startswith('Kingdom of Moldavia, duchy, capital ')
    assert atlas.told('the Fatimid Sultanate', source, {}) == [places.NO_NAME.format('the Fatimid Sultanate')]
    assert atlas.told('Earldom of Middle Seaxe', '[HoldingView.GetCountyTitle.GetNameNoTooltip|U]', {})[0] == (
        places.AT_HOME.format('Earldom of Middle Seaxe'))
    # A text no gui file fills with a place name is no place, whatever it says.
    assert atlas.told('Save', 'SAVE', {'SAVE': 'Save'}) == []


def test_the_place_key_pressed_again_goes_on_and_stops_after_the_last(monkeypatch: pytest.MonkeyPatch,
                                                                     heard: speech.Recorder) -> None:
    told = ['Oxford: west of your capital, 120 kilometres, about 15 days', 'de jure in the county of Oxfordshire']
    monkeypatch.setattr(places.Places, 'told', lambda _self, _raw, _source, _words: list(told))
    monkeypatch.setattr(reader.Reader, 'raw', lambda _self, _line: 'Oxford')
    monkeypatch.setattr(reading, 'words_table', dict)
    found = reader.Reader.__new__(reader.Reader)
    found.lines, found.at, found.window = [{'say': 'Oxford', 'explain': None}], 0, 'layer_window'
    found.atlas = places.Places.__new__(places.Places)
    for _ in range(3):
        found.where()
    assert heard.spoken == told
    found.said()        # the line said again, as after a step: the key starts over
    found.where()
    assert heard.spoken[-1] == told[0]
    monkeypatch.setattr(places.Places, 'told', lambda _self, _raw, _source, _words: [])
    found.at = 0
    found.said()
    found.where()
    assert heard.spoken[-1] == places.NO_PLACE
