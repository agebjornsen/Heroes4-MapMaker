"""Penere kart: veier, sammenhengende fjell og skog, og pynt som passer terrenget.

Alt er lært fra spillets egne kart (verktoy/laer_pynt.py):
- Veier er én rute brede. Hvilken veibit en rute får, avhenger av hvilke av de
  3 x 3 rutene rundt som er vei (data/veier.json).
- Pynten velges etter hva spillets kart pleier å sette på samme terreng (data/pynt.json).
- Fjell og skog står i store, sammenhengende masser, ikke strødd utover;
  det åpne landet imellom har bare litt spredt pynt.

En generator bruker modulen slik:
    p = Pent(k, klosser, rnd)
    k.masse = p.masser(...)        # før objektene plasseres (de unngår massene)
    ... plasser objekter ...
    p.vei(fra, til)                # veier mellom byer og passasjer
    p.stier(port)                  # stier til alt viktig, helst langs veiene
    p.fyll_masser(); p.stro(); p.vannpynt()
    k.veier = p.veibiter()         # skrives sammen med terrenget
"""
import collections
import heapq
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import objekter
import stier

FJELL = "fjell"
SKOG = "skog"

# pynt som hører til et bestemt terreng (egenskapen «terreng» i byggeklossen)
ATTR_TERRENG = {"snow": 5, "dark_snow": 5, "desert": 6, "sand": 6, "lava": 4, "swamp": 3,
                "subterranean": 8, "cavern": 8, "stone": 8, "water": 0}
FJELLPYNT = ("mountains.",)
STEINPYNT = ("rocks.",)
SKOGPYNT = ("trees.",)
KRATTPYNT = ("shrubs.", "Stumps.", "Logs.")
STRØPYNT = ("trees.", "shrubs.", "rocks.", "Stumps.", "Logs.", "Mushrooms.", "flowers.")
VANNPYNT = ("water objects.lily pads", "rocks.Water", "water objects.Kelp")
STRANDPYNT = ("shrubs.reeds", "shrubs.cattails")
NABOER = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
HØY_PYNT = ("trees.", "mountains.")   # så høye at de skjuler det som står bak dem


def foran(x, y, b, h, dybde=2):
    """Rutene foran et objekt (mot skjermens nedre kant: økende x og y). Høy pynt der skjuler objektet."""
    return {(x + dx, y + dy) for dx in range(b + dybde) for dy in range(h + dybde)
            if not (dx < b and dy < h)}


def foran_inngang(k, voktet):
    """Rutene der en vakt står i eller rett foran inngangen til bygningen som dekker rutene `voktet`, eller None hvis
    `voktet` ikke er en bygning med inngang (for eksempel en haug eller en kiste, som tas fra alle kanter)."""
    voktet = set(voktet)
    for (x, y), celler in getattr(k, "innganger", {}).items():
        if (x, y) in voktet:
            return {(c[0] + dx, c[1] + dy) for c in celler for dx in (-1, 0, 1) for dy in (-1, 0, 1)} - voktet
    return None


