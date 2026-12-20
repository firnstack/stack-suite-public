#!/usr/bin/env python3
"""Was ein Rendering ausser der Geometrie braucht — als Beipackzettel.

Ein OBJ allein beantwortet drei von acht Fragen, die am Anfang eines
Renderings stehen. Die anderen fuenf stehen ebenfalls im Werkzeug, nur
nirgends zusammen: wo Norden ist, wo die Sonne an welchem Tag steht, was der
Rechtsrahmen zulaesst, wie viele Geschosse der Koerper hat, unter welcher
Lizenz die Daten stehen.

Dieses Modul schreibt sie heraus. Es rechnet dabei **nichts Neues**: Der
Sonnenstand kommt aus `sitecontext.besonnung`, der Rechtsrahmen aus dem
Regelwerk, die Masse aus der Studie. Eine zweite Sonnenrechnung waere eine
zweite Wahrheit.

**Die Nordrichtung ist der Punkt, an dem Renderings still falsch werden.**
Im Z-up-Export zeigt +y nach Norden, der Nordwinkel im Blender-Add-on bleibt
also 0. Mit `--yup` zeigt Norden nach -z. Beides steht im Beipackzettel, denn
eine Sonne aus der falschen Richtung sieht genauso gut aus wie eine richtige.
"""
from __future__ import annotations

import json
from datetime import date, timedelta

import _pfade  # noqa: F401
from sitecontext import ausrichtung as AR
from sitecontext import besonnung

import entscheide
import kennzahlen
import recht
from sitecontext import obj as OBJ
from sitecontext.belege import erfunden

# Zeiten, zu denen der Sonnenstand ausgewiesen wird. Buergerliche Zeit der
# Zeitzone, OHNE Sommerzeit — wer im Juni um 14 Uhr MESZ rendert, meint
# 13 Uhr MEZ. Das steht im Text, weil es sonst eine Stunde kostet.
STUNDEN = (9.0, 12.0, 15.0, 18.0)
# Abendstunde (#219, Wunsch von Chat 16, Chat 01 28.11.2026 E8 Nr. 2): Das
# Skript kann jede Uhrzeit setzen, aber seine Sonnenprüfung gegen Meeus hat
# nur die Werte dieser Tabelle — ein Abendbild ohne Tabellenwert wäre
# ungeprüft. Nur an zwei Stichtagen, und nur, solange die Sonne über dem
# Horizont steht (Block 177 rechnet es nach).
ABENDSTUNDE = {"21_juni": 20.0, "tagundnachtgleiche": 17.0}


def sommerzeit_gilt(datum: date) -> bool:
    """Gilt an diesem Tag in Deutschland Sommerzeit (MESZ)? EU-Regel: vom
    letzten Sonntag im März bis zum Tag vor dem letzten Sonntag im Oktober.

    #230 (Chat 01, 29.11.2026): „20 Uhr MEZ (21 Uhr Sommerzeit)“ stimmt am
    21. Juni, am 21. März nicht — dort gilt noch keine Sommerzeit. Die Klammer
    wird deshalb aus dem Datum erzeugt, nicht fest geschrieben.
    """
    def letzter_sonntag(monat: int) -> date:
        d = date(datum.year, monat, 31)
        return d - timedelta(days=(d.weekday() + 1) % 7)
    return letzter_sonntag(3) <= datum < letzter_sonntag(10)


def uhrzeit_text(stunde: float, datum: date) -> str:
    """„20 Uhr MEZ (21 Uhr Sommerzeit)“ oder „17 Uhr MEZ“ — je nach Datum."""
    t = f"{stunde:g} Uhr MEZ"
    return t + (f" ({stunde + 1:g} Uhr Sommerzeit)" if sommerzeit_gilt(datum) else "")
ZEITZONE_STUNDEN = 1.0
AUGENHOEHE_M = 1.65
ABSTAND_M = 15.0          # wie weit der Standpunkt vor die Grenze tritt
VOGEL_HOEHE_M = 60.0


def bestand_darstellung(variante: dict, erzwinge: str | None = None) -> dict:
    """Ob der Bestand ins Bild gehoert — aus `bestand_umgang` der Variante.

    DR-0029 Nachtrag 19.10.2026, Ziff. 5: `--ohne-bestand` folgt aus dem
    Feld (Ersatzneubau ohne Bestand, sonst mit). Fehlt die Wahl, zeigt das
    Bild den Bestand: dieselbe strengere Lesart, mit der GRZ und GFZ
    gerechnet sind (#130). Die Uebersteuerung von Hand bleibt (`erzwinge`
    "ohne" oder "mit") und steht in der Kopfzeile.

    Ob der Bestand dann wirklich im Modell steht, haengt am Kontextmodell;
    das zaehlt der Aufrufer (`bestand_dargestellt` im Paket).
    """
    umgang = variante.get("bestand_umgang")
    if umgang is not None and umgang not in kennzahlen.BESTAND_UMGANG:
        raise SystemExit(f"bestand_umgang '{umgang}' ist nicht gefuehrt. "
                         f"Moeglich: {', '.join(kennzahlen.BESTAND_UMGANG)}.")
    aus_feld = umgang != "ersatzneubau"
    mit = aus_feld if erzwinge is None else (erzwinge == "mit")
    return {"umgang": umgang, "mit_bestand": mit,
            "uebersteuert": erzwinge is not None and mit != aus_feld}


