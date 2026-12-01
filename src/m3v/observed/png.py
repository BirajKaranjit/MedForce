"""Minimal 8-bit grayscale PNG encoder/decoder (stdlib only; filters 0-4 on decode)."""

from __future__ import annotations

import struct
import zlib

import numpy as np
from numpy.typing import NDArray

_SIG = b"\x89PNG\r\n\x1a\n"


def _chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def encode_png(img: NDArray[np.uint8]) -> bytes:
    """Encode a 2-D uint8 array as a grayscale PNG with no metadata chunks."""
    if img.ndim != 2 or img.dtype != np.uint8:
        raise ValueError("expected a 2-D uint8 array")
    h, w = img.shape
    raw = b"".join(b"\x00" + img[r].tobytes() for r in range(h))
    header = struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)
    return _SIG + _chunk(b"IHDR", header) + _chunk(b"IDAT", zlib.compress(raw, 9)) + _chunk(b"IEND", b"")


def decode_png(data: bytes) -> NDArray[np.uint8]:
    """Decode an 8-bit grayscale PNG into a 2-D uint8 array.

    Raises:
        ValueError: if the data is not an 8-bit grayscale, non-interlaced PNG.
    """
    if not data.startswith(_SIG):
        raise ValueError("not a PNG")
    pos, idat, w, h = len(_SIG), b"", 0, 0
    while pos + 8 <= len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        kind, body = data[pos + 4 : pos + 8], data[pos + 8 : pos + 8 + length]
        if kind == b"IHDR":
            w, h, depth, ctype, _c, _f, interlace = struct.unpack(">IIBBBBB", body)
            if (depth, ctype, interlace) != (8, 0, 0):
                raise ValueError("only 8-bit grayscale non-interlaced PNG is supported")
        elif kind == b"IDAT":
            idat += body
        pos += 12 + length
    raw = zlib.decompress(idat)
    out = np.zeros((h, w), dtype=np.int32)
    stride = w + 1
    for r in range(h):
        ft, line = (
            raw[r * stride],
            np.frombuffer(raw[r * stride + 1 : (r + 1) * stride], dtype=np.uint8).astype(np.int32),
        )
        prev = out[r - 1] if r else np.zeros(w, dtype=np.int32)
        if ft == 0:
            cur = line
        elif ft == 1:
            cur = np.cumsum(line) & 0xFF
        elif ft == 2:
            cur = (line + prev) & 0xFF
        else:  # 3 (average) and 4 (Paeth) need left neighbours: do it sequentially
            cur = np.zeros(w, dtype=np.int32)
            for i in range(w):
                a = cur[i - 1] if i else 0
                b = prev[i]
                c = prev[i - 1] if i else 0
                if ft == 3:
                    pred = (a + b) // 2
                elif ft == 4:
                    p = a + b - c
                    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                    pred = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
                else:
                    raise ValueError(f"bad PNG filter {ft}")
                cur[i] = (line[i] + pred) & 0xFF
        out[r] = cur
    return out.astype(np.uint8)
