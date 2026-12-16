"""Hent kampanjekartene ut av spillets ressursfiler (bare lesing) til arbeid\\kampanjer\\.

En kampanje er H4CAMPAIGN, et hode med navn, beskrivelse og antall kart, og så ett gzip-ledd per kart.
Originalens kampanjer tas fra updates.h4r (rettet utgave), ellers storm.h4r og x2.h4r.
Kjøre: py verktoy/kampanjer.py   (filene kan så vises med verktoy/skript.py)
"""
import os
import zlib

import h4c
import ressurser
import stier


def kart_i(b):
    """Alle utpakkede kart i en kampanjefil, i rekkefølge."""
    pos = b.find(b"\x1f\x8b\x08", b.find(h4c.MAGI))
    while pos >= 0:
        o = zlib.decompressobj(31)
        yield o.decompress(b[pos:]) + o.flush()
        rest = len(o.unused_data)
        pos = b.find(b"\x1f\x8b\x08", len(b) - rest) if rest else -1


def spillets_kampanjekart():
    """(kort navn, kartdata) for alle kampanjekartene i spillets arkiver."""
    for arkiv in ("updates.h4r", "storm.h4r", "x2.h4r"):
        data, filer = ressurser.innhold(os.path.join(ressurser.SPILL, "Data", arkiv))
        for navn in sorted(n for n in filer if n.startswith("game_maps.") and "ampaign" in n):
            for i, d in enumerate(kart_i(ressurser.les(data, filer[navn])), 1):
                yield f"{navn.split('.')[-2].replace(' ', '_')}_{i}", d


if __name__ == "__main__":
    mappe = stier.arbeid("kampanjer")
    os.makedirs(mappe, exist_ok=True)
    for kort, d in spillets_kampanjekart():
        with open(os.path.join(mappe, kort + ".raw"), "wb") as f:
            f.write(d)
        print(kort, h4c.les_hode(d)["navn"])
