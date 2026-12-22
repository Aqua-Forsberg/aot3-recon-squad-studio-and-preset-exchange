"""Map each recruit to an available portrait texture.

The Steam build selects a portrait ID at 0x3408C20, maps it through
archive entry 290 and reads the layout in entry 614. Voice and model
selection use separate tables.
"""
import hashlib
import struct
from collections import Counter, defaultdict
from pathlib import Path
from zlib import crc32

import profiles
import roster
from decode_aot3_save import dec_archive


_HEADER = struct.Struct("<8sII")
_RECORD = struct.Struct("<IHHBBBBHH")
_ENTRY = struct.Struct("<QIIQQ")
_TABLES = {
    164: (0xF970955133D3D0C0, 41400, "6a97076607a202c2ad5d3a1cf865d3d4db58f725aa07a935095b3b27a9437b89"),
    290: (0xAB7D1C41D1854726, 1112, "e6d0cbcf730e7fdc43fd36a309774f5a6a1f91f061b27484e3724163c381a963"),
    556: (0x19AC2B9A07E46076, 200, "8683996b2010880e7c2c28032d114e2c3948b5040e08bb5d2f2960b05cae36f8"),
    557: (0x0D2C2D51BE4F8B4B, 150, "5515d3ce5b103f64f9856acaa4e12053125724873ea4c6124faa0463ced5d760"),
    562: (0x9538C1015B455E92, 5000, "d00e3f9951d1513723ee2f3a245e66800326199b904cd3223b4396962305195d"),
    614: (0x02A72E47D6404281, 28200, "d42c5f3be02941632025656bc29a486ff08cdd8af1f70e712f745e9251103a9f"),
}

# All eleven have a real entry in TexturePack_still_chara_face and are
# skipped by both the entire 50x50 selector matrix and the cast table.
# Other holes in that matrix include IDs with no texture pack binding.
SPARES = (239, 308, 328, 348, 368, 408, 418, 440, 462, 484, 506)
_MISSING = {(n, v) for n in range(200, 210) for v in (8, 39)} | {
    (n, v) for n in range(210, 216) for v in (15, 28)
}


def _read_tables(game):
    tables = {}
    with (game / "asset/archive/data0.arc").open("rb") as stream:
        if stream.read(32) != struct.pack("<IIQIIQ", 0x9186A482, 1, 32, 32, 690, 32):
            raise ValueError("Unsupported data0.arc header for scout portraits")
        for index, (tag, size, digest) in _TABLES.items():
            stream.seek(32 + index * 32)
            entry = stream.read(32)
            if len(entry) != 32:
                raise ValueError("Truncated portrait archive")
            fields = _ENTRY.unpack(entry)
            if fields[:4] != (tag, 0xFFFFFFFF, 0, size) or fields[4] % 32:
                raise ValueError(f"Unrecognized portrait table {index}")
            stream.seek(fields[4])
            data = stream.read(size)
            if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f"Modified or incompatible portrait table {index}")
            tables[index] = dec_archive(data, game)
    return tables


def _texture_key(number, variant):
    # 000_00 has key 0x70E8A7BF. Each digit adds its weight modulo 2^32.
    h, t, u = number // 100, number // 10 % 10, number % 10
    a, b = divmod(variant, 10)
    return (0x70E8A7BF + h*31 + t*31**2 + u*31**3 + a*31**5 + b*31**6) & 0xFFFFFFFF


def _textures(tables):
    keys = {_texture_key(n, v): (n, v)
            for n in (*range(127, 153), *range(200, 216), 992)
            for v in (range(40) if 200 <= n < 216 else (0,))
            if (n, v) not in _MISSING}
    out = {}
    for enum, (index,) in enumerate(struct.iter_unpack("<H", tables[290])):
        if index >= 2350:
            continue
        group, key, flags, tail = struct.unpack_from("<IIHH", tables[614], index * 12)
        if (group, flags, tail) == (0x2B49BEC8, 0xFFFF, 0) and key in keys:
            out[enum] = (index, keys[key])
    return out


def _selectors(tables):
    faces = [(*r[:3], r[3] & 1) for r in struct.iter_unpack("<4B", tables[556])]
    hair = list(struct.iter_unpack("<2Bx", tables[557]))
    matrix = struct.unpack("<2500H", tables[562])
    cast = tuple(entry[0] for entry in struct.iter_unpack("<18xH16x", tables[164]))
    if cast[98] != 51 or set(SPARES).intersection(matrix + cast):
        raise ValueError("The scout portrait slots have changed")
    return faces, hair, matrix, cast[98]


