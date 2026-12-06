#!/usr/bin/env python3
"""Macht aus serverpanel.py eine neue Version zum Installieren.

Aufruf:   python neue_version.py
Was passiert:
  1. Die Release-Nummer (RELEASE = ...) wird um eins erhöht. Das Selbst-Update erkennt daran, dass die Datei neuer ist.
  2. Der Code wird auf Fehler geprüft.
  3. Die Datei wird als versionen/serverpanel-1.2-<Versionscode>.py abgelegt (Versionscode = Anfang der SHA-256 der Datei).
"""
import ast, hashlib, os, re, shutil, sys

HIER = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HIER, "serverpanel.py")
OUT = os.path.join(HIER, "versionen")

with open(SRC, "rb") as f:
    data = f.read()
text = data.decode("utf-8")
m = re.search(r"^RELEASE = (\d+)", text, re.M)
if not m:
    sys.exit("Keine Zeile 'RELEASE = …' in serverpanel.py gefunden.")
neu = str(int(m.group(1)) + 1)
text = text[:m.start(1)] + neu + text[m.end(1):]
try:
    ast.parse(text)
except SyntaxError as e:
    sys.exit(f"Der Code hat einen Fehler (Zeile {e.lineno}): {e.msg}. Nichts wurde geändert.")
with open(SRC, "wb") as f:
    f.write(text.encode("utf-8"))
code = hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]
os.makedirs(OUT, exist_ok=True)
ziel = os.path.join(OUT, f"serverpanel-1.2-{code}.py")
shutil.copyfile(SRC, ziel)
print(f"Release-Nummer: {neu}")
print(f"Versionscode:   {code}")
print(f"Datei:          {ziel}")
