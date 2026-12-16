"""Historielaget: legger en historie oppå et kart motoren har laget (ARKITEKTUR.md, «Tre lag»).

Historien står i en egen fil (historier\\*.json) og velges med --historie. Den kjenner ikke koordinater; den ber om
steder ut fra oppskriften (områdene, forbindelsene og de nøytrale byene), og laget finner dem på kartet etter at motoren
er ferdig med landet og innholdet. Uten --historie kalles laget aldri, og krigskartene blir byte for byte som før.

En historiefil (alle nøkler unntatt «navn» er valgfrie; tekstene på engelsk):
    {"navn": "...",
     "spillerbyer": ["Northgate", "Southgate"],                  # navn på spillernes byer, i oppskriftens rekkefølge
     "nøytrale_byer": {"midten": {"navn": "Oldbridge", "når_tatt": "tekst", "hjelpetropper": 12}},
     "meldinger": [{"dag": 1, "tekst": "..."}],                    # tidsstyrte meldinger til menneskene
     "innganger": [{"til": "midten", "tekst": "...", "bakhold": [["bandit", 15]], "etter_bakhold": "..."}],
     "steder": [{"type": "skilt" | "seerhytte" | "fange", "sone": "midten", ...},
                {"type": "bygning", "sone": "h1", "kloss": "creature generators.Siege_workshop", "avstand": [3, 8]}]}
"""
import collections
import json
import math
import random
import struct

import grunnlag
import hendelser
import historie as H
import objekter
from hendelser import UKEVEKST_BY

UTLØSER = "Editor.Event Trigger"
HYTTE = "Seer's hut.House"
FANGE = "miscellaneous.Prison"
SKILT = "miscellaneous.Sign"
RESSURS = {"gull": 0, "tre": 1, "malm": 2, "krystall": 3, "svovel": 4, "kvikksølv": 5, "edelstein": 6}


class Historiefeil(Exception):
    pass


def les(sti):
    with open(sti, encoding="utf-8") as f:
        return json.load(f)


def sjekk(h, oppskrift):
    """Feil i historien sett mot oppskriften (tom liste = i orden). Ber historien om noe landet ikke har, stopper vi."""
    feil = []
    soner = {z["id"]: z for z in oppskrift["soner"]}
    spillere = [z for z in oppskrift["soner"] if z["type"] == "spiller"]
    if len(h.get("spillerbyer", [])) > len(spillere):
        feil.append(f"{len(h['spillerbyer'])} spillerbyer, men oppskriften har {len(spillere)} spillere")
    for z in h.get("nøytrale_byer", {}):
        if not soner.get(z, {}).get("nøytral_by"):
            feil.append(f"nøytrale_byer: området «{z}» har ingen nøytral by i oppskriften")
    for i in h.get("innganger", []):
        if not any(i["til"] in f["mellom"] and any(soner[x]["type"] == "spiller" for x in f["mellom"])
                   for f in oppskrift["forbindelser"]):
            feil.append(f"innganger: ingen forbindelse fra et hjemområde til «{i['til']}»")
    for s in h.get("steder", []):
        if s.get("sone") not in soner:
            feil.append(f"steder: ukjent område «{s.get('sone')}»")
        if s.get("type") not in ("skilt", "seerhytte", "fange", "bygning"):
            feil.append(f"steder: ukjent type «{s.get('type')}»")
    for m in h.get("meldinger", []):
        if not 1 <= m.get("dag", 0) <= 9999:
            feil.append(f"meldinger: ugyldig dag {m.get('dag')}")
    return feil


def _skapning(navn):
    import analyse
    try:
        return next(i for i, s in enumerate(analyse.SKAPNINGER) if s.lower() == navn.lower())
    except StopIteration:
        raise Historiefeil(f"ukjent skapning «{navn}»") from None


def _bytt_post(k, x, y, ny):
    for i, (navn, px, py, post) in enumerate(k.poster):
        if (px, py) == (x, y) and objekter.er_objekt(post, 0, 1000) and objekter.er_objekt(post, 0, 1000)["type"] in ("town", "random_town"):
            k.poster[i] = (navn, px, py, objekter.flytt(ny, x, y))
            return post
    raise Historiefeil(f"fant ingen by på {x}, {y}")


def _bytt_bygning(k, x, y, navn, ny):
    for i, (n, px, py, _) in enumerate(k.poster):
        if (n, px, py) == (navn, x, y):
            k.poster[i] = (n, px, py, objekter.flytt(ny, x, y, 0))
            return
    raise Historiefeil(f"fant ikke {navn} på {x}, {y}")


def _når_tatt(post, skriptet):
    """Standardhendelse nummer 2 i en by («Captured», HENDELSER.md) får et skript. Den skal være tom fra før."""
    tom = b"\x02\x00" + hendelser._TOM_STANDARD
    p = post.index(tom)                     # Attacked
    p = post.index(tom, p + len(tom))       # Captured
    ny = b"\x02\x00" + skriptet + bytes(2 + 28) + b"\x7f\x03"
    return post[:p] + ny + post[p + len(tom):]


