"""Kartmotoren: lager et kart ut fra en oppskrift (en kartform) i mappen oppskrifter\\.

En oppskrift beskriver områdene (hjemområder og midtområder) og forbindelsene mellom dem.
Motoren deler kartet i områder, legger grenser og passasjer, setter ut byer og helter, fyller
hvert område etter typen, og skriver kartfila selv (kartstart.py). Reglene står i KARTREGLER.md.

    python verktoy/motor.py oppskrifter/duell.json --navn "Mitt kart"            # første ledige frø
    python verktoy/motor.py oppskrifter/duell.json --frø 50 --navn "Mitt kart"

Alle kart som lages, føres i kartlogg.tsv. Et frø som står der, brukes aldri igjen, uansett oppskrift (samme frø
gir nesten samme kart, og det er ikke gøy å spille igjen).
"""
import argparse
import collections
import csv
import datetime
import heapq
import itertools
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(__file__))
import fjellvegger
import grunnlag
import h4c
import hendelser
import historielag
import inngangssjekk
import kartstart
import landliv
import maaling
import objekter
import pent
import soneinnhold
import sprak
import stier
from kartregler import Regler
from oppskrift import UTEN_INNHOLD, Feil, les as les_oppskrift, sjekk as sjekk_oppskrift
from kart import GRESS, JORD, MAGISKE_SLETTER, SAND, SNØ, ULENDT, UNDERJORDISK, VANN, VULKANSK, SoneKart
from plassering import Plasserer

BY = "castle.Random Town R"      # 6 x 6, inngang midt på nedre kant
# skipsverft: (kolonnen med brygga, rutene utenfor brygga), lært av spillets kart: 97 % rører vann, og det er den ene
# enden som står i eller ved vannet, høyre for det vanlige verftet og venstre for R-varianten
VERFT = {"miscellaneous.Shipyard": (2, [(3, 0), (3, 1)]),
         "miscellaneous.Shipyard R": (0, [(-1, 0), (-1, 1), (-1, 2)])}
PORTAL = "movement modifiers.Gateways.Gateway "      # + 1-6: portaler med samme nummer hører sammen
# ting som plukkes opp eller angripes fra alle kanter (ingen egen inngang)
PLUKKES = {"decorative", "random_monster", "material_pile", "random_material_pile", "treasure", "artifact",
           "random_artifact", "random_potion", "campfire", "corpse", "magic_gem", "random_town", "town"}
INNSJØ_UT = 1.35                 # en innsjø mellom to spillere ligger så mye lenger ut enn punktet midt mellom dem
HJEM_RADIUS = 33                 # innholdet i et hjemområde er laget for denne radiusen
# alle kart motoren har laget; frøene her brukes ikke igjen. Den engelske utgaven skriver sin egen logg, men begge leses
KARTLOGGER = [stier.rot("kartlogg.tsv"), stier.rot("maplog.tsv")]
KARTLOGG = KARTLOGGER[sprak.ENGELSK]
LOGGFELT = ["dato", "filnavn", "kartform", "størrelse", "frø"]
LOGGFELT_ENGELSK = ["date", "file", "form", "size", "seed"]


def kartlogg(sti=KARTLOGG):
    """Radene i kartloggen ({felt: verdi}), eldste først."""
    if not os.path.exists(sti):
        return []
    with open(sti, encoding="utf-8", newline="") as f:
        rader = list(csv.reader(f, delimiter="\t"))[1:]
    return [dict(zip(LOGGFELT, r)) for r in rader if r]


def brukte_frø(sti=KARTLOGG):
    """{frø: filnavn} for alle frø som er brukt til et kart."""
    stier_ = KARTLOGGER if sti == KARTLOGG else [sti]
    return {int(r["frø"]): r["filnavn"] for s in stier_ for r in kartlogg(s)}


def første_ledige_frø(sti=KARTLOGG):
    """Laveste frø som ikke er brukt. Er 3001 brukt, har 1 og de andre frøene på veien dit alt vært prøvd uten å virke
    (se lag), så også 1 hoppes over; ellers ville hvert nye kart begynt med de samme mislykkede oppsettene."""
    brukt = brukte_frø(sti)
    opptatt = set(brukt) | {(f - 1) % FRØSTEG + 1 for f in brukt}
    return next(f for f in itertools.count(1) if f not in opptatt)


def logg_kart(filnavn, kartform, s, frø, sti=KARTLOGG):
    ny = not os.path.exists(sti)
    with open(sti, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        if ny:
            w.writerow(LOGGFELT_ENGELSK if sprak.ENGELSK else LOGGFELT)
        w.writerow([datetime.date.today().isoformat(), filnavn, kartform, s, frø])


class Umulig(Exception):
    """Oppsettet gikk ikke (for eksempel en spiller stengt inne); motoren prøver et nytt."""


def stoy_fri(s, rnd, rute=12):
    """Glatt tilfeldig mønster (0..1) uten speiling."""
    n = s // rute + 3
    g = [[rnd.random() for _ in range(n)] for _ in range(n)]

    def v(x, y):
        fx, fy = max(x, 0) / rute, max(y, 0) / rute
        i, j = int(fx), int(fy)
        a, b = fx - i, fy - j
        a, b = a * a * (3 - 2 * a), b * b * (3 - 2 * b)
        return (g[i][j] * (1 - a) * (1 - b) + g[i + 1][j] * a * (1 - b)
                + g[i][j + 1] * (1 - a) * b + g[i + 1][j + 1] * a * b)
    return v


_START = [None]
_FYLLES = [False]       # True når landet er formet og fyllingen, som tar tid, er i gang (se lag)
FRØSTEG = 1000          # går ikke frø 7, prøves 1007, 2007 og så videre (se lag)
FORMFORSØK = 40         # så mange oppsett prøves i alt, medregnet dem som stopper tidlig


def steg(tekst):
    """Skriv hvor motoren er, med tiden siden kartet ble startet (til feilsøking når et kart tar lang tid)."""
    import time
    nå = time.monotonic()
    if _START[0] is None:
        _START[0] = nå
    t = int(nå - _START[0])
    print(f"[{t // 60:3d}:{t % 60:02d}] {tekst}", flush=True)


# ---------- 2-3. dele kartet i områder, grenser og åpninger ----------
def frø_punkter(oppskrift, s, rnd):
    """Startpunkt for hvert område: spillerne jevnt fordelt i en ring, midtområder i midten, og innsjøer uten egen
    plass mellom to naboer i ringen (innsjø nr. i mellom spiller i og i + 1), litt lenger ut enn midt mellom dem."""
    m = (s - 1) / 2
    R = s / 2
    soner = oppskrift["soner"]
    spillere = [z for z in soner if z["type"] == "spiller"]
    start = rnd.uniform(0, 2 * math.pi)
    punkt = {}
    for i, z in enumerate(spillere):
        v = start + 2 * math.pi * i / len(spillere) + rnd.uniform(-0.1, 0.1)
        dx, dy = math.cos(v), math.sin(v)
        d = abs(dx) + abs(dy)
        punkt[z["id"]] = (m + 0.62 * R * dx / d, m + 0.62 * R * dy / d)
    innsjøer = [z for z in soner if z["type"] == "innsjø" and "plass" not in z]
    for i, z in enumerate(innsjøer):
        (ax, ay), (bx, by) = punkt[spillere[i]["id"]], punkt[spillere[(i + 1) % len(spillere)]["id"]]
        punkt[z["id"]] = (m + INNSJØ_UT * ((ax + bx) / 2 - m), m + INNSJØ_UT * ((ay + by) / 2 - m))
    for z in soner:
        if "plass" in z:      # [fx, fy] mellom -1 og 1
            punkt[z["id"]] = (m + z["plass"][0] * R, m + z["plass"][1] * R)
        elif z["id"] not in punkt:
            punkt[z["id"]] = (m, m)
    return punkt


def del_i_områder(k, oppskrift, punkt, rnd):
    """La områdene vokse fra startpunktene til de har riktig størrelse, med ujevne kanter."""
    soner = oppskrift["soner"]
    vekt = {z["id"]: z.get("størrelse", 1.0) for z in soner}
    mål = {z: vekt[z] / sum(vekt.values()) * len(k.felt) for z in vekt}
    støy = stoy_fri(k.s, rnd, 14)
    køer = {}
    for z, (px, py) in punkt.items():
        c = min(k.felt, key=lambda q: math.hypot(q[0] - px, q[1] - py))
        køer[z] = [(0.0, c)]
    antall = collections.Counter()
    while køer:
        z = min(køer, key=lambda z: antall[z] / mål[z])
        ko = køer[z]
        while ko and ko[0][1] in k.sone:
            heapq.heappop(ko)
        if not ko:
            del køer[z]
            continue
        _, c = heapq.heappop(ko)
        k.sone[c] = z
        antall[z] += 1
        px, py = punkt[z]
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            n = (c[0] + dx, c[1] + dy)
            if n in k.felt and n not in k.sone:
                heapq.heappush(ko, (math.hypot(n[0] - px, n[1] - py) + 14 * støy(*n), n))
    return antall


def ujevn_kyst(k, oppskrift, rnd, bredde=7):
    """Gjør kysten ujevn, med viker og nes (ingen skarpe, rette kanter): nær kysten bytter ruter mellom hav og
    land etter et tilfeldig mønster. Gir de nye størrelsene."""
    hav = {z["id"] for z in oppskrift["soner"] if z["type"] == "hav"}
    stor, liten = stoy_fri(k.s, rnd, 8), stoy_fri(k.s, rnd, 4)

    def avstand(fra):
        """{rute: (avstand, nærmeste område)} for ruter inntil `bredde` fra rutene i `fra`."""
        d = {c: (0, k.sone[c]) for c in fra}
        ko = collections.deque(fra)
        while ko:
            c = ko.popleft()
            if d[c][0] < bredde:
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    n = (c[0] + dx, c[1] + dy)
                    if n in k.felt and n not in d:
                        d[n] = (d[c][0] + 1, d[c][1])
                        ko.append(n)
        return d
    fra_hav = avstand(sorted(c for c, z in k.sone.items() if z in hav))
    fra_land = avstand(sorted(c for c, z in k.sone.items() if z not in hav))
    nytt = {}
    for c, z in k.sone.items():
        v = 0.65 * stor(*c) + 0.35 * liten(*c)
        if z in hav and fra_land.get(c, (99,))[0] / (2.2 * bredde) < 0.5 - v:
            nytt[c] = fra_land[c][1]
        elif z not in hav and fra_hav.get(c, (99,))[0] / (2.2 * bredde) < v - 0.5:
            nytt[c] = fra_hav[c][1]
    k.sone.update(nytt)
    return collections.Counter(k.sone.values())


def _når_gjennom(k, p, a, b):
    """Henger passasjen ved p sammen med åpent land (ikke grense) i både område a og b?"""
    if p not in k.passasje:
        return False
    sett, ko, nådd = {p}, [p], set()
    while ko:          # bare rette steg: et skrått steg mellom to fjell slipper ikke helten gjennom (k.streng)
        c = ko.pop()
        for dx, dy in NABO4:
            n = (c[0] + dx, c[1] + dy)
            if n in k.passasje and n not in sett:
                sett.add(n)
                ko.append(n)
            elif n in k.sone and n not in k.grense and n not in k.passasje:
                nådd.add(k.sone[n])
    return {a, b} <= nådd


def grenser_og_passasjer(k, oppskrift, punkt):
    """Grenser der to områder møtes; åpninger (passasjer) der oppskriften har en forbindelse.
    Gir {forbindelse-nummer: [midtpunkt for hver passasje]}."""
    def andre(c, r):
        return {k.sone[(c[0] + dx, c[1] + dy)] for dx in range(-r, r + 1) for dy in range(-r, r + 1)
                if (c[0] + dx, c[1] + dy) in k.sone} - {k.sone[c]}
    rekkefølge = {z["id"]: i for i, z in enumerate(oppskrift["soner"])}
    # en innsjø skiller områdene med vann, så det blir strand og ikke fjell der land møter den
    # (fast fjell under jorden er selv en vegg, så heller ikke der trengs en grense)
    vann = {z["id"] for z in oppskrift["soner"] if z["type"] in UTEN_INNHOLD}
    for c in k.felt:
        if k.sone[c] in vann:
            continue
        nære = andre(c, 1) - vann
        if nære or any(rekkefølge[z] > rekkefølge[k.sone[c]] for z in andre(c, 2) - vann):
            k.grense.add(c)
    passasjer = {}
    for i, f in enumerate(oppskrift["forbindelser"]):
        if f.get("bro"):        # går over vannet (bygg_broer)
            continue
        a, b = f["mellom"]
        kand = [c for c in k.grense if k.sone[c] in (a, b) and {a, b} <= ({k.sone[c]} | andre(c, 2))]
        if not kand:
            raise Umulig(f"områdene {a} og {b} har ingen felles grense")
        # sorter langs grensa (på tvers av linja mellom de to startpunktene)
        (ax, ay), (bx, by) = punkt[a], punkt[b]
        tx, ty = -(by - ay), bx - ax
        kand.sort(key=lambda c: c[0] * tx + c[1] * ty)
        n = f.get("åpninger", 1)
        midter = [kand[int(len(kand) * (j + 1) / (n + 1))] for j in range(n)]
        # ikke i hjørnet der et tredje område møter grensa, og ikke tett ved en annen passasje: da får to områder
        # i praksis samme inngang (12. oktober 2026). Passasjen flyttes til nærmeste rute som er fri for det, og
        # som står på selve skillelinja (ellers kan hullet bli for kort til å gå gjennom grensa der den er tykk).
        # Vann og fast fjell er ikke et tredje område (en gang under jorden har fjell på begge sider).
        andre_p = [q for ps in passasjer.values() for q in ps]
        # korte grenser (mange små områder, som i «Seks riker»): prøv mindre avstand fra hjørnet før vi gir opp
        for r_hjørne, r_annen in ((10, 20), (6, 14), (4, 10)):
            fri = [c for c in kand if andre(c, 1) & {a, b} and not andre(c, r_hjørne) - {a, b} - vann
                   and all(math.hypot(c[0] - q[0], c[1] - q[1]) >= r_annen for q in andre_p)]
            if fri:
                break
        if fri:
            flyttet = []
            for m in midter:
                rest = [c for c in fri if all(math.hypot(c[0] - q[0], c[1] - q[1]) >= 10 for q in flyttet)] or fri
                flyttet.append(min(rest, key=lambda c: math.hypot(c[0] - m[0], c[1] - m[1])))
            midter = flyttet
        for p in midter:
            # hullet gjennom grensa: større hvis grensa er så tykk at det ikke når gjennom til begge områdene
            for r in (2.6, 3.6, 4.6, 5.6):
                for c in list(k.grense):
                    if k.sone[c] in (a, b) and math.hypot(c[0] - p[0], c[1] - p[1]) <= r:
                        k.grense.discard(c)
                        k.passasje.add(c)
                if _når_gjennom(k, p, a, b):
                    break
        passasjer[i] = midter
    return passasjer


# ---------- vannveier, broer og ganger under jorden ----------
# Broene bygges som i spillets kart (Diaspora): en rampe på to landruter, brobiter over hver vannrute, og en rampe på
# to landruter på andre siden. Langs x: «ramp 2» først og «ramp 4» sist; langs y: «ramp 3» først og «ramp 1» sist.
# Båtene seiler under broa, så havet henger sammen (21. november 2026: «ref Diaspora»).
BRO = {(1, 0): ("movement modifiers.Bridge.ramp 2", "movement modifiers.Bridge.ramp 4",
                ("movement modifiers.Bridge.Bridge  2", "movement modifiers.Bridge.Bridge 2a")),
       (0, 1): ("movement modifiers.Bridge.ramp 3", "movement modifiers.Bridge.ramp 1",
                ("movement modifiers.Bridge.Bridge 1", "movement modifiers.Bridge.Bridge 1a"))}
KANALBREDDE = 7             # en kanal mellom to hav (grav_kanaler)
BRO_LENGDE = (3, 16)        # så mange vannruter en bro kan gå over
NABO4 = ((1, 0), (-1, 0), (0, 1), (0, -1))


def _til_linje(c, a, b):
    """(avstanden fra c til linjestykket a-b, hvor langt langs linja: 0 ved a, 1 ved b)."""
    vx, vy = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((c[0] - a[0]) * vx + (c[1] - a[1]) * vy) / (vx * vx + vy * vy or 1)))
    return math.hypot(c[0] - a[0] - t * vx, c[1] - a[1] - t * vy), t