def bestand_kopfzeile(d: dict, anzahl: int) -> str:
    """Ein Satz fuer Kopf und Beipackzettel: was gezeigt wird und warum."""
    fall = {"ergaenzung": "Ergaenzung", "aufstockung": "Aufstockung",
            "ersatzneubau": "Ersatzneubau"}.get(d["umgang"])
    grund = (f"die Variante ist {fall} (bestand_umgang)" if fall else
             "bestand_umgang ist nicht gewaehlt — gezeigt wird die strengere "
             "Lesart, mit der auch GRZ und GFZ gerechnet sind")
    if d["uebersteuert"]:
        grund = (f"VON HAND UEBERSTEUERT — {grund}, das Bild zeigt aber "
                 f"{'den Bestand' if d['mit_bestand'] else 'ihn nicht'}")
    if d["mit_bestand"] and anzahl:
        return f"Der Bestand ist dargestellt ({anzahl} Gebaeude): {grund}."
    if d["mit_bestand"]:
        return f"Kein Bestand im Modell (das Kontextmodell fuehrt keinen): {grund}."
    return f"Der Bestand auf dem Grundstueck ist NICHT dargestellt: {grund}."


# #155/#210 (Chat 01, 21. und 22.11.2026): nordwinkel_grad ist die
# Meridiankonvergenz γ am Bezugspunkt, kein neues Feld. Der Bedeutungstext
# beginnt mit dem Beispiel Köln; das Render-Skript (Chat 16) liest daraus die
# Zahl („Köln: <Zahl>“) und prüft das Vorzeichen, der Vertrag gegen die Formel.
NORDRICHTUNG = ("Köln: −1,59 heißt, Gitternord liegt 1,59° westlich von geografisch Nord. "
                "nordwinkel_grad ist die Meridiankonvergenz γ am Bezugspunkt (UTM 32): "
                "Azimut im Gitter = Azimut geografisch − γ; östlich von 9° Ost positiv, "
                "westlich negativ. Im Modell zeigt +y nach Gitternord (Z-up-Export); "
                "mit --yup zeigt Gitternord nach −z.")


def nordwinkel(kontext: dict) -> float:
    """γ am Bezugspunkt, aus den UTM-Koordinaten (sitecontext.ausrichtung, eine Stelle)."""
    bp = kontext["bezugspunkt"]
    if bp.get("utm32_e") is not None and bp.get("utm32_n") is not None:
        return round(AR.meridiankonvergenz(bp["utm32_e"], bp["utm32_n"]), 4)
    if bp.get("lat") is not None and bp.get("lon") is not None:
        import math
        return round(math.degrees(math.atan(math.tan(math.radians(bp["lon"] - AR.ZENTRALMERIDIAN_GRAD))
                                            * math.sin(math.radians(bp["lat"])))), 4)
    # Ohne Ort gibt es auch keinen Sonnenstand (sonne.json trägt dann „fehlt“,
    # der Vertrag prüft sie nicht, das Skript macht kein Bild).
    return 0.0


def sonne(kontext: dict, jahr: int | None = None) -> dict:
    """Standort, Zeitzone, Nordrichtung und die Sonnenstaende der Stichtage."""
    bp = kontext["bezugspunkt"]
    jahr = jahr or date.today().year
    if bp.get("lat") is None or bp.get("lon") is None:
        # Eine aeltere kontext.json fuehrt keine geographischen Koordinaten.
        # Dann gibt es hier keinen Sonnenstand — und kein genaeherter: wer
        # aus UTM-Metern eine Breite schaetzt, schreibt eine Zahl hin, die
        # niemand gegen etwas pruefen kann.
        return {"fehlt": ("Die kontext.json fuehrt keine geographischen "
                          "Koordinaten (lat/lon). Ohne sie gibt es keinen "
                          "Sonnenstand; geraten wird er nicht."),
                "nordwinkel_grad": nordwinkel(kontext),
                "nordrichtung": NORDRICHTUNG}
    tage = {}
    for name, (monat, tag) in besonnung.STICHTAGE.items():
        eintraege = []
        for stunde in STUNDEN + ((ABENDSTUNDE[name],) if name in ABENDSTUNDE else ()):
            # Das Jahr geht zweimal ein: in den Tag im Jahr (Schaltjahr) und
            # in die Sonnenbahn selbst. Bis zum 18.10.2026 stand es nur im
            # ersten Aufruf — die Bahn rechnete immer 2026, der Tag nicht.
            hoehe, azimut = besonnung.sonnenstand(
                bp["lat"], bp["lon"],
                besonnung._tag_im_jahr(jahr, monat, tag),
                stunde, ZEITZONE_STUNDEN, jahr)
            eintraege.append({"uhrzeit_mez": stunde,
                              "hoehe_grad": round(hoehe, 1),
                              "azimut_grad": round(azimut, 1),
                              "ueber_horizont": hoehe > 0})
        tage[name] = {"datum": f"{jahr}-{monat:02d}-{tag:02d}", "stunden": eintraege,
                      # #230: ob an diesem Tag Sommerzeit gilt — die Uhrzeiten
                      # bleiben MEZ, die Beschriftung braucht es (Bildkopf).
                      "sommerzeit": sommerzeit_gilt(date(jahr, monat, tag))}
    return {
        "breite_grad": bp["lat"], "laenge_grad": bp["lon"],
        "zeitzone_stunden": ZEITZONE_STUNDEN,
        "zeitangabe": "MEZ (UTC+1), ohne Sommerzeit",
        "nordwinkel_grad": nordwinkel(kontext),
        "nordrichtung": NORDRICHTUNG,
        "azimut_zaehlung": "0 Nord, 90 Ost, 180 Sued, 270 West",
        "quelle": ("sitecontext.besonnung — Deklination und Zeitgleichung "
                   "nach Meeus"),
        "genauigkeit": ("trifft die Aequinoktien und Sonnenwenden 2026 auf "
                        "unter 0,01 Grad; gerechnet ohne Lichtbrechung, wie "
                        "das Sun-Position-Add-on mit abgeschalteter "
                        "Refraktion"),
        "stichtage": tage,
    }


