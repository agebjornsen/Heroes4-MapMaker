"""Rett inngangene i data/innganger.json ut fra spillets egne kart.

Inngangene leses fra objekttegningene (ressurser.innganger), men for mange bygninger uten «R» i navnet er
siden feil: dataene sier under bygningen, mens spillets kart viser at inngangen er på høyre side
(oppdaget 9. oktober 2026: en malmgruve i hendelsestest D ble stengt inne fordi lomma ble lukket rundt
feil side). I spillets kart står inngangen nesten aldri sperret av pynt eller andre ting, og vaktene står
ofte der. For hver bygning som finnes minst MINST ganger i spillets kart, får hver rute rundt den en
poengsum: andelen av gangene den er sperret, minus andelen den har en vakt. Er inngangen i dataene klart
dårligere enn den beste ruta, byttes den ut med de beste rutene. Resultatet lagres i data/innganger_rettet.json.
"""
import collections
import json
import os
import pickle

import byggeklosser
import ressurser
import stier

MINST = 15                 # så mange eksempler må vi ha for å rette en inngang
FEIL = 0.2                 # så mye dårligere enn den beste ruta må dataenes inngang være for å byttes
MONSTRE = ("random_monster", "monster", "army")


def tell(klosser, innganger):
    """{navn: (antall, sperret Counter, vakt Counter)} over spillets kart, per rute rundt bygningen."""
    sperret = collections.defaultdict(collections.Counter)
    vakt = collections.defaultdict(collections.Counter)
    antall = collections.Counter()
    for fil in byggeklosser.spillets_kart():
        try:
            objekter = byggeklosser.les_kart(fil).get("objekter") or []
        except Exception:
            continue
        opptatt = {}
        for o in objekter:
            kl = klosser.get(o.get("navn"))
            if kl:
                for dx, dy in kl["fot"]["dekker"]:
                    opptatt[(o["nivaa"], o["x"] + dx, o["y"] + dy)] = kl["type"]
        for o in objekter:
            navn = o.get("navn")
            if navn not in innganger or navn not in klosser:
                continue
            antall[navn] += 1
            for c in ring(klosser[navn]):
                t = opptatt.get((o["nivaa"], o["x"] + c[0], o["y"] + c[1]))
                if t:
                    (vakt if t in MONSTRE else sperret)[navn][c] += 1
    return {n: (antall[n], sperret[n], vakt[n]) for n in antall}


def ring(kl):
    b, h = kl["fot"]["bredde"], kl["fot"]["hoyde"]
    return [(dx, dy) for dx in range(-1, b + 1) for dy in range(-1, h + 1) if not (0 <= dx < b and 0 <= dy < h)]


def rettelser(klosser, innganger, tall):
    """{navn: [[dx, dy], ...]} for bygningene der dataenes inngang er klart feil."""
    ut = {}
    for navn, (n, sperret, vakt) in tall.items():
        if n < MINST:
            continue
        poeng = {c: (sperret[c] - vakt[c]) / n for c in ring(klosser[navn])}
        data = [tuple(c) for c in innganger[navn]]
        beste = min(poeng.values())
        if min(poeng.get(c, 1) for c in data) - beste > FEIL:
            ut[navn] = [list(c) for c in sorted(poeng, key=poeng.get) if poeng[c] <= beste + 0.1][:3]
    return ut


def innganger_rettet(fil=stier.data("innganger_rettet.json")):
    """Inngangene fra objekttegningene, med rettelsene fra spillets kart (lagres i fil første gang)."""
    innganger = ressurser.innganger()
    if not os.path.exists(fil):
        klosser = pickle.load(open(stier.data("klosser.pkl"), "rb"))
        json.dump(rettelser(klosser, innganger, tell(klosser, innganger)), open(fil, "w", encoding="utf-8"),
                  indent=0, sort_keys=True)
    return {**innganger, **json.load(open(fil, encoding="utf-8"))}


if __name__ == "__main__":
    gamle = ressurser.innganger()
    nye = innganger_rettet()
    for navn in sorted(n for n in nye if nye[n] != gamle.get(n)):
        print(f"{navn:45} {gamle.get(navn)} -> {nye[navn]}")
