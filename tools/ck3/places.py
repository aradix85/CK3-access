"""Where a place a line names lies on the map, said from the player's capital.

**Which place a line names comes from the game and its files, never from a guess** (measured
12 December 2026 over the harvest, 1.21.1.1, and on Harold):
- **A link in the text names its object exactly.** The game writes `TOOLTIP:LANDED_TITLE,<number>`,
  `TOOLTIP:PROVINCE,<number>` or `TOOLTIP:CHARACTER,<number>` in front of the word it shows, and
  closes the link after it; 167 harvested texts carry 207 links (13 December 2026), and every one
  wraps the word in codes of its own, so the word runs to the link's own close (`links`).
  A character is placed by the capital of its realm; one without land says so.
- **Otherwise the gui file says what fills the text**, and only the name of a title, a province or
  a holding is a place: a chain of data functions that ends in a name call, whose object before
  that call the game's data types name (`promotes.json`, from `naslag\\data_types`). The name of the
  call alone is no rule: `GetLeasedProvince` gives a title and `GetLocation` a province, 3 of the
  36 place chains in the gui files. The name in the text then says which place, by every name the
  files give a title, its cultural names included. Searching the text for any title name instead
  also hit "Save", "Liege" and "Roman".
- **The widget does not hold the place.** Searching the memory of the text widgets of the holding
  view of London, and of every widget above them up to the window, two pointers far, found no
  title object, no title record and no title number outside the code of the game: the game works
  the name out when it draws.

**A name can stand on more than one county**, 509 of the 14954 real names on disk (3.4 percent),
such as Aba, Alba and Moldavia; then each is said with its tier, and nothing is chosen. Over the
harvest 163 of the 213 title names stood on one county, 21 on more, and 26 on none: a realm the
game names after its dynasty, "the Fatimid Sultanate", carries a name no file has.

Product side: nothing here loads a measuring tool. `python -m tools.ck3.places promotes` writes
`promotes.json` again from the dump of the data types.
"""
import collections
import glob
import json
import os
import pathlib
import re
import sys
from typing import NamedTuple

from tools import paths
from tools.ck3 import guimap, mapdata, numbering, records, widgettree

PROMOTES_FILE = pathlib.Path(__file__).with_name('promotes.json')
# A call that gives the name of its object: GetName, GetNameNoTooltip, GetNameNoTierNoTooltip,
# GetBaseName.
NAME_CALL = re.compile(r'^Get(Base)?Name\w*$')
CHAIN = re.compile(r'\[([A-Za-z_][\w.]*)')
SENTENCE = re.compile(r'\$(\w+)\$')
LINK = re.compile('\x15TOOLTIP:(LANDED_TITLE|PROVINCE|CHARACTER),(\\d+) ')
# A code of the game's markup: one that opens runs to a space, and \x15! closes the last one open.
CODE = re.compile('\x15(!|[^ !]* )')
BARONY_KINDS = ('Province', 'Holding')
PLACE_KINDS = ('Title', *BARONY_KINDS)

# What is said, in the order a press of the key goes through it.
NO_PLACE = 'no place here'
POSITION = '{}: {} of your capital, {} kilometres, about {} days'
NO_ROUTE = '{}: {} of your capital, {} kilometres, and no route leads there'
AT_HOME = '{}: in the county of your capital'
CAPITAL = '{}, capital {}'
SEVERAL = '{}, {}'
NO_LAND = '{}: no land, so no place on the map'
NO_SEAT = '{}: holds no land of their own'
NO_HOME = '{}: you hold no capital to count from'
NO_NAME = '{}: no title in the files of the game has this name, so its place is not known'
DE_JURE = 'de jure in {}'
DE_JURE_TIER = 'the {} of {}'
NEIGHBOURS = '{} neighbouring counties: {}'
NO_NEIGHBOURS = 'no land neighbours'
EDGE = 'borders {}'
# What else than a county a county can border, as `mapdata.province_kinds` names it and as it is
# said: how many provinces of a river it touches is nothing to a player, that it lies on one is.
EDGE_WORDS = {'sea_zones': 'the sea', 'river_provinces': 'a river', 'lakes': 'a lake',
              'impassable_seas': 'impassable sea', 'impassable_mountains': 'impassable mountains',
              'wasteland': 'wasteland'}


