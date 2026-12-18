# Tool index - calls and the shape of what they return

Generated from the source by `tools\toolindex.py`. **Look up the module you are about to
call before writing a script**, and generate it again once you have changed the tools.
The *returns* column is here because that is where the mistakes were: a function that
returns a pair, passed on as one thing, costs a run.

## product\paths.py
*The single place paths come from.*

| call | returns | does |
|---|---|---|
| `registry_value(branch, key, field, view=0)` | value of NoneType | One value from the registry, or None when the key or the value is not there. |
| `mod_folders()` | list of value | The folders of the mods that are switched on, in load order. |
| `require(name)` | value | Return a path, or stop with a sentence saying what needs to happen. |

## product\derivation\checking.py
*Checking a stored derivation against the running game, and finding again alone the fields*

| call | returns | does |
|---|---|---|
| `verify(fields, root, nodes, pid)` | value | The defects of the stored derivation against the running game, on a sample, each found by a |
| `shortcut_field(buttons, bindings)` | value | Where a button holds the name of its shortcut: the one place where every string over |
| `shortcut_place(fields, nodes, pid)` | str of value | Checks where a button keeps its shortcut, finds it again alone when the stored place |
| `switch_defect(fields, nodes, pid)` | NoneType of value | Why the places of a switch do not hold on this game, or None: every check button holds |
| `found_alone(fields, root, nodes, pid)` | value | Finds again alone, in seconds, the text of a text box and the scale where they moved; what |

## product\derivation\derive.py
*Derives the field offsets of a widget object from the running game, and rechecks the stored*

| call | returns | does |
|---|---|---|
| `derive_all(pid)` | 2-tuple | Every field derived from a full scan, once per build, with the widgets the scan found to |
| `all_in_scan(nodes, scanned, left_out)` | nothing | Stops when a widget of the tree is missing from the full scan, which skips the channel's |
| `position_from_tree(pid, fields)` | 3-tuple | The position field derived again from the live tree, which decides over the scan, |
| `fields_for(pid, recheck=True, player=False)` | 3-tuple | The path walked at every start, returning the fields, the root of the tree and what |

## product\derivation\layout.py
*Deriving the fields of the tree from the scan, parent, children, count, size, position and*

| call | returns | does |
|---|---|---|
| `base_size(pid, objects)` | value | How far a field every widget carries can lie: the size of the smallest widget class with a |
| `reach(chunks)` | value | How many bytes of each object were read, which is how far a field is looked for. |
| `pair(chunk, offset)` | 2-tuple | - |
| `ending_at_a_root(parent)` | value | How many objects have a chain of parents that ends, each looked at once, however deep |
| `parent_field(chunks, addresses)` | value | The parent field: where nearly every chain of parents ends at a root without a cycle, |
| `children_from_parents(chunks, f_parent, addresses)` | value | - |
| `count_field(chunks, children_of)` | value | The child count: a 32-bit number equal to the number of children for an overwhelming |
| `child_field(chunks, children_of)` | value | The child list: a pointer to a block that holds exactly the children naming this object as |
| `in_proportion(width, height, window_width, window_height)` | bool of value | Does a root of this size span the whole gui space: the same scale on both axes against the |
| `position_like(chunks, f_parent, offset)` | 3-tuple | (does it hold, distinct places, share of families spread) for a candidate position field. |
| `size_field(chunks, roots, window_width, window_height)` | value | The size field: the pair of floats on a root that gives the same scale on both axes against |
| `pos_field(chunks, f_parent, f_size)` | value | The position field: of the offsets that fit their parents and spread their siblings, the one |
| `scale_field(chunks, f_parent)` | value | The scale field: a widget's own scale and the scale from above side by side, the second |
| `scale_from_tree(fields, nodes, pid)` | value | The scale offset, from every widget of the tree read as far as the smallest one goes: five |

## product\derivation\offsets.py
*The derived offsets: their shape, the file that keeps them under a key of the exe, and*

| call | returns | does |
|---|---|---|
| `build_key()` | value | The key of this build of the exe, from its size and time: when the exe changes, a derivation lapses. |
| `store(fields)` | nothing | - |
| `kept()` | NoneType of value | The derivation on disk, of whichever build it was made on. |
| `stored()` | value | The derivation of this build, or None when the one on disk is of another. |
| `publish(fields)` | nothing | Hand `onscreen` the offsets it reads by. |
| `configure_channel(fields)` | nothing | Hands the derived offsets to the DLL, which walks nothing until then and knows nothing of CK3. |

## product\derivation\search.py
*Finding widgets in memory: the scan, the tree under a root, and the root of the interface.*

| call | returns | does |
|---|---|---|
| `scan(from_address, to_address)` | 2-tuple | Address -> vtable for every widget-shaped object between two addresses, the whole memory when |
| `skips(answer)` | value | What a scan or find left out, per kind with regions and bytes: the stacks of the DLL's own |
| `skipped(*searches)` | value | What one or more searches left out, summed, as a clause, empty when nothing was, so that "not |
| `tree(root)` | dict of value | Widget -> vtable under `root`, or nothing when the walk met a widget twice and `root` was a |
| `chunks_of(addresses, size)` | 2-tuple | The first `size` bytes of each object, in the order asked, and how many could not be read. |
| `object_size(addresses)` | 2-tuple | The size of one object of a class, as the commonest distance between neighbours from one |
| `to_root(address, f_parent, widget_vtables)` | 2-tuple | Up until the parent carries no widget vtable, as far as the tree is deep, and the tree from |
| `quick_root(fields, pid)` | 2-tuple | The root of the interface: up from seed widgets to their roots, the first tree of 1500 |
| `regions(pid)` | value | The committed private memory regions of the game, asked from outside, so that a scan can be |
| `seed_batches(pid)` | iterator | Per piece of memory of about 64 MB the widget addresses found and what the scan of it left |

## product\derivation\textfields.py
*Where a widget keeps its name and a text box its text, and how a string of the game is read.*

| call | returns | does |
|---|---|---|
| `gui_names(names, gui)` | value | How many of these names stand in the gui files, or 0 when that is not most of at least |
| `cstring(chunk, offset)` | NoneType of value | A string in the 32-byte layout of MSVC, in the object itself at a capacity of 15 and behind |
| `gui_text()` | value | Every gui file the engine loads, as one text: what the name prediction looks names up in. |
| `localization_text()` | value | Every sentence the localization gives, as one text: what the text prediction looks in. |
| `name_field(chunks, gui)` | value | The name field: where most names stand literally in the gui files of the game. |
| `text_field(text_boxes, translation, f_name)` | value | The text field: where most texts of the text boxes, read to the measured size of a text |
| `text_boxes_of(nodes, pid)` | list | - |

## product\derivation\tooltiproot.py
*The root outside the tree that holds the tooltip of now, reached from a global of the exe.*

| call | returns | does |
|---|---|---|
| `tooltip_root(pid, fields, root)` | value | The root outside the tree that holds the tooltip being shown, two reads from a global of |
| `tooltip_through(global_address, slot, root, f_name)` | NoneType of value | The tooltip root along a stored route, or None when the route no longer leads there. |

## product\derivation\windowflags.py
*Deriving the window flag and alpha by opening and closing a window, and which classes are*

| call | returns | does |
|---|---|---|
| `window_classes_of(pid)` | set | Where the vtables of every class with Window in its name are loaded in this run. |
| `visibility_fields(fields, named, player, size)` | value | The window flag and alpha in the `size` bytes of a window object, derived by opening |
| `with_visibility(pid, fields, root, player)` | 2-tuple | Adds the two visibility offsets where this game state has the windows to derive them |

## product\disk\concepts.py
*The concepts a text names, and what the game says each of them means.*

| call | returns | does |
|---|---|---|
| `named(text)` | value | The keys of the concepts a text links to, in the order it names them, each once. |
| `aliases()` | value | Alias -> the concept it stands for, from common\game_concepts; a concept stands for itself. |
| `plain(sentence, words, depth=0)` | NoneType of value | A sentence of the files as a player reads it, or None when the game has to fill it in. |
| `mentions(key, words)` | value | The keys of the concepts the explanation of this one names, as the files write it. |
| `explained(key, words)` | NoneType of 2-tuple | (the name of the concept, its explanation or None when only the game can give it) for a |

## product\disk\database.py
*Reads the game's own databases off disk: which key sits at which place, and what it is called.*

| call | returns | does |
|---|---|---|
| `files(branch)` | value | Every file of one database the engine has loaded, in load order, as (layer, virtual, full). |
| `entries(kind)` | list | The keys of one database in the order the files give them, as (key, layer, file). |
| `named(kind, localization=None)` | value | Key -> the sentence a player sees, for every entry that has one. |
| `culture_numbers(text)` | dict | Number -> culture, as the save of a state gives them. |

## product\disk\datatypes.py
*What the game's data types say a chain of data functions in a gui file gives.*

| call | returns | does |
|---|---|---|
| `object_of(chain)` | NoneType of value | The type of the object the last call of a chain is made on, or None when the chain passes a |
| `kind_of(chain)` | value | The type of the object whose name a chain of data functions gives, or None when the chain |
| `chains(source, words, depth=0)` | list of value | The chains of data functions in what a gui file writes into a text: its own, or those of |

## product\disk\fonts.py
*What the game draws a text with, as its files give it: the font of a style, the size and slant a*

| call | returns | does |
|---|---|---|
| `files()` | value | (font, its style) -> the font file the game's language is drawn with, the first of its group. |
| `width(text, font, style, size)` | value | How wide this text is drawn, in points, each letter a whole number of them as the font gives it |
| `line_height(font, size)` | value | The height of a line: 21 for the standard font at size 15 (11 December 2026). |
| `formats()` | value | The name of a style, in small letters as a text writes it either way, -> what the files say it is. |
| `styled(code, under)` | value | The style a code sets over the one it stands in: `weak` is `low;italic`, and `size:18` a size. |
| `icons()` | value | Every icon a text can hold, by its name. |
| `icon_size(name, size)` | value | How wide and high an icon is drawn in a text of this size, nothing for one the files do not know; |

## product\disk\gamewords.py
*The game's own sentences: the localization of every layer in the language the game shows, and*

| call | returns | does |
|---|---|---|
| `game_language()` | value | The language the game shows, as `pdx_settings.txt` sets it, else the default of its |
| `localization()` | value | Key -> sentence from the localization files of every layer and the active mods in the game's |
| `keyed(lines)` | value | Key -> sentence from the lines of one localisation file, a written backslash n a line break, as |
| `strip_style(text)` | value | The style markup as the localization files write it, `#weak ... #!`, taken off; the byte codes |

## product\disk\guibuild.py
*A widget expanded as the engine builds it, inherited defaults, mixed-in templates and filled*

| call | returns | does |
|---|---|---|
| `flattened(key, body, scope, templates, overrides)` | value | The entries of one widget after inheritance, `using` and slots, each with the slots in |
| `build(key, body, scope, templates, overrides=None, depth=0, in_tooltip=False, above=(), built=())` | value | One widget fully expanded, every block a node, a tooltip inside a tooltip left out, and a widget |
| `attribute(node, key)` | value | The value of the last attribute with this key, since an instance overrides what its type wrote |
| `contexts(node)` | value | Every data context this widget sets, in file order, each giving its children one more object. |
| `written(node)` | value | What the file puts in this widget as its text, `text` or `raw_text`, whichever is written last. |

## product\disk\guifiles.py
*The gui files as the engine loads them, in load order with the mods last, and the templates they define.*

