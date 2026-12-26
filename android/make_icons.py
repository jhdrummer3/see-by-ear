"""Draw the launcher icon (a yellow road under a night sky, with sound waves) as PNG files."""
import math, os, struct, sys, zlib

def png(path, size, px):
    raw = b"".join(b"\0" + bytes(px[y * size * 4:(y + 1) * size * 4]) for y in range(size))
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))

def icon(size):
    px = bytearray(size * size * 4)
    for y in range(size):
        for x in range(size):
            u, v = (x + 0.5) / size, (y + 0.5) / size
            r = math.hypot(u - 0.5, v - 0.5)
            if r > 0.48:
                continue
            col = (20, 30, 80)
            if v > 0.45:
                col = (40, 140, 60)
                half = 0.05 + (v - 0.45) * 0.8
                if abs(u - 0.5) < half:
                    col = (90, 90, 100)
                    if abs(u - 0.5) < 0.015 + (v - 0.45) * 0.05 and int(v * 20) % 2 == 0:
                        col = (255, 220, 60)
            for k in (1, 2, 3):
                d = math.hypot(u - 0.5, v - 0.45)
                if abs(d - 0.08 * k) < 0.012 and v < 0.45:
                    col = (255, 220, 60)
            i = (y * size + x) * 4
            px[i:i + 4] = bytes((*col, 255))
    return px

out = sys.argv[1]
for name, size in (("mdpi", 48), ("hdpi", 72), ("xhdpi", 96), ("xxhdpi", 144), ("xxxhdpi", 192)):
    d = os.path.join(out, "mipmap-" + name)
    os.makedirs(d, exist_ok=True)
    png(os.path.join(d, "ic_launcher.png"), size, icon(size))
