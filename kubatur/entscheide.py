"""Entscheide, die gespeicherte Artefakte ueberholen (#128).

Anlass (Backlog #128, Entscheid des Gruenders 19.10.2026): Ein Artefakt
sagte nicht, mit welcher Fassung es erzeugt war, und niemand merkte, dass
eine Regel sich seither geaendert hatte. Am 24.10.2026 noch einmal: die
gespeicherte Besonnung eines Kontextmodells stammte aus dem Sonnenstand
vor Meeus, und neben einer frischen Zahl sah der Bestand aus, als bringe er
Sonne.

**Der Ordnungsschluessel ist die Commit-Zeit des erzeugenden Codes**
(`erzeugt_mit`, aus fassung.py), nicht das Erzeugungsdatum. Zwischen Commit
und Deploy rechnet der Server noch mit dem alten Code; ein Datumsvergleich
naennte solche Artefakte aktuell und irrte damit zugunsten (DR-0032).
Vorausgesetzt ist eine lineare Geschichte je Repository: eine Commit-Zeit
nach der des Entscheids heisst "enthaelt ihn".

Aeltere Artefakte ohne `erzeugt_mit` haben nur ein Datum (`erzeugt_am`,
`gerechnet_am`, beim Fragment `stand` der Huelle; Residualwert und Paket
keins).
Davor: ueberholt. Am selben Tag oder spaeter: *moeglicherweise* — gewiss
ist nur, dass es nicht frueher war. Ohne beides: unbekannt.

Ein Entscheid betrifft ein Artefakt nur, wenn es eines der genannten Felder
traegt: ein Modell ohne Besonnung kann keine veraltete Besonnung haben.

Neue Eintraege: Commit-Zeit mit
`TZ=UTC git show -s --date=format-local:%Y-%m-%dT%H:%M:%SZ --format=%cd <commit>`.
Block 67 haelt jeden Eintrag gegen git.
"""
from __future__ import annotations

def _e(id_, datum, repo, commit, wirksam, artefakt, felder, was, betrifft=None):
    """`betrifft`: wahr, wenn das Artefakt die geaenderte Sache wirklich traegt.
    Ohne sie genuegt eines der Felder. Mit ihr meldet sich ein Kontextmodell
    ohne amtliche Flaeche nicht wegen #160 — es traegt das alte Wort nicht."""
    return {"id": id_, "datum": datum, "repo": repo, "commit": commit,
            "wirksam": wirksam, "artefakt": artefakt, "felder": felder, "was": was,
            "betrifft": betrifft}


_SC, _SS = "site-context", "stack-suite"
_KZ, _RW, _FR, _PA = ("varianten",), ("kosten",), ("randbedingungen",), ("bestand_umgang",)

