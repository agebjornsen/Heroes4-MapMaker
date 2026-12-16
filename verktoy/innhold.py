"""Hva kartene fylles med: lister over bygninger, skatter og ressurser som alle kartformer bruker.

Hvor i området hver bygning settes (langs veien, før en kamp, ved grensen ...), står i bygninger.py.
"""

# Skoler i par: (magi, ikke-magi, minste og største avstand fra borgen).
# Witch's Hut / Beastmaster's Hut: én grunnferdighet gratis. School of Magic / School of War:
# én grunnferdighet for 2000 gull. Library / Veteran's Guild: hever en ferdighet du har.
SKOLER = [("Skill Enhancer.Witch's Hut", "Skill Enhancer.beastmaster's hut", 12, 24),
          ("Skill Enhancer.School of Magic", "Skill Enhancer.School of War", 16, 30),
          ("Skill Enhancer.Library", "Skill Enhancer.Veteran's_Guild", 20, 34)]

# Besøkssteder i grupper av omtrent like nyttige varianter: (antall, varianter, avstand fra borgen).
# Hver spiller trekker sine egne, vektet etter hvor ofte spillets kart bruker dem.
BESØKSSTEDER = [
    (1, ["movement modifiers.Water Trough", "movement modifiers.Oasis"], 5, 16),                # hver dag
    (1, ["movement modifiers.Stables", "movement modifiers.Rally Flag"], 5, 18),                # i flere dager
    (2, ["power ups.Fountain of Fortune", "moral-luck boosters.Clover Field", "moral-luck boosters.Adventurers Totem",
         "moral-luck boosters.luck Stone", "moral-luck boosters.Rainbow", "moral-luck boosters.Random Temple"], 14, 36),
    (1, ["power ups.Spring of Speed", "power ups.Fountain of Vigor", "power ups.Fountain of Strength"], 14, 36),
    (1, ["power ups.Arena", "power ups.Mercenary Camp"], 14, 30),
    (1, ["Power Ups.Learning Stone", "Scholars.Random Scholar"], 10, 24),
    (1, ["power ups.Tree of Knowledge"], 18, 32),
    (1, ["power ups.Sphinx"], 24, 36),
    (1, ["Mana Rechargers.magic well", "Mana Rechargers.Magic Fountain"], 22, 36),
    (1, ["miscellaneous.Sanctuary"], 18, 36),
    (1, ["Shroud Removers.Tower", "Shroud Removers.Redwood Tree"], 18, 36),
    (1, ["miscellaneous.Trading Post", "miscellaneous.BlackSmith"], 8, 20),
]
# Engangsskatter som forsvinner etter ett besøk; de legges i skattesteder med vakt
EDELSTEINER = ["power ups.Ruby", "power ups.Sapphire", "power ups.Emerald", "power ups.Opal"]
# Skattekamre etter hvor sterke vaktene er (erfaring fra spillets table.creature_banks):
BANKER_LETTE = ["creature bank.Bandit Camp", "creature bank.Imp Cache", "creature bank.Red Dwarf Mines",
                "creature bank.ruins", "creature bank.Graveyard", "creature bank.Keep"]          # 200-530
BANKER_MIDDELS = ["creature bank.Crypt", "creature bank.Ivory Tower", "creature bank.Harpy Nest",
                  "creature bank.Forest Glenn", "creature bank.Lair", "creature bank.Labyrinth",
                  "creature bank.Temple"]                                                       # 630-1070
BANKER_STERKE = ["creature bank.Griffin Nest", "creature bank.Pyramid"]                         # ca. 1550
# Altere som lærer bort én bestemt ferdighet
ALTERE_MAGI = ["Scholars.Priest", "Scholars.Scholar", "Scholars.Lich", "Scholars.Sorcerer", "Scholars.Druid"]
ALTERE_ANDRE = ["Scholars.Combat", "Scholars.Tactician", "Scholars.Scout", "Scholars.Noble"]
# Manakilder i midten
MANAKILDER_MIDT = ["Mana Rechargers.magic spring", "Mana Rechargers.Lake of the Scarlet Swan",
                   "Mana Rechargers.Magician's Pool"]
# Bygninger som står én gang i midten (per runde på store kart)
MIDTBYGNINGER = ["Skill Enhancer.War College", "Skill Enhancer.Magic University", "power ups.Training Grounds",
                 "power ups.Sacred Fountain", "shrines.Random 4", "shrines.Random 5", "Shroud Removers.Redwood Tree",
                 "mine.Weekly.Crystal Pool", "power ups.Sphinx", "miscellaneous.tavern", "miscellaneous.Sanctuary"]

# Løse ting
SMÅ = ["Resources.Gold", "Resources.Wood", "Resources.Ore", "Resources.Random Resource"]
SJELDNE_HAUGER = ["Resources.Gem", "Resources.Crystal", "Resources.Mercury", "Resources.Sulfur"]
KISTER = ["Resources.Treasure Chest", "Resources.Treasure Chest", "Resources.Mage's Chest",
          "Resources.Traveler's backpack", "Resources.Skeleton"]

# Typer som kan stå tett (gjelder ikke regelen om avstand mellom like bygninger)
LØSE = {"material_pile", "random_material_pile", "treasure", "corpse", "campfire", "random_monster",
        "artifact", "random_artifact", "random_potion", "decorative"}
MIN_LIKE = 20   # minste avstand mellom to like bygninger (KARTREGLER.md, regel 4); var 14 til kart 10

TERRENGNAVN = {"vann": 0, "gress": 1, "ulendt": 2, "sump": 3, "vulkansk": 4, "snø": 5, "sand": 6,
               "jord": 7, "underjordisk": 8}

# havet, etter hvor mange spillets kart har per 100 ruter hav: (navn, antall per 100 ruter, minst så langt fra borgene)
HAVET = [("creature bank.Pirate Islands", 0.03, 60), ("creature bank.Derelict Ship", 0.06, 50),
         ("creature bank.Shipwreck", 0.1, 40), ("creature bank.Shipwreck 2", 0.1, 40),
         ("Shroud Removers.Cartographer", 0.02, 30), ("water objects.Dolphin School", 0.06, 25),
         ("moral-luck boosters.Oyster", 0.05, 25), ("water objects.Shipwreck Survivor", 0.06, 20),
         ("water objects.buoy", 0.08, 15), ("water objects.Sea Chest", 0.25, 15), ("water objects.flotsam", 0.15, 0),
         ("water objects.Flotsam 2", 0.2, 0), ("water objects.Flotsam 3", 0.3, 0), ("water objects.Flotsam 4", 0.3, 0)]
HAV_MONSTRE = 0.12    # sjømonstre per 100 ruter, ved de verdifulle funnene
