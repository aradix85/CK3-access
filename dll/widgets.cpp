// widgets.cpp - the widgets of the game's interface: the vtables that mark one and the field offsets
// Python derived (set, vtables), every address that holds a widget (scan), and the walk of a tree
// from one widget down (tree). Runs inside the game process, under the exception of memory.cpp.
#include <windows.h>
#include <stdlib.h>
#include <string.h>

#include "channel.h"

// Set by Python with `set`. There are no defaults: a walk on offsets nobody passed in is refused.
static SIZE_T f_parent, f_position, f_size, f_name, f_text, f_children, f_count;
static bool g_fields_set = false;

static unsigned long long g_vtables[256];   // sorted, for binary search
static int g_vtable_count = 0;

// set: all seven field offsets, in hex, in one go.
void cmd_set(const char* rest)
{
    unsigned long long v[7];
    if (!args(rest, "xxxxxxx", v)) {
        emit("error: set needs exactly seven offsets: parent position size name text children count\n");
        return;
    }
    f_parent = (SIZE_T)v[0]; f_position = (SIZE_T)v[1]; f_size = (SIZE_T)v[2]; f_name = (SIZE_T)v[3];
    f_text = (SIZE_T)v[4]; f_children = (SIZE_T)v[5]; f_count = (SIZE_T)v[6];
    g_fields_set = true;
    emit("fields set\n");
}

void cmd_vtables(const char* rest)
{
    // Read and sort into a list of our own first: a refused command must not leave half a list.
    unsigned long long fresh[256];
    int count = 0;
    const char* p = rest;
    unsigned long long value = 0;
    while (take(&p, 'x', &value)) {
        if (count == 256) { emit("error: more than 256 vtables; this limit has to grow\n"); return; }
        int j = count++;
        while (j > 0 && fresh[j - 1] > value) { fresh[j] = fresh[j - 1]; j--; }
        fresh[j] = value;
    }
    if (!all_read(p)) { emit("error: not a vtable address: %.40s\n", p); return; }
    memcpy(g_vtables, fresh, sizeof(unsigned long long) * count);
    g_vtable_count = count;
    emit("vtables set\t%d\n", count);
}

static bool is_widget(unsigned long long vtable)
{
    int low = 0, high = g_vtable_count - 1;
    while (low <= high) {
        int middle = (low + high) / 2;
        if (g_vtables[middle] == vtable) return true;
        if (g_vtables[middle] < vtable) low = middle + 1; else high = middle - 1;
    }
    return false;
}

// MSVC string: 16 bytes of buffer or pointer, then length, then capacity.
// If the capacity is 15, the text sits inside the object itself.
// Returns the real length, even when less of it fits in `out`, or UNREAD when the string cannot be
// read at all: its header or its text unreadable, or a length no string has. An empty string is a
// length of zero; an unread one is a loss the caller says, because read as empty it would look
// exactly like a measurement.
static const size_t UNREAD = ~size_t{0};

static size_t read_cstring(Known& known, char* out, size_t space, const unsigned char* object_address, SIZE_T field)
{
    out[0] = 0;
    const unsigned char* header = object_address + field;
    if (!readable_known(known, header, 32)) return UNREAD;

    unsigned long long length = *(const unsigned long long*)(header + 16);
    unsigned long long capacity = *(const unsigned long long*)(header + 24);
    if (length == 0) return 0;
    // A string never holds more than its capacity, and none on screen holds a million characters.
    if (length > 1000000 || capacity < length) return UNREAD;

    const char* source = (capacity == 15) ? (const char*)header
                                          : (const char*)(*(const char* const*)header);
    if (!readable_known(known, source, (SIZE_T)length)) return UNREAD;

    size_t n = (size_t)length;
    // Truncating is allowed, hiding it is not: the caller gets the real length back and can see
    // that there was more. Silently truncated text leads to "that is not there" while it is,
    // and that is the most expensive mistake this tool can make.
    if (n > space - 1) n = space - 1;
    for (size_t i = 0; i < n; i++) {
        char ch = source[i];
        out[i] = (ch == '\t' || ch == '\r' || ch == '\n') ? ' ' : ch;
    }
    out[n] = 0;
    return (size_t)length;
}

