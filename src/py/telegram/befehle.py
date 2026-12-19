# Datei: py/telegram/befehle.py
# Telegram, Befehle: eigene Befehle und Statusabfragen, die man dem Bot schicken kann.

# ================================================================ BEFEHLE per Telegram
CMD_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
CMD_RESERVED = {"start", "hilfe", "help", "status", "backup", "ja", "nein", "yes", "no", "stop"}
CMD_MAX = 30
CMD_TIMEOUT = int(os.environ.get("SERVERPANEL_CMD_TIMEOUT", "120"))
tg_pending = {}                       # chat -> (befehlsname, gültig bis)
tg_cmd_last = [0.0]


CMD_UNIT = r"[A-Za-z0-9][A-Za-z0-9@._-]{0,60}"
CMD_ALLOW = {                         # erlaubte Programme und die einzig erlaubten Argumente (Muster)
    "systemctl": rf"(restart|start|stop|reload|status|is-active) {CMD_UNIT}|reboot",
    "service": rf"{CMD_UNIT} (restart|start|stop|status)",
    "journalctl": rf"(-u {CMD_UNIT} )?(-n [0-9]{{1,4}} )?--no-pager",
    "df": r"(-h)?", "free": r"(-h|-m)?", "uptime": r"", "reboot": r"", "shutdown": r"(-r|-h|-P) now",
    "apt": r"(update|list --upgradable)", "apt-get": r"update|upgrade -y|-y upgrade",
    "ping": r"-c [1-9] [A-Za-z0-9][A-Za-z0-9.:-]{0,100}",
}
CMD_BAD = re.compile(r"[;|`$<>\\\n\r(){}*?~!\"'#]|&&&|(?<!&)&(?!&)")
CMD_HINT = "Erlaubt sind nur Befehle aus dieser Liste, ohne Sonderzeichen: " + ", ".join(sorted(CMD_ALLOW)) + ". Mehrere Befehle lassen sich mit && verbinden (höchstens 3). Beispiel: systemctl restart nginx"


def cmd_parse(cmd):
    """Zerlegt einen Befehl in Argumentlisten (ohne Shell) und prüft ihn gegen die Liste erlaubter Befehle."""
    cmd = str(cmd).strip()
    if CMD_BAD.search(cmd):
        raise ApiError("Der Befehl enthält Sonderzeichen, die nicht erlaubt sind. " + CMD_HINT)
    parts = [x.strip() for x in cmd.split("&&")]
    if not 1 <= len(parts) <= 3 or not all(parts):
        raise ApiError("Der Befehl ist leer oder hat mehr als 3 Teile. " + CMD_HINT)
    out = []
    for part in parts:
        prog, _, args = " ".join(part.split()).partition(" ")
        pat = CMD_ALLOW.get(prog)
        if pat is None or not re.fullmatch(pat, args):
            raise ApiError(f"„{part[:60]}“ ist nicht erlaubt. " + CMD_HINT)
        path = shutil.which(prog, path="/usr/sbin:/usr/bin:/sbin:/bin")
        if not path:
            raise ApiError(f"„{prog}“ ist auf diesem Server nicht installiert.")
        out.append([path] + args.split())
    return out


def cmd_clean(it):
    if not isinstance(it, dict):
        raise ApiError("Ungültiger Befehl.")
    name = str(it.get("name", "")).strip().lstrip("/").lower()
    if not CMD_RE.match(name):
        raise ApiError("Der Name darf nur Kleinbuchstaben, Ziffern und _ enthalten, mit einem Buchstaben beginnen und höchstens 32 Zeichen haben.")
    if name in CMD_RESERVED:
        raise ApiError(f"„/{name}“ ist schon vom ServerPanel belegt. Bitte wähle einen anderen Namen.")
    cmd = str(it.get("cmd", "")).strip()
    if not cmd or len(cmd) > 500 or "\0" in cmd:
        raise ApiError("Bitte gib den Befehl ein, der ausgeführt werden soll (höchstens 500 Zeichen).")
    cmd_parse(cmd)
    desc = str(it.get("desc", "")).strip()[:60] or "Eigener Befehl"
    if any(ord(c) < 32 for c in desc):
        raise ApiError("Die Beschreibung enthält ungültige Zeichen.")
    return {"name": name, "desc": desc, "cmd": cmd, "confirm": it.get("confirm") is not False}


def cmd_list():
    return [dict(x) for x in (tg_cfg().get("commands") or [])]


