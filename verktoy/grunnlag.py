"""Felles grunnarbeid for kartlagerne: data, byer og helter, og fjell- og skogmassene."""
import collections
import json
import struct
import os
import pickle

import byggeklosser
import objekter
import pent
import stier
from kart import ULENDT, stoy


def last_data():
    """(klosser, helt, sammenheng, fg): byggeklosser, starthelten, reglene for plassering og
    «Final Grounds», som byene hentes fra."""
    klosser = pickle.load(open(stier.data("klosser.pkl"), "rb"))
    helt = pickle.load(open(stier.data("helt.bin"), "rb"))
    sammenheng = json.load(open(stier.data("sammenheng.json"), encoding="utf-8"))["objekter"]
    fg = byggeklosser.les_kart(os.path.join(byggeklosser.KARTMAPPE, "Contest Maps", "Final Grounds.h4c"))
    return klosser, helt, sammenheng, fg


def _hærer_i_diaspora():
    d = byggeklosser.les_kart(os.path.join(byggeklosser.KARTMAPPE, "Contest Maps", "Diaspora.h4c"))
    return [d["data"][o["pos"]:o["slutt"]] for o in d["objekter"] if o["type"] == "army"]


def tom_båt():
    """Posten til en tom båt uten eier, hentet fra Diaspora. En båt er en hær uten skapninger som har båtmerket
    (01 01 ff) rett etter de sju hærplassene."""
    for post in _hærer_i_diaspora():
        if post[18:25] == b"\xff" * 7 and post[25:28] == b"\x01\x01\xff":
            return post
    raise ValueError("fant ingen tom båt i Diaspora")


def sjømonstre():
    """Postene til sjøuhyrer og havfruer, hentet fra Diaspora (spillet velger antallet)."""
    poster = {}
    for post in _hærer_i_diaspora():
        if len(post) == 172 and post[18:21] == b"\x00\x01\x00" and post[21] in (38, 52):
            poster.setdefault(post[21], post)
    return [poster[n] for n in sorted(poster)]


def sett_båt(k, post, x, y):
    k.poster.append(("båt", x, y, objekter.flytt(post, x, y, 0)))
    k.opptatt.add((x, y))
    k.reservert.update((x + a, y + c) for a in (-1, 0, 1) for c in (-1, 0, 1))


def _fg_by(fg, x, y):
    o = next(o for o in fg["objekter"] if (o["x"], o["y"]) == (x, y))
    return bytearray(fg["data"][o["pos"]:o["slutt"]]), o["data_start"] - o["pos"]


# Byene i «Final Grounds»: (36, 6) er «castle.Random Town R», (34, 63) er «castle.Random Town»
BY_R, BY_VANLIG = (36, 6), (34, 63)

# Hvilke bygninger som kan bygges i byen: 6 byte rett foran «00 00» og den første standardhendelsen.
# Byene er kopiert fra spillets kart, der kartmakeren av og til har sperret bygninger (Asylum-byen fra «Bandits
# of the Rifen Maze» hadde nivå 4-boligene sperret: «bf ff 71 fe ff 07»). Vi tillater alt, som de fleste byene i
# spillets kart (49 av dem har akkurat denne verdien).
ALT_TILLATT = bytes.fromhex("bf ff ff ff ff 07")


def alt_tillatt(post):
    b = bytearray(post)
    s = b.index(b"\x02\x00\x03\x00seq")
    assert b[s - 2:s] == bytes(2) and b[s - 3] == 0x07
    b[s - 8:s - 2] = ALT_TILLATT
    return bytes(b)


def lås_bygninger(post, numre):
    """Sperr bygningene med disse numrene (biten med samme nummer i lista over tillatte bygninger)."""
    b = bytearray(post)
    s = b.index(bytes.fromhex("02000300") + b"seq")
    assert b[s - 2:s] == bytes(2) and b[s - 3] == 0x07
    maske = int.from_bytes(b[s - 8:s - 2], "little")
    for nr in numre:
        maske &= ~(1 << nr)
    b[s - 8:s - 2] = maske.to_bytes(6, "little")
    return bytes(b)


