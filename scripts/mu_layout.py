"""Sites du banc t6040-halt, comparés dans les ELF bruts des images épinglées."""
import sys

_profile = None


def use_rendezvous(*, quarantine=False):
    # Chaque lancement choisit son image avant de construire les tables de hooks.
    global _profile
    if _profile or 'mu_handoff' in sys.modules:
        raise RuntimeError('profil EL2 déjà chargé')
    _profile = 'quarantine' if quarantine else 'rendezvous'


def site(offset):
    """Traduire les sites des sondes. Exclure les données en lecture seule et la RAM du banc."""
    if not _profile:
        return offset
    quarantine = _profile == 'quarantine'
    if offset == 0x1164:  # ob_stop_ipi
        return 0x1174 if quarantine else offset
    if 0x1b738 <= offset <= 0x22d60:
        if not quarantine:
            return offset + 0x208
        if offset == 0x1f9a8:  # entrée hv_exc_sync, avant la prise de verrou
            return 0x1fdac
        if offset <= 0x1f06c:
            return offset + 0x3d0
        if offset >= 0x1ff5c:
            return offset + 0x3fc
    if 0x238b4 <= offset < 0x78000:
        if not quarantine:
            return offset + 0x210
        return offset + (0x3e8 if offset < 0x40560 else 0x3e0)
    if 0x94000 <= offset <= 0xbb9160 and not 0x109908 <= offset < 0x109940:
        return offset + 0x4000
    raise ValueError(f'site non vérifié dans le profil {_profile} {offset:#x}')


def sites(*offsets):
    return tuple(map(site, offsets))


def text_size():
    return 0x7c000 if _profile else 0x78000