ARTNAME = {"strasse": "Von der Straße", "weg": "Vom Weg",
           "platz": "Vom Platz"}
ABSTAND_MAX_M = 25.0      # weiter weg als das ist kein Anliegerblick mehr
ABSTAND_MIN_M = 3.0


def gelaende_bei(kontext: dict, x: float, y: float) -> float | None:
    """Gelaendehoehe ueber dem Nullpunkt an dieser Stelle, aus dem DGM-Raster.

    Naechster Rasterpunkt, nicht interpoliert — bei einem Raster von fuenf
    Metern ist die Interpolation eine Genauigkeit, die die Daten nicht
    hergeben. Ohne Gelaende: None, und dann wird nichts behauptet.
    """
    # Dieselbe Regel wie kennzahlen.gelaende_hoehe — dort steht sie, hier
    # nicht noch einmal (bis zum 24.10.2026 zweimal, Leitlinie B11).
    if not ((kontext.get("gelaende") or {}).get("punkte")):
        return None
    return round(kennzahlen.gelaende_hoehe(kontext, [x, y])
                 - kontext["bezugspunkt"]["gelaende_m_nhn"], 2)


def _ziel(kontext: dict, variante: dict | None) -> tuple[float, float, float]:
    """Worauf die Kamera blickt: Mitte des ENTWURFS, halbe Bauhoehe.

    Beides stand hier falsch, und beides hat der Render-Chat im Bild
    gesehen, bevor es hier jemand gerechnet hat:

    * Gezielt wurde auf die Mitte des **Grundstuecks**. Liegt der Entwurf
      nicht mittig darauf — und das ist der Normalfall —, sitzt er neben
      der Bildmitte. An einem Pilotgrundstueck waren es mehrere Meter.
    * `hoch` startete bei 12,0 und nahm dann das Maximum. Gemeint war ein
      Rueckfall fuer den Fall ohne Baukoerper; gewirkt hat es als
      Untergrenze. Ein neun Meter hohes Haus bekam damit einen Blickpunkt
      auf sechs Metern statt auf viereinhalb — zwei Drittel der Hoehe.
    """
    koerper = (variante or {}).get("baukoerper") or []
    hoch = 0.0
    summe_x = summe_y = gewicht = 0.0
    null = (kontext.get("bezugspunkt") or {}).get("gelaende_m_nhn")
    mit_gelaende = null is not None and bool((kontext.get("gelaende") or {}).get("punkte"))
    for k in koerper:
        wand = float(k.get("geschosse") or 1) * float(k.get("geschosshoehe_m") or 3.0)
        # Halbe Hoehe UEBER DEM FUSSPUNKT des Koerpers, nicht ueber dem
        # Nullpunkt (#132): am Hang steht er auf seinem hoechsten Eckpunkt.
        # Ohne Gelaende oder Bezugspunkt: Fusspunkt 0, wie bisher.
        fuss = (kennzahlen.hoehenbezug(kontext, kennzahlen.grundriss_ring(k))["basis_m_nhn"] - null
                if mit_gelaende else 0.0)
        hoch = max(hoch, fuss * 2.0 + wand)
        # Nach Grundflaeche gewichtet: bei mehreren Koerpern zieht der
        # groessere die Kamera zu sich, nicht der zuletzt genannte.
        flaeche = float(k.get("breite") or 0.0) * float(k.get("tiefe") or 0.0) or 1.0
        mitte = k.get("mitte") or [0.0, 0.0]
        summe_x += float(mitte[0]) * flaeche
        summe_y += float(mitte[1]) * flaeche
        gewicht += flaeche
    if gewicht:
        return (round(summe_x / gewicht, 2), round(summe_y / gewicht, 2),
                round((hoch or 12.0) / 2.0, 2))
    ring = kontext["grundstueck"]["ring_lokal"]
    return (round(sum(p[0] for p in ring) / len(ring), 2),
            round(sum(p[1] for p in ring) / len(ring), 2), 6.0)


