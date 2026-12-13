"""Read AOT3 save chunks and archive entries using Windows CNG and local game data.

The editor can call configure_game(directory) once, or pass game_directory to
decrypt directly. No save data, game files or persistent settings are written.
"""
import ctypes as C
import hashlib
import json
import os
from pathlib import Path
import struct
import sys


_game = None
_TAGS = (b"SISU KYOU CHUU KURI HIBI MOTI HEKI PURE SEBU UNEI TUUJ MORI "
         b"HEIG ISEK SIGA TORO YAMA SITI MSBI DOTE MONO IYOU YUZA").split()
_TABLE_DIGEST = "bae275dde8ecca414ebd3f9b1d8afc68df2eb3035e0eec293aab4bedfdc1092a"


def _tables(game_directory=None):
    directory = Path(game_directory) if game_directory is not None else _game
    if directory is None:
        roots = (Path(__file__).resolve().parent, Path(sys.executable).parent, Path.cwd())
        candidates = [p for start in roots for p in (start, *start.parents)]
        for folder in ("ProgramFiles(x86)", "ProgramFiles"):
            if os.environ.get(folder):
                candidates.append(Path(os.environ[folder]) / "Steam/steamapps/common/AOT3")
        directory = next((p for p in candidates if (p / "AOT3.exe").is_file()), None)
        if directory is None:
            raise FileNotFoundError("Select the AOT3 game folder containing AOT3.exe")

    # Same save codec in both Steam releases. Only the placement of the
    # local tables differs. The same combined fingerprint must still match.
    executable = directory / "AOT3.exe"
    shifts = (0, 0, 0)
    if not executable.is_file() and (directory / "AOT3_Demo.exe").is_file():
        executable = directory / "AOT3_Demo.exe"
        shifts = (0x2CE0, 0x120D0, 0x17260)
    with executable.open("rb") as stream:
        stream.seek(0x362E310 - shifts[0])
        tail = stream.read(19 * 16)
        iv = stream.read(256 * 16)
        stream.seek(0x3642738 - shifts[1])
        save_key = stream.read(32)
        stream.seek(0x3F2B3F4 - shifts[2])
        raw = stream.read(32)
    if hashlib.sha256(tail + iv + save_key + raw).hexdigest() != _TABLE_DIGEST:
        raise ValueError("This AOT3 build uses unrecognized data tables")
    archive_key = struct.pack(">8I", *struct.unpack("<8I", raw))
    return tail, iv, save_key, archive_key


def configure_game(game_directory: Path):
    """Validate the selected installation before changing the reader's default."""
    global _game
    directory = Path(game_directory).resolve()
    _tables(directory)
    _game = directory


def __getattr__(name):
    # Legacy readers may ask for these before decoding their own chunk.
    if name == "KEY":
        return _tables()[2]
    if name in ("IV", "TAIL"):
        raw = _tables()[1 if name == "IV" else 0]
        return tuple(raw[i:i + 16] for i in range(0, len(raw), 16))
    if name == "TAGS":
        return tuple(_TAGS)
    raise AttributeError(name)


_bcrypt = C.WinDLL("bcrypt.dll", winmode=0x800)  # System32
_handle = C.c_void_p
_u32 = C.c_uint32
_out = C.POINTER(_handle)
_text = C.c_wchar_p


def _api(name, *types):
    function = getattr(_bcrypt, "BCrypt" + name)
    function.argtypes = types
    function.restype = C.c_int32
    return function


_open = _api("OpenAlgorithmProvider", _out, _text, _text, _u32)
_set = _api("SetProperty", _handle, _text, _handle, _u32, _u32)
_generate = _api("GenerateSymmetricKey", _handle, _out, _handle, _u32, _handle, _u32, _u32)
_block_args = (_handle, _handle, _u32, _handle, _handle, _u32, _handle, _u32, C.POINTER(_u32), _u32)
_decrypt = _api("Decrypt", *_block_args)
_encrypt = _api("Encrypt", *_block_args)
_destroy = _api("DestroyKey", _handle)
_close = _api("CloseAlgorithmProvider", _handle, _u32)


