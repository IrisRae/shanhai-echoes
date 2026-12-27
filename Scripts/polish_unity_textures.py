"""Generate the project icon and the two periodic river normal maps."""
from math import cos, pi, sin, sqrt
from pathlib import Path
from struct import pack
from zlib import compress, crc32


ART = Path(__file__).resolve().parents[1] / "Unity/Assets/Art"


def png(path, size, pixel):
    def chunk(kind, data):
        return pack(">I", len(data)) + kind + data + pack(">I", crc32(kind + data) & 0xffffffff)

    rows = (b"\0" + bytes(channel for x in range(size) for channel in pixel(x, y))
            for y in range(size))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", compress(b"".join(rows), 9)) + chunk(b"IEND", b""))


def normal(waves, x, y):
    dx, dy = 0.0, 0.0
    for u, v, weight, offset in waves:
        wave = cos(2 * pi * (x * u + y * v) / 256 + offset) * weight
        dx += wave * u
        dy -= wave * v
    length = sqrt(dx * dx + dy * dy + 1)
    return tuple(round((value / length + 1) * 127.5) for value in (dx, dy, 1))


def icon(x, y):
    ink, jade, muted, warm = (7, 19, 24), (79, 168, 155), (156, 179, 177), (255, 233, 200)
    if (x - 169) ** 2 + (y - 79) ** 2 <= 14 ** 2:
        return warm
    ridge = min(157 - 48 * max(0, 1 - abs(x - 84) / 42), 157 - 38 * max(0, 1 - abs(x - 149) / 34))
    if 36 <= x <= 213 and ridge <= y <= 160:
        return muted if y - ridge < 3 else jade
    if 44 <= x <= 207 and any(abs(y - (line + 5 * sin(x * .045 + line))) < 2 for line in (176, 190, 204)):
        return jade
    return ink


png(ART / "ShanhaiIcon.png", 256, icon)
for name, waves in {
    "WaterCurrent": [(2, 1, .075, .3), (3, -2, .05, 1.1), (1, 4, .035, 1.7), (7, 3, .012, .6)],
    "WaterRipples": [(4, 9, .022, .9), (7, -3, .025, 2.9), (13, 4, .011, 1.2), (3, 6, .02, 4.4)],
}.items():
    png(ART / f"Textures/Landscape/{name}.png", 256, lambda x, y: normal(waves, x, y))
