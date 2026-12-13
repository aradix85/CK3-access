"""The place key: which place a line names, from a link or from the gui file and the name, and what
is said of it, one sentence a press.

Measured 12 December 2026 on Harold (1.21.1.1) with real keys: on the holding view of London
"Earldom of Middle Seaxe: in the county of your capital", its de jure titles, four neighbours and
"borders a river"; in the title finder "Kingdom of Toledo, capital Toledo: south of your capital,
1620 kilometres, about 200 days"; on the bare screen "Oxford: west of your capital".
"""
import collections

import pytest

from tools.ck3 import mapdata, places, reader, reading, tooltip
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


def little_map() -> mapdata.Map:
    """Three provinces in a row and one beside them: a slow hill in the middle, then the sea."""
    little = mapdata.Map.__new__(mapdata.Map)
    little.centres = {1: (0.0, 0.0), 2: (10.0, 0.0), 3: (20.0, 0.0), 4: (10.0, 10.0)}
    little.kinds = {3: 'sea_zones'}
    little.pace = {1: 1.0, 2: 0.5, 3: 1.0, 4: 1.0}
    little.travel = {'TRAVEL_EMBARK_COST': 15.0, 'TRAVEL_DISEMBARK_COST': 5.0}
    little.adjacent = collections.defaultdict(set, {1: {2, 4}, 2: {1, 3, 4}, 3: {2}, 4: {1, 2}})
    return little


def test_a_step_is_the_distance_over_the_speed_slowed_by_the_terrain_left() -> None:
    """The rule of the game, measured against its own estimates: 6.5 percent on its routes."""
    little = little_map()
    assert little.step_days(1, 2, 5.0, 7.0) == 2.0
    assert little.step_days(2, 1, 5.0, 7.0) == 4.0                  # off the hill at half speed
    assert little.step_days(2, 3, 5.0, 7.0) == 4.0 + 15.0           # and onto a ship
    assert little.step_days(3, 2, 5.0, 7.0) == 10.0 / 7.0 + 5.0     # off it, from the water
    assert little.fastest(1, 3, 5.0, 7.0) == 2.0 + 19.0
    assert little.fastest(4, 1, 5.0, 7.0) == pytest.approx(2 ** 0.5 * 2.0)
    assert little.fastest(1, 9, 5.0, 7.0) is None


def test_what_is_said_of_a_place() -> None:
    assert places.position('Oxford', 'west', 118.4, 14.6) == 'Oxford: west of your capital, 120 kilometres, about 15 days'
    assert places.position('Iceland', 'northwest', 1500.0, None) == (
        'Iceland: northwest of your capital, 1500 kilometres, and no route leads there')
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


def test_a_name_on_more_than_one_county_is_said_for_each_unless_its_tier_says_which(
        atlas: places.Places, monkeypatch: pytest.MonkeyPatch) -> None:
    """On Harold the reader said "Duchy of Moldavia, kingdom, capital Suceava" (13 December 2026)."""
    monkeypatch.setattr(places.Places, 'home', lambda _self: 'c_middlesex')
    source = '[ChangeGHWTargetWindowTitleItem.GetTitle.GetNameNoTooltip]'
    heads = [line for line in atlas.told('Moldavia', source, {}) if 'of your capital' in line]
    assert len(heads) == 2
    assert heads[0].startswith('Moldavia, kingdom, capital Suceava: east of your capital')
    assert heads[1].startswith('Moldavia, duchy, capital ')
    assert [line for line in atlas.told('Kingdom of Moldavia', source, {}) if 'of your capital' in line] == [
        line.replace('Moldavia, kingdom,', 'Kingdom of Moldavia,') for line in heads[:1]]
    duchy = atlas.told('Duchy of Moldavia', source, {})[0]
    assert duchy.startswith('Duchy of Moldavia, capital ') and 'kingdom' not in duchy
    assert atlas.tiers['Earldom'] == {'c'} and atlas.tiers['Duchy'] == {'d'}
    assert atlas.told('the Fatimid Sultanate', source, {}) == [places.NO_NAME.format('the Fatimid Sultanate')]
    assert atlas.told('Earldom of Middle Seaxe', '[HoldingView.GetCountyTitle.GetNameNoTooltip|U]', {})[0] == (
        places.AT_HOME.format('Earldom of Middle Seaxe'))
    # A text no gui file fills with a place name is no place, whatever it says.
    assert atlas.told('Save', 'SAVE', {'SAVE': 'Save'}) == []


def test_a_character_a_link_names_is_placed_by_its_capital_or_said_to_hold_none(
        atlas: places.Places, monkeypatch: pytest.MonkeyPatch) -> None:
    """The marriage window says "Choose someone for Hereberht Cornwall to marry" with a link to the
    courtier, 44355, who holds no land (Harold, 13 December 2026)."""
    monkeypatch.setattr(places.Places, 'home', lambda _self: 'c_middlesex')
    monkeypatch.setattr(places.Places, 'seat', lambda _self, handle: 'c_kent' if handle == 1 else None)
    courtier = ('\x15I Choose someone for \x15ONCLICK:CHARACTER,44355 \x15TOOLTIP:CHARACTER,44355 \x15L '
                '\x15high Hereberht\x15! \x15high Cornwall\x15!\x15!\x15!\x15! to marry\x15!')
    assert atlas.told(courtier, None, {}) == [places.NO_SEAT.format('Hereberht Cornwall')]
    earl = atlas.told('\x15ONCLICK:CHARACTER,1 \x15TOOLTIP:CHARACTER,1 \x15L Earl Leofwine\x15!\x15!\x15!', None, {})
    assert earl[0].startswith('Earl Leofwine, capital Kent: ')
    # The house list links its empty head to no one: nothing on screen, so no place.
    assert places.links('\x15ONCLICK:CHARACTER,4294967295 \x15TOOLTIP:CHARACTER,4294967295 \x15L \x15!\x15!\x15!') == []
    assert places.links('\x15TOOLTIP:LANDED_TITLE,7 \x15high Kent\x15!\x15! and \x15TOOLTIP:PROVINCE,3 Dover\x15!') == [
        ('LANDED_TITLE', 7, 'Kent'), ('PROVINCE', 3, 'Dover')]


