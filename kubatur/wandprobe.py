"""Gegenprobe der Wandfläche eines Bestandskörpers (#202 G1, Chat 01 21.11.2026).

**Implementierungsprüfung, keine zweite Quelle** (Prüfleitlinie B7): dieselben
LoD2-Daten, ein anderer Rechenweg. Die Wand kommt nicht aus dem Netz, sondern
aus den Höhensprüngen der Dachfläche: der Umriss wird abgelaufen (außen ist
Gelände), dazu jede Dachkante, die nicht am Umriss liegt; an jedem Schritt
die Dachhöhe ein Stück links und rechts. Der Betrag des Sprungs mal Schritt
ist Wandfläche. Wo zwei Dachflächen eine Kante teilen (First, Grat), springt
nichts — dort entsteht keine Wand, auch wenn ein Netz eine zöge.

Die Dachhöhe kommt aus einer eigenen Dreieckszerlegung der Dachflächen
(Ohrenschnitt), nicht aus der des Exports. Liegt ein Punkt im Umriss, aber
keine Dachfläche über ihm, gilt die nächste bis NAH (die cm-Lücke zwischen
Dachkante und Umriss im LoD2); sonst zählt der Schritt als „ohne Höhe“.

grenze_oben ist die harte Obergrenze nach Chat 01: Umfang mal größte
Wandhöhe. Sie weiß nichts vom Netz; lässt sie sich nicht bilden, ist das
Ergebnis „nicht geprüft“, nie grün.
"""
from __future__ import annotations

import math

SCHRITT = 0.05      # m entlang der Kante
SEITE = 0.02        # m links/rechts
STEIL = 0.02        # |nz| darunter: Fläche gilt als senkrecht, trägt keine Höhe
GLEICH = 0.05       # Kanten mit Enden so nah gelten als dieselbe
NAH = 0.15          # m: so weit neben einer Dachfläche gilt noch ihre Höhe
RAND = 0.10         # m: so nah an einer Flächenkante gilt deren Höhe (entlang der Kante) …
FALTE = 0.10        # … aber nur bei gefalteten Flächen (Eckpunkt so weit neben der Ebene);
                    # eine ebene Fläche hat am Umriss die Höhe ihrer Ebene, nicht die ihrer
                    # 5 cm entfernten Kante


