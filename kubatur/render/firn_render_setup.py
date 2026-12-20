# -*- coding: utf-8 -*-
"""
Firn · Render-Setup für Blender 5.x

Liest aus dem entpackten Renderpaket
  sonne.json    -> setzt Sun Position (Ort, Zeitzone, Nordwinkel, Stichtag, Uhrzeit)
                   und prüft Azimut/Höhe gegen die Tabelle des Werkzeugs
  kameras.json  -> legt je Standpunkt eine Kamera an (Herkunft steht im Namen)

Benutzung:
  1. Diese Datei in den entpackten Paketordner legen (neben sonne.json).
  2. In Blender: Reiter "Scripting" -> Text-Editor -> "Öffnen" -> diese Datei wählen.
  3. Oben die Einstellungen anpassen (Stichtag, Uhrzeit), dann auf das Dreieck klicken.
  4. Das Ergebnis erscheint als Bericht im Textfenster.

STATUS: Rechen- und Prüflogik ausserhalb von Blender getestet; Sonnenprüfung und
Kamera-Anlage liefen in Blender 5.2 LTS (Bericht vom Nutzer, 18.10.2026). Die
Lageprüfung über Materialien lief in Blender (Bericht A-3). Version 4: Augenhöhen-Kameras werden nur
auf das Gelände gesetzt, wenn das Paket das nicht selbst tut (hoehe_bezug / gelaende_m);
noch nicht in Blender gelaufen.

Fassung 5 (Chat 16, 22.11.2026): gibt auf Wunsch ein Bild aus (AUSGEBEN), mit
eingebranntem Vermerk und Hinweiszeile aus paket.json (#147, #150, #207),
Abbruch, wenn ein Feld fehlt, gemessenem Kontrast und Render-Protokoll (#136).
Die Meridiankonvergenz (#155) ist vorbereitet und abgeschaltet, bis das Paket
sie liefert. Vorzeichen gemessen am 22.11.2026 (Sun Position 4.4.0, Blender
5.2.2): north_offset +x dreht den Azimut im Modell um +x, das Gitter braucht −γ.
Fassung 5 lief am 22.11.2026 in Blender 5.2.2 an einer Testkopie des
Musterweg-Pakets (EEVEE): Vermerk eingebrannt, Kontrast 12:1 gemessen. Der
Konvergenz-Teil ist noch nicht an einem Paket mit γ gelaufen.
"""
import json
import math
import os

import bpy
from mathutils import Vector

# ----------------------------------------------------------------------------
# Einstellungen
# ----------------------------------------------------------------------------
PAKET_ORDNER = ""                    # leer = Ordner dieser Skriptdatei
STICHTAG = "tagundnachtgleiche"      # 17_januar | tagundnachtgleiche | 21_juni | 21_dezember
UHRZEIT = 12.0                       # MEZ: 9.0 | 12.0 | 15.0 | 18.0
ALLE_PRUEFEN = True                  # True: alle 16 Stichtag/Uhrzeit-Kombinationen prüfen
TOLERANZ_GRAD = 0.3                  # erlaubte Abweichung der Lichtrichtung in Grad
                                     # (Chat 08 erwartet nach der Meeus-Formel unter 0,1 Grad)
REFRAKTION_AUS = True                # Sun Position ohne Lichtbrechung der Atmosphäre rechnen
                                     # (das Werkzeug rechnet vermutlich geometrisch; so wird
                                     #  Gleiches mit Gleichem verglichen)

SONNE_NAME = "Sonne (Firn)"
SAMMLUNG_NAME = "Firn Render"
BERICHT_NAME = "Firn-Render-Bericht"
BRENNWEITE_MM = 28.0
HOEHE_AUF_GELAENDE = True            # Augenhöhen-Standpunkte auf das Gelände setzen (s. u.)
AUGENHOEHE_BIS_M = 3.0               # z-Werte bis hierhin gelten als Augenhöhe über Gelände

# Fassung 5 · Bildausgabe
AUSGEBEN = False                     # True: Bild rendern, nur wenn alle Bedingungen erfüllt sind
BILD_ORDNER = ""                     # leer = Paketordner
BILD_NAME = "bild"                   # wird zu BEISPIEL_bild.png bzw. WERKSTATT_bild.png
# Fassung 6 · Kamera und Himmel (Chat 16, 28.11.2026)
KAMERA = ""                          # leer = erster Standpunkt aus kameras.json; sonst Name einer
                                     # gesetzten Kamera, die eine Eigenschaft 'herkunft' tragen muss.
                                     # 'herkunft' ist ein Marker (nicht leer), kein Beleg: geprüft wird
                                     # nur, dass jemand die Setzung benannt hat.
HIMMEL_MIT_SONNE = True              # Himmeltextur (Nishita) der Welt folgt der Firn-Sonne
HIMMEL_TOLERANZ_GRAD = 2.0           # größte erlaubte Abweichung Himmelssonne/Firn-Sonne, sonst kein Bild
                                     # gemessen 28.11.2026 (Blender 5.2.2, Sun Position 4.4.0): Himmel
                                     # 6 Fälle < 0,1°, Schatten der Lampe 3 Fälle < 0,3° (Blatt Fassung 6)
HIMMEL_PARAMETER = ("sun_intensity", "sun_size", "altitude", "air_density",
                    "aerosol_density", "ozone_density")   # abweichend von der Vorgabe = Farbstimmung
SICHT_RASTER_M = 1.0                 # Messpunktabstand für die Sichtbarkeit aus der Bildkamera
HIMMEL_MIN_HOEHE_GRAD = 2.0          # darunter schneidet der Horizont die Sonnenscheibe an: nicht messbar, kein Bild (#223)
SICHT_SCHICHT_M = 0.3                # Treffer so nah vor der Wand zählen als Fassadenschicht, nicht als Verdeckung
# Fassung 5 · Meridiankonvergenz (#155, entschieden 21.11.2026)
KONVERGENZ_AKTIV = True              # seit #210 (stack-suite d10fa35): Paket liefert γ
SUNPOS_GEMESSEN = "4.4.0"            # Fassung von Sun Position, an der das Vorzeichen gemessen ist
NORDWINKEL_VORZEICHEN = -1           # gemessen 22.11.2026, Sun Position 4.4.0, Blender 5.2.2: north_offset +x dreht den Azimut im Modell um +x; Gitter braucht −γ
FALSCHES_VORZEICHEN_PROBE = False    # True: Vorzeichen vertauschen; Prüfung muss ABWEICHUNG melden

# Fassung 6.1 · Einstellungen von außen (Auflage Chat 01 vom 28.11.2026, § 1 Nr. 1)
# Wer das Skript aus einem anderen Programm startet (z. B. über BlenderMCP), übergibt
# Einstellungen als globalen Namen FIRN_EINSTELLUNGEN = {"AUSGEBEN": True, ...}, statt den
# Text zu ändern. Dann ist der laufende Text gleich der Datei, und ihr SHA-256 im Protokoll
# belegt den Stand. Unbekannte Namen brechen ab (kein stilles Übergehen).
_VON_AUSSEN = dict(globals().get("FIRN_EINSTELLUNGEN") or {})
for _k, _v in _VON_AUSSEN.items():
    if not (_k.isupper() and _k in globals()):
        raise ValueError("FIRN_EINSTELLUNGEN: unbekannte Einstellung %r" % (_k,))
    globals()[_k] = _v

# Fassung 6.3 · Asset-Register und Urhebernennung (#218). Nach dem Block oben: von außen
# nicht änderbar. Erlaubte Lizenzen: (Kurzname, Namensnennung Pflicht).
LIZENZEN = {"CC0-1.0": ("CC0 1.0", False), "CC-BY-4.0": ("CC BY 4.0", True)}
ASSET_PFLICHTFELDER = ("id", "titel", "urheber", "lizenz", "url", "dateien")
# Namen, die Importe tragen (Sketchfab/glTF/FBX, LOD-Modelle). Solche Objekte brauchen einen
# Registereintrag, auch wenn sie keine Bilddatei haben.
IMPORT_NAMENSMUSTER = ("Sketchfab_model*", "RootNode*", "*.fbx", "*.glb", "*.gltf", "Object_*", "*_LOD?")


# ----------------------------------------------------------------------------
# Reine Rechenhilfen (ohne Blender testbar)
# ----------------------------------------------------------------------------
def richtung_zur_sonne(azimut_grad, hoehe_grad):
    """Einheitsvektor zur Sonne. x Osten, y Norden, z oben. Azimut: 0 Nord, 90 Ost."""
    az = math.radians(azimut_grad)
    h = math.radians(hoehe_grad)
    return (math.cos(h) * math.sin(az), math.cos(h) * math.cos(az), math.sin(h))


def winkel_zwischen(a, b):
    """Winkel in Grad zwischen zwei Vektoren."""
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    c = max(-1.0, min(1.0, dot / (na * nb)))
    return math.degrees(math.acos(c))


def azimut_differenz(a, b):
    """Kleinste Differenz zweier Azimute in Grad (mit Umlauf bei 360)."""
    return abs((a - b + 180.0) % 360.0 - 180.0)


def kurz(text, max_bytes=60):
    """Blender-Namen sind auf 63 Byte begrenzt."""
    while len(text.encode("utf-8")) > max_bytes:
        text = text[:-1]
    return text


def herkunft_kurz(herkunft):
    teile = str(herkunft).replace("—", " ").replace(",", " ").split()
    return teile[0] if teile else "unbekannt"


def datum_zerlegen(datum):
    jahr, monat, tag = (int(x) for x in datum.split("-"))
    return jahr, monat, tag


# ----------------------------------------------------------------------------
# Paket finden und lesen
# ----------------------------------------------------------------------------
def paket_ordner():
    kandidaten = []
    if PAKET_ORDNER:
        kandidaten.append(os.path.expanduser(PAKET_ORDNER))
    try:
        kandidaten.append(os.path.dirname(os.path.abspath(__file__)))
    except NameError:
        pass
    for t in bpy.data.texts:
        if t.filepath:
            kandidaten.append(os.path.dirname(bpy.path.abspath(t.filepath)))
    for k in kandidaten:
        if os.path.isfile(os.path.join(k, "sonne.json")):
            return k
    raise FileNotFoundError(
        "sonne.json nicht gefunden. Skript in den Paketordner legen und dort "
        "über den Text-Editor öffnen, oder PAKET_ORDNER oben eintragen."
    )


def json_lesen(ordner, name, pflicht=True):
    pfad = os.path.join(ordner, name)
    if not os.path.isfile(pfad):
        if pflicht:
            raise FileNotFoundError(pfad)
        return None
    with open(pfad, encoding="utf-8") as f:
        return json.load(f)


# ----------------------------------------------------------------------------
# Szene
# ----------------------------------------------------------------------------
def sammlung_holen(szene):
    s = bpy.data.collections.get(SAMMLUNG_NAME)
    if s is None:
        s = bpy.data.collections.new(SAMMLUNG_NAME)
    if s.name not in szene.collection.children:
        szene.collection.children.link(s)
    return s


def sonnenobjekt_holen(sammlung):
    obj = bpy.data.objects.get(SONNE_NAME)
    if obj is None or obj.type != "LIGHT" or obj.data.type != "SUN":
        licht = bpy.data.lights.new(SONNE_NAME, "SUN")
        obj = bpy.data.objects.new(SONNE_NAME, licht)
    if obj.name not in sammlung.objects:
        sammlung.objects.link(obj)
    obj.data.energy = 3.0
    obj.data.angle = math.radians(0.53)  # scheinbare Grösse der Sonne
    return obj


def setze(sp, name, wert, fehler):
    try:
        setattr(sp, name, wert)
    except Exception as e:  # Feldname oder Wert passt nicht zur Add-on-Version
        fehler.append("Sun Position, Feld '%s': %s" % (name, e))


