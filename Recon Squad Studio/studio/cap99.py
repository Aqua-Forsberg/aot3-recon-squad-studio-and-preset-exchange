"""Build the standalone Recon Squad 99 override in memory from local game data.

The caller owns installation and removal. This module never writes game files.
"""
import hashlib
import re
import struct
from pathlib import Path

from decode_aot3_save import dec_archive, enc_archive


ARC_PATH = Path("asset/archive/z_ReconSquad99.arc")
SHA256 = "4d81323b06045e5d32b92dea4610e512916a5969ae888fa025d14d1d69365a84"
_EXE_SHA = "7025ed923ee5561d4102f3bcb33739039347076d05e8f7625da41d4d374fee13"
_STOCK_SHA = "8ac92337e6714ca8a844ffc92b498eb178709c9fca17cab3866135f8d69be99d"
_ENTRY = 0x72244752CEEDD8FF
_HEAD = struct.Struct("<IIQIIQ")
_ROW = struct.Struct("<QIIQQ")
_MAGIC = 0x9186A482
_COUNT = 690
_SIZE = 304
_OFFSET = 49 * 4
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


def _stock(stream):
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
    data = stream.read(size)
    if hashlib.sha256(data).hexdigest() != _STOCK_SHA:
        raise ValueError("The recruitment balance entry is modified or from another build")
    return data


def build(game_directory: Path) -> bytes:
    """Return a verified z_ReconSquad99.arc, rejecting incompatible input files."""
    game = Path(game_directory)
    digest = hashlib.sha256()
    with (game / "AOT3.exe").open("rb") as exe:
        for block in iter(lambda: exe.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != _EXE_SHA:
        raise ValueError("Recon Squad 99 requires the supported Steam build of AOT3.exe")
    with (game / "asset/archive/data0.arc").open("rb") as f:
        stock = _stock(f)
    plain = bytearray(dec_archive(stock, game))
    if len(plain) != _SIZE or struct.unpack_from("<f", plain, _OFFSET)[0] != 50.0:
        raise ValueError("Expected the original 50-recruit limit")
    struct.pack_into("<f", plain, _OFFSET, 99.0)
    encoded = enc_archive(bytes(plain), game)
    result = (_HEAD.pack(_MAGIC, 1, 32, 32, 1, 32)
              + _ROW.pack(_ENTRY, 0xffffffff, 0, _SIZE, 64) + encoded)
    result += bytes(-len(result) % 32)
    if len(result) != 384 or hashlib.sha256(result).hexdigest() != SHA256:
        raise ValueError("Recon Squad 99 archive verification failed")
    return result
