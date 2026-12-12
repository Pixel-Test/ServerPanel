<div align="center">

# ServerPanel

**Dein Debian-Server in einer einzigen Datei verwalten – einfach, verständlich, im Browser.**

Backup · Festplatten · NAS · Spiele-Server · Webseiten · Strom & Lüfter · Benutzer · Dienste

![Übersicht](screenshots/01-uebersicht.jpg)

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
| **Webseiten** | Eigene Seiten über nginx veröffentlichen, Passwortschutz, HTTPS, Tunnel mit Cloudflare – ohne Ports im Router freizugeben. |
| **Netzwerk** | Karten und IP-Adresse, Firewall, Verbindung prüfen, Wake-on-LAN, Ping- und DNS-Werkzeuge. |
| **Dienste** | Programme starten, stoppen, Autostart schalten, Protokolle lesen. |
| **Benutzer & Dateien** | Benutzer und Gruppen verwalten, Dateirechte per Klick ändern. |
| **Server** | Neustart und Herunterfahren, Lüftersteuerung, Strom- und Öko-Modus, Updates, Einstellungen sichern, Meldungen aufs Handy per Telegram. |

## Bilder

<table>
<tr>
<td width="50%"><img src="screenshots/02-backup.jpg" alt="Backup"><br><sub>Backup einrichten</sub></td>
<td width="50%"><img src="screenshots/03-festplatten.jpg" alt="Festplatten"><br><sub>Festplatten-Gesundheit</sub></td>
</tr>
<tr>
<td width="50%"><img src="screenshots/08-nas.jpg" alt="NAS"><br><sub>NAS mit Anschlüssen und Speicher</sub></td>
<td width="50%"><img src="screenshots/07-spiele.jpg" alt="Spiele"><br><sub>Minecraft-Server mit Konsole</sub></td>
</tr>
<tr>
<td width="50%"><img src="screenshots/05-webseiten.jpg" alt="Webseiten"><br><sub>Webseiten und Tunnel</sub></td>
<td width="50%"><img src="screenshots/04-dienste.jpg" alt="Dienste"><br><sub>Dienste und Autostart</sub></td>
</tr>
</table>

<sub>Die Bilder stammen von einem Testserver mit Beispieldaten.</sub>

## Installieren

Du brauchst einen Debian-Server (oder ein Debian-ähnliches System mit systemd) und Python 3.

### Am einfachsten: Installationsskript

Das Skript [`install.sh`](install.sh) lädt die aktuelle Version von Google Drive, prüft sie und richtet alles ein. Fehlt Python 3 oder curl, installiert es das mit.

Ein einziger Befehl auf dem Server genügt (`SKRIPT-ID` ist die Datei-ID von `install.sh` in Google Drive):

```bash
curl -fsSL "https://drive.google.com/uc?export=download&id=SKRIPT-ID" | sudo bash
```

Oder, wenn du `install.sh` schon hast:

```bash
sudo bash install.sh
```

Zum Aktualisieren denselben Befehl noch einmal ausführen. Vorher muss in der Datei in der Zeile `DRIVE_ID=` die Datei-ID des Drive-Links stehen (der Teil zwischen `/d/` und `/view`), und die Datei in Drive muss für „Jeder mit dem Link“ freigegeben sein.

### Von Hand

1. Lade die Datei [`serverpanel.py`](serverpanel.py) auf deinen Server.
2. Starte sie als Administrator:

   ```bash
   sudo python3 serverpanel.py
   ```

   Das Panel installiert sich selbst und startet als Dienst, auch nach einem Neustart.
3. Öffne im Browser `http://<IP-DEINES-SERVERS>:8080` und melde dich mit deinem Linux-Benutzer an.

### Aktualisieren

Neue Datei auf den Server legen und denselben Befehl noch einmal ausführen:

```bash
sudo python3 serverpanel.py
```

### Deinstallieren

```bash
sudo python3 serverpanel.py uninstall
```

## Sicherheit

- Das Panel ist für dein **Heimnetz** gedacht. Gib den Port im Router **nicht** ins Internet frei.
- Wenn du von unterwegs zugreifen willst, nimm ein VPN oder einen Tunnel.
- Es meldet nur Benutzer an, die auf dem Server existieren. Administratoren dürfen alles, normale Benutzer weniger.
- Das Projekt wurde sorgfältig getestet, aber nicht von Dritten geprüft. Mach vor größeren Eingriffen (Klonen, Formatieren) ein Backup.

## Für Entwickler

Das ganze Panel steckt in `serverpanel.py` (Python-Server und Oberfläche in einer Datei).

- `python3 neue_version.py` erhöht die Release-Nummer und legt eine fertige Version in `versionen/` ab.
- `versionen/` enthält den aktuellen fertigen Build, `tools/` die Testskripte.
- Das Panel lässt sich zum Ausprobieren ohne Installation starten:

  ```bash
  SERVERPANEL_DIR=/tmp/spdata SERVERPANEL_PORT=8099 python3 serverpanel.py
  ```
