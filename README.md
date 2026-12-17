# CK3 Access

Screen reader access for **Crusader Kings III**, read from the game's memory rather than by OCR.

> **Status: research.** The machinery works and a window can be stepped through with the arrow keys,
> but there is no installable mod yet. MIT licence (`LICENSE`), no promise of support.

The game keeps its interface in memory as a widget tree and ships full MSVC RTTI, so the tree can be
found and read directly. An injected DLL reads it; Python turns it into speech and braille through
NVDA. No game files are copied or redistributed.

**The documents of this repository**, one line each:
- `README.md` — this file: what the mod does, how to run it, how it works.
- `CHANGELOG.md` — what changed, one line per change and day.
- `reports/toolindex.md` — every function of the tools, with what it returns.
- `LICENSE` — the MIT licence; the NVDA controller client carries its own (section 8).

## 1. What works

- **An injected research channel** reads the widget tree and posts mouse and key input, combinations
  included, from inside the process to map the interface — it never takes focus.
- **It survives patches:** every memory offset is derived from the running game and rechecked at start.
- **Events are read aloud live**, with the key that answers them.
- **304 windows are mapped** on 1.21.2, checked against what the running game builds. 271 are
  harvested and joined to the `.gui` files, every one a player opens along the player's route with
  the keys inside it pressed; 266 of those records are of 1.21, the rest of 1.20.
  `python -m tools.ck3.missing` writes which windows have no such record, and why, to
  `reports/missing.json`.
- **A reader** hands out one unit per keystroke, speech and braille together, and acts on the line:
  it says whether a box is checked and which tab is open, turns a box, steps a slider or a
  dropdown. Switched-off buttons say so, hidden widgets stay silent, and every failure is spoken.
- **A map layer from the files:** on Ctrl+M the reader says where a place on a line lies from
  your capital, its bearing, distance and travel days by the game's own rule, the realm holding
  it, its de jure titles and neighbours. Ctrl+Shift+M opens the map as a grid to walk freely, a
  cell with its counties and water a step.
- **The game state is readable** without searching, checked against a save.

Runs on Crusader Kings III 1.21.1.1 without mods, and NVDA 2026.2. The game's text, and what the
reader looks up in it, come in the language the game is set to. The reader's own sentences stand
in one file per language, `product/voice/localization/reader_l_english.yml`, in the format of the
game's localisation; English is the only one so far, and a translation is a copy of that file.

## 2. Requirements

- Windows and the Steam version of Crusader Kings III
- NVDA, with its controller client (section 3)
- Python 3.11+ and `requirements.txt`
- Visual Studio Build Tools (MSVC, x64); LLVM optional, for clang-tidy

## 3. NVDA

**The controller client** is how the reader speaks and writes braille, and it is not in this
repository. Download `nvda_<version>_controllerClient.zip` from `download.nvaccess.org/releases/stable/`
and put the 64-bit `nvdaControllerClient.dll` next to `product/voice/speech.py`; its licence is already
there. `tools/nvda/check_speech_by_ear.bat` then checks by ear that it speaks.

If NVDA's own announcements get in the way in the game window, NVDA+Shift+S puts NVDA to sleep there;
the reader keeps speaking through the controller client.

## 4. Running it

From the project folder; `product` and `tools` are packages and start as modules.

    pip install -r requirements.txt
    dll\build_channel.bat                       compiles dll\channel.dll
    python -m tools.showpaths                   prints where it found the game and your saves
    python -m tools.ck3.start_game              starts CK3 with the channel inside it
    python -m product.reader <pid>              the reader, on the game start_game started

The channel answers within seconds; the game needs minutes more to load. `start_game` passes its
arguments to the game, so `-loadsave=<save>` loads a save directly, named without `.ck3`. In the
reader, F12 turns it on and Ctrl+F1 says its keys, with the keys of the game that work in the
window on top; the keys stand in `product/engine/keys.txt`, which the reader claims them from, and
what each does in the language file. With
`--echo` the reader also prints every line it says and every key it is handed, and `--mute` keeps
NVDA silent meanwhile: that is how it is tested, in the real game with real keys. Paths come from the registry; override with `CK3_GAME`, `CK3_DOCS` or `CK3_WORK`.
`reports/toolindex.md` lists every call. Your antivirus may object to the injector.

