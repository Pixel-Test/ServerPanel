#!/usr/bin/env python3
"""
ServerPanel - Verwaltung für deinen Debian-Server in einer einzigen Datei.

  Startseite (Auslastung, Strom mit Öko-Modus, Temperatur, Netzwerk, Überwachung) · Backup und Wiederherstellung ·
  Festplatten (Gesundheit, Schlafmodus, Klonen auf eine neue Platte) · Benutzer und Rechte · Dateien und Rechte ·
  Dienste und Autostart · Server (Neustart, Telegram-Meldungen)

Installieren und Aktualisieren:   sudo python3 serverpanel.py
Deinstallieren:                   sudo python3 serverpanel.py uninstall

Anmelden kannst du dich mit deinem normalen Linux-Benutzer.
Nur Python 3 nötig. Kleine Hilfsprogramme (zum Beispiel für die Festplatten-Gesundheit) richtet das Panel bei Bedarf selbst ein.
"""
import atexit, base64, collections, ctypes, ctypes.util, errno, fnmatch, glob, grp, hashlib, heapq, hmac, json
import ipaddress, os, pwd, re, secrets, shlex, shutil, signal, socket, stat, statistics, subprocess, sys, tempfile, threading, time, types, zipfile, zlib
from datetime import datetime, timezone as _tz
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, quote

VERSION = "1.2"
RELEASE = 2026110207                                       # laufende Nummer jeder Lieferung (wird bei jeder neuen Version um 1 erhöht): so erkennt das Selbst-Update, welche Datei die neuere ist
try:                                                      # Versionscode = Anfang der SHA-256 dieser Datei (ändert sich bei jeder Änderung von selbst, passt zu `sha256sum serverpanel.py`)
    with open(os.path.abspath(__file__), "rb") as _f:
        BUILD = hashlib.sha256(_f.read()).hexdigest()[:8]
except OSError:
    BUILD = "unbekannt"
VERSION_FULL = f"{VERSION}-{BUILD}"
PORT = int(os.environ.get("SERVERPANEL_PORT", "8080"))
SERVICE_DIR = "/var/lib/serverpanel"
INSTALL_PATH = "/usr/local/bin/serverpanel"
UNIT_NAME = "serverpanel.service"
DATA = os.environ.get("SERVERPANEL_DIR") or SERVICE_DIR
CONFIG_FILE = os.path.join(DATA, "config.json")
LOG_FILE = os.path.join(DATA, "panel.log")
SESSION_SECONDS = 8 * 3600


class ApiError(Exception):
    def __init__(self, msg, code=400):
        super().__init__(msg)
        self.msg, self.code = msg, code


def run(cmd, inp=None, timeout=60, cwd=None):
    """Programm ohne Shell starten (kein Injection-Risiko). -> (rc, stdout, stderr)"""
    try:
        p = subprocess.run(cmd, input=inp, capture_output=True, text=True, timeout=timeout, cwd=cwd)
        return p.returncode, p.stdout, p.stderr
    except FileNotFoundError:
        return 127, "", f"Programm {cmd[0]} nicht gefunden"
    except subprocess.TimeoutExpired:
        return 124, "", "Zeitüberschreitung"


def need(cmd, inp=None, timeout=60):
    rc, out, err = run(cmd, inp, timeout)
    if rc != 0:
        raise ApiError((err or out).strip().splitlines()[-1] if (err or out).strip() else f"Fehler ({rc})")
    return out


