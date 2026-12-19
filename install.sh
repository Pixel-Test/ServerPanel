#!/usr/bin/env bash
# ServerPanel installieren: lädt immer die NEUESTE Version aus dem GitHub-Release, prüft die SHA-256-Prüfsumme
# (Datei SHA256SUMS derselben Release) und richtet sie dann ein.
#
#   curl -fsSL https://raw.githubusercontent.com/Pixel-Test/ServerPanel/main/install.sh | sudo bash
#   (oder mit der Datei:)  sudo bash install.sh
#
# Das geht nur, wenn das GitHub-Repository öffentlich ist und eine Release existiert.
#
# Aktualisieren: denselben Befehl noch einmal ausführen (er nimmt wieder die neueste Version).
# Deinstallieren: sudo python3 /usr/local/bin/serverpanel uninstall
#
# Andere Quelle (zum Beispiel ein Fork oder ein Test):
#   sudo SP_REPO="besitzer/projekt" bash install.sh
#   sudo SP_URL="https://…/serverpanel.py" SHA256="…" bash install.sh
# Nur laden und prüfen, nichts einrichten:
#   bash install.sh --nur-laden
# Sprache gleich vorgeben (sonst wird gefragt; Standard Deutsch):  sudo bash install.sh --lang en   (oder SERVERPANEL_LANG=en)

# Das GitHub-Repository, dessen neueste Release geladen wird
REPO="Pixel-Test/ServerPanel"

# Optional: SHA-256 fest vorgeben (zum Beispiel zusammen mit SP_URL). Ist sie gesetzt, wird nur installiert, wenn sie passt.
SHA256="${SHA256:-}"

set -u
NUR_LADEN=0
LANGWAHL="${SERVERPANEL_LANG:-}"
while [ $# -gt 0 ]; do
  case "$1" in
    --nur-laden|--download-only) NUR_LADEN=1 ;;
    --lang) shift; LANGWAHL="${1:-}" ;;
    --lang=*) LANGWAHL="${1#--lang=}" ;;
  esac
  shift
done

# Sprache / Language: erst --lang oder SERVERPANEL_LANG, sonst Frage im Terminal (Standard Deutsch)
case "$LANGWAHL" in
  en|EN|english|English) LANGWAHL=en ;;
  de|DE|deutsch|Deutsch) LANGWAHL=de ;;
  *)
    LANGWAHL=de
    if (: </dev/tty) 2>/dev/null; then
      echo
      echo "  Sprache / Language:"
      echo "    1) Deutsch (Standard)"
      echo "    2) English"
      printf "  > [1/2]: "
      read -r ANTWORT </dev/tty || ANTWORT=""
      case "$ANTWORT" in 2|en|EN|e|E|english|English) LANGWAHL=en ;; esac
    fi
    ;;
esac
export SERVERPANEL_LANG="$LANGWAHL"
# t "deutscher Text" "English text"
t() { if [ "$LANGWAHL" = en ]; then printf '%s' "$2"; else printf '%s' "$1"; fi; }

fehler() { echo; echo "  $(t Fehler Error): $*" >&2; echo; exit 1; }
info()   { echo "  $*"; }

echo
info "$(t "ServerPanel wird installiert" "Installing ServerPanel")"
echo

if [ "$NUR_LADEN" = 0 ] && [ "$(id -u)" -ne 0 ]; then
  fehler "$(t "Bitte als Administrator starten:   sudo bash install.sh" "Please run as administrator:   sudo bash install.sh")"
fi

command -v python3 >/dev/null 2>&1 || {
  if [ "$NUR_LADEN" = 0 ] && command -v apt-get >/dev/null 2>&1; then
    info "$(t "Python 3 fehlt, wird installiert …" "Python 3 is missing, installing it …")"
    apt-get update -qq && apt-get install -y -qq python3 || fehler "$(t "Python 3 konnte nicht installiert werden." "Python 3 could not be installed.")"
  else
    fehler "$(t "Python 3 fehlt. Installiere es zuerst (zum Beispiel: sudo apt-get install python3)." "Python 3 is missing. Install it first (for example: sudo apt-get install python3).")"
  fi
}

TMP="$(mktemp -d)" || fehler "$(t "Kein temporärer Ordner möglich." "Could not create a temporary folder.")"
trap 'rm -rf "$TMP"' EXIT
DATEI="$TMP/serverpanel.py"

# Python lädt: entweder eine feste Adresse (SP_URL), die neueste GitHub-Release (mit Prüfsumme)
info "$(t "Suche die neueste Version …" "Looking for the latest version …")"
SP_REPO="${SP_REPO:-$REPO}" python3 - "$DATEI" <<'PY'
import hashlib, os, re, sys, urllib.request
out = sys.argv[1]
def get(url, limit=9 * 1024 * 1024):
    rq = urllib.request.Request(url, headers={"User-Agent": "ServerPanel-Installer"})
    with urllib.request.urlopen(rq, timeout=60) as r:
        return r.read(limit)
