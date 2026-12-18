# Datei: py/smart.py
# Festplatten-Gesundheit (SMART): Werte lesen, Kurz- und Langtests, Verlauf und Warnungen; lädt
# smartmontools nach Rückfrage.

# ---------------------------------------------------------------- Festplatten-Gesundheit (SMART)
BLOCK_DIR =os.environ.get("SERVERPANEL_BLOCK_DIR", "/sys/block")
HEALTH_INTERVAL = int(os.environ.get("SERVERPANEL_HEALTH_INTERVAL", str(6 * 3600)))
HEALTH_POLL = int(os.environ.get("SERVERPANEL_HEALTH_POLL", "600"))
HEALTH = {"disks": {}, "hist": {}, "last_run": "", "tests": {}, "wakes": []}  # wakes: Aufweck-Protokoll der drehenden Platten; tests: Gerät -> {kind, started} der von hier gestarteten Selbsttests; disks: Gerät -> letztes Ergebnis, hist: Seriennummer -> Tageswerte, last_run: letzter Lauf zur festen Uhrzeit
health_lock = threading.Lock()
RANK = {"ok": 0, "unknown": 1, "warn": 2, "bad": 3}


def _health_path():
    return os.path.join(DATA, "diskhealth.json")


def health_load():
    try:
        with open(_health_path()) as f:
            d = json.load(f)
        HEALTH["disks"], HEALTH["hist"] = {k: v for k, v in (d.get("disks") or {}).items() if v.get("status") != "unknown"}, d.get("hist") or {}   # „Unbekannt“ wird beim Start neu geprüft
        HEALTH["last_run"] = str(d.get("last_run") or "")
        HEALTH["tests"] = d.get("tests") if isinstance(d.get("tests"), dict) else {}
        HEALTH["wakes"] = d.get("wakes") if isinstance(d.get("wakes"), list) else []
    except (OSError, ValueError):
        pass


def health_save():
    tmp = _health_path() + ".tmp"
    try:
        with open(tmp, "w") as f:
            json.dump(HEALTH, f)
        os.replace(tmp, _health_path())
    except OSError:
        pass


def smart_disk_names():
    try:
        names = sorted(os.listdir(BLOCK_DIR))
    except OSError:
        return []
    return [d for d in names if not d.startswith(VIRTUAL_BLOCK + ("mmcblk",)) and _read(f"{BLOCK_DIR}/{d}/removable").strip() != "1"]


def find_smartctl():
    """Pfad zu smartctl (auch wenn der Dienst /usr/sbin nicht im Suchpfad hat) oder None."""
    return shutil.which("smartctl") or next((p for p in ("/usr/sbin/smartctl", "/sbin/smartctl", "/usr/local/sbin/smartctl", "/usr/local/bin/smartctl") if os.access(p, os.X_OK)), None)


def _smartctl(dev, wake=False, extra=()):
    rc, out, err = run([find_smartctl() or "smartctl", "-j", "-n", "never" if wake else "standby", "-a", *extra, "/dev/" + dev], timeout=90)
    try:
        j = json.loads(out)
    except ValueError:
        return None
    return j if isinstance(j, dict) else None


