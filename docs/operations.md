# Betrieb – Club Zweisam

## Voraussetzungen

- Docker + Docker Compose, Domain mit TLS (Prod), ausgehende Mailzustellung
  oder SMTP-Relay.
- `.env` aus `.env.example`; `SECRET_KEY`, `FIELD_ENCRYPTION_KEY`,
  `POSTGRES_PASSWORD`, `DOMAIN` und `ACME_EMAIL` zwingend ersetzen.
- `FIELD_ENCRYPTION_KEY` erzeugen:
  `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`

## Dev

```bash
cp .env.example .env
docker compose up --build
docker compose exec web python manage.py createsuperuser
```

- Web: https://club-zweisam.localhost (Caddy internal CA; https://localhost bleibt gültig)
- Mailhog: https://mail.club-zweisam.localhost (oder http://localhost:8025)
- Tests: `docker compose exec web pytest`
- E2E: `docker compose --profile e2e run --rm playwright`

## Dev-TLS ohne Zertifikatswarnung

`club-zweisam.localhost` und `localhost` zeigen auf die Dev-Instanz. Caddy nutzt
eine interne CA. Einmalig exportieren und vertrauen:

```bash
scripts/setup-dev-tls.sh            # exportiert caddy-root.crt, zeigt Befehle
scripts/setup-dev-tls.sh --all      # libnss3-tools + systemweit + Browser-NSS (sudo)
```

- System/curl/wget: `sudo update-ca-certificates` nach Kopie in
  `/usr/local/share/ca-certificates/`.
- Firefox: eigene Zertifikatsverwaltung; Import per UI oder `certutil` im
  jeweiligen Profil (`~/.mozilla/firefox/*` bzw. Snap-Profil).
- Chrome/Chromium: `certutil -d sql:$HOME/.pki/nssdb` oder Einstellungen →
  Zertifikate verwalten; Chrome danach neu starten.
- Hostname: `*.localhost` wird hier auf Loopback aufgelöst. Falls nicht:
  `127.0.0.1 club-zweisam.localhost` in `/etc/hosts` ergänzen.
- Ohne Systeminstallation: `curl --cacert caddy-root.crt ...`.

## Prod (`mlcst04`)

Produktionsstandort: `/docker/club-zweisam`. Der Host-nginx ist der öffentliche
TLS-Endpunkt; Caddy läuft nur intern auf `127.0.0.1:18080` und übernimmt Basic
Auth sowie Security-Header. Die nginx-Konfiguration ist
`deploy/nginx-club-zweisam.conf`.

```bash
cd /docker/club-zweisam
# .env aus /root/secrets-club-zweiraum.txt aufbauen, chmod 600
GIT_COMMIT=$(git rev-parse --short HEAD) docker compose -f docker-compose.yml up -d --build caddy web db redis
```

Der Footer zeigt `v0.2.12 · <Commit> · dev|prod`. Die Semver steht in
`backend/VERSION` (Release: gemeinsam mit `frontend/package.json` erhöhen).
Dev liest den Commit über den read-only `.git`-Mount aus
`docker-compose.override.yml`; Prod über den Build-Arg `GIT_COMMIT`. Fehlt der
Arg, zeigt der Footer `unknown`.

Mailhog wird in Produktion nicht gestartet. Der Entrypoint führt `migrate` und
`collectstatic` aus; Gunicorn startet danach. Das Prod-Image enthält keine
Dev-Werkzeuge.

- Domain: `https://club-zweisam.de`
- `www`: DNS-A-Record auf denselben Server + Zertifikat mit `www`-SAN nötig;
  derzeit zeigt `www` noch auf den alten Provider.
- Basic Auth: Benutzer und Passwort nur im Secrets-File; Hash in `.env`.
- SMTP muss vor Aktivierung/Passwort-Reset eingerichtet und mit
  `manage.py email_test` geprüft werden.

## E-Mail und Aktivierung

- Neue Konten sind erst nach Klick auf den Aktivierungslink nutzbar.
- Dev: Mailhog `https://mail.club-zweisam.localhost` (oder `http://localhost:8025`); Produktion: SMTP in `.env` konfigurieren.
- SMTP-Variablen: `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`,
  `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `EMAIL_USE_SSL`, `EMAIL_TIMEOUT`,
  `DEFAULT_FROM_EMAIL`. Entweder STARTTLS (587) **oder** SSL (465), nie beides.
- Nach Änderung: `docker compose up -d --force-recreate web`.
- Test: `docker compose exec web python manage.py email_test --to <adresse>`.
- Vor Produktivbetrieb SPF/DKIM/DMARC und Absenderdomain einrichten.
- Django Sites (`SITE_ID=1`) auf die echte Domain setzen:
  `docker compose exec web python manage.py shell` →
  `Site.objects.filter(pk=1).update(domain="example.org", name="Club Zweisam")`.
- Passwort-Reset: `/accounts/password/reset/`.

## Admin-Zugang

- Django-Admin: `/admin/` (Staff/Superuser)
- Aggregierte Verwaltung: `/management/` (Staff)
- Break-Glass: `/management/break-glass/` (Superuser, Vier-Augen)
- Seiten bearbeiten: Superuser oder Gruppe „Plattform-Admin" (wird per Migration
  angelegt), Mitglieder der Gruppe zusätzlich `is_staff=True` setzen.

## Backups und Restore

- DB: `docker compose exec db pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" > backup.sql`
- Medien: Volume `media_data` bzw. Dev `backend/media`
- Caddy: Volumes `caddy_data` und `caddy_config`
- Schlüssel: `FIELD_ENCRYPTION_KEY` getrennt und sicher aufbewahren. Ohne Schlüssel
  sind DB-Backups für sensible Felder unlesbar.
