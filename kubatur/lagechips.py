"""Lage-Chips über der Karte und der Steckbrief der Laufseite (P2, #163).

Chat 01, 20.11.2026, § 4 der Rückmeldung:

* **Kein neuer Abruf, keine Kartenebene.** Die Chips lesen die Ergebnis-
  dateien, die der Lauf schon geschrieben hat (`hochwassergefahr.json`,
  `ueberschwemmungsgebiet.json`, `wasserschutzgebiet.json`,
  `umgebungslaerm.json`), und den Bauleitplan- und Bodenrichtwert-Fund.
* **Verneinung heißt „kein Treffer“,** und nur dort, wo die landesweite
  Datei ausgewertet ist. Fehlt sie, heißt der Chip „nicht geprüft“; hat
  der Lärmdienst die Stadt nicht kartiert, „nicht kartiert“. Beides grau.
* **Farbe nur mit Wort, kein Grün.** Treffer in Warnfarbe, „kein Treffer“
  neutral umrandet, grau schraffiert, was nichts sagt.
* **Ein unbekannter Zustand ist nie „kein Treffer“** (Richtungsregel
  DR-0032, Leitlinie B10): Er fällt auf „nicht beurteilbar“.

`hochwasser_zustand` ist die eine Stelle für die Frage, welches Szenario
getroffen ist. Das Feld `lage` der Datei ist es nicht: „hinweis“ heißt dort
entweder „nur beim Extremereignis“ oder „kein Szenario getroffen, aber die
Schutzanlagen sind nicht geprüft“ (Fund 20.11.2026 am Beispielort).
"""
from __future__ import annotations

import html
import json
from pathlib import Path

import kurztexte as KT
import recht  # noqa: F401 — setzt den Pfad zu site-context
from sitecontext import umgebungslaerm as UL

# Die drei Arten eines Chips. Die Farbe hängt an der Art, das Wort trägt
# die Bedeutung.
TREFFER, KEIN, GRAU = "treffer", "kein", "grau"

# Szenarien der Gefahrenkarte, vom schwersten zum leichtesten, mit Kurzwort.
HW_SZENARIEN = (("hqhaeufig", "rot", "häufiges Hochwasser"),
                ("hq100", "gelb", "HQ100"),
                ("hqextrem", "hinweis", "nur Extremereignis"))


def _lies(pfad: Path) -> dict | None:
    try:
        return json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def hochwasser_zustand(hwrm: dict) -> str:
    """rot / gelb / hinweis / schutz_offen / gruen — nur aus den getroffenen Szenarien."""
    sz = hwrm.get("szenarien") or {}
    for name, ampel, _ in HW_SZENARIEN:
        s = sz.get(name)
        if not s:
            continue
        if s.get("nur_bei_versagen"):
            # wie in site-context: hinter der Anlage beim Extremereignis nur
            # Hinweis, sonst gelb
            return "hinweis" if name == "hqextrem" else "gelb"
        return ampel
    # Kein Szenario. Ob das an einer Schutzanlage hängt, sagt nur die Ebene
    # „ohne technischen Hochwasserschutz“; fehlt sie, ist es nicht Grün.
    return "gruen" if hwrm.get("schutz_geprueft") else "schutz_offen"


def _datei_und_tag(d: dict) -> tuple[str, str]:
    q = d.get("quelle") or {}
    belege = q.get("belege") or {}
    dateien = [b.get("datei") for b in belege.values() if b.get("datei")]
    if dateien:
        datei = ", ".join(dateien)
    elif q.get("art") == "wms" or d.get("weg") == "dienst":
        datei = "Kartendienst " + str(q.get("dienst") or "")
    else:
        datei = "—"
    return datei.strip(), str(q.get("abgefragt_am") or d.get("abgerufen_am") or "")[:10]


# Die Lagethemen mit ihren Titeln, eine Stelle (#205 d: der Satz unter der
# Ampel nennt sie; Block 169 hält sie gegen CHIP_ZEIGT_NICHT).
TITEL = {"hochwasser": "Hochwasser", "uesg": "Überschwemmungsgebiet",
         "wsg": "Wasserschutz", "laerm": "Lärm"}