def pruefen(data):
    """-> Release-Nummer oder 0, wenn es nicht das ServerPanel ist"""
    if not 100_000 <= len(data) <= 8 * 1024 * 1024 or data.lstrip()[:1] == b"<":
        return 0
    m = re.search(rb"^RELEASE = (\d{8,12})\b", data, re.M)
    try:
        compile(data.decode("utf-8"), "serverpanel", "exec")
    except (UnicodeDecodeError, SyntaxError, ValueError):
        return 0
    return int(m.group(1)) if m and b"ServerPanel" in data and b"def serve(" in data else 0
EN = os.environ.get("SERVERPANEL_LANG") == "en"
def T(de, en):
    return en if EN else de
def fail(msg):
    print(T("FEHLER:", "ERROR:") + msg); sys.exit(1)
def github(repo):
    """Neueste Release laden und gegen SHA256SUMS prüfen -> (Name, Daten)"""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}", repo):
        fail(T("SP_REPO muss die Form besitzer/projekt haben.", "SP_REPO must look like owner/project."))
    base = "https://github.com/" + repo + "/releases/latest/download/"
    data = get(base + "serverpanel.py")
    sums = get(base + "SHA256SUMS", 64 * 1024).decode("utf-8", "replace")
    want = ""
    for line in sums.splitlines():
        m = re.fullmatch(r"([0-9a-fA-F]{64}) [ *]?(\S+)", line.strip())
        if m and m.group(2) == "serverpanel.py":
            want = m.group(1).lower()
    if not want:
        fail(T("In der GitHub-Release fehlt die Prüfsumme (SHA256SUMS). Es wird nichts installiert.", "The GitHub release has no checksum (SHA256SUMS). Nothing will be installed."))
    if hashlib.sha256(data).hexdigest() != want:
        fail(T("Die Prüfsumme der GitHub-Datei stimmt nicht. Es wird nichts installiert.", "The checksum of the GitHub file does not match. Nothing will be installed."))
    return T("GitHub-Release " + repo + ", Prüfsumme geprüft", "GitHub release " + repo + ", checksum verified"), data
try:
    url = os.environ.get("SP_URL")
    if url:
        name, best = T("Adresse ", "Address ") + url, get(url)
    else:
        try:
            name, best = github(os.environ["SP_REPO"])
        except OSError as e:
            fail(T("Keine GitHub-Release erreichbar (", "No GitHub release reachable (") + str(e)[:60] + T("). Das Repository muss öffentlich sein und eine Release haben.", "). The repository must be public and have a release."))
    if not pruefen(best):
        fail(T("Die geladene Datei ist nicht das ServerPanel (oder unvollständig).", "The downloaded file is not ServerPanel (or is incomplete)."))
    open(out, "wb").write(best)
    print("OK:" + name + " (Release " + str(pruefen(best)) + ")")
except OSError as e:
    fail(T("Der Download hat nicht geklappt (", "The download failed (") + str(e)[:80] + T("). Hast du Internet?", "). Do you have internet?"))
PY
RC=$?
if [ $RC -ne 0 ]; then
  fehler "$(t "Es konnte keine gültige Version geladen werden. Das steht oben in der Zeile mit FEHLER." "No valid version could be downloaded. See the line starting with ERROR above.")"
fi

if [ -n "$SHA256" ]; then
  GOT="$(sha256sum "$DATEI" | cut -d' ' -f1)"
  [ "$GOT" = "$SHA256" ] || fehler "$(t "Die Prüfsumme stimmt nicht. Erwartet $SHA256, bekommen $GOT. Es wird nichts installiert." "The checksum does not match. Expected $SHA256, got $GOT. Nothing will be installed.")"
  info "$(t "Prüfsumme stimmt." "Checksum matches.")"
fi

GROESSE="$(wc -c < "$DATEI" | tr -d ' ')"
info "$(t "Geladen: $((GROESSE / 1024)) KB, Datei ist in Ordnung." "Downloaded: $((GROESSE / 1024)) KB, file is fine.")"

if [ "$NUR_LADEN" = 1 ]; then
  cp "$DATEI" ./serverpanel.py && info "$(t "Gespeichert als ./serverpanel.py (nichts installiert)." "Saved as ./serverpanel.py (nothing installed).")"
  exit 0
fi

info "$(t "Richte ein …" "Setting up …")"
if (: </dev/tty) 2>/dev/null; then python3 "$DATEI" </dev/tty; else python3 "$DATEI"; fi || fehler "$(t "Die Einrichtung ist fehlgeschlagen." "The setup failed.")"

IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
echo
info "$(t "Fertig. Öffne im Browser:" "Done. Open in your browser:")   http://${IP:-$(t DEINE-SERVER-IP YOUR-SERVER-IP)}:8080"
info "$(t "Anmelden mit deinem normalen Linux-Benutzer." "Log in with your normal Linux user.")"
echo
