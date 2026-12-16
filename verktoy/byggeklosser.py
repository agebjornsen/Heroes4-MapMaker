"""Byggeklosser: ferdige objektposter hentet fra spillets Winds of War-kart.

En byggekloss er den rå posten (posisjon + navn + data) for ett objekt.
Vi flytter den bare til ny posisjon når vi bygger et nytt kart.
"""
import collections
import json
import os

import h4c
import objekter
import stier
import terreng

KARTMAPPE = stier.KARTMAPPE


def spillets_kart():
    """Stiene til kartene som følger med spillet (spillkart.txt) og er installert, sortert.

    Egne og nedlastede kart i maps\\ er ikke med, så motoren ikke lærer av seg selv."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "spillkart.txt"), encoding="utf-8") as f:
        navn = [l.strip() for l in f if l.strip() and not l.startswith("#")]
    stier_ = [os.path.join(KARTMAPPE, *n.split("\\")) for n in navn]
    return sorted(s for s in stier_ if os.path.exists(s))


def starthelt():
    """Posten til en vanlig starthelt uten navn og hær, hentet fra «Final Grounds»."""
    k = les_kart(os.path.join(KARTMAPPE, "Contest Maps", "Final Grounds.h4c"))
    o = next(o for o in k["objekter"] if o["type"] == "army" and (o["x"], o["y"]) == (39, 12))
    return k["data"][o["pos"]:o["slutt"]]


def les_kart(sti):
    hode, d = h4c.les_fil(sti)
    info = h4c.les_hode(d)
    t = terreng.finn_terreng(d, info["storrelse"], info["nivaaer"], info["slutt_pos"])
    liste = objekter.finn_objektliste(d, info["storrelse"], info["slutt_pos"], t[0])
    return {"hode": hode, "data": d, "info": info, "terreng": t, "objekter": liste}


def samle(fotavtrykk_sti=stier.data("fotavtrykk.json")):
    """Gir {navn: {"type", "terreng", "post", "fot"}} for objekter fra alle Winds of War-kart.

    For hvert navn velges den vanligste datalengden, så rare enkeltposter
    (med spesialhendelser o.l.) ikke blir med.
    """
    fot = json.load(open(fotavtrykk_sti, encoding="utf-8"))
    poster = collections.defaultdict(list)
    for sti in spillets_kart():
        k = les_kart(sti)
        if k["info"]["utvidelse"] != 2 or k["objekter"] is None:
            continue
        d = k["data"]
        for o in k["objekter"]:
            if o["type"] == "army" or o["navn"] not in fot:
                continue
            poster[o["navn"]].append((o, d[o["pos"]:o["slutt"]], o["slutt"] - o["data_start"]))
    klosser = {}
    for navn, liste in poster.items():
        vanligst = collections.Counter(l for _, _, l in liste).most_common(1)[0][0]
        o, post, _ = next(x for x in liste if x[2] == vanligst)
        klosser[navn] = {"type": o["type"], "undertype": o["undertype"], "terreng": o["terreng"],
                         "post": post, "fot": fot[navn], "antall": len(liste)}
    return klosser
