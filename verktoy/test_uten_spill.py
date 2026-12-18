"""Prøver som ikke trenger spillet, så de også kan kjøres på GitHub: valg av frø, navn på kart, loggen når noe går galt,
og skadede kartfiler.

    py verktoy/test_uten_spill.py        # kode 0 når alt er i orden
"""
import contextlib
import io
import os
import sys
import tempfile
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def prøv_frø():
    import motor
    feil = []
    with tempfile.TemporaryDirectory() as tmp:
        for brukt, ventet in (((), 1), ((1, 2), 3), ((3001,), 2), ((1, 9002, 3), 4), (range(1, 1001), 1001)):
            sti = os.path.join(tmp, f"logg{ventet}_{len(brukt)}.tsv")
            for f in brukt:
                motor.logg_kart("x", "Duell", 152, f, sti)
            if motor.første_ledige_frø(sti) != ventet:
                feil.append(f"first unused seed after {list(brukt)[:5]}: {motor.første_ledige_frø(sti)}, not {ventet}")
    return feil


def prøv_gjenbruk():
    """Et frø brukeren ber om selv, gir samme oppsett uansett hva som står i kartloggen."""
    import motor
    import oppskrift
    import stier
    o = oppskrift.les(stier.rot(os.path.join("recipes", "duel.json")))
    prøvd = []

    def late_som(_, frø, *resten):
        prøvd.append(frø)
        if frø < 2000:
            raise motor.Umulig("x")
    gamle = motor._lag, motor.brukte_frø
    motor._lag, motor.brukte_frø = late_som, lambda *a: {7: "A", 1007: "B", 2007: "C"}
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            motor.lag(o, 7, 152, "x", gjenbruk=True)
            try:
                motor.lag(o, 7, 152, "x")
                return ["a used seed was accepted without being asked for"]
            except SystemExit:
                pass
    finally:
        motor._lag, motor.brukte_frø = gamle
    return [] if prøvd == [7, 1007, 2007] else [f"a seed that was asked for tried {prøvd}"]


def prøv_navn():
    import h4map
    feil = []
    for navn, lov in (("My first map", True), ("Map 2.1", True), ("Console", True), ("", False), ("  ", False),
                      ("a/b", False), ("a\tb", False), ("CON", False), ("nul.x", False), ("x.", False)):
        try:
            h4map.check_name(navn)
            godtatt = True
        except SystemExit:
            godtatt = False
        if godtatt != lov:
            feil.append(f"the name {navn!r} was {'accepted' if godtatt else 'refused'}")
    return feil


def prøv_logg():
    """En feil inne i motoren skal stå i loggen, uten stien til brukerens mappe."""
    import h4map
    import motor
    import stier

    def krasj(*a, **k):
        raise RuntimeError("boom")
    gamle = motor.lag, stier.ut, stier.arbeid, h4map.need_data, sys.stdout
    with tempfile.TemporaryDirectory() as tmp:
        motor.lag, h4map.need_data = krasj, lambda: None
        stier.ut = stier.arbeid = lambda navn: os.path.join(tmp, navn)
        sys.stdout = h4map.English(io.StringIO())
        try:
            h4map.cmd_make(types.SimpleNamespace(recipe="duel", name="x", title=None, seed=1, size=None, details=False))
            return ["a crash was not reported"]
        except SystemExit as e:
            melding = str(e.code)
        finally:
            motor.lag, stier.ut, stier.arbeid, h4map.need_data, sys.stdout = gamle
        with open(os.path.join(tmp, "x.log"), encoding="utf-8") as f:
            logg = f.read()
    feil = [] if "boom" in logg and "Traceback" in logg else ["the log does not say what went wrong"]
    if h4map.ROOT in logg:
        feil.append("the log gives away where the program lies")
    return feil + ([] if "x.log" in melding else ["the message does not name the log file"])


def prøv_skadet():
    """Et kart som er kuttet av hvor som helst, skal gi en feil og ikke krasje kontrollen."""
    import kart
    import kartstart
    import kontroll
    start = kartstart.lag_start(76, 1, [kartstart.Spiller(0), kartstart.Spiller(1, False)], "Test", "Test")
    d = start + bytes(4) + kart.Kart(76).terrengdata(myke=False) + kartstart.høydedata(76, 1)
    feil = []
    for n in [*range(len(start) + 30), len(d) // 2, len(d) - 1]:
        try:
            if not kontroll.sjekk_data(d[:n])[0]:
                feil.append(f"a map cut after {n} bytes was accepted")
        except Exception as e:
            feil.append(f"a map cut after {n} bytes: {type(e).__name__}")
    return feil[:5]


def mangler():
    return [f for prøve in (prøv_frø, prøv_gjenbruk, prøv_navn, prøv_logg, prøv_skadet) for f in prøve()]


if __name__ == "__main__":
    feil = mangler()
    print("\n".join(feil) or "OK    seeds, names, logs and damaged files")
    sys.exit(1 if feil else 0)
