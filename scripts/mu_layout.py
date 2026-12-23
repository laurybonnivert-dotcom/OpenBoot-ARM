"""Sites du banc t6040-halt, comparés dans les ELF bruts des images épinglées."""
import sys

_profile = None
_mixed = False


def use_rendezvous(*, quarantine=False, parallel=False, inflight=False, mixed=False):
    # Chaque lancement choisit son image avant de construire les tables de hooks.
    global _profile, _mixed
    if _profile or 'mu_handoff' in sys.modules:
        raise RuntimeError('profil EL2 déjà chargé')
    _mixed = mixed
    if inflight or mixed:
        _profile = 'inflight'
    else:
        _profile = 'parallel' if parallel else 'quarantine' if quarantine else 'rendezvous'


def init_callback(entry):
    return mixed_site(0x78340) if _profile == 'inflight' else entry


def mixed_site(pc):
    # Différence entre les ELF inflight et mixed. La nouvelle boucle est
    # dans hv_rendezvous. L’alignement du vGIC absorbe le décalage suivant.
    if _mixed and 0x190e8 <= pc < 0x7c000:
        return pc + (0x18 if pc < 0x40980 else 0x20)
    return pc


def site(offset):
    return mixed_site(_site(offset))


def _site(offset):
    """Traduire les sites des sondes. Exclure les données en lecture seule et la RAM du banc."""
    if not _profile:
        return offset
    quarantine = _profile in ('quarantine', 'parallel', 'inflight')
    if _profile == 'inflight':
        shifts = {0x4ff98: 0x78478, 0x77e60: 0x7851c, 0x77ea4: 0x78560}
        if offset in shifts:
            return shifts[offset]
    if _profile in ('parallel', 'inflight') and 0x40560 <= offset < 0x78000:
        # La boucle de réception charge la cible avec LDAR puis contrôle
        # la réservation avant BLR. Les six points ne se déplacent pas ensemble.
        receiver = {0x597b0: 0x59bd4, 0x597cc: 0x59bf4, 0x59800: 0x59c28,
                    0x59820: 0x59c50, 0x5982c: 0x59c60, 0x59834: 0x59c68}
        if offset in receiver:
            return receiver[offset]
        changes = {0x77c30: 0x78070, 0x77e60: 0x78410, 0x77ea4: 0x78454}
        if offset in changes:
            return changes[offset]
        if offset < 0x597b0:
            return offset + 0x420
        if 0x59848 <= offset < 0x5a4b8:
            return offset + 0x434
        if 0x5a4b8 <= offset < 0x77ba0:
            return offset + 0x438
        raise ValueError(f'site SMP non vérifié {offset:#x}')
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