def spillerby(fg, farge, fra=BY_R):
    """Tilfeldig by av typen «samme som spilleren med denne fargen», eid av den spilleren."""
    b, ds = _fg_by(fg, *fra)
    assert b[ds + 4:ds + 12] == bytes([6, 0]) + b"player" and b[ds + 13:ds + 15] == bytes([8, 0])
    b[ds + 12] = farge
    b[ds + 15] = farge
    return alt_tillatt(b)


# Faste bytyper (byggeklosser fra spillets kart) og retningen skapningene deres har i spillets tabell
BYTYPER = {"Haven": ("castle.Haven.Fort R", "life"), "Preserve": ("castle.Preserve.fort r", "nature"),
           "Academy": ("castle.Academy.Fort R", "order"), "Necropolis": ("castle.Necropolis.fort r", "death"),
           "Asylum": ("castle.Asylum.Fort R", "chaos"), "Stronghold": ("castle.Stronghold.fort r", "might")}
# biten for bytypen i spillerens «tillatte byretninger» (kartstart.Spiller.retninger), lært fra spillets kart der
# en spiller eier en by av fast type. Uten den velger spillet retning selv, og helt og «samme type som spilleren»-
# boliger kan få en annen retning enn byen.
RETNINGSBIT = {"Haven": 0x01, "Academy": 0x02, "Necropolis": 0x04, "Asylum": 0x08, "Preserve": 0x10,
               "Stronghold": 0x20}


def legg_inn_garnison(post, ds, garnison, eier=6):
    """Sett eier og egen garnison i dataene til en by (tilfeldig eller fast bytype).

    Etter «08 00» kommer eieren, så «00 00» og en byte som sier om byen har egen garnison. Er den 1, følger
    «00 00» og sju plasser som i en hær: ff for tom, ellers 00, u16 versjon (1), i16 skapning, i16 antall, u16 0
    (lært fra nøytrale byer i spillets kart, f.eks. Diaspora og Bandits of the Rifen Maze)."""
    b = bytearray(post)
    seq = b.find(b"\x03\x00seq", ds)
    i = next(i for i in range(ds, seq) if b[i:i + 2] == b"\x08\x00" and b[i + 3:i + 6] == bytes(3))
    b[i + 2] = eier
    if not garnison:
        return bytes(b)
    assert len(garnison) <= 7
    plasser = b"".join(bytes([0]) + struct.pack("<HhhH", 1, nr, antall, 0) for nr, antall in garnison)
    plasser += bytes([0xff]) * (7 - len(garnison))
    return bytes(b[:i + 5] + bytes([1, 0, 0]) + plasser + b[i + 6:])


def nøytral_fast_by(klosser, bytype, garnison=None, eier=6):
    """(navn, post) for en by av en bestemt type (se BYTYPER), med egen garnison. Eier 6 er nøytral,
    ellers spillerens farge."""
    navn = BYTYPER[bytype][0]
    post = klosser[navn]["post"]
    ds = objekter.er_objekt(post, 0, 1000)["data_start"]
    return navn, alt_tillatt(legg_inn_garnison(post, ds, garnison, eier))


