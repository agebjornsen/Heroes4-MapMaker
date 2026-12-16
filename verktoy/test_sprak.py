"""Sjekk at den engelske utgaven er hel: hver melding motoren kan skrive, har en oversettelse (sprak.py).

    py verktoy/test_sprak.py             # sier hva som mangler; kode 0 når alt er med
    py verktoy/test_sprak.py --guide     # skriv tabellene over nøkler i docs\\recipes.md på nytt
"""
import ast
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
MAPPE = os.path.dirname(os.path.abspath(__file__))
# modulene en bruker av h4map.py møter (historier og kampanjer er ikke med i den engelske utgaven ennå)
MODULER = ("motor oppskrift kontroll maaling oppsett h4c kartstart grunnlag landliv byggeklosser ressurser analyse "
           "sammenheng laer_pynt inngangssjekk trylleformler utvidelsesobjekter").split()
SKRIVER = {"print", "steg", "Umulig", "SystemExit", "ValueError", "Feil", "sys.exit", "FileExistsError", "Plassfeil",
           "KartFeil", "kontroll.KartFeil", "feil.append", "merknader.append"}
HULL = "\0"                     # står for en verdi som settes inn


def mønster(x):
    """Teksten et uttrykk gir, med HULL der verdiene kommer."""
    if isinstance(x, ast.Constant):
        return x.value if isinstance(x.value, str) else HULL
    if isinstance(x, ast.JoinedStr):
        return "".join(mønster(v) for v in x.values)
    if isinstance(x, ast.BinOp) and isinstance(x.op, ast.Add):
        return mønster(x.left) + mønster(x.right)
    if isinstance(x, ast.BinOp) and isinstance(x.op, ast.Mod):
        return re.sub(r"%[ds]", HULL, mønster(x.left))
    if isinstance(x, ast.Call) and isinstance(x.func, ast.Attribute) and x.func.attr == "format":
        return re.sub(r"\{\}", HULL, mønster(x.func.value))
    return HULL


def meldinger():
    """{mønster for én linje: (modul, linje)} for alt modulene kan skrive."""
    ut = {}
    for m in MODULER:
        with open(os.path.join(MAPPE, f"{m}.py"), encoding="utf-8") as f:
            tre = ast.parse(f.read())
        for x in ast.walk(tre):
            if isinstance(x, ast.Call) and ast.unparse(x.func) in SKRIVER and x.args:
                args = x.args[:1] if ast.unparse(x.func) != "print" else x.args
                for linje in " ".join(mønster(a) for a in args).split("\n"):
                    linje = re.sub(f"{HULL}+", HULL, linje).strip()
                    if re.search(r"[A-Za-zæøåÆØÅ]{2}", linje):
                        ut.setdefault(linje, (m, x.lineno))
    return ut


def beskrivelser():
    """Forklaringene i reglene for oppskrifter, og navnene i målingen: tekster som settes inn i meldingene."""
    import maaling
    import oppskrift
    ut = []
    for regler in (oppskrift.OPPSKRIFT, oppskrift.RIKE, oppskrift.SONE, oppskrift.FORBINDELSE, oppskrift.EKSTRA_VEKST,
                   oppskrift.DATAMASKIN_HJELP):
        ut += [b for _, b, _ in regler.values()]
    return list(dict.fromkeys(ut + [n for n, _ in maaling.TETTHET]))


OPPSKRIFTER = {"duell": "duel", "duell_under": "duel_underground", "fire_riker": "four_realms", "ring": "ring",
               "seks_riker": "six_realms", "seks_spillere": "six_players",
               "seks_spillere_sterk_midte": "six_players_strong_middle", "spredt": "scattered", "tett": "close_quarters"}


def mangler():
    """Meldinger uten oversettelse, og engelske oppskrifter som ikke lenger er lik den norske."""
    import sprak
    ut = [f"uten oversettelse i sprak.py: {l.replace(HULL, '{}')}" for l in [*meldinger(), *beskrivelser()]
          if l.replace(HULL, "{}") not in sprak.MELDINGER]
    rot = os.path.dirname(MAPPE)
    for no, en in OPPSKRIFTER.items():
        norsk = os.path.join(rot, "oppskrifter", no + ".json")
        if not os.path.exists(norsk):           # den delte utgaven har bare recipes\\
            continue
        with open(norsk, encoding="utf-8") as f:
            a = json.load(f)
        with open(os.path.join(rot, "recipes", en + ".json"), encoding="utf-8") as f:
            b = sprak.til_norsk(json.load(f))
        for k in ("navn", "beskrivelse"):
            a.pop(k), b.pop(k)
        if a != b:
            ut.append(f"recipes/{en}.json er ikke lik oppskrifter/{no}.json")
    with open(GUIDE, encoding="utf-8") as f:
        if f.read() != guide():
            ut.append("docs/recipes.md er utdatert; kjør: py verktoy/test_sprak.py --guide")
    return ut


GUIDE = os.path.join(os.path.dirname(MAPPE), "docs", "recipes.md")


def guide():
    """docs/recipes.md med tabellene laget på nytt fra reglene i oppskrift.py."""
    import oppskrift
    import sprak
    en = lambda x: sprak.NØKLER.get(x, x)
    deler = {"recipe": oppskrift.OPPSKRIFT, "zone": oppskrift.SONE, "connection": oppskrift.FORBINDELSE,
             "realm": oppskrift.RIKE, "growth": oppskrift.EKSTRA_VEKST, "help": oppskrift.DATAMASKIN_HJELP}
    with open(GUIDE, encoding="utf-8") as f:
        tekst = f.read()
    for navn, regler in deler.items():
        rader = ["| Key | Value |", "|---|---|"]
        rader += [f"| `{en(k)}`{' (required)' if må else ''} | {sprak.MELDINGER.get(b, b)} |"
                  for k, (må, b, _) in regler.items()]
        start, slutt = f"<!-- keys: {navn} -->\n", "<!-- end -->"
        a = tekst.index(start) + len(start)
        tekst = tekst[:a] + "\n".join(rader) + "\n" + tekst[tekst.index(slutt, a):]
    return tekst


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if "--guide" in sys.argv:
        ny = guide()
        with open(GUIDE, "w", encoding="utf-8") as f:
            f.write(ny)
    feil = mangler()
    print("\n".join(feil) or "OK    ordlista er hel")
    sys.exit(1 if feil else 0)
