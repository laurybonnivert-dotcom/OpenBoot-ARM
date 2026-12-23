#ifndef OB_AIC_RELAY_H
#define OB_AIC_RELAY_H
#include <stdint.h>

/* Modèle hors ligne. Une boîte par SPI de niveau, initialisée à zéro.
 * Le producteur fournit la route validée et le masque des UID admissibles.
 * Le destinataire sérialise la réservation du LR, son écriture et l'EOI. */
struct ob_relay {
    uint32_t token;
};

int ob_relay_offer(struct ob_relay *box, unsigned hw, unsigned spi, uint64_t affinity,
                   uint32_t eligible);
unsigned ob_relay_take(struct ob_relay *box, unsigned host, uint32_t eligible, unsigned lr,
                       unsigned count);
int ob_relay_eoi(struct ob_relay *box, unsigned host, unsigned spi, unsigned hw);
#endif
