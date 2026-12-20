#!/usr/bin/env python3
"""Der Vertrag zwischen Renderpaket und den Skripten, die es lesen.

Der Render-Chat hat am 18.10.2026 bei der Uebergabe einen Satz geschrieben,
der hier Code geworden ist: *"Eine Aenderung an sonne.json oder kameras.json
bricht das Skript, ohne dass ein Test im Werkzeug es merkt."* Das stimmte.
Das Paket hatte keinen Verbraucher im Prueflauf — nur Erzeuger.

**Eine Liste, nicht zwei.** Die Felder stehen hier und sonst nirgends. Der
Prueflauf (Block 50) liest sie, `README.md` erklaert sie in Prosa und zaehlt
sie nicht noch einmal auf. Genau diese Doppelung ist uns diese Woche an drei
Stellen um die Ohren geflogen: das Herkunftsvokabular an dreizehn Stellen,
die Materialliste im Beipackzettel, die Rangtabellen.

**Was hier NICHT geprueft wird:** ob die Zahlen stimmen. Dafuer gibt es
Block 47 (Sonne gegen aeussere Zahlen) und die Messung in Blender. Dieser
Vertrag prueft die Form — dass die Felder da sind, heissen wie vereinbart
und einen brauchbaren Typ haben. Eine richtige Zahl im falschen Feld ist
fuer den Verbraucher dasselbe wie keine.

Von Hand aufrufen:

    python3 vertrag.py <entpackter-paketordner>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ZAHL = (int, float)


def _zahl(w):
    return isinstance(w, ZAHL) and not isinstance(w, bool)


def _punkt(w):
    return isinstance(w, list) and len(w) == 3 and all(_zahl(x) for x in w)


# #210 (b), Chat 01 22.11.2026: statt „muss 0 sein“ drei Prüfungen. Die Formel
# steht hier eigens (anderer Weg als sitecontext.ausrichtung, das aus UTM
# rechnet; hier aus Breite und Länge des Pakets).
NORD_BAND = (-3.0, 1.0)                 # NRW mit Rand (Ecken −2,49 bis +0,37)
NORD_TOLERANZ = 0.01                    # Gegenrechnung am Bezugspunkt
KOELN = (50.9413, 6.9583)               # Bezugsort des Beispielsatzes (Dom)


def konvergenz(breite: float, laenge: float) -> float:
    """γ = atan(tan(λ − 9°) · sin φ), in Grad (UTM-Zone 32, Zentralmeridian 9° Ost)."""
    import math
    return math.degrees(math.atan(math.tan(math.radians(laenge - 9.0)) * math.sin(math.radians(breite))))


def pruefe_nordwinkel(sonne: dict) -> list[str]:
    """Band, Gegenrechnung am Bezugspunkt, Beispielsatz mit Richtung."""
    import re
    m = []
    w, text = sonne.get("nordwinkel_grad"), sonne.get("nordrichtung")
    if not _zahl(w):
        return m                        # meldet schon die Feldprüfung
    if not (NORD_BAND[0] <= w <= NORD_BAND[1]):
        m.append(f"sonne.json: nordwinkel_grad {w} liegt außerhalb {NORD_BAND[0]} … {NORD_BAND[1]} Grad")
    if _zahl(sonne.get("breite_grad")) and _zahl(sonne.get("laenge_grad")):
        soll = konvergenz(sonne["breite_grad"], sonne["laenge_grad"])
        if abs(w - soll) > NORD_TOLERANZ:
            m.append(f"sonne.json: nordwinkel_grad {w} weicht von γ = {soll:.4f} am Bezugspunkt ab")
    if not _text(text):
        m.append("sonne.json: nordrichtung fehlt — ohne Bedeutungstext kein Bild")
        return m
    t = re.search(r"Köln:\s*([−-]?\d+(?:[.,]\d+)?)\s+heißt,\s*Gitternord liegt\s*(\d+(?:[.,]\d+)?)°\s*"
                  r"(westlich|östlich) von geografisch Nord", text)
    if not t:
        m.append("sonne.json: nordrichtung trägt den Beispielsatz „Köln: … heißt, Gitternord liegt …° "
                 "westlich/östlich von geografisch Nord“ nicht")
        return m
    zahl = float(t.group(1).replace("−", "-").replace(",", "."))
    betrag = float(t.group(2).replace(",", "."))
    soll = konvergenz(*KOELN)
    if abs(zahl - soll) > 0.01 or abs(betrag - abs(soll)) > 0.01:
        m.append(f"sonne.json: Beispielsatz nennt Köln {zahl}, die Formel ergibt {soll:.2f}")
    if (t.group(3) == "westlich") != (zahl < 0):
        m.append(f"sonne.json: Beispielsatz: Vorzeichen {zahl} und Richtung „{t.group(3)}“ passen nicht")
    return m


def _text(w):
    return isinstance(w, str) and w.strip() != ""


# Je Eintrag: Feld, Pruefung, und WOFUER der Verbraucher es braucht. Der
# letzte Teil ist kein Schmuck — wer ein Feld umbenennen will, soll in einer
# Zeile sehen, was dann nicht mehr geht.
SONNE = [
    ("breite_grad", _zahl, "Ort in Sun Position"),
    ("laenge_grad", _zahl, "Ort in Sun Position"),
    ("zeitzone_stunden", _zahl, "UTC-Zone im Add-on"),
    ("nordwinkel_grad", _zahl, "Nordversatz im Add-on (Meridiankonvergenz γ)"),
    ("nordrichtung", _text, "Bedeutung von nordwinkel_grad; das Skript liest das Beispiel Köln"),
    ("zeitangabe", _text, "Bericht"),
    ("quelle", _text, "Bericht"),
    ("genauigkeit", _text, "Bericht"),
]
STUNDE = [
    ("uhrzeit_mez", _zahl, "Zeit im Add-on und Auswahl des Stichwerts"),
    ("hoehe_grad", _zahl, "Sollwert der Sonnenpruefung"),
    ("azimut_grad", _zahl, "Sollwert der Sonnenpruefung"),
    ("ueber_horizont", lambda w: isinstance(w, bool), "Vermerk im Bericht"),
]
KAMERA = [
    ("name", _text, "Name der Kamera in Blender"),
    ("position", _punkt, "Standort der Kamera"),
    ("blick_auf", _punkt, "Blickrichtung und Lagepruefung"),
    ("herkunft", _text, "steht im Kameranamen"),
    ("hinweis", _text, "Bericht"),
]

# paket.json — was das Paket zeigt (DR-0029 Nachtrag 19.10.2026, Ziff. 5;
# Felder freigegeben von Chat 01 am 24.10.2026). Das Blender-Skript von
# Chat 16 setzt daraus den Bildhinweis. Eine Uebersteuerung von Hand ist
# daran zu erkennen, dass die beiden Felder sich widersprechen (Ersatzneubau,
# aber dargestellt — oder umgekehrt); ein drittes Feld braucht es dafuer nicht.
# Eine Kopie von kennzahlen.BESTAND_UMGANG, bewusst: dieses Modul laeuft
# allein, auch dort, wo es kennzahlen nicht gibt (Blender, Chat 16). Block 59
# haelt die Kopie gegen das Original; eine dritte Stelle findet die Suche dort.
BESTAND_UMGANG = ("ergaenzung", "aufstockung", "ersatzneubau")
# #150 (Chat 01, 06.11.2026): zwei Felder für die Hinweiszeile unter dem
# Bildvermerk; ohne sie entsteht kein Bild. Kopien aus demselben Grund wie
# oben, gehalten von Block 94 gegen sitecontext.herkunft.ZUSTAENDE und
# kennzahlen.HOEHENBEZUG_ART.
HERKUNFT_ZUSTAENDE = ("festgesetzt", "amtlich", "abgeleitet", "nutzer_gesetzt",
                      "platzhalter", "nicht_ableitbar")
HOEHENBEZUG_ART = ("hoechster_eckpunkt", "nullpunkt")
PAKET = [
    ("bestand_umgang", lambda w: w is None or w in BESTAND_UMGANG,
     "Bildhinweis: welcher Fall gezeigt wird (null = nicht gewaehlt)"),
    ("bestand_dargestellt", lambda w: isinstance(w, bool),
     "Bildhinweis: ob der Bestand im Bild steht"),
    ("schwaechste_herkunft", lambda w: w in HERKUNFT_ZUSTAENDE,
     "Hinweiszeile: schwächste Herkunft der Studie"),
    ("entwurf_hoehenbezug", lambda w: w in HOEHENBEZUG_ART,
     "Hinweiszeile: worauf der Entwurf steht"),
    # #210 (c), Chat 01 22.11.2026: aus der Marke des Vorführlaufs, nie aus
    # einem Text, nie von Hand. Muss zur Lizenzzeile im OBJ-Kopf passen.
    ("erfunden", lambda w: w in ("ja", "nein"),
     "Vermerk „erfundene Daten“ am Bild; gegen die Lizenzzeile im OBJ-Kopf"),
]
# Die Lizenzzeile, die sitecontext.obj.lizenzzeilen bei erfundenen Daten schreibt.
LIZENZ_ERFUNDEN = "Lizenz der Quelldaten: keine — die Daten sind erfunden"

# Objekte, die das Skript im OBJ sucht. `entwurf` traegt die Lagepruefung
# ("Blickpunkt im Entwurf"); ohne sie wird sie stillschweigend uebersprungen.
OBJEKTE = ["entwurf"]
# Material fuer den Altweg: Nur Pakete ohne `hoehe_bezug` lassen das Skript
# die Kameras selbst auf das Gelaende heben, und dann sucht es genau diesen
# Materialnamen. `gelaende_strasse` und die anderen erkennt es nicht.
MATERIAL_GELAENDE = "gelaende"


def pruefe(ordner: Path) -> list[str]:
    """Was am Vertrag nicht stimmt — leere Liste heisst: alles da."""
    maengel: list[str] = []

    def lies(name):
        pfad = ordner / name
        if not pfad.is_file():
            maengel.append(f"{name} fehlt im Paket")
            return None
        try:
            return json.loads(pfad.read_text(encoding="utf-8"))
        except ValueError as f:
            maengel.append(f"{name} ist kein lesbares JSON ({f})")
            return None

    sonne = lies("sonne.json")
    if sonne is not None and "fehlt" not in sonne:
        for feld, pruef, wofuer in SONNE:
            if feld not in sonne:
                maengel.append(f"sonne.json: Feld '{feld}' fehlt (gebraucht fuer: {wofuer})")
            elif not pruef(sonne[feld]):
                maengel.append(f"sonne.json: Feld '{feld}' hat einen unbrauchbaren Wert "
                               f"({sonne[feld]!r}; gebraucht fuer: {wofuer})")
        maengel.extend(pruefe_nordwinkel(sonne))
        stichtage = sonne.get("stichtage")
        if not isinstance(stichtage, dict) or not stichtage:
            maengel.append("sonne.json: 'stichtage' fehlt oder ist leer")
        else:
            for name, tag in stichtage.items():
                if not _text((tag or {}).get("datum")):
                    maengel.append(f"sonne.json: stichtage.{name}.datum fehlt")
                stunden = (tag or {}).get("stunden")
                if not isinstance(stunden, list) or not stunden:
                    maengel.append(f"sonne.json: stichtage.{name}.stunden fehlt oder ist leer")
                    continue
                for i, st in enumerate(stunden):
                    for feld, pruef, wofuer in STUNDE:
                        if feld not in (st or {}):
                            maengel.append(f"sonne.json: stichtage.{name}.stunden[{i}]."
                                           f"{feld} fehlt (gebraucht fuer: {wofuer})")
                        elif not pruef(st[feld]):
                            maengel.append(f"sonne.json: stichtage.{name}.stunden[{i}]."
                                           f"{feld} unbrauchbar ({st[feld]!r})")

    kameras = lies("kameras.json")
    if kameras is not None and "fehlt" not in kameras:
        if not _text(kameras.get("befund")):
            maengel.append("kameras.json: 'befund' fehlt (steht im Bericht)")
        standpunkte = kameras.get("standpunkte")
        if not isinstance(standpunkte, list) or not standpunkte:
            maengel.append("kameras.json: 'standpunkte' fehlt oder ist leer")
        else:
            hat_bezug = "hoehe_bezug" in kameras
            for i, sp in enumerate(standpunkte):
                for feld, pruef, wofuer in KAMERA:
                    if feld not in (sp or {}):
                        maengel.append(f"kameras.json: standpunkte[{i}].{feld} fehlt "
                                       f"(gebraucht fuer: {wofuer})")
                    elif not pruef(sp[feld]):
                        maengel.append(f"kameras.json: standpunkte[{i}].{feld} "
                                       f"unbrauchbar ({sp[feld]!r})")
                if not hat_bezug and "gelaende_m" not in (sp or {}):
                    maengel.append(
                        f"kameras.json: weder 'hoehe_bezug' oben noch "
                        f"standpunkte[{i}].gelaende_m — das Skript haelt die Hoehe dann "
                        f"fuer einen Wert ueber dem Modell-Nullpunkt und hebt die Kamera "
                        f"ein zweites Mal an")

    paket = lies("paket.json")
    if paket is not None:
        for feld, pruef, wofuer in PAKET:
            if feld not in paket:
                maengel.append(f"paket.json: Feld '{feld}' fehlt (gebraucht fuer: {wofuer})")
            elif not pruef(paket[feld]):
                maengel.append(f"paket.json: Feld '{feld}' hat einen unbrauchbaren Wert "
                               f"({paket[feld]!r}; gebraucht fuer: {wofuer})")

    obj = ordner / "modell.obj"
    if not obj.is_file():
        maengel.append("modell.obj fehlt im Paket")
    else:
        text = obj.read_text(encoding="utf-8", errors="replace")
        objekte = {z.split(None, 1)[1].strip()
                   for z in text.splitlines() if z.startswith("o ")}
        for name in OBJEKTE:
            if name not in objekte:
                maengel.append(f"modell.obj: kein Objekt '{name}' ('o {name}') — das "
                               f"Skript ueberspringt die Lagepruefung dann stillschweigend")
        # #210 (c): Feld und Lizenzzeile sagen dasselbe, in beide Richtungen.
        # Eine Gleichheitsprüfung, kein „Feld oder Text“ (B13).
        if paket is not None and paket.get("erfunden") in ("ja", "nein"):
            kopf = [z for z in text.splitlines() if z.startswith("#")]
            obj_erfunden = any(LIZENZ_ERFUNDEN in z for z in kopf)
            if (paket["erfunden"] == "ja") != obj_erfunden:
                maengel.append(f"paket.json: erfunden ist „{paket['erfunden']}“, aber der OBJ-Kopf "
                               f"{'nennt erfundene' if obj_erfunden else 'nennt keine erfundenen'} Quelldaten "
                               f"— kein Bild")
        # Das Feld muss sagen, was im Modell steht — sonst traegt das Bild
        # einen Hinweis, der nicht stimmt.
        if paket is not None and isinstance(paket.get("bestand_dargestellt"), bool):
            if paket["bestand_dargestellt"] != ("bestand" in objekte):
                maengel.append(f"paket.json: bestand_dargestellt ist "
                               f"{paket['bestand_dargestellt']}, aber modell.obj "
                               f"{'fuehrt' if 'bestand' in objekte else 'fuehrt kein'} "
                               f"Objekt 'bestand'")
    mtl = ordner / "modell.mtl"
    if not mtl.is_file():
        maengel.append("modell.mtl fehlt im Paket")
    elif f"newmtl {MATERIAL_GELAENDE}\n" not in mtl.read_text(encoding="utf-8",
                                                              errors="replace") + "\n":
        maengel.append(f"modell.mtl: kein Material '{MATERIAL_GELAENDE}' — Pakete ohne "
                       f"'hoehe_bezug' koennen ihre Kameras dann nicht auf das Gelaende "
                       f"setzen")
    return maengel


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        print(__doc__)
        return 2
    ordner = Path(args[0])
    if not ordner.is_dir():
        print(f"Kein Ordner: {ordner}")
        return 2
    maengel = pruefe(ordner)
    if maengel:
        print(f"Vertrag verletzt ({len(maengel)}):")
        for m in maengel:
            print(f"  - {m}")
        return 1
    print("Vertrag erfuellt: alle Felder da, die die Skripte lesen.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
