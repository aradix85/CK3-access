"""The map grid: cells of the map, each said from the cell of the player's capital (her decision,
13 December 2026), what lies in each, and walking it from the reader, a cell a step.

Measured 13 December 2026 on 1.21.1.1, the map 9216 by 4608 pixels and cells of 100: 93 by 47
cells; London's, the 10th from the west edge and the 34th from the south, holds five county
capitals and the Thames; no cell lacks a name for what lies at its middle once every kind of
province `default.map` names is read.
"""
import collections
import types

import pytest

from product.map import grid, placenames, places
from product.reader import reader, readerbase
from product.reading import labels, reading, topwindow
from product.voice import speech


@pytest.fixture(scope='module')
def atlas() -> places.Places:
    return places.Places(0)


@pytest.fixture(scope='module')
def world_grid(atlas: places.Places) -> grid.Grid:
    return grid.Grid(atlas, places.TUNING['grid'])


REALMS = {'c_essex': 'the kingdom of England', 'c_kent': 'the county of Kent'}


def realms(_self: places.Places, keys: list[str]) -> dict[str, str]:
    """The realms as the game holds them, for a test that has no game: England, and Kent alone."""
    return {key: REALMS.get(key, 'the kingdom of England') for key in keys}


def little_grid() -> grid.Grid:
    """Three cells of ten pixels by two, on an image thirty wide and twenty high: two counties in
    the northwest cell, the sea at the middle of the one east of it."""
    little = grid.Grid.__new__(grid.Grid)
    little.atlas = places.Places.__new__(places.Places)
    little.size, little.height, little.columns, little.rows = 10, 20, 3, 2
    kent, essex = placenames.Named('Kent', {'c_kent': 'c_kent'}, False), placenames.Named('Essex', {'c_essex': 'c_essex'}, False)
    little.marks = collections.defaultdict(list, {(0, 1): [grid.Mark('Essex', essex, (4.0, 2.0)),
                                                           grid.Mark('Kent', kent, (6.0, 8.0))]})
    little.middle = {(1, 1): placenames.Named('North Sea', {}, False, 7)}
    return little


def test_a_cell_counts_east_from_the_west_edge_and_north_from_the_south_edge() -> None:
    little = little_grid()
    assert little.cell_at((4.0, 2.0)) == (0, 1)         # the top of the image is the north
    assert little.cell_at((25.0, 19.0)) == (2, 0)
    assert little.step((0, 1), 1, 0) == (1, 1)
    assert little.step((0, 1), -5, 5) == (0, 1)         # no further than the map goes
    assert little.step((0, 1), 5, -5) == (2, 0)


def test_a_cell_is_said_from_the_cell_of_the_capital_or_from_where_the_grid_opened() -> None:
    assert grid.position((9, 33), (9, 33), True) == 'at your capital'
    assert grid.position((10, 33), (9, 33), True) == '1 east of your capital'
    assert grid.position((7, 34), (9, 33), True) == '2 west, 1 north of your capital'
    assert grid.position((9, 28), (9, 33), True) == '5 south of your capital'
    assert grid.position((40, 20), (40, 20), False) == 'where the grid opened'
    assert grid.position((41, 19), (40, 20), False) == '1 east, 1 south of where the grid opened'


