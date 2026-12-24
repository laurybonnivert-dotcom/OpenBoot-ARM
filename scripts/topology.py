"""Relevé macOS filtré et générateur ACPI pour simulation J614s uniquement."""
import json
import re
import sys
from pathlib import Path
from probe import node, number, label, read
from mu_volume import GIC42

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / 'tests/j614s-cpus.json'


def collect():
    root = read('-rd1', '-c', 'IOPlatformExpertDevice')
    if label(root, 'compatible') != 'J614sAP' or number(node('chosen'), 'chip-id') != 0x6040:
        raise ValueError('J614sAP T6040 attendu')
    tree = read('-p', 'IODeviceTree', '-n', 'cpus', '-r')
    result = []
    for name in re.findall(r'\b(cpu\d+)@[0-9a-fA-F]+\s', tree):
        data = node(name)
        if name != 'cpu%d' % number(data, 'cpu-id'):
            raise ValueError(f'nom de nœud inattendu {name}')
        logical = int(re.search(r'"logical-cpu-id" = (\d+)', data)[1])
        result.append(dict(logical=logical, cpu_id=number(data,'cpu-id'),
                           cluster=number(data,'cluster-id'), kind=label(data,'cluster-type'),
                           reg=number(data,'reg')))
    return sorted(result, key=lambda x:x['logical'])


def validate(rows):
    if len(rows) != 12:
        raise ValueError('nombre de CPU')
    for i, row in enumerate(rows):
        cluster, core = divmod(i, 4)
        expected = dict(logical=i, cpu_id=i if i<8 else i+2, cluster=cluster,
                        kind='P' if cluster else 'E', reg=(cluster<<8)|core)
        if row != expected:
            raise ValueError(f'profil J614s non reconnu au CPU logique {i}')


def cpu_tables(mu):
    rows = json.loads(FIXTURE.read_text())
    validate(rows)
    base = mu/'Silicon/Apple/T810XFamilyPkg/AcpiTables'
    madt = (base/'MADT_Static.aslc').read_text()
    pptt = (base/'PPTT.aslc').read_text()
    # Synthetic guest affinities. No physical MPIDR or PMU IRQ is inferred.
    entries = []
    for row in rows:
        i, c = row['logical'], row['cluster']
        p = int(row['kind']=='P')
        entries.append(f'    EFI_ACPI_6_3_GICC_STRUCTURE_INIT({i}, {i}, GET_MPIDR(0, {p}, {c}, {i%4}), '
                       f'EFI_ACPI_6_3_GIC_ENABLED, 0, 0, 0, 0, 25, 0, {p}, 0),')
    start = madt.index('    // Format: EFI_ACPI_6_3_GICC_STRUCTURE_INIT')
    end = madt.index('},\nEFI_ACPI_6_0_GIC_DISTRIBUTOR_INIT',start)
    madt = madt[:start]+'\n'.join(entries)+'\n'+madt[end:]
    if madt.count('0xF20000000') != 1 or pptt.count('CLUSTER_INIT(DieId, 1),') != 1:
        raise ValueError('source Mu inattendue')
    pptt, count = re.subn(r'#define CLUSTER_COUNT\s+2\b','#define CLUSTER_COUNT 3',pptt)
    if count!=1:
        raise ValueError('nombre de clusters inattendu')
    pptt = pptt.replace('CLUSTER_INIT(DieId, 1),','CLUSTER_INIT(DieId, 1), CLUSTER_INIT(DieId, 2),')
    return madt, pptt


def generate(mu, out):
    madt, pptt = cpu_tables(mu)
    madt = madt.replace('0xF20000000', hex(GIC42[2]))
    madt = madt.replace('FixedPcdGet32 (PcdGicRedistributorsBase)',
                        'FixedPcdGet64 (PcdGicRedistributorsBase)')
    (out/'pptt.aslc').write_text(pptt)
    (out/'madt.aslc').write_text(madt)
    header = out/'values.h'
    values = header.read_text()
    for key,value in [('CoreCount',12),('GicDistributorBase',f'{GIC42[0]:#x}ULL'),
                      ('GicRedistributorsBase',f'{GIC42[1]:#x}ULL')]:
        values,n = re.subn(rf'(?m)^#define _PCD_VALUE_Pcd{key} .+$',f'#define _PCD_VALUE_Pcd{key} {value}',values)
        if n!=1:
            raise ValueError(key)
    header.write_text(values)


if __name__ == '__main__':
    if sys.argv[1:] == ['--probe']:
        rows = collect()
        validate(rows)
        print(json.dumps(rows, indent=2))
    elif len(sys.argv)==3:
        generate(Path(sys.argv[1]), Path(sys.argv[2]))
    else:
        sys.exit('topology.py --probe | MU_TREE OUTPUT_DIR')
