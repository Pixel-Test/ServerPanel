# Sicherheit

ServerPanel läuft mit Administrator-Rechten auf deinem Server. Sicherheit hat deshalb Vorrang vor Komfort.

## Sicherheitslücke melden

Bitte melde Sicherheitslücken **nicht** als öffentliches Issue.

1. Öffne im Repository den Reiter **Security**.
2. Wähle **Report a vulnerability** („Sicherheitslücke melden“). Die Meldung ist nur für die Betreuer sichtbar.
3. Beschreibe kurz, was du gefunden hast, wie man es nachstellt und welche Version du benutzt (steht links unten im Panel).

Du bekommst so schnell wie möglich eine Antwort. Bitte gib uns etwas Zeit zum Beheben, bevor du die Lücke öffentlich machst.

## Unterstützte Versionen

Gepflegt wird nur die **neueste Release**. Bitte aktualisiere zuerst (`Server → Neue Version` im Panel oder den Installationsbefehl aus dem README noch einmal ausführen).

## Gute Praxis für dich

- Gib den Port des Panels im Router **nicht** ins Internet frei. Für den Zugriff von unterwegs gibt es im Panel den **Fernzugriff** (VPN).
- Benutze starke Passwörter für die Linux-Benutzer, mit denen du dich anmeldest.
- Neue Versionen werden vor der Installation per SHA-256-Prüfsumme geprüft. Prüfe bei einer manuellen Installation die Datei `SHA256SUMS` der Release.
- Das Projekt wurde nicht von Dritten geprüft. Mach vor größeren Eingriffen ein Backup.
