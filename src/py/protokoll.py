# Datei: py/protokoll.py
# Protokoll (Audit-Log): wer hat wann was im ServerPanel getan; schreibt auch das Betriebsprotokoll.

# ---------------------------------------------------------------- Protokoll
panel_log = collections.deque(maxlen=300)      # Aktivitäten (Anmeldungen, Änderungen)
backup_log = collections.deque(maxlen=400)     # Backup-Protokoll
_log_lock = threading.Lock()


LOG_MAX_BYTES = 2_000_000                      # danach wird panel.log zu panel.log.1 (genau eine alte Datei bleibt)
LOG_LINE_RE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)  ([^:]{1,64}): (.*)$")


def _write(line):
    try:
        os.makedirs(DATA, exist_ok=True)
        try:
            if os.path.getsize(LOG_FILE) >= LOG_MAX_BYTES:
                os.replace(LOG_FILE, LOG_FILE + ".1")
        except FileNotFoundError:
            pass
        with open(os.open(LOG_FILE, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600), "a") as f:     # nur root darf mitlesen (Namen, IP-Adressen)
            f.write(line + "\n")
    except OSError:
        pass


def _log_file_lines():                                                          # alte und aktuelle Datei, älteste Zeile zuerst
    for path in (LOG_FILE + ".1", LOG_FILE):
        try:
            with open(path, errors="replace") as f:
                for line in f:
                    yield line.rstrip("\n")
        except OSError:
            pass


def load_log():                                                                 # beim Start: den Verlauf von vorher wieder anzeigen
    try:
        os.chmod(LOG_FILE, 0o600)                                               # ältere Versionen haben die Datei für alle lesbar angelegt
    except OSError:
        pass
    old_panel, old_backup = collections.deque(maxlen=panel_log.maxlen), collections.deque(maxlen=backup_log.maxlen)
    for line in _log_file_lines():
        if line.startswith("[backup] "):
            old_backup.append(line[9:])
        elif LOG_LINE_RE.match(line):
            old_panel.append(line)
    with _log_lock:
        for log, old in ((panel_log, old_panel), (backup_log, old_backup)):
            new = list(log)
            log.clear()
            log.extend([*old, *(x for x in new if x not in old)])


def api_verlauf(req):                                                           # Aktivitäten für die Seite Server, neueste zuerst
    with _log_lock:
        found = collections.deque((m.groups() for m in map(LOG_LINE_RE.match, _log_file_lines()) if m), maxlen=2000)
        if not found:
            found = [m.groups() for m in map(LOG_LINE_RE.match, panel_log) if m]
    return {"entries": [list(e) for e in reversed(found)]}


def audit(user, text):
    entry = re.sub(r"[\x00-\x1f\x7f\u2028\u2029]+", " ", f"{user}: {text}")         # Eingaben (z. B. ein Benutzername) dürfen keine eigenen Protokollzeilen erfinden
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {entry}"
    with _log_lock:
        panel_log.append(line)
        _write(line)


def blog(msg):
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
    with _log_lock:
        backup_log.append(line)
        _write("[backup] " + line)


