# Datei: py/protokoll.py
# Protokoll (Audit-Log): wer hat wann was im ServerPanel getan; schreibt auch das Betriebsprotokoll.

# ---------------------------------------------------------------- Protokoll
panel_log = collections.deque(maxlen=300)      # Aktivitäten (Anmeldungen, Änderungen)
backup_log = collections.deque(maxlen=400)     # Backup-Protokoll
_log_lock = threading.Lock()


def _write(line):
    try:
        os.makedirs(DATA, exist_ok=True)
        with open(LOG_FILE, "a") as f:
            f.write(line + "\n")
    except OSError:
        pass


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


