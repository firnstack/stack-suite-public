# -*- coding: utf-8 -*-
"""
Musterweg-Szene als Skript (Chat 16, #221). Erfundener Demo-Datensatz, K1.

Baut die Szene der abgenommenen Beispielbilder (Gründer, 28.11.2026) aus dem Renderpaket
und einer lokalen Asset-Bibliothek neu auf: gleiche Eingaben, gleiche Szene. Danach rendert
firn_render_setup.py wie gewohnt (Sonne, Prüfungen, Vermerk, Protokoll).

Was hier steht, ist frei gesetzt (Fassade, Begrünung, Wege, Staffage, Himmel, Kameras) und
wird im Bild so benannt. An der Geometrie des Pakets ändert das Skript nichts.

Voraussetzungen
- Blender 5.2 mit LEERER Datei (Datei → Neu → Allgemein, dann alles löschen, oder
  bpy.ops.wm.read_homefile(use_empty=True)). Das Skript bricht ab, wenn Objekte da sind.
- PAKET_ORDNER: entpacktes Renderpaket des Musterwegs (Vorführlauf, erfunden: ja).
- ASSET_ORDNER: Bibliothek mit einer .blend je Asset (Texturen eingepackt), NICHT im Repo.
  Inhalt und Herkunft stehen in REGISTER unten; die Lizenzen sind CC0 oder CC BY 4.0.
  Wer die Bibliothek neu baut: Assets über die Quelle (url) laden und als Sammlung
  ASSET_<schluessel> in <schluessel>.blend speichern.

Kennzeichnung: Eigene Objekte tragen 'firn_eigen' (hier gesetzt, nie von Hand), jedes aus der
Bibliothek geholte Objekt 'firn_import' = Asset-id (firn_import.py). Zufall nur mit festen
Startwerten: zwei Läufe ergeben dieselbe Szene.

Aufruf wie firn_render_setup.py: Datei im Text-Editor öffnen und ausführen, oder von außen
mit FIRN_EINSTELLUNGEN = {"PAKET_ORDNER": ..., "ASSET_ORDNER": ...}.
"""
import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Vector

PAKET_ORDNER = ""
ASSET_ORDNER = ""
WERKSTATT_SONNENFARBE = None   # None = neutral (Vorgabe, #233). Nur für Werkstattbilder, z. B. (1.0, 0.86, 0.70):
                               # dann legt das Skript die Sonne mit dieser Farbe an; das Render-Skript meldet
                               # sie als Farbstimmung. Für Bilder, die nach außen gehen könnten: None.

_VON_AUSSEN = dict(globals().get("FIRN_EINSTELLUNGEN") or {})
for _k, _v in _VON_AUSSEN.items():
    if not (_k.isupper() and _k in globals()):
        raise ValueError("FIRN_EINSTELLUNGEN: unbekannte Einstellung %r" % (_k,))
    globals()[_k] = _v

FASSUNG = "2"
GH = 3.0            # Geschosshöhe laut rendern.md des Pakets
BALKON_T = 1.6      # Annahme
SOCKEL_UNTEN = 8.0  # Sockel reicht so weit unter den Fußpunkt (Talseite sichtbar)

