r"""The reader beside the recogniser: what a capture shows that the reader does not say.

Usage:
    python -m tools.ck3.witness [<window> ...] [--lines]

The harvest keeps, per window, the tree and what the recogniser read in the capture. This lays the
lines of the reading rule (`reading.units`, `reading.sentences`) beside the recognised lines of
every record a player's route made on this build, or of the windows named, and prints per window
and in total where each recognised line went. `--lines` spells out what the reader does not say.

**The counting rule.** A recognised line counts when it holds three characters or more and its
middle lies inside the rectangle of the window or of a window shown inside it, as the building
choice of the holding view stands beside the view; a window without a rectangle of its own counts
the whole capture. Such a line is, the first that fits:
- `said`: a unit the reader says lies at that place and carries the text;
- `unsaid`: a text widget of the record lies at that place with the text and the reader does not
  say it - the window says less than the screen shows, and the line names why;
- `elsewhere`: the reader says the text, but none of its units lies at that place, as when a
  tooltip or the window underneath repeats a word;
- `no widget`: no text widget of the window carries it there. That is the top bar, a tooltip at
  the hover point, the window under a popup and what the recogniser makes of an icon; a line that
  stands at the same place in three windows or more is counted apart, as the screen around them.

A text is carried when the recognised line lies inside it, is made up of several of them, or
matches one for four fifths - the recogniser reads one line where two widgets stand side by side,
several lines where one widget holds a paragraph, and 0 for O.

Measured 2 December 2026 over the 140 player records of 1.21.0.3: 4052 lines, 3266 said, none
unsaid, 110 elsewhere, 676 without a widget, 266 of those in three windows or more. With every
third unit taken away from five windows, 66 of 198 said lines became unsaid.
"""
import collections
import difflib
import re
import sys
from typing import TypedDict

from tools.ck3 import derive, guimap, harvest, onscreen, pairing, reading, widgettree

SWAP = str.maketrans({'0': 'o', '1': 'l', 'i': 'l', '|': 'l', '5': 's', '8': 'b'})
NEAR = 6            # points a recognised box may lie beside the widget that carries it
ENOUGH = 0.8        # the part of a recognised line a text has to carry
SHORTEST = 3        # characters; below it the recogniser reads icons as letters
EVERYWHERE = 3      # windows a line stands in at one place before it belongs to the screen around them
CELL = 20           # points; two readings of one line land in the same cell


class Unsaid(TypedDict):
    """A recognised line a text widget of the window carries and the reader does not say."""
    text: str
    rect: list[int]
    widget: str
    reason: str


class Verdict(TypedDict):
    """Where the recognised lines of one window went."""
    seen: int
    said: int
    unsaid: list[Unsaid]
    elsewhere: list[harvest.Recognised]
    no_widget: list[harvest.Recognised]


def flat(text: str) -> str:
    """A text as the recogniser and the tree can agree on it: letters and digits, look-alikes folded."""
    return re.sub(r'[^a-z0-9]', '', text.lower().translate(SWAP))


def overlaps(a: list[int] | list[float], b: list[int] | list[float]) -> bool:
    return (a[0] < b[0] + b[2] + NEAR and b[0] < a[0] + a[2] + NEAR
            and a[1] < b[1] + b[3] + NEAR and b[1] < a[1] + a[3] + NEAR)


def partial(line: str, text: str) -> float:
    """How much of `line` is found in one stretch of `text`, 0 to 1."""
    if len(line) > len(text):
        return difflib.SequenceMatcher(None, line, text, autojunk=False).ratio()
    at, start, size = difflib.SequenceMatcher(None, line, text, autojunk=False).find_longest_match()
    if not size:
        return 0.0
    first = max(0, start - at - 2)
    stretch = text[first:first + len(line) + 4]
    blocks = difflib.SequenceMatcher(None, line, stretch, autojunk=False).get_matching_blocks()
    return sum(block.size for block in blocks) / len(line)


def carried(line: str, texts: list[str]) -> bool:
    """Do these texts carry this recognised line - inside one, made up of several, or nearly one?"""
    if any(line in text for text in texts):
        return True
    covered = [False] * len(line)
    for text in texts:
        at = line.find(text) if len(text) > 1 else -1
        while at != -1:
            covered[at:at + len(text)] = [True] * len(text)
            at = line.find(text, at + 1)
    return sum(covered) / len(line) >= ENOUGH or any(partial(line, text) >= ENOUGH for text in texts)


