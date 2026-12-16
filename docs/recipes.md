# Making your own map forms

A map form is a recipe: a text file in JSON format that says which zones the map has and how they are connected. The
generator does the rest. The nine forms in the `recipes` folder are ordinary recipes, so the easiest way to begin is to
copy the one that is closest to what you want and change it.

## A small example

Save this as `triangle.json` next to `h4map.py`:

```json
{
  "name": "Triangle",
  "description": "Three players around a neutral town.",
  "difficulty": 2,
  "zones": [
    {"id": "home1", "type": "player", "size": 1.0},
    {"id": "home2", "type": "player", "size": 1.0, "computer": true},
    {"id": "home3", "type": "player", "size": 1.0, "computer": true},
    {"id": "middle", "type": "middle", "size": 1.2, "neutral_town": true}
  ],
  "connections": [
    {"between": ["home1", "middle"], "openings": 2, "guard": 3},
    {"between": ["home2", "middle"], "openings": 2, "guard": 3},
    {"between": ["home3", "middle"], "openings": 2, "guard": 3}
  ]
}
```

Check it, then make a map:

```
py h4map.py check-recipe triangle.json
py h4map.py make triangle.json --name "Triangle 1"
```

If something is wrong, the check lists everything at once and suggests the key you may have meant.

## How it works

- **Zones** are the areas of the map. `size` is relative: a zone of size 1.2 gets a bit more land than one of size 1.0.
- **Player zones** are spread evenly in a ring, in the order they are listed, and the ring is turned at random. Other
  zones start in the middle of the map. If there is more than one of those, give them (and the players) a `position`,
  or they will all begin in the same spot. A position is `[x, y]`, where `[0, 0]` is the centre. In the picture that is made with
  each map, x goes downwards and y goes to the right. The map is a diamond, so keep the two numbers together (without
  signs) below about 0.9.
- **Connections** are the only ways between zones. All other borders are closed with mountains, forest or water.
  `openings` is how many passages there are, and `guard` is the level of the monsters in them.
- **Computer players** are the player zones with `"computer": true`. The others can be played by a person.
- **Artifacts, mines, treasure and monsters** are placed by the generator. You can adjust the strength of the monsters
  in a zone with `guards_down`, `guards_up` and `max_guard`.

### Water

A `lake` without a position goes between two neighbours in the ring and keeps them apart. A `sea` gives every player a
boat and a shipyard, and may have zones of type `island` in it. With several seas, connect them with `canals` or
`waterways`, or some players will have no room for a shipyard. `scattered` and `four_realms` use canals, and `six_realms`
uses waterways and bridges.

### Underground

A zone with `"under": "home1"` lies below that zone. With `"under": true` you can place it yourself with `position`. Link
the levels with connections that have `"tunnel": true`. All underground zones must be connected to each other
underground. Fill the gaps between caves with zones of type `rock`. `duel_underground` is the simplest example.

### Realms

A realm is a landscape with the town types that suit it. List them in `realms`, and give zones that belong together the
same `realm` number. The realms are dealt out at random for each map. See `close_quarters`.

### Larger maps

Forms with many zones need room. If a form often fails on a small map, set `min_size` to 228 or 304. Large maps take
much longer to make.

## All the keys

### The recipe

<!-- keys: recipe -->
| Key | Value |
|---|---|
| `name` (required) | text |
| `description` | text |
| `difficulty` | a whole number 0-4 |
| `min_size` | 152, 228 or 304 (the map form does not fit on a smaller map; also the default when --size is not given) |
| `canals` | a list of pairs of sea zones, such as ["sea", "sound1"]: a canal is dug between them |
| `zones` (required) | a list of zones |
| `connections` (required) | a list of connections |
| `better_artifacts_underground` | a number from 0 to 1 (the share of underground artifacts that become one level better) |
| `portals` | a list of up to 6 pairs of zones, such as ["land1", "land3"] |
| `extra_growth` | {share, for, message} |
| `computer_help` | {guards_down, include_passages, resources_per_day, resources_per_week, weekly_from_day, levels_per_week, open_homeland} |
| `waterways` | {"around": zone, "to": [sea zones], "width": 5-12}: a ring of water around the zone and canals from it to the seas, so the seas are connected |
| `middle_rounds` | a whole number 1-5 (how many times the middle content is placed in each middle zone, whatever its size; by default it follows the size) |
| `roads_in_middle` | true: roads between the passages also in zones without a town, so the routes across the map are visible |
| `green_land` | true: a green and pretty land with farms, fields, fountains and leafy woods in the zones with the landscape "green" |
| `empty_sea` | true: nothing in the sea, and no shipyards or boats |
| `limits` | a list of {"what": [names or beginnings of names], "at_most": number}: at most this many of these buildings on the map (0 = none); the most crowded ones are removed first |
| `no_content` | true: the zones are not filled (a test map with only towns, heroes and the story) |
| `teams` | a list of teams, each a list of the ids of the player zones on that team (every player on one team) |
| `max_hero_level` | {player zone: highest hero level} (as in the campaign maps) |
| `realms` | a list of realms, such as {"landscape": "snow", "town_types": ["Academy"]}; they are dealt at random to the zones with a "realm" |
<!-- end -->

