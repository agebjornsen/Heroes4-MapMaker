"""Kontroll av en ferdig kartfil, før den blir testet i spillet.

Leser kartdataene på nytt, uavhengig av motoren, og sjekker det vi vet at spillet krever. Hver gang et kart
krasjer eller ikke vises i spillet, skal årsaken bli en ny regel her, så den samme feilen ikke kan skje igjen.

Feil (kartet skal ikke testes):
  1. Hodet: Winds of War-format, gyldig størrelse og nivåer, 2-6 spillere med ulike farger, minst ett menneske.
  2. Spillerbitene (1 << farge for hver spiller); feil her gjør at kartet ikke vises i spillets liste.
     Kart med egne seiersbetingelser har en lengre spillerblokk som ikke er forstått ennå, og regnes som feil.
  3. Objektlista kan leses, antallet stemmer, og alle objekter ligger på et nivå som finnes.
  4. Terrenget kan leses rute for rute, og høydedataene fyller resten av fila nøyaktig.
  5. Veiene: ruter med veiens midtlinje har veitypen (1-3) i terrengdataene, og veibitene har gyldig slag.
     Manglet veitypen, krasjet spillet (kart 4-6 og store kart 2-4, funnet 8. oktober 2026). Ingen av spillets
     53 Winds of War-kart bryter denne regelen.
Merknader (stopper ikke kartet, for spillets egne kart har dem også): en spiller uten starthelt.

    python verktoy/kontroll.py ut/*.h4c          # kontroller kart som allerede finnes
"""
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(__file__))
import h4c
import objekter
import terreng

STØRRELSER = (76, 152, 228, 304)
WINDS_OF_WAR = (0x1d, 2)        # (format, utvidelse)


class KartFeil(Exception):
    """Kartfila bryter en av reglene over; meldingen lister alle feilene."""


def høydelengde(s):
    midt = s / 2
    return sum(1 for r in range(s + 1) for k in range(s + 1) if abs(r - midt) + abs(k - midt) <= s / 2 + 1)


def sjekk_data(d):
    """(feil, merknader) for de utpakkede kartdataene. Ingen feil = kartet kan testes i spillet."""
    try:
        return _sjekk_data(d)
    except (struct.error, IndexError):          # dataene tar slutt midt i noe
        return ["fila er skadet eller avkortet"], []


def _sjekk_data(d):
    feil, merknader = [], []
    try:
        info = h4c.les_hode(d)
    except (struct.error, IndexError, UnicodeDecodeError) as e:
        return [f"hodet kan ikke leses: {e}"], merknader

    # 1. hodet
    s, nivåer = info["storrelse"], info["nivaaer"]
    if (info["format"], info["utvidelse"]) != WINDS_OF_WAR:
        feil.append(f"ikke Winds of War-format (format {info['format']:#x}, utvidelse {info['utvidelse']})")
    if s not in STØRRELSER:
        feil.append(f"ugyldig størrelse {s}")
    if nivåer not in (1, 2):
        feil.append(f"ugyldig antall nivåer {nivåer}")
    farger = [p[0] for p in info["spillere"]]
    if not 2 <= len(farger) <= 6:
        feil.append(f"{len(farger)} spillere; Heroes 4 tillater 2-6")
    if len(set(farger)) != len(farger) or any(f > 5 for f in farger):
        feil.append(f"spillerfargene må være ulike og 0-5: {farger}")
    if not any(p[1] for p in info["spillere"]):
        feil.append("ingen spiller kan spilles av et menneske")
    if not 0 <= info["vanskelighet"] <= 4:
        feil.append(f"ugyldig vanskelighet {info['vanskelighet']}")
    if feil:
        return feil, merknader          # resten av fila kan ikke tolkes trygt

    # 2. spillerbitene rett etter beskrivelsen
    p = info["slutt_pos"]
    n = d[p + 2]                       # antall lag: én byte per lag med fargene på laget (Tarkin 1: [15, 32])
    lagbits = list(d[p + 3:p + 3 + n])
    if d[p:p + 2] != bytes(2) or not 1 <= n <= len(farger):
        feil.append(f"spillerblokken begynner ikke med 00 00 og 1-{len(farger)} lag (egne seiersbetingelser?)")
    elif sum(lagbits) != sum(1 << f for f in farger) or any(a & b for i, a in enumerate(lagbits) for b in lagbits[i + 1:]):
        feil.append(f"lagbitene {lagbits} stemmer ikke med fargene {farger} (kartet vises ikke i spillets liste)")

    # 4. terrenget og høydedataene (leses først, fordi objektlista slutter der terrenget begynner)
    t = terreng.finn_terreng(d, s, nivåer, p)
    if t is None:
        return feil + ["terrenget kan ikke leses"], merknader
    t0, t1, ruter = t
    rest = len(d) - t1
    if rest != høydelengde(s) * nivåer:
        feil.append(f"etter terrenget er det {rest} byte; høydedataene skal være {høydelengde(s) * nivåer}")

    # 3. objektlista
    liste = objekter.finn_objektliste(d, s, p, t0)
    if liste is None:
        feil.append("objektlista kan ikke leses (antallet foran lista stemmer ikke med postene)")
        liste = []
    for o in liste:
        if o["nivaa"] >= nivåer:
            feil.append(f"{o['navn'] or 'hær'} på ({o['x']}, {o['y']}) ligger på nivå {o['nivaa']}, "
                        f"men kartet har {nivåer}")

    # merknad: en starthelt for hver spiller (motoren setter alltid en)
    eiere = {o["eier"] for o in liste if o["type"] == "army"}
    for f in farger:
        if f not in eiere:
            merknader.append(f"spiller med farge {f} har ingen starthelt")

    # 5. veiene
    felt = terreng.diamant(s)
    uten_type = feil_slag = 0
    eksempel = None
    for i, r in enumerate(ruter):
        if any(v[0] == 0 for v in r["veier"]) and r["ukjent"][0] not in (1, 2, 3):
            uten_type += 1
            eksempel = eksempel or felt[i % len(felt)]
        if any(v[0] not in (0, 1, 2, 3) for v in r["veier"]):
            feil_slag += 1
    if uten_type:
        feil.append(f"{uten_type} ruter med veiens midtlinje mangler veitypen, for eksempel {eksempel} "
                    "(spillet krasjer)")
    if feil_slag:
        feil.append(f"{feil_slag} ruter har veibiter med ugyldig slag (skal være 0-3)")
    return feil, merknader


def sjekk_fil(sti):
    """(feil, merknader) for kartfila."""
    try:
        _, d = h4c.les_fil(sti)
    except (ValueError, OSError, EOFError, zlib.error) as e:
        return [f"fila kan ikke pakkes ut: {e}"], []
    return sjekk_data(d)


def main(stier):
    """Kontroller kartfilene og skriv resultatet. Gir antallet kart med feil."""
    dårlige = 0
    for sti in stier:
        feil, merknader = sjekk_fil(sti)
        dårlige += bool(feil)
        print(("OK    " if not feil else "FEIL  ") + sti + "".join("\n  - " + f for f in feil)
              + "".join("\n  (merknad) " + m for m in merknader))
    return dårlige


if __name__ == "__main__":
    sys.exit(1 if main(sys.argv[1:]) else 0)
