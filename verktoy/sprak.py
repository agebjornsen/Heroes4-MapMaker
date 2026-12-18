"""Den engelske utgaven: ordliste for oppskrifter og meldinger.

Motoren er skrevet på norsk og regner bare med norske ord. Engelsk ligger utenpå:
  - en engelsk oppskrift (recipes\\*.json) blir oversatt til norsk når den leses (til_norsk), også id-ene, så samme
    frø gir samme kart på begge språk
  - det motoren skriver, blir oversatt linje for linje på vei ut (oversett), av h4map.py
Språket er engelsk når miljøvariabelen HEROES4_LANG er «en» (h4map.py setter den). Ellers gjør oversett ingenting.

Ny eller endret melding i motoren? Legg den inn i MELDINGER. test_sprak.py sier fra om det som mangler.
"""
import os
import re

ENGELSK = os.environ.get("HEROES4_LANG") == "en"

# ---------- ordene i oppskriftene ----------
NØKLER = {
    "navn": "name", "beskrivelse": "description", "vanskelighet": "difficulty", "minste_størrelse": "min_size",
    "kanaler": "canals", "soner": "zones", "forbindelser": "connections",
    "bedre_gjenstander_under": "better_artifacts_underground", "portaler": "portals", "ekstra_vekst": "extra_growth",
    "datamaskin_hjelp": "computer_help", "vannveier": "waterways", "midt_runder": "middle_rounds",
    "veier_i_midten": "roads_in_middle", "grønt": "green_land", "tomt_hav": "empty_sea", "kutt": "limits",
    "uten_innhold": "no_content", "lag": "teams", "maksnivå": "max_hero_level", "riker": "realms",
    "landskap": "landscape", "bytyper": "town_types", "størrelse": "size", "plass": "position",
    "datamaskin": "computer", "bytype": "town_type", "nøytral_by": "neutral_town", "vakter_ned": "guards_down",
    "behold_nivå_4": "keep_level_4", "vakter_opp": "guards_up", "vakter_opp_bare": "guards_up_only",
    "høyeste_vakt": "max_guard", "gruver": "mines", "tom": "empty", "rike": "realm", "uten_by": "no_town",
    "eier": "owner", "hjemland": "homeland", "garnison": "garrison", "mellom": "between", "åpninger": "openings",
    "vakt": "guard", "bro": "bridge", "gang": "corridor", "andel": "share", "melding": "message",
    "også_passasjer": "include_passages", "ressurser_per_dag": "resources_per_day",
    "ressurser_per_uke": "resources_per_week", "uke_fra_dag": "weekly_from_day", "nivå_per_uke": "levels_per_week",
    "åpent_hjemland": "open_homeland", "rundt": "around", "til": "to", "bredde": "width", "hva": "what",
    "høyst": "at_most",
}       # id, type, under, tunnel og for heter det samme på begge språk
TYPER = {"spiller": "player", "midt": "middle", "øy": "island", "innsjø": "lake", "hav": "sea", "berg": "rock"}
LANDSKAP = {"gress": "grass", "snø": "snow", "sand": "sand", "vulkansk": "volcanic", "magisk": "magic",
            "ulendt": "rough", "aske": "ash", "jord": "dirt", "grønt": "green"}
GRUVER = {"tre": "wood", "malm": "ore", "gull": "gold", "krystall": "crystal", "svovel": "sulfur",
          "kvikksølv": "mercury", "edelstein": "gems"}
GARNISON = {"svak": "weak", "sterk": "strong", "ingen": "none"}
HVEM = {"datamaskin": "computer", "alle": "all"}
# id-ene i våre egne oppskrifter. Motoren sorterer områdene etter id, så de må oversettes for at frøet skal gi samme kart
ID_HELE = {"midten": "middle", "havet": "sea", "dypet": "deep"}
ID_MED_TALL = {"hjem": "home", "midt": "mid", "innsjø": "lake", "kyst": "coast", "vik": "bay", "indre": "inner",
               "sund": "sound", "skatt": "vault", "hule": "cave", "berg": "rock", "dal": "valley", "øy": "island"}

VERDIER = {"type": TYPER, "landskap": LANDSKAP, "garnison": GARNISON, "for": HVEM, "gruver": GRUVER}
ID_FELT = {"id", "under", "eier", "mellom", "portaler", "kanaler", "rundt", "til", "lag"}


def _snu(d):
    return {v: k for k, v in d.items()}


def _bytt_id(x, hele, med_tall):
    if not isinstance(x, str):
        return x
    if x in hele:
        return hele[x]
    m = re.fullmatch(r"(\D+)(\d+)", x)
    return med_tall[m[1]] + m[2] if m and m[1] in med_tall else x


def _id_norsk(x):
    return _bytt_id(x, _snu(ID_HELE), _snu(ID_MED_TALL))


def _id_engelsk(x):
    return _bytt_id(x, ID_HELE, ID_MED_TALL)


def er_engelsk(o):
    return isinstance(o, dict) and any(k in o for k in ("zones", "connections", "name"))


