"""Read a saved AOT3 look into a self-contained, pointer-free renderer record.

Keep decode_aot3_save.py beside this module. Slot 0 is the active player
and is never exported.
"""
import math
import struct
from pathlib import Path

from decode_aot3_save import decrypt


LOOK = 0x970
_PARAMS = "19D9189A"
_PARAM = struct.Struct("<ifI")
_PITCH = (-200, -100, 0, 100, 200)

# Steam 6B06AA53, native writer +32BC850 / reader +32BDC80. Explicit keys
# keep the mapping stable if a save editor rewrites the JSON member order.
_BYTE_GROUPS = {
    0x8F0: ("1F36F670", "EC676665", "5981CC8A", "19D1E319", "C9B973BD",
            "8ADC4033", "F31E88CD", "C06CBC83", "A7489C94", "D7C1586E",
            "48E4097B", "8D036824"),
    0x908: ("6AE70157", "F687ADDD", "41CD42F1"),
    0x915: ("DAD4D0D3",),
    0x920: ("87233DE2", "2848E584"),
    0x968: ("8376F813", "41DBEB09", "3A296EE2"),
}
_ARRAYS = {
    0x8FC: ("B4B954D6", 5),
    0x90B: ("BFB6690A", 10),
    0x916: ("C28437C1", 3),
    0x919: ("7485317B", 3),
}


def _read(save_directory):
    source = Path(save_directory) / "00000003.bin"
    with source.open("rb") as stream:
        if stream.read(8) != b"KURI\x02\0\0\0" or stream.seek(0, 2) != 204800:
            raise ValueError("Unrecognized or truncated AOT3 appearance save")
    try:
        rows = decrypt(source)
    except (ValueError, AssertionError, RuntimeError, struct.error) as error:
        raise ValueError("Could not decode the AOT3 appearance save") from error
    if not isinstance(rows, list) or len(rows) != 11:
        raise ValueError("Expected one player record and ten saved looks")
    return rows


def _integer(value, low=0, high=255):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"Expected an integer in the range {low} to {high}")
    return value


def _encode(row):
    params = row[_PARAMS]
    if not isinstance(params, list) or len(params) != 190:
        raise ValueError("Expected 190 creator parameters")
    data = bytearray(LOOK)
    for i, param in enumerate(params):
        number = _integer(param["intValue"], -(1 << 31), (1 << 31) - 1)
        amount = param["floatValue"]
        if type(amount) not in (int, float) or not math.isfinite(amount):
            raise ValueError(f"Invalid float in parameter {i}")
        color = _integer(param["colorValue"], -(1 << 31), 0xFFFFFFFF)
        _PARAM.pack_into(data, 8 + i * _PARAM.size, number, amount, color & 0xFFFFFFFF)

    for offset, keys in _BYTE_GROUPS.items():
        for i, key in enumerate(keys):
            data[offset + i] = _integer(row[key])
    for offset, (key, count) in _ARRAYS.items():
        items = row[key]
        if not isinstance(items, dict) or len(items) != count:
            raise ValueError(f"Expected {count} entries in {key}")
        for i in range(count):
            data[offset + i] = _integer(items[str(i)])
    for offset, key in ((0x904, "6D474B63"), (0x91C, "FE0FE7FC")):
        struct.pack_into("<I", data, offset, _integer(row[key]["flag0"], 0, 0xFFFFFFFF))

    if data[0x8F0] == 255 and not any(data[8:0x8F0]):
        return None
    if data[0x8F0] > 1 or data[0x909] >= 20 or data[0x90A] >= len(_PITCH):
        raise ValueError("Invalid body, voice or pitch index")
    parts = data[0x90B:0x915]
    if 255 in (parts[0], parts[2]) or any(209 <= p < 255 for p in parts):
        raise ValueError("Missing or out-of-range model part")
    if any(40 <= a < 255 for a in data[0x8FC:0x901]):
        raise ValueError("Accessory outside the 40-row accessory table")

    # Omit the save timestamp (+924) and user string (+948). The latter is a
    # native std::string, so use an empty inline buffer with capacity 15.
    struct.pack_into("<Q", data, 0x960, 15)
    return bytes(data)


def _look(rows, slot):
    try:
        return _encode(rows[slot])
    except (KeyError, TypeError, ValueError, OverflowError, struct.error) as error:
        raise ValueError(f"Invalid appearance in slot {slot} ({error})") from error


def capture(save_directory: Path, slot: int) -> bytes:
    """Return one independent 0x970-byte saved look, or raise on empty/invalid slots."""
    if type(slot) is not int or not 1 <= slot <= 10:
        raise ValueError("Choose a saved look from slot 1 to 10")
    data = _look(_read(save_directory), slot)
    if data is None:
        raise ValueError(f"Appearance slot {slot} is empty")
    return data


def list_looks(save_directory: Path) -> dict[int, str]:
    """Describe populated slots using the same raw hair and voice indices as the renderer."""
    rows = _read(save_directory)
    labels = {}
    for slot in range(1, 11):
        data = _look(rows, slot)
        if data is None:
            continue
        body = ("Male", "Female")[data[0x8F0]]
        pitch = _PITCH[data[0x90A]]
        labels[slot] = (f"Slot {slot} | {body} | Hair {data[0x8F9]} | "
                        f"Voice {data[0x909]} | Pitch {pitch}")
    return labels
