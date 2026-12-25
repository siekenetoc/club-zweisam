# Club Zweisam – Bedienungsanleitung

Stand: 2026-11-30

Diese Anleitung beschreibt das Portal, die Verwaltung und die Einrichtung von
Push-Benachrichtigungen. Sie ersetzt keine rechtliche, therapeutische oder
medizinische Beratung.

---

## 1. Allgemeine Funktionsbeschreibung

Club Zweisam ist ein privater Kommunikations- und Spielraum für eine Dyade –
also zwei Hauptmitglieder, die ihre Beziehung bewusst gestalten. Das Portal
bündelt Gespräch, Wünsche, Spiele, Alltag und Anerkennung in einem geschützten
Rahmen.

Grundprinzipien:

- **Freiwilligkeit:** Alles ist ein Angebot. Ein Nein ist neutral und kostet
  keine Punkte.
- **Consent:** Grenzen werden vorher besprochen, jederzeit respektiert und
  nicht offengelegt.
- **Diskretion:** Sensible Felder werden verschlüsselt gespeichert; das Logbuch
  enthält keine Geheiminhalte.
- **Keine Gamification von Krisen:** Der Krisenmodus ist ein eigener Bereich
  ohne Punkte, Challenges oder Bewertung.
- **Kein Therapieersatz:** Bei Belastung oder Gefahr verweisen wir auf
  professionelle Hilfe.

Die Funktionen sind in vier gleich große Rubriken mit je vier Hauptfunktionen
gegliedert (Details in Abschnitt 1.1):

- **Alltag:** Lounge, Kalender (mit Überraschungen), Nachrichten, Logbuch
- **Nähe:** DateNight, Spielraum (mit Flüsterpost), Séparée (mit Gemeinsamkeiten), Zeitkapseln
- **Gespräch:** Deep Talk, Wünsche, Vorlieben, Erkenntnisse
- **Erinnern & Anerkennen:** Momente (mit Gleichklang und Museum/Rückblick), Galerie, Danke, Punkte

Zentrale Module:

| Modul | Zweck |
|---|---|
| Lounge | Täglicher Check-in, 3-Tage-Barometer, Wochenrückblick (Opt-in), Zusammenfassungen |
| Séparée | Geheime Antworten auf Karten, Match erst nach beidseitiger Freigabe |
| Gemeinsamkeiten | Freigegebene Séparée-Matches mit Antworten |
| Wünsche | Wünsche stellen, beantworten, bestätigen |
| Spielraum | Challenges mit Timer, Termin, Kalender und Tages-Deckel |
| Logbuch | Ereignis-Chronik ohne Inhalte |
| Zeitkapseln | Verschlüsselte Briefe/Notizen/Fragen mit Öffnungsdatum |
| Momente | Tagesfrage, Gleichklang, Erinnerungen und Museum |
| Deep Talk | Gespräch mit Agenda: starten, Leitfragen durchgehen, Runde schließen; Time-out |
| Krisenmodus | Separater Hilfebereich, keine Gamification |
| Punkte | Anerkennung, Belohnungen, beidseitige Rückbuchung |
| Privacy Shield | Schneller Decoy-Screen und lokaler PIN |
| Konto & Daten | Export und Löschung nach DSGVO |

### 1.1 Rubriken, Menüs und Navigation

Die Zuordnung der Funktionen ist eine zentrale Produktregel: Vier Rubriken mit
je vier Karten. Neue Funktionen werden als Unterfunktion einer bestehenden
Karte geführt oder lösen eine neue, ebenfalls vierfach besetzte Rubrik aus –
nicht als fünfte Karte einer Rubrik. **Krisenmodus** ist keine Rubrik, sondern
bleibt als Hilfe-Zugang im Kopfbereich, in der Navigation, im Footer und
kontextuell erreichbar. **Gemeinsamkeiten**, **Überraschungen**, **Flüsterpost**
und **Gleichklang/Museum** sind Unterfunktionen ihrer Hauptmodule.

Navigation:

- **Desktop (ab 1024 px):** Vier Rubrik-Trigger öffnen Mega-Menüs mit Claim,
  vier Funktionskarten und optionalen Unterlinks. Lounge und Nachrichten liegen
  zusätzlich als Schnellzugriff im Kopfbereich; Konto und Abmelden im Profilmenü.
- **Tablet (768–1023 px):** Schmale linke Rubrik-Leiste; Tippen öffnet ein
  Flyout mit demselben Inhalt (2×2-Karten), ohne Hover.
- **Smartphone (< 768 px):** Untere Tab-Leiste (Lounge, Rubriken, Chat, Profil).
  „Rubriken“ öffnet ein Vollbild-Sheet mit Suche, Sprung-Chips, vier Rubriken
  und Deep-Link über `?rubrik=<slug>`.
- **Landing:** Nach „Für wen“ folgt die animierte Story-Bühne, danach die
  Sektion „Vier Bereiche. Je vier Funktionen.“ mit allen 16 Karten. Das
  Phone-Mockup im Hero bleibt unverändert.
- **App-Schnittstelle:** `GET /api/v1/navigation/` liefert die
  berechtigungsgefilterten Rubriken, Karten, Unterlinks und Status-Hinweise.

---

## 2. Anleitung für Superadmins

### 2.1 Zugang

Superadmins nutzen:

- Django-Admin: `https://<domain>/admin/`
- Aggregierte Verwaltung: `https://<domain>/management/`

Superuser anlegen:

```bash
docker compose exec web python manage.py createsuperuser
```

### 2.2 Admin-Konto und App-Nutzung

Admin-Konten (`is_staff=True`, Superuser und Portal-Admins) verwalten das
Portal, nutzen aber **nicht** die Dyaden-App. Aufrufe von `/`, Clubraum,
Séparée, Lounge, Wünsche, Spielraum, Logbuch, Deep Talk, Krisenmodus oder
Punkten werden mit einem Hinweis auf Verwaltung/Django-Admin umgeleitet.
Persönliche Push-Kanäle sind für Staff-Konten deaktiviert.

Zum Testen der App immer einen **separaten Nicht-Staff-Account** verwenden:
ausloggen, normal registrieren oder im Django-Admin einen Benutzer ohne
`is_staff` anlegen. Admin- und Testkonto nicht mischen.

### 2.3 Aufgaben

- Audit-Log im Admin ansehen; es ist append-only und nicht editierbar.
- Break-Glass nur für Metadaten und freigegebene Matches beantragen.
- Vier-Augen-Prinzip: Bestätigung durch eine zweite Superadmin-Person.
- 24-Stunden-Fenster; jeder Zugriff erzeugt Audit-Eintrag und inhaltslose
  Nutzerbenachrichtigung.
- DSGVO-Export/-Löschung durchführen.
- Schlüsselrotation und Backups verantworten.
- Sicherheitsupdates einspielen.

### 2.4 Break-Glass

Erlaubt sind derzeit:

- Clubraum-Metadaten
- Mitgliedschafts-Metadaten
- geteilte Logbuch-Einträge
- freigegebene Matches

Technisch gesperrt sind Geheimantworten, Grenzen und Wünsche. Das ist gewollt;
ein Superadmin mit Datenbank- und Schlüsselzugriff kann technisch trotzdem
alles lesen. Der Schutz ist organisatorisch und durch Audit.

### 2.5 DSGVO und Aufbewahrung

```bash
docker compose exec web python manage.py gdpr_export --user <name|id> --output export.json
docker compose exec web python manage.py gdpr_delete --user <name|id> --confirm
docker compose exec web python manage.py roulette_purge
docker compose exec web python manage.py wishes_purge
```

Self-Service für Nutzer: `/konto/export/` und `/konto/loeschen/`.
Löschung anonymisiert das Konto; Audit-Einträge bleiben pseudonym erhalten.

### 2.6 Schlüsselrotation

1. Neuen Fernet-Schlüssel erzeugen.
2. `FIELD_ENCRYPTION_KEY=<neu>` und `FIELD_ENCRYPTION_KEY_OLD=<alt>` setzen.
3. Web neu starten.
4. `docker compose exec web python manage.py encrypt_rotate`
5. Alten Schlüssel entfernen, neu starten, `audit_verify` prüfen.

### 2.7 Sicherheitscheck

```bash
docker compose exec web bandit -r apps -q
docker compose exec web pip-audit -r requirements.txt
docker compose exec web python manage.py audit_verify
```

---

## 3. Anleitung für Portal-Admins

Portal-Admins sind Mitglieder der Gruppe **Plattform-Admin** und haben
`is_staff=True`. Sie dürfen Seiten, Inhalte und Push-Kanäle verwalten.

### 3.1 Nutzer zur Gruppe hinzufügen

Auch Portal-Admins sind Staff-Konten: Sie verwalten Inhalte, nutzen aber nicht
die Dyaden-App. Für Tests einen separaten Nicht-Staff-Account verwenden.


