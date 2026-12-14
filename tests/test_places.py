"""The place key: which place a line names, from a link or from the gui file and the name, and what
is said of it, one sentence a press.

Measured 12 December 2026 on Harold (1.21.1.1) with real keys: on the holding view of London
"Earldom of Middle Seaxe: in the county of your capital", its de jure titles, four neighbours and
"borders a river"; in the title finder "Kingdom of Toledo, capital Toledo: south of your capital,
1620 kilometres, about 200 days"; on the bare screen "Oxford: west of your capital".
"""
import collections
import pathlib
import struct

import pytest

from product import paths
from product.disk import mapdata, mapfiles, mapscripts
from product.engine import channel
from product.map import placenames, places
from product.model import counties
from product.reader import reader
from product.reading import labels, tooltip
from product.voice import speech


@pytest.fixture(scope='module')
def atlas() -> places.Places:
    """The places of the game files: building them asks nothing of a game, and the tests that
    would - the player's home, the numbering of a link - put their answer in."""
    return places.Places(0)


REAL_REALMS = places.Places.realms


def test_a_county_is_held_by_the_title_at_the_top_of_its_de_facto_chain(atlas: places.Places,
                                                                         monkeypatch: pytest.MonkeyPatch) -> None:
    """The liege of a title stands in its record as the number of the liege's title, 0xFFFFFFFF at
    the top (Harold, 13 December 2026): Middlesex is held under Essex under England, Kent alone."""
    found = counties.Realms.__new__(counties.Realms)
    found.at, found.rows = 296, {1: 1000, 2: 2000, 3: 3000, 4: 4000}
    found.key = {1: 'c_middlesex', 2: 'd_essex', 3: 'k_england', 4: 'c_kent'}
    found.number = {key: n for n, key in found.key.items()}
    lieges = {1296: 2, 2296: 3, 3296: counties.NO_LIEGE, 4296: counties.NO_LIEGE}
    monkeypatch.setattr(channel, 'readmany', lambda addresses, _size: {a: struct.pack('<I', lieges[a]) for a in addresses})
    assert found.tops(['c_middlesex', 'c_kent', 'c_not_in_the_game']) == {'c_middlesex': 'k_england', 'c_kent': 'c_kent'}
    monkeypatch.setattr(counties, 'layout', lambda: {'liege': 296})
    monkeypatch.setattr(atlas, 'realm_of', found)
    assert REAL_REALMS(atlas, ['c_middlesex', 'c_kent']) == {'c_middlesex': 'the Kingdom of England',
                                                           'c_kent': 'the County of Kent'}
    monkeypatch.setattr(counties, 'layout', lambda: None)
    assert REAL_REALMS(atlas, ['c_middlesex']) is None
    assert REAL_REALMS(atlas, []) == {}
    # The game names a title of `definite_form` by its name alone; heard on Harold as "the empire
    # of Holy Roman Empire" for Zeeland until that was read.
    assert places.titled('e_hre', atlas.world.titles['e_hre'], atlas.words) == 'Holy Roman Empire'
    # The tier and the name in the game's own template and its word for the tier.
    assert places.titled('k_england', atlas.world.titles['k_england'], atlas.words) == 'the Kingdom of England'
    assert all(places.tier(key, atlas.words) for key in mapscripts.TIERS)      # a patch that renames one says so here
    words = {'TITLE_DEFINITIVE_NAME': 'el $TIER|U$ de $NAME$', 'kingdom': 'reino'}
    assert places.titled('k_england', {'tier': 'kingdom', 'name': 'Inglaterra'}, words) == 'el Reino de Inglaterra'


@pytest.fixture(autouse=True)
def england(monkeypatch: pytest.MonkeyPatch) -> None:
    """The realm that holds a county is read from the game; here every county is England's."""
    monkeypatch.setattr(places.Places, 'realms', lambda _self, keys: {key: 'the kingdom of England' for key in keys})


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
    """The rule of the game, measured against its own estimates: 6.3 percent on its routes."""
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
    assert places.position('Surrey', 'south', 31.0, 1.2) == 'Surrey: south of your capital, 30 kilometres, about 1 day'
    assert places.position('Iceland', 'northwest', 1500.0, None) == (
        'Iceland: northwest of your capital, 1500 kilometres, and no route leads there')
    assert places.de_jure(['the duchy of Essex', 'the kingdom of England', 'the empire of Britannia']) == (
        'de jure in the duchy of Essex, the kingdom of England, the empire of Britannia')
    assert places.de_jure([]) is None
    assert places.neighbours(['Surrey', 'Essex']) == '2 neighbouring counties: Essex, Surrey'
    assert places.neighbours([]) == 'no land neighbours'
    assert places.neighbours(['Surrey']) == '1 neighbouring county: Surrey'


