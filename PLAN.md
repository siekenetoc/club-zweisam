
---

## 📄 `PLAN.md`

```markdown
# Plan – Club Zweisam (v1.3)

## Status
- **Aktueller Meilenstein:** M10 – umgesetzt, Freigabe ausstehend
- **Letzte Aktualisierung:** 2026-11-13

## Nachtrag (2026-11-14)
- Registrierung, verpflichtende E-Mail-Aktivierung, Login per Benutzername/E-Mail
  und Passwort-Reset über `django-allauth` umgesetzt und getestet.
- Inhaltslose Push-Kanäle für WhatsApp, Telegram, Signal, Element und Gotify
  mit Opt-in, verschlüsselten Zielen/Secrets, Safe-Mode-Pufferung und Testkommando.
- Einrichtungsassistent unter `/management/messenger/` für Plattform-Admins;
  WhatsApp bleibt offiziell Cloud-API-basiert (kein WhatsApp-Web-QR).
- Ausführliche Bedienungsanleitung: `docs/manual.md`.
- CMS für Landing-Hero, Landing-Bereiche, Kopf-/Fußzeilenmenü und statische
  Seiten (TinyMCE, Reihenfolge, Sichtbarkeit); responsive Navigation und
  einheitliche Formular-/Rich-Text-Styles.
- SMTP-Konfiguration über `.env` mit `email_test`-Kommando und Anbieter-Checkliste.

## Fortschritt
- [x] M0 – Setup & Grundgerüst (2026-11-13, freigegeben)
- [x] M1 – Auth & Clubraum (2026-11-13, autonom freigegeben)
- [x] M2 – Séparée (Roulette) + Vitrine (2026-11-13, autonom freigegeben)
- [x] M3 – Concierge (Wünsche) + Playbook (Knistern) (2026-11-13, autonom freigegeben)
- [x] M4 – Lounge (Status) + Logbuch (Feed) (2026-11-13, autonom freigegeben)
- [x] M5 – Deep Talk (Gespräch/Reparatur) + Krisenmodus (2026-11-13, autonom freigegeben)
- [x] M6 – Punkte & Belohnungen (2026-11-13, autonom freigegeben)
- [x] M7 – Admin-Backend (2026-11-13, autonom freigegeben)
- [x] M8 – RTF-Seiten (2026-11-13, autonom freigegeben)
- [x] M9 – Privacy Shield (Safe Mode) (2026-11-13, autonom freigegeben)
- [x] M10 – Härtung & Abschluss (2026-11-13, autonom freigegeben)

## Vorgehen
Ein Meilenstein ist abgeschlossen, wenn alle Akzeptanzkriterien erfüllt sind,
`pytest` + `playwright` grün sind, `README.md` und `PLAN.md` aktualisiert wurden
und der Nutzer die Freigabe erteilt hat.

## Meilensteine

### M0 – Setup & Grundgerüst
**Inhalt:** Repo-Skeleton, Docker-Compose (Caddy, web, db, redis, assets, mailhog),
Django-Skeleton, Vite-Pipeline, Bind Mounts, TinyMCE lokal, Feldverschlüsselungs-Setup,
Pre-Commit, Doku-Gerüst.

**Akzeptanzkriterien:**
- `docker compose up --build` startet alle sechs Services.
- `https://localhost` liefert die Django-Startseite über Caddy (TLS via Caddy internal CA).
- Static/Media werden korrekt ausgeliefert, ohne CDN.
- Mailhog erreichbar unter `:8025` (Dev).
- Bind Mounts greifen: Template-Änderung sofort sichtbar.
- `ruff` und `black` clean, pytest leer-grün (Skeleton-Test).
- `README.md`, `PLAN.md`, `INTERVIEW.md`, `docs/*` vorhanden.

### M1 – Auth & Clubraum
**Inhalt:** Registrierung, Login, Logout, Clubraum-Gründung, Rollen (Hauptmitglied,
Moderator, Berater, Mediator, Sex-Partner/Gast, Gast/Beobachter), Einladungen per E-Mail.
**Akzeptanz:** Zwei Nutzer können Clubraum gründen, einladen, annehmen. Rollen
haben korrekte Permissions. Einladungen laufen ab. Widerruf wirkt sofort.

### M2 – Séparée (Roulette) + Vitrine
**Inhalt:** Frage-Decks A–D, Antwortformate, serverseitige Match-Erkennung, Match-Matrix
(Fantasie+Fantasie, Vielleicht-Fälle), Freigabe-Schalter, Symmetrie, Grenzschutz,
Feldverschlüsselung für `SecretAnswer`, Datenminimierung nach Match.
**Akzeptanz:** Antworten sind vor Match für niemanden lesbar (außer Verfasser).
Match zeigt beide Antworten symmetrisch. Kein Match leakt nichts. Grenze erscheint
nur als „Grenze respektiert". Nach 30 Tagen werden Nicht-Matches gelöscht.

