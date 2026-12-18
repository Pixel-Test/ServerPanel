# Datei: py/spiele/grundlagen.py
# Spiele-Server, Grundlagen: Konfiguration, Einträge der Server, Konstanten und gemeinsame Hilfen. Die
# übrigen Dateien in spiele/ bauen darauf auf.

# ================================================================ SPIELE-SERVER
GM_JVM_DIRS = ["/usr/lib/jvm"]
GM_ROOT_DEFAULT = "/srv/spiele"
GM_USER = "mcserver"                                              # der Benutzer ohne Rechte, unter dem alle Spielserver laufen
GM_VER_RE = re.compile(r"^[0-9A-Za-z._+-]{1,40}$")
GM_NAME_RE = re.compile(r"^[A-Za-z0-9_.]{3,20}$")
GM_KINDS = {"paper": "Paper", "purpur": "Purpur", "vanilla": "Vanilla", "fabric": "Fabric", "custom": "Eigener Start-Befehl"}
GM_MAX_JAR = 250 * 1024 * 1024
GM_FORBIDDEN_DIRS = ("/", "/etc", "/boot", "/bin", "/sbin", "/lib", "/lib32", "/lib64", "/usr", "/proc", "/sys", "/dev", "/run", "/root", "/var", "/var/lib", "/home")
GM_AIKAR = ["-XX:+UseG1GC", "-XX:+ParallelRefProcEnabled", "-XX:MaxGCPauseMillis=200", "-XX:+UnlockExperimentalVMOptions", "-XX:+DisableExplicitGC", "-XX:+AlwaysPreTouch", "-XX:G1NewSizePercent=30",
            "-XX:G1MaxNewSizePercent=40", "-XX:G1HeapRegionSize=8M", "-XX:G1ReservePercent=20", "-XX:G1HeapWastePercent=5", "-XX:G1MixedGCCountTarget=4", "-XX:InitiatingHeapOccupancyPercent=15",
            "-XX:G1MixedGCLiveThresholdPercent=90", "-XX:G1RSetUpdatingPauseTimePercent=5", "-XX:SurvivorRatio=32", "-XX:+PerfDisableSharedMem", "-XX:MaxTenuringThreshold=1"]
GM_JOB = {"running": "", "err": "", "log": []}                 # Installation der Programme
GM_JOBS = {}                                                     # Server-Kennung -> laufende Arbeit (Erstellen, Kopieren, Sichern …)
GM_RUNTIME = {}                                                  # Server-Kennung -> Laufzeit-Zustand (Spieler, Protokoll-Stand, Neustarts)
GM_JAVA_CACHE = {"t": 0.0, "v": None}


def gm_cfg():
    with cfg_lock:
        c = dict(CFG.get("games") or {})
    return {"enabled": bool(c.get("enabled")), "user": str(c.get("user") or GM_USER), "root": GM_ROOT_DEFAULT, "sandbox": True,          # Benutzer, Ordner und Schutzhülle entscheidet das ServerPanel selbst
            "servers": dict(c["servers"]) if isinstance(c.get("servers"), dict) else {}}


def gm_save(**kw):
    with cfg_lock:
        c = dict(CFG.get("games") or {})
        c.update(kw)
        CFG["games"] = c
        save_config()


def gm_rec_save(sid, rec):
    with cfg_lock:
        c = dict(CFG.get("games") or {})
        sv = dict(c.get("servers") or {})
        sv[sid] = rec
        c["servers"] = sv
        CFG["games"] = c
        save_config()


def gm_need_enabled():
    if not gm_cfg()["enabled"]:
        raise ApiError("Der Bereich „Spiele-Server“ ist in den Einstellungen ausgeschaltet.")


def gm_rec(sid):
    sv = gm_cfg()["servers"]
    if sid not in sv:
        raise ApiError("Diesen Server gibt es nicht.", 404)
    return dict(sv[sid])


