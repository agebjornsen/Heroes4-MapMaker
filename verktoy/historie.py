"""Skrive historie: hendelser på kartnivå, mål, utløsere, sprengning, seerhytter og navngitte helter.

Formatet er lest fra kampanjekartene (KAMPANJER.md, skript.py). Tekst skrives som Windows-1252.
Spillermål i skript: 0 eieren, 1 spilleren som har tur, 3 + farge en bestemt spiller.
"""
import struct

import kartstart
import objekter
import skript
from hendelser import BEGGE, MENNESKE, tekst

EIER, NÅ = 0, 1


def spiller(farge):
    return 3 + farge


def _u16(*v):
    return struct.pack(f"<{len(v)}H", *v)


# ---------- skript ----------
def seq(*barn):
    return tekst("seq") + _u16(len(barn)) + b"".join(barn)


def melding(s):
    return tekst("text") + tekst(s) + _u16(0)


def hvis(bet, så, ellers=None):
    return tekst("if") + bet + så + (ellers or seq())


def navngitt(nøkkel, navn):
    return tekst(nøkkel) + tekst(navn)


def spreng(navn):
    return navngitt("detonate", navn)


def kjør(navn):
    return navngitt("gosub", navn)


def seier(p):
    return tekst("win") + bytes([p])


def tap(p):
    return tekst("lose") + bytes([p])


def nytt_mål(p, s):
    """To handlinger; bruk seq(*nytt_mål(...))."""
    return tekst("clear_vc_text") + bytes([p]), tekst("set_vc_text") + bytes([p]) + tekst(s)


def sett_bool(navn, verdi=True):
    return tekst("set_bool") + tekst(navn) + tekst("true" if verdi else "false")


def gi_skapning(nr, antall, mål=0):
    return tekst("give_creature") + bytes([mål]) + _u16(nr, antall)


def ta_ressurser(*r, mål=NÅ):
    r = tuple(r) + (0,) * (7 - len(r))
    return tekst("take_material") + bytes([mål]) + struct.pack("<7i", *r)


def gi_gjenstand(*nr, mål=NÅ):
    return tekst("give_artifact") + bytes([mål]) + _u16(len(nr), *nr)


def ta_gjenstand(*nr, mål=NÅ):
    return tekst("rem_artifact") + bytes([mål]) + _u16(len(nr), *nr)


def gi_ressurser(*r, mål=NÅ):
    r = tuple(r) + (0,) * (7 - len(r))
    return tekst("give_material") + bytes([mål]) + struct.pack("<7i", *r)


def bygg(nr):
    """Bygg bygning nummer nr i byen hendelsen hører til (Tarkin 3: «build» 16 = Mansion). Numrene står i
    kartredigererens tabell: 12-19 boligene (nivå 1-4, to per nivå), 32 Undead Transformer."""
    return tekst("build") + bytes([nr])


def tall(n):
    return tekst("lit") + struct.pack("<i", n)


def sett_tall(navn, uttrykk):
    return navngitt("set_num", navn) + (tall(uttrykk) if isinstance(uttrykk, int) else uttrykk)


def pluss(navn, n):
    """Tallet i variabelen `navn` pluss n (n kan være negativ)."""
    return tekst("+" if n >= 0 else "-") + var(navn) + tall(abs(n))


def kamp(hær, ved_seier, ved_tap=None):
    """Bakhold. hær: [(skapning, antall)], høyst 7. I fila står tapet først, så seieren (Death-Life 1, Three Queens)."""
    plasser = b"".join(b"\x00" + _u16(1, nr, n, 0) for nr, n in hær) + b"\xff" * (7 - len(hær))
    return tekst("combat") + bytes(3) + plasser + (ved_tap or seq()) + ved_seier


FJERN = tekst("rem_event")


# ---------- betingelser ----------
def og(a, b):
    return tekst("and") + a + b


def ikke(a):
    return tekst("not") + a


def var(navn):
    return navngitt("var", navn)


