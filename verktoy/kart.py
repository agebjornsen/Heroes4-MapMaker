"""Kartrutenettet som motoren bygger på: terrengtyper, Kart, SoneKart og glatt støy.

Flyttet hit fra de gamle kartlagerne (lag_kart.py og lag_kart2.py) 2026-10-10. De gamle kartlagerne ble fjernet
2026-10-13 og finnes i git under taggene sjette-kart og store-kart-4.
"""
import collections
import contextlib
import os
import random
import sys

sys.path.insert(0, os.path.dirname(__file__))
import bilde
import objekter
import overganger
import terreng

VANN, GRESS, ULENDT, SUMP, SAND, JORD, UNDERJORDISK = 0, 1, 2, 3, 6, 7, 8
VULKANSK, SNØ, MAGISKE_SLETTER = 4, 5, 12


class Kart:
    def __init__(self, storrelse):
        self.s = storrelse
        self.felt = set(terreng.diamant(storrelse))
        self.terreng = {c: (GRESS, 0) for c in self.felt}
        self.opptatt = set()      # ruter dekket av objekter
        self.reservert = set()    # ruter som skal holdes åpne (stier, plass rundt viktige ting)
        self.poster = []          # (navn, x, y, rå post)
        self.viktige = []         # (x, y, bredde, høyde) for ting helten skal nå
        self.stein = set()        # fast fjell under jorden (uutgravd): ingen kan gå eller stå der

    def er_land(self, x, y):
        return (x, y) in self.felt and self.terreng[(x, y)][0] not in (VANN, 9) and (x, y) not in self.stein

    def gangbar(self, c):
        return self.er_land(*c) and c not in self.opptatt

    def ruter(self, kloss, x, y):
        return [(x + dx, y + dy) for dx, dy in kloss["fot"]["dekker"]]

    def ramme(self, kloss, x, y, avstand):
        b, h = kloss["fot"]["bredde"], kloss["fot"]["hoyde"]
        return [(x + dx, y + dy) for dx in range(-avstand, b + avstand)
                for dy in range(-avstand, h + avstand)]

    def ledig(self, kloss, x, y, avstand=1, pynt=False):
        for c in self.ramme(kloss, x, y, avstand):
            if c in self.opptatt or (pynt and c in self.reservert):
                return False
        b, h = kloss["fot"]["bredde"], kloss["fot"]["hoyde"]
        for dx in range(b):
            for dy in range(h):
                if not self.er_land(x + dx, y + dy):
                    return False
        return True

    def plasser(self, navn, kloss, x, y, viktig=True, luft=1):
        self.poster.append((navn, x, y, objekter.flytt(kloss["post"], x, y, 0)))
        self.opptatt.update(self.ruter(kloss, x, y))
        if viktig:
            self.reservert.update(self.ramme(kloss, x, y, luft))
            self.viktige.append((x, y, kloss["fot"]["bredde"], kloss["fot"]["hoyde"]))

    # --- stier: hold en åpen vei fra start til alle viktige ting ---
    def sti(self, fra, til_mengde):
        forrige = {fra: None}
        ko = collections.deque([fra])
        while ko:
            c = ko.popleft()
            if c in til_mengde:
                while c:
                    self.reservert.add(c)
                    c = forrige[c]
                return True
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    n = (c[0] + dx, c[1] + dy)
                    if n not in forrige and self.er_land(*n) and n not in self.opptatt:
                        forrige[n] = c
                        ko.append(n)
        return False

    # --- skriv fila ---
    def terrengdata(self, myke=True, frø=0):
        if myke:
            beregn = overganger.beregn(lambda x, y: self.terreng.get((x, y)), random.Random(frø),
                                       overganger.les_maskekoder())
        veier = getattr(self, "veier", {})   # {rute: [(slag, maske), ...]}, se pent.py
        veitype = getattr(self, "veitype", 1)
        rnd = random.Random(frø + 1)
        ut = bytearray()
        for c in terreng.diamant(self.s):
            t, v = self.terreng[c]
            over = beregn(*c) if myke else []
            vei = [bytes([slag, maske & 255, maske >> 8, rnd.randint(10, 14)]) for slag, maske in veier.get(c, [])]
            # første av de fem bytene: veitypen (1-3) på ruter med veiens midtlinje, ellers 0
            midtlinje = any(slag == 0 for slag, _ in veier.get(c, []))
            # fast fjell: fjerde byte 1, og femte byte 1 der fjellet grenser til åpen mark (som i spillets kart)
            stein = c in self.stein
            kant = stein and any((c[0] + dx, c[1] + dy) in self.felt and (c[0] + dx, c[1] + dy) not in self.stein
                                 for dx in (-1, 0, 1) for dy in (-1, 0, 1))
            ut += (bytes([t, v, veitype if midtlinje else 0, stein, kant, 0, 0, 8, 0, len(over)]) + b"".join(over)
                   + bytes([len(vei)]) + b"".join(vei))
        return bytes(ut)

    def tegn(self, sti, klosser):
        px = []
        for x in range(self.s):
            for y in range(self.s):
                if (x, y) not in self.felt:
                    px.append((0, 0, 0))
                    continue
                f = terreng.FARGER[self.terreng[(x, y)][0]]
                if (x, y) in self.stein:
                    f = (45, 40, 40)
                elif (x, y) in getattr(self, "veier", {}):
                    f = (200, 200, 200)
                px.append(f)
        farge = {"town": (220, 30, 30), "random_town": (220, 30, 30), "mine": (240, 200, 0),
                 "random_monster": (0, 0, 0), "decorative": (20, 90, 20)}
        for navn, x, y, _ in self.poster:
            k = klosser[navn]
            f = farge.get(k["type"], (255, 255, 255))
            if navn.startswith(("mountains.", "rocks.")):
                f = (95, 70, 45)
            for c in self.ruter(k, x, y):
                if 0 <= c[0] < self.s and 0 <= c[1] < self.s:
                    px[c[0] * self.s + c[1]] = f
        bilde.lagre_png(sti, self.s, self.s, px, 4)


