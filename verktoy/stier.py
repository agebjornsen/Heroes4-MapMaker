"""Mappene prosjektet bruker, så verktøyene virker uansett hvilken mappe de startes fra.

ROT er prosjektmappen (mappen over verktoy\\). sjekk_uendret.py kopierer verktoy\\ til en midlertidig mappe, og da
blir den midlertidige mappen ROT, så ingenting i det ekte prosjektet blir rørt.
"""
import os

import sprak

ROT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UTMAPPE, ARBEIDSMAPPE = ("output", "work") if sprak.ENGELSK else ("ut", "arbeid")
MAPPEFILER = [os.path.join(ROT, n) for n in ("spillmappe.txt", "game_folder.txt")]   # ikke i git
MAPPEFIL = MAPPEFILER[sprak.ENGELSK]                 # skrives av oppsett.py --spill
VANLIGE_MAPPER = (r"C:\Program Files (x86)\GOG Galaxy\Games\HoMM 4 Complete",
                  r"C:\GOG Games\HoMM 4 Complete",
                  r"C:\GOG Games\Heroes of Might and Magic 4 Complete")


def er_spillmappe(mappe):
    return os.path.isfile(os.path.join(mappe, "Data", "heroes4.h4r")) and os.path.isdir(os.path.join(mappe, "maps"))


def _finn_spillmappe():
    """Miljøvariabelen HEROES4_MAPPE, så spillmappe.txt, så de vanlige stedene."""
    if os.environ.get("HEROES4_MAPPE"):
        return os.environ["HEROES4_MAPPE"]
    for fil in (MAPPEFIL, *MAPPEFILER):
        if os.path.exists(fil):
            with open(fil, encoding="utf-8") as f:
                return f.read().strip()
    return next((m for m in VANLIGE_MAPPER if er_spillmappe(m)), VANLIGE_MAPPER[0])


SPILLMAPPE = _finn_spillmappe()                      # bare for lesing
DATAMAPPE = os.environ.get("HEROES4_DATA") or os.path.join(ROT, "data")
KARTMAPPE = os.path.join(SPILLMAPPE, "maps")


def data(navn):
    """En fil i data\\ (det som er lært fra spillets filer)."""
    return os.path.join(DATAMAPPE, navn)


def ut(navn):
    """En fil i ut\\ (ferdige kart); output\\ i den engelske utgaven."""
    return os.path.join(ROT, UTMAPPE, navn)


def arbeid(navn):
    """En fil i arbeid\\ (mellomfiler og kartbilder); work\\ i den engelske utgaven."""
    return os.path.join(ROT, ARBEIDSMAPPE, navn)


def rot(navn):
    """En fil rett i prosjektmappen."""
    return os.path.join(ROT, navn)
