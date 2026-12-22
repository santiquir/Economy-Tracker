#!/usr/bin/env python3
"""Genera static/icon.ico minimalista (PNG 64x64 embebido en contenedor ICO) usando solo stdlib."""

import math
from pathlib import Path
import struct
import zlib

ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "static" / "icon.ico"


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def _clamp_u8(val: float) -> int:
    return max(0, min(255, int(round(val))))


def _blend(dst: tuple[float, float, float, float], src: tuple[float, float, float, float]):
    sr, sg, sb, sa = src
    dr, dg, db, da = dst
    out_a = sa + da * (1.0 - sa)
    if out_a <= 1e-6:
        return (0.0, 0.0, 0.0, 0.0)
    return (
        (sr * sa + dr * da * (1.0 - sa)) / out_a,
        (sg * sa + dg * da * (1.0 - sa)) / out_a,
        (sb * sa + db * da * (1.0 - sa)) / out_a,
        out_a,
    )


def _rounded_rect_sdf(x: float, y: float, cx: float, cy: float, hx: float, hy: float, r: float) -> float:
    dx = abs(x - cx) - (hx - r)
    dy = abs(y - cy) - (hy - r)
    return math.hypot(max(dx, 0.0), max(dy, 0.0)) + min(max(dx, dy), 0.0) - r


def _segment_dist(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    denom = vx * vx + vy * vy
    t = 0.0 if denom <= 1e-9 else max(0.0, min(1.0, (wx * vx + wy * vy) / denom))
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))


def _dist_monograma_et(px: float, py: float) -> float:
    """Monograma geométrico limpio 'ET' centrado sobre lienzo 64x64."""
    dists = [
        # Letra E
        _segment_dist(px, py, 16.5, 20.5, 16.5, 43.5),
        _segment_dist(px, py, 16.5, 20.5, 29.0, 20.5),
        _segment_dist(px, py, 16.5, 32.0, 26.5, 32.0),
        _segment_dist(px, py, 16.5, 43.5, 29.0, 43.5),
        # Letra T
        _segment_dist(px, py, 34.5, 20.5, 48.0, 20.5),
        _segment_dist(px, py, 41.25, 20.5, 41.25, 43.5),
    ]
    return min(dists)


def generar_png_rgba(size: int = 64) -> bytes:
    raw_rows = bytearray()
    cx = (size - 1) / 2.0
    cy = (size - 1) / 2.0
    for y in range(size):
        raw_rows.append(0)
        for x in range(size):
            px = x + 0.5
            py = y + 0.5
            d_box = _rounded_rect_sdf(px, py, cx, cy, 29.0, 29.0, 11.0)
            color = (0.0, 0.0, 0.0, 0.0)
            alpha_box = max(0.0, min(1.0, 0.7 - d_box))
            if alpha_box > 0.0:
                # Fondo sobrio #0c0d10
                color = (12.0, 13.0, 16.0, alpha_box)

                # Borde fino #363d4a
                d_border = abs(d_box + 1.2) - 1.1
                alpha_border = max(0.0, min(1.0, 0.7 - d_border))
                if alpha_border > 0.0:
                    color = _blend(color, (54.0, 61.0, 74.0, alpha_border))

                # Monograma ET en #ededf0
                d_glyph = _dist_monograma_et(px, py) - 2.15
                alpha_glyph = max(0.0, min(1.0, 0.7 - d_glyph))
                if alpha_glyph > 0.0:
                    color = _blend(color, (237.0, 237.0, 240.0, alpha_glyph))

            r, g, b, a = color
            raw_rows.extend((_clamp_u8(r), _clamp_u8(g), _clamp_u8(b), _clamp_u8(a)))

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), level=9)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def construir_ico_desde_png(png_bytes: bytes, size: int = 64) -> bytes:
    header = struct.pack("<HHH", 0, 1, 1)
    dim = 0 if size >= 256 else size
    entry = struct.pack(
        "<BBBBHHII",
        dim,
        dim,
        0,
        0,
        1,
        32,
        len(png_bytes),
        6 + 16,
    )
    return header + entry + png_bytes


def main() -> None:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    png_data = generar_png_rgba(64)
    ico_data = construir_ico_desde_png(png_data, 64)
    OUT_PATH.write_bytes(ico_data)
    print(f"Ícono generado: {OUT_PATH} ({len(ico_data)} bytes)")


if __name__ == "__main__":
    main()