def standort_setzen(sp, sonne, obj, fehler):
    setze(sp, "usage_mode", "NORMAL", fehler)
    setze(sp, "sun_object", obj, fehler)
    setze(sp, "use_day_of_year", False, fehler)
    setze(sp, "latitude", float(sonne["breite_grad"]), fehler)
    setze(sp, "longitude", float(sonne["laenge_grad"]), fehler)
    nw = nordwinkel_fuer_addon(sonne)
    if KONVERGENZ_AKTIV and FALSCHES_VORZEICHEN_PROBE:
        nw = -nw
    setze(sp, "north_offset", math.radians(nw), fehler)
    setze(sp, "UTC_zone", float(sonne["zeitzone_stunden"]), fehler)
    setze(sp, "use_daylight_savings", False, fehler)


def refraktion_setzen(sp, hinweise):
    """Optional: Fehlschlag ist kein Fehler, sondern nur ein Hinweis im Bericht."""
    if not REFRAKTION_AUS:
        hinweise.append("Refraktion: unverändert (Standard von Sun Position: an)")
        return
    try:
        sp.use_refraction = False
        hinweise.append("Refraktion: aus (Vergleich mit rein geometrischer Rechnung)")
    except Exception as e:
        hinweise.append("Refraktion konnte nicht abgeschaltet werden (%s). Sun Position "
                        "rechnet mit Lichtbrechung, kleine Abweichungen bei niedriger Sonne "
                        "sind dann erwartbar." % e)


def zeit_setzen(sp, datum, uhrzeit, fehler):
    jahr, monat, tag = datum_zerlegen(datum)
    setze(sp, "year", jahr, fehler)
    setze(sp, "month", monat, fehler)
    setze(sp, "day", tag, fehler)
    setze(sp, "time", float(uhrzeit), fehler)
    bpy.context.view_layer.update()


def addon_werte_lesen(sp):
    """Elevation/Azimut der Sun-Position-Anzeige in Grad (Einheit wird erkannt)."""
    el = getattr(sp, "sun_elevation", None)
    az = getattr(sp, "sun_azimuth", None)
    if el is None or az is None:
        return None, None
    if az > 2 * math.pi + 0.01:      # schon in Grad
        return el, az
    return math.degrees(el), math.degrees(az)


def lichtrichtung_zur_sonne(obj):
    """Tatsächliche Richtung zur Sonne: lokale +Z-Achse der Sonnenlampe in Weltkoordinaten."""
    v = obj.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))
    return (v.x, v.y, v.z)


# ----------------------------------------------------------------------------
# Gelände
# ----------------------------------------------------------------------------
def dreieck_hoehe(a, b, c, x, y):
    """Höhe z am Punkt x/y in der Dreiecksfläche a-b-c, sonst None."""
    d = (b.x - a.x) * (c.y - a.y) - (c.x - a.x) * (b.y - a.y)
    if abs(d) < 1e-12:
        return None
    u = ((x - a.x) * (c.y - a.y) - (c.x - a.x) * (y - a.y)) / d
    w = ((b.x - a.x) * (y - a.y) - (x - a.x) * (b.y - a.y)) / d
    if u < -1e-9 or w < -1e-9 or u + w > 1 + 1e-9:
        return None
    return a.z + u * (b.z - a.z) + w * (c.z - a.z)


def gelaendehoehe(x, y):
    """Höhe des Geländes (Material 'gelaende') am Punkt x/y in Weltkoordinaten.
    None, wenn das Modell dort kein Gelände enthält (z. B. Export mit --ohne-gelaende)."""
    for o in bpy.data.objects:
        if o.type != "MESH" or o.data is None:
            continue
        me = o.data
        ziel = {i for i, m in enumerate(me.materials)
                if m is not None and m.name.split(".")[0] == "gelaende"}
        if not ziel:
            continue
        mw = o.matrix_world
        for p in me.polygons:
            if p.material_index not in ziel:
                continue
            vs = [mw @ me.vertices[i].co for i in p.vertices]
            for k in range(1, len(vs) - 1):
                z = dreieck_hoehe(vs[0], vs[k], vs[k + 1], x, y)
                if z is not None:
                    return z
    return None


# ----------------------------------------------------------------------------
# Kameras
# ----------------------------------------------------------------------------
def alte_kameras_entfernen():
    for o in list(bpy.data.objects):
        if o.get("firn_kamera"):
            daten = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if daten is not None and daten.users == 0:
                bpy.data.cameras.remove(daten)


def kameras_anlegen(kameras, sammlung):
    alte_kameras_entfernen()
    angelegt = []
    for sp in kameras["standpunkte"]:
        name = kurz("Kamera %s [%s]" % (sp["name"], herkunft_kurz(sp.get("herkunft", ""))))
        daten = bpy.data.cameras.new(name)
        daten.lens = BRENNWEITE_MM
        daten.clip_end = 3000.0
        obj = bpy.data.objects.new(name, daten)
        pos = Vector(sp["position"])
        ziel = Vector(sp["blick_auf"])
        info = ""
        if ("hoehe_bezug" in kameras) or ("gelaende_m" in sp):
            # Das Paket setzt die Standpunkte selbst auf das Gelände: nicht noch einmal anheben.
            info = "Höhe laut Paket übernommen, nicht verändert (Gelände dort z=%s)" % sp.get("gelaende_m", "?")
        elif HOEHE_AUF_GELAENDE and pos.z <= AUGENHOEHE_BIS_M:
            gz = gelaendehoehe(pos.x, pos.y)
            if gz is None:
                info = "z unverändert (kein Gelände im Modell)"
            else:
                z_alt = pos.z
                pos.z = gz + z_alt
                info = ("Augenhöhe %.2f m über Gelände: z=%.2f statt %.2f "
                        "(Gelände dort z=%.2f)" % (z_alt, pos.z, z_alt, gz))
        obj.location = pos
        obj.rotation_euler = (ziel - pos).to_track_quat("-Z", "Y").to_euler()
        obj["firn_kamera"] = True
        obj["herkunft"] = str(sp.get("herkunft", ""))
        obj["hinweis"] = str(sp.get("hinweis", ""))
        sammlung.objects.link(obj)
        if info:
            obj["hoehe_info"] = info
        angelegt.append((obj, sp, info))
    return angelegt


def entwurf_box():
    """Umschliessender Kasten des Entwurfs (Baukörper und Dach) in Weltkoordinaten.

    Der OBJ-Import legt das Modell je nach Blender-Version als EIN Objekt an, mit je einem
    Material pro Gruppe (entwurf, entwurfdach, bestand ...). Deshalb wird nach Material
    gesucht; Objekte, die selbst 'entwurf' heissen, werden zusätzlich berücksichtigt.
    Rückgabe: (Kasten oder None, Anzahl gefundener Quellen)."""
    punkte = []
    quellen = 0
    for o in bpy.data.objects:
        if o.type != "MESH":
            continue
        if o.name.split(".")[0] in ("entwurf", "entwurfdach"):
            quellen += 1
            for ecke in o.bound_box:
                punkte.append(o.matrix_world @ Vector(ecke))
            continue
        me = o.data
        if me is None or not len(me.materials):
            continue
        ziel = set()
        for i, m in enumerate(me.materials):
            if m is not None and m.name.split(".")[0] in ("entwurf", "entwurfdach"):
                ziel.add(i)
        if not ziel:
            continue
        indizes = set()
        for p in me.polygons:
            if p.material_index in ziel:
                indizes.update(p.vertices)
        if indizes:
            quellen += 1
            for vi in indizes:
                punkte.append(o.matrix_world @ me.vertices[vi].co)
    if not punkte:
        return None, 0
    lo = Vector((min(p.x for p in punkte), min(p.y for p in punkte), min(p.z for p in punkte)))
    hi = Vector((max(p.x for p in punkte), max(p.y for p in punkte), max(p.z for p in punkte)))
    return (lo, hi), quellen


def modellkopien():
    """Hinweise auf mehrfachen Import: mehrere 'modell'-Objekte (altes Paket, ein Objekt)
    oder mehrere Objekte 'entwurf' (neues Paket, ein Objekt je Gruppe)."""
    namen = []
    for basis in ("modell", "entwurf"):
        gefunden = [o.name for o in bpy.data.objects
                    if o.type == "MESH" and o.name.split(".")[0] == basis]
        if len(gefunden) > 1:
            namen += gefunden
        elif gefunden and basis == "modell":
            namen += gefunden
    return namen


def punkt_im_kasten(p, kasten, spiel=0.5):
    lo, hi = kasten
    return all(lo[i] - spiel <= p[i] <= hi[i] + spiel for i in range(3))


# ----------------------------------------------------------------------------
# Ausgabe
# ----------------------------------------------------------------------------
def bericht_schreiben(zeilen):
    text = bpy.data.texts.get(BERICHT_NAME) or bpy.data.texts.new(BERICHT_NAME)
    text.clear()
    text.write("\n".join(zeilen) + "\n")
    try:
        for fenster in bpy.context.window_manager.windows:
            for bereich in fenster.screen.areas:
                if bereich.type == "TEXT_EDITOR":
                    bereich.spaces.active.text = text
    except Exception:
        pass


def popup(titel, zeilen, symbol="INFO"):
    def zeichnen(self, context):
        for z in zeilen:
            self.layout.label(text=z)
    try:
        bpy.context.window_manager.popup_menu(zeichnen, title=titel, icon=symbol)
    except Exception:
        pass


# ----------------------------------------------------------------------------
# Fassung 5 (Chat 16, 22.11.2026): Bild mit Vermerk, Hinweiszeile,
# Abbruchregel und Render-Protokoll (#147, #150, #207, #136);
# Meridiankonvergenz vorbereitet (#155, abgeschaltet bis zum Paket).
# ----------------------------------------------------------------------------
FASSUNG = "6.7"

# Wortlaute: DR-0027 Nachtrag 27.10.2026 (II) und 06.11.2026, #207 (22.11.2026).
# Nicht kürzen, nicht ergänzen: Änderungen legt Chat 01 mit dem Gründer fest.
VERMERK_ERFUNDEN = "Beispielbild – erfundener Datensatz, keine Aussage zu Ihrem Grundstück"
# Vorschlag Chat 16, NICHT festgelegt: Bilder echter Flurstücke gehen nie nach
# außen (#139); der Vermerk macht das im Bild selbst sichtbar.
VERMERK_WERKSTATT = "Werkstattbild – echtes Flurstück, nicht zur Weitergabe"
PRAEFIX_ERFUNDEN = "BEISPIEL_"
PRAEFIX_WERKSTATT = "WERKSTATT_"
SATZ_207 = ("Bestand und Nachbarbauten aus Gebäudedaten vereinfacht. Wände können teils "
            "zu klein sein, der Entwurf wirkt dann freier, als er ist.")
# Tabelle aus DR-0027 Nachtrag 06.11.2026. Zustände ohne Baustein sind belegt;
# `nicht_ableitbar` heißt: kein Bild. Ein Wert, der hier fehlt, heißt ebenfalls:
# kein Bild (Richtungsregel), mit Nennung des Werts.
HERKUNFT_BAUSTEIN = {"nutzer_gesetzt": "Werte der Studie: teils Ihre Annahme",
                     "platzhalter": "Werte der Studie: teils Platzhalter, nicht belegt"}
HERKUNFT_OHNE_BAUSTEIN = {"festgesetzt": "belegt", "amtlich": "belegt", "abgeleitet": "belegt"}
HOEHENBEZUG_BAUSTEIN = {"hoechster_eckpunkt": "Baukörper auf dem höchsten Geländepunkt an seinen Ecken",
                        "nullpunkt": "Höhe: ohne Geländedaten"}