## 5. Reporting a problem

Open an issue on GitHub. Include the game version, your DLC and mods, your NVDA version and whether
NVDA was in sleep mode, and what the tool said when it went wrong. If it fell silent
instead, say so — that is the most useful report there is.

Only NVDA is supported, because the maintainer cannot test anything else. If you use another screen
reader and can test, open an issue: adding Prism or SRAL behind the speech seam is a small change.

## 6. How it works

Seven parts, 6.1 to 6.7 below, split where a game patch is most likely to hit.

| | Part | What it is for |
|---|---|---|
| 6.1 | **The channel** — `dll/channel.cpp` with the other sources of `dll/`, `dll/channel.h`, `product/engine/channel.py` | a few primitives over a pipe; knows nothing about the game |
| 6.2 | **Derivation** — `product/derivation/derive.py`, `product/derivation/checking.py` | derives the memory offsets and rechecks them at each start |
| 6.3 | **Visibility** — `product/engine/widgettree.py`, `product/engine/onscreen.py`, `product/engine/geometry.py`, `product/reading/livewindow.py` | the widget tree, what of it is really on screen and where, and which window lies on top |
| 6.4 | **Input** | keys taken before the game sees them; clicks and keys posted inward |
| 6.5 | **Reading the game** | five independent sources; their disagreement is the test |
| 6.6 | **Presentation** — `screens/`, `product/reading/units.py`, `product/reading/reading.py`, `product/reader/reader.py` | what gets said, in what order, on which key |
| 6.7 | **Speech** — `product/voice/speech.py` | one seam to NVDA, speech and braille together |

**Direction:** installing should end up as one DLL with the NVDA controller client and the screen files
beside it — no Python, no paths to fill in. So what a player needs moves into the DLL in one go,
speech and braille included, once it is complete in Python; the measuring tools stay in Python. What
moves is what the reader can import: `tests/test_lean_route.py` holds that list, and no measuring
tool is on it. Beyond the standard library it needs numpy and PIL alone, to read the province map
and the width of a letter in the game's fonts.

### 6.1 The channel

An injected DLL exposing primitives over a named pipe: read memory, walk the widget tree, post a
left or right click, a key, a character or a key combination. It contains no game knowledge and no
speech. Its commands, one request per line, `product/engine/channel.py` asking them:
- `hello`: the process id and the build time of the DLL.
- `set <parent> <position> <size> <name> <text> <children> <count>`: the seven field offsets of the
  walk, in hex; `tree` refuses until `set` and `vtables` came.
- `vtables <address> ...`: the widget vtables; `scan <from> <to>` finds the addresses that hold one.
- `tree <address>`: walk the tree from there; what the walk loses stands on a line `missing`.
- `read <address> <count>`: raw bytes, at most 65536; `readmany <count> <address> ...` the same for
  many addresses.
- `mouse <x> <y>` and `rmouse <x> <y>` post a left or right click; `hover <x> <y>` only the move,
  for a tooltip, with the game in front.
- `mousedown <x> <y>`, `drag <x> <y>` and `mouseup <x> <y>`: a drag in parts, a pause between them.
- `wheel <x> <y> <ticks>` and `wheelup <x> <y> <ticks>`: the wheel on a point, 1 to 100 ticks.
- `sendkey <code>` posts a key, `sendchar <code>` types a character, and `combo <ms> <modifier> <key>`
  holds Shift, Ctrl or Alt for the game without taking the foreground.
- `find <hex>`: a byte pattern in all memory, never starting with a zero byte; `findin <from> <to> <hex>`
  the same between bounds.
- `keys on`, `keys off`, `swallow <codes>` and `waitkey <ms>`: intercept keys and hold them back; a
  key is its code plus 256, 512 and 1024 for Ctrl, Shift and Alt. `count` counts how often the game
  asks Windows about the keyboard, a measuring instrument.
- Tested without the game: `tests/test_channel.py` drives every command through the real pipe
  against a fake widget tree, also under AddressSanitizer. The build stops on any warning.
- A limit either grows or announces itself, never silently. The walk queues each widget once, so a
  loop in memory ends and is reported instead of growing the game.