def eier_by(p, navn):
    return tekst("owns_town") + bytes([p]) + tekst(navn)


def eller(a, b):
    return tekst("or") + a + b


def har_helt(navn, mål=EIER):
    """Hæren som besøker, har helten med (Death 3: «Only Gauldoth Half-Dead can take control of this tower»)."""
    return tekst("has_hero") + bytes([mål]) + tekst(navn)


def død(helt):
    return navngitt("is_dead", helt)


def fanget(helt):
    return navngitt("is_imprisoned", helt)


def har_ressurs(slag, antall, mål=NÅ):
    """slag: 0 gull, 1 tre, 2 malm, ..."""
    return tekst(">=") + tekst("materials") + bytes([mål, slag]) + tekst("lit") + struct.pack("<i", antall)


def sammenlign(tegn, navn, n):
    """tegn: ==, <, >, <=, >="""
    return tekst(tegn) + var(navn) + tall(n)


def har_gjenstand(nr, mål=EIER):
    return tekst("has_artifact") + bytes([mål, 1]) + _u16(nr)


def bare_helter():
    """Ingen skapninger i hæren (Prelude to Invasion)."""
    return tekst("==") + tekst("total_creatures") + b"\x00" + tall(0)


def er_menneske():
    return tekst("is_human") + bytes([NÅ])


# ---------- hendelser på kartnivå ----------
def tidsstyrt(navn, dag, skriptet=None, s="", hver=0, farger=0x3f, hvem=MENNESKE, ressurser=()):
    ressurser = tuple(ressurser) + (0,) * (7 - len(ressurser))
    return (_u16(0, 2) + (skriptet or seq()) + tekst(s) + struct.pack("<7i", *ressurser) + tekst(navn) + _u16(dag, hver)
            + bytes([farger, hvem]))


def utløsbar(navn, skriptet, s=""):
    """Kjøres med kjør(navn)."""
    return _u16(0, 2) + skriptet + tekst(s) + bytes(28) + tekst(navn)


def stadig(navn, skript):
    return _u16(0, 2) + skript + tekst(navn)


def plassert(navn, skript, farger=0x3f, hvem=MENNESKE):
    return _u16(1, 2) + skript + tekst("") + bytes(28) + bytes([farger, hvem]) + tekst(navn)


def start(storrelse, nivaer, spillere, navn, beskrivelse, mål, tap_tekst=None, tidsstyrte=(), utløsbare=(), stadige=(),
          plasserte=(), vanskelighet=1, vanlig_seier=False, lag=None):
    """Kartstarten med egne mål. Vanlig seier (slå alle motstandere) er av, med mindre vanlig_seier=True.
    lag: lister med farger som er på lag (kartstart.lagbits)."""
    d = kartstart.lag_start(storrelse, nivaer, spillere, navn, beskrivelse, vanskelighet, lag=lag)
    bits = kartstart.lagbits(spillere, lag)
    n = len(bits)
    hale = kartstart._FAST1[19:] + kartstart.spillerhale(spillere) + kartstart._FAST2
    hode = d[:len(d) - len(hale) - 19]
    assert hode.endswith(bytes(bits)) and n == hode[-n - 1]

    def valgfri(s):
        return b"\x01" + tekst(s) if s else b"\x00"
    ut = hode + valgfri(tap_tekst) + valgfri(mål) + bytes([vanlig_seier]) + bytes(5)
    for liste in (tidsstyrte, utløsbare, stadige, plasserte):
        ut += _u16(len(liste)) + b"".join(liste)
    ut += bytes(3) + hale
    lest, r = skript.les_kartnivaa(ut)          # les tilbake: feil antall i et skript ville krasjet spillet
    assert r.data[r.pos:] == bytes(3) + hale, "hendelsene kan ikke leses tilbake"
    assert [len(lest[k]) for k in ("tidsstyrte", "utlosbare", "stadige", "plasserte")] == [
        len(tidsstyrte), len(utløsbare), len(stadige), len(plasserte)]
    return ut