OBJ_ERFUNDEN = "Lizenz der Quelldaten: keine — die Daten sind erfunden"
SCHRIFT_ANTEIL = 0.025     # Vermerk: Höhe eines Großbuchstabens / Bildhöhe (DR-0027)
SCHRIFT_ANTEIL_HINWEIS = 0.018  # Hinweiszeile (Entscheid Chat 01, 22.11.2026)
SCHRIFT_MIN_PX = 12        # am gelieferten Bild, Vermerk und Hinweiszeile; darunter kein Bild
KONTRAST_MIN = 4.5         # gemessen am ausgegebenen Bild; darunter wird das Bild verworfen
BAND_WARNUNG = 0.25        # Band höher als dieser Anteil der Bildhöhe: Warnung, kein Abbruch


def konvergenz_formel(breite_grad, laenge_grad, mittelmeridian_grad=9.0):
    """Meridiankonvergenz in UTM (Zone 32: 9° Ost), Näherung arctan(tan Δλ · sin φ).
    Negativ westlich des Mittelmeridians (Köln −1,59°). Gegen PROJ an fünf
    Punkten in NRW auf unter 0,0001° gleich (Chat 16, 21.11.2026)."""
    return math.degrees(math.atan(math.tan(math.radians(laenge_grad - mittelmeridian_grad))
                                  * math.sin(math.radians(breite_grad))))


def nordwinkel_fuer_addon(sonne):
    """Wert für north_offset des Add-ons in Grad. Ohne #155: das Paket wie bisher."""
    if not KONVERGENZ_AKTIV:
        return float(sonne["nordwinkel_grad"])
    return NORDWINKEL_VORZEICHEN * float(sonne["nordwinkel_grad"])


def gitterdrehung(sonne):
    """Um wie viel Grad der Tabellenazimut für den Sollwert ins Gitter gedreht wird:
    Azimut_Gitter = Azimut_geografisch − γ (Definition, nicht aus dem Add-on)."""
    return float(sonne["nordwinkel_grad"]) if KONVERGENZ_AKTIV else 0.0


def konvergenz_pruefen(sonne):
    """(zeilen, fehler) für den Bericht. Mit KONVERGENZ_AKTIV die drei Prüfungen
    aus #155 (Band, Gegenrechnung, Bedeutungstext mit Beispiel)."""
    gamma = konvergenz_formel(float(sonne["breite_grad"]), float(sonne["laenge_grad"]))
    nw = float(sonne["nordwinkel_grad"])
    zeilen = ["Meridiankonvergenz am Ort (Formel, UTM 32): %+.2f Grad; Paket nordwinkel_grad: %+.2f"
              % (gamma, nw)]
    fehler = []
    if not KONVERGENZ_AKTIV:
        if abs(gamma) >= 0.05:
            zeilen.append("HINWEIS: #155 ist noch nicht umgesetzt. Die Sonne steht im Modell um "
                          "%.2f Grad gedreht (Azimut vom geografischen Nord, Modell im Gitter)."
                          % abs(gamma))
        return zeilen, fehler
    if NORDWINKEL_VORZEICHEN not in (1, -1):
        fehler.append("KONVERGENZ_AKTIV, aber NORDWINKEL_VORZEICHEN ist nicht gemessen (1 oder -1)")
    if not (-3.0 <= nw <= 1.0):
        fehler.append("nordwinkel_grad %.3f liegt außerhalb des Bands -3,0 bis +1,0 Grad" % nw)
    if abs(nw - gamma) > 0.01:
        fehler.append("nordwinkel_grad %.3f weicht von der Gegenrechnung %.3f um mehr als 0,01 Grad ab"
                      % (nw, gamma))
    text = str(sonne.get("nordrichtung", ""))
    import re
    treffer = re.search(r"Köln:\s*([−-]?\d+[.,]\d+)", text)
    if not treffer:
        fehler.append("sonne.json 'nordrichtung' nennt kein Beispiel 'Köln: ...' (Auflage 2 zu #155)")
    else:
        bsp = float(treffer.group(1).replace("−", "-").replace(",", "."))
        koeln = konvergenz_formel(50.9413, 6.9583)
        if abs(bsp - koeln) > 0.02:
            fehler.append("Beispielwert Köln %.2f passt nicht zur Formel (%.2f)" % (bsp, koeln))
    if FALSCHES_VORZEICHEN_PROBE:
        zeilen.append("PROBE: Vorzeichen absichtlich vertauscht; die Sonnenprüfung muss ABWEICHUNG melden.")
    return zeilen, fehler


def obj_lesen(ordner):
    """Objektnamen und Kopfzeilen der modell.obj."""
    objekte, kopf = set(), []
    pfad = os.path.join(ordner, "modell.obj")
    if not os.path.isfile(pfad):
        return objekte, kopf
    with open(pfad, encoding="utf-8", errors="replace") as f:
        for z in f:
            if z.startswith("#"):
                kopf.append(z[1:].strip())
            elif z.startswith("o "):
                objekte.add(z[2:].strip())
    return objekte, kopf


def ist_erfunden(kopf):
    """Erkennung über die Lizenzzeile im OBJ-Kopf (sitecontext.obj). Ein Feld im
    Paket wäre sicherer; Kandidat an Chat 01. Fehlt die Zeile: kein erfundener Datensatz."""
    return any(z.startswith(OBJ_ERFUNDEN) for z in kopf)


def frei_gesetzt(szene, paketobjekte, sammlung):
    """Was in der Szene steht, aber nicht aus dem Paket kommt, muss erklärt sein:
    szene['firn_frei_gesetzt'] (Text, z. B. 'Fassade, Fenster, Balkone'),
    szene['firn_staffage'] und szene['firn_farbstimmung'] (ja/nein)."""
    erklaert = str(szene.get("firn_frei_gesetzt", "")).strip()
    fremde = []
    for o in szene.objects:
        if o.hide_render or o.type in ("CAMERA", "LIGHT"):
            continue
        if o.name.split(".")[0] in paketobjekte or o.name in sammlung.objects:
            continue
        if o.get("firn_vermerk"):
            continue
        fremde.append(o.name)
    fehler = []
    if fremde and not erklaert:
        fehler.append("Die Szene enthält %d Objekte, die nicht aus dem Paket stammen (z. B. %s), "
                      "aber szene['firn_frei_gesetzt'] ist leer" % (len(fremde), ", ".join(fremde[:3])))
    return erklaert, bool(szene.get("firn_staffage", False)), bool(szene.get("firn_farbstimmung", False)), fremde, fehler


def himmel_an_sonne(szene, sonnenobj):
    """Fassung 6: Jede Himmeltextur der Welt auf den Stand der Firn-Sonne setzen.
    Sonst bleibt der Himmel beim letzten Stand stehen, und das Himmelslicht passt
    nicht zur Uhrzeit (gefunden 28.11.2026). Gibt die Zahl gesetzter Knoten."""
    welt = szene.world
    if not HIMMEL_MIT_SONNE or welt is None or not welt.use_nodes:
        return 0
    bpy.context.view_layer.update()
    d = sonnenobj.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))
    n = 0
    for k in welt.node_tree.nodes:
        if k.type == "TEX_SKY":
            k.sun_elevation = math.asin(max(-1.0, min(1.0, d.z)))
            k.sun_rotation = math.pi / 2 - math.atan2(d.y, d.x)  # Kompasswinkel im Modell
            n += 1
    return n


def himmelsbild(szene):
    """Namen der Bilder, die als Himmel in der Welt hängen (Umgebungstextur).
    Ein Himmelsbild ist gesetzt, nicht berechnet: es kommt als Baustein ins Bild."""
    welt = szene.world
    if welt is None or not welt.use_nodes:
        return []
    return [k.image.name for k in welt.node_tree.nodes
            if k.type == "TEX_ENVIRONMENT" and k.image is not None
            and any(a.is_linked for a in k.outputs)]


def _himmel_knoten(szene):
    welt = szene.world
    if welt is None or not welt.use_nodes:
        return []
    return [k for k in welt.node_tree.nodes if k.type == "TEX_SKY"]


def himmel_messen(szene, sonnenobj):
    """Misst, wo die Himmeltextur ihre Sonne hat, und vergleicht mit der Firn-Sonne.
    Verfahren: dieselben Himmelswerte in einer Wegwerfszene mit Sonnenscheibe, Rundumbild
    (equirektangular, 720 x 360), Schwerpunkt der hellsten Pixel. Die Zuordnung Pixel ->
    Richtung ist am 28.11.2026 mit Markern an bekannten Richtungen bestätigt.
    Gibt (größte Abweichung in Grad oder None, Text, messbar).
    messbar ist False, wenn ein Himmel da ist, aber nicht gemessen werden kann (Sonne zu tief,
    #223; Parameter nicht vollständig übertragen, #224). Der Aufrufer macht daraus einen Fehler:
    Unbekanntes geht nicht als „kein Treffer“ durch (DR-0032)."""
    import tempfile
    import numpy as np
    knoten = _himmel_knoten(szene)
    if not knoten:
        return None, "kein berechneter Himmel in der Welt", True
    bpy.context.view_layer.update()
    d = (sonnenobj.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
    hoehe = math.degrees(math.asin(max(-1.0, min(1.0, d.z))))
    if hoehe < HIMMEL_MIN_HOEHE_GRAD:
        return None, ("Sonne %.1f Grad hoch, unter %.1f Grad nicht messbar (Horizont schneidet "
                      "die Sonnenscheibe an)" % (hoehe, HIMMEL_MIN_HOEHE_GRAD)), False
    felder = ("sky_type",) + tuple(HIMMEL_PARAMETER) + ("sun_elevation", "sun_rotation")
    groesste = 0.0
    uebertragen_min = len(felder)
    for k in knoten:
        welt = bpy.data.worlds.new("_firn_himmelmessung")
        welt.use_nodes = True
        nt = welt.node_tree
        nt.nodes.clear()
        s = nt.nodes.new("ShaderNodeTexSky")
        fehlend = []
        for f in felder:
            try:
                setattr(s, f, getattr(k, f))
                if getattr(s, f) != getattr(k, f):
                    fehlend.append(f)
            except Exception:
                fehlend.append(f)          # nicht still übergehen (#224)
        uebertragen_min = min(uebertragen_min, len(felder) - len(fehlend))
        if fehlend:
            bpy.data.worlds.remove(welt)
            return None, ("Himmelswerte übertragen %d von %d, fehlt: %s – die Messszene wäre ein "
                          "anderer Himmel" % (len(felder) - len(fehlend), len(felder),
                                              ", ".join(fehlend))), False
        s.sun_disc = True
        bg = nt.nodes.new("ShaderNodeBackground")
        aus = nt.nodes.new("ShaderNodeOutputWorld")
        nt.links.new(s.outputs[0], bg.inputs[0])
        nt.links.new(bg.outputs[0], aus.inputs[0])
        sz = bpy.data.scenes.new("_firn_himmelmessung")
        kd = bpy.data.cameras.new("_firn_himmelmessung")
        kd.type = "PANO"
        try:
            kd.panorama_type = "EQUIRECTANGULAR"
        except Exception:
            kd.cycles.panorama_type = "EQUIRECTANGULAR"
        ko = bpy.data.objects.new("_firn_himmelmessung", kd)
        pfad = os.path.join(tempfile.gettempdir(), "_firn_himmelmessung.exr")
        try:
            sz.collection.objects.link(ko)
            ko.rotation_euler = (math.pi / 2, 0.0, 0.0)
            sz.camera = ko
            sz.world = welt
            sz.render.engine = "CYCLES"
            sz.cycles.samples = 1
            sz.cycles.use_denoising = False
            sz.render.resolution_x, sz.render.resolution_y = 720, 360
            sz.render.resolution_percentage = 100
            sz.view_settings.view_transform = "Standard"
            sz.render.image_settings.file_format = "OPEN_EXR"
            sz.render.filepath = pfad
            bpy.ops.render.render(write_still=True, scene=sz.name)
            bild = bpy.data.images.load(pfad, check_existing=False)
            W, H = bild.size
            a = np.empty(W * H * 4, dtype=np.float32)
            bild.pixels.foreach_get(a)
            bpy.data.images.remove(bild)
        finally:
            bpy.data.scenes.remove(sz)
            bpy.data.objects.remove(ko)
            bpy.data.cameras.remove(kd)
            bpy.data.worlds.remove(welt)
            if os.path.isfile(pfad):
                os.remove(pfad)
        a = a.reshape(H, W, 4)
        lum = a[..., 0] + a[..., 1] + a[..., 2]
        ys, xs = np.nonzero(lum > 0.5 * lum.max())
        if xs.max() - xs.min() > W / 2:          # Scheibe über den Bildrand
            xs = np.where(xs < W / 2, xs + W, xs)
        az = math.radians(((xs.mean() % W) + 0.5) / W * 360.0 - 180.0)   # Kompass: 0 = +Y, 90 = +X
        el = math.radians((ys.mean() + 0.5) / H * 180.0 - 90.0)        # Zeile 0 = unten
        m = Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)))
        groesste = max(groesste, math.degrees(m.angle(d)))
    return groesste, ("gemessen an %d Himmelknoten, Werte übertragen %d von %d"
                      % (len(knoten), uebertragen_min, len(felder))), True


