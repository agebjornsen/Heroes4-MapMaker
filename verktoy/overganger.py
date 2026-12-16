"""Myke overganger mellom terrengtyper.

Lært fra spillets egne Winds of War-kart (se FILFORMAT.md):
- Et terreng tegnes inn over et annet etter en fast rekkefølge (RANG).
- Hver overgang er en sjablong (maske) med en kode (Ø, S, V, N): hvor langt
  overgangen går inn fra hvert hjørne av ruta. Kodene ligger i spillets
  transition.Transitions.h4d (settet "land 1", 93 masker).
- Et hjørne påvirkes av naboen på skrå og de to naboene langs kantene inntil.
"""
import os
import struct

import ressurser

# lavest først: et terreng tegnes inn over terreng med lavere rang
RANG = {0: 0, 9: 1, 10: 1, 11: 1, 3: 2, 1: 3, 2: 4, 4: 5, 5: 6, 6: 7, 7: 8, 8: 9,
        12: 10, 13: 10, 14: 10, 15: 10, 16: 11, 17: 10, 18: 10}
# lag (første tall i rekkefølge-feltet); spillet legger til 0-4 tilfeldig
LAG = {0: 0, 3: 0, 9: 0, 10: 0, 11: 0, 1: 5, 5: 5, 6: 5}

# hjørne (Ø, S, V, N): (naboen på skrå, kantnabo som gir 1, kantnabo som gir 2)
HJORNER = [((-1, 1), (-1, 0), (0, 1)), ((1, 1), (0, 1), (1, 0)),
           ((1, -1), (1, 0), (0, -1)), ((-1, -1), (0, -1), (-1, 0))]


def hjorneverdi(skraa, a, b):
    if a and b:
        return 3
    if skraa and a:
        return 1
    if skraa and b:
        return 2
    if skraa:
        return 4
    return 0


def les_maskekoder():
    """Gir {kode: masketall} for settet "land 1"."""
    data, filer = ressurser.innhold(os.path.join(ressurser.SPILL, "Data", "heroes4.h4r"))
    b = ressurser.les(data, filer["transition.Transitions.h4d"])
    ln = struct.unpack_from("<H", b, 1)[0]
    antall = struct.unpack_from("<I", b, 3 + ln)[0]
    pos = 7 + ln
    koder = {}
    for i in range(antall):
        tall = struct.unpack_from("<H", b, pos + i * 165)[0]
        koder[tuple(int(c) for c in f"{tall:04d}")] = i
    return koder


def beregn(terreng_av, rnd, koder):
    """terreng_av(x, y) -> (type, variant) eller None utenfor kartet.

    Gir {(x, y): [overgang, ...]} der en overgang er 5 byte:
    type, variant, maske (u16), rekkefølge.

    To varianter av samme terreng (for eksempel lyst og mørkt gress) får også myke overganger:
    variant 0 tegnes inn over variant 1, slik spillets kart som oftest gjør det.
    """
    def overganger_for(x, y):
        egen = terreng_av(x, y)
        if egen is None:
            return []
        naboer = {}      # (type, None) for høyere terreng, (type, 0) for lys variant av samme terreng
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                n = terreng_av(x + dx, y + dy)
                if not n:
                    continue
                if RANG.get(n[0], 0) > RANG.get(egen[0], 0):
                    naboer.setdefault((n[0], None), n[1])
                elif n[0] == egen[0] and n[1] == 0 and egen[1] != 0:
                    naboer[(n[0], 0)] = 0
        ut = []
        for nøkkel in sorted(naboer, key=lambda t: (t[1] is None, RANG.get(t[0], 0))):
            t2, kun_variant = nøkkel

            def har(d):
                n = terreng_av(x + d[0], y + d[1])
                return bool(n and n[0] == t2 and (kun_variant is None or n[1] == kun_variant))
            kode = tuple(hjorneverdi(har(s), har(a), har(b)) for s, a, b in HJORNER)
            if not any(kode):
                continue
            if kode in koder:
                deler = [kode]
            else:
                deler = [tuple(v if j == i else 0 for j in range(4)) for i, v in enumerate(kode) if v]
            for k in deler:
                m = koder[k]
                lag = rnd.randrange(10) if kun_variant is not None else LAG.get(t2, 15) + rnd.randrange(5)
                ut.append(bytes([t2, naboer[nøkkel], m & 255, m >> 8, lag]))
        return ut
    return overganger_for