def _chip(thema, titel, wort, art, d=None, zeigt_nicht="") -> dict:
    datei, tag = _datei_und_tag(d) if d else ("", "")
    return {"thema": thema, "titel": titel, "wort": wort, "art": art,
            "datei": datei, "tag": tag, "zeigt_nicht": zeigt_nicht,
            "herkunft": (d or {}).get("herkunft") or "nicht_ableitbar"}


def _aus_dateien(d: dict) -> bool:
    """Ist die landesweite Datei ausgewertet und vollständig zugeordnet?"""
    q = d.get("quelle") or {}
    return (q.get("art") == "dateien" and bool(q.get("belege"))
            and not q.get("ohne_datei") and not q.get("nicht_zugeordnet"))


def _hochwasser(ordner: Path) -> dict:
    t = TITEL["hochwasser"]
    d = _lies(ordner / "hochwassergefahr.json")
    if not d:
        return _chip("hochwasser", t, "nicht geprüft", GRAU, None, KT.CHIP_NICHT_GEPRUEFT)
    z = hochwasser_zustand(d)
    sz = d.get("szenarien") or {}
    for name, _, wort in HW_SZENARIEN:
        if sz.get(name):
            if sz[name].get("nur_bei_versagen"):
                wort += " hinter Schutzanlage"
            return _chip("hochwasser", t, wort, TREFFER, d, KT.CHIP_ZEIGT_NICHT["hochwasser"])
    # Bei offenem Schutz nicht „kein Treffer“, sondern grau mit Zusatz: die
    # Datei zeigt nicht, ob eine Anlage das Grundstück trocken hält
    # (Chat 01, 21.11.2026, § 2; DR-0032).
    if z == "schutz_offen" and _aus_dateien(d):
        return _chip("hochwasser", t, KT.CHIP_HW_SCHUTZ_OFFEN, GRAU, d, KT.CHIP_ZEIGT_NICHT["hochwasser"])
    if z == "gruen" and _aus_dateien(d):
        return _chip("hochwasser", t, "kein Treffer", KEIN, d, KT.CHIP_ZEIGT_NICHT["hochwasser"])
    return _chip("hochwasser", t, "nicht beurteilbar", GRAU, d, KT.CHIP_ZEIGT_NICHT["hochwasser"])


# --- Zustände aus den Sammelfeldern (Musterprüfung, Chat 01 21.11.2026) ------
# `bebaubarkeit` fasst in jeder Ergebnisdatei mehrere Fälle zusammen. Tafel
# (machbarkeit.ZUSTAND_*) und Chip lesen deshalb nie das Sammelfeld, sondern
# nur diese Funktionen; Block 160 sucht nach dem Muster eines direkten Lesens.

def uesg_zustand(d: dict) -> str:
    """rot / gelb / hinweis / gruen. `gruen` in der Datei deckt auch Befunde der
    Art `hinweis` (Rückhaltefläche, früher überflutet; nur Kartendienst)."""
    b = d.get("bebaubarkeit")
    if b in ("rot", "gelb"):
        return b
    if any(x.get("art") == "hinweis" for x in d.get("befunde") or []):
        return "hinweis"
    return "gruen" if b == "gruen" else "unbekannt"


def wsg_zustand(d: dict) -> str:
    """rot / zone_unbekannt / geplant_eng / gelb / gruen — streng zuerst.
    `gelb` in der Datei deckt Zone III/IV, Zone I/II in Ausweisung und eine
    unlesbare Zone; Letztere kann Zone I sein."""
    bef = [x for x in d.get("befunde") or [] if x.get("regel") == "Wasserschutzgebiet"]
    if any(x.get("art") == "rot" for x in bef):
        return "rot"
    if any(not x.get("zone") for x in bef):
        return "zone_unbekannt"
    if any(x.get("status") == "P" and str(x.get("zone")) in ("1", "2") for x in bef):
        return "geplant_eng"
    if bef or d.get("bebaubarkeit") == "gelb":
        return "gelb"
    return "gruen" if d.get("bebaubarkeit") == "gruen" else "unbekannt"