def parse_smart(j):
    """Holt die wichtigen Werte aus der smartctl-Ausgabe (JSON)."""
    sc = j.get("smartctl") or {}
    msgs = " ".join(str(m.get("string", "")) for m in sc.get("messages") or [] if isinstance(m, dict))
    up = msgs.upper()
    r = {"standby": "STANDBY" in up or "SLEEP MODE" in up, "msgs": msgs[:200]}
    if r["standby"]:
        return r
    r["model"] = j.get("model_name") or j.get("scsi_model_name") or ""
    r["serial"] = j.get("serial_number") or ""
    r["size"] = (j.get("user_capacity") or {}).get("bytes") or 0
    r["passed"] = (j.get("smart_status") or {}).get("passed")
    r["hours"] = (j.get("power_on_time") or {}).get("hours")
    r["temp"] = (j.get("temperature") or {}).get("current")
    r["supported"] = (j.get("smart_support") or {}).get("available", r["passed"] is not None)
    table = {a.get("id"): a for a in (j.get("ata_smart_attributes") or {}).get("table") or [] if isinstance(a, dict)}

    def raw(i):
        try:
            return int(((table.get(i) or {}).get("raw") or {}).get("value"))
        except (TypeError, ValueError):
            return None
    r["realloc"], r["pending"], r["uncorr"], r["crc"], r["spinretry"] = raw(5), raw(197), raw(198), raw(199), raw(10)
    for i in (231, 233, 177, 202):                                    # SSD: Restlebensdauer in Prozent (normierter Wert)
        v = (table.get(i) or {}).get("value")
        if isinstance(v, int) and 0 <= v <= 100:
            r["life_left"] = v
            break
    nv = j.get("nvme_smart_health_information_log")
    if isinstance(nv, dict):
        r["nvme"] = True
        r["used_pct"], r["spare"], r["spare_thr"] = nv.get("percentage_used"), nv.get("available_spare"), nv.get("available_spare_threshold")
        r["critical"], r["media_errors"] = nv.get("critical_warning"), nv.get("media_errors")
        if r["temp"] is None:
            r["temp"] = nv.get("temperature")
        if r["hours"] is None:
            r["hours"] = nv.get("power_on_hours")
        if nv.get("data_units_written"):
            r["written_tb"] = round(nv["data_units_written"] * 512000 / 1e12, 1)
    tl = ((j.get("ata_smart_self_test_log") or {}).get("standard") or {}).get("table") or []
    if tl and isinstance(tl[0], dict):
        st0 = tl[0].get("status") or {}
        r["last_test"] = {"ok": st0.get("passed"), "text": st0.get("string", ""), "hours": tl[0].get("lifetime_hours"), "type": (tl[0].get("type") or {}).get("string", "")}
    sd = (j.get("ata_smart_data") or {}).get("self_test") or {}       # läuft gerade ein Selbsttest der Platte?
    v = (sd.get("status") or {}).get("value")
    if isinstance(v, int) and (v >> 4) == 15:
        rem = (sd.get("status") or {}).get("remaining_percent")
        r["test"] = {"running": True, "pct_done": max(0, min(100, 100 - (rem if isinstance(rem, int) else (v & 15) * 10)))}
    pm = sd.get("polling_minutes") or {}
    r["poll_min"] = {"short": pm.get("short"), "long": pm.get("extended")}
    nt = j.get("nvme_self_test_log")
    if isinstance(nt, dict) and ((nt.get("current_self_test_operation") or {}).get("value") or 0):
        r["test"] = {"running": True, "pct_done": nt.get("current_self_test_completion_percent") or 0}
    return r


