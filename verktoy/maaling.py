"""Mål et ferdig kart mot spillets egne kart og si hva som er for mye eller for lite.

    py verktoy/maaling.py ut/*.h4c

Motoren kjører dette selv etter hvert nytt kart. Sammenligningen bruker data/analyse.json (laget av analyse.py):
for hvert tall finner vi hvor spillets kart vanligvis ligger. «Vanlig» er den midterste halvparten av kartene
(fra den 25. til den 75. prosentilen). Ligger kartet vårt utenfor, står det «litt lite»/«litt mye», og utenfor
den midterste 80 % står det «for lite»/«for mye».
"""
import glob
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import analyse
import ressurser
import stier
from sprak import oversett

SJELDNE = ("krystall", "svovel", "kvikksølv", "edelstein")

# Tall per 1000 landruter (alt som ikke er hav). Navn, nøkler i analyse-resultatet.
TETTHET = [
    ("Monstergrupper", lambda a: len(a["monstre"])),
    ("Ressurshauger og leirbål", lambda a: a["grupper"].get("ressurser", 0)),
    ("Skatter (kister o.l.)", lambda a: a["grupper"].get("skatter", 0)),
    ("Gjenstander", lambda a: a["grupper"].get("gjenstander", 0)),
    ("Skattekamre", lambda a: a["grupper"].get("skattekamre", 0)),
    ("Skapningsboliger", lambda a: a["grupper"].get("boliger", 0)),
    ("Erfaring og ferdigheter", lambda a: a["grupper"].get("trening", 0)),
    ("Magisteder", lambda a: a["grupper"].get("magi", 0)),
    ("Fart, flaks, moral, reise", lambda a: a["grupper"].get("reise", 0)),
    ("Utsiktssteder", lambda a: a["grupper"].get("utsikt", 0)),
    ("Ukentlige kilder", lambda a: a["grupper"].get("ukentlig", 0)),
    ("Gruver", lambda a: a["grupper"].get("gruver", 0)),
    ("Pynt (trær, fjell o.l.)", lambda a: a["typer"].get("decorative", 0)),
]


def _spillets_kart():
    alle = json.load(open(stier.data("analyse.json"), encoding="utf-8"))
    return [a for a in alle if a["landruter"] > 0]


def _prosentil(verdier, p):
    v = sorted(verdier)
    if not v:
        return None
    i = (len(v) - 1) * p
    lav, høy = math.floor(i), math.ceil(i)
    return v[lav] + (v[høy] - v[lav]) * (i - lav)


def _median(verdier):
    return _prosentil(verdier, 0.5)


def _dom(verdi, ref):
    if verdi is None or not ref:
        return "–"
    p10, p25, p75, p90 = (_prosentil(ref, p) for p in (0.10, 0.25, 0.75, 0.90))
    if verdi < p10:
        return "FOR LITE"
    if verdi > p90:
        return "FOR MYE"
    if verdi < p25:
        return "litt lite"
    if verdi > p75:
        return "litt mye"
    return "ok"


def _nivåandeler(a):
    n = len(a["monstre"])
    if not n:
        return None
    return {lv: sum(1 for m in a["monstre"] if m["niva"] == lv) / n for lv in (1, 2, 3, 4)}


def _gruveavstander(a):
    """Median over spillerne av avstanden fra borgen til nærmeste tre/malm, gull og sjeldne gruve."""
    tm, gull, sjelden = [], [], []
    for per in a["naermeste_gruver"].values():
        if not per:
            continue
        tm.append(min(per.get("tre", 999), per.get("malm", 999)))
        gull.append(per.get("gull", 999))
        sjelden.append(min(per.get(r, 999) for r in SJELDNE))
    rens = lambda v: [x for x in v if x < 999]
    return {k: (_median(rens(v)) if rens(v) else None)
            for k, v in (("tre/malm", tm), ("gull", gull), ("sjelden", sjelden))}


def _voktet_andel(a, radius=4):
    """Andelen gull- og sjeldne gruver som har et monster innen radius ruter."""
    verdifulle = [g for g in a["gruver"] if g["ressurs"] in ("gull",) + SJELDNE]
    if not verdifulle:
        return None
    voktet = sum(1 for g in verdifulle
                 if any(m["nivaa"] == g["nivaa"] and math.hypot(m["x"] - g["x"], m["y"] - g["y"]) <= radius
                        for m in a["monstre"]))
    return voktet / len(verdifulle)


