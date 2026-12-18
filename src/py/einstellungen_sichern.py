# Datei: py/einstellungen_sichern.py
# Einstellungen sichern: alles, was das ServerPanel selbst gespeichert hat, verschlüsselt exportieren und
# wieder einspielen.

# ================================================================ EINSTELLUNGEN SICHERN
SETTINGS_FORMAT = 1
SET_BACKUP = ("full_system", "compression", "sources", "excludes", "keep", "schedule_enabled", "schedule_time", "sleep_after_backup", "protect_backup")
SET_GRID = ("mode", "sens", "usv", "grace", "safe_write", "rate", "nut", "fast", "source")
SET_ECO = ("price", "hdd_w", "base_w", "idle_w", "max_w", "plug_url", "extras")


def settings_export():
    """Alle Einstellungen, die man nach einer Neuinstallation wiederhaben will. Ohne Geheimnisse (Telegram-Schlüssel, Passwort der Steckdose,
    Schlüssel des Shelly-Skripts), ohne Telegram-Befehle (sie laufen als Administrator) und ohne alles, was an diese Hardware gebunden ist (Backup-Platte, NAS, Ruhemodus-Zeiten)."""
    with cfg_lock:
        c = json.loads(json.dumps(CFG))
    tg, g, ec = tg_cfg(), grid_cfg(), c.get("eco") or {}
    return {"serverpanel_settings": SETTINGS_FORMAT, "version": VERSION_FULL, "created": int(time.time()), "host": system_info().get("host", ""),
            "backup": {k: c[k] for k in SET_BACKUP if k in c},
            "layout": layout_get(), "health": {"time": (c.get("health") or {}).get("time", "")},
            "watches": c.get("watches") or [], "updates_check": c.get("updates_check", True) is not False, "ping_off": bool(c.get("ping_off")),
            "telegram": {"enabled": tg["enabled"], "disk_pct": tg["disk_pct"], "temp_c": tg["temp_c"], "events": tg["events"]},
            "grid": {k: g[k] for k in SET_GRID},
            "eco": {k: ec[k] for k in SET_ECO if k in ec}}


def settings_import(d, user):
    """Spielt eine Einstellungsdatei ein. Jeder Teil läuft durch dieselbe Prüfung wie in der Oberfläche; ein fehlerhafter Teil wird übersprungen und gemeldet.
    -> [(Teil, ok, Hinweis)]"""
    if not isinstance(d, dict) or d.get("serverpanel_settings") != SETTINGS_FORMAT:
        raise ApiError("Das ist keine Einstellungsdatei des ServerPanels.")
    out = []

    def step(name, fn):
        try:
            fn()
            out.append((name, True, ""))
        except ApiError as e:
            out.append((name, False, e.msg))
        except (TypeError, ValueError, KeyError, AttributeError):
            out.append((name, False, "Die Angaben in der Datei sind ungültig."))

    def req(body):
        return types.SimpleNamespace(user=user, body=body)

    def as_dict(x):
        if not isinstance(x, dict):
            raise ApiError("Die Angaben in der Datei sind ungültig.")
        return x

    if "backup" in d:
        def f():
            b = dict(as_dict(d["backup"]))
            if not isinstance(b.get("sources"), list) or not all(isinstance(x, str) for x in b["sources"]) or not isinstance(b.get("excludes", []), list) or not all(isinstance(x, str) for x in b.get("excludes", [])):
                raise ApiError("Die Ordnerlisten in der Datei sind ungültig.")
            b["target"], b["allow_system_disk"] = "", False                          # die Backup-Platte wird nicht angefasst (und nicht geprüft: sie muss gerade nicht angeschlossen sein)
            with cfg_lock:
                keep_target, keep_allow = CFG.get("target", ""), CFG.get("allow_system_disk", False)
                try:
                    api_backup_config(req(b))
                finally:
                    CFG["target"], CFG["allow_system_disk"] = keep_target, keep_allow
                    CFG["sleep_after_backup"] = b.get("sleep_after_backup") is not False
                    save_config()
            try:
                api_disks_protect(req({"on": b.get("protect_backup") is not False}))
            except ApiError:
                pass                                                         # ohne updatedb (Dateisuche) gibt es hier nichts zu tun
        step("Backup-Zeitplan und Ordner", f)
    if "layout" in d:
        step("Anordnung der Startseite", lambda: api_layout_save(req({k: as_dict(d["layout"]).get(k) for k in ("order", "hidden", "sizes")})))
    if "health" in d:
        step("Zeit der Festplatten-Prüfung", lambda: api_disks_schedule(req({"time": as_dict(d["health"]).get("time", "")})))
    if "watches" in d:
        step("Überwachungskarten", lambda: api_watches_save(req({"items": d["watches"]})))
    if "updates_check" in d:
        step("Tägliche Update-Suche", lambda: api_updates_set(req({"auto": d["updates_check"] is not False})))
    if "ping_off" in d:
        step("Internet-Ping", lambda: api_ping_set(req({"on": not d["ping_off"]})))
    if "telegram" in d:
        step("Telegram-Meldungen (ohne Zugang)", lambda: api_notify_save(req({k: as_dict(d["telegram"])[k] for k in ("enabled", "disk_pct", "temp_c", "events") if k in d["telegram"]})))
    if "grid" in d:
        step("Stromnetz-Wächter", lambda: api_grid_set(req({k: as_dict(d["grid"]).get(k) for k in SET_GRID})))
    if "eco" in d:
        def f2():
            e = dict(as_dict(d["eco"]))
            if e.get("base_w") is None:
                e["base_w"] = ""
            if not isinstance(e.get("extras", {}), dict):
                raise ApiError("Die Angaben in der Datei sind ungültig.")
            api_eco_set(req({k: e[k] for k in SET_ECO if k in e}))
        step("Öko-Modus-Werte (Strompreis, Leistung)", f2)
    audit(user, "Einstellungen aus Datei eingespielt: " + ", ".join(n for n, ok, _ in out if ok))
    return out