- **The pipe is a workbench, not a product.** The player build will be compiled without it; the DLL
  never opens a network connection.

### 6.2 Derivation

No memory layout is hard-coded. Widget vtables come from the RTTI in the executable; ten field
offsets are derived from the running game and rechecked at each start, and derived again if a check
fails. The four places of a switch are derived apart and rechecked the same way (section 6.3). An object is read to the size measured for its class; what is still written down, the head
of a database and the slots of a block, is checked at every read.

### 6.3 Visibility

Every window is built up front and stays in the tree, so being in the tree says nothing. What decides
whether something is drawn:
- **A state byte**, along the parent chain: only 0x08 hides (`onscreen.shown`). 0x20 means the widget
  lets the mouse through, so a drawn window carrying it never catches a click. 0x02 means switched
  off, inherited from where `enabled` is false.
- **Alpha** along the parent chain.
- **A switch says its state:** a check button keeps 0 or 1 in one byte, and a button keeps the frame
  it draws behind its pointer to its picture, which says whether a tab is the open one. Both places
  are derived without a click (`tools/ck3/switches.py`) and rechecked at every start.
- **Scrolling decides nothing for the reader:** what lies in a scroll area that is on screen is read,
  also a row scrolled out of view, because a player can scroll to it. A fixed grid, the class behind
  the long lists, builds a row only when it comes into view, so the rest of those is not read yet;
  its height over the height of a row is the count the game names.
- **Geometry:** some windows place drawn buttons outside the drawing area at any resolution, where no
  player can reach them, so the product must say so.

Which drawn window is on top follows sibling draw order. A click needs all of this, or it lands on
whatever lies underneath.

### 6.4 Input

- **Receiving:** the DLL hooks the game's window procedure and swallows the keys the reader owns. A
  key is named with the modifiers held with it, so Ctrl+F1 is claimed without F1.
- **Acting:** Enter on the line the reader stands on clicks that widget, through the checks every
  click passes (`product/engine/click.py`), and the line is read again and said. Left and right step a
  slider with the game's own buttons and a dropdown by opening it and clicking the next entry.
- **Sending:** mouse and key messages are posted into the process to map the interface, so the
  player's screen is never taken.
- **A posted click lands on what is topmost at that point.** A click is therefore a measurement: press,
  read what is drawn, put the state back (`tools/ck3/openers.py`).
- **Modifiers:** a posted key carries no modifier state, so `combo` holds the modifier for the game
  while the combination runs.
- **Hovering:** the game shows the tooltip of whatever lies under its own hover point. While the
  game is in front a posted move sets that point, with no click and without the real pointer;
  behind another window the real pointer rules. A click on the map takes what lies under the hover
  point, so: hover, read the tooltip, then click. The text stands in `_tooltip_root_`, a root
  outside the widget tree (`tooltiproot.tooltip_root`) that keeps its last text, so `onscreen.shown`
  decides which text is current. The explain key reads that text (6.6).
- **Dragging:** where the game offers only a drag, as for the order of the build queue, a posted
  button down, one move and button up, with a pause between each, move the item, with the game in
  front or behind; the half of the target the button goes up on decides the place.
- **Scrolling:** a posted wheel message scrolls the list under its point sixty points, with the game
  in front only, and the game then builds the rows that came into view.

### 6.5 Reading the game

- **The widget tree** — names, rectangles, text: what is on screen now.
- **The game model** — the same values raw. `product/model/anchor.py` reaches the databases,
  `tools/ck3/modelderive.py` derives the character record and `product/model/records.py` reads it,
  `tools/ck3/countymodel.py` derives the counties, the lieges of titles, holy sites, council
  tasks and wars that `counties.py`, `conversion.py` and `wars.py` read, `product/model/numbering.py` maps numbers to
  keys, `tools/ck3/calibrate.py` checks four hundred characters against a save.
- **The `.gui` files** — meaning: which data function fills a widget. `product/disk/guiparse.py` reads
  their grammar, `product/disk/guifiles.py` merges layers and mods in load order, and
  `product/disk/guimap.py` expands a window as the engine builds it.
- **The save** — ground truth, valid only for the state that wrote it.
- **The static data files** — `product/disk/database.py`, `product/disk/mapdata.py` and the map grid
  over it, `product/map/grid.py`.

