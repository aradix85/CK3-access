"""A faith, a rite and a culture told by their counties, and the save read to derive where those stand.

Measured 13 December 2026 on Harold (1.21.1.1), without debug mode: "Catholic, 673 counties, the
nearest Middlesex" from the line of Personal Beliefs, and Anglo-Saxon with 38 counties, where the
culture window of the game itself says 38.
"""
import pytest

from product.map import places, tallies
from product.model import conversion, counties, numbering, records, wars
from tools.ck3 import countymodel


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
    # The Sunni ruler's chaplain converts Middlesex; the Catholic ruler's converts Toledo.
    middlesex, toledo = atlas.world.capital('c_middlesex'), atlas.world.capital('c_toledo')
    assert middlesex is not None and toledo is not None
    monkeypatch.setattr(conversion, 'active', lambda _pid: [conversion.Task('faith', 3, middlesex),
                                                            conversion.Task('faith', 1, toledo)])
    # The holder of Kent is of another culture and faith: one county in another's hands.
    monkeypatch.setattr(records, 'fields_of', lambda _pid, _handles: {1: {'rite': 0, 'culture': 242},
                                                                      2: {'rite': 5, 'culture': 100},
                                                                      3: {'rite': 5, 'culture': 100},
                                                                      4: {'rite': 0, 'culture': 242}})
    # The Sunni ruler wages a holy war on the Catholic one, and the Catholic a crusade on him.
    monkeypatch.setattr(wars, 'holy', lambda _pid: [wars.War(3, 1, 'Holy War for the County of Kent', False),
                                                    wars.War(4, 3, 'Crusade for Kingdom of Jerusalem', True)])
    tally = tallies.Tallies(atlas)
    culture = tally.told('\x15ONCLICK:CULTURE,242 \x15TOOLTIP:CULTURE,242 \x15L; Anglo-Saxon\x15!\x15!\x15!', None, {})
    assert culture[0] == 'Anglo-Saxon, 2 counties, the nearest Middlesex: in the county of your capital'
    assert culture[1].startswith('reaches from Middlesex in the north to Kent in the south')
    assert culture[-1] == 'average prosperity 11.0'
    catholic = tally.told('\x15ONCLICK:FAITH,14 \x15TOOLTIP:FAITH,catholic \x15L; Catholic\x15!\x15!\x15!', None, {})
    assert catholic[2:] == ['1 of them held by a ruler of another faith', 'counties being converted: 1 away from it, 1 to it',
                            '2 holy sites', 'held by others: Jerusalem, Kent',
                            'holy wars: 0 waged by rulers of its faith, 1 against them',
                            'against rulers of its faith: Holy War for the County of Kent',
                            'great holy war of its faith: Crusade for Kingdom of Jerusalem']
    assert culture[2:3] == ['1 of them held by a ruler of another culture']
    assert 'no counties being converted to or from it' in culture
    faith = tally.told('\x15ONCLICK:FAITH,20 \x15TOOLTIP:FAITH,sunni \x15L; Sunni\x15!\x15!\x15!', None, {})
    assert faith[0].startswith('Sunni, 1 county, the nearest Toledo: south of your capital')
    assert faith[2] == 'all held by rulers of its own faith'
    assert faith[-3:] == ['holy wars: 1 waged by rulers of its faith, 0 against them',
                          'waged by rulers of its faith: Holy War for the County of Kent',
                          'great holy war against its faith: Crusade for Kingdom of Jerusalem']
    assert not any('holy war' in said for said in culture)
    assert tally.told('\x15TOOLTIP:RITE,7 Some Rite\x15!', None, {}) == ['Some Rite: holds no county']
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
    tasks = ('\ncouncil_task_manager={\n\tactive={\n\t\t44={\n\t\t\ttype=task_conversion\t\t\towner=40472\n'
             '\t\t\tcourt_owner=14804\n\t\t\ttarget={\n\t\t\t\ttype=prov\n\t\t\t\tidentity=4378\n\t\t\t}\n\n'
             '\t\t\tprogress=16.30408\n\t\t}\n\t\t45={\n\t\t\ttype=task_collect_taxes\t\t\towner=1\n'
             '\t\t\tcourt_owner=2\n\t\t}\n\t}\n}\n')
    assert countymodel.save_tasks(tasks) == ({44: 'task_conversion', 45: 'task_collect_taxes'},
                                             {'court': {44: 14804, 45: 2}, 'target': {44: 4378}}, {})
    # A war as the save writes it: its sides before its casus belli, the main ones inside that.
    war = ('\nwars={\n\tactive_wars={\n\t\t24={\n\t\t\tattacker={\n\t\t\t\tparticipants={ {\n\t\t\t\t\t\tcharacter=14741\n'
           '\t\t\t\t\t}\n }\n\t\t\t}\n\t\t\tcasus_belli={\n\t\t\t\ttype=minor_religious_war\t\t\t\tscope={\n\t\t\t\t}\n\n'
           '\t\t\t\ttargeted_titles={ 3435 }\n\t\t\t\tattacker=14741\n\t\t\t\tdefender=10670\n\t\t\t\tclaimant=4294967295\n'
           '\t\t\t}\n\t\t\tname="E; TOOLTIP:GAME_CONCEPT,holy_war Holy War!! for Plzen!!!"\n\t\t}\n\t}\n}\n')
    assert countymodel.save_wars(war) == ({24: 'minor_religious_war'}, {'attacker': {24: 14741}, 'defender': {24: 10670}},
                                          {'name': {24: 'E; TOOLTIP:GAME_CONCEPT,holy_war Holy War!! for Plzen!!!'}})
