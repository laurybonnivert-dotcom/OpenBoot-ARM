/* Console simulée, sans système Windows ni clavier hôte. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "../port/winpe_keys.c"

enum Scenario {
    OK, NO_INPUT, STARTING, BUSY, FLICKER, SHORT_READ, TOO_WIDE, BAD_CURSOR,
    WRITE_FAILED, PARTIAL, NO_ECHO, OLD_VERSION, BAD_SUFFIX, NO_RETURN
};
static enum Scenario scenario;
static int writes, waits, input_id, output_id;
static const char *rc;

uint32_t GetEnvironmentVariableA(const char *name, char *out, uint32_t size)
{
    assert(!strcmp(name, "OB_WPEINIT_RC"));
    if (!rc) return 0;
    assert(strlen(rc) < size);
    strcpy(out, rc);
    return (uint32_t)strlen(rc);
}

Handle GetStdHandle(uint32_t n)
{
    assert(n == (uint32_t)-10 || n == (uint32_t)-11);
    return n == (uint32_t)-10 ? &input_id : &output_id;
}

int GetConsoleMode(Handle h, uint32_t *mode)
{
    assert(h == &input_id || h == &output_id);
    *mode = scenario == NO_INPUT ? 0 : 6;
    return 1;
}

int GetConsoleScreenBufferInfo(Handle h, Screen *s)
{
    assert(h == &output_id);
    s->size.x = scenario == TOO_WIDE ? 256 : 120;
    s->cursor.x = scenario == BAD_CURSOR ? 19 : 20;
    s->cursor.y = writes && scenario != NO_RETURN ? 6 : 2;
    if (scenario == FLICKER && waits % 2 == 0) ++s->cursor.y;
    return 1;
}

int ReadConsoleOutputCharacterW(Handle h, uint16_t *dst, uint32_t width,
                                Coord pos, uint32_t *n)
{
    assert(h == &output_id && pos.x == 0 && width == 120);
    const char *row = "";
    if (!writes) {
        row = scenario == STARTING ? PROMPT "wpeinit" :
              scenario == BUSY ? PROMPT "dir" : PROMPT;
    } else if (pos.y == 2) {
        row = scenario == NO_ECHO ? PROMPT : PROMPT "ver";
    } else if (pos.y == 4) {
        row = scenario == OLD_VERSION ? "Microsoft Windows [Version 10.0.22621]" :
              scenario == BAD_SUFFIX ? "Microsoft Windows [Version 10.0.26100.]" :
              "Microsoft Windows [Version 10.0.26100.1]";
    } else if (pos.y == 6) {
        row = PROMPT;
    }
    for (uint32_t i = 0; i < width; ++i)
        dst[i] = i < strlen(row) ? row[i] : ' ';
    *n = width - (scenario == SHORT_READ);
    return 1;
}

int WriteConsoleInputW(Handle h, const Key *records, uint32_t n, uint32_t *sent)
{
    static const char characters[] = "ver\r";
    static const char codes[] = "VER\r";
    static const int scans[] = {47, 18, 19, 28};
    assert(h == &input_id && n == 8 && waits >= 2 && !writes);
    ++writes;
    for (unsigned i = 0; i < n; ++i) {
        const Key *k = &records[i];
        assert(k->type == 1 && k->down == !(i % 2) && k->repeat == 1);
        assert(k->vk == codes[i/2] && k->scan == scans[i/2]);
        assert(k->character == characters[i/2] && !k->controls);
    }
    *sent = scenario == PARTIAL ? 7 : n;
    return scenario != WRITE_FAILED;
}

void Sleep(uint32_t delay)
{
    assert(delay == 500 || delay == 3500 || delay == 2000);
    ++waits;
    assert(waits <= 240);
}

int main(void)
{
    static const unsigned expected[] = {0, 1, 2, 2, 2, 2, 2, 2, 3, 3, 4, 5, 5, 6};
    for (scenario = OK; scenario <= NO_RETURN; ++scenario) {
        writes = waits = 0;
        unsigned result = exercise();
        if (result != expected[scenario])
            fprintf(stderr, "Scénario %d, résultat %u attendu %u\n", scenario, result, expected[scenario]);
        assert(result == expected[scenario]);
        assert(writes == (scenario == OK || scenario >= WRITE_FAILED));
    }
    scenario = OK;
    writes = waits = 0;
    rc = "0";
    assert(result() == RESULT);
    writes = waits = 0;
    rc = "1";
    assert(result() == (RESULT | 0x10));
    writes = waits = 0;
    rc = NULL;
    assert(result() == (RESULT | 0x20));
    puts("14 scénarios de clavier et 3 contrôles du retour de wpeinit vérifiés");
    return 0;
}