Text recognition (`tools/ocr.py`) is a witness, never the product.

**Open a window the way a player does.** The console builds a window without its data context, so it
yields captions without values. A key, a click, a chain of presses the gui files describe
(`openers.chain`), presses named by hand (`tools/ck3/hand.py`) or an event the console fires give
the values; `python -m tools.ck3.clock` lets the clock run and records what the game shows by
itself. **Check the window map against the game**, not the files: `windowmap.unmapped` lists what
the engine built that the map lacks.

**The tree and the files are joined by structure, not by name** (`product/reading/alignment.py`), because most
widgets that show text have no name. `guiparse` is the only gui reader, and the expansion follows the engine's rules,
among them that every `onclick` of a block fires, in order, on a click and on a shortcut alike, and that a button's
own text stands last under it and shows the button's text.

### 6.6 Presentation

Not sorted by screen position; one keystroke gives one unit of speech plus braille.
The reader (`product/reader/reader.py`, its state in `product/reader/readerbase.py`, one file per subject of keys
beside it) claims its keys (section 4) and gives every one back on the way out; left and
right it claims only on a line with a value to step. An event
is noticed through the child counts of the layers under the root, and a toast through its container.
What grows no layer is asked every round by `product/reader/notices.py`, in 14 to 18 milliseconds: a
window the game built beforehand and now shows, such as a message; a request or result in the top
bar, by the child count of its row; a court event, by the counter in the court button; a line in
the feed; and a clock that stops by itself. A request also stops the clock. With no window open the
reader stands in the top bar, one line a warning or request, and Enter opens it. An icon there
carries no text, so its line says its tooltip. A tooltip is read by moving the game's hover point
onto the widget and reading the tooltip root (`product/reading/tooltip.py`), 0.13 second for an icon;
the hover point then goes back to the real pointer, never to an edge, where it scrolls the map.

**Screen files** under `screens/` hold exceptions only, in the game's own format; whatever they do not
name is read in gui-file order, so a stale file costs detail, never the screen. `python -m tools.ck3.screencheck`
checks every reference against the expanded gui tree. One block is applied, `order`, in the windows a file
names and in any window that holds the list it names under `holds`, so a patch's new event window is read
as an event. The title of a window needs no file: it is the largest text, from 18 points up.

### 6.7 Speech

Two functions: `output(text, mode, braille)` and `failure(where, what, remedy)`.
- **Braille is never optional;** a different braille text needs a reason at the call site.
- The official NVDA controller client, not Tolk, loaded as its own DLL (its licence in section 8).
- Two modes, replace and queue.
- **Nothing speaks when there is nothing to say.** Only a real fault speaks, as one sentence a player
  can act on. `tools/never_silent.py` is the proof and the gate in front of a beta.
- **The game ending is not a fault.** A link that breaks and stays shut is `channel.Gone`, and the
  reader stops on it without a word, whether the game was closed or crashed.

### 6.8 Deliberately not done

- No decompiling or rebuilding the engine; no redistribution of game files.
- The product sends no keys. It clicks only on the player's own key: Enter on the widget the
  reader stands on, left and right on a value, and a shortcut the window on top shares with the
  main screen, which presses the window's button; each after checking that the widget is still drawn, on top and switched on; it may move the
  pointer, to read a tooltip or to point at a place on the map. `tools/ck3/modifiers.py` presses real
  keys, as a measurement only.
- No hard-coded addresses, offsets or click positions.

### 6.9 After a game patch