def api_settings_export(req):
    audit(req.user, "Einstellungen exportiert")
    return settings_export()


def api_settings_import(req):
    res = settings_import(req.body.get("data"), req.user)
    return {"ok": True, "parts": [{"name": n, "ok": ok, "msg": m} for n, ok, m in res]}


# ---- Komplett-Sicherung: alles, was das ServerPanel selbst gespeichert hat, in einer verschlüsselten Datei
BK_FILES = ("config.json", "energy.json", "powerhist.json", "grid_learn.json", "diskhealth.json", "nas_usage.json", "tls.crt", "tls.key")
BK_FILE_MAX = 8 * 1024 * 1024
BK_ITER = 600_000


def _bk_stream(key, nonce, n):
    out = bytearray()
    i = 0
    while len(out) < n:
        out += hmac.new(key, nonce + i.to_bytes(8, "big"), hashlib.sha256).digest()
        i += 1
    return bytes(out[:n])


def bk_seal(plain, password):
    """Verschlüsselt mit einem Schlüssel aus dem Passwort (PBKDF2-SHA256, 600 000 Runden): Datenstrom aus HMAC-SHA256, danach Prüfsumme über alles (Encrypt-then-MAC)."""
    salt, nonce = os.urandom(16), os.urandom(16)
    k = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, BK_ITER, dklen=64)
    ct = (int.from_bytes(plain, "big") ^ int.from_bytes(_bk_stream(k[:32], nonce, len(plain)), "big")).to_bytes(len(plain), "big") if plain else b""
    head = salt + nonce + BK_ITER.to_bytes(4, "big")
    tag = hmac.new(k[32:], head + ct, hashlib.sha256).digest()
    return {"serverpanel_backup_enc": 1, "iter": BK_ITER, "salt": base64.b64encode(salt).decode(), "nonce": base64.b64encode(nonce).decode(),
            "ct": base64.b64encode(ct).decode(), "tag": base64.b64encode(tag).decode()}