def til_norsk(o):
    """Oppskriften med norske nøkler, verdier og id-er. Ukjente ord blir stående, så kontrollen kan si fra om dem."""
    nøkler = _snu(NØKLER)

    def verdi(v, nøkkel):
        if isinstance(v, dict):
            if nøkkel == "maksnivå":                        # her er nøklene id-er
                return {_id_norsk(k): x for k, x in v.items()}
            return {nøkler.get(k, k): verdi(x, nøkler.get(k, k)) for k, x in v.items()}
        if isinstance(v, list):
            return [verdi(x, nøkkel) for x in v]
        if isinstance(v, str) and nøkkel in VERDIER:
            return _snu(VERDIER[nøkkel]).get(v, v)
        return _id_norsk(v) if nøkkel in ID_FELT else v
    return verdi(o, None)


def nøkkelnavn(nøkkel):
    """Navnet på en nøkkel slik brukeren skriver den."""
    return NØKLER.get(nøkkel, nøkkel) if ENGELSK else nøkkel


# ---------- meldingene ----------
# én linje norsk -> én linje engelsk; {} er en verdi (oversettes også), i samme rekkefølge på begge språk
MELDINGER = {
    # motoren: hvor den er
    "start (frø {})": "starting (seed {})",
    "områdene er delt; graver vannveier": "zones are laid out; digging waterways",
    "grenser og passasjer": "borders and passages",
    "broer": "bridges",
    "byer og terreng": "towns and terrain",
    "overflaten er formet": "the surface is shaped",
    "under jorden: formes": "underground: shaping",
    "fjell og skog": "mountains and forest",
    "vakter og veier": "guards and roads",
    "det grønne landet": "the green land",
    "fyller områdene": "filling the zones",
    "stier og pynt": "paths and scenery",
    "stier: stier til monstrene": "paths: paths to the monsters",
    "stier: vakter ved verdisaker": "paths: guards at valuables",
    "stier: stier fra hver spiller": "paths: paths from each player",
    "stier: fjell- og skogmasser": "paths: mountain and forest masses",
    "stier: tette grensene": "paths: closing the borders",
    "stier: reparere stier": "paths: repairing paths",
    "stier: flytte vakter": "paths: moving guards",
    "stier: stier på nytt": "paths: paths again",
    "stier: strø pynt": "paths: scattering scenery",
    "stier: pynt i vannet": "paths: scenery in the water",
    "stier: reparere stier igjen": "paths: repairing paths again",
    "stier: rydde veikanten": "paths: clearing the roadsides",
    "hjelp til datamaskinen og vakter": "help for the computer players, and guards",
    "historien": "the story",
    "sjekker at alt nås": "checking that everything can be reached",
    "sjekker havet": "checking the sea",
    "under jorden: fylles": "underground: filling",
    "under jorden: vakter og veier": "underground: guards and roads",
    "under jorden: stier og pynt": "underground: paths and scenery",
    "skriver kartfila": "writing the map file",
    # motoren: oppsett som ikke gikk
    "frø {}: {}; prøver et nytt oppsett": "seed {}: {}; trying another layout",
    "frø {} er brukt før («{}»); prøver et nytt oppsett": "seed {} has been used before (\"{}\"); trying another layout",
    "frø {} er brukt før («{}»); første ledige frø er {}":
        "seed {} has been used before (\"{}\"); the first unused seed is {}",
    "merk: frø {} er brukt før («{}»); med samme kartform og størrelse blir det samme kart":
        "note: seed {} has been used before (\"{}\"); with the same form and size you get the same map",
    "fant ikke et oppsett som virker": "found no layout that works; try another seed",
    "områdene {} og {} har ingen felles grense": "zones {} and {} share no border",
    "fant ingen vei for kanalen mellom {} og {}": "found no route for the canal between {} and {}",
    "fant ingen plass til broa mellom {} og {}": "found no room for the bridge between {} and {}",
    "fant ingen plass til portalen i {}": "found no room for the portal in {}",
    "fant ingen plass til tunnelen mellom {} og {}": "found no room for the tunnel between {} and {}",
    "borgen i {} får ikke plass": "there is no room for the town in {}",
    "{} har ingen strand å starte på": "{} has no beach to start on",
    "{} har ingen strand": "{} has no beach",
    "{} kommer ikke til havet": "{} cannot get to the sea",
    "fikk ikke plass til skipene ved stranda i {}": "found no room for the ships by the beach in {}",
    "verft eller båt ved {} kommer ikke ut på havet": "the shipyard or boat at {} cannot get out to sea",
    "havene henger ikke sammen for båtene": "the seas are not connected for boats",
    "mennesket fikk ikke skipsverft": "the human player got no shipyard",
    "bare {} av {} skipsverft fikk plass ved havet": "only {} of {} shipyards found room by the sea",
    "en spiller er stengt inne": "a player is shut in",
    "området {} kan ikke nås": "zone {} cannot be reached",
    "byen på øya kan ikke nås med båt": "the town on the island cannot be reached by boat",
    "tunnelene henger ikke sammen under jorden": "the tunnels are not connected underground",
    "{} (ting × spillere) nås ikke: {}": "{} (things x players) cannot be reached: {}",
    "ringen rundt {} på {}, {} nås ikke: {}": "the ring around {} at {}, {} cannot be reached: {}",
    "{} står inntil {}": "{} stands next to {}",
    "fikk ikke plass til ruinen i {}": "found no room for the ruin in {}",
    "fikk ikke plass til gården i {}": "found no room for the farm in {}",
    "fikk ikke plass til {} i {}": "found no room for {} in {}",
    # motoren: oppsummering
    "havet: alle {} verft og båter kommer ut, og alle {} havene henger sammen":
        "sea: all {} shipyards and boats can get out, and all {} seas are connected",
    "havet: {}": "sea: {}",
    "skipsverft: {} av {}": "shipyards: {} of {}",
    "bygninger tatt bort (kutt): {}": "buildings removed (limits): {}",
    "ting på øyene: {}": "things on the islands: {}",
    "løse ting som ikke kunne nås, tatt bort: {}": "loose items that could not be reached, removed: {}",
    "monstre ett nivå sterkere under jorden: {}": "monsters one level stronger underground: {}",
    "monstre ett nivå sterkere (vakter_opp): {}": "monsters one level stronger (guards_up): {}",
    "vakter flyttet foran inngangen under jorden: {}, ikke flyttet: {}":
        "guards moved in front of the entrance underground: {}, not moved: {}",
    "vakter flyttet foran inngangen: {}, ikke flyttet: {}": "guards moved in front of the entrance: {}, not moved: {}",
    "monstre flyttet bort fra altere: {}, tatt bort: {}": "monsters moved away from altars: {}, removed: {}",
    "ringen rundt boligene under jorden: {} pynt og {} annet tatt bort":
        "ring around the dwellings underground: {} scenery and {} other things removed",
    "ringen rundt boligene: {} pynt og {} annet tatt bort":
        "ring around the dwellings: {} scenery and {} other things removed",
    "ekstra vei inn i hjemlandet: {} pynt fjernet; vakter i rekkefølge: {} senket, {} hevet":
        "extra way into the homeland: {} scenery removed; guards in order: {} lowered, {} raised",
    "under jorden: alle {} tunneler henger sammen": "underground: all {} tunnels are connected",
    "vegger langs fjellet: {}": "walls along the rock: {}",
    "--- under jorden ---": "--- underground ---",
    "{}: {}x{}, kartform {}, frø {}": "{}: {}x{}, map form {}, seed {}",
    "områder (ruter): {}": "zones (tiles): {}",
    "nøytral by: {}, garnison: {}": "neutral town: {}, garrison: {}",
    "{} objekter: {}": "{} objects: {}",
    "besøkssteder plassert etter nytte: {}": "places to visit, placed by usefulness: {}",
    "vakter: {} flyttet; stenger veien til skatten: {} før, {} etter, av {}":
        "guards: {} moved; blocking the way to the treasure: {} before, {} after, of {}",
    "lukking av lommer: {}": "closing pockets: {}",
    "tomrom fylt: {}  verdisaker som fikk vakt: {}  pynt fjernet for å åpne stier: {}  pynt fjernet fra veikanten: {}":
        "gaps filled: {}  valuables given a guard: {}  scenery removed to open paths: {}  "
        "scenery removed from roadsides: {}",
    "pynt: {}  veiruter: {}  stier som mangler: {}  (viktige ting × spillere) som ikke nås: 0  "
    "(monstre × spillere) som ikke kan angripes: {}":
        "scenery: {}  road tiles: {}  missing paths: {}  (important things x players) out of reach: 0  "
        "(monsters x players) that cannot be attacked: {}",
    "gruver og ressursbygninger: {}, alle med inngangen nåbar fra alle {} borger":
        "mines and resource buildings: {}, all with entrances reachable from all {} towns",
    "{} monstre svakere i områder med vakter_ned": "{} monsters weaker in zones with guards_down",
    "hjelp til datamaskinen: {} vakter {} nivå svakere, ressurser per dag: {} per uke: {} fra dag {}, "
    "nivåer per uke: {} åpent hjemland: {}":
        "help for the computer players: {} guards {} level(s) weaker, resources per day: {} per week: {} from day {}, "
        "levels per week: {} open homeland: {}",
    "lukket": "closed",
    "stengte noe annet inne": "would shut something else in",
    "vei i kanten": "road at the edge",
    "for stor lomme": "pocket too large",
    "ingen rett vei inn til vakta": "no straight way in to the guard",
    "ingen rett vei fra vakta inn": "no straight way in from the guard",
    "vakta står ikke inntil": "the guard does not stand next to it",
    "før_kamp": "before a fight",
    "vei": "road",
    "grense": "border",
    "sjømonster": "sea monster",
    "båt": "boat",
    "helt": "hero",
    "grønt land: {}": "green land: {}",
    "pynt i det grønne landet: {}": "scenery in the green land: {}",
    # motoren: feil fra brukeren
    "oppskriften har feil:": "the recipe has errors:",
    "historien passer ikke til oppskriften:": "the story does not fit the recipe:",
    "kartformen «{}» trenger minst størrelse {}, ikke {}": "the map form \"{}\" needs at least size {}, not {}",
    "oppskriften må ha minst én spiller som kan være menneske":
        "the recipe needs at least one player that a human can play",
    "{} finnes allerede; velg et annet navn (ferdige kart lages ikke om)":
        "{} already exists; choose another name (finished maps are never overwritten)",
    # kontrollen av oppskriften
    "oppskriften": "the recipe",
    "område {} ({})": "zone {} ({})",
    "område {}": "zone {}",
    "rike {}": "realm {}",
    "forbindelse {}": "connection {}",
    "{} har {} feil:": "{} has {} error(s):",
    "{}: ikke gyldig JSON (linje {}, kolonne {}): {}": "{}: not valid JSON (line {}, column {}): {}",
    "OK    {}": "OK    {}",
    "FEIL  {}": "ERROR {}",
    "{}: skal være et objekt {...}": "{}: must be an object {...}",
    "{}: ukjent nøkkel «{}»{}": "{}: unknown key \"{}\"{}",
    "(mente du «{}»?)": "(did you mean \"{}\"?)",
    "{}: mangler «{}» ({})": "{}: \"{}\" is missing ({})",
    "{}: «{}» er {}, men skal være {}": "{}: \"{}\" is {}, but must be {}",
    "{}: «{}» gjelder bare områder med type «spiller»": "{}: \"{}\" only applies to zones of type \"player\"",
    "{}: «{}» gjelder ikke type «{}»": "{}: \"{}\" does not apply to type \"{}\"",
    "{}: «{}» gjelder ikke type «øy»": "{}: \"{}\" does not apply to type \"island\"",
    "{}: «eier» gjelder bare områder med nøytral by": "{}: \"owner\" only applies to zones with a neutral town",
    "{}: «eier» er {}, som ikke er et spillerområde": "{}: \"owner\" is {}, which is not a player zone",
    "{}: «hjemland» gjelder bare områder med en by som har «eier»":
        "{}: \"homeland\" only applies to zones with a town that has an \"owner\"",
    "{}: «rike» er {}, men oppskriften har bare {} riker i «riker»":
        "{}: \"realm\" is {}, but the recipe only has {} in \"realms\"",
    "{}: et område i et rike får rikets landskap; ta bort «landskap» eller «rike»":
        "{}: a zone in a realm gets the landscape of the realm; remove \"landscape\" or \"realm\"",
    "{}: «garnison» gjelder bare områder med nøytral by": "{}: \"garrison\" only applies to zones with a neutral town",
    "{}: type «{}» kan ikke ligge under jorden": "{}: type \"{}\" cannot be underground",
    "{}: en innsjø under jorden trenger «plass» eller id-en til området den ligger under":
        "{}: an underground lake needs a \"position\", or \"under\" set to the id of the zone above it",
    "{}: type «berg» (fast fjell) finnes bare under jorden («under»)":
        "{}: type \"rock\" (solid rock) only exists underground (\"under\")",
    "{}: en øy ligger på overflaten og trenger «plass»": "{}: an island is on the surface and needs a \"position\"",
    "område-id-en «{}» er brukt mer enn én gang": "the zone id \"{}\" is used more than once",
    "område {} ({}): «under» skal være id-en til et område på overflaten, ikke «{}»":
        "zone {} ({}): \"under\" must be the id of a zone on the surface, not \"{}\"",
    "oppskriften har {} spillerområder; Heroes 4 tillater 2-6":
        "the recipe has {} player zones; Heroes 4 allows 2-6",
    "minst ett spillerområde må kunne spilles av et menneske (uten «datamaskin»: true)":
        "a human must be able to play at least one player zone (without \"computer\": true)",
    "«lag»: hvert spillerområde skal stå på nøyaktig ett lag":
        "\"teams\": every player zone must be on exactly one team",
    "«maksnivå»: «{}» er ikke et spillerområde": "\"max_hero_level\": \"{}\" is not a player zone",
    "{} innsjøer uten «plass», men bare {} mellomrom mellom spillerne":
        "{} lakes without a \"position\", but only {} gaps between the players",
    "{}: området «{}» finnes ikke": "{}: there is no zone \"{}\"",
    "{}: «{}» er en innsjø eller fast fjell og kan ikke ha passasjer":
        "{}: \"{}\" is water or solid rock and cannot have passages",
    "{}: en tunnel går mellom ett område på overflaten og ett under jorden":
        "{}: a tunnel goes between one zone on the surface and one underground",
    "{}: en tunnel har ingen vakt («vakt» gjelder passasjer)": "{}: a tunnel has no guard (\"guard\" is for passages)",
    "{}: forbindelsen går mellom overflaten og under jorden; da må den ha «tunnel»: true":
        "{}: the connection goes between the surface and the underground, so it needs \"tunnel\": true",
    "{}: en bro går mellom to områder på overflaten": "{}: a bridge goes between two zones on the surface",
    "{}: en gang går mellom to områder under jorden": "{}: a corridor goes between two underground zones",
    "området «{}» har ingen forbindelse og ville blitt stengt inne":
        "zone \"{}\" has no connection and would be shut in",
    "øyer krever et område av type «hav»": "islands need a zone of type \"sea\"",
    "øya «{}» kan ikke ha passasjer": "the island \"{}\" cannot have passages",
    "vannveier: «rundt» skal være et landområde på overflaten, ikke «{}»":
        "waterways: \"around\" must be a land zone on the surface, not \"{}\"",
    "vannveier: «{}» i «til» er ikke et område av type «hav»":
        "waterways: \"{}\" in \"to\" is not a zone of type \"sea\"",
    "kanaler: «{}» er ikke et område av type «hav»": "canals: \"{}\" is not a zone of type \"sea\"",
    "portal {}: skal være to ulike område-id-er": "portal {}: must be two different zone ids",
    "portal {}: «{}» er ikke et område med land på overflaten": "portal {}: \"{}\" is not a land zone on the surface",
    "området «{}» under jorden henger ikke sammen med «{}» under jorden (foreløpig må alle områdene under jorden ha "
    "passasjer til hverandre)":
        "the underground zone \"{}\" is not connected to \"{}\" underground (for now, all underground zones must be "
        "connected to each other by passages)",
    "området «{}» henger ikke sammen med «{}» over land, og kartet har ikke hav":
        "zone \"{}\" is not connected to \"{}\" by land, and the map has no sea",
    # reglene for hver nøkkel
    "tekst": "text",
    "heltall 0-4": "a whole number 0-4",
    "152, 228 eller 304 (kartformen får ikke plass på et mindre kart; også standard størrelse når --størrelse ikke er "
    "gitt)": "152, 228 or 304 (the map form does not fit on a smaller map; also the default when --size is not given)",
    "liste med par av havområder, som [\"havet\", \"sund1\"]: en kanal graves mellom dem":
        "a list of pairs of sea zones, such as [\"sea\", \"sound1\"]: a canal is dug between them",
    "liste med områder": "a list of zones",
    "liste med forbindelser": "a list of connections",
    "tall fra 0 til 1 (så stor del av gjenstandene under jorden blir ett nivå bedre)":
        "a number from 0 to 1 (the share of underground artifacts that become one level better)",
    "liste med opptil 6 områdepar, som [\"land1\", \"land3\"]":
        "a list of up to 6 pairs of zones, such as [\"land1\", \"land3\"]",
    "{andel, for, melding}": "{share, for, message}",
    "{vakter_ned, også_passasjer, ressurser_per_dag, ressurser_per_uke, uke_fra_dag, nivå_per_uke, åpent_hjemland}":
        "{guards_down, include_passages, resources_per_day, resources_per_week, weekly_from_day, levels_per_week, "
        "open_homeland}",
    "{\"rundt\": område, \"til\": [havområder], \"bredde\": 5-12}: en vannring rundt området og kanaler derfra ut til "
    "havene, så havene henger sammen":
        "{\"around\": zone, \"to\": [sea zones], \"width\": 5-12}: a ring of water around the zone and canals from it "
        "to the seas, so the seas are connected",
    "heltall 1-5 (så mange ganger midtinnholdet legges ut i hvert midtområde, uansett størrelse; standard etter "
    "størrelsen)":
        "a whole number 1-5 (how many times the middle content is placed in each middle zone, whatever its size; by "
        "default it follows the size)",
    "true: vei mellom passasjene også i områder uten by, så rutene over kartet synes":
        "true: roads between the passages also in zones without a town, so the routes across the map are visible",
    "true: et grønt og pent land med gårder, åkrer, fontener og løvskog i områdene med landskapet «grønt» (landliv.py)":
        "true: a green and pretty land with farms, fields, fountains and leafy woods in the zones with the landscape "
        "\"green\"",
    "true: ingenting i havet, og ingen skipsverft eller båter": "true: nothing in the sea, and no shipyards or boats",
    "liste med {\"hva\": [navn eller begynnelsen på navn], \"høyst\": antall}: så mange av disse bygningene til sammen "
    "på kartet (0 = ingen); de som står tettest på noe annet, tas bort først":
        "a list of {\"what\": [names or beginnings of names], \"at_most\": number}: at most this many of these "
        "buildings on the map (0 = none); the most crowded ones are removed first",
    "true: områdene fylles ikke (prøvekart med bare byer, helter og historien)":
        "true: the zones are not filled (a test map with only towns, heroes and the story)",
    "liste med lag, hvert en liste med id-ene til spillerområdene som er på lag (alle spillere på ett lag)":
        "a list of teams, each a list of the ids of the player zones on that team (every player on one team)",
    "{spillerområde: høyeste heltenivå} (som i kampanjekartene)":
        "{player zone: highest hero level} (as in the campaign maps)",
    "liste med riker, som {\"landskap\": \"snø\", \"bytyper\": [\"Academy\"]}; de fordeles tilfeldig på områdene med "
    "«rike»":
        "a list of realms, such as {\"landscape\": \"snow\", \"town_types\": [\"Academy\"]}; they are dealt at random "
        "to the zones with a \"realm\"",
    "en av gress, snø, sand, vulkansk, magisk, ulendt, aske, jord, grønt":
        "one of grass, snow, sand, volcanic, magic, rough, ash, dirt, green",
    "liste med bytyper (Academy, Asylum, Haven, Necropolis, Preserve, Stronghold)":
        "a list of town types (Academy, Asylum, Haven, Necropolis, Preserve, Stronghold)",
    "«spiller», «midt», «øy», «innsjø», «hav» eller «berg»":
        "\"player\", \"middle\", \"island\", \"lake\", \"sea\" or \"rock\"",
    "true (under jorden), eller id-en til området på overflaten det ligger under":
        "true (underground), or the id of the zone on the surface that it lies under",
    "tall over 0": "a number above 0",
    "[x, y] med tall fra -1 til 1": "[x, y] with numbers from -1 to 1",
    "true eller false": "true or false",
    "en av Academy, Asylum, Haven, Necropolis, Preserve, Stronghold":
        "one of Academy, Asylum, Haven, Necropolis, Preserve, Stronghold",
    "heltall 0-3 (monstrene i området så mange nivåer svakere, ikke ved inngangene fra hjemområdene)":
        "a whole number 0-3 (the monsters in the zone are this many levels weaker, except at the entrances from the "
        "home zones)",
    "true eller false (vakter_ned rører ikke monstre på nivå 4)":
        "true or false (guards_down leaves level 4 monsters alone)",
    "tall fra 0 til 1 (så stor del av monstrene i området blir ett nivå sterkere)":
        "a number from 0 to 1 (the share of the monsters in the zone that become one level stronger)",
    "liste med nivåer 1-3 (vakter_opp løfter bare monstrene på disse nivåene)":
        "a list of levels 1-3 (guards_up only raises monsters of these levels)",
    "heltall 1-4 (ingen monstre i området over dette nivået)":
        "a whole number 1-4 (no monsters in the zone above this level)",
    "liste med ekstra gruver i området, som [\"tre\", \"malm\", \"gull\", \"krystall\"] (tre, malm, gull, krystall, "
    "svovel, kvikksølv, edelstein), rundt byen hvis området har en":
        "a list of extra mines in the zone, such as [\"wood\", \"ore\", \"gold\", \"crystal\"] (wood, ore, gold, "
        "crystal, sulfur, mercury, gems), around the town if the zone has one",
    "true: området får ikke noe innhold (bare det historien setter der); gjelder midtområder":
        "true: the zone gets no content (only what the story puts there); for middle zones",
    "heltall fra 0 (nummeret på riket i «riker»; området får rikets landskap og bytype)":
        "a whole number from 0 (the number of the realm in \"realms\"; the zone gets its landscape and town type)",
    "true: spilleren starter uten by (bare heltene); gjelder spillerområder":
        "true: the player starts without a town (heroes only); for player zones",
    "id-en til et spillerområde: den nøytrale byen eies av den spilleren fra start":
        "the id of a player zone: that player owns the neutral town from the start",
    "true: et midtområde med en by en spiller eier fra start («eier»), fylles og hjelpes som et hjemområde":
        "true: a middle zone with a town that a player owns from the start (\"owner\") is filled and helped like a "
        "home zone",
    "«svak», «sterk» eller «ingen» (garnisonen i den nøytrale byen; standard sterk)":
        "\"weak\", \"strong\" or \"none\" (the garrison in the neutral town; strong by default)",
    "to ulike område-id-er": "two different zone ids",
    "heltall fra 1": "a whole number from 1",
    "heltall 0-4 (monsternivå; 0 = ingen vakt)": "a whole number 0-4 (monster level; 0 = no guard)",
    "true eller false (en tunnel mellom et område på overflaten og et under jorden)":
        "true or false (a tunnel between a zone on the surface and one underground)",
    "true eller false (en bro over vannet mellom to landområder på overflaten; båtene seiler under)":
        "true or false (a bridge over the water between two land zones on the surface; boats sail under it)",
    "heltall 5-15 (bredden på en gang gjennom fast fjell mellom to områder under jorden)":
        "a whole number 5-15 (the width of a corridor through solid rock between two underground zones)",
    "tall over 0 (0.5 = 50 % mer), eller fire slike tall for nivå 1-4":
        "a number above 0 (0.5 = 50 % more), or four such numbers for levels 1-4",
    "«datamaskin» eller «alle»": "\"computer\" or \"all\"",
    "heltall 0-3 (så mange nivåer svakere)": "a whole number 0-3 (this many levels weaker)",
    "true eller false (standard true: også vaktene i passasjene ut fra hjemområdet)":
        "true or false (true by default: also the guards in the passages out of the home zone)",
    "liste med opptil 7 heltall (gull, tre, malm, krystall, svovel, kvikksølv, edelstein)":
        "a list of up to 7 whole numbers (gold, wood, ore, crystal, sulfur, mercury, gems)",
    "liste med opptil 7 heltall (som ressurser_per_dag, men hver uke fra uke 2)":
        "a list of up to 7 whole numbers (like resources_per_day, but every week from week 2)",
    "heltall 1-8 (første dag ukeshjelpen kommer, så hver 7. dag; standard 8)":
        "a whole number 1-8 (the first day of the weekly help, then every 7th day; 8 by default)",
    "heltall 1-3 (datamaskinens helter går så mange nivåer opp hver uke; prøve)":
        "a whole number 1-3 (the heroes of the computer players gain this many levels every week; experimental)",
    "true eller false (i datamaskinens hjemland får også små deler bak monstre en vei inn, så vaktene bare vokter "
    "tingen de står ved)":
        "true or false (in the homeland of the computer players, small areas behind monsters also get a way in, so "
        "guards only guard the thing they stand next to)",
    # kontrollen av kartfila
    "(merknad) {}": "(note) {}",
    "hodet kan ikke leses: {}": "the header cannot be read: {}",
    "fila kan ikke pakkes ut: {}": "the file cannot be unpacked: {}",
    "fila er skadet eller avkortet": "the file is damaged or cut short",
    "terrenget kan ikke leses": "the terrain cannot be read",
    "ikke Winds of War-format (format {}, utvidelse {})": "not the Winds of War format (format {}, expansion {})",
    "ugyldig størrelse {}": "invalid size {}",
    "ugyldig antall nivåer {}": "invalid number of levels {}",
    "{} spillere; Heroes 4 tillater 2-6": "{} players; Heroes 4 allows 2-6",
    "spillerfargene må være ulike og 0-5: {}": "the player colours must be different and 0-5: {}",
    "ingen spiller kan spilles av et menneske": "no player can be played by a human",
    "ugyldig vanskelighet {}": "invalid difficulty {}",
    "spillerblokken begynner ikke med 00 00 og 1-{} lag (egne seiersbetingelser?)":
        "the player block does not start with 00 00 and 1-{} teams (custom victory conditions?)",
    "lagbitene {} stemmer ikke med fargene {} (kartet vises ikke i spillets liste)":
        "the team bits {} do not match the colours {} (the map will not show up in the game's list)",
    "etter terrenget er det {} byte; høydedataene skal være {}":
        "there are {} bytes after the terrain; the height data should be {}",
    "objektlista kan ikke leses (antallet foran lista stemmer ikke med postene)":
        "the object list cannot be read (the count before the list does not match the entries)",
    "{} på ({}, {}) ligger på nivå {}, men kartet har {}": "{} at ({}, {}) is on level {}, but the map has {}",
    "spiller med farge {} har ingen starthelt": "the player with colour {} has no starting hero",
    "{} ruter med veiens midtlinje mangler veitypen, for eksempel {} (spillet krasjer)":
        "{} tiles with a road have no road type, for example {} (the game crashes)",
    "{} ruter har veibiter med ugyldig slag (skal være 0-3)": "{} tiles have invalid road pieces (must be 0-3)",
    "merknad fra kontrollen: {}": "note from the check: {}",
    "{} ble ikke skrevet; kontrollen fant {} feil:": "{} was not written; the check found {} error(s):",
    "{}: fila som ble skrevet, gir ikke de samme dataene når den leses tilbake":
        "{}: the written file does not give the same data when read back",
    "ikke en H4CAMPAIGN-fil": "not an H4CAMPAIGN file",
    "{} ekstra byte etter gzip-data": "{} extra bytes after the gzip data",
    "{}: {}, {}x{}, {} nivå, {} spillere, vanskelighet {}": "{}: {}, {}x{}, {} level(s), {} players, difficulty {}",
    # målingen
    "=== Måling: {} ({}x{}, {} nivå, {} spillere) mot {} av spillets kart ===":
        "=== Measuring {} ({}x{}, {} level(s), {} players) against {} of the game's maps ===",
    "dette kartet": "this map",
    "spillets kart": "game's maps",
    "vurdering": "verdict",
    "{}: kunne ikke leses": "{}: could not be read",
    "Størst avvik: {}": "Largest deviations: {}",
    "ingen – alt er innenfor det vanlige": "none - everything is within the usual range",
    "Per 1000 landruter": "Per 1000 land tiles",
    "Per spiller (mot {} kart av samme størrelse)": "Per player (against {} maps of the same size)",
    "Monstrenes nivå (andel)": "Monster levels (share)",
    "Ruter fra borgen": "Tiles from the town",
    "Annet": "Other",
    "Landruter": "Land tiles",
    "Nivå {}": "Level {}",
    "Nærmeste tre eller malm": "Nearest wood or ore",
    "Nærmeste gull": "Nearest gold",
    "Nærmeste sjeldne gruve": "Nearest rare mine",
    "Gull/sjeldne gruver med vakt": "Gold/rare mines with a guard",
    "Vann": "Water",
    "Monstergrupper": "Monster groups",
    "Ressurshauger og leirbål": "Resource piles and campfires",
    "Skatter (kister o.l.)": "Treasure (chests etc.)",
    "Gjenstander": "Artifacts",
    "Skattekamre": "Creature banks",
    "Skapningsboliger": "Creature dwellings",
    "Erfaring og ferdigheter": "Experience and skills",
    "Magisteder": "Places of magic",
    "Fart, flaks, moral, reise": "Speed, luck, morale, travel",
    "Utsiktssteder": "Lookouts",
    "Ukentlige kilder": "Weekly sources",
    "Gruver": "Mines",
    "Pynt (trær, fjell o.l.)": "Scenery (trees, rocks etc.)",
    "FOR LITE": "TOO LITTLE",
    "FOR MYE": "TOO MUCH",
    "litt lite": "a bit low",
    "litt mye": "a bit high",
    # oppsettet
    "Leser spillet i {} ({} av spillets kart)": "Reading the game in {} ({} of the game's maps)",
    "Størrelsen på objektene ...": "Object sizes ...",
    "Innganger ...": "Entrances ...",
    "Byggeklosser ...": "Building blocks ...",
    "Gjenstander ...": "Artifacts ...",
    "Trylleformler ...": "Spells ...",
    "Måler spillets kart ...": "Measuring the game's maps ...",
    "Hvor ting pleier å stå ...": "Where things usually stand ...",
    "Veier og pynt ...": "Roads and scenery ...",
    "Retter innganger ...": "Correcting entrances ...",
    "Ferdig: {}": "Done: {}",
    "{} finnes allerede og blir ikke rørt. Gi den et annet navn hvis du vil lage den på nytt.":
        "{} already exists and will not be touched. Rename it if you want to build it again.",
    "Fant ikke Heroes 4 i {}.": "Could not find Heroes 4 in {}.",
    "Si hvor spillet ligger: py verktoy/oppsett.py --spill \"C:\\mappen\\til\\spillet\"":
        "Say where the game is: py h4map.py setup --game \"C:\\path\\to\\the\\game\"",
    "Spillet i {} mangler filer som trengs (Complete-utgaven med Winds of War):":
        "The game in {} lacks files that are needed (the Complete edition with Winds of War):",
    "Oppsettet ble ikke ferdig, disse filene mangler: {}": "Setup did not finish; these files are missing: {}",
    "fant ingen tom båt i Diaspora": "found no empty boat in the map Diaspora",
    "fant ikke {} i spillets kampanjer (mangler Winds of War?)":
        "did not find {} in the game's campaigns (is Winds of War missing?)",
    "{} {} {} x {} inngang {}": "{} {} {} x {} entrance {}",
    "{} objekter": "{} objects",
    "{} kart analysert": "{} maps analysed",
    "tilfeldig landrute er ved vann (innen 2 ruter): {}": "a random land tile is by water (within 2 tiles): {}",
    "Står oftest ved vann (minst 8 forekomster):": "Most often by water (at least 8 cases):",
    "Står sjelden ved vann:": "Seldom by water:",
    "Terrengbundne (over 80 % på ett terreng, minst 10):": "Tied to a terrain (over 80 % on one, at least 10):",
    "{} veimønstre; {} pynt per terreng": "{} road patterns; {} scenery per terrain",
    "trylleformel «{}»: {}": "spell \"{}\": {}",
    "{} trylleformler i {}": "{} spells in {}",
    # navnene på hendelsene i kartet (synes i kartredigereren)
    "Ekstra vekst": "Extra growth",
    "Ekstra vekst 2": "Extra growth 2",
    "Hjelp til datamaskinen": "Help for the computer",
    "Ukeshjelp til datamaskinen": "Weekly help for the computer",
    "Nivå til datamaskinen": "Levels for the computer",
}

