// channel.cpp - the window to the inside: the pipe, the reply, the reading of a command and the
// dispatcher that hands a command to its part.
//
// Runs inside the game process, under the exception every part of this DLL falls under: a fault takes
// the game down with it. The DLL knows nothing about CK3. Python derives the field offsets and the
// widget vtables and passes them in; reading memory is memory.cpp, the widgets and their walk
// widgets.cpp, keys and clicks input.cpp and keystate.cpp.
#include <windows.h>
#include <errno.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "channel.h"

static const wchar_t* PIPE_NAME = L"\\\\.\\pipe\\ck3_access";

// --- the DLL's own stacks -----------------------------------------------------
// A search through the game's memory must not find the DLL itself, and every session leaves what it
// handled on its stack. Measured 4 October 2026: the sorted copy of the vtable list that `vtables`
// left there came back from the scan as twenty widgets, and walking each cost seconds - 75 of the 80
// seconds derive.quick_root took. So a session puts its stack on this list while it runs, and scan
// and find skip what lies on it and say how much that was.
struct OwnStack {
    ULONG_PTR low, high;
    OwnStack* next;
};
static OwnStack* g_own_stacks = NULL;
static SRWLOCK g_own_lock = SRWLOCK_INIT;

bool own_stack(const MEMORY_BASIC_INFORMATION& info)
{
    const ULONG_PTR begin = (ULONG_PTR)info.BaseAddress;
    const ULONG_PTR end = begin + info.RegionSize;
    bool mine = false;
    AcquireSRWLockShared(&g_own_lock);
    for (const OwnStack* s = g_own_stacks; s != NULL && !mine; s = s->next)
        mine = begin < s->high && s->low < end;
    ReleaseSRWLockShared(&g_own_lock);
    return mine;
}

// --- reply buffer -----------------------------------------------------------
// One buffer per thread. That way two connections cannot overwrite each other, and a command
// that waits a long time (waitkey) need not hold a lock that freezes every other conversation.
// A reply that does not fit in memory becomes an error, never a crash inside the game.
static __declspec(thread) char* g_buf = NULL;
static __declspec(thread) size_t g_len = 0;
static __declspec(thread) size_t g_cap = 0;
static __declspec(thread) bool g_lost = false;

static void buf_clear(void) { g_len = 0; g_lost = false; }

static void buf_add(const char* text, size_t n)
{
    if (g_lost) return;
    if (g_len + n + 1 > g_cap) {
        size_t fresh = (g_cap ? g_cap : 65536);
        while (fresh < g_len + n + 1) fresh *= 2;
        char* bigger = (char*)realloc(g_buf, fresh);
        if (!bigger) { g_lost = true; return; }
        g_buf = bigger;
        g_cap = fresh;
    }
    memcpy(g_buf + g_len, text, n);
    g_len += n;
    g_buf[g_len] = 0;
}

void emit(const char* format, ...)
{
    char line[12288];   // the longest line is a widget: a name of 512 and a text of 8192
    va_list list_start;
    va_start(list_start, format);
    int n = vsnprintf(line, sizeof(line), format, list_start);
    va_end(list_start);
    // vsnprintf returns how much was needed. If that is more than the buffer, it was silently
    // truncated, and that must never happen here: better a visible error than half an answer.
    if (n >= (int)sizeof(line)) {
        buf_add("error: line too long\n", 21);
        return;
    }
    if (n > 0) buf_add(line, (size_t)n);
}

// Bytes as hex, straight into the buffer. Going through vsnprintf per byte costs noticeable
// time at thousands of records, and that command exists precisely to read thousands of them.
void buf_hex(const unsigned char* p, size_t count)
{
    static const char digit[] = "0123456789abcdef";
    char part[512];
    size_t out = 0;
    for (size_t i = 0; i < count; i++) {
        part[out++] = digit[p[i] >> 4U];
        part[out++] = digit[p[i] & 15U];
        if (out >= sizeof(part) - 2) { buf_add(part, out); out = 0; }
    }
    if (out) buf_add(part, out);
}

// --- reading a command ------------------------------------------------------
// Commands come from our own Python, but this is where outside input enters the game process, so a
// number is read strictly: digits only, no sign, nothing too big for its field. A command with text
// left over is refused, never shortened: an argument that is dropped looks exactly like one that
// arrived. A number is one of two kinds, named by a letter: `x` an address in hex, `u` a count or
// a code in decimal that fits 32 bits.