Django-Admin → Benutzer → gewünschten Nutzer → Gruppen → „Plattform-Admin“ →
speichern. Zusätzlich `is_staff` aktivieren.

### 3.2 Statische Seiten

Admin → „Statische Seiten“. AGB, Impressum, Datenschutz, Partner und Disclaimer
sind vorbefüllt. TinyMCE lädt lokal; Bilder können als Inline-Medien mit
Alt-Text hochgeladen werden. Vor Produktivbetrieb rechtlich prüfen.

### 3.3 Landing, Menü und Seiten

Portal-Admins bearbeiten unter `/admin/pages/`:

- **Landing-Einstellungen:** Hero-Titel, Einleitung, beide CTA-Buttons sowie
  Kicker, Titel und Einleitung der Rubriken-Sektion.
- **Landing-Bereiche:** beliebig viele Text-/Inhaltsbereiche mit TinyMCE,
  Reihenfolge und Sichtbarkeit; optional mit Link. Die Story-Bühne und die
  Rubriken-Sektion werden zusätzlich aus der zentralen Registry gerendert.
- **Rubrik-Texte:** Titel, Claim und Kurzbeschreibung der vier Rubriken.
  Reihenfolge und Funktionszuordnung bleiben im Code, damit das 4×4-Raster
  erhalten bleibt; leere Felder fallen auf die Standardtexte zurück.
- **Menüeinträge:** eigene Links für Kopfmenü oder Fußzeile, Reihenfolge,
  Sichtbarkeit und „nur angemeldet“.
- **Statische Seiten:** AGB, Impressum, Datenschutz, Partner, Disclaimer und
  weitere Seiten mit TinyMCE und Bild-Upload.

Die Kopfzeile zeigt zusätzlich automatisch die für die Rolle freigegebenen
Rubriken und Module (Desktop-Mega-Menü, Tablet-Leiste, mobile Tab-Leiste mit
Rubriken-Sheet); die Fußzeile wird aus den Menüeinträgen gespeichert. URLs
können relativ (`/seite/agb/`) oder absolut sein. Die Landing-Seite ist mobil
als einspaltige Kartenansicht umgesetzt.

### 3.4 Systemkonfiguration

- Domain: Django Sites (`SITE_ID=1`) auf die echte Domain setzen.
- E-Mail: SMTP in `.env`; in Dev Mailhog `https://mail.club-zweisam.localhost` (oder `http://localhost:8025`).
- `PORTAL_BASE_URL` setzen, damit Push-Links auf die richtige Domain zeigen.
- TLS: in Produktion ACME/Domain; in Dev Caddy-intern (siehe README).

### 3.5 Content-Studio (KI-Vorschläge)

Das Content-Studio unter `/management/content-studio/` ist nur für Superuser und
Mitglieder der Gruppe **Plattform-Admin** erreichbar.

1. In `.env` `CONTENT_STUDIO_ENABLED=1`, `AI_PROVIDER=openai_compatible`,
   `AI_BASE_URL`, `AI_API_KEY` und `AI_MODEL` setzen.
2. Im Studio Content-Typ, Anzahl und optional Kategorie/Deck/Modus wählen und
   „Vorschläge erzeugen“.
3. Jeden Vorschlag öffnen, Felder prüfen/bearbeiten und „Freigeben“ oder mit
   Begründung „Ablehnen“. Erst die Freigabe schreibt in den Katalog.
4. Stufe-3-Inhalte (Spielraum/Belohnungen) nur mit der Checkbox
   „Stufe 3 ausdrücklich erlauben“ freigeben.
5. Freigegebene Inhalte lassen sich im Detail deaktivieren; sie bleiben im Audit
   nachvollziehbar.

Es werden keine Clubraum-, Paar- oder Nutzerdaten an den Provider gesendet.
Dedupe, Schema-Validierung und Audit laufen vor jeder Publikation. Für größere
Läufe gibt es `python manage.py content_generate --type ... --count ...`.
Kuratierte Pakete lassen sich mit
`python manage.py content_import --approve --actor-username <admin>` importieren;
das Standardpaket liegt unter `apps/content_studio/data/content_pack_v1.json`.

### 3.6 Push-Kanäle anlegen

Admin → „Benachrichtigungskanäle“ → „Hinzufügen“:

- Clubraum wählen
- Provider wählen
- Label vergeben (z. B. „Paar-Telegram“)
- Konfiguration als JSON eintragen
- aktivieren und speichern

Dabei wird zwischen zwei Kanalmodi unterschieden:

- **Persönlicher Kanal (Standard):** Jedes Clubraum-Mitglied sieht den Kanal im
  Profil unter `/konto/` → „Portal-Push-Kanäle“ und aktiviert ihn selbst.
  Ohne Abonnement wird nichts gesendet. Kanäle können im Assistenten über
  **Löschen** entfernt werden; damit werden auch alle Abonnements gelöscht.
- **Gemeinsame Clubraum-Gruppe:** Der Plattform-Admin legt den Telegram-Bot-Kanal
  mit Token an. Die Hauptmitglieder konfigurieren in den Clubraum-Einstellungen
  Gruppen-Chat-ID, Aktivierung, Ereigniskategorien und Test. Es gibt ein
  gemeinsames Ziel und keinen per-user-Abo-Zwang; der Stream wird einmal pro
  Ereignis bedient. Details in Abschnitt 7.8.

Zusätzlich können Nutzer in ihrem eigenen Profil unter `/konto/` **persönliche
Telegram- oder WhatsApp-Kanäle** anlegen, ohne auf einen Portal-Admin zu warten.
Diese persönlichen Kanäle sind für private/user-spezifische Inhalte gedacht.
Weitere Anbieter (Signal, Element, Gotify) bleiben wegen der externen
Server-URLs und der zentralen Konfiguration beim Portal-Admin.

Inhalte der gemeinsamen Push-Nachrichten sind immer gleich und inhaltslos:

```text
Club Zweisam: Neues Ereignis im Portal. https://<portal>/lounge/
```

Kein Ereignistyp, kein Name, kein Wunschtext, keine Antwort, kein Match.
Persönliche/user-abhängige URLs dürfen niemals in den Gruppenstream gelangen.

Test:

```bash
docker compose exec web python manage.py push_test --channel <ID>
```

### 3.7 Kanalkonfigurationen (JSON)

**Telegram**

```json
{"bot_token": "123456:ABC...", "default_target": "-1001234567890"}
```

Für einen gemeinsamen Gruppenkanal zusätzlich `delivery_mode: "group"` setzen;
der Owner setzt die Gruppen-ID in den Clubraum-Einstellungen. Der Bot-Token
bleibt ausschließlich beim Plattform-Admin und wird dort verschlüsselt
gespeichert.

**Gotify**

```json
{"server_url": "https://gotify.example.org", "app_token": "A.xxxxx"}
```

**Signal (signal-cli REST API)**

```json
{"api_url": "http://signal-cli:8080", "sender_number": "+4915112345678", "default_target": "+4915198765432"}
```

**Element/Matrix (unverschlüsselter Hinweisraum)**

```json
{"homeserver_url": "https://matrix.example.org", "access_token": "syt_...", "default_target": "!raumId:example.org"}
```

**WhatsApp Cloud API**

```json
{"access_token": "EAAG...", "phone_number_id": "1234567890", "template_name": "club_zweisam_ping", "template_language": "de", "default_target": "+4915112345678", "api_version": "v22.0"}
```

`default_target` ist optional; Nutzer können in der Lounge ein eigenes Ziel
hinterlegen. `insecure_tls: true` ist nur für selbst gehostete Testsysteme mit
selbstsigniertem Zertifikat gedacht. Secrets liegen verschlüsselt in der
Datenbank. Die Konfiguration ist nur für Plattform-Admins sichtbar.

---

## 4. Anleitung für die Dyade

### 4.1 Was ist eine Dyade?

Eine **Dyade** ist hier die Beziehungseinheit aus genau **zwei
Hauptmitgliedern** in einem Clubraum. Sie ist der kleinste gemeinsame Kontext:
ein Safeword, ein Logbuch, ein Punkte-Ledger, gemeinsame Sichtbarkeiten. Weitere
Personen können als Moderator, Berater, Mediator oder Gast eingeladen werden,
bilden aber keine zweite Dyade.

### 4.2 Clubraum einrichten

1. Eine Person registriert sich und bestätigt die E-Mail.
2. Clubraum gründen: Name, Safeword, Hausregeln.
3. Zweite Person als **Hauptmitglied** einladen.
4. Einladung annehmen; beide sind Hauptmitglieder.
5. Rollen für weitere Personen nur bewusst und einzeln vergeben.

Das Safeword ist für Hauptmitglieder im Clubraum und in den Einstellungen
sichtbar (ohne Maskierung) und kann dort geändert werden. Es bleibt
verschlüsselt gespeichert und erscheint nicht in Benachrichtigungen.

