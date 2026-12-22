# Machine de laboratoire · 21 décembre 2026

MacBook Pro 14 pouces novembre 2024, Mac16,8, cible J614s, compatible J614sAP, board-id 0x04. Apple M4 Pro, chip-id 0x6040, RAM 25 769 803 776 octets. Le nœud arm-io annonce arm-io,t6041. Ce champ ne remplace pas le chip-id lu dans chosen. La référence physique imprimée sur le PCB n’a pas été relevée.

Le nœud cpus indique 8 cœurs performance et 4 efficacité, trois clusters. Adresses observées en hexadécimal 0–3, 100–103, 200–203. max_cpus vaut 16, distinct des 12 nœuds actifs. Ces valeurs ne définissent ni les identifiants MPIDR invités ni la mémoire disponible après réservations.

Relevé filtré dans tests/j614s.json. Depuis la racine, `python3 -B scripts/probe.py > build/current.json && diff -u tests/j614s.json build/current.json`. Volume /Volumes/VM:IA monté sur /dev/disk16s1 à l’inspection, 466 Gio dont 340 disponibles. Ne jamais supposer le numéro de disque stable.

Relevé complémentaire du 22 décembre dans tests/j614s-cpus.json. Les quatre cœurs E ont les identifiants matériels 0 à 3, les deux clusters P utilisent 4 à 7 et 10 à 13. Les ID logiques 8 à 11 correspondent donc aux cpu-id 10 à 13 sur cette configuration seulement.

Le contrôleur apcie0 déclare quatre ports et 35 descripteurs. Seuls les ponts 0 et 1 ont été observés sous macOS lors du relevé. Voir [l’analyse PCIe](audit/pcie.md).

Le [relevé du 22 décembre](audit/iommu.md) confirme AIC v3, deux DART compatibles T8110 pour les ponts observés et un SART v3 pour l’ANS. Les références internes à IODeviceTree sont résolues en mémoire.
