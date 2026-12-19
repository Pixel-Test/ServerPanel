# Datei: py/selbstupdate.py
# Selbst-Update: holt die neueste Version (GitHub-Release mit SHA-256-Prüfsumme, Rückfall Google Drive), prüft sie
# (Selbsttest) und startet sich damit neu.

# ================================================================ SELBST-UPDATE (neue Version von GitHub-Release oder Google Drive holen)
SU_DIR = os.path.join(DATA, "update")
SU_VERS = os.path.join(DATA, "versions")
SU_LOG = os.path.join(DATA, "update.log")
SU_MAX = 8 * 1024 * 1024
SU_REL = re.compile(rb"^RELEASE = (\d{8,12})\b", re.M)
SU = {"running": "", "found": None, "latest": None, "bytes": None, "err": "", "checked": 0, "via": ""}
su_lock = threading.Lock()


SU_GH_REPO = "Pixel-Test/ServerPanel"
SU_DEFAULT_SRC = "https://github.com/" + SU_GH_REPO   # Standard-Quelle: das neueste GitHub-Release (Datei serverpanel.py + Prüfsummen-Datei SHA256SUMS); wer den Link löscht und speichert, hat keine mehr
SU_DRIVE_FALLBACK = "https://drive.google.com/drive/folders/1j0DQ__zd4Hozbl1FdIfBYHNnI8mjvef4?usp=sharing"   # Rückfall, solange es noch keine öffentliche Release gibt (ohne Prüfsumme)


def su_cfg():
    with cfg_lock:
        raw = CFG.get("selfupdate")
        c = dict(raw or {}) if raw is not None else {"src": SU_DEFAULT_SRC}
    return {"src": str(c.get("src") or "")[:300], "check": c.get("check") is not False, "auto": bool(c.get("auto"))}


def su_parse_src(src):
    """Was für ein Link ist das? -> ("file", Kennung) / ("folder", Kennung) / ("url", Adresse)"""
    src = (src or "").strip()
    m = re.fullmatch(r"(?:https://github\.com/|github:)([A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}?)(?:\.git)?/?(?:releases(?:/latest)?/?)?", src)
    if m:
        return "github", m.group(1)
    m = re.search(r"drive\.google\.com/(?:file/d/|open\?id=|uc\?(?:[^#]*&)?id=)([A-Za-z0-9_-]{20,})", src)
    if m:
        return "file", m.group(1)
    m = re.search(r"drive\.google\.com/drive/(?:u/\d+/)?folders/([A-Za-z0-9_-]{20,})", src)
    if m:
        return "folder", m.group(1)
    if re.fullmatch(r"https://[A-Za-z0-9.\-]+(:\d+)?/[^\s\"'<>]{0,250}", src):
        return "url", src
    raise ApiError("Das ist kein GitHub-, Google-Drive-Link und keine https-Adresse.")


def su_get(url, limit=SU_MAX + 1, timeout=60):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "ServerPanel/" + VERSION_FULL})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read(limit)
    if len(data) >= limit:
        raise OSError("Die Datei ist zu groß.")
    return data


def su_folder_list(fid):
    """Dateien in einem freigegebenen Drive-Ordner -> [(Kennung, Name)] (nur serverpanel*.py)."""
    import html as _html
    page = su_get(f"https://drive.google.com/embeddedfolderview?id={fid}", 2 * 1024 * 1024).decode("utf-8", "replace")
    out = []
    for m in re.finditer(r'id="entry-([A-Za-z0-9_-]{20,})".*?flip-entry-title">([^<]+)<', page, re.S):
        name = _html.unescape(m.group(2)).strip()
        if re.fullmatch(r"serverpanel[\w.\-]*\.py", name):
            out.append((m.group(1), name))
    return out[:6]


def su_sums_lookup(text, name):
    """SHA-256 zu einem Dateinamen aus einer Prüfsummen-Datei (Format wie sha256sum) -> Hex oder ''."""
    for line in text.splitlines():
        m = re.fullmatch(r"([0-9a-fA-F]{64}) [ *]?(\S+)", line.strip())
        if m and m.group(2) == name:
            return m.group(1).lower()
    return ""