def assess(r, typ, trend=None):
    """Bewertet die Werte. -> (Status ok|warn|bad, Zustand in Prozent, [[Stufe, Text], ...])"""
    why, caps, st, score = [], [], "ok", 100

    def add(level, text, pen=0):
        nonlocal st, score
        why.append([level, text])
        score -= pen
        if level == "bad":
            st = "bad"
        elif level == "warn" and st == "ok":
            st = "warn"
    if r.get("passed") is False:
        add("bad", "Die Platte meldet selbst, dass sie ausfällt (SMART-Test nicht bestanden). Sichere sofort deine Daten und tausche sie aus.", 70)
    if r.get("critical"):
        add("bad", "Die SSD meldet eine kritische Warnung. Sichere deine Daten und tausche sie aus.", 60)
    used = r.get("used_pct")
    left = r.get("life_left")
    if used is None and isinstance(left, int):
        used = 100 - left
    if isinstance(used, int):                                        # SSD-Abnutzung: bis 50 % ist alles gut, danach sinkt der Zustand
        caps.append(100 - max(0, min(100, used) - 50))
        if used >= 95:
            add("bad", f"Die SSD ist zu {used} % abgenutzt und bald am Ende ihrer Lebensdauer.")
        elif used >= 80:
            add("warn", f"Die SSD ist zu {used} % abgenutzt. Plane den Austausch.")
    if isinstance(r.get("spare"), int) and isinstance(r.get("spare_thr"), int):
        if r["spare"] <= r["spare_thr"]:
            add("bad", "Der Reserve-Speicher der SSD ist aufgebraucht.")
        elif r["spare"] < 50:
            add("warn", f"Der Reserve-Speicher der SSD ist nur noch zu {r['spare']} % da.")
    if (r.get("media_errors") or 0) > 0:
        add("warn", f"Die SSD meldet {r['media_errors']} Datenfehler.", min(30, 3 * r["media_errors"]))
    if (r.get("pending") or 0) > 0:
        add("bad", f"{r['pending']} Sektor(en) warten auf Reparatur und lassen sich nicht sicher lesen. Das ist ein deutliches Warnzeichen.", min(60, 20 * r["pending"]))
    if (r.get("uncorr") or 0) > 0:
        add("bad", f"{r['uncorr']} Sektor(en) waren nicht mehr lesbar.", min(60, 20 * r["uncorr"]))
    ra = r.get("realloc") or 0
    if ra >= 20:
        add("bad", f"{ra} Sektoren wurden als defekt ersetzt. Das sind viele.", min(50, 2 * ra))
    elif ra > 0:
        add("warn", f"{ra} Sektor(en) wurden als defekt ersetzt. Beobachte, ob es mehr werden.", min(40, 3 * ra))
    if (r.get("spinretry") or 0) > 0:
        add("warn", "Der Motor der Platte brauchte mehrere Anläufe zum Hochdrehen.", 10)
    crc = r.get("crc") or 0
    if crc > 0:
        add("warn" if crc >= 100 else "info", f"{crc} Übertragungsfehler auf dem Kabel (CRC). Prüfe das SATA-Kabel und den Anschluss.", 2)
    if isinstance(r.get("last_test"), dict) and r["last_test"].get("ok") is False:
        add("bad", "Der letzte Selbsttest der Platte ist fehlgeschlagen.", 40)
    if trend and trend.get("d_realloc", 0) > 0:
        add("bad" if trend["d_realloc"] >= 5 else "warn", f"In den letzten {trend['days']} Tagen sind {trend['d_realloc']} defekte Sektoren dazugekommen. Es wird schlechter.", min(30, 5 * trend["d_realloc"]))
    t = r.get("temp")
    if isinstance(t, (int, float)) and t > (55 if typ == "HDD" else 70):
        add("warn", f"Die Platte ist mit {t} °C sehr warm. Sorge für mehr Luft.")
    h = r.get("hours")
    if isinstance(h, int) and h >= 43800:
        add("info", f"Die Platte läuft schon {h / 8766:.1f} Jahre. Ältere Platten fallen häufiger aus, halte ein aktuelles Backup bereit.")
    if not why:
        why.append(["ok", "Keine Auffälligkeiten."])
    score = max(0, min([score] + caps))
    if st == "bad":
        score = min(score, 59)
    elif st == "warn":
        score = min(score, 89)
    return st, score, why


def _hist_trend(key, cur):
    """Vergleicht mit dem ältesten Tageswert der letzten 90 Tage (mindestens 3 Tage alt)."""
    today = datetime.now().date()
    for e in HEALTH["hist"].get(key, []):
        try:
            days = (today - datetime.strptime(e["d"], "%Y-%m-%d").date()).days
        except (KeyError, ValueError):
            continue
        if 3 <= days <= 90 and e.get("realloc") is not None and cur.get("realloc") is not None:
            return {"days": days, "d_realloc": cur["realloc"] - e["realloc"]}
    return None


