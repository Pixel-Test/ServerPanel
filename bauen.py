#!/usr/bin/env python3
"""Setzt serverpanel.py aus den Dateien in src/ zusammen.

Aufruf:   python bauen.py              baut serverpanel.py
          python bauen.py --pruefen    baut nichts, meldet nur, ob serverpanel.py zu src/ passt
          python bauen.py --trotzdem   überschreibt serverpanel.py, auch wenn sie direkt geändert wurde

Geändert wird nur in src/. Die Reihenfolge steht in src/reihenfolge.txt.
"""
import ast, hashlib, os, sys

HIER = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HIER, "src")
ZIEL = os.path.join(HIER, "serverpanel.py")
STAND = os.path.join(SRC, ".gebaut")          # Prüfsumme der zuletzt gebauten serverpanel.py
MARKE = b"@@SEITE@@"


def lesen(pfad):
    with open(pfad, "rb") as f:
        return f.read()


def liste():
    """(Python-Dateien, Oberflächen-Dateien) aus reihenfolge.txt."""
    teile, jetzt = {"[python]": [], "[seite]": []}, None
    for zeile in lesen(os.path.join(SRC, "reihenfolge.txt")).decode("utf-8").splitlines():
        z = zeile.strip()
        if not z or z.startswith("#"):
            continue
        if z in teile:
            jetzt = teile[z]
        elif jetzt is None:
            sys.exit(f"reihenfolge.txt: '{z}' steht vor [python] oder [seite].")
        else:
            jetzt.append(z)
    py, web = teile["[python]"], teile["[seite]"]
    alle = py + web
    doppelt = sorted({n for n in alle if alle.count(n) > 1})
    if doppelt:
        sys.exit(f"reihenfolge.txt: doppelt eingetragen: {', '.join(doppelt)}")
    da = {os.path.relpath(os.path.join(w, n), SRC).replace(os.sep, "/")
          for w, _, namen in os.walk(SRC) for n in namen if n.endswith((".py", ".js", ".css", ".html"))}
    if set(alle) - da:
        sys.exit(f"Diese Dateien stehen in reihenfolge.txt, fehlen aber: {', '.join(sorted(set(alle) - da))}")
    if da - set(alle):
        sys.exit(f"Diese Dateien liegen in src/, stehen aber nicht in reihenfolge.txt: {', '.join(sorted(da - set(alle)))}")
    return py, web


def zusammensetzen():
    """Der Inhalt, den serverpanel.py haben soll."""
    py, web = liste()

    def teil(name):
        d = lesen(os.path.join(SRC, name)).replace(b"\r\n", b"\n")
        if d and not d.endswith(b"\n"):
            d += b"\n"
        return d

    seite = b"".join(teil(n) for n in web)
    if b'"""' in seite:
        sys.exit('In der Oberfläche (src/web/) darf nirgends """ stehen.')
    code = b"".join(teil(n) for n in py)
    if code.count(MARKE) != 1:
        sys.exit("Die Marke @@SEITE@@ muss genau einmal vorkommen (src/py/seite.py).")
    code = code.replace(MARKE, seite)
    try:
        ast.parse(code.decode("utf-8"))
    except SyntaxError as e:
        sys.exit(f"Der Code hat einen Fehler (Zeile {e.lineno} der zusammengesetzten Datei): {e.msg}\n  {(e.text or '').strip()}")
    return code


def direkt_geaendert(neu):
    """Wurde serverpanel.py an src/ vorbei geändert?"""
    if not os.path.exists(ZIEL):
        return False
    jetzt = lesen(ZIEL)
    if jetzt == neu:
        return False
    alt = lesen(STAND).decode().strip() if os.path.exists(STAND) else ""
    return hashlib.sha256(jetzt).hexdigest() != alt


def pruefe_direkt(neu):
    if direkt_geaendert(neu) and "--trotzdem" not in sys.argv:
        sys.exit("serverpanel.py wurde direkt geändert. Beim Bauen ginge das verloren.\n"
                 "  Übertrage die Änderung nach src/ (dann: python bauen.py --trotzdem). Nichts wurde geändert.")


def schreiben(neu):
    with open(ZIEL, "wb") as f:
        f.write(neu)
    with open(STAND, "wb") as f:
        f.write(hashlib.sha256(neu).hexdigest().encode() + b"\n")


if __name__ == "__main__":
    neu = zusammensetzen()
    if "--pruefen" in sys.argv:
        gleich = os.path.exists(ZIEL) and lesen(ZIEL) == neu
        print("serverpanel.py passt zu src/." if gleich else "serverpanel.py passt NICHT zu src/.")
        sys.exit(0 if gleich else 1)
    pruefe_direkt(neu)
    schreiben(neu)
    zeilen = neu.count(b"\n")
    print(f"serverpanel.py gebaut ({zeilen} Zeilen).")
