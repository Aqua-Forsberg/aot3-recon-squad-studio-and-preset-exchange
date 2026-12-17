"""Read AOT3's occupied squad records and resolve their display names.

The roster slot can change. Match a selection using serial, first, last, member
and gender together. The saved gender belongs to the recruit, not a new look.
"""
import hashlib
import struct
from pathlib import Path

from decode_aot3_save import dec_archive, decrypt


# clarkkent 1.0.3 replaces the ENG strings in data1.arc. Each name table
# keeps the same resource ID, row count and previous-player placeholder.
# Verify each payload by length and digest before decoding its strings.
_TABLES = (
    (560, 0xF9339241AEEBC029, 700, {
        18388: "38323c2e7e0d8779fb85a50ce8031ff8c20081d032b20e1d5d53088b5c92ed61",
        21904: "0b7277fcd9f7e0d1ab9170febeee32fb833b1c9b6a88ee349ea11b80f617b3b6",
    }),
    (562, 0xBB7247725CE4A5F9, 400, {
        10403: "ccd720d21ab07fce1d6e59217571621f31d4bc5aaa5feebdc6127218cc95ff29",
        12103: "ba916a142b042b15d559888084c2df26a298915f4a683d8c3643dfb053dca71d",
    }),
)


def _read_chunk(directory, game_directory):
    source = directory / "00000009.bin"
    with source.open("rb") as f:
        if f.read(8) != b"UNEI\x02\0\0\0" or f.seek(0, 2) != 0x40000:
            raise ValueError("Unexpected squad save file format")
    doc = decrypt(source, game_directory=game_directory)
    if not isinstance(doc, list) or len(doc) != 1 or not isinstance(doc[0], dict):
        raise ValueError("Unexpected squad save structure")
    return doc[0]


def _read_at(stream, offset, length):
    stream.seek(offset)
    data = stream.read(length)
    if len(data) != length:
        raise ValueError("Truncated AOT3 file while reading recruit names")
    return data


def _names(game_directory):
    result = []
    with (game_directory / "asset/archive/data1.arc").open("rb") as f:
        header = struct.unpack("<IIQIIQ", _read_at(f, 0, 32))
        if header != (0x9186A482, 1, 32, 32, 6561, 32):
            raise ValueError("Unrecognized data1.arc layout")
        data_start = header[5] + header[4] * header[3]
        file_size = f.seek(0, 2)
        for index, expected, count, digests in _TABLES:
            row = struct.unpack("<QIIQQ", _read_at(f, 32 + index * 32, 32))
            size, offset = row[3:]
            if (row[:3] != (expected, 0xffffffff, 0) or size not in digests
                    or offset % 32 or offset < data_start or offset + size > file_size):
                raise ValueError(f"Unrecognized name table {index} in data1.arc ({size} bytes)")
            encoded = _read_at(f, offset, size)
            if hashlib.sha256(encoded).hexdigest() != digests[size]:
                raise ValueError(f"Modified or incompatible name table {index}")
            data = dec_archive(encoded, game_directory)
            if struct.unpack_from("<II", data) != (count, size - 16 - 20 * count):
                raise ValueError(f"Invalid name table {index}")
            names = data[16 + 20 * count:].decode("utf-8").split("\0")
            if len(names) != count + 1 or names[-1]:
                raise ValueError(f"Invalid names in table {index}")
            result.append(names[:-1])
    first, last = result
    if (first[640], last[309]) != ("{{previous_squad_firstname:0}}",
                                    "{{previous_squad_familyname:0}}"):
        raise ValueError("Missing previous character name placeholders")
    return first, last


def _resolve(top, names, *, include_parts=False):
    rows = top.get("7EC3A72C")
    if not isinstance(rows, list) or len(rows) != 100:
        raise ValueError("Expected a 100-slot squad roster")
    first_names, last_names = names
    recruits = []
    seen = set()
    bonus = False
    fields = ("serialNum", "name", "surName", "squadMemberID", "gender", "visual", "voicePattern")
    for slot, row in enumerate(rows):
        error = f"Invalid recruit in squad slot {slot + 1}"
        if not isinstance(row, dict) or any(type(row.get(k)) is not int for k in fields):
            raise ValueError(error)
        values = tuple(row[k] for k in fields)
        if values == (0, 65535, 65535, 255, 255, 255, 255):
            continue
        serial, first, last, member, gender, visual, voice = values
        if not (1 <= serial <= 0xfffffffe and 0 <= member <= 60 and gender in (0, 1)
                and 0 <= visual <= 46 and 0 <= voice <= 16):
            raise ValueError(error)
        if serial in seen:
            raise ValueError(f"Duplicate recruit serial {serial}")
        seen.add(serial)
        if member == 52:
            previous = top.get("8065EC9C")
            if bonus or (first, last) != (640, 309) or not isinstance(previous, dict):
                raise ValueError(error)
            bonus = True
            given, family = previous.get("firN"), previous.get("famN")
        else:
            if not (0 <= first < 640 and 0 <= last < 309):
                raise ValueError(error)
            given, family = first_names[first], last_names[last]
        if not all(isinstance(s, str) and s.strip() and s.isprintable() for s in (given, family)):
            raise ValueError(f"Missing or invalid name in squad slot {slot + 1}")
        name = f"{given.strip()} {family.strip()}"
        recruits.append(dict(serial=serial, first=first, last=last, member=member,
                             gender=gender, name=name, slot=slot, visual=visual,
                             voice=voice, label=f"{name} (#{serial})"))
        if include_parts:
            # Either name can contain a space, including on the bonus recruit.
            recruits[-1]['name_parts'] = (given.strip(), family.strip())
    return recruits


def list_recruits(save_directory: Path, game_directory: Path) -> list[dict]:
    """Return the primary roster in slot order. Invalid data aborts the whole read."""
    game_directory = Path(game_directory)
    return _resolve(_read_chunk(Path(save_directory), game_directory), _names(game_directory),
                    include_parts=True)
