"""Read-only J614sAP inventory. Resolve registry references in memory only."""
import json
import re
from probe import label, node, number, read

ENDPOINTS = ('wlan', 'bluetooth-pcie', 'pcie-sdreader')
DARTS = ('dart-apcie0', 'dart-apcie1')
MAPPERS = ('mapper-apcie0-wlan', 'mapper-apcie0-bt', 'mapper-apcie1')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def cell(text, key):
    matches = re.findall(r'"' + re.escape(key) + r'" = <([0-9a-fA-F]{8})>', text)
    require(len(matches) == 1, 'cellule invalide ' + key)
    return int.from_bytes(bytes.fromhex(matches[0]), 'little')


def parent(text, name):
    """macOS may report both a device tree nub and an attached PCI device."""
    parents = set()
    for block in re.split(r'(?m)^\+-o ', text)[1:]:
        if not re.search(r'"device_type" = <"pcie-device">', block):
            continue
        require(label(block, 'name') == name, 'périphérique inattendu')
        parents.add(cell(block, 'iommu-parent'))
    require(len(parents) == 1 and 0 not in parents, 'parent ambigu ou absent ' + name)
    return parents.pop()


def children(name, depth):
    text = read('-p', 'IODeviceTree', '-r', '-n', name, '-d', str(depth))
    return re.findall(r'(?m)^([ |]*)\+-o ([a-zA-Z0-9_-]+)(?:@|\s)', text)


def bridges(rows):
    result = {}
    bridge = None
    for indent, name in rows:
        if len(indent) <= 2:
            bridge = int(name[-1]) if re.fullmatch(r'pci-bridge[01]', name) else None
        elif name in ENDPOINTS:
            require(bridge is not None, 'pont absent ' + name)
            require(result.setdefault(name, bridge) == bridge, 'pont ambigu ' + name)
    require(set(result) == set(ENDPOINTS), 'liste de périphériques incomplète')
    return result


def resolve(ports, mappers, parents):
    require(set(mappers) == set(MAPPERS), 'liste de mappers inattendue')
    index = {}
    for name, (dart, handle, reg) in mappers.items():
        require(handle and handle not in index, 'référence ambiguë')
        require(dart in DARTS, 'contrôleur inconnu')
        index[handle] = dict(dart=dart, mapper=name, mapper_reg=reg)
    result = {}
    for device in ENDPOINTS:
        ref = parents[device]
        require(ref in index, 'mapper non résolu ' + device)
        result[device] = dict(bridge=ports[device], **index[ref])
    return result


def collect():
    root = read('-rd1', '-c', 'IOPlatformExpertDevice')
    require(label(root, 'compatible') == 'J614sAP' and number(node('chosen'), 'chip-id') == 0x6040,
            'profil J614sAP T6040 attendu')
    aic = node('aic')
    interrupt = cell(aic, 'AAPL,phandle')
    require(interrupt != 0, 'référence AIC invalide')
    controllers = {}
    for name in ('apcie0', *DARTS, 'ans'):
        raw = node(name)
        require(cell(raw, 'interrupt-parent') == interrupt, 'parent IRQ différent ' + name)
        controllers[name] = label(raw, 'compatible')
    mappers = {}
    for dart in DARTS:
        for _, name in children(dart, 2):
            if name not in MAPPERS:
                continue
            require(name not in mappers, 'mapper dupliqué')
            data = node(name)
            require(label(data, 'device_type') == 'dart-mapper', 'type inattendu')
            mappers[name] = (dart, cell(data, 'AAPL,phandle'), cell(data, 'reg'))
    ports = bridges(children('apcie0', 3))
    devices = resolve(ports, mappers, {n: parent(node(n), n) for n in ENDPOINTS})
    sart = node('sart-ans')
    ref = cell(sart, 'AAPL,phandle')
    require(ref and cell(node('ans'), 'iommu-parent') == ref, 'parent ANS inattendu')
    return dict(interrupt_parent=label(aic, 'compatible'), controllers=controllers,
                devices=devices, ans_parent=dict(name='sart-ans',
                compatible=label(sart, 'compatible'), version=cell(sart, 'sart-version')))


if __name__ == '__main__':
    print(json.dumps(collect(), indent=2))
