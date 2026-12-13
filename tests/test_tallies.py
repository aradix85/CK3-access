"""A faith, a rite and a culture told by their counties, and the save read to derive where those stand.

Measured 13 December 2026 on Harold (1.21.1.1), without debug mode: "Catholic, 673 counties, the
nearest Middlesex" from the line of Personal Beliefs, and Anglo-Saxon with 38 counties, where the
culture window of the game itself says 38.
"""
import pytest

from tools.ck3 import counties, countymodel, numbering, places, records, tallies


@pytest.fixture(scope='module')
def atlas() -> places.Places:
    return places.Places(0)


def test_a_faith_a_rite_and_a_culture_are_told_by_their_counties(atlas: places.Places,
                                                                  monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(places.Places, 'home', lambda _self: 'c_middlesex')
    monkeypatch.setattr(counties, 'keyed', lambda _pid: {})
    monkeypatch.setattr(numbering, 'keys', lambda _pid, kind: {
        'holy_site': {0: 'jerusalem', 4: 'kent'}, 'faith': {14: 'catholic', 20: 'sunni'},
        'rite': {0: 'roman_rite'}, 'culture': {242: 'anglo_saxon'}}[kind])
    monkeypatch.setattr(counties, 'read', lambda _keys: {'c_middlesex': counties.County(0, 242, 13, 1),
                                                          'c_kent': counties.County(0, 242, 9, 2),
                                                          'c_toledo': counties.County(5, 100, 4, 3)})
    monkeypatch.setattr(counties, 'faiths_of_rites', lambda _pid: {0: 14, 5: 20})
    monkeypatch.setattr(counties, 'holy_faiths', lambda _pid: {0: [14, 15], 4: [14]})
    # The holder of Kent is of another culture and faith: one county in another's hands.
    monkeypatch.setattr(records, 'fields_of', lambda _pid, _handles: {1: {'rite': 0, 'culture': 242},
                                                                      2: {'rite': 5, 'culture': 100},
                                                                      3: {'rite': 5, 'culture': 100}})
    tally = tallies.Tallies(atlas)
    culture = tally.told('\x15ONCLICK:CULTURE,242 \x15TOOLTIP:CULTURE,242 \x15L; Anglo-Saxon\x15!\x15!\x15!', None, {})
    assert culture[0] == places.AT_HOME.format('Anglo-Saxon, 2 counties, the nearest Middlesex')
    assert culture[1].startswith('reaches from Middlesex in the north to Kent in the south')
    assert culture[2:] == ['1 of them held by a ruler of another culture', 'average prosperity 11.0']
    catholic = tally.told('\x15ONCLICK:FAITH,14 \x15TOOLTIP:FAITH,catholic \x15L; Catholic\x15!\x15!\x15!', None, {})
    assert catholic[2:] == ['1 of them held by a ruler of another faith', '2 holy sites',
                            'held by others: Jerusalem, Kent']
    faith = tally.told('\x15ONCLICK:FAITH,20 \x15TOOLTIP:FAITH,sunni \x15L; Sunni\x15!\x15!\x15!', None, {})
    assert faith[0].startswith('Sunni, 1 county, the nearest Toledo: south of your capital')
    assert faith[2] == 'all held by rulers of its own faith'
    assert tally.told('\x15TOOLTIP:RITE,7 Some Rite\x15!', None, {}) == [tallies.NONE_HELD.format('Some Rite')]
    assert tally.told('no link at all', None, {}) == []
    # No link, but the gui file fills in the name of a rite: the head of the faith window.
    assert tally.told('Roman Rite', '[Rite.GetName]', {})[0].startswith('Roman Rite, 2 counties, the nearest Middlesex')
    assert tallies.mentions('Roman Rite', '[Rite.GetName]', {}) and not tallies.mentions('Save', 'SAVE', {})


def test_the_save_gives_each_county_its_numbers_and_each_rite_its_faith() -> None:
    text = ('\ncounty_manager={\n\tcounties={\n\t\tc_middlesex={\n\t\t\tprosperity=13\n\t\t\tculture=242\n\t\t\trite=0\n\t\t}\n'
            '\t\tc_essex={\n\t\t\tprosperity=9\n\t\t\tculture=242\n\t\t\trite=0\n\t\t}\n\t}\n}\n'
            '\nrites={\n\tdatabase={\n\t\t0={\n\t\t\trite_type=roman_rite\t\t\tfaith=14\n\t\t\tdata={\n\t\t\t}\n\t\t}\n\t}\n}\n')
    assert countymodel.save_counties(text) == {'c_middlesex': {'prosperity': 13, 'culture': 242, 'rite': 0},
                                               'c_essex': {'prosperity': 9, 'culture': 242, 'rite': 0}}
    assert countymodel.save_rites(text) == {0: 14}
