"""Lag enkle PNG-bilder med bare standardbiblioteket."""
import struct, zlib

def lagre_png(sti, bredde, hoyde, piksler, skala=4):
    """piksler: liste med (r,g,b), rad for rad."""
    rader = b""
    for y in range(hoyde):
        rad = b"".join(bytes(piksler[y * bredde + x]) * skala for x in range(bredde))
        rader += (b"\x00" + rad) * skala
    def blokk(t, data):
        return struct.pack(">I", len(data)) + t + data + struct.pack(">I", zlib.crc32(t + data) & 0xFFFFFFFF)
    png = (b"\x89PNG\r\n\x1a\n"
           + blokk(b"IHDR", struct.pack(">IIBBBBB", bredde * skala, hoyde * skala, 8, 2, 0, 0, 0))
           + blokk(b"IDAT", zlib.compress(rader, 9)) + blokk(b"IEND", b""))
    open(sti, "wb").write(png)

def farge(v):
    """Gi hvert tall en tydelig egen farge."""
    if v == 0: return (0, 0, 0)
    h = (v * 2654435761) & 0xFFFFFF
    return ((h >> 16) | 0x40, ((h >> 8) & 255) | 0x40, (h & 255) | 0x40)
