"""Build the portrait pack and resource index used by AOT3 Mod Loader.

The loader reads complete fdata files. Append BC3 portrait records to a
copy of a small pack on the same mount and redirect the corresponding
face entries in the local copy of root.rdb. The source index determines
the offsets for this game build.
"""
import hashlib
import io
from pathlib import Path
import struct
import zlib


_RELEASE = Path('asset/fdata/release')
_STUDIO = Path('aot3mods/files/Scout Portraits')
_TINY = _RELEASE / '0x90f71379.fdata'
_UI = _RELEASE / '0x8a4c29c0.fdata'
_RDB = _RELEASE / 'root.rdb'
_RDX = _RELEASE / 'root.rdx'
PATHS = (_STUDIO / _TINY, _STUDIO / _RDB)

_STOCK = {
    _RDB: (12745444, '438de3c59c7e7591b282285253f2cb6e3f5556355ac37d925df714eca50f94ca'),
    _RDX: (15952, 'a6b49b81a42a96a0a7015fc802867f23d5086971d8e4fb9080b4d77f0535efc8'),
    _TINY: (348, 'e2bcbc2a8e35897be284032e5cf1dc82b9d86d351f2c129141324859e2b9e5c9'),
    _UI: (426570575, '2be1ef551fde77fc07b228e3633e0a30e0ece5c4aca83386b9c6a9991f6c1301'),
}
# clarkkent 1.0.3 changes four graphics records in root.rdb. All 831 face
# records are identical, so new redirects can use the installed index as-is.
_ROOT_DIGESTS = {
    _STOCK[_RDB][1],
    '59e12e8e70a724ae840764634173b29c6ffc3ed93ad38344d14dca76568964b5',
}
_TINY_INDEX, _UI_INDEX = 1218, 1156
_HEADER = 88
_EDGE = 256
_BLOCKS = _EDGE * _EDGE  # One BC3 block is 16 bytes per 4 x 4 texels.
_G1T = struct.pack('<8s7I4B4I', b'GT1G0600', 56 + _BLOCKS, 32, 1, 10, 0, 0, 4,
                   0x10, 0x5b, 0x88, 0, 0x10211011, 12, 0, 0x01000000)
_SIZE = _HEADER + len(_G1T) + _BLOCKS
_PACK_START = (_STOCK[_TINY][0] + 15) & ~15
_LIMIT = 99


def _supported():
    # TexturePack_still_chara_face_NNN_MM_chara_face. These pairs match
    # the name database for the supported Steam release.
    for i in (*range(37), *range(38, 62), 63, 66, *range(68, 73), 74, 88, 102,
              *range(105, 305), 400, 401, *range(405, 562), *range(700, 800, 10),
              *range(987, 1000)):
        yield i, 0
    for i in (0, 1, 5, 6, 7, 8, 10, 19, 21, 51, 52, 58, 59):
        yield i, 2
    for i in (2, 3, 21, *range(537, 547), *range(554, 558), 710, 760):
        yield i, 1
    for i in range(527, 537):
        for j in (1, 2, 3):
            yield i, j
    for i in range(549, 554):
        for j in (1, 2):
            yield i, j
    for i in range(200, 210):
        for j in (*range(1, 10), 16, 18, 27, 29, 30, 31, 32, 33, 39):
            yield i, j
    for i in range(210, 216):
        for j in (*range(10, 16), 17, *range(19, 27), 28, *range(34, 39)):
            yield i, j


SUPPORTED = frozenset(_supported())