# Ein Eintrag je Asset. 'datei' liegt in ASSET_ORDNER und enthält die Sammlung ASSET_<datei>
# (für Material und Bild: den Datenblock 'vorlage').
# bibliothek_sha256 (#233 b): mit `shasum -a 256 *.blend` über die Bibliothek gerechnet, Chat 16, 29.11.2026,
# nach dem Speichern der Bibliothek (Dateien vom 29.11.2026, 18:12 UTC); am 29.11.2026 abends neu gerechnet, gleich.
# Wer die Bibliothek neu baut, trägt die neuen Werte mit Datum hier ein. Geprüft wird vor dem ersten Import.
PH = "Poly Haven, Importmeldung BlenderMCP 28.11.2026"
REGISTER = [
    {"id": "polyhaven:tree_small_02", "datei": "polyhaven_tree_small_02", "bibliothek_sha256": "952a0cb12354cec7e141f28b47e3625fe649b739a2d40bb58c3f5534e084523b", "titel": "Tree Small 02",
     "urheber": "Rico Cilliers", "lizenz": "CC0-1.0", "url": "https://polyhaven.com/a/tree_small_02",
     "dateien": ["tree_small_02_*"], "objekte": ["Baum_*", "tree_small_02*"], "veraendert": "", "lizenz_quelle": PH},
    {"id": "polyhaven:shrub_01", "datei": "polyhaven_shrub_01", "bibliothek_sha256": "3b54c0322d914510f53c84351583c19681c978e8dbc52154474a6d6d50372a3a", "titel": "Shrub 01", "urheber": "Rico Cilliers",
     "lizenz": "CC0-1.0", "url": "https://polyhaven.com/a/shrub_01", "dateien": ["shrub_01_*"],
     "objekte": ["Strauch_*", "shrub_01*", "vf_hecke_strauch*", "vf_balkon_pflanze*"], "veraendert": "", "lizenz_quelle": PH},
    {"id": "polyhaven:leafy_grass", "datei": "polyhaven_leafy_grass", "bibliothek_sha256": "99c5be35712d0db9d8f7829314dd65a1fc05d4aa0d7a3298fd1cbb6d0c033e88", "vorlage": ("materials", "leafy_grass"),
     "titel": "Leafy Grass", "urheber": "Charlotte Baglioni", "lizenz": "CC0-1.0",
     "url": "https://polyhaven.com/a/leafy_grass", "dateien": ["leafy_grass_*"], "objekte": [], "veraendert": "",
     "lizenz_quelle": PH},
    {"id": "polyhaven:periwinkle_plant", "datei": "polyhaven_periwinkle_plant", "bibliothek_sha256": "0b25170b323091d0a905f2927e0f56b5c424818e3ea77928c5ea0f1b5c6949db", "titel": "Periwinkle Plant",
     "urheber": "Amal Kumar", "lizenz": "CC0-1.0", "url": "https://polyhaven.com/a/periwinkle_plant",
     "dateien": ["periwinkle_plant_*"], "objekte": ["periwinkle_plant*", "vf_blume*"], "veraendert": "", "lizenz_quelle": PH},
    {"id": "polyhaven:flower_gazania", "datei": "polyhaven_flower_gazania", "bibliothek_sha256": "30827a5f3ef3aa0e21f33fb5c59e90f191575d30433fd6b1f08e894637e8b430", "titel": "Flower Gazania",
     "urheber": "James Ray Cock, Jenelle van Heerden", "lizenz": "CC0-1.0", "url": "https://polyhaven.com/a/flower_gazania",
     "dateien": ["flower_gazania_*"], "objekte": ["flower_gazania*", "vf_blume*"], "veraendert": "", "lizenz_quelle": PH},
    {"id": "polyhaven:street_lamp_01", "datei": "polyhaven_street_lamp_01", "bibliothek_sha256": "11df46b1c761ca31804358d05e1f5f044910360e5d2d89e8b71570cd9f9b208e", "titel": "Street Lamp 01",
     "urheber": "Josh Dean", "lizenz": "CC0-1.0", "url": "https://polyhaven.com/a/street_lamp_01",
     "dateien": ["street_lamp_01_*"], "objekte": ["street_lamp_01*"], "veraendert": "", "lizenz_quelle": PH},
    {"id": "polyhaven:farm_field_puresky", "datei": "polyhaven_farm_field_puresky", "bibliothek_sha256": "65d6116c942f6f3bfe285908aad26348d2374b8542bfc6143d01c1c12e5c6357",
     "vorlage": ("images", "farm_field_puresky_4k"), "titel": "Farm Field (Pure Sky)",
     "urheber": "Dimitrios Savva, Jarod Guest", "lizenz": "CC0-1.0", "url": "https://polyhaven.com/a/farm_field_puresky",
     "dateien": ["farm_field_puresky_*"], "objekte": [], "veraendert": "", "lizenz_quelle": PH},
    {"id": "sketchfab:122a22d210234596ad23623588d0d166", "datei": "sketchfab_milano95", "bibliothek_sha256": "e556a722ad2e6e9417f163e76310a0b1eb5272d9af40bac972518f25022ba8de",
     "titel": "Milano '95 - Low poly model", "urheber": "Daniel Zhabotinsky (@DanielZhabotinsky)", "lizenz": "CC-BY-4.0",
     "url": "https://sketchfab.com/3d-models/milano-95-low-poly-model-122a22d210234596ad23623588d0d166",
     "dateien": ["Milano95_*", "UCB_*", "RB1c_*", "Numberplates_*", "Carbadges_*"],
     "objekte": ["Sketchfab_model", "Auto_2", "Milano95_*", "RootNode", "RootNode.002", "3df836bc*", "Object_*"],
     "veraendert": "skaliert und platziert", "lizenz_quelle": "Modellseite, gelesen 2026-11-29",
     "modellseite_gelesen_am": "2026-11-29", "modellseite_gelesen_von": "Claude (Chat 16), Abruf der Modellseite für den Gründer",
     "modellseite_wortlaut": "License: CC Attribution (Creative Commons Attribution), Link "
                             "http://creativecommons.org/licenses/by/4.0/; Beschreibung: „I unconditionally give you "
                             "permission to use this model at your discretion“"},
    {"id": "sketchfab:38c8c08eecd74911a90eb06e4236943d", "datei": "sketchfab_bicycle_parking", "bibliothek_sha256": "783986921d76e5a31abe805b80d66bff88c260f751b46e0b40d757616a38e669", "titel": "BICYCLE PARKING",
     "urheber": "ferofluid", "lizenz": "CC-BY-4.0",
     "url": "https://sketchfab.com/3d-models/bicycle-parking-38c8c08eecd74911a90eb06e4236943d", "dateien": ["MAIN_*"],
     "objekte": ["Sketchfab_model.001", "bic_main*", "RootNode.001", "e7a7d3a6*", "floor*"],
     "veraendert": "skaliert, platziert, Bodenplatte ausgeblendet", "lizenz_quelle": "Modellseite, gelesen 2026-11-29",
     "modellseite_gelesen_am": "2026-11-29", "modellseite_gelesen_von": "Claude (Chat 16), Abruf der Modellseite für den Gründer",
     "modellseite_wortlaut": "License: CC Attribution (Creative Commons Attribution), Link "
                             "http://creativecommons.org/licenses/by/4.0/"},
]

