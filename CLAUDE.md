# ServerPanel – Übergabe (für die KI auf dem neuen PC)

Stand: Release 2026110182, Build 1.2-dd94e43d (Datei `versionen/serverpanel-1.2-dd94e43d.py`). Antworte dem Nutzer auf **Deutsch** (schreibt mit Tippfehlern, kurze Sätze).

## Was es ist
Web-Panel für Linux-Heimserver (Debian/Ubuntu), nur Python-Standardbibliothek, deutsche Oberfläche. Eine ausgelieferte Datei `serverpanel.py` (~22.000 Zeilen): Server (`ThreadingHTTPServer`, Routen in `ROUTES`, Fehler `ApiError`) plus Oberfläche (HTML/CSS/JS im Rohstring `PAGE`). Funktionen: Übersicht, Backup, Festplatten (SMART), NAS, Spiele-Server, Webseiten (nginx), Strom/Lüfter, Netzwerk, Firewall, Benutzer, Dienste, Telegram, Selbst-Update.
Anmeldung = normaler Linux-Benutzer + Passwort (Administrator = sudo/root).

## Arbeitsweise (wichtig, spart Token)
- **`serverpanel.py` nie bearbeiten** (sie wird gebaut), bearbeitet wird nur `src/` (rund 80 Dateien, jede mit Beschreibung in der ersten Zeile). **Lesen darfst und sollst du den Code**, aber gezielt, damit es wenig Token kostet: erst `Grep` in `src/`, dann die passende Datei (oder den passenden Abschnitt) lesen. Die ganze `serverpanel.py` am Stück zu lesen ist unnötig, denn `src/` enthält denselben Code, nur sortiert. Bei Fragen zum Gesamtbild zuerst die Kopfzeilen der Dateien ansehen (`Grep "^# Datei:" src`).
- `src/reihenfolge.txt` = Reihenfolge des Zusammensetzens (neue Datei dort eintragen). `src/py/*` sind Abschnitte eines Programms, keine Module (keine Imports untereinander; Importe stehen in `src/py/kopf.py`). `src/py/seite.py` enthält die Marke `@@SEITE@@`, dort kommt `src/web/*` (CSS, JS, HTML) hinein. In `src/web/` darf nie `"""` stehen.
- `python bauen.py` baut `serverpanel.py` (`--pruefen`: passt sie zu src?). Bricht ab, wenn `serverpanel.py` direkt geändert wurde (`--trotzdem` überschreibt).
- `python neue_version.py` = bauen + RELEASE in `src/py/kopf.py` um 1 erhöhen + Kopie nach `versionen/serverpanel-1.2-<sha8>.py`. **Jede Lieferung an den Nutzer ist so eine Datei**; das Selbst-Update nimmt die mit der höchsten RELEASE.
- Vor Lieferung: `python -m pyflakes serverpanel.py` (0 Meldungen), `node --check` für jede `src/web/js/*.js`, `cmp serverpanel.py versionen/<neu>`, `serverpanel.py selftest` (muss `SELFTEST-OK` ausgeben, läuft nur unter Linux), dann Datei dem Nutzer schicken und committen.
- Frontend-Bausteine: `h(tag, attrs, ...kinder)`, `api(pfad, body)` (sendet Header `X-Panel: 1`), `dialog()`, `confirmBox(titel, text, okText, 'stop'|'blue')`, `toast()`, `fail(e)`. Backend: `Req`-Objekt (`req.body`, `req.user`), `audit(user, text)`, `run([...])`.
- Dateien in `src/py/` heißen nach Themen (z. B. `webseiten/dateien.py`, `firewall/ufw.py`, `spiele/backups.py`); Oberfläche: eine JS-Datei je Seite, `spiele.js` enthält auch die Seite Webseiten und `boot()`.

## Wünsche des Nutzers (unbedingt einhalten)
- **Nichts ungefragt ändern.** Ideen als Vorschlag am Ende nennen, nicht einbauen.
- **Layout muss sinnvoll sein:** gleichmäßige Spalten, keine einzelne „Waisen“-Karte, Speichern-Knopf oben (sticky), lange Texte mehrzeilig. Neue Oberfläche vor Lieferung im Browser prüfen: breit (~1280–1700 px) und schmal (390 px). Klassen: `.gmset`, `.gmgroup`, `.gmrow`, `.gmsave`.
- **Ehrlich sagen, was nicht getestet ist.** „Keine Fehler machen“ ist dem Nutzer sehr wichtig; lieber testen als raten.
- Der Nutzer hat sich geärgert, als beim Testen Dateien in seinem Downloads-Ordner landeten: in Browser-Tests nie auf Download-Knöpfe klicken (oder Downloads blockieren).
- Keine Co-Authored-By-/Claude-Zeilen in Commits (Nutzer wollte „Claude“ aus dem Verlauf haben). Commit-Name lokal gesetzt: `ServerPanel <noreply@users.noreply.github.com>`.
- Nicht ungefragt veröffentlichen oder pushen. Der Auto-Modus hat `git push` zu GitHub blockiert; der Nutzer macht das selbst.