def test_a_county_is_told_with_its_regions_the_water_by_name_crossings_apart_and_its_rings(
        atlas: places.Places) -> None:
    """On 1.21.1.1 (13 December 2026): London's county, Kent across the Thames estuary from Essex,
    and the Isle of Man, which no land joins to anything."""
    assert atlas.in_regions('c_middlesex', places.TUNING['player_regions']) == 'in England, the British Isles'
    assert atlas.in_regions('c_middlesex', places.TUNING['game_regions']) == 'in Britannia, Western Europe, Europe'
    assert atlas.across('c_kent') == 'across water: Essex over a river'
    assert atlas.edge('c_middlesex') == 'borders River Thames'      # the game's own name for the river
    assert 'c_surrey' in atlas.world.neighbours['c_middlesex']
    assert atlas.across('c_isle_of_man') == 'across water: Galloway over the sea'
    assert 'c_isle_of_man' not in atlas.world.neighbours
    two = atlas.world.ring('c_middlesex', 2)
    assert 'c_kent' in two and 'c_surrey' not in two and 'c_middlesex' not in two
    assert [said.split(':')[0] for said in atlas.rings('c_middlesex')] == ['ring 2', 'ring 3']


def test_every_kind_of_province_default_map_names_is_read_from_a_list_and_from_a_range(atlas: places.Places) -> None:
    """Until 13 December 2026 only a range was read, so the Siberian Wastes (1464) and the Eastern
    Sahara (730), each in a list, were land a route could cross; a kind the file brings that the
    map layer does not know would be the same silence."""
    text = (pathlib.Path(paths.require('GAME')) / 'game' / 'map_data' / 'default.map').read_text(
        encoding='utf-8', errors='replace')
    named = {found.group(1) for found in mapfiles.KIND_LINE.finditer(text)}
    assert named == set(mapfiles.KINDS)
    assert atlas.world.kinds[1464] == atlas.world.kinds[730] == 'impassable_mountains'
    assert atlas.world.kinds[632] == 'sea_zones'                 # `sea_zones = RANGE { 632 641 }`
    assert atlas.water(730) == 'impassable terrain' and atlas.water(632)


def test_every_region_the_place_key_names_is_still_a_named_region_of_the_game(atlas: places.Places) -> None:
    for key in places.TUNING['player_regions'] + places.TUNING['game_regions']:
        assert key in atlas.world.regions and key in atlas.words and atlas.world.held(key), key


def test_a_name_is_found_at_the_end_of_the_text_by_every_name_the_files_give(atlas: places.Places) -> None:
    assert atlas.titles_named('Earldom of Middle Seaxe', 'Title') >= {'c_middlesex'}
    assert atlas.titles_named('Lunden', 'Province') == {'b_london'}
    assert atlas.titles_named('the Fatimid Sultanate', 'Title') == set()


def test_the_tier_word_picks_the_title_in_any_language_of_the_game() -> None:
    """The tier word is the longest the text before the name starts with, whatever stands
    between: "Ducado de" in Spanish as much as "Duchy of" in English."""
    little = places.Places.__new__(places.Places)
    little.by_name = collections.defaultdict(set, {'Moldavia': {'d_moldavia', 'k_moldavia'}})
    little.longest = ['Moldavia']
    little.tiers = {'Ducado': {'d'}, 'Gran Ducado': {'k'}, 'Duchy': {'d'}, 'Reino': {'k'}}
    little.tier_order = sorted(little.tiers, key=len, reverse=True)
    little.order = placenames.title_order({'TITLE_TIERED_NAME': '$TIER|U$ de $NAME$',
                                       'TITLE_DEFINITIVE_NAME': 'el $TIER|U$ de $NAME$'})
    assert little.titles_named('Ducado de Moldavia', 'Title') == {'d_moldavia'}
    assert little.titles_named('Gran Ducado de Moldavia', 'Title') == {'k_moldavia'}
    assert little.titles_named('Duchy of Moldavia', 'Title') == {'d_moldavia'}
    assert little.titles_named('Moldavia', 'Title') == {'d_moldavia', 'k_moldavia'}     # no tier word: each