Das Profilbild lässt sich im Profil horizontal und vertikal ausrichten sowie
zoomen. Änderungen an den Reglern werden nach 8 ms automatisch gespeichert und
sofort in der Vorschau angewendet. Der sichtbare Kreis in Kopfzeile, Profil,
Chat und Lounge übernimmt diese Werte. Bei sehr alten, bereits quadratisch zugeschnittenen Bildern muss
das Bild für einen neuen Ausschnitt erneut hochgeladen werden.

### 4.3 Einladung annehmen und erneut senden

Die Einladung ist an die E-Mail-Adresse gebunden. Wer die Einladung annimmt,
muss mit genau dieser Adresse registriert und per Mail bestätigt sein.

1. Einladungslink öffnen.
2. Noch nicht angemeldet? „Anmelden“ oder „Konto anlegen“ wählen.
3. Mit der eingeladenen Adresse registrieren und Aktivierungslink bestätigen.
4. Einladungslink erneut öffnen und „Einladung annehmen“ klicken.

Der Link funktioniert nicht mit einem Admin-/Staff-Konto; dafür ist ein
separates Nicht-Staff-Konto nötig. Ist eine Einladung offen, kann das
Hauptmitglied sie in der Clubraum-Ansicht über **„Erneut senden“** neu
verschicken. Dabei werden ein neuer Token und eine neue Frist erzeugt; der alte
Link wird ungültig. Ein bereits registrierter, aber unbekannter Account kann
kein Passwort zurücksetzen – zuerst registrieren, nicht Passwort-Reset nutzen.

### 4.4 Was ihr gemeinsam tun könnt

- **Lounge:** täglicher Check-in (Stimmung, Energie, Nähe), 3-Tage-Barometer.
- **Séparée:** Karten beantworten; Antworten bleiben verborgen, bis beide
  freigeben. Grenzen erscheinen nur als „Grenze respektiert“. Beendete Runden
  zeigen keine Fragen/Antworten mehr; freigegebene Inhalte stehen unter
  Gemeinsamkeiten. Deals verfallen nach 48 Stunden und werden beim nächsten
  Öffnen bzw. durch `roulette_purge` geschlossen.
- **Wünsche:** Wünsche stellen, annehmen, Alternative vorschlagen,
  verschieben, ablehnen, Grenze setzen. Keine Ketten-Wünsche.
- **Spielraum:** Challenges in 8 Kategorien, Timer, Abbruch, Tages-Deckel.
  Stufe 3 nur mit beidseitigem Opt-in; Termine erzeugen Kalendereinträge.
- **Deep Talk:** Gespräch mit Agenda; planen oder spontan starten, Themen
  anhand der Leitfragen bzw. Versöhnungskarten durchgehen und die Runde
  schließen. Partner und optionale Begleitung werden benachrichtigt; beide
  öffnen dieselbe Session, Status „wartet/verbunden“; Time-out jederzeit.
- **Krisenmodus:** eigener Hilfebereich, keine Punkte, keine Challenges.
- **Punkte:** Anerkennung, Belohnungen, beidseitige Rückbuchung.
- **Logbuch:** Ereignisse ohne Geheiminhalte; Einträge können entfernt werden.
- **Gemeinsamkeiten:** freigegebene Matches mit beiden Antworten.
- **Zeitkapseln:** verschlüsselte Nachrichten, die bis zu einem Datum warten.
- **Gleichklang:** tägliche Zwei-Tap-Frage mit Reveal.
- **Präsenzpuls:** Ist der andere Haupt-User gerade in einem Beziehungsmodul
  aktiv, erscheint oben ein zart gold/orange glühendes ClubZweisam-Zeichen mit Namen.
  Es zeigt kein Modul und keine Inhalte; nach drei Minuten ohne Aktivität
  verschwindet es, beim Abmelden sofort. Im Safe Mode bleibt es aus.

### 4.5 Regeln, die das System trägt

- Safeword gilt; niemand muss eine Begründung für einen Abbruch geben.
- Grenzen und Geheimantworten werden nicht offengelegt.
- Punkte sind Anerkennung, keine Währung und kein Druckmittel.
- Krisenmodus ist kein Spiel und erzeugt keine Punkte.
- Einladungen laufen ab; Widerruf wirkt sofort.

---

## 5. Anleitung für einzelne Haupt-User

Als Hauptmitglied kannst du das Portal nutzen, um deine Beziehung bewusster zu
gestalten – ohne Leistungsdruck.

### 5.1 Täglich

- Lounge öffnen und Check-in machen (Stimmung, Energie, Nähe).
- 3-Tage-Barometer ansehen, ohne es als Note zu behandeln.
- Optional Wochenrückblick aktivieren; er zeigt nur deine eigenen Werte.

### 5.2 Wünsche und Gespräche

- Im Bereich Wünsche einen Wunsch stellen und konkret, offen oder als Fantasie
  formulieren.
- Bei Ablehnung oder Grenze: kein Punktabzug, kein Nachfragen.
- Deep Talk für ein Gespräch mit Leitfragen; plant einen Termin oder startet
  spontan, ladet bei Bedarf eine Begleitung ein und nutzt bei Überforderung den
  Time-out. Der Partner sieht die Einladung als Benachrichtigung und öffnet
  dieselbe Session.
- Bei akuter Belastung den Krisenmodus öffnen und professionelle Hilfe nutzen.

### 5.3 Spiele und Nähe

- Séparée: eigene Antworten abgeben; erst nach beidseitiger Freigabe seht ihr
  beide Antworten.
- Spielraum: Challenge mit klarer Dauer wählen; jederzeit abbrechen.
- Punkte: Anerkennung sammeln und Belohnungen gemeinsam einlösen.

### 5.4 Privatsphäre

- **Privacy Shield:** Esc zweimal oder Footer-Button öffnet sofort einen
  Notizen-Decoy. PIN lokal im Browser setzen (Lounge → Privacy Shield).
  Der Server wird erst verzögert informiert; im Aktivierungsmoment gibt es
  keine Netzwerkanfrage.
- **Safe Mode:** puffert Benachrichtigungen; beim Deaktivieren werden sie ohne
  Inhalt zugestellt.
- **Profil:** `/konto/` zeigt Konto, Clubraum/Rolle, Passwortwechsel, Export,
  Löschung und die eigenen Push-Kanäle.
- **Eigene Push-Kanäle:** Im Profil können Telegram- oder WhatsApp-Kanäle
  selbst angelegt, getestet, bearbeitet und gelöscht werden (max. fünf).
- **Konto & Daten:** Export und Löschung in der Lounge bzw. im Profil.
- **Push:** nur inhaltslose Links; selbst aktivieren/deaktivieren.

### 5.5 Beziehung verbessern – konkret

- Ein Check-in pro Tag, kein Bewertungsgespräch.
- Ein Wunsch pro Woche, bewusst formuliert.
- Nach einem Konflikt: Repair-Karten statt Rechtfertigung.
- Challenges als Angebot, nicht als Pflicht.
- Anerkennung aussprechen, statt Punkte zu optimieren.

---

## 6. Weitere Benutzer: Rollen und Sinn

| Rolle | Sinn | Sichtbarkeit |
|---|---|---|
| Hauptmitglied | Trägt die Dyade, volle Module | Alle Module, Safeword, Punkte |
| Moderator | Unterstützt Struktur/Logbuch | Lounge, Logbuch; keine Geheiminhalte |
| Berater | Begleitet Gespräche | Lounge, Deep Talk nur bei expliziter Einladung; keine übrigen Geheiminhalte |
| Mediator | Unterstützt Reparatur | Lounge, Deep Talk nur bei expliziter Einladung |
| Gast/Beobachter | Lesender Zugang | Lounge; kein Check-in, kein Schreiben |

Weitere Benutzer:

- dürfen keine Geheimantworten, Grenzen oder privaten Wünsche sehen.
- können jederzeit entfernt werden; Entfernung wirkt sofort.
- Hauptmitglieder können nicht gegenseitig entfernt werden.
- Gäste haben ein isoliertes Punkte-Ledger ohne Wettbewerb.
- Rollen sind kein Ersatz für professionelle Hilfe.

---

## 7. Hand-on: Push-Kanäle autorisieren und einrichten

### 7.0 Assistent im Backend

Portal-Admins (Gruppe „Plattform-Admin“, `is_staff=True`) öffnen:

```text
https://<domain>/management/messenger/
```

Dort gibt es pro Messenger ein Formular mit den nötigen Feldern; JSON-Kenntnisse
sind nicht erforderlich. Nach dem Speichern kann direkt eine inhaltslose
Testnachricht gesendet werden. Die Rohkonfiguration bleibt optional im
Django-Admin unter „Benachrichtigungskanäle“ editierbar.

**Was geht allein aus dem Backend?**

