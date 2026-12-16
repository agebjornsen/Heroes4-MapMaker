"""Les og sjekk en oppskrift (en kartform i mappen oppskrifter\\) før motoren bruker den.

Motoren leser mange nøkler med en standardverdi, så en skrivefeil («vakt_ned» for «vakter_ned») ville ellers blitt
oversett uten et ord, og kartet laget uten det man trodde var med. Her stopper alt med en klar melding i stedet.

    python verktoy/oppskrift.py oppskrifter/*.json     # sjekk oppskrifter uten å lage kart
"""
import collections
import difflib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import sprak
from grunnlag import BYTYPER

def _tekst(v):
    return isinstance(v, str)


def _tall(lav=None, høy=None, heltall=False):
    def ok(v):
        if isinstance(v, bool) or not isinstance(v, int if heltall else (int, float)):
            return False
        return (lav is None or v >= lav) and (høy is None or v <= høy)
    return ok


def _sann_usann(v):
    return isinstance(v, bool)


def _plass(v):
    return isinstance(v, list) and len(v) == 2 and all(_tall(-1, 1)(t) for t in v)


def _ressurser(v):
    return isinstance(v, list) and len(v) <= 7 and all(_tall(0, heltall=True)(t) for t in v)


# tillatte nøkler: navn -> (påkrevd, beskrivelse av gyldig verdi, sjekk)
OPPSKRIFT = {
    "navn": (True, "tekst", _tekst),
    "beskrivelse": (False, "tekst", _tekst),
    "vanskelighet": (False, "heltall 0-4", _tall(0, 4, True)),
    "minste_størrelse": (False, "152, 228 eller 304 (kartformen får ikke plass på et mindre kart; også standard "
                                "størrelse når --størrelse ikke er gitt)", lambda v: v in (152, 228, 304)),
    "kanaler": (False, "liste med par av havområder, som [\"havet\", \"sund1\"]: en kanal graves mellom dem",
                lambda v: isinstance(v, list) and v and all(isinstance(p, list) and len(p) == 2 and p[0] != p[1]
                                                            and all(_tekst(x) for x in p) for p in v)),
    "soner": (True, "liste med områder", lambda v: isinstance(v, list)),
    "forbindelser": (True, "liste med forbindelser", lambda v: isinstance(v, list)),
    "bedre_gjenstander_under": (False, "tall fra 0 til 1 (så stor del av gjenstandene under jorden blir ett nivå bedre)",
                                _tall(0, 1)),
    "portaler": (False, "liste med opptil 6 områdepar, som [\"land1\", \"land3\"]",
                 lambda v: isinstance(v, list) and len(v) <= 6),
    "ekstra_vekst": (False, "{andel, for, melding}", lambda v: isinstance(v, dict)),
    "datamaskin_hjelp": (False, "{vakter_ned, også_passasjer, ressurser_per_dag, ressurser_per_uke, uke_fra_dag, nivå_per_uke, åpent_hjemland}",
                         lambda v: isinstance(v, dict)),
    "vannveier": (False, "{\"rundt\": område, \"til\": [havområder], \"bredde\": 5-12}: en vannring rundt området og "
                         "kanaler derfra ut til havene, så havene henger sammen",
                  lambda v: isinstance(v, dict) and _tekst(v.get("rundt")) and isinstance(v.get("til"), list)
                  and len(v["til"]) >= 1 and set(v) <= {"rundt", "til", "bredde"}
                  and _tall(5, 12, True)(v.get("bredde", 7))),
    "midt_runder": (False, "heltall 1-5 (så mange ganger midtinnholdet legges ut i hvert midtområde, uansett størrelse; "
                           "standard etter størrelsen)", _tall(1, 5, True)),
    "veier_i_midten": (False, "true: vei mellom passasjene også i områder uten by, så rutene over kartet synes",
                       _sann_usann),
    "grønt": (False, "true: et grønt og pent land med gårder, åkrer, fontener og løvskog i områdene med landskapet "
                     "«grønt» (landliv.py)", _sann_usann),
    "tomt_hav": (False, "true: ingenting i havet, og ingen skipsverft eller båter", _sann_usann),
    "kutt": (False, "liste med {\"hva\": [navn eller begynnelsen på navn], \"høyst\": antall}: så mange av disse bygningene "
                    "til sammen på kartet (0 = ingen); de som står tettest på noe annet, tas bort først",
             lambda v: isinstance(v, list) and all(
                 isinstance(r, dict) and set(r) == {"hva", "høyst"} and isinstance(r["hva"], list) and r["hva"]
                 and all(_tekst(x) for x in r["hva"]) and _tall(0, heltall=True)(r["høyst"]) for r in v)),
    "uten_innhold": (False, "true: områdene fylles ikke (prøvekart med bare byer, helter og historien)", _sann_usann),
    "lag": (False, "liste med lag, hvert en liste med id-ene til spillerområdene som er på lag (alle spillere på ett lag)",
            lambda v: isinstance(v, list) and all(isinstance(l, list) and l and all(_tekst(x) for x in l) for l in v)),
    "maksnivå": (False, "{spillerområde: høyeste heltenivå} (som i kampanjekartene)",
                 lambda v: isinstance(v, dict) and all(_tall(1, 99, True)(n) for n in v.values())),
    "riker": (False, "liste med riker, som {\"landskap\": \"snø\", \"bytyper\": [\"Academy\"]}; de fordeles tilfeldig "
                     "på områdene med «rike»", lambda v: isinstance(v, list) and len(v) >= 1),
}
GRUVETYPER = ("tre", "malm", "gull", "krystall", "svovel", "kvikksølv", "edelstein")
LANDSKAP = ("gress", "snø", "sand", "vulkansk", "magisk", "ulendt", "aske", "jord", "grønt")     # som motor.LANDSKAP
RIKE = {
    "landskap": (True, "en av " + ", ".join(LANDSKAP), lambda v: v in LANDSKAP),
    "bytyper": (True, "liste med bytyper (" + ", ".join(sorted(BYTYPER)) + ")",
                lambda v: isinstance(v, list) and len(v) >= 1 and all(t in BYTYPER for t in v)),
}
SONE = {
    "id": (True, "tekst", _tekst),
    "type": (True, "«spiller», «midt», «øy», «innsjø», «hav» eller «berg»",
             lambda v: v in ("spiller", "midt", "øy", "innsjø", "hav", "berg")),
    "under": (False, "true (under jorden), eller id-en til området på overflaten det ligger under",
              lambda v: v is True or _tekst(v)),
    "størrelse": (False, "tall over 0", _tall(0.01)),
    "plass": (False, "[x, y] med tall fra -1 til 1", _plass),
    "datamaskin": (False, "true eller false", _sann_usann),
    "bytype": (False, "en av " + ", ".join(sorted(BYTYPER)), lambda v: v in BYTYPER),
    "nøytral_by": (False, "true eller false", _sann_usann),
    "vakter_ned": (False, "heltall 0-3 (monstrene i området så mange nivåer svakere, ikke ved inngangene fra "
                          "hjemområdene)", _tall(0, 3, True)),
    "behold_nivå_4": (False, "true eller false (vakter_ned rører ikke monstre på nivå 4)", _sann_usann),
    "vakter_opp": (False, "tall fra 0 til 1 (så stor del av monstrene i området blir ett nivå sterkere)", _tall(0, 1)),
    "vakter_opp_bare": (False, "liste med nivåer 1-3 (vakter_opp løfter bare monstrene på disse nivåene)",
                        lambda v: isinstance(v, list) and v and all(x in (1, 2, 3) for x in v)),
    "høyeste_vakt": (False, "heltall 1-4 (ingen monstre i området over dette nivået)", _tall(1, 4, True)),
    "gruver": (False, "liste med ekstra gruver i området, som [\"tre\", \"malm\", \"gull\", \"krystall\"] (tre, malm, gull, "
                      "krystall, svovel, kvikksølv, edelstein), rundt byen hvis området har en",
               lambda v: isinstance(v, list) and all(r in GRUVETYPER for r in v)),
    "tom": (False, "true: området får ikke noe innhold (bare det historien setter der); gjelder midtområder",
            _sann_usann),
    "landskap": (False, "en av " + ", ".join(LANDSKAP), lambda v: v in LANDSKAP),
    "rike": (False, "heltall fra 0 (nummeret på riket i «riker»; området får rikets landskap og bytype)",
             _tall(0, heltall=True)),
    "uten_by": (False, "true: spilleren starter uten by (bare heltene); gjelder spillerområder", _sann_usann),
    "eier": (False, "id-en til et spillerområde: den nøytrale byen eies av den spilleren fra start", _tekst),
    "hjemland": (False, "true: et midtområde med en by en spiller eier fra start («eier»), fylles og hjelpes som et "
                        "hjemområde", _sann_usann),
    "garnison": (False, "«svak», «sterk» eller «ingen» (garnisonen i den nøytrale byen; standard sterk)",
                 lambda v: v in ("svak", "sterk", "ingen")),
}
FORBINDELSE = {
    "mellom": (True, "to ulike område-id-er", lambda v: isinstance(v, list) and len(v) == 2 and v[0] != v[1]),
    "åpninger": (False, "heltall fra 1", _tall(1, heltall=True)),
    "vakt": (False, "heltall 0-4 (monsternivå; 0 = ingen vakt)", _tall(0, 4, True)),
    "tunnel": (False, "true eller false (en tunnel mellom et område på overflaten og et under jorden)", _sann_usann),
    "bro": (False, "true eller false (en bro over vannet mellom to landområder på overflaten; båtene seiler under)",
            _sann_usann),
    "gang": (False, "heltall 5-15 (bredden på en gang gjennom fast fjell mellom to områder under jorden)",
             _tall(5, 15, True)),
}
UTEN_INNHOLD = ("innsjø", "hav", "berg")    # områder uten passasjer og innhold: vann, og fast fjell under jorden
EKSTRA_VEKST = {
    "andel": (True, "tall over 0 (0.5 = 50 % mer), eller fire slike tall for nivå 1-4",
              lambda v: _tall(0.01)(v) or (isinstance(v, list) and len(v) == 4 and all(_tall(0.01)(x) for x in v))),
    "for": (False, "«datamaskin» eller «alle»", lambda v: v in ("datamaskin", "alle")),
    "melding": (False, "tekst", _tekst),
}
DATAMASKIN_HJELP = {
    "vakter_ned": (False, "heltall 0-3 (så mange nivåer svakere)", _tall(0, 3, True)),
    "også_passasjer": (False, "true eller false (standard true: også vaktene i passasjene ut fra hjemområdet)",
                       _sann_usann),
    "ressurser_per_dag": (False, "liste med opptil 7 heltall (gull, tre, malm, krystall, svovel, kvikksølv, "
                                 "edelstein)", _ressurser),
    "ressurser_per_uke": (False, "liste med opptil 7 heltall (som ressurser_per_dag, men hver uke fra uke 2)",
                          _ressurser),
    "uke_fra_dag": (False, "heltall 1-8 (første dag ukeshjelpen kommer, så hver 7. dag; standard 8)",
                    _tall(1, 8, True)),
    "nivå_per_uke": (False, "heltall 1-3 (datamaskinens helter går så mange nivåer opp hver uke; prøve)",
                     _tall(1, 3, True)),
    "åpent_hjemland": (False, "true eller false (i datamaskinens hjemland får også små deler bak monstre en vei "
                              "inn, så vaktene bare vokter tingen de står ved)", _sann_usann),
}