def _abstand(x, y, f):
    best = float("inf")
    for a, b in zip(f, f[1:] + f[:1]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        l2 = dx * dx + dy * dy
        t = 0.0 if not l2 else max(0.0, min(1.0, ((x - a[0]) * dx + (y - a[1]) * dy) / l2))
        best = min(best, math.hypot(x - a[0] - t * dx, y - a[1] - t * dy))
    return best


def _innen(x, y, ring):
    drin = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            drin = not drin
    return drin


def _ohren(f):
    """Ohrenschnitt in xy; Dreiecke mit ihren 3D-Ecken. Eigene Zerlegung,
    nicht die des Exports (sonst prüfte die Gegenprobe sich selbst)."""
    pts = [p for i, p in enumerate(f) if math.hypot(p[0] - f[i - 1][0], p[1] - f[i - 1][1]) > 1e-6]
    if len(pts) < 3:
        return []
    fl = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))
    if fl < 0:
        pts = pts[::-1]
    idx = list(range(len(pts)))
    raus = []

    def kreuz(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    def in_dreieck(p, a, b, c):
        return kreuz(a, b, p) >= -1e-12 and kreuz(b, c, p) >= -1e-12 and kreuz(c, a, p) >= -1e-12
    schutz = 0
    while len(idx) > 3 and schutz < 10000:
        schutz += 1
        for k in range(len(idx)):
            i, j, l = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            a, b, c = pts[i], pts[j], pts[l]
            if kreuz(a, b, c) <= 1e-12:
                continue
            if any(in_dreieck(pts[m], a, b, c) for m in idx if m not in (i, j, l)):
                continue
            raus.append((a, b, c))
            idx.pop(k)
            break
        else:
            break
    if len(idx) == 3:
        raus.append(tuple(pts[m] for m in idx))
    return raus


def _z_dreieck(x, y, t):
    (x1, y1, z1), (x2, y2, z2), (x3, y3, z3) = t
    d = (y2 - y3) * (x1 - x3) + (x3 - x2) * (y1 - y3)
    if abs(d) < 1e-12:
        return None, None
    w1 = ((y2 - y3) * (x - x3) + (x3 - x2) * (y - y3)) / d
    w2 = ((y3 - y1) * (x - x3) + (x1 - x3) * (y - y3)) / d
    w3 = 1 - w1 - w2
    return w1 * z1 + w2 * z2 + w3 * z3, min(w1, w2, w3)


def _rand_hoehe(x, y, f):
    """Höhe am Rand der Fläche f, wenn (x, y) bis RAND an einer ihrer Kanten
    liegt: linear entlang der Kante. Sonst None."""
    beste = None
    for a, b in zip(f, f[1:] + f[:1]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        l2 = dx * dx + dy * dy
        if l2 < 1e-12:
            continue
        t = max(0.0, min(1.0, ((x - a[0]) * dx + (y - a[1]) * dy) / l2))
        d = math.hypot(x - a[0] - t * dx, y - a[1] - t * dy)
        if d <= RAND and (beste is None or d < beste[0]):
            beste = (d, a[2] + t * (b[2] - a[2]))
    return beste[1] if beste else None


def _ebene(f):
    n = [0.0, 0.0, 0.0]
    for a, b in zip(f, f[1:] + f[:1]):
        n[0] += (a[1] - b[1]) * (a[2] + b[2])
        n[1] += (a[2] - b[2]) * (a[0] + b[0])
        n[2] += (a[0] - b[0]) * (a[1] + b[1])
    l = math.sqrt(sum(c * c for c in n)) or 1.0
    n = [c / l for c in n]
    m = [sum(p[i] for p in f) / len(f) for i in range(3)]
    return n, m


def wand(ring, dach, fuss, nur=None):
    """-> (Wandfläche m², Anteil der Schritte ohne Dachhöhe im Grundriss)."""
    flaechen = []
    for f in dach:
        n, m = _ebene(f)
        if abs(n[2]) < STEIL:
            continue
        xs = [p[0] for p in f]; ys = [p[1] for p in f]
        # Gefaltet heißt: ein Eckpunkt liegt mehr als FALTE neben der
        # Ausgleichsebene. Nur dort gilt die Höhe am Rand (siehe unten).
        falte = max(abs(sum(n[i] * (p[i] - m[i]) for i in range(3))) for p in f) > FALTE
        flaechen.append((_ohren(f), n, m, min(xs), max(xs), min(ys), max(ys), f if falte else None))

    def hoehe(x, y, an=None):
        """Dachhöhe der Fläche über (x, y), abgelesen an der Stelle `an`
        (der Kante selbst) — sonst trüge die Steigung auf SEITE eine Scheinwand
        ein (Mansarde: 6 cm Höhe je Meter, Neigungskante; 21.11.2026)."""
        ax, ay = an if an else (x, y)
        if not _innen(x, y, ring):
            return fuss, True
        z = None
        best = None
        for dreiecke, n, m, x0, x1, y0, y1, f in flaechen:
            if not (x0 - NAH <= x <= x1 + NAH and y0 - NAH <= y <= y1 + NAH):
                continue
            # Trägt diese Fläche den Seitenpunkt? (Dreieck enthält ihn, sonst
            # nächstes Dreieck bis NAH.)
            drin, nah = False, None
            for t in dreiecke:
                zt, wmin = _z_dreieck(x, y, t)
                if zt is None:
                    continue
                if wmin >= -1e-9:
                    drin = True
                    break
                d = _abstand(x, y, list(t))
                if d <= NAH and (nah is None or d < nah):
                    nah = d
            if not drin and nah is None:
                continue
            # Höhe an der Kante: liegt sie am Rand dieser Fläche, entlang des
            # Randes (eine gefaltete Fläche hat dort ihre echte Höhe; ein
            # Dreieck quer über den Knick nicht — Domkloster 21.11.2026),
            # sonst auf dem Dreieck, das den Seitenpunkt trägt.
            zr = _rand_hoehe(ax, ay, f) if f else None
            if zr is None:
                zr = next((_z_dreieck(ax, ay, t)[0] for t in dreiecke
                           if (_z_dreieck(x, y, t)[1] or -1) >= -1e-9), None)
                if zr is None:
                    zr = min(((_abstand(x, y, list(t)), _z_dreieck(ax, ay, t)[0]) for t in dreiecke
                              if _z_dreieck(ax, ay, t)[0] is not None), default=(0, None))[1]
            if zr is None:
                continue
            if drin:
                z = zr if z is None else max(z, zr)
            elif best is None or nah < best[0] - 1e-9:
                best = (nah, zr)
        if z is None and best:
            z = best[1]
        return (z, True) if z is not None else (None, False)

    # Außenwand: der Umriss selbst (außen ist Gelände). Dachkanten, die am
    # Umriss liegen (beide Enden bis NAH), zählen nicht noch einmal.
    def am_umriss(p):
        return any(_abstand(p[0], p[1], [ring[i], ring[(i + 1) % len(ring)]]) <= NAH
                   for i in range(len(ring)))
    umriss = [((ring[i][0], ring[i][1]), (ring[(i + 1) % len(ring)][0], ring[(i + 1) % len(ring)][1]))
              for i in range(len(ring))]
    kanten = []
    for f in dach:
        for a, b in zip(f, f[1:] + f[:1]):
            if math.hypot(b[0] - a[0], b[1] - a[1]) < 1e-3:
                continue
            if am_umriss(a) and am_umriss(b) and am_umriss(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)):
                continue
            kanten.append(((a[0], a[1]), (b[0], b[1])))
    # Nur Dachkanten zusammenfassen; der Umriss hat keine doppelten Kanten, und
    # ein gerader Ersatz für einen leicht geknickten Umriss läge neben ihm
    # (Halle: 3061 → 1730 m², 21.11.2026).
    kanten = [(a, b, True) for a, b in umriss] + [(a, b, False) for a, b in _zusammenfassen(kanten)]
    if nur is not None:             # zur Fehlersuche: nur diese Kanten ablaufen
        kanten = [(a, b, (a, b) in umriss) for a, b in nur]
    summe, ohne, alle = 0.0, 0, 0
    for a, b, aussen in kanten:
        l = math.hypot(b[0] - a[0], b[1] - a[1])
        if l < 1e-3:
            continue
        nx, ny = -(b[1] - a[1]) / l, (b[0] - a[0]) / l
        k = max(1, int(l / SCHRITT))
        for i in range(k):
            t = (i + 0.5) / k
            x, y = a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])
            pl, pr = (x + SEITE * nx, y + SEITE * ny), (x - SEITE * nx, y - SEITE * ny)
            alle += 1
            # Eine innere Dachkante, die über den Umriss hinausläuft (Grat an
            # der Ecke, Dach 5 cm außen), hat dort eine Seite über Gelände.
            # Diese Außenwand zählt schon am Umriss — nicht noch einmal.
            if not aussen and not (_innen(*pl, ring) and _innen(*pr, ring)):
                continue
            zl, okl = hoehe(*pl, (x, y))
            zr, okr = hoehe(*pr, (x, y))
            if not (okl and okr):
                ohne += 1
                continue
            summe += abs(zl - zr) * l / k
    return summe, (ohne / alle if alle else 1.0)


