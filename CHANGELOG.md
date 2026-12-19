# Änderungen

Alle wichtigen Änderungen an ServerPanel. Die neueste Version steht oben. Die fertigen Dateien gibt es unter [Releases](https://github.com/Pixel-Test/ServerPanel/releases).

## 1.2 (2026110192) – 19.12.2026

- Selbst-Update nur noch über GitHub-Releases, mit SHA-256-Prüfsumme.
- Google Drive entfernt. Ein gespeicherter Drive-Link wird beim Start automatisch auf GitHub umgestellt.
- Kürzerer Text im Kasten „Neue ServerPanel-Version“.

## 1.2 (2026110191) – 19.12.2026

- **Fernzugriff** über NetBird: Anmeldung mit NetBird-Konto, Setup-Key, SSH-Hinweise, Anleitung (!).
- **Webseiten:** mehrere Konten je Anbieter (Cloudflare, ngrok, Tailscale, IONOS, GoDaddy, Strato).
- **NAS:** feste Benutzer-Nummern, Ruhemodus-Start repariert, Aufräumen bei Fehlern, Hilfe-Knopf.
- **Benutzer:** SSH-Schlüssel, Passwort- und Konto-Ablauf, Gruppenmitglieder.
- **Festplatten:** kompaktere Seite.
- Installation und Update über GitHub-Release mit Prüfsumme (`SHA256SUMS`).
- Hinweis: noch nicht auf jeder Hardware geprüft.

## Davor

- Ordner hochladen sowie Dateien und Ordner herunterladen bei den Webseiten.
- Erste Einrichtung mit wählbarem Port (`--port`).
- Anmeldung mit PAM als Rückfall und Prüfbefehl `anmeldecheck`.
- Festplatten-Prüfprogramm wird bei Bedarf geladen.
- Quellcode in `src/` aufgeteilt, `bauen.py` setzt `serverpanel.py` zusammen.