def kameras(kontext: dict, variante: dict | None = None) -> dict:
    """Standpunkte — und zwar dort, wo man wirklich stehen darf.

    Welche Grundstuecksseite an eine oeffentliche Verkehrsflaeche grenzt,
    steht seit der ALKIS-Nutzung im Kontextmodell (`grundstueck.seiten`).
    Daraus wird der Standpunkt: auf der Verkehrsflaeche, so weit von der
    Grenze entfernt, wie sie reicht — das ist der gegenueberliegende Rand,
    und von dort wird fotografiert.

    Fehlt die Nutzung, bleibt es bei vier Himmelsrichtungen mit dem
    Hinweis, dass sie geraten sind. Grenzt keine Seite an, steht das als
    Befund da und nicht als Fehler: ein Hinterliegergrundstueck gibt es
    wirklich, und seine Erschliessung kann ueber eine Baulast gesichert
    sein, die in diesen Daten nicht steht.
    """
    ring = kontext["grundstueck"]["ring_lokal"]
    zx, zy, zz = _ziel(kontext, variante)
    weit = max(max(abs(p[0] - zx), abs(p[1] - zy)) for p in ring)

    # Augenhoehe ueber dem GELAENDE, nicht ueber dem Nullpunkt des Modells.
    # Bis zum 18.10.2026 trug jeder Standpunkt z = 1,65 m ueber dem
    # Nullpunkt. An einem Pilotgrundstueck lag das Gelaende an der Zufahrt
    # gut einen Meter darueber — die Kamera sass damit knapp ueber dem Boden und sah aus
    # wie eine Hocke. Gesehen hat das der Render-Chat im Bild.
    def auf_gelaende(x, y, ueber):
        boden = gelaende_bei(kontext, x, y)
        return round((boden if boden is not None else 0.0) + ueber, 2), boden
    seiten = kontext["grundstueck"].get("seiten") or []
    anliegend = [s for s in seiten if s.get("art")]
    raus, herkunft = [], None

    if anliegend:
        herkunft = "abgeleitet"
        for s in anliegend:
            nx, ny = s["normale"]
            px, py = s["mitte_lokal"]
            tiefe = s.get("tiefe_m") or 0.0
            # Am gegenueberliegenden Rand, einen halben Meter davor.
            abstand = max(ABSTAND_MIN_M, min(tiefe - 0.5, ABSTAND_MAX_M))
            kx, ky = round(px + nx * abstand, 2), round(py + ny * abstand, 2)
            kz, boden = auf_gelaende(kx, ky, AUGENHOEHE_M)
            raus.append({
                "name": f"{ARTNAME[s['art']]} (Kante {s['kante']})",
                "position": [kx, ky, kz],
                "gelaende_m": boden,
                "blick_auf": [zx, zy, zz],
                "herkunft": "abgeleitet aus der tatsächlichen Nutzung (ALKIS)",
                "hinweis": (f"{s['nutzart']}, {tiefe:.1f} m tief, Standpunkt "
                            f"{abstand:.1f} m vor der Grenze; die Kante liegt "
                            f"zu {s['anteil'] * 100:.0f} % daran")})
        # Die Gegenseite — meist der Garten, und das zweite Bild.
        gegen = min(
            (s for s in seiten if not s.get("art")),
            key=lambda s: (s["normale"][0] * anliegend[0]["normale"][0]
                           + s["normale"][1] * anliegend[0]["normale"][1]),
            default=None)
        if gegen is not None:
            nx, ny = gegen["normale"]
            px, py = gegen["mitte_lokal"]
            kx, ky = round(px + nx * 12.0, 2), round(py + ny * 12.0, 2)
            kz, boden = auf_gelaende(kx, ky, AUGENHOEHE_M)
            raus.append({
                "name": f"Rückseite (Kante {gegen['kante']})",
                "position": [kx, ky, kz],
                "gelaende_m": boden,
                "blick_auf": [zx, zy, zz],
                "herkunft": "abgeleitet — der Zugangsseite gegenüber",
                "hinweis": ("Steht auf fremdem Grund. Für ein Bild ist das "
                            "gleichgültig, für einen Besuch nicht.")})
    else:
        herkunft = "platzhalter"
        for name, (dx, dy) in (("Süd", (0.0, -1.0)), ("Ost", (1.0, 0.0)),
                               ("Nord", (0.0, 1.0)), ("West", (-1.0, 0.0))):
            abstand = weit + ABSTAND_M
            kx, ky = round(zx + dx * abstand, 2), round(zy + dy * abstand, 2)
            kz, boden = auf_gelaende(kx, ky, AUGENHOEHE_M)
            raus.append({
                "name": f"Augenhöhe {name}",
                "position": [kx, ky, kz],
                "gelaende_m": boden,
                "blick_auf": [zx, zy, zz],
                "herkunft": "platzhalter — Himmelsrichtung, nicht Nutzung",
                "hinweis": f"{abstand:.0f} m vom Schwerpunkt nach {name}"})

    vx, vy = round(zx - weit * 1.4, 2), round(zy - weit * 1.4, 2)
    vz, vboden = auf_gelaende(vx, vy, VOGEL_HOEHE_M)
    raus.append({
        "name": "Vogelperspektive Südwest",
        "position": [vx, vy, vz],
        "gelaende_m": vboden,
        "blick_auf": [zx, zy, zz],
        "herkunft": "gesetzt",
        "hinweis": "rund 45 Grad von oben"})

    if not seiten:
        befund = ("Die tatsächliche Nutzung (ALKIS) wurde nicht gelesen. "
                  "Welche Seite an einer Verkehrsfläche liegt, ist damit "
                  "unbeantwortet — nicht mit Nein beantwortet. Die "
                  "Standpunkte sind Himmelsrichtungen.")
    elif not anliegend:
        befund = (f"Keine der {len(seiten)} Grundstücksseiten grenzt "
                  "unmittelbar an eine öffentliche Verkehrsfläche. Das ist "
                  "ein Befund und kein Fehler: die Erschließung kann über "
                  "eine Baulast oder eine Grunddienstbarkeit gesichert sein, "
                  "und die steht nicht in diesen Daten. Die Standpunkte sind "
                  "deshalb Himmelsrichtungen.")
    else:
        arten = ", ".join(sorted({f"{s['nutzart']} ({s['laenge_m']:.2f} m)"
                                  for s in anliegend}))
        befund = (f"{len(anliegend)} von {len(seiten)} Grundstücksseiten "
                  f"grenzen an eine öffentliche Verkehrsfläche: {arten}.")

    return {"einheit": "Meter, lokale Koordinaten des Modells",
            "achsen": "x Osten, y Norden, z oben (Z-up-Export)",
            "hoehe_bezug": ("z ist die Hoehe ueber dem Nullpunkt des Modells. "
                            "Die Standpunkte liegen "
                            f"{AUGENHOEHE_M:.2f} m beziehungsweise "
                            f"{VOGEL_HOEHE_M:.0f} m ueber dem GELAENDE an "
                            "ihrer Stelle; `gelaende_m` nennt dessen Hoehe. "
                            "Ohne Gelaendedaten steht dort null, und dann ist "
                            "z die Hoehe ueber dem Nullpunkt."),
            "herkunft": herkunft,
            "befund": befund,
            "standpunkte": raus}


