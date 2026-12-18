"""Heroes4-MapMaker: random map generator for Heroes of Might and Magic IV (Winds of War).

    py h4map.py setup                                   read your own copy of the game (once, about a minute)
    py h4map.py recipes                                 list the map forms
    py h4map.py make scattered --name "My first map"    make a map in output\\
    py h4map.py check output\\*.h4c                      check finished map files
    py h4map.py measure output\\*.h4c                    compare maps with the game's own maps
    py h4map.py check-recipe my_recipe.json             check a recipe of your own
    py h4map.py test                                    test that the generator works on this computer

This file is the English front end. The engine itself lives in verktoy\\ ("tools") and is written in Norwegian;
verktoy\\sprak.py holds the dictionary between the two.
"""
import argparse
import glob
import json
import os
import re
import platform
import sys
import traceback

ROOT = os.path.dirname(os.path.abspath(__file__))
os.environ["HEROES4_LANG"] = "en"          # read by the engine when it is imported
sys.path.insert(0, os.path.join(ROOT, "verktoy"))
import sprak  # noqa: E402

SIZES = (152, 228, 304)


class English:
    """Stands in for stdout: translates what the engine prints, line by line.
    With a log file, everything goes there and the screen only gets the lines that match `show`."""

    def __init__(self, screen, log=None, show=None):
        self.screen, self.log, self.show, self.rest = screen, log, show, ""

    def write(self, text):
        *lines, self.rest = (self.rest + text).split("\n")
        for line in lines:
            line = sprak.oversett(line)
            if self.log:
                self.log.write(line + "\n")
                self.log.flush()
            if self.show is None or self.show.match(line):
                self.screen.write(line + "\n")
        self.screen.flush()
        return len(text)

    def flush(self):
        self.screen.flush()


def files(patterns):
    """The files behind the patterns (PowerShell and cmd do not expand *.h4c themselves)."""
    found = [f for p in patterns for f in (sorted(glob.glob(p)) or [p])]
    missing = [f for f in found if not os.path.isfile(f)]
    if missing:
        raise SystemExit("no such file: " + ", ".join(missing))
    return found


def need_data():
    if not os.path.isdir(os.environ.get("HEROES4_DATA") or os.path.join(ROOT, "data")):
        raise SystemExit("The game has not been read yet. Run this first: py h4map.py setup")


def recipe_path(name):
    """A recipe by file name, or by the short name of one in recipes\\ ("scattered")."""
    for path in (name, os.path.join(ROOT, "recipes", name + ".json")):
        if os.path.isfile(path):
            return path
    raise SystemExit(f'There is no recipe "{name}". These come with the program:\n  ' + "\n  ".join(recipe_names()))


def recipe_names():
    return [os.path.basename(f)[:-5] for f in sorted(glob.glob(os.path.join(ROOT, "recipes", "*.json")))]


def check_text(what, text):
    """The game's files only hold Western European letters."""
    try:
        text.encode("latin-1")
    except UnicodeEncodeError as e:
        raise SystemExit(f"{what} contains {text[e.start]!r}, which Heroes 4 cannot show")


