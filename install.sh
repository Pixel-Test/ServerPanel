#!/usr/bin/env bash
# ServerPanel installieren: lädt die aktuelle Version von Google Drive und richtet sie ein.
#
#   sudo bash install.sh
#
# Aktualisieren: denselben Befehl noch einmal ausführen.
# Deinstallieren: sudo python3 /usr/local/bin/serverpanel uninstall
#
# Eigene Quelle (zum Beispiel ein anderer Drive-Link oder ein Test):
#   sudo SP_URL="https://…/serverpanel.py" bash install.sh
# Nur laden und prüfen, nichts einrichten:
#   bash install.sh --nur-laden

# >>> Hier die Datei-ID des Drive-Links eintragen <<<
# Aus  https://drive.google.com/file/d/DATEI-ID/view  ist DATEI-ID der Teil zwischen /d/ und /view
DRIVE_ID="HIER-DIE-DATEI-ID-EINTRAGEN"

# Optional: SHA-256 der Datei. Ist sie gesetzt, wird nur installiert, wenn sie passt (Schutz vor beschädigten oder falschen Dateien).
SHA256=""

set -u
NUR_LADEN=0
[ "${1:-}" = "--nur-laden" ] && NUR_LADEN=1

fehler() { echo; echo "  Fehler: $*" >&2; echo; exit 1; }
info()   { echo "  $*"; }

echo
echo "  ServerPanel wird installiert"
echo

if [ "$NUR_LADEN" = 0 ] && [ "$(id -u)" -ne 0 ]; then
  fehler "Bitte als Administrator starten:   sudo bash install.sh"
fi

command -v python3 >/dev/null 2>&1 || {
  if [ "$NUR_LADEN" = 0 ] && command -v apt-get >/dev/null 2>&1; then
    info "Python 3 fehlt, wird installiert …"
    apt-get update -qq && apt-get install -y -qq python3 || fehler "Python 3 konnte nicht installiert werden."
  else
    fehler "Python 3 fehlt. Installiere es zuerst (zum Beispiel: sudo apt-get install python3)."
  fi
}

if command -v curl >/dev/null 2>&1; then
  hole() { curl -fsSL --retry 3 --connect-timeout 20 -c "$JAR" -b "$JAR" -o "$2" "$1"; }
elif command -v wget >/dev/null 2>&1; then
  hole() { wget -q --tries=3 --timeout=30 --load-cookies "$JAR" --save-cookies "$JAR" --keep-session-cookies -O "$2" "$1"; }
else
  if [ "$NUR_LADEN" = 0 ] && command -v apt-get >/dev/null 2>&1; then
    info "curl fehlt, wird installiert …"
    apt-get install -y -qq curl || fehler "curl konnte nicht installiert werden."
    hole() { curl -fsSL --retry 3 --connect-timeout 20 -c "$JAR" -b "$JAR" -o "$2" "$1"; }
  else
    fehler "Weder curl noch wget gefunden. Installiere eines davon (zum Beispiel: sudo apt-get install curl)."
  fi
fi

TMP="$(mktemp -d)" || fehler "Kein temporärer Ordner möglich."
trap 'rm -rf "$TMP"' EXIT
JAR="$TMP/cookies.txt"
DATEI="$TMP/serverpanel.py"
SEITE="$TMP/seite.html"

if [ -n "${SP_URL:-}" ]; then
  URL="$SP_URL"
else
  case "$DRIVE_ID" in
    HIER-*|"") fehler "In dieser Datei fehlt noch die Drive-Datei-ID (Zeile DRIVE_ID=…)." ;;
  esac
  URL="https://drive.google.com/uc?export=download&id=${DRIVE_ID}"
fi

info "Lade ServerPanel herunter …"
hole "$URL" "$DATEI" || fehler "Der Download hat nicht geklappt. Ist der Link für „Jeder mit dem Link“ freigegeben, und hast du Internet?"

# Bei größeren Dateien schiebt Google eine Bestätigungsseite dazwischen: dann den Bestätigungslink nehmen
if head -c 400 "$DATEI" | grep -qi "<html"; then
  cp "$DATEI" "$SEITE"
  ID="$(grep -o 'name="id" value="[^"]*"' "$SEITE" | head -1 | sed 's/.*value="//;s/"$//')"
  CONF="$(grep -o 'name="confirm" value="[^"]*"' "$SEITE" | head -1 | sed 's/.*value="//;s/"$//')"
  UUID="$(grep -o 'name="uuid" value="[^"]*"' "$SEITE" | head -1 | sed 's/.*value="//;s/"$//')"
  if [ -n "$ID" ] && [ -n "$CONF" ]; then
    hole "https://drive.usercontent.google.com/download?export=download&id=${ID}&confirm=${CONF}${UUID:+&uuid=$UUID}" "$DATEI" \
      || fehler "Der Download hat nicht geklappt."
  fi
fi

# Ist es wirklich das ServerPanel (und nicht eine Fehlerseite)?
if head -c 400 "$DATEI" | grep -qi "<html" || ! head -c 600 "$DATEI" | grep -q "ServerPanel"; then
  fehler "Die geladene Datei ist nicht das ServerPanel. Prüfe die Freigabe des Drive-Links („Jeder mit dem Link“) und die Datei-ID."
fi
python3 -c "import ast,sys; ast.parse(open(sys.argv[1], encoding='utf-8').read())" "$DATEI" 2>/dev/null \
  || fehler "Die Datei ist beschädigt (unvollständig geladen). Bitte noch einmal versuchen."

if [ -n "$SHA256" ]; then
  GOT="$(sha256sum "$DATEI" | cut -d' ' -f1)"
  [ "$GOT" = "$SHA256" ] || fehler "Die Prüfsumme stimmt nicht. Erwartet $SHA256, bekommen $GOT. Es wird nichts installiert."
  info "Prüfsumme stimmt."
fi

GROESSE="$(wc -c < "$DATEI" | tr -d ' ')"
info "Geladen: $((GROESSE / 1024)) KB, Datei ist in Ordnung."

if [ "$NUR_LADEN" = 1 ]; then
  cp "$DATEI" ./serverpanel.py && info "Gespeichert als ./serverpanel.py (nichts installiert)."
  exit 0
fi

info "Richte ein …"
python3 "$DATEI" || fehler "Die Einrichtung ist fehlgeschlagen."

IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
echo
echo "  Fertig. Öffne im Browser:   http://${IP:-DEINE-SERVER-IP}:8080"
echo "  Anmelden mit deinem normalen Linux-Benutzer."
echo
