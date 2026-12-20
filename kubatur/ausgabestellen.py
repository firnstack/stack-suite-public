"""Alle öffentlichen Ausgabestellen des Dienstes, an einer Stelle (#227, B11).

Anlass (Chat 01, 29.11.2026): #216 sah nur `/stand`; dass dieselbe
Rohmeldung auch in der Klappe der Abbruchseite unter `/seite/…` stand, fand
erst die Sichtprüfung am Dienst. Gezählt werden muss jede Ausgabestelle, an
der Rohtext öffentlich werden kann, nicht eine genannte.

Je Weg:
  methode   GET oder POST
  weg       genau so, wie server.py ihn vergleicht (Präfix endet auf „/“)
  art       was zurückkommt: seite, json, datei, zip, weiterleitung, bild
  laufdaten trägt der Weg Daten eines Laufs (Eingabe, Schritttexte, Meldungen)?
  geprueft  welcher Block des Prüflaufs die Ausgabe auf Pfade, Befehle und
            Eingabe hält; bei laufdaten=False: warum keiner nötig ist

Block 181 liest die Wege aus server.py und hält sie in beide Richtungen gegen
diese Liste: ein neuer Weg ohne Eintrag ist rot, ein Eintrag ohne Weg auch.
"""
from __future__ import annotations

AUSGABESTELLEN = [
    # ---- ohne Laufdaten -------------------------------------------------
    {"methode": "GET", "weg": "/", "art": "seite", "laufdaten": False,
     "geprueft": "Startseite, feste Texte"},
    {"methode": "GET", "weg": "/so-funktioniert-es", "art": "seite", "laufdaten": False,
     "geprueft": "feste Texte"},
    {"methode": "GET", "weg": "/deck.gl.min.js", "art": "datei", "laufdaten": False,
     "geprueft": "Fremdbibliothek, sha256 in vendor/deck.gl.sha256"},
    {"methode": "GET", "weg": "/kubatur/deck.gl.min.js", "art": "datei", "laufdaten": False,
     "geprueft": "dieselbe Bibliothek"},
    {"methode": "GET", "weg": "/fonts/inter-latin-wght.woff2", "art": "datei", "laufdaten": False,
     "geprueft": "Schrift"},
    {"methode": "GET", "weg": "/robots.txt", "art": "datei", "laufdaten": False,
     "geprueft": "fester Text"},
    {"methode": "GET", "weg": "/fassung", "art": "json", "laufdaten": False,
     "geprueft": "Commit-Kurzhashes und Zahlen, keine Pfade (fassung.py)"},
    {"methode": "GET", "weg": "/version", "art": "json", "laufdaten": False,
     "geprueft": "wie /fassung"},
    {"methode": "GET", "weg": "/kontakt", "art": "seite", "laufdaten": False,
     "geprueft": "Formular, feste Texte"},
    {"methode": "GET", "weg": "/impressum", "art": "seite", "laufdaten": False,
     "geprueft": "Rechtstext (rechtstexte.py)"},
    {"methode": "GET", "weg": "/datenschutz", "art": "seite", "laufdaten": False,
     "geprueft": "Rechtstext (rechtstexte.py)"},
    {"methode": "GET", "weg": "/nutzungsbedingungen", "art": "seite", "laufdaten": False,
     "geprueft": "Rechtstext (rechtstexte.py)"},
    {"methode": "POST", "weg": "/kontakt", "art": "seite", "laufdaten": False,
     "geprueft": "Antwortseite des Formulars"},
    {"methode": "POST", "weg": "/vorfuehrung", "art": "weiterleitung", "laufdaten": False,
     "geprueft": "erfundener Datensatz"},
    # ---- mit Laufdaten ---------------------------------------------------
    # `geprueft` nennt hier nur Blöcke, die die Ausgabe tatsächlich auf
    # Rohmeldung, Pfad, Befehl oder Eingabe halten. Wo keiner das tut, steht
    # „offen“ — Block 181 zählt diese Lücken aus, statt sie zu verdecken.
    {"methode": "GET", "weg": "/lauf/", "art": "seite", "laufdaten": True,
     "geprueft": "Block 173, Block 175, Block 181, Block 184"},
    {"methode": "GET", "weg": "/stand/", "art": "json", "laufdaten": True,
     "geprueft": "Block 173, Block 181, Block 184"},
    {"methode": "GET", "weg": "/seite/", "art": "seite", "laufdaten": True,
     "geprueft": "Block 129, Block 173, Block 181, Block 184"},
    {"methode": "POST", "weg": "/auskunft", "art": "weiterleitung", "laufdaten": True,
     "geprueft": "Block 129, Block 175 (über die Kette, die er startet)"},
    {"methode": "POST", "weg": "/los/", "art": "weiterleitung", "laufdaten": True,
     "geprueft": "Block 199 (Weiterleitung, fertig und gescheitert)"},
    {"methode": "POST", "weg": "/uebernehmen/", "art": "weiterleitung", "laufdaten": True,
     "geprueft": "Block 184 (Fehlerantworten), Block 199 (Erfolgsweg)"},
    {"methode": "GET", "weg": "/kubatur/", "art": "seite", "laufdaten": True,
     "geprueft": "Block 183 (Sitzungskennung und Serverpfad im Quelltext), Block 199 (nach fertigem und gescheitertem Lauf; Befehlstexte der Werkzeugerklärung ausgenommen)"},
    {"methode": "GET", "weg": "/renderpaket/", "art": "zip", "laufdaten": True,
     "geprueft": "Block 199"},
    {"methode": "POST", "weg": "/modell/", "art": "zip", "laufdaten": True,
     "geprueft": "Block 199 (ZIP ausgepackt; Studie, ohne Bestand, unlesbar, Variante fehlt, gescheiterter Lauf)"},
    {"methode": "GET", "weg": "/voranfrage/", "art": "seite", "laufdaten": True,
     "geprueft": "Block 199"},
    {"methode": "GET", "weg": "/bericht/", "art": "seite", "laufdaten": True,
     "geprueft": "Block 199"},
    {"methode": "GET", "weg": "/luftbild/", "art": "bild", "laufdaten": True,
     "geprueft": "Block 199 (Kachel, Übersicht, Info, fremder Pfadteil, Dienst aus; echte Kachel nur am Dienst)"},
    {"methode": "GET", "weg": "/kennwerte/", "art": "json", "laufdaten": True,
     "geprueft": "Block 199 (Weiterleitung)"},
    {"methode": "POST", "weg": "/kennwerte/", "art": "json", "laufdaten": True,
     "geprueft": "Block 199 (Vorführung, unvollständig, Rechnung scheitert)"},
    {"methode": "POST", "weg": "/beispielrechnung/", "art": "json", "laufdaten": True,
     "geprueft": "Block 199 (Erfolg und gescheitert)"},
]