def run_user_cmd(cmd):
    """Führt einen vom Administrator angelegten Befehl aus (ohne Shell, nur erlaubte Befehle). -> (Code, Text für die Antwort)"""
    t0 = time.time()
    try:
        steps = cmd_parse(cmd)
    except ApiError as e:
        return 1, "❌ Der Befehl ist nicht mehr erlaubt und wurde nicht ausgeführt. Bitte im Panel neu anlegen. " + e.msg[:200]
    env = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8", "HOME": "/root", "DEBIAN_FRONTEND": "noninteractive"}
    try:
        rc, out = 0, ""
        for argv in steps:
            p = subprocess.run(argv, capture_output=True, text=True, timeout=max(5, CMD_TIMEOUT - (time.time() - t0)), stdin=subprocess.DEVNULL, cwd="/", env=env)
            rc = p.returncode
            out += ((p.stdout or "") + (p.stderr or "")).strip() + "\n"
            if rc != 0:
                break
        out = out.strip()
        head = f"{'✅ Fertig' if rc == 0 else '❌ Fehler (Code ' + str(rc) + ')'} nach {time.time() - t0:.0f} s"
        return rc, head + ("\n\n" + out[-2800:] if out else "\n(keine Ausgabe)")
    except subprocess.TimeoutExpired:
        return 124, f"⏱️ Abgebrochen: Der Befehl brauchte länger als {CMD_TIMEOUT} Sekunden."
    except Exception as e:
        return 1, "❌ Konnte den Befehl nicht starten: " + str(e)[:100]


def bot_status_text():
    s = SAMPLER.snapshot(False) if SAMPLER else {}
    lines = []
    if s:
        mem = s.get("mem") or {}
        ram = mem["used"] / mem["total"] * 100 if mem.get("total") else 0
        lines.append(f"Prozessor {s.get('cpu', 0):.0f} %, Arbeitsspeicher {ram:.0f} %" + (f", Temperatur {s['tmax']:.0f} °C" if s.get("tmax") is not None else ""))
    for d in disk_list():
        if d.get("total"):
            lines.append(f"Festplatte {d['mount']}: {d['used'] / d['total'] * 100:.0f} % voll")
    with power_lock:
        pw, pk = POWER["watts"], POWER["kind"]
    if pw is not None:
        lines.append(f"Stromverbrauch: {'ca. ' if pk == 'estimated' else ''}{pw:.0f} Watt" + (" (Öko-Modus an)" if eco_on() else ""))
    nf = failed_services()
    lines.append("Dienste: alle ok" if not nf else f"Dienste: {nf} gestört")
    w = api_watches(types.SimpleNamespace(sess={"admin": False}))["items"]
    if w:
        bad = [i["name"] for i in w if i["state"] == "bad"]
        lines.append(f"Überwachung: {len(w) - len(bad)} von {len(w)} online" + (" (offline: " + ", ".join(bad) + ")" if bad else ""))
    lb = last["backup"]
    lines.append("Letztes Backup: " + (f"{lb['time']} – {'ok' if lb['ok'] else 'FEHLER'}" if lb.get("time") else "noch keins"))
    return "📊 " + system_info().get("host", "Server") + "\n" + "\n".join(lines)


def bot_help_text():
    cs = cmd_list()
    t = tr("Befehle:") + "\n/status – " + tr("Zustand des Servers") + "\n/backup – " + tr("Backup jetzt starten")
    for c in cs:
        t += f"\n/{c['name']} – {c['desc']}" + (" " + tr("(fragt nach)") if c["confirm"] else "")
    return t


def bot_handle(text, chat_id, user="Telegram"):
    """Verarbeitet eine Nachricht des berechtigten Chats. -> Antworttext (oder None)"""
    text = (text or "").strip()
    if not text.startswith("/"):
        return None
    word = text[1:].split()[0].split("@")[0].lower() if text[1:].split() else ""
    now = time.time()
    if now - tg_cmd_last[0] < 1.0:
        return "Bitte einen Moment warten, dann noch einmal."
    tg_cmd_last[0] = now
    if word in ("start", "hilfe", "help"):
        return bot_help_text()
    if word == "status":
        return bot_status_text()
    if word in ("nein", "no"):
        tg_pending.pop(chat_id, None)
        return "Abgebrochen."
    if word == "backup":
        try:
            api_backup_run(types.SimpleNamespace(user="Telegram-Bot"))
            return "▶️ Backup gestartet. Ich melde mich, wenn es fertig ist."
        except ApiError as e:
            return "❌ " + str(e)
    if word in ("ja", "yes"):
        p = tg_pending.pop(chat_id, None)
        if not p or p[1] < now:
            return "Es wartet nichts auf Bestätigung."
        word = p[0]
        confirmed = True
    else:
        confirmed = False
    c = next((x for x in cmd_list() if x["name"] == word), None)
    if not c:
        return "Diesen Befehl kenne ich nicht. /hilfe zeigt alle Befehle."
    if c["confirm"] and not confirmed:
        tg_pending[chat_id] = (word, now + 60)
        return f"⚠️ „/{word}“ führt aus:\n{c['cmd'][:300]}\n\nWirklich ausführen? Antworte innerhalb von 60 Sekunden mit /ja (oder /nein)."
    audit(user, f"Telegram-Befehl /{word} ausgeführt: {c['cmd'][:120]}")
    threading.Thread(target=lambda: tg_send(run_user_cmd(c["cmd"])[1]), daemon=True).start()
    return f"▶️ /{word} läuft …"


