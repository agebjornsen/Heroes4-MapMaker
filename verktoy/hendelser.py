"""Hendelser og skript i kartfila (se HENDELSER.md).

En tidsstyrt hendelse: u16 2, skript, melding, 7 x i32 ressurser, navn, u16 første dag, u16 hvor ofte,
u8 farger (1 << farge; i byer er bit 64 «ingen eier»), u8 hvem (1 menneske, 2 datamaskin, 3 begge), u16 0.
Et skript er et tre: tekstnøkkel og så verdiene. SEQUENCE er «seq», u16 antall barn og barna
(fra fasitkartene og spillets kart «War of the lords», som øker flere boliger i samme hendelse).
"""
import math
import struct

from sprak import oversett

MENNESKE, DATAMASKIN, BEGGE = 1, 2, 3
ALLE_FARGER = 0x3f          # rød, blå, grønn, oransje, lilla, turkis (ikke «ingen eier»)

# Ukevekst for de vanlige skapningene i hver bytype, i rekkefølgen til boligplassene 0-7 (0-1 nivå 1, 2-3 nivå 2,
# 4-5 nivå 3, 6-7 nivå 4). Tallene er fra 9. oktober 2026; skapningsportalen i Preserve er ikke med.
# Rekkefølgen innen hvert nivå er bare bekreftet for Academy (kartredigereren); de andre er antatt.
UKEVEKST_BY = {
    "Haven": [("Squire", 21), ("Crossbowman", 16), ("Pikeman", 9), ("Ballista", 6),
              ("Crusader", 4), ("Monk", 6), ("Champion", 4), ("Angel", 1)],
    "Academy": [("Dwarf", 18), ("Halfling", 23), ("Gold Golem", 6), ("Mage", 8),
                ("Naga", 4), ("Genie", 6), ("Dragon Golem", 2), ("Titan", 2)],
    "Necropolis": [("Skeleton", 25), ("Imp", 28), ("Ghost", 10), ("Cerberus", 6),
                   ("Vampire", 3), ("Venom Spawn", 3), ("Bone Dragon", 2), ("Devil", 2)],
    "Asylum": [("Bandit", 18), ("Orc", 16), ("Medusa", 6), ("Minotaur", 7),
               ("Efreet", 4), ("Nightmare", 4), ("Black Dragon", 1), ("Hydra", 2)],
    "Preserve": [("Sprite", 26), ("Wolf", 16), ("Elf", 8), ("White Tiger", 6),
                 ("Griffin", 4), ("Unicorn", 4), ("Faerie Dragon", 1), ("Phoenix", 1)],
    "Stronghold": [("Berserker", 19), ("Centaur", 9), ("Harpy", 8), ("Nomad", 6),
                   ("Cyclops", 3), ("Ogre Mage", 6), ("Thunderbird", 3), ("Behemoth", 2)],
}


def tekst(s):
    b = s.encode("latin-1")
    return struct.pack("<H", len(b)) + b


def seq(*barn):
    return tekst("seq") + struct.pack("<H", len(barn)) + b"".join(barn)


def inc_pop(plass, antall):
    """INCREASE DWELLING POPULATION: boligplass 0-7 i byens liste, antall skapninger."""
    return tekst("inc_pop") + struct.pack("<BH", plass, antall)


def tidsstyrt(skript, navn="Timed Event", første_dag=1, hvor_ofte=7, farger=ALLE_FARGER, hvem=DATAMASKIN,
              melding="", ressurser=(0,) * 7):
    return (struct.pack("<H", 2) + skript + tekst(melding) + struct.pack("<7i", *ressurser) + tekst(navn)
            + struct.pack("<HHBB", første_dag, hvor_ofte, farger, hvem) + bytes(2))


def _avrund(x):
    return max(1, math.floor(x + 0.5))      # vanlig avrunding (4,5 blir 5), minst 1