def _plass(k, klosser, navn, sone, nær, porter, rnd, avstand=(6, 30), kloss=None):
    """En ledig plass i området, helst `avstand` fra `nær`, som alle spillere kan nå."""
    kl = {**klosser[navn], **(kloss or {})}
    a, b = avstand
    ruter = [c for c in k.felt if k.sone.get(c) == sone and a <= max(abs(c[0] - nær[0]), abs(c[1] - nær[1])) <= b]
    rnd.shuffle(ruter)
    grunn = collections.Counter()
    for luft in (1, 0):        # helst med en rute luft rundt; i et fullt område også uten
        for c in ruter:
            if not k.ledig(kl, *c, avstand=luft):
                grunn["opptatt"] += 1
                continue
            if (c in getattr(k, "masse", {}) or k.kant_avstand(c) < 4
                    or any(q in k.reservert or q in k.grense for q in k.ruter(kl, *c))):
                grunn["reservert"] += 1
                continue
            ø = k.øyeblikk()
            k.plasser(navn, kl, *c, viktig=True)
            if k.alt_naas(porter):
                return c
            grunn["stenger"] += 1
            k.tilbake(ø)
    raise Historiefeil(f"fant ikke plass til {navn} i {sone} ({len(ruter)} ruter i riktig avstand, "
                       f"alt nås før: {k.alt_naas(porter)}, {dict(grunn)})")


