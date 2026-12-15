"""Studio-only portrait camera settings. The game receives rendered pixels."""
from struct import Struct
from zlib import crc32

import profiles

MAGIC = b'AOT3MR01'
CAPE_MAGIC = b'AOT3CP01'
HEADER = Struct('<8sII')
RECORD = Struct('<IHHBBB')


def encode(entries, magic=MAGIC):
    if len(entries) > profiles.MAX_PROFILES:
        raise ValueError('Too many portrait settings.')
    body = bytearray()
    previous = 0
    for key in sorted(entries):
        profiles._check_key(key)
        visual = entries[key]
        if key[0] <= previous or not (0 <= visual <= 46 or visual == 255):
            raise ValueError('Invalid scout portrait setting.')
        previous = key[0]
        body.extend(RECORD.pack(*key, visual))
    return HEADER.pack(magic, len(entries), crc32(body)) + body


def decode(blob, expected=MAGIC):
    if len(blob) < HEADER.size:
        raise ValueError('Incomplete portrait settings.')
    magic, count, checksum = HEADER.unpack_from(blob)
    body = memoryview(blob)[HEADER.size:]
    if (magic != expected or count > profiles.MAX_PROFILES
            or len(body) != count * RECORD.size or crc32(body) != checksum):
        raise ValueError('Unrecognized or damaged portrait settings.')
    result = {row[:5]: row[5] for row in RECORD.iter_unpack(body)}
    if encode(result, expected) != blob:
        raise ValueError('Invalid or duplicate portrait settings.')
    return result


def matching(entries, looks):
    """Keep the setting across preset changes, never across recruit changes."""
    return {key: value for key, value in entries.items()
            if key in looks and looks[key][0] == value}