Across three version changes the widget offsets held, the globals moved and were derived again
by themselves, and the character record grew once. 1.21.0.3 was the first to break something: the
text of a text box moved, and two fixed read sizes and two rules read off one version stopped the
tools (`CHANGELOG.md`, 2026-11-21). On 1.21.1 everything held and nothing in the reader had to
change, though the patch rewrote the gui files of 39 windows (`CHANGELOG.md`, 2026-12-04); so it
did on the hotfix 1.21.1.1, which replaced only the executable (`CHANGELOG.md`, 2026-12-07). **A
patch asks for the patch round and no more**: a harvested record is a net that counts over every
window in a minute, not the test and not upkeep of the product. The reader is tested in the real
game (section 4), and records are harvested again only when the net has grown too stale to count
with. The window map
is that of 1.21.0.3. The gui and localization files are read from disk as the engine merges them, so they
follow a patch by themselves. To find what a patch broke, start the game on a played save and run
`python -m tools.ck3.patchround <pid>`, then once more on a second save: it walks the steps below
and says per check, in a sentence, what held and what moved. By hand they are, in this order:
1. `python -m tools.check`, without the game: which numbers in `reports/claims.json` moved.
2. `python -m tools.ck3.start_game`: the offsets of the last build are rechecked first, a text or
   scale offset that moved is found again alone, and only where another check fails is everything
   derived again, which takes minutes; the start says so when it cannot. Then
   `python -m tools.ck3.switches <pid>`: the places of a switch, and whether they moved.
3. Save from the loaded game, then `python -m tools.ck3.model <pid> <save>` and
   `python -m tools.ck3.calibrate <pid>`, on two saves: the character record, and the field that
   deviates. Then `python -m tools.ck3.countymodel <pid> <save>`: the counties, holy sites,
   council tasks and wars that Ctrl+M counts on a faith or a culture, and the liege of each
   title, which names the realm holding a county.
4. `product/model/numbering.py` and `tools/ck3/place.py`: numbers to keys, and where the player stands.
5. `windowmap.unmapped`: a window the game builds that the map lacks. Harvest it with
   `python -m tools.ck3.harvest <pid>` and run `python -m tools.ck3.missing`.
6. With `-debug_mode`, `python -m tools.ck3.windowmap <pid>`, then `--modified-keys`, then
   `python -m tools.ck3.openers <pid>`: the window map, its keys and its buttons again. In the same
   start, `dump_data_types` in the console and `python -m tools.ck3.promotes`: which
   object each data function gives, for Ctrl+M and the right click.
7. Only for a window whose record is wanted fresh: `python -m tools.ck3.compare <folder for the
   old records> --again <pid> <window> ...`, then the same without `--again`: each window is
   opened again along the route its old record names, a sentence per window says what the patch
   changed, and one whose route opens nothing keeps the record it had. Which windows:
   the round names them under `to open again`, the ones that pair with the files otherwise than
   before and the ones whose keys the files changed, and add every window declared in a gui
   file the patch rewrote, which that score misses when a window only gained widgets; without
   names every window is opened.

## 7. Contributing

Contributions are welcome, including ones written with an AI assistant.

### 7.1 Bring the measurement

Don't write "this is faster" or "this fixes the offsets". Write what you measured, against what, and
the number before and after — and the worst case beside the median. A negative result needs the same:
say why your check could have seen the effect.

### 7.2 How the code is written

The same for Python and C++:
- **KISS, lean, DRY, YAGNI.** No boilerplate, no fallbacks, no backwards compatibility.
- **No defensive programming:** let it break where the fault is. The exceptions are the boundaries
  where outside input enters, and code that runs inside the game process.
- **Modular:** what belongs together stays together, one file per group of functions, at most 400
  lines; what a player gets, in `product/`, stays apart from the measuring tools in `tools/`, which
  may use it and never the other way round, and the product loads nothing outside the standard
  library but numpy and PIL for the map and the fonts (`tests/test_lean_route.py`).
- **A docstring starts with one sentence on what the function does;** the measurement behind a
  choice gets one sentence at most, the rest of the story is in git.
- **A script only defines when it is loaded;** its work starts under `if __name__ == '__main__':`.

### 7.3 Before you open a pull request

- **Test small first, on hard cases.** A run without errors is not a result; a prediction that came
  true is. Test the reader in the real game, with `--echo` and real keys, without `-debug_mode`;
  debug mode only to bring about a situation, saved once.
- **State the build:** game version, DLC, mods, debug mode on or off.
- **English only**, in names, comments, messages and the channel protocol.
- **Derive, don't hard-code** memory addresses, field offsets or click positions.
- **No game files**, ever.
- **Bundle your C++:** the DLL only enters the game at injection. Do the Python first, build once, run
  `tests/test_channel.py`, then restart the game.
- Update `CHANGELOG.md` in one line per change, at most 180 characters and twelve lines a day; section 6
  only when a part or a boundary moves.
