#!/usr/bin/env python3
"""Macht aus serverpanel.py eine neue Version zum Installieren.

Aufruf:   python neue_version.py
Was passiert:
  0. serverpanel.py wird aus den Dateien in src/ gebaut (siehe bauen.py).
  1. Die Release-Nummer (RELEASE = ..., in src/py/kopf.py) wird um eins erhöht. Das Selbst-Update erkennt daran, dass die Datei neuer ist.
  2. Der Code wird auf Fehler geprüft.
  3. Die Datei wird als versionen/serverpanel-1.2-<Versionscode>.py abgelegt (Versionscode = Anfang der SHA-256 der Datei).
"""
import hashlib, os, re, shutil, sys

import bauen

HIER = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HIER, "serverpanel.py")
OUT = os.path.join(HIER, "versionen")

KOPF = os.path.join(HIER, "src", "py", "kopf.py")

bauen.pruefe_direkt(bauen.zusammensetzen())              # erst prüfen, dann die Nummer erhöhen
alt = bauen.lesen(KOPF)
m = re.search(rb"^RELEASE = (\d+)", alt, re.M)
if not m:
    sys.exit("Keine Zeile 'RELEASE = …' in src/py/kopf.py gefunden.")
neu = str(int(m.group(1)) + 1)
with open(KOPF, "wb") as f:
    f.write(alt[:m.start(1)] + neu.encode() + alt[m.end(1):])
data = bauen.zusammensetzen()
bauen.schreiben(data)
code = hashlib.sha256(data).hexdigest()[:8]
os.makedirs(OUT, exist_ok=True)
ziel = os.path.join(OUT, f"serverpanel-1.2-{code}.py")
shutil.copyfile(SRC, ziel)
print(f"Release-Nummer: {neu}")
print(f"Versionscode:   {code}")
print(f"Datei:          {ziel}")