### M3 – Concierge (Wünsche) + Playbook (Knistern)
**Inhalt:** Wunschkarten (5 Typen), Antwortoptionen, beidseitige Bestätigung,
Challenge-Bibliothek, Timer, Abbruch, Tages-Deckel.
**Akzeptanz:** Wünsche können gestellt, angenommen, alternativ beantwortet, abgelehnt
werden. Keine Ketten-Wünsche. Challenges Stufe 3 nur nach Opt-in.

### M4 – Lounge (Status) + Logbuch (Feed)
**Inhalt:** Check-in (3-Tage-Barometer + opt-in Wochenrückblick), Feed mit Ereignistypen,
Filter, inhaltslose Benachrichtigungen, Safe-Mode-Flag, Server-Queue.
**Akzeptanz:** Feed zeigt keine Geheiminhalte. Safe Mode queue't Benachrichtigungen.
Bei Deaktivierung werden sie inhaltslos zugestellt.

### M5 – Deep Talk (Gespräch/Reparatur) + Krisenmodus
**Inhalt:** Leitfragen, Time-out, Versöhnungskarten, separater Krisenmodus mit
Hilfsverweis.
**Akzeptanz:** Krisenmodus ist eigenes Sub-Modul, nicht Teil von Deep Talk. Harte
Verweise auf professionelle Hilfe. Keine Gamification im Krisenmodus.

### M6 – Punkte & Belohnungen
**Inhalt:** Ledger, Verdienen-Regeln, Deckelung (10/Tag, 3 aus Challenges),
Belohnungskatalog, Einlöse-Workflow, Rückbuchung, Gast-Ledger (isoliert 1:1).
**Akzeptanz:** Kein Punktabzug für Nein. Rückbuchung nur beidseitig. Gast-Ledger
isoliert, kein Wettbewerb.

### M7 – Admin-Backend
**Inhalt:** Dashboard (aggregiert), CRUD für Fragen/Decks/Belohnungen/Challenges,
Nutzer-/Clubraum-Verwaltung, Audit-Log (append-only, hash-chain), Break-Glass-Anträge
(nur Metadaten + geteilte Einträge, Vier-Augen, 24h, Nutzer-Benachrichtigung),
Banner „Zugriff protokolliert".
**Akzeptanz:** Admin sieht keine Klartext-Geheimantworten. Break-Glass blockiert auf
E2EE-Klassen (Geheimantworten, Grenzen, ungeteilte Fantasie-Wünsche). Jeder Zugriff
erzeugt Audit-Eintrag und Nutzer-Benachrichtigung.

### M8 – RTF-Seiten
**Inhalt:** Modell `StaticPage`, TinyMCE lokal, Media-Upload, Admin-Editor für AGB,
Impressum, Datenschutz, Partner, Disclaimer.
**Akzeptanz:** Seiten sind als Einzelseiten editierbar. Bilder-Upload funktioniert.
Nur Super-Admin/Plattform-Admin darf bearbeiten.

### M9 – Privacy Shield (Safe Mode)
**Inhalt:** Clientseitig, Decoy-Screen (Notizen/RSS), Biometrie/PIN-Rückkehr,
Server-Queue für Benachrichtigungen, keine Server-Roundtrips im Aktivierungsmoment.
**Akzeptanz:** Safe Mode in <100 ms aktiv. Keine externen Requests. Kein anderer
sieht, dass Safe Mode aktiv ist.

### M10 – Härtung & Abschluss
**Inhalt:** `bandit`, `pip-audit`, DSGVO-Export/Löschung, Lasttest, Security-Review,
Doku-Abschluss, Feldverschlüsselungs-Rotation.
**Akzeptanz:** Alle Tests grün. DSGVO-Flows geprüft. Feldverschlüsselung nachweisbar.
Doku vollständig.

## Cross-Cutting (ab M0 mitdenken)
- Feldverschlüsselung (Django-Fernet) für sensible Modelle
- Audit-Log als Basisklasse in `apps/core`
- Safe-Mode-Flag im `User`-Modell
- Permissions-Design: keine Modellrechte für Geheiminhalte an Admin-Gruppen
- Benachrichtigungen: Queue-fähig, inhaltslos
## M11 – Erlebnis / Neugier (Phase 1)
**Inhalt:** Zeitkapseln, Gleichklang, Lounge-Konduktor, Wochenrückblick/Museum,
Pitch-Kategorien und Countdown, Séparée-Dealmaking.
**Akzeptanz:**
- Zeitkapseln sind verschlüsselt, vor dem Öffnungsdatum nicht im HTML und für
  Owner zugänglich.
- Gleichklang zeigt erst nach beiden Wahlen das Reveal.
- Der Konduktor zeigt genau eine priorisierte Aktion und ist für den Tag
  ausblendbar.
- Der Wochenrückblick ist opt-in und enthält keine Geheiminhalte.
- Pitches haben Kategorien, Countdown und einen verknüpften Kalendereintrag.
- Deals tauschen genau zwei Antworten; Antworten sind während `proposed` und
  `revealed` gesperrt. Keine Inhalte in Feed/Push/Audit.

## M11.2 – Blind-Modus und konditionale Kapseln
**Status:** umgesetzt.
- Séparée-Blind-Modus mit beidseitigem Opt-in, Tipps, serverseitiger Auflösung,
  Grenzenschutz und Opt-out-Beendigung.
