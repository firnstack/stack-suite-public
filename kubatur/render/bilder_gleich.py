# -*- coding: utf-8 -*-
"""
Sind zwei Bilder „gleich“? Regel (Chat 01, #233, 29.11.2026): mittlere Abweichung unter 0,1 / 255
und größte Abweichung höchstens 2 / 255, je Farbkanal, über alle Pixel. Grund: Cycles auf der GPU
ist nicht bitgleich; zwei Läufe derselben Szene liegen bei Mittel 0,0 und größter Abweichung 1.

Maßgeblich ist der schlechteste Kanal.

Aufruf:  python3 bilder_gleich.py a.png b.png      → Ausgabe und Rückgabewert 0 (gleich) oder 1
Braucht: Python 3 mit Pillow (nicht Blender).
"""
import sys

GRENZE_MITTEL = 0.1
GRENZE_MAX = 2


def vergleichen(pfad_a, pfad_b):
    from PIL import Image, ImageChops
    a = Image.open(pfad_a).convert("RGB")
    b = Image.open(pfad_b).convert("RGB")
    if a.size != b.size:
        return False, {"grund": "Größe %s gegen %s" % (a.size, b.size)}
    d = ImageChops.difference(a, b)
    # Je Farbkanal (Chat 01, 29.11.2026): Mittel und Größtwert werden für R, G, B einzeln gebildet;
    # maßgeblich ist der schlechteste Kanal. Über alle Kanäle gemittelt würde ein versetzter Kanal
    # auf ein Drittel verdünnt (Probe m233: Rot +1 ergab gemittelt 0,33, je Kanal 1,0).
    mittel_je_kanal, max_je_kanal = [], []
    for kanal in d.split():
        h = kanal.histogram()
        mittel_je_kanal.append(sum(i * c for i, c in enumerate(h)) / sum(h))
        max_je_kanal.append(max(i for i, c in enumerate(h) if c))
    mittel, groesste = max(mittel_je_kanal), max(max_je_kanal)
    return (mittel < GRENZE_MITTEL and groesste <= GRENZE_MAX), {
        "mittel": round(mittel, 4), "groesste": groesste,
        "mittel_rgb": [round(m, 4) for m in mittel_je_kanal], "groesste_rgb": max_je_kanal}


if __name__ == "__main__":
    gleich, werte = vergleichen(sys.argv[1], sys.argv[2])
    print(("GLEICH" if gleich else "VERSCHIEDEN"), werte,
          "(Regel: Mittel < %s, größte <= %s)" % (GRENZE_MITTEL, GRENZE_MAX))
    sys.exit(0 if gleich else 1)