def _hist_add(key, r):
    day = datetime.now().strftime("%Y-%m-%d")
    lst = [e for e in HEALTH["hist"].get(key, []) if e.get("d") != day]
    lst.append({"d": day, "realloc": r.get("realloc"), "pending": r.get("pending"), "hours": r.get("hours"), "used": r.get("used_pct")})
    HEALTH["hist"][key] = lst[-400:]


def health_valid(dev, res):
    """Gehört dieses gemerkte Ergebnis noch zu der Platte, die jetzt unter diesem Namen steckt? (sda und sdb können nach einem Neustart vertauscht sein)"""
    if not res:
        return False
    k = res.get("key")
    if k:
        return k == disk_key(dev)
    model, rm, size, rs = (_read(f"{BLOCK_DIR}/{dev}/device/model") or "").strip().lower(), (res.get("model") or "").strip().lower(), _blk_size(dev), res.get("size") or 0
    return (not size or not rs or abs(rs - size) <= 0.02 * max(rs, 1)) and (not model or not rm or model[:8] in rm or rm[:8] in model)


def health_get(dev):
    """Das gemerkte Ergebnis einer Platte, aber nur wenn es wirklich zu dieser Platte gehört. Ein Ergebnis einer anderen Platte (Namenstausch) wird verworfen."""
    res = HEALTH["disks"].get(dev)
    if res and not health_valid(dev, res):
        with health_lock:
            HEALTH["disks"].pop(dev, None)
        return None
    return res


def health_check(dev, wake=False):
    """Prüft eine Platte und merkt sich das Ergebnis. Schlafende Platten werden nicht geweckt (außer wake=True)."""
    typ = "NVMe" if dev.startswith("nvme") else "HDD" if _read(f"{BLOCK_DIR}/{dev}/queue/rotational").strip() == "1" else "SSD"
    try:
        size = int(_read(f"{BLOCK_DIR}/{dev}/size").strip() or 0) * 512
    except ValueError:
        size = 0
    base = {"dev": dev, "key": disk_key(dev), "type": typ, "model": (_read(f"{BLOCK_DIR}/{dev}/device/model") or "").strip(), "size": size, "asleep": False}
    now = int(time.time())

    def unknown(text, old=None):
        return dict(base, status="unknown", score=None, reasons=[["info", text]], checked=now, facts={})
    if not find_smartctl():
        return unknown("Das Prüfprogramm (smartmontools) wird gerade eingerichtet.")      # nicht merken: sonst bliebe dieses Ergebnis nach der Einrichtung stehen
    else:
        if typ == "HDD" and not wake and hdd_inferred_asleep(dev):      # schläft sie wohl schon: gar nicht erst anfragen (manche Platten wachen davon auf)
            j, r = None, {"standby": True, "msgs": ""}
        else:
            j = _smartctl(dev, wake)
            r = parse_smart(j) if j else None
            if typ == "HDD" and wake:
                hdd_touch(dev)
        if r and not r["standby"] and r.get("passed") is None and not r.get("nvme") and r.get("realloc") is None and "USB" in r.get("msgs", "").upper():
            j2 = _smartctl(dev, wake, ("-d", "sat"))                  # manche USB-Gehäuse brauchen diese Angabe
            r = parse_smart(j2) if j2 else r
        old = health_get(dev)
        if r is None:
            res = unknown("Die Werte der Platte konnten nicht gelesen werden.")
        elif r["standby"]:
            res = dict(old, asleep=True) if old and old.get("status") != "unknown" else unknown("Die Platte schläft. Ich wecke sie nicht auf, nur um sie zu prüfen. Du kannst sie von Hand wecken.")
            res["asleep"] = True
            res["test"] = None                                          # eine Platte mit laufendem Test schläft nicht
        elif r.get("supported") is False or (r.get("passed") is None and not r.get("nvme") and r.get("realloc") is None):
            res = unknown("Diese Platte (oder ihr USB-Gehäuse) gibt keine Gesundheitswerte heraus.")
            res["unsupported"] = True                                    # liefert nie Werte: wird deshalb nie extra geweckt
        else:
            key = r.get("serial") or dev
            trend = _hist_trend(key, r)
            status, score, why = assess(r, typ, trend)
            facts = {k: r.get(k) for k in ("temp", "hours", "realloc", "pending", "uncorr", "crc", "used_pct", "life_left", "written_tb", "spare", "media_errors", "unsafe", "passed")}
            facts["trend"] = trend
            res = dict(base, status=status, score=score, reasons=why, checked=now, facts=facts, serial=r.get("serial", ""), last_test=r.get("last_test"), poll_min=r.get("poll_min"))
            with health_lock:
                mine = HEALTH["tests"].get(dev) or {}
                if r.get("test"):
                    res["test"] = dict(r["test"], kind=mine.get("kind", ""), started=mine.get("started", 0))
                else:
                    HEALTH["tests"].pop(dev, None)                       # kein Test mehr aktiv: fertig (Ergebnis steht im Selbsttest-Protokoll der Platte)
                    res["test"] = None
            res["model"] = r.get("model") or base["model"]
            res["size"] = r.get("size") or size
            with health_lock:
                _hist_add(key, r)
    with health_lock:
        old = health_get(dev)
        HEALTH["disks"][dev] = res
        health_save()
    if old and RANK.get(res["status"], 0) > RANK.get(old.get("status"), 0) and res["status"] in ("warn", "bad") and not res.get("asleep"):
        first = next((t for lv, t in res["reasons"] if lv == res["status"]), "")
        notify("disk_health", f"{'🛑' if res['status'] == 'bad' else '⚠️'} Festplatte {res['model'] or dev} ({dev}): {first}", key=f"health-{dev}-{res['status']}", min_gap=86400)
    return res


