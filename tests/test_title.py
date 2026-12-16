"""A window begins with its title, and an event is read from title to options in whatever window holds it.

Measured 16 December 2026 over the 271 harvested windows: 229 of 257 began with their largest text;
the domicile began with "5 scene items:", an activity with the description of its event and a letter
with its options before its signature, and a window no screen file names was read in file order.
"""
from product.disk import guibuild
from product.reading import reading, screenrules, units


def _unit(text: str, fills: str | None = None, model: str | None = None, parent: str = 'p') -> units.Unit:
    return {'text': text, 'model': model, 'models': (model,) if model else (), 'rows': (text,) if model else (), 'fills': fills,
            'name': '', 'state': None, 'explain': None, 'address': text, 'parent': parent}


def _first(found: list[units.Unit], **sizes: float) -> str:
    units._mark_title(found, sizes)
    return reading.titled(found)[0]['text']


def test_a_larger_text_of_the_size_of_a_title_comes_first() -> None:
    assert _first([_unit('Level'), _unit('Estate')], Level=15, Estate=23) == 'Estate'
    assert _first([_unit('Level'), _unit('Sort')], Level=15, Sort=16) == 'Level'        # no title at all
    assert _first([_unit('Theme'), _unit('Holder')], Theme=18, Holder=20) == 'Theme'    # it has its title already


def test_a_number_and_an_item_of_a_list_are_no_title() -> None:
    assert _first([_unit('Level'), _unit('2'), _unit('Court')], **{'Level': 15, '2': 36, 'Court': 18}) == 'Court'
    assert _first([_unit('Level'), _unit('Diplomacy', model='[Window.GetLifestyles]')], Level=15, Diplomacy=25) == 'Level'


def test_the_title_keeps_the_number_beside_it() -> None:
    found = [_unit('Find'), _unit('Harold', parent='name'), _unit('44', parent='name')]
    units._mark_title(found, {'Find': 15, 'Harold': 20})
    assert reading.titled(reading.joined(found))[0]['text'] == 'Harold 44'


def test_the_size_of_the_letters_is_the_last_one_written() -> None:
    source: guibuild.Node = {'type': 'text_single', 'attrs': [('fontsize', '15'), ('fontsize', '23')], 'children': []}
    assert units._size(source) == 23
    source['attrs'].append(('fontsize', '[Window.GetSize]'))
    assert units._size(source) == 0


def test_an_event_is_read_as_one_in_a_window_no_file_names() -> None:
    options = "[DataModelSkipLast( EventWindowData.GetOptions, '(int32)1' )]"
    found = [_unit('Yes', model=options), _unit('Signed', '[EventWindowData.GetSigned]'), _unit('Guests'),
             _unit('It is late', '[EventWindowData.GetDescription]'),
             _unit('Feast: Late', '[Activity.GetShortNameNoTooltip]: [EventWindowData.GetTitle]'), _unit('No', model=options)]
    said = [unit['text'] for unit in screenrules.in_order('a_window_of_a_patch', found)]
    assert said == ['Feast: Late', 'It is late', 'Signed', 'Yes', 'No', 'Guests']
    without = [unit for unit in found if unit['model'] is None]
    assert screenrules.in_order('a_window_of_a_patch', without) == without


def test_of_a_text_that_stands_twice_the_first_goes_in_front() -> None:
    name = '#T [Dynasty.GetBaseNameNoTooltip|U] Dynasty#!'
    found = [_unit('Founder'), _unit('Godwin Dynasty', name), _unit('Harold'), _unit('Godwin again', name)]
    assert [unit['text'] for unit in screenrules.in_order('dynasty_tree_view', found)] == [
        'Godwin Dynasty', 'Founder', 'Harold', 'Godwin again']