def laerm_zustand(d: dict) -> str:
    """gelb / pegel_unbekannt / hinweis / nicht_kartiert / abdeckung_offen / gruen.
    `hinweis` in der Datei deckt auch einen Treffer ohne lesbare Pegelklasse —
    der kann über dem UBA-Ziel liegen; `nicht_kartiert` deckt auch
    „Abdeckung nicht geprüft“ (Gemeindeschlüssel fehlt)."""
    b = d.get("bebaubarkeit")
    q = d.get("quelle") or {}
    if b == "gelb":
        return "gelb"
    if b == "nicht_kartiert":
        return ("nicht_kartiert" if q.get("ausserhalb_des_bestandes")
                else "abdeckung_offen")
    if b == "hinweis":
        if any(x.get("stufe") == "unbekannt" for x in d.get("befunde") or []):
            return "pegel_unbekannt"
        return "hinweis"
    return "gruen" if b == "gruen" else "unbekannt"


def _uesg(ordner: Path) -> dict:
    t = TITEL["uesg"]
    d = _lies(ordner / "ueberschwemmungsgebiet.json")
    if not d:
        return _chip("uesg", t, "nicht geprüft", GRAU, None, KT.CHIP_NICHT_GEPRUEFT)
    b = uesg_zustand(d)
    zn = KT.CHIP_ZEIGT_NICHT["uesg"]
    if b == "rot":
        return _chip("uesg", t, "festgesetzt oder gesichert", TREFFER, d, zn)
    if b == "gelb":
        return _chip("uesg", t, "ermitteltes Gebiet", TREFFER, d, zn)
    if b == "hinweis":
        return _chip("uesg", t, "Rückhaltefläche oder früher überflutet", TREFFER, d, KT.CHIP_UESG_HINWEIS)
    if b == "gruen" and _aus_dateien(d):
        return _chip("uesg", t, "kein Treffer", KEIN, d, zn)
    return _chip("uesg", t, "nicht beurteilbar", GRAU, d, zn)


def _wsg(ordner: Path) -> dict:
    t = TITEL["wsg"]
    d = _lies(ordner / "wasserschutzgebiet.json")
    if not d:
        return _chip("wsg", t, "nicht geprüft", GRAU, None, KT.CHIP_NICHT_GEPRUEFT)
    zn = KT.CHIP_ZEIGT_NICHT["wsg"]
    stufen = [((tr.get("zone") or {}).get("stufe")) for tr in d.get("treffer") or []]
    if stufen:
        roem = {"1": "I", "2": "II", "3": "III", "4": "IV"}
        bekannt = sorted({s for s in stufen if s})
        wort = ("Zone " + " und ".join(roem[s] for s in bekannt)
                if bekannt and len(bekannt) == len(stufen) else "Zone unbekannt")
        if wsg_zustand(d) == "geplant_eng":
            wort += " in Ausweisung"
        return _chip("wsg", t, wort, TREFFER, d, zn)
    if wsg_zustand(d) == "gruen" and _aus_dateien(d):
        return _chip("wsg", t, "kein Treffer", KEIN, d, zn)
    return _chip("wsg", t, "nicht beurteilbar", GRAU, d, zn)


def _laerm(ordner: Path) -> dict:
    t = TITEL["laerm"]
    d = _lies(ordner / "umgebungslaerm.json")
    if not d:
        return _chip("laerm", t, "nicht geprüft", GRAU, None, KT.CHIP_NICHT_GEPRUEFT)
    b = laerm_zustand(d)
    zn = laerm_satz()
    q = d.get("quelle") or {}
    if b == "nicht_kartiert":
        return _chip("laerm", t, "nicht kartiert", GRAU, d, KT.CHIP_NICHT_KARTIERT_LAERM)
    if b == "abdeckung_offen":
        return _chip("laerm", t, "nicht geprüft", GRAU, d, KT.CHIP_LAERM_ABDECKUNG_OFFEN)
    if b == "gelb":
        return _chip("laerm", t, "über UBA-Ziel" + _klasse(d), TREFFER, d,
                     laerm_ueber_ziel() + " " + laerm_satz(mit_ziel=False))
    if b == "pegel_unbekannt":
        return _chip("laerm", t, "Pegel nicht lesbar", TREFFER, d, zn)
    if b == "hinweis":
        # „unter dem kurzfristigen“: das mittelfristige UBA-Ziel (55/45) kann
        # überschritten sein — keine Entwarnung, Farbe Treffer, nie Grün
        # (Chat 01, 21.11.2026, DR-0032).
        return _chip("laerm", t, "unter dem kurzfristigen UBA-Ziel" + _klasse(d), TREFFER, d, zn)
    if b == "gruen" and not q.get("abdeckung_unbekannt") and not q.get("ausserhalb_des_bestandes"):
        return _chip("laerm", t, "kein Treffer", KEIN, d, zn)
    return _chip("laerm", t, "nicht beurteilbar", GRAU, d, zn)