# ---------- objekter ----------
def _hode(klosser, navn):
    post = klosser[navn]["post"]
    return post[:objekter.er_objekt(post, 0, 1000)["data_start"]]


def markør(klosser, navn, hendelse):
    """Usynlig utløser (Editor.Event Trigger) eller sprengladning (Editor.Bomb) som viser til en hendelse."""
    return {**klosser[navn], "post": _hode(klosser, navn) + _u16(1) + tekst(hendelse)}


def skilt(klosser, s, navn="miscellaneous.Sign"):
    return {**klosser[navn], "post": _hode(klosser, navn) + _u16(1) + tekst(s)}


def seerhytte(klosser, kloss, navn, kort, første, ikke_klart, betingelse, spørsmål, belønning, etterpå):
    return {**klosser[kloss], "post": _hode(klosser, kloss) + _u16(2) + b"".join(map(tekst, (navn, kort, første, ikke_klart)))
            + _u16(2) + seq() + _u16(2) + betingelse + tekst(spørsmål) + _u16(2) + belønning + tekst(etterpå)}


def oppdragsvakt(klosser, kloss, navn, kort, første, ikke_klart, betingelse, spørsmål, skriptet):
    """Vakt som forsvinner når kravet er oppfylt (quest_guard)."""
    return {**klosser[kloss], "post": _hode(klosser, kloss) + _u16(2) + b"".join(map(tekst, (navn, kort, første, ikke_klart)))
            + _u16(2) + seq() + _u16(2) + betingelse + tekst(spørsmål) + _u16(2) + skriptet}


def port(klosser, kloss, navn, kort, første, ikke_klart, betingelse):
    """Port som blir stående og slipper inn den som oppfyller kravet (quest_gate)."""
    return {**klosser[kloss], "post": _hode(klosser, kloss) + _u16(1) + b"".join(map(tekst, (navn, kort, første, ikke_klart)))
            + _u16(2) + seq() + _u16(2) + betingelse}


def utløsbare_i_by(post, *hendelser, gamle=(), farger=0x3f):
    """Utløsbare hendelser i en by: (navn, skript, melding). give_creature med mål 1 gir til garnisonen (The Great Wall).
    Byen må ha fire tomme standardhendelser; så følger u16 tidsstyrte, de tidsstyrte, u16 utløsbare, u16 stadige,
    u16 ukjent. gamle: de tidsstyrte hendelsene byen har fra før (hendelser.legg_til_byhendelser, ekstra vekst), i
    samme form som der: hver slutter med «00 00», og de to siste bytene er antallet utløsbare.
    farger: eierfargene hendelsene gjelder for; 0x7f tar med en by ingen eier (Rasan Hill i Life_Campaign_5)."""
    from hendelser import _TOM_STANDARD
    p = 0
    for _ in range(4):
        p = post.index(bytes.fromhex("0200") + _TOM_STANDARD, p) + 2 + len(_TOM_STANDARD)
    t = struct.unpack_from("<H", post, p)[0]
    assert t == len(gamle), (t, len(gamle))
    lengde = sum(map(len, gamle))
    if gamle:
        assert post[p + 2:p + 4 + lengde] == bytes(2) + b"".join(gamle)
    q = p + 2 + lengde                       # antallet utløsbare
    assert post[q:q + 6] == bytes(6)
    ut = _u16(len(hendelser))
    for navn, skriptet, s in hendelser:
        ut += _u16(0, 2) + skriptet + tekst(s) + bytes(28) + tekst(navn) + bytes([farger, BEGGE])
    return post[:q] + ut + post[q + 2:]


def tidsstyrte_i_by(post, *nye):
    """Legg til tidsstyrte hendelser (tidsstyrt) i en by, foran dem byen har fra før. Filteret «hvem» gjelder byens
    eier. Etter de fire standardhendelsene: u16 antall, så hendelsene. Kjøres etter utløsbare_i_by."""
    from hendelser import _TOM_STANDARD
    p = 0
    for _ in range(4):
        p = post.index(bytes.fromhex("0200") + _TOM_STANDARD, p) + 2 + len(_TOM_STANDARD)
    antall = struct.unpack_from("<H", post, p)[0]
    return post[:p] + _u16(antall + len(nye)) + b"".join(nye) + post[p + 2:]


