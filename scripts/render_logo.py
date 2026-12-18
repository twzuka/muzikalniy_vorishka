"""Render the simple, rectangle-based SVG to transparent PNG and Windows ICO."""

from __future__ import annotations

import struct
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1] / "assets" / "logo"
SVG_NS = "{http://www.w3.org/2000/svg}"
GRID = 32


def chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def render(size: int) -> bytes:
    root = ET.parse(ROOT / "cat.svg").getroot()
    pixels = bytearray(GRID * GRID * 4)
    for group in root.findall(f"{SVG_NS}g"):
        color = group.attrib["fill"].lstrip("#")
        rgba = bytes.fromhex(color) + b"\xff"
        for rect in group.findall(f"{SVG_NS}rect"):
            x, y, width, height = (int(rect.attrib[k]) for k in ("x", "y", "width", "height"))
            for row in range(y, y + height):
                for column in range(x, x + width):
                    offset = (row * GRID + column) * 4
                    pixels[offset : offset + 4] = rgba

    rows = []
    for y in range(size):
        row = bytearray(b"\x00")
        for x in range(size):
            offset = ((y * GRID // size) * GRID + x * GRID // size) * 4
            row.extend(pixels[offset : offset + 4])
        rows.append(bytes(row))
    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b"")


def main() -> None:
    for size in (256, 512, 1024):
        (ROOT / f"cat-{size}.png").write_bytes(render(size))

    sizes = (16, 24, 32, 48, 64, 128, 256)
    images = [render(size) for size in sizes]
    offset = 6 + 16 * len(sizes)
    entries = []
    for size, image in zip(sizes, images):
        dimension = size if size < 256 else 0
        entries.append(struct.pack("<BBBBHHII", dimension, dimension, 0, 0, 1, 32, len(image), offset))
        offset += len(image)
    (ROOT / "cat.ico").write_bytes(struct.pack("<HHH", 0, 1, len(sizes)) + b"".join(entries) + b"".join(images))


if __name__ == "__main__":
    main()
