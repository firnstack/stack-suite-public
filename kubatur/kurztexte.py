"""Kurztexte aus den Rechtstexten (v0.7, Abschnitt D; Chat 01, 08.11.2026).

Wörtlich übernommen; geändert wird hier und nur über Chat 01. Texte, die
schon an ihrer Stelle wohnen, stehen dort (Verwendung und Vorbehalt in
bestand_export.py, Hinweis am Export in bestandseite.py, Satz unter dem
Luftbild in luftbild.py, Vermerk in beispielrechnung.py).

Nicht übernommen, mit Grund (an Chat 01 gemeldet):
* Fußzeile „Datenlizenz Deutschland – Zero“ für alle Quellen: falsch für die
  Bauleitpläne (#142, Lizenz nicht geklärt) und die Wasserschutzgebiete. Der
  Fuß des Dienstes nennt die Lizenzen je Quelle.
* Häkchen „Ich habe die Nutzungsbedingungen gelesen“: Anwaltsfrage.
"""

# Startbildschirm, vor dem ersten Lauf (öffentlich: nur dort stimmen die 24 Stunden).
START = ("Der Dienst gilt für Grundstücke in Nordrhein-Westfalen. "
         "Eingaben und Ergebnisse werden nach 24 Stunden gelöscht.")

# Cookie-Hinweis ohne Einwilligung (technisch notwendig).
COOKIE = ("Dieser Dienst setzt ein technisch notwendiges Sitzungs-Cookie. Es enthält nur "
          "eine zufällige Kennung und dient nicht dem Tracking.")

# Warteschlange voll (503); n aus Retry-After.
AUSGELASTET = "Der Dienst ist gerade ausgelastet. Bitte versuchen Sie es in {n} Minuten erneut."

# Kennzeichnung als Erprobung, auf jeder Seite des öffentlichen Dienstes
# (DR-0027 Nachtrag 08.11.2026 (V)). WORTLAUT: Chat 01, Einbauliste zur
# Lesefassung v1.0 vom 13.11.2026.
ERPROBUNG = ("Erprobung: Dieser Dienst wird erprobt und ist noch nicht freigegeben. "
             "Ergebnisse ohne Gewähr; die Rechtstexte sind noch nicht abschließend geprüft.")

# Wasserschutzgebiete: seit 15.11.2026 ausgewertet (Datei unter Zero 2.0,
# Entscheid des Gründers). Bis dahin stand hier „nicht ausgewertet (Lizenz
# ungeklärt)“ (DR-0027 Nachtrag (VI) Ziff. 3). Fehlt der Bestand, sagt die
# Zeile dasselbe wie bei den Überschwemmungsgebieten.
WSG_NICHT_GEPRUEFT = "in dieser Auskunft nicht geprüft — der Landesdatensatz liegt nicht vor"

# Der Schalter Neubau · Erweitern (U3; Gründer 19.12.2026 ohne „Bestand“). Die Lesart je Stellung in
# einem Satz; bei Neubau die Abbruchzeile (DR-0027 Nachtrag II: in der
# öffentlichen Fassung keine Abbruchkosten).
# Richtung (DR-0032, DR-0029 Nachtrag II Ziff. 8; Chat 01 und Gründer
# 15.11.2026): Ohne Abbruchkosten ist der tragbare Preis zu hoch — das sagt die
# Zeile, sonst ginge sie zugunsten des Entwurfs.
ABBRUCH_NICHT_ENTHALTEN = ("Abbruchkosten: in dieser Fassung nicht enthalten; "
                           "der tragbare Preis ist insoweit zu hoch.")
LESART_ERWEITERN = "Erweitern: Der Bestand bleibt und zählt in GRZ und GFZ mit."
BESTAND_TITEL = "Bestand auf dem Grundstück"
BESTAND_KEINER = "Auf dem Grundstück ist kein Bestand bekannt. Erweitern entfällt."
LESART_NEUBAU = ("Neubau: Der Bestand würde ersetzt. Die Zahlen hier sind mit Bestand gerechnet "
                 "(strengere Lesart); ohne ihn rechnet die 3D-Seite.")

