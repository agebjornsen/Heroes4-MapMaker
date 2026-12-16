"""Hva hver type område fylles med. Motoren kaller én funksjon per område.

Avstandene er laget for et hjemområde på ca. 3500 ruter (radius ca. 33). `skala` strekker dem
for større eller mindre områder.
"""
from innhold import (ALTERE_ANDRE, ALTERE_MAGI, BANKER_LETTE, BANKER_MIDDELS, BANKER_STERKE, BESØKSSTEDER,
                     EDELSTEINER, KISTER, MANAKILDER_MIDT, MIDTBYGNINGER, SJELDNE_HAUGER, SKOLER, SMÅ)
from kart import ULENDT


def spillerområde(pl, regler, rnd, sone, se, farge, grenser, skala=1.0, bibliotek=True, nær=None):
    """Et hjemområde rundt spillerens borg (se = sentrum av borgen). bibliotek=False: et magialter (lærer bort én
    bestemt magiferdighet) i stedet for biblioteket. nær=(område, sentrum): tre, malm og de løse haugene legges rundt
    en annen by (en spiller som starter uten by)."""
    def a_b(a, b):
        return a * skala, b * skala

    sett, skattested, klosser = pl.sett, pl.skattested, pl.klosser
    gjenstand, trekk, velg, vel, gruver = regler.gjenstand, regler.trekk, regler.velg, regler.vel, regler.gruver
    # nær borgen: tre og malm, en vindmølle og noen få løse hauger; resten voktet av svake monstre
    ns, nse = nær or (sone, se)
    sett(velg(gruver["tre"]), ns, nse, *a_b(6, 12))
    sett(velg(gruver["malm"]), ns, nse, *a_b(6, 13), niva=1)
    sett("mine.Weekly.windmill", ns, nse, *a_b(6, 13))
    for navn in ["Resources.Wood", "Resources.Ore", "Resources.Gold", "Resources.Campfire"]:
        sett(navn, ns, nse, *a_b(5, 11))
    skattested(1, ["Resources.Wood", "Resources.Ore", "Resources.Gold"], ns, nse, *a_b(8, 14))
    skattested(1, ["Resources.Treasure Chest", "Resources.Campfire"], ns, nse, *a_b(8, 14))
    # lenger ut: gull og tre av fire sjeldne gruver, voktet
    sett(velg(gruver["gull"]), sone, se, *a_b(18, 34), niva=2)
    sjeldne = ["krystall", "svovel", "edelstein", "kvikksølv"]
    rnd.shuffle(sjeldne)
    for r in sjeldne[:3]:
        sett(velg(gruver[r]), sone, se, *a_b(16, 36), niva=rnd.choice([1, 2]))
    sett(velg([n for n, v in klosser.items() if v["type"] == "weekly_material_generator" and regler.kan_brukes(n)]),
         sone, se, *a_b(10, 22))   # ukentlige kilder må holdes: nær borgen
    for navn in ["creature generators.Random Creature 2x1", "creature generators.Random Creature 2x2"]:
        sett(navn, sone, se, *a_b(14, 32), niva=2, farge=farge)
    # skoler: like mange for magi og for andre ferdigheter, parvis på samme avstand
    for magi, krig, a, b in SKOLER:
        if magi == "Skill Enhancer.Library" and not bibliotek:
            magi = trekk(ALTERE_MAGI)[0]
        for navn in rnd.sample([magi, krig], 2):
            sett(navn, sone, se, *a_b(a, b))
    for navn in ["shrines.Random 1", "shrines.Random 2", "shrines.Random 3"]:
        sett(navn, sone, se, *a_b(14, 36))
    # skattekamre og besøkssteder: hver spiller trekker sine egne blant likeverdige varianter
    sett(trekk(BANKER_LETTE)[0], sone, se, *a_b(18, 36))
    sett(trekk(BANKER_MIDDELS)[0], sone, se, *a_b(22, 38))
    for antall, varianter, a, b in BESØKSSTEDER:
        for navn in trekk(varianter, antall):
            pl.besøk(navn, sone, se, *a_b(a, b + 2), grenser=grenser)
    # løse ting og voktede skattesteder
    for navn in vel(SMÅ, 5) + vel(KISTER, 4) + [gjenstand("Potion")]:
        sett(navn, sone, se, *a_b(12, 36))
    for niva in (1, 1, 2):
        skattested(niva, vel(SMÅ, rnd.choice([2, 3])), sone, se, *a_b(14, 30))
    edelsteiner = trekk(EDELSTEINER, 2)
    skattested(1, [gjenstand("Treasure"), edelsteiner[0]], sone, se, *a_b(14, 28))
    skattested(2, vel(KISTER, 2) + vel(SJELDNE_HAUGER), sone, se, *a_b(16, 36))
    skattested(2, ["Resources.Mage's Chest", edelsteiner[1]], sone, se, *a_b(16, 36))
    skattested(1, ["Resources.Medicine Wagon", "Resources.Random Resource"], sone, se, *a_b(14, 30))
    skattested(2, [gjenstand("Treasure"), "Resources.Gold"], sone, se, *a_b(18, 36))
    skattested(3, [gjenstand("Minor"), "Resources.Treasure Chest", "Resources.Gold"], sone, se, *a_b(22, 32))
    skattested(2, [gjenstand("Minor")] + vel(SJELDNE_HAUGER), sone, se, *a_b(20, 36))


