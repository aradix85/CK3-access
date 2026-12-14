// channel.h - what the parts of the DLL share: the reply and the reading of a command (channel.cpp),
// the one cast from a number to a pointer, the safe reading of memory (memory.cpp), the game's window
// and a posted key (input.cpp, keystate.cpp), and every command the dispatcher calls.
#pragma once
#include <windows.h>

// --- channel.cpp: the reply, the reading of a command, the DLL's own stacks ----------
void emit(const char* format, ...);
void buf_hex(const unsigned char* p, size_t count);
int digit_value(char ch);
bool all_read(const char* p);
bool take(const char** p, char kind, unsigned long long* out);
bool args(const char* p, const char* form, unsigned long long* out);
bool own_stack(const MEMORY_BASIC_INFORMATION& info);

// The one place a number becomes a pointer. Reading memory at an address that is handed over - by
// Python, by a child list in the game, by Windows - is what this DLL is for, so the cast is the job
// itself and cannot go; this is the single exception to the check that warns about it.
template <typename Pointer, typename Whole>
Pointer as_pointer(Whole number)
{
    return reinterpret_cast<Pointer>(number);   // NOLINT(performance-no-int-to-ptr): see above
}

// --- memory.cpp: reading the game's memory safely --------------------------------------
// Page protections. Windows defines them as plain ints; these are the bit patterns. READABLE is the
// one definition of a page that may be read; WRITABLE is where scan looks for objects the game made.
constexpr DWORD WRITABLE = DWORD{PAGE_READWRITE} | DWORD{PAGE_WRITECOPY};
constexpr DWORD READABLE = WRITABLE | DWORD{PAGE_READONLY} | DWORD{PAGE_EXECUTE_READ} |
                           DWORD{PAGE_EXECUTE_READWRITE} | DWORD{PAGE_EXECUTE_WRITECOPY};

// The regions one walk has found readable. Asking Windows about every field, ten questions a widget,
// was most of a walk: measured 4 November 2026 on Ghur feest, both builds in one game state, 2.5 to
// 2.9 seconds for 78,532 widgets, and 0.6 to 0.8 once a walk keeps the last few regions it was told
// are readable and asks only about an address outside them - with the same answer to the byte. A
// region the game frees during the walk is then read rather than asked about; the access violation
// that follows is caught for that one widget, said as a loss, and the walk goes on.
// A length is measured from the address to the end of its region, never added to the address: a
// pointer of garbage near the top of the address space plus its length wraps round to a small number
// inside any region (measured 4 November 2026: one widget on Ghur feest, read as an exception).
struct Known {
    const unsigned char* from[8];
    const unsigned char* to[8];
    unsigned next;
};

// A stretch of the game's memory: from, up to but not including to. A null end stands for that end
// of what the process can address. One parameter instead of two, so the ends cannot change places.
struct Span { const unsigned char* from; const unsigned char* to; };

// What a search left out, per kind: how many regions, and how many of their bytes lay inside the
// stretch searched. Said on a line of its own, so the caller can tell "not there" from "not looked at".
struct Skips { int regions; SIZE_T bytes; };

int access_violation(DWORD code);
bool uncached(const MEMORY_BASIC_INFORMATION& info);
bool readable_known(Known& known, const void* address, SIZE_T count);
void skip(Skips& tally, const MEMORY_BASIC_INFORMATION& info, Span searched);
void say_skipped(const char* what, const Skips& tally);
void cmd_read(const unsigned char* address, unsigned count);
void cmd_find(const char* rest, Span span);
void cmd_readmany(const char* rest);

// --- widgets.cpp: the widget vtables and field offsets, scan and the walk --------------
void cmd_set(const char* rest);
void cmd_vtables(const char* rest);
void cmd_scan(Span span);
void cmd_tree(const unsigned char* root);

// --- input.cpp: the game's window, keys taken before the game sees them, posted input ----
HWND game_window(void);
void window_refused(void);
LPARAM key_lparam(unsigned code, bool key_up, bool system = false);
void keys_enable(bool enable);
void cmd_waitkey(DWORD timeout);
void cmd_swallow(const char* rest);
enum class Mouse : unsigned char { hover, click, right_click, down, drag, up };
void cmd_mouse(unsigned x, unsigned y, Mouse what);
void cmd_wheel(unsigned x, unsigned y, unsigned notches, bool up);
void cmd_sendkey(unsigned code);
void cmd_sendchar(unsigned ch);

// --- keystate.cpp: what the game asks Windows about the keyboard, and a held modifier ----
bool combo_holds(int key);
void cmd_count(void);
void cmd_combo(const char* rest);