// scan: every address that holds a widget vtable, with that vtable, and nothing else - it runs
// before the field offsets are known, because the derivation starts here. Every eight bytes up to
// the end of a region are a candidate. Without bounds it walks all the writable memory the game has.
void cmd_scan(Span span)
{
    if (g_vtable_count == 0) { emit("error: no vtables set\n"); return; }

    SYSTEM_INFO base;
    GetSystemInfo(&base);
    const unsigned char* pointer = span.from ? span.from : (const unsigned char*)base.lpMinimumApplicationAddress;
    const unsigned char* end_at = span.to ? span.to : (const unsigned char*)base.lpMaximumApplicationAddress;
    const Span searched = {pointer, end_at};
    int found = 0;
    int skipped = 0;
    Skips own = {0, 0};
    Skips slow = {0, 0};

    while (pointer < end_at) {
        MEMORY_BASIC_INFORMATION info;
        if (!VirtualQuery(pointer, &info, sizeof(info))) break;
        const unsigned char* next_item = (const unsigned char*)info.BaseAddress + info.RegionSize;

        bool usable = info.State == MEM_COMMIT && info.Type == MEM_PRIVATE &&
                         !(info.Protect & PAGE_GUARD) &&
                         (info.Protect & WRITABLE);
        if (usable && own_stack(info)) { skip(own, info, searched); usable = false; }
        if (usable && uncached(info)) { skip(slow, info, searched); usable = false; }
        if (usable) {
            // The game frees memory while we are reading. A violation here may abort the
            // region, but must never take the game or the channel with it; it is counted.
            __try {
                for (const unsigned char* p = (const unsigned char*)info.BaseAddress; p + 8 <= next_item; p += 8) {
                    unsigned long long vtable = *(const unsigned long long*)p;
                    if (!is_widget(vtable)) continue;
                    emit("w\t%llx\t%llx\n", (unsigned long long)p, vtable);
                    found++;
                }
            } __except (access_violation(GetExceptionCode())) {
                skipped++;
            }
        }
        pointer = next_item;
    }
    say_skipped("own stack", own);
    say_skipped("uncached", slow);
    emit("done\t%d\tskipped\t%d\n", found, skipped);
}

// tree: from a widget, walk the children, and their children, and so on - following pointers,
// searching nothing. Whatever the walk loses it says on one kind of line, `missing <address> <why>`,
// and widgettree.widgets speaks it, once per address - except a text lost on a widget whose class
// has no text of its own, where the field holds something else.
// A widget whose parent, position or size cannot be read is such a loss, not a widget at 0,0 under
// no parent: a zero read for an unreadable field looks exactly like a measurement. So is a name or a
// text that cannot be read; the line then carries it empty.

// One walk: the queue of widgets still to visit, every widget ever queued, the regions found
// readable, and where a widget's name and text are read into.
struct Walk {
    unsigned long long* work;
    unsigned space, count, done;
    unsigned long long* seen;
    unsigned seen_space, seen_count;
    Known known;
    char name[512], text[8192];
};

static unsigned slot(unsigned long long p, unsigned space)
{
    return (unsigned)(((p >> 3U) * 0x9E3779B97F4A7C15ULL) >> 32U) & (space - 1U);
}

// A tree holds each widget once. A child met a second time is a loop or a list shared with another
// object, and walking it again multiplies the queue: on 7 December 2026 (Harold, 1.21.1.1) the top
// of a climb that was no interface grew the game by gigabytes in minutes and answered nothing.
// `seen` is open-addressed, zero for an empty slot, and doubles before it is half full. 1 when `p`
// is new, 0 when it was there, -1 when the table cannot grow.
static int remember(Walk& walk, unsigned long long p)
{
    if (walk.seen_count * 2U >= walk.seen_space) {
        unsigned bigger = walk.seen_space * 2U;
        unsigned long long* table = (unsigned long long*)calloc(bigger, sizeof(unsigned long long));
        if (!table) return -1;
        for (unsigned i = 0; i < walk.seen_space; i++) {
            unsigned long long q = walk.seen[i];
            if (!q) continue;
            unsigned j = slot(q, bigger);
            while (table[j]) j = (j + 1U) & (bigger - 1U);
            table[j] = q;
        }
        free(walk.seen);
        walk.seen = table;
        walk.seen_space = bigger;
    }
    unsigned j = slot(p, walk.seen_space);
    while (walk.seen[j]) {
        if (walk.seen[j] == p) return 0;
        j = (j + 1U) & (walk.seen_space - 1U);
    }
    walk.seen[j] = p;
    walk.seen_count++;
    return 1;
}

static bool emit_widget(Walk& walk, const unsigned char* p)
{
    Known& known = walk.known;
    if (!readable_known(known, p + f_parent, 8) || !readable_known(known, p + f_position, 8) ||
        !readable_known(known, p + f_size, 8)) {
        emit("missing\t%llx\tparent, position or size unreadable\n", (unsigned long long)p);
        return false;
    }
    char* name = walk.name;
    char* text = walk.text;
    const size_t space_name = sizeof(walk.name), space_text = sizeof(walk.text);
    size_t name_length = read_cstring(known, name, space_name, p, f_name);
    size_t text_length = read_cstring(known, text, space_text, p, f_text);
    const float* position = (const float*)(p + f_position);
    const float* size = (const float*)(p + f_size);
    emit("w\t%llx\t%llx\t%.1f\t%.1f\t%.1f\t%.1f\t%llx\t%s\t%s\n",
            (unsigned long long)p, *(const unsigned long long*)p,
            position[0], position[1], size[0], size[1],
            *(const unsigned long long*)(p + f_parent), name, text);
    if (name_length == UNREAD)
        emit("missing\t%llx\tname unreadable\n", (unsigned long long)p);
    else if (name_length >= space_name)
        emit("missing\t%llx\tname of %zu characters cut short\n", (unsigned long long)p, name_length);
    if (text_length == UNREAD)
        emit("missing\t%llx\ttext unreadable\n", (unsigned long long)p);
    else if (text_length >= space_text)
        emit("missing\t%llx\ttext of %zu characters cut short\n", (unsigned long long)p, text_length);
    return true;
}