- Restore: Stack stoppen, DB leeren, Dump einspielen, Volumes wiederherstellen,
  gleiche Schlüsselversion setzen, `migrate`, `collectstatic`.

## Aufbewahrung

```bash
docker compose exec web python manage.py roulette_purge      # 30 Tage
docker compose exec web python manage.py wishes_purge        # 90 Tage
docker compose exec web python manage.py audit_verify        # Hash-Chain
```

Per Cron/systemd täglich einplanen. `AuditEntry` wird nie gelöscht.

## Überraschungs-Events

```bash
docker compose exec web python manage.py ensure_surprise_events
```

Täglich (z. B. 00:05 Uhr) per Cron/systemd einplanen. Der Befehl schließt
abgelaufene Events ab, startet fällige Wochenend-, Themenwochen- oder
Advents-Events (nie parallel; verpasste Themenwochen werden innerhalb ihrer
Woche nachgeholt), versendet neutrale Hinweise für neue Türchen und meldet akute
sowie bevorstehende Inhaltslücken. Die Seite `/kalender/ueberraschungen/`, der
Lounge-Konduktor und die Lounge-Ankündigung ziehen die aktuelle Periode
zusätzlich beim Aufruf nach, falls der Cron-Lauf ausfällt. Fehlende Aufgaben
lassen sich im Content-Studio unter dem Typ „Überraschungs-Aufgabe“ erzeugen,
prüfen und freigeben; Plattform-Admins sehen offene und bevorstehende Lücken im
Verwaltungs-Dashboard.

Grace-Time in `.env` (Tage, inklusive Enddatum-Grenze, `0` = nur am Enddatum):

```env
SURPRISE_GRACE_DAYS_ADVENT=3
SURPRISE_GRACE_DAYS_WEEKEND=1
SURPRISE_GRACE_DAYS_THEME_WEEK=1
```

Nach Ablauf werden abgeschlossene Events nur aus der UI/Historie ausgeblendet;
die Datensätze bleiben für Admin/Audit erhalten. Die prominente
Lounge-Ankündigung mit Vortags-Vorschau ist an dieselben Regeln gekoppelt und
erscheint live aktualisiert.

## Instagram-Beiträge auf der Startseite

Die Startseite zeigt für ausgeloggte Besucher:innen höchstens drei aktuelle
Instagram-Beiträge als lokale WebP-Vorschaubilder. Der Abruf erfolgt
serverseitig über die offizielle Meta-API (Business-/Creator-Konto); im Browser
werden keine Meta-Skripte, iFrames oder Bilder geladen.

- Vor der Aktivierung Rechte an Bildern und abgebildeten Personen sowie die
  Meta Platform Terms (insbesondere lokaler Cache) prüfen.
- Zwei Token-Varianten werden unterstützt:
  - **Facebook Graph / System User (aktuell für `@clubzweisam`):** Token eines
    Business-Manager-System-Users mit Instagram-Berechtigungen. Im Admin wird
    zusätzlich die numerische Instagram-Business-ID unter `instagram_user_id`
    eingetragen (bei `@clubzweisam`: `17841467304059839`). Der Abruf läuft über
    `graph.facebook.com/{user_id}/media`; `token_expires_at` bleibt leer, weil
    System-User-Tokens nicht automatisch erneuert werden.
  - **Instagram Login:** Token aus der Meta-App unter „API setup with Instagram
    login“ mit `instagram_business_basic`. `instagram_user_id` bleibt leer; der
    Abruf läuft über `graph.instagram.com/me/media`. Ein kurzlebiger Token wird
    lokal gegen einen Long-lived Token getauscht:
    ```bash
    curl -sG "https://graph.instagram.com/access_token" \
      --data-urlencode "grant_type=ig_exchange_token" \
      --data-urlencode "client_secret=${META_APP_SECRET}" \
      --data-urlencode "access_token=${SHORT_LIVED_TOKEN}"
    ```
    Die Antwort enthält `expires_in` (Sekunden); daraus wird das Ablaufdatum
    (`jetzt + expires_in`) berechnet. Token und App-Secret niemals in Chat,
    Repository oder Logs kopieren.
- Token, ggf. `instagram_user_id` und ggf. Ablaufdatum im Django-Admin unter
  „Instagram-Verbindungen“ (`/admin/pages/instagramconnection/`) eintragen und
  `is_enabled` setzen. Der Token wird feldverschlüsselt gespeichert und im
  Formular nicht angezeigt; ein leeres Feld behält den bisherigen Token.