def bk_open(obj, password):
    try:
        salt, nonce, ct, tag = tuple(base64.b64decode(obj[k]) for k in ("salt", "nonce", "ct", "tag"))
        it = int(obj["iter"])
    except (KeyError, ValueError, TypeError):
        raise ApiError("Das ist keine gültige Sicherungsdatei.")
    if not 1000 <= it <= 5_000_000 or len(salt) != 16 or len(nonce) != 16 or len(ct) > 64 * 1024 * 1024:
        raise ApiError("Das ist keine gültige Sicherungsdatei.")
    k = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, it, dklen=64)
    if not hmac.compare_digest(hmac.new(k[32:], salt + nonce + it.to_bytes(4, "big") + ct, hashlib.sha256).digest(), tag):
        time.sleep(1.0)
        raise ApiError("Das Passwort stimmt nicht, oder die Datei ist beschädigt.")
    return (int.from_bytes(ct, "big") ^ int.from_bytes(_bk_stream(k[:32], nonce, len(ct)), "big")).to_bytes(len(ct), "big") if ct else b""


def bk_collect():
    """Schreibt alles Laufende auf die Platte und sammelt die Dateien."""
    for fn in (lambda: METER and METER.save(), lambda: GRID.save_learn(), health_save):
        try:
            fn()
        except Exception:
            pass
    with cfg_lock:
        save_config()
    files = {}
    for n in BK_FILES:
        p = os.path.join(DATA, n)
        try:
            if os.path.isfile(p) and os.path.getsize(p) <= BK_FILE_MAX:
                with open(p, "rb") as f:
                    files[n] = base64.b64encode(f.read()).decode()
        except OSError:
            pass
    return files


def api_full_export(req):
    pw = str(req.body.get("password") or "")
    if len(pw) < 8:
        raise ApiError("Das Passwort braucht mindestens 8 Zeichen.")
    files = bk_collect()
    meta = {"host": system_info().get("host", ""), "version": VERSION_FULL, "created": int(time.time()), "driver": os.path.exists(DRV_LOAD)}
    plain = zlib.compress(json.dumps({"meta": meta, "files": files}).encode(), 6)
    audit(req.user, f"Komplett-Sicherung erstellt ({len(files)} Dateien)")
    out = bk_seal(plain, pw)
    out["host"], out["created"] = meta["host"], meta["created"]
    return out


def bk_load(obj, pw):
    """Entschlüsselt und prüft eine Sicherung. -> (meta, {Name: Bytes})"""
    if not isinstance(obj, dict) or obj.get("serverpanel_backup_enc") != 1:
        raise ApiError("Das ist keine Komplett-Sicherung des ServerPanels.")
    plain = bk_open(obj, pw)
    try:
        d = zlib.decompressobj().decompress(plain, 96 * 1024 * 1024)
        d = json.loads(d)
        files = {n: base64.b64decode(v) for n, v in d["files"].items()}
        meta = d["meta"]
    except (zlib.error, ValueError, KeyError, TypeError, AttributeError):
        raise ApiError("Die Sicherung ist beschädigt.")
    if any(n not in BK_FILES or len(b) > BK_FILE_MAX for n, b in files.items()) or "config.json" not in files:
        raise ApiError("Die Sicherung enthält unerwartete Dateien.")
    try:
        c = json.loads(files["config.json"])
    except ValueError:
        raise ApiError("Die Einstellungen in der Sicherung sind beschädigt.")
    if not isinstance(c, dict):
        raise ApiError("Die Einstellungen in der Sicherung sind beschädigt.")
    return meta if isinstance(meta, dict) else {}, files


def api_full_import(req, restart=True):
    meta, files = bk_load(req.body.get("data"), str(req.body.get("password") or ""))
    FANCTL.release()                                                      # die Lüfter vorher ans Mainboard zurückgeben
    for n, b in files.items():
        p = os.path.join(DATA, n)
        tmp = p + ".tmp"
        with open(tmp, "wb") as f:
            f.write(b)
        os.chmod(tmp, 0o600)
        os.replace(tmp, p)
    init_config()
    audit(req.user, f"Komplett-Sicherung eingespielt ({len(files)} Dateien, von {meta.get('host', '?')})")
    if restart:
        threading.Timer(2.5, lambda: os.kill(os.getpid(), signal.SIGTERM)).start()      # der Dienst startet sich selbst neu und lädt alles frisch
    return {"ok": True, "files": sorted(files), "restart": restart, "meta": {k: meta.get(k) for k in ("host", "version", "created", "driver")}}