def stoy(s, rnd, rute=12):
    """Glatt tilfeldig mønster (0..1), speilet om midtlinjen slik at kartet blir rettferdig."""
    n = s // rute + 2
    g = [[rnd.random() for _ in range(n)] for _ in range(n)]
    def v(x, y):
        y = min(y, s - 1 - y)
        fx, fy = x / rute, y / rute
        i, j = int(fx), int(fy)
        a, b = fx - i, fy - j
        a, b = a * a * (3 - 2 * a), b * b * (3 - 2 * b)
        return (g[i][j] * (1 - a) * (1 - b) + g[i + 1][j] * a * (1 - b)
                + g[i][j + 1] * (1 - a) * b + g[i + 1][j + 1] * a * b)
    return v


class SoneKart(Kart):
    def __init__(self, storrelse):
        super().__init__(storrelse)
        self.sone = {}
        self.grense = set()     # ruter som skal bli fjell og skog mellom sonene
        self.passasje = set()   # åpninger i grensene
        self.monsterruter = set()  # monstre kan man kjempe seg forbi
        self.innganger = {}        # (x, y) for en bygning -> rutene helten må stå på for å gå inn
        self.hav = set()           # åpent hav: en helt kommer over med båt, så det regnes som farbart
        self.strand = set()        # land langs havet, som holdes åpent så man kan gå i land
        self.eget_land = {}        # på kart med hav: {port: områdene spilleren skal nå til fots}
        self.bro = set()           # vann med bro over: en helt går over til fots, og båter seiler under
        self.storhav = set()       # det største sammenhengende havet (der verft og båter står)
        self.fri_ring = set()      # rutene rundt boligene: ingenting får stå der (bare én vakt)
        self.kanal = set()         # gravde vannveier (kanaler og ringen rundt midten): holdes åpne for båtene

    def plasser(self, navn, kloss, x, y, viktig=True, luft=1):
        super().plasser(navn, kloss, x, y, viktig, luft)
        if navn.startswith("Random creatures."):
            self.monsterruter.add((x, y))
        if kloss.get("inngang"):
            celler = [(x + dx, y + dy) for dx, dy in kloss["inngang"]]
            self.innganger[(x, y)] = celler
            self.reservert.update(celler)
        if kloss.get("fri_ring"):
            b, h = kloss["fot"]["bredde"], kloss["fot"]["hoyde"]
            ring = {(x + dx, y + dy) for dx in range(-1, b + 1) for dy in range(-1, h + 1)} - set(self.ruter(kloss, x, y))
            self.fri_ring |= ring
            self.reservert |= ring

    def mål(self, x, y, b, h):
        """Rutene en helt må nå for å bruke tingen på (x, y): inngangen hvis den har en, ellers rutene rundt."""
        if (x, y) in self.innganger:
            return set(self.innganger[(x, y)])
        return {(x + dx, y + dy) for dx in range(-1, b + 1) for dy in range(-1, h + 1)}

    def kant_avstand(self, c):
        """Hvor mange ruter c ligger innenfor kartets kant (diamanten)."""
        m = (self.s - 1) / 2
        return self.s / 2 - (abs(c[0] - m) + abs(c[1] - m))

    def monster_nær(self, c, r=2, unntatt=None):
        """Står det et annet monster innen r ruter fra c? (Monstre skal ikke stå rett ved siden av hverandre.)"""
        return any(max(abs(c[0] - m[0]), abs(c[1] - m[1])) <= r for m in self.monsterruter if m != unntatt and m != c)

    def gangbar(self, n):
        return ((self.er_land(*n) or n in self.hav or n in self.bro)
                and (n not in self.opptatt or n in self.monsterruter))

    def steg_ok(self, c, n, gangbar):
        """Et skrått steg mellom to hindringer som står hjørne mot hjørne regnes som stengt når
        self.streng er satt (kartmotoren). Spillet slipper ikke alltid helten gjennom der."""
        dx, dy = n[0] - c[0], n[1] - c[1]
        if not (dx and dy) or not getattr(self, "streng", False):
            return True
        return gangbar((c[0] + dx, c[1])) or gangbar((c[0], c[1] + dy))

    def ledig(self, kloss, x, y, avstand=1, pynt=False):
        if not super().ledig(kloss, x, y, avstand, pynt):
            return False
        if not pynt:
            for c in self.ruter(kloss, x, y):
                if c in self.grense:
                    return False
        return True

    def sti(self, fra, til_mengde):
        forrige = {fra: None}
        ko = collections.deque([fra])
        while ko:
            c = ko.popleft()
            if c in til_mengde:
                while c:
                    self.reservert.add(c)
                    c = forrige[c]
                return True
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    n = (c[0] + dx, c[1] + dy)
                    if (n not in forrige and self.gangbar(n) and n not in self.grense
                            and self.steg_ok(c, n, lambda q: self.gangbar(q) and q not in self.grense)):
                        forrige[n] = c
                        ko.append(n)
        return False

    def øyeblikk(self):
        return (len(self.poster), set(self.opptatt), set(self.reservert), len(self.viktige),
                set(self.monsterruter), dict(self.innganger), set(self.fri_ring))

    def tilbake(self, ø):
        n, self.opptatt, self.reservert, v, self.monsterruter, self.innganger, self.fri_ring = ø
        del self.poster[n:]
        del self.viktige[v:]

    def alt_naas(self, porter):
        """Når en helt fra hver port alle viktige ting (uten å gå gjennom grensene)?
        På kart med hav: når hver spiller alt på sitt eget land til fots?"""
        for port in self.eget_land or porter:
            with self.til_fots():
                naa = self.kan_naa(port, grense=False)
            for x, y, b, h in self.på_land(port, self.viktige):
                if not self.mål(x, y, b, h) & naa:
                    return False
        return True

    @contextlib.contextmanager
    def til_fots(self):
        """Regn havet som ufarbart så lenge blokken varer, på kart der spillerne har eget land."""
        hav = self.hav
        if self.eget_land:
            self.hav = set()
        try:
            yield
        finally:
            self.hav = hav

    def på_land(self, port, mål):
        """De av målene (x, y, ...) som porten skal nå: på kart med hav bare dem på spillerens eget land."""
        if not self.eget_land:
            return list(mål)
        return [m for m in mål if self.sone.get((m[0], m[1])) in self.eget_land[port]]

    def kan_naa(self, fra, grense=True):
        """Alle ruter en helt kan gå til fra `fra` (grense=False: ikke gjennom grensene)."""
        sett = {fra}
        ko = collections.deque([fra])
        while ko:
            c = ko.popleft()
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    n = (c[0] + dx, c[1] + dy)
                    if (n not in sett and self.gangbar(n) and (grense or n not in self.grense)
                            and self.steg_ok(c, n, lambda q: self.gangbar(q) and (grense or q not in self.grense))):
                        sett.add(n)
                        ko.append(n)
        return sett