- `is_enabled` aktiviert die Verbindung. Die Sektion erscheint nur, wenn
  mindestens ein sichtbarer Beitrag vorliegt und der letzte erfolgreiche Sync
  höchstens `INSTAGRAM_CACHE_STALE_DAYS` (Standard 7) Tage zurückliegt.
- Stündlich per Cron/systemd:
  `docker compose exec -T web python manage.py sync_instagram`
- Der Befehl erneuert Instagram-Login-Tokens automatisch, wenn sie innerhalb
  von 14 Tagen ablaufen, lädt neue Vorschaubilder herunter, entfernt nicht mehr
  aktuelle Beiträge samt Dateien und aktualisiert den Sync-Status. Bei Fehlern
  bleibt der bisherige Stand erhalten; der Befehl endet mit Fehlercode, und der
  bereinigte Fehler steht im Admin. Token und vollständige API-URLs werden nicht
  geloggt.
- Beiträge können im Admin ausgeblendet (`is_visible`) oder mit einem eigenen
  Alt-Text versehen werden. Die Dateien liegen unter `media/pages/instagram/`.
- API-Version und Veraltungsgrenze: `INSTAGRAM_API_VERSION` (Standard `v27.0`)
  und `INSTAGRAM_CACHE_STALE_DAYS` in `.env`.
- Rollback: `is_enabled` deaktivieren, Cronjob entfernen. Die Sektion
  verschwindet sofort; es werden keine Daten an Meta übertragen.

## Schlüsselrotation

1. Neuen Schlüssel erzeugen.
2. In `.env`: `FIELD_ENCRYPTION_KEY=<neu>` und `FIELD_ENCRYPTION_KEY_OLD=<alt>`.
3. `docker compose up -d web` (Neustart, damit die Einstellungen geladen werden).
4. `docker compose exec web python manage.py encrypt_rotate`
5. `FIELD_ENCRYPTION_KEY_OLD` entfernen, erneut neu starten.
6. `audit_verify` prüfen und ein Backup mit neuem Schlüssel erstellen.

## DSGVO

```bash
docker compose exec web python manage.py gdpr_export --user <username|id> --output export.json
docker compose exec web python manage.py gdpr_delete --user <username|id> --confirm
```

Self-Service: `/konto/export/` und `/konto/loeschen/` (Passwort + Bestätigung).
Löschung anonymisiert das Konto; Audit-Einträge bleiben pseudonym erhalten.

## Sicherheit und Updates

```bash
docker compose exec web bandit -r apps -q
docker compose exec web pip-audit -r requirements.txt
docker compose exec -e DJANGO_SETTINGS_MODULE=clubzweisam.settings.prod web python manage.py check --deploy
```

Bei Updates: Requirements anheben, Image neu bauen, Tests + E2E + `check --deploy`
ausführen. Security-Review: `docs/security-review.md`.

## Lasttest

```bash
python scripts/loadtest.py --url https://localhost/healthz --requests 300 --concurrency 20
```

## Push-Kanäle

Kanäle werden über `/management/messenger/` (Gruppe „Plattform-Admin“,
`is_staff=True`) eingerichtet; JSON-Rohkonfiguration bleibt im Django-Admin
möglich. Schritt-für-Schritt-Autorisierung: `docs/manual.md`, Abschnitt 7.
WhatsApp benötigt die offizielle Cloud API; ein WhatsApp-Web-QR-Login wird
bewusst nicht unterstützt.

- `PORTAL_BASE_URL` in `.env` auf die echte Portal-Domain setzen.
- Nutzer abonnieren in der Lounge unter „Push-Benachrichtigungen“.
- Test: `docker compose exec web python manage.py push_test --channel <ID>`
- Nutzer verwalten eigene Telegram-/WhatsApp-Kanäle unter `/konto/` (max. fünf).
- Portal-Admins können Kanäle im Assistenten löschen; Abonnements werden
  mitgelöscht.
- Externe Nachrichten sind inhaltslos; Safe Mode puffert.
- Fehlzustellungen stehen im Web-Log (ohne Secrets) und werden nicht
  automatisch wiederholt.

## Logs

- Strukturierte JSON-Logs mit Sensitive-Filter (Crypto-/Secret-Felder maskiert).
- Keine Geheiminhalte in Logs; Einladungs-Token kann in Access-Logs der URL stehen.
- Audit-Log über Admin oder `manage.py audit_verify` prüfen.


### Zeitkapsel-Benachrichtigungen

Der Befehl erzeugt fällige, inhaltslose Benachrichtigungen für versiegelte
Zeitkapseln, deren Öffnungsdatum erreicht ist:

```bash
docker compose exec -T web python manage.py notify_capsules
```

Empfohlen ist ein Cron-/Scheduler-Lauf alle fünf Minuten. Der Befehl ist
idempotent; jede Kapsel wird über `ready_notified_at` nur einmal gemeldet.