def laerm_satz(mit_ziel: bool = True) -> str:
    """Der Satz beim Klick, mit den Zahlen aus site-context (eine Stelle).
    `mit_ziel=False`, wenn davor schon der Satz „über dem Ziel“ steht."""
    ziel = KT.CHIP_LAERM_ZIEL.format(ziel_den=UL.UBA_ZIEL["den"], ziel_ngt=UL.UBA_ZIEL["ngt"])
    return KT.CHIP_ZEIGT_NICHT["laerm"].format(
        beginn_den=UL.KARTENBEGINN["DEN"], beginn_ngt=UL.KARTENBEGINN["NGT"],
        ziel=ziel if mit_ziel else "")


def laerm_ueber_ziel() -> str:
    """Wortlaut Chat 01 (21.11.2026) für einen Pegel über dem UBA-Ziel."""
    return KT.CHIP_LAERM_UEBER_ZIEL.format(ziel_den=UL.UBA_ZIEL["den"], ziel_ngt=UL.UBA_ZIEL["ngt"])


def _klasse(d: dict) -> str:
    """Die Klasse des maßgeblichen Befunds: der höchste über dem Ziel, sonst
    der höchste überhaupt — „, nachts 50 bis 54 dB, 0 bis 4 dB über dem Ziel“. Gerechnet wird mit der
    Untergrenze; die Klasse steht da, damit niemand 50 liest, wo 50 bis 54
    gemeint ist (Chat 01, 21.11.2026)."""
    bef = [b for b in d.get("befunde") or [] if b.get("klasse_text") and b.get("pegel_ab") is not None]
    if not bef:
        return ""
    ziel = {"DEN": UL.UBA_ZIEL["den"], "NGT": UL.UBA_ZIEL["ngt"]}
    b = max(bef, key=lambda x: (x["art"] == "gelb", x["pegel_ab"] - ziel.get(x.get("index"), 0)))
    # „Tag-Abend-Nacht-Pegel“: LDEN ist kein Tagesmittel, Abend und Nacht
    # tragen Zuschläge (Chat 01, 22.11.2026, fünftes Blatt § 4).
    name = {"DEN": "Tag-Abend-Nacht-Pegel (LDEN)", "NGT": "nachts"}.get(b.get("index"), "")
    z = ziel.get(b.get("index"))
    # #205 (b), Chat 01 21.11.2026: das Band an der Klasse gelesen, ohne
    # Wertwort („knapp über“): „nachts 50 bis 54 dB, 0 bis 4 dB über dem Ziel“.
    abstand = ""
    # Ältere umgebungslaerm.json kennen pegel_bis nicht: dann kein Abstand
    # (fehlend ist nicht „offen nach oben“).
    if z is not None and b["pegel_ab"] >= z and "pegel_bis" in b:
        von = b["pegel_ab"] - z
        bis = b.get("pegel_bis")
        abstand = (f", mindestens {von:.0f} dB über dem Ziel" if bis is None else
                   f", {von:.0f} dB über dem Ziel" if bis == b["pegel_ab"] else
                   f", {von:.0f} bis {bis - z:.0f} dB über dem Ziel")
    return f", {name} {b['klasse_text']}{abstand}"


def chips(ordner: Path) -> list[dict]:
    return [_hochwasser(ordner), _uesg(ordner), _wsg(ordner), _laerm(ordner)]


def chips_html(ordner: Path) -> str:
    """Die Chips als <details>: Klick zeigt Datei, Abruf und was sie nicht zeigt."""
    e = html.escape
    teile = []
    for c in chips(ordner):
        innen = []
        if c["datei"]:
            innen.append(f'<dt>Datei</dt><dd>{e(c["datei"])}</dd>')
        if c["tag"]:
            innen.append(f'<dt>Abgerufen</dt><dd>{e(c["tag"])}</dd>')
        innen.append(f'<dt>Herkunft</dt><dd>{e(c["herkunft"])}</dd>')
        teile.append(
            f'<details class="chip {c["art"]}" data-thema="{c["thema"]}">'
            f'<summary>{e(c["titel"])}: <b>{e(c["wort"])}</b></summary>'
            f'<div class="chip-innen"><dl>{"".join(innen)}</dl>'
            f'<p>{e(c["zeigt_nicht"])}</p></div></details>')
    return f'<div class="chips" aria-label="Lage des Grundstücks">{"".join(teile)}</div>'


