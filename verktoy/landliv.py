"""Grønt og pent land («grønt»: true i oppskriften; 11. des. 2026): inngjerdede åkrer, gårder med
gårdshus og dyr, vindmøller, fontener langs veiene, frukthager, hager og blomster ved byene, siv og ender i dammene,
og ruiner med søyler på grå flekker.

To steg, med egen tilfeldighet (så kart uten «grønt» blir som før):
    bygg(...)   rett etter at veiene er lagt, før innholdet: det som tar plass (åkrer med gjerde, gårdshus, fontener,
                ruiner, frukthager). Åkrene regnes som opptatt til slipp_åkrene(k), så ingenting havner inni dem.
    pynt(...)   etter stier og pynt: det som ikke stenger (hager, blomster, høner, ender).
Gårdshusene (seerhytter) og skiltene i ruinene får tekstene sine i historielaget, fra «gårder» og «ruiner».
"""
import math

import pent
from kart import GRESS, JORD, ULENDT, VANN

# gjerdet rundt et rektangel (målt i winds_of_war_1 og Mysterio_Order_2): x øker nedover til venstre på skjermen
SIDE = {"x0": "NE", "x1": "SW", "y0": "NW", "y1": "SE"}
HJØRNE = {("x0", "y0"): "Top", ("x1", "y0"): "Left", ("x0", "y1"): "Right", ("x1", "y1"): "Bottom"}
GJERDE = "Walls.Fence."
HUS = "Seer's hut.Farmhouse"
MØLLE = "mine.Weekly.windmill"
SKILT = "miscellaneous.Sign"
HØNS = ["animals.chicken01", "animals.chicken02", "Animals.Rooster", "Animals.Rooster2"]
GRIS = "animals.Pig"
ENDER = ["animals.Duck", "animals.Duck02"]
FONTENER = ["power ups.Fountain of Fortune", "power ups.Sacred Fountain", "power ups.Fountain of Vigor",
            "power ups.Fountain of Strength"]
FRUKTTRÆR = ["trees.Grass.Cherry 1", "trees.Grass.Cherry 2", "trees.Grass.Plum 1", "trees.Grass.Plum 2",
             "trees.Grass.Magnolia 1"]
SØYLER = ["Columns.1", "Columns.2", "Columns.3", "Columns.4"]
BRENTE = ["Burned Out Buildings.01", "Burned Out Buildings.02", "Burned Out Buildings.03"]
class Plassfeil(Exception):
    """Det grønne landet fikk ikke plass (motoren prøver et nytt oppsett)."""


UTEN_FURU = ("trees.Pine.", "trees.Desert.", "trees.Dead.", "trees.Swamps.", "trees.Autumn.", "trees.Snow.")


def løvskog(pen):
    """Løvskog i stedet for furu på gress og jord (grå mark beholder det den har)."""
    vanlig = pen.utvalg

    def utvalg(terrengtype, prefikser, minst=2):
        navn, vekt = vanlig(terrengtype, prefikser, minst)
        if terrengtype in (GRESS, JORD):
            par = [(n, v) for n, v in zip(navn, vekt) if not n.startswith(UTEN_FURU)]
            navn, vekt = [n for n, _ in par], [v for _, v in par]
        return navn, vekt
    pen.utvalg = utvalg


def grønne_områder(oppskrift):
    return {z["id"] for z in oppskrift["soner"] if z.get("landskap") == "grønt"}


def få_fjell(k, rnd, grønne):
    """De fleste fjellmassene i de grønne områdene blir skog på gress. Grensene er like tette."""
    import motor
    støy = motor.stoy_fri(k.s, rnd, 10)
    for c, slag in list(k.masse.items()):
        if k.sone.get(c) in grønne and slag == pent.FJELL and støy(*c) < 0.72:
            k.masse[c] = pent.SKOG
            if k.er_land(*c) and c not in k.strand:
                k.terreng[c] = (GRESS, 0)


