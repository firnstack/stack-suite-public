"""Kontaktformular (T8): eine Nachricht als E-Mail weiterleiten, nichts speichern.

Entscheide des Gründers 08.11.2026 (Rückmeldung 01 → 08, „Sofortpaket“):
Weg B über Microsoft Graph, ein Formular für Frage und Rückmeldung (Feld
„Anlass“), der `mailto:`-Link entfällt. Bau 14.11.2026.

**Was der Dienst tut.** Er nimmt E-Mail-Adresse, Nachricht, Anlass und —
freiwillig — einen Namen entgegen und schickt sie in DERSELBEN Anfrage über
Graph `sendMail` an das Postfach des Betreibers. Es gibt keine
Warteschlange, keine Ablage, kein Mail-Log, kein Cookie, keinen Bezug zur
Sitzung oder zu einem Lauf. Misslingt der Versand, sieht der Besucher es
sofort und bekommt die E-Mail-Adresse genannt.

**Anmeldung mit Zertifikat, nicht mit Geheimnis.** Microsoft Learn rät von
Client-Geheimnissen im Betrieb ab und empfiehlt Zertifikate
(how-to-add-credentials, gelesen 14.11.2026). Der private Schlüssel
entsteht auf der VM und verlässt sie nie; nach Entra geht nur das
öffentliche Zertifikat. Die Anmeldung ist eine kurze, signierte Assertion
(certificate-credentials: PS256, `x5t#S256`, aud = Token-Endpunkt,
iss = sub = Client-ID, exp höchstens 10 Minuten nach nbf). Signiert wird
mit `openssl` — die Standardbibliothek kann kein RSA.

**Beschränkt auf ein Postfach.** Die App hat in Entra KEINE
Mail.Send-Berechtigung, sondern in Exchange Online über „RBAC for
Applications“ die Rolle „Application Mail.Send“ nur für das
Absenderpostfach (application-rbac, gelesen 14.11.2026; eine Zustimmung in
Entra würde die Beschränkung aushebeln). Die Einrichtung beschreibt
`org/infra/machbarkeit/KONTAKT-EINRICHTEN.md`.

**Anmeldung und Senden liegen seit 19.12.2026 in site-context**
(`sitecontext/graphpost.py`, Apache-2.0), weil energieberatung denselben Weg
braucht und ein Dienst nicht aus dem anderen importieren soll (Roadmap C3).
Hier bleibt, was nur das Kontaktformular betrifft: Formular, Marke, Grenze,
Empfänger und der Text der Nachricht. Die Namen `lade`, `Versand`,
`KontaktFehler`, `assertion` und `zertifikat_der` bleiben gleich.

Nur Standardbibliothek und `openssl`. Kein Import aus stack-spec.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import threading
import time
from pathlib import Path

import _pfade  # noqa: F401  — legt site-context auf den Pfad
from sitecontext import graphpost as GP

PFLICHT = ("tenant", "client_id", "absender", "empfaenger", "schluessel", "zertifikat")
ANLAESSE = {"frage": "Frage an den Betreiber", "rueckmeldung": "Rückmeldung zum Werkzeug"}
BETREFF = "Kontaktformular machbarkeit.firn.build"
NACHRICHT_HOECHSTENS = 2000
NAME_HOECHSTENS = 100
KOERPER_HOECHSTENS = 16 * 1024
MARKE_GUELTIG_S = 2 * 3600
MARKE_FRUEHESTENS_S = 2          # schneller füllt nur ein Programm aus
JE_ADRESSE_STUNDE = 5            # Aufwandsmeldung 08.11.2026
GESAMT_STUNDE = 30               # zweiter Riegel gegen viele Adressen
KOEDER = "webseite"              # unsichtbares Feld; wer es füllt, ist kein Mensch
ANMELDUNG = GP.ANMELDUNG
GRAPH = GP.GRAPH
_ADRESSE = GP.ADRESSE


#: Der Versand ist misslungen. Die Meldung nennt nie Inhalt oder Adresse.
KontaktFehler = GP.GraphFehler


# ------------------------------------------------------------ Einrichtung ---

def lade(pfad: Path | str | None) -> tuple[dict | None, str]:
    """Die Einrichtung aus mail.yaml — oder None und der Grund (ohne Werte).

    Wie `graphpost.lade`, dazu der feste Empfänger des Formulars.
    """
    return GP.lade(pfad, pflicht=PFLICHT, adressen=("absender", "empfaenger"))


# --------------------------------------------------------------- Marke ---

class Marke:
    """Ein Formularwert aus Zeitpunkt und HMAC — Schutz ohne Cookie.

    Der Schlüssel entsteht beim Start des Dienstes und liegt nur im
    Arbeitsspeicher. Nach einem Neustart sind offene Formulare ungültig;
    der Besucher sieht dann „bitte noch einmal“, nicht eine stille Ablehnung.
    """

    def __init__(self, schluessel: bytes | None = None):
        self._s = schluessel or secrets.token_bytes(32)

    def neu(self, jetzt: float | None = None) -> str:
        t = str(int(jetzt if jetzt is not None else time.time()))
        return t + "." + hmac.new(self._s, t.encode(), hashlib.sha256).hexdigest()

    def gilt(self, wert: str, jetzt: float | None = None) -> bool:
        jetzt = jetzt if jetzt is not None else time.time()
        t, _, sig = (wert or "").partition(".")
        if not t.isdigit():
            return False
        soll = hmac.new(self._s, t.encode(), hashlib.sha256).hexdigest()
        alter = jetzt - int(t)
        return (hmac.compare_digest(soll, sig)
                and MARKE_FRUEHESTENS_S <= alter <= MARKE_GUELTIG_S)


# --------------------------------------------------------------- Grenze ---

class Grenze:
    """Höchstens fünf Nachrichten je Adresse und Stunde, dreißig insgesamt.

    Gezählt wird nicht die IP-Adresse, sondern ein Hash mit einem Salz, das
    beim Start entsteht und nur im Arbeitsspeicher liegt. Nach einer Stunde
    fällt jeder Eintrag heraus; nach einem Neustart ist alles weg.
    """

    def __init__(self):
        self._salz = secrets.token_bytes(16)
        self._je: dict[str, list[float]] = {}
        self._alle: list[float] = []
        self._sperre = threading.Lock()

    def darf(self, adresse: str, jetzt: float | None = None) -> bool:
        jetzt = jetzt if jetzt is not None else time.time()
        k = hashlib.sha256(self._salz + adresse.encode()).hexdigest()
        with self._sperre:
            frisch = lambda xs: [x for x in xs if jetzt - x < 3600]  # noqa: E731
            self._alle = frisch(self._alle)
            for schl in list(self._je):
                self._je[schl] = frisch(self._je[schl])
                if not self._je[schl]:
                    del self._je[schl]
            meine = self._je.get(k, [])
            if len(meine) >= JE_ADRESSE_STUNDE or len(self._alle) >= GESAMT_STUNDE:
                return False
            meine.append(jetzt)
            self._je[k] = meine
            self._alle.append(jetzt)
            return True


# ------------------------------------------------------------ Eingaben ---

def pruefen(felder: dict[str, list[str]]) -> tuple[dict | None, str]:
    """Die Eingaben — oder None und ein Satz für den Besucher."""
    def eins(n):
        return (felder.get(n) or [""])[0]
    anlass = eins("anlass")
    email = eins("email").strip()
    name = " ".join(eins("name").split())
    text = eins("nachricht").replace("\r\n", "\n").strip()
    if anlass not in ANLAESSE:
        return None, "Bitte wählen Sie einen Anlass."
    if not _ADRESSE.match(email):
        return None, "Bitte geben Sie eine gültige E-Mail-Adresse an, damit wir antworten können."
    if not text:
        return None, "Bitte schreiben Sie eine Nachricht."
    if len(text) > NACHRICHT_HOECHSTENS:
        return None, f"Die Nachricht ist zu lang (höchstens {NACHRICHT_HOECHSTENS} Zeichen)."
    if len(name) > NAME_HOECHSTENS:
        return None, f"Der Name ist zu lang (höchstens {NAME_HOECHSTENS} Zeichen)."
    return {"anlass": anlass, "email": email, "name": name, "nachricht": text}, ""


def nachricht(daten: dict, einrichtung: dict, fassung: str | None) -> dict:
    """Der Körper für Graph `sendMail`. Fester Betreff: Microsofts
    Nachrichtenverfolgung sieht Absender, Empfänger und Betreff — der
    Betreff soll dort nichts über den Besucher sagen."""
    zeilen = [f"Anlass: {ANLAESSE[daten['anlass']]}",
              f"Name: {daten['name'] or '—'}",
              f"E-Mail: {daten['email']}",
              f"Fassung des Dienstes: {fassung or 'unbekannt'}",
              "", daten["nachricht"]]
    return {"message": {
                "subject": BETREFF,
                "body": {"contentType": "Text", "content": "\n".join(zeilen)},
                "toRecipients": [{"emailAddress": {"address": einrichtung["empfaenger"]}}],
                "replyTo": [{"emailAddress": {"address": daten["email"]}}]},
            "saveToSentItems": False}


# ------------------------------------------------------------- Anmeldung ---

zertifikat_der = GP.zertifikat_der
assertion = GP.assertion


class Versand(GP.Versand):
    """Token holen und senden (`graphpost.Versand`), mit dem Text des Formulars."""

    def senden(self, daten: dict, fassung: str | None) -> None:
        self.sende(nachricht(daten, self.e, fassung))


# --------------------------------------------------------------- Seite ---

def formular(marke: str, werte: dict | None = None, meldung: str = "") -> str:
    """Das Formular. `werte` nur, um nach einem Fehler die Eingabe zurückzugeben."""
    import html
    import kurztexte as KT
    w = werte or {}
    e = lambda n: html.escape(w.get(n, ""))  # noqa: E731
    wahl = "".join(
        f'<option value="{k}"{" selected" if w.get("anlass") == k else ""}>{html.escape(v)}</option>'
        for k, v in ANLAESSE.items())
    return (
        (f'<p class="mangel" role="alert">{html.escape(meldung)}</p>' if meldung else "")
        + f'<p class="hinweis">{html.escape(KT.KONTAKT_HINWEIS)} '
          f'<a href="/datenschutz">Datenschutz</a>.</p>'
        + '<form method="post" action="/kontakt" class="kontakt">'
        + f'<input type="hidden" name="marke" value="{html.escape(marke)}">'
        + f'<p><label>Anlass<br><select name="anlass" required>{wahl}</select></label></p>'
        + f'<p><label>E-Mail-Adresse (für die Antwort)<br><input type="email" name="email" '
          f'required maxlength="320" value="{e("email")}"></label></p>'
        + f'<p><label>Name (freiwillig)<br><input type="text" name="name" '
          f'maxlength="{NAME_HOECHSTENS}" value="{e("name")}"></label></p>'
        + f'<p><label>Nachricht<br><textarea name="nachricht" required rows="8" '
          f'maxlength="{NACHRICHT_HOECHSTENS}">{e("nachricht")}</textarea></label></p>'
        + f'<p style="position:absolute;left:-9999px" aria-hidden="true"><label>Webseite '
          f'<input type="text" name="{KOEDER}" tabindex="-1" autocomplete="off"></label></p>'
        + '<p><button type="submit">Nachricht senden</button></p></form>')