def farbstimmung_erkennen(szene):
    """Was am Bild über die Rechnung hinaus eingestellt ist. Das Skript erkennt es selbst,
    der Mensch muss es nicht melden. Liste der Gründe (leer = keine Farbstimmung)."""
    gruende = []
    vs = szene.view_settings
    if vs.look not in ("None", ""):
        gruende.append("Look %s" % vs.look)
    if abs(vs.exposure) > 1e-6:
        gruende.append("Belichtung %+.2f" % vs.exposure)
    if abs(vs.gamma - 1.0) > 1e-6:
        gruende.append("Gamma %.2f" % vs.gamma)
    obj = bpy.data.objects.get(SONNE_NAME)
    if obj is not None and any(abs(c - 1.0) > 1e-3 for c in obj.data.color):
        gruende.append("Sonnenfarbe %s" % ", ".join("%.2f" % c for c in obj.data.color))
    for k in _himmel_knoten(szene):
        for f in HIMMEL_PARAMETER:
            if hasattr(k, f):
                vorgabe = k.bl_rna.properties[f].default
                if abs(getattr(k, f) - vorgabe) > 1e-4:
                    gruende.append("Himmel %s %.4g statt %.4g" % (f, getattr(k, f), vorgabe))
    return gruende


def himmelsbild_licht(szene):
    """Leuchtet ein Himmelsbild mit, oder ist es nur Hintergrund für Kamerastrahlen?"""
    welt = szene.world
    if welt is None or not welt.use_nodes:
        return None
    links = welt.node_tree.links
    ergebnis = None
    for k in welt.node_tree.nodes:
        if k.type != "TEX_ENVIRONMENT" or k.image is None:
            continue
        nur_hintergrund = False
        offen, gesehen = [k], set()
        while offen:
            n = offen.pop()
            if n.name in gesehen:
                continue
            gesehen.add(n.name)
            for l in links:
                if l.from_node != n:
                    continue
                z = l.to_node
                if z.type == "MIX_SHADER" and l.to_socket == z.inputs[2] and z.inputs[0].is_linked:
                    q = z.inputs[0].links[0]
                    if q.from_node.type == "LIGHT_PATH" and q.from_socket.identifier == "Is Camera Ray":
                        nur_hintergrund = True
                        continue
                offen.append(z)
        stand = "nur Hintergrund (Kamerastrahlen)" if nur_hintergrund else "leuchtet mit"
        ergebnis = stand if ergebnis in (None, stand) else "gemischt"
    if ergebnis is None:
        return None
    return ("Schatten und Licht von der Firn-Sonne; Himmelsbild %s, seine eigene Sonne ist nicht "
            "maßgeblich" % ergebnis)


def kamera_lage(szene, kamera, sammlung, paketobjekte):
    """Höhe über Gelände und Sichtbarkeit von Entwurf und Bestand aus der Bildkamera.
    Gerechnet mit Strahlen in der Szene, nicht gerendert; frei gesetzte Objekte verdecken mit."""
    import random
    import re
    from bpy_extras.object_utils import world_to_camera_view
    dg = bpy.context.evaluated_depsgraph_get()
    o = kamera.matrix_world.translation.copy()
    info = {"quelle": "Paketkamera" if kamera.name in sammlung.objects else "gesetzt (KAMERA)"}
    gel = bpy.data.objects.get("gelaende")
    if gel is not None and gel.type == "MESH":
        inv = gel.matrix_world.inverted()
        ok, loc, _, _ = gel.ray_cast(inv @ (o + Vector((0, 0, 500.0))),
                                     (inv.to_3x3() @ Vector((0, 0, -1.0))).normalized())
        if ok:
            info["hoehe_ueber_gelaende_m"] = round(o.z - (gel.matrix_world @ loc).z, 2)

    def erster_treffer(start, richtung, weite):
        for _ in range(8):
            hit, loc, _, _, hobj, _ = szene.ray_cast(dg, start, richtung, distance=weite)
            if not hit:
                return None, None
            orig = getattr(hobj, "original", hobj)
            if not orig.hide_render:
                return orig, (loc - o).length
            weite -= (loc - start).length + 1e-3
            start = loc + richtung * 1e-3
        return None, None

    sicht = {}
    for name in ("entwurf", "bestand"):
        obj = bpy.data.objects.get(name)
        if obj is None or obj.type != "MESH":
            continue
        ev = obj.evaluated_get(dg)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        mw = obj.matrix_world
        rnd = random.Random(0)
        zugewandt = frei = im_bild = 0
        verdeckt_paket, verdeckt_frei = {}, {}
        for tri in me.loop_triangles:
            a, b, c = (mw @ me.vertices[i].co for i in tri.vertices)
            n = (b - a).cross(c - a)
            flaeche = n.length / 2
            if flaeche < 1e-6:
                continue
            n.normalize()
            if n.z < -0.5:
                continue                              # Unterseiten zählen nicht, man sieht sie nie
            for _ in range(max(1, int(flaeche / SICHT_RASTER_M ** 2))):
                u, v = rnd.random(), rnd.random()
                if u + v > 1:
                    u, v = 1 - u, 1 - v
                p = a + (b - a) * u + (c - a) * v
                r = p - o
                dist = r.length
                if n.dot(r) >= 0:
                    continue
                treffer, abstand = erster_treffer(o, r.normalized(), dist + 0.05)
                if treffer is not None and abstand < dist - SICHT_SCHICHT_M:
                    if treffer.name == obj.name:
                        continue                      # vom eigenen Körper verdeckt: nicht zugewandt
                    zugewandt += 1
                    basis = treffer.name.split(".")[0]
                    if basis in paketobjekte:
                        verdeckt_paket[basis] = verdeckt_paket.get(basis, 0) + 1
                    else:
                        gruppe = re.sub(r"([._](LOD)?\d+)+$", "", treffer.name)
                        verdeckt_frei[gruppe] = verdeckt_frei.get(gruppe, 0) + 1
                    continue
                zugewandt += 1
                frei += 1
                q = world_to_camera_view(szene, kamera, p)
                if 0.0 <= q.x <= 1.0 and 0.0 <= q.y <= 1.0 and q.z > 0:
                    im_bild += 1
        ev.to_mesh_clear()
        sicht[name] = {"zugewandt": zugewandt,
                       "frei_sichtbar_anteil": round(frei / zugewandt, 3) if zugewandt else None,
                       "im_bildausschnitt_anteil": round(im_bild / zugewandt, 3) if zugewandt else None,
                       "verdeckt_paket": verdeckt_paket,
                       "verdeckt_frei_gesetzt": dict(sorted(verdeckt_frei.items(), key=lambda x: -x[1]))}
    info["sichtbarkeit"] = sicht
    info["sichtbarkeit_raster_m"] = SICHT_RASTER_M
    info["sichtbarkeit_genauigkeit"] = (
        "Näherung: zufällige Punkte (Startwert 0), je Dreieck max(1, Fläche/Raster²); Dreiecke "
        "zwischen 1 und 2 Rasterflächen bekommen einen Punkt; Treffer unter %.1f m vor der Fläche "
        "zählen als Fassadenschicht; Unterseiten zählen nicht; das Textband zählt als Bild"
        % SICHT_SCHICHT_M)
    return info


def _bilder_in_knoten(baum, gesehen=None):
    gesehen = set() if gesehen is None else gesehen
    if baum is None or baum.name in gesehen:
        return []
    gesehen.add(baum.name)
    gefunden = []
    for n in baum.nodes:
        if n.type in ("TEX_IMAGE", "TEX_ENVIRONMENT") and n.image is not None and n.image.source == "FILE":
            gefunden.append(os.path.basename(bpy.path.abspath(n.image.filepath)))
        elif n.type == "GROUP" and n.node_tree is not None:
            gefunden += _bilder_in_knoten(n.node_tree, gesehen)
    return gefunden


def render_bilddateien(szene):
    """Bilddateien, die im Render vorkommen: Materialien sichtbarer Objekte und die Welt."""
    dateien = {}
    for o in szene.objects:
        if o.hide_render:
            continue
        for s in getattr(o, "material_slots", []):
            m = s.material
            if m is not None and m.use_nodes:
                for d in _bilder_in_knoten(m.node_tree):
                    dateien.setdefault(d, set()).add(o.name)
    if szene.world is not None and szene.world.use_nodes:
        for d in _bilder_in_knoten(szene.world.node_tree):
            dateien.setdefault(d, set()).add("(Welt)")
    return dateien


def assets_pruefen(szene, paketobjekte, sammlung):
    """#218: Asset-Register in szene['firn_assets'] (JSON-Liste, ein Eintrag je Asset).
    Prüft Pflichtfelder und Lizenz; jede Bilddatei im Render muss zu einem Eintrag gehören,
    ebenso jedes Objekt mit einem Importnamen. Gibt (genutzte Einträge, Fehler, Dateien)."""
    import fnmatch
    roh = szene.get("firn_assets", "")
    try:
        register = json.loads(roh) if roh else []
    except Exception as e:
        return [], ["szene['firn_assets'] ist kein gültiges JSON: %s" % e], {}
    if not isinstance(register, list):
        return [], ["szene['firn_assets'] ist keine Liste"], {}
    fehler = []
    for i, e in enumerate(register):
        name = e.get("id") or "Nr. %d" % (i + 1)
        fehlt = [f for f in ASSET_PFLICHTFELDER if not e.get(f)]
        if fehlt:
            fehler.append("Asset %s: Feld fehlt: %s" % (name, ", ".join(fehlt)))
        if e.get("lizenz") not in LIZENZEN:
            fehler.append("Asset %s: Lizenz %r ist nicht erlaubt (erlaubt: %s)"
                          % (name, e.get("lizenz"), ", ".join(LIZENZEN)))
        elif LIZENZEN[e["lizenz"]][1] and not str(e.get("veraendert", "")).strip():
            fehler.append("Asset %s: bei %s muss 'veraendert' gesetzt sein (\"nein\" oder was)"
                          % (name, LIZENZEN[e["lizenz"]][0]))
        if e.get("url") and not str(e["url"]).startswith("https://"):
            fehler.append("Asset %s: url beginnt nicht mit https://" % name)
    dateien = render_bilddateien(szene)
    def passt(name, feld):
        return [e for e in register if any(fnmatch.fnmatchcase(name, m) for m in e.get(feld, []))]
    ohne = sorted(d for d in dateien if not passt(d, "dateien"))
    if ohne:
        fehler.append("%d Bilddateien im Render ohne Eintrag im Asset-Register (z. B. %s)"
                      % (len(ohne), ", ".join(ohne[:3])))
    importe = sorted(o.name for o in szene.objects
                     if not o.hide_render and o.name.split(".")[0] not in paketobjekte
                     and o.name not in sammlung.objects
                     and any(fnmatch.fnmatchcase(o.name, m) for m in IMPORT_NAMENSMUSTER)
                     and not passt(o.name, "objekte"))
    if importe:
        fehler.append("%d importierte Objekte ohne Eintrag im Asset-Register (z. B. %s)"
                      % (len(importe), ", ".join(importe[:3])))
    genutzt = [e for e in register
               if any(passt(d, "dateien") and e in passt(d, "dateien") for d in dateien)
               or any(not o.hide_render and e in passt(o.name, "objekte") for o in szene.objects)]
    return genutzt, fehler, dateien


