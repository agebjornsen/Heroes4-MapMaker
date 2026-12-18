# Heroes4-MapMaker

A random map generator for **Heroes of Might and Magic IV** (Winds of War). It makes finished `.h4c` maps that you copy
into the game's `maps` folder and play: towns, heroes, guarded mines and treasure, roads, seas with shipyards, portals,
and caves below.

![Overview of a generated map](docs/scattered.png)

*A "Scattered" map, 228x228. Red: towns. Yellow: mines. White: buildings and loose items. Black: monsters.*

- **Nine map forms**, from a two-player duel to six realms with bridges, canals and an underground.
- **Learned from the game's own maps.** The generator measures the maps that come with the game and uses them as its
  guide for what stands where and how much there is of everything.
- **Everything can be reached.** Every map is checked before it is saved: towns, mines, dwellings and shipyards can be
  reached, and boats can sail to every sea.
- **Help for the computer players.** In most forms they get extra growth and resources and weaker guards at home, so
  they put up more of a fight.
- **Your own map forms.** A form is a small text file. See [docs/recipes.md](docs/recipes.md).

## What you need

- Windows, and your own copy of **Heroes IV Complete** (with Winds of War). No game files are included here; the
  generator reads them from your copy.
- **Python 3** from [python.org](https://www.python.org/downloads/). Nothing else has to be installed.

So far this has only been tested with the GOG edition and Python 3.14. Other editions and somewhat older versions of
Python 3 may well work; please tell us how it goes.

## Getting started

1. Download this project (the green **Code** button, then **Download ZIP**) and unpack it.
2. Open the folder in File Explorer, type `powershell` in the address bar and press Enter.
3. Let the generator read your copy of the game. You do this once, and it takes a minute or two:

   ```
   py h4map.py setup
   ```

   If it does not find the game by itself, say where it is:

   ```
   py h4map.py setup --game "D:\Games\Heroes 4"
   ```

   The game folder is only read, never changed.

4. Make a map:

   ```
   py h4map.py make duel --name "My first map"
   ```

5. Copy `output\My first map.h4c` into the `maps` folder of the game. The command prints the full path. Start the game
   and pick the map as a single scenario.

If Windows does not know the command `py`, try `python` instead.

## The map forms

| Form | Players | Size | Underground | What it is | Time |
|---|---|---|---|---|---|
| `duel` | 2 | 152 | | Two home zones and a middle to fight over | under 1 min |
| `duel_underground` | 2 | 152 | yes | The duel, with caves and a rich deep below | 1 min |
| `ring` | 4 | 152 | | A ring around a rich middle, lakes between neighbours | 1 min |
| `close_quarters` | 4 | 152 | | Packed together, so players meet early | 1 min |
| `six_players` | 6 | 152 | | A ring of six with four neutral towns | 1-2 min |
| `six_players_strong_middle` | 6 | 152 | | The same, with more help for the computer players | 1-2 min |
| `scattered` | 4 | 228 | yes | Four continents around a sea, with boats and portals | 2-3 min |
| `four_realms` | 4 | 228 | yes | Four landscapes divided by water around a central island | 2-3 min |
| `six_realms` | 6 | 304 | yes | A huge map with bridges, canals and portals | 20 min to over an hour |

The sizes are the smallest that each form is made for, and also the default. In `duel` and `duel_underground` both
sides can be played by people. The other forms are made for one person against the computer.

`py h4map.py recipes` prints the list with longer descriptions.

## Commands

| Command | What it does |
|---|---|
| `py h4map.py setup` | Reads your copy of the game and makes the `data` folder |
| `py h4map.py recipes` | Lists the map forms |
| `py h4map.py make FORM --name "Name"` | Makes a map |
| `py h4map.py check output\*.h4c` | Checks finished map files for known problems |
| `py h4map.py measure output\*.h4c` | Compares maps with the game's own maps |
| `py h4map.py check-recipe my_form.json` | Checks a map form of your own |
| `py h4map.py test` | Tests that everything works on your computer. Takes a few minutes and leaves nothing behind |

Options for `make`:

| Option | Meaning |
|---|---|
| `--name` | File name, and the title in the game. Must be new: finished maps are never overwritten |
| `--title` | Title in the game, if it should differ from the file name |
| `--seed` | A number that decides the map. By default the generator picks one you have not used |
| `--size` | 152, 228 or 304 |
| `--details` | Shows everything the generator reports |

The same form, size and seed give the same map, as long as the game files and the version of the generator are the
same. The generator never picks a seed twice by itself, but you can ask for any seed again with `--seed`. To share a map,
send the `.h4c` file.

## When a map is made

It is normal to see lines such as `only 3 of 4 shipyards found room by the sea; trying another layout`. The generator
starts over with a new seed until the layout works. For `six_realms` a late restart can add 25 minutes or more.

At the end you get a comparison with the game's own maps. "Too much" and "too little" are not errors. They only show
where the map differs from what is usual.

| Folder or file | What is in it |
|---|---|
| `output` | The finished maps |
| `work` | A picture of each map and a log with the details. The pictures show the whole map, so look at them only if you do not mind spoilers |
| `data` | What was read from your game. To build it again, rename the folder and run `setup` |
| `maplog.tsv` | The maps you have made, with their seeds |

## If something goes wrong

| What you see | What to do |
|---|---|
| `Could not find Heroes 4` | Run `setup` with `--game` and the folder that contains `heroes4.exe` |
| `lacks files that are needed` | The game must be the Complete edition, with Winds of War |
| `Something went wrong inside the generator` | This is a bug. Please report it and include the log file it names |
| `found no layout that works` | Try again with another `--seed` |
| `already exists` | Choose another `--name` |
| The map is not in the game's list | Check that the file is in the `maps` folder of the game, and run `check` on it |
| The game crashes, or something cannot be reached | Please report it, see below |

If nothing seems to work, run `py h4map.py test --setup` and include what it prints in your report.

When you report a problem, please include the map file, its log from `work`, which edition of the game you have, and
whether you use a mod such as Equilibris. If it happened while playing, say roughly where on the map.

Report problems under **Issues** at the top of the project's GitHub page.

## Contributing

Reports from people who play the maps are the most useful help: what was fun, what was too easy or too hard, and what
looked wrong. New map forms are welcome too.

Pull requests are welcome. The generator is developed in a separate folder with private notes and test maps, so an
accepted change is added there first and reaches this page with the next update. For anything large, please open an
issue first.

Two tests do not need the game, and GitHub runs them on every change: `py verktoy/test_sprak.py` (is every message
translated?) and `py verktoy/test_uten_spill.py`. Please also run `py h4map.py test`, which does need the game.

## Known limits

- The maps are for Winds of War only, not for the original game or Gathering Storm.
- There are more level 3 monsters and fewer of level 2 than in the game's own maps.
- The computer players are the game's own. The generator can give them help, but not make them smarter.
- There are no stories, quests or special victory conditions. You can add them in the game's campaign editor.
- The commands are in English, but the code itself and its comments are in Norwegian. Some comments refer to
  working notes that are not included here.

## Thanks

- [hommiv-remake-macos](https://github.com/Anbrose/hommiv-remake-macos), whose description of the map format was a great
  help.
- The people behind the maps that come with the game, which this generator learned from.
- The Heroes community at [Celestial Heavens](https://www.celestialheavens.com), for keeping Heroes IV alive.

## License

[MIT](LICENSE): you may use, change and share the generator freely, as long as the license text goes with it. The
license covers the generator, not Heroes IV or anything that belongs to the game.

This is a hobby project by a fan. It is not connected with or approved by Ubisoft. Heroes of Might and Magic is a
trademark of its owner.