# Freitextfeld (Begründung am Dach).
FREITEXT = ("Bitte keine Angaben zu Personen eintragen. "
            "Der Text bleibt höchstens 24 Stunden in Ihrer Sitzung.")

# Häkchen vor dem ersten Lauf (DR-0027 Nachtrag 13.11.2026 (IX), Einbauliste
# Nr. 26). WORTLAUT des Häkchens: Chat 01. Der Hinweis bei fehlendem Häkchen
# ist ein Vorschlag von Chat 08 vom 14.11.2026, von Chat 01 zu bestätigen.
HAEKCHEN = "Ich habe die Nutzungsbedingungen gelesen."
HAEKCHEN_HTML = 'Ich habe die <a href="/nutzungsbedingungen">Nutzungsbedingungen</a> gelesen.'
HAEKCHEN_FEHLT = ("Bitte bestätigen Sie zuerst, dass Sie die Nutzungsbedingungen "
                  "gelesen haben. Ohne diese Bestätigung startet keine Auskunft.")

# Kontaktformular (T8). WORTLAUT der ersten drei Sätze: Rechtstexte-Entwürfe
# v0.9 von Chat 01, Kurztexte D (08.11.2026). Die übrigen sind Vorschläge von
# Chat 08 vom 14.11.2026, von Chat 01 zu bestätigen.
KONTAKT_HINWEIS = ("Bitte keine Anschrift, kein Flurstück und keine Angaben zu Dritten "
                   "eintragen. Wir leiten Ihre Nachricht als E-Mail an uns weiter und "
                   "speichern sie nicht auf diesem Server. Die E-Mail-Adresse brauchen wir "
                   "nur für die Antwort. Mehr:")
KONTAKT_GESENDET = "Ihre Nachricht ist abgeschickt."
KONTAKT_FEHLER = "Das Senden hat nicht geklappt. Bitte schreiben Sie an {email}."
# Vorschläge Chat 08:
KONTAKT_ZU_VIELE = ("Von hier kamen in der letzten Stunde schon mehrere Nachrichten. "
                    "Bitte versuchen Sie es später noch einmal oder schreiben Sie an {email}.")
KONTAKT_ABGELAUFEN = ("Das Formular ist abgelaufen. Bitte senden Sie es noch einmal; "
                      "Ihre Eingaben stehen noch darin.")
KONTAKT_AUS = "Schreiben Sie uns bitte eine E-Mail an {email}."


# #201 (Chat 01, 16.11.2026): Ausfall eines Dienstes des Landes. Wortlaut von
# Chat 01; „Nicht beantwortet:“ steht schon als Titel der Kachel. {gegenstand}
# je Schritt aus DIENST_GEGENSTAND — die Nomen müssen zu dem passen, was der
# Schritt wirklich holt (Vorschlag Chat 08, von Chat 01 zu bestätigen).
DIENST_NICHT_ERREICHBAR = ("Der Dienst des Landes für {gegenstand} ist gerade nicht erreichbar. "
                           "An Ihrer Eingabe liegt es nicht. Bitte versuchen Sie es später noch einmal.")
DIENST_GEGENSTAND = {
    "1 Adresse auflösen": "die Adresssuche",
    "2 Geodaten holen": "die Geodaten (Flurstücke, Gebäude, Gelände)",
}
# Die Zeile des Schrittes in „Wie weit es kam“; die technische Meldung steht
# in der Klappe darunter.
SCHRITT_NICHT_ERREICHBAR = "Dienst des Landes nicht erreichbar"


# U2.1 „Das rechnen wir jetzt“ (Vorschlag Chat 08, 17.11.2026; von Chat 01 zu
# lesen vor dem Deploy von U2). Kein zweites Häkchen (Chat 01, 15.11.2026).
ZUSAMMENFASSUNG = ("Gefunden ist das Flurstück unten. Gerechnet wird genau dieses — "
                   "prüfen Sie es, bevor Sie die Prüfung starten.")