- After changing a tool, run `python -m tools.toolindex`, so `reports/toolindex.md` lists its calls.

### 7.4 Checks that must pass

`python -m tools.check`, `python -m pytest`, `python -m ruff check .` and `python -m mypy`. `check.py`
checks that every path, channel command and script start named in the documents exists and that the
changelog stays short, then recomputes every number in `reports/claims.json`; `tests/test_loading.py`
reports a script that does work when it is loaded. A number that carries a decision belongs in
`claims.json` with its counting rule. Two of them count what breaks the rules of 7.2, files over 400
lines and docstrings whose first paragraph is more than one sentence: they may only fall, and `check.py`
refuses one claimed higher than at the last commit.

A refactor must not change what the reader says. `python -m tools.ck3.yardstick write <file>` reads
every harvested window the way the reader does, each line with all its fields and where a jump lands;
write one file before the change and one after, and `python -m tools.ck3.yardstick compare <old> <new>`
must find no difference.

Don't name a script `test_*.py` unless pytest should collect it. Only what a player hears reaches
NVDA: the reader without `--mute` and a tool given `--speak` call `speech.aloud`; every test and
every other script speaks into a recorder.

The claims stop at the first input your machine lacks: the game on disk, its Documents folder, a
built DLL, the save one claim names, or a harvest of your own (`python -m tools.ck3.harvest <pid>`;
its console route needs `-debug_mode`).

### 7.5 Layout

    dll/        the injected channel (C++ source and build script)
    product/    what a player gets, one folder per capability, each using only those listed below it:
      reader/       the reader: its keys, the window it stands in, what arrives by itself
      reading/      a window as the lines a player hears
      map/          where things lie, the map grid, the counties of a faith or culture
      model/        the game model from memory: characters, numbering, counties, wars
      derivation/   the places of the fields of a widget, derived and rechecked
      engine/       the channel, memory, the widget tree, what is drawn, a click
      voice/        speech and braille through NVDA, and the product's sentences
      disk/         the game's files: gui, databases, data types, the map
    tools/      the measuring tools: harvest, window map, rounds, checks
    reports/    generated, machine-checked facts about this build
    screens/    screen files: what the reader says first
    tests/      pytest, including the DLL driven through its real pipe without the game

## 8. Credits

This project stands on other people's work and ideas.

- **rashad** (`github.com/rashadnaqeeb`) described the non-OCR approach for CK3 publicly in June 2026: a
  DLL that reads the widget classes through the RTTI the game ships, with addresses re-derived after
  each patch. The idea is his; the code here is not.
- **tfigment** — the Crusader Kings III cheat table on FearLess Cheat Engine (thread 13576): the first
  public map of where this game keeps things in memory, and the technique of reaching a global through
  a wildcard instruction search. Nothing from the table is copied.
- **KeinNiemand** — LargePageInjectorMods (`github.com/KeinNiemand/LargePageInjectorMods`): loading a
  DLL into a Paradox game through `launcher-settings.json`. Measured and set aside for the player
  version: Steam's file check puts that file back, and leaves a file beside `ck3.exe` alone.
- **The CK3 Wiki**, the Interface page for modders (`ck3.paradoxwikis.com/Interface`): draw order,
  layers, and what `alwaystransparent` and `allow_outside` do to a click.
- **noxsidereum** (skyretk) and **d3dev** (`d3_tooltips`) — worked examples of reading RTTI and
  tooltip text from memory.
- **Agami** (`github.com/Agamidae`) — the CK3 OCR-Support mod. Her choices about what each screen reads
  out, in what order, are the design reference here. Her mod carries no licence, so none of her code is
  used.
- **NVDA** (`github.com/nvaccess/nvda`) and its controller client, LGPL 2.1. Its header and licence
  are in `tools/nvda/`, its DLL is not; a release ships the DLL unchanged, with
  `product/voice/license_nvda_controllerclient.txt`.
- **Paradox Interactive** — Crusader Kings III and its engine. No Paradox files are included.
- **The Accessible Crusades Discord** and `github.com/Molitvan/blind-accessible-games-list`, where this
  work is found, tested and argued about — and where the line "read the game, never rebuild it" comes
  from.
- Built with **Claude** (Anthropic) as a working partner throughout.
