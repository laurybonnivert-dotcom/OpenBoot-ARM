/* Banc WinPE ARM64. Clavier de test dans la console héritée de startnet.cmd.
 * Ni lecture du clavier hôte, ni interprétation d'arguments ou de scripts. */
#include <stdint.h>
#include <stddef.h>

typedef void *Handle;
typedef struct { int16_t x, y; } Coord;
typedef struct {
    Coord size, cursor;
    uint16_t attributes;
    int16_t window[4];
    Coord maximum;
} Screen;
typedef struct {
    uint16_t type, padding;
    int32_t down;
    uint16_t repeat, vk, scan, character;
    uint32_t controls;
} Key;

_Static_assert(sizeof(Key) == 20 && offsetof(Key, character) == 14, "INPUT_RECORD");
_Static_assert(sizeof(Screen) == 22 && sizeof(Coord) == 4, "CONSOLE_SCREEN_BUFFER_INFO");

#ifdef _WIN32
#define IMPORT __declspec(dllimport)
#else
#define IMPORT
#endif
IMPORT Handle GetStdHandle(uint32_t);
IMPORT uint32_t GetEnvironmentVariableA(const char *, char *, uint32_t);
IMPORT int GetConsoleMode(Handle, uint32_t *);
IMPORT int GetConsoleScreenBufferInfo(Handle, Screen *);
IMPORT int ReadConsoleOutputCharacterW(Handle, uint16_t *, uint32_t, Coord, uint32_t *);
IMPORT int WriteConsoleInputW(Handle, const Key *, uint32_t, uint32_t *);
IMPORT void Sleep(uint32_t);
IMPORT void ExitProcess(uint32_t);

#define RESULT 0x4f424b00u
#define COLUMNS 256
#define PROMPT "X:\\Windows\\System32>"
static uint16_t line[COLUMNS];
#ifndef OB_INTERACTIVE
static const Key keys[] = {
#define PRESS(v, s, c) {1,0,1,1,v,s,c,0}, {1,0,0,1,v,s,c,0}
    PRESS('V', 0x2f, 'v'), PRESS('E', 0x12, 'e'),
    PRESS('R', 0x13, 'r'), PRESS(13, 0x1c, '\r')
#undef PRESS
};
#endif

static int read_line(Handle output, int y, int width)
{
    uint32_t count = 0;
    if (y < 0 || width < 40 || width >= COLUMNS ||
        !ReadConsoleOutputCharacterW(output, line, width, (Coord){0, y}, &count) ||
        count != (uint32_t)width)
        return 0;
    while (count && line[count-1] == ' ')
        --count;
    line[count] = 0;
    return 1;
}

static int matches(const char *text, int version)
{
    size_t i = 0;
    for (; text[i]; ++i) {
        uint16_t a = line[i], b = text[i];
        if (a >= 'A' && a <= 'Z') a += 32;
        if (b >= 'A' && b <= 'Z') b += 32;
        if (a != b) return 0;
    }
    if (!version) return !line[i];
    if (line[i] == '.') {
        size_t digits = ++i;
        while (line[i] >= '0' && line[i] <= '9') ++i;
        if (i == digits) return 0;
    }
    return line[i] == ']' && !line[i+1];
}

static int prompt(Handle output, Screen *s)
{
    return GetConsoleScreenBufferInfo(output, s) &&
           s->cursor.x == (int)(sizeof(PROMPT)-1) &&
           read_line(output, s->cursor.y, s->size.x) && matches(PROMPT, 0);
}

#ifdef OB_INTERACTIVE
#include "winpe_interactive.h"
#endif

static unsigned exercise(void)
{
    Handle input = GetStdHandle((uint32_t)-10);
    Handle output = GetStdHandle((uint32_t)-11);
    uint32_t mode;
    Screen s;
    if (!GetConsoleMode(input, &mode) || (mode & 6) != 6 || !GetConsoleMode(output, &mode))
        return 1;

    int start = -1;
    for (unsigned attempt = 0; attempt < 120; ++attempt) {
        Sleep(500);
        if (!prompt(output, &s)) continue;
        int y = s.cursor.y;
        Sleep(3500);
        if (prompt(output, &s) && s.cursor.y == y) {
            start = y;
            break;
        }
    }
    if (start < 0) return 2;
#ifdef OB_INTERACTIVE
    unsigned rc = interact(input, output, start);
    Sleep(2000);
    return rc;
#else
    uint32_t sent = 0;
    if (!WriteConsoleInputW(input, keys, 8, &sent) || sent != 8)
        return 3;
    /* Exiger l'écho sur l'ancienne ligne, la version Windows entre les
     * deux invites, puis le curseur sur la nouvelle invite vide. */
    for (unsigned attempt = 0; attempt < 120; ++attempt) {
        Sleep(500);
        if (!prompt(output, &s) || s.cursor.y <= start+1 || s.cursor.y > start+8)
            continue;
        if (!read_line(output, start, s.size.x) || !matches(PROMPT "ver", 0))
            return 4;
        for (int y = start+1; y < s.cursor.y; ++y) {
            if (read_line(output, y, s.size.x) &&
                matches("Microsoft Windows [Version 10.0.26100", 1)) {
                Sleep(2000);
                return 0;
            }
        }
        return 5;
    }
    return 6;
#endif
}

static uint32_t result(void)
{
    /* startnet mémorise le code immédiatement après wpeinit. Une absence de
     * mesure ou un échec ne doivent pas empêcher le diagnostic de la saisie. */
    char rc[16];
    uint32_t n = GetEnvironmentVariableA("OB_WPEINIT_RC", rc, sizeof(rc));
    uint32_t init = !n || n >= sizeof(rc) ? 0x20 : (n == 1 && rc[0] == '0' ? 0 : 0x10);
    return RESULT | init | exercise();
}

#ifdef _WIN32
void entry(void)
{
    ExitProcess(result());
}
#endif
