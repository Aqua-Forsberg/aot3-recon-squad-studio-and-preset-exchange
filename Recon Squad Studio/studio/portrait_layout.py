"""Choose a portrait destination without replacing the Outfit Framework index.

A manifest binds the generated files to the portrait routes. It lets Studio
retire a prior accessory index even after another tool rebuilt the base.
Manifest contents never select a path for a file operation.
"""
import hashlib
import json
from pathlib import Path
import re
import struct
import zlib

import portrait_pack as pack

MANIFEST = Path('aot3mods/ScoutLooks/portrait-layout.json')
LOOSE = Path('mods/Scout Portraits/afbec60c')
_STANDALONE_150 = '29b28daabe3afd6a7d2b7ee7fbbd16390e1677ed6bca66dcee776a1377ac4b29'
_HEX = re.compile(r'[a-fA-F0-9]{8}')
_FILE = re.compile(r'([a-fA-F0-9]{8})(?:\.bin|\+.+\.patch)', re.I)


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _has_parent(path):
    # Sub-outfits use an existing outfit slot. An orphan cannot activate the builder.
    limit = 32 << 20
    try:
        with path.open('rb') as f:
            tag, version, n = struct.unpack('<8sII', f.read(16))
            if tag != b'A3OFPACK' or version != 2 or not 0 < n <= limit:
                raise ValueError
            d = zlib.decompressobj()
            raw = d.decompress(f.read(n), limit + 1)
            if not d.eof or d.unused_data or len(raw) > limit:
                raise ValueError
        meta = json.loads(raw)
        if meta['format'] != 2 or not re.fullmatch('[a-z0-9][a-z0-9-]{0,47}', meta['id']):
            raise ValueError
        return not meta.get('sub_of')
    except (ValueError, KeyError, TypeError, RecursionError, struct.error, zlib.error) as exc:
        raise ValueError(f'Check the Outfit Framework pack {path.name} or choose Original portraits.') from exc


def framework(game):
    # Standalone defers to the Mod Loader edition when both are installed.
    plugin = (game / 'plugins/outfit_framework.dll').is_file()
    dll = game / 'winmm.dll'
    if not plugin and not dll.is_file():
        return False
    root = game / 'aot3mods/outfits'
    # Previously used slots remain registered when a pack is removed.
    slots = [root / 'slots.json', root / 'slots.json.bak',
             game / 'aot3mods/mods/outfit-framework/slots.json']
    active = False
    for path in slots:
        if path.is_file():
            try:
                if path.stat().st_size > 1 << 20:
                    raise ValueError
                table = json.loads(path.read_bytes())['slots']
                active = any(table.get(str(n)) for n in range(6, 10))
                break
            except (TypeError, KeyError, AttributeError, ValueError, RecursionError) as exc:
                raise ValueError('Check slots.json in Outfit Framework or choose Original portraits.') from exc
    if not active and not any(_has_parent(p) for p in root.glob('*/*.pack') if p.is_file()):
        return False
    if plugin:
        raise ValueError('The Mod Loader edition of Outfit Framework takes precedence. '
                         'Choose Original portraits or use Outfit Framework standalone 1.5.0.')
    if dll.stat().st_size != 405504 or _sha(dll.read_bytes()) != _STANDALONE_150:
        raise ValueError('Automatic portraits require Outfit Framework standalone 1.5.0 '
                         'when outfit slots are in use. Choose Original portraits with this build.')
    return True


def loose_path(path):
    return (path.parent == LOOSE and path.suffix.lower() == '.bin' and _HEX.fullmatch(path.stem)
            and int(path.stem, 16) in pack._IDS)


def installed(game):
    folder = game / LOOSE
    if folder.resolve() != folder:
        raise ValueError('Unexpected loose portrait folder link.')
    if not folder.exists():
        return {}
    result = {}
    for path in folder.iterdir():
        part = path.relative_to(game)
        if not loose_path(part):
            continue
        if (path.resolve() != path or not path.is_file()
                or path.stat().st_size != pack._SIZE - pack._HEADER or len(result) >= 64):
            raise ValueError('Unexpected file in mods/Scout Portraits/afbec60c. Check that folder first.')
        result[LOOSE / part.name.lower()] = path.read_bytes()
    return result


def _occupied(game):
    # The framework reads the first 64 resources across all enabled mod folders.
    taken = []
    root = game / 'mods'
    if root.is_dir():
        for mod in root.iterdir():
            if mod.name.startswith('_') or not mod.is_dir():
                continue
            for folder in mod.iterdir():
                if not _HEX.fullmatch(folder.name) or not folder.is_dir():
                    continue
                for file in folder.iterdir():
                    m = _FILE.fullmatch(file.name)
                    if m and file.is_file() and not loose_path(file.relative_to(game)):
                        taken.append(int(m[1], 16))
    return taken


def capacity(game):
    taken = _occupied(game)
    return max(0, 64 - len(taken)), {pack._IDS[rid] for rid in taken if rid in pack._IDS}


def loose_build(game, icons):
    if not icons:
        return {}
    ids = {pack._resource_id(*key): key for key in icons if key in pack.SUPPORTED}
    if len(ids) != len(icons):
        raise ValueError('Invalid portrait target.')
    taken = _occupied(game)
    if ids.keys() & set(taken):
        raise ValueError('Another mod replaces a selected portrait in the mods folder. '
                         'Choose Original portraits or resolve the duplicate resource.')
    if len(taken) + len(ids) > 64:
        raise ValueError('Outfit Framework reads 64 loose files in total. '
                         'Choose Original portraits or reduce the number of replacements.')
    pack._stock(game)
    pack._checked(game, pack._UI)
    return {LOOSE / f'{rid:08x}.bin': pack._G1T + pack._encode(icons[key])
            for rid, key in sorted(ids.items())}


def manifest(files):
    return json.dumps({'version': 1, 'files': {p.as_posix(): _sha(data)
                       for p, data in files.items() if data is not None and p != MANIFEST}},
                      sort_keys=True, separators=(',', ':')).encode('ascii')


def valid(game, old, routes):
    loose = {p: d for p, d in old.items() if loose_path(p)}
    packed = [old[p] for p in pack.PATHS]
    if old[MANIFEST] is None:
        return not loose and pack.validate_override(game, *packed)
    if old[MANIFEST] != manifest(old):
        return False
    if loose:
        return (not any(d is not None for d in packed)
                and len(loose) == struct.unpack_from('<I', old[routes], 8)[0]
                and all(d.startswith(pack._G1T) for d in loose.values()))
    return (all(packed) and packed[0][pack._PACK_START:pack._PACK_START + 8] == b'IDRK0000'
            and packed[1].startswith(b'_DRK0000'))