ENTSCHEIDE: tuple[dict, ...] = (
    # Kontextmodell (Stufe 1)
    _e("sonnenstand-meeus", "2026-10-18", _SC, "c95af15", "2026-10-18T13:15:49Z",
       "kontext", ("besonnung",),
       "Sonnenstand nach Meeus statt Cooper; die gespeicherte Besonnung liegt "
       "bis 0,1 h neben der heutigen Rechnung"),
    _e("besonnung-konvergenz", "2026-11-06", _SC, "01b0b12", "2026-11-06T15:26:29Z",
       "kontext", ("besonnung",),
       "Besonnung vom geografischen Nord: Horizontprofil und Sonnenbahn lagen um "
       "die Meridiankonvergenz verdreht (NRW bis 2,4°, Köln −1,6°)"),
    _e("bauleitplan-hinweis", "2026-10-24", _SC, "50b64f9", "2026-10-24T12:26:31Z",
       "kontext", ("bauleitplan",),
       "Bauleitplan aus dem Landesdatensatz ist ein Hinweis, nie ein Rechtsfall "
       "(kein \u201e30\u201c/\u201e34\u201c); Lizenz dl-de/by-2-0 statt zero"),
    # Kennzahlen (Stufe 2) — jede aendert, was die Voranfrage zeigt
    _e("dachzuschlag-125", "2026-10-24", _SS, "5a960a6", "2026-10-24T01:23:24Z",
       "kennzahlen", _KZ,
       "Abstandsfläche mit Dachzuschlag nach § 6 Abs. 4 Satz 7 BauO NRW; vorher "
       "zu klein (#125)"),
    _e("grz-ii-124", "2026-10-24", _SS, "c24123f", "2026-10-24T01:35:50Z",
       "kennzahlen", _KZ,
       "GRZ II gegen die Grenze nach § 19 Abs. 4 Satz 2 BauNVO statt gegen 0,8 (#124)"),
    _e("bestand-130-1", "2026-10-24", _SS, "78761c1", "2026-10-24T02:39:06Z",
       "kennzahlen", _KZ,
       "Bestand in GRZ und GFZ; ohne Wahl die strengere Lesart (#130)"),
    _e("herkunft-annahmen", "2026-10-24", _SS, "2a08f63", "2026-10-24T02:58:02Z",
       "kennzahlen", _KZ,
       "Geschosshöhe und BGF-Faktor aus der Plan-Datei sind Annahmen "
       "(platzhalter), nicht festgesetzt"),
    _e("abstandsfaktor-126", "2026-10-24", _SS, "952bf1b", "2026-10-24T09:10:38Z",
       "kennzahlen", _KZ,
       "Abstandsflächenfaktor nach § 6 Abs. 5 BauO NRW; abgesenkt nur mit "
       "Angabe (#126)"),
    _e("baunvo-fassung-127", "2026-10-24", _SS, "4ff3f68", "2026-10-24T12:38:46Z",
       "kennzahlen", _KZ,
       "BauNVO-Fassung nach Auslegungsdatum; ohne Datum nicht bestimmt (#127)"),
    _e("hoehenbezug-132", "2026-10-24", _SS, "b537d45", "2026-10-24T14:46:29Z",
       "kennzahlen", _KZ,
       "Baukörper auf dem höchsten Geländepunkt seiner Ecken; Wandhöhe je Wand (#132)"),
    _e("gk-dachraum", "2026-10-24", _SS, "8f8279d", "2026-10-24T16:06:53Z",
       "kennzahlen", _KZ,
       "Gebäudeklasse zählt den Dachraum, in dem ein Aufenthaltsraum möglich "
       "ist; vorher zu niedrig"),
    _e("festgesetzt-fundstelle-140", "2026-10-27", _SS, "e067d31", "2026-10-27T08:34:42Z",
       "kennzahlen", _KZ,
       "Planwerte heißen nur mit Fundstelle festgesetzt, sonst platzhalter; die "
       "Art der Nutzung senkt den Abstandsflächenfaktor nur als Festsetzung (#140)"),
    _e("dachazimut-konvergenz", "2026-11-06", _SS, "5b584ea", "2026-11-06T15:26:30Z",
       "kennzahlen", _KZ,
       "Dachazimute und Nordsektor der Solarpflicht vom geografischen Nord; vorher "
       "zählte eine Fläche knapp außerhalb des Nordsektors als Nordfläche"),
    _e("satz5-dachgeschoss-141", "2026-10-27", _SS, "df86814", "2026-10-27T12:08:41Z",
       "kennzahlen", _KZ,
       "§ 6 Abs. 5 Satz 5 zählt ein Dachgeschoss mit möglichem Aufenthaltsraum als "
       "Geschoss; § 2 Abs. 4 als nicht gerechnet; Vorbehalt der Gebäudeklasse "
       "berichtigt (#141 k, l, m)"),
    # Projekt-Config-Fragment: was in ihm steht (Geschosshoehe, GH, GK)
    _e("herkunft-annahmen", "2026-10-24", _SS, "2a08f63", "2026-10-24T02:58:02Z",
       "fragment", _FR, "Geschosshöhe aus der Plan-Datei ist eine Annahme (platzhalter)"),
    _e("hoehenbezug-132", "2026-10-24", _SS, "b537d45", "2026-10-24T14:46:29Z",
       "fragment", _FR, "Gebäudehöhe vom höchsten Geländepunkt der Ecken (#132)"),
    _e("gk-dachraum", "2026-10-24", _SS, "8f8279d", "2026-10-24T16:06:53Z",
       "fragment", _FR, "Gebäudeklasse zählt den Dachraum; vorher zu niedrig"),
    _e("festgesetzt-fundstelle-140", "2026-10-27", _SS, "e067d31", "2026-10-27T08:34:42Z",
       "fragment", _FR, "Planwerte ohne Fundstelle sind platzhalter, nicht festgesetzt (#140)"),
    # Residualwert
    _e("bestand-130-1", "2026-10-24", _SS, "78761c1", "2026-10-24T02:39:06Z",
       "residualwert", _RW, "Abbruch des Bestands als Posten, nicht beziffert (#130)"),
    _e("nhk-stufe-4", "2026-10-24", _SS, "3f53ba6", "2026-10-24T16:46:52Z",
       "residualwert", _RW, "NHK-Standardstufe ohne Angabe 4 statt 3; Kosten höher, "
       "tragbarer Preis niedriger"),
    # amtlich (#160): Registerwerte hiessen festgesetzt, wie ein Planwert
    _e("amtlich-149-kontext", "2026-11-07", _SC, "2e7bca6", "2026-11-07T14:46:30Z",
       "kontext", ("grundstueck",),
       "Katasterfläche heißt amtlich, nicht festgesetzt (DR-0020 Nachtrag IV, #160)",
       betrifft=lambda d: str((d.get("grundstueck") or {}).get("flaeche_herkunft") or "")
       .startswith("festgesetzt")),
    _e("amtlich-149", "2026-11-07", _SS, "b0fba55", "2026-11-07T14:46:44Z",
       "machbarkeit", ("annahmen",),
       "Registerwerte heißen amtlich, nur mit Beleg; Kennwerte mit Quelle nutzer_gesetzt; "
       "festgesetzt nur noch für Festsetzungen eines Bebauungsplans (#160)"),
    _e("amtlich-149", "2026-11-07", _SS, "b0fba55", "2026-11-07T14:46:44Z",
       "residualwert", _RW,
       "Grunderwerbsteuer amtlich mit Fundstelle, Kennwerte mit Quelle nutzer_gesetzt (#160)"),
    _e("amtlich-149", "2026-11-07", _SS, "b0fba55", "2026-11-07T14:46:44Z",
       "kennzahlen", _KZ,
       "Dachangabe des Nutzers heißt nutzer_gesetzt, nicht festgesetzt (#160)"),
    _e("dach-begruendung-160", "2026-11-07", _SS, "9acd3db", "2026-11-07T18:47:59Z",
       "kennzahlen", _KZ,
       "Dachangabe ohne Begründung und der 35°-Vorschlag heißen platzhalter, nicht "
       "nutzer_gesetzt; die Solarpflicht rechnet dann über die Spanne des Überstands (#160)"),
    _e("grest-stand-160", "2026-11-08", _SS, "9dc4937", "2026-11-07T23:31:40Z",
       "residualwert", _RW,
       "Grunderwerbsteuer heißt abgeleitet, bis der geltende Stand der Norm belegt ist "
       "(DR-0020, Klarstellung „Fassung“); vorher amtlich, einen Rang zu stark"),
    # Renderpaket (paket.json)
    _e("hoehenbezug-132", "2026-10-24", _SS, "b537d45", "2026-10-24T14:46:29Z",
       "paket", _PA, "Entwurf steht im OBJ auf dem höchsten Geländepunkt der Ecken (#132)"),
    # #202 G1 (Chat 01, 21.11.2026): das Renderpaket nutzt obj._gebaeude — die
    # Wände des Bestands sind neu gebaut. Bilder aus älteren Paketen zeigen
    # andere Wände (Hinweis an Chat 16).
    _e("bestandsnetz-202-g1", "2026-11-21", _SC, "d7fa37a", "2026-11-21T17:41:57Z",
       "paket", _PA, "Bestandswände im OBJ neu gebaut (#202 G1): Wandoberkante aus dem "
       "Dachrand, freie Dachkanten mit T-Stoß, Stufenwand bis zur tieferen Dachfläche — "
       "Gauben, Rücksprünge und gefaltete Flächen hatten zu viele oder zu niedrige Wände"),
    # #209 (Chat 01, 22.11.2026, fünftes Blatt § 2 Nr. 1): Horizont feiner
    # abgetastet — die Besonnung im Beipackzettel eines älteren Pakets und im
    # gespeicherten Profil eines älteren Kontexts war bis 1,5° zu günstig.
    _e("horizont-abtastung-209", "2026-11-22", _SC, "7234c04", "2026-11-22T13:02:04Z",
       "paket", _PA, "Horizont feiner abgetastet (#209): die Besonnung im Beipackzettel "
       "älterer Pakete lag bis 1,5° Horizont zu günstig, an nahem Bestand bis 5,7 h"),
    # #208 (Chat 01, 22.11.2026, siebtes Blatt § 6): der Bestand im Paket ist
    # geheftet wie im Export und auf der 3D-Seite; ältere Pakete zeigen ihn
    # ungeheftet (Volumen an den Referenzlagen bis 1,8 % zu groß).
    _e("bestand-heften-208", "2026-11-28", _SS, "09721dc", "2026-11-28T08:28:07Z",
       "paket", _PA, "Bestand im Renderpaket geheftet (#208): Dach an den Umriss gelegt, "
       "Wandoberkante aus dem Dachrand — ältere Pakete zeigen ein anderes Netz als Export "
       "und 3D-Seite"),
    _e("horizont-abtastung-209-kontext", "2026-11-22", _SC, "7234c04", "2026-11-22T13:02:04Z",
       "kontext", ("horizont", "besonnung"),
       "Horizont feiner abgetastet (#209): gespeichertes Profil ohne Fassungsmarke ist grob; "
       "neu_gerechnet tastet es neu ab, die gespeicherte Besonnung kann zu günstig sein",
       # Nur ein Profil ohne Fassungsmarke ist betroffen (ein neu erzeugtes trägt 2).
       betrifft=lambda d: ((d.get("horizont") or {}).get("abtastung") or {}).get("fassung", 1) < 2),
)

