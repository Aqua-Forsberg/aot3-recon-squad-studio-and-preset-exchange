"""Decode and rebuild the 00000003.bin appearance chunk in memory.

The first row holds the active character. Preset imports update one of
the ten following rows. The caller handles backups and installation.
"""
import json
import re
from pathlib import Path

import decode_aot3_save as codec


_HEADER = b"KURI\x02\0\0\0"
_SIZE = 204800
_SPACE = re.compile(r"[ \r\n\t]*")
_BYTES = set(("1F36F670 EC676665 5981CC8A 19D1E319 C9B973BD 8ADC4033 F31E88CD "
              "C06CBC83 A7489C94 D7C1586E 48E4097B 8D036824 6AE70157 F687ADDD "
              "41CD42F1 DAD4D0D3 87233DE2 2848E584 8376F813 41DBEB09 3A296EE2").split())
_ARRAYS = {"B4B954D6": 5, "BFB6690A": 10, "C28437C1": 3, "7485317B": 3}
_FLAGS = {"6D474B63", "FE0FE7FC"}
_TIME = set("tm_sec tm_min tm_hour tm_mday tm_mon tm_year tm_wday tm_yday tm_isdst".split())
_FIELDS = _BYTES | set(_ARRAYS) | _FLAGS | {"19D9189A", "65690E8D", "A2EA27D9"}


def _integer(value, low=0, high=255):
    return type(value) is int and low <= value <= high


def _valid(row):
    """Check storage types and widths. The exchange layer checks creator IDs."""
    if type(row) is not dict or row.keys() != _FIELDS or type(row["A2EA27D9"]) is not str:
        return False
    if not all(_integer(row[k]) for k in _BYTES):
        return False
    for k, count in _ARRAYS.items():
        items = row[k]
        if type(items) is not dict or len(items) != count or not all(
                _integer(items.get(str(i))) for i in range(count)):
            return False
    for k in _FLAGS:
        flag = row[k]
        if type(flag) is not dict or len(flag) != 1 or not _integer(flag.get("flag0"), 0, 0xFFFFFFFF):
            return False
    stamp = row["65690E8D"]
    if type(stamp) is not dict or stamp.keys() != _TIME or not all(
            _integer(v, -0x80000000, 0x7FFFFFFF) for v in stamp.values()):
        return False
    params = row["19D9189A"]
    if type(params) is not list or len(params) != 190:
        return False
    for item in params:
        if type(item) is not dict or len(item) != 3:
            return False
        amount = item.get("floatValue")
        if (type(amount) not in (float, int) or not -3.4028234663852886e38 <= amount <= 3.4028234663852886e38
                or not _integer(item.get("intValue"), -0x80000000, 0x7FFFFFFF)
                or not _integer(item.get("colorValue"), -0x80000000, 0xFFFFFFFF)):
            return False
    return True


def _validate(rows):
    if type(rows) is not list or len(rows) != 11:
        raise ValueError("Expected the active player and ten saved appearance slots")
    for index, row in enumerate(rows):
        if not _valid(row):
            raise ValueError(f"Unrecognized appearance data in slot {index}")


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate appearance field")
    return result


def _parse(text):
    """Record each JSON object's boundaries so unchanged text survives edits."""
    reader = json.JSONDecoder(object_pairs_hook=_unique)
    rows, spans = [], []
    pos = _SPACE.match(text).end()
    for index in range(11):
        if not text.startswith("[" if index == 0 else ",", pos):
            raise ValueError("Invalid appearance save array")
        start = _SPACE.match(text, pos + 1).end()
        row, stop = reader.raw_decode(text, start)
        rows.append(row)
        spans.append((start, stop))
        pos = _SPACE.match(text, stop).end()
    if not text.startswith("]", pos) or _SPACE.match(text, pos + 1).end() != len(text):
        raise ValueError("Unexpected data following the last appearance slot")
    _validate(rows)
    return rows, spans


def _iv(ivs, index):
    start = (index & 255) * 16
    return ivs[start:start + 16]


def _decode(raw, tables):
    if len(raw) != _SIZE or raw[:8] != _HEADER:
        raise ValueError("Expected a complete AOT3 version 2 appearance save")
    tail, ivs, key, _ = tables
    size = int.from_bytes(codec.tail_decrypt(raw[8:12], _iv(ivs, 3), tail), "little")
    if not 2 <= size <= _SIZE - 12 or any(raw[12 + size:]):
        raise ValueError("Invalid appearance save length or padding")
    plain = codec._payload(raw[12:12 + size], _iv(ivs, size + 1), key, tail)
    try:
        text = plain.decode("utf-8")
        rows, spans = _parse(text)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
        raise ValueError("Invalid appearance save JSON") from error
    return text, rows, spans


def _tail(plain, previous, table):
    seed = previous[0]
    result = bytearray()
    for i, value in enumerate(plain):
        seed = value ^ previous[i] ^ table[(seed % 19) * 16 + i]
        result.append(seed)
    return bytes(result)


def _encode(text, tables):
    plain = text.encode("utf-8")
    size = len(plain)
    if size > _SIZE - 12:
        raise ValueError("The edited appearances exceed the save chunk's capacity")
    tail, ivs, key, _ = tables
    iv = _iv(ivs, size + 1)
    split = size & ~15
    body = codec._blocks(codec._encrypt, plain[:split], iv, key)
    body += _tail(plain[split:], body[-16:] if body else iv, tail)
    length = _tail(size.to_bytes(4, "little"), _iv(ivs, 3), tail)
    return (_HEADER + length + body).ljust(_SIZE, b"\0")


def read(path: Path, game: Path) -> tuple[bytes, list[dict]]:
    """Read one snapshot of 00000003.bin, returning the original bytes and editable rows."""
    path = Path(path)
    if path.name.lower() != "00000003.bin":
        raise ValueError("Select the appearance save 00000003.bin")
    with path.open("rb") as stream:
        raw = stream.read(_SIZE + 1)
    _, rows, _ = _decode(raw, codec._tables(game))
    return raw, rows


def _json(row, *, canonical=False):
    return json.dumps(row, ensure_ascii=False, allow_nan=False, sort_keys=canonical, separators=(",", ":"))


def rebuild(original_bytes: bytes, rows: list[dict], game: Path) -> bytes:
    """Rebuild in memory and verify the encoded result before returning it."""
    tables = codec._tables(game)
    text, original, spans = _decode(original_bytes, tables)
    _validate(rows)
    if _encode(text, tables) != original_bytes:
        raise ValueError("The source appearance save did not round-trip exactly")
    # Canonical comparisons distinguish signed zero and integer versus float
    # values while allowing a caller to reorder dictionary keys.
    for index in reversed(range(len(rows))):
        if _json(rows[index], canonical=True) == _json(original[index], canonical=True):
            continue
        if index == 0:
            raise ValueError("The active player in slot 0 cannot be changed")
        start, stop = spans[index]
        text = text[:start] + _json(rows[index]) + text[stop:]
    result = _encode(text, tables)
    checked_text, checked_rows, _ = _decode(result, tables)
    if checked_text != text or checked_rows != rows:
        raise ValueError("The rebuilt appearance save failed verification")
    return result