def judged(record: harvest.Record, found: list[reading.Unit], says: list[str]) -> Verdict:
    """The recognised lines of one record, sorted by the counting rule above."""
    width, height = record['size']
    by_address = {node['address']: node for node in record['tree']}
    units = [(flat(unit['text']), by_address[unit['address']]['screen_rect']) for unit in found]
    spoken = {unit['address'] for unit in found}
    silent = [(flat(widgettree.strip_markup(node['text'] or '')), node) for node in record['tree']
              if node['address'] not in spoken]
    said_anywhere = [flat(say) for say in says]
    boxes = [node['screen_rect'] for number, node in enumerate(record['tree'])
             if node['class'] == 'Window' and node['screen_rect'][2] > 1 and node['screen_rect'][3] > 1
             and (not number or onscreen.shown_in_record(node, by_address))] or [[0, 0, width, height]]
    out: Verdict = {'seen': 0, 'said': 0, 'unsaid': [], 'elsewhere': [], 'no_widget': []}
    for seen in record['recognised']:
        line = flat(seen['text'])
        left, top, wide, high = seen['rect']
        if (len(seen['text'].strip()) < SHORTEST or not line
                or not any(x <= left + wide / 2 <= x + w and y <= top + high / 2 <= y + h for x, y, w, h in boxes)):
            continue
        out['seen'] += 1
        if carried(line, [text for text, rect in units if overlaps(seen['rect'], rect)]):
            out['said'] += 1
            continue
        here = [node for text, node in silent
                if text and overlaps(seen['rect'], node['screen_rect']) and carried(line, [text])]
        if here:
            out['unsaid'].append({'text': seen['text'], 'rect': seen['rect'], 'widget': here[0]['name'],
                                  'reason': _why(here[0], by_address, (width, height))})
        elif carried(line, said_anywhere):
            out['elsewhere'].append(seen)
        else:
            out['no_widget'].append(seen)
    return out


def _why(node: pairing.Harvested, by_address: dict[str, pairing.Harvested], area: tuple[int, int]) -> str:
    if node['state'] is None:
        return 'its state byte was not read'
    if not reading.on_screen(node, by_address, area):
        return 'the reading rule calls it hidden'
    return 'the reading rule calls it on screen and drops it later'


def around(verdicts: dict[str, Verdict]) -> set[tuple[str, int, int]]:
    """The lines without a widget that stand at one place in `EVERYWHERE` windows or more."""
    places = collections.Counter(_place(line) for verdict in verdicts.values() for line in verdict['no_widget'])
    return {place for place, windows in places.items() if windows >= EVERYWHERE}


def _place(line: harvest.Recognised) -> tuple[str, int, int]:
    return flat(line['text']), line['rect'][0] // CELL, line['rect'][1] // CELL


def main() -> None:
    wanted = [name for name in sys.argv[1:] if not name.startswith('--')]
    build = derive.build_key()
    tables = guimap.tables()
    verdicts: dict[str, Verdict] = {}
    for window, record in sorted(harvest.records_on_disk().items()):
        if wanted and window not in wanted:
            continue
        if not record['opened']:
            if wanted:
                raise SystemExit(f'{window} was not opened in the harvest, so there is nothing to lay beside it')
            continue
        if not wanted and (not harvest.player_route(record) or record['exe'] != build):
            continue
        found = reading.units(window, tables, record, (record['size'][0], record['size'][1]))
        verdict = judged(record, found, [line['say'] for line in reading.sentences(found, window)])
        verdicts[window] = verdict
        print(f"{window:<52} seen {verdict['seen']:>4}  said {verdict['said']:>4}  unsaid {len(verdict['unsaid']):>3}"
              f"  elsewhere {len(verdict['elsewhere']):>3}  no widget {len(verdict['no_widget']):>3}")
    screen = around(verdicts)
    if '--lines' in sys.argv:
        for window, verdict in verdicts.items():
            loose = [line for line in verdict['no_widget'] if _place(line) not in screen]
            if verdict['unsaid'] or loose:
                print(f'\n{window}')
            for miss in verdict['unsaid']:
                print(f"    unsaid     {miss['text']!r} at {miss['rect']}, in {miss['widget'] or 'a nameless widget'}:"
                      f" {miss['reason']}")
            for line in loose:
                print(f"    no widget  {line['text']!r} at {line['rect']}")
    values = list(verdicts.values())
    print(f"\n{len(values)} windows: {sum(v['seen'] for v in values)} lines, {sum(v['said'] for v in values)} said,"
          f" {sum(len(v['unsaid']) for v in values)} unsaid, {sum(len(v['elsewhere']) for v in values)} elsewhere,"
          f" {sum(len(v['no_widget']) for v in values)} without a widget,"
          f" {sum(_place(line) in screen for v in values for line in v['no_widget'])} of those at one place"
          f' in {EVERYWHERE} windows or more')


if __name__ == '__main__':
    main()