def health_list():
    names = smart_disk_names()
    out = []
    for d in names:
        out.append(health_get(d) or {"dev": d, "type": "", "model": (_read(f"{BLOCK_DIR}/{d}/device/model") or "").strip(), "size": _blk_size(d), "asleep": False, "status": "unknown",
                                    "score": None, "reasons": [["info", "Noch nicht geprüft." if find_smartctl() else "Das Prüfprogramm (smartmontools) wird gerade eingerichtet."]], "checked": 0, "facts": {}})
    return out


def health_brief():
    lst = health_list()
    worst = max((RANK.get(x["status"], 0) for x in lst), default=0)
    return {"smartctl": bool(find_smartctl()), "install": HEALTH_STATE["install"], "error": HEALTH_STATE["error"], "worst": next((k for k, v in RANK.items() if v == worst), "ok") if lst else "none",
            "disks": [{"dev": x["dev"], "model": x["model"], "type": x["type"], "status": x["status"], "score": x["score"], "asleep": x.get("asleep", False), "test": x.get("test"),
                       "msg": next((t for lv, t in x["reasons"] if lv in ("bad", "warn")), x["reasons"][0][1] if x["reasons"] else ""), "temp": (x.get("facts") or {}).get("temp")} for x in lst]}


HEALTH_STATE = {"install": "none", "error": "", "tried": 0.0}       # Selbst-Einrichtung von smartmontools: none | running | ok | failed
health_kick = threading.Event()


