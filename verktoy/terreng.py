"""Lese terrenget i et Heroes 4-kart.

Terrenget ligger etter objektene. Bare ruter innenfor en diamant midt
i kartet er med, lagret rad for rad, ett nivå om gangen.

Hver rute:
  u8 type, u8 variant, 5 byte (ukjent), u16 (alltid 8), u8 n,
  n x 5 byte overganger (type, variant, u16 maske, u8 rekkefølge),
  u8 m, m x 4 byte veier
Kilde: beskrivelsen i github.com/Anbrose/hommiv-remake-macos (tools/h4map.py).
"""

TYPER = ["vann", "gress", "ulendt", "sump", "vulkansk", "snø", "sand", "jord",
         "underjordisk", "elv", "lavaelv", "iselv", "magiske sletter", "livets mark",
         "fortryllet stein", "forbannet jord", "svidd jord", "magisk hage", "ærens mark"]

FARGER = [(40, 80, 200), (60, 160, 60), (140, 120, 90), (80, 110, 60), (160, 60, 30),
          (235, 235, 245), (220, 200, 120), (140, 100, 60), (90, 80, 80), (60, 120, 220),
          (220, 90, 30), (180, 220, 240), (170, 120, 210), (200, 220, 120), (120, 160, 170),
          (120, 40, 90), (70, 50, 40), (120, 200, 90), (200, 160, 220)]


def diamant(storrelse):
    midt = (storrelse - 1) / 2
    return [(r, k) for r in range(storrelse) for k in range(storrelse)
            if abs(r - midt) + abs(k - midt) <= storrelse / 2]


def les_ruter(d, pos, antall):
    """Prøv å lese `antall` ruter fra `pos`. Gir (ruter, sluttpos) eller (None, pos)."""
    ruter = []
    for _ in range(antall):
        if pos + 11 > len(d):
            return None, pos
        t, v = d[pos], d[pos + 1]
        n = d[pos + 9]
        if t > 18 or v > 3 or n > 8 or d[pos + 7:pos + 9] != b"\x08\x00":
            return None, pos
        q = pos + 10
        overganger = [tuple(d[q + 5 * i:q + 5 * i + 5]) for i in range(n)]
        q += 5 * n
        m = d[q]
        if m > 8:
            return None, pos
        veier = [tuple(d[q + 1 + 4 * i:q + 5 + 4 * i]) for i in range(m)]
        ruter.append({"type": t, "variant": v, "ukjent": d[pos + 2:pos + 7],
                      "overganger": overganger, "veier": veier})
        pos = q + 1 + 4 * m
    return ruter, pos


def finn_terreng(d, storrelse, nivaaer, fra=0):
    """Let etter stedet der hele terrenget kan leses. Gir (start, slutt, ruter)."""
    antall = len(diamant(storrelse)) * nivaaer
    pos = fra
    while True:
        pos = d.find(b"\x08\x00", pos + 1)
        if pos < 0:
            return None
        start = pos - 7
        if start >= fra:
            ruter, slutt = les_ruter(d, start, antall)
            if ruter is not None:
                return start, slutt, ruter


def rutenett(ruter, storrelse, nivaaer):
    felt = diamant(storrelse)
    nett = []
    for n in range(nivaaer):
        g = [[None] * storrelse for _ in range(storrelse)]
        for (r, k), rute in zip(felt, ruter[n * len(felt):(n + 1) * len(felt)]):
            g[r][k] = rute
        nett.append(g)
    return nett
