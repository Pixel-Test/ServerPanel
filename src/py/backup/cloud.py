# Datei: py/backup/cloud.py
# Backup in die Cloud (WebDAV, S3, Google Drive, Dropbox) mit dem Programm rclone. Läuft getrennt vom Festplatten-Backup und
# parallel dazu. Verschlüsselt (rclone crypt), mit Geschwindigkeitsbegrenzung, niedriger Priorität und alten Ständen im Archiv.

# ================================================================ CLOUD-BACKUP
CLOUD_DIR = os.path.join(DATA, "cloud")
CLOUD_CONF = os.path.join(CLOUD_DIR, "rclone.conf")        # enthält Zugangsdaten und Schlüssel: nur root darf lesen (0600)
CLOUD_JSON = os.path.join(CLOUD_DIR, "cloud.json")         # nur Einstellungen ohne Geheimnisse
CLOUD_MARK = ".serverpanel-cloud"
CLOUD_DEFAULTS = {"type": "", "label": "", "path": "serverpanel-backup", "encrypt": True, "bw_day": 8.0, "bw_night": 0.0, "night_from": "23:00", "night_to": "06:00",
                  "dl_limit": 0.0, "keep_days": 30, "schedule_enabled": True, "schedule_time": "04:00", "last_auto_date": "", "last_upload": {}}
CLOUD_TYPES = {"webdav", "s3", "drive", "dropbox"}
cloud_lock = threading.Lock()
cloud_cfg_lock = threading.RLock()
CLOUD = dict(CLOUD_DEFAULTS)
cloud_job = {"running": False, "kind": "", "msg": "", "bytes": 0, "total": 0, "speed": 0, "files": 0, "total_files": 0, "eta": 0, "started": 0.0, "src": ""}
cloud_last = {"upload": {"ok": None, "msg": "", "time": ""}, "restore": {"ok": None, "msg": "", "time": "", "dest": ""}}
cloud_install = {"state": "", "error": ""}
cloud_proc = {"p": None, "cancel": False}


def cloud_load():
    CLOUD.clear()
    CLOUD.update(CLOUD_DEFAULTS)
    try:
        with open(CLOUD_JSON) as f:
            d = json.load(f)
        if isinstance(d, dict):
            CLOUD.update({k: v for k, v in d.items() if k in CLOUD_DEFAULTS})
    except (OSError, ValueError):
        pass
    if isinstance(CLOUD.get("last_upload"), dict) and CLOUD["last_upload"].get("msg"):
        cloud_last["upload"] = CLOUD["last_upload"]


def cloud_save():
    os.makedirs(CLOUD_DIR, mode=0o700, exist_ok=True)
    tmp = CLOUD_JSON + ".tmp"
    with open(tmp, "w") as f:
        json.dump(CLOUD, f, indent=2)
    os.chmod(tmp, 0o600)
    os.replace(tmp, CLOUD_JSON)


def rclone_bin():
    return shutil.which("rclone")


def rclone_version():
    b = rclone_bin()
    if not b:
        return ""
    rc, out, _ = run([b, "version"], timeout=15)
    m = re.search(r"rclone v?([\w.\-+]+)", out or "")
    return m.group(1) if rc == 0 and m else ""


def cloud_connected():
    return bool(CLOUD.get("type")) and os.path.isfile(CLOUD_CONF)


def mbit_bytes(m):
    return max(0, int(float(m) * 1e6 / 8))


def bwlimit_arg(up_only=True):
    """Upload-Grenze für rclone (tagsüber, nachts). Zeiten ohne Fehler: nachts darf es optional schneller sein."""
    d = mbit_bytes(CLOUD.get("bw_day") or 0)
    n = mbit_bytes(CLOUD.get("bw_night") or 0) or d
    f, t = CLOUD.get("night_from") or "23:00", CLOUD.get("night_to") or "06:00"
    def v(x):
        return f"{x}B" if x else "off"
    if n == d or not (re.fullmatch(r"\d\d:\d\d", f) and re.fullmatch(r"\d\d:\d\d", t)):
        return v(d)
    return f"{t},{v(d)} {f},{v(n)}"


def cloud_remember():
    """Ergebnis des letzten Hochladens merken (überlebt einen Neustart des Panels)."""
    try:
        with cloud_cfg_lock:
            CLOUD["last_upload"] = dict(cloud_last["upload"])
            if cloud_connected():
                cloud_save()
    except OSError:
        pass


def cloud_cmd(args, extra_env=None):
    """rclone mit niedriger Priorität (CPU und Festplatte) und festem Konfigurationsort starten."""
    cmd = []
    if shutil.which("nice"):
        cmd += ["nice", "-n", "19"]
    if shutil.which("ionice"):
        cmd += ["ionice", "-c", "3"]
    return cmd + [rclone_bin(), "--config", CLOUD_CONF] + args