def modellseite_belegt(e):
    """Lizenz an der Modellseite gelesen, mit Datum (JJJJ-MM-TT), Leser und Wortlaut.
    Ein bloßes Ja ist ein Marker, kein Beleg (Auflage Chat 01, 29.11.2026)."""
    import datetime
    try:
        datetime.date.fromisoformat(str(e.get("modellseite_gelesen_am", "")))
    except ValueError:
        return False
    return bool(str(e.get("modellseite_gelesen_von", "")).strip()
                and str(e.get("modellseite_wortlaut", "")).strip())


def sommerzeit_gilt(datum_iso, uhr_mez):
    """Gilt zur angegebenen MEZ-Stunde am Datum die EU-Sommerzeit? Beginn letzter Sonntag im
    März, Ende letzter Sonntag im Oktober, jeweils 01:00 UTC (= 02:00 MEZ)."""
    import datetime
    d = datetime.date.fromisoformat(str(datum_iso))
    def letzter_sonntag(monat):
        t = datetime.date(d.year, monat, 31)
        return t - datetime.timedelta(days=(t.weekday() + 1) % 7)
    utc = datetime.datetime(d.year, d.month, d.day) + datetime.timedelta(hours=float(uhr_mez) - 1.0)
    beginn = datetime.datetime.combine(letzter_sonntag(3), datetime.time(1))
    ende = datetime.datetime.combine(letzter_sonntag(10), datetime.time(1))
    return beginn <= utc < ende


def zeit_text(datum_iso, uhr_mez):
    """„20 Uhr MEZ (21 Uhr Sommerzeit)“ – die Klammer nur, wenn am Datum Sommerzeit gilt (#230).
    Die Stunde steht immer mit MEZ: das Paket rechnet in MEZ (UTC+1) ohne Sommerzeit."""
    def uhr(h):
        h = float(h) % 24
        return ("%d" % h) if abs(h - round(h)) < 1e-6 else ("%d:%02d" % (int(h), round((h % 1) * 60)))
    text = "%s Uhr MEZ" % uhr(uhr_mez)
    if sommerzeit_gilt(datum_iso, uhr_mez):
        text += " (%s Uhr Sommerzeit)" % uhr(float(uhr_mez) + 1)
    return text


def uhrzeiten_ohne_mez(zeilen):
    """Zeilen mit einer Uhrzeit (Zahl vor „Uhr“), in denen „MEZ“ fehlt. Leer = in Ordnung (#230)."""
    import re
    return [z for z in zeilen if re.search(r"\b\d{1,2}(:\d{2})?\s+Uhr\b", z) and "MEZ" not in z]


def mensch_eintrag(e):
    """(Name, Datum) aus 'modellseite_mensch' und 'modellseite_mensch_am', oder None.
    Ohne gültiges Datum kein Eintrag; Namen mit Claude/Chat/KI/AI gelten nicht als Mensch.
    Ein Feld beweist keinen Menschen; es darf nur nicht so aussehen (Auflage Chat 01)."""
    import datetime
    import re
    name = str(e.get("modellseite_mensch", "")).strip()
    am = str(e.get("modellseite_mensch_am", "")).strip()
    try:
        datetime.date.fromisoformat(am)
    except ValueError:
        return None
    if not name or re.search(r"(claude|chat|\bki\b|\bai\b)", name, re.IGNORECASE):
        return None
    return name, am


def lizenzseiten_stand(genutzt):
    """Je CC-BY-Asset: wer die Modellseite gelesen hat. Ein Abruf durch Claude genügt
    technisch, nicht für die Freigabe nach außen (#187): dafür trägt ein Mensch sich in
    'modellseite_mensch' ein (Auflage Chat 01, 29.11.2026)."""
    stand = []
    for e in genutzt:
        if not LIZENZEN.get(e.get("lizenz"), ("", True))[1]:
            continue
        mensch = mensch_eintrag(e)
        stand.append({"id": e.get("id"), "gelesen_am": e.get("modellseite_gelesen_am"),
                      "gelesen_von": e.get("modellseite_gelesen_von"),
                      "mensch_eintrag": mensch is not None,
                      "status": ("Eintrag von %s am %s, nicht nachgeprüft" % mensch) if mensch else
                                ("gelesen von: %s, nicht von einem Menschen bestätigt"
                                 % (e.get("modellseite_gelesen_von") or "niemand"))})
    return stand


def eigen_pruefen(szene):
    """'firn_eigen' ist eine Kennzeichnung von Hand. An einem Objekt mit Importnamen wäre sie
    ein Versteck für einen Import (B13): das gibt kein Bild. Gibt (Fehler, Gruppen mit Anzahl)."""
    import fnmatch
    import re
    falsch, gruppen = [], {}
    for o in szene.objects:
        if not o.get("firn_eigen") or o.hide_render:
            continue
        if o.get("firn_import") or any(fnmatch.fnmatchcase(o.name, m) for m in IMPORT_NAMENSMUSTER):
            falsch.append(o.name)
        g = re.sub(r"([._](LOD)?\d+)+$", "", o.name)
        gruppen[g] = gruppen.get(g, 0) + 1
    fehler = (["'firn_eigen' an %d importierten Objekten (Marke firn_import oder Importname, z. B. %s): "
               "ein Import darf nicht als eigen gelten" % (len(falsch), ", ".join(falsch[:3]))]
              if falsch else [])
    return fehler, dict(sorted(gruppen.items()))


def importmarken_pruefen(szene):
    """Jedes Objekt mit Marke 'firn_import' muss auf einen Registereintrag zeigen (dessen 'id').
    Die Marke setzt firn_import.py beim Import (Vergleich der Objekte vor und nach dem Import),
    nicht der Mensch, und sie hängt nicht am Namen. Gibt (Fehler, Anzahl markierter Objekte)."""
    try:
        ids = {e.get("id") for e in json.loads(szene.get("firn_assets", "") or "[]") if isinstance(e, dict)}
    except Exception:
        ids = set()
    markiert = [o for o in szene.objects if o.get("firn_import") and not o.hide_render]
    ausgeblendet = sum(1 for o in szene.objects if o.get("firn_import") and o.hide_render)
    unbekannt = sorted({str(o["firn_import"]) for o in markiert if o["firn_import"] not in ids})
    fehler = (["Importmarke ohne Registereintrag: %s" % ", ".join(unbekannt[:3])] if unbekannt else [])
    return fehler, (len(markiert), ausgeblendet)


def objekte_ohne_zuordnung(szene, paketobjekte, sammlung):
    """Frei gesetzte, sichtbare Objekte, die weder zu einem Registereintrag (Feld 'objekte')
    gehören noch als eigenes Objekt gekennzeichnet sind (Eigenschaft 'firn_eigen').
    Nur Protokoll; vor dem ersten Bild mit Staffage nach außen soll die Zahl 0 sein."""
    import fnmatch
    try:
        register = json.loads(szene.get("firn_assets", "") or "[]")
    except Exception:
        register = []
    muster = [m for e in register if isinstance(e, dict) for m in e.get("objekte", [])]
    ids = {e.get("id") for e in register if isinstance(e, dict)}
    ohne = []
    for o in szene.objects:
        if (o.hide_render or o.type in ("CAMERA", "LIGHT", "EMPTY")
                or o.name.split(".")[0] in paketobjekte or o.name in sammlung.objects
                or o.get("firn_vermerk") or o.get("firn_eigen")
                or (o.get("firn_import") and o.get("firn_import") in ids)):
            continue
        if not any(fnmatch.fnmatchcase(o.name, m) for m in muster):
            ohne.append(o.name)
    return ohne


def urhebernennung(genutzt):
    """(Pflichtzeilen, freiwillige Zeilen). Pflicht = Lizenz verlangt Namensnennung."""
    pflicht, frei = [], []
    for e in genutzt:
        kurz, muss = LIZENZEN.get(e.get("lizenz"), (e.get("lizenz"), True))
        z = "„%s“ von %s, %s, %s" % (e.get("titel"), e.get("urheber"), kurz, e.get("url"))
        v = str(e.get("veraendert", "")).strip()
        if v and v.lower() != "nein":
            z += ", verändert: " + v
        (pflicht if muss else frei).append(z)
    return pflicht, frei


def png_texte_schreiben(pfad, texte):
    """Schreibt Textfelder als iTXt (UTF-8, unkomprimiert) vor IEND in eine PNG-Datei.
    Blender schreibt die Notiz abgeschnitten und als tEXt (Latin-1), Umlaute gehen kaputt;
    deshalb hier selbst. Die Pixel bleiben unverändert."""
    import struct
    import zlib
    with open(pfad, "rb") as f:
        daten = f.read()
    ende = daten.rfind(b"IEND") - 4
    if not daten.startswith(b"\x89PNG\r\n\x1a\n") or ende < 8:
        raise ValueError("keine PNG-Datei: %s" % pfad)
    stuecke = b""
    for schluessel, text in texte:
        inhalt = (schluessel.encode("latin-1") + b"\x00" + b"\x00\x00" + b"\x00" + b"\x00"
                  + text.encode("utf-8"))
        stuecke += (struct.pack(">I", len(inhalt)) + b"iTXt" + inhalt
                    + struct.pack(">I", zlib.crc32(b"iTXt" + inhalt) & 0xFFFFFFFF))
    with open(pfad, "wb") as f:
        f.write(daten[:ende] + stuecke + daten[ende:])


def hinweis_bausteine(paket, objekte, kopf, frei, staffage, farbe, himmel=()):
    """(bausteine, fehler). Fehler heißt: kein Bild, mit Nennung des Felds."""
    fehler, b = [], []
    if paket is None:
        return b, ["paket.json fehlt (Paket von vor dem 24.10.2026?)"]
    for feld in ("schwaechste_herkunft", "entwurf_hoehenbezug", "bestand_umgang", "bestand_dargestellt"):
        if feld not in paket:
            fehler.append("paket.json: Feld '%s' fehlt" % feld)
    if fehler:
        return b, fehler
    sh = paket["schwaechste_herkunft"]
    if sh == "nicht_ableitbar":
        fehler.append("paket.json: schwaechste_herkunft ist 'nicht_ableitbar' — kein Bild "
                      "(Paket ohne Studie? Export mit --auskunft machbarkeit.json)")
    elif sh in HERKUNFT_BAUSTEIN:
        b.append(HERKUNFT_BAUSTEIN[sh])
    elif sh not in HERKUNFT_OHNE_BAUSTEIN:
        fehler.append("paket.json: schwaechste_herkunft hat den unbekannten Wert %r" % (sh,))
    hb = paket["entwurf_hoehenbezug"]
    if hb in HOEHENBEZUG_BAUSTEIN:
        b.append(HOEHENBEZUG_BAUSTEIN[hb])
    else:
        fehler.append("paket.json: entwurf_hoehenbezug hat den unbekannten Wert %r" % (hb,))
    dargestellt = paket["bestand_dargestellt"]
    if not isinstance(dargestellt, bool):
        fehler.append("paket.json: bestand_dargestellt ist nicht ja/nein (%r)" % (dargestellt,))
    elif dargestellt != ("bestand" in objekte):
        fehler.append("paket.json: bestand_dargestellt widerspricht der modell.obj")
    else:
        uebersteuert = any("UEBERSTEUERT" in z.upper() for z in kopf)
        if dargestellt:
            b.append("Bestand dargestellt" + (" (von Hand übersteuert)" if uebersteuert else ""))
        elif paket["bestand_umgang"] == "ersatzneubau":
            b.append("Bestand als abgebrochen angenommen (Ersatzneubau)")
        elif uebersteuert:
            b.append("Bestand weggelassen (von Hand übersteuert)")
        else:
            b.append("kein Bestand auf dem Grundstück im Modell")
    if objekte & {"bestand", "nachbarn"}:
        b.append(SATZ_207)
    if frei:
        b.append("Frei gesetzt: " + frei)
    if staffage:
        b.append("Staffage illustrativ")
    if himmel:
        b.append("Himmel illustrativ")
    if farbe:
        b.append("Farbstimmung bearbeitet")
    return b, fehler


