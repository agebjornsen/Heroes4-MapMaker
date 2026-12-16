"""Plassere ting i et område: finne ledig plass, sette vakter, lage skattesteder og besøkssteder.

Bygger på plasseringen i lag_kart_stor.py (per område, uten speiling). Alt plasseres i et område
(«sone») rundt et sentrum (borgen eller midten av området), mellom a og b ruter unna.

    pl = Plasserer(k, klosser, rnd, regler, pen, porter)
    pl.sett("mine.Gold Mine", "hjem1", sentrum, 18, 34, niva=2)
    pl.skattested(2, ["Resources.Gold", "Resources.Gem"], "hjem1", sentrum, 16, 30)
"""
import collections
import math

from bygninger import PLASS


class Plasserer:
    def __init__(self, k, klosser, rnd, regler, pen, porter, forsøk=4):
        self.k, self.klosser, self.rnd, self.regler, self.pen = k, klosser, rnd, regler, pen
        self.porter = list(porter)
        self.forsøk = forsøk
        # rutene en helt kan gå til fra den første borgen uten å gå gjennom grensene (bare passasjene)
        self.region = k.kan_naa(self.porter[0], grense=False)
        self.teller = collections.Counter()
        self.vakter = []             # (monsterrute, ruter den vokter, lukk lomma); justeres når pynten står
        self.plasseringer = collections.Counter()
        self.borger = []             # spillernes borger (sentrum), for minst_fra_borg

    # ---------- finne plass ----------
    def nær_masse(self, q, r=2):
        return any((q[0] + dx, q[1] + dy) in self.k.masse for dx in range(-r, r + 1) for dy in range(-r, r + 1))

    def finn(self, navn, sone, sentrum, a, b, kant=False, nær=None, minst_fra_borg=0):
        """En ledig plass i `sone` mellom a og b ruter fra sentrum, helst i det åpne landet.
        kant=True: helst like ved kanten av en skog eller et fjell (for vakter ved en lomme).
        nær: bare ruter i dette settet (for eksempel langs veien)."""
        k, kl = self.k, self.klosser[navn]
        cx, cy = sentrum
        kand = [(x, y) for x in range(int(cx - b), int(cx + b) + 1) for y in range(int(cy - b), int(cy + b) + 1)
                if a <= math.hypot(x - cx, y - cy) <= b and k.sone.get((x, y)) == sone
                and (nær is None or (x, y) in nær) and not any(r in self.pen.veilinje for r in k.ruter(kl, x, y))
                and all(math.hypot(x - bx, y - by) >= minst_fra_borg for bx, by in self.borger)]
        self.rnd.shuffle(kand)
        kand.sort(key=lambda q: (q in k.masse, kant and not self.nær_masse(q)))
        monster = navn.startswith("Random creatures.")
        for x, y in kand:
            if (all(k.sone.get(r) == sone for r in k.ruter(kl, x, y)) and k.ledig(kl, x, y)
                    and any(r in self.region for r in k.ramme(kl, x, y, 1)) and self.regler.passer(navn, x, y)
                    and self.god_plass(kl, x, y, sone, navn) and not (monster and k.monster_nær((x, y)))):
                return x, y
        return None

    KANT = 3   # ingen ting nærmere kartets kant enn dette (grafikken kuttes, og inngangen kan vende ut av kartet)

    def god_plass(self, kl, x, y, sone, navn=""):
        """Langt nok fra kanten, og med inngangen (hvis tingen har en) fri, nåbar og inne i samme område.
        Bygninger (ting med inngang) rører ikke vann på noen side, med mindre de skal stå ved vann; da kan
        inngangen aldri havne i vannet selv om vi tar feil av hvilken side den er på."""
        k = self.k
        celler = k.ruter(kl, x, y) + [(x + dx, y + dy) for dx, dy in kl.get("inngang") or []]
        if any(k.kant_avstand(c) < self.KANT for c in celler):
            return False
        if kl.get("inngang") and not self.regler.trenger_vann(navn):
            b, h = kl["fot"]["bredde"], kl["fot"]["hoyde"]
            if any(not k.er_land(x + dx, y + dy) for dx in range(-1, b + 1) for dy in range(-1, h + 1)):
                return False
        if kl.get("fri_ring"):      # en bolig: hele ringen rundt skal være åpen, så helten kan gå rundt den
            b, h = kl["fot"]["bredde"], kl["fot"]["hoyde"]
            for dx in range(-1, b + 1):
                for dy in range(-1, h + 1):
                    c = (x + dx, y + dy)
                    if (not k.er_land(*c) or c in k.opptatt or c in k.grense or c in k.masse
                            or k.sone.get(c) != sone or k.kant_avstand(c) < self.KANT or k.monster_nær(c, r=1)):
                        return False
        for dx, dy in kl.get("inngang") or []:
            c = (x + dx, y + dy)
            if (not k.er_land(*c) or c in k.opptatt or c in k.grense or c not in self.region
                    or k.sone.get(c) != sone):
                return False
        return True

    def _trygg(self, fn, *a, **kw):
        """Kjør en plassering; angre den hvis den stenger noe inne. Prøv noen ganger."""
        k = self.k
        for _ in range(self.forsøk):
            ø = k.øyeblikk()
            if not fn(*a, **kw):
                k.tilbake(ø)
                return False
            if k.alt_naas(self.porter[:1]):
                return True
            k.tilbake(ø)
        return False

    # ---------- enkeltting ----------
    def vakt(self, niva, navn, x, y, sentrum):
        """Et monster som vokter objektet: i inngangen hvis den har en, ellers like ved, på siden mot sentrum."""
        k, kl = self.k, self.klosser[navn]
        mon = f"Random creatures.RandomLv{niva}"
        inngang = None if kl.get("inngang_ukjent") else k.innganger.get((x, y))
        if inngang:
            # i inngangen, eller rett foran den
            rundt = list(inngang) + sorted({(c[0] + dx, c[1] + dy) for c in inngang for dx in (-1, 0, 1) for dy in (0, 1)}
                                           - set(inngang) - set(k.ruter(kl, x, y)),
                                           key=lambda r: math.hypot(r[0] - sentrum[0], r[1] - sentrum[1]))
        else:
            rundt = [r for r in k.ramme(kl, x, y, 2) if r not in k.ruter(kl, x, y)]
            rundt.sort(key=lambda r: math.hypot(r[0] - sentrum[0], r[1] - sentrum[1]))
        for r in rundt:
            if (k.ledig(self.klosser[mon], *r, avstand=0) and r not in k.grense and not k.monster_nær(r)
                    and k.kant_avstand(r) >= self.KANT):
                k.plasser(mon, self.klosser[mon], *r, viktig=False)
                self.teller["monstre"] += 1
                self.vakter.append((r, k.ruter(kl, x, y), True))
                return

    def _sett(self, navn, sone, sentrum, a, b, niva=0, farge=None, viktig=True, nær=None):
        if navn not in self.klosser or not self.regler.kan_brukes(navn):
            return False
        p = self.finn(navn, sone, sentrum, a, b, nær=nær)
        if not p:
            return False
        self.k.plasser(navn, self.regler.bolig_kloss(navn, farge), *p, viktig=viktig)
        self.teller[self.klosser[navn]["type"]] += 1
        if niva:
            self.vakt(niva, navn, *p, sentrum)
        return True

    def sett(self, navn, sone, sentrum, a, b, niva=0, farge=None, viktig=True, nær=None):
        """Sett én ting; niva > 0 gir en vakt foran den. farge: boliger får spillerens bytype."""
        return self._trygg(self._sett, navn, sone, sentrum, a, b, niva=niva, farge=farge, viktig=viktig, nær=nær)

    def monster(self, niva, sone, sentrum, a, b):
        if self.sett(f"Random creatures.RandomLv{niva}", sone, sentrum, a, b, viktig=False):
            self.teller["monstre"] += 1

    # ---------- skattesteder ----------
    def _skattested(self, niva, innhold, sone, sentrum, a, b, mot=None, minst_fra_borg=0):
        k, klosser, pen = self.k, self.klosser, self.pen
        mot = mot or sentrum      # vakta står på siden mot dette punktet (borgen)
        mon = f"Random creatures.RandomLv{niva}"
        innhold = [n for n in innhold if n in klosser]
        if not innhold:
            return False
        for forsøk_nr in range(40):
            lomme = forsøk_nr < 20
            p = self.finn(mon, sone, sentrum, a, b, kant=lomme, minst_fra_borg=minst_fra_borg)
            if not p:
                return False
            vx, vy = p[0] - mot[0], p[1] - mot[1]
            ln = math.hypot(vx, vy) or 1
            vx, vy = vx / ln, vy / ln
            kand = [(p[0] + dx, p[1] + dy) for dx in range(-2, 3) for dy in range(-2, 3)
                    if (dx, dy) != (0, 0) and dx * vx + dy * vy > 0.3]
            kand.sort(key=lambda q: -((q[0] - p[0]) * vx + (q[1] - p[1]) * vy) + self.rnd.random())
            plass, brukt = [], {p}
            for navn in innhold:
                kl = klosser[navn]
                for q in kand:
                    celler = k.ruter(kl, *q)
                    if (q not in brukt and all(k.er_land(*r) and r not in k.opptatt and r not in k.grense
                                               and r not in k.fri_ring
                                               and r not in brukt and k.sone.get(r) == sone
                                               and r not in pen.veilinje and k.kant_avstand(r) >= self.KANT
                                               for r in celler)
                            and any(r in self.region for r in k.ramme(kl, *q, 1))):
                        plass.append((navn, q))
                        brukt.update(celler)
                        break
            if len(plass) < len(innhold):
                continue
            if lomme and (p in k.masse or not any(r in k.masse for n, q in plass for r in k.ruter(klosser[n], *q))):
                continue
            self.vakter.append((p, [r for n, q in plass for r in k.ruter(klosser[n], *q)], True))
            k.plasser(mon, klosser[mon], *p, viktig=False)
            self.teller["monstre"] += 1
            for navn, q in plass:
                k.plasser(navn, klosser[navn], *q, viktig=True, luft=0)
                self.teller[klosser[navn]["type"]] += 1
            return True
        return False

    def skattested(self, niva, innhold, sone, sentrum, a, b, mot=None, minst_fra_borg=0):
        """Et monster med 1-3 ting rett bak seg (sett fra `mot`, ellers sentrum), helst i en lomme
        i skogen eller fjellet."""
        if minst_fra_borg and self._trygg(self._skattested, niva, innhold, sone, sentrum, a, b, mot=mot,
                                          minst_fra_borg=minst_fra_borg):
            return True
        return self._trygg(self._skattested, niva, innhold, sone, sentrum, a, b, mot=mot)

    # ---------- besøkssteder der de er til nytte (bygninger.py) ----------
    def nær_ved(self, mål, a, b, sone):
        """Ruter i `sone` som er mellom a og b ruter fra noen av rutene i `mål`."""
        mål = list(mål)
        if not mål:
            return set()
        x0, x1 = min(m[0] for m in mål) - b, max(m[0] for m in mål) + b
        y0, y1 = min(m[1] for m in mål) - b, max(m[1] for m in mål) + b
        return {(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1) if self.k.sone.get((x, y)) == sone
                and any(a <= max(abs(x - m[0]), abs(y - m[1])) <= b for m in mål)}

    def kampsteder(self, sone, ekstra=()):
        """Steder der det venter en hard kamp: skattekamre, voktede gruver og passasjene."""
        return [(x, y) for navn, x, y, _ in self.k.poster if self.k.sone.get((x, y)) == sone
                and self.klosser.get(navn, {}).get("type") in ("creature_bank", "mine")] + list(ekstra)

    def besøk(self, navn, sone, sentrum, a, b, grenser=()):
        """Sett et besøkssted der det er mest til nytte; grenser: passasjene ut av området."""
        plass = PLASS.get(navn, "vanlig")
        k = self.k
        nær = {"vei": lambda: self.nær_ved([q for q in self.pen.veilinje if k.sone.get(q) == sone], 1, 3, sone),
               "før_kamp": lambda: self.nær_ved(self.kampsteder(sone, grenser), 3, 7, sone),
               "grense": lambda: self.nær_ved(grenser, 4, 12, sone)}.get(plass, lambda: None)()
        if nær and self.sett(navn, sone, sentrum, a, b, nær=nær):
            self.plasseringer[plass] += 1
            return
        self.sett(navn, sone, sentrum, a, b)