## Wichtige Entscheidungen / Technik
- **Installation:** `sudo python3 serverpanel.py` richtet systemd-Dienst `serverpanel` ein; fragt **nur bei der ersten Einrichtung** nach dem Port (Enter = 8080), bei Updates bleibt der Port (steht als `Environment=SERVERPANEL_PORT=` in der Unit). `--port N` ändert ihn bewusst. Code: `src/py/installation.py` (`choose_port`, `unit_text`).
- **Update-Quelle:** Google-Drive-Ordner `1j0DQ__zd4Hozbl1FdIfBYHNnI8mjvef4` (`SU_DEFAULT_SRC` in `selbstupdate.py`). Der Nutzer lädt neue Builds **von Hand** dort hoch. `install.sh` und `befehl.txt` (Ein-Zeilen-Befehl) holen dort immer die neueste Datei.
- **nginx-Vorderseite:** IP ohne Port zeigt Weiterleitung zum Panel statt „Welcome to nginx“ (`web_front_sync`, `serverpanel-start.conf`, fremde Hostnamen bekommen 444).
- **Anmeldung:** `login_check()` (shadow/crypt, Rückfall PAM), Fehlgrund im Protokoll, Prüfbefehl `sudo python3 serverpanel.py anmeldecheck NAME`.
- **Festplatten-Prüfung:** `smartmontools` wird nach Bestätigungsdialog nachinstalliert (`need_smartctl`). Der stille Hintergrund-Einbau `ensure_smartctl` (health_poller) läuft noch; Nutzer wurde gefragt, ob er aus soll – keine Antwort.
- **Webseiten-Dateien:** Hochladen (Datei, ZIP, **Ordner** – im Browser zu ZIP gepackt, `src/web/js/webseiten_dateien.js`, Server: `api_web_deploy` mit `keep:true`) und Herunterladen (Datei oder Ordner als ZIP; Einmal-Kennung `dl_token` + `GET /api/web/download`, `src/py/webseiten/herunterladen.py`).

## Testumgebung
- Windows-Host mit Git Bash; Linux-Tests in **WSL (Debian, root, kein systemd)**. Befehle: `MSYS_NO_PATHCONV=1 wsl -u root bash /mnt/c/.../skript.sh </dev/null > ausgabe.txt` (Ausgabe in Datei, `wsl` zuletzt; Hintergrundstart mit `setsid`). nginx lässt sich in WSL nicht starten (kein systemd).
- `tools/webtest/`: `wstart.sh` (Panel auf Port 8097 starten, Testbenutzer `tester` mit sudo anlegen, Webseite anlegen), `wend.sh` (aufräumen), `sp_wrap.py` (startet das Panel ohne echtes nginx), `wtest.py <zip>` (API-Test Ordner-Upload und Downloads), `zt.mjs` (testet den ZIP-Bau der Oberfläche mit Node). `tools/t_*.py`: ältere Tests (Stromnetz, NAS).
- Browser-Prüfung: eingebauten Browser oder Headless-Edge nutzen; Testanmeldung nur mit dem selbst angelegten Testbenutzer auf localhost.
- Nie Prozesse beenden, die du nicht selbst gestartet hast.

## Offen / nicht getestet
- Noch nie auf echter Hardware/echtem Server geprüft: Update über den Drive-Ordner, echtes `apt install smartmontools`, echtes nginx mit den neuen Webseiten-Funktionen, Portwechsel mit systemd.
- GitHub: Repo `Pixel-Test/ServerPanel` (privat, leer). Der Verlauf wurde umgeschrieben (Claude entfernt) → Nutzer muss selbst `git push --force origin main` ausführen.
- Unbeantwortet: `bilder/` (alte Bilder) entfernen? LICENSE (z. B. MIT)? Zeilenlänge langer Texte begrenzen? Hintergrund-Einbau von smartmontools abschalten? Früher noch offen: Minecraft-Standby-Zeile, Cloudflare-Token-Ergebnis, Updates signieren.
- Beobachtungen ohne Auftrag: Übersicht-Kacheln brechen bei ~1000 px ungleich um; Anleitungslisten unnummeriert.
