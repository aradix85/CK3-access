"""`witness.judged` without the game: where a recognised line goes when the reader says it, when a
widget carries it unsaid, and when nothing in the window carries it."""
from typing import cast

from product.engine import recorded
from product.reading import units
from tools.ck3 import harvestrecord, witness


def widget(address: str, text: str | None, rect: list[float], parent: str = 'w') -> recorded.Harvested:
    return {'address': address, 'parent': parent, 'depth': 1, 'index': 0, 'class': 'Textbox', 'name': address,
            'text': text, 'own_rect': rect, 'screen_rect': rect, 'scale': [1.0, 1.0], 'alpha': 1.0,
            'state': 0, 'clipped': False}


def unit(address: str, text: str) -> units.Unit:
    return {'text': text, 'model': None, 'models': (), 'rows': (), 'fills': None, 'name': address,
            'state': None, 'explain': None, 'address': address, 'parent': 'w'}


def record(tree: list[recorded.Harvested], lines: list[tuple[str, list[int]]]) -> harvestrecord.Record:
    window = widget('w', None, [100.0, 100.0, 400.0, 400.0], parent='root')
    window['class'] = 'Window'
    return cast(harvestrecord.Record, {'size': [1920, 1200], 'tree': [window, *tree],
                                 'recognised': [{'text': text, 'rect': rect} for text, rect in lines]})


def test_a_line_the_reader_says_at_that_place_is_said() -> None:
    """The recogniser reads one line where a label and its number stand side by side, and 0 for O."""
    tree = [widget('label', 'Gold', [110.0, 110.0, 40.0, 20.0]), widget('number', '89', [155.0, 110.0, 30.0, 20.0]),
            widget('title', 'Court Positions', [110.0, 200.0, 200.0, 30.0])]
    found = [unit('label', 'Gold'), unit('number', '89'), unit('title', 'Court Positions')]
    verdict = witness.judged(record(tree, [('Gold 89', [110, 110, 75, 20]), ('C0urt Positions', [112, 202, 190, 26])]),
                             found, ['gold 89', 'Court Positions'])
    assert (verdict['seen'], verdict['said']) == (2, 2)


def test_a_text_the_window_carries_and_the_reader_drops_is_unsaid() -> None:
    """The finding the tool exists for: the screen shows it, a widget holds it, nobody hears it."""
    tree = [widget('title', 'Court Positions', [110.0, 200.0, 200.0, 30.0]),
            widget('note', 'No vacancies', [110.0, 250.0, 200.0, 30.0])]
    verdict = witness.judged(record(tree, [('No vacancies', [112, 252, 120, 24])]),
                             [unit('title', 'Court Positions')], ['Court Positions'])
    assert verdict['said'] == 0
    assert [(miss['widget'], miss['reason']) for miss in verdict['unsaid']] == [
        ('note', 'the reading rule calls it on screen and drops it later')]


def test_a_line_no_widget_of_the_window_carries_is_kept_apart() -> None:
    """A tooltip over the window; the same word said at another place; and what does not count:
    a line outside the window, and two letters the recogniser made of an icon."""
    tree = [widget('title', 'Court Positions', [110.0, 200.0, 200.0, 30.0])]
    lines = [('Click to view', [300, 400, 100, 22]), ('Court Positions', [300, 450, 150, 22]),
             ('21st of April, 868 AD', [1538, 1172, 176, 26]), ('Bb', [120, 300, 20, 20])]
    verdict = witness.judged(record(tree, lines), [unit('title', 'Court Positions')], ['Court Positions'])
    assert verdict['seen'] == 2
    assert [line['text'] for line in verdict['no_widget']] == ['Click to view']
    assert [line['text'] for line in verdict['elsewhere']] == ['Court Positions']


def test_a_window_shown_inside_the_window_counts_beyond_its_rectangle() -> None:
    """The building choice of the holding view stands beside the view, outside its rectangle."""
    beside = widget('choice', None, [640.0, 100.0, 300.0, 400.0])
    beside['class'] = 'Window'
    tree = [beside, widget('upgrade', 'Queue Upgrade', [700.0, 400.0, 120.0, 24.0], parent='choice')]
    verdict = witness.judged(record(tree, [('Queue Upgrade', [702, 402, 110, 20])]),
                             [unit('upgrade', 'Queue Upgrade')], ['Queue Upgrade'])
    assert (verdict['seen'], verdict['said']) == (1, 1)


def test_a_line_of_a_paragraph_is_carried_and_another_text_is_not() -> None:
    paragraph = witness.flat('Distribution Routes allow you to move Trade Goods to meet Needs in Markets.')
    assert witness.carried(witness.flat('to move Trade Goods to meet'), [paragraph])
    assert witness.carried(witness.flat('to rnove Trade Goods to meet'), [paragraph])
    assert not witness.carried(witness.flat('Skip Lesson'), [paragraph])


def test_the_screen_around_the_windows_is_what_three_of_them_show_at_one_place() -> None:
    date = cast(harvestrecord.Recognised, {'text': '21st of April, 868 AD', 'rect': [1538, 1172, 176, 26]})
    tooltip = cast(harvestrecord.Recognised, {'text': 'Click to view', 'rect': [300, 400, 100, 22]})
    verdicts = {name: cast(witness.Verdict, {'no_widget': [date] + [tooltip] * (name == 'a')}) for name in 'abc'}
    assert witness.around(verdicts) == {(witness.flat(date['text']), 76, 58)}


def test_what_the_reader_says_and_the_recogniser_does_not_read_back_says_why() -> None:
    """The other direction: a row scrolled out of its list is said on purpose, a text under a
    tooltip was covered when the capture was made, and a text where another widget of the same
    window is read is the one case that can be the reader saying what nobody sees."""
    area = widget('list', None, [100.0, 100.0, 300.0, 100.0])
    area['class'] = 'ScrollArea'
    tree = [widget('title', 'Court Positions', [110.0, 300.0, 200.0, 30.0]), area,
            widget('row', 'Cupbearer', [110.0, 110.0, 200.0, 20.0], parent='list'),
            widget('far', 'Seneschal', [110.0, 700.0, 200.0, 20.0], parent='list'),
            widget('tipped', 'Royal Architect', [110.0, 400.0, 200.0, 20.0]),
            widget('behind', 'Hidden Tab Text', [110.0, 450.0, 200.0, 20.0]),
            widget('front', 'Shown Tab Text', [110.0, 450.0, 200.0, 20.0])]
    found = [unit(name, str(tree[at]['text'])) for at, name in ((0, 'title'), (2, 'row'), (3, 'far'), (4, 'tipped'), (5, 'behind'))]
    lines = [('Court Positions', [112, 302, 190, 26]), ('Cupbearer', [112, 111, 90, 18]),
             ('Click to appoint', [112, 401, 150, 18]), ('Shown Tab Text', [112, 451, 150, 18])]
    back, short, others = witness.unseen(record(tree, lines), found)
    assert (back, short) == (2, 0)
    assert [(miss['widget'], miss['reason']) for miss in others] == [
        ('far', 'scrolled out of view'), ('tipped', 'covered from outside'), ('behind', 'under its own window')]
