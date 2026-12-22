/* Modèle local de l'émetteur, sans accès matériel. Corps C fournis par test_mu_boot.py. */
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#define IN
#define EFIAPI
typedef size_t UINTN;
typedef uint8_t UINT8;
typedef bool BOOLEAN;

enum { UART_BASE = 0, UART_TRANSFER_STATUS = 16, UART_TX_BYTE = 32,
       UART_TRANSFER_STATUS_TXBE = 2 };
static bool irq;
static UINT8 output[4];
static size_t count, polls;

static bool ArmGetInterruptState(void) { return irq; }
static void ArmDisableInterrupts(void) { irq = false; }
static void ArmEnableInterrupts(void) { irq = true; }

static unsigned MmioRead32(unsigned address)
{
    assert(address == UART_TRANSFER_STATUS && !irq);
    /* Un cycle occupé devant chaque octet. */
    return ++polls % 2 ? 0 : UART_TRANSFER_STATUS_TXBE;
}

static void MmioWrite32(unsigned address, unsigned value)
{
    assert(address == UART_TX_BYTE && !irq && count < sizeof(output));
    assert(polls == 2 * (count + 1));
    output[count++] = (UINT8)value;
}

/* original */
/* patched */

int main(void)
{
    UINT8 data[] = {0x41, 0x00, 0xff, 0x0d};
    irq = false;
    assert(original(data, sizeof(data)) == 0);
    assert(count == sizeof(data) && !memcmp(data, output, count) && irq);
    for (unsigned enabled = 0; enabled < 2; ++enabled) {
        for (size_t n = 0; n <= sizeof(data); ++n) {
            irq = enabled;
            count = polls = 0;
            memset(output, 0, sizeof(output));
            assert(patched(data, n) == n);
            assert(count == n && polls == 2 * n && !memcmp(data, output, n));
            assert(irq == enabled);
        }
    }
    return 0;
}
