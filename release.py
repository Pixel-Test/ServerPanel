#!/usr/bin/env python3
"""Bereitet ein GitHub-Release vor: kopiert die gebaute serverpanel.py nach release/ und schreibt SHA256SUMS dazu.

    python3 bauen.py && python3 release.py

Das Skript legt KEIN Release an und lädt nichts hoch. Es zeigt am Ende den Befehl dafür.
Wichtig: Beide Dateien (serverpanel.py und SHA256SUMS) müssen im Release liegen. Installer und Selbst-Update
holen sie über .../releases/latest/download/ und installieren nur, wenn die Prüfsumme passt.
"""
import hashlib, os, re, shutil, sys

hier = os.path.dirname(os.path.abspath(__file__))
quelle = os.path.join(hier, "serverpanel.py")
ziel = os.path.join(hier, "release")
if not os.path.exists(quelle):
    sys.exit("serverpanel.py fehlt. Erst bauen: python3 bauen.py")
daten = open(quelle, "rb").read()
m = re.search(rb"^RELEASE = (\d{8,12})\b", daten, re.M)
if not m or b"def serve(" not in daten:
    sys.exit("Das ist keine gültige ServerPanel-Datei.")
os.makedirs(ziel, exist_ok=True)
shutil.copyfile(quelle, os.path.join(ziel, "serverpanel.py"))
summe = hashlib.sha256(daten).hexdigest()
with open(os.path.join(ziel, "SHA256SUMS"), "w", encoding="utf-8") as f:
    f.write(f"{summe}  serverpanel.py\n")
nr = m.group(1).decode()
print(f"Release-Dateien in {ziel}:\n  serverpanel.py  (Nr. {nr})\n  SHA256SUMS      {summe}")
print(f"\nRelease anlegen (macht dieses Skript nicht):\n  gh release create v{nr} release/serverpanel.py release/SHA256SUMS --title \"ServerPanel {nr}\" --latest")
