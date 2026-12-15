# Datei: py/backup/status.py
# Backup, Status und Einstellungen: Laufwerke finden, nächster Lauf, Zeitplan, Schnappschuss-Liste.

# ---------------------------------------------------------------- Backup: Status & Einstellungen
def find_drives():
    drives, seen = [], set()
    for line in _read("/proc/mounts").splitlines():
        p = line.split()
        if len(p) < 4:
            continue
        dev, mp, fs, opts = p[0], p[1].replace("\\040", " "), p[2], p[3].split(",")
        if not dev.startswith("/dev/") or dev.startswith(("/dev/loop", "/dev/ram")) or dev in seen or "ro" in opts:
            continue
        if fs == "squashfs" or mp == "/" or mp.startswith(("/boot", "/snap", "/var/lib", "/usr", "/home", "/opt", "/proc", "/sys", "/run/credentials")):
            continue
        seen.add(dev)
        try:
            u = shutil.disk_usage(mp)
        except OSError:
            continue
        if u.total < 1 << 28:
            continue
        drives.append({"mount": mp, "device": dev, "fs": fs, "ok": fs in GOOD_FS, "free": u.free, "total": u.total})
    return drives


def next_run(cfg):
    if not cfg["schedule_enabled"] or not cfg["target"]:
        return ""
    now = datetime.now()
    today = now.strftime("%Y-%m-%d")
    if cfg["last_auto_date"] != today and now.strftime("%H:%M") < cfg["schedule_time"]:
        return f"heute um {cfg['schedule_time']} Uhr"
    return f"morgen um {cfg['schedule_time']} Uhr"


def snapshot_infos(target):
    out = []
    for n in list_snapshot_names(target):
        info = {}
        try:
            with open(os.path.join(snapshots_dir(target), n, INFO_NAME)) as f:
                info = json.load(f)
        except (OSError, ValueError):
            pass
        out.append({"name": n, "created": info.get("created"), "files": info.get("files"), "bytes": info.get("bytes"),
                    "new_bytes": info.get("new_bytes"), "sources": info.get("sources", []), "full": bool(info.get("full")), "compression": info.get("compression", "none"), "stored": info.get("stored"), "errors": info.get("errors", 0)})
    return out


_snap_cache = {"target": None, "t": 0.0, "data": []}


def snapshot_infos_cached(target, fresh=False):
    """Die Liste der Backups kommt für die Startseite aus dem Speicher. Sonst würde jedes Öffnen der Startseite die Backup-Platte anfassen
    und aufwecken. Neu gelesen wird nur nach einem Backup/Löschen, auf Wunsch (fresh) oder höchstens alle 6 Stunden."""
    c = _snap_cache
    dev = disk_of_path(target) if target and c["target"] == target and c["t"] else None
    if not fresh and dev and hdd_inferred_asleep(dev):                   # die Backup-Platte schläft wohl: alte Liste zeigen, nicht extra aufwecken
        return c["data"]
    if fresh or c["target"] != target or time.time() - c["t"] > 6 * 3600:
        c.update(target=target, t=time.time(), data=snapshot_infos(target))
    return c["data"]


def snap_cache_clear():
    _snap_cache["t"] = 0.0


def api_backup_status(req):
    with cfg_lock:
        cfg = {k: v for k, v in CFG.items() if k != "last_auto_date"}
        full = dict(CFG)
    tgt = {}
    if cfg["target"]:
        try:
            s = os.statvfs(cfg["target"])
            tgt = {"free": s.f_bavail * s.f_frsize, "total": s.f_blocks * s.f_frsize,
                   "mounted": os.path.isdir(cfg["target"])}
        except OSError:
            tgt = {"mounted": False}
    return {"config": cfg, "job": dict(job), "last": last, "target": tgt, "next": next_run(full),
            "snapshots": snapshot_infos_cached(cfg["target"], req.q1("fresh") == "1" or req.q1("drives") == "1"), "log": list(backup_log)[-150:],
            "drives": find_drives() if req.q1("drives") == "1" else None}


def api_backup_config(req):
    b = req.body
    try:
        sources = [_norm_abs(s) for s in b.get("sources", []) if s.strip()]
        excludes = [e.strip() for e in b.get("excludes", []) if e.strip()]
        keep = int(b.get("keep", 7))
        at = b.get("schedule_time", "03:00")
    except (ApiError, TypeError, ValueError, AttributeError) as e:
        raise ApiError(getattr(e, "msg", None) or "Ungültige Eingabe.")
    full = bool(b.get("full_system"))
    comp = b.get("compression", "none")
    if comp not in COMP_LEVELS:
        raise ApiError("Ungültige Kompression.")
    if not sources and not full:
        raise ApiError("Bitte mindestens einen Ordner zum Sichern auswählen.")
    if not 1 <= keep <= 365:
        raise ApiError("Anzahl Backups: zwischen 1 und 365.")
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", at or ""):
        raise ApiError("Bitte eine gültige Uhrzeit eintragen.")
    target = b.get("target") or ""
    allow = bool(b.get("allow_system_disk"))
    if target:
        target = _norm_abs(target)
        tc = check_target(target, allow)
        if not tc["ok"]:
            raise ApiError(tc["problems"][0])
    with cfg_lock:
        st_before_enabled = bool(CFG.get("target")) and bool(CFG.get("schedule_enabled")) and CFG.get("schedule_time") == at   # war schon so eingestellt
        CFG.update(compression=comp, full_system=full, sources=sorted(set(sources)), excludes=excludes, target=target, keep=keep, schedule_time=at,
                   schedule_enabled=bool(b.get("schedule_enabled")), allow_system_disk=allow)
        if CFG["schedule_enabled"] and not st_before_enabled:   # Zeitplan neu oder geändert
            _now = datetime.now()
            CFG["last_auto_date"] = _now.strftime("%Y-%m-%d") if _now.strftime("%H:%M") >= at else ""   # vorbei: heute nicht sofort loslegen
        save_config()
    threading.Thread(target=protect_backup_apply, daemon=True).start()      # neue Backup-Platte: gleich aus der nächtlichen Dateisuche ausnehmen
    audit(req.user, "Backup-Einstellungen gespeichert")
    return {"ok": True}


def api_backup_auto(req):
    with cfg_lock:
        CFG["schedule_enabled"] = bool(req.body.get("on"))
        save_config()
    audit(req.user, f"Automatisches Backup: {'AN' if CFG['schedule_enabled'] else 'AUS'}")
    return {"ok": True}


def api_backup_run(req):
    with cfg_lock:
        tgt, allow = CFG["target"], CFG["allow_system_disk"]
    if not run_lock.acquire(blocking=False):
        raise ApiError("Es läuft gerade schon ein Backup oder eine Wiederherstellung.")
    try:
        tc = check_target(tgt, allow)
        if not tc["ok"]:
            raise ApiError(tc["problems"][0])
    except BaseException:
        run_lock.release()
        raise
    audit(req.user, "Backup von Hand gestartet")
    job.update(kind="backup", running=True, msg="Backup läuft …", files=0, total=0, started=time.time())
    threading.Thread(target=do_backup, args=("von Hand", True), daemon=True).start()
    time.sleep(0.2)
    return {"ok": True}


def api_backup_check(req):
    t = req.q1("target")
    return check_target(_norm_abs(t), req.q1("allow") == "1") if t else {"ok": False, "problems": ["Kein Ordner."]}