ZUSAMMENFASSUNG_MEHRERE = ("Es sind {n} Flurstücke. Gerechnet wird mit dem gemeinsamen Umring "
                           "und der Summe der amtlichen Flächen.")
# Wortlaut Chat 01 (17.11.2026): „führt keine“ war doppeldeutig. Der Satz zum
# Bestandsexport für den Energieberater ist mit dem Export gegangen
# (DR-0029-Nachtrag org#24, 19.12.2026).
ZUSAMMENFASSUNG_OHNE_PLZ = "nicht angegeben. Die amtliche Adresssuche liefert keine."
ZUSAMMENFASSUNG_FALSCH = "Nicht das gemeinte Grundstück?"
# U2.2 (Chat 01, 15.11.2026: Vorführung ohne Häkchen unter drei Bedingungen);
# Vorschlag Chat 08, von Chat 01 zu lesen.
# Wortlaut Chat 01 (17.11.2026): „Beispielrechnung“ wie Nutzungsbedingungen § 5
# und der Vermerk auf den Vorführseiten — dieselbe Sache heißt überall gleich.
VORFUEHRUNG_OHNE_HAEKCHEN = "Beispielrechnung mit erfundenen Daten, ohne Ihre Eingabe und ohne Abruf bei Dritten."

# Fehlende Luftbildkachel (Chat 01, 20.11.2026, Wortlaut): nur sichtbar, wenn
# ein Fehler auftritt, nach höchstens einer Wiederholung; keine Ursache.
LUFTBILD_LUECKE = "Teile des Luftbilds konnten nicht geladen werden."

# P2 Lage-Chips (Chat 01, 20.11.2026, § 4): was die ausgewertete Datei NICHT
# zeigt — ein Satz je Thema, beim Klick auf den Chip. „Kein Treffer“ ist eine
# Aussage über die Datei, nicht über das Grundstück.
CHIP_ZEIGT_NICHT = {
    "hochwasser": "Die Gefahrenkarte zeigt berechnete Hochwasser an Gewässern. "
                  "Starkregen und Grundwasser zeigt sie nicht, und ob eine "
                  "Schutzanlage davorsteht, steht nicht in der Datei.",
    # „Ob hier gebaut werden darf, entscheidet die Untere Wasserbehörde.“ entfiel
    # (E9, Chat 01 28.11.2026: Fundstelle oder streichen). Gelesen am 29.11.2026
    # auf recht.nrw.de: § 84 Abs. 1 LWG NRW (Fassung ab 30.10.2026) — braucht ein
    # Vorhaben eine andere Zulassung (Baugenehmigung), schließt sie die
    # Genehmigung nach § 78 Abs. 5 WHG ein; entschieden wird im Einvernehmen mit
    # der Wasserbehörde. Die Zuständigkeit bestimmt erst die ZustVU (§ 117 LWG,
    # § 1 Abs. 3 ZustVU: Kreise und kreisfreie Städte, soweit nichts anderes
    # bestimmt). Der Satz stimmte so nicht; ein Ersatz liegt bei Chat 01.
    "uesg": "Die Datei zeigt festgesetzte, vorläufig gesicherte und ermittelte "
            "Überschwemmungsgebiete.",
    "wsg": "Die Datei zeigt die Schutzzonen. Was in einer Zone verboten ist, "
           "steht nur in der Verordnung des Gebiets.",
    # Zahlen aus sitecontext.umgebungslaerm (KARTENBEGINN, SCHWELLEN), von
    # lagechips eingesetzt — eine Stelle (Chat 01, 21.11.2026, § 2).
    "laerm": "Die landesweite Lärmkarte zeigt nur Straße und Schiene außerhalb der "
             "Ballungsräume; Industrie und Flugverkehr enthält die Datei nicht. "
             "Sie führt den Tag-Abend-Nacht-Pegel (LDEN, ab "
             "{beginn_den} dB) und den Nachtpegel (LNight, ab {beginn_ngt} dB) in "
             "Klassen; gerechnet wird mit der Untergrenze der Klasse.{ziel} Einen "
             "Lärmpegelbereich nach DIN 4109 ergibt die Karte nicht.",
}
CHIP_NICHT_KARTIERT_LAERM = ("Hier kartiert die Stadt selbst (§ 47c BImSchG); "
                             "für diese Lage nicht ausgewertet.")
