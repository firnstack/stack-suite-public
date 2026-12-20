# -*- coding: utf-8 -*-
"""
Importmarke für Assets in der Blender-Szene (Chat 16, #218 / #231).

Ein Import wird nicht am Namen erkannt, sondern daran, dass sein Objekt beim Import neu
dazukam. Vor dem Import merkt man sich die vorhandenen Objekte, danach bekommt jedes neue
Objekt die Eigenschaft 'firn_import' = Asset-id aus dem Register (szene['firn_assets']).
firn_render_setup.py lehnt 'firn_eigen' an einem Objekt mit 'firn_import' ab und verlangt,
dass jede Marke auf einen Registereintrag zeigt.

Verwendung in Blender (Textfenster oder über BlenderMCP):

    import firn_import
    vorher = firn_import.vorher()
    ...                                  # Import, z. B. bpy.ops.import_scene.gltf(...)
    firn_import.markieren("sketchfab:<uid>", vorher)

Auch Kopien eines importierten Objekts (Shift+D, Alt+D) erben die Eigenschaft.
"""
import bpy


def vorher():
    """Namen aller Objekte in der Datei vor dem Import."""
    return {o.name for o in bpy.data.objects}


def markieren(asset_id, vorher_namen):
    """Setzt 'firn_import' an jedem Objekt, das seit vorher() dazukam. Gibt die Anzahl."""
    if not asset_id:
        raise ValueError("asset_id fehlt")
    neu = [o for o in bpy.data.objects if o.name not in vorher_namen]
    for o in neu:
        o["firn_import"] = asset_id
    return len(neu)
