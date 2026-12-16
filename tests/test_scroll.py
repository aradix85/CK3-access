"""The reader scrolls along: a line out of view is brought in, the rows of a list the game left out are
built before it steps past them, and the count of a list is of all its rows.

Measured 16 December 2026 on Harold, 1.21.2: a posted notch of the wheel moves an area sixty points;
the character finder built 10 of 181 rows, filled the widgets of the ones that left again for
others, and no longer held them in order, so a line is found again by its place in the list; and in
the decisions every row is a container as high as its whole grid.
"""
import pytest

from product.engine import channel, gamewindow, geometry, onscreen, recorded, scroll, widgettree
from product.reader import readerscroll
from product.reading import controls, reading, tooltip, topwindow, unbuilt, units

ROWS, PITCH, VIEW = 30, 92, 5
AREA, CONTENT, GRID, HEAD, FOOT = 2, 3, 4, 5, 6
FIRST = 100             # the widgets the rows are shown in, VIEW + 1 of them, filled again as they go


def _rows(scrolled: float) -> list[int]:
    """The rows the game builds at this point: the ones in view."""
    first = max(0, int((scrolled - 50) // PITCH))
    return list(range(first, min(ROWS, first + VIEW + 1)))


class Game:
    """A window with a heading, a list of thirty rows in a scroll area and a line below it, that
    builds only the rows in view and hands their widgets round."""
    pid, root, fields = 1, 1, {'text': 0}

    def __init__(self) -> None:
        self.scrolled = 0.0
        self.asked: list[str] = []

    def nodes(self) -> widgettree.Nodes:
        whole = 50 + ROWS * PITCH + 50
        out: widgettree.Nodes = {
            1: (0, 0, 0, 1920, 1200, 0, 'finder', ''), AREA: (0, 100, 100, 600, VIEW * PITCH, 1, '', ''),
            CONTENT: (0, 0, -self.scrolled, 600, whole, AREA, '', ''), HEAD: (0, 0, 0, 600, 50, CONTENT, '', 'Heading'),
            GRID: (0, 0, 50, 600, ROWS * PITCH, CONTENT, '', '')}
        rows = _rows(self.scrolled)
        for at in sorted(range(len(rows)), key=lambda at: rows[at] % (VIEW + 1)):
            row = rows[at]
            out[FIRST + row % (VIEW + 1)] = (0, 0, row * PITCH, 600, PITCH, GRID, '', f'row {row}')
        out[FOOT] = (0, 0, whole - 50, 600, 50, CONTENT, '', 'Foot')
        return out

    def ask(self, command: str, **_how: float) -> str:
        self.asked.append(command)
        word = command.split()[0]
        most = 100 + ROWS * PITCH - VIEW * PITCH
        self.scrolled = min(most, max(0, self.scrolled + {'wheel': 60, 'wheelup': -60}[word]))
        return ''


def _record(nodes: widgettree.Nodes) -> recorded.Record:
    scales = dict.fromkeys(nodes, (1.0, 1.0))
    kind = {1: 'Window', AREA: 'ScrollArea', CONTENT: 'VBoxLayout', GRID: 'FixedGridBox'}
    counts: dict[int, int] = {}
    tree: list[recorded.Harvested] = []
    for address, node in nodes.items():
        index = counts[node[5]] = counts.get(node[5], -1) + 1
        rect = [*geometry.screen_pos(nodes, address, scales), *geometry.screen_size(nodes, address, scales)]
        tree.append({'address': f'{address:x}', 'parent': f'{node[5]:x}', 'depth': 0 if address == 1 else 1, 'index': index,
                     'class': kind.get(address, 'Textbox'), 'name': '', 'text': node[7], 'own_rect': rect, 'screen_rect': rect,
                     'scale': [1, 1], 'alpha': 1.0, 'state': 0, 'clipped': False})
    return {'tree': tree}


def _live(game: Game) -> tuple[str, list[reading.Line], recorded.Record, topwindow.Ground]:
    nodes = game.nodes()
    texts = sorted((geometry.screen_pos(nodes, a, dict.fromkeys(nodes, (1.0, 1.0)))[1], a) for a, n in nodes.items() if n[7])
    lines: list[reading.Line] = [{'say': nodes[a][7], 'explain': None, 'address': f'{a:x}'} for _, a in texts]
    kinds: dict[int, str | None] = {a: 'ScrollArea' if a == AREA else 'Textbox' if n[7] else 'VBoxLayout' for a, n in nodes.items()}
    return 'finder', lines, _record(nodes), (nodes, dict.fromkeys(nodes, (1.0, 1.0)), kinds)


@pytest.fixture
def standing(monkeypatch: pytest.MonkeyPatch) -> tuple[readerscroll.Scrolling, Game]:
    """A reader at the top of that window, with the game in front."""
    game = Game()
    monkeypatch.setattr(channel, 'ask', game.ask)
    monkeypatch.setattr(geometry, 'scale_anchors', dict)
    monkeypatch.setattr(gamewindow, 'in_front', lambda _pid: True)
    monkeypatch.setattr(onscreen, 'drawing_area', lambda: (1920, 1200))
    monkeypatch.setattr(onscreen, 'shown', lambda _nodes, asked: dict.fromkeys(asked, 0))
    monkeypatch.setattr(tooltip, 'cleared', lambda *_at: True)
    monkeypatch.setattr(reading, 'stops', lambda *_read: [])
    monkeypatch.setattr(scroll, 'STEP', 0)

    def widgets(root: int) -> widgettree.Nodes:
        return {a: n for a, n in game.nodes().items() if a != 1} if root == AREA else game.nodes()

    monkeypatch.setattr(widgettree, 'widgets', widgets)
    monkeypatch.setattr(topwindow, 'live', lambda *_which, **_how: _live(game))
    reader = readerscroll.Scrolling.__new__(readerscroll.Scrolling)
    reader.pid, reader.game, reader.tables, reader.stacked = 1, game, (), ((1, 'finder'),)      # type: ignore[assignment]
    reader.window, reader.lines, reader.record, reader.ground = _live(game)
    reader.at = 0
    return reader, game


def _walk(reader: readerscroll.Scrolling, step: int) -> list[str]:
    """Everything the reader says stepping this way until nothing follows."""
    said: list[str] = []
    while True:
        reader.build(step)
        if not 0 <= reader.at + step < len(reader.lines):
            return said
        reader.at += step
        reader.show(step)
        said.append(reader.lines[reader.at]['say'])


def test_every_row_is_said_once_down_and_up_again(standing: tuple[readerscroll.Scrolling, Game]) -> None:
    reader, _ = standing
    rows = [f'row {row}' for row in range(ROWS)]
    assert _walk(reader, 1) == [*rows, 'Foot']
    assert _walk(reader, -1) == [*reversed(rows), 'Heading']


def test_behind_another_window_nothing_turns(standing: tuple[readerscroll.Scrolling, Game],
                                             monkeypatch: pytest.MonkeyPatch) -> None:
    reader, game = standing
    monkeypatch.setattr(gamewindow, 'in_front', lambda _pid: False)
    _walk(reader, 1)
    assert game.asked == []


def _grid(*rows: tuple[float, float], height: float, across: int = 1) -> recorded.Record:
    """A grid of this height in a scroll area with rows at these places and of these heights."""
    nodes: widgettree.Nodes = {1: (0, 0, 0, 900, 900, 0, '', ''), AREA: (0, 0, 0, 600, 300, 1, '', ''),
                               GRID: (0, 0, 0, 600, height, AREA, '', '')}
    for at, (top, high) in enumerate(rows):
        nodes[FIRST + at] = (0, (at % across) * 100, top, 100, high, GRID, '', '')
    return _record(nodes)


def test_the_rows_stand_a_pitch_apart_and_not_their_height(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(geometry, 'scale_anchors', dict)
    decisions = _grid((0, 450), (50, 450), (100, 450), (150, 450), height=450)
    gap, = unbuilt.gaps(decisions, unbuilt.order(decisions))
    assert (gap.top, gap.bottom, gap.row) == (200, 450, 50)
    assert unbuilt.totals(decisions) == {f'{GRID:x}': 9}
    whole = _grid((0, 50), (50, 50), height=100)
    assert unbuilt.gaps(whole, unbuilt.order(whole)) == []
    assert unbuilt.totals(whole) == {}
    assert unbuilt.totals(_grid((0, 50), (0, 50), (50, 50), (50, 50), height=450, across=2)) == {f'{GRID:x}': None}
    assert unbuilt.totals(_grid((0, 30), height=45)) == {}       # half a row of space is no row


def test_a_list_counts_the_rows_the_game_has_not_built() -> None:
    def first(whole: int | None) -> str:
        found: list[units.Unit] = [
            {'text': name, 'model': '[Window.GetWars]', 'models': ('[Window.GetWars]',), 'rows': (name,), 'fills': None, 'name': '',
             'state': None, 'explain': None, 'address': name, 'parent': 'p', 'totals': {name: whole}} for name in ('one', 'two')]
        return reading.sentences(found, 'ledger_window')[0]['say']

    assert first(24) == '24 Wars:'
    assert first(None) == 'Wars:'           # two columns: the last row may not be full


def test_enter_clicks_the_check_button_of_a_line_that_has_a_dropdown_too() -> None:
    dropdown: controls.Act = {'press': 'arrow', 'opens': 'arrow', 'dropdown': 'drop', 'choice': 'Popup'}
    check: controls.Act = {'press': 'box'}
    for found in (controls.both(dropdown, check), controls.both(check, dropdown)):
        assert found == {'press': 'box', 'opens': 'arrow', 'dropdown': 'drop', 'choice': 'Popup'}
    assert controls.both(None, check) == check


def test_an_entry_out_of_view_is_turned_to(standing: tuple[readerscroll.Scrolling, Game]) -> None:
    _, game = standing
    nodes = game.nodes()
    classes: dict[int, str | None] = {a: 'ScrollArea' if a == AREA else 'Textbox' for a in nodes}
    scales = dict.fromkeys(nodes, (1.0, 1.0))
    assert geometry.middle_clipped(nodes, FOOT, scales, classes)
    assert not geometry.middle_clipped(scroll.into_view(FOOT, nodes, scales, classes), FOOT, scales, classes)