def gm_user_info(name=None):
    """Der Benutzer ohne Rechte, unter dem die Server laufen. -> (pw, Fehler)"""
    name = name if name is not None else gm_cfg()["user"]
    if not name:
        return None, "Es ist noch kein Benutzer für die Server eingestellt."
    try:
        pw = pwd.getpwnam(name)
    except KeyError:
        return None, f"Den Benutzer „{name}“ gibt es nicht."
    if pw.pw_uid == 0 or is_admin(name):
        return None, f"„{name}“ hat Administrator-Rechte. Spielserver laufen nur unter einem Benutzer ohne Rechte."
    return pw, ""


def gm_java_list(force=False):
    """Installierte Java-Versionen: {Hauptversion: Pfad}"""
    now = time.time()
    if not force and GM_JAVA_CACHE["v"] is not None and now - GM_JAVA_CACHE["t"] < 60:
        return GM_JAVA_CACHE["v"]
    cands = []
    for d in GM_JVM_DIRS:
        try:
            for n in sorted(os.listdir(d)):
                p = os.path.join(d, n, "bin", "java")
                if os.access(p, os.X_OK):
                    cands.append(p)
        except OSError:
            pass
    w = shutil.which("java")
    if w:
        cands.append(w)
    out = {}
    for p in dict.fromkeys(cands):
        rc, o, e = run([p, "-version"], timeout=20)
        m = re.search(r'version "(\d+)(?:\.(\d+))?', (e or "") + (o or ""))
        if m:
            major = int(m.group(1)) if m.group(1) != "1" else int(m.group(2) or 8)
            out.setdefault(major, p)
    GM_JAVA_CACHE.update(t=now, v=out)
    return out


def gm_need_java(version):
    """Welche Java-Hauptversion braucht diese Minecraft-Version mindestens?"""
    m = re.match(r"(\d+)\.(\d+)(?:\.(\d+))?", version or "")
    if not m:
        return 21
    if m.group(1) != "1":
        return 25 if int(m.group(1)) >= 26 else 21                   # neue Zählweise (Jahr.Nummer): ab 26.1 verlangt Minecraft Java 25
    mi, pa = int(m.group(2)), int(m.group(3) or 0)
    if mi >= 21 or (mi == 20 and pa >= 5):
        return 21
    if mi >= 17:
        return 17
    return 8


GM_JARJ_CACHE = {}
GM_JAVA_LOCK = threading.Lock()


