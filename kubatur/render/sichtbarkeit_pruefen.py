# -*- coding: utf-8 -*-
"""
Sichtbarkeit des Entwurfs je Kamera, gerechnet aus dem Renderpaket (ohne Blender).

Aufruf:
    python3 sichtbarkeit_pruefen.py modell.obj kameras.json [--raster 0.5]

Rechnet für jeden Standpunkt aus kameras.json, welcher Anteil der dem Standpunkt zugewandten
Entwurfsoberfläche (Wände und Dach) frei einsehbar ist. Hindernisse: Bestand, Nachbarn, Gelände.
Verfahren: Strahl vom Standpunkt zu Messpunkten auf dem Entwurf (Raster in Metern), Test gegen alle
Dreiecke (Möller-Trumbore). Gerechnet, nicht gerendert: ein Näherungswert, abhängig vom Raster.

Voraussetzungen: Python 3, numpy. Das OBJ muss Objekte mit "o <name>" enthalten
(entwurf, nachbarn, gelaende, optional bestand), also das Paketformat ab 18.10.2026.
Eigenes Messskript, nicht Teil des Werkzeugs.
"""
import argparse
import json
import warnings

import numpy as np

warnings.filterwarnings("ignore", category=RuntimeWarning)   # Division durch 0 bei parallelen Strahlen ist gewollt

HINDERNISSE = ("bestand", "nachbarn", "gelaende")


def obj_laden(pfad):
    ecken, flaechen, objekt = [], [], None
    with open(pfad, encoding="utf-8") as f:
        for zeile in f:
            if zeile.startswith("v "):
                ecken.append([float(x) for x in zeile.split()[1:4]])
            elif zeile.startswith("o "):
                objekt = zeile.split()[1]
            elif zeile.startswith("f "):
                flaechen.append((objekt, [int(t.split("/")[0]) - 1 for t in zeile.split()[1:]]))
    return np.array(ecken), flaechen


def dreiecke(flaechen, objekt):
    aus = []
    for name, idx in flaechen:
        if name == objekt:
            for k in range(1, len(idx) - 1):
                aus.append((idx[0], idx[k], idx[k + 1]))
    return np.array(aus, dtype=int).reshape(-1, 3)


def messpunkte(V, flaechen, raster):
    punkte = []
    for name, idx in flaechen:
        if name != "entwurf":
            continue
        Q = V[idx]
        if np.all(Q[:, 2] < 0.1):          # Bodenfläche überspringen
            continue
        p0, p1 = Q[0], Q[1]
        p3 = Q[3] if len(Q) > 3 else Q[2]
        nu = max(2, int(np.linalg.norm(p1 - p0) / raster))
        nv = max(2, int(np.linalg.norm(p3 - p0) / raster))
        for i in range(nu):
            for j in range(nv):
                s, t = (i + .5) / nu, (j + .5) / nv
                punkte.append(p0 + (p1 - p0) * s + (p3 - p0) * t)
    return np.array(punkte)


def verdeckt(V, ursprung, punkte, T, spiel=0.08):
    if len(T) == 0:
        return np.zeros(len(punkte), bool)
    A, B, C = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    e1, e2 = B - A, C - A
    ergebnis = np.zeros(len(punkte), bool)
    for n, p in enumerate(punkte):
        d = p - ursprung
        laenge = np.linalg.norm(d)
        dn = d / laenge
        h = np.cross(dn, e2)
        a = (e1 * h).sum(1)
        with np.errstate(all="ignore"):
            f = 1 / a
            s = ursprung - A
            u = f * (s * h).sum(1)
            q = np.cross(s, e1)
            v = f * (q * dn).sum(1)
            t = f * (e2 * q).sum(1)
        treffer = (np.abs(a) > 1e-12) & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-6) & (t < laenge - spiel)
        ergebnis[n] = treffer.any()
    return ergebnis


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("obj")
    ap.add_argument("kameras")
    ap.add_argument("--raster", type=float, default=0.5, help="Messpunktabstand in Metern (Standard 0,5)")
    a = ap.parse_args()

    V, flaechen = obj_laden(a.obj)
    gruppen = {n: dreiecke(flaechen, n) for n in ("entwurf",) + HINDERNISSE}
    if len(gruppen["entwurf"]) == 0:
        raise SystemExit("Kein Objekt 'entwurf' im OBJ gefunden (Paketformat mit 'o'-Zeilen erwartet).")
    S = messpunkte(V, flaechen, a.raster)
    kam = json.load(open(a.kameras, encoding="utf-8"))["standpunkte"]
    print("Messpunkte auf Wänden und Dach: %d (Raster %.2f m)" % (len(S), a.raster))
    print("Bestand im Modell: %s" % ("ja" if len(gruppen["bestand"]) else "nein"))
    for k in kam:
        o = np.array(k["position"], float)
        zugewandt = ~verdeckt(V, o, S, gruppen["entwurf"])
        h = {n: verdeckt(V, o, S, gruppen[n]) for n in HINDERNISSE}
        frei = zugewandt & ~h["bestand"] & ~h["nachbarn"] & ~h["gelaende"]
        print("%-28s zugewandt %5d | frei sichtbar %5d (%3.0f %%) | verdeckt: Bestand %d, Nachbarn %d, Gelände %d" % (
            k["name"], zugewandt.sum(), frei.sum(), 100 * frei.sum() / max(zugewandt.sum(), 1),
            (zugewandt & h["bestand"]).sum(), (zugewandt & h["nachbarn"]).sum(), (zugewandt & h["gelaende"]).sum()))


if __name__ == "__main__":
    main()