// The value of a hex digit, or -1. A decimal digit is one whose value is under ten.
int digit_value(char ch)
{
    if (ch >= '0' && ch <= '9') return ch - '0';
    if (ch >= 'a' && ch <= 'f') return ch - 'a' + 10;
    if (ch >= 'A' && ch <= 'F') return ch - 'A' + 10;
    return -1;
}

// Nothing but blanks from here to the end of the command.
bool all_read(const char* p)
{
    while (*p == ' ' || *p == '\t') p++;
    return *p == 0;
}

// One number of this kind off the front of *p, past blanks; *p then stands right after it.
// strtoull alone would take a sign - a minus hands back the number counted down from the top - and
// report an overflow only through errno; here both are a refusal.
bool take(const char** p, char kind, unsigned long long* out)
{
    const int base = kind == 'x' ? 16 : 10;
    const unsigned long long most = kind == 'x' ? ULLONG_MAX : UINT_MAX;
    const char* start = *p;
    while (*start == ' ' || *start == '\t') start++;
    const int first = digit_value(*start);
    if (first < 0 || first >= base) return false;
    char* end = NULL;
    errno = 0;
    const unsigned long long value = strtoull(start, &end, base);
    if (errno == ERANGE || value > most) return false;
    *out = value;
    *p = end;
    return true;
}

// The numbers of a command, one letter each in `form`, and nothing after them.
bool args(const char* p, const char* form, unsigned long long* out)
{
    for (; *form; form++, out++)
        if (!take(&p, *form, out)) return false;
    return all_read(p);
}

// --- running commands and serving the pipe ----------------------------------
// The command word picks the handler; a word whose arguments are read here is accepted only when
// `args` read all of them, and a form with an optional argument is tried once per length, longest
// first. A word that needs arguments wants something after it, or it is an unknown command.
static void dispatch(char* command)
{
    buf_clear();
    const char* rest = command + strcspn(command, " ");
    const size_t length = (size_t)(rest - command);
    auto is = [command, length](const char* word) {
        return strlen(word) == length && strncmp(command, word, length) == 0;
    };
    auto at = [](unsigned long long number) { return as_pointer<const unsigned char*>(number); };
    unsigned long long v[3] = {0};
    const auto mouse = [&v](Mouse what) { cmd_mouse(static_cast<unsigned>(v[0]), static_cast<unsigned>(v[1]), what); };
    const auto wheel = [&v](bool up) {
        cmd_wheel(static_cast<unsigned>(v[0]), static_cast<unsigned>(v[1]), static_cast<unsigned>(v[2]), up);
    };
    const char* pattern = rest;   // findin: what follows its two addresses
    if (is("set") && *rest)                                cmd_set(rest);
    else if (is("vtables") && *rest)                       cmd_vtables(rest);
    else if (is("scan") && args(rest, "xx", v))            cmd_scan(Span{at(v[0]), at(v[1])});
    else if (is("scan") && args(rest, "", v))              cmd_scan(Span{});
    else if (is("tree") && args(rest, "x", v))             cmd_tree(at(v[0]));
    else if (is("read") && args(rest, "xu", v))            cmd_read(at(v[0]), static_cast<unsigned>(v[1]));
    else if (is("readmany") && *rest)                      cmd_readmany(rest);
    else if (is("findin") && take(&pattern, 'x', &v[0]) && take(&pattern, 'x', &v[1]))
        cmd_find(pattern, Span{at(v[0]), at(v[1])});
    else if (is("find") && *rest)                          cmd_find(rest, Span{});
    else if (strcmp(command, "keys on") == 0)              keys_enable(true);
    else if (strcmp(command, "keys off") == 0)             keys_enable(false);
    else if (is("swallow"))                                cmd_swallow(rest);
    else if (is("waitkey") && args(rest, "u", v))          cmd_waitkey(static_cast<DWORD>(v[0]));
    else if (is("mouse") && args(rest, "uu", v))           mouse(Mouse::click);
    else if (is("rmouse") && args(rest, "uu", v))          mouse(Mouse::right_click);
    else if (is("hover") && args(rest, "uu", v))           mouse(Mouse::hover);
    else if (is("mousedown") && args(rest, "uu", v))       mouse(Mouse::down);
    else if (is("drag") && args(rest, "uu", v))            mouse(Mouse::drag);
    else if (is("mouseup") && args(rest, "uu", v))         mouse(Mouse::up);
    else if (is("wheel") && args(rest, "uuu", v))          wheel(false);
    else if (is("wheelup") && args(rest, "uuu", v))        wheel(true);
    else if (is("sendkey") && args(rest, "u", v))          cmd_sendkey(static_cast<unsigned>(v[0]));
    else if (is("sendchar") && args(rest, "u", v))         cmd_sendchar(static_cast<unsigned>(v[0]));
    else if (strcmp(command, "count") == 0)                cmd_count();
    else if (is("combo") && *rest)                         cmd_combo(rest);
    else if (strcmp(command, "hello") == 0)
        emit("channel\t%lu\tbuilt " __DATE__ " " __TIME__ "\n", GetCurrentProcessId());
    else emit("error: unknown command, or more than it reads: %.200s\n", command);
    emit("end\n");
}