# Wo je Artefaktart erzeugt_mit und das Datum stehen. Aeltere Kennzahlen
# heissen gerechnet_am, das Fragment fuehrt den Stand an der Huelle.
_ORT = {
    "kontext": (lambda d: d.get("erzeugt_mit"), lambda d: d.get("erzeugt_am")),
    "kennzahlen": (lambda d: d.get("erzeugt_mit"), lambda d: d.get("gerechnet_am")),
    "residualwert": (lambda d: d.get("erzeugt_mit"), lambda d: None),
    # Die Studie (machbarkeit.json) seit #160; aeltere tragen nur erzeugt_am.
    "machbarkeit": (lambda d: d.get("erzeugt_mit"), lambda d: d.get("erzeugt_am")),
    "paket": (lambda d: d.get("erzeugt_mit"), lambda d: None),
    "fragment": (
        lambda d: ((d.get("randbedingungen") or {}).get("bauhuelle") or {}).get("erzeugt_mit"),
        lambda d: ((d.get("randbedingungen") or {}).get("bauhuelle") or {}).get("stand")),
}

ZUSTAENDE = ("ueberholt", "moeglicherweise", "unbekannt")


def pruefe(artefakt: str, daten: dict) -> list[dict]:
    """Welche Entscheide dieses Artefakt ueberholt haben (koennten).

    Rueckgabe je betroffenem Entscheid: {"id", "datum", "was", "zustand"}
    mit zustand in ZUSTAENDE. Leere Liste: kein bekannter Entscheid
    betrifft es.
    """
    hol_mit, hol_am = _ORT[artefakt]
    mit = hol_mit(daten) or {}
    am = str(hol_am(daten) or "")[:10]
    raus = []
    for e in ENTSCHEIDE:
        if e["artefakt"] != artefakt or not any(f in daten for f in e["felder"]):
            continue
        if e.get("betrifft") and not e["betrifft"](daten):
            continue
        fassung = mit.get(e["repo"]) or {}
        zeit = fassung.get("zeit")
        if zeit:
            if zeit >= e["wirksam"]:
                continue
            # Nicht eingecheckter Code kann den Entscheid schon enthalten.
            zustand = "moeglicherweise" if fassung.get("sauber") is False else "ueberholt"
        elif am:
            zustand = "ueberholt" if am < e["wirksam"][:10] else "moeglicherweise"
        else:
            zustand = "unbekannt"
        raus.append({"id": e["id"], "datum": e["datum"], "was": e["was"],
                     "zustand": zustand})
    return raus


_WORT = {"ueberholt": "Überholt", "moeglicherweise": "Möglicherweise überholt",
         "unbekannt": "Fassung unbekannt"}


def saetze(artefakt: str, daten: dict) -> list[str]:
    """Je Befund ein Satz fuer Menschen — leer, wenn nichts betroffen ist."""
    return [f"{_WORT[b['zustand']]} durch den Entscheid vom "
            f"{b['datum'][8:10]}.{b['datum'][5:7]}.{b['datum'][:4]}: {b['was']}."
            for b in pruefe(artefakt, daten)]