def _stock(row, selectors):
    faces, hair, matrix, bonus = selectors
    if row["squadMemberID"] == 52:
        return bonus
    fields = ("faceTemplate", "skinColor", "eyeColor", "hasGlasses", "hairPreset", "hairColor")
    values = tuple(row.get(k) for k in fields)
    if any(type(x) is not int or not 0 <= x <= 255 for x in values):
        raise ValueError("Missing or invalid scout face data")
    try:
        # The game deliberately picks the first matching row in both tables.
        index = 50 * faces.index(values[:4]) + hair.index(values[4:])
    except ValueError:
        return 39 + row["gender"]
    value = matrix[index]
    return value if value < 556 else 39 + row["gender"]


def _read_roster(game, folder, people=None):
    tables = _read_tables(game)
    selectors, textures = _selectors(tables), _textures(tables)
    if not set(SPARES) <= textures.keys():
        raise ValueError("Missing portrait slots")
    top = roster._read_chunk(folder, game)
    current = roster._resolve(top, roster._names(game), include_parts=True)
    if people is not None and current != list(people):
        raise ValueError("The roster changed. Reload the save before assigning portraits.")
    rows = top["7EC3A72C"]
    stock = {p["serial"]: _stock(rows[p["slot"]], selectors) for p in current}
    return stock, textures


def resolve(game: Path, folder: Path) -> dict:
    """Return original (portrait enum, texture index, asset suffix) by scout serial."""
    stock, textures = _read_roster(Path(game), Path(folder))
    return {serial: (enum, textures[enum][0], "%03d_%02d" % textures[enum][1])
            for serial, enum in stock.items() if enum in textures}


def _assign(people, looks, stock, textures, *, budget=None):
    limit, reserved = budget if budget is not None else (99, set())
    occupants = Counter(textures[v][1] for v in stock.values() if v in textures)
    skipped, mapped, records = {}, {}, {}
    valid = defaultdict(list)
    known = {profiles.key(r): r["visual"] for r in people}
    for key, value in looks.items():
        serial = key[0]
        if known.get(key) != value[0]:
            skipped[serial] = "This scout no longer matches the saved roster."
            continue
        enum = stock[serial]
        if enum not in textures or not (enum == 51 or 202 <= enum <= 543):
            skipped[serial] = "No supported stock portrait for this scout."
            continue
        valid[textures[enum][1]].append((key, enum))
    free = [x for x in SPARES if textures[x][1] not in occupants and textures[x][1] not in reserved]
    # One scout can retain the original asset only if all other scouts
    # sharing it have their own route. Include unassigned occupants.
    required, shared, single = [], [], []
    for asset, group in valid.items():
        group.sort()
        if len(group) == occupants[asset]:
            (single if len(group) == 1 else shared).append(group.pop())
        required.extend(group)
    # Protect duplicates first. Spend any remaining private assets on the
    # original owners too, so no shared art changes unless actually needed.
    for key, enum in sorted(required) + sorted(shared) + sorted(single):
        serial = key[0]
        if len(mapped) >= limit:
            skipped[serial] = "Outfit Framework has reached its limit of 64 loose files across all mods."
            continue
        if free:
            target = free.pop(0)
        elif textures[enum][1] in reserved:
            skipped[serial] = "Another mod replaces this portrait and no spare slot is available."
            continue
        elif all(other[0] in mapped for other, _ in valid[textures[enum][1]]):
            target = enum
        else:
            skipped[serial] = "Shared portrait and no free private portrait slot."
            continue
        mapped[serial] = textures[target][1]
        records[serial] = _RECORD.pack(*key, known[key], 0, enum, target)
    body = b"".join(records[k] for k in sorted(records))
    return mapped, _HEADER.pack(b"AOT3PT01", len(records), crc32(body)) + body, skipped


def plan(game: Path, folder: Path, people, looks, *, budget=None):
    """Build serial -> (asset ID, variant), plug-in sidecar and skipped reasons."""
    people = list(people)
    stock, textures = _read_roster(Path(game), Path(folder), people)
    return _assign(people, looks, stock, textures, budget=budget)


def valid_config(data):
    """Only allow Studio to replace intact portrait manifests."""
    if not data or len(data) < _HEADER.size:
        return False
    tag, count, checksum = _HEADER.unpack_from(data)
    body = data[_HEADER.size:]
    if (tag != b"AOT3PT01" or not 1 <= count <= 99
            or len(body) != _RECORD.size * count or crc32(body) != checksum):
        return False
    prior, targets = 0, set()
    for serial, first, last, member, gender, visual, pad, stock, target in _RECORD.iter_unpack(body):
        if not (prior < serial < 0xffffffff and first <= 640 and last <= 309
                and member <= 60 and gender <= 1 and (visual <= 46 or visual == 255)
                and not pad and (stock == 51 or 202 <= stock <= 543)
                and (target == stock or target in SPARES) and target not in targets):
            return False
        prior = serial
        targets.add(target)
    return True