def _text_objekt(name, body, groesse, sammlung, mat):
    kurve = bpy.data.curves.new(name, "FONT")
    kurve.body = body
    kurve.size = groesse
    kurve.align_x = "LEFT"
    obj = bpy.data.objects.new(name, kurve)
    obj.data.materials.append(mat)
    sammlung.objects.link(obj)
    return obj


def _emission(name, farbe):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*farbe, 1.0)
    em.inputs["Strength"].default_value = 1.0
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs[0], out.inputs[0])
    return m


def vermerk_einblenden(szene, kamera, zeilen, anteile):
    """Band über die volle Bildbreite am unteren Rand, an die Kamera gehängt,
    damit es mit gerendert und in die Pixel eingebrannt wird. Rückgabe:
    (objekte, band_anteil, eingebrannte_zeilen)."""
    sammlung = bpy.data.collections.get("Firn Vermerk") or bpy.data.collections.new("Firn Vermerk")
    if sammlung.name not in szene.collection.children:
        szene.collection.children.link(sammlung)
    for o in list(sammlung.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    d = max(kamera.data.clip_start * 3.0, 0.05)
    rahmen = []
    for v in kamera.data.view_frame(scene=szene):
        v = Vector(v)
        rahmen.append(v * (d / -v.z))
    x0, x1 = min(v.x for v in rahmen), max(v.x for v in rahmen)
    y0, y1 = min(v.y for v in rahmen), max(v.y for v in rahmen)
    breite, hoehe = x1 - x0, y1 - y0
    hell = _emission("Firn Vermerk Schrift", (1.0, 1.0, 1.0))
    dunkel = _emission("Firn Vermerk Band", (0.0, 0.0, 0.0))
    # Schriftgröße so, dass ein Großbuchstabe SCHRIFT_ANTEIL der Bildhöhe hat (gemessen am Netz)
    probe = _text_objekt("_probe", "H", 1.0, sammlung, hell)
    bpy.context.view_layer.update()
    h_einheit = probe.dimensions.y or 0.7

    def breite_von(text, groesse):
        probe.data.body = text
        probe.data.size = groesse
        bpy.context.view_layer.update()
        return probe.dimensions.x

    rand = 0.02 * breite
    nutzbar = breite - 2 * rand
    gebrochen = []                     # (text, groesse); Umbruch statt Kürzen
    for zeile, anteil in zip(zeilen, anteile):
        groesse = anteil * hoehe / h_einheit
        worte, akt = zeile.split(" "), ""
        for w in worte:
            neu = (akt + " " + w).strip()
            if akt and breite_von(neu, groesse) > nutzbar:
                gebrochen.append((akt, groesse))
                akt = w
            else:
                akt = neu
        if akt:
            gebrochen.append((akt, groesse))
    bpy.data.objects.remove(probe, do_unlink=True)
    band_h = sum(g * 1.25 for _, g in gebrochen) + 2 * rand * 0.6
    objekte = []
    me = bpy.data.meshes.new("Firn Vermerk Band")
    me.from_pydata([(x0, y0, -d * 1.001), (x1, y0, -d * 1.001), (x1, y0 + band_h, -d * 1.001),
                    (x0, y0 + band_h, -d * 1.001)], [], [(0, 1, 2, 3)])
    band = bpy.data.objects.new("Firn Vermerk Band", me)
    band.data.materials.append(dunkel)
    sammlung.objects.link(band)
    objekte.append(band)
    oben = y0 + band_h - rand * 0.6
    for i, (text, groesse) in enumerate(gebrochen):
        oben -= groesse * 1.25
        t = _text_objekt("Firn Vermerk %d" % (i + 1), text, groesse, sammlung, hell)
        t.location = (x0 + rand, oben + groesse * 0.25, -d)
        objekte.append(t)
    for o in objekte:
        o.parent = kamera
        o["firn_vermerk"] = True
        for attr in ("visible_shadow", "visible_diffuse", "visible_glossy",
                     "visible_transmission", "visible_volume_scatter"):
            if hasattr(o, attr):
                setattr(o, attr, False)
    return objekte, band_h / hoehe, [t for t, _ in gebrochen]


def kontrast_messen(pfad, band_anteil):
    """Kontrast Schrift zu Band im gespeicherten Bild (WCAG-Leuchtdichte)."""
    import numpy as np
    bild = bpy.data.images.load(pfad, check_existing=False)
    try:
        w, h = bild.size
        px = np.array(bild.pixels[:], dtype=np.float32).reshape(h, w, 4)[:, :, :3]
    finally:
        bpy.data.images.remove(bild)
    zeilen = max(1, int(h * band_anteil * 0.9))
    teil = px[:zeilen, :, :]                      # Pixelzeile 0 ist unten
    lin = np.where(teil <= 0.04045, teil / 12.92, ((teil + 0.055) / 1.055) ** 2.4)
    lum = 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]
    hintergrund = float(np.median(lum))
    schrift = float(np.percentile(lum, 99.5))
    return (schrift + 0.05) / (hintergrund + 0.05), hintergrund, schrift


def _sha256(pfad):
    import hashlib
    h = hashlib.sha256()
    with open(pfad, "rb") as f:
        for stueck in iter(lambda: f.read(1 << 20), b""):
            h.update(stueck)
    return h.hexdigest()


def sunpos_fassung():
    """Fassung der Erweiterung Sun Position als Text, oder None."""
    try:
        import addon_utils
        for m in addon_utils.modules():
            if "sun_position" in m.__name__:
                return ".".join(str(x) for x in m.bl_info.get("version", ()))
    except Exception:
        pass
    return None


def skript_herkunft():
    """Welcher Stand des Skripts läuft: SHA-256 der Datei, Commit, ungespeicherte Änderung.
    Läuft der Text nicht aus einer Datei (kein __file__), ist der Stand nicht belegt."""
    import subprocess
    info = {"datei": None, "sha256": None, "git_commit": None, "git_sauber": None,
            "text_ungespeichert": None, "einstellungen_von_aussen": _VON_AUSSEN}
    pfad = globals().get("__file__")
    if not pfad or not os.path.isfile(pfad):
        return info
    pfad = os.path.abspath(pfad)
    info["datei"] = os.path.basename(pfad)
    info["sha256"] = _sha256(pfad)
    for t in bpy.data.texts:
        if t.filepath and os.path.abspath(bpy.path.abspath(t.filepath)) == pfad:
            info["text_ungespeichert"] = bool(t.is_dirty)
    try:
        ordner = os.path.dirname(pfad)
        c = subprocess.run(["git", "-C", ordner, "rev-parse", "--short", "HEAD"],
                           capture_output=True, text=True, timeout=10)
        if c.returncode == 0:
            info["git_commit"] = c.stdout.strip()
            s = subprocess.run(["git", "-C", ordner, "status", "--porcelain", "--", pfad],
                               capture_output=True, text=True, timeout=10)
            info["git_sauber"] = (s.returncode == 0 and not s.stdout.strip())
    except Exception:
        pass
    return info


def protokoll_schreiben(pfad_bild, daten):
    with open(os.path.splitext(pfad_bild)[0] + "_protokoll.json", "w", encoding="utf-8") as f:
        json.dump(daten, f, ensure_ascii=False, indent=1, default=str)


