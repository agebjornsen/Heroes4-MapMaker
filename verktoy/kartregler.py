"""Kartreglene (KARTREGLER.md) samlet på ett sted, så alle kartformer følger dem likt.

Lag reglene når terrenget, fjellene og skogene står, for de avhenger av hvilke terreng kartet har:

    regler = Regler(k, klosser, sammenheng, rnd)
    if regler.kan_brukes(navn) and regler.passer(navn, x, y): ...
"""
import collections
import json
import math
import re

import objekter
import stier
from analyse import ressurs_av
from innhold import LØSE, MIN_LIKE, TERRENGNAVN

# Gjenstander som bare er til nytte på et bestemt terreng eller til sjøs (søkes i hjelpeteksten)
BUNDET = {4: r"volcanic|lava", 5: r"snow terrain|\bsnow\b", 3: r"swamp", 6: r"sand terrain|desert",
          "sjø": r"\bsea\b|boat|\bship|sailing"}


BEDRE = {"Treasure": "Minor", "Minor": "Major", "Major": "Relic"}     # ett gjenstandsnivå opp


def _norm(t):
    return re.sub(r"[^a-z]", "", t.lower())


class Regler:
    def __init__(self, k, klosser, sammenheng, rnd, gjenstandsfil=stier.data("gjenstander.json")):
        self.k, self.klosser, self.sammenheng, self.rnd = k, klosser, sammenheng, rnd
        self.kart_terreng = {t for t, _ in k.terreng.values()}
        # nyttige gjenstander per nivå (Treasure, Minor, Major, Relic, Item)
        tabell = {}
        for r in json.load(open(gjenstandsfil, encoding="utf-8")):
            tabell[_norm(r["Name"])] = r
            tabell[_norm(r["Keyword"])] = r
        self.gjenstander = collections.defaultdict(list)
        for n, v in klosser.items():
            if v["type"] == "artifact":
                r = tabell.get(_norm(n.split(".")[-1]))
                if r and self.nyttig(r):
                    self.gjenstander[r["Level"]].append(n)
        self.brukte = collections.Counter()
        self.løft = 0                # så stor del av gjenstandene som blir ett nivå bedre (under jorden)
        self.gruver = collections.defaultdict(list)
        for n, v in klosser.items():
            if v["type"] == "mine":
                self.gruver[ressurs_av(n)].append(n)

    # ---------- regel 2 og 3: ting som passer til kartet ----------
    def nyttig(self, r):
        """Ingen støvler for snø, vulkan eller sand hvis kartet ikke har slikt terreng, og ingen sjøting."""
        tekst = r["Help Text"].lower()
        return not any(re.search(m, tekst) and (t == "sjø" or t not in self.kart_terreng) for t, m in BUNDET.items())

    def trenger_vann(self, navn):
        """Står i spillets kart nesten alltid ved vann (vannhjul, skipsverft ...)."""
        v = self.sammenheng.get(navn)
        return bool(v and v["n"] >= 8 and v["ved_vann"] >= 0.8)

    def kan_brukes(self, navn):
        """Bruk ikke ting som hører hjemme på et terreng kartet ikke har."""
        v = self.sammenheng.get(navn)
        if v and v["terreng"]:
            tot = sum(v["terreng"].values())
            t, n = max(v["terreng"].items(), key=lambda x: x[1])
            if tot >= 8 and n / tot >= 0.8 and TERRENGNAVN.get(t) not in self.kart_terreng:
                return False
        return not (self.trenger_vann(navn) and 0 not in self.kart_terreng)

    def ved_vann(self, kl, x, y, r=1):
        k = self.k
        return any(k.terreng.get((a + dx, b + dy), (None,))[0] == 0
                   for a, b in k.ruter(kl, x, y) for dx in range(-r, r + 1) for dy in range(-r, r + 1))

    # ---------- regel 4: ikke like bygninger tett ----------
    def for_nær_lik(self, navn, x, y):
        if self.klosser[navn]["type"] in LØSE:
            return False
        return any(n == navn and math.hypot(px - x, py - y) < MIN_LIKE for n, px, py, _ in self.k.poster)

    def passer(self, navn, x, y):
        """Kan `navn` stå på (x, y) etter reglene om vann og like bygninger?"""
        if self.trenger_vann(navn) and not self.ved_vann(self.klosser[navn], x, y):
            return False
        return not self.for_nær_lik(navn, x, y)

    # ---------- regel 1: boliger følger borgen ----------
    def bolig_kloss(self, navn, farge):
        """Tilfeldig bolig av samme type som spilleren med denne fargen (None: helt tilfeldig)."""
        kl = self.klosser[navn]
        if kl["type"] != "random_creature_dwelling":
            return kl
        post = bytearray(kl["post"])
        ds = objekter.er_objekt(bytes(post), 0, 1000)["data_start"]
        hode, kropp = post[:ds], post[ds:]
        assert kropp[7:15] == bytes([6, 0]) + b"player", kropp[:16]
        if farge is None:
            kropp = kropp[:7] + bytes([4, 0]) + b"none" + kropp[16:]
        else:
            kropp[15] = farge
        return {**kl, "post": bytes(hode + kropp)}

    # ---------- trekk (regel 10: variasjon) ----------
    def gjenstand(self, nivå):
        """En nyttig gjenstand av dette nivået, helst en som er brukt færrest ganger på kartet."""
        if self.løft and nivå in BEDRE and self.rnd.random() < self.løft:
            nivå = BEDRE[nivå]
        if nivå == "Potion":
            liste = [n for n in self.gjenstander["Item"] if "potion" in n.lower() or "vial" in n.lower()]
        else:
            liste = self.gjenstander[nivå]
        minst = min(self.brukte[n] for n in liste)
        valgt = self.rnd.choice(sorted(n for n in liste if self.brukte[n] == minst))
        self.brukte[valgt] += 1
        return valgt

    def trekk(self, varianter, n=1):
        """Trekk n ulike varianter, vektet etter hvor ofte spillets kart bruker dem."""
        igjen = [v for v in varianter if v in self.klosser and self.kan_brukes(v)]
        valgt = []
        while igjen and len(valgt) < n:
            v = self.rnd.choices(igjen, [self.sammenheng.get(x, {}).get("n", 10) for x in igjen])[0]
            valgt.append(v)
            igjen.remove(v)
        return valgt

    def velg(self, liste):
        return self.rnd.choice(sorted(liste))

    def vel(self, liste, n=1):
        return [self.rnd.choice(liste) for _ in range(n)]