def _vannandel(a):
    tot = sum(a["terreng"].values())
    return a["terreng"].get("vann", 0) / tot if tot else 0


def mål(a, ref):
    """Lag radene i rapporten: (gruppe, navn, vår verdi, spillets median, dom, format)."""
    rader = []
    for navn, f in TETTHET:
        vår = 1000 * f(a) / a["landruter"]
        r = [1000 * f(x) / x["landruter"] for x in ref]
        rader.append(("Per 1000 landruter", navn, vår, _median(r), _dom(vår, r), "{:.1f}"))
    # Hvor stort land hver spiller har (mye land per spiller = lengre vei til fienden). Sammenlignes med kart
    # av samme størrelse og med like mange nivåer når det finnes nok av dem.
    like = [x for x in ref if x["storrelse"] == a["storrelse"] and x["nivaer"] == a["nivaer"]]
    like = like if len(like) >= 5 else [x for x in ref if x["storrelse"] == a["storrelse"]] or ref
    vår = a["landruter"] / max(1, a["spillere"])
    r = [x["landruter"] / max(1, x["spillere"]) for x in like]
    rader.append((f"Per spiller (mot {len(like)} kart av samme størrelse)", "Landruter", vår, _median(r),
                  _dom(vår, r), "{:.0f}"))

    andel = _nivåandeler(a)
    ref_andeler = [x for x in (_nivåandeler(x) for x in ref) if x]
    for lv in (1, 2, 3, 4):
        r = [x[lv] for x in ref_andeler]
        vår = andel[lv] if andel else None
        rader.append(("Monstrenes nivå (andel)", f"Nivå {lv}", vår, _median(r), _dom(vår, r), "{:.0%}"))

    avst = _gruveavstander(a)
    ref_avst = [_gruveavstander(x) for x in ref]
    for k, tekst in (("tre/malm", "Nærmeste tre eller malm"), ("gull", "Nærmeste gull"),
                     ("sjelden", "Nærmeste sjeldne gruve")):
        r = [x[k] for x in ref_avst if x[k] is not None]
        rader.append(("Ruter fra borgen", tekst, avst[k], _median(r), _dom(avst[k], r), "{:.0f}"))

    vakt = _voktet_andel(a)
    r = [v for v in (_voktet_andel(x) for x in ref) if v is not None]
    rader.append(("Annet", "Gull/sjeldne gruver med vakt", vakt, _median(r), _dom(vakt, r), "{:.0%}"))
    vann = _vannandel(a)
    r = [_vannandel(x) for x in ref]
    rader.append(("Annet", "Vann", vann, _median(r), _dom(vann, r), "{:.0%}"))
    return rader


def rapport(sti, ref=None, info=None):
    if info is None:
        _, rader = ressurser.skapninger()
        info = {r["Keyword"].lower(): r for r in rader}
    ref = ref if ref is not None else _spillets_kart()
    a = analyse.analyser(sti, info)
    if not a:
        return f"{os.path.basename(sti)}: kunne ikke leses"
    linjer = [f"=== Måling: {os.path.basename(sti)} ({a['storrelse']}x{a['storrelse']}, {a['nivaer']} nivå, "
              f"{a['spillere']} spillere) mot {len(ref)} av spillets kart ===",
              f"{'':34}{oversett('dette kartet'):>13}{oversett('spillets kart'):>15}   {oversett('vurdering')}"]
    gruppe = None
    avvik = []
    for g, navn, vår, med, dom, fmt in mål(a, ref):
        if g != gruppe:
            linjer.append(oversett(g) + ":")
            gruppe = g
        vis = lambda v: "–" if v is None else fmt.format(v)
        linjer.append(f"  {oversett(navn):32}{vis(vår):>13}{vis(med):>15}   {oversett(dom)}")
        if dom.startswith("FOR"):
            avvik.append(f"{oversett(navn).lower()} ({oversett(dom).lower()})")
    linjer.append("Størst avvik: " + (", ".join(avvik) if avvik else "ingen – alt er innenfor det vanlige"))
    return "\n".join(linjer)


def main():
    filer = [f for m in sys.argv[1:] for f in (glob.glob(m) or [m])]
    if not filer:
        raise SystemExit(__doc__)
    _, rader = ressurser.skapninger()
    info = {r["Keyword"].lower(): r for r in rader}
    ref = _spillets_kart()
    for f in filer:
        print(rapport(f, ref, info))
        print()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
