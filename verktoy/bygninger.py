"""Hva bygningene på eventyrkartet gjør, og hvor de er mest til nytte.

Kilder: spillets egne hjelpetekster (text.h4r, table.Adventure Object), manualen (H4Manual.pdf)
og Might and Magic-wikien («List of adventure map structures in Heroes IV»). Se BYGNINGER.md.

Plassering (PLASS):
- "vei":      langs veien ut fra borgen, der heltene går hver dag (bevegelse).
- "før_kamp": noen ruter fra et skattekammer, en passasje eller en sterk vakt (virker til neste kamp).
- "grense":   ved passasjen ut av spillerens område (utsikt, tilflukt).
- "hjem":     nær borgen, der det er lett å forsvare (ukentlige kilder, handel).
- "ute":      langt ute, der heltene er etter kampene (fyll på trollkraft).
- "vanlig":   i spillerens område på oppgitt avstand (varige forbedringer, skoler).
- "skatt":    forsvinner etter ett besøk; legges i skattesteder med vakt.
"""

# navn: (hva den gjør, hvor ofte, plass)
BYGNINGER = {
    # --- bevegelse ---
    "movement modifiers.Water Trough": ("+7 bevegelse", "én gang per dag", "vei"),
    "movement modifiers.Oasis": ("+10 bevegelse", "én gang per dag", "vei"),
    "movement modifiers.Stables": ("+5 bevegelse hver dag i 7 dager", "per uke", "vei"),
    "movement modifiers.Rally Flag": ("+1 bevegelse hver dag i 28 dager", "per måned", "vei"),
    "movement modifiers.Barbarian's Camp": ("+2 bevegelse, ingen straff på ulendt mark i 7 dager", "per uke", "vei"),
    # --- til neste kamp ---
    "power ups.Fountain of Fortune": ("+1 flaks i neste kamp", "til neste kamp", "før_kamp"),
    "moral-luck boosters.Clover Field": ("+1 flaks i neste kamp", "til neste kamp", "før_kamp"),
    "moral-luck boosters.Faerie Ring": ("+1 flaks i neste kamp", "til neste kamp", "før_kamp"),
    "moral-luck boosters.Rainbow": ("+2 flaks i neste kamp", "til neste kamp", "før_kamp"),
    "moral-luck boosters.Adventurers Totem": ("flaks og moral i neste kamp (Idol of Fortune)", "til neste kamp",
                                              "før_kamp"),
    "moral-luck boosters.luck Stone": ("+1 flaks og +1 moral i neste kamp (Blessing Stone)", "til neste kamp",
                                       "før_kamp"),
    "moral-luck boosters.Random Temple": ("+2 moral for skapninger av templets retning, +1 for naboretningene",
                                          "til neste kamp", "før_kamp"),
    "power ups.Spring of Speed": ("+2 fart for heltene", "til neste kamp", "før_kamp"),
    "power ups.Fountain of Strength": ("+20 % skade for heltene", "til neste kamp", "før_kamp"),
    "power ups.Fountain of Vigor": ("+20 % liv for heltene", "til neste kamp", "før_kamp"),
    "power ups.Pool of Power": ("+20 % skade og +20 % liv for heltene", "til neste kamp", "før_kamp"),
    # --- varige forbedringer (én gang per helt) ---
    "power ups.Arena": ("+3 forsvar for alltid", "én gang per helt", "vanlig"),
    "power ups.Training Grounds": ("+3 angrep for alltid", "én gang per helt", "vanlig"),
    "power ups.Mercenary Camp": ("+3 fart for alltid", "én gang per helt", "vanlig"),
    "power ups.Sacred Fountain": ("+3 trollkraftpoeng for alltid", "én gang per helt", "vanlig"),
    "Power Ups.Learning Stone": ("+1000 erfaring", "én gang per helt", "vanlig"),
    "power ups.Sphinx": ("500 erfaring, +500 for hver Dream Teacher helten har besøkt før", "én gang per helt",
                         "vanlig"),
    "power ups.Tree of Knowledge": ("ett nivå opp for 2500 gull eller 5 edelsteiner", "én gang per helt", "vanlig"),
    "Scholars.Random Scholar": ("lærer bort én tilfeldig ferdighet", "én gang", "vanlig"),
    # --- engangsskatter (forsvinner) ---
    "power ups.Ruby": ("+6 angrep for én helt", "forsvinner", "skatt"),
    "power ups.Sapphire": ("+6 forsvar for én helt", "forsvinner", "skatt"),
    "power ups.Opal": ("+6 trollkraftpoeng for én helt", "forsvinner", "skatt"),
    "power ups.Emerald": ("+2 fart for én helt", "forsvinner", "skatt"),
    "Resources.Medicine Wagon": ("en drikk eller to", "forsvinner", "skatt"),
    # --- trollkraft ---
    "Mana Rechargers.magic well": ("fyller trollkraft til 35 %", "per besøk", "ute"),
    "Mana Rechargers.Magic Fountain": ("fyller trollkraft til 50 %", "per besøk", "ute"),
    "Mana Rechargers.Magician's Pool": ("fyller trollkraft til 65 %", "per besøk", "ute"),
    "Mana Rechargers.Lake of the Scarlet Swan": ("fyller trollkraft til 80 %", "per besøk", "ute"),
    "Mana Rechargers.magic spring": ("fyller trollkraft helt opp", "per besøk", "ute"),
    "Mana Rechargers.Mana Vortex": ("dobler trollkraften", "per besøk", "ute"),
    # --- annet ---
    "Shroud Removers.Tower": ("viser en stor del av kartet rundt", "én gang", "grense"),
    "Shroud Removers.Redwood Tree": ("viser en stor sirkel av kartet rundt", "én gang", "grense"),
    "miscellaneous.Sanctuary": ("hæren kan ikke angripes (200 gull per dag), vekker opp døde helter", "alltid",
                                "grense"),
    "miscellaneous.tavern": ("leie nye helter", "alltid", "ute"),
    "miscellaneous.Trading Post": ("bytte ressurser billigere enn på markedet", "alltid", "hjem"),
    "miscellaneous.BlackSmith": ("kjøpe små gjenstander (drikker, våpen, skjold)", "alltid", "hjem"),
}

PLASS = {navn: v[2] for navn, v in BYGNINGER.items()}
