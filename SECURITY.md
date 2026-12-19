**🇩🇪 Deutsch** · [🇬🇧 English](#security-english)

# Sicherheit

ServerPanel läuft mit Administrator-Rechten auf deinem Server. Sicherheit hat deshalb Vorrang vor Komfort.

## Sicherheitslücke melden

Bitte melde Sicherheitslücken **nicht** als öffentliches Issue.

1. Öffne im Repository den Reiter **Security**.
2. Wähle **Report a vulnerability** („Sicherheitslücke melden“). Die Meldung ist nur für die Betreuer sichtbar.
3. Beschreibe kurz, was du gefunden hast, wie man es nachstellt und welche Version du benutzt (steht links unten im Panel).

Du bekommst so schnell wie möglich eine Antwort. Bitte gib uns etwas Zeit zum Beheben, bevor du die Lücke öffentlich machst. Du kannst auf Deutsch oder Englisch schreiben.

## Unterstützte Versionen

Gepflegt wird nur die **neueste Release**. Bitte aktualisiere zuerst (`Server → Neue Version` im Panel oder den Installationsbefehl aus dem README noch einmal ausführen).

## Gute Praxis für dich

- Gib den Port des Panels im Router **nicht** ins Internet frei. Für den Zugriff von unterwegs gibt es im Panel den **Fernzugriff** (VPN).
- Benutze starke Passwörter für die Linux-Benutzer, mit denen du dich anmeldest.
- Neue Versionen werden vor der Installation per SHA-256-Prüfsumme geprüft. Prüfe bei einer manuellen Installation die Datei `SHA256SUMS` der Release.
- Das Projekt wurde nicht von Dritten geprüft. Mach vor größeren Eingriffen ein Backup.

---

<a id="security-english"></a>

# Security (English)

ServerPanel runs with administrator rights on your server, so security takes priority over convenience.

## Reporting a vulnerability

Please do **not** report vulnerabilities as a public issue.

1. Open the **Security** tab of the repository.
2. Choose **Report a vulnerability**. The report is visible to the maintainers only.
3. Briefly describe what you found, how to reproduce it and which version you use (shown at the bottom left of the panel).

You will get an answer as soon as possible. Please give us some time to fix it before you make the vulnerability public. You may write in German or English.

## Supported versions

Only the **latest release** is maintained. Please update first (`Server → New version` in the panel, or run the install command from the README again).

## Good practice for you

- Do **not** forward the panel's port to the internet in your router. For access while away, the panel has **Remote access** (VPN).
- Use strong passwords for the Linux users you log in with.
- New versions are verified with a SHA-256 checksum before installation. For a manual installation, check the `SHA256SUMS` file of the release.
- The project has not been audited by third parties. Make a backup before big operations.