def bild_ausgeben(szene, ordner, sonne, sonnenstand, urteil_ok, bericht):
    """Prüft alle Bedingungen, rendert, brennt Vermerk und Hinweiszeile ein,
    misst Kontrast und schreibt das Render-Protokoll. Gibt den Bildpfad oder None."""
    paket = json_lesen(ordner, "paket.json", pflicht=False)
    objekte, kopf = obj_lesen(ordner)
    sammlung = sammlung_holen(szene)
    frei, staffage, farbe, fremde, fehler = frei_gesetzt(szene, objekte, sammlung)
    farb_gruende = farbstimmung_erkennen(szene)
    assets_genutzt, a_fehler, render_dateien = assets_pruefen(szene, objekte, sammlung)
    e_fehler, eigen_gruppen = eigen_pruefen(szene)
    i_fehler, n_importmarken = importmarken_pruefen(szene)
    a_fehler += e_fehler + i_fehler
    fehler += a_fehler
    nennung_pflicht, nennung_frei = urhebernennung(assets_genutzt)
    if farb_gruende:
        farbe = True          # vom Skript erkannt, nicht vom Menschen gemeldet
    himmel = himmelsbild(szene)
    bausteine, f2 = hinweis_bausteine(paket, objekte, kopf, frei, staffage, farbe, himmel)
    fehler += f2
    # #210 (c): das Feld ist die Quelle, die Lizenzzeile die Gegenprobe (B13: gleich, nicht „oder“)
    feld = paket.get("erfunden") if paket else None
    text_erfunden = ist_erfunden(kopf)
    if feld not in ("ja", "nein"):
        fehler.append("paket.json: Feld 'erfunden' fehlt oder ist nicht ja/nein (%r)" % (feld,))
    elif (feld == "ja") != text_erfunden:
        fehler.append("paket.json: erfunden ist %r, aber die Lizenzzeile im OBJ-Kopf sagt %s"
                      % (feld, "erfunden" if text_erfunden else "nicht erfunden"))
    erfunden = feld == "ja" and text_erfunden
    vermerk = VERMERK_ERFUNDEN if erfunden else VERMERK_WERKSTATT
    bericht += ["", "BILDHINWEIS (aus dem Paket und der Szene)", "Vermerk: " + vermerk]
    bericht += ["  - " + z for z in bausteine]
    if not erfunden:
        bericht.append("Kein erfundener Datensatz: Werkstattbild, nie nach außen (#139).")
    if not AUSGEBEN:
        bericht.append("AUSGEBEN ist aus: kein Bild gerendert.")
        return None
    if not urteil_ok:
        fehler.append("die Sonnen- bzw. Kameraprüfung ist nicht OK")
    if szene.camera is None:
        fehler.append("keine Kamera in der Szene")
    sonnenobj = bpy.data.objects.get(SONNE_NAME)
    t_himmel = __import__("time").time()
    if sonnenobj is None:
        himmel_abw, himmel_text, himmel_messbar = None, "keine Firn-Sonne in der Szene", False
    else:
        himmel_abw, himmel_text, himmel_messbar = himmel_messen(szene, sonnenobj)
    laufzeit = {"himmel_messen": round(__import__("time").time() - t_himmel, 1)}
    if not himmel_messbar:
        fehler.append("Himmel nicht messbar: %s" % himmel_text)
    bericht.append("Himmel gegen Firn-Sonne: %s%s" % (
        "%.2f Grad (Grenze %.1f Grad), " % (himmel_abw, HIMMEL_TOLERANZ_GRAD) if himmel_abw is not None else "",
        himmel_text))
    ohne_mez = uhrzeiten_ohne_mez(bericht)
    if ohne_mez:
        fehler.append("Uhrzeit ohne „MEZ“ im Bericht (#230): %s" % ohne_mez[0].strip()[:80])
    if himmel_abw is not None and himmel_abw > HIMMEL_TOLERANZ_GRAD:
        fehler.append("Die Sonne im Himmel steht %.1f Grad neben der Firn-Sonne (Grenze %.1f Grad): "
                      "Himmelslicht und Schatten passen nicht zusammen" % (himmel_abw, HIMMEL_TOLERANZ_GRAD))
    if fehler:
        bericht += ["", "KEIN BILD AUSGEGEBEN:"] + ["- " + f for f in fehler]
        return None
    r = szene.render
    hoehe_px = r.resolution_y * r.resolution_percentage / 100.0
    for wofuer, anteil in (("Vermerk", SCHRIFT_ANTEIL), ("Hinweiszeile", SCHRIFT_ANTEIL_HINWEIS)):
        if anteil * hoehe_px < SCHRIFT_MIN_PX:
            fehler.append("%s hätte %.1f px Großbuchstabenhöhe (< %d px); Bild größer rechnen, "
                          "die Schrift wird nicht kleiner" % (wofuer, anteil * hoehe_px, SCHRIFT_MIN_PX))
    if fehler:
        bericht += ["", "KEIN BILD AUSGEGEBEN:"] + ["- " + f for f in fehler]
        return None
    ohne_gamma = not KONVERGENZ_AKTIV
    if ohne_gamma:
        bericht.append("Die Sonnenprüfung lief gegen das Soll OHNE Meridiankonvergenz (#155 aus): "
                       "dieses Bild ist kein Stufe-A-Bild.")
    kamera = szene.camera
    ziel = os.path.expanduser(BILD_ORDNER) if BILD_ORDNER else ordner
    name = (PRAEFIX_ERFUNDEN if erfunden else PRAEFIX_WERKSTATT) + BILD_NAME
    if ohne_gamma:
        name += "_ohne-gamma"
    pfad = os.path.join(ziel, name + ".png")
    zeilen = [vermerk, " · ".join(bausteine)]
    objs, band_anteil, gebrochen = vermerk_einblenden(szene, kamera, zeilen,
                                                      [SCHRIFT_ANTEIL, SCHRIFT_ANTEIL_HINWEIS])
    alt = {"use_stamp": r.use_stamp, "use_stamp_note": r.use_stamp_note,
           "stamp_note_text": r.stamp_note_text, "use_stamp_filename": r.use_stamp_filename}
    try:
        # Wortlaut auch im Textfeld der Bilddatei (Metadaten, nicht eingebrannt)
        r.use_stamp = False
        r.use_stamp_note = False      # Blender kürzt die Notiz und schreibt Latin-1; siehe png_texte_schreiben
        r.use_stamp_filename = False  # sonst steht der lokale Pfad der .blend (mit Benutzername) in der PNG
        r.image_settings.file_format = "PNG"
        t_render = __import__("time").time()
        bpy.ops.render.render(write_still=False)
        laufzeit["render"] = round(__import__("time").time() - t_render, 1)
        bpy.data.images["Render Result"].save_render(pfad)
        png_texte_schreiben(pfad, [
            ("Description", vermerk + " · " + " · ".join(bausteine)),
            ("Copyright", "Urheber: " + "; ".join(nennung_pflicht) if nennung_pflicht
             else "Keine Namensnennung erforderlich (nur CC0-Assets)"),
            ("Source", "Firn Render-Skript Fassung %s; Begleitdatei _urheber.txt und _protokoll.json"
             % FASSUNG)])
    finally:
        r.use_stamp, r.use_stamp_note, r.stamp_note_text = (alt["use_stamp"], alt["use_stamp_note"],
                                                            alt["stamp_note_text"])
        r.use_stamp_filename = alt["use_stamp_filename"]
        for o in objs:
            bpy.data.objects.remove(o, do_unlink=True)
    kontrast, l_band, l_schrift = kontrast_messen(pfad, band_anteil)
    ok_kontrast = kontrast >= KONTRAST_MIN
    verworfen_grund = None
    if not ok_kontrast:
        verworfen_grund = "Kontrast %.2f:1 unter %.1f:1" % (kontrast, KONTRAST_MIN)
        verworfen = os.path.join(ziel, "VERWORFEN_" + os.path.basename(pfad))
        os.replace(pfad, verworfen)
        pfad = verworfen
    sp_fassung = sunpos_fassung()
    if sp_fassung != SUNPOS_GEMESSEN:
        bericht.append("HINWEIS: Sun Position %s; das Vorzeichen ist an %s gemessen. "
                       "Die Prüfung am Lauf entscheidet." % (sp_fassung, SUNPOS_GEMESSEN))
    bericht += ["", "BILD: " + pfad,
                "Schrift: Vermerk %.0f px, Hinweiszeile %.0f px Großbuchstabenhöhe (Minimum %d px)"
                % (SCHRIFT_ANTEIL * hoehe_px, SCHRIFT_ANTEIL_HINWEIS * hoehe_px, SCHRIFT_MIN_PX),
                "Kontrast Schrift/Band gemessen: %.1f:1 (%s, Minimum %.1f:1)"
                % (kontrast, "OK" if ok_kontrast else "ZU NIEDRIG, Bild verworfen", KONTRAST_MIN),
                "Band: %.0f %% der Bildhöhe%s" % (band_anteil * 100, "  WARNUNG: über %.0f %%, Bild größer "
                                                   "rechnen statt kürzen" % (BAND_WARNUNG * 100)
                                                   if band_anteil > BAND_WARNUNG else "")]
    assets = []
    for o in szene.objects:
        merk = {k: o[k] for k in o.keys() if k in ("lizenz", "quelle", "herkunft", "grund")}
        if merk:
            assets.append({"objekt": o.name, **merk})
    bilder = sorted({os.path.basename(bpy.path.abspath(i.filepath)) for i in bpy.data.images
                     if i.filepath and i.users})
    dateien = {}
    for n in ("modell.obj", "modell.mtl", "sonne.json", "kameras.json", "paket.json", "rendern.md"):
        p = os.path.join(ordner, n)
        if os.path.isfile(p):
            dateien[n] = _sha256(p)
    cyc = getattr(szene, "cycles", None)
    vs = szene.view_settings
    t_lage = __import__("time").time()
    lage = kamera_lage(szene, kamera, sammlung, objekte)
    laufzeit["sichtbarkeit"] = round(__import__("time").time() - t_lage, 1)
    skript = skript_herkunft()
    skript_belegt = bool(skript["sha256"]) and not skript["text_ungespeichert"]
    if not skript_belegt:
        bericht.append("HINWEIS: Stand des Skripts nicht belegt (keine Datei oder ungespeicherte "
                       "Änderung im Text-Editor): kein Stufe-A-Bild.")
    stufe_a = bool(erfunden and not ohne_gamma and ok_kontrast and skript_belegt)
    urheber_datei = os.path.splitext(pfad)[0] + "_urheber.txt"
    with open(urheber_datei, "w", encoding="utf-8") as f:
        f.write("Urhebernennung zum Bild %s\n\n" % os.path.basename(pfad))
        f.write("Namensnennung erforderlich:\n" + ("".join("- %s\n" % z for z in nennung_pflicht)
                                                  or "- keine\n"))
        f.write("\nWeitere verwendete Assets (CC0, Nennung freiwillig):\n"
                + ("".join("- %s\n" % z for z in nennung_frei) or "- keine\n"))
    ungeprueft = [e.get("id") for e in assets_genutzt
                  if LIZENZEN.get(e.get("lizenz"), ("", True))[1] and not modellseite_belegt(e)]
    ohne_zuordnung = objekte_ohne_zuordnung(szene, objekte, sammlung)
    # „nach außen technisch möglich“ ist keine Freigabe (Auflage Chat 01, 29.11.2026). Bei einem
    # echten Flurstück immer nein, gleich wie der Rest aussieht.
    aussen_maengel = ((["echtes Flurstück (erfunden: nein), #139"] if not erfunden else [])
                      + ([] if stufe_a else ["kein Stufe-A-Bild"])
                      + ([] if skript["git_sauber"] is True else
                         ["Skript nicht sauber committet (git_sauber %s)" % skript["git_sauber"]])
                      + (["Lizenz an der Modellseite nicht gelesen: %s" % ", ".join(ungeprueft)]
                         if ungeprueft else [])
                      # #233 (Chat 01, 29.11.2026): neutral ist die Vorgabe für alles, was nach außen
                      # gehen könnte; eine farbige Sonne macht das Bild zum Werkstattbild.
                      + ["%s: nicht neutral, Werkstattbild (#233)" % g for g in farb_gruende
                         if g.startswith("Sonnenfarbe")])
    if stufe_a and skript["git_sauber"] is not True:
        bericht.append("HINWEIS: Stufe A, aber Skript nicht sauber committet: nicht nach außen "
                       "(Bedingung Chat 01, 29.11.2026).")
    protokoll_schreiben(pfad, {
        "format": "firn-render-protokoll", "skript_fassung": FASSUNG, "skript": skript,
        "erzeugt": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "blender": bpy.app.version_string, "sun_position": sp_fassung,
        "vorzeichen_gemessen_an_sun_position": SUNPOS_GEMESSEN,
        "bild": os.path.basename(pfad), "verworfen_grund": verworfen_grund,
        "vermerk": vermerk, "hinweiszeile": bausteine, "eingebrannt_zeilen": gebrochen,
        "erfunden": erfunden, "erfunden_quelle": "feld, gegen Lizenzzeile geprüft",
        "paket_json": paket, "paket_dateien_sha256": dateien,
        "sonne": sonnenstand,
        "konvergenz": {"aktiv": KONVERGENZ_AKTIV, "vorzeichen": NORDWINKEL_VORZEICHEN,
                       "formel_grad": konvergenz_formel(float(sonne["breite_grad"]),
                                                        float(sonne["laenge_grad"])),
                       "nordwinkel_grad": sonne.get("nordwinkel_grad")},
        "kamera": {"name": kamera.name, "ort": list(kamera.location),
                   "drehung_grad": [math.degrees(a) for a in kamera.rotation_euler],
                   "brennweite_mm": kamera.data.lens, "shift": [kamera.data.shift_x, kamera.data.shift_y],
                   "herkunft": kamera.get("herkunft", ""), **lage},
        "render": {"engine": r.engine, "aufloesung": [r.resolution_x, r.resolution_y,
                                                      r.resolution_percentage],
                   "samples": (getattr(cyc, "samples", None) if r.engine == "CYCLES"
                               else getattr(getattr(szene, "eevee", None), "taa_render_samples", None)),
                   "seed": getattr(cyc, "seed", None) if r.engine == "CYCLES" else None,
                   "view_transform": vs.view_transform, "look": vs.look, "exposure": vs.exposure},
        "frei_gesetzt": frei, "staffage": staffage, "farbstimmung": farbe, "himmelsbild": himmel,
        "farbstimmung_gruende": farb_gruende,
        "himmel": {"abweichung_grad": None if himmel_abw is None else round(himmel_abw, 3),
                   "toleranz_grad": HIMMEL_TOLERANZ_GRAD, "messung": himmel_text,
                   "messbar": himmel_messbar, "min_hoehe_grad": HIMMEL_MIN_HOEHE_GRAD,
                   "mit_sonne_gefuehrt": HIMMEL_MIT_SONNE, "licht": himmelsbild_licht(szene)},
        "fremde_objekte": len(fremde), "assets_mit_herkunft": assets, "bilddateien": bilder,
        "messung": {"kontrast": round(kontrast, 2), "kontrast_ok": ok_kontrast,
                    "leuchtdichte_band": l_band, "leuchtdichte_schrift": l_schrift,
                    "schrift_px_vermerk": SCHRIFT_ANTEIL * hoehe_px,
                    "schrift_px_hinweis": SCHRIFT_ANTEIL_HINWEIS * hoehe_px,
                    "band_anteil": band_anteil},
        "sonnenpruefung_ohne_gamma": ohne_gamma,
        "stufe_a": stufe_a,
        "nach_aussen_technisch_moeglich": not aussen_maengel,
        "nach_aussen_technisch_maengel": aussen_maengel,
        "nach_aussen_hinweis": ("Nur technisch, keine Freigabe: ob ein Bild hinausgeht, entscheidet "
                                "#187; ein Bild vom echten Flurstück nie (#139)."),
        "urhebernennung": nennung_pflicht, "urhebernennung_freiwillig": nennung_frei,
        "urheber_datei": os.path.basename(urheber_datei),
        "assets_register": assets_genutzt,
        "render_bilddateien_anzahl": len(render_dateien),
        "objekte_ohne_zuordnung": {"anzahl": len(ohne_zuordnung), "beispiele": ohne_zuordnung[:10]},
        "eigen_gekennzeichnet": eigen_gruppen,
        "importerkennung": ("Marke firn_import an %d sichtbaren Objekten und Namensmuster" % n_importmarken[0]
                            if n_importmarken[0] else
                            "nur Namensmuster: ein umbenannter Import ohne Marke wird nicht erkannt"),
        "importmarken": {"sichtbar": n_importmarken[0], "ausgeblendet": n_importmarken[1],
                         "zaehlregel": "sichtbar = hide_render aus; ausgeblendete Vorlagen getrennt"},
        "lizenzseiten": lizenzseiten_stand(assets_genutzt),
        "laufzeit_s": laufzeit,
    })
    return pfad