def promotes_from(folder: str) -> dict[str, str]:
    """Type.Call -> the type it gives, and a global call -> its type, from the dump of the data
    types: every promote, the calls that give an object rather than a value."""
    out: dict[str, str] = {}
    for path in sorted(glob.glob(os.path.join(folder, '*.txt'))):
        text = pathlib.Path(path).read_text(encoding='utf-8', errors='replace')
        for found in re.finditer(r'^(\S+)\nDefinition type: (Promote|Global promote)\nReturn type: (\w+)$', text, re.MULTILINE):
            out[found.group(1)] = found.group(3)
    return out


PROMOTES: dict[str, str] = json.loads(PROMOTES_FILE.read_text(encoding='utf-8'))['promotes']


def kind_of(chain: str) -> str | None:
    """The type of the object whose name a chain of data functions gives, or None when the chain
    gives no name or passes a call the data types do not know."""
    parts = chain.split('.')
    if len(parts) < 2 or not NAME_CALL.match(parts[-1]):
        return None
    kind: str | None = PROMOTES.get(parts[0], parts[0])
    for part in parts[1:-1]:
        kind = PROMOTES.get(f'{kind}.{part}')
        if kind is None:
            return None
    return kind


def chains(source: str | None, words: dict[str, str], depth: int = 0) -> list[str]:
    """The chains of data functions in what a gui file writes into a text: its own, or those of
    the sentence behind its key, and of the sentences that one names."""
    if not source or depth > 3:
        return []
    if '[' in source:
        return CHAIN.findall(source)
    sentence = words.get(source)
    if sentence is None:
        return []
    return CHAIN.findall(sentence) + [chain for other in SENTENCE.findall(sentence)
                                      for chain in chains(other, words, depth + 1)]


# A key of the localisation that names a tier, plain or for one government and culture
# (`county_feudal_english` is Earldom), and a value that is one or two words; and what stands
# between the tier and the name.
TIER_KEY = re.compile(r'^(barony|county|duchy|kingdom|empire|hegemony)(_\w+)?$')
TIER_NAME = re.compile(r'^[^\W\d_]+( [^\W\d_]+)?$')
OF_THE = re.compile(r'\s+of(\s+the)?$')


class Named(NamedTuple):
    """A place a line names: the words it is shown as, county -> the title that stands on it ('' for
    a province or a character's capital), whether a character is named, and the province itself
    when a province is named, which is measured where it lies, at sea too."""
    shown: str
    counties: dict[str, str]
    person: bool
    province: int | None = None


def links(raw: str) -> list[tuple[str, int, str]]:
    """(kind, number, the words it is shown as) for every link in a raw text. The words run to the
    close of the link's own code, codes inside it taken out: the marriage window wraps the name in
    codes of its own, "\\x15TOOLTIP:CHARACTER,44355 \\x15L \\x15high Hereberht\\x15! \\x15high
    Cornwall\\x15!\\x15!\\x15!" (Harold, 13 December 2026). A link that shows no words is left out:
    the house list links its empty head to character 4294967295, none."""
    out = []
    for found in LINK.finditer(raw):
        depth, end = 1, len(raw)
        for code in CODE.finditer(raw, found.end()):
            depth += -1 if code.group(1) == '!' else 1
            if depth == 0:
                end = code.start()
                break
        shown = widgettree.strip_markup(raw[found.end():end])
        if shown:
            out.append((found.group(1), int(found.group(2)), shown))
    return out


def tier_words(words: dict[str, str]) -> dict[str, set[str]]:
    """A word for a tier as the game shows it -> the first letters of the title keys of that tier:
    Duchy and Banate are d, Earldom is c, Despotate both d and k; 282 words on 1.21.1.1."""
    found: dict[str, set[str]] = collections.defaultdict(set)
    for key, value in words.items():
        tier = TIER_KEY.match(key)
        if tier and TIER_NAME.match(value):
            found[value].add(tier.group(1)[0])
    return found