def dag():
    return tekst("day")


def minst(a, b):
    return tekst(">=") + a + b


def bytt_eier(farge):
    """Byen eller hæren hendelsen står i, får ny eier. Fargen direkte, ikke 3 + farge."""
    return tekst("change_owner") + bytes([farge])


def navngi_helt(post, pos, navn, biografi="", kvinne=False):
    """Navn, kjønn og biografi i en tilfeldig helt. pos: der heltens «0a 00» begynner."""
    assert post[pos:pos + 6] == b"\x0a\x00\xff\xff\xff\xff" and post[pos + 11:pos + 15] == bytes(4)
    return (post[:pos + 5] + bytes([0 if kvinne else 1]) + post[pos + 6:pos + 11] + tekst(biografi) + tekst(navn)
            + post[pos + 15:])


KLASSER = {"Knight": 0, "Priest": 1, "Lord": 2, "Mage": 3, "Death Knight": 4, "Necromancer": 5, "Thief": 6,
           "Sorcerer": 7, "Ranger": 8, "Druid": 9, "Barbarian": 10}


# Ferdighetene i heltens liste (36 plasser), lest fra kampanjeheltene og redigererens tabell (heroes4.exe:
# «...Occultism.skill, Demonology.skill, Necromancy.skill...»). Først de ni hovedferdighetene, så tre under hver.
FERDIGHETER = ["Tactics", "Combat", "Scouting", "Nobility", "Life Magic", "Order Magic", "Death Magic", "Chaos Magic",
               "Nature Magic",
               "Offense", "Defense", "Leadership", "Archery", "Melee", "Resistance", "Pathfinding", "Seamanship",
               "Stealth", "Estates", "Mining", "Diplomacy", "Healing", "Spirituality", "Resurrection", "Enchantment",
               "Wizardry", "Charm", "Occultism", "Demonology", "Necromancy", "Conjuration", "Pyromancy", "Sorcery",
               "Herbalism", "Meditation", "Summoning"]
NIVÅER = {"Basic": 0, "Advanced": 1, "Expert": 2, "Master": 3, "Grandmaster": 4}


def ferdighet(navn):
    try:
        return FERDIGHETER.index(navn)
    except ValueError:
        raise ValueError(f"ukjent ferdighet «{navn}»") from None


def _etter_ferdigheter(b, pos):
    """Der byten foran trylleformlene står: etter navnet og ferdighetene (u8 0, eller u8 1 + 36 nivåer)."""
    q = pos + 11
    for _ in range(2):                      # biografi og navn
        q += 2 + struct.unpack_from("<H", b, q)[0]
    return q + (37 if b[q] == 1 else 1)


