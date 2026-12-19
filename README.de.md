<div align="center">

**🇩🇪 Deutsch** | [🇬🇧 English](README.md)

<img src="screenshots/banner.png" alt="ServerPanel – Dein Heimserver. Ein Bildschirm. In deiner Sprache." width="100%">

<br>

![Release](https://img.shields.io/github/v/release/Pixel-Test/ServerPanel?color=FF7B35&label=Release)
![Python 3](https://img.shields.io/badge/Python-3-3776AB?logo=python&logoColor=white)
![Keine Abhängigkeiten](https://img.shields.io/badge/Abh%C3%A4ngigkeiten-keine-2BC46F)
![Debian und Ubuntu](https://img.shields.io/badge/Debian%20%2F%20Ubuntu-A81D33?logo=debian&logoColor=white)
![Oberfläche Deutsch und English](https://img.shields.io/badge/Oberfl%C3%A4che-Deutsch%20%2F%20English-FF7B35)
![Handy und PC](https://img.shields.io/badge/Handy%20%26%20PC-hell%20%2F%20dunkel-5B94F0)

**Backup, Festplatten, NAS, Spiele-Server und Webseiten auf einen Blick: ein Web-Panel für deinen Linux-Heimserver, einfach, verständlich, in einer einzigen Datei.**

[Schnellstart](#schnellstart) · [Funktionen](#was-es-kann) · [Bilder](#bilder) · [Sicherheit](#sicherheit) · [Installieren](#installieren) · [Änderungen](CHANGELOG.md)

<br>

<img src="screenshots/hero.png" alt="ServerPanel am PC und am Handy" width="900">

</div>

---

## Schnellstart

Auf dem Server einfügen und Enter drücken. Zuerst fragt der Installer nach der Sprache (1 = Deutsch, 2 = English):

```bash
curl -fsSL https://raw.githubusercontent.com/Pixel-Test/ServerPanel/main/install.sh | sudo bash
```

Danach im Browser `http://<IP-DEINES-SERVERS>:8080` öffnen und mit deinem Linux-Benutzer anmelden. Der Befehl prüft die SHA-256-Prüfsumme der Release, bevor er etwas installiert. [Alle Wege und Hinweise](#installieren)

## Warum ServerPanel?

Ein Heimserver soll laufen, ohne dass man ein Linux-Profi sein muss. ServerPanel zeigt dir auf einen Blick, ob alles in Ordnung ist, und erklärt bei jedem Schritt in normalen Worten, was passiert und warum.

- 📦 **Nur eine Datei.** Nur Python 3, keine Datenbank, kein Docker, keine Pakete vorab.
- 🔑 **Normales Linux-Login.** Anmelden mit deinem Server-Benutzer, kein zweites Passwort.
- 📱 **Handy und PC.** Die Oberfläche passt sich an, hell oder dunkel.
- 🌍 **Deutsch und English.** Die Sprache wählst du bei der Installation. Im Panel stellst du sie jederzeit unter Server → „Sprache / Language“ um, sofort und gespeichert. Auch die Telegram-Meldungen folgen dieser Sprache.

## Was es kann

| | Bereich | Das kannst du tun |
|---|---|---|
| 📊 | **Übersicht** | Auslastung, Temperatur, Netzwerk, Plattenzustand und Warnungen auf einen Blick. Die Startseite lässt sich nach Wunsch anordnen. |
| 💾 | **Backup** | Ein Klick richtet alles ein: ganzes System oder nur bestimmte Ordner sichern, Zeitplan, Kompression, Wiederherstellen, Notfall-Assistent für den ganzen Server. |
| 🩺 | **Festplatten** | Gesundheit (SMART) verständlich erklärt, Schlafmodus, Selbsttests, das System auf eine neue Platte klonen, mit Testlauf, bei dem nichts verändert wird. |
| 🗄️ | **NAS** | Platten zu einem Speicher (Spiegel/RAID) zusammenfassen, Benutzer und Freigaben für Windows, Mac und Linux, Platten schlafen, wenn niemand zugreift. |
| 🎮 | **Spiele** | Minecraft-Server (Paper, Purpur, Fabric, Vanilla) erstellen, starten, Konsole, Spieler, Plugins, Dateien, Sicherungen. |
| 🌐 | **Webseiten** | Eigene Seiten über nginx veröffentlichen, Dateien hoch- und herunterladen, Passwortschutz, HTTPS, Cloudflare-Tunnel, ohne Ports im Router freizugeben. |
| 🛡️ | **Netzwerk und Firewall** | Netzwerkkarten und IP-Adresse, Firewall, Verbindung prüfen, Wake-on-LAN, Ping- und DNS-Werkzeuge. |
| 🔐 | **Fernzugriff** | Sicherer Zugriff von unterwegs über ein VPN (NetBird), ohne Ports im Router freizugeben. |
| ⚙️ | **Dienste** | Programme starten, stoppen, Autostart schalten, Protokolle lesen. |
| 👥 | **Benutzer und Dateien** | Benutzer und Gruppen verwalten, Dateirechte per Klick ändern. |
| ⚡ | **Server** | Neustart und Herunterfahren, Lüftersteuerung, Strom- und Öko-Modus, Updates, Einstellungen sichern, Meldungen aufs Handy per Telegram. |

## Bilder

<table>
<tr>
<td width="50%"><img src="screenshots/window-backup.png" alt="Backup"><br><sub><b>Backup</b> mit Zeitplan und Wiederherstellen</sub></td>
<td width="50%"><img src="screenshots/window-disks.png" alt="Festplatten"><br><sub><b>Festplatten</b>-Gesundheit verständlich erklärt</sub></td>
</tr>
<tr>
<td width="50%"><img src="screenshots/window-services.png" alt="Dienste"><br><sub><b>Dienste</b> starten, stoppen, Autostart</sub></td>
<td width="50%"><img src="screenshots/window-network.png" alt="Netzwerk"><br><sub><b>Netzwerk</b> mit IP-Adresse und Firewall</sub></td>
</tr>
<tr>
<td width="50%"><img src="screenshots/window-games.png" alt="Spiele"><br><sub><b>Spiele:</b> Minecraft-Server mit Kennzahlen</sub></td>
<td width="50%"><img src="screenshots/window-websites.png" alt="Webseiten"><br><sub><b>Webseiten</b> mit Tunnel und HTTPS</sub></td>
</tr>
<tr>
<td width="50%"><img src="screenshots/window-nas.png" alt="NAS"><br><sub><b>NAS</b> mit Spiegel und Freigaben</sub></td>
<td width="50%"><img src="screenshots/window-light.png" alt="Helles Design"><br><sub><b>Hell oder dunkel:</b> wie es dir gefällt</sub></td>
</tr>
</table>

<div align="center">

<img src="screenshots/phones.png" alt="ServerPanel am Handy" width="900">

<sub>Alles geht auch am Handy.</sub>

</div>

<sub>Alle Bilder zeigen Beispieldaten aus einer Testumgebung, keine echten Server, Namen oder Adressen. Die Bilder zeigen die englische Oberfläche; das Panel sieht auf Deutsch genauso aus. ServerPanel ist noch jung und nicht auf jeder Hardware geprüft: Fehler bitte als Issue melden.</sub>

## Installieren

Du brauchst einen Debian-Server (oder ein Debian-ähnliches System mit systemd) und Python 3.

### Am einfachsten: ein Befehl

Dieser Befehl holt **immer die neueste Release** von GitHub, prüft ihre SHA-256-Prüfsumme (Datei `SHA256SUMS` derselben Release) und richtet sie ein. Installiert wird nur, wenn die Prüfsumme passt. Auf dem Server einfügen und Enter drücken:

```bash
curl -fsSL https://raw.githubusercontent.com/Pixel-Test/ServerPanel/main/install.sh | sudo bash
```

Zum Aktualisieren denselben Befehl noch einmal ausführen, oder im ServerPanel unter Server → „Neue Version“. Das Selbst-Update im Panel nutzt dieselbe Quelle und dieselbe Prüfsumme.

**Wichtig:** Das geht nur, solange das GitHub-Repository **öffentlich** ist und mindestens eine Release mit den Dateien `serverpanel.py` und `SHA256SUMS` hat (erstellen mit `python3 bauen.py && python3 release.py`). Bei einem privaten Repository liefert GitHub ohne Zugangsschlüssel nur „404“. Vorsicht bei jedem Befehl mit `| sudo bash`: Er führt fremden Code als Administrator aus. Wer vorher lesen will, lädt [`install.sh`](install.sh) herunter, schaut sie an und startet sie mit `sudo bash install.sh`. Mit `bash install.sh --nur-laden` wird nur geladen und geprüft, nichts installiert. Die Sprache lässt sich vorgeben (dann wird nicht gefragt): `sudo bash install.sh --lang en` oder `SERVERPANEL_LANG=en`.

### Von Hand

1. Lade die Datei [`serverpanel.py`](serverpanel.py) auf deinen Server.
2. Starte sie als Administrator:

   ```bash
   sudo python3 serverpanel.py
   ```

   Das Panel installiert sich selbst und startet als Dienst, auch nach einem Neustart.
3. Bei der ersten Einrichtung fragt das Programm nach der Sprache (Standard Deutsch) und nach dem Port (Enter = 8080). Danach öffne im Browser `http://<IP-DEINES-SERVERS>:PORT` und melde dich mit deinem Linux-Benutzer an. Port später ändern: `sudo python3 serverpanel.py --port 9000`

### Aktualisieren

Neue Datei auf den Server legen und denselben Befehl noch einmal ausführen:

```bash
sudo python3 serverpanel.py
```

### Deinstallieren

```bash
sudo python3 serverpanel.py uninstall
```

## Anmelden

Du meldest dich mit **Benutzername und Passwort eines normalen Linux-Benutzers** deines Servers an, also mit denselben Daten wie bei SSH. Ein eigenes ServerPanel-Konto gibt es nicht.

- Administratoren (root und alle in der Gruppe `sudo`) dürfen alles, andere Benutzer weniger.
- Konten ohne Passwort, gesperrte Konten und Systemkonten können sich nicht anmelden. Passwort setzen: `sudo passwd BENUTZER`.
- Klappt die Anmeldung nicht, zeigt dieser Befehl auf dem Server den Grund:

  ```bash
  sudo python3 /usr/local/bin/serverpanel anmeldecheck BENUTZER
  ```

## Sicherheit

- Das Panel ist für dein **Heimnetz** gedacht. Gib den Port im Router **nicht** ins Internet frei.
- Wenn du von unterwegs zugreifen willst, nimm ein VPN oder einen Tunnel (im Panel unter **Fernzugriff**).
- Neue Versionen werden vor der Installation per SHA-256-Prüfsumme kontrolliert.
- Es meldet nur Benutzer an, die auf dem Server existieren. Administratoren dürfen alles, normale Benutzer weniger.
- Das Projekt wurde sorgfältig getestet, aber nicht von Dritten geprüft. Mach vor größeren Eingriffen (Klonen, Formatieren) ein Backup.

## Mitmachen und Hilfe

- Fehler gefunden oder einen Wunsch? Bitte ein [Issue](https://github.com/Pixel-Test/ServerPanel/issues/new/choose) aufmachen, es gibt zweisprachige Vorlagen (Deutsch/English).
- Sicherheitslücken bitte **nicht** öffentlich melden, sondern wie in [SECURITY.md](SECURITY.md) beschrieben.
- Was sich geändert hat, steht im [CHANGELOG](CHANGELOG.md).

## Für Entwickler

Ausgeliefert wird eine einzige Datei, `serverpanel.py`. Bearbeitet wird der Code aber in `src/`, `serverpanel.py` wird daraus gebaut:

```
src/reihenfolge.txt   welche Dateien in welcher Reihenfolge zusammengesetzt werden
src/py/               der Server (ein Thema je Datei, z. B. netzwerk.py, firewall/, spiele/, nas/)
src/web/              die Oberfläche (css/ und js/, eine Datei je Seite)
```

- Nur in `src/` ändern. Direkte Änderungen an `serverpanel.py` erkennt das Bau-Skript und bricht ab.
- Die Dateien in `src/py/` sind Abschnitte eines Programms, keine einzelnen Module: Sie importieren sich nicht gegenseitig.
- `python3 bauen.py` baut `serverpanel.py`.
- `python3 neue_version.py` baut, erhöht die Release-Nummer und legt eine fertige Version in `versionen/` ab.
- `python3 pruefen_sprache.py` prüft alle Texte in `src/` gegen die Übersetzungstabelle und listet jeden deutschen Text ohne englische Übersetzung (Exit-Code 1, wenn etwas fehlt; `--alle` zeigt alles). Nach jeder Textänderung ausführen. Für die JavaScript-Vorlagen braucht es `node` und `npm install acorn`. In `src/py/sprache_en.py` steht `{}` für beliebigen Text, `{#}` nur für eine Zahl mit optionaler Einheit.
- `versionen/` enthält den aktuellen fertigen Build, `tools/` die Testskripte.
- Die Programmtexte stehen im Code auf Deutsch. Das Englische kommt aus der Tabelle `src/py/sprache_en.py` (deutscher Text → englischer Text, `{}` steht für eingesetzte Werte); `src/py/sprache.py` (Server) und `src/web/js/sprache.js` (Browser) wenden sie an. Ein neuer sichtbarer Text braucht dort einen Eintrag.
- Das Panel lässt sich zum Ausprobieren ohne Installation starten:

  ```bash
  SERVERPANEL_DIR=/tmp/spdata SERVERPANEL_PORT=8099 python3 serverpanel.py
  ```
