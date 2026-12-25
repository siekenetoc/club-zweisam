# Datenmodell – Club Zweisam (v1.3)

## Konventionen
- Primärschlüssel: `BigAutoField` (Django-Standard).
- Zeitstempel: `created_at`, `updated_at` auf allen Modellen.
- Sensible Felder: feldverschlüsselt via `apps.core.crypto.EncryptedTextField`.
- Audit: Basisklasse `apps.core.audit.AuditedModel` für sensible Modelle.
- Soft-Delete: `deleted_at` auf `Clubroom`, `Wish`, `FeedEvent`.

## Apps und Modelle

### accounts
- `User` (AbstractUser)
  - `is_safe_mode_active: bool`
  - `relationship_active_at: datetime | null` (letzte Aktivität in einem Beziehungsmodul)
  - `notification_queue_id: UUID` (Redis-Queue-Referenz)
  - `age_verified: bool`
  - `tos_accepted_at: datetime`
- `allauth.account.EmailAddress`
  - E-Mail-Adressen mit `verified`/`primary` für Aktivierung und Passwort-Reset
  - bestehende Nutzer werden per Migration als verifiziert übernommen

### clubroom
- `Clubroom`
  - `name`, `slug`, `created_by` (FK User)
  - `safe_word: EncryptedTextField`
  - `rules: TextField` (Klartext, nicht sensibel)
- `Membership`
  - `clubroom` (FK), `user` (FK), `role` (Choice)
  - `module_permissions: JSONField` (pro Modul: bool)
  - `invited_by` (FK User), `invited_at`, `accepted_at`, `revoked_at`
- `Invitation`
  - `clubroom`, `email`, `role`, `token` (UUID, gehasht)
  - `expires_at`, `accepted_at`, `revoked_at`

### roulette
- `Deck`
  - `code` (A/B/C/D), `title`, `intensity`, `requires_opt_in`
- `Question`
  - `deck` (FK), `order`, `text`, `answer_type` (Choice)
  - `match_rule: JSONField` (Regeln pro Antwortkombination)
  - `is_active: bool` (deaktivierte Fragen werden nicht neu ausgewählt)
- `RoundQuestion`
  - `round` (FK), `question` (FK), `order`
  - fixiert die rotierende Fragenauswahl einer Runde; Altrunden ohne Einträge
    fallen auf alle Deckfragen zurück
- `Round`
  - `clubroom`, `deck`, `started_by`, `started_at`, `ended_at`
- `SecretAnswer` (AuditedModel)
  - `round`, `question`, `user`
  - `answer: EncryptedTextField`
  - `is_boundary: bool`
  - `deleted_at` (nach Match/Datenminimierung)
- `Match`
  - `round`, `question`, `user_a`, `user_b`
  - `result` (full/partial/none)
  - `boundary_a: bool`, `boundary_b: bool` (Grenze gesetzt, Inhalt nie sichtbar)
  - `released_by_a: bool`, `released_by_b: bool`
  - `released_at` – erst nach beidseitiger Freigabe sichtbar
- `DeckOptIn`
  - `clubroom`, `deck`, `user` (nur für `requires_opt_in`-Decks, z. B. Deck D)
- `Round.mode` (classic/blind)
- `BlindModeOptIn` (beidseitiges Opt-in pro Clubraum/Nutzer)
- `AnswerGuess` (verschlüsselter Tipp pro Runde/Frage/Person)
- `BlindReveal` (Ergebnis und Zeitpunkt, keine Antwortinhalte)
- `SecretDeal`
  - `round`, `proposed_by`, `offered_answer`, `requested_answer`
  - `status` (proposed/revealed/declined/expired/cancelled)
  - `expires_at` (48 h), `responded_by/at`, `revealed_at`
  - höchstens ein offener Deal pro Runde; Antworten werden während
    `proposed`/`revealed` gesperrt

### vitrine
- `Commonality`
  - `clubroom`, `source_type` (match/wish/challenge/reward)
  - `source_id`, `category`, `answer_a`, `answer_b`, `created_at`
  - nur aus **beidseitig freigegebenen** Quellen erzeugt; Antwortwerte werden
    für die Anzeige nach der Freigabe gespeichert

### capsules
- `TimeCapsule`
  - `clubroom`, `author`, `recipient`, `kind` (letter/note/question)
  - `content: EncryptedTextField`, `reason: EncryptedTextField`
  - `unlock_mode` (date/condition), `unlock_at` (nur Datum)
  - `condition_type` (manual/checkin_low/after_conflict), `condition_threshold`,
    `condition_met_at`, `open_reason`
  - `opened_at`, `revoked_at`
