"""Objekter som bare finnes i utvidelsesarkivene (ikke i heroes4.h4r), og som derfor mangler i byggeklossene.

Fotavtrykk og inngang leses fra arkivet, og selve posten hentes fra et Winds of War-kart i spillets egne kampanjer
(de følger med alle utgaver; «War of the lords», som vi brukte først, er et nedlastet kart). Resultatet legges til i data/fotavtrykk.json, data/innganger.json og data/klosser.pkl.

    py verktoy/utvidelsesobjekter.py
"""
import json
import pickle

import h4c
import kampanjer
import objekter
import ressurser
import stier
import terreng

# navn: arkivet objektet ligger i
OBJEKTER = {
    "creature generators.Siege_workshop": "x2_override.h4r",  # katapulter (Haven)
    "creature generators.Dark_knights_sanctum": "x2_override.h4r",  # dark champions
}


def _poster():
    """{navn: (objekt, post)} for OBJEKTER, fra Winds of War-kartene i spillets kampanjer."""
    funnet = {}
    for _, d in kampanjer.spillets_kampanjekart():
        i = h4c.les_hode(d)
        if i["utvidelse"] != 2 or not any(n.encode() in d for n in OBJEKTER if n not in funnet):
            continue
        t = terreng.finn_terreng(d, i["storrelse"], i["nivaaer"], i["slutt_pos"])
        for o in objekter.finn_objektliste(d, i["storrelse"], i["slutt_pos"], t[0]) or []:
            if o["navn"] in OBJEKTER:
                post = bytearray(d[o["pos"]:o["slutt"]])
                assert post[-5:-3] == b"\x02\x00" and post[-2:] == bytes(2), post[-8:]
                post[-3] = 6        # eieren: nøytral, også når boligen tilhører en spiller i kampanjekartet
                funnet.setdefault(o["navn"], (o, bytes(post)))
        if len(funnet) == len(OBJEKTER):
            return funnet
    raise ValueError(f"fant ikke {sorted(set(OBJEKTER) - set(funnet))} i spillets kampanjer (mangler Winds of War?)")


def legg_til():
    fot_sti, inn_sti, kl_sti = stier.data("fotavtrykk.json"), stier.data("innganger.json"), stier.data("klosser.pkl")
    fot = json.load(open(fot_sti, encoding="utf-8"))
    inn = json.load(open(inn_sti, encoding="utf-8"))
    klosser = pickle.load(open(kl_sti, "rb"))
    poster = _poster()
    for navn, arkiv in OBJEKTER.items():
        f, inngang = ressurser.objekt_fra_arkiv(arkiv, navn)
        f = {k: [list(c) for c in v] if isinstance(v, list) else v for k, v in f.items()}
        fot[navn] = f
        if inngang:
            inn[navn] = inngang
        o, post = poster[navn]
        klosser[navn] = {"type": o["type"], "undertype": o["undertype"], "terreng": o["terreng"],
                         "post": post, "fot": f, "antall": 1}
        print(navn, o["type"], f["bredde"], "x", f["hoyde"], "inngang", inngang)
    json.dump(fot, open(fot_sti, "w", encoding="utf-8"), indent=0, sort_keys=True)
    json.dump(inn, open(inn_sti, "w", encoding="utf-8"), indent=0, sort_keys=True)
    pickle.dump(klosser, open(kl_sti, "wb"))


if __name__ == "__main__":
    legg_til()
