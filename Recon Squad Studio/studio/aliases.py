"""Display names for ScoutLooks, separate from snapshots and game saves.

Each key uses the original recruit identity from profiles.key(). A record
also checks the original visual ID, even when a custom look is assigned.
"""
from struct import Struct
import unicodedata
from zlib import crc32

import profiles

MAGIC = b'AOT3NM01'
HEADER = Struct('<8sII')
ROW = Struct('<IHHBBBBB3x64s64s')
MAX_CHARS = 20
RESERVED = '<>{}[]%'


def _validate(part, text):
    if not isinstance(text, str) or not text.isprintable():
        raise ValueError(f'{part} must contain printable text.')
    if text != text.strip() or (part == 'First name' and not text):
        raise ValueError(f'Check {part.lower()} for missing text or extra spaces.')
    if any(c in RESERVED for c in text):
        raise ValueError('These characters are reserved by the game  ' + RESERVED)
    if len(text) > MAX_CHARS or len(text.encode('utf-8')) > 63:
        raise ValueError(f'{part} is too long. Use up to {MAX_CHARS} characters and 63 UTF-8 bytes.')
    return text.encode('utf-8')


def clean(given, family):
    """Normalize typed names for display without changing stored names on load."""
    parts = []
    for label, text in (('First name', given), ('Last name', family)):
        if not isinstance(text, str):
            raise ValueError(f'Check the {label.lower()}.')
        text = unicodedata.normalize('NFC', text.strip(' '))
        _validate(label, text)
        parts.append(text)
    return tuple(parts)


def _check_scout(identity, visual):
    profiles._check_key(identity)
    _, first, last, member, _ = identity
    bonus = member == 52
    if (first == 640) != bonus or (last == 309) != bonus:
        raise ValueError('Invalid original name IDs in custom names.')
    if type(visual) is not int or not 0 <= visual <= 46:
        raise ValueError('Invalid scout visual ID in custom names.')


def encode(names):
    if not isinstance(names, dict) or len(names) > profiles.MAX_PROFILES:
        raise ValueError('Studio supports up to 99 custom names.')
    for identity, value in names.items():
        if not isinstance(value, tuple) or len(value) != 3:
            raise ValueError('Invalid custom name record.')
        _check_scout(identity, value[0])
    payload = bytearray()
    previous = 0
    for identity in sorted(names):
        if previous == identity[0]:
            raise ValueError('Two custom names use the same scout number.')
        previous = identity[0]
        visual, given, family = names[identity]
        a = _validate('First name', given)
        b = _validate('Last name', family)
        payload.extend(ROW.pack(*identity, visual, len(a), len(b), a, b))
    return HEADER.pack(MAGIC, len(names), crc32(payload)) + payload


def decode(blob):
    if not isinstance(blob, (bytes, bytearray, memoryview)) or len(blob) < HEADER.size:
        raise ValueError('Incomplete custom name header.')
    magic, count, checksum = HEADER.unpack_from(blob)
    if (magic != MAGIC or count > profiles.MAX_PROFILES
            or len(blob) != HEADER.size + count * ROW.size):
        raise ValueError('Unrecognized custom name file or size.')
    if crc32(memoryview(blob)[HEADER.size:]) != checksum:
        raise ValueError('Custom name checksum mismatch.')
    result = {}
    for offset in range(HEADER.size, len(blob), ROW.size):
        fields = ROW.unpack_from(blob, offset)
        identity = fields[:5]
        visual, a, b, given, family = fields[5:]
        result[identity] = (visual, given[:a].decode('utf-8'), family[:b].decode('utf-8'))
    # Exact canonical representation checks duplicates, order, original IDs,
    # input lengths, reserved bytes and both zero-padded UTF-8 fields.
    if encode(result) != blob:
        raise ValueError('Invalid custom name record or order.')
    return result
