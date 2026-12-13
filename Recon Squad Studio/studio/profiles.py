"""Binary snapshots of custom recruit appearances, independent of the save.

Each entry maps (serial, first name ID, surname ID, member ID, gender)
to (visual ID, source slot, immutable appearance bytes). The source slot
records provenance only. Reusing the slot does not change a snapshot.
"""

from struct import Struct
from zlib import crc32


MAGIC = b"AOT3SC01"
MAX_PROFILES = 99
LOOK_SIZE = 0x970
HEADER = Struct("<8sII")
RECORD = Struct("<IHHBBBBI")
RECORD_SIZE = RECORD.size + LOOK_SIZE


def _check_id(name, value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be an integer from {low} to {high}")


def _check_key(identity):
    if not isinstance(identity, tuple) or len(identity) != 5:
        raise ValueError("Invalid recruit identity")
    serial, first, last, member, gender = identity
    _check_id("Serial number", serial, 1, 0xFFFFFFFE)
    _check_id("First name ID", first, 0, 640)
    _check_id("Surname ID", last, 0, 309)
    _check_id("Squad member ID", member, 0, 60)
    _check_id("Gender", gender, 0, 1)


def key(recruit):
    """Return the identity for a list_recruits entry or a raw save row."""
    try:
        if "serial" in recruit:
            identity = (recruit["serial"], recruit["first"], recruit["last"],
                        recruit["member"], recruit["gender"])
        else:
            identity = (recruit["serialNum"], recruit["name"], recruit["surName"],
                        recruit["squadMemberID"], recruit["gender"])
    except (KeyError, TypeError) as exc:
        raise ValueError("Incomplete recruit identity") from exc
    _check_key(identity)
    return identity


def _snapshot(visual, source_slot, look):
    if type(visual) is not int or not (0 <= visual <= 46 or visual == 255):
        raise ValueError("Invalid recruit visual ID")
    _check_id("Source slot", source_slot, 1, 10)
    if not isinstance(look, (bytes, bytearray, memoryview)):
        raise ValueError("Expected appearance bytes")
    look = bytes(look)
    if len(look) != LOOK_SIZE:
        raise ValueError("Incorrect appearance size")
    if look[0x8F0] > 1 or look[0x909] >= 20 or look[0x90A] >= 5:
        raise ValueError("Invalid body, voice or pitch index")
    for index, part in enumerate(look[0x90B:0x915]):
        if part > 208 and (part != 255 or index in (0, 2)):
            raise ValueError(f"Invalid appearance part {index}")
    return visual, source_slot, look


def encode(profiles) -> bytes:
    """Serialize a dictionary of snapshots in ascending serial order."""
    if not isinstance(profiles, dict) or len(profiles) > MAX_PROFILES:
        raise ValueError("Expected a dictionary of at most 99 profiles")
    for identity in profiles:
        _check_key(identity)
    payload = bytearray()
    previous = 0
    for identity in sorted(profiles):
        if identity[0] == previous:
            raise ValueError("Duplicate recruit serial number")
        previous = identity[0]
        snapshot = profiles[identity]
        if not isinstance(snapshot, tuple) or len(snapshot) != 3:
            raise ValueError("Invalid appearance record")
        visual, slot, look = _snapshot(*snapshot)
        payload.extend(RECORD.pack(*identity, visual, slot, 0))
        payload.extend(look)
    return HEADER.pack(MAGIC, len(profiles), crc32(payload)) + payload


def decode(blob: bytes) -> dict:
    """Verify the complete file before returning any usable profiles."""
    if not isinstance(blob, (bytes, bytearray, memoryview)):
        raise ValueError("Expected profile file bytes")
    blob = bytes(blob)
    if len(blob) < HEADER.size:
        raise ValueError("Incomplete profile header")
    magic, count, checksum = HEADER.unpack_from(blob)
    if magic != MAGIC:
        raise ValueError("Unrecognized profile file or version")
    if count > MAX_PROFILES or len(blob) != HEADER.size + count * RECORD_SIZE:
        raise ValueError("Invalid profile count or file length")
    if crc32(memoryview(blob)[HEADER.size:]) != checksum:
        raise ValueError("Profile checksum mismatch")
    result = {}
    previous = 0
    for offset in range(HEADER.size, len(blob), RECORD_SIZE):
        fields = RECORD.unpack_from(blob, offset)
        identity = fields[:5]
        _check_key(identity)
        if identity[0] <= previous:
            raise ValueError("Duplicate or unordered recruit serial number")
        previous = identity[0]
        visual, slot, reserved = fields[5:]
        if reserved:
            raise ValueError("Unrecognized profile flags")
        look = blob[offset + RECORD.size:offset + RECORD_SIZE]
        result[identity] = _snapshot(visual, slot, look)
    return result
