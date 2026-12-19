# Datei: py/installation.py
# Installation und Start: Einrichten als Dienst (Port-Abfrage bei der ersten Einrichtung), Entfernen,
# Befehlszeile und Einstiegspunkt.

# ================================================================ INSTALLATION
def unit_text(port):
    return f"""[Unit]
Description=ServerPanel (Verwaltung und Backup)
After=network-online.target local-fs.target

[Service]
Environment=SERVERPANEL_DIR={SERVICE_DIR}
Environment=SERVERPANEL_PORT={port}
ExecStart=/usr/bin/python3 {INSTALL_PATH}
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
"""


def _unit_port():
    """Port aus der bisherigen Installation (oder None)."""
    try:
        with open(f"/etc/systemd/system/{UNIT_NAME}") as f:
            m = re.search(r"^Environment=SERVERPANEL_PORT=(\d{1,5})\s*$", f.read(), re.M)
        return int(m.group(1)) if m else None
    except OSError:
        return None


def _port_free(p):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("0.0.0.0", p))
        return True
    except OSError:
        return False
    finally:
        s.close()


def choose_port():
    """Port für das ServerPanel. Vorgabe 8080. Bei der ersten Einrichtung wird gefragt (wenn jemand am Terminal sitzt), bei Updates bleibt der bisherige.
    Später ändern:  sudo python3 serverpanel.py --port 9000"""
    args, want = sys.argv[1:], None
    for i, a in enumerate(args):
        if a == "--port" and i + 1 < len(args):
            want = args[i + 1]
        elif a.startswith("--port="):
            want = a[7:]
    if want is None and os.environ.get("SERVERPANEL_PORT"):
        want = os.environ["SERVERPANEL_PORT"]
    cur = _unit_port()
    if want is not None:
        if not (want.isdigit() and 1 <= int(want) <= 65535):
            sys.exit("\n  " + tr("Ungültiger Port. Erlaubt ist eine Zahl von 1 bis 65535, zum Beispiel: sudo python3 serverpanel.py --port 9000") + "\n")
        p = int(want)
        if p != cur and not _port_free(p):
            sys.exit("\n  " + tr(f"Der Port {p} wird schon von einem anderen Programm benutzt. Nimm einen anderen.") + "\n")
        return p
    if cur:
        return cur                                          # Update: der Port bleibt, wie er war
    if os.path.exists(f"/etc/systemd/system/{UNIT_NAME}"):
        return 8080                                         # Update einer älteren Installation (ohne gespeicherten Port)
    src = None
    try:
        src = sys.stdin if sys.stdin.isatty() else open("/dev/tty")        # auch bei „curl … | sudo bash“ gibt es oft noch das Terminal
    except OSError:
        return 8080                                         # niemand zum Fragen da (zum Beispiel automatische Installation)
    print("\n  " + tr("Auf welchem Port soll das ServerPanel erreichbar sein?"))
    print("  " + tr("(Eine Zahl von 1 bis 65535. Einfach Enter drücken für 8080. Später änderbar mit: sudo python3 serverpanel.py --port 9000)"))
    for _ in range(8):
        print("  Port [8080]: ", end="", flush=True)
        line = src.readline()
        if not line:
            break
        t = line.strip() or "8080"
        if not (t.isdigit() and 1 <= int(t) <= 65535):
            print("  " + tr("Das ist keine gültige Portnummer."))
            continue
        if not _port_free(int(t)):
            print("  " + tr(f"Der Port {t} wird schon von einem anderen Programm benutzt. Bitte einen anderen wählen."))
            continue
        return int(t)
    return 8080


def server_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return (run(["hostname", "-I"])[1].split() or ["SERVER-IP"])[0]


def _arg_value(name):
    args = sys.argv[1:]
    for i, a in enumerate(args):
        if a == name and i + 1 < len(args):
            return args[i + 1]
        if a.startswith(name + "="):
            return a[len(name) + 1:]
    return None


def _tty_input():
    try:
        return sys.stdin if sys.stdin.isatty() else open("/dev/tty")
    except OSError:
        return None


def choose_language():
    """Sprache des Servers: --lang de|en oder SERVERPANEL_LANG, sonst die schon gespeicherte (Update), sonst Frage am Terminal (Vorgabe Deutsch).
    Wird in die Einstellungen geschrieben; in der Oberfläche lässt sie sich später umstellen."""
    global LANG_OVERRIDE
    want = (_arg_value("--lang") or os.environ.get("SERVERPANEL_LANG") or "").strip().lower()[:2]
    if want and want not in LANGS:
        sys.exit("\n  Ungültige Sprache / Invalid language. --lang de | --lang en\n")
    path = os.path.join(SERVICE_DIR, "config.json")
    try:
        with open(path) as f:
            cfg = json.load(f)
        if not isinstance(cfg, dict):
            cfg = {}
    except (OSError, ValueError):
        cfg = {}
    choice = want or (cfg.get("lang") if cfg.get("lang") in LANGS else "")
    if not choice:
        choice = "de"
        src = _tty_input()
        if src:
            print("\n  Sprache / Language:\n    1) Deutsch\n    2) English")
            for _ in range(5):
                print("  Auswahl / Choice [1]: ", end="", flush=True)
                line = src.readline()
                if not line:
                    break
                t = line.strip().lower()
                if t in ("", "1", "de", "d"):
                    break
                if t in ("2", "en", "e"):
                    choice = "en"
                    break
    LANG_OVERRIDE = choice
    if cfg.get("lang") != choice:
        os.makedirs(SERVICE_DIR, exist_ok=True)
        os.chmod(SERVICE_DIR, 0o700)
        cfg["lang"] = choice
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(cfg, f, indent=2)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)


