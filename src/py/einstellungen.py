# Datei: py/einstellungen.py
# Einstellungen des ServerPanels: laden, speichern, Vorgabewerte (eine JSON-Datei im Datenordner).

# ---------------------------------------------------------------- Einstellungen
DEFAULTS = {
    "lang": "de",                    # Sprache des Servers (Telegram, Installer) und Vorgabe der Oberfläche: de oder en
    "full_system": True,
    "compression": "none",
    "spindown": {},                  # Festplatte -> Minuten bis zum Ruhemodus (0 = aus)
    "sleep_after_backup": True,
    "sources": ["/home", "/etc"],
    "excludes": ["node_modules", ".cache"],
    "target": "",
    "keep": 7,
    "schedule_enabled": True,
    "schedule_time": "03:00",
    "allow_system_disk": False,
    "last_auto_date": "",
    "telegram": {},                  # Bot-Schlüssel, Empfänger, Ereignisse
    "layout": {},                    # Reihenfolge und ausgeblendete Bausteine der Startseite
    "health": {},                    # Festplatten-Prüfung: {"time": "03:30"} = feste Uhrzeit, leer = automatisch
    "protect_backup": True,          # Backup-Platte aus der nächtlichen Dateisuche (updatedb) ausnehmen, damit sie schlafen darf
    "clones": {},                    # geklonte Platten: Kennung (UUID) der neuen Hauptpartition -> {time, source, ok, ...}
    "watches": [],                   # eigene Wächter der Startseite
    "updates_check": True,           # täglich nach Updates schauen und per Telegram melden
    "fan_seen": {},                  # Lüfter, die schon einmal gedreht haben: Kennung -> höchste Drehzahl (damit ein Lüfter, der vor einem Neustart ausfiel, nicht „unbenutzt“ wirkt)
}
CFG = {}
cfg_lock = threading.RLock()                   # wiederbetretbar: derselbe Ablauf darf die Sperre mehrfach nehmen, ohne sich selbst zu blockieren


def save_config():
    os.makedirs(DATA, exist_ok=True)
    tmp = CONFIG_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(CFG, f, indent=2)
    os.chmod(tmp, 0o600)
    os.replace(tmp, CONFIG_FILE)


def init_config():
    os.makedirs(DATA, exist_ok=True)
    CFG.clear()
    CFG.update(DEFAULTS)
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE) as f:
                CFG.update(json.load(f))
        except (OSError, ValueError):
            pass
    CFG.pop("grid", None)                               # Rest der entfernten Stromnetz-Überwachung