CHIP_NICHT_GEPRUEFT = "Die landesweite Datei lag für diese Auskunft nicht vor."
# #205 (c), #198 Nachtrag (Chat 01, 21.11.2026): Rückhalteflächen und früher
# überflutete Gebiete führt nur der Kartendienst des Landes, nicht die Datei
# (sitecontext.ueberschwemmungsgebiet, nur_dienst). Kein „kein Verbot“ ohne
# Fundstelle, sondern „nicht geprüft“; der Weg zur zuständigen Stelle bleibt.
# „zuständig ist die Untere Wasserbehörde“ entfiel (Chat 01, 22.11.2026): ohne
# Fundstelle im Register kein Satz zur Zuständigkeit.
CHIP_UESG_HINWEIS = ("Der Kartendienst des Landes zeigt hier eine rückgewinnbare Rückhaltefläche "
                     "oder ein früher überflutetes Gebiet. Ob das für Ihr Vorhaben etwas ändert, "
                     "ist nicht geprüft.")
# Steht im Lärm-Satz nur, wenn der Chip nicht schon „über UBA-Ziel“ sagt —
# sonst stünde das Ziel zweimal da (Sichtprüfung 21.11.2026).
CHIP_LAERM_ZIEL = (" Das kurzfristige Umwelthandlungsziel des Umweltbundesamts liegt bei "
                   "{ziel_den} dB LDEN und {ziel_ngt} dB LNight — eine Empfehlung für die "
                   "Lärmaktionsplanung, kein Grenzwert für Ihr Vorhaben.")
# Wortlaut Chat 01 (21.11.2026), Zahlen aus sitecontext.umgebungslaerm.UBA_ZIEL
CHIP_LAERM_UEBER_ZIEL = ("Hier liegt der Pegel über dem kurzfristigen Umwelthandlungsziel "
                         "des Umweltbundesamts ({ziel_den} dB LDEN, {ziel_ngt} dB LNight). "
                         "Das ist eine Empfehlung für die Lärmaktionsplanung, kein "
                         "Grenzwert für Ihr Vorhaben.")
# Lärm, Sammelwert nicht_kartiert ohne „außerhalb des Bestandes“ (Block 160)
CHIP_LAERM_ABDECKUNG_OFFEN = ("Ob der Landesbestand diese Gemeinde führt, ist nicht "
                              "geprüft — der amtliche Gemeindeschlüssel fehlt.")
# Hochwasser ohne Szenario-Treffer, Schutzebene nicht ausgewertet: nicht schlicht
# „kein Treffer“ (DR-0032; Chat 01, 21.11.2026, § 2). Nicht „Schutzanlage offen“ —
# das liest sich wie „das Tor steht offen“.
CHIP_HW_SCHUTZ_OFFEN = "kein Treffer, Schutz nicht geprüft"

# Steckbrief (Chat 01, 20.11.2026, § 4): Planungsrecht nur als Fund im
# Datensatz, nie „§ 34“ oder „kein Bebauungsplan“ als Aussage.
# „die Stadt“ war falsch (Chat 01, 29.11.2026): Bauleitpläne stellt die
# Gemeinde auf, § 2 Abs. 1 Satz 1 BauGB; Fundstelle baugb-2-1-gemeinde.
STECKBRIEF_KEIN_PLAN = ("kein Treffer im Datensatz (lückenhaft), zuständig ist "
                        "die Gemeinde (§ 2 Abs. 1 BauGB)")