def _resource_id(a, b):
    # Positional contributions of the five decimal digits to the KT ID.
    return (0x3ff07956 + (a // 100) * 0xc900f741 + (a // 10 % 10) * 0x571df0df
            + (a % 10) * 0x8ca02b01 + (b // 10) * 0xe5416ec1
            + (b % 10) * 0xc2ec695f) & 0xffffffff


_IDS = {_resource_id(*key): key for key in SUPPORTED}


def check_conflicts(game):
    """Conservatively reject another file mod using the same game resources."""
    game = Path(game).resolve()
    files = game / _STUDIO.parent
    if files.resolve() != files:
        raise ValueError('Unexpected Mod Loader files directory link.')
    if not files.exists():
        return
    for folder in files.iterdir():
        if folder == game / _STUDIO or not folder.is_dir():
            continue
        for path in _STOCK:
            if (folder / path).exists():
                raise ValueError(f'Portraits conflict with {folder.name} at {path.name}. '
                                 'Move the conflicting file mod out of the loader folder first.')


def _checked(game, rel):
    size, digest = _STOCK[rel]
    path = game / rel
    error = f'Unsupported portrait data in {rel.name}. Keep the original portraits for this game build.'
    if path.resolve() != path or path.stat().st_size != size:
        raise ValueError(error)
    if rel == _UI:
        # Stream the large pack once during a build. No large copy is made.
        h = hashlib.sha256()
        with path.open('rb') as f:
            for block in iter(lambda: f.read(1024 * 1024), b''):
                h.update(block)
        if h.hexdigest() != digest:
            raise ValueError(error)
        return None
    data = path.read_bytes()
    allowed = _ROOT_DIGESTS if rel == _RDB else (digest,)
    if len(data) != size or hashlib.sha256(data).hexdigest() not in allowed:
        raise ValueError(error)
    return data


def layered(game):
    return (game / _RDX).stat().st_size > _STOCK[_RDX][0]


def has_accessory_mount(game):
    import index_layers
    with (game / _RDX).open('rb') as f:
        f.seek(_STOCK[_RDX][0])
        extra = f.read(8 * len(index_layers.JOURNALS))
    return any(owner == index_layers.ACCESSORIES for _, _, owner in struct.iter_unpack('<HHI', extra))


def _stock(game, *, base_only=False):
    game = Path(game).resolve()
    if layered(game):
        import index_layers
        rdx, root, original = index_layers.read(game, _RELEASE, _STOCK[_RDB], _ROOT_DIGESTS,
                                               _STOCK[_RDX], _IDS)
        if base_only:
            root = original
    else:
        rdx = _checked(game, _RDX)
        root = _checked(game, _RDB)
    for idx, file_id in ((_TINY_INDEX, 0x90f71379), (_UI_INDEX, 0x8a4c29c0)):
        if struct.unpack_from('<HHI', rdx, idx * 8) != (idx, 0xffff, file_id):
            raise ValueError('Unexpected texture mount.')
    tiny = _checked(game, _TINY)
    offsets = {}
    pos = 32
    while pos < len(root):
        length = struct.unpack_from('<Q', root, pos + 8)[0]
        if length < 48 or pos + length > len(root):
            raise ValueError('Invalid portrait index length.')
        rid = struct.unpack_from('<I', root, pos + 36)[0]
        if rid in _IDS:
            tag, length, ref, raw, kind, _, channel, flags = struct.unpack_from('<8sQQQ4I', root, pos)
            mode, at, size, file, end = struct.unpack_from('<HIIHB', root, pos + 88)
            if (tag != b'IDRK0000' or length != 101 or ref != 13 or raw != _SIZE - _HEADER
                    or kind != 8 or channel != 0xafbec60c or flags != 0x420000 or mode != 0x0401
                    or file != _UI_INDEX or end or at + size > _STOCK[_UI][0] or rid in offsets):
                raise ValueError('Unexpected face texture layout.')
            offsets[rid] = pos
        pos += (length + 3) & ~3
    if pos != len(root) or len(offsets) != 831 or len(_IDS) != len(offsets):
        raise ValueError('Incomplete stock portrait index.')
    return tiny, root, offsets


def _encode(rgba):
    if not isinstance(rgba, (bytes, bytearray)) or len(rgba) != 4 * _BLOCKS:
        raise ValueError('Portrait must contain 256 by 256 straight RGBA pixels.')
    try:
        from PIL import Image
        face = Image.frombytes('RGBA', (_EDGE, _EDGE), bytes(rgba))
        if face.getextrema()[3][1] == 0:
            raise ValueError('Cannot apply a completely transparent portrait.')
        buf = io.BytesIO()
        face.save(buf, format='DDS', pixel_format='DXT5')
        data = buf.getvalue()
    except (ImportError, OSError, KeyError) as error:
        raise ValueError('Use the full Mod Loader runtime for BC3 portrait encoding.') from error
    if len(data) != 128 + _BLOCKS or data[:4] != b'DDS ' or data[84:88] != b'DXT5':
        raise ValueError('The installed Pillow version cannot write BC3 portraits.')
    return data[128:]


def _header(stock, pos, payload):
    data = bytearray(stock[pos:pos + _HEADER])
    struct.pack_into('<QQ', data, 8, _SIZE, _SIZE - _HEADER)
    struct.pack_into('<II', data, 44, 0, zlib.crc32(payload))
    return data


def _redirect(root, pos, offset):
    # Keep the external-file flag, replace compressed storage with raw storage.
    struct.pack_into('<I', root, pos + 44, 0x20000)
    struct.pack_into('<IIH', root, pos + 90, offset, _SIZE, _TINY_INDEX)


def _verify(stock, pack, root, *, existing=False):
    tiny, original, offsets = stock
    count, residue = divmod(len(pack) - _PACK_START, _SIZE)
    if not 1 <= count <= _LIMIT or residue or len(root) != len(original):
        return False
    if pack[:_PACK_START] != tiny.ljust(_PACK_START, b'\0'):
        return False
    expected = bytearray(original)
    previous = -1
    for offset in range(_PACK_START, len(pack), _SIZE):
        rid = struct.unpack_from('<I', pack, offset + 36)[0]
        if rid <= previous or rid not in offsets:
            return False
        previous = rid
        pos = offsets[rid]
        end = offset + _HEADER
        payload = pack[end:offset + _SIZE]
        if not payload.startswith(_G1T) or pack[offset:end] != _header(original, pos, payload):
            return False
        _redirect(expected, pos, offset)
    if root == expected:
        return True
    if not existing:
        return False
    # A previous pack may predate installation or removal of the translation.
    # Check every redirect, then undo it in memory to identify the source index.
    restored = bytearray(root)
    for offset in range(_PACK_START, len(pack), _SIZE):
        rid = struct.unpack_from('<I', pack, offset + 36)[0]
        pos = offsets[rid]
        record = slice(pos, pos + 101)
        if root[record] != expected[record]:
            return False
        restored[record] = original[record]
    return hashlib.sha256(restored).hexdigest() in _ROOT_DIGESTS


def validate_override(game, pack_bytes, root_bytes):
    """Only recognize this exact two-file layout with every original row intact."""
    if not all(isinstance(d, (bytes, bytearray)) for d in (pack_bytes, root_bytes)):
        return False
    try:
        return _verify(_stock(game, base_only=True), pack_bytes, root_bytes, existing=True)
    except (ValueError, OSError, struct.error):
        return False


def build(game, portraits):
    """Map unique (group, variant) pairs to 256x256 RGBA bytes. Return mod files."""
    if not isinstance(portraits, dict) or not 1 <= len(portraits) <= _LIMIT:
        raise ValueError(f'Expected between 1 and {_LIMIT} specific portrait targets.')
    for key in portraits:
        if (type(key) is not tuple or len(key) != 2 or not all(type(v) is int for v in key)
                or key not in SUPPORTED):
            raise ValueError('Unknown scout portrait pair.')
    game = Path(game).resolve()
    check_conflicts(game)
    stock = _stock(game)
    _checked(game, _UI)
    tiny, original, offsets = stock
    pack = bytearray(tiny.ljust(_PACK_START, b'\0'))
    root = bytearray(original)
    for rid in sorted(_resource_id(*key) for key in portraits):
        pos = offsets[rid]
        payload = _G1T + _encode(portraits[_IDS[rid]])
        _redirect(root, pos, len(pack))
        pack.extend(_header(original, pos, payload))
        pack.extend(payload)
    if not _verify(stock, pack, root):
        raise ValueError('Portrait pack verification failed.')
    return {PATHS[0]: bytes(pack), PATHS[1]: bytes(root)}