def _zusammenfassen(kanten):
    """Kanten auf derselben Linie (Richtung und Abstand bis GLEICH) zu Abschnitten
    vereinigen: zwei Flächen, die eine Kante ganz oder teilweise teilen
    (T-Stoß an Gauben, Versprünge), werden sonst doppelt abgelaufen."""
    gruppen = []          # [(ux, uy, nx, ny, d, [(t0, t1), ...])]
    for a, b in kanten:
        l = math.hypot(b[0] - a[0], b[1] - a[1])
        if l < 1e-3:
            continue
        ux, uy = (b[0] - a[0]) / l, (b[1] - a[1]) / l
        if ux < -1e-12 or (abs(ux) <= 1e-12 and uy < 0):
            ux, uy = -ux, -uy
        for g in gruppen:
            # Lage und Abstand mit den Vektoren der GRUPPE: mit denen der Kante
            # verschob ein Tausendstel Richtungsunterschied bei 270 m Koordinate
            # den Abschnitt um Dezimeter neben den Umriss (Halle, 21.11.2026).
            gu, gv, gnx, gny, gd = g[0], g[1], g[2], g[3], g[4]
            if (abs(gu * uy - gv * ux) < 1e-3
                    and abs(a[0] * gnx + a[1] * gny - gd) < GLEICH
                    and abs(b[0] * gnx + b[1] * gny - gd) < GLEICH):
                g[5].append(tuple(sorted((a[0] * gu + a[1] * gv, b[0] * gu + b[1] * gv))))
                break
        else:
            nx, ny = -uy, ux
            gruppen.append((ux, uy, nx, ny, a[0] * nx + a[1] * ny,
                            [tuple(sorted((a[0] * ux + a[1] * uy, b[0] * ux + b[1] * uy)))]))
    raus = []
    for ux, uy, nx, ny, d, iv in gruppen:
        iv.sort()
        cur = list(iv[0])
        for t0, t1 in iv[1:]:
            if t0 <= cur[1] + 1e-6:
                cur[1] = max(cur[1], t1)
            else:
                raus.append((cur[0], cur[1], ux, uy, nx, ny, d))
                cur = [t0, t1]
        raus.append((cur[0], cur[1], ux, uy, nx, ny, d))
    return [((d * nx + t0 * ux, d * ny + t0 * uy), (d * nx + t1 * ux, d * ny + t1 * uy))
            for t0, t1, ux, uy, nx, ny, d in raus]