def cloud_env():
    env = dict(os.environ)
    env.update(GOMAXPROCS="2", LC_ALL="C")                 # rclone soll höchstens zwei Prozessorkerne nutzen
    return env


def rc_run(args, timeout=60, inp=None, conf=None):
    """rclone kurz ausführen (Auflisten, Test, Löschen). -> (rc, out, err)"""
    if not rclone_bin():
        return 127, "", "rclone ist nicht installiert."
    cmd = cloud_cmd(args)
    if conf:
        cmd[cmd.index(CLOUD_CONF)] = conf
    try:
        p = subprocess.run(cmd, input=inp, capture_output=True, text=True, timeout=timeout, env=cloud_env())
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return 124, "", "Zeitüberschreitung"


def rc_msg(err):
    """Lesbare, kurze Fehlermeldung aus der Ausgabe von rclone (ohne Zugangsdaten)."""
    lines = [l for l in (err or "").splitlines() if l.strip()]
    s = (lines[-1] if lines else "unbekannter Fehler")
    s = re.sub(r"^\d{4}/\d\d/\d\d \d\d:\d\d:\d\d ", "", s)
    s = re.sub(r"^(ERROR|CRITICAL|NOTICE) *: *", "", s)
    s = re.sub(r"https?://[^\s@/]+@", "https://", s)
    for pat, de in (("401 Unauthorized", "Benutzername oder Passwort stimmen nicht."), ("403 Forbidden", "Der Zugriff wurde verweigert (fehlende Rechte)."), ("no such host", "Der Server wurde nicht gefunden. Stimmt die Adresse?"),
                    ("connection refused", "Der Server nimmt keine Verbindung an."), ("i/o timeout", "Zeitüberschreitung: der Server antwortet nicht."), ("certificate", "Das Sicherheitszertifikat des Servers ist ungültig."),
                    ("InvalidAccessKeyId", "Die Zugangs-ID stimmt nicht."), ("SignatureDoesNotMatch", "Der geheime Schlüssel stimmt nicht."), ("NoSuchBucket", "Diesen Bucket gibt es nicht."),
                    ("invalid_grant", "Der Token ist abgelaufen oder ungültig. Bitte einen neuen holen."), ("couldn't find root directory", "Der Cloud-Ordner wurde nicht gefunden.")):
        if pat.lower() in s.lower():
            return de
    return s[:220]


def obscure(pw):
    rc, out, err = rc_run(["obscure", "-"], timeout=15, inp=pw)
    if rc != 0 or not out.strip():
        raise ApiError("Das Passwort konnte nicht vorbereitet werden.")
    return out.strip()


def clean_val(v, name, maxlen=300, req=True):
    v = (v or "").strip() if isinstance(v, str) else ""
    if req and not v:
        raise ApiError(f"Bitte „{name}“ ausfüllen.")
    if any(c in v for c in "\r\n\0") or len(v) > maxlen:
        raise ApiError(f"„{name}“ enthält ungültige Zeichen.")
    return v


def cloud_path(p):
    p = (p or "").strip().strip("/")
    comps = [c for c in p.split("/") if c]
    if not comps or any(c in (".", "..") for c in comps) or any(c in x for c in comps for x in ("\0", "\r", "\n", ":")) or len(p) > 200:
        raise ApiError("Der Ordnername in der Cloud ist ungültig (keine Doppelpunkte, kein „..“).")
    return "/".join(comps)


def lan_http(url):
    """http:// ist nur für Geräte im eigenen Netz erlaubt (private Adresse oder localhost), nie über das Internet."""
    m = re.match(r"http://([^/:@\s]+)(:\d+)?(/\S*)?$", url)
    if not m:
        return False
    host = m.group(1)
    if host == "localhost" or host.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback


def conf_text(b, enc_pw, path):
    """Baut die rclone-Konfiguration: Abschnitt [raw] = Cloud-Konto, [cloud] = verschlüsselte (oder unverschlüsselte) Sicht darauf."""
    t = b.get("type")
    L = ["[raw]"]
    root = path
    if t == "webdav":
        url = clean_val(b.get("url"), "Adresse")
        if not (re.match(r"https://[^\s]+$", url) or lan_http(url)):
            raise ApiError("Die Adresse muss mit https:// beginnen. Nur im eigenen Heimnetz (z. B. 192.168.x.x) ist http:// erlaubt.")
        vendor = b.get("vendor") if b.get("vendor") in ("nextcloud", "owncloud", "other") else "other"
        L += ["type = webdav", f"url = {url}", f"vendor = {vendor}", "user = " + clean_val(b.get("user"), "Benutzer"), "pass = " + obscure(clean_val(b.get("pass"), "Passwort"))]
    elif t == "s3":
        prov = b.get("provider") if b.get("provider") in ("AWS", "Wasabi", "Cloudflare", "Other") else "Other"
        bucket = clean_val(b.get("bucket"), "Bucket", 120)
        if not re.fullmatch(r"[A-Za-z0-9._\-]+", bucket):
            raise ApiError("Der Bucket-Name ist ungültig.")
        L += ["type = s3", f"provider = {prov}", "env_auth = false", "access_key_id = " + clean_val(b.get("access_key"), "Zugangs-ID"), "secret_access_key = " + clean_val(b.get("secret_key"), "Geheimer Schlüssel"),
              "no_check_bucket = true", "acl = private"]
        ep = clean_val(b.get("endpoint"), "Server-Adresse", 200, req=prov in ("Other", "Cloudflare"))
        if ep:
            if not re.match(r"https://[^\s]+$", ep):
                raise ApiError("Die Server-Adresse muss mit https:// beginnen.")
            L.append(f"endpoint = {ep}")
        rg = clean_val(b.get("region"), "Region", 50, req=False)
        if rg:
            L.append(f"region = {rg}")
        root = bucket + "/" + path
    elif t in ("drive", "dropbox"):
        tok = clean_val(b.get("token"), "Token", 6000)
        try:
            tj = json.loads(tok)
            ok = isinstance(tj, dict) and tj.get("access_token")
        except ValueError:
            ok = False
        if not ok:
            raise ApiError("Der Token ist nicht gültig. Er beginnt mit {\"access_token\" und kommt vom Befehl „rclone authorize“.")
        L += [f"type = {t}", "token = " + json.dumps(tj, separators=(",", ":"))]
        if t == "drive":
            L += ["scope = drive"]
    else:
        raise ApiError("Unbekannter Cloud-Dienst.")
    L += ["", "[cloud]"]
    if enc_pw:
        L += ["type = crypt", f"remote = raw:{root}", "filename_encryption = standard", "directory_name_encryption = true", "password = " + obscure(enc_pw)]
    else:
        L += ["type = alias", f"remote = raw:{root}"]
    return "\n".join(L) + "\n"