def test_a_name_first_language_and_one_that_writes_name_and_tier_together() -> None:
    """Japanese and Chinese write the name and its tier together, the name first, and Korean the
    name first with a space or its particle 의 (the game's templates, 13 December 2026)."""
    english = placenames.title_order({'TITLE_TIERED_NAME': '$TIER|U$ of $NAME$',
                                  'TITLE_DEFINITIVE_NAME': 'the $TIER|U$ of $NAME$'})
    japanese = placenames.title_order({'TITLE_TIERED_NAME': '$NAME$$TIER|U$', 'TITLE_DEFINITIVE_NAME': '$NAME$$TIER|U$'})
    korean = placenames.title_order({'TITLE_TIERED_NAME': '$NAME$ $TIER|U$', 'TITLE_DEFINITIVE_NAME': '$NAME$의 $TIER|U$'})
    assert english == placenames.Order(False, frozenset({' '}))
    assert japanese == placenames.Order(True, frozenset({''})) and korean == placenames.Order(True, frozenset({' ', '의'}))
    with pytest.raises(ValueError, match='both sides'):
        placenames.title_order({'TITLE_TIERED_NAME': '$TIER|U$ $NAME$', 'TITLE_DEFINITIVE_NAME': '$NAME$$TIER|U$'})
    little = places.Places.__new__(places.Places)
    little.by_name = collections.defaultdict(set, {'イングランド': {'k_england'}, 'モルダヴィア': {'d_moldavia', 'k_moldavia'},
                                                   '몰다비아': {'d_moldavia', 'k_moldavia'}})
    little.longest = sorted(little.by_name, key=len, reverse=True)
    little.tiers = {'王国': {'k'}, '公爵領': {'d'}, '왕국': {'k'}, '공작령': {'d'}}
    little.tier_order = sorted(little.tiers, key=len, reverse=True)
    little.order = japanese
    assert little.titles_named('モルダヴィア公爵領', 'Title') == {'d_moldavia'}
    assert little.titles_named('イングランド王国', 'Title') == {'k_england'}
    assert little.titles_named('イングランド', 'Title') == {'k_england'}
    assert little.titles_named('イングランド人の国', 'Title') == set()      # a longer word, not a tier
    assert little.stands_in('イングランド', '摂政イングランド王国') and not little.stands_in('英国', 'イングランド')
    little.order = korean
    assert little.titles_named('몰다비아 공작령', 'Title') == {'d_moldavia'}
    assert little.titles_named('몰다비아의 왕국', 'Title') == {'k_moldavia'}
    assert not little.stands_in('몰다비아', '몰다비아의')
    little.order = english
    assert little.stands_in('Roman Rite', 'Head of the Roman Rite') and not little.stands_in('Roman', 'Romania')


def test_a_name_on_more_than_one_county_is_said_for_each_unless_its_tier_says_which(
        atlas: places.Places, monkeypatch: pytest.MonkeyPatch) -> None:
    """On Harold the reader said "Duchy of Moldavia, kingdom, capital Suceava" (13 December 2026)."""
    monkeypatch.setattr(places.Places, 'home', lambda _self: 'c_middlesex')
    source = '[ChangeGHWTargetWindowTitleItem.GetTitle.GetNameNoTooltip]'
    heads = [line for line in atlas.told('Moldavia', source, {}) if 'of your capital' in line]
    assert len(heads) == 2
    assert heads[0].startswith('Moldavia, Kingdom, capital Suceava: east of your capital')
    assert heads[1].startswith('Moldavia, Duchy, capital ')
    assert [line for line in atlas.told('Kingdom of Moldavia', source, {}) if 'of your capital' in line] == [
        line.replace('Moldavia, Kingdom,', 'Kingdom of Moldavia,') for line in heads[:1]]
    duchy = atlas.told('Duchy of Moldavia', source, {})[0]
    assert duchy.startswith('Duchy of Moldavia, capital ') and 'Kingdom' not in duchy
    assert atlas.tiers['Earldom'] == {'c'} and atlas.tiers['Duchy'] == {'d'}
    assert atlas.told('the Fatimid Sultanate', source, {}) == [
        'the Fatimid Sultanate: no title in the files of the game has this name, so its place is not known']
    assert atlas.told('Earldom of Middle Seaxe', '[HoldingView.GetCountyTitle.GetNameNoTooltip|U]', {})[0] == (
        'Earldom of Middle Seaxe: in the county of your capital')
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
    assert atlas.told(courtier, None, {}) == ['Hereberht Cornwall: holds no land of their own']
    earl = atlas.told('\x15ONCLICK:CHARACTER,1 \x15TOOLTIP:CHARACTER,1 \x15L Earl Leofwine\x15!\x15!\x15!', None, {})
    assert earl[0].startswith('Earl Leofwine, capital Kent: ')
    # The house list links its empty head to no one: nothing on screen, so no place.
    assert placenames.links('\x15ONCLICK:CHARACTER,4294967295 \x15TOOLTIP:CHARACTER,4294967295 \x15L \x15!\x15!\x15!') == []
    assert placenames.links('\x15TOOLTIP:LANDED_TITLE,7 \x15high Kent\x15!\x15! and \x15TOOLTIP:PROVINCE,3 Dover\x15!') == [
        ('LANDED_TITLE', 7, 'Kent'), ('PROVINCE', 3, 'Dover')]
    # A faith's number stands in its click, its tooltip names it by key (Personal Beliefs, Harold).
    faith = ('\x15weak Part of the \x15!\x15ONCLICK:FAITH,14 \x15TOOLTIP:FAITH,catholic \x15L; Catholic\x15!\x15!\x15! '
             '\x15E; \x15TOOLTIP:GAME_CONCEPT,faith Faith\x15!\x15!')
    assert placenames.links(faith) == [('FAITH', 14, 'Catholic')]
    assert len(placenames.links(courtier)) == 1         # the tooltip inside the click is the same courtier