- Konditionale Kapseln mit Datum/Bedingung, Empfänger-Opt-in, manuellem Override,
  Check-in-/Konflikt-Hooks und ohne Verfasser-Leak.
- DSGVO, Audit, Feed-/Push-Regeln und Tests erweitert.

## M11.3 – KI-Content-Studio
**Status:** umgesetzt.
- Neue App `apps.content_studio` mit `ContentBatch`, `ContentDraft` und
  `ContentUsage`; Freigabe nur durch Superuser/`Plattform-Admin`.
- KI-Vorschläge für Séparée-Fragen, Spielraum-Challenges, Belohnungen,
  Tagesfragen, Gleichklang, Vorlieben und Deep-Talk-Leitfragen.
- OpenAI-kompatibler Provider über `.env`; `NullProvider` als sicherer Default,
  keine Clubraum-/Nutzerdaten an den Provider.
- Content-Studio unter `/management/content-studio/` mit Erzeugen, Prüfen,
  Bearbeiten, Einzel-/Bulk-Freigabe, Ablehnen und Deaktivieren.
- Dedupe, Schema-Validierung, Stufe-3-Schutz und Audit für jede Publikation.
- Clubraum-Rotation priorisiert ungesehene Inhalte; Séparée wählt pro Runde eine
  feste Teilmenge (`ROULETTE_QUESTIONS_PER_ROUND`).
- Neue Katalogmodelle/-felder: `RoundQuestion`, `DailyQuestion`,
  `DeepTalkPrompt`, `is_active` für Fragen/Challenges/Rewards; bestehende Seeds
  bleiben kompatibel.
- Kuratiertes Paket `content_pack_v1.json` mit 20 neuen Einheiten je Content-Typ
  (140 insgesamt), importierbar über `manage.py content_import`.

## M11.4 – Systemgesteuerte Überraschungs-Türchen
**Status:** umgesetzt.
- Manuelle Adventskalender durch System-Events ersetzt: Wochenend-Überraschung,
  monatliche 7-Tage-Themenwoche und Adventskalender (1.–24.12.), nie parallel.
- Kuratierter Aufgabenpool mit Familien/Varianten, Wiederholungsschutz pro
  Clubraum, Pausen durch Hauptmitglieder, Überspringen und inhaltslose Hinweise.
- Content-Studio-Typ `calendar.surprise_prompt` und Inhaltslücken-Hinweis im
  Plattform-Admin-Dashboard; nächtlicher Cron `ensure_surprise_events`.
- Verspieltes Türchen-Design mit Öffnungsanimation und `prefers-reduced-motion`.

## M11.5 – Dyadisches Profil & Onboarding „Startpunkt“
**Status:** umgesetzt.
- Neue App `apps.profiles` mit `TraitCatalogItem`, `MemberProfile`,
  `ProfileTrait` und `OnboardingProgress`; personenbezogene Freitexte und
  eigene Chip-Labels feldverschlüsselt.
- Profilseite `/profil/` (Über mich, „Ich mag“/„Ich mag nicht“, Kommunikation,
  Nähe, Alltag, letzter Check-in, Vorlieben-Vorschau) und schreibgeschützte
  Partneransicht `/profil/partner/`; Konto/Push bleiben unter `/konto/`.
- Onboarding-Assistent `/willkommen/` mit Solo- und Gemeinsam-Modus (Übergabe
  per Ab-/Anmeldung, keine gemeinsamen Zugangsdaten), resumierbaren Schritten
  und Pflicht-Minimum für belastbare Startdaten.
- Startdaten für die Lounge: Start-Check-in (`CheckIn.source=onboarding`, ohne
  Feed/Push/Kapsel-Hook), zwei bestehende Vorlieben-Antworten für das Spotlight,
  Profilmerkmale und Profilkarten; Konduktor, Lounge- und Clubraum-Banner
  führen zu offenem Startpunkt.
- Neue inhaltslose Ereignisse `profile.completed`/`profile.reminder`, GDPR-
  Export/Löschung erweitert, Navigation/Suche/Konto verlinkt, 11 Integrationstests.

## M11.6 – Grace-Time, Nachhol-Logik und Lounge-Ankündigung
**Status:** umgesetzt.
- Abgeschlossene Überraschungs-Events werden nach einer per ENV konfigurierbaren
  Grace-Time (Defaults: Advent 3 Tage, Wochenende/Themenwoche 1 Tag) aus der
  Historie ausgeblendet, ohne Datenverlust; Historie klar als „Vergangen“
  gekennzeichnet.
- Verpasste 7-Tage-Themenwochen werden innerhalb der gewählten Woche nachgeholt
  und haben dabei Vorrang vor der Wochenend-Überraschung.
- Vorausschauende Inhaltslücken-Warnung im Admin-Dashboard und Management-Command.
- Prominente, nicht ausblendbare Lounge-Ankündigung mit Zuständen „Türchen
  wartet“, „Läuft weiter“ und Vortags-Vorschau ohne Inhalts-/Themeverrat, live
  aktualisiert; Konduktor zeigt keinen doppelten Surprise-Eintrag mehr.
