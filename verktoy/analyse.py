"""Gå gjennom alle kartene i spillet og samle tall om hvordan de er satt opp.

    python verktoy/analyse.py      -> data/analyse.json
"""
import collections
import hashlib
import json
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(__file__))
import byggeklosser
import stier
import ressurser
import terreng

# Skapningene i kartfilenes nummerrekkefølge (alfabetisk etter opprinnelig nøkkelord,
# Winds of War-skapningene til slutt).
SKAPNINGER = ["air elemental", "archangel", "ballista", "bandit", "behemoth", "beholder", "black dragon",
              "bone dragon", "centaur", "cerberus", "champion", "crossbowman", "crusader", "cyclops",
              "venom spawn", "archdevil", "dragon golem", "dwarf", "earth elemental", "efreet", "elf",
              "faerie dragon", "fire elemental", "gargoyle", "genie", "ghost", "berserker", "gold golem",
              "griffin", "halfling", "harpy", "hydra", "ice demon", "imp", "leprechaun", "mage", "mantis",
              "medusa", "mermaid", "minotaur", "monk", "mummy", "naga", "nightmare", "nomad", "ogre mage",
              "orc", "peasant", "phoenix", "pikeman", "pirate", "satyr", "sea monster", "skeleton", "squire",
              "sprite", "thunderbird", "titan", "troglodyte", "troll", "unicorn", "vampire", "water elemental",
              "white tiger", "wolf", "zombie", "waspwort", "goblin knight", "evil sorceress", "gargantuan",
              "dark champion", "catapult", "frenzied gnasher", "mega dragon"]

GRUPPER = {
    "gruver": {"mine", "abandoned_mine", "vein"},
    "ukentlig": {"weekly_material_generator", "random_weekly_material_generator", "windmill"},
    "ressurser": {"material_pile", "random_material_pile", "campfire", "flotsam", "shipwreck_survivor"},
    "skatter": {"treasure", "corpse", "oyster", "artifact_pile"},
    "gjenstander": {"artifact", "random_artifact", "random_potion", "random_staff", "random_tome"},
    "skattekamre": {"creature_bank"},
    "boliger": {"creature_dwelling", "random_creature_dwelling", "mercenary_camp"},
    "trening": {"school", "academy", "teacher", "random_teacher", "tree_of_knowledge", "training_grounds",
                "arena", "coliseum", "sacred_grove", "conservatory", "sphinx", "seers_hut"},
    "magi": {"shrine", "random_shrine", "mana_recharger", "magic_gem", "temple", "random_temple",
             "blattner_stone"},
    "reise": {"movement_booster", "fountain", "gateway", "teleporter_entrance", "teleporter_exit",
              "subterranean_gate", "pathfinder", "medicine_wagon", "sanctuary", "idol_of_fortune",
              "clover_field", "faerie_ring", "rainbow", "whirlpool", "ferry", "shipyard", "port",
              "lighthouse", "buoy", "dolphin_school"},
    "utsikt": {"tower", "eye_of_the_magi", "hut_of_the_magi", "cartographer", "obelisk"},
    "hindre": {"garrison", "border_gate", "border_guard", "keymaster_tent", "quest_gate", "quest_guard"},
}
RESSURS = {"gold": "gull", "sawmill": "tre", "ore": "malm", "crystal": "krystall", "sulfur": "svovel",
           "alchemist": "kvikksølv", "mercury": "kvikksølv", "gem": "edelstein"}


def ressurs_av(navn):
    n = navn.lower()
    for nøkkel, r in RESSURS.items():
        if nøkkel in n:
            return r
    return "annet"


def by_eier(o, d):
    b = d[o["data_start"]:o["slutt"]]
    if o["type"] == "town" and b[:2] == b"\x04\x00" and len(b) > 54:
        return b[54]
    if o["type"] == "random_town" and len(b) > 8:
        n = struct.unpack_from("<H", b, 4)[0]
        p = 6 + n + 2
        if b[6:6 + n] == b"player":   # "samme type som spiller N": én byte ekstra
            p += 1
        return b[p] if p < len(b) else None
    return None


def gruve_eier(o, d):
    b = d[o["data_start"]:o["slutt"]]
    return b[2] if len(b) > 2 and b[:2] == b"\x02\x00" else None


def haer(o, d):
    """Gir (eier, [(skapning, antall)], har_helt)."""
    p = o["pos"] + 13
    eier = d[p + 2]
    p += 5
    stabler, helt = [], False
    for _ in range(7):
        slag = d[p]
        if slag == 0xff:
            p += 1
        elif slag == 0:
            versjon, sid, antall = struct.unpack_from("<Hhh", d, p + 1)
            stabler.append((SKAPNINGER[sid] if 0 <= sid < len(SKAPNINGER) else f"#{sid}", antall))
            p += 7 + (2 if versjon >= 1 else 0)
        else:
            helt = True
            break
    return eier, stabler, helt


def monster_antall(o, d):
    b = d[o["data_start"]:o["slutt"]]
    if len(b) >= 8:
        lo, hi = struct.unpack_from("<ii", b, len(b) - 8)
        if 0 <= lo <= hi < 10000:
            return lo, hi
    return 0, 0