# Ansprechpartner in Wasserfragen (Chat 01, 29.11.2026, E9 Nr. 3): ein
# Wortlaut, mit Fundstelle (lwg-nrw-114-3-untere-wasserbehoerde). Vorher
# stand an drei Stellen „Untere Wasserbehörde der Gemeinde oder des Kreises“
# — die Gemeinde ist keine. Als Ansprechpartner, nicht als Entscheider.
WASSERBEHOERDE = "Wasserbehörde des Kreises oder der kreisfreien Stadt (§ 114 Abs. 3 LWG NRW)"
STECKBRIEF_PLAN_URKUNDE = "Festsetzungen stehen in der Planurkunde."

# P1 Startseite (Chat 01, 20.11.2026, § 3). Die Zeile unter dem Knopf, im
# Wortlaut von Chat 01: Geltungsbereich und Löschzusage im Augenblick der
# Eingabe. KT.START bleibt der Satz der Seite „So funktioniert es“.
# Gründer 21.11.2026 auf Rat von Chat 01: kein Urteil als Erstes auf dem
# Bildschirm; „Lohnt sich das?“ bleibt auf der 3D-Seite.
START_UEBERSCHRIFT = "Vorprüfung für ein Grundstück"
START_ZEILE = "Nur Nordrhein-Westfalen · Eingaben werden nach 24 Stunden gelöscht."
# Leitstand (Gründer 12.12.2026): der Geltungsbereich deutlich über dem
# Eingabefeld, nicht nur in der kleinen Zeile darunter. Derselbe Wortlaut
# wie in START_ZEILE, kein neuer Text.
NUR_NRW = START_ZEILE.split(" · ")[0]
# Der Link mit den Grenzen im Namen (DR-0026: sie dürfen nicht wegfallen).
SO_GEHT_ES = "So funktioniert es – und was es nicht kann"
BEISPIEL_ANSEHEN = "Beispiel ansehen"
# Design-Release A1 (Vorlage „Start“ der Konzept-Leinwand, 13.12.2026): der
# erste Bildschirm bleibt wie P1 (Feld, Häkchen, Zeile, Link, Cookie); darunter
# die drei Schritte, die sechs Stationen und die Grenzen. Kein Satz verspricht
# eine Dauer: der erste Lauf in einer Gegend lädt Geobasisdaten.
LAUF_NICHTS_TUN = ("Die Seite lädt von allein weiter. Sie können sie offen lassen oder "
                   "später über denselben Link zurückkehren, innerhalb von 24 Stunden.")
START_EYEBROW = "Vorprüfung"
START_UNTERZEILE = ("Adresse eingeben und sehen, was auf dem Grundstück möglich ist. "
                    "Jede Zahl nennt ihre Quelle.")
BEISPIEL_ZUSATZ = "erfundenes Grundstück am Musterweg"
START_SCHRITTE = (
    ("Adresse eingeben", "Oder ein Flurstück. Mehrere Flurstücke gehen auch."),
    ("Amtliche Daten laden", "Flurstück, Gebäude, Gelände und Nutzung aus Geobasis NRW. "
                             "Kein Konto bei Dritten."),
    ("Auskunft lesen", "Sechs Stationen von Ort bis Voranfrage, jede Zahl mit Herkunft."),
)
START_STATIONEN = (
    ("01", "Ort", "Flurstück, Nutzung, Gelände und Nachbarn auf einer Karte."),
    ("02", "Recht", "Der planungsrechtliche Rahmen, mit Quelle je Wert."),
    ("03", "Kubatur", "Baukörper im 3D-Modell stellen und Varianten vergleichen."),
    ("04", "Kennwerte", "GRZ, GFZ, Höhe und Abstandsflächen gegen die Grenze."),
    ("05", "Wirtschaftlichkeit", "Was ein Grundstück höchstens kosten darf, aus Ihren Kennwerten."),
    ("06", "Voranfrage", "Fragen an die Behörde, aus den offenen Befunden gemacht."),
)
START_GRENZEN = (
    ("Vorprüfung, kein Gutachten.", "Keine Aussage zur Genehmigung und keine Entscheidungsgrundlage."),
    ("Zahlen mit Herkunft.", "Was nur angenommen ist, steht als Platzhalter da und wird so benannt."),
    ("Nur Nordrhein-Westfalen.", "Andere Länder gibt es heute nicht."),
)
# Die Hinweise der früheren Klappe „Keine Hausnummer, mehrere Flurstücke?“:
# jetzt im Platzhalter des Feldes und in der Meldung bei Abbruch oder Auswahl.
EINGABE_PLATZHALTER = "Adresse oder Flurstück, mehrere mit ;"
EINGABE_HINWEIS = ("Keine Hausnummer? Das Flurstück eingeben, z. B. „{flurstueck}“. "
                   "Mehrere Flurstücke? Adressen mit Semikolon trennen, z. B. „Musterweg 8, "
                   "Musterstadt; Musterweg 10, Musterstadt“.")