| call | returns | does |
|---|---|---|
| `files(with_mods=True)` | value | Every gui file the engine has loaded, in load order with the mods last, as (layer, virtual path, |
| `last_wins(found)` | value | Of the files at one virtual path, the last in load order, which replaces the rest whole. |
| `type_table(rows=None)` | 2-tuple | Every template the engine knows, `type` and `template` global and `local_type` and |
| `root_finder(table)` | value | Type name -> the end of its inheritance chain, remembered, because the walk repeats itself |

## product\disk\guimap.py
*The windows of the gui files: every window on disk, the named blocks the game builds under the*

| call | returns | does |
|---|---|---|
| `windows(rows=None, table=None)` | value | Every window on disk as name -> (virtual path, its entry), in four shapes: a literal window at |
| `parts(known, table)` | value | Every named block at the top of a gui file that is no window, read once, among them the top bar, |
| `tables()` | 4-tuple | Everything a window is expanded with, built once, a few seconds over some six hundred files. |
| `window(name, table=None, local=None, known=None)` | value | A window, or a named block the game builds under the root (`parts`), resolved into a widget |
| `window_attributes(name, tables)` | list | The attributes of the window itself, inherited and mixed in as `window` expands it, |
| `plugin_widget(place, name, table, local)` | value | A widget the engine puts into a window by its name, from a folder with one file per widget or |

## product\disk\guiparse.py
*The grammar of the game's files: a gui file, or any file of the game in the same format, as*

| call | returns | does |
|---|---|---|
| `tokens(text)` | value | The file as a flat list of (kind, text, line), comments and whitespace dropped and a `#` inside a |
| `parse(text)` | value | A file as a list of entries, each a key with at most one of a value and a body: an attribute |
| `read(path)` | value | - |
| `walk(nodes)` | iterator | Every entry in a parsed file, at any depth. |
| `data(path)` | value | One data file of the product as JSON would give it, so that the product reads its tuning with |

## product\disk\mapdata.py
*The static map layer: where a county is, what it borders, and how far and how many days away*

| call | returns | does |
|---|---|---|
| `great_circle(one, two)` | value | Kilometres between two (latitude, longitude) places on the globe. |
| `map_scale(points, places)` | value | Kilometres per pixel for the whole map: the median over every pair of anchors of their real |

## product\disk\mapfiles.py
*The map files of the game: the province image and its definitions, the borders and crossings,*

| call | returns | does |
|---|---|---|
| `map_file(name)` | value | - |
| `province_colours()` | value | Colour -> province number, from `definition.csv`, the one link between the image and a |
| `province_keys()` | value | Province number -> its key in `definition.csv`, which the localisation names, `river_thames` |
| `province_image()` | value | The map as province numbers, one per pixel, stopping when a pixel carries a colour the |
| `centres(numbers=None)` | dict | Province number -> (x, y), the mean of its pixels, which can fall outside a concave province. |
| `touching(numbers=None)` | value | Every pair of provinces whose pixels lie next to each other, four-neighbour, packed by one past |
| `special_links()` | value | The connections the image cannot show: straits and ferries from `adjacencies.csv`. |
| `province_kinds()` | value | Province number -> what `default.map` names it, sea, lake, river or impassable, from a range |

## product\disk\mapscripts.py
*The game's script files the map rests on: landed titles, regions, holy sites, holy wars,*

| call | returns | does |
|---|---|---|
| `regions()` | value | Region key -> what `map_data/geographical_regions` puts in it, by kind: titles per tier, |
| `holy_site_counties()` | value | Holy site key -> the county it lies in, from `common/religion/holy_site_types`; the game |
| `holy_war_casus_belli()` | dict | Casus belli key -> whether it is a great holy war, for every casus belli the game flags as a |
| `province_terrains()` | value | Province number, as text, -> its terrain, from common/province_terrain; and the defaults the |
| `terrain_speeds()` | value | Terrain -> how fast one moves over it, `movement_speed` in common/terrain_types, 1 where a |
| `travel_defines()` | value | The numbers of `NTravel` in common/defines, the last file that sets one winning: the base |
| `titles()` | value | Title key -> its tier, land, capital, de jure chain from the nesting of `landed_titles`, and |

## product\disk\screens.py
*The screen files: what the product says about a screen, and in which order.*

| call | returns | does |
|---|---|---|
| `read(path)` | value | One screen file, parsed. |
| `references(nodes)` | 3-tuple | What a screen file points at: its windows, its data functions, its widget names. |

## product\engine\channel.py
*Talks to the channel inside the DLL.*

| call | returns | does |
|---|---|---|
| `alive()` | bool | Is the link there, asked without speaking, for a caller waiting for the game to go or to |
| `close()` | nothing | - |
| `ask(command, timeout=60.0, errors_ok=False)` | value | Asks the channel one question and returns the answer as text. |
| `read(address, count)` | NoneType of value | Raw bytes, or None where the game holds nothing readable, any other refusal of the DLL |
| `read_known(address, count)` | value | `read` for an address the caller knows the game holds: unreadable there is a fault, and it |
| `readmany(addresses, count)` | value | Raw bytes per address, in as few questions as both limits allow; an address where the game |
| `field_for(addresses, offset, width=1)` | dict | One field of many objects, as a whole number, keyed by the object. |

## product\engine\click.py
*A click on a widget of the running game, and the questions it asks first.*

| call | returns | does |
|---|---|---|
| `window_classes()` | value | - |
| `on_screen(address, nodes, scales, classes, hover=False, point=None)` | value of NoneType | Why this widget cannot be clicked, or None when it can: its alpha up the chain, `hover` |
| `window_above(address, chain, nodes, point)` | value of NoneType | A drawn window later in the tree than this widget whose rectangle holds this point of it, or None. |
| `aim(address, nodes, scales)` | 2-tuple | The point a click or a hover on this widget goes to: the middle of the part of it in view, or of |
| `press(address, nodes, scales, classes, right=False)` | value of NoneType | Click a widget (`aim`), with the right button when `right`, only where it is really on screen: |

## product\engine\gamewindow.py
*The window of the game as Windows holds it: which one it is, and the drawing area inside it.*

| call | returns | does |
|---|---|---|
| `window_of(pid)` | 3-tuple | The largest visible window of that process, with its outer size. |
| `in_front(pid)` | value | Is a window of that process the foreground window, the only case in which the game takes a |
| `pointer(pid)` | 2-tuple | Where the real pointer stands in points of the game's drawing area, where the hover point |
| `client_size(hwnd)` | 2-tuple | The drawing area inside the window, without title bar and border. |
| `borders(hwnd)` | 2-tuple | Where the drawing area starts inside the window: title bar and border. |

## product\engine\geometry.py
*Where a widget of the tree lies on screen and how large it is drawn: the scales, the anchors of a*

| call | returns | does |
|---|---|---|
| `scales_for(addresses)` | value | Per widget (own scale, scale from above), the two side by side and read in one round. |
| `screen_pos(nodes, address, scales)` | 2-tuple | The place on screen: the own position plus that of every parent, each times the scale from |
| `scale_anchors()` | value | Per scaled container, by its own name or the nearest name above it, whether the centring |
| `screen_size(nodes, address, scales)` | 2-tuple | The size as it is drawn: the own size times the own scale times the scale from above. |
| `moves(kind)` | value | Does a widget of this class show a part of what it holds, the rest a scroll or a drag away: a |
| `frame(nodes, address, scales, classes)` | 4-tuple of NoneType | The box of the nearest scroll or zoom area with a size above a widget (`moves`), or None. |
| `is_clipped(nodes, address, scales, classes)` | bool of value | Is this widget scrolled out of view inside a list, not wholly in the box of the nearest scroll |
| `middle_clipped(nodes, address, scales, classes)` | bool of value | Does the middle of this widget lie outside the frame of its list, so that it has to be brought in? |
| `rect(nodes, address, scales)` | 2-tuple | Where a widget lies on screen and how large it is drawn. |
| `middle(box)` | 2-tuple | - |
| `overlap(one, other)` | 4-tuple | What two rectangles share, its width or height below zero where they lie apart. |
| `visible(nodes, address, scales)` | value | The part of a widget a player sees and a click reaches, inside the drawing area and the frame of |
| `visible_in_record(node, by_address, area)` | value | `visible` for a widget as a record holds it, all that a scroll or zoom area holds counting as that |
| `scroll_box(node, by_address)` | value of NoneType | The rectangle of the nearest scroll or zoom area above the widget, or None outside any: |

## product\engine\hotkeys.py
*The keys: which key the game binds a shortcut to, which shortcut a button carries, and how a*

| call | returns | does |
|---|---|---|
| `shortcut_file()` | value | Binding -> its keys as `game/gui/shortcuts.shortcuts` spells them, empty for a binding |
| `bound()` | value | The shortcut file, read once: it does not change while the game runs. |
| `use_place(place)` | nothing | Publish where a button keeps the name of its shortcut, as the derivation holds it, None |
| `names_at(buttons, place)` | dict | Button -> the string it holds at `place`, for those that hold one. |
| `names_for(addresses, classes)` | dict | Button -> the name of its shortcut, for the buttons among `addresses` that carry one the |
| `key_of(key)` | value | The virtual key for one key as the shortcut file or the map spells it, F1, c, 0, BACKSPACE, |
| `code(written_as)` | value | A key with what is held, `Ctrl+Down` or `alt+t`, as the hook reports it, or a KeyError for a |
| `pressed(name)` | value of NoneType | What the hook reports when the key of this shortcut is pressed, or None for a shortcut |
| `spelled(written_as)` | NoneType of value | A key as the shortcut file or `keys.txt` writes it, as a player reads it, `ctrl+2` as |
| `key_word(part)` | value | One key as the language file says it, `key_RETURN`, a digit of the numpad `key_KP_digit`, a |
| `keys(names)` | value | The keys a player presses for these shortcuts, each as it is said, `Ctrl+2`: those that |
| `either(found)` | value | Keys for the same thing, as they are said together: `B or Backspace`. |
| `said(names)` | value | The keys a player presses for these shortcuts, as they are said together; empty when none |
| `words(name)` | value | What a shortcut of the game does, by the name the game gives it, `tab_2` as tab 2, and a |

## product\engine\memory.py
*What the executable says about the game's classes, and the Windows calls that read its memory.*

| call | returns | does |
|---|---|---|
| `image_size()` | value | How far the exe reaches once it is loaded, from its own header (SizeOfImage), the end of where |
| `widget_vtables()` | dict | Vtable RVAs of every class descending from CPdxGuiWidget, taken from the exe. |
| `vtables_by_name(part)` | value | Vtable RVAs of classes whose RTTI name contains `part`, case sensitive. |
| `type_name_count()` | value | How many RTTI type names the exe contains. |

## product\engine\onscreen.py
*What of the widget tree is drawn: the state byte and alpha, the state of a switch, and the*

| call | returns | does |
|---|---|---|
| `window_size(pid)` | value | The drawing area of the game window, live from Windows, since `pdx_settings.txt` is only |
| `use_screen(pid)` | value | Publish the drawing area of this run, asked once, since it is fixed while the game runs. |
| `drawing_area()` | value | The drawing area published for this run, or a hard stop. |
| `use_fields(alpha, flag, scale)` | nothing | Publish the two visibility offsets and the scale offset for this build, as the derivation |
| `offset(which)` | value | The published offset of `alpha`, `flag` or `scale`, or a hard stop. |
| `use_switches(picture, button_frame, checked)` | nothing | Publish where a button keeps the frame it draws and a check button whether it is checked, as |
| `switches_for(addresses, classes)` | 2-tuple | (check button -> 0 or 1, button -> the frame it draws now), the frame read behind the |
| `flags_for(addresses)` | value | The state byte of many objects, a bit pattern of which only `HIDDEN` decides what is drawn. |
| `alphas_for(addresses)` | dict | The alpha of many objects, the way `flags_for` reads the state byte, leaving out one that |
| `shown(nodes, addresses)` | dict | Of `addresses`, the ones nothing hides, each with its own state byte: no `HIDDEN` on it or an |
| `drawn_one(nodes, candidates, name)` | value | Of several window objects carrying the same name, the one `shown` says is drawn, since |
| `shown_in_record(node, by_address, hover=False)` | bool | `shown` and `is_visible` together for a widget as a record holds it: nothing up the chain |
| `is_visible(nodes, address, hover=False)` | bool | Is nothing up the parent chain at alpha zero, the widget's own alpha not counting with |

## product\engine\pan.py
*Drags a zoom area, the dynasty tree, until a widget in it stands in view, as a player drags it with*

| call | returns | does |
|---|---|---|
| `stroke(frame, taken, goal, area)` | NoneType of 2-tuple | One drag, from a spot of the frame that no box in `taken` covers to a point of the drawing |
| `into_view(address, nodes, scales, classes)` | value | The tree after this widget was dragged into view, the same tree where it stands there |

## product\engine\scroll.py
*Turns the wheel over a scroll area, as a player does, so that what lies outside its frame comes in.*

| call | returns | does |
|---|---|---|
| `areas(nodes, address, classes)` | value | The scroll areas with a size above this widget, the nearest first. |
| `content(nodes, area)` | value | What the area scrolls, its first child. |
| `spot(area, nodes, scales, classes)` | 2-tuple of NoneType | A point in the frame of the area and in no scroll area inside it, which would take the wheel. |
| `turn(area, points, over, nodes)` | value | The tree after the area moved this many points towards its end, or towards its start when |
| `into_view(address, nodes, scales, classes)` | value | The tree after every scroll area around this widget was turned until its middle lies inside, |
| `changed(area, before, after, classes)` | value | Did the turn build, drop, fill again or lay elsewhere a widget in the area, so that what was |
| `spot_in(nodes, address, area, scales)` | 2-tuple | Where a widget stands, from the start of what this area scrolls when it lies in there, which no |

## product\engine\vtablemap.py
*Hands the vtables of the widget classes to the channel, where the game has loaded them.*

| call | returns | does |
|---|---|---|
| `module_base(number)` | value | Where ck3.exe is loaded, the base the vtable addresses from the exe are relative to. |
| `vtables()` | value | Vtable RVAs of the widget classes, from the exe as it is on disk right now. |
| `configure(number)` | 2-tuple | - |

## product\engine\widgettree.py
*The widget tree of the running game, as the channel walks it: every widget with its place, its*

| call | returns | does |
|---|---|---|
| `widgets(root)` | value | The whole tree with fields attached: address -> (vtable, x, y, width, height, parent, name, text). |
| `settled(root, pause, walks)` | 2-tuple | The widgets from `root` down once two walks `pause` seconds apart are the same in every field |
| `animation(moving)` | value | Did the last `ANIMATION` walks of `settled` each move exactly the same widgets? |
| `grafted(nodes, root, below)` | value | `nodes` with everything from `root` down replaced by `below`, a later walk from `root`. |
| `subtree(nodes, root)` | value | Every widget below this window, breadth first, with the depth and the sibling index kept. |
| `strip_markup(text)` | value | Strips the game's markup codes; those do not appear in the localization files. |
| `strings(addresses, field)` | value | The MSVC string each widget holds at `field`, line ends included, as the walk of the tree, |
| `class_map(pid, addresses)` | dict | Address -> class name through the vtable, from a dict {address: vtable}. |

## product\map\grid.py
*The map as a grid to walk freely, a cell a step: where the cell lies from the player, "2 west,*

| call | returns | does |
|---|---|---|
| `position(cell, origin, capital)` | value | Where a cell lies from the cell of the capital, or from where the grid opened for a player |

## product\map\placenames.py
*Which place a line names, from the game and its files and never from a guess: a link in the text*

| call | returns | does |
|---|---|---|
| `title_order(words)` | value | How the language of the game writes a title with its tier, from its own two templates, which |
| `links(raw)` | value | (kind, number, the words it is shown as) for every link in a raw text, the words running to |
| `tier_words(words)` | value | A word for a tier as the game shows it -> the first letters of the title keys of that tier: |

## product\map\places.py
*Where a place a line names lies on the map, said from the player's capital: direction, distance*

| call | returns | does |
|---|---|---|
| `position(shown, bearing, kilometres, days)` | value | Where a place lies from the capital: the direction (`mapdata.Map.bearing`), the straight |
| `tier(key, words)` | value | The word the game shows for the tier of a title, in its language: `kingdom` is Kingdom, |
| `titled(key, title, words)` | value | A title as the game names it, with its tier by the game's own template |
| `de_jure(above)` | value | The de jure titles above a title, nearest first, each as `titled` names it: "de jure in |
| `realm(realms, county)` | value | The realm that holds a county, "realm: the kingdom of England", or that it is not known |
| `neighbours(names)` | value | The land neighbours of a county by name, or that it has none. |

## product\map\tallies.py
*What a sighted player reads off the faith and the culture map: how many counties a faith, a rite*

| call | returns | does |
|---|---|---|
| `mentions(raw, source, words)` | value | Does this line name a faith, a rite or a culture by a link, or by the gui file filling it with |
| `holy_wars(faith, fought, faith_of)` | value | The holy wars rulers of this faith wage, which the ledger counts, and those waged against |

## product\model\anchor.py
*The anchor into the game model: from the exe to a database of the game state, without searching.*

| call | returns | does |
|---|---|---|
| `load_model()` | value | - |
| `store_model(model)` | nothing | - |
| `vtables(pid, name=CLASS)` | list | Every vtable address of the class carrying exactly this RTTI name. |
| `is_ref_database(address)` | bool of value | Does this address carry a believable TPdxRefDatabase, a table with counts that are not absurd, |
| `find_objects(pid, name=CLASS, valid=is_ref_database)` | value | Every believable object of this class, in the order memory gives them. |
| `derive_global(pid, name=CLASS, valid=is_ref_database)` | 2-tuple | The offset of the global variable pointing at one of those objects. |
| `object_of(pid, name=CLASS, valid=is_ref_database)` | value | The object, from the stored offset or else derived again. |
| `database(pid)` | value | The character database. |

## product\model\conversion.py
*Which counties councils are converting now: the court chaplain's conversion of a county to his*

| call | returns | does |
|---|---|---|
| `active(pid)` | list | Every conversion of faith or culture a council works now. |

## product\model\counties.py
*What the game holds per county now: its culture, its rite and so its faith, and its prosperity.*

| call | returns | does |
|---|---|---|
| `layout()` | value | Where the counties stand for this build of the game, or None when not derived for it. |
| `manager(pid, places)` | value | The county manager, a fixed distance from the faith database; it proves itself by its class. |
| `objects(pid, places)` | list | The address of every county object, from the manager's table. |
| `stored()` | value | - |
| `keyed(pid)` | dict | County object -> its county key and the record of its title, which stay while a game runs, |
| `read(keys)` | value | County key -> its rite, culture and prosperity, and who holds it, as the game holds them now. |
| `holy_faiths(pid)` | value | Holy site number -> the numbers of the faiths that hold it holy, from the holy site records. |
| `faiths_of_rites(pid)` | dict | Rite number -> the number of its faith, from the rite records. |

## product\model\numberdb.py
*The databases that number cultures, faiths, religions, rites, traits, titles and holy sites: their*

| call | returns | does |
|---|---|---|
| `key_test(known)` | value | What a key of this database may look like: the characters the files use for it, plus digits |
| `on_disk(kind)` | value of set | Every key of this database as the files give it, mods merged in the engine's own order, the |
| `array_at(head, at)` | NoneType of 2-tuple | (address, count) of the pointer array sitting at this offset, or None. |
| `members(found, how_many=8)` | NoneType of value | The first few entries of that array, or None when they are not pointers at all. |
| `database_object(pid, kind)` | 2-tuple | The address of the object of this database, and its shape. |
| `stored(kind)` | NoneType of value | The layout of this database stored for this build, or None. |

## product\model\numbering.py
*Which number means which culture, faith, religion, rite, trait, title or holy site, read from the*

| call | returns | does |
|---|---|---|
| `layout_of(pid, kind)` | value | The layout of a database for this build, derived first where it is not stored yet. |
| `rows(pid, kind)` | dict | Number -> the address of its record, in a block database whose layout is known: the record |
| `records_and_objects(pid, kind)` | dict | Number -> (its record, the object the record points at), in a database of the indirect |
| `live(pid, cls, stride, own)` | dict | Slot -> its record, for every record in every block that carries its own slot number, in a |
| `keys_behind(chunks, at, key)` | dict | Number -> the key of the object the pointer at `at` of its record leads to, read at `key` |
| `keys(pid, kind)` | dict | Number -> key from the running game, the files proving the reading and never making it, the |
| `key(pid, kind, number)` | NoneType of value | The key of one number of a block or an indirect database, read alone in a few reads, or None |

## product\model\numberlayout.py
*Derives where the key sits in a record of a numbering database, proven by the keys the files carry,*

| call | returns | does |
|---|---|---|
| `derive_layout(pid, kind)` | value | Where the key sits in a record of this database, kept under the key of this exe. |

## product\model\records.py
*The game's databases as the product reads them: a record by its handle, a name, a character, the*

| call | returns | does |
|---|---|---|
| `value_of(chunk, offset, form)` | value | - |
| `stored()` | value | - |
| `block_table(address)` | 2-tuple | Where each block of a database starts, and how many of its slots are filled. |
| `records_for(pid, handles)` | 2-tuple | The bytes of each character's record, keyed by handle, with the wrong ones left out. |
| `string_at(chunk, offset)` | NoneType of value | An MSVC string laid out in place: characters, then length, then capacity. |
| `long_string_at(chunk, offset)` | NoneType of 2-tuple | (address, length) of a string too long to sit in the record, or None. |
| `names_of(records, offset)` | value | The name of every record, following the pointer for the long ones, one bulk read per length. |
| `fields_of(pid, handles)` | dict | The fields that stand in the record itself - culture, rite, house - of many characters at |
| `character(pid, handle)` | value | Every field of one character: the scalars from the record, the rest through the pointers. |
| `player(pid)` | 2-tuple | The handle of the character being played, and the name that goes with it. |

## product\model\wars.py
*The holy wars being fought now: who attacks, who defends, and the name the game gives each.*

| call | returns | does |
|---|---|---|
| `holy(pid)` | list | Every holy war fought now, great or not. |

## product\reader\hud.py
*What the game keeps on the HUD beside its windows: the clock at the bottom, the icons in the top bar.*

| call | returns | does |
|---|---|---|
| `clock(nodes)` | value | The icons of the clock at the bottom, or None out of a play: the main menu has no HUD. |
| `running(nodes)` | value | Is the clock running, by the pause icon, the first child of `CLOCK`, drawn only while it |
| `stopped_by_hand(nodes)` | value | Is the clock stopped the way a space stops it, by the icon drawn while it stands by hand, the |
| `icons_in(nodes, row)` | list | Every `action_icon` drawn in one row of the top bar, left to right: `REQUESTS` for the |
| `inside(nodes, address)` | value | Does the bar show a part of this icon, where a click reaches it (`geometry.visible`)? |

## product\reader\notices.py
*What arrives while nobody presses a key, and where it shows: the reader asks this every round.*

| call | returns | does |
|---|---|---|
| `toast(pid, containers, above)` | value of NoneType | The toast showing now, or None when none is, a bare number left out of its texts. |

## product\reader\reader.py
*The reader: one unit per keystroke, its keys taken from the game in the game's own window*

| call | returns | does |
|---|---|---|
| `keys_waiting(answer)` | list | - |
| `loop(reader)` | nothing | Reads the keys the hook reported, every key the game receives: the reader's are acted on, one |
| `give_back()` | nothing | The game gets every key back, before anything is said about why. |
| `main()` | nothing | python -m product.reader <pid> [--echo] [--mute] |

## product\reader\readerbase.py
*Where the reader stands and what it reads: the window on top or the one picked, its lines,*

| call | returns | does |
|---|---|---|
| `gui_tables()` | value | The templates of every gui file, once, with the localisation, the styles and icons of a text and |

## product\reader\readerkeys.py
*The keys of the reader from `keys.txt`, by their code as the hook reports them, and what*

| call | returns | does |
|---|---|---|
| `codes_of(action, step=None)` | value | The key codes bound to one action of the reader, in the order of the file. |
| `does(key)` | value | What a key of the reader does, in a sentence of the language file: its key there is the |

## product\reader\screenkeys.py
*The keys of the main screen: its drawn buttons with a shortcut, and the keys a window on top*

| call | returns | does |
|---|---|---|
| `screen_buttons(game, nodes)` | value | Button -> its shortcut, for the buttons of the main screen, those that hang in no named |
| `main_screen_keys(game, tables)` | 2-tuple | The keys of the game on the bare screen: every drawn button of the main screen with a |
| `shared_keys(mine, screen)` | value | The keys a button of the window on top shares with a drawn button of the main screen, each |

## product\reading\alignment.py
*Lines up the children a gui file declares with the children the game built, on class and order*

| call | returns | does |
|---|---|---|
| `widget_children(node, root)` | value | The children of a node that can reach the live tree in file order, leaving out the tooltips |
| `item_templates(node, root)` | value | Which of `widget_children(node)` a data model repeats: the widgets written inside an `item` |
| `restacks(node)` | value | Does this widget put itself on top of its siblings when one of its states runs? |
| `align_children(disk, live, root, items=frozenset())` | value | The children of one widget aligned in file order, or with a widget that calls |
| `align_row(disk, live, root, items=frozenset())` | 2-tuple | Two rows of children laid against each other on class and order alone, with what it cost: |

## product\reading\buttons.py
*Buttons: their shortcuts, whether one is down, and what the game draws over one.*

| call | returns | does |
|---|---|---|
| `marks(record, by_address, source_of, area)` | value | Button -> what the game draws over the whole of it while a condition holds, in words: a |
| `onclicks(source)` | value | What the gui file has a click on this widget call, each call with its spaces evened out. |
| `switched(source)` | value | What a click on this widget switches, in the game's own name for it, when every `onclick` |
| `lender(button, by_address, by_parent, source_of)` | NoneType of value | The button whose shortcut this one answers to while it holds none itself: a drawn button |
| `shortcuts(button, by_address, by_parent, source_of)` | list of value | The shortcuts of a button by name: the one the game holds in it or in a button beside it |
| `own_keys(record, area)` | value | Shortcut -> the first button that holds it, for the drawn buttons of this window that the |
| `keyed_buttons(window, tables, record, area)` | value | Every shortcut a drawn button of this window answers to, in the order of the window, |
| `is_down(node, by_address, by_parent, source_of)` | value | Does this text stand on a button that is down: the tab that is open, a part that is unfolded? |
| `button_down(button, by_address, by_parent, source_of)` | bool of value | Is this button down as its gui file means it with `down`: where the file names a down frame |

## product\reading\conditions.py
*What a condition of the gui files comes to in a window, by the widgets the game shows or hides*

| call | returns | does |
|---|---|---|
| `holds(condition, witnessed)` | value of NoneType | Does this condition hold in the window, by what `witnessed` says of its parts joined with And, |
| `witnessed(tree, source_of, by_address)` | value | Each condition the window shows the value of: the `visible` of a widget under a drawn parent, |

## product\reading\controls.py
*Controls: the slider or dropdown a text is the value of, and the entries of an open dropdown.*

| call | returns | does |
|---|---|---|
| `control(node, by_address, by_parent)` | dict of NoneType of value | The control a text is the value of: the slider beside it under the same parent, or the |
| `both(first, second)` | value | The controls of two values on one line as one: left and right step the dropdown or slider, and |
| `entries(record, dropdown)` | list | (text, the button to click) for every entry an open dropdown draws, top to bottom; a shut |

## product\reading\descent.py
*Who descends from whom: the dynasty tree, a list of children whose items hold that list again,*

| call | returns | does |
|---|---|---|
| `kin(tree, record, by_address, source_of)` | dict | Per person drawn in such a tree, by the address of their item, whose child they are and how |
| `state_of(node, text, stands_in)` | NoneType of value | What a picture beside a person says of them without its tooltip, dead or You: the sentence its |
| `portraits(record, kin, by_address, source_of)` | value | Per person the drawn button that opens them, the one that takes a click on a character. |
| `person_of(address, people, by_address)` | value of NoneType | The item of the person this widget belongs to, the nearest at or above it, or None. |

## product\reading\filetips.py
*Tooltips as the gui files write them: the explanation of a line, and the words for a picture*

| call | returns | does |
|---|---|---|
| `explanation(address, by_address, source_of, localization)` | value of NoneType | The tooltip the gui files predict for a line: the nearest one up the chain, when its |
| `tooltip_of(node, source_of, localization)` | 2-tuple | (does the gui file hang a tooltip on this very widget, its sentence when that is whole). |
| `shows_tip(source, witnessed)` | bool of value | Does the gui file hang a tooltip on this widget that the window does not show to be off |
| `names_number(node, by_address, source_of, witnessed)` | bool | Is this bare number one the game's tooltip may name: does a tooltip hang on it or on a holder |
| `at_times(node, button, by_address, source_of)` | bool | Does a `visible` condition hang on this widget or on one between it and its button: is it a |
| `stands_for_nobody(source)` | value | Does the game draw this widget only where there is no character to show? |
| `tip_words(node, by_address, source_of, texted, tipped, words, witnessed)` | NoneType of 2-tuple | (the words for a drawn widget that shows no text but carries a tooltip of its own, the |

## product\reading\icons.py
*The word for an icon the game draws in a text, as the game itself gives it.*

| call | returns | does |
|---|---|---|
| `link_around(raw, at)` | value | The key of the innermost concept link that is open at this place of a text. |
| `concept_name(concept, words)` | value | The name the localisation gives a concept, as a player reads it; '' for none. |
| `own_concept(name)` | value | The concept an icon is the icon of, by the files: named as the icon less `_icon`, with an |
| `near(said, before, after)` | value | Does the text say this word already, among the last three words before the icon or the |
| `spoken(raw, words)` | value | A text as it is said: every icon its word (`word`), then the markup taken off. |
| `written(sentence, words)` | value | A sentence of the localisation files as it is said: an icon written `@name!` is the code the |
| `word(name, link, before, after, words)` | value | The word for one icon between these texts: a state `icons.txt` names, the concept of the |

## product\reading\labels.py
*Words for a value: a data function of the game as the concept or the words a player hears.*

| call | returns | does |
|---|---|---|
| `words_of(word)` | value | A name in the game's spelling as words, a run of capitals kept: GetSoldierCount -> soldier |
| `keys_taken(call, head)` | list of value | The quoted keys a call takes inside its own brackets, not those of a call nested in them, |
| `name_of(model)` | value | A data function as words for the player, GetOptions -> options: its own words |
| `own_name(model)` | 2-tuple | (a data function as words of its own, None where those are only a generic name such as |
| `label_of(model)` | value | What names a value or a list: the concept of the game that the words of its data function |
| `names_itself(model)` | value | Does a concept of the game name this data function by its own words, Prowess for |
| `concept_of(model)` | value | The concept of the game that the words of a data function name, in the language of the game, |
| `words_table()` | value | The localisation, which `gamewords.localization` reads once a run. |

## product\reading\livewindow.py
*A window of the running game as a record: the game as a reader holds it, and the widgets of*

| call | returns | does |
|---|---|---|
| `widget_record(nodes, address, depth, index, scales, classes, flags, alphas, switches, shortcuts)` | dict | One widget with the fields a reader takes of it (`recorded.Harvested`), text only from a text box |
| `widget_records(nodes, family, scales, classes)` | list | Every widget of a window's family (`widgettree.subtree`) as a record holds it, its state byte, |
| `window_tree(game, nodes, address)` | 3-tuple | The widgets of the window at `address` as the reader takes them, for the reader and the harvest |
| `keep_line_ends(tree, field)` | nothing | Gives every text longer than a label its own line ends, which the walk of the tree gives as spaces. |
| `record(game, window, address=None, nodes=None)` | 4-tuple | The widgets of the window that is drawn right now, in the shape the pairing reads them. |

## product\reading\pairing.py
*Pairs the widget tree on disk with the widget tree the game built, window by window, with the*

| call | returns | does |
|---|---|---|
| `live_tree(record)` | 2-tuple | The harvest is a flat list with an address and a parent address; this is it as a tree. |
| `pairs(window, table, local, known, root, record=None, disk_tree=None)` | value | Every live widget of one window with its source on disk, or None, and the data context it |
| `insertion_folders()` | value | Container -> the folder whose widgets the engine puts into it under their file's name: the |

## product\reading\reading.py
*The reading rule: the units of a window as the lines a player hears, a list said once with*

| call | returns | does |
|---|---|---|
| `spoken(unit)` | value | One unit as it is said: its state and marks first, a bare number with the label of its data |
| `named(unit)` | value | The text of a unit, a bare number with the label of its data function in front. |
| `together(found, state=None)` | value | Units said in one line, a state they share with the one before, `state` at first, said once: |
| `labelled(found)` | value | The value of a control and the nearest text on its line, its label, as one unit, label |
| `joined(found)` | value | A bare number and the text beside it under the same parent as one unit, label first: |
| `titled(found)` | value | The units with the title of the window in front (`units.TITLE`), moved only now, with the number |
| `sentences(found, window)` | value | The units as the lines a player hears: a list said once with its count, a list inside a |
| `stops(lines, record)` | value | Where each group of lines starts, the lines a jump lands on: a group is the largest container |

## product\reading\rightclick.py
*Where a right click on a line goes.*

| call | returns | does |
|---|---|---|
| `right_targets(record, by_address, source_of, area, addresses, words)` | value | Widget -> the widget a right click on it goes to: up from it, the first holder with a |

## product\reading\screenrules.py
*What a screen file adds on top of the reading rule: the lines it puts first, and the lists*

| call | returns | does |
|---|---|---|
| `screen_rules()` | value | Per window, the lines a screen file puts first (`order`), collecting on the way the list by |
| `closes(model)` | value | Does a list filled from this data function say its end: one a screen file closes, or a |
| `in_order(window, found)` | list | The units with what a screen file names first, first: a whole list by its data function, or the |

## product\reading\textplace.py
*Where a link of a text stands on screen: the text laid out word by word as the game draws it.*

| call | returns | does |
|---|---|---|
| `box_of(source)` | value | The text box a gui file describes, a margin of one side over the one for both. |
| `links(text)` | value | Every link of a text as memory holds it, in the order it names them. |
| `places(text, box, rect, scale)` | value | Per link of a text (`links`), by its number, where its pieces stand that hold no link inside |
| `aim(pieces)` | 2-tuple | The point to rest on for a link: the middle of its widest piece. |
| `under(placed, x, y)` | value | The link this point lies on, or None. |

## product\reading\ticks.py
*What the red cross and the green tick of the game say where no text does: a choice that cannot be*

| call | returns | does |
|---|---|---|
| `crossed(record, by_address, source_of, area)` | value | The buttons and pictures the game draws its red cross on while a condition holds, though they |
| `requirements(record, by_address, source_of, area)` | value | Text -> "met:" or "not met:" for a text its gui file sets alone beside a tick and a cross, of |

## product\reading\tooltip.py
*The tooltip the game itself shows, asked by moving the game's hover point and read from its root.*

| call | returns | does |
|---|---|---|
| `title(tip)` | value | What names a tooltip: its first line that is not a bare number, which names nothing. |
| `naming(tip, value, named=False)` | value of NoneType | What the game's tooltip on a bare number says it with: its title where that names the number, |
| `names(heading, value)` | value | Does this title name the number itself, its digits standing in it as a number of their own: |
| `root(game)` | value | - |
| `holds(box, x, y)` | value | - |
| `drawn_boxes(game)` | list | Where every tooltip that is drawn now stands, one under another for a tooltip in a tooltip. |
| `spot_away(boxes, x, y, area)` | value | The point to take the hover point to so that these tooltips go: of the middles of the four |
| `cleared(game, x, y)` | bool | Is (x, y) free of tooltips, the hover point taken away first where one lies over it, since a |
| `screen_order(rects)` | list | Boxes, each as x, y, width, height, in the order the screen shows them: rows of boxes whose |
| `texts(game, top)` | value | The tooltip that is drawn now, line by line as the screen shows it; empty when none is. |
| `at(game, x, y)` | value | Move the hover point to (x, y) of the drawing area, give back the tooltip once its texts |

## product\reading\topwindow.py
*Which windows the running game shows, the one on top first, and that window as its lines.*

| call | returns | does |
|---|---|---|
| `owner(nodes, address, window_classes)` | value | The named window a drawn window is read as: itself, or the nearest named window above it, |
| `stack(pid, game, nodes)` | value | Every window a player sees now as (address, name), the one on top first (`seen`), a nameless |
| `blocks(nodes, parts, window_classes)` | value | The widgets of the named blocks of the gui files (`guimap.parts`) that hang in no named |
| `screens(pid, game, nodes, parts)` | value | The blocks a player sees (`blocks`), as (address, name), the one on top first (`seen`): out of |
| `seen(pid, nodes, candidates, named_as)` | list | Of `candidates`, those a player sees, as (address, name) of what `named_as` reads each as, the |
| `live(pid, window=None, game=None, tables=None, nodes=None, here=None)` | 4-tuple | The window on top in the running game, or the one named, as its lines, with the record and |

## product\reading\unbuilt.py
*The rows of a fixed grid the game has not built: it builds a row only once it comes into view, while*

| call | returns | does |
|---|---|---|
| `order(record)` | value | Per widget its place in drawing order, depth first. |
| `gaps(record, places)` | value | Every such stretch in a drawn grid inside a scroll area, in drawing order. |
| `pitch(rows, height, by_parent)` | value | How far apart the rows of a grid of this height stand, and of a single row how high it or the |
| `totals(record)` | value | Per fixed grid whose rows are not all built, how many items it has: its height by the pitch of |

## product\reading\units.py
*The units of a window: every text a player has on it, in the order the game draws, with what*

| call | returns | does |
|---|---|---|
| `units(window, tables, record, area)` | value | Every unit this window says, in reading order, on the drawing area the record was taken on, a |

## product\reading\widgets.py
*The widgets of a window beside their source in the gui files, and which of them a player has.*

| call | returns | does |
|---|---|---|
| `models(node, chain=(), out=None)` | value | Per widget on disk, the data models of the repeated containers above it, outermost first, |
| `live_order(by_parent, top, source_of)` | value | The live widgets depth first in child order, the order the game draws them in, but the items |
| `fills(source, words)` | NoneType of value | The data function the gui file puts in this widget, itself or through the localisation key |
| `appears(source)` | value | Does the gui file raise this widget's alpha when the mouse enters it, so that it is there |
| `on_screen(node, by_address, area, hover=False)` | bool of value | Is this widget there for a player: in view by itself or by its scroll area |
| `expansion(window, table, local, known)` | value | The window as the gui files describe it, expanded once and then kept, since the files do |
| `rows_of(node, by_address, source_of)` | value | The row this unit stands in per list around it, outermost first, as live addresses, a list |
| `holding_text(record, by_address)` | value | Every widget that holds text, itself or below it. |
| `sources(window, tables, record)` | 2-tuple | (per widget on disk the lists around it, per live widget of the record its source on disk): |
| `button_of(node, by_address)` | value of NoneType | The button a widget stands on: itself, or the nearest button at most `BUTTON_ABOVE` layouts |
| `around(button, by_address)` | value | Where a widget that belongs to a button hangs: under the button itself, under its parent, |
| `state_word(state, crossed=False)` | value | `unavailable` in front of a line whose button the game has switched off, 0x02 in the |

## product\voice\speech.py
*Thin seam to NVDA: everything a player hears passes through `output`, and a fault through*

| call | returns | does |
|---|---|---|
| `aloud()` | nothing | Let what is said reach NVDA: for the reader and a tool asked to speak, and nothing else. |
| `client()` | value | - |
| `nvda_running()` | value | - |
| `silence()` | nothing | - |
| `output(text, mode=REPLACE, braille=None)` | nothing | Speak, and write to the braille display in the same breath. |
| `failure(where, what, remedy)` | value | The exit for a failure: one sentence carrying where, what, and what to do now. |

## product\voice\terminal.py
*What the reader or a script prints, readable whatever the game holds.*

| call | returns | does |
|---|---|---|
| `utf8()` | nothing | UTF-8 out, an unprintable character replaced rather than fatal, and a line at a time. |

## product\voice\wording.py
*The reader's own sentences, in the language the game shows.*

| call | returns | does |
|---|---|---|
| `path(language)` | value | - |
| `read(language)` | value | Key -> sentence, from the reader's file for one language. |
| `table()` | 2-tuple | (the language, key -> sentence): the reader's file for the language of the game, or the |
| `fill(sentence, values)` | value | A sentence with its values in place, `$name$` and the game's `$name|U$`, stopping at a value |
| `form(sentences, language, key, count)` | value | The sentence for a key: the key itself, or for a count its form for that number. |
| `say(key, count=None, **values)` | value | The sentence for a key in the language of the game, its values in place; `count` picks |
| `has(key)` | value | Does the file hold a sentence for this key: for the keys the game names, such as the words |
| `decimal(number, places)` | value | A number with a fraction, written with the decimal point of the language. |

## tools\boxreader.py
*Reads one known box on the NPU, for many boxes of a tree in a row, with the model of `ocr.py`*

| call | returns | does |
|---|---|---|
| `warm_up()` | nothing | Compiling costs a few seconds; after that it sits in the model cache. |
| `read_box_conf(screenshot, x, y, width, height)` | 2-tuple | Returns (text, confidence) of one box. |

## tools\check.py
*Recomputes the checkable numbers of the documents and reports what drifted, after the checks of*

| call | returns | does |
|---|---|---|
| `quoted_numbers(claims, measured)` | 3-tuple | Claims a document repeats, checked against the file that repeats them, a quoting file |
| `raised(claims)` | list | The counters that may only fall and stand higher than in the last commit of `reports\claims.json`. |
| `stale_reports()` | list of value | A report drawn from the harvest that describes another harvest than the one on disk: the |
| `main(all_of_them)` | int of value | The checks that need nothing but this repository first, then the claims, which stop at the |

## tools\codechecks.py
*The checks of the code: which files are code and which the repository holds, what loading a*

| call | returns | does |
|---|---|---|
| `ignored(relative)` | value | Does `.gitignore` exclude this path, as `git init` asks it, the file read once? |
| `repo_files()` | value | Counts what a `git init` would take into the repo: everything .gitignore does not exclude. |
| `code_files()` | list | Every file of code the repository holds: the Python of the product, the tools and the tests, and the C++ of the DLL. |
| `long_files()` | value | How many files of code are longer than `LONGEST` lines. |
| `long_docstrings()` | value | How many docstrings of the Python code have a first paragraph of more than one sentence. |
| `python_in(*folders)` | value | Every Python file under these folders of the project. |
| `scripts()` | value | Every Python file of the product, the tools and the tests. |
| `loading_work(files)` | value | Every statement at the top level of these files that does work as the file is loaded, where |

## tools\docchecks.py
*The checks of the documents: every path and channel command they name exists, every script*

| call | returns | does |
|---|---|---|
| `channel_commands()` | value | Every command the DLL accepts, read out of its dispatch chain. |
| `channel_names()` | 2-tuple | Command names the documents claim, checked against the DLL both ways: a backticked phrase of |
| `document_paths()` | 2-tuple | Every project path a document names, checked against the disk, a bare name with an |
| `script_runs()` | 2-tuple | How the documents and the scripts say to start a script, checked against the packages: a |
| `changelog_size()` | value | Entries of CHANGELOG.md that are too long, lines that are no entry, and days with too many. |

## tools\gamemeasures.py
*The measures of the claims about the game: its executable, gui files, databases, map and*

| call | returns | does |
|---|---|---|
| `type_names_in_exe()` | value | - |
| `widget_vtables()` | value | - |
| `gui_merged(with_mods)` | value | Gui files as the engine sees them: the three layers merged, mods on top. |
| `gui_templates(scope)` | value | Templates in the merged set, `global` for `type` and `template`, else `local_type` and |
| `gui_windows()` | value | - |
| `gui_dlc(what)` | value | How the gui set gates content behind an expansion, over the merged files: `checks`, or the |
| `database_entries(kind, what)` | value | Entries of one of the game's databases as the engine merges them, `keys`, or those |
| `cultures_numbered(save)` | value | Cultures whose number in this save is their place in the file order, for a save named |
| `unseen_texts(what)` | value | Texts in the harvest that are in the tree but not on the screen: `texts` the text boxes with |
| `mod_windows(part)` | value | Windows in the map whose gui file is not part of the game itself, which has to stay zero. |
| `map_layer(what)` | value | A count of the static map layer, recomputed from the game files, all held after the first call. |
| `shortcuts(what)` | value | How many key bindings the game defines, by kind: all, named, unbound, plain, or with a |
| `shortcut_words(what)` | value | How far a shortcut can be given a meaning from disk: the bindings a widget declares, those a |

## tools\measures.py
*The measures of the claims that need nothing but this disk: sizes, lines, files, JSON and the harvest.*

| call | returns | does |
|---|---|---|
| `expanded(part)` | value | Placeholders instead of absolute paths, so a claim is not tied to one machine, `<workshop>` |
| `bytes_of(part)` | value | - |
| `lines_of(part)` | value | - |
| `files_in(part, pattern)` | value | - |
| `json_field(part, *keys)` | value | - |
| `json_keys(part, *skip)` | value | - |
| `harvest_total(part, field)` | value | A number summed over the harvest records: the windows opened, or a field such as `boxes` |

## tools\never_silent.py
*The proof behind the beta gate: a failure speaks instead of falling silent.*

| call | returns | does |
|---|---|---|
| `field_moved(pid, fields)` | nothing | Move an offset in a copy of the derivation and let the ordinary start path trip over it. |
| `main()` | nothing | The field step needs a game with the channel inside it, and a save loaded. |

## tools\ocr.py
*Reads the text on screen, with positions attached.*

| call | returns | does |
|---|---|---|
| `read_image(screenshot)` | list of value | Returns a list of (x, y, width, height, text) in the points of this image. |
| `read_screen()` | value | Returns a list of (x, y, width, height, text) in screen points. |

## tools\restore_launcher.py
*Restores launcher-settings.json to the original from before the injector.*

| call | returns | does |
|---|---|---|
| `main()` | nothing | - |

## tools\showpaths.py
*Prints where the project found the game, its documents, the saves and its own folders.*

| call | returns | does |
|---|---|---|
| `main()` | nothing | - |

## tools\toolindex.py
*Writes reports\toolindex.md: every call a script needs, read from the source.*

| call | returns | does |
|---|---|---|
| `first_line(text)` | value | The first line of a docstring, which `ast.get_docstring` has already cleaned. |
| `signature(node)` | value | - |
| `return_shape(node)` | str of value | The shape of what comes out, because that is what the mistakes were about. |
| `files()` | iterator | - |
| `main()` | nothing | - |

## tools\windowgrab.py
*Grabs an image of the game window without it having to be in the foreground.*

| call | returns | does |
|---|---|---|
| `grab(pid)` | 3-tuple | Returns (image, width, height) of the game window's drawing area. |

## tools\ck3\answerkey.py
*The answer key: what a save says about every landed character, and which fields disagree with*

| call | returns | does |
|---|---|---|
| `to_fixed(text)` | value | A decimal from the save as the whole number the game keeps, the point moved five places |
| `forms(text)` | value | Every byte form, of six, this value could be kept in, named so that a negative result says |
| `answer_key(save_path)` | value | What the save says about every landed character, as text, since the byte form is decided |

## tools\ck3\ask.py
*Asks the channel in the running game one command and prints its answer.*

| call | returns | does |
|---|---|---|
| `main()` | nothing | - |

## tools\ck3\buttonpress.py
*Pressing in the running game: the widgets that reach a goal, the press itself, and the state*

| call | returns | does |
|---|---|---|
| `spots_for_goal(game, window, goal, tables)` | 6-tuple | Every widget of an open window that the files say reaches `goal`, found by aligning the gui |
| `reachable_spots(game, window, goal, tables, showing=None)` | 3-tuple | In `window`, open: every widget that reaches `goal`, those a click can reach with their |
| `press_spot(game, goal, spot, point)` | value of NoneType | Presses one widget `reachable_spots` gave, a named one at its middle through `click.press`, a |
| `press_toward(game, window, goal, tables, showing=None)` | 3-tuple of value | In `window`, open, presses the first widget that reaches `goal` and a click can reach, the |
| `trigger_spots(row, named, nodes)` | value of list | Where the click for this row could land: the widget itself, or for a trigger named one |
| `back_to(game, target)` | value | Shuts whatever opened until `target` is drawn again, with Escape only while more than it is drawn. |
| `subtree_of(nodes, window)` | value | The addresses under the drawn window object of that name; a name with no object is a fault, |
| `try_button(game, row, address, nodes, scales, classes, floor, date, number, total, where, fallback=None)` | str of value | Presses one button, records what opened, and puts the state back, a fall back to `fallback` |

## tools\ck3\calibrate.py
*Calibration: does what we read out of the game match what the save says, each source apart, so*

| call | returns | does |
|---|---|---|
| `text_boxes(nodes)` | list | The addresses of the text boxes, found through the vtable whose texts stand in the |
| `test_ocr(pid, nodes, addresses)` | 4-tuple | Reads every text box on screen and puts it beside the widget text, counting a box only where |
| `compare(pid, save_path, count=400)` | 5-tuple | Every derived field of many characters laid beside the save, with per field how often memory |
| `main(pid, count=400, *, save=None)` | nothing | - |

## tools\ck3\chaingoals.py
*What brings a window up from inside another, read off the gui files: its goal, and the calls*

| call | returns | does |
|---|---|---|
| `goal_of(target, tables)` | value | What has to happen before `target` is drawn, read from its last `visible` line: a variable, a |
| `bare(expression)` | value | An expression without its whitespace, so that two spellings of one condition compare equal. |
| `down_states(down)` | set of value | The states a button's `down` declares: the condition itself, and each term of an `Or`. |
| `toggles(node, goal, context)` | value | Is this widget the button whose `down` is the state the goal waits on, inside the data context |
| `reaches(value, goal)` | value of bool | Does this onclick reach the goal: a call by hand, a call that opens on the state's object, a |
| `opens_state(call, state)` | bool | Does `call` open what `state` asks about: the same object, a verb that opens, and a word after |
| `names_window(call, window)` | value of NoneType | The piece of `call` that opens on an object and names `window` by its words, every word of |
| `fires_for(source, goal, context)` | 2-tuple | Every call this block fires, split into those that reach `goal` and the rest, a click and a |
| `unhiding(source, goal, tables)` | list | The states that show a hidden trigger: every `visible` condition above a block of `source` that |
| `chain_routes(start, tables)` | value | Which windows can be reached by acting inside a window a player can already open, disk |

## tools\ck3\chainstep.py
*The chain round: a window reached by pressing inside another that opens along a player route,*

| call | returns | does |
|---|---|---|
| `came_up(game, before, looks)` | 2-tuple | The tree and the windows drawn beyond `before`, asked once a second until one is there, |
| `chain_press(game, source, goal, tables, showing=None)` | 4-tuple | In `source`, standing open, presses what reaches `goal`, a hidden trigger shown first by its |
| `window_shows(game, nodes, names, text)` | bool | Does one of the drawn windows called `names` show `text` in a widget nothing hides, case |
| `player_chains(names, direct, tables)` | value | Window -> the chain route that opens it, for each of `names` no key or click opens, as |
| `open_along(game, name, direct, chained, baseline, tables)` | value of 2-tuple | Opens `name` along a player route, its key or click or the chain from a window that opens |
| `chain_step(game, route, source, direct, chained, windows, baseline, header, tables)` | 2-tuple | One chain route from one of its sources: opens the source, presses what reaches the goal, |
| `chain_round(game, pid, windows, wanted, baseline, header, player, player_name)` | nothing | Every chain route the files offer from a window this round can open itself, as deep as the |

## tools\ck3\characters.py
*Reads the character database of the running game, and characters from it, the player by default.*

| call | returns | does |
|---|---|---|
| `main()` | nothing | - |

## tools\ck3\clickmap.py
*Where a click lands in a recorded window: the buttons that take one, in draw order, and their rows.*

| call | returns | does |
|---|---|---|
| `draw_order(record)` | value | Address -> its path of sibling numbers from the window down, the drawing order, by which a |
| `clickable_map(record, acting)` | value | The buttons of a window that take a click, drawn and with an onclick of their own, each with |
| `lands_on(buttons, point)` | value | Which widget handles a click at this point: of the buttons that take one there, the one drawn last. |
| `reachable_point(buttons, widget_address, rect)` | value of NoneType | The point on this widget nearest its middle that a click reaches, inside the drawing area, |
| `shows(record, address, text)` | value | Does the widget at `address`, or one below it, show `text`, case and markup aside? |
| `below(record, address)` | value | The widget at `address` and every widget under it. |
| `grouped(record, address, group, candidates)` | value of bool | Is the widget at `address` the only one of `candidates` in the nearest group above it that shows |

## tools\ck3\clock.py
*Let the clock run, and record what the game shows of its own accord.*

| call | returns | does |
|---|---|---|
| `set_clock(game, on, baseline=None)` | nothing | Start the clock, or stop it by hand, proven on the bar at the bottom, a space given three |
| `at_war(nodes)` | value | Is the player at war, by the button that raises all armies, drawn while they are and have |
| `request_icons(game, nodes)` | list | The icons of the requests that a click could reach, leaving one that is still growing in for |
| `map_spot(game, nodes, window)` | NoneType of value | Where a click on the map opens `window` (`ON_MAP`): the middle of the first button below its |
| `middle(nodes, address)` | 2-tuple | - |
| `click_request(game, right=False)` | 2-tuple | Click the first request icon, asked anew, or with `right` take it away, until a window came |
| `option(game, window, tables)` | 2-tuple of NoneType | The first answer in `window` that a click reaches and the game has not switched off, or None |
| `answer(game, baseline, tables)` | nothing | Answer every window beyond the bare screen, and shut what an answer leaves standing. |
| `main()` | nothing | - |

## tools\ck3\compare.py
*After a patch: the harvest of the last version beside that of this one, a sentence per window.*

| call | returns | does |
|---|---|---|
| `names(record)` | set | Every distinct name a widget of this window carries. |
| `verdict(old, new)` | 2-tuple | (kind, sentence) for one window: `waiting` while no record of another build stands beside |
| `set_aside(folder, windows)` | nothing | Move the record and the capture of each window from the harvest into `folder`. |
| `put_back(folder, windows)` | nothing | Move the record and the capture of each window from `folder` back into the harvest. |
| `compared(folder)` | value | Window -> (kind, sentence), for every record of `folder` that came from a player route. |
| `commands(old, mapped)` | value of list of NoneType | The arguments that open this record's window again along its own route, after |
| `again(folder, pid, wanted)` | nothing | Set aside and open again every record of an older build that the player loaded now made. |
| `mentions(line, name)` | value | Does this line of a round name this window or view, and not one whose name ends in it? |
| `chain_rounds(chains, one_round)` | value | Every line the chain rounds said: what a round did not mention is asked again, while that |
| `main()` | nothing | - |

## tools\ck3\countymodel.py
*Where the counties stand in memory, derived against the save that is loaded and kept per build.*

| call | returns | does |
|---|---|---|
| `save_counties(text)` | value | County key -> its numbers in the save: culture, rite, prosperity and the rest. |
| `save_holders(text)` | value | County key -> the number of the character holding it, from the titles of the save. |
| `save_lieges(text)` | 2-tuple | (title number -> the number of its de facto liege, the titles held without one), from the |
| `find_liege(pid, text)` | 2-tuple | (the offset in a title record where every title of the save reads the number of its de |
| `save_holy_sites(text)` | value | Holy site number -> the numbers of the faiths that hold it holy, from the save. |
| `save_rites(text)` | dict | Rite number -> the number of its faith, from the rite database of the save. |
| `find_manager(pid)` | value | The offset of the county manager from the faith database: where its vtable stands. |
| `find_table(address, marks)` | 2-tuple | (offset of the table pointer, offset of the count) in the manager: a pointer to pointers at |
| `find_title(found, keys)` | value | (offset of the title pointer in a county, offset of the key in the title object): the pair |
| `find_field(chunks, wanted)` | value | The offset where every county reads the number the save gives it. |
| `find_holy_faiths(pid, wanted)` | value | (offset of the pointer, offset of the count) in a holy site record where the numbers of the |
| `save_tasks(text)` | 3-tuple | The active council tasks of the save: their type, the ruler whose council works them and the |
| `save_wars(text)` | 3-tuple | The active wars of the save: the type of their casus belli, its main attacker and main |
| `find_records(pid, cls, prefix, saved)` | value | Where a record of a database of game state keeps its own id, a pointer to its type and the |
| `derive_layout(pid, save)` | value | - |
| `main()` | nothing | - |

## tools\ck3\databasecounts.py
*Prints per database of the game's files how many keys it holds, how many of them the localisation*

| call | returns | does |
|---|---|---|
| `main()` | nothing | - |

## tools\ck3\gamecontrol.py
*The running game as the measuring tools drive it: what is drawn, the bare screen and the console.*

| call | returns | does |
|---|---|---|
| `console_drawn(nodes)` | value | Is the console on screen, by `onscreen.shown` on `console_window`? |

## tools\ck3\hand.py
*Windows by hand, along presses the files cannot route.*

| call | returns | does |
|---|---|---|
| `route_of(route, window)` | NoneType of 3-tuple | (source, its press, the steps) of a `hand:` route as the record of `window` keeps it, each |
| `hover_point(game, source, name)` | value of 2-tuple | The middle of the drawn widget `name` in `source`, or why there is none. |
| `press_named(game, source, name)` | 2-tuple of 3-tuple | In `source`, standing open, click the first widget called `name` that a click reaches, and |
| `walk(game, source, steps, route, tables, reached)` | value of NoneType | In `source`, standing open, press each step in turn and hand every window a step brings up to |
| `main()` | nothing | - |
| `along(pid, game, windows, tables, source, how, steps)` | nothing | Walk one route and write its records, with the game, the map and the gui tables handed in. |

## tools\ck3\harvest.py
*Phase 1 of the sweep: harvests one window at a time, raw, every widget with every field, a*

| call | returns | does |
|---|---|---|
| `harvest(game, name, row, baseline, header)` | 2-tuple | One window, from opening to the state coming back, as its record and a reason or None. |
| `main()` | nothing | - |

## tools\ck3\harvestrecord.py
*The records of the harvest: their shape, and what is on disk of them.*

| call | returns | does |
|---|---|---|
| `player_route(record)` | value | Did this record open its window as a player does, by a key, a click, a chain, by hand or by |
| `player_record(name)` | value | Has `name` a record from a player route, and not only one the console made, or a refusal? |
| `records_on_disk()` | value | Every record of the harvest, opened or refused, by its window. |
| `measured_buttons()` | value | The buttons of the click round, as the openers report keeps them. |
| `reached_views(records, buttons)` | dict | View -> the windows a press of it brought up, for every view whose windows all have a |
| `note_view(window, view)` | nothing | Write `view` into the record of `window`, which a press of it was seen to bring up; the record |

## tools\ck3\inject.py
*Starts a program suspended and loads our DLL into it before it runs its first line of code.*

| call | returns | does |
|---|---|---|
| `start_with_dll(exe_path, dll_path, arguments)` | value | Start exe_path suspended, load dll_path into it, resume it, and give back its pid, the game |

## tools\ck3\interactions.py
*Who has which interaction switched on, read off the game's own menu, per character.*

| call | returns | does |
|---|---|---|
| `clean(text)` | value | A widget's text as the menu shows it: markup stripped, whitespace folded; no text is empty. |
| `category_of(record, address)` | value | The category a row of the menu stands in, the name in the nearest group above it that holds |
| `rows(record)` | 2-tuple | The character the menu stands open for, by the heading that is drawn, and every drawn row: |
| `read_menu(game, tables, source)` | dict | Every row of the menu standing open, opened from `source`, each expander pressed and read in |
| `menu_shown(nodes, menus, shown, limit)` | bool | Wait until the menu is drawn, or gone, by its state byte rather than a walk of the tree. |
| `main()` | nothing | - |

## tools\ck3\journeys.py
*The travel time of the map layer against the game's own estimate, in the travel plans of saves.*

| call | returns | does |
|---|---|---|
| `day_of(text)` | value | A date of the game as days since the year 0. |
| `legs(save)` | 2-tuple | The first legs not yet arrived of the plans of one save, and how many plans gave none: not |
| `spread(ours, theirs)` | value | How far the answers lie from the game's, as a share of the game's. |
| `main()` | nothing | - |

## tools\ck3\keyround.py
*The key round inside windows: each opened along a player route, its keys pressed, and what*

| call | returns | does |
|---|---|---|
| `shown_texts(game, name, text_classes)` | NoneType of value | The texts of window `name` drawn now, read on text classes only, in draw order; None if it |
| `text_classes_of(pid)` | set | Where the text classes have their vtables in this run: the only widgets whose text is read. |
| `key_effect(game, name, text_classes, standing, before, keys, toggles)` | 3-tuple | What a key just pressed in `name` did against what stood once it was open, as (what, its |
| `keys_in_place(game, name)` | value | Presses every key of `name` where it stands, for a window that cannot be opened again, and |
| `window_keys_round(game, names, by_hand)` | value | Opens each window along its player route, presses every key in it that only changes |

## tools\ck3\mapcounts.py
*Prints the counts of the map layer and a few distances, to judge the numbers by.*

| call | returns | does |
|---|---|---|
| `main()` | nothing | The counts of the map layer and a few distances; what a player hears of a place is `places`. |

## tools\ck3\missing.py
*Which mapped windows have no record from a player's route yet, and how a player gets to each.*

| call | returns | does |
|---|---|---|
| `multiplayer_window(path)` | value | Multiplayer, the social network or the Paradox account, by where the gui file sits and |
| `group_of(window, path, chained)` | str | The first group in `GROUPS` that fits this window. |
| `state_of(window, record, baseline, mapped)` | str of value | Where a window without a player record stands, in the words the record or the map use. |
| `keys_not_pressed(played)` | value | Window -> the bindings a key round would press in it, for every window with a player record |
| `older_than_files(records)` | value | Window -> its player and route, for every opened player record older than the gui file that |
| `reckon()` | 5-tuple | Every window of the map without a player record, by group; every view a button on disk |
| `main()` | nothing | - |

## tools\ck3\model.py
*The character record laid out from the command line: check the stored derivation, or derive it*

| call | returns | does |
|---|---|---|
| `main()` | nothing | - |

## tools\ck3\modelcheck.py
*Checks the stored derivation of the character record against the running game, without a save.*

| call | returns | does |
|---|---|---|
| `sample_slots(pid, wanted=200)` | 2-tuple | Slots spread over the whole database, with what their record says about itself. |
| `check(pid, wanted=400)` | list of value | What no longer holds of the stored derivation in the running game, from four predictions that |

## tools\ck3\modelderive.py
*Derives the character record against a save: the place of every field, and where the module keeps*

| call | returns | does |
|---|---|---|
| `derive_all(pid, rows)` | 6-tuple | Every offset, found by laying the save beside the memory of the running game, where a place |
| `build(pid, rows, against)` | value | Derive and fold the result into the model, keeping the offsets relative to the handle |
| `derive_player(pid, number)` | value | Where the module keeps the handle of the character being played, searched on all four bytes |

## tools\ck3\modifiers.py
*Do system-level keys reach the game when it is in front: the first step of the modifier round,*

| call | returns | does |
|---|---|---|
| `bring(hwnd)` | value | The foreground, from a process that does not have it: only with the input queues joined. |
| `held(vk)` | value | - |
| `counted()` | value | What the game asked since the previous `count`, which also starts the next interval. |
| `drawn_after(game, wanted)` | value | - |
| `back_to(game, baseline, first_key)` | value | Shut what opened with posted keys, and prove the state is back. |
| `main(pid)` | nothing | - |

## tools\ck3\numbercounts.py
*Prints per numbering database how many numbers the running game holds, how many of them are keys*

| call | returns | does |
|---|---|---|
| `main(pid)` | nothing | - |

## tools\ck3\openers.py
*Which button opens which window: presses every button whose onclick only opens a view, or whose*

| call | returns | does |
|---|---|---|
| `main()` | nothing | - |
| `chain(pid, window, target)` | nothing | One chain step by hand: in `window`, already open, finds what brings `target` up, presses the |

## tools\ck3\pairingreport.py
*The pairing over the whole harvest as one report: where every text comes from on disk, what the*

| call | returns | does |
|---|---|---|
| `text_source(source, localization)` | str of value | What fills this widget: a key, a data function, both, a sentence written in the file |
| `developer_window(name, path)` | value | Is this window the developers' own tooling, by its gui file in one of `DEVELOPER_FOLDERS` or |
| `bare_number(text)` | bool of value | A text that is only a number, such as `150` with no word beside it, which cannot be read out |
| `unexplained(count, kind, context, built, developer, drawn)` | nothing | The texts the gui files do not predict, counted by whether they inherit a data context, sit |
| `sweep()` | 4-tuple | Every harvested window paired as one tally, with per window [on its own name, named], the |
| `harvested_at()` | value | When the newest record in the harvest was measured: which harvest a report drawn from it |
| `main()` | nothing | - |

## tools\ck3\patchround.py
*After a game patch: what held and what moved, one sentence per check.*

| call | returns | does |
|---|---|---|
| `disk()` | value of str | - |
| `to_open_again()` | value | The windows a comparison round has to open again, off disk: the harvested ones whose widgets |
| `screen_files()` | value | - |
| `launcher()` | 2-tuple | The version, and a sentence on the launcher file against the copy kept as a safety net. |
| `record(pid, save)` | value | The character record derived against the save when this build has no derivation that holds, |
| `who(pid, save)` | value | - |
| `numbers(pid)` | value | - |
| `seat(pid)` | value | - |
| `windows(pid)` | value | - |
| `said(label, step)` | value | Run one check with what it prints on the way kept out, say its outcome or why it stopped, and |
| `main()` | nothing | - |

## tools\ck3\place.py
*From a character in the running game to a place on the map.*

| call | returns | does |
|---|---|---|
| `main(pid)` | nothing | Walk the chain and let it fail: the player, the coverage, and what memory holds extra. |

## tools\ck3\promotes.py
*Writes `product\disk\promotes.txt` from the dump of the game's data types in `naslag\data_types`,*

| call | returns | does |
|---|---|---|
| `promotes_from(folder)` | value | Type.Call -> the type it gives, and a global call -> its type, from the dump of the data |
| `main()` | nothing | - |

## tools\ck3\propose.py
*A first draft of a screen file, from what the gui files alone can already decide.*

| call | returns | does |
|---|---|---|
| `texts(node, context=(), inside=None, out=None)` | value | Every text a window holds, in file order, with its subject and the list it sits in. |
| `says(value, localization)` | value | What this text will say: the sentence behind a key, or the function that fills it. |
| `draft(window, table, local, known, localization)` | 2-tuple | One window as a screen file to correct. |
| `comment(sentence, subject)` | value | The part a human reads, on one line, a long sentence cut rather than wrapped. |
| `main()` | nothing | - |

## tools\ck3\quit_game.py
*Shuts the game down the way a player does, and never any other way.*

| call | returns | does |
|---|---|---|
| `ready(pid)` | 2-tuple | The root of the running game's tree and its window classes, with everything `look` and |
| `look(root, pid, window_classes)` | 4-tuple | The tree of this moment, with what is drawn, where it is, and what class each node is. |
| `press(nodes, scales, classes, name)` | value of NoneType | Click the copy of the widget with this name that `click.on_screen` finds on screen: None, or |
| `listed(drawn)` | value | - |
| `escape_to(root, pid, window_classes, menus)` | 4-tuple | Escape until one of `menus` is drawn, and what is drawn then; stop if it does not come. |
| `exit_save_since(moment)` | value | - |
| `log_says_quit(moment)` | bool of value | The game's own log names a quit from inside the game, written since `moment`. |
| `gone()` | bool | Wait until the channel stops answering, asked through `alive`, since the game being gone is |
| `shut_console(root)` | nothing | Shut the console with its key, as `gamecontrol.Game.set_console` does, since its toolbar |
| `quit_game(pid)` | nothing | - |

## tools\ck3\readout.py
*Prints the lines a harvested window says, or those of the window on top of the running game.*

| call | returns | does |
|---|---|---|
| `not_kept(record)` | list | What this record does not carry that the game says, as sentences for whoever listens. |
| `read(window, tables=None)` | 2-tuple | One harvested window as the lines it says, and what its record does not keep (`not_kept`), |
| `main()` | nothing | - |

## tools\ck3\roundguard.py
*What keeps a round honest: free memory, a clock that stands, the channel, and the same player.*

| call | returns | does |
|---|---|---|
| `free_memory()` | value | Free physical memory in gigabytes, straight from Windows. |
| `game_date(nodes)` | value of NoneType | The date the game shows, from `date_text_sp`, the one text widget carrying a month name |
| `unpaused(game)` | str of NoneType | Why the clock cannot be trusted to stand through a round, or None: no message may stand, the |
| `paused(game)` | value | - |
| `require_pause(game, where='')` | nothing | Stops with a sentence unless the clock stands for a round (`unpaused`), `where` saying after |
| `stop_checks(pid, player, player_name, before)` | nothing | The three conditions asked before every window: memory, the channel, and the player. |

## tools\ck3\savegame.py
*Reads the game state from a save file - the answer key for searching in memory.*

| call | returns | does |
|---|---|---|
| `newest_readable_save()` | value | The newest save that was stored as text. |
| `named(save)` | value | A save by its path, or by any part of its file name in the save folder. |
| `is_text(content)` | value | - |
| `unpack(path)` | value | The game state as text, behind a header searched for, since its length differs per save. |
| `block(text, build_key)` | NoneType of value | The content between the braces of `key={ ... }`, with braces counted so that nested |
| `character_index(text)` | dict | Character number -> where its block starts, in one pass. |
| `player(text)` | value | The character number of the player. |

## tools\ck3\screencheck.py
*Says which data functions and widget names the screen files point at that the gui files no*

| call | returns | does |
|---|---|---|
| `window_contents(node, text, names)` | nothing | Every attribute value below this node, a localisation key with its sentence, whose data |
| `check(folder=screens.SCREENS)` | value | Every screen file against the gui files as they are on disk right now. |
| `main()` | nothing | - |

## tools\ck3\shortcutround.py
*The key round on the bare screen: which key opens which window, with or without a modifier.*

| call | returns | does |
|---|---|---|
| `modified_keys()` | value | Binding -> (spelling, modifier keys, key) for every name in `MODIFIED`, as the file binds it. |
| `press(spelling)` | nothing | Presses a key as the map spells it, `F1` or `shift+F1`, a combination through the channel's |
| `shortcut_round(game, presses=None)` | value | Which key opens which window, one key a test from the bare screen and every window shut |
| `keys_only(pid, modified=False)` | nothing | Only the key round, with `modified` the bindings of `MODIFIED` through `combo`, its findings |

## tools\ck3\start_game.py
*Starts CK3 with the channel inside it, in one action.*

| call | returns | does |
|---|---|---|
| `start(timeout=60.0, arguments='')` | 2-tuple | Start the game with these arguments, `-debug_mode` opening the console, a flag of research and |

## tools\ck3\states.py
*Play states: wait until a game is up, save it, type into the console, play someone else.*

| call | returns | does |
|---|---|---|
| `wait(pid)` | str | 'game' once a game is on screen, 'menu' on the main menu, 'setup' on the setup screen of a |
| `save(pid, suffix='')` | value | Save through the pause menu; the name of the new save comes back. |
| `console(pid, command)` | value | Type one command into the console with the checks of `gamecontrol.Game.command`, shut it |
| `holder(save_name, title)` | value | The running number of whoever holds the title, out of a save of that game. |
| `new(pid, title, suffix='')` | 2-tuple | From the setup screen, start at random, play the holder of the title, and save both, `suffix` |
| `main()` | nothing | - |

## tools\ck3\switches.py
*Derives where a switch keeps its state: the frame a button draws and the byte of a check button.*

| call | returns | does |
|---|---|---|
| `literal_frames(paired)` | value | Icon -> the frame its gui file writes as a number, hidden ones too, since the frame is set |
| `anchor(literal, own, behind)` | value | (where a widget points at what it draws, where an icon keeps its frame behind that). |
| `switch_place(own, far)` | value | (the byte of a check button that says checked, where a button keeps its frame behind its |
| `derive_places(game)` | 4-tuple | (picture, icon frame, button frame, checked) of the running game, with the character window |
| `renew(game)` | value | Derive the four places on the running game, store them, and say whether they moved. |

## tools\ck3\unsolicited.py
*Everything the game brings up unasked, per channel, read off disk: an upper bound of what the*

| call | returns | does |
|---|---|---|
| `entries(text)` | iterator | Every top-level `key = { ... }`: its key, its first-level `key = value` pairs, and the keys of |
| `event_files()` | value | Every event file the engine loads, as (layer, virtual, full), subfolders included. |
| `read(branch)` | iterator | Every entry of a folder, as the engine merges it, with the file it comes from. |
| `events()` | value | Window -> how many events a player sees in it. |
| `messages()` | dict | Message type -> its place, whether it pauses by default, its group, and its messages. |
| `unnamed(kinds, settings)` | list | The message types a player's own settings (`messagetypes_custom.txt`, as text) do not name, |
| `interactions()` | value | What the recipient of an interaction the AI can send gets, -> the interactions. |
| `warnings()` | value | Important action type -> its actions; an `alert` stands in the top bar, `action` in the list |
| `main()` | nothing | - |

## tools\ck3\viewbuttons.py
*The buttons that open a window, read off the gui files: an onclick that only opens a view, or*

| call | returns | does |
|---|---|---|
| `buttons_on_disk()` | value | Every widget that opens a window when pressed, by an onclick that only opens a view or a |

## tools\ck3\vtables.py
*Hands the vtables of the widget classes to the channel of the running game and says how many.*

| call | returns | does |
|---|---|---|
| `main()` | nothing | - |

## tools\ck3\windowkeys.py
*The keys inside a window as its gui files declare them, which of them only change the view,*

| call | returns | does |
|---|---|---|
| `window_bindings(only=None)` | value | Window -> every shortcut its widgets declare, filed under the innermost window, with what |
| `window_keys_plan()` | nothing | Prints what a key round inside the windows would press and what it leaves to a person, |
| `binding_names(binding, bound, numbers=None)` | list of value | The shortcut names one declared binding stands for: itself, or of a computed name its |
| `presses_for(rows, bound)` | value | (binding, keys, toggles) to press in one window: every view-only row once, the first three |
| `shutting_last(presses)` | value | The keys with those that shut the window by their name, a confirmation and Escape, at the end. |
| `steps_for(presses)` | value | The presses of one window in the order a round makes them, each with the tab it goes in on, |
| `keys_moved(kept, found, bound)` | value | Window -> (keys its round pressed that the files no longer give it, keys they give it that |
| `store_window_keys(pid, found)` | nothing | Adds a round of keys inside windows to the window keys report, per window with the |

## tools\ck3\windowmap.py
*Phase 0 of the sweep: which window opens by which route, written to reports/windows.json.*

| call | returns | does |
|---|---|---|
| `create_round(game, windows, limit=None)` | value | Tries every window with GUI.CreateWidget, and clears it again at once. |
| `unmapped(pid, game=None)` | 3-tuple | (windows the running game built that the gui files do not declare, the live names, the |
| `main()` | nothing | - |

## tools\ck3\windowopen.py
*Opening a window along its route, a key, a click, an event or the console, and shutting it*

| call | returns | does |
|---|---|---|
| `click_routes(windows)` | value | Window -> the button that opens it, from the openers report, with the window it sits in |
| `open_window(game, name, row, baseline)` | 2-tuple | Opens one window along its route and proves it drawn by its flag, polling the window objects |
| `close_window(game, row, baseline)` | bool | Shuts it again until the state before it is back, a question of the game answered yes and |
| `answer_event(game, baseline)` | nothing | Presses the first option of every window standing that the baseline does not have, as a |

## tools\ck3\windowrecord.py
*The record of one drawn window: every widget with every field, a capture, and what the*

| call | returns | does |
|---|---|---|
| `header(game, baseline)` | dict | What every record of one round shares, read now: when, the build, the date, the bare |
| `capture(pid, name)` | dict | The window as pixels and everything the recogniser reads in it, refused when smaller than the |
| `confirmed(tree, clipped, lines, size)` | 3-tuple | (text boxes that should be on screen, how many the recogniser reads back, how many lie outside |
| `beside(address, nodes, scales, classes)` | dict | What only the harvest keeps of a widget. |
| `settled(nodes, address)` | value | The tree with the window at `address` as it stands once it stopped moving, an animation taken |
| `record_window(game, name, nodes, header, route, attempts, file, started, views)` | dict | Everything this project can read of one drawn window, plus a capture, leaving it open. |

## tools\ck3\windowroutes.py
*The routes of the window map, per window how it opens, and every window the gui files declare.*

| call | returns | does |
|---|---|---|
| `pressed(how)` | dict | A route given by hand: a key, `button:<name>` for a button on the bare screen, or `event:<id>` |
| `windows_on_disk()` | value | Every window the gui files declare (`guimap.windows`), with its virtual path and whether |

## tools\ck3\witness.py
*The reader beside the recogniser: what a capture shows that the reader does not say.*

| call | returns | does |
|---|---|---|
| `flat(text)` | value | A text as the recogniser and the tree can agree on it: letters and digits, look-alikes folded. |
| `overlaps(a, b)` | value | - |
| `partial(line, text)` | value of float | How much of `line` is found in one stretch of `text`, 0 to 1. |
| `carried(line, texts)` | bool of value | Do these texts carry this recognised line - inside one, made up of several, or nearly one? |
| `judged(record, found, says)` | value | The recognised lines of one record, sorted by the counting rule above. |
| `unseen(record, found)` | 3-tuple | (units the recogniser reads back at their place by the rule of `judged` turned round, units |
| `around(verdicts)` | set | The lines without a widget that stand at one place in `EVERYWHERE` windows or more. |
| `said_not_seen(wanted, tables)` | nothing | Print, per record along a player's route or per window named, what the reader says that |
| `main()` | nothing | - |

## tools\ck3\yardstick.py
*Writes what the reading rule says over every harvested window to one file, and compares two such files.*

| call | returns | does |
|---|---|---|
| `rows(record, window, tables)` | value | The rows one harvested window writes, in the reader's order. |
| `write(path)` | value | Write the rows of every opened record of the harvest to `path`, and return how many windows. |
| `windows(path)` | value | The rows of a written file, by window. |
| `compare(old, new)` | value | Print every window and row the two files differ in, then the totals; return how many windows differ. |
| `main()` | nothing | - |

## tools\nvda\check_speech_by_ear.py
*Speech layer checked by ear in three rounds of one thing each, queue, replace and braille,*

| call | returns | does |
|---|---|---|
| `main()` | nothing | - |