def gm_adoptium(n):
    """Lädt Java n von Adoptium (Eclipse Temurin) herunter, prüft die Prüfsumme und legt es nach /usr/lib/jvm."""
    import io, platform, tarfile
    arch = {"x86_64": "x64", "amd64": "x64", "aarch64": "aarch64", "arm64": "aarch64"}.get(platform.machine().lower())
    if not arch:
        raise ApiError("Für diesen Prozessor gibt es keinen automatischen Java-Download.")
    try:
        meta = gm_json(f"https://api.adoptium.net/v3/assets/latest/{int(n)}/hotspot?architecture={arch}&image_type=jre&os=linux&vendor=eclipse")
        pk = next(((x.get("binary") or {}).get("package") for x in meta if (x.get("binary") or {}).get("package")), None)
        url, want = str((pk or {}).get("link") or ""), str((pk or {}).get("checksum") or "")
        if not re.match(r"^https://github\.com/adoptium/", url) or not re.fullmatch(r"[0-9a-f]{64}", want):
            raise ApiError(f"Für Java {n} wurde bei Adoptium kein Download gefunden.")
        data = gm_http(url, 400 * 1024 * 1024)
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise ApiError("Der Java-Download hat nicht geklappt: " + str(e)[:100])
    if hashlib.sha256(data).hexdigest() != want:
        raise ApiError("Die geladene Java-Datei ist nicht echt (Prüfsumme stimmt nicht). Es wurde nichts installiert.")
    base = GM_JVM_DIRS[0]
    os.makedirs(base, exist_ok=True)
    tmp = os.path.join(base, f".temurin-{n}.tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as t:
            for m in t.getmembers():
                nm = m.name
                if nm.startswith("/") or ".." in nm.split("/") or not (m.isfile() or m.isdir() or m.issym()):
                    raise ApiError("Das Java-Archiv enthält unsichere Pfade. Es wurde nichts installiert.")
                if m.issym() and (m.linkname.startswith("/") or ".." in m.linkname.split("/")):
                    raise ApiError("Das Java-Archiv enthält unsichere Verknüpfungen. Es wurde nichts installiert.")
            t.extractall(tmp)
        tops = [x for x in os.listdir(tmp) if os.path.isdir(os.path.join(tmp, x))]
        if len(tops) != 1 or not os.path.exists(os.path.join(tmp, tops[0], "bin", "java")):
            raise ApiError("Das Java-Archiv hat eine unerwartete Form. Es wurde nichts installiert.")
        dest = os.path.join(base, f"temurin-{n}-jre")
        shutil.rmtree(dest, ignore_errors=True)
        os.rename(os.path.join(tmp, tops[0]), dest)
        os.chmod(dest, 0o755)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    audit("system", f"Spiele: Java {n} (Eclipse Temurin) von Adoptium installiert")


def gm_ensure_java(n):
    """Sorgt dafür, dass Java n oder neuer da ist: erst über apt, sonst von Adoptium."""
    with GM_JAVA_LOCK:
        gm_java_list(True)
        if gm_pick_java(n):
            return
        errs = []
        if apt_ok():
            run(APT + ["update", "-q"], timeout=300)
            rc, out, err = run(APT + ["install", "-y", "-q", f"openjdk-{n}-jre-headless"], timeout=1800)
            gm_java_list(True)
            if gm_pick_java(n):
                audit("system", f"Spiele: Java {n} über apt installiert")
                return
            errs.append("apt: " + _apt_msg(out, err)[:80])
        try:
            gm_adoptium(n)
        except ApiError as e:
            errs.append(e.msg)
        gm_java_list(True)
        if gm_pick_java(n):
            return
        raise ApiError(f"Java {n} konnte nicht automatisch installiert werden. " + " | ".join(errs)[:250])


def gm_jar_java(path):
    """Welche Java-Hauptversion verlangt die Server-Datei selbst? Liest die Klassen-Version im Jar (auch im eingebetteten Server von Paper/Purpur)."""
    import io
    try:
        st = os.stat(path)
    except OSError:
        return None
    key = (path, st.st_mtime, st.st_size)
    if key in GM_JARJ_CACHE:
        return GM_JARJ_CACHE[key]

    def major(zf):
        for cls in ("net/minecraft/server/Main.class", "net/minecraft/server/MinecraftServer.class"):
            try:
                b = zf.read(cls)[:8]
            except KeyError:
                continue
            if len(b) >= 8 and b[:4] == b"\xca\xfe\xba\xbe":
                return int.from_bytes(b[6:8], "big") - 44
        return None
    need = None
    try:
        with zipfile.ZipFile(path) as z:
            need = major(z)
            try:
                vl = z.read("META-INF/versions.list").decode("utf-8", "replace").strip().splitlines()
            except KeyError:
                vl = []
            parts = vl[-1].split("\t") if vl else []
            if len(parts) >= 3:
                info = z.getinfo("META-INF/versions/" + parts[2])
                if info.file_size <= 300 * 1024 * 1024:
                    with z.open(info) as f:
                        data = io.BytesIO(f.read())
                    with zipfile.ZipFile(data) as z2:
                        m2 = major(z2)
                        if m2:
                            need = max(need or 0, m2)
    except (zipfile.BadZipFile, OSError, KeyError, ValueError, RuntimeError):
        pass
    if need is not None and not 8 <= need <= 40:
        need = None
    GM_JARJ_CACHE.clear()
    GM_JARJ_CACHE[key] = need
    return need


def gm_pick_java(need):
    j = gm_java_list()
    ok_ = sorted(m for m in j if m >= need)
    return j[ok_[0]] if ok_ else ""


def gm_tools():
    return {"screen": bool(shutil.which("screen")), "runuser": bool(shutil.which("runuser")), "systemd_run": bool(shutil.which("systemd-run")), "java": sorted(gm_java_list()), "apt": apt_ok()}


