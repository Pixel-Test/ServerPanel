# Datei: py/ueberwachung.py
# Überwachung: eigene Wächter für Ports, Webseiten, Dienste und Programme mit Meldung bei Ausfall.

# ================================================================ ÜBERWACHUNG (eigene Wächter auf der Startseite)
WATCH_KINDS = ("port", "http", "service", "process", "game")
WATCH_MAX = 40
HOST_RE = re.compile(r"^[A-Za-z0-9.\-:]{1,253}$")
UNIT_RE = re.compile(r"^[A-Za-z0-9@._:\\-]{1,100}$")
WATCH_STATE = {}                     # id -> {"state": ok|warn|bad|wait, "ms": .., "msg": .., "since": .., "checked": .., "fails": ..}
watch_lock = threading.Lock()
watch_kick = threading.Event()
WATCH_INTERVAL = int(os.environ.get("SERVERPANEL_WATCH_INTERVAL", "10"))


def watch_clean(it):
    """Prüft einen Wächter aus der Oberfläche und gibt ihn bereinigt zurück (oder wirft ApiError)."""
    if not isinstance(it, dict):
        raise ApiError("Ungültiger Eintrag.")
    name = str(it.get("name", "")).strip()
    if not name or len(name) > 40 or any(ord(c) < 32 for c in name):
        raise ApiError("Bitte gib einen Namen ein (höchstens 40 Zeichen).")
    kind = it.get("kind")
    if kind not in WATCH_KINDS:
        raise ApiError("Unbekannte Art der Überwachung.")
    out = {"id": str(it.get("id") or secrets.token_hex(4)), "name": name, "kind": kind, "notify": it.get("notify") is not False}
    if not re.fullmatch(r"[a-f0-9]{8}", out["id"]):
        out["id"] = secrets.token_hex(4)
    if kind == "port":
        host = str(it.get("host") or "127.0.0.1").strip()
        if not HOST_RE.match(host):
            raise ApiError("Der Rechnername oder die Adresse ist ungültig.")
        try:
            port = int(it.get("port"))
        except (TypeError, ValueError):
            raise ApiError("Bitte gib eine Portnummer ein (1 bis 65535).")
        if not 1 <= port <= 65535:
            raise ApiError("Die Portnummer muss zwischen 1 und 65535 liegen.")
        out.update(host=host, port=port)
    elif kind == "http":
        url = str(it.get("url", "")).strip()
        if not re.match(r"^https?://[^\s]{1,290}$", url):
            raise ApiError("Die Adresse muss mit http:// oder https:// beginnen.")
        out["url"] = url
    elif kind == "service":
        t = str(it.get("target", "")).strip()
        if not UNIT_RE.match(t):
            raise ApiError("Der Name des Dienstes ist ungültig.")
        out["target"] = t
    elif kind == "game":
        t = str(it.get("target", "")).strip()
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,59}", t) or t not in (gm_cfg().get("servers") or {}):
            raise ApiError("Diesen Spiele-Server gibt es nicht.")
        out["target"] = t
    else:
        t = str(it.get("target", "")).strip()
        if not t or len(t) > 60 or any(ord(c) < 32 for c in t):
            raise ApiError("Bitte gib den Namen des Programms ein.")
        out["target"] = t
    return out


def watch_target_text(it):
    k = it["kind"]
    if k == "port":
        return f"Port {it['port']} auf {it['host']}"
    if k == "http":
        return it["url"]
    if k == "service":
        return "Dienst " + it["target"]
    if k == "game":
        return "Spiele-Server " + str(((gm_cfg().get("servers") or {}).get(it["target"]) or {}).get("name") or it["target"])
    return "Programm " + it["target"]


def _check_port(it):
    t0 = time.time()
    try:
        s = socket.create_connection((it["host"], it["port"]), timeout=3)
        s.close()
        return True, int((time.time() - t0) * 1000), "Port antwortet"
    except socket.timeout:
        return False, 0, "Keine Antwort (Zeitüberschreitung)"
    except socket.gaierror:
        return False, 0, "Adresse nicht gefunden"
    except OSError as e:
        return False, 0, "Verbindung abgelehnt" if e.errno == errno.ECONNREFUSED else (e.strerror or "Nicht erreichbar")