def tg_poller():
    """Holt Nachrichten von Telegram ab. Nur der verbundene Chat darf Befehle geben."""
    offset = None
    while True:
        try:
            c = tg_cfg()
            on = bool(c["enabled"] and c["token"] and c["chat_id"] and c.get("cmds_enabled"))
            if not on:
                offset = None
                time.sleep(2)
                continue
            if offset is None:                         # alte Nachrichten nie nachträglich ausführen
                ok, r = tg_call(c["token"], "getUpdates", {"timeout": 0, "limit": 100})
                offset = (max(u["update_id"] for u in r) + 1) if ok and r else 0
                if not ok:
                    offset = None
                    time.sleep(5)
                    continue
            t0 = time.time()
            ok, r = tg_call(c["token"], "getUpdates", {"offset": offset, "timeout": int(os.environ.get("SERVERPANEL_TG_POLL", "20")), "limit": 20}, timeout=40)
            if not ok:
                time.sleep(5)
                continue
            for u in r or []:
                offset = max(offset, u["update_id"] + 1)
                m = u.get("message") or {}
                chat, frm = m.get("chat") or {}, m.get("from") or {}
                if str(chat.get("id")) != str(c["chat_id"]) or chat.get("type") != "private" or str(frm.get("id", chat.get("id"))) != str(c["chat_id"]):
                    audit("?", "Telegram-Nachricht von unberechtigtem Chat ignoriert")
                    continue
                reply = bot_handle(m.get("text"), str(c["chat_id"]))
                if reply:
                    tg_send(reply)
            if time.time() - t0 < 1:
                time.sleep(1)
        except Exception:
            time.sleep(5)


def api_notify_commands(req):
    b = req.body
    items = b.get("items", [])
    if not isinstance(items, list) or len(items) > CMD_MAX:
        raise ApiError(f"Es sind höchstens {CMD_MAX} Befehle möglich.")
    clean = [cmd_clean(i) for i in items]
    if len({c["name"] for c in clean}) != len(clean):
        raise ApiError("Zwei Befehle haben denselben Namen.")
    enabled = bool(b.get("enabled", False))
    c = tg_cfg()
    if enabled and not (c["token"] and c["chat_id"]):
        raise ApiError("Verbinde zuerst den Bot und den Empfänger.")
    tg_save(commands=clean, cmds_enabled=enabled)
    audit(req.user, f"Telegram-Befehle geändert ({len(clean)} Befehle, {'erlaubt' if enabled else 'gesperrt'})")
    if c["token"]:                                      # Befehlsmenü in Telegram aktualisieren (nicht wichtig, wenn es scheitert)
        menu = [{"command": "status", "description": tr("Zustand des Servers")}, {"command": "backup", "description": tr("Backup jetzt starten")}, {"command": "help" if lang() == "en" else "hilfe", "description": tr("Alle Befehle")}] + [{"command": x["name"], "description": x["desc"]} for x in clean]
        threading.Thread(target=lambda: tg_call(c["token"], "setMyCommands", {"commands": menu if enabled else []}), daemon=True).start()
    return {"ok": True, "count": len(clean)}


def api_notify_cmd_run(req):
    c = next((x for x in cmd_list() if x["name"] == str(req.body.get("name", ""))), None)
    if not c:
        raise ApiError("Diesen Befehl gibt es nicht.")
    audit(req.user, f"Telegram-Befehl /{c['name']} von Hand ausprobiert")
    rc, text = run_user_cmd(c["cmd"])
    return {"ok": rc == 0, "text": text}