def _biter(celler):
    """Sammenhengende deler (fire naboer) av en mengde ruter, største først."""
    igjen, deler = set(celler), []
    while igjen:
        start = igjen.pop()
        del_, ko = {start}, [start]
        while ko:
            c = ko.pop()
            for dx, dy in NABO4:
                n = (c[0] + dx, c[1] + dy)
                if n in igjen:
                    igjen.discard(n)
                    del_.add(n)
                    ko.append(n)
        deler.append(del_)
    return sorted(deler, key=len, reverse=True)


def grav_vannveier(k, oppskrift, punkt, rnd):
    """«vannveier» i oppskriften: en vannring rundt et område og kanaler fra ringen ut til havene, så alle havene
    henger sammen og båtene kommer rundt hele kartet (21. november 2026). Biter av et landområde som blir
    skilt fra resten, går til naboområdet (eller blir vann). Gir de nye størrelsene."""
    vv = oppskrift.get("vannveier")
    if not vv:
        return None
    typer = {z["id"]: z["type"] for z in oppskrift["soner"]}
    midt, bredde, til = vv["rundt"], vv.get("bredde", 7), vv["til"]
    støy = stoy_fri(k.s, rnd, 6)
    nytt = {}
    start = [c for c, z in k.sone.items() if z == midt]
    d = {c: 0 for c in start}
    ko = collections.deque(start)
    while ko:
        c = ko.popleft()
        if d[c] >= bredde + 2:
            continue
        for dx, dy in NABO4:
            n = (c[0] + dx, c[1] + dy)
            if n in k.felt and n not in d:
                d[n] = d[c] + 1
                ko.append(n)
    for c, avst in d.items():
        if avst and typer[k.sone[c]] != "hav" and avst <= bredde + 3 * (støy(*c) - 0.5):
            nytt[c] = til[0]
    for z in til:
        for c in k.felt:
            if k.sone[c] == midt or typer[k.sone[c]] == "hav":
                continue
            avst, _ = _til_linje(c, punkt[z], punkt[midt])
            if avst <= bredde / 2 + 2 * (støy(*c) - 0.5):
                nytt[c] = z
    k.sone.update(nytt)
    k.kanal = set(nytt)
    _samle_landet(k, typer, til[0])
    return collections.Counter(k.sone.values())


