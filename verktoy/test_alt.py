"""Prøv hele motoren med én kommando, før noe deles eller etter en endring.

    py h4map.py test                 # de raske kartformene (noen minutter)
    py h4map.py test --all           # alle kartformene i recipes\\ (Seks riker tar et kvarter eller mer)
    py h4map.py test --setup         # lag også data på nytt fra spillet, i stedet for å bruke data\\ som den er

Hver prøve skjer i sin egen kopi av programmet i en midlertidig mappe, med de samme kommandoene som en bruker skriver.
Ingenting i prosjektet eller spillet blir rørt, og ingen frø blir brukt opp. Krever spillet, så testen kan ikke kjøres
på GitHub (spillets filer kan ikke ligge der).

Sjekker at ordlista og guiden er hele, at oppskriftene er gyldige, at feil i en oppskrift blir oppdaget, at kartene blir
laget og består kontrollen (kontroll.py), at samme frø gir samme kart, og at et ferdig kart ikke blir skrevet over.
Om kartet er morsomt, og om spillet viser det riktig, må prøves i spillet.
"""
import concurrent.futures
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

import kontroll
import stier
import test_sprak
import test_uten_spill

RASKE = ["duel", "duel_underground", "ring", "scattered"]     # land, under jorden, innsjøer, og hav med kanaler
TREGE = ["six_realms"]                                        # startes først når alle prøves
FRØ = 1
LENGST = 90 * 60                                              # sekunder før et kart regnes som hengt


def kopi(tmp, navn):
    """En egen kopi av programmet, uten kart, logg og data."""
    mappe = os.path.join(tmp, navn)
    os.makedirs(mappe)
    for x in ("verktoy", "recipes"):
        shutil.copytree(stier.rot(x), os.path.join(mappe, x), ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(stier.rot("h4map.py"), mappe)
    return mappe


def kjør(mappe, data, *arg):
    """Kjør h4map.py slik en bruker gjør. Gir (kode, det som ble skrevet)."""
    miljø = {**os.environ, "HEROES4_DATA": data, "HEROES4_MAPPE": stier.SPILLMAPPE, "PYTHONIOENCODING": "utf-8"}
    if arg[0] == "setup":                       # oppsettet skal legge data i kopien, som hos en ny bruker
        del miljø["HEROES4_DATA"]
    try:
        r = subprocess.run([sys.executable, "h4map.py", *arg], cwd=mappe, env=miljø, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=LENGST)
    except subprocess.TimeoutExpired:
        return -1, f"stopped after {LENGST // 60} minutes"
    return r.returncode, r.stdout.decode("utf-8", "replace")


def kort(tekst):
    """Slutten av det som ble skrevet, nok til å se hva som gikk galt."""
    return " / ".join(l.strip() for l in tekst.strip().split("\n")[-3:])[-400:]


def prøv_ordliste(tmp, data):
    return test_sprak.mangler()


def prøv_uten_spill(tmp, data):
    return test_uten_spill.mangler()


def prøv_oppskrifter(tmp, data):
    mappe = kopi(tmp, "recipes")
    kode, tekst = kjør(mappe, data, "check-recipe", os.path.join("recipes", "*.json"))
    feil = [kort(tekst)] if kode else []
    with open(os.path.join(mappe, "recipes", "duel.json"), encoding="utf-8") as f:
        o = json.load(f)
    o["sizee"] = 1
    o["connections"].pop()
    with open(os.path.join(mappe, "broken.json"), "w", encoding="utf-8") as f:
        json.dump(o, f)
    kode, tekst = kjør(mappe, data, "check-recipe", "broken.json")
    if kode != 1 or "sizee" not in tekst or "home2" not in tekst:
        feil.append("errors in a recipe are not found: " + kort(tekst))
    return feil


def lag_kart(tmp, data, form, mappenavn, frø):
    """(feil, stien til kartet) for ett kart laget i sin egen kopi."""
    mappe = kopi(tmp, mappenavn)
    kode, tekst = kjør(mappe, data, "make", form, "--name", "Test map", "--seed", str(frø))
    sti = os.path.join(mappe, "output", "Test map.h4c")
    if kode or not os.path.exists(sti):
        return [kort(tekst)], sti
    return kontroll.sjekk_fil(sti)[0], sti


def prøv_samme_frø(tmp, data, frø):
    """Samme frø to ganger gir samme kart, og et kart til med samme navn blir nektet uten at det første endres."""
    filer = []
    for n in ("same1", "same2"):
        feil, sti = lag_kart(tmp, data, "duel", n, frø)
        if feil:
            return feil
        with open(sti, "rb") as f:
            filer.append(f.read())
    feil = [] if filer[0] == filer[1] else ["the same seed gave two different maps"]
    kode, tekst = kjør(os.path.join(tmp, "same1"), data, "make", "duel", "--name", "Again", "--seed", str(frø))
    sti = os.path.join(tmp, "same1", "output", "Again.h4c")
    if kode or not os.path.exists(sti):
        feil.append("a used seed cannot be used again: " + kort(tekst))
    kode, _ = kjør(os.path.join(tmp, "same1"), data, "make", "duel", "--name", "Test map")
    with open(os.path.join(tmp, "same1", "output", "Test map.h4c"), "rb") as f:
        if not kode or f.read() != filer[0]:
            feil.append("a finished map was overwritten")
    return feil


def main(alle=False, oppsett=False, frø=FRØ):
    """Kjør prøvene og skriv resultatet. Gir antallet som feilet."""
    start = time.monotonic()
    former = sorted(f[:-5] for f in os.listdir(stier.rot("recipes")) if f.endswith(".json")) if alle else RASKE
    former = sorted(former, key=lambda f: f not in TREGE)
    feilet = 0

    def vis(navn, feil):
        nonlocal feilet
        feilet += bool(feil)
        t = int(time.monotonic() - start)
        print(f"{'FAIL' if feil else 'OK  '}  {t // 60:3d}:{t % 60:02d}  {navn}" + "".join(f"\n      {f}" for f in feil),
              flush=True)

    with tempfile.TemporaryDirectory(prefix="h4map_test_", ignore_cleanup_errors=True) as tmp:
        data = stier.DATAMAPPE
        if oppsett:
            mappe = kopi(tmp, "setup")
            kode, tekst = kjør(mappe, data, "setup")
            data = os.path.join(mappe, "data")
            vis("setup reads the game", [kort(tekst)] if kode or not os.path.isdir(data) else [])
            if feilet:
                return feilet
        prøver = [("dictionary and guide are complete", prøv_ordliste, ()),
                 ("seeds, names, logs and damaged files", prøv_uten_spill, ()), ("recipes", prøv_oppskrifter, ())]
        prøver += [(f"map: {f}", lambda t, d, f, frø: lag_kart(t, d, f, "map_" + f, frø)[0], (f, frø)) for f in former]
        prøver += [("same seed, same map; nothing overwritten", prøv_samme_frø, (frø,))]
        arbeidere = max(1, min(6, (os.cpu_count() or 2) // 2))
        with concurrent.futures.ThreadPoolExecutor(arbeidere) as ex:
            jobber = {ex.submit(f, tmp, data, *arg): navn for navn, f, arg in prøver}
            for j in concurrent.futures.as_completed(jobber):
                try:
                    feil = j.result()
                except Exception as e:
                    feil = [f"{type(e).__name__}: {e}"]
                vis(jobber[j], feil)
        antall = len(prøver) + oppsett
    print(f"\n{antall - feilet} of {antall} tests passed")
    return feilet