def test_the_place_key_pressed_again_goes_on_and_stops_after_the_last(monkeypatch: pytest.MonkeyPatch,
                                                                     heard: speech.Recorder) -> None:
    told = ['Oxford: west of your capital, 120 kilometres, about 15 days', 'de jure in the county of Oxfordshire']
    oxford = places.Named('Oxford', {'c_oxford': ''}, False)
    monkeypatch.setattr(places.Places, 'named', lambda _self, _raw, _source, _words: [oxford])
    monkeypatch.setattr(places.Places, 'said', lambda _self, found: list(told) if found else [])
    monkeypatch.setattr(reader.Reader, 'raw', lambda _self, _line: 'Oxford')
    monkeypatch.setattr(reading, 'words_table', dict)
    found = reader.Reader.__new__(reader.Reader)
    found.lines, found.at, found.window, found.ground = [{'say': 'Oxford', 'explain': None}], 0, 'layer_window', None
    found.atlas = places.Places.__new__(places.Places)
    for _ in range(3):
        found.where()
    assert heard.spoken == told
    found.said()        # the line said again, as after a step: the key starts over
    found.where()
    assert heard.spoken[-1] == told[0]
    monkeypatch.setattr(places.Places, 'named', lambda _self, _raw, _source, _words: [])
    found.at = 0
    found.said()
    found.where()
    assert heard.spoken[-1] == places.NO_PLACE


# The tooltip of the queen's name in the council, as memory held it (Harold, 13 December 2026).
QUEEN = ('\x15I Click to view\nRight-click to interact\x15!', 'Your Wife and Queen',
         'Located in \x15ONCLICK:PROVINCE,1527 \x15TOOLTIP:PROVINCE,1527 \x15L; Middle Seaxe\x15!\x15!\x15!',
         ('\x15E; \x15TOOLTIP:GAME_CONCEPT,spouse Spouse\x15!\x15!: \x15ONCLICK:CHARACTER,37773 '
          '\x15TOOLTIP:CHARACTER,37773 \x15L King Harold of England\x15!\x15!\x15!'))
# Of a duke: the titles he is heir to are no place he is in.
EADWIN = ('Heir to:\n\x15TOOLTIP:LANDED_TITLE,262 Duchy of Deira\x15!',
          'Located in \x15ONCLICK:PROVINCE,1615 \x15TOOLTIP:PROVINCE,1615 \x15L; Leicestershire\x15!\x15!\x15!')


def test_a_tooltip_places_a_character_where_it_is_by_the_sentence_of_the_game(
        atlas: places.Places, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(places.Places, 'home', lambda _self: 'c_middlesex')
    county = atlas.world.county_of[1527]
    assert atlas.in_tooltip(QUEEN) == [places.Named('Located in Middle Seaxe', {county: ''}, False, 1527)]
    assert atlas.said(atlas.in_tooltip(QUEEN))[0] == places.AT_HOME.format('Located in Middle Seaxe')
    duke = atlas.said(atlas.in_tooltip(EADWIN))
    assert duke[0].startswith('Located in Leicestershire: north') and 'of your capital' in duke[0]
    # At sea a traveller is still somewhere: measured from the province itself.
    sea = next(p for p, kind in atlas.world.kinds.items() if kind == 'sea_zones' and p in atlas.world.centres)
    assert ' of your capital, ' in atlas.said([places.Named('Located in the sea', {}, False, sea)])[0]


def test_a_line_that_names_no_place_asks_the_tooltip_on_it_and_then_on_its_portrait(
        atlas: places.Places, monkeypatch: pytest.MonkeyPatch, heard: speech.Recorder) -> None:
    monkeypatch.setattr(places.Places, 'home', lambda _self: 'c_middlesex')
    asked: list[str] = []

    def tip_on(_self: reader.Reader, address: str | None) -> tooltip.Tip:
        asked.append(str(address))
        return tooltip.Tip(['Located in Middle Seaxe'], [], QUEEN) if address == '0x2' else tooltip.NONE
    monkeypatch.setattr(reader.Reader, 'tip_on', tip_on)
    monkeypatch.setattr(reader.Reader, 'raw', lambda _self, _line: 'Hereberht Godwineson Cornwall')
    monkeypatch.setattr(reading, 'words_table', dict)
    found = reader.Reader.__new__(reader.Reader)
    found.lines = [{'say': 'Hereberht Godwineson Cornwall', 'explain': None, 'address': '0x1', 'right': '0x2'}]
    found.at, found.window, found.ground, found.atlas = 0, 'marriage_interaction_window', None, atlas
    found.where()
    assert asked == ['0x1', '0x2']
    assert heard.spoken == [places.AT_HOME.format('Located in Middle Seaxe')]
