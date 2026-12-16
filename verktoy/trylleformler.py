"""Trylleformlene i spillet med nummeret de har i kartfila. Lager data\\trylleformler.json (bare lesing av spillet).

Nummeret står i heroes4.exe: en liste med (peker til nøkkelord, i32 nummer), sortert på nøkkelordet. Navn, nivå og
skole står i text.h4r (table.Spells). I en helt i kartfila er trylleformlene et bitfelt på 24 byte etter ferdighetene
(se historie.gi_trylleformler): trylleformel nummer n er bit n - 1. Kontrollert mot kampanjeheltene 3. des. 2026
(Solymr får bare Order, Mazellian bare Death, Carsas bare Chaos).
Kjøre: py verktoy/trylleformler.py          lager tabellen
       py verktoy/trylleformler.py <.raw>   viser trylleformlene til heltene i et utpakket kart
"""
import json
import os
import struct
import sys

import ressurser
import stier


def _fra_exe():
    b = open(os.path.join(stier.SPILLMAPPE, "heroes4.exe"), "rb").read()
    pe = struct.unpack_from("<I", b, 0x3c)[0]
    nsek = struct.unpack_from("<H", b, pe + 6)[0]
    opt = struct.unpack_from("<H", b, pe + 20)[0]
    base = struct.unpack_from("<I", b, pe + 52)[0]
    seksjoner = [struct.unpack_from("<IIII", b, pe + 24 + opt + 40 * i + 8) for i in range(nsek)]

    def til_va(off):
        return next(base + va + off - raw for _, va, rs, raw in seksjoner if raw <= off < raw + rs)

    def tekst(v):
        v -= base
        for _, va, rs, raw in seksjoner:
            if va <= v < va + rs:
                o = raw + v - va
                s = b[o:b.find(b"\0", o)]
                return s.decode("latin-1") if 0 < len(s) < 40 and all(32 <= c < 127 for c in s) else None
        return None

    mål = struct.pack("<I", til_va(b.find(b"\0raise skeletons\0") + 1))
    p = b.find(mål)
    while tekst(struct.unpack_from("<I", b, p - 8)[0]):
        p -= 8
    ut = {}
    while (n := tekst(struct.unpack_from("<I", b, p)[0])):
        ut.setdefault(n, struct.unpack_from("<i", b, p + 4)[0])     # bakerst kommer drikker og virkninger på nytt
        p += 8
    return ut


def lag_tabell():
    nummer = _fra_exe()
    tabell = {}
    for r in ressurser.les_tabell("text.h4r", "table.Spells.h4d")[1:]:
        if len(r) < 6 or r[0] not in nummer or r[1] == "not applicable" or not r[3]:
            continue
        tabell[r[0]] = {"navn": r[1], "nr": nummer[r[0]], "nivå": int(r[3]), "skole": r[5]}
    with open(stier.data("trylleformler.json"), "w", encoding="utf-8") as f:
        json.dump(tabell, f, ensure_ascii=False, indent=1)
    return tabell


def tabell():
    with open(stier.data("trylleformler.json"), encoding="utf-8") as f:
        return json.load(f)


def nummer(navn):
    """Nummeret til en trylleformel, gitt nøkkelord («slow») eller navnet i spillet («Fatigue»)."""
    t = tabell()
    if navn in t:
        return t[navn]["nr"]
    treff = {v["nr"] for v in t.values() if v["navn"].lower() == navn.lower()}
    if len(treff) != 1:
        raise ValueError(f"trylleformel «{navn}»: {'ukjent' if not treff else 'flere med samme navn, bruk nøkkelordet'}")
    return treff.pop()


def navn_av(nr):
    return next((v["navn"] for v in tabell().values() if v["nr"] == nr), f"#{nr}")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        t = lag_tabell()
        print(len(t), "trylleformler i", stier.data("trylleformler.json"))
    else:
        import historie
        for sti in sys.argv[1:]:
            data = open(sti, "rb").read()
            for navn, nr in historie.les_trylleformler(data):
                print(os.path.basename(sti), navn, "|", ", ".join(navn_av(n) for n in nr))