class Land:
    def __init__(self, k, pen, klosser, porter, rnd):
        self.k, self.pen, self.klosser, self.porter, self.rnd = k, pen, klosser, porter, rnd
        k.gårdshus, k.ruinskilt, k.åkrer, k.tun = [], [], set(), []
        self.region = k.kan_naa(porter[0], grense=False)
        self.veinær = self._avstand_fra_vei(16)

    def _avstand_fra_vei(self, maks):
        d = {c: 0 for c in self.pen.veilinje}
        rand = list(d)
        for i in range(1, maks + 1):
            ny = []
            for c in rand:
                for dx, dy in pent.NABOER:
                    n = (c[0] + dx, c[1] + dy)
                    if n in self.k.felt and n not in d:
                        d[n] = i
                        ny.append(n)
            rand = ny
        return d

    def fritt(self, celler, sone, masse=0.25):
        """Kan alle rutene brukes (land i området, ikke grense, vei eller noe annet)? Litt skog kan ryddes."""
        k = self.k
        celler = list(celler)
        for c in celler:
            if (k.sone.get(c) != sone or not k.er_land(*c) or c in k.opptatt or c in k.grense or c in k.passasje
                    or c in k.strand or self.veinær.get(c, 99) <= 1 or c in k.reservert or k.kant_avstand(c) < 5):
                return False
        return sum(c in k.masse for c in celler) <= masse * len(celler)

    def rydd(self, celler):
        for c in celler:
            self.k.masse.pop(c, None)
            if self.k.terreng[c][0] != VANN:
                self.k.terreng[c] = (GRESS, 0)

    def sett(self, navn, x, y, viktig=False):
        kl = self.klosser[navn]
        if not viktig:
            kl = {**kl, "inngang": None}      # gjerder og pynt: hele ringen skal ikke regnes som inngang
        self.k.plasser(navn, kl, x, y, viktig=viktig)

    def steder(self, sone, sentrum, a, b):
        cx, cy = sentrum
        kand = sorted(c for c in self.k.felt if self.k.sone.get(c) == sone
                      and a <= math.hypot(c[0] - cx, c[1] - cy) <= b)
        self.rnd.shuffle(kand)
        return kand

    def _prøv(self, fn):
        """Kjør fn; angre hvis noe viktig ikke lenger kan nås."""
        ø = self.k.øyeblikk()
        fn()
        if self.k.alt_naas(self.porter):
            return True
        self.k.tilbake(ø)
        return False

    # ---------- gårder ----------
    def gård(self, sone, sentrum, slag, a=10, b=30, nær_vei=7):
        """En inngjerdet åker, med gårdshus («hus»), vindmølle («mølle») eller ingenting ved åpningen. Rektangelet er
        åkeren med gjerde, pluss et tun langs siden x1 (nederst til venstre på skjermen). Helst nær veien."""
        k, rnd = self.k, self.rnd
        TUN = 5 if slag else 2
        for W, H, vei in ((8, 10, nær_vei), (10, 8, nær_vei), (7, 8, nær_vei), (8, 8, 16), (6, 8, 16), (6, 6, 16)):
            for x, y in self.steder(sone, sentrum, a, b):
                if self.veinær.get((x + W // 2, y + H // 2), 99) > vei:
                    continue
                rekt = [(x + i, y + j) for i in range(-1, W + TUN) for j in range(-1, H + 1)]
                if not self.fritt(rekt, sone, 0.5):
                    continue
                inne = {(x + i, y + j) for i in range(1, W - 1) for j in range(1, H - 1)}
                bygning = HUS if slag == "hus" else MØLLE if slag == "mølle" else None
                hus = (x + W + 1, y + rnd.choice([1, 2])) if bygning else None

                def legg():
                    for i in range(W):
                        for j in range(H):
                            sx = "x0" if i == 0 else "x1" if i == W - 1 else None
                            sy = "y0" if j == 0 else "y1" if j == H - 1 else None
                            # åpningen i gjerdet er på siden x1, mot tunet, nedenfor huset
                            if not sx and not sy or sx == "x1" and j in (H - 3, H - 2):
                                continue
                            self.sett(GJERDE + (HJØRNE[(sx, sy)] if sx and sy else SIDE[sx or sy]), x + i, y + j)
                    if bygning:
                        self.sett(bygning, *hus, viktig=True)
                    k.reservert |= set(rekt)
                    k.opptatt |= inne
                if not self._prøv(legg):
                    continue
                k.åkrer |= inne
                self.rydd(rekt)
                self._rader(x + 1, y + 1, W - 2, H - 2)
                if slag == "hus":
                    k.gårdshus.append((*hus, sone))
                if slag:
                    k.tun.append([(x + W + i, y + j) for i in range(TUN - 1) for j in range(H)])
                return x, y, W, H
        return None

    def _rader(self, x, y, b, h):
        """Striper av avling: en til tre rader av samme slag, tvers eller på langs."""
        rnd = self.rnd
        sorter = rnd.sample(range(10), 4)         # ti slag, hvert som 1x1, 1x2 og 2x1
        langs = rnd.random() < 0.5
        n, lengde = (b, h) if langs else (h, b)
        slag, igjen = 0, 0
        for i in range(n):
            if not igjen:
                slag, igjen = (slag + 1) % len(sorter), rnd.choice([1, 2, 2, 3])
            igjen -= 1
            nr = 3 * sorter[slag] + (2 if langs else 3)
            for j in range(0, lengde - 1, 2):
                self.sett(f"farms.Green.{nr:02d}", *((x + i, y + j) if langs else (x + j, y + i)))
            if lengde % 2:
                q = (x + i, y + lengde - 1) if langs else (x + lengde - 1, y + i)
                self.sett(f"farms.Green.{3 * sorter[slag] + 1:02d}", *q)

    # ---------- fontener, frukthager og ruiner ----------
    def fontene(self, navn, sone, sentrum):
        """En fontene to-tre ruter fra veien."""
        k, kl = self.k, self.klosser[navn]
        for x, y in self.steder(sone, sentrum, 7, 30):
            inn = [(x + dx, y + dy) for dx, dy in kl["inngang"]]
            if (min(self.veinær.get(c, 99) for c in inn) not in (2, 3) or not all(c in self.region for c in inn)
                    or not self.fritt(k.ramme(kl, x, y, 1), sone, 0.5)
                    or any(n == navn and math.hypot(px - x, py - y) < 20 for n, px, py, _ in k.poster)):
                continue
            if self._prøv(lambda: self.sett(navn, x, y, viktig=True)):
                self.rydd(k.ramme(kl, x, y, 1))
                return True
        return False

    def bygning(self, navn, sone, sentrum, a, b):
        k, kl = self.k, self.klosser[navn]
        for x, y in self.steder(sone, sentrum, a, b):
            ramme = list(k.ramme(kl, x, y, 1))
            if (self.fritt(ramme, sone, 0.5) and any(tuple(c) in self.region for c in ramme)
                    and self._prøv(lambda: self.sett(navn, x, y, viktig=True))):
                self.rydd(ramme)
                return True
        return False

    def frukthage(self, sone, sentrum):
        """Frukttrær på rekke, annenhver rute, nær byen."""
        k, rnd = self.k, self.rnd
        for W, H in ((7, 7), (7, 5), (5, 5)):
            for x, y in self.steder(sone, sentrum, 8, 20):
                rekt = [(x + i, y + j) for i in range(-1, W + 1) for j in range(-1, H + 1)]
                if not self.fritt(rekt, sone, 0.5):
                    continue
                navn = rnd.sample(FRUKTTRÆR, 2)

                def legg():
                    for i in range(0, W, 2):
                        for j in range(0, H, 2):
                            self.sett(navn[(i // 2) % 2], x + i, y + j)
                    k.reservert |= set(rekt)
                if self._prøv(legg):
                    self.rydd(rekt)
                    return True
        return False

    def ruin(self, r, sentrum):
        """Et skilt med knuste søyler rundt på en grå flekk. form: ring (steinring), bro (to rekker) eller mur."""
        k, rnd, sone = self.k, self.rnd, r["sone"]
        form = r.get("form", "ring")
        if form == "ring":
            søyler = [(0, -3), (2, -2), (3, 0), (2, 2), (-2, 2), (-3, 0), (-2, -2)]
            annet = [(rnd.choice(BRENTE), (-4, -2))]
        elif form == "bro":
            søyler = [(-4, -2), (-2, -2), (2, -2), (4, -2), (-4, 1), (-2, 1), (4, 1)]
            annet = [(rnd.choice(BRENTE), (-5, 0))]
        else:
            søyler = [(-3, 1), (-1, 2), (2, 2), (3, 0)]
            annet = [("Walls.Regular.01", (dx, -3)) for dx in range(-3, 4)]
        a, b = r.get("avstand", (9, 28))
        for x, y in self.steder(sone, sentrum, a, b):
            if not 4 <= self.veinær.get((x, y), 99) <= 13:
                continue
            flate = [(x + dx, y + dy) for dx in range(-5, 6) for dy in range(-5, 6) if math.hypot(dx, dy) <= 5]
            if not self.fritt(flate, sone, 0.5):
                continue

            def legg():
                self.sett(SKILT, x, y, viktig=True)
                for dx, dy in søyler:
                    self.sett(rnd.choice(SØYLER), x + dx, y + dy)
                for navn, (dx, dy) in annet:
                    self.sett(navn, x + dx, y + dy)
                k.reservert.update(flate)
            if not self._prøv(legg):
                continue
            self.rydd(flate)
            for dx in range(-6, 7):
                for dy in range(-6, 7):
                    c = (x + dx, y + dy)
                    if k.er_land(*c) and c not in k.strand and math.hypot(dx, dy) <= 3.6 + 1.6 * rnd.random():
                        k.terreng[c] = (ULENDT, 0)
            k.ruinskilt.append((x, y, r["tekst"]))
            return True
        return False


def bygg(k, pen, klosser, oppskrift, byer, porter, rnd, historie=None):
    """Det som tar plass. Gir Land (brukes videre av pynt)."""
    import motor
    land = Land(k, pen, klosser, porter, rnd)
    sentrum = {b["sone"]: b["sentrum"] for b in byer}
    historie = historie or {}
    tall = {"ruiner": 0, "gårder": 0, "møller": 0, "åkrer": 0, "fontener": 0, "frukthager": 0}
    for r in historie.get("ruiner", []):
        if not land.ruin(r, sentrum[r["sone"]]):
            raise Plassfeil(f"fikk ikke plass til ruinen i {r['sone']}")
        tall["ruiner"] += 1
    for s in historie.get("steder", []):          # bygninger som skal ha plass uansett («tidlig»)
        if s.get("tidlig") and not land.bygning(s["kloss"], s["sone"], sentrum[s["sone"]], *s.get("avstand", (6, 18))):
            raise Plassfeil(f"fikk ikke plass til {s['kloss']} i {s['sone']}")
    gårder = [g["sone"] for g in historie.get("gårder", [])]
    soner = sorted(z for z in grønne_områder(oppskrift) if z in sentrum)
    for z in soner:
        for _ in range(gårder.count(z)):
            if not land.gård(z, sentrum[z], "hus"):
                raise Plassfeil(f"fikk ikke plass til gården i {z}")
            tall["gårder"] += 1
        tall["frukthager"] += land.frukthage(z, sentrum[z])
        tall["møller"] += bool(land.gård(z, sentrum[z], "mølle"))
        tall["åkrer"] += bool(land.gård(z, sentrum[z], None))
    for i, z in enumerate(soner):
        for j in (0, 1):
            tall["fontener"] += land.fontene(FONTENER[(i + 2 * j) % 4], z, sentrum[z])
    print("grønt land:", tall)
    return land


def pynt(land, oppskrift, byer):
    """Det som ikke stenger: høner og gris på tunet, hager og blomster ved byene og i landet, siv og ender i dammene."""
    k, pen, rnd, klosser = land.k, land.pen, land.rnd, land.klosser
    vei = {(c[0] + dx, c[1] + dy) for c in pen.veilinje for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    porter = {b["port"] for b in byer}
    innganger = {c for cs in k.innganger.values() for c in cs}
    grønne = grønne_områder(oppskrift)
    brukt = set()
    tall = {"dyr": 0, "hager": 0, "blomster": 0, "siv": 0, "ender": 0}

    def legg(navn, x, y, hva):
        f = klosser[navn]["fot"]
        celler = [(x + dx, y + dy) for dx in range(f["bredde"]) for dy in range(f["hoyde"])]
        if not all(k.er_land(*c) and k.terreng[c][0] == GRESS and c not in k.opptatt and c not in vei
                   and c not in brukt and c not in innganger and c not in k.passasje and c not in k.grense
                   and min(max(abs(c[0] - p[0]), abs(c[1] - p[1])) for p in porter) > 2 for c in celler):
            return False
        land.sett(navn, x, y)
        brukt.update(celler)
        tall[hva] += 1
        return True
    for tun in k.tun:
        tun = list(tun)
        rnd.shuffle(tun)
        if rnd.random() < 0.6:          # grisen stenger ruta si, så den må ikke stenge noe inne
            for c in tun:
                ø = k.øyeblikk()
                if legg(GRIS, *c, "dyr"):
                    if k.alt_naas(land.porter):
                        break
                    k.tilbake(ø)
                    tall["dyr"] -= 1
        for c in tun[:rnd.choice([5, 6, 7])]:
            legg(rnd.choice(HØNS), *c, "dyr")
    hager = sorted(n for n in klosser if n.startswith("Gardens."))
    blomster = sorted(n for n in klosser if n.startswith("flowers.") and not klosser[n]["fot"]["dekker"])
    for b in byer:
        if b["sone"] not in grønne:
            continue
        x0, y0 = b["by"]
        ring = [(x0 + dx, y0 + dy) for dx in range(-3, 11) for dy in range(-3, 11)
                if not (-2 <= dx < 6 and -2 <= dy < 6)]
        rnd.shuffle(ring)
        hage = 0
        for c in ring:
            if hage < 4:
                hage += legg(rnd.choice(hager), *c, "hager")
            elif rnd.random() < 0.15:
                legg(rnd.choice(blomster), *c, "blomster")
    for c in sorted(k.felt):            # enger med blomster
        if k.sone.get(c) in grønne and k.terreng[c][0] == GRESS and c not in k.åkrer and rnd.random() < 0.006:
            slag = rnd.choice(blomster)
            for _ in range(rnd.randint(2, 4)):
                legg(slag, c[0] + rnd.randint(-2, 2), c[1] + rnd.randint(-2, 2), "blomster")
    # siv rundt dammene, og ender på dem (ikke på havet)
    siv = pen.utvalg(GRESS, pent.STRANDPYNT)
    siv = [n for n in klosser if n.startswith(pent.STRANDPYNT) and "Snow" not in n
           and not klosser[n]["fot"]["dekker"]] if not siv[0] else siv[0]
    siv = sorted(n for n in siv if not klosser[n]["fot"]["dekker"])
    for c in sorted(k.felt):
        if k.terreng[c][0] != VANN or c in k.hav or c in k.bro or k.sone.get(c) not in grønne:
            continue
        rundt = [(c[0] + dx, c[1] + dy) for dx, dy in pent.NABOER]
        if c not in k.opptatt and all(n in k.felt and k.terreng[n][0] == VANN for n in rundt) and rnd.random() < 0.07:
            land.sett(rnd.choice(ENDER), *c)
            tall["ender"] += 1
        for n in rundt:
            if siv and n in k.felt and k.er_land(*n) and rnd.random() < 0.12:
                legg(rnd.choice(siv), *n, "siv")
    print("pynt i det grønne landet:", tall)


def slipp_åkrene(k):
    """Åkrene kan gås på i det ferdige kartet."""
    k.opptatt -= k.åkrer