def grenze_oben(ring, dach, fuss) -> float | None:
    """Umfang mal größte Wandhöhe (höchster Dachpunkt über Fuß); None ohne Dach."""
    zs = [p[2] for f in dach for p in f]
    if not zs or len(ring) < 3:
        return None
    umfang = sum(math.hypot(ring[(i + 1) % len(ring)][0] - ring[i][0],
                            ring[(i + 1) % len(ring)][1] - ring[i][1]) for i in range(len(ring)))
    return umfang * (max(zs) - fuss)


# Mehr Schritte ohne Dachhöhe als das, und die Gegenprobe gilt als nicht gebildet.
OHNE_HOEHE_HOECHSTENS = 0.02


def fuer_koerper(g: dict, null: float) -> dict:
    """Gegenprobe für einen LoD2-Körper aus kontext.json (z der Dachflächen über
    seinem eigenen Gelände). {"wand", "ohne_hoehe", "grenze", "geprueft"}."""
    fuss = (g.get("gelaende_m_nhn") or null) - null
    ring = [(p[0], p[1]) for p in g.get("ring_lokal") or []]
    dach = [[[q[0], q[1], fuss + q[2]] for q in f] for f in g.get("dachflaechen_lokal") or []]
    if len(ring) < 3 or not dach:
        return {"wand": None, "ohne_hoehe": None, "grenze": None, "geprueft": False}
    w, ohne = wand(ring, dach, fuss)
    return {"wand": w, "ohne_hoehe": ohne, "grenze": grenze_oben(ring, dach, fuss),
            "geprueft": ohne <= OHNE_HOEHE_HOECHSTENS}