def ekstra_vekst(andel=0.5, bytype=None):
    """Tillegget per boligplass: (hver uke, hver 2. uke). Med kjent bytype: andel av veksten til hver skapning.
    Tilfeldig by (typen velges først i spillet): andel av snittveksten for nivået over alle bytypene. Andelen er
    ett tall, eller en liste med fire tall (nivå 1-4; boligplass 0-1 er nivå 1, 2-3 nivå 2 osv.). Blir tillegget
    under en halv skapning i uka, gis det heller annenhver uke (25 % av 2 drager = 1 drage hver 2. uke)."""
    andeler = [andel[p // 2] for p in range(8)] if isinstance(andel, list) else [andel] * 8
    if bytype:
        vekst = [v for _, v in UKEVEKST_BY[bytype]]
    else:
        snitt = [sum(v[p][1] for v in UKEVEKST_BY.values()) / len(UKEVEKST_BY) for p in range(8)]
        vekst = [(snitt[p - p % 2] + snitt[p - p % 2 + 1]) / 2 for p in range(8)]
    x = [a * v for a, v in zip(andeler, vekst)]
    return [_avrund(t) if t >= 0.5 else 0 for t in x], [_avrund(2 * t) if t < 0.5 else 0 for t in x]


def vekst_hendelser(andel=0.5, hvem=DATAMASKIN, melding="", bytype=None):
    """Hver 7. dag fra dag 1: byens boliger får ekstra skapninger, mens byens eier er «hvem». Tillegg under en halv
    skapning i uka kommer i en egen hendelse hver 14. dag."""
    uke, annenhver = ekstra_vekst(andel, bytype)
    ut = [tidsstyrt(seq(*(inc_pop(p, n) for p, n in enumerate(uke) if n)), oversett("Ekstra vekst"), 1, 7, ALLE_FARGER,
                    hvem, melding)]
    if any(annenhver):
        ut.append(tidsstyrt(seq(*(inc_pop(p, n) for p, n in enumerate(annenhver) if n)), oversett("Ekstra vekst 2"), 1, 14,
                            ALLE_FARGER, hvem))
    return ut


def daglige_ressurser(ressurser, hvem=DATAMASKIN):
    """Kartnivå: hver dag fra dag 1 får spillerne som er «hvem» ressursene (gull, tre, malm, krystall, svovel,
    kvikksølv, edelstein). Bytene er sjekket mot fasitkart 1 fra kartredigereren."""
    ressurser = tuple(ressurser) + (0,) * (7 - len(ressurser))
    return tidsstyrt(seq(), oversett("Hjelp til datamaskinen"), 1, 1, ALLE_FARGER, hvem, "", ressurser)


def ukentlige_ressurser(ressurser, hvem=DATAMASKIN, første_dag=8):
    """Kartnivå: hver 7. dag fra dag 8 (første dag i uke 2, samme ukedag som ukeveksten) får spillerne som er «hvem»
    ressursene, i samme rekkefølge som daglige_ressurser (10. november 2026: datamaskinen får gull og ressurser
    hver uke)."""
    ressurser = tuple(ressurser) + (0,) * (7 - len(ressurser))
    return tidsstyrt(seq(), oversett("Ukeshjelp til datamaskinen"), første_dag, 7, ALLE_FARGER, hvem, "", ressurser)


def inc_level(nivåer, mål=1):
    """INCREASE EXPERIENCE LEVEL: u8 mål, u8 antall nivåer. Mål 1 er det spillets kart «Gory Days» bruker i sine
    hendelser «Comp bonus» på kartnivå, som bare gjelder datamaskinen (antatt: alle heltene til spilleren)."""
    return tekst("inc_level") + struct.pack("<BB", mål, nivåer)


def ukentlige_nivåer(nivåer, hvem=DATAMASKIN):
    """Kartnivå: hver 7. dag fra dag 7 går heltene til spillerne som er «hvem» opp «nivåer» nivåer (som «Gory Days»:
    dag 7, hver 7. dag). Prøve: ikke sjekket i spillet ennå."""
    return tidsstyrt(seq(inc_level(nivåer)), oversett("Nivå til datamaskinen"), 7, 7, ALLE_FARGER, hvem)


_TOM_STANDARD =tekst("seq") + bytes(32) + b"\x7f\x03"     # en tom standardhendelse (Attacked, Captured ...)


def legg_til_byhendelser(post, *hendelser):
    """Ny objektpost for en by med tidsstyrte hendelser. Byen må ha de fire tomme standardhendelsene og
    ingen tidsstyrte hendelser fra før. Etter standardhendelsene kommer u32 antall tidsstyrte hendelser."""
    p = 0
    for _ in range(4):
        p = post.index(b"\x02\x00" + _TOM_STANDARD, p) + 2 + len(_TOM_STANDARD)
    antall, = struct.unpack_from("<I", post, p)
    assert antall == 0, "byen har tidsstyrte hendelser fra før"
    return post[:p] + struct.pack("<I", len(hendelser)) + b"".join(hendelser) + post[p + 4:]
