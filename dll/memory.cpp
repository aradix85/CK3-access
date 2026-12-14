// memory.cpp - reading the game's memory safely, and the commands that only read it: read, readmany
// and find.
//
// Runs inside the game process. Everything here falls under the exception: a fault takes the game
// down with it, so every read is checked for readability first. This is not defensive programming
// out of habit but the one place where it belongs.
#include <windows.h>
#include <string.h>

#include "channel.h"

// The game frees memory while we read it, which raises an access violation. That, and nothing
// else, is caught: any other exception is a real fault and must not be hidden.
int access_violation(DWORD code)
{
    return code == EXCEPTION_ACCESS_VIOLATION ? EXCEPTION_EXECUTE_HANDLER : EXCEPTION_CONTINUE_SEARCH;
}

static bool readable_region(const MEMORY_BASIC_INFORMATION& info)
{
    return info.State == MEM_COMMIT && !(info.Protect & PAGE_GUARD) && (info.Protect & READABLE);
}

// Asked of Windows every time: for `read` and `readmany`, whose reads have no handler around them.
static bool readable(const void* address, SIZE_T count)
{
    MEMORY_BASIC_INFORMATION info;
    if (!VirtualQuery(address, &info, sizeof(info)) || !readable_region(info)) return false;
    const char* end_of = (const char*)info.BaseAddress + info.RegionSize;
    return count <= (SIZE_T)(end_of - (const char*)address);
}

// Readable as far as the regions this walk knows say, else as Windows says, which is then known (Known).
bool readable_known(Known& known, const void* address, SIZE_T count)
{
    const unsigned char* at = (const unsigned char*)address;
    for (unsigned i = 0; i < 8; i++)
        if (at >= known.from[i] && at < known.to[i] && count <= (SIZE_T)(known.to[i] - at)) return true;
    MEMORY_BASIC_INFORMATION info;
    if (!VirtualQuery(address, &info, sizeof(info)) || !readable_region(info)) return false;
    const unsigned char* begin = (const unsigned char*)info.BaseAddress;
    const unsigned char* end = begin + info.RegionSize;
    known.from[known.next] = begin;
    known.to[known.next] = end;
    known.next = (known.next + 1) % 8;
    return count <= (SIZE_T)(end - at);
}

// Write-combined and uncached memory is what the processor hands the graphics card. No object of the
// game lives there - the game would read its own objects past the cache - and reading it is slow:
// measured 4 October 2026, the piece of a scan holding one such region of 128 MB, 144 MB in all, took
// five seconds, where pieces of 70 MB without one took 0.13. Skipped by scan and find, and counted.
bool uncached(const MEMORY_BASIC_INFORMATION& info)
{
    return (info.Protect & (DWORD{PAGE_WRITECOMBINE} | DWORD{PAGE_NOCACHE})) != 0;
}

void skip(Skips& tally, const MEMORY_BASIC_INFORMATION& info, Span searched)
{
    const unsigned char* begin = (const unsigned char*)info.BaseAddress;
    const unsigned char* end = begin + info.RegionSize;
    if (begin < searched.from) begin = searched.from;
    if (end > searched.to) end = searched.to;
    tally.regions++;
    if (end > begin) tally.bytes += (SIZE_T)(end - begin);
}

void say_skipped(const char* what, const Skips& tally)
{
    if (tally.regions) emit("%s\t%d\t%zu\n", what, tally.regions, tally.bytes);
}

// read: raw bytes at an address, as hex.
void cmd_read(const unsigned char* address, unsigned count)
{
    // Quietly returning less than was asked makes the caller think he has everything.
    if (count > 65536) { emit("error: at most 65536 bytes per call\n"); return; }
    if (!readable(address, count)) { emit("error: unreadable\n"); return; }
    buf_hex(address, count);
    emit("\n");
}