def test_the_place_key_pressed_again_goes_on_and_stops_after_the_last(monkeypatch: pytest.MonkeyPatch,
                                                                     heard: speech.Recorder) -> None:
    told = ['Oxford: west of your capital, 120 kilometres, about 15 days', 'de jure in the county of Oxfordshire']
    oxford = placenames.Named('Oxford', {'c_oxford': ''}, False)
    monkeypatch.setattr(places.Places, 'named', lambda _self, _raw, _source, _words: [oxford])
    monkeypatch.setattr(places.Places, 'said', lambda _self, found: list(told) if found else [])
    monkeypatch.setattr(reader.Reader, 'raw', lambda _self, _line: 'Oxford')
    monkeypatch.setattr(labels, 'words_table', dict)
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
    assert heard.spoken[-1] == 'no place here'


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
    assert atlas.in_tooltip(QUEEN) == [placenames.Named('Located in Middle Seaxe', {county: ''}, False, 1527)]
    assert atlas.said(atlas.in_tooltip(QUEEN))[0] == 'Located in Middle Seaxe: in the county of your capital'
    duke = atlas.said(atlas.in_tooltip(EADWIN))
    assert duke[0].startswith('Located in Leicestershire: north') and 'of your capital' in duke[0]
    # At sea a traveller is still somewhere: measured from the province itself.
    sea = next(p for p, kind in atlas.world.kinds.items() if kind == 'sea_zones' and p in atlas.world.centres)
    assert ' of your capital, ' in atlas.said([placenames.Named('Located in the sea', {}, False, sea)])[0]


def test_a_line_that_names_no_place_asks_the_tooltip_on_it_and_then_on_its_portrait(
        atlas: places.Places, monkeypatch: pytest.MonkeyPatch, heard: speech.Recorder) -> None:
    monkeypatch.setattr(places.Places, 'home', lambda _self: 'c_middlesex')
    asked: list[str] = []

    def tip_on(_self: reader.Reader, address: str | None) -> tooltip.Tip:
        asked.append(str(address))
        return tooltip.Tip(['Located in Middle Seaxe'], [], QUEEN) if address == '0x2' else tooltip.NONE
    monkeypatch.setattr(reader.Reader, 'tip_on', tip_on)
    monkeypatch.setattr(reader.Reader, 'raw', lambda _self, _line: 'Hereberht Godwineson Cornwall')
    monkeypatch.setattr(labels, 'words_table', dict)
    found = reader.Reader.__new__(reader.Reader)
    found.lines = [{'say': 'Hereberht Godwineson Cornwall', 'explain': None, 'address': '0x1', 'right': '0x2'}]
    found.at, found.window, found.ground, found.atlas = 0, 'marriage_interaction_window', None, atlas
    found.where()
    assert asked == ['0x1', '0x2']
    assert heard.spoken == ['Located in Middle Seaxe: in the county of your capital']