def legg_på(k, h, oppskrift, spillere, nøytrale, passasjer, klosser, porter, frø):
    """Legg historien på kartet k. Gir startdataene til hendelsene (brukes av skriv_kart). Bruker en egen
    tilfeldighet, så landet blir det samme med og uten historie."""
    feil = sjekk(h, oppskrift)
    if feil:
        raise Historiefeil("historien passer ikke til oppskriften:\n" + "\n".join("  - " + f for f in feil))
    rnd = random.Random(frø * 7919 + 11)
    tidsstyrte, stadige, plasserte = [], [], []

    # byene
    for sp, navn in zip(spillere, h.get("spillerbyer", [])):
        post = next(p for n, x, y, p in k.poster if (x, y) == sp["by"])
        _bytt_post(k, *sp["by"], H.navngi_by(post, navn))
    for nb in nøytrale:
        info = h.get("nøytrale_byer", {}).get(nb["sone"])
        if not info:
            continue
        post = next(p for n, x, y, p in k.poster if (x, y) == nb["by"])
        post = H.navngi_by(post, info["navn"])
        skriptet = []
        if info.get("når_tatt"):
            skriptet.append(H.melding(info["når_tatt"]))
        if info.get("hjelpetropper"):
            navn, _ = UKEVEKST_BY[nb["type"]][2]          # en skapning på nivå 2 fra byens egen retning
            skriptet.append(H.gi_skapning(_skapning(navn), info["hjelpetropper"], mål=1))
        if skriptet:
            post = _når_tatt(post, H.seq(*skriptet, H.FJERN))
        _bytt_post(k, *nb["by"], post)

    # meldinger
    for i, m in enumerate(h.get("meldinger", [])):
        tidsstyrte.append(H.tidsstyrt(f"Story {i + 1}", m["dag"], s=m["tekst"], hver=m.get("hver", 0)))

    # inngangene: usynlige utløsere på de to radene rett innenfor hver passasje fra et hjemområde
    nås = set().union(*(k.kan_naa(p) for p in porter))
    hjem = {sp["sone"] for sp in spillere}
    for nr, inn in enumerate(h.get("innganger", [])):
        til = inn["til"]
        for i, f in enumerate(oppskrift["forbindelser"]):
            fra = (set(f["mellom"]) - {til}) & hjem
            if til not in f["mellom"] or not fra:
                continue
            for j, p in enumerate(passasjer.get(i, [])):
                hull = {c for c in k.passasje if max(abs(c[0] - p[0]), abs(c[1] - p[1])) <= 7}
                kant = {(c[0] + dx, c[1] + dy) for c in hull for dx in (-2, -1, 0, 1, 2) for dy in (-2, -1, 0, 1, 2)}
                ruter = sorted(c for c in kant if k.sone.get(c) == til and c not in k.passasje and c not in k.grense
                               and c in nås and c not in k.opptatt)
                if not ruter:
                    raise Historiefeil(f"fant ingen ruter innenfor passasjen til {til}")
                navn = f"Entrance {nr + 1}.{i}.{j}"
                for c in ruter:
                    k.poster.append((UTLØSER, *c, objekter.flytt(H.markør(klosser, UTLØSER, navn)["post"], *c, 0)))
                skriptet = [H.melding(inn["tekst"])] if inn.get("tekst") else []
                if inn.get("bakhold"):
                    hær = [(_skapning(s), n) for s, n in inn["bakhold"]]
                    skriptet.append(H.kamp(hær, H.melding(inn.get("etter_bakhold", "The attackers flee.")) if inn.get(
                        "etter_bakhold") else H.seq(), H.seq()))
                plasserte.append(H.plassert(navn, H.seq(*skriptet, H.FJERN)))

    # steder
    sentrum = {b["sone"]: b["sentrum"] for b in spillere + nøytrale}
    for s in h.get("steder", []):
        z = s["sone"]
        midt = sentrum.get(z) or _midt_i(k, z)
        if s["type"] == "skilt":
            _plass(k, klosser, SKILT, z, midt, porter, rnd, (4, 14), H.skilt(klosser, s["tekst"]))
        elif s["type"] == "seerhytte":
            krav = [0] * 7
            for r, n in s["krav"].items():
                krav[RESSURS[r]] = n
            betingelse = None
            for r, n in s["krav"].items():
                b = H.har_ressurs(RESSURS[r], n)
                betingelse = b if betingelse is None else H.og(betingelse, b)
            belønning = [H.ta_ressurser(*krav), H.melding(s["når_ferdig"])]
            if "gjenstand" in s:
                belønning.append(H.gi_gjenstand(s["gjenstand"]))
            if "tropper" in s:
                belønning.append(H.gi_skapning(_skapning(s["tropper"][0]), s["tropper"][1]))
            _plass(k, klosser, HYTTE, z, midt, porter, rnd, (6, 24), H.seerhytte(
                klosser, HYTTE, s["navn"], s["kort"], s["første"], s["ikke_klart"], betingelse, s["spørsmål"],
                H.seq(*belønning, H.FJERN), s["etterpå"]))
        elif s["type"] == "bygning" and s.get("tidlig"):      # alt satt ut (landliv.py)
            pass
        elif s["type"] == "bygning":         # en bestemt bygning nær byen (eller midten) i området
            if s["kloss"] not in klosser:
                raise Historiefeil(f"steder: ukjent bygning «{s['kloss']}» (se utvidelsesobjekter.py)")
            c = _plass(k, klosser, s["kloss"], z, midt, porter, rnd, tuple(s.get("avstand", (3, 8))))
            if s.get("vakt"):
                _vakt(k, klosser, c, s["vakt"], midt, porter)
        elif s["type"] == "fange":
            pris = klosser[FANGE]
            ds = objekter.er_objekt(pris["post"], 0, 1000)["data_start"]
            post = H.lag_helt(pris["post"], ds + 2, s["navn"], s.get("klasse"), s.get("nivå", 0), s.get("biografi", ""),
                              s.get("kvinne", False))
            c = _plass(k, klosser, FANGE, z, midt, porter, rnd, (8, 30), {"post": post})
            _vakt(k, klosser, c, s.get("vakt", 2), midt, porter)

    # ---------- nytt for historiekart ----------
    menneske = next(sp["farge"] for sp in spillere if not sp["datamaskin"])
    meg = H.spiller(menneske)
    by_av_sone = {b["sone"]: b for b in spillere + nøytrale if not b.get("uten_by")}

    # byer med navn, låste bygninger og egne hendelser (som «build» fra en seerhytte)
    for z, info in h.get("byer", {}).items():
        b = by_av_sone[z]
        post = next(p for n, x, y, p in k.poster if (x, y) == b["by"])
        if info.get("garnison"):        # egne skapninger i en nøytral by uten garnison («garnison»: «ingen» i oppskriften)
            ds = objekter.er_objekt(post, 0, 1000)["data_start"]
            post = grunnlag.legg_inn_garnison(post, ds, [(_skapning(n), a) for n, a in info["garnison"]],
                                              b.get("eier", b.get("farge", 6)))
        post = H.navngi_by(post, info["navn"])
        if info.get("låst"):
            post = grunnlag.lås_bygninger(post, info["låst"])
        utløsbare = [(navn, H.seq(H.bygg(nr), H.FJERN), "") for navn, nr in info.get("bygg", {}).items()]
        utløsbare += [(f"{info['navn']} joins", H.seq(H.bytt_eier(menneske), H.FJERN), "")
                      for v in h.get("venner", []) if v["by"] == z]
        if utløsbare:
            import motor            # de tidsstyrte hendelsene motoren la i byen (ekstra vekst for datamaskinen)
            gamle = motor.byhendelser(oppskrift, b.get("type") or b.get("bytype"))
            post = H.utløsbare_i_by(post, *utløsbare, gamle=gamle, farger=0x7f if "eier" not in b and "farge" not in b
                                    else 0x3f)
        fs = info.get("forsterkninger")
        if fs:                      # ukentlige forsterkninger mens en datamaskin eier byen
            ressurser = [0] * 7
            for r, n in fs.get("ressurser", {}).items():
                ressurser[RESSURS[r]] = n
            skriptet = H.seq(*[H.gi_skapning(_skapning(n), a, mål=1) for n, a in fs.get("tropper", [])],
                             *([H.gi_ressurser(*ressurser)] if any(ressurser) else []))
            if fs.get("til_by"):    # bare så lenge mennesket ikke eier denne byen (havna)
                skriptet = H.hvis(H.ikke(H.eier_by(meg, fs["til_by"])), skriptet)
            post = H.tidsstyrte_i_by(post, H.tidsstyrt("Reinforcements", fs.get("fra_dag", 8), skriptet, hver=7,
                                                       hvem=hendelser.DATAMASKIN))
        _bytt_post(k, *b["by"], post)

    # gårdshusene og ruinene i det grønne landet (landliv.py) får tekstene sine. Gården svarer først når mennesket eier
    # «krav_by» (folket er redde til byen er tatt)
    hus = list(getattr(k, "gårdshus", []))
    for s in h.get("gårder", []):
        x, y, z = next(g for g in hus if g[2] == s["sone"])
        hus.remove((x, y, z))
        betingelse = H.og(H.er_menneske(), H.eier_by(meg, s["krav_by"]))
        _bytt_bygning(k, x, y, "Seer's hut.Farmhouse", H.seerhytte(
            klosser, "Seer's hut.Farmhouse", s["navn"], s["kort"], s["første"], s["ikke_klart"], betingelse,
            s["spørsmål"], H.seq(H.melding(s["når_ferdig"]), H.FJERN), s["etterpå"])["post"])
    for x, y, t in getattr(k, "ruinskilt", []):
        _bytt_bygning(k, x, y, SKILT, H.skilt(klosser, t)["post"])

    # heltene: den første i et område er starthelten (eller helten ved byen), de neste står ved siden av
    brukt = collections.Counter()
    mal = next(p for n, x, y, p in k.poster if n == "helt")      # en helt som ikke er endret ennå
    k.helt_mal = mal
    for hl in h.get("helter", []):
        z = hl["sone"]
        b = next(x for x in spillere + nøytrale if x["sone"] == z)
        farge = b.get("farge", b.get("eier"))
        port = b["port"]
        if brukt[z] == 0 and "farge" in b:
            i = next(i for i, (n, x, y, p) in enumerate(k.poster) if n == "helt" and (x, y) == port)
            _, x, y, p = k.poster[i]
        else:
            x, y = _ved_siden(k, port, porter)
            p = bytearray(objekter.flytt(mal, x, y, 0))
            p[15] = farge
            p = bytes(p)
            i = None
        p = H.lag_helt(p, H.helt_pos(p), hl["navn"], hl.get("klasse"), hl.get("nivå", 0), hl.get("biografi", ""),
                       hl.get("kvinne", False), hl.get("bilde"), hl.get("ferdigheter"), hl.get("trylleformler"))
        if hl.get("hær"):
            p = H.gi_hær(p, [(_skapning(n), a) for n, a in hl["hær"]])
        if i is None:
            k.poster.append(("helt", x, y, p))
            k.opptatt.add((x, y))
        else:
            k.poster[i] = ("helt", x, y, p)
        brukt[z] += 1

    # «første_by»: én tekst uansett hvilken av byene mennesket tar først (men ikke når «ikke» tas, for da er kartet slutt)
    fb = h.get("første_by")
    if fb:
        eier = None
        for by in fb["byer"]:
            eier = H.eier_by(meg, by) if eier is None else H.eller(eier, H.eier_by(meg, by))
        if fb.get("ikke"):
            eier = H.og(eier, H.ikke(H.eier_by(meg, fb["ikke"])))
        stadige.append(H.stadig("First town", H.hvis(eier, H.seq(H.melding(fb["tekst"]), H.FJERN))))
    # meldinger når mennesket eier en by (tekst, nytt mål, seier)
    for nr, e in enumerate(h.get("ved_by", [])):
        skriptet = [H.melding(e["tekst"])]
        if e.get("åpner"):                     # sprenger raset foran et stengt område (se «stengt» under)
            skriptet += [H.spreng(e["åpner"]), H.sett_bool(e["åpner"] + "_open")]
        if e.get("nytt_mål"):
            skriptet += list(H.nytt_mål(meg, e["nytt_mål"]))
        skriptet.append(H.seier(meg) if e.get("seier") else H.FJERN)
        stadige.append(H.stadig(f"Town {nr + 1}", H.hvis(H.eier_by(meg, e["by"]), H.seq(*skriptet))))
    if h.get("seier_alle"):                    # seier når mennesket eier alle disse byene (kart 4: de fire Haven-byene)
        alle = None
        for by in h["seier_alle"]["byer"]:
            alle = H.eier_by(meg, by) if alle is None else H.og(alle, H.eier_by(meg, by))
        stadige.append(H.stadig("All towns", H.hvis(alle, H.seq(
            H.melding(h["seier_alle"]["tekst"]), H.FJERN if h["seier_alle"].get("bare_tekst") else H.seier(meg)))))
    tap_helter = h.get("tap_helt", [])           # én helt eller en liste
    for nr, t in enumerate([tap_helter] if isinstance(tap_helter, dict) else tap_helter):
        stadige.append(H.stadig("Hero lost" + (f" {nr + 1}" if nr else ""),
                                H.hvis(H.eller(H.fanget(t["navn"]), H.død(t["navn"])),
                                       H.seq(H.melding(t["tekst"]), H.tap(meg)))))

    # stengte passasjer: et ras av steiner (eller et gjerde) med sprengladninger, som sprenges når en by tas («åpner»
    # i ved_by), når et oppdrag løses («åpner» i oppdrag) eller en bestemt dag (26. november 2026: en
    # fiende kom ut for tidlig og måtte stenges inne). Kommer før oppdragene, så en hytte kan stå ved gjerdet.
    stengt_ruter = {}
    alle_stengt = h.get("stengt", [])
    for nr, st in enumerate(alle_stengt):       # flere gjerder rundt samme område: det er først tett etter det siste
        bak = st.get("bak", st["mellom"][1])
        før = [c for l, s2 in stengt_ruter.values() if s2.get("bak", s2["mellom"][1]) == bak for c in l]
        siste = not any(s2.get("bak", s2["mellom"][1]) == bak for s2 in alle_stengt[nr + 1:])
        stengt_ruter[st["navn"]] = (_stengt(k, klosser, oppskrift, passasjer, porter, st, før, siste), st)
        navn = st["navn"]
        if st.get("dag"):
            tidsstyrte.append(H.tidsstyrt(f"{navn} opens", st["dag"], H.hvis(H.ikke(H.var(navn + "_open")), H.seq(
                *([H.melding(st["tekst"])] if st.get("tekst") else []), H.spreng(navn), H.sett_bool(navn + "_open")))))
    for l, st in stengt_ruter.values():
        _gjennom(k, klosser, st.get("bak", st["mellom"][1]), l)

    # nøytrale helter som blir med når en hendelse kjøres (Proetho i Lysander 1: en hær med eier 6 og en navngitt
    # hendelse med change_owner; en hytte kaller den med gosub).
    for nh in h.get("nøytral_helt", []):
        _nøytral_helt(k, nh, menneske, by_av_sone.get(nh["sone"]), porter)

    # venner: noen dager etter at mennesket tar en av byene i «når_tatt», blir en nøytral by (og helten ved den) med,
    # og gjerdene rundt sprenges
    for nr, v in enumerate(h.get("venner", [])):
        fl, dg, ferdig = f"Friend{nr + 1}_set", f"Friend{nr + 1}_day", f"Friend{nr + 1}_done"
        eier = None
        for by in v["når_tatt"]:
            eier = H.eier_by(meg, by) if eier is None else H.eller(eier, H.eier_by(meg, by))
        stadige.append(H.stadig(f"Friend {nr + 1} starts", H.hvis(eier, H.seq(
            H.sett_tall(dg, H.dag()), H.sett_bool(fl), H.FJERN))))
        skriptet = [H.sett_bool(ferdig), H.melding(v["tekst"]), H.kjør(f"{h['byer'][v['by']]['navn']} joins")]
        if v.get("helt"):
            skriptet.append(H.kjør(v["helt"]))
        for g in v.get("åpner", []):
            skriptet += [H.spreng(g), H.sett_bool(g + "_open")]
        tidsstyrte.append(H.tidsstyrt(f"Friend {nr + 1} joins", 1, H.hvis(
            H.og(H.var(fl), H.ikke(H.var(ferdig))),
            H.hvis(H.minst(H.dag(), H.pluss(dg, v["dager"])), H.seq(*skriptet))), hver=1))

    # nye steder: hytte bare for én helt, hytte som vil ha en gjenstand, og «rydd stedet» (kamp ved et skilt)
    for s in h.get("oppdrag", []):
        z = s["sone"]
        midt = sentrum.get(z) or _midt_i(k, z)
        if s.get("ved_stengt"):                 # like ved gjerdet, på den siden mennesket kommer fra
            lagt, st = stengt_ruter[s["ved_stengt"]]
            midt = (sum(c[0] for c in lagt) // len(lagt), sum(c[1] for c in lagt) // len(lagt))
        belønning = [H.melding(s["når_ferdig"])]
        if s.get("åpner"):
            belønning += [H.spreng(s["åpner"]), H.sett_bool(s["åpner"] + "_open")]
        if s.get("gjenstand"):
            belønning.append(H.gi_gjenstand(s["gjenstand"]))
        for navn, n in s.get("tropper", []):
            belønning.append(H.gi_skapning(_skapning(navn), n))
        if s.get("gull"):
            belønning.append(H.gi_ressurser(s["gull"]))
        if s.get("kjør"):
            belønning.append(H.kjør(s["kjør"]))
        for f, n in s.get("ferdigheter", {}).items():
            belønning.append(H.gi_ferdighet(H.ferdighet(f), n))
        if s["type"] in ("helt", "gjenstand", "betaling"):
            if s["type"] == "helt":
                betingelse = H.har_helt(s["helt"])
                if s.get("krav_by"):            # åpnes først når mennesket eier byen
                    betingelse = H.og(H.eier_by(meg, s["krav_by"]), betingelse)
                ta = []
            elif s["type"] == "gjenstand":
                betingelse = H.har_gjenstand(s["krav_gjenstand"])
                ta = [H.ta_gjenstand(s["krav_gjenstand"])]
            else:
                krav = [0] * 7
                betingelse = None
                for r, n in s["krav"].items():
                    krav[RESSURS[r]] = n
                    bb = H.har_ressurs(RESSURS[r], n)
                    betingelse = bb if betingelse is None else H.og(betingelse, bb)
                ta = [H.ta_ressurser(*krav)]
            _plass(k, klosser, HYTTE, z, midt, porter, rnd, tuple(s.get("avstand", (6, 30))), H.seerhytte(
                klosser, HYTTE, s["navn"], s["kort"], s["første"], s["ikke_klart"], betingelse, s["spørsmål"],
                H.seq(*ta, *belønning, H.FJERN), s["etterpå"]))
        elif s["type"] == "kamp":
            c = _plass(k, klosser, SKILT, z, midt, porter, rnd, tuple(s.get("avstand", (6, 30))), H.skilt(klosser, s["skilt"]))
            hær = [(_skapning(n), a) for n, a in s["hær"]]
            navn = f"Fight {s['navn']}"
            ruter = [(c[0] + dx, c[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
            ruter = [q for q in ruter if q in nås and q not in k.opptatt and q not in k.grense]
            if not ruter:
                raise Historiefeil(f"ingen ruter rundt {s['navn']}")
            for q in ruter:
                k.poster.append((UTLØSER, *q, objekter.flytt(H.markør(klosser, UTLØSER, navn)["post"], *q, 0)))
            plasserte.append(H.plassert(navn, H.seq(H.melding(s["første"]), H.kamp(
                hær, H.seq(*belønning, H.FJERN), H.melding(s.get("tapt", "You fall back."))))))
        else:
            raise Historiefeil(f"oppdrag: ukjent type «{s['type']}»")

    for np in h.get("nøkkelport", []):
        _nøkkelport(k, klosser, oppskrift, passasjer, porter, np, rnd)
    k.historie ={"tidsstyrte": tidsstyrte, "stadige": stadige, "plasserte": plasserte,
                  "mål": h.get("mål"), "tap": h.get("tap"), "vanlig_seier": h.get("vanlig_seier", not h.get("mål")),
                  "beskrivelse": h.get("beskrivelse")}
    return k.historie


def _gjennom(k, klosser, sone, lagt):
    """Fra hvert ras eller gjerde skal man komme helt inn til borgen i området bak, ikke bare inn i en lomme
    (et gjerde åpnet inn til en lomme med tre trær foran). Tar bort pynten på den korteste veien."""
    import heapq
    borg = next(((x, y) for n, x, y, _ in k.poster if k.sone.get((x, y)) == sone and n in klosser
                 and klosser[n]["type"] in ("town", "random_town")), None)
    if borg is None or not lagt or borg not in k.innganger:
        return
    start = tuple(k.innganger[borg][0])
    naa = k.kan_naa(start, grense=False)
    if any(c in naa for c in lagt):
        return
    pynt = {}
    for i, (n, x, y, _) in enumerate(k.poster):
        if n in klosser and klosser[n]["type"] == "decorative":
            for c in k.ruter(klosser[n], x, y):
                pynt[c] = i
    dist, forr, kø = {start: 0}, {}, [(0, start)]
    mål = None
    while kø:
        d, c = heapq.heappop(kø)
        if c in lagt:
            mål = c
            break
        if d > dist[c]:
            continue
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                q = (c[0] + dx, c[1] + dy)
                if not k.er_land(*q) or k.sone.get(q) != sone and q not in lagt or q in k.grense and q not in lagt:
                    continue
                if q in k.opptatt and q not in pynt and q not in lagt:
                    continue
                nd = d + (10 if q in k.opptatt and q not in lagt else 1)
                if nd < dist.get(q, 1e9):
                    dist[q], forr[q] = nd, c
                    heapq.heappush(kø, (nd, q))
    if mål is None:
        raise Historiefeil(f"fra gjerdet kommer man ikke inn til borgen i {sone}")
    bort = set()
    c = mål
    while c in forr:
        if c in pynt:
            bort.add(pynt[c])
        c = forr[c]
    for i in bort:
        n, x, y, _ = k.poster[i]
        k.opptatt.difference_update(k.ruter(klosser[n], x, y))
    k.poster[:] = [p for i, p in enumerate(k.poster) if i not in bort]
    print(f"vei inn til borgen i {sone}: {len(bort)} pynt tatt bort")


def _stengt(k, klosser, oppskrift, passasjer, porter, st, før=(), siste=True):
    """Fyll passasjen(e) mellom st["mellom"] med steiner, hver med en sprengladning som heter st["navn"]
    (som raset i «Historieprove»). Vakta i passasjen blir stående. Sjekker at området bak er stengt."""
    mellom = set(st["mellom"])
    i = next((i for i, f in enumerate(oppskrift["forbindelser"]) if set(f["mellom"]) == mellom), None)
    if i is None or not passasjer.get(i):
        raise Historiefeil(f"stengt: ingen passasje mellom {sorted(mellom)}")
    if st.get("gjerde"):                    # et gjerde i stedet for steiner (Proetho's Gate i Lysander 1)
        steiner = ["Walls.Fence.SW"]
    else:
        steiner = sorted(n for n in klosser if n.startswith("rocks.") and klosser[n]["fot"]["dekker"] == [[0, 0]]
                         and klosser[n].get("antall", 0) > 60)
    if not steiner:
        raise Historiefeil("fant ingen steiner til raset")
    rnd = random.Random(len(k.poster))
    innenfor = next(z for z in st["mellom"] if z == st.get("bak", st["mellom"][1]))
    ruter = set()
    for p in passasjer[i]:
        ruter |= {c for c in k.passasje if max(abs(c[0] - p[0]), abs(c[1] - p[1])) <= 8 and k.sone.get(c) in mellom}
    lagt = []
    for c in sorted(ruter):
        if c in k.opptatt or not k.er_land(*c):
            continue
        n = rnd.choice(steiner)
        k.plasser(n, klosser[n], *c, viktig=False)
        k.plasser("Editor.Bomb", H.markør(klosser, "Editor.Bomb", st["navn"]), *c, viktig=False)
        lagt.append(c)
    ute = next(p for p in porter if k.sone.get(p) not in mellom)
    k.opptatt.update(før)
    with k.til_fots():
        naa = k.kan_naa(ute, grense=False)
    k.opptatt.difference_update(før)
    bak = {c for c in k.felt if k.sone.get(c) == innenfor}
    foran = (mellom - {innenfor}).pop()
    if not any(k.sone.get(c) == foran for c in naa):
        raise Historiefeil(f"stengt: mennesket når ikke {foran} engang")
    if siste and naa & bak:
        raise Historiefeil(f"raset foran {innenfor} er ikke tett")
    k.opptatt.difference_update(lagt)           # kan gås når raset er sprengt; sjekkene etterpå skal ikke stoppe her
    print(f"ras foran {innenfor}: {len(lagt)} steiner")
    return lagt


def _nøytral_helt(k, nh, menneske, by=None, porter=()):
    """En nøytral helt (eier 6) med hær, midt i området nh["sone"], med en navngitt hendelse nh["hendelse"] som gir
    helten og hæren til mennesket (change_owner). Formatet er lest fra Proetho i Lysander 1: etter hærens tre
    standardhendelser kommer u16 antall navngitte hendelser, hver som en utløsbar hendelse fulgt av «7f 03», så u16
    antall stadige og «ff 00» (+ én byte i nyere kart)."""
    z = nh["sone"]
    mal = k.helt_mal
    midt = _midt_i(k, z)
    kand = sorted((c for c in k.felt if k.sone.get(c) == z and k.er_land(*c) and k.gangbar(c) and c not in k.opptatt
                   and c not in k.grense and c not in k.passasje and k.kant_avstand(c) >= 4),
                  key=lambda c: (abs(c[0] - midt[0]) + abs(c[1] - midt[1]), c))
    if not kand:
        raise Historiefeil(f"nøytral_helt: ingen plass i {z}")
    x, y = _ved_siden(k, by["port"], porter) if by else kand[0]      # ved en by: like utenfor porten
    p = bytearray(objekter.flytt(mal, x, y, 0))
    p[15] = 6
    p = bytes(p)
    p = H.lag_helt(p, H.helt_pos(p), nh["navn"], nh.get("klasse"), nh.get("nivå", 0), nh.get("biografi", ""),
                   nh.get("kvinne", False), nh.get("bilde"), nh.get("ferdigheter"), nh.get("trylleformler"))
    if nh.get("hær"):
        p = H.gi_hær(p, [(_skapning(n), a) for n, a in nh["hær"]])
    hale = b"\x7f\x03\x00\x00" + bytes(4) + b"\xff\x00\x01"
    assert p.endswith(hale), p[-16:].hex(" ")
    # change_owner tar fargen direkte (Proetho: 04 for Lysander, farge 4), ikke 3 + farge som win og lose
    # (8. des. 2026: med 3 + farge ble helten stående oransje etter at gjerdet var borte)
    hendelse = H.utløsbar(nh["hendelse"], H.seq(H.tekst("change_owner") + bytes([menneske])))
    p = p[:-len(hale)] + b"\x7f\x03\x00\x00" + struct.pack("<H", 1) + hendelse + b"\x7f\x03" + bytes(2) + b"\xff\x00\x01"
    k.poster.append(("helt", x, y, p))
    k.opptatt.add((x, y))
    print(f"nøytral helt {nh['navn']} i {z} på {x}, {y}")


def _nøkkelport(k, klosser, oppskrift, passasjer, porter, np, rnd):
    """Keymaster-port i passasjen mellom np["mellom"], og nøkkelteltet like bak byen foran (27. november 2026:
    en by er stengt inne; de som bor der, kommer ikke ut, men andre kommer inn med
    nøkkel). Resten av passasjen fylles med steiner som blir stående. Området bak porten skal ikke ha kyst, ellers
    kan man seile forbi porten."""
    mellom = set(np["mellom"])
    bak = np["bak"]
    foran = (mellom - {bak}).pop()
    farge = np.get("farge", "Red")
    i = next((i for i, f in enumerate(oppskrift["forbindelser"]) if set(f["mellom"]) == mellom), None)
    if i is None or not passasjer.get(i):
        raise Historiefeil(f"nøkkelport: ingen passasje mellom {sorted(mellom)}")
    bakruter = {c for c in k.felt if k.sone.get(c) == bak}
    if any((c[0] + dx, c[1] + dy) in k.hav for c in bakruter for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
        raise Historiefeil(f"nøkkelport: {bak} har kyst, så man kan seile forbi porten")
    steiner = sorted(n for n in klosser if n.startswith("rocks.") and klosser[n]["fot"]["dekker"] == [[0, 0]]
                     and klosser[n].get("antall", 0) > 60)
    ruter = set()
    for p in passasjer[i]:
        ruter |= {c for c in k.passasje if max(abs(c[0] - p[0]), abs(c[1] - p[1])) <= 8 and k.sone.get(c) in mellom}
    ute = next(p for p in porter if k.sone.get(p) not in mellom)
    midt = (sum(c[0] for c in ruter) / len(ruter), sum(c[1] for c in ruter) / len(ruter))
    telt = f"miscellaneous.Keymasters.{farge}"
    varianter = [(f"Borderguard-Bordergate.b Gate {farge}", (0, 1)), (f"Borderguard-Bordergate.b Gate {farge} R", (1, 0))]
    grunn = collections.Counter()
    for c in sorted(ruter, key=lambda c: (math.hypot(c[0] - midt[0], c[1] - midt[1]), c)):
        for navn, (gx, gy) in varianter:
            kl = klosser[navn]
            port = (c[0] + gx, c[1] + gy)
            # porten står i en mur av steiner tvers over passasjen: en loddrett port i en loddrett mur (man går
            # gjennom den sidelengs), en vannrett port i en vannrett mur. Rutene foran og bak porten er fri.
            loddrett = gx == 0
            foran_bak = [(port[0] - 1, port[1]), (port[0] + 1, port[1])] if loddrett else \
                [(port[0], port[1] - 1), (port[0], port[1] + 1)]
            if any(q in k.opptatt or not k.er_land(*q) for q in k.ruter(kl, *c) + [port] + foran_bak):
                grunn["opptatt"] += 1
                continue
            mur = [q for q in ruter if (q[0] == port[0] if loddrett else q[1] == port[1])]
            ø = k.øyeblikk()
            k.plasser(navn, kl, *c, viktig=False)
            for q in sorted(mur):
                if q != port and q not in k.opptatt and k.er_land(*q):
                    n = rnd.choice(steiner)
                    k.plasser(n, klosser[n], *q, viktig=False)
            k.opptatt.add(port)                 # uten nøkkel: porten er stengt
            with k.til_fots():
                stengt = k.kan_naa(ute, grense=False)
            k.opptatt.discard(port)
            with k.til_fots():
                åpen = k.kan_naa(ute, grense=False)
            if stengt & bakruter or not åpen & bakruter:
                grunn["lekker" if stengt & bakruter else "stenger"] += 1
                k.tilbake(ø)
                continue
            try:
                t = _plass(k, klosser, telt, foran, port, porter, rnd, tuple(np.get("avstand", (5, 14))))
            except Historiefeil:
                grunn["telt"] += 1
                k.tilbake(ø)
                continue
            b, h = klosser[telt]["fot"]["bredde"], klosser[telt]["fot"]["hoyde"]
            if not k.mål(*t, b, h) & stengt:        # teltet nås uten nøkkel
                k.tilbake(ø)
                continue
            print(f"nøkkelport ({farge}) foran {bak} på {port}, teltet på {t}")
            return port, t
    raise Historiefeil(f"fant ikke plass til nøkkelporten foran {bak} ({len(ruter)} ruter i passasjen, {dict(grunn)})")


def _midt_i(k, z):
    ruter = [c for c in k.felt if k.sone.get(c) == z]
    return (sum(c[0] for c in ruter) // len(ruter), sum(c[1] for c in ruter) // len(ruter))


def _ved_siden(k, port, porter):
    """En ledig rute like ved porten der en helt til kan stå."""
    for r in (1, 2, 3):
        for dx in range(-r, r + 1):
            for dy in range(-r, r + 1):
                q = (port[0] + dx, port[1] + dy)
                if (max(abs(dx), abs(dy)) == r and q in k.felt and k.er_land(*q) and k.gangbar(q)
                        and q not in k.opptatt and q not in k.grense and q != port):
                    return q
    raise Historiefeil(f"ingen plass til en helt til ved {port}")


def _vakt(k, klosser, c, nivå, mot, porter):
    """En vakt like ved fangen, på siden mot `mot`."""
    mon = f"Random creatures.RandomLv{nivå}"
    rundt = sorted(((c[0] + dx, c[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy),
                   key=lambda q: abs(q[0] - mot[0]) + abs(q[1] - mot[1]))
    for q in rundt:
        if k.ledig(klosser[mon], *q, avstand=0) and not k.monster_nær(q) and q not in k.grense:
            ø = k.øyeblikk()
            k.plasser(mon, klosser[mon], *q, viktig=False)
            if k.alt_naas(porter):
                return
            k.tilbake(ø)
    raise Historiefeil("fant ikke plass til vakta ved fangen")


def start(historie_data, storrelse, nivaer, spillere, navn, beskrivelse, vanskelighet, gamle_hendelser, lag=None):
    """Kartstarten med historiens hendelser. gamle_hendelser: tidsstyrte hendelser i det gamle formatet
    (hendelser.tidsstyrt, hjelp til datamaskinen); de skrives om til samme form som historiens."""
    gamle = [b"\x00\x00" + e[:-2] for e in gamle_hendelser]
    assert all(e.endswith(b"\x00\x00") for e in gamle_hendelser)
    return H.start(storrelse, nivaer, spillere, navn, beskrivelse, historie_data["mål"], historie_data["tap"],
                   gamle + historie_data["tidsstyrte"], (), historie_data["stadige"], historie_data["plasserte"],
                   vanskelighet, vanlig_seier=historie_data["vanlig_seier"], lag=lag)