def _check_http(it):
    import ssl
    import urllib.request
    import urllib.error
    ctx = ssl.create_default_context()
    ctx.check_hostname = False                      # eigene Server haben oft selbst ausgestellte Zertifikate
    ctx.verify_mode = ssl.CERT_NONE
    t0 = time.time()
    req = urllib.request.Request(it["url"], headers={"User-Agent": "ServerPanel-Wächter"})
    try:
        with urllib.request.urlopen(req, timeout=5, context=ctx) as r:
            code = r.status
    except urllib.error.HTTPError as e:
        code = e.code
    except Exception as e:
        reason = getattr(e, "reason", e)
        return False, 0, "Nicht erreichbar: " + str(reason)[:80]
    ms = int((time.time() - t0) * 1000)
    if code < 400:
        return True, ms, f"Antwort {code}"
    return False, ms, f"Fehlerantwort {code}"


def _check_service(it):
    rc, out, err = run(["systemctl", "is-active", it["target"]], timeout=10)
    s = (out or "").strip() or (err or "").strip()
    if rc == 0 and s == "active":
        return True, 0, "Dienst läuft"
    return False, 0, {"inactive": "Dienst ist gestoppt", "failed": "Dienst ist gestört", "unknown": "Dienst unbekannt"}.get(s, s[:60] or "Dienst läuft nicht")


def _check_process(it):
    want = it["target"].lower()
    n = 0
    for p in os.listdir("/proc"):
        if not p.isdigit():
            continue
        try:
            with open(f"/proc/{p}/comm") as f:
                comm = f.read().strip().lower()
            if comm == want:
                n += 1
                continue
            with open(f"/proc/{p}/cmdline", "rb") as f:
                cl = f.read().replace(b"\0", b" ").decode("utf-8", "replace").lower()
            if want in cl and int(p) != os.getpid():
                n += 1
        except OSError:
            continue
    if n:
        return True, 0, f"{n} Prozess{'e' if n > 1 else ''} aktiv"
    return False, 0, "Programm läuft nicht"


def _check_game(it):
    c = gm_cfg()
    rec = (c.get("servers") or {}).get(it["target"])
    if not c.get("enabled"):
        return False, 0, "Spiele-Server sind ausgeschaltet"
    if not rec:
        return False, 0, "Diesen Server gibt es nicht mehr"
    v = gm_view(rec)
    st = v["state"]
    if st == "running":
        return True, 0, "Läuft · " + (f"{len(v['players'])} Spieler" if v["players"] else "niemand online") + (f" · {nf_mb(v['rss_mb'])}" if v.get("rss_mb") else "")
    if st == "standby":
        return True, 0, "Standby (schläft, wacht bei Anfrage auf)"
    if st in ("starting", "stopping", "restarting", "backup", "restore", "updating", "javainst", "creating", "copying", "unpacking", "checking", "rights", "importing"):
        return True, 0, {"starting": "Startet", "stopping": "Wird beendet", "restarting": "Startet neu"}.get(st, GM_PHASE_TXT.get(st, st))
    if st == "crashed":
        return False, 0, "Abgestürzt"
    if st == "failed":
        return False, 0, "Fehler: " + str(v.get("err") or "")[:70]
    return False, 0, "Server ist aus"


def nf_mb(mb):
    return f"{mb / 1024:.1f} GB".replace(".", ",") if mb >= 1024 else f"{mb} MB"


GM_PHASE_TXT = {"backup": "Sicherung läuft", "restore": "Wird wiederhergestellt", "updating": "Wird aktualisiert", "javainst": "Java wird installiert", "creating": "Wird erstellt", "copying": "Wird kopiert", "unpacking": "Wird entpackt",
                "checking": "Wird geprüft", "rights": "Rechte werden gesetzt", "importing": "Wird importiert"}


def watch_check(it):
    fn = {"port": _check_port, "http": _check_http, "service": _check_service, "process": _check_process, "game": _check_game}[it["kind"]]
    try:
        return fn(it)
    except Exception as e:
        return False, 0, "Prüfung fehlgeschlagen: " + str(e)[:60]