- `CapsuleConditionOptIn` (Empfänger-Opt-in pro Clubraum)
  - Sichtbarkeit: Empfänger sieht nur versiegelte Metadaten bis zum Datum;
    Inhalt erst nach dem Öffnen.

### moments
- `DailyQuestion`: `text`, `is_active` (Seed aus den bisherigen Tagesfragen)
- `SyncPrompt`: `text`, `option_a`, `option_b`, `is_active` (Seed, 30 Karten)
- `DailyChoice`: `clubroom`, `user`, `date`, `prompt`, `choice` (a/b),
  eindeutig pro Clubraum/Nutzer/Tag

### wishes
- `Wish` (AuditedModel)
  - `clubroom`, `created_by`, `type` (offen/konkret/fantasie/test/grenz)
  - `category`, `intensity`, `timeframe`
  - `title` (Klartext), `body: EncryptedTextField`
  - `is_private: bool`
  - `status` (draft/placed/replied/agreed/fulfilled/pending/confirmed/
              rejected/boundary/postponed/expired)
  - `responded_at`, `agreed_at`, `fulfilled_at`, `confirmed_at`
- `WishResponse`
  - `wish`, `responded_by`
  - `action` (accept/partial/alternative/postpone/reject/boundary/talk)
  - `note: EncryptedTextField`
  - eindeutig pro `wish` + `responded_by` – keine Ketten-Wünsche

### playbook
- `Challenge`
  - `category`, `title`, `duration_min`, `intensity`, `consent_stage`, `points`
  - `is_active: bool`
- `ChallengeRun`
  - `challenge`, `clubroom`, `started_by`, `started_at`, `completed_at`
  - `user_a`, `user_b` (Hauptmitglieder zum Start, kanonisch sortiert)
  - `confirmed_by_a: bool`, `confirmed_by_b: bool`
  - `aborted_at`, `aborted_by` (Abbruch durch eine Person, sofort wirksam)
- `PlaybookOptIn`
  - `clubroom`, `user` (Opt-in für Stufe 3, beidseitig erforderlich)
- `SecretMission` (Flüsterpost)
  - `clubroom`, `created_by`, `assigned_to`, `text` verschlüsselt
  - `status` (pending/accepted/declined/completed), `responded_at`, `completed_at`