def gi_trylleformler(post, pos, nummer):
    """Trylleformler hos en helt. Etter ferdighetene: u8 2, så 24 byte bitfelt der trylleformel nummer n er bit n - 1
    (nummeret fra trylleformler.py). Lest fra kampanjeheltene 3. des. 2026."""
    b = bytearray(post)
    q = _etter_ferdigheter(b, pos)
    assert b[q] == 2, f"ventet 02 foran trylleformlene, fant {b[q]:02x}"
    for n in nummer:
        assert 1 <= n <= 192, n
        b[q + 1 + (n - 1) // 8] |= 1 << ((n - 1) % 8)
    return bytes(b)


def les_trylleformler(data):
    """(heltenavn, [nummer]) for helter med egne ferdigheter i et utpakket kart."""
    ut = []
    i = 0
    while (i := data.find(b"\x0a\x00", i + 1)) >= 0:
        try:
            if data[i + 4] > 10 or data[i + 5] > 1:
                continue
            q = i + 11
            tekster = []
            for _ in range(2):
                n = struct.unpack_from("<H", data, q)[0]
                if n > 3000:
                    raise ValueError
                tekster.append(data[q + 2:q + 2 + n])
                q += 2 + n
            navn = tekster[1]
            if not navn or not all(32 <= c < 127 for c in navn):
                continue
            if data[q] == 1 and all(x <= 4 or x == 255 for x in data[q + 1:q + 37]) and data[q + 37] == 2:
                bits = data[q + 38:q + 62]
                ut.append((navn.decode(), [k + 1 for k in range(192) if bits[k // 8] >> (k % 8) & 1]))
        except (struct.error, IndexError, ValueError):
            pass
    return ut


def lag_helt(post, pos, navn, klasse=None, nivå=0, biografi="", kvinne=False, bilde=None, ferdigheter=None,
             trylleformler=None):
    """Navngitt helt med fast klasse og nivå. Etter «0a 00»: i16 bilde (ff ff = tilfeldig), u8 klasse, u8 kjønn,
    u8 nivå (0 = standard), fire ukjente (lest fra navngitte helter i kampanjene). Etter navnet:
    u8 0 (vanlige ferdigheter for klassen) eller u8 1 + 36 ferdighetsnivåer (ff = ingen, 0 = Basic).
    ferdigheter: {"Tactics": "Advanced", ...}. trylleformler: navn eller nøkkelord (se trylleformler.py)."""
    b = bytearray(navngi_helt(post, pos, navn, biografi, kvinne))
    if klasse is not None:
        b[pos + 4] = KLASSER[klasse]
    b[pos + 6] = nivå
    if bilde is not None:
        b[pos + 2:pos + 4] = struct.pack("<h", bilde)
    if ferdigheter:
        q = pos + 11
        for _ in range(2):                  # biografi og navn
            q += 2 + struct.unpack_from("<H", b, q)[0]
        assert b[q] == 0, "helten har egne ferdigheter fra før"
        liste = [0xff] * 36
        for f, n in ferdigheter.items():
            liste[ferdighet(f)] = NIVÅER[n]
        b[q:q + 1] = bytes([1] + liste)
    if trylleformler:
        import trylleformler as T
        b = gi_trylleformler(bytes(b), pos, [T.nummer(t) for t in trylleformler])
    return bytes(b)


def gi_hær(post, hær):
    """Skapninger i hæren til en helt (hær: [(skapning-nr, antall)], høyst 6). Hæren har sju plasser: helten først,
    så u8 0 + u16 1, u16 skapning, u16 antall, u16 0 for en stabel, eller ff for en tom plass (Gauldoth i Half-Dead 1)."""
    tom = b"\x7f\x03\x00\x00" + bytes(5) + b"\xff" * 6
    p = post.rindex(tom) + len(tom) - 6
    assert len(hær) <= 6
    plasser = b"".join(b"\x00" + _u16(1, nr, n, 0) for nr, n in hær) + b"\xff" * (6 - len(hær))
    return post[:p] + plasser + post[p + 6:]


def gi_ferdighet(nr, nivå, mål=NÅ):
    """give_skill: u8 mål, u8 ferdighet, u8 nivå (Bard 1 og Nature 2 i seerhytter; nivået er usikkert om det teller
    fra 0 eller 1)."""
    return tekst("give_skill") + bytes([mål, nr, nivå])


def helt_pos(post):
    """Der heltens «0a 00» begynner i en hær eller et fengsel med én tilfeldig helt."""
    return post.index(bytes.fromhex("0a00ffffffff"))


def navngi_by(post, navn):
    """Navn på en by uten navn. Etter «08 00» kommer eieren, så navnet (u16 lengde)."""
    seq_pos = post.find(b"\x03\x00seq")
    i = next(i for i in range(seq_pos) if post[i:i + 2] == b"\x08\x00" and post[i + 3:i + 5] == bytes(2)
             and i > objekter.er_objekt(post, 0, 1000)["data_start"])
    return post[:i + 3] + tekst(navn) + post[i + 5:]
