"""Lese hendelser og skript i Heroes 4-kart (kartnivå). Lært fra kampanjekartene, se KAMPANJER.md.

Et skript er et tre av handlinger (setninger) med betingelser og tall inni. Feil(...) sier hvor lesingen stoppet.
Kjøre: py verktoy/skript.py <utpakket kartfil (.raw)> ...   viser hendelsene på kartnivå som lesbar tekst.
"""
import struct
import sys

import h4c


r_spor = {}                                             # hvor langt lesingen kom (for feilsøking)


class Feil(Exception):
    pass


# verdiene som følger etter nøkkelen: b=u8, w=u16, i=i32, t=tekst, S=setning, B=betingelse, N=tall
SETNING = {
    "seq": None, "text": "tL", "if": "BSS", "rem_event": "", "rem_this": "", "no_op": "", "none": "",
    "lose": "b", "win": "b", "gosub": "t", "detonate": "t", "set_num": "tN", "set_bool": "tB",
    "give_creature": "bww", "take_creature": "bww", "give_artifact": "bG", "rem_artifact": "bG", "take_artifact": "bG",
    "give_material": "bR", "take_material": "bR", "inc_level": "bb", "inc_exp": "bi", "ask": "tSS",
    "set_vc_text": "bt", "set_lc_text": "bt", "set_v_msg": "bt", "set_l_msg": "bt", "clear_vc_text": "b",
    "clear_lc_text": "b", "clear_v_msg": "b", "clear_l_msg": "b", "enable_vc": "b", "disable_vc": "b",
    "change_owner": "b", "give_skill": "bbb", "combat": "KSS", "inc_pop": "bw",
}
BOOL = {
    "true": "", "false": "", "and": "BB", "or": "BB", "not": "B", "var": "t", "==": "NN", "<": "NN", ">": "NN",
    "<=": "NN", ">=": "NN", "!=": "NN", "is_human": "b", "is_computer": "b", "is_color": "bb", "is_eliminated": "b",
    "owns_town": "bt", "owns_hero": "bt", "has_hero": "bt", "has_artifact": "bA", "is_dead": "t",
    "is_imprisoned": "t", "has_alignment": "bb",
}
TALL = {
    "lit": "i", "var": "t", "day": "", "dow": "", "week": "", "month": "", "wom": "", "+": "NN", "-": "NN", "*": "NN",
    "/": "NN", "%": "NN", "neg": "N", "creatures": "bw", "materials": "bb", "material": "bb", "total_creatures": "b",
    "total_heroes": "b", "exp_level": "t", "random": "NN", "player": "b",
}


class L(h4c.Leser):
    def i32(self):
        v, = struct.unpack_from("<i", self.data, self.pos); self.pos += 4; return v

    def verdi(self, k):
        if k == "b": return self.u8()
        if k == "w": return self.u16()
        if k == "i": return self.i32()
        if k == "t": return self.tekst()
        if k == "S": return self.node(SETNING)
        if k == "B": return self.node(BOOL)
        if k == "N": return self.node(TALL)
        if k == "R": return [self.i32() for _ in range(7)]
        if k == "A":                                    # gjenstand: u8 1, u16 nummer (3 og 4 har noe ekstra)
            v = self.u8(); n = self.u16()
            return (v, n) if n != 0xA6 else (v, n, self.u16())     # 166 = pergament, med trylleformel
        if k == "G": return [self.u16() for _ in range(self.u16())]
        if k == "K":                                    # hæren som angriper: 7 plasser
            self.u8(); self.u16()
            ut = []
            for _ in range(7):
                if self.u8() == 0:
                    self.u16(); ut.append((self.u16(), self.i32()))
            return ut
        if k == "L":                                    # bilder i meldingen
            n = self.u16()
            return [self.bilde() for _ in range(n)]
        raise Feil(k)

    def bilde(self):
        t = self.tekst()
        form = {"artifact": "A", "creature": "ww", "creatures": "ww", "material": "bi", "experience": "i"}.get(t)
        if form is None and t in SETNING and SETNING[t] is not None:     # en handling som vises som bilde i meldingen
            return [t] + [self.verdi(x) for x in SETNING[t]]
        if form is None:
            raise Feil(f"bilde {t!r} ved {self.pos}: {self.data[self.pos:self.pos+16].hex(' ')}")
        return [t] + [self.verdi(x) for x in form]

    def node(self, tabell):
        start = self.pos
        n = self.u16()
        navn = self.data[self.pos:self.pos + n].decode("latin-1") if n < 24 else "?"
        self.pos += n
        if navn == "seq" and tabell is SETNING:
            return ["seq"] + [self.node(SETNING) for _ in range(self.u16())]
        if navn not in tabell:
            raise Feil(f"ukjent {navn!r} ved {start}: {self.data[start:start+40]}")
        return [navn] + [self.verdi(k) for k in tabell[navn]]

    def grunn(self):
        self.u16()                          # 0 i vanlige hendelser, 1 i plasserte
        v = self.u16()
        skript = self.node(SETNING)
        return {"versjon": v, "skript": skript, "melding": self.tekst(), "ressurser": [self.i32() for _ in range(7)]}