def gruver_under(pl, regler, rnd, sone, se, radius):
    """Gruver i et område under jorden: en gullgruve og to sjeldne, voktet (28. oktober 2026: gruvene fordeles
    på begge nivåene, ikke bare de sjeldne under jorden som i Diaspora)."""
    b = max(10, radius - 2)
    sjeldne = ["krystall", "svovel", "edelstein", "kvikksølv"]
    rnd.shuffle(sjeldne)
    for r in ["gull"] + sjeldne[:2]:
        pl.sett(regler.velg(regler.gruver[r]), sone, se, 8, b, niva=rnd.choice([2, 3]))


LANGT = 36   # det mest verdifulle i midten ligger minst så langt fra spillernes borger (KARTREGLER.md, regel 12)


def midtområde(pl, regler, sone, se, radius, runder=1):
    """Det felles midtområdet: sterke monstre, skattekamre, relikvier og universitetene.
    runder: hvor mange ganger innholdet legges ut (etter områdets størrelse)."""
    sett, skattested = pl.sett, pl.skattested
    gjenstand, trekk, vel = regler.gjenstand, regler.trekk, regler.vel
    b = radius - 2
    brukte = set()
    for _ in range(runder):
        # ikke det samme skattekammeret to ganger i midten, så lenge det finnes andre å velge
        middels = [n for n in BANKER_MIDDELS if n not in brukte] or BANKER_MIDDELS
        sterke = [n for n in BANKER_STERKE if n not in brukte] or BANKER_STERKE
        for navn in trekk(middels, 2) + trekk(sterke):
            brukte.add(navn)
            sett(navn, sone, se, 10, b)
        skattested(3, [gjenstand("Major"), "Resources.Treasure Chest"], sone, se, 8, b, minst_fra_borg=LANGT)
        skattested(3, [gjenstand("Minor"), "Resources.Gem", "Resources.Gold"], sone, se, 8, b)
        skattested(3, [gjenstand("Treasure"), "Resources.Mage's Chest"], sone, se, 8, b)
        skattested(4, [gjenstand("Relic")], sone, se, 8, b, minst_fra_borg=LANGT + 6)
        for navn in MIDTBYGNINGER + trekk(ALTERE_MAGI) + trekk(ALTERE_ANDRE) + trekk(MANAKILDER_MIDT):
            sett(navn, sone, se, 8, b)
        # styrke før kampene i midten
        for navn in ["power ups.Pool of Power", "moral-luck boosters.Faerie Ring"]:
            pl.besøk(navn, sone, se, 6, b)
        sett("creature generators.Random Creature 3x3", sone, se, 10, b, niva=3, farge=None)
        for navn in vel(SMÅ + SJELDNE_HAUGER, 3) + vel(KISTER, 2):
            sett(navn, sone, se, 6, b)
        skattested(2, vel(SMÅ + SJELDNE_HAUGER, 3), sone, se, 8, b)
        skattested(2, vel(KISTER, 2), sone, se, 8, b)
        skattested(3, vel(SJELDNE_HAUGER, 2) + vel(KISTER), sone, se, 8, b)
    # hester for den ulendte marka i midten
    k = pl.k
    if any(t == ULENDT for q, (t, _) in k.terreng.items() if k.sone.get(q) == sone):
        for _ in range(runder):
            sett("movement modifiers.Barbarian's Camp", sone, se, 10, b - 2)