def ensure_smartctl(force=False):
    """Richtet das Prüfprogramm smartmontools selbst im Hintergrund ein, wenn es fehlt. -> True, wenn es da ist."""
    if find_smartctl():
        HEALTH_STATE.update(install="ok", error="")
        return True
    now = time.time()
    if HEALTH_STATE["install"] in ("running",) or (not force and HEALTH_STATE["install"] == "failed" and now - HEALTH_STATE["tried"] < 86400):
        return False
    HEALTH_STATE.update(install="running", tried=now, error="")
    if not shutil.which("apt-get"):
        HEALTH_STATE.update(install="failed", error="Dieses System hat kein apt-get.")
        return False
    cmd = ["env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "install", "-y", "-q", "smartmontools"]
    rc, out, err = run(cmd, timeout=900)
    if rc != 0 or not find_smartctl():
        run(["apt-get", "update", "-q"], timeout=300)
        rc, out, err = run(cmd, timeout=900)
    if rc == 0 and find_smartctl():
        for unit in ("smartmontools", "smartd"):                         # der mitinstallierte Dauerdienst würde Platten selbst wecken: das macht das ServerPanel klüger
            run(["systemctl", "disable", "--now", unit], timeout=60)
        HEALTH_STATE.update(install="ok", error="")
        with health_lock:                                               # alte „Unbekannt“-Ergebnisse von vor der Einrichtung wegwerfen
            for d in [k for k, v in HEALTH["disks"].items() if v.get("status") == "unknown"]:
                HEALTH["disks"].pop(d, None)
        health_kick.set()
        audit("system", "smartmontools wurde automatisch eingerichtet (für die Festplatten-Gesundheit)")
        return True
    HEALTH_STATE.update(install="failed", error=((err or out).strip().splitlines() or ["unbekannter Fehler"])[-1][:160])
    audit("system", "smartmontools konnte nicht automatisch eingerichtet werden: " + HEALTH_STATE["error"])
    return False


def need_smartctl(confirmed=False):
    """Wer eine Platte prüfen will, bekommt das Prüfprogramm: fehlt es, wird es nach Bestätigung heruntergeladen und eingerichtet (dauert etwa eine Minute).
    -> True, wenn es jetzt da ist; False, wenn erst gefragt werden muss."""
    if find_smartctl():
        return True
    if not confirmed and HEALTH_STATE["install"] != "running":
        return False
    if HEALTH_STATE["install"] == "running":                           # läuft schon im Hintergrund: darauf warten
        end = time.time() + 600
        while time.time() < end and HEALTH_STATE["install"] == "running" and not find_smartctl():
            time.sleep(2)
    if not find_smartctl():
        ensure_smartctl(True)
    if not find_smartctl():
        raise ApiError("Das Prüfprogramm (smartmontools) konnte nicht heruntergeladen werden" + (": " + HEALTH_STATE["error"] if HEALTH_STATE["error"] else "") + ". Hat der Server Internet? Von Hand geht es mit: sudo apt install smartmontools")
    return True


def health_time():
    """Feste Uhrzeit 'HH:MM' für die Prüfung, oder '' für automatisch."""
    with cfg_lock:
        t = str((CFG.get("health") or {}).get("time") or "")
    return t if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t) else ""


def health_every():
    """Wie oft geprüft wird. Im Öko-Modus viermal seltener. Schlafende Platten werden erst nach dem Zwölffachen geweckt (3 Tage, im Öko-Modus 12 Tage)."""
    every = HEALTH_INTERVAL * (4 if eco_on() else 1)
    return every, every * 12


def health_plan(res, now, every):
    """Was ist bei dieser Platte zu tun? -> None (nichts), False (prüfen, ohne eine schlafende Platte zu wecken), True (prüfen und wecken).
    Geweckt wird eine Platte nur, wenn sie sehr lange (3 Tage, im Öko-Modus 12) nicht wach war UND schon einmal Werte geliefert hat."""
    if not res:
        return False                                                    # noch nie geprüft: erst ohne Wecken versuchen (SSDs liefern sofort Werte, Backup-Platten nach dem nächsten Backup)
    age = now - res.get("checked", 0)
    if res.get("unsupported"):                                          # liefert nie Werte: nie wecken
        return False if age >= every * 4 else None
    if age >= every * 12:
        return True
    return False if age >= every else None