def _zahl(wert, einheit: str = "") -> str:
    if wert is None:
        return "nicht gesetzt"
    if isinstance(wert, float):
        return f"{wert:g}{einheit}"
    return f"{wert}{einheit}"


def _nutzart_zeilen(arten: list[str]) -> list[str]:
    """Je Nutzungsart die Materialzeile — aus `obj.BODEN_JE_NUTZART` gelesen.

    Nicht abgeschrieben: Eine zweite Liste im Beipackzettel waere genau die
    Art Doppelung, die hier schon dreimal auseinandergelaufen ist. Steht
    eine Art nicht in der Zuordnung, sagt die Zeile das, statt ein Material
    zu erfinden.
    """
    zeilen = []
    for art in arten:
        material = OBJ.BODEN_JE_NUTZART.get(art)
        if material:
            zeilen.append(f"* {art} → `{material}`")
        else:
            zeilen.append(f"* {art} → `gelaende` (keine eigene Einfärbung)")
    return zeilen


def beipackzettel(kontext: dict, variante: dict, regelwerk: dict | None,
                  sonnendaten: dict, kameradaten: dict, kopf: list[str],
                  zahlen: dict | None = None) -> str:
    """Ein Blatt, das neben dem Modell liegt — lesbar, nicht maschinell."""
    g = kontext["grundstueck"]
    z = ["# Renderpaket · " + str(variante.get("name") or "Variante"),
         "",
         "Alles, was ausser der Geometrie in ein Rendering eingeht. Keine",
         "Zahl darin ist neu gerechnet: sie stehen schon im Werkzeug, nur",
         "bisher nirgends zusammen.",
         "",
         "## Woher das Modell kommt", ""]
    z += [f"* {zeile}" for zeile in kopf]
    # #128: Hat ein Entscheid das gespeicherte Kontextmodell seither
    # ueberholt, steht das hier — bevor jemand eine Zahl daraus abliest.
    z += [f"* **{satz}**" for satz in entscheide.saetze("kontext", kontext)]

    z += ["", "## Baukörper", "",
          "| Körper | Breite | Tiefe | Geschosse | Geschosshöhe | Dach |",
          "|---|---|---|---|---|---|"]
    for k in variante.get("baukoerper", []):
        d = k.get("dach") or {}
        dachtext = (f"{d.get('form')} {_zahl(d.get('neigung_grad'), ' Grad')}"
                    if d.get("form") and d.get("form") != "flach" else "flach")
        z.append(f"| {k.get('id')} | {_zahl(k.get('breite'), ' m')} | "
                 f"{_zahl(k.get('tiefe'), ' m')} | {_zahl(k.get('geschosse'))} | "
                 f"{_zahl(k.get('geschosshoehe_m'), ' m')} | {dachtext} |")
    z += ["", "Die Geschosse stecken **nicht** in der OBJ-Datei: sie ist ein",
          "Massenmodell. Wer Geschossbänder im Bild braucht, zieht sie aus",
          "dieser Tabelle."]

    # Wohin die Fassaden schauen (Wunsch des Gründers 06.11.2026). Gezählt
    # vom geografischen Nord; das Modell liegt in Gitternord (UTM 32).
    #
    # #219 (Chat 16, Chat 01 28.11.2026 E8 Nr. 1): Am erfundenen Ort stand hier
    # nur „Gitternord gleich geografisch Nord gesetzt“ — sonne.json desselben
    # Pakets trägt aber γ an den Koordinaten (der Vertrag verlangt es, das
    # Skript dreht die Sonne damit). Ein Pflichttext gegen sein eigenes Paket.
    # Die Blickrichtungen bleiben wie in Kennzahlen und 3D-Seite (Block 82);
    # der Satz wird aus beiden Werten erzeugt und sagt den Unterschied.
    nord = dict(AR.fuer_kontext(kontext))
    gamma = nordwinkel(kontext)
    if abs(round(gamma, 2) - nord["konvergenz_grad"]) >= 0.005:
        nord["text"] += (f" sonne.json trägt dagegen nordwinkel_grad {gamma:g}, also γ an diesen "
                         f"Koordinaten: Gitternord {abs(gamma):.2f}° "
                         f"{'östlich' if gamma >= 0 else 'westlich'} des geografischen Nords; damit "
                         f"dreht das Add-on die Sonne. Gegen die Sonne im Bild liegen die "
                         f"Blickrichtungen unten deshalb um {abs(gamma):.2f}° verdreht.")
    z += ["", "## Ausrichtung der Fassaden", "",
          f"{nord['text']} Kante a-b heißt: von Ecke a zu Ecke b des Grundrisses, "
          "gegen den Uhrzeigersinn gezählt.", "",
          "| Körper | Kante | Länge | Blickrichtung |", "|---|---|---|---|"]
    for k in variante.get("baukoerper", []):
        for f in AR.fassaden(kennzahlen.grundriss_ring(k), nord["konvergenz_grad"]):
            z.append(f"| {k.get('id')} | {f['kante']} | {_zahl(f['laenge_m'], ' m')} | "
                     f"{_zahl(f['azimut_grad'], ' Grad')} ({f['himmelsrichtung']}) |")

    if regelwerk:
        z += ["", "## Rechtsrahmen", "",
              "Er bestimmt die Geometrie, nicht das Bild — er steht hier, damit",
              "niemand beim Modellieren darüber hinausläuft.", "",
              "| Größe | Wert |", "|---|---|"]
        # GRZ II: die Grenze nach § 19 Abs. 4 Satz 2 BauNVO, nicht die Angabe
        # grz_ii_max. Bis zum 24.10.2026 stand hier 0,8 mit dem Vorbehalt
        # "nur die obere Kappung" — auch noch, nachdem kennzahlen.py und die
        # Vorschau die Grenze rechneten (#124). Gebaut, aber nicht
        # angeschlossen. Dieselbe Funktion wie ueberall: recht.grz_ii_grenze.
        grenze = regelwerk.get("grz_ii_grenze") or recht.grz_ii_grenze(
            regelwerk.get("grz_max"), regelwerk.get("grz_ii_max"),
            (regelwerk.get("herkunft") or {}).get("grz_ii_max"))
        for feld, titel in (("rechtsfall", "Rechtsfall"),
                            ("art_der_nutzung", "Art der Nutzung"),
                            ("grz_max", "GRZ"), ("grz_ii", "GRZ II"),
                            ("gfz_max", "GFZ"),
                            ("vollgeschosse_max", "Vollgeschosse"),
                            ("gh_max_m", "Gebäudehöhe"),
                            ("abstandsflaeche_faktor", "Abstandsfläche"),
                            ("abstandsflaeche_min_m", "Mindestabstand")):
            if feld == "grz_ii":
                z.append(f"| {titel} | {_zahl(grenze['wert'])} — {grenze['herleitung']} |")
            elif regelwerk.get(feld) is not None:
                z.append(f"| {titel} | {_zahl(regelwerk[feld])} |")

    s = sonnendaten
    if s.get("fehlt"):
        z += ["", "## Sonne", "",
              s["fehlt"], "",
              f"Nordrichtung im Modell: {s['nordrichtung']} — "
              f"Nordwinkel im Add-on {s['nordwinkel_grad']:g}."]

        return _rest(z, kameradaten, kontext, zahlen)
    z += ["", "## Sonne", "",
          f"* Breite {s['breite_grad']:.6f}, Länge {s['laenge_grad']:.6f}",
          f"* Zeitzone: {s['zeitangabe']}",
          f"* Nordrichtung im Modell: {s['nordrichtung']} — "
          f"Nordwinkel im Add-on {s['nordwinkel_grad']:g}",
          f"* Azimut gezählt: {s['azimut_zaehlung']}",
          f"* Genauigkeit: {s['genauigkeit']}",
          "",
          "| Stichtag | Uhrzeit (MEZ) | Höhe | Azimut |", "|---|---|---|---|"]
    for name, tag in s["stichtage"].items():
        for e in tag["stunden"]:
            if not e["ueber_horizont"]:
                continue
            z.append(f"| {name} ({tag['datum']}) | "
                     f"{uhrzeit_text(e['uhrzeit_mez'], date.fromisoformat(tag['datum']))} | "
                     f"{e['hoehe_grad']:g}° | {e['azimut_grad']:g}° |")
    z += ["", "Stellt das Add-on einen anderen Wert ein als die Tabelle,",
          "stimmt eines von beiden nicht — nachsehen, nicht weiterrendern."]

    # Die Feldnamen kommen aus `besonnung.dauer()` und sind NICHT geraten:
    # beim ersten Wurf standen hier `stunden` und `stunden_frei`, die es nie
    # gab. Die Ueberschrift erschien, die Liste darunter blieb leer, und im
    # Prueflauf fiel es nicht auf, weil die Testvorlage gar keine Besonnung
    # fuehrte. Deshalb steht die Ueberschrift jetzt erst, wenn Zeilen da
    # sind — eine Ueberschrift ohne Inhalt ist schlimmer als keine.
    def _sonnenzeilen(tage: dict, sp: dict | None = None) -> list[str]:
        raus = []
        for name, e in (tage or {}).items():
            if isinstance(e, dict) and e.get("besonnungsdauer_h") is not None:
                # #206 (c): die Spanne bei 1 m Versatz an jeder Zeile (Chat 01, 28.11.2026)
                sp_satz = besonnung.spanne_satz(sp, name)
                raus.append(
                    f"* **{name}** ({e.get('datum')}): "
                    f"{e['besonnungsdauer_h']:.1f} h von "
                    f"{e.get('astronomisch_moeglich_h', 0):.1f} h astronomisch "
                    f"möglich"
                    + (f", erste Sonne {e['erste_sonne_ortszeit_h']:.2f} h"
                       if e.get("erste_sonne_ortszeit_h") is not None else "")
                    + (f"; {sp_satz}" if sp_satz else ""))
        return raus

    # #130 Stufe 3: beide Fassungen frisch auf dem gespeicherten Profil, und
    # die der Variante zuerst — Ersatzneubau ohne Bestand, sonst (und ohne
    # Wahl, die strengere Lesart) mit. Kein Profil im Modell: die
    # gespeicherten Werte, und der Satz darunter sagt, dass sie nicht neu
    # gerechnet sind (sie koennen aus einer aelteren Rechenfassung stammen).
    frisch = besonnung.neu_gerechnet(kontext)
    umgang = bestand_darstellung(variante)["umgang"] if variante else None
    anhang: list[str] = []
    # #206: Ist der Messpunkt umstellt, steht oben der Satz statt der
    # Stundenzahl; die Zahlen folgen nur als Fußnote, damit sie nicht als
    # Aussage gelesen werden.
    def _zeilen(fall_: str) -> list[str]:
        grund = ((frisch or {}).get("umstellt") or {}).get(fall_)
        if not grund:
            # #206 (c): die Spanne ersetzt den Abstandssatz (Chat 01, 28.11.2026);
            # nah_satz bleibt in besonnung für Block 171.
            return _sonnenzeilen(frisch[fall_], ((frisch or {}).get("spanne") or {}).get(fall_))
        return ([f"* **{besonnung.UMSTELLT_SATZ}** Grund: {grund}."]
                + ["", "  Fußnote, nur zur Nachvollziehbarkeit — keine Aussage über das Vorhaben:", ""]
                + ["  " + z_ for z_ in _sonnenzeilen(frisch[fall_])])

    if frisch:
        mit_gilt = frisch["mit"] is not None and umgang != "ersatzneubau"
        sonnenzeilen = _zeilen("mit" if mit_gilt else "ohne")
        fall = {"ergaenzung": "Ergänzung", "aufstockung": "Aufstockung",
                "ersatzneubau": "Ersatzneubau"}.get(umgang, "bestand_umgang nicht gewählt")
        if mit_gilt:
            kopfsatz = (f"Mit dem Bestand auf dem Flurstück — so gilt es für diese "
                        f"Variante ({fall}); {frisch['hinweis']}.")
            anhang = (["", "Ohne den Bestand (Ersatzneubau) wären es:", ""]
                      + _zeilen("ohne"))
        elif frisch["mit"] is not None:
            kopfsatz = "Ohne den Bestand — die Variante ist ein Ersatzneubau."
            anhang = (["", "Bliebe der Bestand stehen, wären es:", ""]
                      + _zeilen("mit"))
        else:
            kopfsatz = ""
        # #209: ein grob abgetastetes Profil (vor dem 22.11.2026) wurde neu gerechnet.
        if frisch.get("profil_neu_abgetastet"):
            kopfsatz = (kopfsatz + " " if kopfsatz else "") + (
                "Das gespeicherte Horizontprofil war grob abgetastet (vor dem 22.11.2026) "
                "und ist hier aus denselben Daten neu gerechnet.")
    else:
        sonnenzeilen = _sonnenzeilen(kontext.get("besonnung"))
        kopfsatz = ("Aus dem gespeicherten Kontextmodell, nicht neu gerechnet — es "
                    "führt kein Horizontprofil; die Werte können aus einer älteren "
                    "Rechenfassung stammen.")
    if sonnenzeilen:
        z += ["", "### Wie lange die Sonne wirklich scheint", "",
              ("Über dem Horizontprofil der ERFUNDENEN Nachbarschaft, nicht"
               if erfunden(kontext) else
               "Über dem gemessenen Horizontprofil der Nachbarschaft, nicht"),
              "über dem freien Horizont. Ortszeit der Zeitzone, ohne",
              "Sommerzeit:", ""]
        if kopfsatz:
            z += [f"*{kopfsatz}*", ""]
        z += sonnenzeilen + anhang
        # Ob ueberhaupt Bestand steht, ist unbekannt: dann bleibt der Vermerk.
        if not (frisch and frisch["mit"] is not None):
            vb = besonnung.vermerk_bestand(kontext.get("bestand"))
            if vb:
                z += ["", f"*{vb}*"]


    return _rest(z, kameradaten, kontext, zahlen)


