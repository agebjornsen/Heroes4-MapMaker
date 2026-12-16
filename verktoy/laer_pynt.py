"""Lær veier og pynt fra spillets egne Winds of War-kart.

- data/veier.json: hvilken veibit en rute får, ut fra hvilke av de 3 x 3 rutene
  rundt som er veiens midtlinje. Spillets veier er én rute brede; på skrå
  legges små hjørnebiter (slag 1-3) på nabo-rutene så veien henger sammen.
- data/pynt.json: hvilken pynt som står på hvilket terreng, og hvor ofte.

    python verktoy/laer_pynt.py
"""
import collections
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import byggeklosser
import stier
import terreng


def kart():
    sett = set()
    for sti in byggeklosser.spillets_kart():
        h = hashlib.md5(open(sti, "rb").read()).hexdigest()
        if h in sett:
            continue
        sett.add(h)
        k = byggeklosser.les_kart(sti)
        if k["info"].get("utvidelse") == 2 and k["objekter"]:
            yield k


def main():
    fot = json.load(open(stier.data("fotavtrykk.json"), encoding="utf-8"))
    veier = collections.defaultdict(collections.Counter)
    rekkefolge = collections.Counter()
    pynt = collections.defaultdict(collections.Counter)
    for k in kart():
        s, niv = k["info"]["storrelse"], k["info"]["nivaaer"]
        grids = terreng.rutenett(k["terreng"][2], s, niv)
        for g in grids:
            midtlinje = {(x, y) for x in range(s) for y in range(s)
                         if g[x][y] and any(v[0] == 0 for v in g[x][y]["veier"])}
            for x in range(s):
                for y in range(s):
                    r = g[x][y]
                    if not r:
                        continue
                    m = "".join("1" if (x + dx, y + dy) in midtlinje else "0"
                                for dx in (-1, 0, 1) for dy in (-1, 0, 1))
                    if m == "0" * 9:
                        continue
                    # slag 0 = midtlinje; 1-3 er varianter av samme hjørnebit (lagres som 1)
                    biter = tuple(sorted((min(v[0], 1), v[1] | v[2] << 8) for v in r["veier"]))
                    veier[m][biter] += 1
                    for v in r["veier"]:
                        rekkefolge[v[3]] += 1
        for o in k["objekter"]:
            if o["type"] != "decorative" or o["nivaa"] >= niv:
                continue
            f = fot.get(o["navn"])
            celler = [(o["x"] + dx, o["y"] + dy) for dx, dy in (f["dekker"] if f else [(0, 0)])]
            under = collections.Counter(grids[o["nivaa"]][x][y]["type"] for x, y in celler
                                        if 0 <= x < s and 0 <= y < s and grids[o["nivaa"]][x][y])
            if under:
                pynt[under.most_common(1)[0][0]][o["navn"]] += 1

    tabell = {}
    for m, c in veier.items():
        biter, n = c.most_common(1)[0]
        if n >= 3:
            tabell[m] = [list(b) for b in biter]
    json.dump({"monstre": tabell, "rekkefolge": dict(rekkefolge)},
              open(stier.data("veier.json"), "w", encoding="utf-8"), indent=0, sort_keys=True)
    json.dump({str(t): dict(c.most_common()) for t, c in sorted(pynt.items())},
              open(stier.data("pynt.json"), "w", encoding="utf-8"), indent=0, ensure_ascii=False)
    print(len(tabell), "veimønstre;", {t: sum(c.values()) for t, c in sorted(pynt.items())}, "pynt per terreng")


if __name__ == "__main__":
    main()