def su_github(repo):
    """Neueste GitHub-Release: serverpanel.py laden und gegen SHA256SUMS aus derselben Release prüfen."""
    base = f"https://github.com/{repo}/releases/latest/download/"
    data = su_get(base + "serverpanel.py")
    want = su_sums_lookup(su_get(base + "SHA256SUMS", 64 * 1024).decode("utf-8", "replace"), "serverpanel.py")
    if not want:
        raise ApiError("In der GitHub-Release fehlt die Prüfsumme (SHA256SUMS). Es wird nichts installiert.")
    if hashlib.sha256(data).hexdigest() != want:
        raise ApiError("Die Prüfsumme der GitHub-Datei stimmt nicht. Es wird nichts installiert.")
    return [("serverpanel.py", data)]


def su_candidates(src):
    kind, ref = su_parse_src(src)
    SU["via"] = kind
    if kind == "github":
        try:
            return su_github(ref)
        except OSError:
            if ref != SU_GH_REPO:
                raise
        SU["via"] = "folder"   # Standard-Repo noch nicht öffentlich oder keine Release: Rückfall auf Drive (ohne Prüfsumme)
        kind, ref = su_parse_src(SU_DRIVE_FALLBACK)
    if kind == "folder":
        files = su_folder_list(ref)
        if not files:
            raise ApiError("Im Ordner liegt keine Datei „serverpanel….py“, oder er ist nicht für alle mit dem Link freigegeben.")
        return [(n, su_get(f"https://drive.usercontent.google.com/download?id={i}&export=download&confirm=t")) for i, n in files]
    if kind == "file":
        return [("serverpanel.py", su_get(f"https://drive.usercontent.google.com/download?id={ref}&export=download&confirm=t"))]
    return [("serverpanel.py", su_get(ref))]


def su_analyze(name, data):
    """Prüft eine heruntergeladene Datei, ohne sie auszuführen (nur Lesen und Übersetzen)."""
    out = {"name": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(), "release": 0, "ok": False, "why": ""}
    out["build"] = out["sha256"][:8]
    if not 100_000 <= len(data) <= SU_MAX:
        out["why"] = "Die Datei hat eine unerwartete Größe."
    elif data.lstrip()[:1] == b"<":
        out["why"] = "Das ist eine Webseite und keine Programmdatei. Ist der Link für alle freigegeben?"
    else:
        m = SU_REL.search(data)
        try:
            compile(data.decode("utf-8"), "serverpanel", "exec")
        except (UnicodeDecodeError, SyntaxError, ValueError):
            out["why"] = "Die Datei ist kein gültiges Python-Programm."
        else:
            if not m or b"ServerPanel" not in data or b"def serve(" not in data:
                out["why"] = "Das ist keine ServerPanel-Datei (oder eine zu alte, ohne Versionsnummer)."
            else:
                out["release"], out["ok"] = int(m.group(1)), True
    return out


def su_check(user="system"):
    """Sucht die neueste Version an der eingestellten Stelle."""
    if not su_lock.acquire(blocking=False):
        return
    try:
        SU.update(running="check", err="")
        src = su_cfg()["src"]
        if not src:
            SU["err"] = "Es ist noch keine Quelle eingestellt."
            return
        try:
            cands = su_candidates(src)
        except ApiError as e:
            SU["err"] = e.msg
            return
        except OSError as e:
            SU["err"] = "Der Download hat nicht geklappt: " + str(e)[:120]
            return
        infos = [(su_analyze(n, d), d) for n, d in cands]
        good = [x for x in infos if x[0]["ok"]]
        if not good:
            SU["err"] = infos[0][0]["why"] if infos else "Nichts gefunden."
            return
        best, data = max(good, key=lambda x: x[0]["release"])
        SU["latest"] = {k: best[k] for k in ("name", "size", "build", "release", "sha256")}
        SU["latest"]["verified"] = SU["via"] == "github"   # Prüfsumme der Release bestätigt
        SU["found"] = dict(SU["latest"]) if best["release"] > RELEASE else None
        SU["bytes"] = data if SU["found"] else None
        SU["checked"] = int(time.time())
    finally:
        SU["running"] = ""
        su_lock.release()