def health_poller():
    time.sleep(25)
    while True:
        hot = health_kick.is_set()
        health_kick.clear()
        testing = False
        try:
            for d in smart_disk_names():                                # läuft ein Selbsttest? Dann alle 30 Sekunden nachsehen, bis er fertig ist
                if (((health_get(d) or {}).get("test")) or {}).get("running") and find_smartctl():
                    testing = health_check(d).get("test") is not None or testing
            if ensure_smartctl() and not job["running"]:
                now, (every, _) = time.time(), health_every()
                with cfg_lock:
                    tgt = CFG.get("target") or ""
                tdev = disk_of_path(tgt) if tgt else None
                fixed, run_fixed = health_time(), False
                _, wake_after = health_every()
                if fixed:                                               # feste Uhrzeit: einmal pro Tag (Öko-Modus: jeden 4. Tag) wird nachgesehen
                    today = datetime.now().date()
                    try:
                        gap = (today - datetime.strptime(HEALTH["last_run"], "%Y-%m-%d").date()).days
                    except ValueError:
                        gap = 999
                    run_fixed = datetime.now().strftime("%H:%M") >= fixed and gap >= (4 if eco_on() else 1)
                for d in smart_disk_names():
                    res = health_get(d)
                    plan = health_plan(res, now, every)
                    if fixed:                                           # mit fester Uhrzeit wird nur zu dieser Zeit geprüft, und schlafende Platten bleiben trotzdem in Ruhe
                        plan = None
                        if run_fixed:
                            plan = bool(res) and not res.get("unsupported") and now - res.get("checked", 0) >= wake_after
                        elif not res:
                            plan = False
                    if plan is None and hot and d == tdev and res and now - res.get("checked", 0) >= 3600:
                        plan = False                                    # die Backup-Platte ist nach dem Backup sowieso wach: jetzt prüfen kostet nichts
                    if plan is not None:
                        health_check(d, wake=plan)
                if run_fixed:
                    with health_lock:
                        HEALTH["last_run"] = datetime.now().strftime("%Y-%m-%d")
                        health_save()
        except Exception as e:
            audit("system", f"Festplatten-Prüfung: {type(e).__name__}: {e}")
        health_kick.wait(min(HEALTH_POLL, 30) if testing else HEALTH_POLL)


def api_disks(req):
    every, wake = health_every()
    sysd = system_disk_name()
    clones, copied = clone_marks()
    with cfg_lock:
        tgt = CFG.get("target") or ""
    bdisk = disk_of_path(tgt) if tgt and os.path.exists(tgt) else None
    up_sup, up_on, up_mp = updatedb_state()
    with health_lock:
        wakes = list(HEALTH["wakes"])
    now_t = time.time()

    def hddinfo(dev):
        if not is_rotational(dev):
            return None
        old = IO_IDLE.get(dev)
        return {"minutes": hdd_minutes(dev), "asleep": hdd_inferred_asleep(dev), "idle_s": int(now_t - old[1]) if old else None,
                "wakes": [w for w in reversed(wakes) if w.get("dev") == dev and w.get("key") == disk_key(dev)][:8]}       # Einträge vom alten Namen einer anderen Platte zählen nicht
    return {"smartctl": bool(find_smartctl()), "install": HEALTH_STATE["install"], "error": HEALTH_STATE["error"],
            "disks": [dict(x, system=(x["dev"] == sysd), clone=clones.get(x["dev"]), cloned_to=copied.get(x["dev"]), backup=(x["dev"] == bdisk), hdd=hddinfo(x["dev"])) for x in health_list()], "now": int(time.time()),
            "protect": {"supported": up_sup, "on": up_on, "path": up_mp}, "trace": trace_summary(),
            "clone": {"running": clone_job["running"], "pct": clone_job["pct"], "dry": clone_job["dry"], "target": clone_job["target"], "kind": clone_job["kind"]},
            "plan": {"every_h": round(every / 3600, 1), "wake_days": round(wake / 86400, 1), "eco": eco_on(), "time": health_time(), "gap_days": 4 if eco_on() else 1}}


def api_disks_protect(req):
    on = bool(req.body.get("on"))
    with cfg_lock:
        CFG["protect_backup"] = on
        save_config()
    if not updatedb_state()[0]:
        raise ApiError("Auf diesem Server gibt es keine nächtliche Dateisuche (updatedb). Da muss nichts ausgenommen werden.")
    updatedb_protect(on)
    audit(req.user, "Backup-Platte von der Dateisuche ausnehmen: " + ("AN" if on else "AUS"))
    return api_disks(req)


