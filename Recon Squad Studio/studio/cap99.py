"""Build a recruitment override from the installed balance table."""
import hashlib
import re
import struct
from pathlib import Path

from decode_aot3_save import dec_archive, enc_archive


ARC_PATH = Path("asset/archive/z_ReconSquad99.arc")
SHA256 = "4d81323b06045e5d32b92dea4610e512916a5969ae888fa025d14d1d69365a84"
PLUS500_SHA256 = "23bd6d96c1baadfa5653d61866f57dac33afb6234645a2eb84f58c1655d0200a"
_EXE_SHA = "7025ed923ee5561d4102f3bcb33739039347076d05e8f7625da41d4d374fee13"
_STOCK_SHA = "8ac92337e6714ca8a844ffc92b498eb178709c9fca17cab3866135f8d69be99d"
# Skill Capacity +500 BPS 0.2 changes float 51 in the same entry as the
# recruitment cap. Each input has one verified output with only float 49 changed.
_OUTPUTS = {
    _STOCK_SHA: SHA256,
    "a2b67f62704942d6bfab61d9fad72c8ba07e6ddd76a602f1dbf6f3e7d8955b80": PLUS500_SHA256,
}
_PLAIN_SHA = '8e7d4eaefbbdcbc1bf68562d6f9a825cc227c00e2878610688c9f2af9e454bc1'
_ENTRY = 0x72244752CEEDD8FF
_HEAD = struct.Struct("<IIQIIQ")
_ROW = struct.Struct("<QIIQQ")
_MAGIC = 0x9186A482
_COUNT = 690
_SIZE = 304
_OFFSET = 49 * 4
_SKILL = 51 * 4
_PREFIX = (_HEAD.pack(_MAGIC, 1, 32, 32, 1, 32)
           + _ROW.pack(_ENTRY, 0xffffffff, 0, _SIZE, 64))
_MAPPING = re.compile(rb"(?im)^[ \t]*(?:0x)?%016x[ \t]*=" % _ENTRY)


def has_loader_cap(game_directory: Path) -> bool:
    """Detect the original loader package, partial installs and renamed mappings."""
    mods = Path(game_directory) / "aot3mods/files"
    original = mods / "Recon Squad 99"
    if (original / "filemod.ini").exists() or (original / "entries/roster.bin").exists():
        return True
    if not mods.exists():
        return False
    for folder in mods.iterdir():
        ini = folder / "filemod.ini"
        if not ini.is_file():
            continue
        with ini.open("rb") as stream:
            for line in stream:
                # The ID and assignment syntax are ASCII in both UTF-8 and UTF-16.
                if _MAPPING.match(line.replace(b"\0", b"").removeprefix(b"\xef\xbb\xbf")):
                    return True
    return False


def _entry(stream):
    header = _HEAD.pack(_MAGIC, 1, 32, 32, _COUNT, 32)
    if stream.read(_HEAD.size) != header:
        raise ValueError("Unrecognized data0.arc layout")
    index = stream.read(_COUNT * _ROW.size)
    if len(index) != _COUNT * _ROW.size:
        raise ValueError("Incomplete data0.arc directory")
    matches = [row for row in _ROW.iter_unpack(index) if row[0] == _ENTRY]
    if len(matches) != 1:
        raise ValueError("Expected one recruitment balance entry in data0.arc")
    _, flags, reserved, size, offset = matches[0]
    if ((flags, reserved, size) != (0xffffffff, 0, _SIZE) or offset % 32
            or offset < stream.tell() or offset + size > stream.seek(0, 2)):
        raise ValueError("Invalid recruitment balance entry in data0.arc")
    stream.seek(offset)
    return stream.read(size)


def _stock(stream):
    """Read an exact reference entry for comparison with published patches."""
    data = _entry(stream)
    if hashlib.sha256(data).hexdigest() not in _OUTPUTS:
        raise ValueError("Unrecognized recruitment balance entry in data0.arc")
    return data


def _bonus(plain, cap):
    """Only the cap and the additive skill field can differ from this build."""
    error = 'Unrecognized recruitment balance entry. Check other balance mods.'
    if len(plain) != _SIZE or struct.unpack_from('<f', plain, _OFFSET)[0] != cap:
        raise ValueError(error)
    points = struct.unpack_from('<f', plain, _SKILL)[0]
    if (not points.is_integer() or not 0 <= points <= 2**24
            or struct.pack('<f', int(points)) != plain[_SKILL:_SKILL+4]):
        raise ValueError(error)
    base = bytearray(plain)
    struct.pack_into('<f', base, _OFFSET, 50)
    struct.pack_into('<f', base, _SKILL, 0)
    if hashlib.sha256(base).hexdigest() != _PLAIN_SHA:
        raise ValueError(error)
    return int(points)


def _balance(game_directory):
    with (Path(game_directory) / "asset/archive/data0.arc").open("rb") as f:
        data = _entry(f)
    plain = dec_archive(data, game_directory)
    return plain, _bonus(plain, 50), _OUTPUTS.get(hashlib.sha256(data).hexdigest())


def source_bonus(game_directory: Path) -> int:
    return _balance(game_directory)[1]


def installed_bonus(game, archive):
    """Identify a complete Studio archive, including the directory and padding."""
    if (archive is None or len(archive) != 384 or not archive.startswith(_PREFIX)
            or archive[368:] != bytes(16)):
        return None
    try:
        points = _bonus(dec_archive(archive[64:368], game), 99)
    except ValueError:
        return None
    expected = {0: SHA256, 500: PLUS500_SHA256}.get(points)
    if expected and hashlib.sha256(archive).hexdigest() != expected:
        return None
    return points


def build(game_directory: Path) -> bytes:
    """Return a verified z_ReconSquad99.arc, rejecting incompatible input files."""
    game = Path(game_directory)
    digest = hashlib.sha256()
    with (game / "AOT3.exe").open("rb") as exe:
        for block in iter(lambda: exe.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != _EXE_SHA:
        raise ValueError("Recon Squad 99 requires the supported Steam build of AOT3.exe")
    original, points, expected = _balance(game)
    plain = bytearray(original)
    struct.pack_into("<f", plain, _OFFSET, 99.0)
    encoded = enc_archive(bytes(plain), game)
    result = _PREFIX + encoded + bytes(16)
    if ((expected and hashlib.sha256(result).hexdigest() != expected)
            or installed_bonus(game, result) != points or dec_archive(encoded, game) != plain):
        raise ValueError("Recon Squad 99 archive verification failed")
    return result