| Messenger | Backend-Assistent | Extern noch nötig |
|---|---|---|
| Telegram | Ja: Token + Chat-ID; Gruppenmodus für Clubräume | Bot bei @BotFather, Gruppe, Bot einladen |
| Gotify | Ja: URL + App-Token | Gotify-Server selbst betreiben |
| Signal | Ja: API-URL + Nummer | signal-cli-REST betreiben, Nummer registrieren/verknüpfen |
| Element | Ja: Homeserver + Token + Raum | Matrix-Konto, Raum, Token |
| WhatsApp | Ja: Phone-ID + Token + Vorlage | Meta-Business-App, Nummer, Token, Vorlagenfreigabe |
| Persönliche Kanäle | Ja, im Profil `/konto/` für Telegram/WhatsApp | Nur eigene Zugangsdaten |

**WhatsApp-Web-QR ist kein unterstützter Weg.** Die offizielle WhatsApp Cloud
API ist eine Business-Schnittstelle; sie kennt kein Koppeln wie
`web.whatsapp.com`. Inoffizielle Bibliotheken, die ein persönliches
WhatsApp-Web-Gerät per QR simulieren, verstoßen gegen die WhatsApp-Bedingungen
und riskieren eine Sperre. Club Zweisam implementiert das bewusst nicht.
Für persönliche WhatsApp-Nutzung bleibt nur der offizielle Cloud-API-Weg; wer
das nicht möchte, nutzt In-App-Benachrichtigungen, Telegram oder Gotify.

### 7.1 Gemeinsamer Ablauf

1. Portal-Admin öffnet `/management/messenger/`.
2. Messenger, Clubraum, **Kanalmodus** und Bezeichnung wählen.
3. Bei persönlichem Kanal Standardziel eintragen (Telefonnummer, Chat-ID oder
   Raum-ID) oder leer lassen, wenn jeder Nutzer sein eigenes Ziel im Profil
   setzt. Bei Gruppenmodus (`group`, nur Telegram) bleibt das Ziel zunächst
   leer; der Owner setzt die Gruppen-Chat-ID.
4. Zugangsdaten eintragen, „Kanal aktiv“ setzen.
5. Optional „Nach dem Speichern Testnachricht senden“ aktivieren.
6. Speichern; bei Fehlern Logs prüfen.
7. Bei persönlichem Kanal öffnet der Nutzer Profil → Portal-Push-Kanäle,
   aktiviert den Kanal und trägt ggf. sein Ziel ein.
8. Bei Gruppenmodus konfiguriert der Owner die Gruppe in den
   Clubraum-Einstellungen (siehe 7.8).
9. Test mit `push_test` oder einem echten Ereignis (z. B. Check-in).
10. Bei Safe Mode: persönliche Zustellungen werden gepuffert, bis deaktiviert;
    der gemeinsame Gruppenstream bleibt unabhängig davon ein Ereignisstream.

### 7.2 WhatsApp Cloud API – Schritt für Schritt

1. Meta-Business-Konto und Entwickler-App anlegen.
2. WhatsApp-Produkt hinzufügen; Test- oder Produktionsnummer verbinden.
3. `phone_number_id` notieren (nicht die Telefonnummer selbst).
4. System-User mit `whatsapp_business_messaging` anlegen und ein dauerhaftes
   Access Token erzeugen.
5. Empfänger als Testnummer hinzufügen (bei Testnummern nötig).
6. Nachrichtenvorlage (Template) mit einem Textparameter anlegen, z. B. Body
   „Neues Ereignis im Club Zweisam: {{1}}“, Sprache `de`, Kategorie Utility.
   Vorlage freigeben lassen.
7. In Club Zweisam: `/management/messenger/` → WhatsApp → Clubraum, Bezeichnung,
   Phone Number ID, Access Token, Template-Name, Sprache und Graph-API-Version
   eintragen.
8. Standardziel als internationale Nummer (`+49...`) eintragen oder Nutzer
   ihr Ziel selbst im Profil unter „Portal-Push-Kanäle“ setzen lassen.
9. „Kanal aktiv“ setzen, speichern, Testnachricht senden.
10. Nutzer abonnieren den Kanal im Profil unter „Portal-Push-Kanäle“.
11. Ohne Template sendet das System eine Textnachricht; diese ist nur innerhalb
    des 24-Stunden-Kundenfensters zuverlässig. Das Template ist der stabile Weg.
12. Datenschutz: Meta sieht Metadaten und den generischen Text; niemals
    Clubraum-Inhalte in die Vorlage schreiben. Ein QR-Login wie bei
    `web.whatsapp.com` ist offiziell nicht verfügbar und wird nicht unterstützt.

### 7.3 Telegram Bot

1. Bei `@BotFather` einen Bot anlegen und den Token kopieren. Der Bot ist ein
   Telegram-Spezialkonto („Pseudo-Person“), keine Gruppe. Ein Privatchat mit dem
   Bot ist nur für den jeweiligen Nutzer sichtbar.
2. Für die Dyade eine **Telegram-Gruppe** manuell anlegen (Bots können keine
   Gruppen erstellen). Die Hauptmitglieder und den Bot als Mitglieder hinzufügen.
3. Der Bot muss nicht Admin sein, um in die Gruppe zu schreiben. Die Meldung
   „Kein Zugriff auf Nachrichten“ bedeutet Privacy-Mode: Der Bot liest keine
   normalen Gruppennachrichten, kann aber weiterhin senden. Für den
   Benachrichtigungsversand ist keine Änderung nötig. Nur für spätere eingehende
   Verarbeitung wäre `/setprivacy` → `Disable` und ein erneutes Hinzufügen nötig;
   das Portal verarbeitet derzeit keine eingehenden Telegram-Nachrichten.
4. Gruppen-Chat-ID ermitteln:
   - Owner: In den Clubraum-Einstellungen unter „Gemeinsame Telegram-Gruppe“
     wird ein **Setup-Code** angezeigt. Bot in die Gruppe einladen und dort
     `/start <Setup-Code>` senden. Danach **Chat-ID ermitteln** klicken; es
     erscheint ausschließlich die Gruppe mit diesem Code, niemals die Gruppen
     anderer Dyaden. Gruppe übernehmen.
   - Alternativ kann der Owner die negative Gruppen-ID manuell eintragen.
   - Plattform-Admin: `/management/messenger/` → Telegram → Token → **Chat-ID
     ermitteln** (Systemeinrichtung; Gruppenziele werden vom Owner gesetzt).
   Gruppen-IDs sind negativ, z. B. `-1001234567890`.
5. Der Plattform-Admin legt den Kanal mit **Kanalmodus „Gemeinsame
   Clubraum-Gruppe“** und Bot-Token an; der Owner setzt die Gruppen-ID,
   aktiviert die Gruppe, wählt Kategorien und sendet eine Testnachricht.
6. Telegram-Bots sind nicht Ende-zu-Ende-verschlüsselt; nur generische Links,
   keine Clubraum-Inhalte und keine user-spezifischen URLs.

### 7.4 Signal

1. `signal-cli-rest-api` selbst betreiben und eine Nummer registrieren oder
   ein bestehendes Gerät verknüpfen (das Koppeln passiert in signal-cli, nicht
   im Club-Zweisam-Backend).
2. API-URL und Absendernummer notieren.
3. Empfängernummer als Ziel eintragen.
4. `/management/messenger/` → Signal → API-URL, Absendernummer und optional
   Authorization-Header eintragen.
5. Speichern und Testnachricht senden.
6. Signal hat keine offizielle Bot-API; der Betrieb ist selbst zu verantworten.
7. Nur generische Pings senden; keine Clubraum-Inhalte.

### 7.5 Element/Matrix

1. Dedizierten, **unverschlüsselten** Hinweisraum anlegen.
2. Matrix-Bot/Service-User mit Zugriffstoken erzeugen.
3. Raum-ID (beginnt mit `!`) kopieren.
4. `/management/messenger/` → Element → Homeserver-URL, Access Token und
   Raum-ID eintragen.
5. Speichern, Testnachricht senden; Nutzer in den Raum einladen und abonnieren.
6. Verschlüsselte Räume werden vom einfachen HTTP-Adapter nicht unterstützt;
   dafür wäre ein Matrix-Client mit E2EE nötig. Der Raum darf keine Geheiminhalte
   enthalten, nur den Portal-Link.

### 7.6 Gotify

1. Gotify selbst hosten (Docker).
2. Anwendung anlegen und App-Token kopieren.
3. `/management/messenger/` → Gotify → Server-URL und App-Token eintragen.
4. Speichern, Testnachricht senden; Nutzer abonnieren; kein Ziel nötig.
5. Selbst gehostet, aber Push läuft über den Gotify-Server; nur generische Pings.

### 7.7 Ziel pro Nutzer