class Pent:
    def __init__(self, k, klosser, rnd):
        self.k, self.klosser, self.rnd = k, klosser, rnd
        self.pynt = {int(t): v for t, v in json.load(open(stier.data("pynt.json"), encoding="utf-8")).items()}
        self.veitabell = json.load(open(stier.data("veier.json"), encoding="utf-8"))["monstre"]
        self.veilinje = set()
        self.stiruter = set()      # rutene på stiene (motoren holder høy pynt unna rett foran dem)
        self.plassert = 0
        self.lukkegrunner = collections.Counter()   # hvorfor lommer ble eller ikke ble lukket

    # ---------- hvilken pynt passer ----------
    def utvalg(self, terrengtype, prefikser, minst=2):
        """(navn, vekter) for pynt med disse prefiksene som spillets kart setter på dette terrenget."""
        navn, vekt = [], []
        for n, antall in self.pynt.get(terrengtype, {}).items():
            kl = self.klosser.get(n)
            if (antall < minst or not kl or kl["type"] != "decorative" or not n.startswith(prefikser)
                    or ATTR_TERRENG.get(kl["terreng"], terrengtype) != terrengtype):
                continue
            navn.append(n)
            vekt.append(antall)
        return navn, vekt

    def velg(self, utvalg):
        navn, vekt = utvalg
        return self.rnd.choices(navn, vekt)[0] if navn else None

    # ---------- masser ----------
    def masser(self, kandidater, verdi_fjell, verdi_skog, andel_fjell, andel_skog, alltid=None):
        """Gjør de `andel_fjell` høyeste verdiene til fjell og de `andel_skog` neste til skog.

        kandidater: ruter som kan bli fjell eller skog. alltid: {rute: FJELL/SKOG} (grenser).
        """
        masse = dict(alltid or {})
        rest = [c for c in kandidater if c not in masse]
        rest.sort(key=verdi_fjell, reverse=True)
        n = int(andel_fjell * len(rest))
        for c in rest[:n]:
            masse[c] = FJELL
        rest = sorted(rest[n:], key=verdi_skog, reverse=True)
        for c in rest[:int(andel_skog * len(rest))]:
            masse[c] = SKOG
        return masse

    # ---------- korteste vei med kostnader ----------
    def dijkstra(self, start, gangbar, kost, mål=None):
        dist = {start: 0.0}
        forrige = {start: None}
        ko = [(0.0, start)]
        while ko:
            d, c = heapq.heappop(ko)
            if d > dist[c]:
                continue
            if mål is not None and c in mål:
                return dist, forrige, c
            for dx, dy in NABOER:
                n = (c[0] + dx, c[1] + dy)
                if not gangbar(n):
                    continue
                if dx and dy and getattr(self.k, "streng", False) and not (
                        gangbar((c[0] + dx, c[1])) or gangbar((c[0], c[1] + dy))):
                    continue
                nd = d + kost(n) * (1.41 if dx and dy else 1.0)
                if nd < dist.get(n, 1e18):
                    dist[n] = nd
                    forrige[n] = c
                    heapq.heappush(ko, (nd, n))
        return dist, forrige, None

    def _hold_rett(self, a, b, gangbar):
        """Når stien går skrått fra a til b, hold også én av de to rutene på hjørnet åpen (streng regel),
        så stien kan gås uten skrå steg mellom to hindringer."""
        if a is None or b is None or not getattr(self.k, "streng", False):
            return
        if a[0] != b[0] and a[1] != b[1]:
            hjørner = [(b[0], a[1]), (a[0], b[1])]
            hjørner.sort(key=lambda q: (q not in self.k.reservert, not gangbar(q)))
            if gangbar(hjørner[0]):
                self.k.reservert.add(hjørner[0])

    def nær_objekt(self, c):
        k = self.k
        monstre = getattr(k, "monsterruter", set())
        return any((c[0] + dx, c[1] + dy) in k.opptatt and (c[0] + dx, c[1] + dy) not in monstre
                   for dx, dy in NABOER)

    def vei(self, fra, til, gangbar, speil=None):
        """Legg en vei fra `fra` til nærmeste rute i `til`. Gir True hvis det gikk."""
        k = self.k
        masse = getattr(k, "masse", {})

        def kost(c):
            if c in self.veilinje:
                return 0.3
            return 1 + (30 if c in masse else 0) + (3 if self.nær_objekt(c) else 0)
        _, forrige, slutt = self.dijkstra(fra, gangbar, kost, set(til))
        if slutt is None:
            return False
        c = slutt
        while c:
            for p in [c] + ([speil(c)] if speil else []):
                self.veilinje.add(p)
                k.reservert.add(p)
            self._hold_rett(c, forrige[c], gangbar)
            c = forrige[c]
        return True

    def stier(self, start, gangbar, ekstra=()):
        """Hold åpne stier fra `start` til alle viktige ting, helst langs veier og utenom massene.
        ekstra: flere mål (x, y, bredde, høyde), for eksempel monstrene, så man kan angripe dem."""
        k = self.k
        masse = getattr(k, "masse", {})

        def kost(c):
            if c in self.veilinje or c in k.reservert:
                return 0.6
            return 1 + (12 if c in masse else 0)
        dist, forrige, _ = self.dijkstra(start, gangbar, kost)
        mangler = 0
        mål = list(k.viktige) + list(ekstra)
        for x, y, b, h in k.på_land(start, mål) if hasattr(k, "på_land") else mål:
            if hasattr(k, "mål"):
                rundt = [c for c in k.mål(x, y, b, h) if c in dist]
            else:
                rundt = [(x + dx, y + dy) for dx in range(-1, b + 1) for dy in range(-1, h + 1)]
                rundt = [c for c in rundt if c in dist]
            if not rundt:
                mangler += 1
                continue
            c = min(rundt, key=dist.get)
            while c:
                k.reservert.add(c)
                self.stiruter.add(c)
                self._hold_rett(c, forrige[c], gangbar)
                self._bredere(c, gangbar)
                c = forrige[c]
        return mangler

    def _bredere(self, c, gangbar):
        """Stien blir to ruter bred: hold også én nabo åpen (19. november 2026: lommer og gruver så stengt ut,
        fordi stiene inn var én rute brede og lå skjult bak trær; spillets kart har langt færre slike ganger).
        Ikke i grensa mellom to områder (der er passasjen) og ikke inntil grensa, så den ikke blir tynnere."""
        k = self.k
        grense = getattr(k, "grense", set())
        if c in grense:
            return
        sider = [(c[0] + dx, c[1] + dy) for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1))]
        if sum(q in k.reservert for q in sider) >= 3:
            return              # allerede bred nok (stien selv holder to av sidene åpne)
        sider = [q for q in sider if q not in k.reservert and gangbar(q) and q not in grense
                 and not any((q[0] + dx, q[1] + dy) in grense for dx, dy in NABOER)]
        if not sider:
            return
        q = min(sider)
        k.reservert.add(q)
        self.stiruter.add(q)

    # ---------- monstre i trange åpninger ----------
    def åpenhet(self, c):
        """Hvor mange av de 5 x 5 rutene rundt c en helt kan stå på (25 = helt åpent)."""
        k = self.k
        return sum(1 for dx in range(-2, 3) for dy in range(-2, 3)
                   if k.er_land(c[0] + dx, c[1] + dy) and (c[0] + dx, c[1] + dy) not in k.opptatt)

    def sperr(self, navn, kandidater, unngå=(), min_avstand=6, speil_rute=None, tillat=()):
        """Sett et monster der stien er trangest, slik spillets kart gjør (47 % står i trange åpninger).

        kandidater: ruter monsteret kan stå på. Bare ruter på en åpen sti (reservert) og ikke for nær
        andre monstre eller rutene i `unngå` brukes, og ikke i inngangen til en bygning, unntatt rutene i `tillat`
        (inngangen til det monsteret vokter). Gir ruta, eller None.
        """
        k = self.k
        monstre = list(getattr(k, "monsterruter", ())) + list(unngå)
        kl = self.klosser[navn]
        beste = None
        innganger = {q for celler in getattr(k, "innganger", {}).values() for q in celler}
        for c in kandidater:
            if c not in k.reservert or c in k.opptatt or not k.er_land(*c) or (c in innganger and c not in tillat):
                continue
            if hasattr(k, "kant_avstand") and k.kant_avstand(c) < 3:
                continue
            if any(abs(c[0] - m[0]) < min_avstand and abs(c[1] - m[1]) < min_avstand for m in monstre):
                continue
            q = speil_rute(c) if speil_rute else None
            if q and (q == c or q in k.opptatt or not k.er_land(*q)):
                continue
            verdi = (self.åpenhet(c), self.rnd.random())
            if beste is None or verdi < beste[0]:
                beste = (verdi, c, q)
        if not beste:
            return None
        for p in (beste[1], beste[2]):
            if p:
                k.plasser(navn, kl, *p, viktig=False)
        return beste[1]

    def stengt(self, voktet, vakt, radius=6):
        """Kan man bare nå det voktede ved å gå gjennom vakta? Monstre angriper innenfor en vakt-radius,
        men en vakt på åpen mark kan gås rundt. Sjekkes innen `radius` ruter."""
        k = self.k
        voktet = set(voktet)
        ko = [c for v in voktet for c in ((v[0] + dx, v[1] + dy) for dx, dy in NABOER)]
        sett = set()
        while ko:
            c = ko.pop()
            if (c in sett or c in voktet or c == vakt or c in k.opptatt or not k.er_land(*c)):
                continue
            if min(max(abs(c[0] - v[0]), abs(c[1] - v[1])) for v in voktet) >= radius:
                return False
            sett.add(c)
            ko.extend((c[0] + dx, c[1] + dy) for dx, dy in NABOER)
        return True

    def lukk_lomme(self, voktet, vakt, sjekk, speil_rute=None, maks=24):
        """Sett trær eller steiner rundt det voktede, så den eneste veien inn går gjennom vakta.

        Én rett (ikke skrå) vei står åpen fra utsiden inn til vakta, og én rett vei fra vakta inn i lomma,
        så helten både kan angripe vakta og nå skatten etterpå. Resten av kanten tettes.
        sjekk(): gir False hvis noe viktig ble stengt inne; da angres det. Gir True hvis det gikk.
        """
        k = self.k
        voktet = set(voktet)
        RETT = ((1, 0), (-1, 0), (0, 1), (0, -1))

        def fri(c):
            return k.er_land(*c) and c not in k.opptatt

        def inntil(c, mengde):
            return any(max(abs(c[0] - q[0]), abs(c[1] - q[1])) <= 1 for q in mengde)
        lomme = {(v[0] + dx, v[1] + dy) for v in voktet for dx, dy in NABOER} - voktet - {vakt}
        lomme = {c for c in lomme if fri(c)}
        grunn = self.lukkegrunner
        if not inntil(vakt, lomme | voktet):
            grunn["vakta står ikke inntil"] += 1
            return False
        # veien fra vakta inn: en rett nabo i lomma eller selve skatten; står vakta bare skrått inntil, åpnes et hjørne
        if not any((vakt[0] + dx, vakt[1] + dy) in lomme | voktet for dx, dy in RETT):
            for dx, dy in NABOER:
                q = (vakt[0] + dx, vakt[1] + dy)
                if dx and dy and q in lomme | voktet:
                    hjørne = next((c for c in ((vakt[0] + dx, vakt[1]), (vakt[0], vakt[1] + dy)) if fri(c)), None)
                    if hjørne:
                        lomme.add(hjørne)
                        break
            else:
                grunn["ingen rett vei fra vakta inn"] += 1
                return False
        # veien inn til vakta: en rett nabo på utsiden; prøv den lengst fra skatten først
        midt = (sum(v[0] for v in voktet) / len(voktet), sum(v[1] for v in voktet) / len(voktet))
        ute = [(vakt[0] + dx, vakt[1] + dy) for dx, dy in RETT]
        ute = [c for c in ute if fri(c) and c not in lomme and c not in voktet and c not in self.veilinje
               and not inntil(c, voktet)]
        if not ute:
            grunn["ingen rett vei inn til vakta"] += 1
            return False
        ute.sort(key=lambda c: -((c[0] - midt[0]) ** 2 + (c[1] - midt[1]) ** 2))
        siste = None
        for inngang in ute:
            innenfor = {c for c in lomme if not inntil(c, [inngang])}
            if not any((vakt[0] + dx, vakt[1] + dy) in innenfor | voktet for dx, dy in RETT):
                # hold ruta rett bak vakta (motsatt inngangen) åpen som vei inn i lomma
                bak = (2 * vakt[0] - inngang[0], 2 * vakt[1] - inngang[1])
                if fri(bak) and inntil(bak, innenfor | voktet):
                    innenfor.add(bak)
                else:
                    siste = "ingen rett vei fra vakta inn"
                    continue
            kant = {(c[0] + dx, c[1] + dy) for c in innenfor | voktet for dx, dy in NABOER} - innenfor - voktet - {vakt, inngang}
            kant = sorted(c for c in kant if fri(c))
            if len(kant) > maks:
                siste = "for stor lomme"
                continue
            ruter = kant + ([speil_rute(c) for c in kant] if speil_rute else [])
            if any(c in self.veilinje for c in ruter):
                siste = "vei i kanten"
                continue
            ø = k.øyeblikk()
            før = self.plassert
            for c in ruter:
                if not fri(c):
                    continue
                # lav pynt (steiner og busker), så man ser inn i lomma; trær bare der det ikke finnes noe lavt
                # (19. november 2026: lommer med en ring av trær så stengt ut, selv om vakta slapp en inn)
                små = []
                for utvalg in (STEINPYNT + KRATTPYNT, SKOGPYNT):
                    navn, vekt = self.utvalg(k.terreng[c][0], utvalg)
                    små = [(n, v) for n, v in zip(navn, vekt) if self.klosser[n]["fot"]["dekker"] == [[0, 0]]
                           and not self.skjuler(n, [c])]
                    if små:
                        break
                if not små:
                    break
                n = self.rnd.choices([n for n, _ in små], [v for _, v in små])[0]
                k.plasser(n, self.klosser[n], *c, viktig=False)
                self.plassert += 1
            else:
                stengt = self.stengt(voktet, vakt)
                if stengt and sjekk():
                    grunn["lukket"] += 1
                    return True
                siste = "fortsatt åpen" if not stengt else "stengte noe annet inne"
                k.tilbake(ø)
                self.plassert = før
                continue
            siste = "ingen liten pynt"
            k.tilbake(ø)
            self.plassert = før
        grunn[siste] += 1
        return False

    def flytt_vakter(self, vakter, speil_rute=None, gevinst=7, sjekk=None):
        """Flytt vakter (når pynten står) dit de faktisk stenger veien til det de vokter.

        Finnes ingen slik rute innen 2 ruter, flyttes vakta bare hvis stedet blir mye trangere.
        vakter: [(monsterrute, [ruter den vokter], lukk)]. lukk=True: lukk lomma rundt skatten med
        trær og steiner (se lukk_lomme; sjekk() må da være gitt).
        Med speil_rute flyttes speilbildet likt. Gir (flyttet, stengt før, stengt etter).
        """
        k = self.k
        indeks = {(x, y): i for i, (navn, x, y, _) in enumerate(k.poster) if navn.startswith("Random creatures.")}
        flyttet = før = etter = 0

        def flytt(gammel, ny):
            i = indeks.pop(gammel)
            navn, _, _, post = k.poster[i]
            k.poster[i] = (navn, *ny, objekter.flytt(post, *ny, 0))
            k.opptatt.discard(gammel)
            k.opptatt.add(ny)
            if hasattr(k, "monsterruter"):
                k.monsterruter.discard(gammel)
                k.monsterruter.add(ny)
            indeks[ny] = i

        def egnet(c, m, voktet):
            """Kan vakta på m flytte til c? Ikke inntil andre monstre, ikke ved kanten, ikke i en annen inngang, og
            foran inngangen hvis den vokter en bygning (27. oktober 2026: vakter stod bak skolen)."""
            if hasattr(k, "monster_nær") and k.monster_nær(c, unntatt=m):
                return False
            if hasattr(k, "kant_avstand") and k.kant_avstand(c) < 3:
                return False
            foran = foran_inngang(k, voktet)
            if foran is not None:
                return c in foran
            return not any(c in celler for celler in getattr(k, "innganger", {}).values())

        def lukk_fra_annet_sted(m, voktet):
            """Prøv å lukke lomma med vakta på en annen rute like ved skatten. Gir den nye ruta eller None."""
            maks = max(24, 12 + 6 * len(voktet))
            kand = {(c[0] + dx, c[1] + dy) for c in voktet for dx in range(-1, 2) for dy in range(-1, 2)} - set(voktet)
            kand = sorted((c for c in kand if c != m and k.er_land(*c) and c not in k.opptatt and c not in self.veilinje
                           and egnet(c, m, voktet)),
                          key=lambda c: (c[0] - m[0]) ** 2 + (c[1] - m[1]) ** 2)
            for c in kand[:8]:
                flytt(m, c)
                if self.lukk_lomme(voktet, c, sjekk, None, maks=maks):
                    return c
                flytt(c, m)
            return None
        for m, voktet, lukk in vakter:
            if m not in indeks:
                continue
            q = speil_rute(m) if speil_rute else None
            if q is not None and q not in indeks:
                continue
            if self.stengt(voktet, m):
                før += 1
                etter += 1
                continue
            if lukk and sjekk and self.lukk_lomme(voktet, m, sjekk, speil_rute, maks=max(24, 12 + 6 * len(voktet))):
                etter += 1
                continue
            if lukk and sjekk and speil_rute is None and lukk_fra_annet_sted(m, voktet):
                etter += 1
                flyttet += 1
                continue
            nå = self.åpenhet(m)
            beste = None
            nær = {(c[0] + dx, c[1] + dy) for c in voktet for dx in range(-2, 3) for dy in range(-2, 3)}
            for c in sorted(nær - set(voktet)):
                if c in k.opptatt or not k.er_land(*c) or c not in k.reservert or c in self.veilinje or not egnet(c, m, voktet):
                    continue
                cq = speil_rute(c) if speil_rute else None
                if cq is not None and (cq == c or cq in k.opptatt or not k.er_land(*cq)):
                    continue
                verdi = (not self.stengt(voktet, c), self.åpenhet(c))
                if (not verdi[0] or verdi[1] <= nå - gevinst) and (beste is None or verdi < beste[0]):
                    beste = (verdi, c, cq)
            if not beste:
                continue
            etter += not beste[0][0]
            for gammel, ny in ((m, beste[1]), (q, beste[2])):
                if gammel is not None:
                    flytt(gammel, ny)
            flyttet += 1
        return flyttet, før, etter

    # ---------- veibiter ----------
    def veibiter(self, veitype=1):
        """{rute: [(slag, maske), ...]} for alle ruter veien berører.

        slag 0 er veiens midtlinje; kantbitene ved siden av har slag = veitypen (1-3), slik spillets kart
        har dem. Midtlinjerutene må i tillegg ha veitypen i terrengdataene (Kart.terrengdata), ellers
        krasjer spillet når kartet lastes."""
        self.veitype = veitype
        biter = {}
        berort = {(c[0] + dx, c[1] + dy) for c in self.veilinje for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
        self.ukjente = 0
        for x, y in berort:
            if not self.k.er_land(x, y):
                continue
            m = "".join("1" if (x + dx, y + dy) in self.veilinje else "0"
                        for dx in (-1, 0, 1) for dy in (-1, 0, 1))
            if m in self.veitabell:
                b = self.veitabell[m]
            elif (x, y) in self.veilinje:
                self.ukjente += 1
                b = [[0, 3]]          # hel veirute (maske 3333) der mønsteret er ukjent
            else:
                continue
            if b:
                biter[(x, y)] = [(slag if slag == 0 else veitype, maske) for slag, maske in b]
        return biter

    # ---------- plassering av pynt ----------
    def skjuler(self, navn, celler):
        """Ville denne pynten skjule noe viktig (høy pynt på ruter i k.synlig)?"""
        synlig = getattr(self.k, "synlig", None)
        return bool(synlig) and navn.startswith(HØY_PYNT) and any(c in synlig for c in celler)

    def kan_pynte(self, kl, x, y, sone=None, vann=False, navn=""):
        k = self.k
        b, h = kl["fot"]["bredde"], kl["fot"]["hoyde"]
        if self.skjuler(navn, [(x + dx, y + dy) for dx in range(b) for dy in range(h)]):
            return False
        for c in [(x + dx, y + dy) for dx, dy in kl["fot"]["dekker"]]:
            if c in k.opptatt or c in k.reservert or c in self.veilinje or c not in k.felt or c in k.stein:
                return False
            if vann != (k.terreng[c][0] == 0):
                return False
            if sone is not None and sone(c) is False:
                return False
        for dx in range(kl["fot"]["bredde"]):
            for dy in range(kl["fot"]["hoyde"]):
                if (x + dx, y + dy) in k.opptatt:
                    return False
        return True

    def sett(self, navn, x, y, speil=None, sone=None, vann=False):
        """Sett pynt (og speilbildet, hvis `speil` er gitt). Gir True hvis det gikk."""
        kl = self.klosser[navn]
        if not self.kan_pynte(kl, x, y, sone, vann, navn):
            return False
        if speil:
            q = speil(navn, x, y)
            if q == (x, y) or not self.kan_pynte(kl, *q, sone, vann, navn):
                return False
            self.k.plasser(navn, kl, *q, viktig=False)
            self.plassert += 1
        self.k.plasser(navn, kl, x, y, viktig=False)
        self.plassert += 1
        return True

    def dekk(self, c, utvalg, forsøk=8, speil=None, sone=None):
        """Prøv å dekke ruta c med pynt fra utvalget."""
        for _ in range(forsøk):
            navn = self.velg(utvalg)
            if not navn:
                return False
            dx, dy = self.rnd.choice(self.klosser[navn]["fot"]["dekker"])
            if self.sett(navn, c[0] - dx, c[1] - dy, speil, sone):
                return True
        return False

    def fyll_masser(self, speil=None, halv=None):
        """Fyll fjell- og skogmassene tett. halv(c): bare denne halvdelen (resten speiles)."""
        k = self.k
        masse = k.masse
        ruter = sorted(c for c in masse if halv is None or halv(c))
        self.rnd.shuffle(ruter)
        cache = {}

        def utv(t, slag, runde):
            nøkkel = (t, slag, runde)
            if nøkkel not in cache:
                if slag == FJELL:
                    pref = FJELLPYNT if runde == 0 else FJELLPYNT + STEINPYNT + SKOGPYNT
                else:
                    pref = SKOGPYNT if runde == 0 else SKOGPYNT + KRATTPYNT
                cache[nøkkel] = self.utvalg(t, pref)
            return cache[nøkkel]
        for runde in (0, 1):
            for c in ruter:
                if c in k.opptatt or c in k.reservert or not k.er_land(*c):
                    continue
                slag = masse[c]
                sone = (lambda r, slag=slag: masse.get(r) == slag) if runde == 0 else (lambda r: r in masse)
                self.dekk(c, utv(k.terreng[c][0], slag, runde), 10 if runde == 0 else 6, speil, sone)

    def tett(self, ruter, speil_rute=None):
        """Sett et tre eller en stein på hver ledige rute i `ruter`, så grensene blir helt tette."""
        k = self.k
        for c in sorted(ruter):
            for q in [c] + ([speil_rute(c)] if speil_rute else []):
                if q in k.opptatt or not k.er_land(*q):
                    continue
                navn, vekt = self.utvalg(k.terreng[q][0], SKOGPYNT + STEINPYNT)
                små = [(n, v) for n, v in zip(navn, vekt) if self.klosser[n]["fot"]["dekker"] == [[0, 0]]
                       and not self.skjuler(n, [q])]
                if små:
                    n = self.rnd.choices([n for n, _ in små], [v for _, v in små])[0]
                    k.plasser(n, self.klosser[n], *q, viktig=False)
                    self.plassert += 1

    def stro(self,tetthet=0.035, speil=None, halv=None):
        """Litt spredt pynt i det åpne landet: trær langs skogkanten og små klynger ellers."""
        k = self.k
        masse = k.masse
        åpne = sorted(c for c in k.felt if c not in masse and k.er_land(*c) and (halv is None or halv(c)))
        cache = {}

        def utv(t, pref):
            if (t, pref) not in cache:
                cache[(t, pref)] = self.utvalg(t, pref)
            return cache[(t, pref)]
        for c in åpne:
            t = k.terreng[c][0]
            ved_skog = any(masse.get((c[0] + dx, c[1] + dy)) == SKOG for dx, dy in NABOER)
            ved_vann = any(k.terreng.get((c[0] + dx, c[1] + dy), (None,))[0] == 0 for dx, dy in NABOER)
            r = self.rnd.random()
            if ved_skog and r < 0.3:
                self.dekk(c, utv(t, SKOGPYNT + KRATTPYNT), 3, speil)
            elif ved_vann and r < 0.12:
                self.dekk(c, utv(t, STRANDPYNT), 3, speil)
            elif r < tetthet:
                for _ in range(self.rnd.randint(1, 4)):
                    q = (c[0] + self.rnd.randint(-2, 2), c[1] + self.rnd.randint(-2, 2))
                    if q in k.felt and q not in masse and (halv is None or halv(q)):
                        self.dekk(q, utv(t, STRØPYNT), 2, speil)

    def vannpynt(self, tetthet=0.06, speil=None, halv=None):
        """Vannliljer og steiner i vannet langs land."""
        k = self.k
        utv = self.utvalg(0, VANNPYNT)
        for c in sorted(k.felt):
            if k.terreng[c][0] != 0 or (halv and not halv(c)):
                continue
            if any(k.er_land(c[0] + dx, c[1] + dy) for dx, dy in NABOER) and self.rnd.random() < tetthet:
                navn = self.velg(utv)
                if navn:
                    self.sett(navn, *c, speil=speil, vann=True)