class Feil(Exception):
    """Oppskriften har feil; meldingen lister alle."""


def _sjekk_nøkler(d, regler, hvor, feil):
    if not isinstance(d, dict):
        feil.append(f"{hvor}: skal være et objekt {{...}}")
        return
    for nøkkel, verdi in d.items():
        if nøkkel not in regler:
            nær = difflib.get_close_matches(nøkkel, [sprak.nøkkelnavn(r) for r in regler], n=1)
            feil.append(f"{hvor}: ukjent nøkkel «{nøkkel}»" + (f" (mente du «{nær[0]}»?)" if nær else ""))
        elif not regler[nøkkel][2](verdi):
            feil.append(f"{hvor}: «{nøkkel}» er {json.dumps(verdi, ensure_ascii=False)}, men skal være "
                        f"{regler[nøkkel][1]}")
    for nøkkel, (påkrevd, beskrivelse, _) in regler.items():
        if påkrevd and nøkkel not in d:
            feil.append(f"{hvor}: mangler «{nøkkel}» ({beskrivelse})")


def sjekk(o):
    """Gir en liste med feil i oppskriften (tom liste = alt i orden)."""
    feil = []
    _sjekk_nøkler(o, OPPSKRIFT, "oppskriften", feil)
    if feil and not isinstance(o, dict):
        return feil
    for navn, regler in (("ekstra_vekst", EKSTRA_VEKST), ("datamaskin_hjelp", DATAMASKIN_HJELP)):
        if isinstance(o.get(navn), dict):
            _sjekk_nøkler(o[navn], regler, navn, feil)
    for i, r in enumerate(o.get("riker") if isinstance(o.get("riker"), list) else []):
        _sjekk_nøkler(r, RIKE, f"rike {i}", feil)
    soner = o.get("soner") if isinstance(o.get("soner"), list) else []
    forbindelser = o.get("forbindelser") if isinstance(o.get("forbindelser"), list) else []
    ider = []
    for i, z in enumerate(soner):
        hvor = f"område {i + 1}" + (f" ({z['id']})" if isinstance(z, dict) and _tekst(z.get("id")) else "")
        _sjekk_nøkler(z, SONE, hvor, feil)
        if not isinstance(z, dict):
            continue
        ider.append(z.get("id"))
        if z.get("type") != "spiller":
            for nøkkel in ("datamaskin", "uten_by") + (() if z.get("nøytral_by") else ("bytype",)):
                if nøkkel in z:
                    feil.append(f"{hvor}: «{nøkkel}» gjelder bare områder med type «spiller»")
        if "eier" in z:
            if not z.get("nøytral_by"):
                feil.append(f"{hvor}: «eier» gjelder bare områder med nøytral by")
            elif not any(isinstance(x, dict) and x.get("id") == z["eier"] and x.get("type") == "spiller" for x in soner):
                feil.append(f"{hvor}: «eier» er {z['eier']}, som ikke er et spillerområde")
        if z.get("hjemland") and "eier" not in z:
            feil.append(f"{hvor}: «hjemland» gjelder bare områder med en by som har «eier»")
        riker = o.get("riker") if isinstance(o.get("riker"), list) else []
        if _tall(0, heltall=True)(z.get("rike")) and z["rike"] >= len(riker):
            feil.append(f"{hvor}: «rike» er {z['rike']}, men oppskriften har bare {len(riker)} riker i «riker»")
        if "rike" in z and "landskap" in z:
            feil.append(f"{hvor}: et område i et rike får rikets landskap; ta bort «landskap» eller «rike»")
        if "garnison" in z and not z.get("nøytral_by"):
            feil.append(f"{hvor}: «garnison» gjelder bare områder med nøytral by")
        if z.get("type") in UTEN_INNHOLD:
            for nøkkel in ("nøytral_by", "vakter_ned", "behold_nivå_4"):
                if nøkkel in z:
                    feil.append(f"{hvor}: «{nøkkel}» gjelder ikke type «{z['type']}»")
        if z.get("under"):
            if z.get("type") in ("spiller", "hav"):
                feil.append(f"{hvor}: type «{z['type']}» kan ikke ligge under jorden")
            if z.get("type") == "innsjø" and z.get("under") is True and "plass" not in z:
                feil.append(f"{hvor}: en innsjø under jorden trenger «plass» eller id-en til området den ligger under")
        elif z.get("type") == "berg":
            feil.append(f"{hvor}: type «berg» (fast fjell) finnes bare under jorden («under»)")
        if z.get("type") == "øy":
            if z.get("under") or "plass" not in z:
                feil.append(f"{hvor}: en øy ligger på overflaten og trenger «plass»")
            for nøkkel in ("nøytral_by", "vakter_ned", "behold_nivå_4"):
                if nøkkel in z:
                    feil.append(f"{hvor}: «{nøkkel}» gjelder ikke type «øy»")
    for z in sorted({z for z in ider if ider.count(z) > 1}, key=str):
        feil.append(f"område-id-en «{z}» er brukt mer enn én gang")
    under = {z.get("id") for z in soner if isinstance(z, dict) and z.get("under")}
    for i, z in enumerate(soner):
        if isinstance(z, dict) and _tekst(z.get("under")) and (z["under"] not in ider or z["under"] in under):
            feil.append(f"område {i + 1} ({z.get('id')}): «under» skal være id-en til et område på overflaten, "
                        f"ikke «{z['under']}»")
    spillere = [z for z in soner if isinstance(z, dict) and z.get("type") == "spiller"]
    if not 2 <= len(spillere) <= 6:
        feil.append(f"oppskriften har {len(spillere)} spillerområder; Heroes 4 tillater 2-6")
    elif all(z.get("datamaskin") for z in spillere):
        feil.append("minst ett spillerområde må kunne spilles av et menneske (uten «datamaskin»: true)")
    sp_ider = [z.get("id") for z in spillere]
    if isinstance(o.get("lag"), list):
        alle = [x for l in o["lag"] if isinstance(l, list) for x in l]
        if sorted(map(str, alle)) != sorted(map(str, sp_ider)):
            feil.append("«lag»: hvert spillerområde skal stå på nøyaktig ett lag")
    for z in (o.get("maksnivå") if isinstance(o.get("maksnivå"), dict) else {}):
        if z not in sp_ider:
            feil.append(f"«maksnivå»: «{z}» er ikke et spillerområde")
    innsjøer = {z.get("id") for z in soner if isinstance(z, dict) and z.get("type") in UTEN_INNHOLD}
    uten_plass = [z for z in soner if isinstance(z, dict) and z.get("type") == "innsjø" and "plass" not in z
                  and not z.get("under")]
    if len(uten_plass) > len(spillere):
        feil.append(f"{len(uten_plass)} innsjøer uten «plass», men bare {len(spillere)} mellomrom mellom spillerne")
    brukt = set()
    nede = collections.defaultdict(set)    # forbindelsene under jorden, for å se at alt der henger sammen
    oppe = collections.defaultdict(set)    # og forbindelsene over land på overflaten
    for i, f in enumerate(forbindelser):
        hvor = f"forbindelse {i + 1}"
        _sjekk_nøkler(f, FORBINDELSE, hvor, feil)
        if isinstance(f, dict) and isinstance(f.get("mellom"), list):
            for z in f["mellom"]:
                if z not in ider:
                    feil.append(f"{hvor}: området «{z}» finnes ikke")
                elif z in innsjøer:
                    feil.append(f"{hvor}: «{z}» er en innsjø eller fast fjell og kan ikke ha passasjer")
                brukt.add(z)
            antall_under = sum(1 for z in f["mellom"] if z in under)
            if f.get("tunnel"):
                if antall_under != 1:
                    feil.append(f"{hvor}: en tunnel går mellom ett område på overflaten og ett under jorden")
                if "vakt" in f:
                    feil.append(f"{hvor}: en tunnel har ingen vakt («vakt» gjelder passasjer)")
            elif antall_under == 1:
                feil.append(f"{hvor}: forbindelsen går mellom overflaten og under jorden; da må den ha «tunnel»: true")
            if f.get("bro") and antall_under:
                feil.append(f"{hvor}: en bro går mellom to områder på overflaten")
            if f.get("gang") and antall_under != 2:
                feil.append(f"{hvor}: en gang går mellom to områder under jorden")
            elif len(f["mellom"]) == 2:
                a, b = f["mellom"]
                (nede if antall_under == 2 else oppe)[a].add(b)
                (nede if antall_under == 2 else oppe)[b].add(a)
    øyer = {z.get("id") for z in soner if isinstance(z, dict) and z.get("type") == "øy"}
    for z in ider:
        if z not in brukt and z not in innsjøer and z not in øyer:
            feil.append(f"området «{z}» har ingen forbindelse og ville blitt stengt inne")
    if øyer and not any(isinstance(z, dict) and z.get("type") == "hav" for z in soner):
        feil.append("øyer krever et område av type «hav»")
    for z in sorted(øyer & brukt, key=str):
        feil.append(f"øya «{z}» kan ikke ha passasjer")
    vv = o.get("vannveier") if isinstance(o.get("vannveier"), dict) else {}
    typer = {z.get("id"): z.get("type") for z in soner if isinstance(z, dict)}
    if vv and (vv.get("rundt") not in typer or vv.get("rundt") in under or typer.get(vv.get("rundt")) in UTEN_INNHOLD):
        feil.append(f"vannveier: «rundt» skal være et landområde på overflaten, ikke «{vv.get('rundt')}»")
    for z in vv.get("til", []) if isinstance(vv.get("til"), list) else []:
        if typer.get(z) != "hav":
            feil.append(f"vannveier: «{z}» i «til» er ikke et område av type «hav»")
    for par in o.get("kanaler") if isinstance(o.get("kanaler"), list) else []:
        for z in par if isinstance(par, list) else []:
            if typer.get(z) != "hav":
                feil.append(f"kanaler: «{z}» er ikke et område av type «hav»")
    portaler = o.get("portaler") if isinstance(o.get("portaler"), list) else []
    for i, par in enumerate(portaler):
        if not (isinstance(par, list) and len(par) == 2 and par[0] != par[1]):
            feil.append(f"portal {i + 1}: skal være to ulike område-id-er")
            continue
        for z in par:
            if z not in ider or z in under or z in innsjøer:
                feil.append(f"portal {i + 1}: «{z}» er ikke et område med land på overflaten")
    # foreløpig må alle områdene under jorden henge sammen under jorden: motoren sjekker at alt der nås fra hver
    # tunnel, uten å regne med veien om overflaten
    med_innhold = sorted(z for z in under if z not in innsjøer)
    if med_innhold:
        sett = _sammenhengende(med_innhold[0], nede)
        for z in med_innhold:
            if z not in sett:
                feil.append(f"området «{z}» under jorden henger ikke sammen med «{med_innhold[0]}» under jorden "
                            "(foreløpig må alle områdene under jorden ha passasjer til hverandre)")
    # uten hav må alt på overflaten henge sammen over land; med hav kommer man over med båt
    på_land = sorted(z for z in ider if isinstance(z, str) and z not in under and z not in innsjøer | øyer)
    har_hav = any(isinstance(z, dict) and z.get("type") == "hav" for z in soner)
    if på_land and not har_hav:
        sett = _sammenhengende(på_land[0], oppe)
        for z in på_land:
            if z not in sett and z in brukt:
                feil.append(f"området «{z}» henger ikke sammen med «{på_land[0]}» over land, og kartet har ikke hav")
    return feil


def _sammenhengende(start, naboer):
    """Alle områdene man kommer til fra `start` langs forbindelsene i `naboer`."""
    sett, ko = {start}, [start]
    while ko:
        for n in naboer[ko.pop()] - sett:
            sett.add(n)
            ko.append(n)
    return sett


def les(sti):
    """Les oppskriften og stopp med en liste over feilene hvis den ikke er i orden."""
    try:
        o = json.load(open(sti, encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise Feil(f"{sti}: ikke gyldig JSON (linje {e.lineno}, kolonne {e.colno}): {e.msg}")
    if sprak.er_engelsk(o):         # recipes\: samme oppskrift med engelske ord
        o = sprak.til_norsk(o)
    feil = sjekk(o)
    if feil:
        raise Feil(f"{sti} har {len(feil)} feil:\n" + "\n".join("  - " + f for f in feil))
    return o


if __name__ == "__main__":
    dårlige = 0
    for sti in sys.argv[1:]:
        try:
            les(sti)
            print(f"OK    {sti}")
        except Feil as e:
            dårlige += 1
            print(e)
    sys.exit(1 if dårlige else 0)
