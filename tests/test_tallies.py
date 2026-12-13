"""A faith, a rite and a culture told by their counties, and the save read to derive where those stand.

Measured 13 December 2026 on Harold (1.21.1.1), without debug mode: "Catholic, 673 counties, the
nearest Middlesex" from the line of Personal Beliefs, and Anglo-Saxon with 38 counties, where the
culture window of the game itself says 38.
"""
import pytest

from tools.ck3 import counties, countymodel, places, tallies


@pytest.fixture(scope='module')
def atlas() -> places.Places:
    return places.Places(0)


def test_a_faith_a_rite_and_a_culture_are_told_by_their_counties(atlas: places.Places,
                                                                  monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(places.Places, 'home', lambda _self: 'c_middlesex')
    monkeypatch.setattr(counties, 'keyed', lambda _pid: {1: 'c_middlesex', 2: 'c_kent', 3: 'c_toledo'})
    monkeypatch.setattr(counties, 'read', lambda _keys: {'c_middlesex': counties.County(0, 242, 13),
                                                          'c_kent': counties.County(0, 242, 9),
                                                          'c_toledo': counties.County(5, 100, 4)})
    monkeypatch.setattr(counties, 'faiths_of_rites', lambda _pid: {0: 14, 5: 20})
    tally = tallies.Tallies(atlas)
    culture = tally.told('\x15ONCLICK:CULTURE,242 \x15TOOLTIP:CULTURE,242 \x15L; Anglo-Saxon\x15!\x15!\x15!')
    assert culture[0] == places.AT_HOME.format('Anglo-Saxon, 2 counties, the nearest Middlesex')
    assert culture[1].startswith('reaches from Middlesex in the north to Kent in the south')
    assert culture[2] == 'average prosperity 11.0'
    faith = tally.told('\x15ONCLICK:FAITH,20 \x15TOOLTIP:FAITH,sunni \x15L; Sunni\x15!\x15!\x15!')
    assert faith[0].startswith('Sunni, 1 county, the nearest Toledo: south of your capital') and len(faith) == 2
    assert tally.told('\x15TOOLTIP:RITE,7 Some Rite\x15!') == [tallies.NONE_HELD.format('Some Rite')]
    assert tally.told('no link at all') == []


def test_the_save_gives_each_county_its_numbers_and_each_rite_its_faith() -> None:
    text = ('\ncounty_manager={\n\tcounties={\n\t\tc_middlesex={\n\t\t\tprosperity=13\n\t\t\tculture=242\n\t\t\trite=0\n\t\t}\n'
            '\t\tc_essex={\n\t\t\tprosperity=9\n\t\t\tculture=242\n\t\t\trite=0\n\t\t}\n\t}\n}\n'
            '\nrites={\n\tdatabase={\n\t\t0={\n\t\t\trite_type=roman_rite\t\t\tfaith=14\n\t\t\tdata={\n\t\t\t}\n\t\t}\n\t}\n}\n')
    assert countymodel.save_counties(text) == {'c_middlesex': {'prosperity': 13, 'culture': 242, 'rite': 0},
                                               'c_essex': {'prosperity': 9, 'culture': 242, 'rite': 0}}
    assert countymodel.save_rites(text) == {0: 14}