### feed
- `FeedEvent`
  - `clubroom`, `event_type`, `actor` (nullable), `target_type`, `target_id`
  - `metadata: JSONField` (nur nicht-sensible Felder, sensible Schlüssel werden verworfen)
  - `deleted_at` (auf Nutzerwunsch, dann Platzhalter „Eintrag entfernt", Metadaten geleert)
- `Notification`
  - `user`, `clubroom`, `event_type` (kein Inhalt), `queued_during_safe_mode`
  - `delivered_at` (null = im Safe Mode gepuffert), `link_path`, `seen_at`
- Deep-Talk-Ereignisse: `talk.invited`, `talk.accepted`, `talk.declined`,
  `talk.cancelled`, `talk.started`, `talk.ended` (inhaltsarm)
- `NotificationChannel`
  - `clubroom`, `provider` (whatsapp/telegram/signal/element/gotify), `label`
  - `config: EncryptedTextField` (JSON mit Secrets/Zielen), `is_enabled`
- `NotificationSubscription`
  - `channel`, `user`, `destination: EncryptedTextField`, `is_enabled`
  - eindeutig pro Kanal und Nutzer
- `PersonalNotificationChannel`
  - `user`, `provider` (Telegram/WhatsApp im UI), `label`
  - `config: EncryptedTextField`, `is_enabled`; max. fünf pro Nutzer

### points
- `Ledger`
  - `clubroom`, `owner` (FK User), `balance`
  - `scope` (dyad/guest) – Gast-Ledger sind isoliert, kein Wettbewerb
- `Entry`
  - `ledger`, `delta`, `reason`, `actor`, `confirmed_by_other: bool`
  - positive Deltas werden auf 10/Tag bzw. 3/Tag aus Challenges gedeckelt
- `Reward`
  - `category` (romantisch/neckisch/erotisch/alltag/erlebnis), `title`, `cost`,
    `consent_stage`, `is_active`
- `Redemption`
  - `clubroom`, `reward`, `requested_by`, `status`, `accepted_by`, `completed_at`
  - `refund_requested_by`, `refund_requested_at`, `refund_confirmed_by`,
    `refunded_at` (Rückbuchung nur beidseitig)

### deep_talk
- `TalkSession`
  - `clubroom`, `mode` (talk/repair/crisis), je Modus höchstens eine aktive Sitzung
  - `started_by`, `started_at`, `ended_at`
  - `timeout_at`, `timeout_by` (Time-out ohne Begründung)
- `TalkInvitation`
  - `clubroom`, `proposed_by`, `mode` (talk/repair), `scheduled_for`
  - `note` verschlüsselt; `status` proposed/accepted/opened/declined/cancelled
  - `responded_by`, `responded_at`; `calendar_entry`, `session`
  - `accompanists` (M2M User, mehrere Begleitungen)
  - je Clubraum+Modus höchstens eine offene Einladung
- `TalkParticipant`
  - `session`, `user`, `role` (owner/accompanist)
  - `invited_at`, `joined_at`, `last_seen_at` (Anwesenheit für wartet/verbunden)
- `TalkPrompt`
  - `session`, `text`, `answered: bool`
  - Snapshot der beim Sitzungsstart gewählten Leitfragen
- `DeepTalkPrompt`
  - `mode` (talk/repair), `text`, `is_active`
  - globaler Katalog für die Rotation; Krisenmodus hat keine Leitfragen

### admin_panel
- `BreakGlassRequest`
  - `requested_by`, `approved_by`, `target_type`, `target_id`
  - `reason: TextField`
  - `approved_at`, `expires_at`, `used_at`
  - `users_notified: bool`
- `AuditEntry`
  - `actor`, `action`, `target_type`, `target_id`, `reason`
  - `created_at`, `prev_hash`, `hash`

### pages
- `LandingSettings` (Singleton)
  - `hero_kicker`, `hero_title`, `hero_text`, `primary_cta_*`, `secondary_cta_*`
- `LandingSection`
  - `title`, `body_html` (TinyMCE), `link_label`, `link_url`, `order`,
    `is_active`
- `NavigationItem`
  - `label`, `url`, `location` (header/footer), `order`, `is_active`,
    `requires_authentication`
- `StaticPage`
  - `slug`, `title`, `content_html`
  - `is_published`, `updated_at`, `updated_by`
- `PageMedia`
  - `page` (FK), `file` (Bild), `alt_text`, `created_at`
  - Bearbeitung nur Super-Admin oder Gruppe „Plattform-Admin"

### calendar
- `SurprisePrompt`
  - Katalog aus Aufgabenfamilien (`family_key`) mit `category`, `themes`, `title`,
    `text`, `is_active`; verwaltbar im Django-Admin und Content-Studio
    (`calendar.surprise_prompt`).
- `SurpriseEvent` / `SurpriseDoor`
  - Systemgesteuerte Events (`weekend`, `theme_week`, `advent`) mit Zeitraum,
    Thema, Status (`active`/`completed`/`cancelled`) und `is_system`.
  - Höchstens ein aktives Event pro Clubraum; Legacy-Adventskalender werden als
    Historie (`is_system=False`) übernommen. Ein laufender Legacy-Kalender der
    aktuellen Adventszeit wird als aktives Event fortgeführt und nicht durch ein
    System-Event dupliziert.
  - Türchen enthalten verschlüsselten Inhalt, Kategorie, Familien-Snapshot,
    Öffnungs-/Überspring-/Benachrichtigungszeitpunkt; Tür ab
    `start_date + day - 1`, Öffnung durch ein Hauptmitglied wird geteilt.
  - Nutzung je Clubraum via `content_studio.ContentUsage` mit
    `content_type="calendar.surprise_prompt"`; keine identische Variante zweimal.
  - Grace-Time pro Event-Typ aus Settings/ENV (`SURPRISE_GRACE_DAYS_*`, Defaults
    3/1/1); Historie filtert `completed`-Events inklusive `end_date + grace`,
    Datensätze bleiben erhalten.
  - Lounge-Ankündigung ist ein abgeleiteter Zustand (`pending`/`running`/
    `preview`) ohne eigenes Modell; `preview` nutzt den Spec des Folgetags, ohne
    Inhalt/Thema zu offenbaren.
- `SurprisePause`
  - Pausiert Überraschungen clubraumweit, sobald ein Hauptmitglied pausiert.
- `CalendarEntry.category` (date/abenteuer/ritual/alltag/erholung/gespraech/sonstiges)
  - Deep-Talk-Annahme erzeugt „Deep Talk“ mit Kategorie „Gespräch“
- `DateNight.category`, `DateNight.calendar_entry` (verknüpfter Kalendereintrag)
- `next_pitch`/`countdown_for` in `apps.calendar.services`
- `ChallengePlan` erzeugt beim Annehmen einen Kalendereintrag

### lounge
- `CheckIn`
  - `clubroom`, `user`, `date`, `mood`, `energy`, `closeness` (je 1–5)
  - `source` (`daily`/`onboarding`): Onboarding-Startwerte zählen im Barometer
    und Stimmungsverlauf, erzeugen aber keine Feed-, Push- oder Kapsel-Ereignisse
  - eindeutig pro Nutzer, Clubraum und Tag
- `WeeklyReviewOptIn`
  - `clubroom`, `user` (Opt-in für persönlichen Wochenrückblick)
- Konduktor `next_action`: reine Lese-Logik ohne eigenes Modell; Session-Flag
  blendet die Karte für den Tag aus.

### profiles
- `TraitCatalogItem`
  - `key`, `label`, `polarity` (`like`/`dislike`), `category`, `order`, `is_active`
  - kuratierter Katalog ohne Personendaten; per Migration geseedet und im Admin pflegbar
- `MemberProfile` (unique `clubroom` + `user`)
  - `communication_need`, `conflict_need`, `closeness_need`, `current_focus`,
    `daily_rhythm` (alle `EncryptedTextField`)
  - `profile_released_at` – gesetzt nach Onboarding-Abschluss; im gemeinsamen
    Modus erst sichtbar, wenn beide Owner abgeschlossen haben
- `ProfileTrait`
  - `clubroom`, `user`, `polarity`, `catalog_item` (nullable FK) oder
    `custom_label` (verschlüsselt), genau eine Quelle; Indizes/Constraints gegen Dubletten
- `OnboardingProgress` (unique `clubroom` + `user`)
  - `mode` (`solo`/`together`), `completed_steps` (JSON), `started_at`,
    `completed_at`, `last_reminder_at`
  - im Modus `together` wird der Partner-Fortschritt mit `mode`-Schritt angelegt;
    Übergabe erfolgt über Ab-/Anmeldung, keine gemeinsamen Zugangsdaten
  - Feed-/Notification-Ereignisse `profile.completed` und `profile.reminder`
    sind inhaltslos; Profilinhalte erscheinen nie in Benachrichtigungen
- Sichtbarkeit: nur aktive Owner desselben Clubraums; Gäste und weitere Rollen
  erhalten keinen Zugriff.

### content_studio
- `ContentBatch`
  - `content_type`, `module`, `status`, `requested_count`, `created_count`,
    `rejected_count`, `provider`, `model_name`, `prompt_version`, `params`,
    `error_summary`, `created_by`
- `ContentDraft`
  - `batch`, `content_type`, `module`, `payload: JSONField`, `normalized_text`,
    `dedupe_key`, `status` (pending/published/rejected/duplicate/failed)
  - `review_note`, `reviewed_by`, `reviewed_at`, `published_model`,
    `published_object_id`
  - partiell eindeutig pro Content-Typ und Dedupe-Key für offene/freigegebene Drafts
- `ContentUsage`
  - `clubroom`, `content_type`, `object_id`, `used_at`, `period_key`, `context`
  - keine Personendaten; dient der Wiederholungsvermeidung pro Clubraum

### core
- `EncryptedTextField` – Feld-Mixin
- `AuditedModel` – abstrakte Basisklasse
- `SafeModeMixin` – Flag + Queue-Logik

## Lösch- und Aufbewahrungsregeln
- `SecretAnswer`: Inhalt gelöscht beim Rundenende, spätestens nach 30 Tagen.
  `Match` bleibt mit Ergebnis und Freigabe-Flags erhalten.
- `Commonality`: speichert die freigegebenen Antwortwerte für die Anzeige;
  keine Geheiminhalte.
- `TimeCapsule`: Inhalt bleibt bis zur Öffnung/Widerruf/Löschung; Autor und
  Empfänger können nach Öffnung löschen.
- `SecretDeal`: nur technische Metadaten; Antworten bleiben in `SecretAnswer`.
- `Match(result=none)`: nach 30 Tagen gelöscht (`roulette_purge`).
- `Match`: bleibt (Ergebnis), Antworten weg.
- `Wish(rejected)`: nach 90 Tagen Inhalte gelöscht, Metadaten bleiben.
- `FeedEvent`: auf Nutzerwunsch → `deleted_at`, Anzeige „Eintrag entfernt".
- `AuditEntry`: **nie löschen** (append-only).
- DSGVO-Löschung: Konto wird anonymisiert; eigene Wunschinhalte, Antwort-Notizen,
  Check-ins, Benachrichtigungen und Ledger werden gelöscht. Audit bleibt pseudonym.

## Indizes
- `SecretAnswer (round_id, question_id, user_id)`
- `Match (round_id, question_id)`
- `Wish (clubroom_id, status)`
- `FeedEvent (clubroom_id, created_at DESC)`
- `AuditEntry (created_at DESC)`, `AuditEntry (target_type, target_id)`