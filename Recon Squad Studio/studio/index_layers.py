"""Validate journaled resource layers and recover the original index in memory."""
from contextlib import ExitStack
import hashlib
import json
import struct
from pathlib import Path

ACCESSORIES = 0xfffffff8
SHARED_FACE = 0xffffffe0
JOURNALS = {ACCESSORIES: 'AccessoryLoader', SHARED_FACE: 'PlayAsSharedFace'}


def _check(condition):
    if not condition:
        raise ValueError('Inconsistent resource index')


def _bounded(path, limit):
    _check(path.resolve() == path and path.stat().st_size <= limit)
    with path.open('rb') as f:
        data = f.read(limit + 1)
    _check(len(data) <= limit)
    return data


def _journal(game, owner):
    log = json.loads(_bounded(game / JOURNALS[owner] / 'journal.json', 4 << 20))
    added, replaced = log['added'], log['replaced']
    _check(isinstance(added, list) and isinstance(replaced, dict))
    _check(len(set(added)) == len(added) and not set(added).intersection(replaced))
    if owner == SHARED_FACE:
        _check(not added and set(replaced) == {'cc1f4861'})
    items = dict.fromkeys(added)
    for key, record in replaced.items():
        old = bytes.fromhex(record['entry'])
        _check(48 <= len(old) <= 4096 and struct.unpack_from('<Q', old, 8)[0] == len(old))
        _check(old[:8] == b'IDRK0000' and struct.unpack_from('<I', old, 36)[0] == int(key, 16))
        items[key] = old
    _check(len(items) <= 8192)
    return items


def _validate(game, release, root_size, root_hashes, mount_size, mount_hash, faces):
    folder = game / release
    table = _bounded(folder / 'root.rdx', mount_size + 8 * len(JOURNALS))
    _check(len(table) > mount_size and len(table) % 8 == 0)
    _check(hashlib.sha256(table[:mount_size]).hexdigest() == mount_hash)
    root = _bounded(folder / 'root.rdb', root_size + (4 << 20))
    # A layer's original base hash can predate a subsequent reinstall of
    # the other layer. Undo the disjoint edits together, then verify every
    # restored byte against the known base, including all record padding.
    original = bytearray(root[:32])
    pending = {}
    seen = set()
    with ExitStack() as stack:
        for offset in range(mount_size, len(table), 8):
            slot, flags, owner = struct.unpack_from('<HHI', table, offset)
            _check(slot == offset // 8 and flags == 0xffff and owner in JOURNALS and owner not in seen)
            seen.add(owner)
            container = folder / f'0x{owner:08x}.fdata'
            _check(container.resolve() == container)
            total = container.stat().st_size
            f = stack.enter_context(container.open('rb'))
            _check(f.read(16) == struct.pack('<8sII', b'PDRK0000', 16, 0))
            for key, old in _journal(game, owner).items():
                _check(key not in pending)
                pending[key] = (old, slot, f, total)
        i = 32
        count = added = 0
        prev = -1
        while i < len(root):
            size, = struct.unpack_from('<Q', root, i + 8)
            fid, = struct.unpack_from('<I', root, i + 36)
            _check(48 <= size <= len(root) - i and fid > prev)
            prev = fid
            count += 1
            end = i + ((size + 3) & ~3)
            key = '%08x' % fid
            if key not in pending:
                original.extend(root[i:end])
            else:
                old, slot, f, total = pending.pop(key)
                _check(fid not in faces and root[i:i + 8] == b'IDRK0000')
                ref, raw = struct.unpack_from('<QQ', root, i + 16)
                at, length, mount = struct.unpack_from('<IIH', root, i + size - 11)
                _check(ref == 13 and mount == slot and at >= 16 and not at % 16)
                _check(48 + raw <= length and at + length <= total)
                f.seek(at)
                h = f.read(48)
                _check(h[:8] == b'IDRK0000' and h[36:44] == root[i+36:i+44])
                _check(struct.unpack_from('<QQQ', h, 8) == (length, raw, raw))
                if old is None:
                    added += 1
                else:
                    original.extend(old)
                    original.extend(bytes(-len(old) % 4))
            i = end
    _check(not pending and i == len(root) and len(original) == root_size)
    _check(struct.unpack_from('<I', root, 16)[0] == count)
    struct.pack_into('<I', original, 16, count - added)
    _check(hashlib.sha256(original).hexdigest() in root_hashes)
    return table, root, bytes(original)


def read(game, release, root_info, root_hashes, mount_info, faces):
    try:
        return _validate(Path(game), release, root_info[0], root_hashes, *mount_info, faces)
    except (OSError, KeyError, TypeError, ValueError, struct.error, RecursionError) as exc:
        raise ValueError('Could not verify the game resource index. Finish installing Play As '
                         'Outfits and Accessory Loader before applying Studio, or choose '
                         'Original portraits.') from exc