def api_disks_schedule(req):
    t = str(req.body.get("time") or "").strip()
    if t and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t):
        raise ApiError("Bitte eine gültige Uhrzeit eintragen.")
    with cfg_lock:
        CFG["health"] = {"time": t}
        save_config()
    if t and datetime.now().strftime("%H:%M") >= t:                     # die Zeit ist heute schon vorbei: nicht sofort loslegen, sondern erst morgen
        with health_lock:
            HEALTH["last_run"] = datetime.now().strftime("%Y-%m-%d")
            health_save()
    audit(req.user, "Zeit für die Festplatten-Prüfung: " + (t if t else "automatisch"))
    health_kick.set()
    return api_disks(req)


def api_disks_check(req):
    dev = str(req.body.get("dev") or "")
    wake = bool(req.body.get("wake"))
    names = smart_disk_names()
    if dev and dev not in names:
        raise ApiError("Diese Festplatte kenne ich nicht.")
    if names and not need_smartctl(req.body.get("install") is True):
        return dict(api_disks(req), need_install=True)                      # erst nachfragen, dann herunterladen
    for d in ([dev] if dev else names):
        health_check(d, wake)
    audit(req.user, f"Festplatten-Gesundheit geprüft{' (' + dev + ')' if dev else ''}")
    return api_disks(req)


def api_disks_test(req):
    dev, kind = str(req.body.get("dev") or ""), str(req.body.get("kind") or "short")
    if dev not in smart_disk_names() or kind not in ("short", "long"):
        raise ApiError("Ungültige Anfrage.")
    if not need_smartctl(req.body.get("install") is True):
        return {"ok": False, "need_install": True}
    cur = (health_get(dev) or {}).get("test")
    if cur and cur.get("running"):
        raise ApiError("Auf dieser Platte läuft schon ein Test. Bitte warte, bis er fertig ist.")
    name = "Kurztest" if kind == "short" else "Langtest"
    rc, out, err = run([find_smartctl(), "-t", kind, "/dev/" + dev], timeout=90)
    if "Testing has begun" not in out and "test has begun" not in out.lower():
        if "already in progress" in out.lower() or "already in progress" in err.lower():
            raise ApiError("Auf dieser Platte läuft schon ein Test. Bitte warte, bis er fertig ist.")
        raise ApiError("Die Platte hat den " + name + " nicht angenommen: " + ((err or out).strip().splitlines() or ["unbekannter Grund"])[-1][:160])
    m = re.search(r"wait (\d+) (minutes|hours)", out) or re.search(r"Please wait (\d+) minutes", out)
    mins = int(m.group(1)) * (60 if m and m.group(2) == "hours" else 1) if m else None
    with health_lock:
        HEALTH["tests"][dev] = {"kind": kind, "started": int(time.time())}
    time.sleep(2)
    res = health_check(dev)                                             # sofort nachsehen, ob die Platte den Test wirklich läuft
    audit(req.user, f"{name} für {dev} gestartet")
    running = bool((res.get("test") or {}).get("running"))
    when = f" Dauer etwa {mins // 60} Std {mins % 60} Min." if mins and mins >= 60 else f" Dauer etwa {mins} Minuten." if mins else ""
    return {"ok": True, "running": running, "msg": f"{name} wurde gestartet.{when} Den Fortschritt siehst du bei der Platte." if running else f"{name} wurde an die Platte geschickt{when} Das Ergebnis erscheint hier, sobald er fertig ist."}


def api_disks_install(req):
    """Nochmal versuchen, falls die automatische Einrichtung gescheitert ist (läuft im Hintergrund)."""
    if not find_smartctl() and HEALTH_STATE["install"] != "running":
        threading.Thread(target=lambda: (ensure_smartctl(True) and health_kick.set()), daemon=True).start()
    return {"ok": True}


