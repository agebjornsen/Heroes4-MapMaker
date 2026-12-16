"""Finne objektene i et Heroes 4-kart.

Listen begynner med u32 antall. Hver post begynner med
i32 x, i32 y, i32 nivå, u8 slag:
  slag 0 = objekt: tekst navn, u16 0, 3 x (u16 id, tekst) = type / undertype /
           terreng, så data som avhenger av typen.
  slag 1 = hær: u16 versjon (alltid 9), u8 eier (6 = nøytral), u16 0, 7 plasser
           (0xff tom, 0 skapning, 1 helt) ...
Vi kjenner ikke lengden på dataene for alle typer ennå, så en post
regnes å vare til neste post begynner.
"""
import re
import struct

NULL2 = bytes(2)
NULL4 = bytes(4)


def _tekst(d, p):
    n = struct.unpack_from("<H", d, p)[0]
    return d[p + 2:p + 2 + n], p + 2 + n


def er_objekt(d, p, storrelse):
    if p + 17 > len(d):
        return None
    x, y = struct.unpack_from("<ii", d, p)
    if not (-16 <= x < storrelse + 16 and -16 <= y < storrelse + 16 and d[p + 8] < 2
            and d[p + 9:p + 13] == NULL4):
        return None
    n = struct.unpack_from("<H", d, p + 13)[0]
    navn = d[p + 15:p + 15 + n]
    if not (3 < n < 80 and b"." in navn and re.fullmatch(rb"[ -~]+", navn)):
        return None
    q = p + 15 + n
    if d[q:q + 2] != NULL2:
        return None
    q += 2
    kat = []
    for _ in range(3):
        if q + 4 > len(d):
            return None
        cid = struct.unpack_from("<H", d, q)[0]
        s, q = _tekst(d, q + 2)
        if not re.fullmatch(rb"[ -~]*", s):
            return None
        kat.append((cid, s.decode()))
    return {"pos": p, "x": x, "y": y, "nivaa": d[p + 8], "navn": navn.decode(),
            "type": kat[0][1], "undertype": kat[1][1], "terreng": kat[2][1],
            "kategorier": kat, "data_start": q}


def er_haer(d, p, storrelse):
    if p + 20 > len(d):
        return None
    x, y, niv = struct.unpack_from("<iii", d, p)
    if not (-16 <= x < storrelse + 16 and -16 <= y < storrelse + 16 and niv in (0, 1) and d[p + 12] == 1):
        return None
    versjon = struct.unpack_from("<H", d, p + 13)[0]
    if not (versjon == 9 and d[p + 15] <= 6 and d[p + 16:p + 18] == NULL2
            and d[p + 18] in (0, 1, 0xff)):
        return None
    return {"pos": p, "x": x, "y": y, "nivaa": niv, "navn": "", "type": "army",
            "undertype": "", "terreng": "", "eier": d[p + 15], "data_start": p + 13}


def finn_objekter(d, storrelse, fra, til):
    """Let gjennom d[fra:til] etter objekter og hærer. Hver får 'slutt' = start på neste."""
    funnet = []
    p = fra
    while p < til:
        o = er_objekt(d, p, storrelse) or er_haer(d, p, storrelse)
        if o:
            funnet.append(o)
            p = o["data_start"]
        else:
            p += 1
    for a, b in zip(funnet, funnet[1:]):
        a["slutt"] = b["pos"]
    if funnet:
        funnet[-1]["slutt"] = til
    return funnet


def finn_objektliste(d, storrelse, fra, til):
    """Finn den ekte objektlisten: der u32-antallet foran stemmer med det vi finner."""
    alle = finn_objekter(d, storrelse, fra, til)
    for k, o in enumerate(alle):
        if o["pos"] >= 4 and struct.unpack_from("<I", d, o["pos"] - 4)[0] == len(alle) - k:
            if k:
                alle[k - 1]["slutt"] = alle[k - 1]["data_start"]
            return alle[k:]
    return None


def bygg_liste(d, liste, poster):
    """Lag nye kartdata der objektlisten `liste` er byttet ut med `poster` (rå bytes)."""
    start = liste[0]["pos"] - 4
    slutt = liste[-1]["slutt"]
    return d[:start] + struct.pack("<I", len(poster)) + b"".join(poster) + d[slutt:]


def flytt(post, x, y, nivaa=None):
    """Kopi av en rå post med ny posisjon."""
    b = bytearray(post)
    struct.pack_into("<ii", b, 0, x, y)
    if nivaa is not None:
        b[8] = nivaa
    return bytes(b)