// find: a byte pattern in the full memory of the game, from the inside. From outside, the same
// search costs minutes because every byte has to go through a pipe; here only the answer is left.
// Meant for research: take a sentence that is certainly on screen and see where it lives.
void cmd_find(const char* rest, Span span)
{
    unsigned char pattern[128];
    int length = 0;
    const char* p = rest;
    while (*p == ' ') p++;
    while (*p && length < (int)sizeof(pattern)) {
        const int high = digit_value(p[0]);
        const int low = high < 0 ? -1 : digit_value(p[1]);
        if (low < 0) break;                                     // two digits, always
        pattern[length++] = static_cast<unsigned char>(high * 16 + low);
        p += 2;
        while (*p == ' ') p++;
    }
    if (*p && length == (int)sizeof(pattern)) { emit("error: pattern longer than %d bytes\n", (int)sizeof(pattern)); return; }
    if (*p) { emit("error: not a hex byte: %.40s\n", p); return; }
    if (length == 0) { emit("error: empty search pattern\n"); return; }
    const int LIMIT = 200;

    SYSTEM_INFO base;
    GetSystemInfo(&base);
    const unsigned char* pointer = (const unsigned char*)base.lpMinimumApplicationAddress;
    const unsigned char* end_at = (const unsigned char*)base.lpMaximumApplicationAddress;
    if (span.from) pointer = span.from;
    if (span.to && span.to < end_at) end_at = span.to;

    const Span searched = {pointer, end_at};
    int found = 0, reported = 0, skipped = 0;
    Skips own = {0, 0};
    Skips slow = {0, 0};
    while (pointer < end_at) {
        MEMORY_BASIC_INFORMATION info;
        if (!VirtualQuery(pointer, &info, sizeof(info))) break;
        const unsigned char* next_item = (const unsigned char*)info.BaseAddress + info.RegionSize;

        bool usable = info.State == MEM_COMMIT &&
                         !(info.Protect & PAGE_GUARD) &&
                         (info.Protect & READABLE);
        if (usable && own_stack(info)) { skip(own, info, searched); usable = false; }
        if (usable && uncached(info)) { skip(slow, info, searched); usable = false; }
        if (usable) {
            // A match may start at every place up to the one where it ends with the region or the
            // stretch, that place included: `stop` stands one past it.
            const unsigned char* begin = (const unsigned char*)info.BaseAddress;
            const unsigned char* stop = next_item - length + 1;
            if (begin < pointer) begin = pointer;
            if (stop > end_at - length + 1) stop = end_at - length + 1;
            // memchr jumps in large strides to the next candidate. Comparing byte by byte is ten times
            // slower here: measured 28 July 2026, a naive loop over this memory took longer than
            // five minutes.
            __try {
                const unsigned char* q = begin;
                while (q < stop) {
                    const unsigned char* hit =
                        (const unsigned char*)memchr(q, pattern[0], (size_t)(stop - q));
                    if (!hit) break;
                    if (memcmp(hit, pattern, (size_t)length) == 0) {
                        found++;
                        if (reported < LIMIT) {
                            emit("t\t%llx\n", (unsigned long long)hit);
                            reported++;
                        }
                    }
                    q = hit + 1;
                }
            } __except (access_violation(GetExceptionCode())) {
                skipped++;
            }
        }
        pointer = next_item;
    }
    say_skipped("own stack", own);
    say_skipped("uncached", slow);
    emit("done\t%d\treported\t%d\tskipped\t%d\n", found, reported, skipped);
    // The list stops at LIMIT; more hits than that is an error after the list, so nobody takes the
    // first two hundred for all of them.
    if (found > reported) emit("error: %d hits and only the first %d listed; narrow the search\n", found, reported);
}

// readmany: one command, many addresses. Thousands of characters meant thousands of separate
// reads of about 0.7 ms each (measured 27 July 2026, product/engine/channel.py); this turns those into
// one answer.
void cmd_readmany(const char* rest)
{
    unsigned long long count = 0, address = 0;
    const char* p = rest;
    if (!take(&p, 'u', &count)) {
        emit("error: readmany <count> <address> <address> ...\n");
        return;
    }
    if (count > 65536) { emit("error: at most 65536 bytes per address\n"); return; }
    int done = 0;
    while (take(&p, 'x', &address)) {
        const unsigned char* q = as_pointer<const unsigned char*>(address);
        if (!readable(q, count)) {
            emit("l\t%llx\tunreadable\n", address);
        } else {
            emit("l\t%llx\t", address);
            buf_hex(q, count);
            emit("\n");
        }
        done++;
    }
    if (!all_read(p)) { emit("error: not an address: %.40s\n", p); return; }
    emit("done\t%d\n", done);
}
