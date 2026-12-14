"""Read the base UV layout of a creator head."""
import struct
import numpy as np


def face_uv(data, offset, number):
    """Read TEXCOORD0 on the immediately following interleaved skinning stream."""
    at = offset + 16 + number * 20
    _, stride, size, _ = struct.unpack_from('<4I', data, at)
    if stride != 56 or size != number:
        raise ValueError('Unrecognized face UV layout')
    uv = np.ndarray((size, 2), '<f2', buffer=data, offset=at+16+44,
                    strides=(stride, 2)).astype(np.float32)
    if not (np.isfinite(uv).all() and uv.min() >= 0 and uv.max() <= 1.01):
        raise ValueError('Invalid face UV data')
    return uv.clip(0, .99999)