def install():
    global PORT
    choose_language()
    PORT = choose_port()
    print("\n  " + tr("ServerPanel wird eingerichtet …"))
    if not shutil.which("hdparm"):                      # für den Ruhemodus drehender Festplatten (kein Problem, wenn es nicht klappt)
        run(["apt-get", "install", "-y", "hdparm"], timeout=180)
    shutil.copy(os.path.abspath(__file__), INSTALL_PATH)
    os.chmod(INSTALL_PATH, 0o755)
    os.makedirs(SERVICE_DIR, exist_ok=True)
    os.chmod(SERVICE_DIR, 0o700)
    with open(f"/etc/systemd/system/{UNIT_NAME}", "w") as f:
        f.write(unit_text(PORT))
    for c in (["daemon-reload"], ["enable", UNIT_NAME], ["restart", UNIT_NAME]):
        rc, out, err = run(["systemctl"] + c)
        if rc != 0:
            sys.exit("\n  " + tr(f"Fehler bei 'systemctl {' '.join(c)}': {(err or out).strip()}") + "\n")
    ok = False
    for _ in range(20):
        time.sleep(0.5)
        try:
            socket.create_connection(("127.0.0.1", PORT), 1).close()
            ok = True
            break
        except OSError:
            pass
    admins = [u["name"] for u in _human_users() if u["sudo"] and not u["locked"] and u["can_login"]
              and (read_shadow().get(u["name"], ["", "!"])[1][:1] not in ("!", "*", ""))]
    ip = server_ip()
    print(f"""
  ┌─────────────────────────────────────────────────────┐
  │  {tr('Fertig! ServerPanel läuft.' if ok else 'Startet nicht. Prüfe: journalctl -u serverpanel'):<51}│
  │                                                     │
  │  {tr('Öffne im Browser:') + '  http://' + ip + ':' + str(PORT):<51}│
  │                                                     │
  │  {tr('Anmelden mit deinem normalen Linux-Benutzer.'):<51}│
  └─────────────────────────────────────────────────────┘""")
    if admins:
        print("  " + tr(f"Administratoren, die sich anmelden können: {', '.join(admins)}") + "\n")
    else:
        print("  " + tr("ACHTUNG: Es gibt keinen Benutzer mit Passwort und sudo-Rechten.") + "\n  "
              + tr("Lege einen an (z.B. adduser max && usermod -aG sudo max) oder gib root ein Passwort (passwd root).") + "\n")


def uninstall():
    for c in (["stop", UNIT_NAME], ["disable", UNIT_NAME]):
        run(["systemctl"] + c)
    for p in (f"/etc/systemd/system/{UNIT_NAME}", INSTALL_PATH, WEB_FRONT):
        try:
            os.remove(p)
        except OSError:
            pass
    if os.path.exists("/usr/sbin/nginx") and run(["systemctl", "is-active", "nginx"])[0] == 0:
        run(["systemctl", "reload", "nginx"])
    run(["systemctl", "daemon-reload"])
    print("\n  " + tr(f"ServerPanel wurde entfernt. Einstellungen bleiben in {SERVICE_DIR} (Backups bleiben auf der Festplatte).") + "\n")


def login_cli():
    """sudo python3 /usr/local/bin/serverpanel anmeldecheck BENUTZER: zeigt, ob und warum die Anmeldung am ServerPanel (nicht) klappt."""
    import getpass
    name = sys.argv[2] if len(sys.argv) > 2 else input("  " + tr("Benutzername:") + " ").strip()
    pw = getpass.getpass("  " + tr("Passwort (wird nicht angezeigt):") + " ")
    ok, why = login_check(name, pw)
    print()
    if ok:
        print("  " + tr(f"Die Anmeldung als „{name}“ klappt.") + " " + (tr("Dieser Benutzer ist Administrator.") if is_admin(name) else tr("Dieser Benutzer ist kein Administrator (Gruppe sudo fehlt), er hat weniger Rechte.")))
    else:
        print("  " + tr(f"Die Anmeldung als „{name}“ klappt NICHT. Grund: {why}").replace(" Grund:", "\n  Grund:").replace(" Reason:", "\n  Reason:"))
    print()


def _cli_lang():
    """Befehlszeile: Sprache aus den gespeicherten Einstellungen (oder --lang / SERVERPANEL_LANG)."""
    global LANG_OVERRIDE
    want = (_arg_value("--lang") or os.environ.get("SERVERPANEL_LANG") or "").strip().lower()[:2]
    if want not in LANGS:
        try:
            with open(os.path.join(SERVICE_DIR, "config.json")) as f:
                want = json.load(f).get("lang")
        except (OSError, ValueError, AttributeError):
            want = None
    LANG_OVERRIDE = want if want in LANGS else None


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg != "serve":
        _cli_lang()
    if arg == "selftest":                                  # wird vor einem Update auf der neuen Datei ausgeführt: sie muss sich laden lassen und vollständig sein
        assert ROUTES and "<script>" in PAGE and RELEASE > 0 and callable(serve) and callable(install)
        print("SELFTEST-OK", VERSION_FULL, RELEASE)
        return
    if arg == "serve" or (os.environ.get("SERVERPANEL_DIR") and arg == ""):
        return serve()
    if os.geteuid() != 0:
        sys.exit("\n  " + tr("Bitte so starten: sudo python3 serverpanel.py") + "\n")
    if arg == "uninstall":
        return uninstall()
    if arg == "anmeldecheck":
        return login_cli()
    install()


