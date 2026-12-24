"""Générer les sources de laboratoire dans un dossier neuf, sans éditer Mu."""
import hashlib
import json
from pathlib import Path
import argparse
import tempfile

from mu_volume import GIC36, GIC42, GICC42
from topology import FIXTURE, validate, cpu_tables

FAMILY = Path('Silicon/Apple/T810XFamilyPkg')
MMIO = FAMILY/'Include/Library/T810XFamilyVirtualMemoryMapDefines.h'
DSC = FAMILY/'T810XFamilyPkg.dsc.inc'
MADT = FAMILY/'AcpiTables/MADT_Static.aslc'
PPTT = FAMILY/'AcpiTables/PPTT.aslc'
MEM = FAMILY/'Library/MemoryInitPeiLib/MemoryInitPeiLib.c'
DSDT = Path('Platform/MacBookAirMid2020Pkg/AcpiTables/DSDT.asl')
# Blobs de Mu 4ce521db. Vérifier également l'original dans la VM avant copie.
UART = Path('Silicon/Apple/AppleSiliconPkg/Library/AppleUartSerialPortLib/AppleUartSerialPortLib.c')
BLOBS = {MMIO: 'a882a2c5090b255ebf99e0c04af82d035c01a726',
         UART: '1ad7fb86977ee25ff09171e7db15ea5f6ba4cdec',
         DSC: '508eb0ced889f62781da044feb58f2ebc88b8a91',
         MADT: '61c8595f61dd7da39398c2e0edfbf13fd9812a02',
         PPTT: '9bae2405005b4e29b448475087c3c88fe378f98b',
         MEM: 'b9783058b2a6d786cee404bc4d9a5b06dd3b2b0a',
         DSDT: '546ae3d43fe1b6531cf35c0d49be12973bec9c85'}


def checked(tree, path):
    raw = (tree/path).read_bytes()
    if hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest() != BLOBS[path]:
        raise ValueError(f'Source Mu inattendue {path}')
    return raw.decode()


def high_layout(src):
    def replace(path, before, after):
        if src[path].count(before) != 1:
            raise ValueError(f'Plan Mu inattendu {path} {before}')
        src[path] = src[path].replace(before, after)

    for i, (low, high) in enumerate(zip(GIC36, GIC42, strict=True), 5):
        key = f'APPLE_CORE_SYSTEM_MMIO_RANGE_{i}_BASE '
        replace(MMIO, key+f'0x{low:X}', key+f'0x{high:X}')
    for name, low, high in [('Distributor', GIC36[0], GIC42[0]),
                            ('Redistributors', GIC36[1], GIC42[1]),
                            ('InterruptInterface', 0xf30000000, GICC42)]:
        key = f'.PcdGic{name}Base|'
        replace(DSC, key+hex(low), key+hex(high))
    replace(DSC, 'Must match CPU_IFACE_BASE_36_BIT in m1n1_windows/src/hv_vgic.c.',
            'Interface de compatibilité du profil OpenBoot 42 bits.')
    replace(MADT, 'FixedPcdGet32 (PcdGicRedistributorsBase)', 'FixedPcdGet64 (PcdGicRedistributorsBase)')
    replace(MADT, '0xF20000000', hex(GIC42[2]))


def profile(tree, out, *, uart=False, high=False):
    src = {path: checked(tree, path) for path in BLOBS
           if (uart or path != UART) and (high or path != MMIO)}
    if uart:
        # SerialDxe attend le nombre d’octets envoyés. Conserver le masque IRQ du demandeur.
        src[UART] = (src[UART]
                     .replace('UINTN NumberOfBytesToTransmit = NumberOfBytes;',
                              'BOOLEAN IrqEnabled = ArmGetInterruptState ();')
                     .replace('i < NumberOfBytesToTransmit', 'i < NumberOfBytes')
                     .replace('        NumberOfBytes--;\n', '')
                     .replace('    ArmEnableInterrupts();', '    if (IrqEnabled) ArmEnableInterrupts ();'))
    rows = json.loads(FIXTURE.read_text())
    validate(rows)
    src[MADT], src[PPTT] = cpu_tables(tree)
    for key, old, new in (('Core', 8, 12), ('Cluster', 2, 3)):
        before = f'.Pcd{key}Count|{old}|'
        if src[DSC].count(before) != 2:
            raise ValueError(key)
        src[DSC] = src[DSC].replace(before, f'.Pcd{key}Count|{new}|')

    # Le dernier bloc ASL de CLU1 sert de modèle, avec des NameSeg de 4 caractères.
    dsdt = src[DSDT]
    start = dsdt.index('            Device(CLU1)')
    end = dsdt.index('\n            }', start) + len('\n            }')
    third = dsdt[start:end].replace('Device(CLU1)', 'Device(CLU2)').replace('_UID, 0x2)', '_UID, 0x3)')
    for i in range(4, 8):
        third = third.replace(f'Device(CPU{i})', f'Device(CPU{i+4:X})')
        third = third.replace(f'_UID, {i})', f'_UID, {i+4})')
    src[DSDT] = dsdt[:end] + '\n\n' + third + dsdt[end:]

    # Un UID ACPI n'est pas le suffixe du nom de nœud ADT sur ce profil.
    ids = ', '.join(str(row['cpu_id']) for row in rows)
    loop = 'for(int i = 0; i < PcdGet32(PcdCoreCount); i++){'
    src[MEM] = src[MEM].replace(loop, '''// OpenBoot J614sAP, simulation uniquement
  STATIC CONST UINT32 AdtCpuIds[] = {''' + ids + '''};
  if (ARRAY_SIZE (AdtCpuIds) != PcdGet32 (PcdCoreCount)) return EFI_INVALID_PARAMETER;
  ''' + loop).replace('"/cpus/cpu%d", i);', '"/cpus/cpu%d", AdtCpuIds[i]);')
    if high:
        high_layout(src)
    out.mkdir()
    for path, data in src.items():
        dest = out/path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(data)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tree', type=Path)
    parser.add_argument('--uart', action='store_true')
    parser.add_argument('--gic42', action='store_true')
    args = parser.parse_args()
    dest = Path(tempfile.mkdtemp(dir='build', prefix='mu-profile.'))
    profile(args.tree, dest/'overlay', uart=args.uart, high=args.gic42)
    print(dest)