# Setzungen (frei gesetzt, im Bild benannt). Koordinaten im Paket, Meter.
BAEUME = [(14.5, -20.0, 8.5), (13.5, -12.0, 9.0), (13.0, 3.0, 9.5)]          # nur auf dem Grundstück (E4)
AUTOS = [(12.0, -27.4), (21.5, -27.4)]
FAHRRADSTAENDER = (-3.2, -20.3, 90.0, 1.0)                                     # x, y, Drehung, Zusatzmaßstab (Maßstab steckt in der Vorlage)
LATERNEN = [(4.0, -23.7), (24.0, -23.7)]
GEHWEG = (-60.0, 50.0, -26.0, -23.2)
ZUGANGSWEG = (0.1, 1.9, -23.2, -15.5)
HECKE = [(-15.6, -0.8), (2.8, 15.6)]                                           # x-Bereiche bei y = -22
KAMERAS = {
    "Studie_Musterweg_W": ((-25.0, -29.5, -1.1), (96.01, 0.0, -50.194), 20.0, 0.02,
                           "gesetzt (Werkstatt Chat 16): Straße westlich, Augenhöhe"),
    "Studie_Musterweg_SW": ((-20.0, -34.0, -1.27), (90.0, 0.0, -41.186), 24.0, 0.1,
                            "gesetzt (Werkstatt Chat 16): Straße südwestlich, Augenhöhe"),
}
FREI_GESETZT = ("Fassade, Fenster, Balkone, Sockelverkleidung, Bepflanzung, Blumenbeete, Balkonpflanzen, "
                "Hecke, Wege, Bäume auf dem Grundstück")

D = bpy.data
sc = bpy.context.scene
sys.path.insert(0, os.path.dirname(os.path.abspath(globals().get("__file__", "") or ".")))
import firn_import  # noqa: E402


# --------------------------------------------------------------------------- Hilfen
def _mat(name):
    m = D.materials.get(name) or D.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bs = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bs.outputs[0], out.inputs[0])
    return m, nt, bs


def _einfach(name, farbe, rauh=0.8, metall=0.0):
    m, nt, bs = _mat(name)
    bs.inputs["Base Color"].default_value = (*farbe, 1)
    bs.inputs["Roughness"].default_value = rauh
    bs.inputs["Metallic"].default_value = metall
    return m


def _farbe(name, farbe, rauh):
    m = D.materials.get(name)
    if m and m.use_nodes and m.node_tree.nodes.get("Principled BSDF"):
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (*farbe, 1)
        b.inputs["Roughness"].default_value = rauh


def _sammlung(name):
    c = D.collections.get(name) or D.collections.new(name)
    if c.name not in sc.collection.children:
        sc.collection.children.link(c)
    return c


def _eigen(o):
    o["firn_eigen"] = True
    return o


def _quader(name, lo, hi, m, col):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((lo[i] if v.co[i] < 0 else hi[i] for i in range(3)))
    me = D.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(m)
    o = D.objects.new(name, me)
    col.objects.link(o)
    return _eigen(o)


def _boden(x, y):
    g = D.objects["gelaende"]
    inv = g.matrix_world.inverted()
    ok, loc, _, _ = g.ray_cast(inv @ Vector((x, y, 300.0)), (inv.to_3x3() @ Vector((0, 0, -1.0))).normalized())
    return (g.matrix_world @ loc).z if ok else 0.0


def _grundstueck_ring():
    g = D.objects["grundstueck"]
    return [((g.matrix_world @ g.data.vertices[i].co).x, (g.matrix_world @ g.data.vertices[i].co).y)
            for i in g.data.polygons[0].vertices]


def _im_grundstueck(x, y, ring):
    ins = False
    for i in range(len(ring)):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % len(ring)]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            ins = not ins
    return ins


def _bibliothek_pfad(eintrag):
    pfad = os.path.join(os.path.expanduser(ASSET_ORDNER), eintrag["datei"] + ".blend")
    if not os.path.isfile(pfad):
        raise FileNotFoundError("Asset fehlt in ASSET_ORDNER: %s (Quelle: %s)" % (pfad, eintrag["url"]))
    return pfad


def bibliothek_pruefen():
    """#233 b: Jede Bibliotheksdatei muss ihrem Register-Hash entsprechen – geprüft, BEVOR ein Objekt
    entsteht (auch vor dem Paket). Eine Abweichung bricht ab: keine Szene, kein Bild."""
    import hashlib
    for eintrag in REGISTER:
        h = hashlib.sha256()
        with open(_bibliothek_pfad(eintrag), "rb") as f:
            for stueck in iter(lambda: f.read(1 << 20), b""):
                h.update(stueck)
        if h.hexdigest() != eintrag["bibliothek_sha256"]:
            raise ValueError("Bibliotheksdatei weicht vom Register ab (#233): %s – SHA-256 %s, erwartet %s. "
                             "Keine Szene, kein Bild." % (eintrag["datei"], h.hexdigest()[:16],
                                                          eintrag["bibliothek_sha256"][:16]))
    return len(REGISTER)