def sterk_garnison(rnd, retning=None, nivå_4=2, nivå_3=3, nivå_2=0):
    """En sterk, tilfeldig hær til en nøytral by: stabler av nivå 4 og nivå 3 (og nivå 2), alle fra samme retning
    (life, order, chaos, death, nature eller might; tilfeldig hvis ikke gitt), så de hører sammen
    med byen og ikke ville sloss innbyrdes."""
    import analyse
    import ressurser
    _, rader = ressurser.skapninger()
    info = {r["Keyword"].lower(): (int(r["Level"]), r["Alignment"].strip().lower()) for r in rader
            if r["Level"].strip().isdigit()}
    ikke = {"ballista", "catapult", "peasant", "sea monster", "mermaid"}   # beleiringsvåpen og sjøskapninger passer ikke
    retninger = collections.defaultdict(lambda: collections.defaultdict(list))
    for i, s in enumerate(analyse.SKAPNINGER):
        if s in info and s not in ikke:
            nivå, r = info[s]
            retninger[r][nivå].append(i)
    if retning is None:
        retning = rnd.choice(sorted(r for r, n in retninger.items() if len(n[4]) >= 1 and len(n[3]) >= 2))
    utvalg = retninger[retning.lower()]
    fire = rnd.sample(utvalg[4], min(nivå_4, len(utvalg[4])))
    tre = rnd.sample(utvalg[3], min(nivå_3, len(utvalg[3])))
    ut = [(nr, rnd.randint(3, 6)) for nr in fire] + [(nr, rnd.randint(8, 15)) for nr in tre]
    if nivå_2:          # (trekkes bare når det trengs, så eldre kart blir like)
        ut += [(nr, rnd.randint(12, 20)) for nr in rnd.sample(utvalg[2], min(nivå_2, len(utvalg[2])))]
    return ut


BAK_BYEN = 2        # så mange ruter bak byen som skjules av bygningene


def bak_byen(bx, by, b=6, h=6, n=BAK_BYEN):
    """Rutene rett bak en by. Spillet tegner kartet på skrå med porten mot betrakteren (+y), så byen skjuler
    rutene på de to bakre sidene (mindre x og mindre y). Der kan man verken se eller klikke (10. november
    2026: steingruva rett bak byen kunne ikke nås; gruva og vakta sto i ruta bak byen)."""
    return ({(x, y) for x in range(bx - n, bx + b) for y in range(by - n, by)}
            | {(x, y) for x in range(bx - n, bx) for y in range(by - n, by + h)})


def sett_by(k, navn, kloss, post, bx, by):
    """En by (6 x 6) med 3 ruter fri plass rundt. Rutene bak byen regnes som stengt, så ingenting settes der og
    ingen sti går der."""
    k.poster.append((navn, bx, by, objekter.flytt(post, bx, by, 0)))
    k.opptatt.update(k.ruter(kloss, bx, by))
    k.opptatt.update(c for c in bak_byen(bx, by) if c in k.felt)
    k.reservert.update(k.ramme(kloss, bx, by, 3))
    k.viktige.append((bx, by, 6, 6))


def sett_helt(k, helt, farge, hx, hy, luft=1):
    b = bytearray(objekter.flytt(helt, hx, hy, 0))
    b[15] = farge
    k.poster.append(("helt", hx, hy, bytes(b)))
    k.opptatt.add((hx, hy))
    k.reservert.update((hx + a, hy + c) for a in range(-luft, luft + 1) for c in range(-luft, luft + 1))


def fjell_og_skog(k, pen, rnd, kandidater, alltid, fjellmark=ULENDT):
    """Fjell og skog i store, sammenhengende masser (KARTREGLER.md, regel 8), tettest langs grensene.

    kandidater: ruter der massene kan stå. alltid: {rute: pent.FJELL/pent.SKOG} for grensene.
    Fjellene står på ulendt mark (fjellmark; None: marka beholdes, som under jorden). Gir k.masse."""
    nær_grense = {}
    ko = collections.deque()
    for g in k.grense:
        nær_grense[g] = 0
        ko.append(g)
    while ko:
        c = ko.popleft()
        if nær_grense[c] >= 8:
            continue
        for dx, dy in pent.NABOER:
            n = (c[0] + dx, c[1] + dy)
            if n in k.felt and n not in nær_grense:
                nær_grense[n] = nær_grense[c] + 1
                ko.append(n)
    f1, f2 = stoy(k.s, rnd, 8), stoy(k.s, rnd, 6)

    def bonus(c):
        return 0.45 * max(0, 1 - nær_grense.get(c, 99) / 7)
    k.masse = pen.masser(kandidater, lambda c: f1(*c) + bonus(c), lambda c: f2(*c) + bonus(c) / 2, 0.13, 0.20, alltid)
    for c, slag in k.masse.items():
        if slag == pent.FJELL and k.er_land(*c) and fjellmark is not None:
            k.terreng[c] = (fjellmark, 0)
    return k.masse
