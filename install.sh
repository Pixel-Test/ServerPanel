#!/usr/bin/env bash
# ServerPanel installieren: lädt immer die NEUESTE Version aus dem Google-Drive-Ordner und richtet sie ein.
#
#   sudo bash install.sh
#
# Aktualisieren: denselben Befehl noch einmal ausführen (er nimmt wieder die neueste Version).
# Deinstallieren: sudo python3 /usr/local/bin/serverpanel uninstall
#
# Andere Quelle (zum Beispiel ein eigener Drive-Ordner oder ein Test):
#   sudo SP_FOLDER="ORDNER-ID" bash install.sh
#   sudo SP_URL="https://…/serverpanel.py" bash install.sh
# Nur laden und prüfen, nichts einrichten:
#   bash install.sh --nur-laden

# Der Drive-Ordner, in dem die Versionen liegen (derselbe, den das ServerPanel für seine eigenen Updates benutzt)
FOLDER_ID="1j0DQ__zd4Hozbl1FdIfBYHNnI8mjvef4"

# Optional: SHA-256 der Datei. Ist sie gesetzt, wird nur installiert, wenn sie passt.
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

TMP="$(mktemp -d)" || fehler "Kein temporärer Ordner möglich."
trap 'rm -rf "$TMP"' EXIT
DATEI="$TMP/serverpanel.py"

# Python lädt: entweder eine feste Adresse (SP_URL) oder die neueste Datei „serverpanel….py“ im Drive-Ordner
info "Suche die neueste Version …"
SP_FOLDER="${SP_FOLDER:-$FOLDER_ID}" python3 - "$DATEI" <<'PY'
import hashlib, html, os, re, sys, urllib.request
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
def fail(msg):
    print("FEHLER:" + msg); sys.exit(1)
try:
    url = os.environ.get("SP_URL")
    if url:
        best = get(url)
        if not pruefen(best):
            fail("Die geladene Datei ist nicht das ServerPanel (oder unvollständig). Ist der Link für „Jeder mit dem Link“ freigegeben?")
        name = url
    else:
        fid = os.environ["SP_FOLDER"]
        liste = os.environ.get("SP_LIST_URL", "https://drive.google.com/embeddedfolderview?id={}").format(fid)
        dl = os.environ.get("SP_DL_URL", "https://drive.usercontent.google.com/download?id={}&export=download&confirm=t")
        seite = get(liste, 2 * 1024 * 1024).decode("utf-8", "replace")
        dateien = [(m.group(1), html.unescape(m.group(2)).strip()) for m in re.finditer(r'id="entry-([A-Za-z0-9_-]{20,})".*?flip-entry-title">([^<]+)<', seite, re.S)]
        dateien = [(i, n) for i, n in dateien if re.fullmatch(r"serverpanel[\w.\-]*\.py", n)][:8]
        if not dateien:
            fail("Im Drive-Ordner liegt keine Datei „serverpanel….py“, oder er ist nicht für „Jeder mit dem Link“ freigegeben.")
        best, rel, name = None, 0, ""
        for i, n in dateien:
            try:
                d = get(dl.format(i))
            except OSError:
                continue
            r = pruefen(d)
            if r > rel:
                best, rel, name = d, r, n
        if not best:
            fail("Keine der Dateien im Ordner ist ein gültiges ServerPanel (oder der Download klappt nicht).")
    open(out, "wb").write(best)
    print("OK:" + name + " (Release " + str(pruefen(best)) + ")")
except OSError as e:
    fail("Der Download hat nicht geklappt (" + str(e)[:80] + "). Hast du Internet, und ist der Link freigegeben?")
PY
RC=$?
if [ $RC -ne 0 ]; then
  fehler "Es konnte keine gültige Version geladen werden. Das steht oben in der Zeile mit FEHLER."
fi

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
