"""A long text is read a paragraph at a time, and a label of two lines stays one.

Measured 16 December 2026 on Ghur, 1.21.2, over the texts of a feast, its guests, a message and a
decision: the five requirements of a decision are one text of five lines, each behind its own box,
and "Guest" over "Purohit Farhang" is a label the line end only lays out.
"""
import pytest

from product.engine import recorded, widgettree
from product.reading import livewindow, screenrules, units

NEEDS = ('\x16trigger_fail! Your Level of Fame is Illustrious\n\n\x16trigger_pass_inactive! You are the Top Liege\n'
         'At least one of these:')


def test_every_requirement_is_a_line_with_its_own_box() -> None:
    assert units._paragraphs(NEEDS, {}) == [
        'not met: Your Level of Fame is Illustrious', 'met: You are the Top Liege', 'At least one of these:']
    assert units._paragraphs(None, {}) == ['']


def _box(address: int, text: str) -> recorded.Harvested:
    return {'address': f'{address:x}', 'parent': '1', 'depth': 1, 'index': 0, 'class': 'Textbox', 'name': '', 'text': text,
            'own_rect': [0, 0, 9, 9], 'screen_rect': [0, 0, 9, 9], 'scale': [1, 1], 'alpha': 1.0, 'state': 0, 'clipped': False}


def test_only_a_text_longer_than_a_label_gets_its_line_ends(monkeypatch: pytest.MonkeyPatch) -> None:
    held = {0x10: 'Guest\nPurohit Farhang', 0x20: 'It has all gone bad, the last barrel too!\nThe feast is raging.'}
    tree = [_box(address, text.replace('\n', ' ')) for address, text in held.items()]
    monkeypatch.setattr(widgettree, 'strings', lambda asked, _field: {address: held[address] for address in asked})
    livewindow.keep_line_ends(tree, 0)
    assert [one['text'] for one in tree] == ['Guest Purohit Farhang', held[0x20]]


def test_all_paragraphs_of_an_event_stand_before_its_options() -> None:
    def unit(text: str, address: str, fills: str | None = None, model: str | None = None) -> units.Unit:
        return {'text': text, 'model': model, 'models': (model,) if model else (), 'rows': (text,) if model else (), 'fills': fills,
                'name': '', 'state': None, 'explain': None, 'address': address, 'parent': 'p'}

    told = '[EventWindowData.GetDescription]'
    found = [unit('Yes', 'a', model='[EventWindowData.GetOptions]'), unit('First.', 'b', told), unit('Second.', 'b', told)]
    assert [one['text'] for one in screenrules.in_order('character_event', found)] == ['First.', 'Second.', 'Yes']