# ----------------------------------------------------------------------------
# Hauptprogramm
# ----------------------------------------------------------------------------
def hauptprogramm():
    bericht = ["FIRN RENDER-SETUP", "=" * 60]
    fehler = []
    szene = bpy.context.scene

    ordner = paket_ordner()
    sonne = json_lesen(ordner, "sonne.json")
    kameras = json_lesen(ordner, "kameras.json", pflicht=False)
    bericht.append("Paketordner: %s" % ordner)

    if STICHTAG not in sonne["stichtage"]:
        raise ValueError("STICHTAG '%s' unbekannt. Möglich: %s"
                         % (STICHTAG, ", ".join(sonne["stichtage"])))
    gewaehlt = None
    for st in sonne["stichtage"][STICHTAG]["stunden"]:
        if abs(st["uhrzeit_mez"] - UHRZEIT) < 1e-6:
            gewaehlt = st
    if gewaehlt is None:
        moeglich = ", ".join(str(s["uhrzeit_mez"]) for s in sonne["stichtage"][STICHTAG]["stunden"])
        raise ValueError("UHRZEIT %s unbekannt. Möglich: %s" % (UHRZEIT, moeglich))

    # --- Hinweise auf Abweichung vom Paketvertrag ---
    if not KONVERGENZ_AKTIV and float(sonne["nordwinkel_grad"]) != 0.0:
        bericht.append("WARNUNG: Nordwinkel ist nicht 0. Die Prüfung der Lichtrichtung "
                       "nimmt Norden = +Y an und ist dann nicht aussagekräftig.")

    # --- Szene vorbereiten ---
    sammlung = sammlung_holen(szene)
    sonnenobj = sonnenobjekt_holen(sammlung)
    sp = getattr(szene, "sun_pos_properties", None)
    if sp is None:
        bericht += ["", "FEHLER: Sun Position ist nicht aktiv.",
                    "Einstellungen -> Erweiterungen -> 'Sun Position' installieren/aktivieren,",
                    "danach das Skript erneut starten."]
        bericht_schreiben(bericht)
        popup("Sun Position fehlt", ["Erweiterung aktivieren, dann erneut starten."], "ERROR")
        return

    standort_setzen(sp, sonne, sonnenobj, fehler)
    hinweise = []
    refraktion_setzen(sp, hinweise)
    bericht += ["", "SONNE",
                "Ort: %.5f N, %.5f O   Zeitzone: UTC%+.0f (%s)"
                % (sonne["breite_grad"], sonne["laenge_grad"],
                   sonne["zeitzone_stunden"], sonne["zeitangabe"]),
                "Nordwinkel: %s Grad   Quelle: %s" % (sonne["nordwinkel_grad"], sonne["quelle"]),
                "Genauigkeit laut Paket: %s" % sonne["genauigkeit"]]
    bericht += hinweise
    k_zeilen, k_fehler = konvergenz_pruefen(sonne)
    bericht += k_zeilen
    fehler += k_fehler

    # --- Prüfung aller Stichtage und Uhrzeiten ---
    zeilen_pruefung = []
    anzahl = 0
    abweichend = 0
    max_abw = 0.0
    kombinationen = []
    if ALLE_PRUEFEN:
        for schluessel, tag in sonne["stichtage"].items():
            for st in tag["stunden"]:
                kombinationen.append((schluessel, tag["datum"], st))
    else:
        kombinationen.append((STICHTAG, sonne["stichtage"][STICHTAG]["datum"], gewaehlt))

    kopf = "%-20s %-5s | %-14s | %-16s | %s" % (
        "Stichtag", "MEZ", "Soll Az/Höhe", "Add-on Az/Höhe", "Lichtrichtung")
    zeilen_pruefung += ["", "PRÜFUNG: Tabelle des Werkzeugs gegen Blender", kopf, "-" * len(kopf)]
    for schluessel, datum, st in kombinationen:
        zeit_setzen(sp, datum, st["uhrzeit_mez"], fehler)
        soll = richtung_zur_sonne(st["azimut_grad"] - gitterdrehung(sonne), st["hoehe_grad"])
        ist = lichtrichtung_zur_sonne(sonnenobj)
        abw = winkel_zwischen(soll, ist)
        el_a, az_a = addon_werte_lesen(sp)
        if el_a is None:
            addon_txt = "n/a"
        else:
            addon_txt = "%5.1f / %5.1f" % (az_a, el_a)
        ok = abw <= TOLERANZ_GRAD
        anzahl += 1
        max_abw = max(max_abw, abw)
        if not ok:
            abweichend += 1
        marke = "" if st.get("ueber_horizont", True) else "  (unter Horizont)"
        zeilen_pruefung.append("%-20s %4.0f  | %5.1f / %5.1f | %-16s | %4.2f Grad  %s%s" % (
            schluessel, st["uhrzeit_mez"], st["azimut_grad"], st["hoehe_grad"],
            addon_txt, abw, "OK" if ok else "ABWEICHUNG", marke))

    # --- gewählten Stand zum Schluss einstellen ---
    zeit_setzen(sp, sonne["stichtage"][STICHTAG]["datum"], UHRZEIT, fehler)
    n_himmel = himmel_an_sonne(szene, sonnenobj)
    if n_himmel:
        zeilen_pruefung.append("Himmeltextur auf den Sonnenstand gesetzt (%d Knoten)" % n_himmel)
    bericht += zeilen_pruefung
    bericht += ["",
                "Eingestellt: %s, %s, %s  (Soll: Azimut %.1f, Höhe %.1f)"
                % (STICHTAG, sonne["stichtage"][STICHTAG]["datum"],
                   zeit_text(sonne["stichtage"][STICHTAG]["datum"], UHRZEIT),
                   gewaehlt["azimut_grad"], gewaehlt["hoehe_grad"]),
                "Geprüft: %d Kombinationen, grösste Abweichung der Lichtrichtung: %.2f Grad "
                "(Toleranz %.1f Grad)" % (anzahl, max_abw, TOLERANZ_GRAD)]

    # --- Kameras ---
    kamera_zeilen = []
    if kameras is None:
        kamera_zeilen += ["", "KAMERAS", "kameras.json nicht gefunden, übersprungen."]
    else:
        angelegt = kameras_anlegen(kameras, sammlung)
        kasten, n_entwurf = entwurf_box()
        kamera_zeilen += ["", "KAMERAS (%d angelegt)" % len(angelegt),
                          "Befund des Werkzeugs: %s" % kameras.get("befund", "-")]
        kopien = modellkopien()
        if len(kopien) > 1:
            kamera_zeilen.append("WARNUNG: mehrfach vorhanden: %s. Das Paket wurde "
                                 "vermutlich mehrfach importiert. Alte Kopie löschen."
                                 % ", ".join(kopien))
        elif len(kopien) == 1:
            kamera_zeilen.append("Modellobjekt: %s" % kopien[0])
        for obj, sp_, info in angelegt:
            zeile = "- %s" % obj.name
            if kasten is not None:
                im = punkt_im_kasten(Vector(sp_["blick_auf"]), kasten)
                zeile += "  | Blickpunkt im Entwurf: %s" % ("ja" if im else "NEIN, Achsen/Import prüfen")
            kamera_zeilen.append(zeile)
            if info:
                kamera_zeilen.append("    %s" % info)
            if sp_.get("hinweis"):
                kamera_zeilen.append("    Hinweis: %s" % sp_["hinweis"])
        if kasten is None:
            kamera_zeilen.append("Weder Objekt noch Material 'entwurf' gefunden, "
                                 "Lageprüfung übersprungen.")
        if KAMERA:
            gew = bpy.data.objects.get(KAMERA)
            if gew is None or gew.type != "CAMERA":
                fehler.append("KAMERA '%s' gibt es nicht als Kamera in der Szene" % KAMERA)
            elif not str(gew.get("herkunft", "")).strip():
                fehler.append("KAMERA '%s' hat keine Eigenschaft 'herkunft'" % KAMERA)
            else:
                szene.camera = gew
                kamera_zeilen.append("Gewählt: %s (%s)" % (gew.name, gew["herkunft"]))
        elif angelegt:
            szene.camera = angelegt[0][0]
    bericht += kamera_zeilen

    # --- Fehler und Urteil ---
    if fehler:
        bericht += ["", "FEHLER BEIM SETZEN (Add-on-Felder passen evtl. nicht zur Version):"]
        bericht += ["- %s" % f for f in fehler]

    bericht += ["", "WAS DIESER BERICHT NICHT PRÜFT:",
                "- ob Norden im Paket wirklich +Y ist (Vorgabe des Werkzeugs, nicht gemessen;"
                " mit KONVERGENZ_AKTIV: Gitter, Versatz geprüft wie oben)",
                "- Schattenwurf: dafür oben im 3D-Fenster auf 'Gerendert' schalten",
                "- ob Sun Position selbst richtig rechnet: verglichen werden zwei Rechnungen, keine Referenz"]

    if fehler:
        urteil = ("FEHLER", "ERROR")
    elif abweichend:
        urteil = ("ABWEICHUNG", "ERROR")
    else:
        urteil = ("OK", "CHECKMARK")
    stand = {"stichtag": STICHTAG, "uhrzeit_mez": UHRZEIT,
             "datum": sonne["stichtage"][STICHTAG]["datum"],
             "zeit_text": zeit_text(sonne["stichtage"][STICHTAG]["datum"], UHRZEIT),
             "soll_azimut": gewaehlt["azimut_grad"],
             "soll_hoehe": gewaehlt["hoehe_grad"], "lichtrichtung": list(lichtrichtung_zur_sonne(sonnenobj)),
             "groesste_abweichung_grad": max_abw}
    bild_ausgeben(szene, ordner, sonne, stand, urteil[0] == "OK", bericht)
    bericht.insert(2, "ERGEBNIS: %s (%d von %d Kombinationen innerhalb %.1f Grad)"
                   % (urteil[0], anzahl - abweichend, anzahl, TOLERANZ_GRAD))
    bericht_schreiben(bericht)
    popup("Firn Render-Setup: " + urteil[0],
          ["%d/%d Sonnenstände stimmen (max. %.2f Grad)" % (anzahl - abweichend, anzahl, max_abw),
           "Details: Textfenster '%s'" % BERICHT_NAME], urteil[1])


try:
    hauptprogramm()
except Exception as exc:
    bericht_schreiben(["FIRN RENDER-SETUP", "FEHLER: %s" % exc])
    popup("Firn Render-Setup: Fehler", [str(exc)[:80]], "ERROR")
    raise
