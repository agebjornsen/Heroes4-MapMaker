"""Lese spillets ressursfil (Data/heroes4.h4r) – bare lesing.

Format: "H4R", u8 versjon, u32 posisjon til innholdsliste.
Innholdsliste: u32 antall, så for hver fil: u32 posisjon, u32 lengde,
u32 utpakket lengde, u32 tid, tekst navn, tekst sti, tekst alias, u32 slag
(1 = lagret som den er, 3 = gzip).

Objekttegninger heter "adv_object.<navn>.h4d". Når første byte er 6:
u16 bredde ved 5, u16 høyde ved 7, så to bitmasker (bredde*høyde biter):
ruter objektet dekker, og ruter en helt kan gå inn på for å besøke det.
Bit i = rute (i % bredde, i // bredde) regnet fra objektets posisjon.
Kilde: github.com/Anbrose/hommiv-remake-macos (beskrivelse, ikke kode).
"""
import gzip
import json
import os
import struct

import stier

SPILL = stier.SPILLMAPPE


def innhold(sti):
    data = open(sti, "rb").read()
    assert data[:3] == b"H4R"
    p = struct.unpack_from("<I", data, 4)[0]
    antall = struct.unpack_from("<I", data, p)[0]
    p += 4
    filer = {}
    for _ in range(antall):
        pos, lengde, _, _ = struct.unpack_from("<IIII", data, p)
        p += 16
        tekster = []
        for _ in range(3):
            n = struct.unpack_from("<H", data, p)[0]
            tekster.append(data[p + 2:p + 2 + n].decode("latin-1"))
            p += 2 + n
        slag = struct.unpack_from("<I", data, p)[0]
        p += 4
        if not tekster[2]:
            filer[tekster[0]] = (pos, lengde, slag)
    return data, filer


def les(data, oppslag):
    pos, lengde, slag = oppslag
    b = data[pos:pos + lengde]
    return gzip.decompress(b) if slag == 3 else b


def fotavtrykk(h4d):
    """Gir (bredde, høyde, dekker, besøk) eller None."""
    if len(h4d) < 9 or h4d[0] != 6:
        return None
    b, h = struct.unpack_from("<HH", h4d, 5)
    if not (1 <= b <= 16 and 1 <= h <= 16):
        return None
    nb = (b * h + 7) // 8
    def ruter(start):
        return [(i % b, i // b) for i in range(b * h) if h4d[start + i // 8] >> (i % 8) & 1]
    return b, h, ruter(9), ruter(9 + nb)


def lag_tabell(ut=stier.data("fotavtrykk.json")):
    data, filer = innhold(os.path.join(SPILL, "Data", "heroes4.h4r"))
    tabell = {}
    for navn, oppslag in filer.items():
        if navn.startswith("adv_object.") and navn.endswith(".h4d"):
            f = fotavtrykk(les(data, oppslag))
            if f:
                tabell[navn[11:-4]] = {"bredde": f[0], "hoyde": f[1], "dekker": f[2], "besok": f[3]}
    os.makedirs(os.path.dirname(ut), exist_ok=True)
    json.dump(tabell, open(ut, "w", encoding="utf-8"), indent=0, sort_keys=True)
    return tabell


def innganger(ut=stier.data("innganger.json")):
    """Inngangen til bygninger: {navn: [[dx, dy], ...]} relativt til objektets posisjon.

    Etter de to første maskene i objekttegningen kommer to masker over et rutenett med én rad mer
    (bredde x (høyde + 1)). Rutene i dem som ligger utenfor objektet, er inngangen (for byen: midt under
    den, der helten står ved start). Ting som kan tas fra alle kanter (hauger, kister, monstre) har
    selve objektet i disse maskene; de får ingen egen inngang her. Lagres i data/innganger.json.
    """
    if os.path.exists(ut):
        return json.load(open(ut, encoding="utf-8"))
    data, filer = innhold(os.path.join(SPILL, "Data", "heroes4.h4r"))
    tabell = {}
    for navn, oppslag in filer.items():
        if navn.startswith("adv_object.") and navn.endswith(".h4d"):
            inn = inngang(les(data, oppslag))
            if inn:
                tabell[navn[11:-4]] = inn
    json.dump(tabell, open(ut, "w", encoding="utf-8"), indent=0, sort_keys=True)
    return tabell


def inngang(h4d):
    """Inngangen til én bygning fra objekttegningen: [[dx, dy], ...], eller None (se innganger)."""
    if len(h4d) < 9 or h4d[0] != 6:
        return None
    b, h = struct.unpack_from("<HH", h4d, 5)
    if not (1 <= b <= 16 and 1 <= h <= 16):
        return None
    p = 9
    masker = []
    for gb, gh in ((b, h), (b, h + 1), (b, h + 1)):
        n = (gb * gh + 7) // 8
        m = h4d[p:p + n]
        p += n
        masker.append({(i % gb, i // gb) for i in range(gb * gh) if len(m) > i // 8 and m[i // 8] >> (i % 8) & 1})
    dekker, besøk = masker[0], masker[1] | masker[2]
    if besøk and not besøk & dekker:
        return sorted([list(c) for c in besøk])
    return None


def objekt_fra_arkiv(arkiv, navn):
    """Fotavtrykk og inngang for ett objekt som bare finnes i et utvidelsesarkiv (f.eks. x2_override.h4r)."""
    data, filer = innhold(os.path.join(SPILL, "Data", arkiv))
    h4d = les(data, filer["adv_object." + navn + ".h4d"])
    b, h, dekker, besøk = fotavtrykk(h4d)
    return {"bredde": b, "hoyde": h, "dekker": dekker, "besok": besøk}, inngang(h4d)


if __name__ == "__main__":
    t = lag_tabell()
    print(len(t), "objekter")
    for n in ("castle.Random Town", "Resources.Gold", "Resources.Treasure Chest", "mountains.Grass.37"):
        print(n, t.get(n))


def les_tabell(arkiv, navn):
    """Tabeller i text.h4r: u32 rader, og for hver rad u16 kolonner og så tekstene."""
    data, filer = innhold(os.path.join(SPILL, "Data", arkiv))
    b = les(data, filer[navn])
    rader = struct.unpack_from("<I", b, 0)[0]
    p = 4
    tabell = []
    for _ in range(rader):
        kol = struct.unpack_from("<H", b, p)[0]
        p += 2
        rad = []
        for _ in range(kol):
            n = struct.unpack_from("<H", b, p)[0]
            rad.append(b[p + 2:p + 2 + n].decode("latin-1"))
            p += 2 + n
        tabell.append(rad)
    return tabell


def lag_gjenstander(ut=stier.data("gjenstander.json")):
    """Gjenstandene i spillet med navn, nivå og hjelpetekst (table.Artifacts), slik kartregler.py bruker dem."""
    t = les_tabell("text.h4r", "table.Artifacts.h4d")
    rader = [r for r in (dict(zip(t[1], rad)) for rad in t[2:]) if r.get("Keyword") and "Level" in r]
    with open(ut, "w", encoding="utf-8") as f:
        json.dump(rader, f, ensure_ascii=False, indent=0)
    return rader


def skapninger():
    """Gir liste over skapninger i kartfilenes nummerrekkefølge.

    Kartfilene nummererer skapningene alfabetisk etter det opprinnelige nøkkelordet
    (de 64 fra originalspillet), med Winds of War-skapningene etter.
    """
    t = les_tabell("text.h4r", "table.creatures.h4d")
    hode = t[1]
    rader = [dict(zip(hode, r)) for r in t[2:] if r[0].strip()]
    return hode, rader
