# Datei: py/stromverlauf.py
# Stromverbrauch: Verlauf, Zusammenfassung, Öko-Modus, Warnungen der Startseite und Messwerte.

# ---------------------------------------------------------------- Stromverbrauch, Öko-Modus, Warnungen

def api_power_history(req):
    """Verlauf des Stromverbrauchs: Linie über die Zeit, Zusammenfassung und „Wann verbrauchst du viel?“ nach Uhrzeit."""
    rng = req.q1("range") or "24h"
    spans = {"24h": (86400, 300), "7d": (7 * 86400, 3600), "30d": (30 * 86400, 3 * 3600), "90d": (90 * 86400, 6 * 3600)}
    if rng not in spans:
        raise ApiError("Ungültiger Zeitraum.")
    span, step = spans[rng]
    m, now = METER, time.time()
    empty = {"range": rng, "step": step, "points": [], "summary": None, "byhour": [], "price": eco_cfg()["price"], "est_share": 0}
    if not m:
        return empty
    raw_min, raw_hour = list(m.hmin), list(m.hhour)
    if m.am and m.am[2] >= 6:                                             # die laufende Minute zählt erst mit, wenn sie halbwegs voll ist (sonst gibt es am Rand einen falschen Knick)
        raw_min.append([m.am[0], round(m.am[1] / m.am[2], 1), round(m.am[3], 1), 1 if m.am[4] * 2 >= m.am[2] else 0, 1 if m.am[5] * 2 >= m.am[2] else 0])
    src, unit = (raw_min, 60) if rng == "24h" else (raw_hour, 3600)
    src = [x for x in src if x[0] >= now - span]
    groups = {}
    for t, avg, mx, eco, est in src:
        g = groups.setdefault(t // step * step, [0.0, 0, 0.0, 0.0, 0.0])    # Summe, Anzahl, Spitze, Öko, geschätzt
        g[0] += avg
        g[1] += 1
        g[2] = max(g[2], mx)
        g[3] += eco
        g[4] += est
    pts = [[t, round(g[0] / g[1], 1), round(g[2], 1), 1 if g[3] * 2 >= g[1] else 0, 1 if g[4] * 2 >= g[1] else 0] for t, g in sorted(groups.items())]
    summary = None
    if src:
        peak = max(src, key=lambda x: x[2])
        kwh = sum(x[1] for x in src) * unit / 3600 / 1000
        summary = {"avg": round(sum(x[1] for x in src) / len(src), 1), "min": round(min(x[1] for x in src), 1), "peak": peak[2], "peak_t": peak[0],
                   "kwh": round(kwh, 3), "eco_share": round(sum(1 for x in src if x[3]) / len(src), 2), "from": src[0][0]}
    hours = [x for x in raw_hour if x[0] >= now - 30 * 86400] or [x for x in raw_min if x[0] >= now - 2 * 86400]
    by = {}
    for x in hours:
        by.setdefault(datetime.fromtimestamp(x[0]).hour, []).append(x[1])
    byhour = [round(sum(by[h]) / len(by[h]), 1) if h in by else None for h in range(24)]
    allrec = [x for x in raw_hour + raw_min]
    since = min((x[0] for x in allrec), default=None)
    recent = [x for x in raw_hour if x[0] >= now - 7 * 86400] or raw_min
    avg_recent = sum(x[1] for x in recent) / len(recent) if recent else None   # Grundlage für die Hochrechnung
    with power_lock:
        pw = dict(POWER)
    ec = eco_cfg()
    forecast = None
    if avg_recent is not None and since is not None and now - since >= 3600:
        kwh_m = avg_recent * 24 * 30 / 1000
        forecast = {"avg": round(avg_recent, 1), "kwh_month": round(kwh_m, 1), "kwh_year": round(avg_recent * 24 * 365 / 1000), "basis_h": round((now - since) / 3600, 1)}
    return {"range": rng, "step": step, "points": pts, "summary": summary, "byhour": byhour, "price": ec["price"],
            "est_share": round(sum(1 for x in src if x[4]) / len(src), 2) if src else 0,
            "since": since, "forecast": forecast, "now_w": pw.get("watts"), "reset": reset_info(m),
            "source": {"text": pw.get("source", ""), "kind": pw.get("kind", ""), "full": bool(pw.get("full")), "base_w": round(base_w_of(ec), 1), "base_auto": ec["base_w"] is None}}


def _hist_avg(m, since=0):
    """Durchschnittliche Leistung (Watt) und Zahl der Stunden Messzeit seit einem Zeitpunkt; Stundenwerte, sonst Minutenwerte."""
    rows, per_h = [x for x in list(m.hhour) if x[0] >= since], 1
    if not rows:
        rows, per_h = [x for x in list(m.hmin) if x[0] >= since], 60
    if not rows:
        return None, 0.0
    return sum(x[1] for x in rows) / len(rows), len(rows) / per_h


def reset_info(m):
    """Vergleich vorher/nachher seit dem letzten Zurücksetzen, oder None, wenn nie zurückgesetzt wurde."""
    r = CFG.get("power_reset")
    if not r or not m:
        return None
    avg, hours = _hist_avg(m, r["t"])
    return {"t": r["t"], "before_w": r.get("before_w"), "before_h": r.get("before_h"), "after_w": round(avg, 1) if avg is not None and hours >= 1 else None}


def api_power_history_reset(req):
    """Verlauf löschen (z. B. nach einem Umbau). Der alte Durchschnitt wird gemerkt, damit man danach den Unterschied sieht."""
    m = METER
    if not m:
        raise ApiError("Es wird noch nichts gemessen.")
    prev = (CFG.get("power_reset") or {}).get("t", 0)
    avg, hours = _hist_avg(m, prev)
    now = int(time.time())
    with cfg_lock:
        CFG["power_reset"] = {"t": now, "before_w": round(avg, 1) if avg is not None and hours >= 1 else None, "before_h": round(hours, 1)}
        save_config()
    m.hmin.clear()
    m.hhour.clear()
    m.am = m.ah = None
    m.save()
    audit(req.user, "Stromverlauf zurückgesetzt")
    return {"ok": True}


def power_month(days, price):
    """Kosten dieses Monats bisher, Hochrechnung bis Monatsende und Trend (letzte 24 h gegen die 6 Tage davor)."""
    now_dt = datetime.now()
    prefix = now_dt.strftime("%Y-%m")
    wh = sum(d.get("wh", 0) for k, d in days.items() if k.startswith(prefix))
    out = {"wh": round(wh), "forecast_wh": None, "trend": None, "since": None}
    if not METER:
        return out
    now = time.time()
    rec = list(METER.hhour) + list(METER.hmin)
    recent = [x[1] for x in rec if x[0] >= now - 7 * 86400]
    since = min((x[0] for x in rec), default=now)
    if since > now_dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp():
        out["since"] = since                                           # der Monat ist noch nicht von Anfang an aufgezeichnet
    if recent and now - since >= 3600:
        day = [x[1] for x in rec if x[0] >= now - 86400]                  # was zuletzt los war ...
        longer = [x[1] for x in rec if x[0] >= now - 30 * 86400]          # ... und was das Panel über die Zeit gelernt hat
        day = day or longer                                                # war der Server länger als einen Tag aus, gibt es „zuletzt“ nicht: dann zählt alles Gelernte
        a, b = sum(day) / len(day), sum(longer) / len(longer)
        avg = b if now - since < 2 * 86400 else 0.5 * a + 0.5 * b         # in den ersten 2 Tagen gibt es nichts Älteres zum Mischen
        out["forecast_wh"] = round(avg * 24 * 30)                          # auf einen Monat (30 Tage) hochgerechnet
    last = [x[1] for x in rec if x[0] >= now - 86400]
    before = [x[1] for x in rec if now - 7 * 86400 <= x[0] < now - 86400]
    if last and len(before) >= 6 and now - since >= 2 * 86400:
        a, b = sum(last) / len(last), sum(before) / len(before)
        out["trend"] = {"now": round(a, 1), "before": round(b, 1), "pct": round((a - b) / b * 100) if b > 0 else 0}
    return out


def power_summary(admin):
    with power_lock:
        p = dict(POWER)
    ec = eco_cfg()
    days = dict(METER.stats["days"]) if METER else {}
    today = days.get(datetime.now().strftime("%Y-%m-%d"), {})

    def tot(key, ds):
        return sum(d.get(key, 0) for d in ds)
    allv = list(days.values())
    off = (METER.stats["bins"]["off"] if METER else {})
    p["eco"] = {"on": ec["on"], "price": ec["price"], "month": power_month(days, ec["price"]),
                "turbo": turbo_state(), "failed": list((CFG.get("eco") or {}).get("failed", [])),
                "applied": [ECO_EXTRAS[k][0] for k in (CFG.get("eco") or {}).get("applied", []) if k in ECO_EXTRAS],
                "baseline_ready": any(v[1] >= 12 for v in off.values()),
                "today": {"wh": round(tot("wh", [today])), "saved_wh": round(max(0, tot("hdd_wh", [today])) + max(0, tot("cpu_wh", [today]))),
                          "hdd_wh": round(max(0, tot("hdd_wh", [today]))), "cpu_wh": round(max(0, tot("cpu_wh", [today])))},
                "total": {"wh": round(tot("wh", allv)), "saved_wh": round(max(0, tot("hdd_wh", allv)) + max(0, tot("cpu_wh", allv))),
                          "hdd_wh": round(max(0, tot("hdd_wh", allv))), "cpu_wh": round(max(0, tot("cpu_wh", allv))),
                          "days": len(days), "eco_h": round(tot("eco_s", allv) / 3600, 1)}}
    if admin:
        p["settings"] = {k: ec[k] for k in ("hdd_w", "base_w", "idle_w", "max_w", "plug_url", "plug_user")}
        p["settings"]["plug_pass_set"] = bool(ec.get("plug_pass"))     # das Passwort selbst geht nie zurück ins Browserfenster
        p["settings"]["base_auto"] = {"w": AUTO_BASE[0], "text": AUTO_BASE[1]}
        groups = eco_groups()
        p["settings"]["extras"] = [{"key": k, "label": v[0], "text": v[1], "risk": v[2], "avail": bool(groups.get(k)),
                                    "on": bool(ec["extras"].get(k, v[3]))} for k, v in ECO_EXTRAS.items()]
    return p


def _sysw(path, val):
    try:
        with open(path, "w") as f:
            f.write(str(val))
        return True
    except OSError:
        return False


def _usb_sleepable(dev):
    """Tastaturen/Mäuse (HID) und USB-Speicher nie schlafen legen: sie würden hängen oder Daten verzögern."""
    classes = {_read(p).strip() for p in glob.glob(dev + "/*:*/bInterfaceClass")}
    return not classes & {"03", "08"} and _read(dev + "/bDeviceClass").strip() not in ("03", "08")


def eco_groups():
    """Alle Einstellungen, die der Öko-Modus ändern kann, nach Maßnahme geordnet: {Schlüssel: [(Datei, Öko-Wert)]}.
    Leere Liste = auf diesem Server nicht möglich."""
    g = {k: [] for k in ("cpu", "turbo") + tuple(ECO_EXTRAS)}
    for pol in sorted(glob.glob(CPU_DIR + "/cpu[0-9]*/cpufreq")):
        drv = _read(pol + "/scaling_driver").strip()
        avail = _read(pol + "/scaling_available_governors").split()
        pref = _read(pol + "/energy_performance_available_preferences").split()
        epb = os.path.dirname(pol) + "/power/energy_perf_bias"
        if "balance_power" in pref:                                   # intel_pstate (HWP), amd-pstate-epp: Energie-Vorgabe statt Taktbremse
            if "powersave" in avail:                                  # im Regler „performance“ nimmt der Treiber die Energie-Vorgabe nicht an: erst umstellen
                g["cpu"].append((pol + "/scaling_governor", "powersave"))
            g["cpu"].append((pol + "/energy_performance_preference", "balance_power"))
        elif drv.endswith("pstate") and "powersave" in avail:
            g["cpu"].append((pol + "/scaling_governor", "powersave"))
        else:
            gov = next((x for x in ("schedutil", "ondemand", "conservative") if x in avail), None)
            if gov:
                g["cpu"].append((pol + "/scaling_governor", gov))
        if "balance_power" not in pref and os.path.exists(epb):       # ältere Intel-Prozessoren ohne HWP: Energie-Vorgabe im Prozessor (0 schnell … 15 sparsam)
            g["cpu"].append((epb, "8"))
    if os.path.exists(CPU_DIR + "/intel_pstate/no_turbo"):
        g["turbo"].append((CPU_DIR + "/intel_pstate/no_turbo", "1"))
    elif os.path.exists(CPU_DIR + "/cpufreq/boost"):
        g["turbo"].append((CPU_DIR + "/cpufreq/boost", "0"))
    else:                                                             # neuere Kernel (AMD): Turbo je Prozessorgruppe
        for f in sorted(glob.glob(CPU_DIR + "/cpu[0-9]*/cpufreq/boost")):
            g["turbo"].append((f, "0"))
    for f in sorted(glob.glob("/sys/class/scsi_host/host*/link_power_management_policy")):
        if _read(f).strip():
            g["sata"].append((f, "med_power_with_dipm"))
    if os.path.exists("/sys/module/snd_hda_intel/parameters/power_save"):
        g["audio"].append(("/sys/module/snd_hda_intel/parameters/power_save", "1"))
    if os.path.exists("/proc/sys/kernel/nmi_watchdog"):
        g["nmi"].append(("/proc/sys/kernel/nmi_watchdog", "0"))
    for dev in sorted(glob.glob("/sys/bus/usb/devices/*")):
        if os.path.exists(dev + "/power/control") and _usb_sleepable(dev):
            g["usb"].append((dev + "/power/control", "auto"))
    for dev in sorted(glob.glob("/sys/bus/pci/devices/*")):
        cls = _read(dev + "/class").strip()[:4]                       # 0x01 Speicher-Controller, 0x02 Netzwerk: bleiben unberührt
        if os.path.exists(dev + "/power/control") and cls not in ("0x01", "0x02"):
            g["pci"].append((dev + "/power/control", "auto"))
    if os.path.exists("/sys/module/pcie_aspm/parameters/policy"):
        g["aspm"].append(("/sys/module/pcie_aspm/parameters/policy", "powersave"))
    if os.path.exists("/proc/sys/vm/dirty_writeback_centisecs"):
        g["writeback"].append(("/proc/sys/vm/dirty_writeback_centisecs", "1500"))
    return g


def _read_val(path):
    s = _read(path).strip()
    m = re.search(r"\[([^\]]+)\]", s)
    return m.group(1) if m else s


def turbo_state():
    """True = Turbo-Takt an, False = aus, None = auf diesem Server nicht schaltbar."""
    g = eco_groups()["turbo"]
    vals = [_read_val(p) == ("0" if v == "1" and "no_turbo" in p else "1") for p, v in g if _read_val(p) != ""]
    return None if not vals else any(vals)


def eco_apply(on):
    """Öko-Modus ein- oder ausschalten. Die alten Werte werden gemerkt und beim Ausschalten zurückgeschrieben."""
    ec = eco_cfg()
    saved = ec["saved"]
    failed = []
    if on:
        g = eco_groups()
        keys = ["cpu", "turbo"] + [k for k, v in ECO_EXTRAS.items() if ec["extras"].get(k, v[3])]   # Turbo-Takt ist im Öko-Modus immer aus
        for key in keys:
            bad = False
            for path, val in g[key]:
                if path not in saved:
                    old = _read(path).strip()
                    m = re.search(r"\[([^\]]+)\]", old)               # z.B. "[default] performance powersave" -> "default"
                    old = m.group(1) if m else old
                    if old:
                        saved[path] = old
                bad |= not _sysw(path, val) or _read_val(path) != val   # nachlesen: manche Treiber nehmen den Wert stillschweigend nicht an
            if bad and key in ("cpu", "turbo"):
                failed.append(key)
    else:
        for path, old in reversed(list(saved.items())):               # umgekehrt: erst Energie-Vorgabe, dann Regler
            _sysw(path, old)
        saved = {}
    g = eco_groups() if on else {}                                      # nicht unter der Sperre berechnen (liest Dateien und die Einstellungen)
    with cfg_lock:
        e = dict(ECO_DEFAULTS)
        e.update(CFG.get("eco") or {})
        e.update(saved=saved, on=bool(on), failed=failed, applied=[k for k, v in ECO_EXTRAS.items() if e["extras"].get(k, v[3]) and g.get(k)] if on else [])
        CFG["eco"] = e
        save_config()


def api_eco_set(req):
    b = req.body
    new = {}
    if "calibrate_w" in b:                                               # „Mein Messgerät zeigt X Watt“: den Zuschlag (oder die Schätzung) so verschieben, dass es stimmt
        try:
            real = float(str(b["calibrate_w"]).replace(",", "."))
        except ValueError:
            raise ApiError("Bitte eine Zahl eintragen, zum Beispiel 42.")
        if not 1 <= real <= 2000:
            raise ApiError("Der Wert muss zwischen 1 und 2000 Watt liegen.")
        with power_lock:
            p = dict(POWER)
        if p["watts"] is None:
            raise ApiError("Es gibt noch keinen Messwert. Bitte warte einen Moment.")
        if p["full"] and p["kind"] == "measured":
            raise ApiError("Dein Wert kommt schon vom ganzen Server (Steckdose oder Plattform-Sensor). Da muss nichts abgeglichen werden.")
        ec0, delta = eco_cfg(), real - p["watts"]
        if p["kind"] == "estimated":
            new["idle_w"] = round(max(1.0, ec0["idle_w"] + delta), 1)
            new["max_w"] = round(max(new["idle_w"], ec0["max_w"] + delta), 1)
        else:
            new["base_w"] = round(min(500.0, max(0.0, base_w_of(ec0) + delta)), 1)
        audit(req.user, f"Stromanzeige abgeglichen: Messgerät {real:g} W, Panel zeigte {p['watts']:g} W")
    if "base_w" in b and str(b["base_w"] if b["base_w"] is not None else "").strip() == "":
        new["base_w"] = None                                           # leer = automatisch schätzen
    if isinstance(b.get("extras"), dict):
        new["extras"] = {k: bool(b["extras"][k]) for k in ECO_EXTRAS if k in b["extras"]}
    for k, lo, hi, label in (("price", 0, 5, "Strompreis"), ("hdd_w", 0, 30, "Ersparnis pro Festplatte"), ("base_w", 0, 500, "Zuschlag"),
                             ("idle_w", 1, 1000, "Leerlauf-Leistung"), ("max_w", 1, 2000, "Volllast-Leistung")):
        if k in b and k not in new:
            try:
                v = float(b[k])
            except (TypeError, ValueError):
                raise ApiError(f"Ungültiger Wert: {label}.")
            if not lo <= v <= hi:
                raise ApiError(f"{label}: Der Wert muss zwischen {lo} und {hi} liegen.")
            new[k] = v
    if "plug_url" in b:
        u = str(b["plug_url"]).strip().rstrip("/")
        if u and not re.fullmatch(r"https?://[A-Za-z0-9.\-]{1,200}(:\d{1,5})?", u):
            raise ApiError("Die Adresse der Steckdose muss so aussehen: http://192.168.178.50")
        new["plug_url"] = u
    if "plug_user" in b:
        new["plug_user"] = str(b["plug_user"]).strip()[:64]
        if not new["plug_user"]:
            new["plug_pass"] = ""                                      # ohne Benutzername kein Passwort
    if b.get("plug_pass"):                                             # leer = unverändert lassen
        new["plug_pass"] = str(b["plug_pass"])[:128]
    ec = eco_cfg()
    if new.get("max_w", ec["max_w"]) < new.get("idle_w", ec["idle_w"]):
        raise ApiError("Die Volllast-Leistung darf nicht kleiner sein als die Leerlauf-Leistung.")
    with cfg_lock:
        e = dict(ECO_DEFAULTS)
        e.update(CFG.get("eco") or {})
        e.update(new)
        CFG["eco"] = e
        save_config()
    if "on" in b or ("extras" in new and ec["on"]):
        want = bool(b["on"]) if "on" in b else ec["on"]
        if ec["on"]:
            eco_apply(False)
        if want:
            eco_apply(True)
        audit(req.user, "Öko-Modus " + ("eingeschaltet" if want else "ausgeschaltet"))
    elif new:
        audit(req.user, "Strom-Einstellungen geändert")
    return power_summary(True)


def server_alerts(admin, nas=None):
    """Alles, was der Server dir zu sagen hat, an einer Stelle (für die Statuszeile oben auf der Startseite). Prozessor, Speicher, Platten, Dienste und Backup zeigt die Startseite selbst."""
    out = []

    def add(i, lvl, title, text, go=""):
        out.append({"id": i, "level": lvl, "title": title, "text": text, "go": go})
    fans = (SAMPLER.snapshot(False).get("fans") if SAMPLER else None) or []
    for f in fans:
        if f.get("state") == "bad":
            add("fan:" + f["id"], "bad", f"{f['label']} steht still" if f["rpm"] < 30 else f"{f['label']} dreht kaum",
                (f"Der Lüfter meldet {f['rpm']} U/min, hat aber früher gedreht. Ist er abgesteckt oder defekt? Ohne Kühlung kann der Server zu heiß werden." if f["rpm"] < 100 else f"Er dreht nur mit {f['rpm']} U/min, obwohl es warm ist."), "#/server")
    if admin and FANCTL and fc_cfg()["on"] and FANCTL.err:
        add("fanctl", "warn", "Lüftersteuerung", FANCTL.err, "#/server")
    try:
        p = PING.summary()
        if p.get("lvl") == "bad":
            add("ping", "warn", "Internet: " + str(p.get("q") or "gestört"), "Der Server erreicht das Internet nicht richtig. Prüfe Router und Kabel.", "#/overview")
    except Exception:
        pass
    if admin:
        if nas:
            if not nas.get("mounted"):
                add("nas-mount", "bad", "NAS nicht erreichbar", "Der NAS-Speicher ist nicht eingehängt. Prüfe die Platten und Kabel.", "#/nas")
            elif nas.get("degraded"):
                add("nas-deg", "bad", "NAS: eine Platte fehlt oder ist defekt", "Die Daten sind noch da, aber nicht mehr doppelt gesichert. Stecke eine Ersatzplatte an.", "#/nas")
            elif nas.get("pct") is not None and not nas.get("growing"):
                add("nas-sync", "warn", "NAS gleicht gerade ab", f"Der Abgleich ist bei {nas['pct']:.0f} %. In der Zeit sind die Daten weniger sicher.", "#/nas")
        sec = sum(1 for x in UPD["pkgs"] if x.get("security"))
        if sec:
            add("upd-sec", "warn", f"{sec} Sicherheitsupdate{'s' if sec > 1 else ''} offen", "Installiere sie unter Server → Updates.", "#/server")
        if UPD["checked"] and reboot_needed():
            add("reboot", "warn", "Neustart nötig", "Ein Update (zum Beispiel der Kernel) wirkt erst nach einem Neustart.", "#/server")
        if SU.get("found"):
            add("su-new", "info", "Neue ServerPanel-Version", f"Version {SU['found']['build']} liegt bereit. Installieren unter Server → Neue ServerPanel-Version.", "#/server")
        out.extend(net_alerts(True))
        out.extend(gm_alerts())
        now = time.time()
        n_fail = sum(1 for ts in _fails.values() for t in ts if now - t < 600)
        if n_fail >= 3:
            add("logins", "warn", "Falsche Anmeldungen", f"In den letzten 10 Minuten gab es {n_fail} falsche Anmeldeversuche am ServerPanel.", "#/server")
    return out


def api_metrics(req):
    d = SAMPLER.snapshot(req.q1("history") == "1")
    d["power"] = power_summary(req.sess.get("admin", False))
    d["health"] = health_brief() if req.sess.get("admin", False) else None
    d["info"] = system_info()
    d["disks"] = disk_list()
    d["failed_services"] = failed_services()
    d["ping"] = PING.summary()
    d["nas"] = nas_brief() if req.sess.get("admin", False) else None
    d["alerts"] = server_alerts(req.sess.get("admin", False), d["nas"])
    d["version"] = VERSION_FULL                                  # damit eine offene Seite merkt, dass das ServerPanel aktualisiert wurde
    d["now"] = int(time.time())
    return d