def write_conf(path, text):
    os.makedirs(CLOUD_DIR, mode=0o700, exist_ok=True)
    os.chmod(CLOUD_DIR, 0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.chmod(path, 0o600)


SAFE_ARGS = ["--timeout", "40s", "--contimeout", "20s", "--retries", "1", "--low-level-retries", "1"]


def cloud_test(conf, encrypted):
    """Verbindung prüfen: Ordner anlegen, Schlüssel-Kennung prüfen oder anlegen. -> Text mit Problem oder ''"""
    rc, out, err = rc_run(["mkdir", "cloud:"] + SAFE_ARGS, timeout=70, conf=conf)
    if rc != 0:
        return "Die Verbindung zur Cloud klappt nicht: " + rc_msg(err)
    rc, out, err = rc_run(["cat", f"cloud:{CLOUD_MARK}"] + SAFE_ARGS, timeout=70, conf=conf)
    if rc == 0 and "serverpanel" in out:
        return ""
    if encrypted:                                                     # liegen im Zielordner schon (fremd verschlüsselte) Dateien?
        m = re.search(r"remote = raw:(.*)", open(conf).read())
        rcr, rawl, _ = rc_run(["lsf", "--max-depth", "1", "raw:" + (m.group(1) if m else "")] + SAFE_ARGS, timeout=70, conf=conf)
        if rcr == 0 and rawl.strip():
            return "In diesem Cloud-Ordner liegen schon verschlüsselte Dateien, die mit diesem Schlüssel nicht lesbar sind. Wähle einen anderen Ordner oder gib den richtigen Schlüssel ein."
    rc4, _, err4 = rc_run(["rcat", f"cloud:{CLOUD_MARK}"] + SAFE_ARGS, timeout=70, inp="serverpanel cloud backup v1\n", conf=conf)
    if rc4 != 0:
        return "In der Cloud kann nicht geschrieben werden: " + rc_msg(err4)
    return ""


def api_cloud_connect(req):
    b = req.body
    if not rclone_bin():
        raise ApiError("Bitte zuerst rclone installieren.")
    if cloud_job["running"] or not cloud_lock.acquire(blocking=False):
        raise ApiError("Es läuft gerade ein Cloud-Backup. Bitte warten.")
    try:
        t = b.get("type")
        if t not in CLOUD_TYPES:
            raise ApiError("Bitte einen Cloud-Dienst wählen.")
        path = cloud_path(b.get("path") or "serverpanel-backup")
        enc = bool(b.get("encrypt", True))
        if not enc and not b.get("confirm_plain"):
            raise ApiError("Bitte bestätige, dass die Dateien unverschlüsselt in die Cloud gehen.")
        key, shown = "", ""
        if enc:
            key = clean_val(b.get("passphrase"), "Schlüssel", 200, req=False)
            if not key:
                key = shown = secrets.token_urlsafe(24)
            elif len(key) < 10:
                raise ApiError("Der Schlüssel ist zu kurz (mindestens 10 Zeichen).")
        label = clean_val(b.get("label"), "Name", 60, req=False) or {"webdav": "WebDAV", "s3": "S3", "drive": "Google Drive", "dropbox": "Dropbox"}[t]
        new = CLOUD_CONF + ".new"
        try:
            write_conf(new, conf_text(b, key, path))
            problem = cloud_test(new, enc)
            if problem:
                raise ApiError(problem)
            os.replace(new, CLOUD_CONF)
        finally:
            try:
                os.unlink(new)
            except OSError:
                pass
        with cloud_cfg_lock:
            CLOUD.update(type=t, label=label, path=path, encrypt=enc)
            n = datetime.now()                                       # gerade erst verbunden: nicht sofort losladen, erst zur eingestellten Uhrzeit (oder auf Knopfdruck)
            CLOUD["last_auto_date"] = n.strftime("%Y-%m-%d") if n.strftime("%H:%M") >= CLOUD["schedule_time"] else ""
            cloud_save()
        audit(req.user, f"Cloud-Backup verbunden: {label}")
        return {"ok": True, "key": shown}
    finally:
        cloud_lock.release()


def api_cloud_disconnect(req):
    if cloud_job["running"]:
        raise ApiError("Es läuft gerade etwas. Bitte warten.")
    if not req.body.get("confirm"):
        raise ApiError("Bitte bestätigen.")
    for p in (CLOUD_CONF, CLOUD_JSON):
        try:
            os.unlink(p)
        except OSError:
            pass
    cloud_load()
    audit(req.user, "Cloud-Backup getrennt (die Dateien in der Cloud bleiben)")
    return {"ok": True}


def api_cloud_settings(req):
    b = req.body
    try:
        day, night, dl = float(b.get("bw_day", 8)), float(b.get("bw_night", 0)), float(b.get("dl_limit", 0))
        keep = int(b.get("keep_days", 30))
    except (TypeError, ValueError):
        raise ApiError("Ungültige Eingabe.")
    if not 0.5 <= day <= 10000 or not 0 <= night <= 10000 or not 0 <= dl <= 10000:
        raise ApiError("Die Geschwindigkeit muss zwischen 0,5 und 10000 Mbit/s liegen (0 = unbegrenzt beim Nachts- und Download-Wert).")
    if not 1 <= keep <= 3650:
        raise ApiError("Alte Versionen aufheben: 1 bis 3650 Tage.")
    at, nf_, nt = b.get("schedule_time", "04:00"), b.get("night_from", "23:00"), b.get("night_to", "06:00")
    for x in (at, nf_, nt):
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", x or ""):
            raise ApiError("Bitte gültige Uhrzeiten eintragen.")
    with cloud_cfg_lock:
        new_sched = bool(b.get("schedule_enabled")) and (not CLOUD["schedule_enabled"] or CLOUD["schedule_time"] != at)
        CLOUD.update(bw_day=day, bw_night=night, dl_limit=dl, keep_days=keep, schedule_enabled=bool(b.get("schedule_enabled")), schedule_time=at, night_from=nf_, night_to=nt)
        if new_sched:
            n = datetime.now()
            CLOUD["last_auto_date"] = n.strftime("%Y-%m-%d") if n.strftime("%H:%M") >= at else ""
        cloud_save()
    audit(req.user, "Cloud-Backup-Einstellungen gespeichert")
    return {"ok": True}


def api_cloud_install(req):
    if rclone_bin():
        return {"ok": True}
    if cloud_install["state"] == "running":
        raise ApiError("Die Installation läuft schon.")
    if not shutil.which("apt-get"):
        raise ApiError("Dieses System hat kein apt-get. Installiere rclone von Hand.")
    cloud_install.update(state="running", error="")
    audit(req.user, "rclone wird installiert (für das Cloud-Backup)")

    def work():
        cmd = ["env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "install", "-y", "-q", "rclone"]
        rc, out, err = run(cmd, timeout=900)
        if rc != 0 or not rclone_bin():
            run(["apt-get", "update", "-q"], timeout=300)
            rc, out, err = run(cmd, timeout=900)
        if rc == 0 and rclone_bin():
            cloud_install.update(state="ok", error="")
        else:
            cloud_install.update(state="failed", error=rc_msg(err or out))
    threading.Thread(target=work, daemon=True).start()
    return {"ok": True}


# ---------------------------------------------------------------- Hochladen
def rc_filter_rules(src, excludes, others):
    """Ausschlüsse des Backups als rclone-Regeln für genau diese Quelle."""
    rules = []

    def esc(s):
        return re.sub(r"([{}\\])", r"\\\1", s)
    base = src.rstrip("/")
    for p in excludes:
        p = (p or "").strip()
        if not p:
            continue
        if p.startswith("/"):
            p = "/" + p.strip("/")
            if p == "/":
                continue
            if p == base:
                return None                                              # die Quelle selbst ist ausgenommen
            if p.startswith(base + "/"):
                rel = esc(p[len(base):])
                rules += [f"- {rel}", f"- {rel}/**"]
        else:
            n = esc(p.rstrip("/"))
            rules += [f"- {n}", f"- {n}/**"]
    for o in others:
        if o != src and o.startswith(base + "/"):
            rel = esc(o[len(base):])
            rules += [f"- {rel}", f"- {rel}/**"]
    return rules


def cloud_sources(cfg):
    full = bool(cfg.get("full_system"))
    wanted = system_sources(cfg.get("target") or "") if full else cfg.get("sources", [])
    srcs = sorted({os.path.normpath(s) for s in wanted if os.path.lexists(s)})
    if not full:
        srcs = [s for s in srcs if not any(s != o and s.startswith(o.rstrip("/") + "/") for o in srcs)]
    return srcs, full


def cloud_excludes(cfg, full):
    tgt = cfg.get("target") or ""
    ex = list(BUILTIN_EXCLUDES) + (FULL_EXCLUDES + [DATA] if full else [CLOUD_DIR]) + list(cfg.get("excludes", [])) + gm_backup_auto_excludes()
    ex.append(CLOUD_DIR)
    if tgt:
        ex += [tgt, os.path.realpath(tgt)]
    return ex


def rc_stream(args, on_stats, errors):
    """rclone mit Fortschrittsanzeige starten und warten. -> Rückgabecode"""
    cmd = cloud_cmd(args + ["-v", "--use-json-log", "--stats", "2s", "--stats-log-level", "NOTICE"])
    p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, env=cloud_env())
    cloud_proc["p"] = p
    try:
        for line in p.stderr:
            try:
                o = json.loads(line)
            except ValueError:
                continue
            if "stats" in o and isinstance(o["stats"], dict):
                on_stats(o["stats"])
            elif o.get("level") in ("error", "critical") and len(errors) < 20:
                errors.append(rc_msg(o.get("msg", "")))
        p.wait()
    finally:
        cloud_proc["p"] = None
    return p.returncode


def cloud_prune(keep_days):
    """Archiv-Ordner älter als keep_days löschen (dort liegen nur geänderte oder gelöschte Dateien alter Stände)."""
    rc, out, err = rc_run(["lsjson", "--dirs-only", "cloud:archiv"] + SAFE_ARGS, timeout=90)
    if rc != 0:
        return 0
    try:
        names = [e["Name"] for e in json.loads(out) if e.get("IsDir")]
    except (ValueError, KeyError):
        return 0
    limit = time.time() - keep_days * 86400
    n = 0
    for name in names:
        if not SNAP_RE.fullmatch(name):
            continue
        try:
            ts = datetime.strptime(name, "%Y-%m-%d_%H%M%S").timestamp()
        except ValueError:
            continue
        if ts < limit and rc_run(["purge", f"cloud:archiv/{name}"] + SAFE_ARGS, timeout=600)[0] == 0:
            n += 1
    return n


def do_cloud_upload(trigger, locked=False):
    if not locked and not cloud_lock.acquire(blocking=False):
        return False
    cloud_job.update(running=True, kind="upload", msg="Cloud-Backup läuft …", bytes=0, total=0, speed=0, files=0, total_files=0, eta=0, started=time.time(), src="")
    cloud_proc["cancel"] = False
    t0 = time.time()
    tmpfiles = []
    try:
        with cfg_lock:
            cfg = json.loads(json.dumps(CFG))
        with cloud_cfg_lock:
            cc = dict(CLOUD)
        blog(f"=== Cloud-Backup gestartet ({trigger}) ===")
        if not rclone_bin() or not cloud_connected():
            raise RuntimeError("Das Cloud-Backup ist nicht eingerichtet.")
        srcs, full = cloud_sources(cfg)
        if not srcs:
            raise RuntimeError("Es ist nichts zum Sichern ausgewählt.")
        ex = cloud_excludes(cfg, full)
        stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        done_b = done_f = 0
        errors, skipped = [], []
        cur = {"b": 0, "tb": 0, "f": 0, "tf": 0}

        def on_stats(s):
            cur.update(b=s.get("bytes", 0), tb=s.get("totalBytes", 0), f=s.get("transfers", 0), tf=s.get("totalTransfers", 0))
            cloud_job.update(bytes=done_b + cur["b"], total=done_b + cur["tb"], files=done_f + cur["f"], total_files=done_f + cur["tf"], speed=s.get("speed", 0), eta=s.get("eta") or 0)
        for s in srcs:
            if cloud_proc["cancel"]:
                raise RuntimeError("Abgebrochen.")
            try:
                empty = not os.listdir(s)
            except OSError as e:
                skipped.append(f"{s}: {e.strerror}")
                continue
            if empty:
                skipped.append(f"{s}: leer (übersprungen, damit nichts versehentlich in der Cloud verschwindet)")
                continue
            rules = rc_filter_rules(s, ex, srcs)
            if rules is None:
                continue
            fd, ff = tempfile.mkstemp(prefix="sp-cloud-filter-", dir=CLOUD_DIR)
            tmpfiles.append(ff)
            with os.fdopen(fd, "w") as f:
                f.write("\n".join(rules) + "\n")
            rel = s.strip("/")
            cloud_job["src"] = s
            cur.update(b=0, tb=0, f=0, tf=0)
            args = ["sync", s, "cloud:current/" + rel if rel else "cloud:current", "--filter-from", ff, "--links", "--one-file-system", "--create-empty-src-dirs",
                    "--backup-dir", "cloud:archiv/" + stamp + ("/" + rel if rel else ""), "--bwlimit", bwlimit_arg(), "--transfers", "2", "--checkers", "2", "--tpslimit", "6",
                    "--buffer-size", "4M", "--timeout", "120s", "--contimeout", "30s", "--retries", "2", "--low-level-retries", "5", "--ignore-errors"]
            errs = []
            rc = rc_stream(args, on_stats, errs)
            if cloud_proc["cancel"]:
                raise RuntimeError("Abgebrochen.")
            done_b += cur["b"]
            done_f += cur["f"]
            if rc != 0:
                errors.append(f"{s}: " + (errs[-1] if errs else f"Fehler {rc}"))
        if errors and len(errors) >= len(srcs) - len(skipped):
            raise RuntimeError(errors[0])
        pruned = 0
        try:
            pruned = cloud_prune(int(cc.get("keep_days", 30)))
        except Exception:
            pass
        dur = time.time() - t0
        blog(f"  Cloud: {done_f} Dateien, {done_b / 1e6:.1f} MB übertragen, {dur:.0f} s" + (f", {pruned} alte Version(en) gelöscht" if pruned else ""))
        warn = (f" – {len(errors)} Ordner mit Fehlern" if errors else "") + (f", {len(skipped)} übersprungen" if skipped else "")
        msg = f"Cloud-Backup fertig: {done_f} Dateien, {cloud_fmt(done_b)} hochgeladen{warn}"
        blog(msg)
        cloud_last["upload"] = {"ok": not errors, "msg": msg, "time": f"{datetime.now():%d.%m.%Y %H:%M}", "warnings": (errors + skipped)[:10]}
        cloud_remember()
        notify("backup_ok" if not errors else "backup_fail", ("☁️ " if not errors else "⚠️ ") + msg)
    except Exception as e:
        blog(f"CLOUD-FEHLER: {e}")
        cloud_last["upload"] = {"ok": False, "msg": str(e), "time": f"{datetime.now():%d.%m.%Y %H:%M}", "warnings": []}
        cloud_remember()
        notify("backup_fail", f"❌ Cloud-Backup fehlgeschlagen: {e}")
    finally:
        for f in tmpfiles:
            try:
                os.unlink(f)
            except OSError:
                pass
        cloud_job["running"] = False
        cloud_lock.release()
    return True


def cloud_fmt(n):
    n = float(n)
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1000 or u == "TB":
            return f"{n:.0f} {u}" if u == "B" else f"{n:.1f} {u}"
        n /= 1000.0


def api_cloud_run(req):
    if not cloud_connected() or not rclone_bin():
        raise ApiError("Das Cloud-Backup ist noch nicht eingerichtet.")
    if not cloud_lock.acquire(blocking=False):
        raise ApiError("Es läuft gerade schon etwas mit der Cloud.")
    audit(req.user, "Cloud-Backup von Hand gestartet")
    cloud_job.update(running=True, kind="upload", msg="Cloud-Backup läuft …", bytes=0, total=0, files=0, total_files=0, speed=0, started=time.time())
    threading.Thread(target=do_cloud_upload, args=("von Hand", True), daemon=True).start()
    time.sleep(0.2)
    return {"ok": True}


def api_cloud_cancel(req):
    p = cloud_proc.get("p")
    if not cloud_job["running"]:
        return {"ok": True}
    cloud_proc["cancel"] = True
    if p:
        try:
            p.terminate()
        except OSError:
            pass
    audit(req.user, "Cloud-Vorgang abgebrochen")
    return {"ok": True}


def cloud_scheduler():
    while True:
        time.sleep(30)
        try:
            with cloud_cfg_lock:
                on, at, lastd = CLOUD["schedule_enabled"], CLOUD["schedule_time"], CLOUD["last_auto_date"]
            now = datetime.now()
            today = now.strftime("%Y-%m-%d")
            if on and cloud_connected() and lastd != today and now.strftime("%H:%M") >= at:
                with cloud_cfg_lock:
                    CLOUD["last_auto_date"] = today
                    cloud_save()
                do_cloud_upload("automatisch")
        except Exception as e:
            blog(f"Cloud-Zeitplan-Fehler: {e}")


# ---------------------------------------------------------------- Ansehen und Wiederherstellen
def cloud_snap(name):
    if name == "current":
        return "current"
    if SNAP_RE.fullmatch(name or ""):
        return "archiv/" + name
    raise ApiError("Ungültiger Stand.")


def api_cloud_versions(req):
    if not cloud_connected() or not rclone_bin():
        raise ApiError("Das Cloud-Backup ist noch nicht eingerichtet.")
    rc, out, err = rc_run(["lsjson", "--dirs-only", "cloud:archiv"] + SAFE_ARGS, timeout=90)
    names = []
    if rc == 0:
        try:
            names = sorted((e["Name"] for e in json.loads(out) if e.get("IsDir") and SNAP_RE.fullmatch(e.get("Name", ""))), reverse=True)
        except (ValueError, KeyError):
            pass
    elif "directory not found" not in (err or "").lower() and "not found" not in (err or "").lower():
        raise ApiError("Die Cloud ist gerade nicht erreichbar: " + rc_msg(err))
    return {"archive": names}


def api_cloud_browse(req):
    if not cloud_connected() or not rclone_bin():
        raise ApiError("Das Cloud-Backup ist noch nicht eingerichtet.")
    base = cloud_snap(req.q1("snapshot") or "current")
    sub = _clean_sub(req.q1("path"))
    rc, out, err = rc_run(["lsjson", f"cloud:{base}/{sub}" if sub else f"cloud:{base}"] + SAFE_ARGS, timeout=120)
    if rc != 0:
        if "not found" in (err or "").lower():
            return {"path": sub, "entries": []}
        raise ApiError("Die Cloud ist gerade nicht erreichbar: " + rc_msg(err))
    try:
        items = json.loads(out)
    except ValueError:
        raise ApiError("Unerwartete Antwort der Cloud.")
    ents = [{"name": e.get("Name", ""), "dir": bool(e.get("IsDir")), "size": max(0, e.get("Size", 0)), "mtime": 0} for e in items[:3000]]
    ents.sort(key=lambda x: (not x["dir"], x["name"].lower()))
    return {"path": sub, "entries": ents}


def _do_cloud_restore(user, snap, sub, dest, is_dir):
    t0 = time.time()
    cloud_job.update(running=True, kind="restore", msg="Cloud-Wiederherstellung läuft …", bytes=0, total=0, files=0, total_files=0, speed=0, started=t0, src="")
    cloud_proc["cancel"] = False
    base = cloud_snap(snap)
    errs = []

    def on_stats(s):
        cloud_job.update(bytes=s.get("bytes", 0), total=s.get("totalBytes", 0), files=s.get("transfers", 0), total_files=s.get("totalTransfers", 0), speed=s.get("speed", 0), eta=s.get("eta") or 0)
    try:
        blog(f"=== Cloud-Wiederherstellen: {snap} /{sub} -> {dest} ===")
        src = f"cloud:{base}/{sub}" if sub else f"cloud:{base}"
        out_path = os.path.join(dest, sub) if sub else dest
        dl = mbit_bytes(CLOUD.get("dl_limit") or 0)
        bw = "off:" + (f"{dl}B" if dl else "off")
        common = ["--links", "--bwlimit", bw, "--transfers", "2", "--checkers", "2", "--timeout", "120s", "--contimeout", "30s", "--retries", "2"]
        if is_dir:
            os.makedirs(out_path, exist_ok=True)
            rc = rc_stream(["copy", src, out_path] + common, on_stats, errs)
        else:
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            rc = rc_stream(["copyto", src, out_path] + common, on_stats, errs)
        if cloud_proc["cancel"]:
            raise RuntimeError("Abgebrochen.")
        if rc != 0:
            raise RuntimeError(errs[-1] if errs else f"Fehler {rc}")
        msg = f"{cloud_job['files']} Datei(en) aus der Cloud geholt ({cloud_fmt(cloud_job['bytes'])}, {time.time() - t0:.0f} s)"
        blog(msg)
        audit(user, f"Cloud-Backup wiederhergestellt ({snap} /{sub} -> {dest}): {msg}")
        cloud_last["restore"] = {"ok": True, "msg": msg, "time": f"{datetime.now():%d.%m.%Y %H:%M}", "dest": dest}
    except Exception as e:
        blog(f"FEHLER beim Cloud-Wiederherstellen: {e}")
        cloud_last["restore"] = {"ok": False, "msg": str(e), "time": f"{datetime.now():%d.%m.%Y %H:%M}", "dest": dest}
    finally:
        cloud_job["running"] = False
        cloud_lock.release()
        notify_restore()


def api_cloud_restore(req):
    b = req.body
    if not cloud_connected() or not rclone_bin():
        raise ApiError("Das Cloud-Backup ist noch nicht eingerichtet.")
    snap = b.get("snapshot") or "current"
    base = cloud_snap(snap)
    sub = _clean_sub(b.get("path", ""))
    mode = b.get("mode")
    if mode not in ("folder", "original"):
        raise ApiError("Bitte wähle, wohin wiederhergestellt werden soll.")
    if mode == "original":
        if not b.get("confirm"):
            raise ApiError("Bitte bestätige, dass vorhandene Dateien überschrieben werden dürfen.")
        if not sub:
            raise ApiError("Zum Zurückspielen an den ursprünglichen Platz wähle bitte einen Ordner oder eine Datei aus.")
        dest = "/"
    else:
        dest = _norm_abs(b.get("dest") or f"/restore/cloud-{snap}")
        real = os.path.realpath(dest)
        with cfg_lock:
            tr = os.path.realpath(CFG["target"]) if CFG.get("target") else ""
        if tr and (real == tr or real.startswith(tr + "/")):
            raise ApiError("Bitte nicht in den Backup-Ordner selbst wiederherstellen.")
    if any(dest == x or dest.startswith(x + "/") for x in NO_TOUCH):
        raise ApiError("Hier kann nicht wiederhergestellt werden.")
    if mode == "original" and any(("/" + sub) == x or ("/" + sub).startswith(x + "/") for x in NO_TOUCH + (CLOUD_DIR,)):
        raise ApiError("Das kann nicht zurückgespielt werden.")
    if "/" + sub == CLOUD_DIR or ("/" + sub).startswith(CLOUD_DIR + "/"):
        raise ApiError("Das kann nicht zurückgespielt werden.")
    is_dir = True
    if sub:
        rc, out, err = rc_run(["lsjson", "--stat", f"cloud:{base}/{sub}"] + SAFE_ARGS, timeout=90)
        if rc != 0:
            raise ApiError("Dieser Pfad ist in der Cloud nicht vorhanden." if "not found" in (err or "").lower() else "Die Cloud ist nicht erreichbar: " + rc_msg(err))
        try:
            is_dir = bool(json.loads(out).get("IsDir"))
        except (ValueError, AttributeError):
            pass
    try:
        os.makedirs(dest, exist_ok=True)
    except OSError as e:
        raise ApiError(f"Zielordner nicht nutzbar: {e.strerror}")
    if not cloud_lock.acquire(blocking=False):
        raise ApiError("Es läuft gerade etwas mit der Cloud. Bitte warten.")
    cloud_job.update(running=True, kind="restore", msg="Cloud-Wiederherstellung läuft …", bytes=0, total=0, files=0, total_files=0, speed=0, started=time.time())
    threading.Thread(target=_do_cloud_restore, args=(req.user, snap, sub, dest, is_dir), daemon=True).start()
    return {"ok": True, "dest": dest}


def api_cloud_status(req):
    with cloud_cfg_lock:
        cc = {k: v for k, v in CLOUD.items() if k not in ("last_auto_date", "last_upload")}
        sched = dict(CLOUD)
    ok = bool(rclone_bin())
    nxt = ""
    if sched["schedule_enabled"] and cloud_connected():
        n = datetime.now()
        nxt = (f"heute um {sched['schedule_time']} Uhr" if sched["last_auto_date"] != n.strftime("%Y-%m-%d") and n.strftime("%H:%M") < sched["schedule_time"] else f"morgen um {sched['schedule_time']} Uhr")
    return {"rclone": {"installed": ok, "version": rclone_version() if ok else "", "install": dict(cloud_install)}, "connected": cloud_connected(), "config": cc,
            "job": dict(cloud_job), "last": cloud_last, "next": nxt, "bw_now": bwlimit_arg()}