def su_launch(newpath, fallback):
    """Startet die Installation der neuen Datei außerhalb des ServerPanel-Dienstes (sonst würde der Neustart sie mit abbrechen). Meldet sich die neue Version nach 30 Sekunden nicht, wird die alte wieder eingespielt."""
    if not shutil.which("systemd-run"):
        raise ApiError("Dafür braucht der Server „systemd-run“. Installiere von Hand: sudo python3 " + newpath)
    py = "/usr/bin/python3"
    chk = f"{py} -c \"import socket; socket.create_connection(('127.0.0.1', {PORT}), 3)\""
    script = f"{py} {shlex.quote(newpath)} > {shlex.quote(SU_LOG)} 2>&1; sleep 30; "
    script += (f"{chk} || {{ cp {shlex.quote(fallback)} {shlex.quote(INSTALL_PATH)}; systemctl restart {UNIT_NAME}; echo ZURUECKGESETZT >> {shlex.quote(SU_LOG)}; }}" if fallback else f"{chk} || echo STARTET-NICHT >> {shlex.quote(SU_LOG)}")
    rc, out, err = run(["systemd-run", "--unit", f"serverpanel-update-{int(time.time())}", "--collect", "--no-block", "/bin/sh", "-c", script], timeout=30)
    if rc != 0:
        raise ApiError("Die Installation ließ sich nicht starten: " + (err or out).strip()[-150:])


def su_backup():
    """Hebt die jetzige Version auf, damit man zurück kann."""
    os.makedirs(SU_VERS, exist_ok=True)
    os.chmod(SU_VERS, 0o700)
    dst = os.path.join(SU_VERS, f"serverpanel-{BUILD}-r{RELEASE}.py")
    if os.path.exists(INSTALL_PATH):
        shutil.copy(INSTALL_PATH, dst)
    olds = sorted((os.path.join(SU_VERS, n) for n in os.listdir(SU_VERS) if re.fullmatch(r"serverpanel-[0-9a-f]{8}-r\d+\.py", n)), key=os.path.getmtime)
    for p in olds[:-4]:
        try:
            os.remove(p)
        except OSError:
            pass
    return dst


def su_install(user, build):
    if not su_lock.acquire(blocking=False):
        raise ApiError("Es läuft gerade schon etwas.")
    try:
        f, data = SU["found"], SU["bytes"]
        if not f or not data or f["build"] != build or hashlib.sha256(data).hexdigest() != f["sha256"]:
            raise ApiError("Diese Version ist nicht mehr aktuell. Suche bitte noch einmal.")
        if run_lock.locked():
            raise ApiError("Gerade läuft ein Backup oder eine Wiederherstellung. Installiere danach.")
        SU.update(running="install", err="")
        os.makedirs(SU_DIR, exist_ok=True)
        os.chmod(SU_DIR, 0o700)
        path = os.path.join(SU_DIR, f"serverpanel-{build}.py")
        with open(path, "wb") as fh:
            fh.write(data)
        os.chmod(path, 0o700)
        tmp = tempfile.mkdtemp(prefix="sp-selftest-")
        try:
            p = subprocess.run([sys.executable or "/usr/bin/python3", "-I", path, "selftest"], capture_output=True, text=True, timeout=90, env=dict(os.environ, SERVERPANEL_DIR=tmp))
        except (subprocess.TimeoutExpired, OSError):
            raise ApiError("Der Selbsttest der neuen Datei ist nicht durchgelaufen. Es wurde nichts verändert.")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        if "SELFTEST-OK" not in p.stdout:
            raise ApiError("Der Selbsttest der neuen Datei ist fehlgeschlagen. Es wurde nichts verändert. " + (p.stderr or p.stdout).strip()[-150:])
        fb = su_backup()
        audit(user, f"Selbst-Update: Version {build} (Nr. {f['release']}) wird installiert, Sicherung der alten: {os.path.basename(fb)}")
        su_launch(path, fb)
        notify("updates", f"⬆️ ServerPanel wird auf Version {build} aktualisiert und startet gleich neu.", key="su-run")
    except ApiError as e:
        SU["err"] = e.msg
        raise
    finally:
        SU["running"] = ""
        su_lock.release()