def position(shown: str, bearing: str, kilometres: float, days: float | None) -> str:
    """Where a place lies from the capital: the direction, the straight line in kilometres, and the
    days of the median traveller along the fastest route (`mapdata.Map.apart`)."""
    if days is None:
        return NO_ROUTE.format(shown, bearing, int(round(kilometres, -1)))
    return POSITION.format(shown, bearing, int(round(kilometres, -1)), round(days))


def de_jure(chain: list[str], names: list[str]) -> str | None:
    """The de jure titles above a title, nearest first, each with its tier: "de jure in the duchy
    of Essex, the kingdom of England, the empire of Britannia"."""
    if not chain:
        return None
    return DE_JURE.format(', '.join(DE_JURE_TIER.format(mapdata.TIERS[key[0]], name)
                                    for key, name in reversed(list(zip(chain, names, strict=True)))))


def neighbours(names: list[str]) -> str:
    return NEIGHBOURS.format(len(names), ', '.join(sorted(names))) if names else NO_NEIGHBOURS


def edges(kinds: collections.Counter[str]) -> str | None:
    """What a county borders besides counties - "borders the sea, a river" - most touched first."""
    said = [EDGE_WORDS[kind] for kind, _ in kinds.most_common() if kind in EDGE_WORDS]
    return EDGE.format(', '.join(said)) if said else None