def _check(status):
    if status < 0:
        raise RuntimeError(f"Windows AES operation failed (0x{status & 0xFFFFFFFF:08X})")


def _blocks(operation, data, iv, key):
    if len(key) != 32 or len(iv) != 16 or len(data) % 16 or len(data) > 0xFFFFFFFF:
        raise ValueError("Invalid AES key, IV or block size")
    if not data:
        return b""
    algorithm = _handle()
    handle = _handle()
    _check(_open(C.byref(algorithm), "AES", None, 0))
    try:
        mode = C.create_unicode_buffer("ChainingModeCBC")
        _check(_set(algorithm, "ChainingMode", mode, C.sizeof(mode), 0))
        _check(_generate(algorithm, C.byref(handle), None, 0, bytes(key), 32, 0))
        result = C.create_string_buffer(len(data))
        vector = C.create_string_buffer(bytes(iv), 16)
        count = _u32()
        _check(operation(handle, bytes(data), len(data), None, vector, 16, result,
                         len(data), C.byref(count), 0))
        if count.value != len(data):
            raise ValueError("Incomplete AES output")
        return result.raw
    finally:
        if handle.value:
            _destroy(handle)
        _close(algorithm, 0)


def aes_cbc_decrypt(data: bytes, iv: bytes, key=None) -> bytes:
    """Decrypt whole AES-256 CBC blocks without padding or mutation of the IV."""
    return _blocks(_decrypt, data, iv, _tables()[2] if key is None else key)


def tail_decrypt(data: bytes, previous: bytes, table=None) -> bytes:
    """Decode the partial block used for both the size word and payload tails."""
    if len(previous) != 16 or len(data) >= 16:
        raise ValueError("Invalid AOT3 tail size")
    if table is None:
        table = _tables()[0]
    seed = previous[0]
    output = bytearray()
    for i, value in enumerate(data):
        output.append(value ^ previous[i] ^ table[(seed % 19) * 16 + i])
        seed = value
    return bytes(output)


def _payload(data, iv, key, tail):
    split = len(data) & ~15
    blocks = aes_cbc_decrypt(data[:split], iv, key)
    previous = data[split - 16:split] if split else iv
    return blocks + tail_decrypt(data[split:], previous, tail)


def dec_archive(data: bytes, game_directory: Path) -> bytes:
    """Decode one archive entry without changing the configured save reader."""
    tail, ivs, _, key = _tables(game_directory)
    return _payload(data, ivs[34 * 16:35 * 16], key, tail)


def enc_archive(data: bytes, game_directory: Path) -> bytes:
    """Encode an in-memory archive entry consisting of complete AES blocks."""
    _, ivs, _, key = _tables(game_directory)
    return _blocks(_encrypt, data, ivs[34 * 16:35 * 16], key)


def decrypt(path: Path, game_directory=None):
    """Validate a version-2 save chunk and return its decoded JSON records."""
    path = Path(path)
    data = path.read_bytes()
    if len(data) < 12 or data[:4] not in _TAGS or data[4:8] != b"\x02\0\0\0":
        raise ValueError("Invalid AOT3 save chunk header")
    tag = _TAGS.index(data[:4])
    if path.stem.isdecimal() and int(path.stem) != tag:
        raise ValueError("Save chunk tag does not match the file number")
    tail, ivs, key, _ = _tables(game_directory)
    size_iv = ivs[tag * 16:tag * 16 + 16]
    size = int.from_bytes(tail_decrypt(data[8:12], size_iv, tail), "little")
    if not 2 <= size <= len(data) - 12 or any(data[12 + size:]):
        raise ValueError("Invalid save chunk length or padding")
    start = ((size + 1) & 255) * 16
    plain = _payload(data[12:12 + size], ivs[start:start + 16], key, tail)
    try:
        rows = json.loads(plain.decode("utf-8"))
    except (ValueError, RecursionError) as error:
        raise ValueError("Could not read the AOT3 save records") from error
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("Unexpected AOT3 save record format")
    return rows
