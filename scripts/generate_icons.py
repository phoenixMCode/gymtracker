"""Render the app's geometric barbell mark without external dependencies."""
from pathlib import Path
import struct
import zlib

ROOT = Path(__file__).resolve().parents[1] / 'app' / 'static'
SHAPES = [(72, 72, 368, 368, 88, (197, 43, 50)),
          (154, 236, 204, 40, 8, (255, 255, 255)),
          (134, 166, 48, 180, 12, (255, 255, 255)),
          (330, 166, 48, 180, 12, (255, 255, 255)),
          (104, 210, 24, 92, 8, (255, 255, 255)),
          (384, 210, 24, 92, 8, (255, 255, 255))]


def pixel(x, y):
    color = (238, 234, 221)
    for left, top, width, height, radius, fill in SHAPES:
        dx = max(left + radius - x, 0, x - (left + width - radius))
        dy = max(top + radius - y, 0, y - (top + height - radius))
        if dx * dx + dy * dy <= radius * radius:
            color = fill
    return color


def chunk(kind, data):
    return struct.pack('!I', len(data)) + kind + data + struct.pack('!I', zlib.crc32(kind + data))


for size in (32, 180, 192, 512):
    rows = bytearray()
    for y in range(size):
        rows.append(0)
        for x in range(size):
            samples = [pixel((x + ox) * 512 / size, (y + oy) * 512 / size)
                       for ox in (.25, .75) for oy in (.25, .75)]
            rows.extend(round(sum(c[i] for c in samples) / 4) for i in range(3))
    png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('!2I5B', size, size, 8, 2, 0, 0, 0))
    png += chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b'')
    (ROOT / f'icon-{size}.png').write_bytes(png)
