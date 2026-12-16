"""Lær hvor ting pleier å stå: ved vann? på hvilket terreng? Fra alle spillets kart.

    python verktoy/sammenheng.py   -> data/sammenheng.json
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

VANNTYPER = {0, 9}


def main():
    fot = json.load(open(stier.data("fotavtrykk.json"), encoding="utf-8"))
    stat = collections.defaultdict(lambda: {"n": 0, "ved_vann": 0, "terreng": collections.Counter(), "type": ""})
    grunn = {"n": 0, "ved_vann": 0}
    sett = set()
    for sti in byggeklosser.spillets_kart():
        h = hashlib.md5(open(sti, "rb").read()).hexdigest()
        if h in sett:
            continue
        sett.add(h)
        k = byggeklosser.les_kart(sti)
        if not k["objekter"]:
            continue
        s, niv = k["info"]["storrelse"], k["info"]["nivaaer"]
        grids = terreng.rutenett(k["terreng"][2], s, niv)
        def t(n, x, y):
            if 0 <= x < s and 0 <= y < s and grids[n][x][y]:
                return grids[n][x][y]["type"]
            return None
        def nær_vann(n, celler, r=2):
            return any(t(n, x + dx, y + dy) in VANNTYPER for x, y in celler
                       for dx in range(-r, r + 1) for dy in range(-r, r + 1))
        # grunnlinje: tilfeldige landruter
        for n in range(niv):
            for x in range(0, s, 7):
                for y in range(0, s, 7):
                    if t(n, x, y) not in (None, 0, 9):
                        grunn["n"] += 1
                        grunn["ved_vann"] += nær_vann(n, [(x, y)])
        for o in k["objekter"]:
            if o["type"] in ("army", "decorative", "system_object", "nothing", "deletion_marker", "event_trigger"):
                continue
            f = fot.get(o["navn"])
            celler = [(o["x"] + dx, o["y"] + dy) for dx, dy in (f["dekker"] if f else [(0, 0)])]
            st = stat[o["navn"]]
            st["type"] = o["type"]
            st["n"] += 1
            st["ved_vann"] += nær_vann(o["nivaa"], celler)
            under = collections.Counter(terreng.TYPER[t(o["nivaa"], *c)] for c in celler if t(o["nivaa"], *c) is not None)
            if under:
                st["terreng"][under.most_common(1)[0][0]] += 1
    ut = {"grunnlinje_ved_vann": grunn["ved_vann"] / grunn["n"], "objekter": {}}
    for navn, st in stat.items():
        ut["objekter"][navn] = {"type": st["type"], "n": st["n"], "ved_vann": st["ved_vann"] / st["n"],
                                "terreng": dict(st["terreng"])}
    json.dump(ut, open(stier.data("sammenheng.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    return ut


if __name__ == "__main__":
    ut = main()
    g = ut["grunnlinje_ved_vann"]
    print(f"tilfeldig landrute er ved vann (innen 2 ruter): {g:.0%}")
    ob = ut["objekter"]
    print("\nStår oftest ved vann (minst 8 forekomster):")
    for navn, v in sorted(ob.items(), key=lambda x: -x[1]["ved_vann"]):
        if v["n"] >= 8 and v["ved_vann"] >= 0.5:
            print(f"  {v['ved_vann']:4.0%}  {navn}  ({v['n']})")
    print("\nStår sjelden ved vann:")
    for navn, v in sorted(ob.items(), key=lambda x: x[1]["ved_vann"]):
        if v["n"] >= 30 and v["ved_vann"] < g * 0.5:
            print(f"  {v['ved_vann']:4.0%}  {navn}  ({v['n']})")
    print("\nTerrengbundne (over 80 % på ett terreng, minst 10):")
    for navn, v in sorted(ob.items()):
        tot = sum(v["terreng"].values())
        if tot >= 10:
            t, n = max(v["terreng"].items(), key=lambda x: x[1])
            if n / tot >= 0.8 and t not in ("gress",):
                print(f"  {n/tot:4.0%} {t:14} {navn} ({tot})")
