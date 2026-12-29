/* Banc monocœur. Une seule ligne à la fois, sans accès aux périphériques.
 * Le moteur fournit les octets à la demande et reçoit la réponse lue.
 * Les coordonnées restent absolues dans le tampon de la console. */
#define MAX_TEXT 40
#define MAX_REQUESTS 16
#define MAX_ROWS 20

IMPORT int SetConsoleScreenBufferSize(Handle, Coord);
#define TAG 0x4f424b494f310000ull
#define REPLY 0x4f424b494f320000ull

#ifdef _WIN32
static unsigned exchange(unsigned request)
{
    register uint64_t word __asm__("x0") = TAG | request;
    __asm__ volatile("mrs %0, tpidrro_el0" : "+r"(word) :: "memory");
    return (word & ~255ull) == REPLY ? (unsigned)(word & 255) : 256;
}
#else
static unsigned exchange(unsigned request);
#endif

static int equal(const char *a, const char *b)
{
    while (*a && *a == *b) { ++a; ++b; }
    return *a == *b;
}

static int allowed(const char *cmd, unsigned n)
{
    if (equal(cmd, "ver") || equal(cmd, "cd") || equal(cmd, "dir /b cmd.exe") ||
        equal(cmd, "dir /b win*.exe") || equal(cmd, "dir /b wp*.exe") ||
        equal(cmd, "dir /b w*.exe"))
        return 1;
    if (n < 6 || n > 37 || cmd[5] == ' ' || cmd[n-1] == ' ') return 0;
    for (unsigned i = 0; i < 5; ++i)
        if (cmd[i] != "echo "[i]) return 0;
    for (unsigned i = 5; i < n; ++i) {
        char c = cmd[i];
        if (c != ' ' && !(c >= '0' && c <= '9') && !(c >= 'a' && c <= 'z'))
            return 0;
    }
    return !equal(cmd+5, "on") && !equal(cmd+5, "off");
}

static void pair(Key *k, char c)
{
    static const uint8_t scans[] = {
        30,48,46,32,18,33,34,35,23,36,37,38,50,49,24,25,16,19,31,20,22,47,17,45,21,44
    };
    uint16_t vk = c, scan = 0;
    if (c >= 'a' && c <= 'z') { vk = c-'a'+'A'; scan = scans[c-'a']; }
    else if (c >= '0' && c <= '9') scan = c == '0' ? 11 : c-'0'+1;
    else if (c == '*') { vk = 106; scan = 55; }
    else if (c == '/') { vk = 191; scan = 53; }
    else if (c == '.') { vk = 190; scan = 52; }
    else if (c == ' ') scan = 57;
    else if (c == '\r') scan = 28;
    k[0] = (Key){1,0,1,1,vk,scan,(uint16_t)c,0};
    k[1] = k[0];
    k[1].down = 0;
}

static unsigned submit(Handle input, Handle output, int start, const char *cmd, unsigned n)
{
    static Key records[2*(MAX_TEXT+1)];
    char expected[sizeof(PROMPT)+MAX_TEXT] = PROMPT;
    Screen s;
    uint32_t sent = 0, count = 2*(n+1);
    for (unsigned i = 0; i < n; ++i) {
        pair(&records[2*i], cmd[i]);
        expected[sizeof(PROMPT)-1+i] = cmd[i];
    }
    pair(&records[2*n], '\r');
    if (!prompt(output, &s) || s.cursor.y != start || s.cursor.x+(int)n >= s.size.x)
        return 2;
    /* Conserver l’écho et la réponse même si la fenêtre visible défile.
     * Agrandir seulement si la fin du tampon pourrait effacer la commande. */
    if (start + MAX_ROWS >= s.size.y) {
        if (!SetConsoleScreenBufferSize(output, (Coord){s.size.x, 512}) ||
            !prompt(output, &s) || s.cursor.y != start || start + MAX_ROWS >= s.size.y)
            return 8;
    }
    int top = s.window[1], width = s.size.x;
    if (!WriteConsoleInputW(input, records, count, &sent) || sent != count)
        return 3;
    for (unsigned attempt = 0; attempt < 120; ++attempt) {
        Sleep(500);
        if (!prompt(output, &s) || s.cursor.y <= start+1) continue;
        int scroll = s.window[1]-top;
        if (s.cursor.y > start+MAX_ROWS || s.size.x != width ||
            scroll < 0 || scroll > MAX_ROWS) return 8;
        if (!read_line(output, start, s.size.x) || !matches(expected, 0))
            return 4;
        unsigned lines = 0;
        for (int y = start+1; y < s.cursor.y; ++y) {
            if (!read_line(output, y, s.size.x)) return 5;
            if (!line[0]) continue;
            if (lines && exchange(0x201) != 1) return 5;
            ++lines;
            for (unsigned i = 0; line[i]; ++i) {
                if (line[i] < 32 || line[i] > 126 || exchange(0x100 | line[i]) != 1)
                    return 5;
            }
        }
        int end = s.cursor.y;
        if (!lines || !prompt(output, &s) || s.cursor.y != end ||
            s.size.x != width || s.window[1] != top+scroll) return 5;
        if (exchange(scroll ? 0x300u + scroll : 0x200u) != 1) return 5;
        return 0;
    }
    return 6;
}

static unsigned interact(Handle input, Handle output, int start)
{
    for (unsigned seq = 0; seq < MAX_REQUESTS; ++seq) {
        char cmd[MAX_TEXT+1];
        Screen s;
        unsigned c = 0;
        for (unsigned wait = 0; wait < 480 && !c; ++wait) {
            if (!prompt(output, &s) || s.cursor.y != start) return 2;
            c = exchange(0);
            if (!c) Sleep(250);
        }
        if (c == 255 && seq) return 0;
        unsigned n = 0;
        while (c && c <= 126 && n < MAX_TEXT) {
            cmd[n++] = (char)c;
            c = exchange(n);
        }
        cmd[n] = 0;
        if (c || !allowed(cmd, n)) return 7;
        unsigned rc = submit(input, output, start, cmd, n);
        if (rc) return rc;
        Sleep(500);
        if (!prompt(output, &s) || s.cursor.y <= start) return 2;
        start = s.cursor.y;
    }
    return 0;
}