def les_kartnivaa(d, trace=None):
    """Spillerblokken fram til og med hendelsene."""
    h = h4c.les_hode(d)
    r = L(d, h["slutt_pos"])
    ut = {"hode": h}
    r.u16()
    n = r.u8()
    ut["lag"] = [r.u8() for _ in range(n)]
    ut["tap"] = r.tekst() if r.u8() else None
    ut["seier"] = r.tekst() if r.u8() else None
    ut["vanlig_seier"] = bool(r.u8())      # 0: å slå alle motstandere er ikke nok, bare skriptet «win» gir seier
    if r.u8():                              # kampanjekart: fortelling før kartet, bilde, stemme, hva som blir med videre
        r.u16()
        ut["prolog"], ut["bilde"], ut["stemme"] = r.tekst(), r.tekst(), r.tekst()
        if r.u8():                          # siste kart i kampanjen: epilog i stedet
            r.u16()
            ut["epilog"], ut["epilogbilde"], ut["epilogstemme"] = r.tekst(), r.tekst(), r.tekst()
        ut["videre"] = r.tekst()
    else:
        r.pos += 3
    if h["format"] >= 0x1c:
        r.u8()
    r_spor.clear()
    ut["tidsstyrte"], ut["utlosbare"], ut["stadige"], ut["plasserte"] = [], [], [], []
    r_spor.update(ut)
    for _ in range(r.u16()):
        e = r.grunn(); e["navn"] = r.tekst()
        e["dag"], e["hver"], e["farger"], e["hvem"] = r.u16(), r.u16(), r.u8(), r.u8()
        ut["tidsstyrte"].append(e)
    for _ in range(r.u16()):
        e = r.grunn(); e["navn"] = r.tekst(); ut["utlosbare"].append(e)
    for _ in range(r.u16()):
        r.u16(); r.u16()
        ut["stadige"].append({"skript": r.node(SETNING), "melding": "", "navn": r.tekst()})
    for _ in range(r.u16()):
        e = r.grunn(); e["farger"], e["hvem"] = r.u8(), r.u8(); e["navn"] = r.tekst()
        ut["plasserte"].append(e)
    return ut, r


def vis(n, inn=0):
    """Skriptet som innrykket tekst."""
    if isinstance(n, list) and n and isinstance(n[0], str):
        ut = "  " * inn + n[0]
        for a in n[1:]:
            ut += "\n" + vis(a, inn + 1) if isinstance(a, list) and a and isinstance(a[0], str) else " " + repr(a)
        return ut
    return "  " * inn + repr(n)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for f in sys.argv[1:]:
        data = open(f, "rb").read()
        try:
            ut, r = les_kartnivaa(data)
        except (Feil, RecursionError, UnicodeDecodeError, struct.error, IndexError) as e:
            print("FEIL", f, e)
            if len(sys.argv) == 2: print({k: len(v) for k, v in r_spor.items() if isinstance(v, list)}, [e["navn"] for k in ("tidsstyrte", "utlosbare", "stadige", "plasserte") for e in r_spor.get(k, [])])
            continue
        print("OK", f, "vanlig seier", ut["vanlig_seier"], {k: len(ut[k]) for k in ("tidsstyrte", "utlosbare", "stadige", "plasserte")})
        if len(sys.argv) == 2:
            for k in ("tidsstyrte", "utlosbare", "stadige", "plasserte"):
                for e in ut[k]:
                    print("--", k, e["navn"], {x: e[x] for x in ("dag", "hver", "farger", "hvem") if x in e})
                    print(vis(e["skript"], 1))
                    if e["melding"]:
                        print("    melding:", e["melding"])