def _watch_apply(it, res):
    ok, ms, msg = res
    now = int(time.time())
    with watch_lock:
        s = WATCH_STATE.get(it["id"]) or {"state": "wait", "since": now, "fails": 0}
        if ok:
            new = "ok"
            s["fails"] = 0
        else:
            s["fails"] = s.get("fails", 0) + 1
            new = "bad" if s["fails"] >= 2 else ("bad" if s["state"] == "bad" else "warn")
        old = s["state"]
        if new != old:
            s["since"] = now
        s.update(state=new, ms=ms, msg=msg, checked=now)
        if new == "bad" and old != "bad":
            s["_bad_at"] = now
        WATCH_STATE[it["id"]] = s
        bad_at = s.get("_bad_at", now)
    if it.get("notify") is False:
        return
    if new == "bad" and old != "bad":
        notify("watch", f"🔴 „{it['name']}“ ist offline. {msg}", key="w" + it["id"], min_gap=60)
    elif new == "ok" and old == "bad":
        mins = max(1, int((now - bad_at) / 60))
        notify("watch", f"🟢 „{it['name']}“ ist wieder online (war ca. {mins} Min offline).", key="w" + it["id"] + "ok", min_gap=60)


def watcher():
    from concurrent.futures import ThreadPoolExecutor
    pool = ThreadPoolExecutor(max_workers=8)
    while True:
        with cfg_lock:
            items = [dict(x) for x in CFG.get("watches", [])]
        with watch_lock:
            for k in [k for k in WATCH_STATE if k not in {i["id"] for i in items}]:
                del WATCH_STATE[k]
        futs = [(it, pool.submit(watch_check, it)) for it in items]
        for it, f in futs:
            try:
                _watch_apply(it, f.result(timeout=30))
            except Exception:
                _watch_apply(it, (False, 0, "Prüfung hat zu lange gedauert"))
        check_alerts()
        watch_kick.wait(WATCH_INTERVAL)
        watch_kick.clear()


def api_watches(req):
    with cfg_lock:
        items = [dict(x) for x in CFG.get("watches", [])]
    admin = bool(req.sess and req.sess.get("admin"))
    out = []
    for it in items:
        with watch_lock:
            s = dict(WATCH_STATE.get(it["id"]) or {"state": "wait", "ms": 0, "msg": "Wird geprüft …", "since": int(time.time())})
        d = {"id": it["id"], "name": it["name"], "kind": it["kind"], "state": s["state"], "ms": s.get("ms", 0), "msg": s.get("msg", ""), "since": s.get("since"), "notify": it.get("notify") is not False, "target_text": watch_target_text(it) if admin else ""}
        if admin:
            d.update({k: it[k] for k in ("host", "port", "url", "target") if k in it})
        out.append(d)
    return {"items": out, "now": int(time.time()), "max": WATCH_MAX, "layout": layout_get()}


def api_watches_save(req):
    items = req.body.get("items")
    if not isinstance(items, list) or len(items) > WATCH_MAX:
        raise ApiError(f"Es sind höchstens {WATCH_MAX} Einträge möglich.")
    clean = [watch_clean(i) for i in items]
    if len({i["id"] for i in clean}) != len(clean):
        raise ApiError("Doppelte Einträge.")
    with cfg_lock:
        CFG["watches"] = clean
        save_config()
    audit(req.user, f"Überwachung geändert ({len(clean)} Einträge)")
    watch_kick.set()
    return {"ok": True, "count": len(clean)}


def api_watches_test(req):
    it = watch_clean(req.body.get("item") or {})
    ok, ms, msg = watch_check(it)
    return {"ok": ok, "ms": ms, "msg": msg}


def api_watches_listening(req):
    """Welche Ports sind auf diesem Server offen, und welches Programm gehört dazu?"""
    inodes = {}
    for p in os.listdir("/proc"):
        if not p.isdigit():
            continue
        try:
            comm = open(f"/proc/{p}/comm").read().strip()
            for fd in os.listdir(f"/proc/{p}/fd"):
                try:
                    l = os.readlink(f"/proc/{p}/fd/{fd}")
                except OSError:
                    continue
                if l.startswith("socket:["):
                    inodes[l[8:-1]] = comm
        except OSError:
            continue
    ports = {}
    for fn in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            lines = open(fn).read().splitlines()[1:]
        except OSError:
            continue
        for ln in lines:
            f = ln.split()
            if len(f) > 9 and f[3] == "0A":
                port = int(f[1].rsplit(":", 1)[1], 16)
                ports.setdefault(port, inodes.get(f[9], ""))
    return {"ports": [{"port": p, "program": ports[p]} for p in sorted(ports)][:60]}