def _asset(eintrag):
    """Holt ein Asset aus der Bibliothek (Hash schon geprüft) und markiert alles Neue mit seiner id."""
    pfad = _bibliothek_pfad(eintrag)
    vorher = firn_import.vorher()
    if "vorlage" in eintrag:
        art, name = eintrag["vorlage"]
        with D.libraries.load(pfad, link=False) as (a, b):
            setattr(b, art, [name])
        firn_import.markieren(eintrag["id"], vorher)
        return getattr(D, art)[name]
    with D.libraries.load(pfad, link=False) as (a, b):
        b.collections = ["ASSET_" + eintrag["datei"]]
    c = b.collections[0]
    vorlagen = _sammlung("Vorlagen")
    for o in c.objects:
        vorlagen.objects.link(o)
        o.hide_render = True
        o.hide_viewport = True
    firn_import.markieren(eintrag["id"], vorher)
    return sorted(c.objects, key=lambda o: o.name)


def _kopie(vorlage, name, col, asset_id):
    o = D.objects.new(name, vorlage.data)
    col.objects.link(o)
    o["firn_import"] = asset_id
    return o


# --------------------------------------------------------------------------- Schritte
def paket_importieren():
    if len(D.objects):
        raise RuntimeError("Die Datei ist nicht leer (%d Objekte). Mit leerer Datei starten." % len(D.objects))
    ordner = os.path.expanduser(PAKET_ORDNER)
    bpy.ops.wm.obj_import(filepath=os.path.join(ordner, "modell.obj"), forward_axis="Y", up_axis="Z")
    return sorted(o.name for o in sc.objects)


