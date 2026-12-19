#!/usr/bin/env python3
"""Genera static/icon.ico (PNG 64x64 embebido en contenedor ICO) usando solo stdlib."""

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
    out_r = (sr * sa + dr * da * (1.0 - sa)) / out_a
    out_g = (sg * sa + dg * da * (1.0 - sa)) / out_a
    out_b = (sb * sa + db * da * (1.0 - sa)) / out_a
    return (out_r, out_g, out_b, out_a)


def _rounded_rect_sdf(x: float, y: float, cx: float, cy: float, hx: float, hy: float, r: float) -> float:
    dx = abs(x - cx) - (hx - r)
    dy = abs(y - cy) - (hy - r)
    ox = max(dx, 0.0)
    oy = max(dy, 0.0)
    return math.hypot(ox, oy) + min(max(dx, dy), 0.0) - r


def _segment_dist(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    denom = vx * vx + vy * vy
    t = 0.0 if denom <= 1e-9 else max(0.0, min(1.0, (wx * vx + wy * vy) / denom))
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))


def _dist_monograma_b(px: float, py: float) -> float:
    """Forma vectorial simple de '₿' (barras verticales + doble panza redondeada)."""
    # Coordenadas normalizadas sobre 64x64
    dists = [
        _segment_dist(px, py, 24.0, 18.0, 24.0, 46.0),  # asta izquierda
        _segment_dist(px, py, 29.0, 13.5, 29.0, 19.0),  # trazo superior 1
        _segment_dist(px, py, 34.5, 13.5, 34.5, 19.0),  # trazo superior 2
        _segment_dist(px, py, 29.0, 45.0, 29.0, 50.5),  # trazo inferior 1
        _segment_dist(px, py, 34.5, 45.0, 34.5, 50.5),  # trazo inferior 2
        _segment_dist(px, py, 24.0, 19.0, 35.0, 19.0),  # techo superior
        _segment_dist(px, py, 24.0, 31.5, 36.0, 31.5),  # barra media
        _segment_dist(px, py, 24.0, 45.0, 36.5, 45.0),  # base inferior
        abs(math.hypot(px - 35.0, py - 25.25) - 6.25) if px >= 34.5 else 99.0,  # curva sup
        abs(math.hypot(px - 36.2, py - 38.25) - 6.75) if px >= 35.5 else 99.0,  # curva inf
    ]
    return min(dists)


def generar_png_rgba(size: int = 64) -> bytes:
    raw_rows = bytearray()
    cx = (size - 1) / 2.0
    cy = (size - 1) / 2.0
    for y in range(size):
        raw_rows.append(0)  # filter type 0
        for x in range(size):
            px = x + 0.5
            py = y + 0.5
            d_box = _rounded_rect_sdf(px, py, cx, cy, 29.0, 29.0, 13.0)
            t = max(0.0, min(1.0, (px + py) / (2.0 * size)))
            # Fondo degradado #141c28 -> #0f141c
            bg_r = 20.0 * (1.0 - t) + 15.0 * t
            bg_g = 28.0 * (1.0 - t) + 20.0 * t
            bg_b = 40.0 * (1.0 - t) + 28.0 * t
            # Borde degradado #3b82f6 -> #10b981
            ac_r = 59.0 * (1.0 - t) + 16.0 * t
            ac_g = 130.0 * (1.0 - t) + 185.0 * t
            ac_b = 246.0 * (1.0 - t) + 129.0 * t

            color = (0.0, 0.0, 0.0, 0.0)
            alpha_box = max(0.0, min(1.0, 0.7 - d_box))
            if alpha_box > 0.0:
                color = (bg_r, bg_g, bg_b, alpha_box)

                # Halo circular interior
                d_circle = math.hypot(px - cx, py - cy) - 18.0
                alpha_halo = max(0.0, min(1.0, 0.7 - d_circle)) * 0.22
                if alpha_halo > 0.0:
                    color = _blend(color, (ac_r, ac_g, ac_b, alpha_halo))

                # Borde del icono
                d_border = abs(d_box + 1.6) - 1.5
                alpha_border = max(0.0, min(1.0, 0.7 - d_border))
                if alpha_border > 0.0:
                    color = _blend(color, (ac_r, ac_g, ac_b, alpha_border))

                # Monograma central ₿ en #f8fafc
                d_glyph = _dist_monograma_b(px, py) - 2.1
                alpha_glyph = max(0.0, min(1.0, 0.7 - d_glyph))
                if alpha_glyph > 0.0:
                    color = _blend(color, (248.0, 250.0, 252.0, alpha_glyph))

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
    header = struct.pack("<HHH", 0, 1, 1)  # reservado=0, tipo=1(ICO), cantidad=1
    dim = 0 if size >= 256 else size
    entry = struct.pack(
        "<BBBBHHII",
        dim,  # ancho
        dim,  # alto
        0,  # paleta
        0,  # reservado
        1,  # planos
        32,  # bpp
        len(png_bytes),
        6 + 16,  # offset del PNG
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
