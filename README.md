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
| **Webseiten** | Eigene Seiten über nginx veröffentlichen, Dateien und ganze Ordner hoch- und herunterladen, Passwortschutz, HTTPS, Tunnel mit Cloudflare – ohne Ports im Router freizugeben. |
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

### Am einfachsten: ein Befehl

Dieser Befehl holt **immer die neueste Release** von GitHub, prüft ihre SHA-256-Prüfsumme (Datei `SHA256SUMS` derselben Release) und richtet sie ein. Installiert wird nur, wenn die Prüfsumme passt. Auf dem Server einfügen und Enter drücken:

```bash
curl -fsSL https://raw.githubusercontent.com/Pixel-Test/ServerPanel/main/install.sh | sudo bash
```

Zum Aktualisieren denselben Befehl noch einmal ausführen, oder im ServerPanel unter Server → „Neue Version“. Das Selbst-Update im Panel nutzt dieselbe Quelle und dieselbe Prüfsumme.

**Wichtig:** Das geht nur, solange das GitHub-Repository **öffentlich** ist und mindestens eine Release mit den Dateien `serverpanel.py` und `SHA256SUMS` hat (erstellen mit `python3 bauen.py && python3 release.py`). Bei einem privaten Repository liefert GitHub ohne Zugangsschlüssel nur „404“. Vorsicht bei jedem Befehl mit `| sudo bash`: Er führt fremden Code als Administrator aus. Wer vorher lesen will, lädt [`install.sh`](install.sh) herunter, schaut sie an und startet sie mit `sudo bash install.sh`. Mit `bash install.sh --nur-laden` wird nur geladen und geprüft, nichts installiert.

<details>
<summary>Übergangsweise: Befehl über den Google-Drive-Ordner (ohne Prüfsumme)</summary>

Solange es noch keine öffentliche Release gibt. Der Ordner muss für „Jeder mit dem Link“ lesbar sein. Diese Variante hat **keine Prüfsumme**: Wer in den Drive-Ordner schreiben kann, kann Code auf deinen Server bringen. `install.sh` fällt automatisch darauf zurück, wenn keine Release erreichbar ist, und warnt dann.

```bash
python3 -c 'import re,html,urllib.request as u;g=lambda x:u.urlopen(x,timeout=60).read();p=g("https://drive.google.com/embeddedfolderview?id=1j0DQ__zd4Hozbl1FdIfBYHNnI8mjvef4").decode("utf-8","replace");C=[(int(m.group(1)),d) for i,n in re.findall(r"id=\x22entry-([\w-]{20,})\x22.*?flip-entry-title\x22>([^<]+)<",p,re.S) if re.fullmatch(r"serverpanel[\w.-]*\.py",html.unescape(n).strip()) for d in [g("https://drive.usercontent.google.com/download?id="+i+"&export=download&confirm=t")] for m in [re.search(rb"^RELEASE = (\d{8,12})\b",d,re.M)] if m and len(d)>100000 and d[:1]!=b"<"];open("/tmp/serverpanel-neu.py","wb").write(max(C)[1] if C else exit("Im Drive-Ordner liegt keine ServerPanel-Datei."))' && sudo python3 /tmp/serverpanel-neu.py
```

</details>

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
- Wenn du von unterwegs zugreifen willst, nimm ein VPN oder einen Tunnel.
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
