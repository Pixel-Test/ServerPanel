# Datei: py/updates.py
# Updates: Systemaktualisierungen (apt) prüfen und einspielen, Hinweis auf nötigen Neustart.

# ================================================================ UPDATES
APT = ["env", "DEBIAN_FRONTEND=noninteractive", "LC_ALL=C", "apt-get"]
UPD = {"running": "", "checked": 0, "pkgs": [], "err": "", "last": None, "tail": []}
upd_lock = threading.Lock()
UPD_INST = re.compile(r"^Inst (\S+) \[([^\]]*)\] \((\S+) ([^)]*)\)")


def apt_ok():
    return bool(shutil.which("apt-get"))


def _vkey(v):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", v) if x]


def reboot_needed():
    """Nach Kernel- oder Systemupdates: läuft noch der alte Kernel, oder verlangt Debian selbst einen Neustart?"""
    if os.path.exists("/var/run/reboot-required"):
        return True
    try:
        running = os.uname().release
        inst = [n[len("vmlinuz-"):] for n in os.listdir("/boot") if n.startswith("vmlinuz-")]
    except OSError:
        return False
    if running not in inst:
        return False
    try:
        return any(_vkey(v) > _vkey(running) for v in inst)
    except TypeError:
        return False


def upd_parse(text):
    """Aus der Ausgabe von „apt-get -s upgrade“: [{name, old, new, security}]."""
    pk = []
    for line in text.splitlines():
        m = UPD_INST.match(line)
        if m:
            pk.append({"name": m.group(1), "old": m.group(2), "new": m.group(3), "security": "security" in m.group(4).lower()})
    return pk


def _apt_msg(out, err):
    t = ((err or "") + "\n" + (out or "")).strip()
    if re.search(r"Could not get lock|Unable to acquire the dpkg|dpkg frontend lock", t):
        return "Gerade läuft schon eine andere Installation auf dem Server. Versuche es in ein paar Minuten noch einmal."
    if re.search(r"Temporary failure resolving|Could not resolve|Failed to fetch|Network is unreachable", t):
        return "Der Server erreicht die Update-Quellen nicht. Ist das Internet da?"
    lines = [l for l in t.splitlines() if l.strip()]
    return (lines[-1] if lines else "Unbekannter Fehler")[:200]


def upd_check(refresh=True):
    """Fragt die Update-Quellen ab (refresh) und merkt sich, was neu ist. Läuft nur einmal gleichzeitig."""
    if not apt_ok():
        return
    if not upd_lock.acquire(blocking=False):
        return
    try:
        UPD.update(running="check", err="")
        if refresh:
            rc, out, err = run(APT + ["update", "-q"], timeout=300)
            if rc != 0:
                UPD["err"] = _apt_msg(out, err)
                return
        rc, out, err = run(APT + ["-s", "upgrade"], timeout=120)
        if rc != 0:
            UPD["err"] = _apt_msg(out, err)
            return
        UPD.update(pkgs=upd_parse(out), checked=int(time.time()))
    finally:
        UPD["running"] = ""
        upd_lock.release()


def upd_install(user):
    """Spielt alle offenen Updates ein („upgrade“: es werden keine Pakete entfernt). Eigene Einstellungen in Konfigurationsdateien bleiben erhalten."""
    if not upd_lock.acquire(blocking=False):
        return
    try:
        UPD.update(running="install", err="", tail=[])
        n = len(UPD["pkgs"])
        rc, out, err = run(APT + ["-y", "-q", "-o", "Dpkg::Options::=--force-confold", "-o", "Dpkg::Options::=--force-confdef", "upgrade"], timeout=3600)
        UPD["tail"] = [l[:200] for l in (out or "").strip().splitlines()[-25:]]
        if rc != 0:
            UPD["err"] = _apt_msg(out, err)
            UPD["last"] = {"t": int(time.time()), "ok": False, "n": n, "msg": UPD["err"]}
            audit(user, "Updates: Installation fehlgeschlagen")
            notify("updates", "❌ Die Updates konnten nicht installiert werden: " + UPD["err"], key="upd-fail")
            return
        rc2, out2, _ = run(APT + ["-s", "upgrade"], timeout=120)
        UPD["pkgs"] = upd_parse(out2) if rc2 == 0 else []
        UPD.update(checked=int(time.time()), last={"t": int(time.time()), "ok": True, "n": n, "msg": ""})
        audit(user, f"Updates: {n} Pakete installiert")
        notify("updates", f"✅ {n} Updates installiert." + (" Der Server braucht einen Neustart, damit sie ganz wirken." if reboot_needed() else ""), key="upd-ok")
    finally:
        UPD["running"] = ""
        upd_lock.release()


def updates_watcher():
    """Schaut einmal am Tag nach Updates und meldet Sicherheitsupdates per Telegram (nur Meldung, es wird nichts installiert)."""
    time.sleep(int(os.environ.get("SERVERPANEL_UPD_DELAY", "600")))
    while True:
        try:
            if CFG.get("updates_check", True) and apt_ok():
                upd_check(True)
                sec = sum(1 for p in UPD["pkgs"] if p["security"])
                if sec:
                    notify("updates", f"🔐 {sec} Sicherheitsupdate{'s' if sec > 1 else ''} verfügbar ({len(UPD['pkgs'])} Updates insgesamt). Installieren kannst du sie im ServerPanel unter Server.", key="upd-sec", min_gap=6 * 86400)
                elif UPD["pkgs"]:
                    notify("updates", f"ℹ️ {len(UPD['pkgs'])} Updates verfügbar.", key="upd-any", min_gap=13 * 86400)
        except Exception:
            pass
        time.sleep(86400)


def api_updates(req):
    return {"supported": apt_ok(), "running": UPD["running"], "checked": UPD["checked"], "pkgs": UPD["pkgs"][:60], "count": len(UPD["pkgs"]),
            "security": sum(1 for p in UPD["pkgs"] if p["security"]), "err": UPD["err"], "last": UPD["last"], "tail": UPD["tail"], "reboot": reboot_needed(),
            "auto": bool(CFG.get("updates_check", True))}


def api_updates_check(req):
    if not apt_ok():
        raise ApiError("Dieses System hat kein apt-get.")
    if UPD["running"]:
        raise ApiError("Es läuft gerade schon etwas.")
    threading.Thread(target=upd_check, args=(True,), daemon=True).start()
    return {"ok": True}


def api_updates_install(req):
    if not apt_ok():
        raise ApiError("Dieses System hat kein apt-get.")
    if UPD["running"]:
        raise ApiError("Es läuft gerade schon etwas.")
    if run_lock.locked():
        raise ApiError("Gerade läuft ein Backup oder eine Wiederherstellung. Installiere die Updates danach.")
    if not UPD["pkgs"]:
        raise ApiError("Es gibt nichts zu installieren. Prüfe zuerst auf Updates.")
    audit(req.user, "Updates: Installation gestartet")
    threading.Thread(target=upd_install, args=(req.user,), daemon=True).start()
    return {"ok": True}


def api_updates_set(req):
    with cfg_lock:
        CFG["updates_check"] = bool(req.body.get("auto"))
        save_config()
    return {"ok": True}