_FORAN = re.compile(r"\s*(?:\[[\d: /]+\]\s*)?(?:- )?")          # tid, stegnummer eller listestrek foran meldingen
_ORD = re.compile(r"\w+")
_mønstre = None


def _bygg():
    """Meldingene som regulære uttrykk, de med mest fast tekst først."""
    ut = []
    for no, en in MELDINGER.items():
        if "{}" in no:
            assert no.count("{}") == en.count("{}"), no
            ut.append((re.compile("(.*?)".join(re.escape(d) for d in no.split("{}"))), en.split("{}"),
                       len(no.replace("{}", ""))))
    return sorted(ut, key=lambda t: -t[2])


def _ett_ord(m):
    o = m[0]
    for d in (NØKLER, TYPER, LANDSKAP, GRUVER):
        if o in d:
            return d[o]
    return _id_engelsk(o)


def _verdi(v):
    """En verdi inni en melding: en melding i seg selv, eller ord fra oppskriften. Stier og filnavn røres ikke."""
    kant = len(v) - len(v.lstrip())
    ny = _melding(v[kant:])
    if ny is not None:
        return v[:kant] + ny
    if "\\" in v or "/" in v or ".h4c" in v or ".json" in v:
        return v
    return re.sub(r"'([^']*)'|\w+", lambda m: _ett_ord(m) if m[1] is None
                  else "'" + (MELDINGER.get(m[1]) or _ORD.sub(_ett_ord, m[1])) + "'", v)


def _melding(s):
    global _mønstre
    if s in MELDINGER:
        return MELDINGER[s]
    if _mønstre is None:
        _mønstre = _bygg()
    for uttrykk, deler, _ in _mønstre:
        m = uttrykk.fullmatch(s)
        if m:
            return deler[0] + "".join(_verdi(g) + d for g, d in zip(m.groups(), deler[1:]))
    return None


def oversett(tekst):
    """Teksten på engelsk når språket er engelsk (linje for linje); ellers, og når den er ukjent, uendret."""
    if not ENGELSK or not tekst:
        return tekst
    ut = []
    for linje in tekst.split("\n"):
        n = _FORAN.match(linje).end()
        ny = _melding(linje[n:])
        ut.append(linje if ny is None else linje[:n] + ny)
    return "\n".join(ut)