# R3 „Bild sichern“ (Chat 01, 20.11.2026, § 5): Vermerkband UNTER dem Bild,
# Teil des Bildes. Zeile 1 mit Name des Dienstes und Tag des Sicherns; Zeile 2
# der Luftbildsatz, wie er unter der Ansicht steht (luftbild.hinweis); Zeile 3
# die Quellen, soweit im Bild. Beim Demo-Datensatz als ERSTE Zeile der Satz
# aus DR-0027 Nachtrag II.
BILD_ZEILE1 = ("Vorprüfung aus {dienst}, in Erprobung: kein Gutachten, keine "
               "Entscheidungsgrundlage. Auskunft vom {auskunft}.")
# Wenn der Lauf keinen Tag der Auskunft trägt — nie der Tag des Sicherns.
BILD_AUSKUNFT_UNBEKANNT = "unbekannten Tag (nicht vermerkt)"
# DR-0027 Nachtrag 27.10.2026 (II) Ziff. 4 d, #147
BILD_VORSILBE_DEMO = "BEISPIEL_"
BILD_DEMO = "Beispielbild – erfundener Datensatz, keine Aussage zu Ihrem Grundstück"
# Im Bild: Grundstück und Bestand (ALKIS), Gebäude (LoD2), Gelände (DGM).
# Bauleitpläne, Lärm und Wasser sind keine Ebene des Bildes.
BILD_QUELLEN = ("Daten: Land NRW (Geobasis NRW: Liegenschaftskataster ALKIS, "
                "3D-Gebäudemodell LoD2, Digitales Geländemodell), Datenlizenz "
                "Deutschland – Zero – Version 2.0.")
BILD_QUELLEN_DEMO = "Daten: erfunden (Demo-Datensatz Musterweg)."
# Am Knopf, wie am Export-Knopf (bestandseite.HINWEIS_EXPORT).
BILD_HINWEIS = ("Das Bild zeigt Ihr Grundstück samt Umgebung. Wenn Sie es weitergeben, "
                "geben Sie diese Angaben mit weiter.")
BILD_KNOPF = "Bild sichern"
# Bild ohne Entwurf (Gründer 11.12.2026: „eine Karte ohne neue Kubatur
# exportieren“): Lage, Bestand, Nachbarn, Grenze und Baufenster; kein Körper
# des Entwurfs, keine Abstandsflächen, keine Erschließung. Die Zeile im Band
# sagt es, damit das Bild nicht als „hier ist nichts geplant“ gelesen wird.
BILD_KNOPF_OHNE_ENTWURF = "Bild ohne Entwurf sichern"
BILD_OHNE_ENTWURF = "Ohne Entwurf: gezeigt sind Grundstück, Bestand und Umgebung, keine neue Kubatur."


