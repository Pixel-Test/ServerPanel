<div align="center">

# ServerPanel

**Dein Debian-Server in einer einzigen Datei verwalten – einfach, verständlich, im Browser.**

Backup · Festplatten · NAS · Spiele-Server · Webseiten · Strom & Lüfter · Benutzer · Dienste

<img src="screenshots/uebersicht-dunkel.jpg" alt="ServerPanel Übersicht (dunkel)" width="900">

<sub>Dunkel oder hell, am PC oder am Handy: die Oberfläche passt sich an.</sub>

</div>

### Schnellstart

```bash
curl -fsSL https://raw.githubusercontent.com/Pixel-Test/ServerPanel/main/install.sh | sudo bash
```

Danach im Browser `http://<IP-DEINES-SERVERS>:8080` öffnen und mit dem Linux-Benutzer anmelden. Details und Sicherheitshinweise zum Befehl stehen [weiter unten](#installieren).

</div>

---

## Warum ServerPanel?

Ein Heimserver soll laufen, ohne dass man ein Linux-Profi sein muss. ServerPanel zeigt dir auf einen Blick, ob alles in Ordnung ist, und erklärt bei jedem Schritt in normalem Deutsch, was passiert und warum.

- **Nur eine Datei, nur Python 3.** Keine Datenbank, kein Docker, keine Pakete vorab. Kleine Hilfsprogramme (zum Beispiel für die Festplatten-Gesundheit) richtet das Panel bei Bedarf selbst ein.
- **Anmelden mit deinem normalen Linux-Benutzer.** Kein zweites Passwort.
- **Handy und PC.** Die Oberfläche passt sich an, dunkel oder hell.
- **Ruhige Anzeige.** Werte aktualisieren sich, ohne dass die Seite flackert.

## Was es kann

| Bereich | Das kannst du tun |
|---|---|
| **Übersicht** | Auslastung, Temperatur, Netzwerk, Plattenzustand und Warnungen auf einen Blick. Die Startseite lässt sich nach Wunsch anordnen. |
| **Backup** | Ein Klick richtet alles ein: ganzes System oder nur bestimmte Ordner sichern, Zeitplan, Kompression, Wiederherstellen, Notfall-Assistent für den ganzen Server. |
| **Festplatten** | Gesundheit (SMART) verständlich erklärt, Schlafmodus, Selbsttests, und das System auf eine neue Platte klonen – mit Testlauf, bei dem nichts verändert wird. |
| **NAS** | Platten zu einem Speicher (Spiegel/RAID) zusammenfassen, Benutzer und Freigaben für Windows, Mac und Linux, Platten schlafen, wenn niemand zugreift. |
| **Spiele** | Minecraft-Server (Paper, Purpur, Fabric, Vanilla) erstellen, starten, Konsole, Spieler, Plugins, Dateien, Sicherungen. |
| **Webseiten** | Eigene Seiten über nginx veröffentlichen, Dateien und ganze Ordner hoch- und herunterladen, Passwortschutz, HTTPS, Tunnel mit Cloudflare – ohne Ports im Router freizugeben. |
| **Netzwerk** | Karten und IP-Adresse, Firewall, Verbindung prüfen, Wake-on-LAN, Ping- und DNS-Werkzeuge. |
| **Dienste** | Programme starten, stoppen, Autostart schalten, Protokolle lesen. |
| **Benutzer & Dateien** | Benutzer und Gruppen verwalten, Dateirechte per Klick ändern. |
| **Fernzugriff** | Sicherer Zugriff von unterwegs über ein VPN (NetBird), ohne Ports im Router freizugeben. |
| **Server** | Neustart und Herunterfahren, Lüftersteuerung, Strom- und Öko-Modus, Updates, Einstellungen sichern, Meldungen aufs Handy per Telegram. |

## Bilder

<table>
<tr>
<td width="50%"><img src="screenshots/backup.jpg" alt="Backup"><br><sub><b>Backup:</b> Zeitplan, Wiederherstellen, ganzer Server</sub></td>
<td width="50%"><img src="screenshots/festplatten.jpg" alt="Festplatten"><br><sub><b>Festplatten:</b> Gesundheit verständlich erklärt</sub></td>
</tr>
<tr>
<td width="50%"><img src="screenshots/dienste.jpg" alt="Dienste"><br><sub><b>Dienste:</b> starten, stoppen, Autostart</sub></td>
<td width="50%"><img src="screenshots/netzwerk.jpg" alt="Netzwerk"><br><sub><b>Netzwerk:</b> IP-Adresse, Firewall, Werkzeuge</sub></td>
</tr>
<tr>
<td width="50%"><img src="screenshots/spiele.jpg" alt="Spiele"><br><sub><b>Spiele:</b> Minecraft-Server mit Konsole</sub></td>
<td width="50%"><img src="screenshots/uebersicht-hell.jpg" alt="Übersicht hell"><br><sub><b>Hell:</b> dieselbe Übersicht im hellen Design</sub></td>
</tr>
</table>

### Auch am Handy

<table>
<tr>
<td width="25%"><img src="screenshots/handy-uebersicht.jpg" alt="Handy Übersicht"></td>
<td width="25%"><img src="screenshots/handy-backup.jpg" alt="Handy Backup"></td>
<td width="25%"><img src="screenshots/handy-festplatten.jpg" alt="Handy Festplatten"></td>
<td width="25%"><img src="screenshots/handy-hell.jpg" alt="Handy hell"></td>
</tr>
</table>

<sub>Alle Bilder zeigen Beispieldaten aus einer Testumgebung, keine echten Server, Namen oder Adressen. Das Panel wurde noch nicht auf jeder Hardware geprüft: Fehler bitte als Issue melden.</sub>

## Installieren

Du brauchst einen Debian-Server (oder ein Debian-ähnliches System mit systemd) und Python 3.

### Am einfachsten: ein Befehl

Dieser Befehl holt **immer die neueste Release** von GitHub, prüft ihre SHA-256-Prüfsumme (Datei `SHA256SUMS` derselben Release) und richtet sie ein. Installiert wird nur, wenn die Prüfsumme passt. Auf dem Server einfügen und Enter drücken:

```bash
curl -fsSL https://raw.githubusercontent.com/Pixel-Test/ServerPanel/main/install.sh | sudo bash
```

Zum Aktualisieren denselben Befehl noch einmal ausführen, oder im ServerPanel unter Server → „Neue Version“. Das Selbst-Update im Panel nutzt dieselbe Quelle und dieselbe Prüfsumme.

**Wichtig:** Das geht nur, solange das GitHub-Repository **öffentlich** ist und mindestens eine Release mit den Dateien `serverpanel.py` und `SHA256SUMS` hat (erstellen mit `python3 bauen.py && python3 release.py`). Bei einem privaten Repository liefert GitHub ohne Zugangsschlüssel nur „404“. Vorsicht bei jedem Befehl mit `| sudo bash`: Er führt fremden Code als Administrator aus. Wer vorher lesen will, lädt [`install.sh`](install.sh) herunter, schaut sie an und startet sie mit `sudo bash install.sh`. Mit `bash install.sh --nur-laden` wird nur geladen und geprüft, nichts installiert.

### Von Hand

1. Lade die Datei [`serverpanel.py`](serverpanel.py) auf deinen Server.
2. Starte sie als Administrator:

   ```bash
   sudo python3 serverpanel.py
   ```

   Das Panel installiert sich selbst und startet als Dienst, auch nach einem Neustart.
3. Bei der ersten Einrichtung fragt das Programm nach dem Port (Enter = 8080). Danach öffne im Browser `http://<IP-DEINES-SERVERS>:PORT` und melde dich mit deinem Linux-Benutzer an. Port später ändern: `sudo python3 serverpanel.py --port 9000`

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
- `versionen/` enthält den aktuellen fertigen Build, `tools/` die Testskripte.
- Das Panel lässt sich zum Ausprobieren ohne Installation starten:

  ```bash
  SERVERPANEL_DIR=/tmp/spdata SERVERPANEL_PORT=8099 python3 serverpanel.py
  ```