def check_name(name):
    """The name becomes a file name, so Windows must accept it."""
    if not name.strip(" ."):
        raise SystemExit("The map needs a name")
    if (re.search(r'[<>:"/\\|?*\x00-\x1f]', name) or name != name.strip(" .")
            or re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", name)):
        raise SystemExit(f'"{name}" cannot be used as a file name')


def cmd_setup(a):
    import oppsett
    sys.stdout.show = re.compile(r"\[\d|Reading|Done")          # the tools also print tables of no use here
    oppsett.main(["--spill", a.game] if a.game else [])
    sys.stdout.show = None
    print('Now make a map: py h4map.py make duel --name "My first map"')


def cmd_recipes(a):
    for name in recipe_names():
        with open(os.path.join(ROOT, "recipes", name + ".json"), encoding="utf-8") as f:
            r = json.load(f)
        players = sum(z["type"] == "player" for z in r["zones"])
        levels = 2 if any(z.get("under") for z in r["zones"]) else 1
        print(f"{name}  ({players} players, {levels} level{'s'[:levels - 1]}, size {r.get('min_size', 152)} or larger)")
        print(f"    {r['description']}\n")


def cmd_make(a):
    need_data()
    check_name(a.name)
    import h4c
    import maaling
    import motor
    import stier
    try:
        recipe = motor.les_oppskrift(recipe_path(a.recipe))
    except motor.Feil as e:
        raise SystemExit(str(e))
    check_text("The name", a.name)
    check_text("The title", a.title or "")
    check_text("The recipe", recipe["navn"] + recipe.get("beskrivelse", ""))
    target = stier.ut(a.name + ".h4c")
    for path in (target, stier.arbeid("x")):
        os.makedirs(os.path.dirname(path), exist_ok=True)
    if h4c.finnes(target):
        raise SystemExit(f"{h4c.finnes(target)} already exists; choose another name (finished maps are never overwritten)")
    size = a.size or max(152, recipe.get("minste_størrelse", 0))
    seed = motor.første_ledige_frø() if a.seed is None else a.seed
    logfile = stier.arbeid(a.name.replace(" ", "_") + ".log")
    print(f"Making \"{a.name}\": {recipe['navn']}, size {size}, seed {seed}")
    screen = sys.stdout.screen
    with open(logfile, "w", encoding="utf-8") as log:
        log.write(f"form {a.recipe}, size {size}, seed {seed}, Python {platform.python_version()}, {platform.platform()}\n")
        sys.stdout = English(screen, log, None if a.details else re.compile(r"\[ *\d+:\d\d\]"))
        try:
            motor.lag(recipe, seed, size, a.name, a.title, gjenbruk=a.seed is not None)
            report = maaling.rapport(target)
            print(report)
        except SystemExit as e:
            log.write(sprak.oversett(str(e.code)) + "\n")
            raise
        except Exception as e:
            # the log is meant to be sent with a report, so it does not say where on the disk the program lies
            log.write(traceback.format_exc().replace(ROOT + os.sep, ""))
            raise SystemExit(f"Something went wrong inside the generator ({type(e).__name__}). This is a bug: please report it "
                             f"and include this file:\n{logfile}")
        finally:
            sys.stdout = English(screen)
    if not a.details:
        print("\n" + report)
    print(f"\nThe map:     {target}\nIts picture: {stier.arbeid(a.name.replace(' ', '_') + '.png')}\nDetails:     {logfile}")
    print(f"Copy the map to {stier.KARTMAPPE} to play it.")


def cmd_check(a):
    import kontroll
    return kontroll.main(files(a.files))


def cmd_measure(a):
    need_data()
    import maaling
    for f in files(a.files):
        print(maaling.rapport(f) + "\n")


def cmd_check_recipe(a):
    import oppskrift
    bad = 0
    for f in files(a.files):
        try:
            oppskrift.les(f)
            print(f"OK    {f}")
        except oppskrift.Feil as e:
            bad += 1
            print(e)
    return bad


def cmd_test(a):
    if not a.setup:
        need_data()
    import test_alt
    return test_alt.main(a.all, a.setup, a.seed)


def main():
    ap = argparse.ArgumentParser(prog="h4map.py", description="Heroes4-MapMaker: random maps for Heroes of Might and Magic IV "
                                                              "(Winds of War).")
    sub = ap.add_subparsers(dest="command", required=True, metavar="command")

    p = sub.add_parser("setup", help="read your own copy of the game (once)")
    p.add_argument("--game", help="the folder the game is installed in, if it is not found by itself")
    p.set_defaults(run=cmd_setup)

    p = sub.add_parser("recipes", help="list the map forms")
    p.set_defaults(run=cmd_recipes)

    p = sub.add_parser("make", help="make a map")
    p.add_argument("recipe", help="a map form, such as duel or scattered (see: recipes), or a recipe file")
    p.add_argument("--name", required=True, help="file name of the map, and its title in the game")
    p.add_argument("--title", help="title in the game, if it should differ from the file name")
    p.add_argument("--seed", type=int, help="the same seed gives the same map (default: one you have not used)")
    p.add_argument("--size", type=int, choices=SIZES, help="default: the smallest size that suits the map form")
    p.add_argument("--details", action="store_true", help="show everything the engine reports")
    p.set_defaults(run=cmd_make)

    for name, run, text in (("check", cmd_check, "check finished map files"),
                            ("measure", cmd_measure, "compare maps with the game's own maps"),
                            ("check-recipe", cmd_check_recipe, "check recipe files")):
        p = sub.add_parser(name, help=text)
        p.add_argument("files", nargs="+")
        p.set_defaults(run=run)

    p = sub.add_parser("test", help="test that the generator works on this computer (a few minutes)")
    p.add_argument("--all", action="store_true", help="every map form, also the slow ones")
    p.add_argument("--setup", action="store_true", help="also read the game again (your data folder is not touched)")
    p.add_argument("--seed", type=int, default=1, help="the seed of the test maps (default: 1)")
    p.set_defaults(run=cmd_test)

    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    sys.stdout = English(sys.stdout)
    try:
        bad = a.run(a)
    except SystemExit as e:
        if not isinstance(e.code, str):
            raise
        sys.exit(sprak.oversett(e.code))
    except KeyboardInterrupt:
        sys.exit("stopped")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