### Zones

<!-- keys: zone -->
| Key | Value |
|---|---|
| `id` (required) | text |
| `type` (required) | "player", "middle", "island", "lake", "sea" or "rock" |
| `under` | true (underground), or the id of the zone on the surface that it lies under |
| `size` | a number above 0 |
| `position` | [x, y] with numbers from -1 to 1 |
| `computer` | true or false |
| `town_type` | one of Academy, Asylum, Haven, Necropolis, Preserve, Stronghold |
| `neutral_town` | true or false |
| `guards_down` | a whole number 0-3 (the monsters in the zone are this many levels weaker, except at the entrances from the home zones) |
| `keep_level_4` | true or false (guards_down leaves level 4 monsters alone) |
| `guards_up` | a number from 0 to 1 (the share of the monsters in the zone that become one level stronger) |
| `guards_up_only` | a list of levels 1-3 (guards_up only raises monsters of these levels) |
| `max_guard` | a whole number 1-4 (no monsters in the zone above this level) |
| `mines` | a list of extra mines in the zone, such as ["wood", "ore", "gold", "crystal"] (wood, ore, gold, crystal, sulfur, mercury, gems), around the town if the zone has one |
| `empty` | true: the zone gets no content (only what the story puts there); for middle zones |
| `landscape` | one of grass, snow, sand, volcanic, magic, rough, ash, dirt, green |
| `realm` | a whole number from 0 (the number of the realm in "realms"; the zone gets its landscape and town type) |
| `no_town` | true: the player starts without a town (heroes only); for player zones |
| `owner` | the id of a player zone: that player owns the neutral town from the start |
| `homeland` | true: a middle zone with a town that a player owns from the start ("owner") is filled and helped like a home zone |
| `garrison` | "weak", "strong" or "none" (the garrison in the neutral town; strong by default) |
<!-- end -->

### Connections

<!-- keys: connection -->
| Key | Value |
|---|---|
| `between` (required) | two different zone ids |
| `openings` | a whole number from 1 |
| `guard` | a whole number 0-4 (monster level; 0 = no guard) |
| `tunnel` | true or false (a tunnel between a zone on the surface and one underground) |
| `bridge` | true or false (a bridge over the water between two land zones on the surface; boats sail under it) |
| `corridor` | a whole number 5-15 (the width of a corridor through solid rock between two underground zones) |
<!-- end -->

### Realms (`realms`)

<!-- keys: realm -->
| Key | Value |
|---|---|
| `landscape` (required) | one of grass, snow, sand, volcanic, magic, rough, ash, dirt, green |
| `town_types` (required) | a list of town types (Academy, Asylum, Haven, Necropolis, Preserve, Stronghold) |
<!-- end -->

### Extra growth (`extra_growth`)

More creatures in the towns every week.

<!-- keys: growth -->
| Key | Value |
|---|---|
| `share` (required) | a number above 0 (0.5 = 50 % more), or four such numbers for levels 1-4 |
| `for` | "computer" or "all" |
| `message` | text |
<!-- end -->

### Help for the computer players (`computer_help`)

<!-- keys: help -->
| Key | Value |
|---|---|
| `guards_down` | a whole number 0-3 (this many levels weaker) |
| `include_passages` | true or false (true by default: also the guards in the passages out of the home zone) |
| `resources_per_day` | a list of up to 7 whole numbers (gold, wood, ore, crystal, sulfur, mercury, gems) |
| `resources_per_week` | a list of up to 7 whole numbers (like resources_per_day, but every week from week 2) |
| `weekly_from_day` | a whole number 1-8 (the first day of the weekly help, then every 7th day; 8 by default) |
| `levels_per_week` | a whole number 1-3 (the heroes of the computer players gain this many levels every week; experimental) |
| `open_homeland` | true or false (in the homeland of the computer players, small areas behind monsters also get a way in, so guards only guard the thing they stand next to) |
<!-- end -->

*The tables are made from the rules in the program, so they match what `check-recipe` accepts.*
