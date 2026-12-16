"""Lese og skrive Heroes 4-kartfiler (.h4c).

En .h4c-fil er: et lite hode (H4CAMPAIGN + 5 byte) og deretter
gzip-komprimerte kartdata.
"""
import os, struct, zlib

MAGI = b"H4CAMPAIGN"
UTVIDELSE = {0: "originalspillet", 1: "Gathering Storm", 2: "Winds of War"}


def les_fil(sti):
    data = open(sti, "rb").read()
    if not data.startswith(MAGI):
        raise ValueError("ikke en H4CAMPAIGN-fil")
    pos = data.find(b"\x1f\x8b\x08")
    hode = data[:pos]
    d = zlib.decompressobj(16 + zlib.MAX_WBITS)
    innhold = d.decompress(data[pos:]) + d.flush()
    if d.unused_data:
        raise ValueError(f"{len(d.unused_data)} ekstra byte etter gzip-data")
    return hode, innhold


def finnes(sti):
    """Stien til en fil som allerede har dette navnet, i mappen selv eller i arkiv/ ved siden av, ellers None."""
    for s in (sti, os.path.join(os.path.dirname(sti), "arkiv", os.path.basename(sti))):
        if os.path.exists(s):
            return s
    return None


def gzip_ledd(innhold):
    """Kartdataene pakket som ett gzip-ledd, med gzip-hode som i originalfilene: ingen flagg, tid 0, OS 0x0b (NTFS)."""
    k = zlib.compressobj(9, zlib.DEFLATED, -zlib.MAX_WBITS)
    raadata = k.compress(innhold) + k.flush()
    return (b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\x0b" + raadata
            + struct.pack("<II", zlib.crc32(innhold) & 0xFFFFFFFF, len(innhold) & 0xFFFFFFFF))


def skriv_fil(sti, hode, innhold):
    """Skriv en kartfil. Skriver aldri over et kart som finnes (ferdige kart blir stående).
    innhold: kartdataene (pakkes her), eller ferdige bytes etter hodet når innhold er en liste (kampanjer)."""
    if finnes(sti):
        raise FileExistsError(f"{finnes(sti)} finnes allerede; velg et annet navn (ferdige kart lages ikke om)")
    gz = b"".join(innhold) if isinstance(innhold, list) else gzip_ledd(innhold)
    with open(sti, "xb") as f:      # "x": feiler hvis fila har kommet til siden sjekken over
        f.write(hode + gz)


class Leser:
    def __init__(self, data, pos=0):
        self.data, self.pos = data, pos

    def u8(self):
        v = self.data[self.pos]; self.pos += 1; return v

    def u16(self):
        v, = struct.unpack_from("<H", self.data, self.pos); self.pos += 2; return v

    def u32(self):
        v, = struct.unpack_from("<I", self.data, self.pos); self.pos += 4; return v

    def tekst(self):
        n = self.u16()
        s = self.data[self.pos:self.pos + n].decode("latin-1"); self.pos += n
        return s


def les_hode(innhold):
    """Leser starten av kartdataene: versjon, størrelse, spillere, navn og beskrivelse."""
    r = Leser(innhold)
    info = {"format": r.u16()}
    info["utvidelse"] = r.u16() if info["format"] >= 0x1d else (1 if info["format"] == 0x1c else 0)
    info["storrelse"] = r.u16()
    info["nivaaer"] = r.u8()
    info["ukjent1"] = r.u32()
    antall = r.u8()
    info["spillere"] = [tuple(r.data[r.pos + 5 * i:r.pos + 5 * i + 5]) for i in range(antall)]
    r.pos += 5 * antall
    info["navn_pos"] = r.pos
    info["navn"] = r.tekst()
    info["vanskelighet"] = r.u8()
    info["beskrivelse"] = r.tekst()
    info["slutt_pos"] = r.pos
    return info


def bytt_navn(innhold, navn=None, beskrivelse=None):
    info = les_hode(innhold)
    navn = info["navn"] if navn is None else navn
    beskrivelse = info["beskrivelse"] if beskrivelse is None else beskrivelse
    def tekst(s):
        b = s.encode("latin-1")
        return struct.pack("<H", len(b)) + b
    ny = tekst(navn) + bytes([info["vanskelighet"]]) + tekst(beskrivelse)
    return innhold[:info["navn_pos"]] + ny + innhold[info["slutt_pos"]:]


if __name__ == "__main__":
    import sys
    for sti in sys.argv[1:]:
        hode, innhold = les_fil(sti)
        i = les_hode(innhold)
        print(f"{i['navn']!r}: {UTVIDELSE[i['utvidelse']]}, {i['storrelse']}x{i['storrelse']}, "
              f"{i['nivaaer']} nivå, {len(i['spillere'])} spillere, vanskelighet {i['vanskelighet']}")
        print("   ", i["beskrivelse"][:100].replace("\n", " "))