// One widget of the walk: its line, and its children onto the queue. False only when the queue
// cannot grow, which ends the walk.
static bool visit(Walk& walk, const unsigned char* p)
{
    Known& known = walk.known;
    // Only the vtable has to be readable: every field below is checked on its own, and an object may
    // end right before an uncommitted page.
    if (!readable_known(known, p, 8)) { emit("missing\t%llx\tunreadable\n", (unsigned long long)p); return true; }
    // A root that is no widget is how derive.to_root finds the top: it answers nothing. A child that
    // is no widget is a loss: measured 4 November 2026 on a loaded game, every one of 78,524 children
    // carried a widget vtable, so one without is a class the list lacks or memory the game freed.
    if (!is_widget(*(const unsigned long long*)p)) {
        if (walk.done > 1) emit("missing\t%llx\tno widget vtable\n", (unsigned long long)p);
        return true;
    }
    if (!emit_widget(walk, p)) return true;

    // An object cut off by a page before its child fields would read as "no children".
    if (!readable_known(known, p + f_children, 8) || !readable_known(known, p + f_count, 4)) {
        emit("missing\t%llx\tchild fields unreadable\n", (unsigned long long)p);
        return true;
    }
    unsigned long long list_start = *(const unsigned long long*)(p + f_children);
    unsigned how_many = *(const unsigned*)(p + f_count);
    if (!list_start || how_many == 0) return true;
    // An absurd number of children means the field is wrong, not a container of a million.
    if (how_many > 100000) {
        emit("missing\t%llx\t%u children is not believable\n", (unsigned long long)p, how_many);
        return true;
    }
    if (!readable_known(known, as_pointer<const void*>(list_start), (SIZE_T)how_many * 8)) {
        emit("missing\t%llx\tchild list unreadable\n", list_start);
        return true;
    }
    const unsigned long long* children = as_pointer<const unsigned long long*>(list_start);
    unsigned again = 0;
    for (unsigned i = 0; i < how_many; i++) {
        if (!children[i]) continue;
        int fresh = remember(walk, children[i]);
        if (fresh < 0) { emit("error: out of memory at %u nodes\n", walk.count); return false; }
        if (!fresh) { again++; continue; }
        if (walk.count == walk.space) {
            unsigned long long* bigger =
                (unsigned long long*)realloc(walk.work, sizeof(unsigned long long) * walk.space * 2);
            if (!bigger) { emit("error: out of memory at %u nodes\n", walk.count); return false; }
            walk.work = bigger;
            walk.space *= 2;
        }
        walk.work[walk.count++] = children[i];
    }
    if (again) emit("missing\t%llx\t%u children met before: no tree\n", (unsigned long long)p, again);
    return true;
}

void cmd_tree(const unsigned char* root)
{
    if (!g_fields_set || g_vtable_count == 0) { emit("error: set and vtables come first\n"); return; }
    // On the stack, like everything a session reads, so no search finds the copies (own_stack). The
    // queue grows as far as the tree goes.
    Walk walk;
    walk.space = 20000;
    walk.work = (unsigned long long*)malloc(sizeof(unsigned long long) * walk.space);
    if (!walk.work) { emit("error: out of memory\n"); return; }
    walk.seen_space = 32768;
    walk.seen_count = 0;
    walk.seen = (unsigned long long*)calloc(walk.seen_space, sizeof(unsigned long long));
    if (!walk.seen) { free(walk.work); emit("error: out of memory\n"); return; }
    walk.count = 0;
    walk.done = 0;
    walk.known = Known{};
    walk.work[walk.count++] = (unsigned long long)root;
    remember(walk, (unsigned long long)root);

    bool going = true;
    while (going && walk.done < walk.count) {
        const unsigned char* p = as_pointer<const unsigned char*>(walk.work[walk.done++]);
        // The game frees memory while the walk reads it. A violation loses this one widget, says so,
        // and the walk goes on with the rest of the queue.
        __try {
            going = visit(walk, p);
        } __except (access_violation(GetExceptionCode())) {
            emit("missing\t%llx\tread broken off by exception %08x\n", (unsigned long long)p, GetExceptionCode());
        }
    }
    free(walk.work);
    walk.work = NULL;
    free(walk.seen);
    walk.seen = NULL;
    if (going) emit("done\t%u\n", walk.done);
}
