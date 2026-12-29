/* Tester le protocole et la saisie avec des lignes synthétiques, sans WIM. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#define OB_INTERACTIVE
#include "../port/winpe_keys.c"

static const char *commands[] = {"ver", "cd", "dir /b cmd.exe", "echo openboot 29", "ver"};
static const char *answers[] = {"Microsoft Windows [Version 10.0.26100.1]",
    "X:\\Windows\\System32", "cmd.exe", "openboot 29", "Microsoft Windows [Version 10.0.26100.1]"};
static int in, out;
static unsigned writes, replies, offset;
enum Case { FIVE, QUIT, NO_DATA, DISPLACED, TRUNCATED, BAD_ECHO, TWO_ROWS, REJECT, LOST };
static enum Case mode;

Handle GetStdHandle(uint32_t n) { return n == (uint32_t)-10 ? &in : &out; }
uint32_t GetEnvironmentVariableA(const char *name, char *rc, uint32_t len)
{
    assert(!strcmp(name, "OB_WPEINIT_RC") && len >= 2);
    strcpy(rc, "0");
    return 1;
}

int GetConsoleMode(Handle h, uint32_t *flags)
{
    assert(h == &in || h == &out);
    *flags = 6;
    return 1;
}

void Sleep(uint32_t n) { assert(n == 250 || n == 500 || n == 2000 || n == 3500); }

static int moved;
int GetConsoleScreenBufferInfo(Handle h, Screen *s)
{
    assert(h == &out);
    s->size.x = 120;
    s->cursor.x = 20;
    s->cursor.y = 2 + writes * 4 + moved;
    return 1;
}

int ReadConsoleOutputCharacterW(Handle h, uint16_t *dst, uint32_t width,
                                Coord pos, uint32_t *read)
{
    assert(h == &out && width == 120);
    int dy = 2 + 4*(int)writes - pos.y;
    char echo[100];
    const char *row = "";
    if (dy == 0 || moved) row = PROMPT;
    else if (dy == 4) {
        snprintf(echo, sizeof(echo), "%s%s", PROMPT, commands[writes-1]);
        row = mode == BAD_ECHO ? PROMPT : echo;
    } else if (dy == 2 || (dy == 1 && mode == TWO_ROWS)) row = answers[writes-1];
    for (unsigned i = 0; i < width; ++i) dst[i] = i < strlen(row) ? row[i] : ' ';
    *read = width;
    return 1;
}

static unsigned exchange(unsigned request)
{
    if (request < 0x100) {
        assert(replies == writes && writes < 5);
        if (mode == NO_DATA) return 0;
        if (mode == QUIT && writes) return 255;
        if (mode == DISPLACED) moved = 1;
        if (mode == LOST) return 256;
        return commands[writes][request];
    }
    assert(writes == replies + 1);
    if (request == 0x200) {
        assert(offset == strlen(answers[replies]));
        if (mode == REJECT) return 0;
        ++replies;
        offset = 0;
    } else {
        assert(request == (0x100u | (unsigned)answers[replies][offset]));
        ++offset;
    }
    return 1;
}

int WriteConsoleInputW(Handle h, const Key *events, uint32_t n, uint32_t *sent)
{
    assert(h == &in && writes == replies);
    const char *text = commands[writes];
    assert(n == 2*(strlen(text)+1));
    for (unsigned i = 0; i < n; ++i) {
        const Key *k = events+i;
        char c = text[i/2] ? text[i/2] : '\r';
        assert(k->type == 1 && k->down == !(i%2) && k->repeat == 1 && k->character == c);
        assert(k->vk && k->scan && !k->controls);
        if (c == '/') assert(k->vk == 191 && k->scan == 53);
        if (c == '.') assert(k->vk == 190 && k->scan == 52);
    }
    ++writes;
    *sent = n - (mode == TRUNCATED);
    return 1;
}

int main(void)
{
    static const unsigned expected[] = {0, 0, 7, 2, 3, 4, 5, 5, 7};
    for (mode = FIVE; mode <= LOST; ++mode) {
        writes = replies = offset = moved = 0;
        assert(result() == (RESULT | expected[mode]));
        if (mode == FIVE) assert(writes == 5 && replies == 5);
        else if (mode == QUIT) assert(writes == 1 && replies == 1);
        else assert(writes <= 1 && replies == 0);
    }
    const char *denied[] = {"echo off", "echo on", "echo x&y", "echo a>", "cd ..",
                            "dir", "echo a\n", "echo  ", "echo a ", "echo  a", "exit"};
    for (unsigned i = 0; i < sizeof(denied)/sizeof(*denied); ++i)
        assert(!allowed(denied[i], strlen(denied[i])));
    puts("9 scénarios de session et 11 lignes interdites vérifiés");
    return 0;
}