`default_target` im persönlichen Kanal gilt für alle Abonnenten. Ein Nutzer kann
im Profil unter „Portal-Push-Kanäle“ ein eigenes Ziel eintragen
(Telefonnummer, Chat-ID, Raum-ID). Dieses Ziel wird verschlüsselt gespeichert
und ist im DSGVO-Export enthalten. Ein gemeinsamer Gruppenkanal hat dagegen ein
Clubraum-Ziel und wird nicht pro Nutzer abonniert.

### 7.8 Gemeinsame Telegram-Gruppe für die Dyade

Die gemeinsame Gruppe ist der bevorzugte Stream, wenn die Hauptmitglieder denselben
Informationsstand teilen wollen. Sie wird ausschließlich für **generische**
Portal-Links genutzt.

**Einrichtung**

1. Telegram-Gruppe anlegen; **die Hauptmitglieder und den Bot** hinzufügen.
2. Plattform-Admin legt unter `/management/messenger/` einen Telegram-Kanal mit
   dem Bot-Token an (Kanalmodus „Gemeinsame Clubraum-Gruppe“). Das Standardziel
   bleibt leer; die Gruppen-ID setzt der Owner. Existiert für den Clubraum bereits
   ein Telegram-Bot-Kanal, kann der Owner ihn in den Clubraum-Einstellungen in den
   Gruppenmodus übernehmen.
3. Owner öffnet **Clubraum-Einstellungen → Gemeinsame Telegram-Gruppe**.
4. Den angezeigten **Setup-Code** in der Gruppe senden: `/start <Setup-Code>`.
   Danach **Chat-ID ermitteln** klicken und die gefundene Gruppe übernehmen. Die
   Suche ist auf Gruppen mit genau diesem clubraum-eigenen Code begrenzt und
   zeigt keine Gruppen anderer Dyaden. Alternativ die negative Gruppen-ID
   manuell eintragen.
5. Gruppe aktivieren, Ereigniskategorien (Alltag, Nähe, Erinnerungen,
   Sicherheit) wählen und **Gruppe speichern**.
6. **Testnachricht senden** klicken. Beide Mitglieder должны die Nachricht in
   der Gruppe sehen. Der Setup-Code wird nach erfolgreicher Verbindung erneuert,
   damit ein alter QR-Code nicht weiterverwendet werden kann.

**Routingregeln**

- **Gruppe aktiv + Kategorie aktiv:** genau eine generische Nachricht in die
  Gruppe. Keine zusätzlichen persönlichen Telegram-Nachrichten. Der Auslöser
  einer Aktion sieht die Meldung ebenfalls in der Gruppe.
- **Keine Gruppe konfiguriert, Gruppe deaktiviert oder Kategorie abgewählt:**
  generische Nachrichten gehen an die persönlichen Telegram-Ziele der aktiven
  Mitglieder. Dann entsteht bewusst eine Nachricht pro Nutzer, damit jedes
  Mitglied seine eigene Benachrichtigung erhält.
- **E-Mail-Fallback:** Jedes aktive Clubraum-Mitglied kann im Profil unter
  **Benachrichtigungen** den Schalter „Gemeinsame Benachrichtigungen zusätzlich
  per E-Mail erhalten“ setzen. Dann kommt die Nachricht über den Telegram-Weg
  (Gruppe oder persönliches Konto) **und** per E-Mail. Ohne Telegram-Weg kommt
  die E-Mail allein. Der Schalter ist unabhängig von der E-Mail-Matrix.
  Auslöser erhalten keine zusätzliche Fallback-E-Mail.
- **Inhalt:** Gruppen-, persönliche Telegram- und Fallback-E-Mail-Nachrichten
  enthalten nur den statischen Portal-Link. Persönliche/user-spezifische URLs
  bleiben dem persönlichen Pfad vorbehalten.
- **Safe Mode:** Fallback-E-Mails werden gepuffert; der gemeinsame Gruppenstream
  bleibt ein gemeinsamer Ereignisstream.
- **Kein eingehender Chat:** Nachrichten, die du dem Bot privat schreibst, werden
  nicht an die Gruppe oder an das andere Hauptmitglied weitergeleitet. Die Gruppe ist der gemeinsame
  Empfangskanal; für direkte Kommunikation den Gruppenchat selbst nutzen.
- **Rollen trennen:** Plattform-Admins verwalten ausschließlich die Plattform
  (Verwaltung, Inhalte, Messenger-Bot, Warteliste, Django-Admin). Sie sind keine
  Clubraum-Mitglieder und haben keinen Zugriff auf Profil, Lounge, Clubraum-
  Einstellungen oder App-Suche. Für Tests ist ein separater Nicht-Staff-Account
  zu verwenden. Die Gruppe selbst konfigurieren die Owner des Clubraums.

---

## 8. Troubleshooting

- **Keine Aktivierungs-Mail:** Mailhog unter `https://mail.club-zweisam.localhost`
  prüfen; Empfänger im Feld „To“; Spam; Adresse korrekt. Bei mehreren Nutzern
  zeigt Mailhog jede Mail mit der konkreten Empfängeradresse; Aktivierungslinks
  sind pro `EmailAddress` eindeutig.
- **Login verweigert:** E-Mail noch nicht bestätigt; Link erneut anfordern.
- **Kein Push:** Kanal aktiv? Abonnement aktiv? Ziel vorhanden? `push_test`
  ausführen; Logs auf „Push-Zustellung fehlgeschlagen“ prüfen.
- **Kein Gruppen-Push:** Kanalmodus `group`? Gruppe aktiv? Gültige negative
  Gruppen-ID? Kategorie aktiv? Bot in der Gruppe? Testnachricht senden.
- **Keine persönliche Telegram-Nachricht, obwohl ein Kanal existiert:** Ist eine
  gemeinsame Gruppe aktiv? Dann ist sie für generische Ereignisse exklusiv;
  persönliche Telegram-Konten werden nur ohne aktive Gruppenroute genutzt.
- **Kein E-Mail-Fallback:** Profil-Schalter gesetzt? Nutzer nicht Auslöser?
  Safe Mode aus? E-Mail-Adresse bestätigt? Logs prüfen. Der Fallback funktioniert
  auch ohne Telegram-Weg.
- **E-Mail trotz Gruppenmodus:** Profil-Schalter „zusätzlich per E-Mail“ ist
  absichtlich additiv; keine Doppelung mit der normalen E-Mail-Matrix prüfen.
- **Doppelte persönliche Telegram-Nachrichten:** gewollt, wenn keine Gruppe aktiv
  ist und mehrere persönliche Ziele/Abos existieren; in der Gruppe darf es nur
  eine Meldung pro Ereignis geben.
- **WhatsApp:** Vorlage genehmigt? Token gültig? Empfänger im Testmodus?
  24-Stunden-Fenster beachten.
- **Telegram „chat not found“:** Als Ziel wurde ein Gruppenname statt der
  numerischen Chat-ID verwendet. Bot in die Gruppe einladen, Nachricht senden,
  „Chat-ID ermitteln“ nutzen; Gruppen-IDs sind negativ.
- **Telegram „Kein Zugriff auf Nachrichten“:** Privacy-Mode des Bots; für
  ausgehende Portal-Nachrichten irrelevant. Eingehende Nachrichten werden vom
  Portal derzeit nicht verarbeitet.
- **Bot schreibt nicht in die Gruppe:** Bot muss Mitglied sein; Gruppen-ID
  negativ; Kanal aktiv; Testbutton prüfen. Bot-Token niemals in Chat/Logs.
- **Signal:** API erreichbar? Nummer registriert? `insecure_tls` nur bei
  selbstsigniertem Zertifikat.
- **Element:** Raum unverschlüsselt? Bot im Raum? Token gültig?
- **Safe Mode:** Push wird bewusst gepuffert; erst nach Deaktivierung.
- **Zertifikatswarnung:** Caddy-CA im System/Browser importieren
  (`scripts/setup-dev-tls.sh --all`).

---

## 9. Sicherheit und Grenzen

- Kein Bridging von Inhalten; externe Nachrichten enthalten nur den Portal-Link.
- Externe Anbieter sehen Metadaten und den generischen Text. Wer das nicht
  möchte, nutzt nur In-App-Benachrichtigungen oder selbst gehostetes Gotify.
- Ein Superadmin mit Datenbank- und Schlüsselzugriff kann technisch alles lesen.
- Der lokale Privacy-Shield-PIN ist ein Sichtschutz, keine Verschlüsselung.
- Club Zweisam ist kein Therapieersatz; bei Gefahr: Notruf 112,
  Telefonseelsorge 0800 111 0 111, Hilfetelefon 116 016.

---

## 10. SMTP und E-Mail-Versand

E-Mail wird für Aktivierung, Passwort-Reset und Systembenachrichtigungen
benötigt. In Entwicklung zeigt `EMAIL_HOST=mailhog` auf Mailhog; in Produktion
muss ein echter SMTP-Server hinterlegt werden.

### 10.1 Was du vom Provider brauchst

