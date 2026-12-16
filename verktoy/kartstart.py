"""Lage starten av en kartfil selv: størrelse, nivåer, spillere, navn og beskrivelse.

Før lånte kartlageren denne delen fra et av spillets kart, og kunne derfor bare lage kart med samme
størrelse og samme antall spillere som malen. Se FILFORMAT.md («Spillerblokken»).

    start = lag_start(152, 1, [Spiller(0, True), Spiller(1, False)], "Navn", "Beskrivelse")
    skriv("ut/x.h4c", start, poster, terreng, høyder)
"""
import struct
from dataclasses import dataclass

import h4c
import kontroll

YTRE_HODE = b"H4CAMPAIGN" + bytes([0x16, 0, 0, 0, 0])
STØRRELSER = (76, 152, 228, 304)
ALLE_RETNINGER = 0x3f      # alle seks byretninger tillatt
UKJENT1 = 0x4cad           # vanligste verdi i spillets kart
# Den faste delen av spillerblokken; lik i alle spillets kart uten egne seiersbetingelser.
_FAST1 = bytes.fromhex("000001" + "00" * 16 + "ffff000000" * 11 + "ffff")
_FAST2 = bytes.fromhex("00" * 6 + "f800" + "ff" * 31 + "0000f8" + "00" * 44)


@dataclass
class Spiller:
    farge: int                    # 0-5
    menneske: bool = True         # kan spilles av et menneske
    retninger: int = ALLE_RETNINGER
    lag: int = 0                  # tredje byte i spillerlista; 0 i de fleste kart
    maks: int = 0                 # maksnivå for heltene (0 = ingen grense); kampanjekartene har 12-30


def spillerhale(spillere):
    """Per spiller i halen av spillerblokken: farge, u8 «har maksnivå» (+ u16 maksnivå), en ukjent verdi (KAMPANJEBYGGING.md)."""
    return b"".join(bytes([p.farge, 1]) + struct.pack("<H", p.maks) + bytes([p.lag]) if p.maks
                    else bytes([p.farge, 0, p.lag]) for p in sorted(spillere, key=lambda p: p.farge))


def lagbits(spillere, lag=None):
    """Én byte per lag med bitene til fargene på laget (Tarkin 1: [15, 32] = fire datamaskiner på lag mot én).
    Uten lag er hver spiller sitt eget lag."""
    if not lag:
        return [1 << p.farge for p in sorted(spillere, key=lambda p: p.farge)]
    bits = [sum(1 << f for f in l) for l in lag]
    assert sorted(f for l in lag for f in l) == sorted(p.farge for p in spillere), "hver spiller på nøyaktig ett lag"
    return bits


def _tekst(s):
    b = s.encode("latin-1")
    return struct.pack("<H", len(b)) + b


def lag_start(storrelse, nivaer, spillere, navn, beskrivelse, vanskelighet=2, ukjent1=UKJENT1, bits=None,
              hendelser=(), lag=None):
    """Kartdataene fram til objektlista (uten antallet objekter). hendelser: tidsstyrte hendelser på kartnivå
    (hendelser.tidsstyrt); de ligger etter «00 00 01» og 5 nullbyte, med u32 antall foran (HENDELSER.md)."""
    assert storrelse in STØRRELSER and nivaer in (1, 2) and 2 <= len(spillere) <= 6
    spillere = sorted(spillere, key=lambda p: p.farge)
    assert len({p.farge for p in spillere}) == len(spillere)
    # én bit per spiller; til sammen må bitene være nøyaktig spillernes farger (1 << farge),
    # ellers vises ikke kartet i spillets liste
    bits = bits or lagbits(spillere, lag)
    assert sum(bits) == sum(1 << p.farge for p in spillere) and all(bits)
    d = struct.pack("<HHHBI", 0x1d, 2, storrelse, nivaer, ukjent1) + bytes([len(spillere)])
    for p in spillere:
        d += bytes([p.farge, int(p.menneske), 0, 0, p.retninger])
    d += _tekst(navn) + bytes([vanskelighet]) + _tekst(beskrivelse)
    fast1 = _FAST1[:8] + struct.pack("<I", len(hendelser)) + b"".join(hendelser) + _FAST1[12:]
    d += bytes([0, 0, len(bits)]) + bytes(bits) + fast1
    return d + spillerhale(spillere) + _FAST2


def høydedata(storrelse, nivaer):
    midt = storrelse / 2
    antall = sum(1 for r in range(storrelse + 1) for k in range(storrelse + 1)
                 if abs(r - midt) + abs(k - midt) <= storrelse / 2 + 1)
    return bytes(antall * nivaer)


def skriv(sti, start, poster, terrengdata, høyder):
    """poster: rå objektposter; terrengdata og høyder: for alle nivåer, etter hverandre.
    Kartet kontrolleres først (kontroll.py); har det feil, skrives ingen fil. Etterpå leses fila tilbake."""
    data = start + struct.pack("<I", len(poster)) + b"".join(poster) + terrengdata + høyder
    feil, merknader = kontroll.sjekk_data(data)
    for m in merknader:
        print("merknad fra kontrollen:", m)
    if feil:
        raise kontroll.KartFeil(f"{sti} ble ikke skrevet; kontrollen fant {len(feil)} feil:\n"
                                + "\n".join("  - " + f for f in feil))
    h4c.skriv_fil(sti, YTRE_HODE, data)
    if h4c.les_fil(sti)[1] != data:
        raise kontroll.KartFeil(f"{sti}: fila som ble skrevet, gir ikke de samme dataene når den leses tilbake")
    return data