def test_a_cell_says_where_it_lies_and_what_lies_in_it_then_each_landmark_with_its_realm(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(places.Places, 'realms', realms)
    little = little_grid()
    said = little.told((0, 1), (0, 1), True)
    assert [line for line, _ in said] == ['at your capital: Essex, Kent', 'Essex, realm: the kingdom of England',
                                          'Kent, realm: the county of Kent']
    assert [named.shown for named in said[0][1]] == ['Essex', 'Kent']      # the head names them all
    assert said[2][1] == [placenames.Named('Kent', {'c_kent': 'c_kent'}, False)]
    assert little.told((1, 1), (0, 1), True) == [('1 east of your capital: within North Sea',
                                                  [placenames.Named('North Sea', {}, False, 7)])]
    # Where the counties of this build are not derived, a county says so, and the sea is the sea.
    monkeypatch.setattr(places.Places, 'realms', lambda _self, _keys: None)
    assert little.told((0, 1), (0, 1), True)[1][0] == (
        'Essex, realm not known: the counties of this version of the game are not derived')
    sea = placenames.Named('North Sea', {}, False, 7)
    assert grid.Grid.landmark(grid.Mark('North Sea', sea, (15.0, 5.0)), None) == 'North Sea'


def test_the_cells_of_the_game_map(monkeypatch: pytest.MonkeyPatch, atlas: places.Places,
                                   world_grid: grid.Grid) -> None:
    monkeypatch.setattr(places.Places, 'realms', realms)
    assert (world_grid.columns, world_grid.rows) == (93, 47)
    home = world_grid.cell_at(atlas.world.where('c_middlesex') or (0.0, 0.0))
    assert home == (9, 33)
    london = world_grid.told(home, home, True)
    assert london[0][0].startswith('at your capital: ') and 'Middlesex' in london[0][0]
    lines = [line for line, _ in london]
    assert 'River Thames' in lines and 'Middlesex, realm: the kingdom of England' in lines
    assert all(named.shown for named in world_grid.middle.values())
    # The Eastern Sahara is impassable, as the game's own tooltip says of it.
    assert world_grid.told((40, 20), home, True)[0][0] == '31 east, 13 south of your capital: within impassable terrain'


def walker(monkeypatch: pytest.MonkeyPatch, atlas: places.Places, world_grid: grid.Grid,
           line: reading.Line) -> reader.Reader:
    """A reader standing on this line, with the map and its grid built, its capital Middlesex."""
    monkeypatch.setattr(reader.Reader, 'claim', lambda _self: None)
    monkeypatch.setattr(reader.Reader, 'raw', lambda _self, found: found['say'])
    monkeypatch.setattr(reader.Reader, 'tooltip_places', lambda _self, _line: [])
    monkeypatch.setattr(places.Places, 'home', lambda _self: 'c_middlesex')
    monkeypatch.setattr(places.Places, 'realms', realms)
    monkeypatch.setattr(labels, 'words_table', dict)
    found = reader.Reader.__new__(reader.Reader)
    found.lines, found.at, found.window, found.ground = [line], 0, readerbase.MAP, None
    found.atlas, found.map_grid, found.helping = atlas, world_grid, False
    found.counted, found.parts = {}, {}
    return found


def test_the_grid_opens_at_the_place_of_the_line_or_at_the_capital_and_walks(
        monkeypatch: pytest.MonkeyPatch, atlas: places.Places, world_grid: grid.Grid, heard: speech.Recorder) -> None:
    found = walker(monkeypatch, atlas, world_grid, {'say': 'nothing that is a place', 'explain': None})
    found.explore()
    assert found.cursor == (9, 33) and str(heard.spoken[-1]).startswith('at your capital: ')
    found.walk([1, 0])
    assert found.cursor == (10, 33) and str(heard.spoken[-1]).startswith('1 east of your capital: ')
    found.walk([0, 5])
    assert found.cursor == (10, 38) and str(heard.spoken[-1]).startswith('1 east, 5 north of your capital: ')
    found.cursor = (0, 0)
    spoken = len(heard.spoken)
    found.walk([-1, 0])                 # at the edge of the map: nothing moves and nothing is said
    assert found.cursor == (0, 0) and len(heard.spoken) == spoken
    toledo = '\x15TOOLTIP:LANDED_TITLE,1 \x15high Toledo\x15!\x15!'
    monkeypatch.setattr(places.Places, 'named', lambda _self, raw, _source, _words: (
        [placenames.Named('Toledo', {'c_toledo': 'c_toledo'}, False)] if raw == toledo else []))
    found.cursor, found.lines, found.at = None, [{'say': toledo, 'explain': None}], 0
    found.explore()
    assert found.cursor == world_grid.cell_at(atlas.world.where('c_toledo') or (0.0, 0.0))
    assert str(heard.spoken[-1]).startswith('2 west, 9 south of your capital: ')     # counted from home still
    # A player who holds no capital counts from where the grid opened, here the middle of the map.
    monkeypatch.setattr(places.Places, 'home', lambda _self: None)
    found.cursor, found.lines, found.at = None, [{'say': 'nothing that is a place', 'explain': None}], 0
    found.explore()
    assert found.cursor == (46, 23) and str(heard.spoken[-1]).startswith('where the grid opened: ')
    found.walk([-5, 0])
    assert str(heard.spoken[-1]).startswith('5 west of where the grid opened: ')


def test_the_place_key_on_a_line_of_the_grid_tells_its_landmarks(
        monkeypatch: pytest.MonkeyPatch, atlas: places.Places, world_grid: grid.Grid, heard: speech.Recorder) -> None:
    found = walker(monkeypatch, atlas, world_grid, {'say': '', 'explain': None})
    found.explore()
    found.at = [line['say'] for line in found.lines].index('River Thames')
    found.said()
    found.where()
    thames = str(heard.spoken[-1])
    assert thames.startswith('River Thames: ') and 'of your capital' in thames
    found.at = [line['say'] for line in found.lines].index('Middlesex, realm: the kingdom of England')
    found.said()
    found.where()
    assert heard.spoken[-1] == 'Middlesex: in the county of your capital'
    found.where()
    assert heard.spoken[-1] == 'realm: the kingdom of England'
    found.where()
    assert str(heard.spoken[-1]).startswith('de jure in the Duchy of ')


def test_leaving_the_grid_or_the_help_comes_back_to_the_line_it_was_opened_from(
        monkeypatch: pytest.MonkeyPatch, atlas: places.Places, world_grid: grid.Grid, heard: speech.Recorder) -> None:
    """On Harold the grid was opened from Stigand in the council, and its key again said "Council",
    the top of the window (13 December 2026)."""
    council: list[reading.Line] = [{'say': name, 'explain': None} for name in ('Council', 'Queen', 'Stigand')]
    found = walker(monkeypatch, atlas, world_grid, council[2])
    found.lines, found.at, found.window, found.pid, found.game, found.tables = list(council), 2, 'council_window', 0, None, None   # type: ignore[assignment]
    monkeypatch.setattr(topwindow, 'live', lambda *_what, **_how: ('council_window', list(council), None, None))
    monkeypatch.setattr(reader.Reader, 'windows', lambda _self: ({}, [(0, 'council_window')]))
    monkeypatch.setattr(reader.Reader, 'counts', lambda _self: {})
    found.watch = types.SimpleNamespace(rebase=lambda: None)    # type: ignore[assignment]
    found.explore()
    found.walk([1, 0])
    found.explore()
    assert found.at == 2 and found.cursor is None and heard.spoken[-1] == 'Stigand'
    monkeypatch.setattr(topwindow, 'live', lambda *_what, **_how: ('council_window', [{'say': 'Other', 'explain': None}] * 3,
                                                                 None, None))
    found.explore()
    found.explore()                     # another window on top now: from its top
    assert found.at == 0 and heard.spoken[-1] == 'Other'


def test_any_read_of_the_screen_leaves_the_grid(monkeypatch: pytest.MonkeyPatch, atlas: places.Places,
                                                 world_grid: grid.Grid) -> None:
    found = walker(monkeypatch, atlas, world_grid, {'say': '', 'explain': None})
    found.explore()
    left: list[bool] = []

    def refresh(_self: reader.Reader, asked: bool, **_how: object) -> None:
        left.append(asked)
    monkeypatch.setattr(reader.Reader, 'refresh', refresh)
    found.explore()                     # pressed again
    assert left == [True]