Kläre vor dem Eintragen:

1. SMTP-Hostname (z. B. `smtp.example.org`)
2. Port: meist `587` (STARTTLS), `465` (SSL) oder `25` (intern)
3. Verschlüsselung: STARTTLS (`EMAIL_USE_TLS=True`) oder SSL
   (`EMAIL_USE_SSL=True`) – nie beides gleichzeitig
4. SMTP-Benutzername
5. SMTP-Passwort oder App-Passwort (viele Anbieter verlangen ein App-Passwort)
6. Erlaubte Absenderadresse (`DEFAULT_FROM_EMAIL`)
7. Ob der Provider SMTP-AUTH, IP-Freigaben oder Domains (SPF/DKIM/DMARC)
   verlangt
8. Limits (Mails/Tag, Empfänger), damit Aktivierungsmails nicht blockiert werden

### 10.2 Eintrag in `.env`

```dotenv
EMAIL_HOST=smtp.example.org
EMAIL_PORT=587
EMAIL_HOST_USER=club-zweisam
EMAIL_HOST_PASSWORD=dein-app-passwort
EMAIL_USE_TLS=True
EMAIL_USE_SSL=False
EMAIL_TIMEOUT=10
DEFAULT_FROM_EMAIL=Club Zweisam <noreply@example.org>
```

Für Port 465:

```dotenv
EMAIL_PORT=465
EMAIL_USE_TLS=False
EMAIL_USE_SSL=True
```

Besondere Zeichen im Passwort: `.env` kennt kein Shell-Quoting im gleichen
Sinne; bei `#` oder Leerzeichen den Wert in einfache Anführungszeichen setzen
oder ein App-Passwort ohne Sonderzeichen verwenden. `.env` niemals committen.

### 10.3 Änderungen anwenden

Docker Compose liest `env_file` beim Erstellen des Containers. Ein einfacher
Restart reicht nicht immer:

```bash
docker compose up -d --force-recreate web
```

Danach testen:

```bash
docker compose exec web python manage.py email_test --to deine@adresse.tld
```

Die Testmail nutzt denselben SMTP-Weg wie Aktivierung und Passwort-Reset.
In Dev erscheint sie in Mailhog: <https://mail.club-zweisam.localhost> (oder <http://localhost:8025>).

### 10.4 Wenn der Versand fehlschlägt

- Host/Port/TLS-Kombination prüfen (587 = STARTTLS, 465 = SSL).
- Zugangsdaten/App-Passwort prüfen.
- Container-DNS und Firewall prüfen: `docker compose exec web getent hosts smtp.example.org`
- Provider-Logs und Web-Logs prüfen; keine Passwörter in Logs posten.
- Absenderdomain mit SPF/DKIM/DMARC einrichten, sonst landen Mails im Spam.
- Bei `DEBUG=False` die Site-Domain in Django Sites auf die echte Domain setzen.
- Bei Gmail/Outlook: App-Passwort und SMTP-AUTH aktivieren; reguläre
  Kontopasswörter funktionieren oft nicht.

---

## 11. Zeitkapseln

### 11.1 Zweck

Zeitkapseln sind verschlüsselte Nachrichten an die Partnerperson, die erst ab
einem festen Datum geöffnet werden können. Sie erzeugen Vorfreude, ohne eine
Antwort zu erzwingen. Es gibt drei Arten:

- **Brief:** längere persönliche Nachricht
- **Notiz:** kurze Erinnerung oder Gedanke
- **Frage:** eine Frage, die später beantwortet werden darf

### 11.2 Kapsel anlegen

1. Lounge oder Menü **Zeitkapseln** öffnen.
2. **Kapsel versiegeln** wählen.
3. Art, Inhalt und Öffnungsdatum eintragen.
4. Optional „Öffne, wenn …“ als persönliche Bedingung formulieren.
5. Speichern. Die Kapsel ist sofort für die Empfängerperson sichtbar, aber
   ausschließlich als versiegelt.

Der Inhalt wird feldverschlüsselt gespeichert. In der Übersicht sieht die
Empfängerperson nur Absender, Art und Datum. Der Inhalt steht erst nach dem
Öffnen im HTML.

### 11.3 Kapsel öffnen

Ab dem Öffnungsdatum erscheint die Kapsel unter **Bereit zum Öffnen**. Nur die
Empfängerperson kann sie öffnen. Nach dem Öffnen bleibt sie dauerhaft lesbar;
beide Beteiligten können sie anschließend löschen.

### 11.4 Widerrufen

Die Verfasserperson kann eine noch nicht geöffnete Kapsel widerrufen. Danach
wird sie bei der Empfängerperson nicht mehr als öffnungsbereit angezeigt.
Eine geöffnete Kapsel kann nicht widerrufen, aber von beiden Beteiligten
gelöscht werden.

### 11.5 Benachrichtigungen

Für Zeitkapseln existieren zwei sinnvolle Zustellpunkte:

1. **Versiegelt:** Die Empfängerperson erfährt, dass eine Kapsel wartet.
2. **Bereit:** Sobald das Öffnungsdatum erreicht ist, wird die Kapsel als
   bereit gemeldet. Diese Zustellung wird über den Befehl
   `python manage.py notify_capsules` erzeugt und sollte per Cron regelmäßig
   laufen (z. B. alle 5 Minuten). Beim Öffnen der Zeitkapsel-Seite wird die
   Prüfung zusätzlich lazy angestoßen.

Beide Ereignisse erscheinen in der Benachrichtigungsmatrix im Profil und können
dort pro aktivem Push-Medium ein- oder ausgeschaltet werden. Push-Texte bleiben
inhaltslos.

### 11.6 Grenzen und Datenschutz

- Keine Inhalte in Push, Feed oder Audit-Metadaten.
- Kein täglicher Erinnerungsdruck.
- Öffnen ist freiwillig; Nichtöffnen ist neutral.
- Keine Kapseln im Krisenmodus oder in Deep Talk.
- Das Löschen der Kapsel entfernt den Inhalt; Audit behält nur technische
  Metadaten.

### 11.6 Vorlagen

- „Für den nächsten Streit“
- „Für euren Jahrestag“
- „Für den Moment, in dem du zweifelst“
- „Für den ersten verregneten Sonntag“
- „Eine Frage an dein Ich in einem Jahr“

---

## 12. Gleichklang

### 12.1 Ablauf

1. Unter **Momente** die Karte **Gleichklang** öffnen.
2. Eine von zwei Optionen wählen.
3. Die eigene Wahl bleibt verborgen, bis die andere Person ebenfalls gewählt
   hat.
4. Danach erscheint das Reveal: **Gleichklang** bei derselben Wahl,
   **Überraschung** bei unterschiedlicher Wahl.

Es gibt keine Punkte, keine Rangliste und keine Push-Nachricht mit Inhalt. Die
Karte ist ein Zwei-Tap-Angebot für Tage, an denen niemand lange schreiben will.

### 12.2 Bedeutung

„Überraschung“ ist kein Fehler und keine Niederlage. Sie zeigt lediglich, dass
zwei Menschen unterschiedlich gewählt haben. Das Ergebnis kann Gesprächsanlass
sein, muss aber nicht.

---

## 13. „Heute für euch“ – der Lounge-Konduktor

Die Lounge zeigt höchstens **eine** nächste Aktion. Die Reihenfolge ist:

1. Eine Zeitkapsel ist reif zum Öffnen.
2. Die Tagesfrage ist noch unbeantwortet.
3. Der Gleichklang ist noch offen.
4. Der Check-in fehlt.
5. Ein Pitch steht in den nächsten 48 Stunden an.
6. Der Wochenrückblick ist aktiviert.
7. Eine Galerie-Erinnerung ist verfügbar.

Die Karte ist ein Vorschlag, keine Pflicht. Über **Später** wird sie für den
aktuellen Tag aus der Session ausgeblendet. Es gibt keine mehreren parallelen
Vorschläge und keine Dark Patterns.

---

## 14. Wochenrückblick und Museum

### 14.1 Opt-in

Der Wochenrückblick ist standardmäßig aus. In der Lounge unter
**Wochenrückblick** aktivieren. Die Auswertung ist persönlich; sie zeigt keine
fremden Geheiminhalte.

### 14.2 Inhalt

Die Seite `/momente/rueckblick/` fasst die letzten sieben Tage zusammen:

- Check-ins und Durchschnittswerte für Stimmung, Energie und Nähe
- Anzahl der Nachrichten (nur Zahl, kein Inhalt)
- Tagesantworten
- beidseitig freigegebene Gemeinsamkeiten
- abgeschlossene Challenges
- geöffnete Zeitkapseln
- vergangene Pitches
- aktuelle Galeriebilder als Thumbnails

Nicht enthalten sind: Grenzen, nicht freigegebene Antworten, Wunschtexte,
Deep-Talk-Notizen und Kapselinhalte.