def analyser(sti, skapning_info):
    k = byggeklosser.les_kart(sti)
    if not k["objekter"]:
        return None
    i, d = k["info"], k["data"]
    s = i["storrelse"]
    grids = terreng.rutenett(k["terreng"][2], s, i["nivaaer"])
    terrengtall = collections.Counter()
    land = [0] * i["nivaaer"]
    for n, g in enumerate(grids):
        for rad in g:
            for c in rad:
                if c:
                    terrengtall[terreng.TYPER[c["type"]]] += 1
                    if c["type"] not in (0,):
                        land[n] += 1
    typer = collections.Counter(o["type"] for o in k["objekter"])
    grupper = {g: sum(typer[t] for t in ts) for g, ts in GRUPPER.items()}

    byer = []
    for o in k["objekter"]:
        if o["type"] in ("town", "random_town"):
            byer.append({"x": o["x"], "y": o["y"], "nivaa": o["nivaa"], "navn": o["navn"],
                         "eier": by_eier(o, d)})
    hærer = []
    for o in k["objekter"]:
        if o["type"] == "army":
            eier, stabler, helt = haer(o, d)
            hærer.append({"x": o["x"], "y": o["y"], "nivaa": o["nivaa"], "eier": eier,
                          "stabler": stabler, "helt": helt})
    gruver = [{"x": o["x"], "y": o["y"], "nivaa": o["nivaa"], "ressurs": ressurs_av(o["navn"]),
               "eier": gruve_eier(o, d), "navn": o["navn"]}
              for o in k["objekter"] if o["type"] == "mine"]
    monstre = []
    for o in k["objekter"]:
        if o["type"] == "random_monster":
            lv = o["navn"][-1]
            lo, hi = monster_antall(o, d)
            monstre.append({"x": o["x"], "y": o["y"], "nivaa": o["nivaa"],
                            "niva": int(lv) if lv.isdigit() else 0, "min": lo, "maks": hi})
    for h in hærer:
        if h["eier"] == 6 and h["stabler"]:
            nivaer = [int(skapning_info.get(n, {}).get("Level", 0) or 0) for n, _ in h["stabler"]]
            monstre.append({"x": h["x"], "y": h["y"], "nivaa": h["nivaa"], "niva": max(nivaer),
                            "fast": h["stabler"]})

    # Startpunkter: byer og helter som eies av en spiller
    starter = collections.defaultdict(list)
    for b in byer:
        if b["eier"] is not None and b["eier"] < 6:
            starter[b["eier"]].append((b["x"] + 3, b["y"] + 3, b["nivaa"]))
    for h in hærer:
        if h["eier"] < 6:
            starter[h["eier"]].append((h["x"], h["y"], h["nivaa"]))

    def avstand_til_start(x, y, niv):
        best = None
        for liste in starter.values():
            for sx, sy, sn in liste:
                if sn == niv:
                    a = math.hypot(x - sx, y - sy)
                    best = a if best is None else min(best, a)
        return best

    for m in monstre:
        m["avstand"] = avstand_til_start(m["x"], m["y"], m["nivaa"])
    for g in gruver:
        g["avstand"] = avstand_til_start(g["x"], g["y"], g["nivaa"])

    # nærmeste gruve av hver type per spiller
    naermeste = {}
    for spiller, liste in starter.items():
        sx, sy, sn = liste[0]
        per = {}
        for g in gruver:
            if g["nivaa"] == sn:
                a = math.hypot(g["x"] - sx, g["y"] - sy)
                per[g["ressurs"]] = min(per.get(g["ressurs"], 999), a)
        naermeste[spiller] = per

    return {
        "fil": os.path.relpath(sti, byggeklosser.KARTMAPPE),
        "navn": i["navn"], "beskrivelse": i["beskrivelse"],
        "versjon": ["original", "Gathering Storm", "Winds of War"][i["utvidelse"]],
        "storrelse": s, "nivaer": i["nivaaer"], "vanskelighet": i["vanskelighet"],
        "spillere": len(i["spillere"]),
        "menneske_mulig": sum(1 for p in i["spillere"] if p[1]),
        "land": land, "landruter": sum(land),
        "terreng": dict(terrengtall),
        "typer": dict(typer), "grupper": grupper,
        "byer": byer, "hærer": hærer, "gruver": gruver, "monstre": monstre,
        "starter": {str(k): v for k, v in starter.items()}, "naermeste_gruver": {str(k): v for k, v in naermeste.items()},
    }


def main():
    _, rader = ressurser.skapninger()
    info = {r["Keyword"].lower(): r for r in rader}
    sett, alle = set(), []
    for sti in byggeklosser.spillets_kart():
        h = hashlib.md5(open(sti, "rb").read()).hexdigest()
        if h in sett:
            continue
        sett.add(h)
        a = analyser(sti, info)
        if a:
            alle.append(a)
    os.makedirs(stier.DATAMAPPE, exist_ok=True)
    json.dump(alle, open(stier.data("analyse.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(len(alle), "kart analysert")


if __name__ == "__main__":
    main()
