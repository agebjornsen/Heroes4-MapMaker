"""Lag data-mappen fra din egen installasjon av spillet. Kjøres én gang før det første kartet.

    py verktoy/oppsett.py                              finner spillet på de vanlige stedene
    py verktoy/oppsett.py --spill "D:\\Spill\\Heroes 4"  en annen spillmappe (huskes i spillmappe.txt)
    py verktoy/oppsett.py --til arbeid/dataprove       lag filene et annet sted, f.eks. for å sammenligne

data\\ inneholder ting lest ut av spillet (byggeklosser, innganger, pynt) og skal derfor ikke deles; alle lager sin
egen. Spillmappen blir bare lest. Filene lages i en midlertidig mappe og flyttes på plass når alt har gått bra.
En data-mappe som finnes fra før, blir aldri rørt: samme frø kan gi et annet kart med nye data.
"""
import argparse
import os
import pickle
import shutil
import sys

ROT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

FILER = ("fotavtrykk.json", "innganger.json", "klosser.pkl", "helt.bin", "gjenstander.json", "trylleformler.json",
         "analyse.json", "sammenheng.json", "veier.json", "pynt.json", "innganger_rettet.json")
TRENGS = (os.path.join("maps", "Contest Maps", "Final Grounds.h4c"), os.path.join("maps", "Contest Maps", "Diaspora.h4c"),
          os.path.join("Data", "text.h4r"), os.path.join("Data", "updates.h4r"), os.path.join("Data", "storm.h4r"),
          os.path.join("Data", "x2.h4r"), os.path.join("Data", "x2_override.h4r"), "heroes4.exe")


def lag(stier):
    """Lag alle filene i stier.DATAMAPPE. Rekkefølgen betyr noe: de siste bygger på de første."""
    import analyse
    import byggeklosser
    import inngangssjekk
    import laer_pynt
    import ressurser
    import sammenheng
    import trylleformler
    import utvidelsesobjekter

    def klosser():
        samling = byggeklosser.samle()
        with open(stier.data("klosser.pkl"), "wb") as f:
            pickle.dump(samling, f)
        with open(stier.data("helt.bin"), "wb") as f:
            pickle.dump(byggeklosser.starthelt(), f)
        utvidelsesobjekter.legg_til()

    steg = [("Størrelsen på objektene", ressurser.lag_tabell), ("Innganger", ressurser.innganger),
            ("Byggeklosser", klosser), ("Gjenstander", ressurser.lag_gjenstander),
            ("Trylleformler", trylleformler.lag_tabell), ("Måler spillets kart", analyse.main),
            ("Hvor ting pleier å stå", sammenheng.main), ("Veier og pynt", laer_pynt.main),
            ("Retter innganger", inngangssjekk.innganger_rettet)]
    for i, (tekst, gjør) in enumerate(steg, 1):
        print(f"[{i}/{len(steg)}] {tekst} ...", flush=True)
        gjør()


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    a = argparse.ArgumentParser(description="Lag data-mappen fra din egen installasjon av Heroes 4.")
    a.add_argument("--spill", help="mappen spillet er installert i")
    a.add_argument("--til", help="lag filene i denne mappen i stedet for data")
    valg = a.parse_args(argv)

    mål = os.path.abspath(valg.til or os.path.join(ROT, "data"))
    if os.path.exists(mål):
        sys.exit(f"{mål} finnes allerede og blir ikke rørt. Gi den et annet navn hvis du vil lage den på nytt.")
    midlertidig = mål + ".lages"
    # stier leser disse når den importeres, derfor settes de først
    os.environ["HEROES4_DATA"] = midlertidig
    if valg.spill:
        os.environ["HEROES4_MAPPE"] = os.path.abspath(valg.spill)
    import stier
    if not stier.er_spillmappe(stier.SPILLMAPPE):
        sys.exit(f"Fant ikke Heroes 4 i {stier.SPILLMAPPE}.\nSi hvor spillet ligger: "
                 'py verktoy/oppsett.py --spill "C:\\mappen\\til\\spillet"')
    mangler = [f for f in TRENGS if not os.path.exists(os.path.join(stier.SPILLMAPPE, f))]
    if mangler:
        sys.exit(f"Spillet i {stier.SPILLMAPPE} mangler filer som trengs (Complete-utgaven med Winds of War):\n  "
                 + "\n  ".join(mangler))
    import byggeklosser
    print(f"Leser spillet i {stier.SPILLMAPPE} ({len(byggeklosser.spillets_kart())} av spillets kart)")

    if os.path.exists(midlertidig):         # rest etter et avbrutt oppsett, laget av denne kommandoen
        shutil.rmtree(midlertidig)
    os.makedirs(midlertidig)
    lag(stier)
    borte = [f for f in FILER if not os.path.exists(os.path.join(midlertidig, f))]
    if borte:
        sys.exit(f"Oppsettet ble ikke ferdig, disse filene mangler: {', '.join(borte)}")
    os.rename(midlertidig, mål)
    if valg.spill:
        with open(stier.MAPPEFIL, "w", encoding="utf-8") as f:
            f.write(stier.SPILLMAPPE)
    for mappe in (stier.UTMAPPE, stier.ARBEIDSMAPPE):
        os.makedirs(os.path.join(ROT, mappe), exist_ok=True)
    print(f"Ferdig: {mål}")


if __name__ == "__main__":
    main()
