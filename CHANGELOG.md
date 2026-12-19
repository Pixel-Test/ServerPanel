# Änderungen / Changelog

**Deutsch** zuerst, darunter jeweils *English*. Die fertigen Dateien gibt es unter [Releases](https://github.com/Pixel-Test/ServerPanel/releases). / German first, each followed by *English*. The finished files are under [Releases](https://github.com/Pixel-Test/ServerPanel/releases).

## 1.2 (2026110195) – 19.12.2026

- **Deutsch/English vollständig:** Alle Texte (auch Zahlen- und Satzvorlagen wie „Gespart: heute … insgesamt …“, Zeiten wie „vor 2 Std“, Festplatten-, Strom-, Backup-, NAS-, Webseiten-Meldungen) werden jetzt ganz übersetzt, nicht mehr halb. Neues Prüfwerkzeug `pruefen_sprache.py` findet jeden Text ohne Übersetzung.
- Festplatten: Abstand zwischen „Jetzt prüfen“ und dem aufklappbaren Bereich; Abstand zwischen Zustandsbalken und Zeile darüber.
- Alle Bilder (Banner, Screenshots, Social-Preview) sind jetzt Englisch, beide READMEs nutzen dieselben. Dabei gefundene Lücken („seit …“, „… laufen“, „Welten …“, „(fest)“, Zeiten) sind übersetzt.
- *English:* **German/English complete:** all texts, including number and sentence templates, times such as "2 h ago" and disk, power, backup, NAS and website messages, are now fully translated instead of partly. New check tool `pruefen_sprache.py` finds every text without a translation. All pictures (banner, screenshots, social preview) are now English and shared by both READMEs. Disks: spacing between "Check now" and the fold, and between the health bar and the row above.

## 1.2 (2026110193) – 19.12.2026

- **Deutsch und English:** Die Sprache wird bei der Installation gewählt (`install.sh` und erste Einrichtung, Standard Deutsch; vorgeben mit `--lang en` oder `SERVERPANEL_LANG=en`). Im Panel gibt es unter Server → „Sprache / Language“ einen Umschalter, der sofort wirkt und gespeichert wird. Übersetzt sind Oberfläche, Fehlermeldungen, Hinweise, „!“-Anleitungen, Telegram-Meldungen und die Ausgabe des Installers.
- README, SECURITY.md, Issue-Vorlagen und dieser Verlauf sind zweisprachig (`README.md` English, `README.de.md` Deutsch).
- *English:* **German and English:** the language is chosen during installation (`install.sh` and first setup, default German; preset with `--lang en` or `SERVERPANEL_LANG=en`). In the panel, Server → "Sprache / Language" has a switch that takes effect immediately and is saved. The interface, error messages, hints, "!" guides, Telegram messages and the installer output are translated.
- *English:* README, SECURITY.md, issue templates and this changelog are bilingual (`README.md` English, `README.de.md` Deutsch).

## 1.2 (2026110192) – 19.12.2026

- Selbst-Update nur noch über GitHub-Releases, mit SHA-256-Prüfsumme.
- Google Drive entfernt. Ein gespeicherter Drive-Link wird beim Start automatisch auf GitHub umgestellt.
- Kürzerer Text im Kasten „Neue ServerPanel-Version“.
- *English:* Self-update now only via GitHub releases, with a SHA-256 checksum. Google Drive removed; a saved Drive link is switched to GitHub automatically at startup. Shorter text in the "New ServerPanel version" box.

## 1.2 (2026110191) – 19.12.2026

- **Fernzugriff** über NetBird: Anmeldung mit NetBird-Konto, Setup-Key, SSH-Hinweise, Anleitung (!).
- **Webseiten:** mehrere Konten je Anbieter (Cloudflare, ngrok, Tailscale, IONOS, GoDaddy, Strato).
- **NAS:** feste Benutzer-Nummern, Ruhemodus-Start repariert, Aufräumen bei Fehlern, Hilfe-Knopf.
- **Benutzer:** SSH-Schlüssel, Passwort- und Konto-Ablauf, Gruppenmitglieder.
- **Festplatten:** kompaktere Seite.
- Installation und Update über GitHub-Release mit Prüfsumme (`SHA256SUMS`).
- Hinweis: noch nicht auf jeder Hardware geprüft.
- *English:* **Remote access** via NetBird (NetBird account login, setup key, SSH hints, guide). **Websites:** several accounts per provider (Cloudflare, ngrok, Tailscale, IONOS, GoDaddy, Strato). **NAS:** fixed user IDs, sleep-mode start fixed, cleanup on errors, help button. **Users:** SSH keys, password and account expiry, group members. **Disks:** more compact page. Installation and update via GitHub release with checksum (`SHA256SUMS`). Note: not yet tested on all hardware.

## Davor / Earlier

- Ordner hochladen sowie Dateien und Ordner herunterladen bei den Webseiten.
- Erste Einrichtung mit wählbarem Port (`--port`).
- Anmeldung mit PAM als Rückfall und Prüfbefehl `anmeldecheck`.
- Festplatten-Prüfprogramm wird bei Bedarf geladen.
- Quellcode in `src/` aufgeteilt, `bauen.py` setzt `serverpanel.py` zusammen.
- *English:* Folder upload and file/folder download for websites; first setup with a selectable port (`--port`); PAM login as a fallback and the `anmeldecheck` check command; disk check tool is downloaded when needed; source split into `src/`, `bauen.py` assembles `serverpanel.py`.