def _rest(z: list[str], kameradaten: dict, kontext: dict,
          zahlen: dict | None = None) -> str:
    z += ["", "## Kamerastandpunkte", "",
          kameradaten["befund"], "",
          f"{kameradaten['einheit']} · {kameradaten['achsen']}", "",
          "| Standpunkt | Position | Blick auf | Herkunft |", "|---|---|---|---|"]
    for p in kameradaten["standpunkte"]:
        z.append(f"| {p['name']} | {p['position']} | {p['blick_auf']} | "
                 f"{p['herkunft']} |")
    z += [""]
    for p in kameradaten["standpunkte"]:
        z.append(f"* **{p['name']}** — {p['hinweis']}")

    arten = sorted({f.get("nutzart") for f in (kontext.get("nutzung") or [])
                    if f.get("nutzart")})
    if arten:
        z += ["", "## Boden ringsum", "",
              "Das Gelände ist nach der tatsächlichen Nutzung (ALKIS)",
              "eingefärbt — Straßen, Wege, Gewässer, Gehölz, bebaute und",
              "begrünte Flächen liegen als eigene Materialgruppen da.",
              "",
              "**Die Auflösung ist das Geländeraster.** Jede Masche bekommt",
              "die Nutzung unter ihrer Mitte; eine Straße von sechs Metern",
              "liegt im Fünfmeterraster als ein bis zwei Reihen Kacheln da,",
              "mit Treppenstufen am Rand. Wer es feiner braucht, baut den",
              "Kontext mit kleinerem `--gelaende-raster`.",
              "",
              "Vorkommende Nutzungsarten und ihr Material:",
              ""] + _nutzart_zeilen(arten) + [
              "",
              "Was ALKIS nicht einordnet, bleibt `gelaende` und wird nicht",
              "geraten.",
              "",
              "**Keine Einzelbäume.** ALKIS führt Gehölz als Fläche, nicht",
              "als Baum. Ein Baum im Bild, der nicht auf dem Grundstück",
              "steht, ist eine Erfindung — und in einer Machbarkeitsstudie",
              "eine, die niemand als solche erkennt."]

    z += ["", "## Material", "",
          "Die MTL-Datei setzt den Massenmodell-Look: Entwurf hell, Bestand",
          "warm, Nachbarschaft grau, Gelände gedämpft.",
          "",
          "Die Datei führt je Gruppe ein eigenes **Objekt** (`o`), darin die",
          "Materialien. In Blender lässt sich damit zum Beispiel der Bestand",
          "mit einem Klick ausblenden; feiner als ein Objekt trennt nur das",
          "Material.",]
    if zahlen:
        z += ["",
              "Objekte in dieser Datei: "
              + ", ".join(f"`{g}`" for g in zahlen.get("gruppen", []))
              + ".",
              "",
              "Materialien in dieser Datei: "
              + ", ".join(f"`{m}`" for m in zahlen.get("materialien", []))
              + ".",
              "",
              "Aufgezählt wird, was wirklich drinsteht — bei flachem Dach",
              "gibt es kein Dachmaterial, und eine Liste, die es trotzdem",
              "nennt, schickt jemanden suchen."]
    z += ["", "## Das Skript im Paket", "",
          "`firn_render_setup.py` liegt mit im Archiv. Es setzt in Blender",
          "die Sonne (Erweiterung **Sun Position**, Refraktion aus) und legt",
          "die drei Kameras an, dann prüft es die 16 Sonnenstände dieses",
          "Pakets gegen Blender und schreibt einen Bericht ins Textfenster.",
          "",
          "So geht es: Archiv entpacken · `modell.obj` importieren",
          "(Datei, Importieren, Wavefront, Hochachse **Z**) · in Blender den",
          "Reiter *Scripting* öffnen, das Skript aus dem Paketordner laden,",
          "Stichtag und Uhrzeit oben eintragen, ausführen.",
          "",
          "**Der Bericht beginnt mit OK oder ABWEICHUNG.** Steht dort",
          "ABWEICHUNG, nicht weiterrendern — dann stimmt etwas zwischen",
          "Paket und Blender nicht, und ein Bild aus einer falschen Sonne",
          "sieht genauso gut aus wie eines aus der richtigen.",
          "",
          "Das Skript liegt bewusst **im Paket** und nicht nur im",
          "Repository: Es hängt an den Feldnamen dieser `sonne.json` und",
          "`kameras.json`. Reist es mit, kann es nicht zu einem anderen",
          "Paket gehören als dem, das daneben liegt."]
    z += [
          "",
          "## Was hier nicht drin ist", "",
          "* **Keine Bauteile.** Das ist ein Massenmodell, kein IFC. Wände,",
          "  Fenster und Schichten entstehen erst mit dem Materialpass.",
          "* **Kein Nachweis.** Gelände aus dem DGM1-Raster, Gebäude aus",
          "  LoD2 — Modell, nicht Aufmaß.",
          "* **Keine Geschossdecken**, siehe oben.",
          ""]
    return "\n".join(z) + "\n"