def grav_kanaler(k, oppskrift, punkt, rnd):
    """«kanaler» i oppskriften: for hvert par av havområder graves det en kanal der det er kortest over land, så
    havene henger sammen og alle kan ha verft og båt ved det samme havet («Spredt» hadde fem adskilte hav, og da
    fikk bare noen av spillerne verft). Kanalen går utenom øyer, og helst utenom hjemområder og midten av andre
    områder, der byene står. Gir de nye størrelsene, eller None uten kanaler."""
    par = oppskrift.get("kanaler")
    if not par:
        return None
    typer = {z["id"]: z["type"] for z in oppskrift["soner"]}
    støy = stoy_fri(k.s, rnd, 6)
    r = KANALBREDDE // 2
    nær = [(dx, dy) for dx in range(-r - 1, r + 2) for dy in range(-r - 1, r + 2)]
    øyer = {c for c, z in k.sone.items() if typer[z] == "øy"}
    ved_øy = {(c[0] + dx, c[1] + dy) for c in øyer for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    sentre = [punkt[z] for z, t in typer.items() if t in ("spiller", "midt")]
    nytt = {}
    for a, b in par:
        def hav(c):
            return typer[k.sone[c]] == "hav"
        mål = set(max(_biter([c for c, z in k.sone.items() if z == b]), key=len, default=()))
        start = max(_biter([c for c, z in k.sone.items() if z == a]), key=len, default=())
        pris, forrige = {c: 0 for c in start}, {}
        ko = [(0, c) for c in sorted(start)]
        slutt = None
        while ko:
            p, c = heapq.heappop(ko)
            if p > pris[c]:
                continue
            if c in mål:
                slutt = c
                break
            for dx, dy in NABO4:
                n = (c[0] + dx, c[1] + dy)
                if n not in k.felt or n in ved_øy or k.kant_avstand(n) < 5:
                    continue
                ny = p + (0.1 if hav(n) else 1 + 2 * (typer[k.sone[n]] == "spiller")
                          + 10 * any(math.hypot(n[0] - q[0], n[1] - q[1]) < 12 for q in sentre))
                if ny < pris.get(n, 1e9):
                    pris[n], forrige[n] = ny, c
                    heapq.heappush(ko, (ny, n))
        if slutt is None:
            raise Umulig(f"fant ingen vei for kanalen mellom {a} og {b}")
        while slutt in forrige:
            for dx, dy in nær:
                n = (slutt[0] + dx, slutt[1] + dy)
                if n not in k.felt or n in øyer or math.hypot(dx, dy) > r + støy(*n):
                    continue
                if not hav(n):
                    nytt[n] = b
                elif max(abs(dx), abs(dy)) <= 1:
                    k.kanal.add(n)          # også et smalt sund på veien holdes åpent
            slutt = forrige[slutt]
        k.sone.update(nytt)
    k.kanal |= set(nytt)
    _samle_landet(k, typer, par[0][0])
    return collections.Counter(k.sone.values())


def _samle_landet(k, typer, hav):
    """Biter av et landområde som er skilt fra resten av området av en kanal, går til naboområdet, eller blir vann
    (området `hav`) hvis de ikke har noen nabo på land."""
    land = {z for z, t in typer.items() if t not in ("hav", "innsjø")}
    for _ in range(3):
        for z in sorted(land):
            for del_ in _biter([c for c, s in k.sone.items() if s == z])[1:]:
                naboer = collections.Counter(
                    k.sone[n] for c in del_ for dx, dy in NABO4 for n in [(c[0] + dx, c[1] + dy)]
                    if k.sone.get(n) in land and k.sone[n] != z)
                if naboer:
                    for c in del_:
                        k.sone[c] = naboer.most_common(1)[0][0]
                else:
                    for c in del_:
                        k.sone[c] = hav
                    k.kanal.update(del_)


def grav_ganger(k, oppskrift, punkt, rnd):
    """Forbindelser med «gang» under jorden: en smal gang gjennom det faste fjellet mellom de to områdene, så små
    huler kan henge sammen uten at hele nivået blir åpent (21. november 2026: undergrunnen var for stor, og
    datamaskinen gikk seg vill). Første halvdel av gangen hører til det første området, resten til det andre; der de
    møtes, blir det en passasje med vakt som ellers. Gir de nye størrelsene."""
    typer = {z["id"]: z["type"] for z in oppskrift["soner"]}
    støy = stoy_fri(k.s, rnd, 6)
    for f in oppskrift["forbindelser"]:
        if not f.get("gang"):
            continue
        a, b = f["mellom"]
        for c in k.felt:
            if typer[k.sone[c]] != "berg":
                continue
            avst, t = _til_linje(c, punkt[a], punkt[b])
            if avst <= f["gang"] / 2 + 2 * (støy(*c) - 0.5):
                k.sone[c] = a if t < 0.5 else b
    return collections.Counter(k.sone.values())


def bygg_broer(k, oppskrift, punkt, klosser, rnd):
    """En bro for hver forbindelse med «bro»: rett over vannet (langs x eller y), der vannet er smalest nær linja
    mellom de to områdene, og minst 18 ruter fra en annen bro. Vakta står på land ved enden av broa i det andre
    området. Gir {forbindelse-nummer: [vaktplassen]}, og k.broer = {nummer: {område: der veien fra byen skal gå}}."""
    typer = {z["id"]: z["type"] for z in oppskrift["soner"]}
    vann = {c for c, z in k.sone.items() if typer[z] in ("hav", "innsjø")}
    k.broer, passasjer, midter = {}, {}, []

    def land_i(z, celler):
        return all(k.sone.get(x) == z and x not in vann and x not in k.grense and k.kant_avstand(x) >= 4
                   for x in celler)
    # broene inn til området med vannring først: der er det trangest (to broer på hver kile av land); broene over
    # kanalene har hele kanalen å velge fra
    rundt = oppskrift.get("vannveier", {}).get("rundt")
    rekke = sorted((i for i, f in enumerate(oppskrift["forbindelser"]) if f.get("bro")),
                   key=lambda i: rundt not in oppskrift["forbindelser"][i]["mellom"])
    for i in rekke:
        f = oppskrift["forbindelser"][i]
        a, b = f["mellom"]
        kand = []
        for c, z in k.sone.items():
            if z != a or c in vann or c in k.grense:
                continue
            for d in NABO4:
                q, L = (c[0] + d[0], c[1] + d[1]), 0
                while q in vann and L <= BRO_LENGDE[1]:
                    L += 1
                    q = (q[0] + d[0], q[1] + d[1])
                if not BRO_LENGDE[0] <= L <= BRO_LENGDE[1] or k.sone.get(q) != b:
                    continue
                if not (land_i(a, [(c[0] - j * d[0], c[1] - j * d[1]) for j in range(4)])
                        and land_i(b, [(q[0] + j * d[0], q[1] + j * d[1]) for j in range(4)])):
                    continue
                spenn = [(c[0] + j * d[0], c[1] + j * d[1]) for j in range(1, L + 1)]
                mid = spenn[L // 2]
                if any(math.hypot(mid[0] - m[0], mid[1] - m[1]) < 14 for m in midter):
                    continue
                kand.append((L + 0.5 * _til_linje(mid, punkt[a], punkt[b])[0], rnd.random(), c, d, q, spenn))
        if not kand:
            raise Umulig(f"fant ingen plass til broa mellom {a} og {b}")
        _, _, c, d, q, spenn = min(kand)
        dd = (abs(d[0]), abs(d[1]))
        lav, høy = (c, q) if d == dd else (q, c)
        start, slutt, biter = BRO[dd]
        rampe1 = (lav[0] - dd[0], lav[1] - dd[1])
        for navn, x in [(start, rampe1), (slutt, høy)] + [(rnd.choice(biter), x) for x in spenn]:
            k.poster.append((navn, *x, objekter.flytt(klosser[navn]["post"], *x, 0)))
        ramper = [rampe1, lav, høy, (høy[0] + dd[0], høy[1] + dd[1])]
        pa, pb = (c[0] - 2 * d[0], c[1] - 2 * d[1]), (q[0] + 2 * d[0], q[1] + 2 * d[1])
        k.bro.update(spenn)
        k.reservert.update(ramper + spenn)
        k.passasje.update(ramper + spenn + [pa, pb])
        k.broer[i] = {a: pa, b: pb}
        passasjer[i] = [pb]
        midter.append(spenn[len(spenn) // 2])
    return passasjer


# ---------- 5. terreng ----------
# landskap et område kan ha («landskap» i oppskriften, eller fra riket det hører til): (hovedterreng, flekker).
# Hovedterrenget får to varianter (lys og mørk), som i spillets kart; flekkene ligger der bar jord ellers ville vært.
# Fjellene beholder hovedterrenget (spillets kart har egne fjell for snø, sand og vulkan).
LANDSKAP = {"gress": (GRESS, JORD), "snø": (SNØ, ULENDT), "sand": (SAND, ULENDT), "vulkansk": (VULKANSK, JORD),
            "magisk": (GRESS, MAGISKE_SLETTER),
            # golde landskap etter krigen (4. desember 2026: aske og grå fjell i midten)
            "ulendt": (ULENDT, VULKANSK), "aske": (VULKANSK, ULENDT), "jord": (JORD, ULENDT),
            # grønt land uten bare flekker (11. des. 2026)
            "grønt": (GRESS, GRESS)}


def velg_riker(oppskrift, rnd):
    """Oppskrifter med «riker»: rikene fordeles tilfeldig på områdene med «rike» (så mennesket ikke alltid får samme
    landskap), og hvert rike får én bytype fra lista si. Datamaskinens by og de nøytrale byene i riket får den typen
    (10. november 2026: byen skal passe til landskapet). Gir en kopi av oppskriften med «landskap» og «bytype»
    satt i områdene."""
    import copy
    oppskrift = copy.deepcopy(oppskrift)
    riker = oppskrift.get("riker")
    if not riker:
        return oppskrift
    rekkefølge = list(range(len(riker)))
    rnd.shuffle(rekkefølge)
    bytyper = [rnd.choice(sorted(r["bytyper"])) for r in riker]
    for z in oppskrift["soner"]:
        if "rike" in z:
            i = rekkefølge[z["rike"]]
            z["landskap"] = riker[i]["landskap"]
            if z["type"] == "spiller" and z.get("datamaskin") or z.get("nøytral_by"):
                z["bytype"] = bytyper[i]
    return oppskrift


def legg_terreng(k, oppskrift, byer_sentrum, rnd):
    typer = {z["id"]: z["type"] for z in oppskrift["soner"]}
    landskap = {z["id"]: LANDSKAP[z["landskap"]] for z in oppskrift["soner"] if z.get("landskap")}
    v1, v2, v3, v4 = (stoy_fri(k.s, rnd, r) for r in (13, 9, 5, 7))
    nær_passasje = {(c[0] + dx, c[1] + dy) for c in k.passasje for dx in range(-4, 5) for dy in range(-4, 5)}
    k.hav = {c for c, sone in k.sone.items() if typer[sone] == "hav"}
    k.strand = {(c[0] + dx, c[1] + dy) for c in k.hav for dx in range(-2, 3) for dy in range(-2, 3)} - k.hav
    # det store havet: små viker som er skilt fra resten, duger ikke for verft og båter (21. november 2026:
    # verftet hans lå i en lukket vik)
    k.storhav = _biter(k.hav)[0] if k.hav else set()
    for (x, y), sone in k.sone.items():
        naer_by = min(math.hypot(x - a, y - b) for a, b in byer_sentrum)
        if typer[sone] in ("innsjø", "hav"):
            k.terreng[(x, y)] = (VANN, 0)
            continue
        if sone in landskap:
            hoved, flekk = landskap[sone]
            if flekk == MAGISKE_SLETTER:      # spesialterreng rundt byen i midten, som en markering
                t = (flekk, 0) if naer_by < 9 or v4(x, y) > 0.7 else (hoved, 1 if v3(x, y) > 0.45 else 0)
            elif v4(x, y) > 0.74 and naer_by > 8 or typer[sone] == "midt" and v2(x, y) > 0.66:
                t = (flekk, 0)
            else:
                t = (hoved, 1 if v3(x, y) > 0.45 else 0)
        elif typer[sone] == "midt":
            t = (ULENDT, 0) if v2(x, y) > 0.62 else (JORD, 0)
        elif v4(x, y) > 0.74 and naer_by > 8:
            t = (JORD, 0)          # lysninger med bar jord
        else:
            t = (GRESS, 1 if v3(x, y) > 0.45 else 0)
        if v1(x, y) < 0.2 and naer_by > 12 and (x, y) not in nær_passasje and (x, y) not in k.grense:
            t = (VANN, 0)
        k.terreng[(x, y)] = (SAND, 0) if (x, y) in k.strand else t


# ---------- hjelpere til steg 9-10: vakter ved verdisaker, tomrom, stier og synlighet ----------
VERDISAKER = {"school", "random_shrine", "shrine", "tree_of_knowledge", "teacher", "random_teacher", "artifact",
              "sphinx", "magic_gem", "training_grounds", "sacred_grove"}


def vokt_verdisaker(k, pen, klosser, sone, sentrum, porter, midt=False, maks=4):
    """Sett et monster ved verdifulle ting som ikke har vakt (skoler, helligdommer, gjenstander ...),
    på stien inn til dem, i stedet for frie monstre tilfeldige steder. Gir antall."""
    ting = []
    for navn, x, y, _ in k.poster:
        kl = klosser.get(navn)
        if not kl or kl["type"] not in VERDISAKER or k.sone.get((x, y)) != sone:
            continue
        b, h = kl["fot"]["bredde"], kl["fot"]["hoyde"]
        if any(abs(m[0] - (x + b / 2)) <= 3 + b / 2 and abs(m[1] - (y + h / 2)) <= 3 + h / 2 for m in k.monsterruter):
            continue
        d = math.hypot(x - sentrum[0], y - sentrum[1])
        if midt or d >= 14:
            ting.append((-d, navn, x, y, b, h))
    ting.sort()
    antall = 0
    for minus_d, navn, x, y, b, h in ting[:maks]:
        d = -minus_d
        niva = 3 if midt else (1 if d < 20 else 2 if d < 30 else 3)
        # vakta står i eller rett foran inngangen, ikke ved siden av eller bak bygningen (27. oktober 2026)
        inngang = k.innganger.get((x, y), [])
        foran = pent.foran_inngang(k, k.ruter(klosser[navn], x, y))
        kand = [c for c in (foran if foran is not None else
                            [(x + dx, y + dy) for dx in range(-2, b + 2) for dy in range(-2, h + 2)
                             if not (0 <= dx < b and 0 <= dy < h)])
                if k.sone.get(c) == sone]
        if pen.sperr(f"Random creatures.RandomLv{niva}", sorted(kand), porter, min_avstand=3, tillat=inngang):
            antall += 1
    return antall


def funn_etter_avstand(regler, rnd, d, midt=False, store_igjen=None):
    """(vaktnivå, innhold) for et funn d ruter fra borgen: jo lenger ut, jo mer verdifullt (KARTREGLER.md, regel 12).
    Følger spillets kart: hauger og kister nær borgen, gjenstander 20-30 ruter ut, de beste lengst ute."""
    from innhold import KISTER, SJELDNE_HAUGER, SMÅ
    if midt or d >= 34:
        trinn = 3
    elif d >= 26:
        trinn = 2
    elif d >= 18:
        trinn = 1
    else:
        trinn = 0
    if trinn == 0:
        return 1, rnd.choice([regler.vel(SMÅ, 2), ["Resources.Campfire", "Resources.Treasure Chest"]])
    if trinn == 1:
        return 2, rnd.choice([[regler.gjenstand("Treasure")] + regler.vel(SMÅ),
                              regler.vel(KISTER) + regler.vel(SJELDNE_HAUGER)])
    if trinn == 2:
        if rnd.random() < 0.5:
            return rnd.choice([2, 3]), [regler.gjenstand("Minor")] + regler.vel(SJELDNE_HAUGER)
        return 2, [regler.gjenstand("Treasure"), "Resources.Mage's Chest"]
    # lengst ute: høyst én stor gjenstand per område (store_igjen), ellers en mindre gjenstand med edelstein og gull
    if store_igjen is not None and store_igjen[0] > 0 and rnd.random() < 0.6:
        store_igjen[0] -= 1
        return 3, [regler.gjenstand("Major")]
    return 3, rnd.choice([[regler.gjenstand("Minor"), "Resources.Gem", "Resources.Gold"],
                          regler.vel(KISTER, 2) + regler.vel(SJELDNE_HAUGER)])


def fyll_tomrom(pl, regler, rnd, sone, sentrum, grense, midt=False, maks=8):
    """Finn de største tomme flekkene i området og legg et lite funn der. Gir antall."""
    from innhold import KISTER, SJELDNE_HAUGER, SMÅ
    k = pl.k
    land = {c for c, z in k.sone.items() if z == sone and k.er_land(*c) and c not in k.grense
            and c not in k.masse and c in pl.region}
    antall = 0
    store_igjen = [1]
    for _ in range(maks):
        avstand = {}
        ko = collections.deque()
        for navn, x, y, _ in k.poster:
            kl = pl.klosser.get(navn)
            if kl and kl["type"] == "decorative":
                continue
            avstand[(x, y)] = 0
            ko.append((x, y))
        while ko:
            c = ko.popleft()
            if avstand[c] > grense + 4:
                continue
            for dx, dy in pent.NABOER:
                n = (c[0] + dx, c[1] + dy)
                if n in k.felt and n not in avstand:
                    avstand[n] = avstand[c] + 1
                    ko.append(n)
        tom = [c for c in land if avstand.get(c, 99) > grense and c not in k.opptatt]
        if not tom:
            break
        c = max(tom, key=lambda q: (avstand.get(q, 99), rnd.random()))
        d = math.hypot(c[0] - sentrum[0], c[1] - sentrum[1])
        niva, innhold = funn_etter_avstand(regler, rnd, d, midt, store_igjen)
        if pl.skattested(niva, innhold, sone, c, 0, 4, mot=sentrum):
            antall += 1
        elif pl.sett(rnd.choice(SMÅ + ["Resources.Campfire"]) if niva == 1 else rnd.choice(KISTER), sone, c, 0, 3):
            antall += 1
        else:
            land.discard(c)
    return antall


def reparer_stier(k, pen, klosser, porter):
    """Gjør alt viktig og alle monstre nåbare fra hver borg (med den strenge regelen for skrå steg):
    der veien er stengt av pynt, fjernes pynten langs den korteste stien. Gir antall pyntobjekter fjernet."""
    pynt_på = {}
    for i, (navn, x, y, _) in enumerate(k.poster):
        kl = klosser.get(navn)
        if kl and kl["type"] == "decorative":
            for c in k.ruter(kl, x, y):
                pynt_på[c] = i
    fjernet = set()

    def ledig(c):
        return k.er_land(*c) and c not in k.grense and (c not in k.opptatt or c in k.monsterruter)

    def kan_ryddes(c):
        return ledig(c) or (c in pynt_på and k.er_land(*c) and c not in k.grense)

    def fjern(c):
        i = pynt_på.get(c)
        if i is None or i in fjernet:
            return
        fjernet.add(i)
        navn, x, y, _ = k.poster[i]
        for q in k.ruter(klosser[navn], x, y):
            k.opptatt.discard(q)
            pynt_på.pop(q, None)
    mål = list(k.viktige) + [(x, y, 1, 1) for x, y in k.monsterruter]
    for port in list(porter) * 2:
        with k.til_fots():
            naa = k.kan_naa(port, grense=False)
        mangler = [m for m in k.på_land(port, mål) if not k.mål(*m) & naa]
        for x, y, b, h in mangler:
            rundt = k.mål(x, y, b, h) - {(x + a, y + c) for a in range(b) for c in range(h)}
            _, forrige, slutt = pen.dijkstra(port, kan_ryddes, lambda c: 1 + (25 if c in pynt_på else 0), rundt)
            c = slutt
            while c:
                fjern(c)
                f = forrige[c]
                if f and f[0] != c[0] and f[1] != c[1] and not (ledig((c[0], f[1])) or ledig((f[0], c[1]))):
                    fjern((c[0], f[1]) if (c[0], f[1]) in pynt_på else (f[0], c[1]))
                k.reservert.add(c)
                c = f
    # monstre som fortsatt ikke kan angripes fra alle borgene, vokter ingenting man når: ta dem bort
    for port in porter:
        with k.til_fots():
            naa = k.kan_naa(port)
        for m in [m for m in k.på_land(port, k.monsterruter) if m not in naa]:
            i = next(i for i, (n, x, y, _) in enumerate(k.poster) if (x, y) == m and n.startswith("Random creatures."))
            fjernet.add(i)
            k.monsterruter.discard(m)
            k.opptatt.discard(m)
    k.poster[:] = [p for i, p in enumerate(k.poster) if i not in fjernet]
    return len(fjernet)


def oppdater_synlig(k, klosser, stiruter=()):
    """Ruter foran viktige ting, monstre og stier, der høy pynt (trær og fjell) ikke får stå (pent.foran). Foran
    stiene er det én rute (19. november 2026: stier skjult bak trær fikk lommer og gruver til å se stengt ut);
    der blir det steiner og busker i stedet, som stenger like mye, men ikke skjuler noe."""
    k.synlig = set()
    for navn, x, y, _ in k.poster:
        kl = klosser.get(navn)
        if kl and kl["type"] != "decorative":
            k.synlig |= pent.foran(x, y, kl["fot"]["bredde"], kl["fot"]["hoyde"])
    for x, y in stiruter:
        k.synlig |= pent.foran(x, y, 1, 1, dybde=1)


# ---------- felles hjelpere ----------
MONSTER = "Random creatures.RandomLv"     # + nivå 1-4


def senk_monster(k, klosser, i, trinn):
    """Gjør monsteret i k.poster[i] så mange nivåer svakere (minst nivå 1; negativt trinn gjør det sterkere, høyst
    nivå 4). Gir True hvis det ble endret."""
    navn, x, y, _ = k.poster[i]
    ny = f"{MONSTER}{min(4, max(1, int(navn[len(MONSTER):]) - trinn))}"
    if ny == navn:
        return False
    k.poster[i] = (ny, x, y, objekter.flytt(klosser[ny]["post"], x, y, 0))
    return True


def klosser_med_innganger(klosser):
    """Byggeklossene med inngangen til hver bygning, rettet etter spillets kart."""
    innganger = inngangssjekk.innganger_rettet()
    for navn, kl in list(klosser.items()):
        if navn in innganger:
            klosser[navn] = {**kl, "inngang": innganger[navn]}
        elif kl["type"] in ("creature_dwelling", "random_creature_dwelling"):
            # boliger går inn fra hjørnet nederst til høyre, som de kjente (Random Creature 2x3: [3, 3], de fleste
            # 2x2: [2, 2]); med hele ringen som inngang fikk et Siege Workshop inngangen stengt (9. des. 2026)
            klosser[navn] = {**kl, "inngang": [[kl["fot"]["bredde"], kl["fot"]["hoyde"]]]}
        elif kl["type"] not in PLUKKES:
            # inngangen er ukjent (eldre filformat): hele ringen rundt bygningen regnes som inngang,
            # så den må være land og holdes fri, og ingen side kan vende mot vann eller bak trær
            b, h = kl["fot"]["bredde"], kl["fot"]["hoyde"]
            ring = [[dx, dy] for dx in range(-1, b + 1) for dy in range(-1, h + 1)
                    if not (0 <= dx < b and 0 <= dy < h)]
            klosser[navn] = {**kl, "inngang": ring, "inngang_ukjent": True}
        if kl["type"] in ("creature_dwelling", "random_creature_dwelling"):
            # spillet velger selv hvilken bolig en tilfeldig bolig blir, og inngangen kan stå på flere sider
            # (9. des. 2026: inngangen til et djevelhus kunne ikke nås): hele ringen rundt holdes fri, og vakta står i hjørnet
            klosser[navn] = {**klosser[navn], "fri_ring": True}
            if kl["type"] == "random_creature_dwelling":
                klosser[navn]["inngang"] = [[kl["fot"]["bredde"], kl["fot"]["hoyde"]]]
    return klosser


def gangbar_for(k):
    """Ruter en helt kan gå på når en vei eller sti legges (ikke gjennom grensene, og ikke over havet)."""
    return lambda n: k.gangbar(n) and n not in k.grense and n not in k.hav


# ---------- 4. byer og helter ----------
def finn_byplasser(k, oppskrift, punkt):
    """(spillere, nøytrale): hver spiller i sitt startpunkt, nøytrale byer i midtområdene som skal ha en."""
    spillere, nøytrale = [], []
    for z in oppskrift["soner"]:
        if z["type"] in UTEN_INNHOLD or z["type"] == "øy":
            continue
        px, py = punkt[z["id"]]
        bx, by = int(round(px)) - 3, int(round(py)) - 3
        celler = [(bx + dx, by + dy) for dx in range(-2, 9) for dy in range(-2, 10)]
        if z.get("tom") and not z.get("nøytral_by"):   # et lite område uten by og innhold
            celler = [(bx + 3 + dx, by + 3 + dy) for dx in range(-2, 3) for dy in range(-2, 3)]
        if any(k.sone.get(c) != z["id"] or c in k.grense for c in celler):
            raise Umulig(f"borgen i {z['id']} får ikke plass")
        info = {"sone": z["id"], "by": (bx, by), "sentrum": (bx + 3, by + 3), "port": (bx + 3, by + 6)}
        if z["type"] == "spiller":
            spillere.append({**info, "farge": len(spillere), "datamaskin": bool(z.get("datamaskin")),
                             "bytype": z.get("bytype"), "uten_by": bool(z.get("uten_by"))})
        elif z.get("nøytral_by"):
            nøytrale.append({**info, "bytype": z.get("bytype"), "svak": z.get("garnison") == "svak",
                             "ingen": z.get("garnison") == "ingen"})
            if z.get("eier"):          # byen eies av en spiller fra start
                nøytrale[-1]["eier"] = z["eier"]
    farge = {sp["sone"]: sp["farge"] for sp in spillere}
    for nb in nøytrale:
        if "eier" in nb:
            nb["eier"] = farge[nb["eier"]]
    return spillere, nøytrale


def byhendelser(oppskrift, bytype=None):
    """Hjelp til datamaskinen: flere skapninger i boligene hver uke, i alle byer. Hendelsen virker bare mens en
    datamaskin eier byen, så nøytrale byer får ingenting før datamaskinen tar dem, og en by mennesket tar tilbake
    mister tillegget. Kjent bytype gir andelen av hver skapnings vekst; tilfeldige byer får snittet."""
    if "ekstra_vekst" not in oppskrift:
        return []
    ev = oppskrift["ekstra_vekst"]
    hvem = {"datamaskin": hendelser.DATAMASKIN, "alle": hendelser.BEGGE}[ev.get("for", "datamaskin")]
    return hendelser.vekst_hendelser(ev["andel"], hvem, ev.get("melding", ""), bytype)


def strandstart(k, sp):
    """Startrute på stranda for en spiller uten by: på land, 2-3 ruter fra det store havet, nærmest der byen ellers
    ville stått. Uten hav: byporten."""
    if not k.storhav:
        return sp["port"]
    nær_hav = {(c[0] + dx, c[1] + dy) for c in k.storhav for dx in range(-3, 4) for dy in range(-3, 4)}
    tett_på = {(c[0] + dx, c[1] + dy) for c in k.storhav for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    kand = [c for c in nær_hav - tett_på if k.sone.get(c) == sp["sone"] and k.er_land(*c) and k.gangbar(c)
            and c not in k.grense and c not in k.passasje and k.kant_avstand(c) >= 8
            and all((c[0] + dx, c[1] + dy) not in k.grense for dx in range(-3, 4) for dy in range(-3, 4))]
    if not kand:
        raise Umulig(f"{sp['sone']} har ingen strand å starte på")
    return min(kand, key=lambda c: (math.hypot(c[0] - sp["port"][0], c[1] - sp["port"][1]), c))


def sett_byer_og_helter(k, oppskrift, spillere, nøytrale, klosser, helt, fg, rnd):
    for sp in spillere:
        if sp.get("uten_by"):      # starter uten by: heltene står på stranda (26. november 2026: så man ser havet)
            sp["port"] = strandstart(k, sp)
            grunnlag.sett_helt(k, helt, sp["farge"], *sp["port"], luft=2)
            continue
        if sp["datamaskin"] or (getattr(k, "historiekart", False) and sp["bytype"]):
            # en spiller som bare kan være datamaskin får fast bytype (9. oktober 2026: unntak fra regel 6),
            # så ukeveksten kan følge skapningene i byen. I historiekart får også mennesket bytypen i oppskriften
            # (3. desember 2026: den ble en tilfeldig by)
            sp["bytype"] = sp["bytype"] or rnd.choice(sorted(grunnlag.BYTYPER))
            navn, post = grunnlag.nøytral_fast_by(klosser, sp["bytype"], eier=sp["farge"])
        else:
            navn, post = BY, grunnlag.spillerby(fg, sp["farge"])
        post = hendelser.legg_til_byhendelser(post, *byhendelser(oppskrift, sp["bytype"] if sp["datamaskin"] else None))
        grunnlag.sett_by(k, navn, klosser[navn], post, *sp["by"])
        grunnlag.sett_helt(k, helt, sp["farge"], *sp["port"], luft=2)
    for nb in nøytrale:
        # den nøytrale byen har en fast type og forsvarer seg selv med en sterk garnison fra samme retning
        # (forsterk byen i stedet for vakter utenfor, og en makt-by har makt-skapninger)
        # (en by i et rike har rikets type; en svak garnison er en by datamaskinen skal kunne ta tidlig)
        nb["type"] = nb.get("bytype") or rnd.choice(sorted(grunnlag.BYTYPER))
        if nb.get("ingen"):     # en forlatt by uten forsvar
            nb["garnison"] = []
        elif nb.get("svak"):      # én stabel på nivå 3 og to på nivå 2, med halvparten så mange skapninger
            nb["garnison"] = [(nr, max(1, antall // 2)) for nr, antall in grunnlag.sterk_garnison(
                rnd, grunnlag.BYTYPER[nb["type"]][1], nivå_4=0, nivå_3=1, nivå_2=2)]
        else:
            nb["garnison"] = grunnlag.sterk_garnison(rnd, grunnlag.BYTYPER[nb["type"]][1])
        navn, post = grunnlag.nøytral_fast_by(klosser, nb["type"], nb["garnison"], nb.get("eier", 6))
        post = hendelser.legg_til_byhendelser(post, *byhendelser(oppskrift, nb["type"]))
        grunnlag.sett_by(k, navn, klosser[navn], post, *nb["by"])


def eget_land(oppskrift, spillere):
    """{port: hjemområdet og områdene med passasje dit}: det en spiller skal nå til fots på et kart med hav."""
    naboer = collections.defaultdict(set)
    for f in oppskrift["forbindelser"]:
        naboer[f["mellom"][0]].add(f["mellom"][1])
        naboer[f["mellom"][1]].add(f["mellom"][0])
    land = {}
    for sp in spillere:
        sett, ko = {sp["sone"]}, [sp["sone"]]
        while ko:
            for n in naboer[ko.pop()] - sett:
                sett.add(n)
                ko.append(n)
        land[sp["port"]] = sett
    return land


def sett_båter(k, spillere, rnd):
    """En tom båt ved kysten av hvert hjemområde, nær borgen. Ruta på land ved båten skal helten kunne nå til fots."""
    post = grunnlag.tom_båt()
    for sp in spillere:
        if sp.get("uten_by"):
            skip_som_pynt(k, post, sp)
            continue
        with k.til_fots():
            naa = k.kan_naa(sp["port"], grense=False)
        kand = []
        for c in naa:
            if k.sone.get(c) != sp["sone"] or c in k.opptatt or k.kant_avstand(c) < 4:
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                b = (c[0] + dx, c[1] + dy)
                if b in k.storhav and k.kant_avstand(b) >= 4:
                    kand.append((math.hypot(c[0] - sp["sentrum"][0], c[1] - sp["sentrum"][1]), rnd.random(), c, b))
        if not kand:
            if not any(k.sone.get(c) == sp["sone"] and any((c[0] + dx, c[1] + dy) in k.storhav
                                                         for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
                       for c in k.felt):
                continue           # et hjemområde inne i landet får ingen båt
            raise Umulig(f"{sp['sone']} kommer ikke til havet")
        _, _, strand, båt = min(kand)
        grunnlag.sett_båt(k, post, *båt)
        k.viktige.append((*strand, 1, 1))
        k.reservert.add(strand)
        k.båter = getattr(k, "båter", []) + [båt]
        _fritt_farvann(k, båt)


def skip_som_pynt(k, post, sp, antall=2):
    """Skipene folket kom med (26. november 2026: to skip i havet like ved stranda, som pynt). De står minst tre
    ruter fra land, så ingen helt kan gå om bord; mennesket må bygge skip i verftet."""
    s = sp["port"]
    kand = sorted((math.hypot(c[0] - s[0], c[1] - s[1]), c) for c in k.storhav
                  if 4 <= math.hypot(c[0] - s[0], c[1] - s[1]) <= 10 and k.kant_avstand(c) >= 5
                  and c not in k.opptatt and c not in k.reservert
                  and all((c[0] + dx, c[1] + dy) in k.hav for dx in range(-3, 4) for dy in range(-3, 4)))
    satt = []
    for _, c in kand:
        if all(max(abs(c[0] - q[0]), abs(c[1] - q[1])) >= 3 for q in satt):
            grunnlag.sett_båt(k, post, *c)
            satt.append(c)
            if len(satt) == antall:
                break
    if len(satt) < antall:
        raise Umulig(f"fikk ikke plass til skipene ved stranda i {sp['sone']}")


def _fritt_farvann(k, c, r=7):
    """Hold havet rundt c fritt for pynt og funn (21. november 2026: verftet var stengt inne av steiner i
    vannet), og en led videre ut til åpent hav: rutene på korteste vei til vann som ligger minst 6 ruter fra land."""
    rundt = {(c[0] + dx, c[1] + dy) for dx in range(-r, r + 1) for dy in range(-r, r + 1) if math.hypot(dx, dy) <= r}
    k.reservert.update(q for q in rundt if q in k.hav)
    forrige, ko = {c: None}, collections.deque([c])
    while ko:
        q = ko.popleft()
        if all((q[0] + dx, q[1] + dy) in k.hav for dx in range(-6, 7) for dy in range(-6, 7)):
            while q:
                k.reservert.update((q[0] + dx, q[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                                   if (q[0] + dx, q[1] + dy) in k.hav)
                q = forrige[q]
            return
        for dx, dy in NABO4:
            n = (q[0] + dx, q[1] + dy)
            if n in k.hav and n not in forrige:
                forrige[n] = q
                ko.append(n)


def sjekk_havet(k):
    """Båtene skal komme fra hvert verft og hver båt ut til alle havene, under broene og forbi sjømonstrene (de kan
    man slåss med). Ellers lages kartet på nytt."""
    if not getattr(k, "kanal", None):
        return
    monstre = {(x, y) for navn, x, y, _ in k.poster if navn == "sjømonster"}
    fra = (getattr(k, "verftsjø", []) + getattr(k, "båter", []))
    if not fra:
        return
    # båtene står selv på ruta si (den er opptatt), så rutene vi sjekker fra, regnes som fri
    fritt = {c for c in k.hav if c not in k.opptatt or c in monstre} | set(fra)
    del_ = _biter(fritt)[0]          # det største sammenhengende havet
    stengt = [c for c in fra if c not in del_]
    if stengt:
        raise Umulig(f"verft eller båt ved {stengt} kommer ikke ut på havet")
    hav_soner = {k.sone[c] for c in k.hav}
    if {k.sone[c] for c in del_} != hav_soner:
        raise Umulig("havene henger ikke sammen for båtene")
    print(f"havet: alle {len(fra)} verft og båter kommer ut, og alle {len(hav_soner)} havene henger sammen")


def verft_passer(pl, navn, c, sone):
    """Kan verftet stå på c? Brygga skal stå i eller rett ved havet: den enden av verftet (VERFT) kan stå i vannet, og
    ruta utenfor er alltid hav. Resten står på land, og inngangen er på land i hjemområdet."""
    k, kl = pl.k, pl.klosser[navn]
    brygge, sjø = VERFT[navn]
    if not all((c[0] + dx, c[1] + dy) in k.storhav for dx, dy in sjø):
        return False
    for dx, dy in kl["fot"]["dekker"]:
        q = (c[0] + dx, c[1] + dy)
        if (q in k.opptatt or q in k.reservert or q in k.grense or k.kant_avstand(q) < pl.KANT
                or not (k.er_land(*q) or (dx == brygge and q in k.hav))):
            return False
    inngang = [(c[0] + dx, c[1] + dy) for dx, dy in kl["inngang"]]
    return all(k.er_land(*q) and q not in k.opptatt and q not in k.grense and k.sone.get(q) == sone
               and k.kant_avstand(q) >= pl.KANT for q in inngang)


def sett_verft(pl, spillere):
    """Et skipsverft ved kysten av hvert hjemområde, nærmest mulig borgen. Det står på stranda med brygga i eller rett
    ved havet, slik spillets kart har det (et verft lenger inne på land ser feil ut). Gir antall."""
    k = pl.k
    ved_kysten = {(c[0] + dx, c[1] + dy) for c in k.strand for dx in range(-4, 5) for dy in range(-4, 5)}
    antall = 0
    mangler = []
    kystsoner = {k.sone.get(c) for c in k.strand}
    spillere = [sp for sp in spillere if sp["sone"] in kystsoner]   # et hjemområde inne i landet får intet verft
    for sp in spillere:
        kand = sorted((math.hypot(c[0] - sp["sentrum"][0], c[1] - sp["sentrum"][1]), navn, c)
                      for navn in VERFT for c in ved_kysten if verft_passer(pl, navn, c, sp["sone"]))
        if sp.get("uten_by"):
            # verftet et stykke bortover stranda, så det ikke ses fra startstedet (26. november 2026)
            def lengde(c):
                return math.hypot(c[0] - sp["port"][0], c[1] - sp["port"][1])
            kand = sorted(kand, key=lambda t: (lengde(t[2]) < 18, lengde(t[2]) if lengde(t[2]) >= 18 else -lengde(t[2])))
        for _, navn, c in kand[:40]:
            kl = pl.klosser[navn]
            if pl._trygg(lambda: k.plasser(navn, kl, *c) or True):
                antall += 1
                celler = k.ruter(kl, *c) + k.innganger[c]
                for q in map(tuple, celler):       # hele verftet står på sand
                    if k.er_land(*q):
                        k.terreng[q] = (SAND, 0)
                        k.masse.pop(q, None)
                sjø = [(c[0] + dx, c[1] + dy) for dx, dy in VERFT[navn][1]]
                k.reservert.update(sjø)
                k.verftsjø = getattr(k, "verftsjø", []) + [sjø[0]]
                _fritt_farvann(k, sjø[0])
                break
        else:
            mangler.append(sp)
    if any(sp.get("uten_by") for sp in spillere) or getattr(k, "historiekart", False):
        # historiekart: verftet er bare et krav for mennesket; en datamaskin uten
        # plass klarer seg uten
        if any(not sp["datamaskin"] for sp in mangler):
            raise Umulig("mennesket fikk ikke skipsverft")
        return antall
    if antall < len(spillere):
        raise Umulig(f"bare {antall} av {len(spillere)} skipsverft fikk plass ved havet")
    return antall


def sett_portaler(pl, oppskrift, by_i, punkt, størrelser):
    """Et portalpar for hvert områdepar i oppskriften, med hver sin farge."""
    for i, par in enumerate(oppskrift.get("portaler", [])):
        for z in par:
            se = by_i[z]["sentrum"] if z in by_i else tuple(int(v) for v in punkt[z])
            if not pl.sett(f"{PORTAL}{i + 1}", z, se, 7, max(12, math.sqrt(størrelser[z] / math.pi))):
                raise Umulig(f"fant ingen plass til portalen i {z}")


def fyll_øyer(pl, regler, oppskrift, punkt, størrelser):
    """Hver øy har en voktet gjenstand og litt skatt: noe å seile etter. Gir antall ting."""
    from innhold import KISTER, SJELDNE_HAUGER
    antall = 0
    for z in oppskrift["soner"]:
        if z["type"] == "øy":
            se = tuple(int(v) for v in punkt[z["id"]])
            b = math.sqrt(størrelser[z["id"]] / math.pi) + 3
            antall += bool(pl.sett(regler.gjenstand("Minor"), z["id"], se, 0, b, niva=3))
            for navn in regler.vel(KISTER) + regler.vel(SJELDNE_HAUGER):
                antall += bool(pl.sett(navn, z["id"], se, 0, b))
    return antall


def fyll_hav(k, klosser, rnd, borger):
    """Funn på havet: vrakgods og kister overalt, og jo lenger fra borgene, desto mer verdifullt (KARTREGLER.md, regel
    12). Ingenting står inntil land eller tett ved noe annet, så båtene alltid kommer fram. Sjømonstre vokter de
    verdifulle funnene. Gir {navn: antall}."""
    from innhold import HAV_MONSTRE, HAVET
    antall = collections.Counter()
    ruter = sorted(k.hav)
    rnd.shuffle(ruter)
    fra_borg = {c: min(math.hypot(c[0] - b[0], c[1] - b[1]) for b in borger) for c in ruter}
    verdifulle = []

    def fri(kl, x, y):
        celler = k.ramme(kl, x, y, 3) + [(x + dx, y + dy) for dx, dy in kl.get("inngang") or []]
        return (all(c in k.hav and c not in k.opptatt and c not in k.reservert for c in celler)
                and all(k.kant_avstand(c) >= 4 for c in k.ruter(kl, x, y)))
    for navn, per_hundre, minst in HAVET:
        if navn not in klosser:
            continue
        kl = klosser[navn]
        igjen = round(per_hundre * len(ruter) / 100)
        for c in ruter:
            if not igjen:
                break
            if fra_borg[c] >= minst and fri(kl, *c):
                k.plasser(navn, kl, *c)
                igjen -= 1
                antall[navn] += 1
                if minst >= 40:
                    verdifulle.append(c)
    poster = grunnlag.sjømonstre()
    rnd.shuffle(verdifulle)
    for x, y in verdifulle[:round(HAV_MONSTRE * len(ruter) / 100)]:
        for c in sorted(((x + dx, y + dy) for dx in (-3, 3, 0) for dy in (-3, 3, 0) if dx or dy), key=lambda q: rnd.random()):
            if c in k.hav and c not in k.opptatt and c not in k.reservert and k.kant_avstand(c) >= 4:
                k.poster.append(("sjømonster", *c, objekter.flytt(rnd.choice(poster), *c, 0)))
                k.opptatt.add(c)
                antall["sjømonster"] += 1
                break
    return antall


# ---------- 6. er noen stengt inne? ----------
def sjekk_ingen_stengt_inne(k, soner, størrelser, porter):
    region = k.kan_naa(porter[0], grense=False)
    if any(not any((p[0] + dx, p[1] + dy) in region for dx in (-1, 0, 1) for dy in (-1, 0, 1)) for p in porter):
        raise Umulig("en spiller er stengt inne")
    for z in soner:
        if soner[z]["type"] in UTEN_INNHOLD:
            continue
        if sum(1 for c, sz in k.sone.items() if sz == z and c in region) < 0.5 * størrelser[z]:
            raise Umulig(f"området {z} kan ikke nås")


# ---------- 7. fjell og skog ----------
def fjell_og_skog(k, pen, rnd, byer, porter, oppskrift=None):
    """Fjell og skog i store masser, tettest langs grensene, men ikke tett ved byene og passasjene. Fjellene står på
    ulendt mark, bortsett fra i områder med snø, sand eller vulkan: der beholder de terrenget (og får fjellene som
    hører til det)."""
    åpent = [b["sentrum"] for b in byer] + porter
    nær_passasje = {(q[0] + dx, q[1] + dy) for q in k.passasje for dx in range(-4, 5) for dy in range(-4, 5)}
    kandidater = [q for q in k.felt if k.er_land(*q) and q not in nær_passasje and q not in k.strand
                  and min(math.hypot(q[0] - a, q[1] - b) for a, b in åpent) > 7]
    egne = {z["id"] for z in (oppskrift or {}).get("soner", []) if z.get("landskap") in ("snø", "sand", "vulkansk")}
    før = {c: t for c, t in k.terreng.items() if k.sone.get(c) in egne}
    grunnlag.fjell_og_skog(k, pen, rnd, kandidater, {g: pent.FJELL for g in k.grense})
    k.terreng.update(før)


# ---------- 8. vakter i passasjene og veier ----------
def vakter_og_veier(k, oppskrift, passasjer, klosser, pl, pen, by_i):
    """Et monster i hver passasje, og veier fra byene til passasjene. Gir {område: [passasjene inn til det]}."""
    gangbar = gangbar_for(k)
    grenser = collections.defaultdict(list)
    broer = getattr(k, "broer", {})
    for i, f in enumerate(oppskrift["forbindelser"]):
        mon = f"{MONSTER}{f.get('vakt', 3)}"
        for p in passasjer[i]:
            if f.get("vakt", 3) and p not in k.opptatt and k.er_land(*p):    # vakt 0: ingen vakt (gjerdet i kart 4)
                k.plasser(mon, klosser[mon], *p, viktig=False)
                pl.teller["monstre"] += 1
            for z in f["mellom"]:
                grenser[z].append(broer[i][z] if i in broer else p)
    k.reservert.update(k.passasje)
    for i, f in enumerate(oppskrift["forbindelser"]):
        for p0 in passasjer[i]:
            for z in f["mellom"]:
                p = broer[i][z] if i in broer else p0     # over en bro: veien går til broenden på hver side
                if z in by_i:
                    b = by_i[z]
                    if "farge" in b:
                        pen.vei(b["port"], [p], gangbar)
                    else:
                        ved = [q for q in k.ramme(klosser[BY], *b["by"], 1) if q not in k.opptatt and k.er_land(*q)]
                        pen.vei(p, ved, gangbar)
    # «veier_i_midten» (9. des. 2026: det var bare én vei over et kart; veiene skal vise flere
    # ruter, også over ingenmannsland): i områder uten by binder en vei passasjene sammen
    if oppskrift.get("veier_i_midten"):
        inn = collections.defaultdict(list)
        for i, f in enumerate(oppskrift["forbindelser"]):
            for p0 in passasjer[i][:1]:
                for z in f["mellom"]:
                    inn[z].append(broer[i][z] if i in broer else p0)
        for z, ps in inn.items():
            if z not in by_i and len(ps) > 1:
                for p in ps[1:]:
                    pen.vei(ps[0], [p], gangbar)
    return grenser


# ---------- 9. innhold etter områdetype ----------
def kutt_bygninger(pl, regler):
    """Ta bort bygninger til det står høyst så mange som «kutt» i oppskriften sier (10. des. 2026: for mye fyll på
    et kart). De som står tettest på en annen bygning, går først, så det blir luft der det er trangt. Lik og
    annet småtteri byttes i ressurshauger, så ingen vakt står igjen uten noe å vokte. Gir antall."""
    k, klosser = pl.k, pl.klosser
    antall = 0
    for r in regler:
        while True:
            hus = [(x, y) for n, x, y, _ in k.poster if n in klosser and klosser[n]["type"] not in ("decorative", "random_monster")]
            treff = [i for i, (n, *_) in enumerate(k.poster) if any(n.startswith(h) for h in r["hva"])]
            if len(treff) <= r["høyst"]:
                break
            def nærmest(i):
                _, x, y, _ = k.poster[i]
                return min((math.hypot(x - a, y - b) for a, b in hus if (a, b) != (x, y)), default=99)
            i = min(treff, key=nærmest)
            navn, x, y, _ = k.poster[i]
            kl = klosser[navn]
            antall += 1
            if kl["type"] == "corpse":
                ny = "Resources.Random Resource"
                k.poster[i] = (ny, x, y, objekter.flytt(klosser[ny]["post"], x, y, 0))
                continue
            del k.poster[i]
            k.opptatt.difference_update(k.ruter(kl, x, y))
            k.innganger.pop((x, y), None)
            k.viktige[:] = [v for v in k.viktige if v[:2] != (x, y)]
    return antall


def fyll_områder(pl, regler, rnd, oppskrift, spillere, by_i, punkt, størrelser, grenser):
    """Hjemområder og midtområder fylles etter typen, og tomme flekker får små funn. Gir (midter, antall funn)."""
    # i en tredel av hjemområdene byttes biblioteket ut med et magialter (12. oktober 2026: et bibliotek
    # trekker bare noen få magiferdigheter, så flere av dem hadde ingenting å lære helten)
    uten_bibliotek = {sp["sone"] for sp in rnd.sample(spillere, max(1, round(len(spillere) / 3)))}
    if oppskrift.get("uten_innhold"):       # prøvekart: bare byer, helter og historien (8. des. 2026)
        return [], 0
    if pl.k.hav and not oppskrift.get("tomt_hav"):
        print("skipsverft:", sett_verft(pl, spillere), "av", len(spillere))
        sett_portaler(pl, oppskrift, by_i, punkt, størrelser)
    _FYLLES[0] = True
    ingen = [h for r in oppskrift.get("kutt", []) if r["høyst"] == 0 for h in r["hva"]]
    pl.klosser = {n: v for n, v in pl.klosser.items() if not any(n.startswith(h) for h in ingen)}
    for sp in spillere:
        skala = min(1.6, max(0.7, math.sqrt(størrelser[sp["sone"]] / math.pi) / HJEM_RADIUS))
        nær = None
        if sp.get("uten_by"):     # tre, malm og løse hauger rundt den nærmeste nøytrale byen, ikke på stranda
            nb = min((b for b in by_i.values() if "farge" not in b),
                     key=lambda b: math.hypot(b["sentrum"][0] - sp["port"][0], b["sentrum"][1] - sp["port"][1]))
            nær = (nb["sone"], nb["sentrum"])
        soneinnhold.spillerområde(pl, regler, rnd, sp["sone"], sp["sentrum"], sp["farge"], grenser[sp["sone"]], skala,
                                  bibliotek=sp["sone"] not in uten_bibliotek, nær=nær)
    # en by til i et eget område fylles som et hjemområde
    for z in oppskrift["soner"]:
        if z.get("hjemland"):
            b = by_i[z["id"]]
            skala = min(1.6, max(0.7, math.sqrt(størrelser[z["id"]] / math.pi) / HJEM_RADIUS))
            soneinnhold.spillerområde(pl, regler, rnd, z["id"], b["sentrum"], b["eier"], grenser[z["id"]], skala)
    midter = []
    for z in oppskrift["soner"]:
        if z["type"] == "midt" and not z.get("tom"):     # «tom» (7. des. 2026: bare det historien setter der)
            se = by_i[z["id"]]["sentrum"] if z["id"] in by_i else tuple(int(v) for v in punkt[z["id"]])
            radius = math.sqrt(størrelser[z["id"]] / math.pi)
            midter.append((z["id"], se))
            soneinnhold.midtområde(pl, regler, z["id"], se, radius, runder=oppskrift.get("midt_runder") or max(1, round(størrelser[z["id"]] / 2500)))
    # ekstra gruver i områder med «gruver» (7. des. 2026: for få gruver til så mange byer,
    # og et midtområde med by fikk ingen gruver i det hele tatt)
    for z in oppskrift["soner"]:
        if z.get("gruver"):
            sp = next((s for s in spillere if s["sone"] == z["id"]), None)
            se = sp["sentrum"] if sp else (by_i[z["id"]]["sentrum"] if z["id"] in by_i
                                           else tuple(int(v) for v in punkt[z["id"]]))
            b = max(10, min(26, math.sqrt(størrelser[z["id"]] / math.pi) - 2))
            import analyse
            har = {analyse.ressurs_av(n) for n, x, y, _ in pl.k.poster
                   if z.get("hjemland") and pl.k.sone.get((x, y)) == z["id"] and pl.klosser.get(n, {}).get("type") == "mine"}
            for r in z["gruver"]:
                if r in har:
                    continue
                niva = 1 if r in ("tre", "malm") else 2
                pl.sett(regler.velg(regler.gruver[r]), z["id"], se, 6 if niva == 1 else 9, b, niva=niva)
    if oppskrift.get("kutt"):
        print("bygninger tatt bort (kutt):", kutt_bygninger(pl, oppskrift["kutt"]))
    # tomme områder får små funn (en vakt med litt skatt, eller en løs haug)
    fylt = 0
    for sp in spillere:
        fylt += fyll_tomrom(pl, regler, rnd, sp["sone"], sp["sentrum"], 8, maks=14)
    for z, se in midter:
        fylt += fyll_tomrom(pl, regler, rnd, z, se, 8, midt=True, maks=12)
    for z in oppskrift["soner"]:     # en by i et «tomt» område: småfunn som hjemme
        if z.get("tom") and z["id"] in by_i:
            fylt += fyll_tomrom(pl, regler, rnd, z["id"], by_i[z["id"]]["sentrum"], 8, maks=14)
    if pl.k.hav and not oppskrift.get("tomt_hav"):
        print("ting på øyene:", fyll_øyer(pl, regler, oppskrift, punkt, størrelser))
        print("havet:", dict(fyll_hav(pl.k, pl.klosser, rnd, pl.borger)))
    return midter, fylt


# ---------- 10. stier og pynt ----------
def stier_og_pynt(k, pen, pl, klosser, spillere, midter, porter):
    """Stier (også til monstrene, så de kan angripes), vakter ved verdisaker, pynt, og rydding av pynt som stenger.
    Gir tallene til oppsummeringen."""
    gangbar = gangbar_for(k)

    def monstermål():
        return [(x, y, 1, 1) for x, y in k.monsterruter]
    steg("stier: stier til monstrene")
    pen.stier(porter[0], gangbar, monstermål())
    steg("stier: vakter ved verdisaker")
    voktet = sum(vokt_verdisaker(k, pen, klosser, sp["sone"], sp["sentrum"], porter) for sp in spillere)
    voktet += sum(vokt_verdisaker(k, pen, klosser, z, se, porter, midt=True, maks=10) for z, se in midter)
    steg("stier: stier fra hver spiller")
    mangler = sum(pen.stier(p, gangbar, monstermål()) for p in porter)
    oppdater_synlig(k, klosser, pen.stiruter)
    steg("stier: fjell- og skogmasser")
    pen.fyll_masser()
    steg("stier: tette grensene")
    pen.tett(k.grense)
    steg("stier: reparere stier")
    ryddet = reparer_stier(k, pen, klosser, porter)
    steg("stier: flytte vakter")
    flyttet = pen.flytt_vakter(pl.vakter, sjekk=lambda: k.alt_naas(porter[:1]))
    steg("stier: stier på nytt")
    mangler = sum(pen.stier(p, gangbar, monstermål()) for p in porter)
    oppdater_synlig(k, klosser, pen.stiruter)
    steg("stier: strø pynt")
    pen.stro()
    steg("stier: pynt i vannet")
    pen.vannpynt()
    steg("stier: reparere stier igjen")
    ryddet += reparer_stier(k, pen, klosser, porter)
    steg("stier: rydde veikanten")
    veikant = rydd_veikanten(k, pen, klosser)
    k.veier = pen.veibiter()
    return {"voktet": voktet, "mangler": mangler, "ryddet": ryddet, "flyttet": flyttet, "veikant": veikant}


def rydd_veikanten(k, pen, klosser):
    """Ingen pynt på ruta ved siden av veien (19. november 2026: i «Tette kart» var noen av veiene fra
    hjemlandet og ut stengt av trær og andre ting). Veien er én rute bred, men spillet tegner den også på rutene
    rundt, så et tre der står midt i veien. I grensa tas pynten bare bort nær en passasje, ellers kunne det bli et
    nytt hull mellom to områder; vakta i passasjen vokter fortsatt hele bredden (VAKTRADIUS 2). Gir antall fjernet."""
    kant = {(c[0] + dx, c[1] + dy) for c in pen.veilinje for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    nær_passasje = {(c[0] + dx, c[1] + dy) for c in k.passasje for dx in range(-3, 4) for dy in range(-3, 4)}
    fjern = set()
    for i, (navn, x, y, _) in enumerate(k.poster):
        kl = klosser.get(navn)
        if not kl or kl["type"] != "decorative":
            continue
        celler = k.ruter(kl, x, y)
        if any(c in kant for c in celler) and all(c not in k.grense or c in nær_passasje for c in celler):
            fjern.add(i)
            k.opptatt.difference_update(celler)
    k.poster[:] = [p for i, p in enumerate(k.poster) if i not in fjern]
    return len(fjern)


# ---------- 11. hjelp til datamaskinen ----------
def hjelp_til_datamaskinen(k, oppskrift, spillere, passasjer, klosser):
    """Svakere vakter i datamaskinens hjemområder (10. oktober 2026: datamaskinen ble sittende ved borgen,
    ryddet ikke hjemområdet og gikk ikke inn i midten), og i passasjene derfra. Med "også_passasjer": false er bare
    vaktene inne i hjemområdet svakere (10. oktober 2026: inngangen til midten skal ha full styrke).
    Gir antall monstre som ble svakere."""
    hjelp = oppskrift.get("datamaskin_hjelp", {})
    if not hjelp.get("vakter_ned"):
        return 0
    hjem = {sp["sone"] for sp in spillere if sp["datamaskin"]} | {z["id"] for z in oppskrift["soner"] if z.get("hjemland")}
    ut_fra = {p for i, f in enumerate(oppskrift["forbindelser"]) if set(f["mellom"]) & hjem for p in passasjer[i]}
    if hjelp.get("også_passasjer", True):
        svak = lambda x, y: k.sone.get((x, y)) in hjem or (x, y) in ut_fra
    else:   # vakter i og like ved passasjen beholder full styrke
        svak = lambda x, y: (k.sone.get((x, y)) in hjem
                             and all(math.hypot(x - px, y - py) > 4 for px, py in ut_fra))
    svakere = 0
    for i, (navn, x, y, _) in enumerate(k.poster):
        if navn.startswith(MONSTER) and svak(x, y):
            svakere += senk_monster(k, klosser, i, hjelp["vakter_ned"])
    return svakere


def svakere_vakter_i_områder(k, oppskrift, soner, passasjer, klosser):
    """Områder med "vakter_ned" (12. oktober 2026: monstrene i midten var for sterke, og datamaskinen ble
    sittende hjemme). Vaktene ved inngangene fra hjemområdene beholder full styrke, og med "behold_nivå_4" beholdes
    også nivå 4-monstrene (noen nivå 4 skal det være i midten). Gir antall monstre som ble svakere."""
    inn_fra_hjem = {p for i, f in enumerate(oppskrift["forbindelser"])
                    if any(soner[z]["type"] == "spiller" for z in f["mellom"]) for p in passasjer[i]}
    svakere = 0
    for i, (navn, x, y, _) in enumerate(k.poster):
        z = soner.get(k.sone.get((x, y)), {})
        # «høyeste_vakt» (7. des. 2026: nivå 4 var for sterkt, nivå 3 holder)
        if navn.startswith(MONSTER) and z.get("høyeste_vakt") and _nivå(navn) > z["høyeste_vakt"]:
            svakere += senk_monster(k, klosser, i, _nivå(navn) - z["høyeste_vakt"])
            continue
        ned = z.get("vakter_ned", 0)
        if z.get("behold_nivå_4") and navn == f"{MONSTER}4":
            continue
        if (ned and navn.startswith(MONSTER)
                and all(math.hypot(x - px, y - py) > 4 for px, py in inn_fra_hjem)):
            svakere += senk_monster(k, klosser, i, ned)
    return svakere


def sterkere_vakter_i_områder(k, soner, klosser, rnd):
    """Områder med "vakter_opp": så stor del av monstrene blir ett nivå sterkere (6. november 2026: under jorden
    skal det være litt farligere). Med "vakter_opp_bare": [1] løftes bare monstrene på de nivåene (4. des. 2026:
    på askeslettene skal bare nivå 1 bli nivå 2). Gir antall."""
    sterkere = 0
    for i, (navn, x, y, _) in enumerate(k.poster):
        z = soner.get(k.sone.get((x, y)), {})
        andel = z.get("vakter_opp", 0)
        if andel and navn.startswith(MONSTER) and "vakter_opp_bare" in z and _nivå(navn) not in z["vakter_opp_bare"]:
            continue
        if andel and navn.startswith(MONSTER) and (x, y) in k.passasje:
            continue        # vakta i passasjen beholder nivået fra oppskriften (9. des. 2026: en by var for tung å nå)
        if andel and navn.startswith(MONSTER) and rnd.random() < andel:
            sterkere += senk_monster(k, klosser, i, -1)
    return sterkere


# ---------- 11b. vaktsoner: ekstra vei inn, og vakter som blir sterkere utover ----------
# Et monster vokter også rutene rundt seg (manualen: «guard radius»; med standardinnstillingen går det mot den som
# kommer nær). Står det i et trangt sted, stenger det alt bak seg, selv om det er plass til å gå forbi på rutene ved
# siden av (10. november 2026: «del 2» av hjemlandet nås bare forbi ett nivå 3-monster, og bak det sto mange
# monstre på nivå 1 og 2). Rutene innen VAKTRADIUS fra et monster regnes som voktet av det.
VAKTRADIUS = 2
STOR_DEL = 150          # så mange ruter skal en del av hjemlandet ha før den får en ekstra vei inn
STOR_DEL_ÅPEN = 12      # det samme i datamaskinens hjemland med «åpent_hjemland» (Wrangling the AI: datamaskinen
                        # ser ikke ting bak en vakt, så den skal bare møte vakter som står ved selve tingen)


def _nivå(navn):
    return int(navn[len(MONSTER):])


def _vaktsoner(k):
    """{rute: [indeksen i k.poster til monstrene som vokter den]}."""
    vokter = collections.defaultdict(list)
    for i, (navn, x, y, _) in enumerate(k.poster):
        if navn.startswith(MONSTER):
            for dx in range(-VAKTRADIUS, VAKTRADIUS + 1):
                for dy in range(-VAKTRADIUS, VAKTRADIUS + 1):
                    vokter[(x + dx, y + dy)].append(i)
    return vokter


def _krav(k, port, vokter, endret=None):
    """{rute: det sterkeste monsteret man må slå for å komme dit fra porten, til fots}. endret: {monster: nivå} for
    å regne som om noen monstre hadde et annet nivå."""
    endret = endret or {}
    nivå = {i: endret.get(i, _nivå(k.poster[i][0])) for ms in vokter.values() for i in ms}
    with k.til_fots():
        går = k.gangbar
        krav = {port: 0}
        ko = [(0, port)]
        while ko:
            v, c = heapq.heappop(ko)
            if v > krav[c]:
                continue
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    n = (c[0] + dx, c[1] + dy)
                    if n == c or not går(n) or not k.steg_ok(c, n, går):
                        continue
                    nv = max([v] + [nivå[i] for i in vokter.get(n, ())])
                    if nv < krav.get(n, 99):
                        krav[n] = nv
                        heapq.heappush(ko, (nv, n))
    return krav


def _før(k, i, krav, vokter):
    """Det sterkeste monsteret man må slå for å komme fram til vaktsonen til monster i (uten å regne i selv)."""
    _, x, y, _ = k.poster[i]
    r = VAKTRADIUS + 1
    kant = [(x + dx, y + dy) for dx in range(-r, r + 1) for dy in range(-r, r + 1) if max(abs(dx), abs(dy)) == r]
    return min((krav[q] for q in kant if q in krav and i not in vokter.get(q, ())), default=None)


def ekstra_vei_inn(k, klosser, spillere, åpent_hjemland=False):
    """En stor del av hjemlandet som bare nås forbi monstre, får en ekstra vei inn utenom vaktsonene: pynten
    (trær og steiner) på den korteste strekningen tas bort. Lommer med skatter (under STOR_DEL ruter) får ikke ny
    vei, så vakta der vokter fortsatt. Med åpent_hjemland får også små deler (fra STOR_DEL_ÅPEN ruter) av
    datamaskinens hjemland en vei inn. Gir antall pyntobjekter fjernet."""
    fjernet_i = set()
    for sp in spillere:         # ingen monstre som vokter porten til borgen: da må man slåss straks man går ut
        px, py = sp["port"]
        for i, (navn, x, y, _) in enumerate(k.poster):
            if navn.startswith(MONSTER) and max(abs(x - px), abs(y - py)) <= VAKTRADIUS + 1:
                fjernet_i.add(i)
                k.monsterruter.discard((x, y))
                k.opptatt.discard((x, y))
    k.poster[:] = [p for i, p in enumerate(k.poster) if i not in fjernet_i]
    fjernet_i = set()
    for sp in spillere:
        z = sp["sone"]
        for _ in range(12 if åpent_hjemland and sp["datamaskin"] else 4):
            vokter = _vaktsoner(k)
            krav = _krav(k, sp["port"], vokter)
            fri = {c for c, v in krav.items() if v == 0}
            # delene av hjemlandet bak monstrene: ruter utenfor vaktsonene, delt i sammenhengende deler
            bak = {c for c, v in krav.items() if v > 0 and k.sone.get(c) == z and c not in vokter
                   and c not in k.opptatt}
            del_av, deler = {}, []
            for c in bak:
                if c in del_av:
                    continue
                del_av[c] = len(deler)
                ko, d = [c], [c]
                while ko:
                    a = ko.pop()
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        n = (a[0] + dx, a[1] + dy)
                        if n in bak and n not in del_av:
                            del_av[n] = len(deler)
                            ko.append(n)
                            d.append(n)
                deler.append(d)
            grense = STOR_DEL_ÅPEN if åpent_hjemland and sp["datamaskin"] else STOR_DEL
            store = {j for j, d in enumerate(deler) if len(d) >= grense}
            if not store:
                break
            små = {c for j, d in enumerate(deler) if j not in store for c in d}
            pynt_på = {}
            for i, (navn, x, y, _) in enumerate(k.poster):
                kl = klosser.get(navn)
                if i not in fjernet_i and kl and kl["type"] == "decorative" and not navn.startswith("mountains."):
                    for c in k.ruter(kl, x, y):
                        pynt_på[c] = i

            def kan(c):     # pynt som kan tas bort: ikke i grensa, ikke i en vaktsone og ikke inntil en skattelomme
                return (c in pynt_på and k.sone.get(c) == z and c not in k.grense and c not in vokter
                        and k.er_land(*c)
                        and not any((c[0] + dx, c[1] + dy) in små for dx in (-1, 0, 1) for dy in (-1, 0, 1)))
            mål = {c for j in store for c in deler[j]}
            # 0-1-søk fra den frie delen: fri rute koster 0, pynt som kan tas bort koster 1 (bare rette steg)
            avstand = {c: 0 for c in fri if k.sone.get(c) == z and c not in vokter}
            forrige = dict.fromkeys(avstand)
            ko = collections.deque(avstand)
            slutt = None
            while ko:
                c = ko.popleft()
                if c in mål:
                    slutt = c
                    break
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    n = (c[0] + dx, c[1] + dy)
                    if n in mål or (n in fri and n not in vokter and n not in k.opptatt):
                        kost = 0
                    elif kan(n):
                        kost = 1
                    else:
                        continue
                    if avstand[c] + kost < avstand.get(n, 99):
                        avstand[n] = avstand[c] + kost
                        forrige[n] = c
                        (ko.appendleft if kost == 0 else ko.append)(n)
            if slutt is None or avstand[slutt] > 10:
                break
            c = slutt
            while c is not None:
                i = pynt_på.get(c)
                if i is not None and i not in fjernet_i:
                    fjernet_i.add(i)
                    navn, x, y, _ = k.poster[i]
                    k.opptatt.difference_update(k.ruter(klosser[navn], x, y))
                k.reservert.add(c)
                c = forrige[c]
    k.poster[:] = [p for i, p in enumerate(k.poster) if i not in fjernet_i]
    return len(fjernet_i)


def vakter_i_rekkefølge(k, klosser, spillere):
    """Monstrene blir sterkere utover, også bak en vakt (10. november 2026: det er rart når nivå 3 eller 4
    vokter et område med mange monstre på nivå 1 og 2). For hvert monster som stenger veien videre: står de fleste
    monstrene bak det på et lavere nivå, senkes vakta til det nivået (men ikke lavere enn det man har måttet slå for å
    komme dit), og monstrene bak som er svakere enn vakta, heves til vaktas nivå. Gir (senket, hevet)."""
    senket = hevet = 0
    for sp in spillere:
        land = k.eget_land.get(sp["port"]) or {sp["sone"]}
        sjekket = set()
        for _ in range(60):
            vokter = _vaktsoner(k)
            krav = _krav(k, sp["port"], vokter)
            mine = [i for i, (navn, x, y, _) in enumerate(k.poster)
                    if navn.startswith(MONSTER) and k.sone.get((x, y)) in land]
            før = {i: _før(k, i, krav, vokter) for i in mine}
            endret = False
            for g in sorted((i for i in mine if før[i] is not None and _nivå(k.poster[i][0]) > før[i]),
                            key=lambda i: før[i]):
                if (g, før[g]) in sjekket:
                    continue
                sjekket.add((g, før[g]))
                nivå_g = _nivå(k.poster[g][0])
                krav_uten = _krav(k, sp["port"], vokter, {g: før[g]})
                bak = [i for i in mine if i != g and før[i] is not None
                       and (_før(k, i, krav_uten, vokter) or 0) < før[i]]
                if not bak:
                    continue        # vakta vokter en skatt, ikke et område med flere monstre
                nivåer = sorted(_nivå(k.poster[i][0]) for i in bak)
                ny = max(før[g], min(nivå_g, nivåer[(len(nivåer) - 1) // 2]))
                if ny < nivå_g:
                    senket += senk_monster(k, klosser, g, nivå_g - ny)
                    endret = True
                for i in bak:
                    if _nivå(k.poster[i][0]) < ny:
                        hevet += senk_monster(k, klosser, i, _nivå(k.poster[i][0]) - ny)
                        endret = True
                if endret:
                    break           # regn vaktsonene på nytt før neste vakt
            if not endret:
                break
    return senket, hevet


# ---------- 11c. vakta foran inngangen ----------
def vakter_foran_inngangen(k, klosser, porter):
    """Et monster like ved en bygning (innen 2 ruter) som ikke står i eller rett foran inngangen, flyttes dit hvis det
    går (19. november 2026: i «Seks riker» sto mange vakter ved siden av
    eller bak bygningen; lest tilbake: 112 av 310). Står monsteret allerede foran inngangen til en annen bygning,
    blir det stående. Gir (flyttet, ikke flyttet)."""
    def avst(a, b):
        return max(abs(a[0] - b[0]), abs(a[1] - b[1]))
    indeks = {(x, y): i for i, (navn, x, y, _) in enumerate(k.poster) if navn.startswith(MONSTER)}
    bygning = {}
    for navn, x, y, _ in k.poster:
        if (x, y) in k.innganger and navn in klosser and klosser[navn]["type"] not in ("town", "random_town")                 and not klosser[navn].get("inngang_ukjent") and not navn.startswith("movement modifiers")                 and klosser[navn]["type"] not in ALTERTYPER:     # altere voktes ikke (se monstre_unna_altere)
            bygning[(x, y)] = (set(k.ruter(klosser[navn], x, y)), set(k.innganger[(x, y)]))
    foran = {c: b for b, (_, inn) in bygning.items() for c in inn}
    # pynt som står der vakta skal stå, tas bort (21. november 2026: fortsatt noen vakter som ikke stengte)
    pynt_på = {}
    for i, (navn, x, y, _) in enumerate(k.poster):
        if navn in klosser and klosser[navn]["type"] == "decorative":
            for c in k.ruter(klosser[navn], x, y):
                pynt_på[c] = i
    fjernet = set()
    flyttet = igjen = 0
    for b, (celler, inn) in sorted(bygning.items()):
        nær = [m for m in k.monsterruter if min(avst(m, c) for c in celler | inn) <= 2]
        if not nær or any(min(avst(m, c) for c in inn) <= 1 for m in nær):
            continue
        # monstre som allerede står foran inngangen til en annen bygning, blir der; ta det nærmeste av de andre
        ledige = [m for m in nær if not any(min(avst(m, c) for c in inn2) <= 1 for _, inn2 in bygning.values())]
        if not ledige:
            continue
        m = min(ledige, key=lambda m: min(avst(m, c) for c in inn))
        kand = sorted({(c[0] + dx, c[1] + dy) for c in inn for dx in (-1, 0, 1) for dy in (-1, 0, 1)} - celler,
                      key=lambda c: (c not in inn, c))
        kand = [c for c in kand if k.er_land(*c) and (c not in k.opptatt or pynt_på.get(c) not in (None, *fjernet))
                and c not in k.grense and k.kant_avstand(c) >= 3 and not k.monster_nær(c, r=1, unntatt=m)
                and not any(c in celler2 for celler2, _ in bygning.values())]
        kand.sort(key=lambda c: (c not in inn, c in k.opptatt))
        i = indeks.get(m)
        if i is None or not kand:
            igjen += 1
            continue
        # et monster stenger ikke veien for sjekken av at alt nås (man slåss seg forbi), så flyttingen kan ikke
        # stenge noe inne; steg 12 sjekker uansett hele kartet etterpå
        navn, _, _, post = k.poster[i]
        c = kand[0]
        if c in k.opptatt:           # pynt der: ta den bort
            j = pynt_på[c]
            fjernet.add(j)
            pn, px, py, _ = k.poster[j]
            k.opptatt.difference_update(k.ruter(klosser[pn], px, py))
        k.poster[i] = (navn, *c, objekter.flytt(post, *c, 0))
        k.opptatt.discard(m); k.opptatt.add(c)
        k.monsterruter.discard(m); k.monsterruter.add(c)
        indeks[c] = indeks.pop(m)
        flyttet += 1
    k.poster[:] = [p for j, p in enumerate(k.poster) if j not in fjernet]
    return flyttet, igjen


ALTERTYPER = ("shrine", "random_shrine")


def monstre_unna_altere(k, klosser, porter):
    """Ingen monstre inntil et alter, eller rett bak det på skjermen (8. des. 2026: det sto
    nivå 3-munker ved et alter, og de kunne ikke angripes: klikket traff alteret). Et slikt monster
    flyttes til den nærmeste ledige ruta innen 3 ruter, eller tas bort. Gir (flyttet, tatt bort)."""
    alter = set()
    for navn, x, y, _ in k.poster:
        if navn in klosser and klosser[navn]["type"] in ALTERTYPER:
            alter.update(k.ruter(klosser[navn], x, y))
            alter.update(k.innganger.get((x, y), []))

    def for_nær(c):
        return (any((c[0] + dx, c[1] + dy) in alter for dx in (-1, 0, 1) for dy in (-1, 0, 1))
                or any(q in alter for q in pent.foran(c[0], c[1], 1, 1)))
    flyttet = fjernet = 0
    borte = set()
    nås = None
    for i, (navn, x, y, post) in enumerate(k.poster):
        if not navn.startswith(MONSTER) or not for_nær((x, y)):
            continue
        # bare til en rute alle borgene når (flyttet inn i en lomme kan monsteret heller ikke angripes)
        with k.til_fots():
            nås = [k.kan_naa(p) for p in porter]
        kand = [(x + dx, y + dy) for dx in range(-3, 4) for dy in range(-3, 4) if dx or dy]
        kand = [c for c in kand if k.er_land(*c) and c not in k.opptatt and c not in k.grense
                and k.kant_avstand(c) >= 3 and not for_nær(c) and not k.monster_nær(c, r=1, unntatt=(x, y))
                and sum(1 for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                        if (dx or dy) and k.gangbar((c[0] + dx, c[1] + dy))) >= 2
                and all(c in n for n in nås if (x, y) in n)]
        k.opptatt.discard((x, y)); k.monsterruter.discard((x, y))
        if not kand:
            borte.add(i)
            fjernet += 1
            continue
        c = min(kand, key=lambda c: (max(abs(c[0] - x), abs(c[1] - y)), c not in k.reservert, c))
        k.poster[i] = (navn, *c, objekter.flytt(post, *c, 0))
        k.opptatt.add(c); k.monsterruter.add(c)
        flyttet += 1
    k.poster[:] = [p for j, p in enumerate(k.poster) if j not in borte]
    return flyttet, fjernet


def rydd_ringene(k, klosser):
    """Ringen rundt hver bolig: pynt der tas bort, og av monstre får bare ett stå der (det nærmest hjørnet med
    inngangen). Står noe annet der, lages kartet på nytt. Gir (pynt, monstre) tatt bort."""
    pynt = annet = 0
    for navn, x, y, _ in [p for p in k.poster if klosser.get(p[0], {}).get("fri_ring")]:
        kl = klosser[navn]
        b, h = kl["fot"]["bredde"], kl["fot"]["hoyde"]
        egne = set(k.ruter(kl, x, y))
        ring = {(x + dx, y + dy) for dx in range(-1, b + 1) for dy in range(-1, h + 1)} - egne
        vakter = sorted((c for c in ring if c in k.monsterruter), key=lambda c: (max(abs(c[0] - x - b), abs(c[1] - y - h)), c))
        bort = set()
        for i, (n, px, py, _) in enumerate(k.poster):
            t = klosser.get(n)
            if not t or (n, px, py) == (navn, x, y):
                continue
            celler = k.ruter(t, px, py)
            if not any(c in ring for c in celler):
                continue
            if t["type"] == "decorative":
                pynt += 1
            elif n.startswith(MONSTER):
                if (px, py) == vakter[0]:
                    continue
                k.monsterruter.discard((px, py))
                annet += 1
            else:
                raise Umulig(f"{n} står inntil {navn}")
            bort.add(i)
            k.opptatt.difference_update(celler)
        k.poster[:] = [p for i, p in enumerate(k.poster) if i not in bort]
        k.reservert |= ring
    return pynt, annet


# ---------- 12. når alle alt viktig? ----------
LØSE_TING = {"treasure", "artifact", "random_artifact", "random_potion", "material_pile", "random_material_pile",
             "campfire"}
MAKS_LØSE_BORT = 5


def fjern_unåelige_løse(k, klosser, porter):
    """Løse ting (kister, gjenstander, hauger) som ikke kan nås, tas bort når det bare er noen få, så ikke et helt
    stort kart må lages på nytt for én kiste. Gruver og bygninger røres ikke, og heller ikke historiekart, der en
    gjenstand kan høre til et oppdrag. Er det flere, er noe galt, og sjekk_alt_nås tar kartet på nytt. Gir antall."""
    if getattr(k, "historiekart", False):
        return 0
    unåelige = set()
    with k.til_fots():
        for p in porter:
            naa = k.kan_naa(p)
            unåelige |= {v for v in k.på_land(p, k.viktige) if not k.mål(*v) & naa}
    if k.eget_land:
        naa = k.kan_naa(porter[0])
        land = set().union(*k.eget_land.values())
        unåelige |= {v for v in k.viktige if k.sone.get(v[:2]) not in land and not k.mål(*v) & naa}
    if not unåelige or len(unåelige) > MAKS_LØSE_BORT:
        return 0
    bort = {(n, x, y) for n, x, y, _ in k.poster
            if (x, y) in {v[:2] for v in unåelige} and klosser.get(n, {}).get("type") in LØSE_TING}
    if len(bort) < len(unåelige):       # en gruve eller bygning er blant dem: kartet må uansett lages på nytt
        return 0
    for n, x, y in sorted(bort):
        k.opptatt.difference_update(k.ruter(klosser[n], x, y))
    k.poster[:] = [p for p in k.poster if p[:3] not in bort]
    k.viktige[:] = [v for v in k.viktige if v not in unåelige]
    print("løse ting som ikke kunne nås, tatt bort:", sorted(bort))
    return len(bort)


def sjekk_alt_nås(k, klosser, porter):
    """Med den strenge regelen for skrå steg: alle spillere skal nå inngangen til alle viktige ting (gruver, skoler,
    boliger ...). Gjør de ikke det, lages kartet på nytt med et annet oppsett. Gir antall (monstre × spillere) som
    ikke kan angripes."""
    fjern_unåelige_løse(k, klosser, porter)
    ikke = ikke_monstre = 0
    stengt = collections.Counter()
    for p in porter:
        with k.til_fots():
            naa = k.kan_naa(p)
        for x, y, b, h in k.på_land(p, k.viktige):
            if not k.mål(x, y, b, h) & naa:
                ikke += 1
                navn = next((n for n, px, py, _ in k.poster if (px, py) == (x, y) and n in klosser), "?")
                stengt[navn] += 1
        ikke_monstre += sum(1 for m in k.på_land(p, k.monsterruter) if m not in naa)
    if k.eget_land:        # det som ikke ligger på noens eget land (øyer og havet), skal nås med båt
        naa = k.kan_naa(porter[0])
        land = set().union(*k.eget_land.values())
        for x, y, b, h in k.viktige:
            if k.sone.get((x, y)) not in land and not k.mål(x, y, b, h) & naa:
                ikke += 1
                stengt[next((n for n, px, py, _ in k.poster if (px, py) == (x, y)), "?")] += 1
    # hele ringen rundt hver bolig skal nås til fots (9. des. 2026: inngangen til et djevelhus)
    with k.til_fots():
        overalt = set().union(*(k.kan_naa(p) for p in porter))
    for navn, x, y, _ in k.poster:
        kl = klosser.get(navn, {})
        if kl.get("fri_ring"):
            b, h = kl["fot"]["bredde"], kl["fot"]["hoyde"]
            ring = {(x + dx, y + dy) for dx in range(-1, b + 1) for dy in range(-1, h + 1)} - set(k.ruter(kl, x, y))
            if not ring <= overalt:
                raise Umulig(f"ringen rundt {navn} på {x}, {y} nås ikke: {sorted(ring - overalt)}")
    if ikke:
        raise Umulig(f"{ikke} (ting × spillere) nås ikke: {dict(stengt)}")
    return ikke_monstre



# ---------- under jorden: et eget kartnivå med tunneler opp ----------
# Nivået under jorden bygges med de samme stegene som overflaten, på et eget SoneKart, og de to slås sammen når fila
# skrives. Der ingen har gravd, er det fast fjell (k.stein), og grensene mellom områdene er også fast fjell.
TUNNEL_NED, TUNNEL_OPP = "movement modifiers.Tunnel_Down", "movement modifiers.Tunnel_Up"


def del_oppskrift(oppskrift):
    """(overflaten, under jorden, tunnelene): oppskriften delt i to deloppskrifter, én per nivå. For en oppskrift uten
    områder under jorden er overflaten de samme områdene og forbindelsene som før, i samme rekkefølge."""
    under = {z["id"] for z in oppskrift["soner"] if z.get("under")}
    oppe = {**oppskrift, "soner": [z for z in oppskrift["soner"] if z["id"] not in under],
            "forbindelser": [f for f in oppskrift["forbindelser"] if not set(f["mellom"]) & under]}
    nede = {**oppskrift, "soner": [z for z in oppskrift["soner"] if z["id"] in under],
            "forbindelser": [f for f in oppskrift["forbindelser"] if set(f["mellom"]) <= under]}
    tunneler = [f for f in oppskrift["forbindelser"] if f.get("tunnel")]
    return oppe, nede, tunneler


def frø_punkter_under(oppskrift, s, punkt_oppe):
    """Startpunkt for hvert område under jorden: «plass» hvis den er gitt (også for et område som ligger under et
    område på overflaten, så hula kan ligge litt mot midten), ellers under området det hører til, ellers midten."""
    m, R = (s - 1) / 2, s / 2
    punkt = {}
    for z in oppskrift["soner"]:
        if "plass" in z:
            punkt[z["id"]] = (m + z["plass"][0] * R, m + z["plass"][1] * R)
        elif isinstance(z["under"], str):
            punkt[z["id"]] = punkt_oppe[z["under"]]
        else:
            punkt[z["id"]] = (m, m)
    return punkt


def legg_terreng_under(k, oppskrift, rnd):
    """Underjordisk mark i områdene, vann i innsjøene, og fast fjell i grensene og i områdene av type «berg»."""
    typer = {z["id"]: z["type"] for z in oppskrift["soner"]}
    v = stoy_fri(k.s, rnd, 5)
    for c, sone in k.sone.items():
        if typer[sone] == "innsjø":
            k.terreng[c] = (VANN, 0)
            continue
        k.terreng[c] = (UNDERJORDISK, 1 if v(*c) > 0.45 else 0)
        if typer[sone] == "berg" or c in k.grense:
            k.stein.add(c)
    # fast fjell er vegg nok: grensene trenger ingen fjell- og skogmasser i tillegg
    k.grense -= k.stein


def plasser_tunneler(k, ku, tunneler, klosser, byer, rnd):
    """Sett et tunnelpar for hver tunnel-forbindelse: ned på overflaten og opp under jorden, på samme rute. Tunnelen
    står 14-30 ruter fra borgen i området (eller midt i området), ikke tett ved en passasje eller en annen tunnel.
    Gir rutene under jorden der en helt kommer ut av tunnelene (portene under jorden) og tunnelenes plass."""
    ned, opp = klosser[TUNNEL_NED], klosser[TUNNEL_OPP]
    porter, plasser = [], []
    for f in tunneler:
        oppe, nede = f["mellom"] if f["mellom"][0] in {z for z in k.sone.values()} else f["mellom"][::-1]
        sentrum = byer.get(oppe)
        for _ in range(f.get("åpninger", 1)):
            kand = []
            for c in sorted(k.felt):
                if k.sone.get(c) != oppe or ku.sone.get(c) != nede:
                    continue
                d = math.hypot(c[0] - sentrum[0], c[1] - sentrum[1]) if sentrum else 20
                if not 14 <= d <= 30 or k.kant_avstand(c) < 5:
                    continue
                if any(math.hypot(c[0] - p[0], c[1] - p[1]) < 10 for p in k.passasje | ku.passasje):
                    continue
                if any(math.hypot(c[0] - p[0], c[1] - p[1]) < 20 for p in plasser):
                    continue
                inngang = [(c[0] + dx, c[1] + dy) for dx, dy in ned["inngang"]]
                if (k.ledig(ned, *c, avstand=2) and ku.ledig(opp, *c, avstand=2)
                        and all(kk.er_land(*q) and q not in kk.grense for kk in (k, ku) for q in inngang)):
                    kand.append((abs(d - 20), rnd.random(), c))
            if not kand:
                raise Umulig(f"fant ingen plass til tunnelen mellom {oppe} og {nede}")
            c = min(kand)[2]
            k.plasser(TUNNEL_NED, ned, *c)
            ku.plasser(TUNNEL_OPP, opp, *c)
            plasser.append(c)
            porter.append(tuple(ku.innganger[c][0]))
    return porter, plasser


def form_under(k, ku, nede, tunneler, punkt_oppe, by_oppe, klosser, helt, fg, rnd):
    """Steg 2-6 for nivået under jorden. Gir (portene under jorden, tunnelplassene, nøytrale byer, punkt,
    størrelser, passasjer)."""
    punkt = frø_punkter_under(nede, ku.s, punkt_oppe)
    størrelser = del_i_områder(ku, nede, punkt, rnd)
    if any(f.get("gang") for f in nede["forbindelser"]):
        størrelser = grav_ganger(ku, nede, punkt, rnd)
    passasjer = grenser_og_passasjer(ku, nede, punkt)
    _, nøytrale = finn_byplasser(ku, nede, punkt)
    legg_terreng_under(ku, nede, rnd)
    sett_byer_og_helter(ku, nede, [], nøytrale, klosser, helt, fg, rnd)
    porter, tunnelplasser = plasser_tunneler(k, ku, tunneler, klosser, by_oppe, rnd)
    sjekk_ingen_stengt_inne(ku, {z["id"]: z for z in nede["soner"]}, størrelser, porter)
    return porter, tunnelplasser, nøytrale, punkt, størrelser, passasjer


def fyll_under(ku, nede, porter, tunnelplasser, nøytrale, punkt, størrelser, passasjer, klosser, sammenheng,
               regler_oppe, rnd):
    """Steg 7-10 for nivået under jorden: fjell- og skogmasser (med pynten som hører til under jorden), vakter i
    passasjene, innholdet i midtområdene, stier og pynt. Gir (pynt, plasserer, tallene)."""
    pen = pent.Pent(ku, klosser, rnd)
    åpent = [nb["sentrum"] for nb in nøytrale] + porter
    nær_passasje = {(q[0] + dx, q[1] + dy) for q in ku.passasje for dx in range(-4, 5) for dy in range(-4, 5)}
    kandidater = [q for q in ku.felt if ku.er_land(*q) and q not in nær_passasje
                  and min(math.hypot(q[0] - a, q[1] - b) for a, b in åpent) > 7]
    grunnlag.fjell_og_skog(ku, pen, rnd, kandidater, {g: pent.FJELL for g in ku.grense}, fjellmark=None)
    regler = Regler(ku, klosser, sammenheng, rnd)
    regler.brukte = regler_oppe.brukte          # gjenstandene fordeles over begge nivåene
    regler.løft = nede.get("bedre_gjenstander_under", 0)
    pl = Plasserer(ku, klosser, rnd, regler, pen, porter)
    pl.region = set().union(*(ku.kan_naa(p, grense=False) for p in porter))
    pl.borger = list(tunnelplasser)             # de beste skattene ligger langt fra tunnelene
    by_i = {b["sone"]: b for b in nøytrale}
    steg("under jorden: vakter og veier")
    vakter_og_veier(ku, nede, passasjer, klosser, pl, pen, by_i)
    midter, fylt = [], 0
    for z in nede["soner"]:
        if z["type"] == "midt":
            se = by_i[z["id"]]["sentrum"] if z["id"] in by_i else tuple(int(v) for v in punkt[z["id"]])
            radius = math.sqrt(størrelser[z["id"]] / math.pi)
            midter.append((z["id"], se))
            soneinnhold.gruver_under(pl, regler, rnd, z["id"], se, radius)
            soneinnhold.midtområde(pl, regler, z["id"], se, radius, runder=nede.get("midt_runder") or max(1, round(størrelser[z["id"]] / 2500)))
    for z, se in midter:
        fylt += fyll_tomrom(pl, regler, rnd, z, se, 8, midt=True, maks=12)
    steg("under jorden: stier og pynt")
    tall = stier_og_pynt(ku, pen, pl, klosser, [], midter, porter)
    tall["fylt"] = fylt
    soner = {z["id"]: z for z in nede["soner"]}
    tall["svakere_ute"] = svakere_vakter_i_områder(ku, nede, soner, passasjer, klosser)
    print("monstre ett nivå sterkere under jorden:", sterkere_vakter_i_områder(ku, soner, klosser, rnd))
    print("vakter flyttet foran inngangen under jorden: {}, ikke flyttet: {}".format(
        *vakter_foran_inngangen(ku, klosser, porter)))
    if any(klosser.get(n, {}).get("fri_ring") for n, *_ in ku.poster):
        print("ringen rundt boligene under jorden: {} pynt og {} annet tatt bort".format(*rydd_ringene(ku, klosser)))
    tall["ikke_monstre"] = sjekk_alt_nås(ku, klosser, porter)
    naa = ku.kan_naa(porter[0])
    if not all(p in naa for p in porter):
        raise Umulig("tunnelene henger ikke sammen under jorden")
    print(f"under jorden: alle {len(porter)} tunneler henger sammen")
    return pen, pl, tall


# ---------- 13. lage kartfila ----------
def skriv_kart(k, oppskrift, spillere, klosser, frø, s, filnavn, kartnavn, ku=None):
    """ku: nivået under jorden, eller None for et kart med bare overflaten."""
    hjelp = oppskrift.get("datamaskin_hjelp", {})
    beskrivelse = (f"Laget av kartmotoren. Kartform: {oppskrift['navn']}. {oppskrift.get('beskrivelse', '')} "
                   f"Frø {frø}.")
    if sprak.ENGELSK:
        beskrivelse = f"Random map. Form: {oppskrift['navn']}. {oppskrift.get('beskrivelse', '')} Seed {frø}."
    nivåer = 2 if ku else 1
    lag_start = kartstart.lag_start
    if getattr(k, "historie", None):        # historielaget: egne hendelser, mål og beskrivelse
        beskrivelse = k.historie["beskrivelse"] or beskrivelse

        def lag_start(*a, vanskelighet, hendelser, lag):
            return historielag.start(k.historie, *a, vanskelighet, hendelser, lag)
    maks = oppskrift.get("maksnivå", {})
    farge = {sp["sone"]: sp["farge"] for sp in spillere}
    lag = [[farge[z] for z in l] for l in oppskrift["lag"]] if oppskrift.get("lag") else None
    start = lag_start(s, nivåer, [kartstart.Spiller(sp["farge"], not sp["datamaskin"],
                                                       grunnlag.RETNINGSBIT[sp["bytype"]] if sp["datamaskin"]
                                                       or ((sp.get("uten_by") or getattr(k, "historiekart", False))
                                                           and sp["bytype"])
                                                       else kartstart.ALLE_RETNINGER, maks=maks.get(sp["sone"], 0))
                                  for sp in spillere], kartnavn,
                                beskrivelse, vanskelighet=oppskrift.get("vanskelighet", 2),
                                hendelser=([hendelser.daglige_ressurser(hjelp["ressurser_per_dag"])]
                                           if hjelp.get("ressurser_per_dag") else [])
                                + ([hendelser.ukentlige_ressurser(hjelp["ressurser_per_uke"],
                                                                  første_dag=hjelp.get("uke_fra_dag", 8))]
                                   if hjelp.get("ressurser_per_uke") else [])
                                + ([hendelser.ukentlige_nivåer(hjelp["nivå_per_uke"])]
                                   if hjelp.get("nivå_per_uke") else []), lag=lag)
    for nivå in (k, ku):
        if nivå and nivå.stein:            # vegger langs fjellet, ellers kan helten gå inn i det svarte
            print("vegger langs fjellet:", fjellvegger.vegger(nivå, klosser, frø))
    poster = [p for *_, p in k.poster]
    terrengdata = k.terrengdata()
    if ku:
        poster += [objekter.flytt(p, x, y, 1) for _, x, y, p in ku.poster]
        terrengdata += ku.terrengdata()
    kartstart.skriv(stier.ut(f"{filnavn}.h4c"), start, poster, terrengdata, kartstart.høydedata(s, nivåer))
    logg_kart(filnavn, oppskrift["navn"], s, frø)
    bildeklosser = {**klosser, "helt": klosser["Random creatures.RandomLv1"],
                    "båt": {**klosser["Random creatures.RandomLv1"], "type": "båt"},
                    "sjømonster": klosser["Random creatures.RandomLv1"]}
    k.tegn(stier.arbeid(f"{filnavn.replace(' ', '_')}.png"), bildeklosser)
    if ku:
        ku.tegn(stier.arbeid(f"{filnavn.replace(' ', '_')}_under.png"), bildeklosser)


def skriv_oppsummering(k, oppskrift, klosser, pl, pen, nøytrale, størrelser, porter, tall, frø, s, kartnavn):
    import analyse
    hjelp = oppskrift.get("datamaskin_hjelp", {})
    print(f"{kartnavn}: {s}x{s}, kartform {oppskrift['navn']}, frø {frø}")
    print("områder (ruter):", {z["id"]: størrelser[z["id"]] for z in oppskrift["soner"]})
    for nb in nøytrale:
        print(f"nøytral by: {nb['type']}, garnison:", [(analyse.SKAPNINGER[nr], antall) for nr, antall in nb["garnison"]])
    typer = collections.Counter(klosser[n]["type"] if n in klosser else n for n, *_ in k.poster)
    print(len(k.poster), "objekter:", dict(typer.most_common(12)))
    print("besøkssteder plassert etter nytte:", dict(pl.plasseringer))
    print("vakter: %d flyttet; stenger veien til skatten: %d før, %d etter, av %d" % (*tall["flyttet"], len(pl.vakter)))
    print("lukking av lommer:", dict(pen.lukkegrunner))
    print("tomrom fylt:", tall["fylt"], " verdisaker som fikk vakt:", tall["voktet"],
          " pynt fjernet for å åpne stier:", tall["ryddet"], " pynt fjernet fra veikanten:", tall["veikant"])
    print("pynt:", pen.plassert, " veiruter:", len(pen.veilinje), " stier som mangler:", tall["mangler"],
          " (viktige ting × spillere) som ikke nås: 0  (monstre × spillere) som ikke kan angripes:", tall["ikke_monstre"])
    gruver = sum(1 for n, *_ in k.poster if klosser.get(n, {}).get("type") in ("mine", "windmill",
                                                                              "weekly_material_generator"))
    print(f"gruver og ressursbygninger: {gruver}, alle med inngangen nåbar fra alle {len(porter)} borger")
    if tall["svakere_ute"]:
        print(f"{tall['svakere_ute']} monstre svakere i områder med vakter_ned")
    if hjelp:
        print(f"hjelp til datamaskinen: {tall['svakere']} vakter {hjelp.get('vakter_ned', 0)} nivå svakere, "
              "ressurser per dag:", hjelp.get("ressurser_per_dag"), "per uke:", hjelp.get("ressurser_per_uke"),
              f"fra dag {hjelp.get('uke_fra_dag', 8)}, nivåer per uke:", hjelp.get("nivå_per_uke", 0),
              "åpent hjemland:", hjelp.get("åpent_hjemland", False))


# ---------- hele kartet ----------
def lag(oppskrift, frø, storrelse, filnavn, kartnavn=None, forsøk=8, historie=None, gjenbruk=False):
    """historie: en historie (historielag.les) som legges oppå kartet, eller None for et vanlig krigskart.
    gjenbruk: brukeren har selv bedt om frøet (h4map.py --seed). Da er et brukt frø lov, og kartloggen påvirker ikke
    hvilket oppsett som velges, så samme frø gir samme kart."""
    feil = sjekk_oppskrift(oppskrift)
    if feil:
        raise Feil("oppskriften har feil:\n" + "\n".join("  - " + f for f in feil))
    minst = oppskrift.get("minste_størrelse", 0)
    if storrelse < minst:
        raise SystemExit(f"kartformen «{oppskrift['navn']}» trenger minst størrelse {minst}, ikke {storrelse}")
    brukt = brukte_frø()
    if gjenbruk:
        if frø in brukt:
            print(f"merk: frø {frø} er brukt før («{brukt[frø]}»); med samme kartform og størrelse blir det samme kart")
        brukt = {}
    if frø in brukt:
        raise SystemExit(f"frø {frø} er brukt før («{brukt[frø]}»); første ledige frø er {første_ledige_frø()}")
    # et oppsett som ikke lar seg forme (ingen plass til en bro, en by eller et verft), koster bare sekunder og teller
    # ikke som et forsøk; `forsøk` gjelder dem som kom så langt at landet ble fylt
    fylte = 0
    for i in range(FORMFORSØK):
        f = frø + FRØSTEG * i
        _FYLLES[0] = False
        if f in brukt:
            print(f"frø {f} er brukt før («{brukt[f]}»); prøver et nytt oppsett")
            continue
        try:
            return _lag(oppskrift, f, storrelse, filnavn, kartnavn or filnavn, historie)
        except (Umulig, historielag.Historiefeil, landliv.Plassfeil) as e:
            steg(f"frø {f}: {e}; prøver et nytt oppsett")
            fylte += _FYLLES[0]
            if fylte >= forsøk:
                break
    raise SystemExit("fant ikke et oppsett som virker")


def _lag(oppskrift, frø, s, filnavn, kartnavn, historie=None):
    """Stegene i ARKITEKTUR.md. Rekkefølgen er viktig: alle tilfeldige valg tas fra rnd etter tur, så samme frø
    gir samme kart bare så lenge stegene kommer i samme rekkefølge."""
    rnd = random.Random(frø)
    klosser, helt, sammenheng, fg = grunnlag.last_data()
    klosser = klosser_med_innganger(klosser)
    k = SoneKart(s)
    k.streng = True      # ingen skrå steg mellom to hindringer (se SoneKart.steg_ok)
    k.historiekart = historie is not None
    oppskrift = velg_riker(oppskrift, rnd)                  # landskap og bytype for hvert rike, hvis oppskriften har riker
    oppskrift_hel = oppskrift
    oppskrift, nede, tunneler = del_oppskrift(oppskrift)     # overflaten, og områdene under jorden
    soner = {z["id"]: z for z in oppskrift["soner"]}

    # A. forme kartet: områder (2), grenser og åpninger (3), byer og helter (4), terreng (5), ingen stengt inne (6)
    steg(f"start (frø {frø})")
    punkt = frø_punkter(oppskrift, s, rnd)
    størrelser = del_i_områder(k, oppskrift, punkt, rnd)
    if any(z["type"] == "hav" for z in oppskrift["soner"]):
        størrelser = ujevn_kyst(k, oppskrift, rnd)
    steg("områdene er delt; graver vannveier")
    størrelser = grav_vannveier(k, oppskrift, punkt, rnd) or størrelser
    størrelser = grav_kanaler(k, oppskrift, punkt, rnd) or størrelser
    steg("grenser og passasjer")
    passasjer = grenser_og_passasjer(k, oppskrift, punkt)
    steg("broer")
    passasjer.update(bygg_broer(k, oppskrift, punkt, klosser, rnd))
    k.reservert.update(k.kanal)      # kanalene og ringen holdes åpne for båtene: ingen pynt eller funn der
    steg("byer og terreng")
    spillere, nøytrale = finn_byplasser(k, oppskrift, punkt)
    legg_terreng(k, oppskrift, [b["sentrum"] for b in spillere + nøytrale], rnd)
    if all(sp["datamaskin"] for sp in spillere):
        raise ValueError("oppskriften må ha minst én spiller som kan være menneske")
    sett_byer_og_helter(k, oppskrift, spillere, nøytrale, klosser, helt, fg, rnd)
    porter = [sp["port"] for sp in spillere]
    sjekk_ingen_stengt_inne(k, soner, størrelser, porter)
    øyporter = []
    if k.hav:
        k.eget_land = eget_land(oppskrift, spillere)
        if not oppskrift.get("tomt_hav"):
            sett_båter(k, spillere, rnd)
        # en stor øy med by (midtøya i «Fire riker») har ingen spiller: byporten er der stiene på øya går ut fra
        øyporter = [nb["port"] for nb in nøytrale if not any(nb["sone"] in s for s in k.eget_land.values())]
        for nb in nøytrale:
            if nb["port"] in øyporter:
                k.eget_land[nb["port"]] = {nb["sone"]}
    steg("overflaten er formet")
    ku = None
    if nede["soner"]:      # under jorden: steg 2-6 der, og tunnelene mellom nivåene
        steg("under jorden: formes")
        ku = SoneKart(s)
        ku.streng = True
        under = form_under(k, ku, nede, tunneler, punkt, {b["sone"]: b["sentrum"] for b in spillere + nøytrale},
                           klosser, helt, fg, rnd)

    # B. fylle kartet: fjell og skog (7), vakter og veier (8), innhold (9)
    steg("fjell og skog")
    pen = pent.Pent(k, klosser, rnd)
    fjell_og_skog(k, pen, rnd, spillere + nøytrale, porter, oppskrift)
    grønt_rnd = random.Random(frø * 104729 + 5)          # egen tilfeldighet, så andre kart blir som før
    if oppskrift.get("grønt"):
        landliv.løvskog(pen)
        landliv.få_fjell(k, grønt_rnd, landliv.grønne_områder(oppskrift))
    regler = Regler(k, klosser, sammenheng, rnd)
    pl = Plasserer(k, klosser, rnd, regler, pen, porter)
    pl.borger = [sp["sentrum"] for sp in spillere]
    by_i = {b["sone"]: b for b in spillere + nøytrale}
    steg("vakter og veier")
    grenser = vakter_og_veier(k, oppskrift, passasjer, klosser, pl, pen, by_i)
    for p in øyporter:          # vei fra byen på øya ned til stranda, så man kommer fram fra båten
        z = k.sone[p]
        kyst = [c for c, s in k.sone.items() if s == z and k.er_land(*c) and c not in k.opptatt
                and any((c[0] + dx, c[1] + dy) in k.hav for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))]
        if not kyst:
            raise Umulig(f"{z} har ingen strand")
        pen.vei(p, kyst, gangbar_for(k))
    if oppskrift.get("grønt"):
        steg("det grønne landet")
        grønt = landliv.bygg(k, pen, klosser, oppskrift, spillere + nøytrale, porter, grønt_rnd, historie)
    steg("fyller områdene")
    midter, fylt = fyll_områder(pl, regler, rnd, oppskrift, spillere, by_i, punkt, størrelser, grenser)

    # C. pusse: stier og pynt (10), hjelp til datamaskinen (11)
    steg("stier og pynt")
    tall = stier_og_pynt(k, pen, pl, klosser, spillere, midter, porter + øyporter)
    tall["fylt"] = fylt
    if oppskrift.get("grønt"):
        landliv.pynt(grønt, oppskrift, spillere + nøytrale)
    steg("hjelp til datamaskinen og vakter")
    tall["svakere"] = hjelp_til_datamaskinen(k, oppskrift, spillere, passasjer, klosser)
    tall["svakere_ute"] = svakere_vakter_i_områder(k, oppskrift, soner, passasjer, klosser)
    # "vakter_opp" også på overflaten (4. des. 2026: et kart var for lett rundt startbyen)
    tall["sterkere_ute"] = sterkere_vakter_i_områder(k, soner, klosser, rnd)
    print("monstre ett nivå sterkere (vakter_opp):", tall["sterkere_ute"])
    # datamaskinens andre byer: også der skal porten være åpen og veiene ut frie
    eide = [{**nb, "datamaskin": True} for nb in nøytrale
            if "eier" in nb and any(sp["farge"] == nb["eier"] and sp["datamaskin"] for sp in spillere)]
    tall["ekstra_vei"] = ekstra_vei_inn(k, klosser, spillere + eide,
                                       oppskrift.get("datamaskin_hjelp", {}).get("åpent_hjemland", False))
    tall["rekkefølge"] = vakter_i_rekkefølge(k, klosser, spillere)
    tall["foran_inngang"] = vakter_foran_inngangen(k, klosser, porter + øyporter)
    print("vakter flyttet foran inngangen: {}, ikke flyttet: {}".format(*tall["foran_inngang"]))
    tall["unna_altere"] = monstre_unna_altere(k, klosser, porter + øyporter)
    print("monstre flyttet bort fra altere: {}, tatt bort: {}".format(*tall["unna_altere"]))
    print("ringen rundt boligene: {} pynt og {} annet tatt bort".format(*rydd_ringene(k, klosser)))
    print(f"ekstra vei inn i hjemlandet: {tall['ekstra_vei']} pynt fjernet; vakter i rekkefølge: "
          f"{tall['rekkefølge'][0]} senket, {tall['rekkefølge'][1]} hevet")

    # historielaget (valgfritt; ARKITEKTUR.md, «Tre lag»): bruker sin egen tilfeldighet, så landet blir det samme
    if historie:
        steg("historien")
        historielag.legg_på(k, historie, oppskrift, spillere, nøytrale, passasjer, klosser, porter + øyporter, frø)

    if oppskrift.get("grønt"):
        landliv.slipp_åkrene(k)
    # D. sjekke (12) og skrive (13)
    steg("sjekker at alt nås")
    tall["ikke_monstre"] = sjekk_alt_nås(k, klosser, porter + øyporter)
    steg("sjekker havet")
    sjekk_havet(k)
    if øyporter:       # øyene med by nås med båt fra borgen, og resten av øya til fots fra byen
        naa = k.kan_naa(porter[0])
        if not all(any((p[0] + dx, p[1] + dy) in naa for dx in (-1, 0, 1) for dy in (-1, 0, 1)) for p in øyporter):
            raise Umulig("byen på øya kan ikke nås med båt")
    if ku:                 # under jorden: steg 7-12 der
        steg("under jorden: fylles")
        pen_u, pl_u, tall_u = fyll_under(ku, nede, *under, klosser, sammenheng, regler, rnd)
    steg("skriver kartfila")
    skriv_kart(k, oppskrift_hel, spillere, klosser, frø, s, filnavn, kartnavn, ku)
    skriv_oppsummering(k, oppskrift, klosser, pl, pen, nøytrale, størrelser, porter, tall, frø, s, kartnavn)
    if ku:
        porter_u, _, nøytrale_u, _, størrelser_u, _ = under
        print("--- under jorden ---")
        skriv_oppsummering(ku, nede, klosser, pl_u, pen_u, nøytrale_u, størrelser_u, porter_u,
                           {**tall_u, "svakere": 0}, frø, s, kartnavn)
    return k

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Lag et kart ut fra en oppskrift")
    ap.add_argument("oppskrift")
    ap.add_argument("--frø", type=int, help="standard: første frø som ikke står i kartlogg.tsv")
    ap.add_argument("--størrelse", type=int, choices=kartstart.STØRRELSER,
                    help="standard: 152, eller den minste størrelsen kartformen trenger")
    ap.add_argument("--navn", required=True, help="filnavn i ut\\ (må være nytt)")
    ap.add_argument("--historie", help="historiefil (historier\\*.json) som legges oppå kartet")
    ap.add_argument("--kartnavn", help="navnet i spillet (standard: som filnavnet)")
    ap.add_argument("--spor", type=int, default=0,
                    help="skriv hvor i koden motoren er hvert N. sekund (til feilsøking når den henger)")
    a = ap.parse_args()
    if a.spor:
        import faulthandler
        faulthandler.dump_traceback_later(a.spor, repeat=True, file=sys.stdout)
    if h4c.finnes(stier.ut(f"{a.navn}.h4c")):      # sjekkes før kartet lages; h4c.skriv_fil sjekker igjen når det skrives
        raise SystemExit(f"{h4c.finnes(stier.ut(f'{a.navn}.h4c'))} finnes allerede; velg et annet navn "
                         "(ferdige kart lages ikke om)")
    try:
        o = les_oppskrift(a.oppskrift)
    except Feil as e:
        raise SystemExit(str(e))
    h = None
    if a.historie:
        h = historielag.les(a.historie)
        feil = historielag.sjekk(h, o)
        if feil:
            raise SystemExit("historien passer ikke til oppskriften:\n" + "\n".join("  - " + f for f in feil))
    størrelse = a.størrelse or max(152, o.get("minste_størrelse", 0))
    lag(o, første_ledige_frø() if a.frø is None else a.frø, størrelse, a.navn, a.kartnavn, historie=h)
    print()
    print(maaling.rapport(stier.ut(f"{a.navn}.h4c")))