// One conversation per thread, and accept connections without limit. Without that, one dead or
// hung counterpart blocks the whole channel, and restarting the game is the only way out.
// That is exactly what we do not want.

static bool emit_all(HANDLE pipe, const char* data, size_t count)
{
    size_t done = 0;
    while (done < count) {
        DWORD now = 0;
        if (!WriteFile(pipe, data + done, (DWORD)(count - done), &now, NULL) || now == 0)
            return false;
        done += now;
    }
    return true;
}

// Every reply is preceded by its length. That way the other side can recognise a half-arrived
// reply instead of quietly computing with it.
static DWORD WINAPI serve_session(LPVOID handle)
{
    HANDLE pipe = (HANDLE)handle;
    // On the list of own stacks for as long as this session runs, so no search finds it (own_stack).
    OwnStack mine;
    GetCurrentThreadStackLimits(&mine.low, &mine.high);
    AcquireSRWLockExclusive(&g_own_lock);
    mine.next = g_own_stacks;
    g_own_stacks = &mine;
    ReleaseSRWLockExclusive(&g_own_lock);
    char command[8192];
    char header[64];
    for (;;) {
        DWORD bytes_read = 0;
        if (!ReadFile(pipe, command, sizeof(command) - 1, &bytes_read, NULL) || bytes_read == 0) break;
        command[bytes_read] = 0;
        // A command that fills the buffer exactly is almost certainly truncated. Carrying on quietly
        // would yield half an address here and therefore a wrong read; this is a boundary where
        // foreign input arrives, so it is checked.
        if (bytes_read >= sizeof(command) - 1) {
            buf_clear();
            emit("error: command too long\nend\n");
        } else {
            while (bytes_read && (command[bytes_read - 1] == '\n' || command[bytes_read - 1] == '\r'))
                command[--bytes_read] = 0;
            dispatch(command);
        }
        if (g_lost) {                                   // what was built cannot be trusted; say so
            buf_clear();
            emit("error: the game had no memory left for this reply\nend\n");
        }
        int header_length = sprintf_s(header, sizeof(header), "reply\t%zu\n", g_len);
        if (!emit_all(pipe, header, (size_t)header_length)) break;
        if (!emit_all(pipe, g_buf, g_len)) break;
    }
    free(g_buf);
    g_buf = NULL; g_len = 0; g_cap = 0;
    FlushFileBuffers(pipe);
    DisconnectNamedPipe(pipe);
    CloseHandle(pipe);
    AcquireSRWLockExclusive(&g_own_lock);
    for (OwnStack** link = &g_own_stacks; *link != NULL; link = &(*link)->next)
        if (*link == &mine) { *link = mine.next; break; }
    ReleaseSRWLockExclusive(&g_own_lock);
    return 0;
}

static DWORD WINAPI serve_pipe(LPVOID)
{
    for (;;) {
        HANDLE pipe = CreateNamedPipeW(PIPE_NAME, PIPE_ACCESS_DUPLEX,
                                       PIPE_TYPE_BYTE | PIPE_READMODE_BYTE | PIPE_WAIT,
                                       PIPE_UNLIMITED_INSTANCES, 1U << 20U, 1U << 16U, 0, NULL);
        if (pipe == INVALID_HANDLE_VALUE) { Sleep(500); continue; }
        if (!ConnectNamedPipe(pipe, NULL) && GetLastError() != ERROR_PIPE_CONNECTED) {
            CloseHandle(pipe);
            continue;
        }
        // a thread for this conversation straight away, and back to accepting the next one
        HANDLE worker = CreateThread(NULL, 0, serve_session, pipe, 0, NULL);
        if (worker) CloseHandle(worker); else { DisconnectNamedPipe(pipe); CloseHandle(pipe); }
    }
}

// The thread that serves the pipe runs for the life of the game; its handle is not needed. If it
// cannot start, no pipe ever opens, and the start says the channel did not answer.
BOOL APIENTRY DllMain(HMODULE module, DWORD reason, LPVOID)
{
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(module);
        HANDLE server = CreateThread(NULL, 0, serve_pipe, NULL, 0, NULL);
        if (server) CloseHandle(server);
    }
    return TRUE;
}