class Places:
    """The map and every name on it, built once, asked per press."""

    def __init__(self, pid: int) -> None:
        self.pid = pid
        self.world = mapdata.Map()
        self.by_name: dict[str, set[str]] = collections.defaultdict(set)
        for key, row in self.world.titles.items():
            for name in row['names']:
                self.by_name[name].add(key)
        self.longest = sorted(self.by_name, key=len, reverse=True)
        self.tiers = tier_words(guimap.localization())

    def titles_named(self, text: str, kind: str) -> set[str]:
        """The titles whose name ends the text, by the longest name that does: "Earldom of Middle
        Seaxe" is c_middlesex by its English name. A province and a holding are baronies. **The
        word for the tier in front of the name says which tier**, where the localisation knows
        it (`tier_words`, read when the map is built): "Duchy of Moldavia" is the duchy and not
        the kingdom of that name,
        which the reader said first until 13 December 2026, heard on Harold."""
        for name in self.longest:
            if text == name or text.endswith(' ' + name):
                found = self.by_name[name]
                if kind in BARONY_KINDS:
                    found = {key for key in found if key.startswith('b_')}
                if found:
                    said = OF_THE.sub('', text[:len(text) - len(name)].strip())
                    tiers = self.tiers.get(said, set())
                    return {key for key in found if key[0] in tiers} or found
        return set()

    def home(self) -> str | None:
        """The county of the player's capital, as the game holds it now."""
        handle, _ = records.player(self.pid)
        return self.seat(handle)

    def seat(self, handle: int) -> str | None:
        capital = records.character(self.pid, handle).get('realm_capital')
        key = None if capital is None else numbering.key(self.pid, 'title', int(capital))
        return self.world.county_for(key) if key else None

    def named(self, raw: str, source: str | None, words: dict[str, str]) -> list[Named]:
        """Every place the line names, in order. A link names it exactly, a character too; else a
        name the gui file fills with a title, a province or a holding. A title without land, a
        name no file carries and a character without a capital come with no county."""
        out: list[Named] = []
        for kind, number, shown in links(raw):
            if kind == 'LANDED_TITLE':
                key = numbering.key(self.pid, 'title', number)
                county = self.world.county_for(key) if key else None
                out.append(Named(shown, {county: key} if county and key else {}, False))
            elif kind == 'PROVINCE':
                out.append(self.province(shown, number))
            else:
                county = self.seat(number)
                out.append(Named(shown, {county: ''} if county else {}, True))
        plain = ' '.join(widgettree.strip_markup(raw).split())
        if out or not plain:
            return out
        for called in chains(source, words):
            filled = kind_of(called)
            if filled in PLACE_KINDS:
                titles = self.titles_named(plain, filled)
                counties: dict[str, str] = {}
                for key in sorted(titles, key=lambda one: 'hekdcb'.index(one[0])):
                    county = self.world.county_for(key)
                    if county and county not in counties:
                        counties[county] = key
                return [Named(plain, counties if titles else {'': ''}, False)]
        return out

    def province(self, shown: str, number: int) -> Named:
        county = self.world.county_of.get(number)
        return Named(shown, {county: ''} if county else {}, False, number)

    def in_tooltip(self, texts: tuple[str, ...]) -> list[Named]:
        """The provinces a tooltip of the game links to, each said by the sentence it stands in.
        On a character that is where the character is now: "Located in Middle Seaxe" (measured
        13 December 2026 on Harold: one province link in each of the five tooltips of the council,
        landed or not). Its titles and characters are left out, for there they are the titles it
        is heir to and its spouse, not where it is."""
        out: list[Named] = []
        for text in texts:
            for line in text.split('\n'):
                sentence = ' '.join(widgettree.strip_markup(line).split())
                out += [self.province(sentence, number) for kind, number, _ in links(line) if kind == 'PROVINCE']
        return out

    def lies(self, head: str, start: int | None, goal: int | None, at_home: bool) -> str:
        """Where a province lies from the province of the capital: in the county of the capital, or
        its direction, distance and days."""
        if start is None:
            return NO_HOME.format(head)
        if goal is None:
            return NO_LAND.format(head)
        if at_home:
            return AT_HOME.format(head)
        _, kilometres, days = self.world.apart(start, goal)
        return position(head, self.world.bearing(start, goal) or '', kilometres, days)

    def told(self, raw: str, source: str | None, words: dict[str, str]) -> list[str]:
        """What the key says of the places a line names (`named`, `said`)."""
        return self.said(self.named(raw, source, words))

    def said(self, found: list[Named]) -> list[str]:
        """What the key says of these places, one sentence a press: per place where it lies from
        the capital, its de jure titles, its land neighbours and the water it borders. A
        character is placed by its capital, which it says."""
        if not found:
            return []
        home = self.home()
        start = self.world.capital(home) if home else None
        out: list[str] = []
        for shown, counties, person, province in found:
            on_map = province in self.world.centres
            if not counties and on_map:         # a province in no county: the sea, a wasteland
                out.append(self.lies(shown, start, province, False))
                continue
            if not counties:
                out.append((NO_SEAT if person else NO_LAND).format(shown))
                continue
            if '' in counties:
                out.append(NO_NAME.format(shown))
                continue
            for county, key in counties.items():
                head = shown
                if len(counties) > 1:
                    head = SEVERAL.format(head, mapdata.TIERS[key[0]])
                if person or (key and key != county and not key.startswith('b_')):
                    head = CAPITAL.format(head, self.world.name(county))
                out.append(self.lies(head, start, province if on_map else self.world.capital(county), county == home))
                row = self.world.titles[key or county]
                said = de_jure(row.get('chain', []), row.get('chain_names', []))
                if said:
                    out.append(said)
                out.append(neighbours([self.world.name(one) for one in self.world.neighbours.get(county, set())]))
                border = edges(self.world.water.get(county, collections.Counter()))
                if border:
                    out.append(border)
        return out


def main() -> None:
    """python -m tools.ck3.places promotes: write `promotes.json` from `naslag\\data_types`."""
    if sys.argv[1:] != ['promotes']:
        raise SystemExit('usage: python -m tools.ck3.places promotes')
    found = promotes_from(os.path.join(paths.PROJECT, 'naslag', 'data_types'))
    written = {'about': 'Type.Call -> the type of object it gives, and a global call -> its type: every promote '
                        'in the dump of the data types of the game (naslag\\data_types), which `places` walks '
                        'to know whether a text is the name of a title, a province or a holding. Written by '
                        'python -m tools.ck3.places promotes.',
               'promotes': dict(sorted(found.items()))}
    PROMOTES_FILE.write_text(json.dumps(written, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f'{len(found)} promotes written')


if __name__ == '__main__':
    main()