def su_versions():
    try:
        names = [n for n in os.listdir(SU_VERS) if re.fullmatch(r"serverpanel-[0-9a-f]{8}-r\d+\.py", n)]
    except OSError:
        return []
    out = []
    for n in sorted(names, key=lambda x: os.path.getmtime(os.path.join(SU_VERS, x)), reverse=True):
        m = re.fullmatch(r"serverpanel-([0-9a-f]{8})-r(\d+)\.py", n)
        out.append({"file": n, "build": m.group(1), "release": int(m.group(2)), "t": int(os.path.getmtime(os.path.join(SU_VERS, n)))})
    return out


def selfupdate_watcher():
    """Schaut alle sechs Stunden nach einer neuen Version und meldet sie. Nachts zwischen 4 und 5 Uhr installiert es sie auf Wunsch."""
    time.sleep(int(os.environ.get("SERVERPANEL_SU_DELAY", "900")))
    last = 0.0
    while True:
        try:
            c = su_cfg()
            if c["src"] and (c["check"] or c["auto"]):
                if time.time() - last >= 6 * 3600:
                    last = time.time()
                    su_check()
                    f = SU["found"]
                    if f:
                        notify("updates", f"🆕 Neue ServerPanel-Version {f['build']} (Nr. {f['release']}) liegt bereit. Installieren kannst du sie im ServerPanel unter Server.", key="su-new" + str(f["release"]), min_gap=3 * 86400)
                f = SU["found"]
                if c["auto"] and f and 4 <= datetime.now().hour < 5 and not run_lock.locked() and not SU["running"]:
                    su_install("automatisch", f["build"])
        except Exception as e:
            SU["err"] = (e.msg if isinstance(e, ApiError) else str(e))[:150]
        time.sleep(600)


def api_selfupdate(req):
    c = su_cfg()
    return {"release": RELEASE, "version": VERSION_FULL, "src": c["src"], "check": c["check"], "auto": c["auto"], "running": SU["running"], "found": SU["found"], "latest": SU["latest"],
            "err": SU["err"], "via": SU["via"], "checked": SU["checked"], "versions": su_versions(), "systemd": bool(shutil.which("systemd-run"))}


def api_selfupdate_set(req):
    b = req.body
    src = str(b.get("src") or "").strip()
    if src:
        su_parse_src(src)
    with cfg_lock:
        CFG["selfupdate"] = {"src": src, "check": b.get("check") is not False, "auto": bool(b.get("auto")) and bool(src)}
        save_config()
    SU.update(found=None, latest=None, bytes=None, err="")
    audit(req.user, "Selbst-Update: Quelle " + ("gesetzt" if src else "entfernt") + (", automatische Installation AN" if b.get("auto") and src else ""))
    return api_selfupdate(req)


def api_selfupdate_check(req):
    if SU["running"]:
        raise ApiError("Es läuft gerade schon etwas.")
    if not su_cfg()["src"]:
        raise ApiError("Trage zuerst den Link zur Datei oder zum Ordner ein.")
    threading.Thread(target=su_check, daemon=True).start()
    return {"ok": True}


def api_selfupdate_install(req):
    build = str(req.body.get("build") or "")
    if SU["running"]:
        raise ApiError("Es läuft gerade schon etwas.")
    f = SU["found"]
    if not f or f["build"] != build:
        raise ApiError("Diese Version ist nicht mehr aktuell. Suche bitte noch einmal.")
    threading.Thread(target=lambda: _su_try(req.user, build), daemon=True).start()
    return {"ok": True}


def _su_try(user, build):
    try:
        su_install(user, build)
    except ApiError:
        pass


def api_selfupdate_rollback(req):
    name = str(req.body.get("file") or "")
    if not re.fullmatch(r"serverpanel-[0-9a-f]{8}-r\d+\.py", name) or not os.path.exists(os.path.join(SU_VERS, name)):
        raise ApiError("Diese Version gibt es nicht.")
    if run_lock.locked():
        raise ApiError("Gerade läuft ein Backup oder eine Wiederherstellung.")
    audit(req.user, f"Selbst-Update: zurück zu {name}")
    su_launch(os.path.join(SU_VERS, name), None)
    return {"ok": True}