---

## 15. Pitches, Kategorien und Countdown

### 15.1 Begriff

Ein **Pitch** ist ein geplanter gemeinsamer Anlass. Technisch ist er ein
Kalendereintrag, häufig aus einer DateNight. Es gibt kein zweites
Parallelmodell.

### 15.2 Aktivität pitchen

1. Kalender öffnen und **Aktivität pitchen** wählen.
2. Datum, Uhrzeit, Motto, Kategorie und optionale Notiz eintragen.
3. Die andere Person nimmt an oder lehnt neutral ab.
4. Bei Annahme entsteht genau ein verknüpfter Kalendereintrag.
5. Eine Absage oder ein Widerruf entfernt den verknüpften Eintrag wieder.

Kategorien: **Date, Abenteuer, Ritual, Alltag, Erholung, Gespräch, Sonstiges**.

### 15.3 Countdown

Der nächste kommende Termin erscheint im Kalender und auf der DateNight-Seite
mit Tagen, Stunden und Minuten. Der Countdown ist Information, kein Mahnmal.
Vergangene Termine werden nicht als Countdown angezeigt.

### 15.4 Kalenderfilter

Im Kalender kann nach Kategorie gefiltert werden. Der Filter verändert nur die
Anzeige, nicht die gespeicherten Einträge. Aufgaben bleiben Aufgaben und werden
nicht als Pitch gezählt.

---

## 16. Séparée-Deals

### 16.1 Prinzip

Ein Deal tauscht zwei **verschiedene** Geheimantworten aus derselben aktiven
Runde. Beide Personen müssen vorher geantwortet haben. Ein Deal ist ein
expliziter, fairer Tausch – kein heimliches Testen.

### 16.2 Voraussetzungen

- aktive Owner im selben Clubraum
- zwei unterschiedliche Fragen derselben Runde
- beide Fragen von beiden beantwortet
- keine Grenze
- Match noch nicht freigegeben
- Antwort nicht bereits in einem offenen/offenbarten Deal gebunden
- höchstens ein offener Deal pro Runde

### 16.3 Ablauf

1. Person A öffnet in der Runde **Deal anbieten**.
2. A wählt eine eigene Antwort und eine Antwort von B – sichtbar sind nur die
   Fragetexte, niemals die Antwortwerte.
3. B sieht: „A zeigt dir die Antwort auf Frage X; du zeigst A die Antwort auf
   Frage Y.“
4. B nimmt an: A sieht Bs Antwort auf Y, B sieht As Antwort auf X.
5. B lehnt ab: Nichts wird gezeigt; die Antworten werden wieder editierbar.
6. Nach 48 Stunden ohne Antwort verfällt der Deal.

### 16.4 Sperrregeln

- Während `proposed` und nach `revealed` sind die betroffenen Antworten nicht
  editierbar.
- Nach `declined`, `expired` oder `cancelled` sind sie wieder editierbar.
- Ein Deal verändert den normalen symmetrischen Release-Status nicht.
- Das Rundenende bricht offene Deals ab.
- Grenzen werden technisch ausgeschlossen und nie bestätigt.

### 16.5 Datenschutz

Antwortwerte, Frage-IDs und Fragetexte erscheinen nicht in Push, Feed oder
Audit-Metadaten. Das Deal-Formular zeigt vor der Annahme ausschließlich
Fragetexte. Nach der Annahme sieht jede Person genau eine Antwort der anderen.

---

## 17. Rollen- und Modulmatrix

Hauptmitglieder verwalten unter **Clubraum → Einstellungen → Rollen & Module**,
welche Rolle welche Module sehen darf.

- **Owner** behält immer alle Module.
- **Gäste** bleiben unabhängig von der Freigabe read-only.
- Änderungen wirken sofort auf Navigation und Modulzugriff.
- Vorschläge in Séparée/Vorlieben folgen dem Zielmodul-Zugriff.
- Ein Entzug des Modulzugriffs entfernt die Vorschlagsmöglichkeit, aber keine
  bereits angenommenen Katalogeinträge.
- Jede Änderung wird auditierbar protokolliert.

Weitere Mitglieder ohne Modulzugriff können keine Modulinhalte sehen; sie
erhalten auch keinen Zugriff auf Zeitkapseln oder Deals.

---

## 18. Benachrichtigungen und Profile

### 18.1 Profilmatrix

Unter `/konto/` zeigt die Benachrichtigungsmatrix Ereignisse als Zeilen und
**nur die bereits eingerichteten Push-Medien** als Spalten. Mindestens In-App
und E-Mail sind verfügbar; weitere Kanäle erscheinen, sobald sie aktiviert
wurden.

- In-App: Ereignis erscheint im Portal.
- E-Mail: standardmäßig aus; nur bei expliziter Auswahl.
- Telegram/WhatsApp/Signal/Element/Gotify: nur bei aktivem Kanal/Abonnement.
- **Gemeinsame Telegram-Gruppe:** wird in den Clubraum-Einstellungen verwaltet,
  nicht in der per-user-Matrix. Sie erhält generische Ereignisse einmal.
- **E-Mail-Fallback:** Profil-Schalter „Gemeinsame Benachrichtigungen zusätzlich
  per E-Mail erhalten“; unabhängig von der E-Mail-Matrix; gilt für alle aktiven
  Clubraum-Mitglieder und ist zusätzlich zu Gruppe oder persönlichem Telegram.
  Auslöser erhalten keine Fallback-E-Mail.
- Externe Pushes enthalten nur einen Link, keinen Inhalt; Gruppen und
  Fallback-E-Mails niemals user-spezifische URLs.
- Safe Mode puffert persönliche Zustellungen/Fallback-E-Mails; der gemeinsame
  Gruppenstream bleibt ein Ereignisstream.

### 18.2 Zeitkapseln und Deals

Für Kapseln und Deals gibt es eigene Ereignistypen. Die Matrix zeigt sie
automatisch, sobald ein Kanal aktiv ist. Der Inhalt bleibt immer außen vor.

---

## 19. Tägliche Nutzung in Kurzform

**Morgen**

- Lounge öffnen.
- Konduktor beachten; wenn nichts passt, direkt Check-in oder Tagesfrage.

**Tagsüber**

- Gleichklang in zwei Taps beantworten.
- Bei Bedarf eine Kapsel versiegeln; sie darf warten.
- Im Kalender einen Pitch planen.

**Abend**

- Nachrichten und Kurzsignale nutzen.
- Bei einem offenen Deal bewusst annehmen oder ablehnen.
- Keine Pflicht, keine Streak, kein Verlust.

**Sonntag**

- Wochenrückblick öffnen, wenn aktiviert.
- Eine kleine Erinnerung aus dem Museum ansehen.
- Optional eine neue Kapsel oder einen Pitch für die nächste Woche anlegen.

---

## 20. Troubleshooting für Erlebnis-Funktionen

### Keine Gemeinsamkeit sichtbar

- Wurde die Runde von beiden beantwortet?
- Haben **beide** die Antworten freigegeben? Erst dann entsteht eine
  Gemeinsamkeit.
- Wurde die Runde vor der Freigabe beendet? Dann sind Antworten gelöscht.
- Die Seite zeigt einen Hinweis, wenn ein Match auf Freigabe wartet.

### Zeitkapsel nicht sichtbar

- Ist die Person Empfängerperson und aktives Hauptmitglied?
- Ist das Öffnungsdatum noch nicht erreicht? Dann bleibt sie versiegelt.
- Wurde sie widerrufen?
- Hat die Person das Modul **Zeitkapseln**? Owner haben es standardmäßig.

### Konduktor zeigt nichts

- Alle priorisierten Aktionen können erledigt oder für heute ausgeblendet sein.
- Session-Cookie/Cache prüfen; die Ausblendung gilt für den aktuellen Tag und
  die aktuelle Session.

### Gleichklang zeigt kein Reveal

- Erst nach beiden Wahlen wird aufgedeckt.
- Beide Personen müssen dieselbe Tageskarte sehen; die Auswahl ist
  deterministisch pro Datum.

### Deal nicht möglich

- Beide Antworten müssen aus derselben aktiven Runde stammen.
- Keine Grenze, keine Freigabe, kein anderer offener Deal.
- Nach Ablehnung/Ablauf sind die Antworten wieder verfügbar.

### Countdown fehlt

- Es gibt keinen kommenden Termin vom Typ **Termin**.
- Aufgaben und vergangene Termine zählen nicht.
- Datum und Zeitzone prüfen.

---

## 21. Betrieb und Abnahmecheckliste

Vor einem Produktiv-Deploy:

1. `docker compose exec web python manage.py migrate`
2. `docker compose exec web python manage.py check`
3. `docker compose exec web python manage.py audit_verify`
4. `docker compose exec web pytest -q`
5. `docker compose exec web ruff check .`
6. `docker compose exec web black --check .`
7. Caddy/Proxy-Konfiguration prüfen; öffentliche Seiten und App-Pfade trennen.
8. Backup von DB, Medien und `.env` erstellen.
9. Zeitkapsel anlegen und öffnen; Gleichklang beidseitig; Deal anbieten und
   annehmen; Pitch planen und Countdown prüfen.
10. Keine Kapsel-/Deal-Inhalte in Logbuch, Push oder Audit-Metadaten suchen.


## 22. Flüsterpost und Überraschungen

### 22.1 Flüsterpost

Flüsterpost ist ein kleiner, freiwilliger geheimer Auftrag innerhalb des
Spielraums:

1. Ein Hauptmitglied formuliert einen konkreten, respektvollen Auftrag.
2. Die andere Person sieht den Auftrag und kann annehmen oder ablehnen.
3. Nach der Annahme kann die ausführende Person ihn als erledigt markieren.
4. Der Inhalt erscheint nicht in Push, Feed oder Audit-Metadaten.

Ablehnung ist neutral und beendet den Auftrag. Es gibt keine Wiederholungsflut.

### 22.2 Systemgesteuerte Überraschungen

Unter `/kalender/ueberraschungen/` startet das System selbstständig gemeinsame
Türchen-Events – Hauptmitglieder legen keine Kalender mehr an. Ein bereits
bestehender Adventskalender aus der früheren manuellen Anlage bleibt erhalten
und wird in der laufenden Adventszeit als aktives Event fortgeführt, statt einen
zweiten Kalender daneben zu starten. Es läuft nie mehr als ein Event
gleichzeitig:

- **Wochenend-Überraschung:** Samstag und Sonntag, zwei Aufgaben zu einem
  Mikro-Thema.
- **7-Tage-Themenwoche:** Montag bis Sonntag, höchstens einmal pro Kalendermonat
  und nie im Dezember. Die Themen sind Nähe, Erinnerungen, Neugier, Grenzen und
  kleine Gesten. Die gewählte Woche wird auch dann nachgeholt, wenn Montag oder
  ein Cron-Lauf verpasst wurde; nachgeholte Tage sind sofort verfügbar.
- **Adventskalender:** automatisch vom 1. bis 24. Dezember mit 24 Aufgaben und
  Vorrang vor allen anderen Events.
- **Grace-Time:** Abgeschlossene Events bleiben nur kurz in der Historie
  sichtbar und werden danach aus der Oberfläche ausgeblendet, ohne gelöscht zu
  werden. Standard: 3 Tage nach dem Adventskalender, 1 Tag nach Wochenend- und
  Themenwochen-Events; per ENV (`SURPRISE_GRACE_DAYS_ADVENT`,
  `SURPRISE_GRACE_DAYS_WEEKEND`, `SURPRISE_GRACE_DAYS_THEME_WEEK`) einstellbar.
- **Lounge-Ankündigung:** Eine eigene, nicht ausblendbare Banner-Karte oben in
  der Lounge begleitet das ganze Event. Bei wartendem Türchen zeigt sie den
  stärksten Zustand mit „Türchen öffnen“; danach „Nächstes Türchen morgen“ bzw.
  die Laufzeit. Am Vortag eines startenden Events erscheint eine Vorschau
  („Morgen wartet eine Überraschung“), ohne Inhalt, Titel oder Thema zu
  verraten. Die Ankündigung ist unabhängig von „Heute für euch“/„Später“ und
  wird live aktualisiert.

Die Überraschungen sind standardmäßig aktiv. Beide Hauptmitglieder müssen im
Clubraum vorhanden sein; jedes Hauptmitglied kann die Überraschungen für sich
pausieren. Ein laufendes Event wird beim Pausieren beendet, neue Events starten
erst wieder, wenn niemand mehr pausiert hat. Mit „Heute nicht“ lässt sich ein
einzelnes verfügbares Türchen überspringen – ohne Folge, ohne Punktabzug und
ohne dass der Inhalt verraten wird.

Jedes Türchen ist wie eine kleine Tür gestaltet und bis zu seinem Tag
versiegelt. Beim ersten Öffnen durch ein Hauptmitglied spielt eine kurze
Öffnungsanimation (Türgriff, aufschwingendes Türblatt, Licht und Funken), danach
erscheinen Thema, Titel und Aufgabe für beide. Bei reduzierter Bewegung
(`prefers-reduced-motion`) entfällt die Animation. Benachrichtigungen bleiben
inhaltslos („Überraschung wartet“) und erscheinen nicht im Chat als
Systemnachricht. Der Inhalt ist verschlüsselt gespeichert.

Der Aufgabenpool wird redaktionell gepflegt: Jede Aufgabe stammt aus einer
Familie mit mehreren vorformulierten Varianten. Pro Clubraum wird jede konkrete
Variante höchstens einmal verwendet; noch nie genutzte Familien werden bevorzugt.
Sind die passenden Varianten aufgebraucht, startet kein Event; Plattform-Admins
sehen im Verwaltungs-Dashboard einen Hinweis und können im Content-Studio neue
Varianten erzeugen, prüfen und freigeben. Eine KI-Erzeugung zur Laufzeit findet
nicht statt. Es gibt keine Punkte, keine Streaks und keinen Zwang, alle Türchen
zu öffnen.

---

## 23. Phasenstatus

- **Phase 1:** umgesetzt (Zeitkapseln, Gleichklang, Konduktor, Museum,
  Countdown/Pitch).
- **Phase 2:** Dealmaking, Flüsterpost, systemgesteuerte Überraschungen,
  Blind-Modus und konditionale Kapseln umgesetzt; ein täglicher Digest bleibt
  optional im Backlog.
- **Phase 3:** Live-Spielabend, Saisons/Story und kuratierte UGC-Saisons sind
  konzeptionelle Skizzen und noch nicht implementiert.


## 24. Blind-Modus in Séparée

### 24.1 Consent

Beide Hauptmitglieder müssen den Blind-Modus vorab erlauben. Erst dann kann eine
Blind-Runde gestartet werden. Der Widerruf beendet eine laufende Blind-Runde
sofort und löscht Antworten, Tipps und Auflösungen.

### 24.2 Ablauf

1. Beide aktivieren im Séparée-Bereich „Blind-Modus erlauben“.
2. Eine Person startet eine Blind-Runde.
3. Beide antworten wie gewohnt.
4. Nach der eigenen Antwort erscheint der Tipp: „Was antwortet <Name>?“
5. Sobald beide geantwortet und getippt haben, zeigt die Auflösung:
   eigene Antwort, Antwort der anderen Person, eigenen Tipp und „Richtig“ oder
   „Daneben“.
6. Grenzen werden nicht aufgelöst. Bei einer Grenze erscheint nur „Grenze
   gesetzt“.
7. Nach der Auflösung sind die Antworten bis zum Rundenende gesperrt.

### 24.3 Grenzen

- Keine Gemeinsamkeiten, keine Punkte, kein Leaderboard.
- Keine Deals im Blind-Modus.
- Der Partnertipp und die Partnerantwort stehen vor der Auflösung nicht im HTML.
- Rundenende und Opt-out löschen Tipps und Auflösungen.
- Der klassische Modus bleibt unverändert.

---

## 25. Konditionale Kapseln

### 25.1 Prinzip

Eine Kapsel kann an einen Moment statt an ein Datum gebunden werden:

- **Wenn ich bereit bin** – immer manuell offen.
- **Wenn mein Check-in niedrig ist** – optional automatischer Hinweis nach einem
  eigenen Check-in unter der gewählten Schwelle.
- **Nach einem geklärten Konflikt** – optional nach einer regulär beendeten
  „Konflikt klären“-Sitzung.

Die Empfängerperson kann die Kapsel **immer selbst öffnen**. Die Bedingung ist ein
Hinweis, kein Schloss.

### 25.2 Opt-in und Datenschutz

Automatische Hinweise sind standardmäßig aus und müssen von der Empfängerperson
in der Kapselansicht aktiviert werden. Die Verfasserperson erfährt nicht, wann
oder warum geöffnet wurde. Es gibt keine Feed-/Push-Benachrichtigung für
Bedingungserfüllung oder Öffnung; Audit speichert nur die Tatsache, keine
Stimmung und keinen Konfliktgrund.

### 25.3 Öffnen

- Manuelle Bedingung: „Öffnen“ ist sofort möglich.
- Bedingung noch nicht erfüllt: „Jetzt öffnen“ als bewusster Override.
- Bedingung erfüllt: normaler „Bereit“-Zustand.
- Datumsmodus bleibt unverändert und nutzt weiterhin `capsule.ready`.

### 25.4 Anlegen

Im Formular „Öffnungsmodus“ wählen: Datum oder Bedingung. Bei „Check-in niedrig“
eine Schwelle von 1–5 angeben. Der Freitext „Öffne, wenn …“ bleibt als
menschlicher Hinweis erhalten.