def fassade():
    """Klinker im EG, vertikale Holzschalung darüber, Fenster, Sockel, Balkone an der Südseite."""
    col = _sammlung("Werkstatt")
    e = D.objects["entwurf"]
    vs = [e.matrix_world @ v.co for v in e.data.vertices]
    x0, x1 = min(v.x for v in vs), max(v.x for v in vs)
    y0, y1 = min(v.y for v in vs), max(v.y for v in vs)
    fuss = min(v.z for v in vs)
    wand = [p for p in e.data.polygons if abs(p.normal.z) < 0.1]
    traufe = max((e.matrix_world @ e.data.vertices[i].co).z for p in wand for i in p.vertices
                 if abs((e.matrix_world @ e.data.vertices[i].co).x - x0) < 0.01
                 and abs((e.matrix_world @ e.data.vertices[i].co).y - y0) < 0.01)
    ng = round((traufe - fuss) / GH)

    m, nt, bs = _mat("ws_wand")
    L = nt.links.new
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    L(tc.outputs["Object"], sep.inputs[0])
    add = nt.nodes.new("ShaderNodeMath")
    add.operation = "ADD"
    L(sep.outputs[0], add.inputs[0])
    L(sep.outputs[1], add.inputs[1])
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    L(add.outputs[0], comb.inputs[0])
    L(sep.outputs[2], comb.inputs[1])
    vek, z = comb.outputs[0], sep.outputs[2]
    s2 = nt.nodes.new("ShaderNodeSeparateXYZ")
    L(vek, s2.inputs[0])
    div = nt.nodes.new("ShaderNodeMath")
    div.operation = "DIVIDE"
    div.inputs[1].default_value = 0.14
    L(s2.outputs[0], div.inputs[0])
    fl = nt.nodes.new("ShaderNodeMath")
    fl.operation = "FLOOR"
    L(div.outputs[0], fl.inputs[0])
    fr = nt.nodes.new("ShaderNodeMath")
    fr.operation = "FRACT"
    L(div.outputs[0], fr.inputs[0])
    wn = nt.nodes.new("ShaderNodeTexWhiteNoise")
    wn.noise_dimensions = "1D"
    L(fl.outputs[0], wn.inputs["W"])
    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].color = (0.50, 0.37, 0.24, 1)
    cr.color_ramp.elements[1].color = (0.66, 0.51, 0.35, 1)
    L(wn.outputs["Value"], cr.inputs[0])
    lt = nt.nodes.new("ShaderNodeMath")
    lt.operation = "LESS_THAN"
    lt.inputs[1].default_value = 0.06
    L(fr.outputs[0], lt.inputs[0])
    holz = nt.nodes.new("ShaderNodeMix")
    holz.data_type = "RGBA"
    holz.inputs[7].default_value = (0.06, 0.04, 0.03, 1)
    L(lt.outputs[0], holz.inputs[0])
    L(cr.outputs[0], holz.inputs[6])
    br = nt.nodes.new("ShaderNodeTexBrick")
    br.offset = 0.5
    L(vek, br.inputs["Vector"])
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Brick Width"].default_value = 0.24
    br.inputs["Row Height"].default_value = 0.0713
    br.inputs["Mortar Size"].default_value = 0.011
    br.inputs["Color1"].default_value = (0.34, 0.12, 0.07, 1)
    br.inputs["Color2"].default_value = (0.22, 0.08, 0.05, 1)
    br.inputs["Mortar"].default_value = (0.55, 0.53, 0.5, 1)
    gt = nt.nodes.new("ShaderNodeMath")
    gt.operation = "GREATER_THAN"
    gt.inputs[1].default_value = fuss + GH - 0.15
    L(z, gt.inputs[0])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    L(gt.outputs[0], mix.inputs[0])
    L(br.outputs["Color"], mix.inputs[6])
    L(holz.outputs[2], mix.inputs[7])
    L(mix.outputs[2], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.8
    wm = m
    dm = _einfach("ws_dach", (0.10, 0.10, 0.11), 0.45, 0.6)
    namen = [mm.name for mm in e.data.materials]
    e.data.materials[namen.index("entwurf")] = wm
    e.data.materials[namen.index("entwurfdach")] = dm

    _quader("Sockel", (x0, y0, fuss - SOCKEL_UNTEN), (x1, y1, fuss + 0.01), wm, col)

    fm, nt, bs = _mat("ws_fenster")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["UV"], sep.inputs[0])

    def rand(sock, lo, hi):
        a = nt.nodes.new("ShaderNodeMath")
        a.operation = "LESS_THAN"
        a.inputs[1].default_value = lo
        nt.links.new(sock, a.inputs[0])
        b = nt.nodes.new("ShaderNodeMath")
        b.operation = "GREATER_THAN"
        b.inputs[1].default_value = hi
        nt.links.new(sock, b.inputs[0])
        c = nt.nodes.new("ShaderNodeMath")
        c.operation = "ADD"
        c.use_clamp = True
        nt.links.new(a.outputs[0], c.inputs[0])
        nt.links.new(b.outputs[0], c.inputs[1])
        return c
    fx = rand(sep.outputs[0], 0.06, 0.94)
    fy = rand(sep.outputs[1], 0.035, 0.965)
    s = nt.nodes.new("ShaderNodeMath")
    s.operation = "ADD"
    s.use_clamp = True
    nt.links.new(fx.outputs[0], s.inputs[0])
    nt.links.new(fy.outputs[0], s.inputs[1])
    glas = nt.nodes.new("ShaderNodeBsdfPrincipled")
    glas.inputs["Base Color"].default_value = (0.02, 0.025, 0.03, 1)
    glas.inputs["Roughness"].default_value = 0.03
    bs.inputs["Base Color"].default_value = (0.12, 0.12, 0.12, 1)
    bs.inputs["Roughness"].default_value = 0.5
    out = [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"][0]
    mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(s.outputs[0], mx.inputs[0])
    nt.links.new(glas.outputs[0], mx.inputs[1])
    nt.links.new(bs.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs[0])

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new()
    n = 0
    seiten = [((x0, y0), (x1, y0), Vector((0, -1, 0))), ((x1, y0), (x1, y1), Vector((1, 0, 0))),
              ((x1, y1), (x0, y1), Vector((0, 1, 0))), ((x0, y1), (x0, y0), Vector((-1, 0, 0)))]
    for (ax, ay), (bx, by), nrm in seiten:
        a = Vector((ax, ay, 0))
        b = Vector((bx, by, 0))
        laenge = (b - a).length
        d = (b - a) / laenge
        anz = max(1, int((laenge - 1.0) // 2.7))
        teil = laenge / anz
        breite = 1.4 if abs(nrm.y) > 0.5 else 1.1
        for k in range(ng):
            z0 = fuss + k * GH + (0.25 if k == 0 else 0.1)
            z1 = fuss + k * GH + 2.45
            for i in range(anz):
                mte = a + d * (teil * (i + 0.5)) + nrm * 0.02
                p0 = mte - d * breite / 2
                p1 = mte + d * breite / 2
                vv = [bm.verts.new((p0.x, p0.y, z0)), bm.verts.new((p1.x, p1.y, z0)),
                      bm.verts.new((p1.x, p1.y, z1)), bm.verts.new((p0.x, p0.y, z1))]
                f = bm.faces.new(vv)
                for lp, c in zip(f.loops, [(0, 0), (1, 0), (1, 1), (0, 1)]):
                    lp[uv].uv = c
                n += 1
    me = D.meshes.new("Fenster")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(fm)
    o = D.objects.new("Fenster", me)
    col.objects.link(o)
    _eigen(o)

    platte = _einfach("ws_balkonplatte", (0.62, 0.58, 0.52), 0.7)
    for k in range(1, ng):
        zz = fuss + k * GH
        _quader("Balkonplatte_%d" % k, (x0 + 0.6, y0 - BALKON_T, zz - 0.22), (x1 - 0.6, y0, zz), platte, col)
        _quader("Bruestung_%d" % k, (x0 + 0.6, y0 - BALKON_T, zz), (x1 - 0.6, y0 - BALKON_T + 0.05, zz + 1.0), wm, col)

    # Bestand warm getönt (unterscheidbar, E9), Nachbarn hell, Gelände gedämpft
    for name, farbe, rauh in (("bestand", (0.66, 0.47, 0.31), 0.85), ("bestanddach", (0.45, 0.30, 0.24), 0.85),
                              ("nachbarn", (0.66, 0.65, 0.63), 0.9), ("nachbardach", (0.52, 0.51, 0.50), 0.9),
                              ("gelaende_strasse", (0.09, 0.09, 0.095), 0.9), ("grundstueck", (0.22, 0.34, 0.12), 0.9)):
        _farbe(name, farbe, rauh)
    D.objects["grundstueck"].hide_render = True
    return {"fuss": fuss, "traufe": traufe, "geschosse": ng, "fenster": n, "x": (x0, x1), "y": (y0, y1)}


def wiese():
    """Gelände außerhalb des Grundstücks: Grün mit Rauschen (Farbe, keine Objekte)."""
    m = D.materials["gelaende"]
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    t = nt.nodes.new("ShaderNodeTexNoise")
    t.inputs["Scale"].default_value = 0.6
    t.inputs["Detail"].default_value = 6
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["Object"], t.inputs["Vector"])
    r = nt.nodes.new("ShaderNodeValToRGB")
    r.color_ramp.elements[0].color = (0.07, 0.13, 0.03, 1)
    r.color_ramp.elements[1].color = (0.34, 0.40, 0.15, 1)
    nt.links.new(t.outputs["Fac"], r.inputs["Fac"])
    nt.links.new(r.outputs["Color"], b.inputs["Base Color"])
    t2 = nt.nodes.new("ShaderNodeTexNoise")
    t2.inputs["Scale"].default_value = 40
    nt.links.new(tc.outputs["Object"], t2.inputs["Vector"])
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.3
    nt.links.new(t2.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    b.inputs["Roughness"].default_value = 0.95


def _streifen(name, x0, x1, y0, y1, schritt, m, col, dz):
    bm = bmesh.new()
    nx = max(1, int((x1 - x0) / schritt))
    ny = max(1, int((y1 - y0) / schritt))
    vs = [[bm.verts.new((x0 + (x1 - x0) * i / nx, y0 + (y1 - y0) * j / ny,
                         _boden(x0 + (x1 - x0) * i / nx, y0 + (y1 - y0) * j / ny) + dz))
           for j in range(ny + 1)] for i in range(nx + 1)]
    for i in range(nx):
        for j in range(ny):
            bm.faces.new((vs[i][j], vs[i + 1][j], vs[i + 1][j + 1], vs[i][j + 1]))
    me = D.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(m)
    o = D.objects.new(name, me)
    col.objects.link(o)
    return _eigen(o)


def gruen_und_wege(assets):
    col = _sammlung("Vorfeld")
    ring = _grundstueck_ring()
    # Wege
    _streifen("vf_gehweg", *GEHWEG, 1.0, _einfach("vf_gehweg", (0.55, 0.54, 0.51), 0.9), col, 0.04)
    _streifen("vf_zugangsweg", *ZUGANGSWEG, 0.6, _einfach("vf_weg", (0.68, 0.64, 0.57), 0.85), col, 0.05)
    # Rasen auf dem Grundstück (Poly-Haven-Textur, grün getönt)
    gras = assets["polyhaven:leafy_grass"]
    nt = gras.node_tree
    mp = [n for n in nt.nodes if n.type == "MAPPING"][0]
    tc = ([n for n in nt.nodes if n.type == "TEX_COORD"] or [nt.nodes.new("ShaderNodeTexCoord")])[0]
    for lk in list(mp.inputs["Vector"].links):
        nt.links.remove(lk)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    mp.inputs["Scale"].default_value = (0.5, 0.5, 0.5)
    gel = D.objects["gelaende"]
    if "leafy_grass" not in [m.name for m in gel.data.materials]:
        gel.data.materials.append(gras)
    gi = [m.name for m in gel.data.materials].index("leafy_grass")
    for p in gel.data.polygons:
        c = gel.matrix_world @ p.center
        if _im_grundstueck(c.x, c.y, ring):
            p.material_index = gi
    # Bäume nur auf dem Grundstück (E4)
    baum = assets["polyhaven:tree_small_02"][0]
    zmin = min(v.co.z for v in baum.data.vertices)
    werk = _sammlung("Werkstatt")
    for i, (x, y, h) in enumerate(BAEUME):
        if not _im_grundstueck(x, y, ring):
            raise ValueError("Baum außerhalb des Grundstücks: %s, %s (E4)" % (x, y))
        o = _kopie(baum, "Baum_%d" % i, werk, "polyhaven:tree_small_02")
        f = h / (max(v.co.z for v in baum.data.vertices) - zmin)
        o.scale = (f, f, f)
        o.rotation_euler = (0, 0, random.Random(i).uniform(0, 6.28))
        o.location = (x, y, _boden(x, y) - zmin * f)
    # Strauchbeet vor der Südfassade
    stauden = assets["polyhaven:shrub_01"]
    e = D.objects["entwurf"]
    vs = [e.matrix_world @ v.co for v in e.data.vertices]
    x0, x1, y0 = min(v.x for v in vs), max(v.x for v in vs), min(v.y for v in vs)
    rnd = random.Random(7)
    n = 0
    x = x0 + 0.3
    while x < x1 - 0.3:
        for dy in (0.5, 1.1):
            s = rnd.choice(stauden)
            h = rnd.uniform(0.5, 0.9)
            hz = max(v.co.z for v in s.data.vertices) - min(v.co.z for v in s.data.vertices)
            f = h / max(hz, 0.01)
            o = _kopie(s, "Strauch_%d" % n, werk, "polyhaven:shrub_01")
            n += 1
            o.scale = (f * 1.3, f * 1.3, f)
            o.rotation_euler = (0, 0, rnd.uniform(0, 6.28))
            yy = y0 - BALKON_T - dy
            o.location = (x, yy, _boden(x, yy) - min(v.co.z for v in s.data.vertices) * f)
        x += 0.6
    # Hecke an der Grundstücksgrenze
    s0 = stauden[0]
    hz = max(v.co.z for v in s0.data.vertices) - min(v.co.z for v in s0.data.vertices)
    rnd = random.Random(7)
    for xa, xb in HECKE:
        x = xa
        while x <= xb:
            o = _kopie(s0, "vf_hecke_strauch", col, "polyhaven:shrub_01")
            o.location = (x, -22.0 + rnd.uniform(-0.15, 0.15), _boden(x, -22.0))
            o.rotation_euler = (0, 0, rnd.uniform(0, 6.28))
            f = 1.1 / hz * rnd.uniform(0.9, 1.1)
            o.scale = (f * 1.3, f * 1.3, f)
            x += 0.9
    # Blumen: Beet zwischen Hecke und Haus, Westseite
    blumen = [(v, "polyhaven:periwinkle_plant") for v in assets["polyhaven:periwinkle_plant"]] + \
             [(v, "polyhaven:flower_gazania") for v in assets["polyhaven:flower_gazania"]]
    rnd = random.Random(11)

    def blume(x, y):
        v, aid = rnd.choice(blumen)
        o = _kopie(v, "vf_blume", col, aid)
        f = rnd.uniform(1.0, 1.5)
        o.location = (x, y, _boden(x, y))
        o.rotation_euler = (v.rotation_euler[0], 0, rnd.uniform(0, 6.28))
        o.scale = (v.scale[0] * f,) * 3
    for _ in range(870):
        x, y = rnd.uniform(-15.2, 15.2), rnd.uniform(-21.4, -17.6)
        if -0.3 < x < 2.3:
            continue
        blume(x, y)
    for _ in range(340):
        blume(rnd.uniform(-15.2, -9.0), rnd.uniform(-15.0, -5.0))
    # Balkonpflanzen
    rnd = random.Random(5)
    f = 1.45 / hz
    for z in (2.7, 5.7):
        for x in (-6.5, -2.0, 3.5, 8.5):
            o = _kopie(s0, "vf_balkon_pflanze", col, "polyhaven:shrub_01")
            o.location = (x, -16.7, z)
            o.rotation_euler = (0, 0, rnd.uniform(0, 6.28))
            o.scale = (f * 1.1, f * 1.1, f)
    return {"straeucher": n}


def staffage(assets):
    """Autos am Straßenrand, Fahrradständer am Zugang, zwei Laternen am Gehweg. Keine Personen."""
    auto = assets["sketchfab:122a22d210234596ad23623588d0d166"]
    wurzel = [o for o in auto if o.parent is None][0]
    for o in auto:
        o.hide_render = o.name.startswith(("floor",)) or False
        o.hide_viewport = False
    for o in auto:
        sc.collection.objects.link(o) if o.name not in sc.collection.objects else None
    wurzel.location = (AUTOS[0][0], AUTOS[0][1], _boden(*AUTOS[0]))
    # zweites Auto: Hierarchie verknüpft kopieren
    kopien = {}
    for o in [wurzel] + list(wurzel.children_recursive):
        k = o.copy()
        k["firn_import"] = o["firn_import"]
        sc.collection.objects.link(k)
        kopien[o] = k
    for o, k in kopien.items():
        if o.parent in kopien:
            k.parent = kopien[o.parent]
    kopien[wurzel].name = "Auto_2"
    kopien[wurzel].location = (AUTOS[1][0], AUTOS[1][1], _boden(*AUTOS[1]))
    # Fahrradständer
    rad = assets["sketchfab:38c8c08eecd74911a90eb06e4236943d"]
    rw = [o for o in rad if o.parent is None][0]
    for o in rad:
        if o.name not in sc.collection.objects:
            sc.collection.objects.link(o)
        o.hide_viewport = False
        o.hide_render = o.name.startswith("floor")
    x, y, dreh, mass = FAHRRADSTAENDER
    rw.location = (x, y, _boden(x, y))
    rw.rotation_euler = (0, 0, math.radians(dreh))
    rw.scale = tuple(s * mass for s in rw.scale)
    # Laternen
    lampe = assets["polyhaven:street_lamp_01"][0]
    for i, (x, y) in enumerate(LATERNEN):
        o = lampe.copy()
        o["firn_import"] = "polyhaven:street_lamp_01"
        o.hide_render = False
        o.hide_viewport = False
        sc.collection.objects.link(o)
        o.location = (x, y, _boden(x, y))


def welt(assets):
    """Berechneter Himmel (folgt der Sonne in firn_render_setup.py) und das Wolkenbild nur als
    Hintergrund für Kamerastrahlen; es leuchtet nicht mit."""
    w = D.worlds.new("Welt")
    sc.world = w
    w.use_nodes = True
    N = w.node_tree.nodes
    Lk = w.node_tree.links
    N.clear()
    sky = N.new("ShaderNodeTexSky")
    sky.name = "Himmeltextur"
    sky.sky_type = "MULTIPLE_SCATTERING"
    sky.sun_disc = False
    sky.aerosol_density = 2.5                      # Dunst; das Render-Skript meldet es als Farbstimmung
    bg = N.new("ShaderNodeBackground")
    bg.name = "Hintergrund"
    bg.inputs["Strength"].default_value = 0.08
    out = N.new("ShaderNodeOutputWorld")
    Lk.new(sky.outputs[0], bg.inputs[0])
    tc = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping")
    mp.inputs["Rotation"].default_value[2] = math.radians(-173.1)
    im = N.new("ShaderNodeTexEnvironment")
    im.image = assets["polyhaven:farm_field_puresky"]
    b2 = N.new("ShaderNodeBackground")
    b2.inputs["Strength"].default_value = 0.3
    lp = N.new("ShaderNodeLightPath")
    mx = N.new("ShaderNodeMixShader")
    Lk.new(tc.outputs["Generated"], mp.inputs["Vector"])
    Lk.new(mp.outputs["Vector"], im.inputs["Vector"])
    Lk.new(im.outputs["Color"], b2.inputs["Color"])
    Lk.new(lp.outputs["Is Camera Ray"], mx.inputs["Fac"])
    Lk.new(bg.outputs["Background"], mx.inputs[1])
    Lk.new(b2.outputs["Background"], mx.inputs[2])
    Lk.new(mx.outputs["Shader"], out.inputs["Surface"])


def kameras():
    for name, (ort, dreh, lens, shift_y, herkunft) in KAMERAS.items():
        cd = D.cameras.new(name)
        cd.lens = lens
        cd.shift_y = shift_y
        cd.clip_end = 1000.0
        o = D.objects.new(name, cd)
        sc.collection.objects.link(o)
        o.location = ort
        o.rotation_euler = tuple(math.radians(a) for a in dreh)
        o["herkunft"] = herkunft
    sc.camera = D.objects["Studie_Musterweg_W"]


def sonne():
    """Neutral als Vorgabe: keine Sonne anlegen, firn_render_setup.py legt sie weiß an.
    Nur mit WERKSTATT_SONNENFARBE eine farbige Sonne (Werkstattbild, als Farbstimmung gemeldet)."""
    if WERKSTATT_SONNENFARBE is None:
        return "neutral"
    licht = D.lights.new("Sonne (Firn)", "SUN")
    licht.color = tuple(WERKSTATT_SONNENFARBE)
    o = D.objects.new("Sonne (Firn)", licht)
    sc.collection.objects.link(o)
    return "Werkstatt %s" % (tuple(WERKSTATT_SONNENFARBE),)


def ansicht():
    r = sc.render
    r.engine = "CYCLES"
    sc.cycles.samples = 128
    sc.cycles.use_denoising = True
    sc.cycles.seed = 0
    try:
        sc.cycles.device = "GPU"
    except Exception:
        pass
    r.resolution_x, r.resolution_y, r.resolution_percentage = 1920, 1080, 100
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"    # Farbstimmung, wird gemeldet
    sc.view_settings.exposure = 0.6


def register_schreiben():
    import json
    sc["firn_assets"] = json.dumps([{k: v for k, v in e.items() if k not in ("datei", "vorlage")} for e in REGISTER],
                                   ensure_ascii=False)
    sc["firn_frei_gesetzt"] = FREI_GESETZT
    sc["firn_staffage"] = True
    sc["firn_szene"] = "musterweg_szene.py Fassung %s" % FASSUNG


def aufbauen():
    if not PAKET_ORDNER or not ASSET_ORDNER:
        raise ValueError("PAKET_ORDNER und ASSET_ORDNER setzen")
    ergebnis = {"bibliothek_geprueft": bibliothek_pruefen()}
    ergebnis["paket"] = paket_importieren()
    assets = {e["id"]: _asset(e) for e in REGISTER}
    ergebnis["fassade"] = fassade()
    wiese()
    ergebnis["gruen"] = gruen_und_wege(assets)
    staffage(assets)
    welt(assets)
    kameras()
    ergebnis["sonne"] = sonne()
    ansicht()
    register_schreiben()
    # Zählregel wie im Render-Protokoll: sichtbar = hide_render aus; Vorlagen sind ausgeblendet
    ergebnis["objekte"] = len(sc.objects)
    ergebnis["objekte_sichtbar"] = sum(1 for o in sc.objects if not o.hide_render)
    ergebnis["objekte_ausgeblendet"] = sum(1 for o in sc.objects if o.hide_render)
    ergebnis["eigen"] = sum(1 for o in sc.objects if o.get("firn_eigen") and not o.hide_render)
    ergebnis["importmarken_sichtbar"] = sum(1 for o in sc.objects if o.get("firn_import") and not o.hide_render)
    ergebnis["importmarken_ausgeblendet"] = sum(1 for o in sc.objects if o.get("firn_import") and o.hide_render)
    return ergebnis


ERGEBNIS = aufbauen()
print("Musterweg-Szene aufgebaut:", ERGEBNIS)
