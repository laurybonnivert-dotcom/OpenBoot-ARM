/* Scénario de laboratoire, USB 2 pleine vitesse, un emplacement et deux endpoints. */
#define ALIGNED __attribute__((aligned(64)))
static volatile UINT64 dcbaa[8] ALIGNED;
static volatile UINT32 input[40] ALIGNED, output[32] ALIGNED;
static volatile OB_TRB controlRing[32] ALIGNED, reports[16] ALIGNED;
static volatile UINT8 buffer[64] ALIGNED;
static UINT32 consumed, cursor;

static VOID Consume(VOID)
{
    XREG(0x44) = 24;
    XREG(0x1020) = 1;
    WritePair(0x1038, (UINTN)&events[++consumed] | 8);
    __asm__ volatile ("dsb sy" ::: "memory");
}

static BOOLEAN Event(UINT64 pointer, UINT32 type)
{
    __asm__ volatile ("dsb sy" ::: "memory");
    volatile OB_TRB *event = &events[consumed];
    return XREG(0x1020) == 1 && (XREG(0x1038) & 8) &&
        event->address == pointer && event->status == (1u << 24) && event->control == (type | 1);
}

static BOOLEAN Command(UINT32 index, UINT32 kind, UINT64 pointer)
{
    commands[index].address = pointer;
    commands[index].control = (kind << 10) | (kind == 9 ? 0 : 1u << 24) | 1;
    __asm__ volatile ("dsb sy" ::: "memory");
    XREG(0x2000) = 0;
    if (!Event((UINTN)&commands[index], (33u << 10) | (1u << 24))) return FALSE;
    Consume();
    return TRUE;
}

static BOOLEAN Request(UINT8 type, UINT8 request, UINT16 value, UINT16 length)
{
    volatile OB_TRB *setup = &controlRing[cursor++];
    setup->address = type | ((UINT64)request << 8) | ((UINT64)value << 16) | ((UINT64)length << 48);
    setup->status = 8;
    setup->control = (2u << 10) | 65 | (length ? 3u << 16 : 0);
    if (length) {
        volatile OB_TRB *data = &controlRing[cursor++];
        data->address = (UINTN)buffer;
        data->status = length;
        data->control = (3u << 10) | (1u << 16) | 1;
    }
    volatile OB_TRB *status = &controlRing[cursor++];
    status->control = (4u << 10) | 33 | (length ? 0 : 1u << 16);
    __asm__ volatile ("dsb sy" ::: "memory");
    XREG(0x2004) = 1;
    if (!Event((UINTN)status, (32u << 10) | (1u << 16) | (1u << 24))) return FALSE;
    Consume();
    return TRUE;
}

static BOOLEAN EnumerateKeyboard(VOID)
{
    Consume(); // No-Op
    if (!(XREG(0x440) & 1)) return FALSE;
    XREG(0x440) = 0x210;
    if ((XREG(0x440) & 0x200003) != 0x200003 ||
        !Event(1u << 24, 34u << 10)) return FALSE;
    XREG(0x440) = 0x200200;
    Consume();
    if (!Command(1, 9, 0)) return FALSE;
    dcbaa[1] = (UINTN)output;
    input[1] = 3;
    input[8] = (1u << 27) | (1u << 20);
    input[9] = 1u << 16;
    input[17] = (64u << 16) | (4u << 3) | 6;
    input[18] = (UINT32)(UINTN)controlRing | 1;
    input[19] = (UINTN)controlRing >> 32;
    if (!Command(2, 11, (UINTN)input) || output[3] != ((2u << 27) | 1)) return FALSE;
    if (!Request(0x80, 6, 0x100, 18) || buffer[0] != 18 || buffer[1] != 1 ||
        buffer[7] != 64 || buffer[17] != 1) return FALSE;
    if (!Request(0x80, 6, 0x200, 9) || buffer[2] != 34 || buffer[3]) return FALSE;
    if (!Request(0x80, 6, 0x200, 34) || buffer[14] != 3 || buffer[15] != 1 ||
        buffer[16] != 1 || buffer[19] != 0x21 || buffer[24] != 0x22 ||
        buffer[29] != 0x81 || buffer[30] != 3 || buffer[31] != 8) return FALSE;
    if (!Request(0, 9, 1, 0) || !Request(0x81, 6, 0x2100, 9) ||
        buffer[1] != 0x21 || buffer[7] != 63 || buffer[8]) return FALSE;
    if (!Request(0x81, 6, 0x2200, 63) || buffer[0] != 5 || buffer[1] != 1 ||
        buffer[2] != 9 || buffer[3] != 6 || buffer[62] != 0xc0) return FALSE;
    if (!Request(0x21, 11, 0, 0)) return FALSE;
    input[1] = 9;
    input[8] = (3u << 27) | (1u << 20);
    input[32] = 6u << 16;
    input[33] = (8u << 16) | (7u << 3) | 6;
    input[34] = (UINT32)(UINTN)reports | 1;
    input[35] = (UINTN)reports >> 32;
    input[36] = (8u << 16) | 8;
    if (!Command(3, 12, (UINTN)input) || output[3] != ((3u << 27) | 1)) return FALSE;

    for (UINTN i = 0; i < 2; ++i) {
        reports[i].address = (UINTN)buffer;
        reports[i].status = 8;
        reports[i].control = (1u << 10) | 33;
        __asm__ volatile ("dsb sy" ::: "memory");
        XREG(0x2004) = 3;
        if (!Event((UINTN)&reports[i], (32u << 10) | (3u << 16) | (1u << 24))) return FALSE;
        for (UINTN j = 0; j < 8; ++j)
            if (buffer[j] != (!i && j == 2 ? 0x19 : 0)) return FALSE;
        if (!i) Consume();
    }
    return TRUE; // Le rapport de relâchement sera acquitté sous interruption.
}