# Projektassistent (Design-Release A1, Tafel „Projektassistent“, vom Gründer
# 13.12.2026 für gut befunden). Schritt 2 „Vorhaben“ steht auf der Seite
# „Das rechnen wir jetzt“ (U2.1). Die Wahl ist nur die Stellung, mit der die
# Auskunft aufgeht (#neubau, #erweitern): gerechnet wird dasselbe, umstellen
# lässt es sich dort ohne neue Rechnung. Voreinstellung Neubau (Gründer
# 19.12.2026; vorher Bestand nach DR-0029, Nachtrag bei Steuern). Die Tabelle sagt, was heute fehlt (#130 Horizont ohne eigenen
# Bestand, Abbruch ohne Kosten), statt es zu verschweigen.
ASSIST_EYEBROW = "Neue Prüfung"
ASSIST_SCHRITTE = (("Grundstück", ""), ("Vorhaben", "Neubau oder Erweitern"),
                   ("Prüfen", "rund eine Minute"))
ASSIST_FRAGE = "Was haben Sie mit dem Grundstück vor?"
ASSIST_UNTER = ("Die Wahl bestimmt, ob das Gebäude auf dem Grundstück mitzählt. Sie lässt sich "
                "in der Auskunft jederzeit umstellen, ohne neu zu rechnen.")
ASSIST_VOREINSTELLUNG = "Voreinstellung"
# (Wert, Titel, Untertitel, was man erfährt)
# Gründer 19.12.2026 (Karte): Das Werkzeug ist für Projektentwickler, „Bestand
# halten“ und Sanierung gehören ins Energieberater-Werkzeug. Zwei Wahlen,
# Neubau voreingestellt; Erweitern nur, wo schon ein Gebäude steht.
ASSIST_WAHL = (("neubau", "Neubau", "Neu bauen, Bestand wird ersetzt",
                "Was auf dem Grundstück ginge, mit Abbruchzeile, wenn etwas steht."),
               ("erweitern", "Erweitern", "Anbau oder Aufstockung",
                "Was neben oder auf dem Bestand noch Platz hat. Nur, wenn schon ein Gebäude steht."))
ASSIST_TABELLE_TITEL = "Was sich mit der Wahl ändert"
# (Zeile, Neubau, Erweitern) in der Reihenfolge von ASSIST_WAHL; „offen“ am
# Ende wird als offen markiert.
ASSIST_TABELLE = (
    ("GRZ und GFZ", "ohne Bestand", "Bestand zählt mit, Rest wird gezeigt"),
    ("3D-Modell", "Bestand gestrichelt, entfällt", "Bestand sichtbar, neuer Körper daneben oder darauf"),
    ("Besonnung", "Nachbarn als Horizont", "Nachbarn als Horizont; eigener Bestand fehlt noch, offen"),
    ("Wirtschaftlichkeit", "Abbruchkosten nicht beziffert, tragbarer Preis insoweit zu hoch, offen",
     "keine Abbruchkosten"),
)
ASSIST_ZURUECK = "Zurück"
ASSIST_FUSSZEILE = "Nur Nordrhein-Westfalen · nach 24 Stunden gelöscht"
ASSIST_KNOPF = "Prüfung starten"

# Liste „Auf diesem Gerät“ (geraet.py; Steuern 13.12.2026, vier Bedingungen).
GERAET_TITEL = "Auf diesem Gerät"
GERAET_HINWEIS = ("Diese Liste steht nur in Ihrem Browser. Auf dem Server bleibt eine Prüfung "
                  "24 Stunden, dann ist sie gelöscht. Kein Konto.")
GERAET_LEEREN = "Liste auf diesem Gerät löschen"
GERAET_NOCH = "noch {h} Std."
GERAET_OEFFNEN = "öffnen"
# Merkschalter (Steuern 18.12.2026, Hinweis E aus dem Review von PR 14):
# die Liste wird nur auf ausdrücklichen Wunsch geschrieben, Standard aus.
GERAET_MERKEN = "Diese Prüfung auf diesem Gerät merken"
GERAET_MERKEN_KLEIN = "Nur in Ihrem Browser, 24 Stunden. Mehr in der"