STIL = """
.chips{display:flex;flex-wrap:wrap;align-items:flex-start;gap:.35rem;margin:0 0 .5rem;font-size:.82rem}
.chip{border-radius:14px;border:1.5px solid var(--fg);background:var(--bg);color:var(--fg);max-width:22rem}
.chip>summary{list-style:none;cursor:pointer;padding:.2rem .65rem}
.chip>summary::-webkit-details-marker{display:none}
.chip[open]{border-radius:10px}
/* Treffer: Warnfarbe als Rand und Tönung, das Wort trägt die Bedeutung */
.chip.treffer{border:2px solid var(--status-offen);background:color-mix(in oklch, var(--status-offen) 16%, var(--bg));color:var(--fg)}
/* kein Treffer: neutral, nur Rahmen — kein Grün (DR-0032) */
.chip.kein{border:1.5px solid var(--fg);background:var(--bg);color:var(--fg)}
/* grau: sagt nichts — schraffiert */
.chip.grau{border:1.5px dashed var(--muted);background:var(--bg-alt);color:var(--fg);
  background-image:repeating-linear-gradient(135deg,transparent 0 5px,var(--border) 5px 7px)}
.chip-innen{padding:.1rem .7rem .5rem;font-size:.78rem;white-space:normal}
.chip-innen dl{display:grid;grid-template-columns:auto 1fr;gap:.1rem .5rem;margin:.2rem 0}
.chip-innen dt{color:var(--muted)}.chip-innen dd{margin:0;overflow-wrap:anywhere}
.chip-innen p{margin:.3rem 0 0}
@media (min-width:1100px){
  .kartenbuehne .chips{position:absolute;top:.6rem;left:.6rem;z-index:2;max-width:55%;margin:0}
}
"""


# ------------------------------------------------------------ Steckbrief ---

def _tsd(x, stellen=0) -> str:
    s = f"{float(x):,.{stellen}f}"
    return s.replace(",", " ").replace(".", ",")


def steckbrief(ordner: Path) -> list[tuple[str, str]]:
    """(Titel, Text) — Fläche, Planungsrecht als Fund, Bodenrichtwert, wenn abgerufen."""
    raus = []
    k = _lies(ordner / "kontext.json") or {}
    g = k.get("grundstueck") or {}
    if g.get("flaeche_m2") is not None:
        hk = str(g.get("flaeche_herkunft") or "nicht_ableitbar").split(" — ")[0].strip()
        raus.append(("Fläche", f'{_tsd(g["flaeche_m2"])} m² · {hk}'))
    bp = _lies(ordner / "bauleitplan.json")
    if bp is None:
        raus.append(("Planungsrecht", "nicht geprüft"))
    elif bp.get("plaene"):
        namen = ", ".join(str(p.get("beschriftung") or p.get("name") or "ohne Namen")
                          for p in bp["plaene"][:3])
        raus.append(("Planungsrecht", f"Bebauungsplan im Datensatz: {namen}. "
                                      + KT.STECKBRIEF_PLAN_URKUNDE))
    else:
        raus.append(("Planungsrecht", KT.STECKBRIEF_KEIN_PLAN))
    br = _lies(ordner / "bodenrichtwert.json")
    if br and br.get("brw_eur_je_m2") is not None:
        st = str(br.get("stichtag") or "")
        st = f"{st[8:10]}.{st[5:7]}.{st[:4]}" if len(st) >= 10 else st
        raus.append(("Bodenrichtwert", f'{_tsd(br["brw_eur_je_m2"])} €/m² · Stichtag {st} · '
                                       f'{br.get("herkunft") or "nicht_ableitbar"}'))
    return raus


def steckbrief_html(ordner: Path) -> str:
    e = html.escape
    zeilen = "".join(f"<tr><td>{e(t)}</td><td>{e(w)}</td></tr>" for t, w in steckbrief(ordner))
    return (f'<div class="feld steckbrief"><h3>Steckbrief</h3><table>{zeilen}</table></div>'
            f'<style>.steckbrief td:first-child{{padding-right:.7rem;white-space:nowrap;color:var(--muted)}}</style>'
            if zeilen else "")
