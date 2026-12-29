"""Sites du banc t6040-halt, comparés dans les ELF bruts des images épinglées."""
import os
import sys

_profile = None
_mixed = False
_timer = False
TIMER_PARK = os.environ.get("OB_TIMER_PARK") == "1"

# Points PSCI et SMP déplacés dans le binaire t6040-timer épinglé.
_TIMER = {
    0x1164: 0x117c if TIMER_PARK else 0x1174, 0x18e5c: 0x18e80,
    0x189e4: 0x18a08, 0x18afc: 0x18b20, 0x18c58: 0x18c7c,
    0x1f9a8: 0x1fe58, 0x224d8: 0x22b90, 0x40088: 0x4091c, 0x46c6c: 0x480e8,
    0x597b0: 0x5ac30, 0x597cc: 0x5ac50, 0x59800: 0x5ac84,
    0x59820: 0x5acac, 0x5982c: 0x5acbc, 0x59834: 0x5acc4,
    0x77c30: 0x790cc, 0x4ff98: 0x794d4, 0x77e60: 0x79578, 0x77ea4: 0x795bc,
}

MULTI = os.environ.get("OB_UC_IPI") == "multi"
if MULTI:
    _TIMER.update({
        0x224d8: 0x22e00, 0x40088: 0x40c70, 0x46c6c: 0x4844c,
        0x597b0: 0x5af94, 0x597cc: 0x5afb4, 0x59800: 0x5afe8,
        0x59820: 0x5b010, 0x5982c: 0x5b020, 0x59834: 0x5b028,
        0x77c30: 0x7b188, 0x4ff98: 0x7b590, 0x77e60: 0x7b634, 0x77ea4: 0x7b678,
    })


# Le profil WinPE est construit sur multi, avec des déplacements distincts
# dans le texte SMP et les sections de laboratoire. ELF brut du manifeste NT.
WINPE = MULTI and os.environ.get('OB_UC_WINPE') == '1'
WINPE_USB = WINPE and os.environ.get('OB_UC_WINPE_USB') == '1'
if WINPE_USB:
    # ELF brut de la variante avec le SPI 857, vérifié séparément.
    _TIMER.update({
        0x46c6c: 0x48318,
        0x597b0: 0x5ae60, 0x597cc: 0x5ae80, 0x59800: 0x5aeb4,
        0x59820: 0x5aedc, 0x5982c: 0x5aeec, 0x59834: 0x5aef4,
        0x4ff98: 0x7bbd4, 0x77e60: 0x7bc78, 0x77ea4: 0x7bcbc,
    })
elif WINPE:
    _TIMER.update({
        0x46c6c: 0x4831c,
        0x597b0: 0x5ae64, 0x597cc: 0x5ae84, 0x59800: 0x5aeb8,
        0x59820: 0x5aee0, 0x5982c: 0x5aef0, 0x59834: 0x5aef8,
        0x4ff98: 0x7bae4, 0x77e60: 0x7bb88, 0x77ea4: 0x7bbcc,
    })


def use_rendezvous(*, quarantine=False, parallel=False, inflight=False, mixed=False, timer=False):
    # Chaque lancement choisit son image avant de construire les tables de hooks.
    global _profile, _mixed, _timer
    if _profile or 'mu_handoff' in sys.modules:
        raise RuntimeError('profil EL2 déjà chargé')
    _timer = timer
    _mixed = mixed or timer
    if inflight or _mixed:
        _profile = 'inflight'
    else:
        _profile = 'parallel' if parallel else 'quarantine' if quarantine else 'rendezvous'


def init_callback(entry):
    if _timer and WINPE:
        return 0x7ba9c if WINPE_USB else 0x7b9ac
    if _timer:
        return 0x7b458 if MULTI else 0x7939c
    return mixed_site(0x78340) if _profile == 'inflight' else entry


def mixed_site(pc):
    # Différence entre les ELF inflight et mixed. La nouvelle boucle est
    # dans hv_rendezvous. L’alignement du vGIC absorbe le décalage suivant.
    if _mixed and 0x190e8 <= pc < 0x7c000:
        return pc + (0x18 if pc < 0x40980 else 0x20)
    return pc


def site(offset):
    if _timer and offset in _TIMER:
        return _TIMER[offset]
    if offset in (0x189e4, 0x18afc, 0x18c58):
        return offset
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
