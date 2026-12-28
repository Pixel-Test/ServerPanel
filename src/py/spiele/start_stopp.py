# Datei: py/spiele/start_stopp.py
# Spiele-Server: starten, stoppen, Konsole, Standby (Server wacht auf Anfrage auf), Sparmodus bei leerem
# Server.

# ---------------------------------------------------------------- Server starten, stoppen, Konsole
def gm_screen_dir(rec):
    return os.path.join(rec["dir"], ".screen")


def gm_unit(rec):
    return "sp-game-" + rec["id"]


def gm_as(rec, cmd, user=None):
    """Befehl als Benutzer ohne Rechte ausführen (mit der Screen-Umgebung dieses Servers)."""
    return ["runuser", "-u", user or gm_cfg()["user"], "--", "env", "SCREENDIR=" + gm_screen_dir(rec)] + cmd


def gm_launch_args(rec):
    """Der Start-Befehl des Servers als Liste (ohne Shell)."""
    if rec.get("kind") == "custom" and rec.get("cmd"):
        args = list(rec["cmd"])
        if args[0] == "java":
            j = gm_pick_java(int(rec.get("java_min") or 8))
            if not j:
                raise ApiError("Es ist keine passende Java-Version installiert.")
            args[0] = j
        return args
    need = gm_need_java(rec.get("version", ""))
    jn = gm_jar_java(os.path.join(rec["dir"], rec.get("jar") or "server.jar"))
    need = max(need, int(rec.get("java_min") or 0), jn or 0)
    j = gm_pick_java(need)
    if not j:
        have = ", ".join(str(x) for x in sorted(gm_java_list())) or "keine"
        raise ApiError(f"Die Server-Datei braucht Java {need} oder neuer (installiert: {have}). Installiere Java {need} (Knopf unten) oder von Hand nach /usr/lib/jvm.")
    ram = int(rec.get("ram_mb") or 2048)
    flags = list(GM_AIKAR) if rec.get("flags") == "aikar" else [x for x in rec.get("jvm", []) if re.match(r"^-(X|D|XX:)[A-Za-z0-9_.:=+\-/]{1,80}$", x)]
    return [j, f"-Xms{ram}M", f"-Xmx{ram}M"] + flags + ["-jar", rec.get("jar") or "server.jar", "nogui"]


def gm_procs(rec):
    """PIDs aller Prozesse dieses Servers (gleicher Ordner, gleicher Benutzer). -> [(pid, name)]"""
    pw, _ = gm_user_info()
    out = []
    if not pw:
        return out
    real = os.path.realpath(rec["dir"])
    try:
        pids = [int(x) for x in os.listdir("/proc") if x.isdigit()]
    except OSError:
        return out
    for pid in pids:
        try:
            if os.stat(f"/proc/{pid}").st_uid != pw.pw_uid:
                continue
            if os.path.realpath(f"/proc/{pid}/cwd") != real:
                continue
            out.append((pid, open(f"/proc/{pid}/comm").read().strip()))
        except OSError:
            continue
    return out


def gm_running(rec):
    return any(n != "screen" for _, n in gm_procs(rec))


def gm_java_pid(rec):
    ps = [p for p, n in gm_procs(rec) if n != "screen"]
    return ps[0] if ps else None


def gm_log_fresh(rec, maxb=24000):
    """Das Server-Protokoll, aber nur wenn es von diesem Startversuch stammt (nicht ein altes von früher)."""
    p = gm_log_path(rec)
    try:
        st = os.stat(p)
    except OSError:
        return ""
    t0 = GM_RUNTIME.get(rec["id"], {}).get("try_t")
    if t0 and st.st_mtime < t0 - 2:
        return ""
    with open(p, "rb") as f:
        f.seek(max(0, st.st_size - maxb))
        return f.read().decode("utf-8", "replace")


def gm_screen_log_path(rec):
    return os.path.join(gm_screen_dir(rec), "screen.log")


def gm_why(rec):
    """Warum ist der Server beendet? Letzte Zeilen aus dem Dienst-Protokoll und dem Server-Protokoll, kurz zusammengefasst."""
    parts = []
    if shutil.which("journalctl"):
        rc, out, err = run(["journalctl", "-u", gm_unit(rec), "-n", "15", "--no-pager", "-o", "cat"], timeout=10)
        ls = [x.strip() for x in out.splitlines() if x.strip() and not x.startswith("-- ")]
        last = max([i for i, x in enumerate(ls) if x.startswith("Started ")] or [0])         # nur der letzte Lauf
        parts += [x for x in ls[last:] if not re.search(r"Consumed|Deactivated|^Started ", x)][-4:]
    txt = gm_log_fresh(rec)
    hits = [x.strip() for x in txt.splitlines() if re.search(r"ERROR|Exception|Error|FATAL|Unsupported|Failed|Could not|Unable", x)]
    sl = ""
    try:
        p_ = gm_screen_log_path(rec)
        t0 = GM_RUNTIME.get(rec["id"], {}).get("try_t")
        if os.path.isfile(p_) and not (t0 and os.path.getmtime(p_) < t0 - 2):
            with open(p_, "rb") as f_:
                f_.seek(max(0, os.path.getsize(p_) - 6000))
                sl = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]|\r", "", f_.read().decode("utf-8", "replace"))
    except OSError:
        sl = ""
    sl_lines = [x.strip() for x in sl.splitlines() if x.strip()][-6:]
    if sl_lines and not txt:
        parts = ["Java sagt: " + " / ".join(x[:140] for x in sl_lines)] + parts
    elif not txt and not parts:
        parts = ["Es gab gar keine Ausgabe: Java startet vermutlich nicht (falsche Java-Version oder zu wenig Arbeitsspeicher?)"]
    parts += [re.sub(r"^\[[^\]]*\]\s*(\[[^\]]*\]:?\s*)?", "", x) for x in hits[-3:]]
    tail = [re.sub(r"^\[[^\]]*\]\s*(\[[^\]]*\]:?\s*)?", "", x.strip()) for x in txt.splitlines() if x.strip()][-4:]
    out = " | ".join(p[:140] for p in parts)[:420]
    if tail:
        out += (" || Ende des Protokolls: " if out else "Ende des Protokolls: ") + " / ".join(t[:110] for t in tail)
    return out[:900]


GM_BAD_RES = (re.compile(r"Error occurred while enabling ([^\s]+)"), re.compile(r"Could not load '(?:plugins|mods)/([^']+\.jar)'"), re.compile(r"Error loading plugin ([^\s]+)"))


def gm_bad_plugins(rec):
    """Plugins, die laut Protokoll beim Start Fehler gemacht haben (Dateinamen, nur eingeschaltete)."""
    txt = gm_log_fresh(rec, 600_000)
    if not txt:
        return []
    names = {gm_norm(m.group(1).replace(".jar", "")) for rx in GM_BAD_RES for m in rx.finditer(txt)}
    names.discard("")
    out = []
    d = os.path.join(rec["dir"], "plugins")
    if not names or not os.path.isdir(d):
        return []
    for fn in sorted(os.listdir(d)):
        if fn.endswith(".jar") and os.path.isfile(os.path.join(d, fn)):
            n = gm_plugin_meta(os.path.join(d, fn))[0]
            fnn = gm_norm(fn[:-4])
            if fnn in names or (n and gm_norm(n) in names) or any(len(x) >= 4 and fnn.startswith(x) for x in names):
                out.append(fn)
    return out


def gm_start(rec, who="panel"):
    """Startet den Server. Stirbt er gleich wieder und das Protokoll nennt fehlerhafte Plugins, werden die abgeschaltet und es wird noch einmal versucht: Der Server soll trotzdem laufen."""
    rec.pop("notice", None)
    try:
        return gm_start_once(rec, who)
    except ApiError as e:
        mj = re.search(r"requires running the server with Java (\d+)", e.msg)
        if mj and int(mj.group(1)) > int(rec.get("java_min") or 0):          # Java sagt selbst, welche Version es braucht: installieren und noch einmal starten
            rec["java_min"] = int(mj.group(1))
            gm_rec_save(rec["id"], rec)
            return gm_start_once(rec, who)
        if "beendet" not in e.msg or rec.get("game", "minecraft") != "minecraft":
            raise
        if not gm_bad_plugins(rec):
            raise ApiError(e.msg + " (Im Protokoll wurde kein bestimmtes fehlerhaftes Plugin genannt, darum wurde nichts abgeschaltet.)")
        d = os.path.join(rec["dir"], "plugins")
        moved, started, last = [], False, e
        for _ in range(3):                                         # nach dem Abschalten kann das nächste fehlerhafte Plugin auftauchen
            bad = [b for b in gm_bad_plugins(rec) if b not in moved]
            if not bad:
                break
            for fn in bad:
                try:
                    os.rename(os.path.join(d, fn), os.path.join(d, fn + ".disabled"))
                    moved.append(fn)
                except OSError:
                    pass
            try:
                gm_start_once(rec, who)
                started = True
                break
            except ApiError as e2:
                last = e2
                if "beendet" not in e2.msg:
                    break
        if not started:
            for fn in moved:
                try:
                    os.rename(os.path.join(d, fn + ".disabled"), os.path.join(d, fn))
                except OSError:
                    pass
            if not moved:
                raise ApiError(e.msg + " (Im Protokoll wurde kein bestimmtes fehlerhaftes Plugin genannt, darum wurde nichts abgeschaltet.)")
            raise ApiError(last.msg + " Auch ohne die Plugins " + ", ".join(moved) + " ging es nicht (sie sind wieder eingeschaltet).")
        rec["notice"] = "Gestartet, aber diese Plugins waren fehlerhaft und wurden abgeschaltet: " + ", ".join(moved)
        gm_rec_save(rec["id"], rec)
        notify("game", f"⚠️ Server „{rec['name']}“ läuft, aber fehlerhafte Plugins wurden abgeschaltet: {', '.join(moved)[:100]}", key="gm-bad" + rec["id"])
        audit("system", f"Spiele: „{rec['name']}“: fehlerhafte Plugins abgeschaltet: {', '.join(moved)}")


def gm_start_once(rec, who="panel"):
    pw, why = gm_user_info()
    if not pw:
        raise ApiError(why)
    t = gm_tools()
    if not t["screen"] or not t["runuser"]:
        raise ApiError("Dafür fehlt das Programm „screen“. Installiere es unter Spiele → Programme installieren.")
    if gm_running(rec):
        raise ApiError("Der Server läuft schon.")
    if not os.path.isdir(rec["dir"]):
        raise ApiError("Der Ordner des Servers existiert nicht mehr.")
    if rec.get("kind") != "custom" and not os.path.exists(os.path.join(rec["dir"], rec.get("jar") or "server.jar")):
        raise ApiError("Die Server-Datei fehlt.")
    if rec.get("game") == "minecraft" and "eula=true" not in _read(os.path.join(rec["dir"], "eula.txt")).replace(" ", "").lower():
        raise ApiError("Die Minecraft-EULA ist noch nicht angenommen.")
    gm_standby_close(rec["id"])
    if rec.get("standby"):
        rec["standby"] = False
    port = int(gm_props_read(rec["dir"]).get("server-port") or rec.get("port") or 25565)
    for _ in range(10):                                              # der Anschluss kann gerade erst frei werden (alter Server oder Standby)
        if gm_port_free(port):
            break
        time.sleep(0.5)
    else:
        raise ApiError(f"Der Port {port} ist schon belegt (läuft der alte Server noch?).")
    need = max(gm_need_java(rec.get("version", "")), int(rec.get("java_min") or 0), gm_jar_java(os.path.join(rec["dir"], rec.get("jar") or "server.jar")) or 0) if rec.get("kind") != "custom" else 0
    if need and not gm_pick_java(need):
        job = GM_JOBS.get(rec["id"])
        if job is not None:
            job["phase"] = "javainst"
        try:
            gm_ensure_java(need)
        finally:
            if job is not None:
                job["phase"] = "starting"
    args = gm_launch_args(rec)
    sd = gm_subdir(rec["dir"], ".screen", (pw.pw_uid, pw.pw_gid), 0o700)
    GM_RUNTIME.setdefault(rec["id"], {})["try_t"] = time.time()
    try:
        os.remove(gm_screen_log_path(rec))
    except OSError:
        pass
    slog = ["-L", "-Logfile", gm_screen_log_path(rec)]
    name = "sp-" + rec["id"]
    ram = int(rec.get("ram_mb") or 2048)
    if gm_tools()["systemd_run"]:                                    # immer in der Schutzhülle, wenn das System sie anbietet
        props = ["ProtectSystem=strict", "ProtectHome=read-only", "PrivateTmp=yes", "NoNewPrivileges=yes", f"ReadWritePaths={rec['dir']}", "ProtectKernelTunables=yes", "ProtectKernelModules=yes",
                 "ProtectControlGroups=yes", "RestrictSUIDSGID=yes", "TasksMax=4096", f"MemoryMax={int(ram * 1.25) + 512}M"]
        if int(rec.get("cpu_pct") or 0) > 0:
            props.append(f"CPUQuota={int(rec['cpu_pct'])}%")
        cmd = ["systemd-run", "--unit", gm_unit(rec), "--collect", f"--uid={pw.pw_name}", f"--working-directory={rec['dir']}", f"--setenv=SCREENDIR={sd}", f"--setenv=HOME={rec['dir']}"]
        for p_ in props:
            cmd += ["--property", p_]
        cmd += ["--", "screen"] + slog + ["-DmS", name] + args
        for _ in range(6):                                           # nach einem Stopp ist die alte Einheit manchmal noch kurz da („was already loaded“): aufräumen und noch einmal
            rc, out, err = run(cmd, timeout=30)
            if rc == 0 or not re.search(r"already loaded|fragment file|already exists", (err or "") + (out or "")):
                break
            run(["systemctl", "stop", gm_unit(rec)], timeout=30)
            run(["systemctl", "reset-failed", gm_unit(rec)], timeout=10)
            time.sleep(1.5)
    else:
        rc, out, err = run(gm_as(rec, ["screen"] + slog + ["-dmS", name] + args), timeout=30, cwd=rec["dir"])
    if rc != 0:
        raise ApiError("Der Server ließ sich nicht starten: " + (err or out).strip()[-200:])
    for _ in range(20):
        if gm_running(rec):
            break
        time.sleep(0.25)
    else:
        raise ApiError("Der Server ist sofort wieder beendet. " + (gm_why(rec) or "Sieh in die Konsole (Protokoll), was passiert ist."))
    for _ in range(12):                                            # Java stirbt oft erst nach ein paar Sekunden (falsche Version, Rechte, kaputte Datei)
        time.sleep(0.5)
        if not gm_running(rec):
            raise ApiError("Der Server ist direkt nach dem Start wieder beendet. " + (gm_why(rec) or "Sieh in die Konsole (Protokoll), was passiert ist."))
    rec.pop("err", None)
    rt = GM_RUNTIME.setdefault(rec["id"], {})
    rt.update(players=set(), pos=0, ready=False, started=time.time(), stopped_clean=False, seen_ready=False, spar_active=False, timed=False, problems=[], ino=None)
    rt.pop("empty_since", None)
    rec["want"], rec["last_start"] = True, int(time.time())
    gm_rec_save(rec["id"], rec)
    audit("system" if who == "auto" else who, f"Spiele: Server „{rec['name']}“ gestartet")


GM_SEND_LOCK = threading.Lock()


def gm_send(rec, text):
    """Schickt einen Befehl in die Konsole des Servers (Screen). Der Text geht über eine Datei und den Einfügepuffer von Screen:
    So kommt alles unverändert an ($, ^, Rückstriche, Anführungszeichen, Strichpunkte, Umlaute). Der Befehl `stuff` von Screen würde $ und ^ auswerten."""
    if not gm_running(rec):
        raise ApiError("Der Server läuft nicht.")
    pw, _ = gm_user_info()
    sd = gm_screen_dir(rec)
    if os.path.islink(sd):
        raise ApiError("Der Konsolen-Ordner wurde verändert. Starte den Server neu.")
    fn = os.path.join(sd, "cmd.txt")
    name = "sp-" + rec["id"]
    with GM_SEND_LOCK:
        with gm_open_new(rec["dir"], fn, "wb", (pw.pw_uid, pw.pw_gid) if pw else None, 0o600) as f:
            f.write(text.encode("utf-8") + b"\r")
        rc, out, err = run(gm_as(rec, ["screen", "-S", name, "-X", "readbuf", fn]), timeout=15)
        if rc == 0:
            rc, out, err = run(gm_as(rec, ["screen", "-S", name, "-X", "paste", "."]), timeout=15)
    if rc != 0:
        raise ApiError("Der Befehl ist nicht angekommen (keine Konsole gefunden). Ist der Server mit dem ServerPanel gestartet worden?")


def gm_stop(rec, wait=90, who="panel"):
    """Beendet den Server sauber mit „stop“ (die Welt wird gespeichert), danach notfalls hart."""
    rec["want"] = False
    gm_rec_save(rec["id"], rec)
    if not gm_running(rec):
        return False
    try:
        gm_send(rec, "stop")
    except ApiError:
        pass
    t0 = time.time()
    while time.time() - t0 < wait:
        if not gm_running(rec):
            break
        time.sleep(0.5)
    if gm_running(rec):
        if gm_tools()["systemd_run"]:
            run(["systemctl", "stop", gm_unit(rec)], timeout=60)
        run(gm_as(rec, ["screen", "-S", "sp-" + rec["id"], "-X", "quit"]), timeout=15)
        for _ in range(20):
            if not gm_running(rec):
                break
            time.sleep(0.25)
        for pid, n in gm_procs(rec):
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
    audit("system" if who == "auto" else who, f"Spiele: Server „{rec['name']}“ gestoppt")
    return True


def gm_log_path(rec):
    return os.path.join(rec["dir"], "logs", "latest.log")


def gm_log_read(rec, frm):
    """Neuer Text aus dem Protokoll ab Position frm (-1: die letzten Zeilen). -> (Text, neue Position, Größe)"""
    p = gm_log_path(rec)
    try:
        size = os.path.getsize(p)
    except OSError:
        return "", 0, 0
    if frm < 0 or frm > size:
        frm = max(0, size - 24000)
    with open(p, "rb") as f:
        f.seek(frm)
        data = f.read(min(size - frm, 200_000))
    txt = data.decode("utf-8", "replace")
    if frm > 0 and (frm < size and not txt.startswith("\n")) and data and frm == max(0, size - 24000):
        txt = txt.split("\n", 1)[-1]                                 # die erste, angeschnittene Zeile weglassen
    txt = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", txt)
    return txt, frm + len(data), size


GM_RE_JOIN = re.compile(r"\]: (\S{2,24}) joined the game")
GM_RE_LEAVE = re.compile(r"\]: (\S{2,24}) left the game")
GM_RE_LOGIN = re.compile(r"\]: (\S{2,24})\[/[^\]]*\] logged in with entity id")
GM_RE_LOST = re.compile(r"\]: (\S{2,24}) lost connection: ")
GM_RE_TPS = re.compile(r"TPS from last ([0-9smh, ]+):\s*(.+)$")
GM_RE_TICKQ = re.compile(r"Average time per tick:\s*([\d.]+)\s*ms")
GM_RE_LIST = re.compile(r"There are (\d+) of a max of (\d+) players online:?\s*(.*)$")


GM_RE_PROB = re.compile(r"java\.lang\.(AbstractMethodError|NoSuchMethodError|NoSuchFieldError|NoClassDefFoundError|IncompatibleClassChangeError|UnsupportedClassVersionError)(?::\s*(.*))?")
GM_RE_APIVER = re.compile(r"Unsupported API version (\S+) for plugin (\S+)")
GM_RE_UNTESTED = re.compile(r"\]: \[([^\]]+)\] (Version \(MC: [\w.\-]+\) has not yet been tested[^\n]*)")
GM_RE_SELFUPD = re.compile(r"\]: \[([^\]]+)\] .*(?:new update available|update (?:is )?available|newer version (?:is )?available)", re.I)
GM_RE_PKG = re.compile(r"\b[a-z]\w*(?:[./][a-z]\w*){2,}")
GM_RE_JARREF = re.compile(r"\[([A-Za-z0-9_.+\-]+\.jar)(?::[^\]]*)?\]")
GM_PKG_SKIP = ("java.", "javax.", "jdk.", "sun.", "net.minecraft.", "org.bukkit.", "io.papermc.", "io.netty.", "com.mojang.", "org.spigotmc.", "org.apache.", "com.google.", "net.fabricmc.", "org.slf4j.", "org.objectweb.")
GM_SERVER_JAR = re.compile(r"paper|purpur|folia|spigot|bukkit|fabric|minecraft|server|forge|libraries", re.I)


def gm_plugin_packages(rec):
    """Paket-Anfang -> Plugin-Name, gelesen aus plugin.yml der Plugins (nur eingeschaltete .jar)."""
    out = {}
    d = os.path.join(rec["dir"], "plugins")
    try:
        names = sorted(os.listdir(d))
    except OSError:
        return out
    for fn in names:
        fp = os.path.join(d, fn)
        if not fn.endswith(".jar") or not os.path.isfile(fp):
            continue
        try:
            with zipfile.ZipFile(fp) as z:
                for yml in ("plugin.yml", "paper-plugin.yml"):
                    if yml not in z.namelist():
                        continue
                    y = z.read(yml)[:20000].decode("utf-8", "replace")
                    mm, nm = re.search(r"^main:\s*['\"]?([\w.$]+)", y, re.M), re.search(r"^name:\s*['\"]?([\w.\- ]+)", y, re.M)
                    if mm and nm and mm.group(1).count(".") >= 2:
                        out[mm.group(1).rsplit(".", 1)[0]] = nm.group(1).strip()
                    break
        except (OSError, zipfile.BadZipFile, KeyError):
            continue
    return out


def gm_scan_problems(rec, rt, lines):
    """Sucht im Protokoll nach Plugins, die nicht zur Server-Version passen. Nur Belege aus dem Protokoll; ist das Plugin nicht sicher bekannt, steht es nicht drin."""
    probs = rt.setdefault("problems", [])
    pk = None
    for i, ln in enumerate(lines):
        m = GM_RE_PROB.search(ln)
        a = GM_RE_APIVER.search(ln) if not m else None
        u = GM_RE_UNTESTED.search(ln) if not m and not a else None
        if not m and not a and not u:
            continue
        if len(probs) >= 6:
            break
        if u:
            key, pr = ("untested", u.group(1)), {"kind": "untested", "plugin": u.group(1), "text": u.group(2)[:160], "sure": True}
        elif a:
            key, pr = ("api", a.group(2)), {"kind": "apiver", "plugin": a.group(2), "text": a.group(0)[:160], "sure": True}
        else:
            err, msg = m.group(1), (m.group(2) or "")
            ctx = lines[i:i + 14]
            cands = [x for x in GM_RE_PKG.findall(msg.replace("/", ".")) ] + [x.replace("/", ".") for c in ctx[1:] for x in GM_RE_PKG.findall(c)]
            cands = [c for c in cands if not c.startswith(GM_PKG_SKIP)]
            plug = ""
            if cands:
                if pk is None:
                    pk = gm_plugin_packages(rec)
                for c in cands:
                    hit = [n for pre, n in pk.items() if c.startswith(pre + ".") or c == pre]
                    if hit:
                        plug = hit[0]
                        break
            if not plug:                                              # zweiter Beleg: ein Jar-Name im Stapel (~[Name.jar:?])
                for c in ctx[1:]:
                    jr = [j for j in GM_RE_JARREF.findall(c) if not GM_SERVER_JAR.search(j)]
                    if jr:
                        plug = re.sub(r"[-_ ]v?\d[\w.+\-]*\.jar$|\.jar$", "", jr[0])
                        break
            key = (err, plug)
            pr = {"kind": "java" if err == "UnsupportedClassVersionError" else "api", "plugin": plug, "text": (err + (": " + msg if msg else ""))[:200], "sure": bool(plug)}
        if any(x.get("_k") == key for x in probs):
            continue
        pr["_k"] = key
        probs.append(pr)


def gm_plugin_selfupd(rec, txt):
    """Plugins, die im Protokoll selbst melden, dass es ein Update gibt (Name, normalisiert -> Zeile)."""
    out = {}
    for ln in txt.splitlines():
        m = GM_RE_SELFUPD.search(ln)
        if m and not re.search(r"no update|not available|up-to-date", ln, re.I):
            out.setdefault(gm_norm(m.group(1)), re.sub(r"^.*?\]: ", "", ln.strip())[:140])
    return out


def gm_track(rec):
    """Liest das Protokoll weiter und merkt sich, wer online ist und ob der Server bereit ist."""
    rt = GM_RUNTIME.setdefault(rec["id"], {"players": set(), "pos": 0, "ready": False})
    p = gm_log_path(rec)
    try:
        size = os.path.getsize(p)
    except OSError:
        return rt
    try:
        ino = os.stat(p).st_ino
    except OSError:
        ino = None
    if size < rt.get("pos", 0) or (rt.get("ino") and ino and rt["ino"] != ino):
        rt.update(players=set(), pos=0, ready=False, stopped_clean=False, problems=[])   # neues Protokoll (Neustart): auch „wird beendet“ und alte Hinweise vergessen
    rt["ino"] = ino
    if size > rt.get("pos", 0):
        with open(p, "rb") as f:
            f.seek(rt.get("pos", 0))
            data = f.read(min(size - rt.get("pos", 0), 5_000_000))
        rt["pos"] = rt.get("pos", 0) + len(data)
        lines_ = data.decode("utf-8", "replace").splitlines()
        try:
            gm_scan_problems(rec, rt, lines_)
        except Exception:                                            # die Erkennung darf das Mitlesen nie stören
            pass
        for ln in lines_:
            if "Starting minecraft server version" in ln:
                rt["stage"], rt["pct"], rt["stopped_clean"] = "Startet", None, False
            elif "Preparing level" in ln:
                rt["stage"] = "Welt wird geladen"
            elif "Preparing spawn area" in ln:
                mp_ = re.search(r"(\d+)%", ln)
                rt["stage"], rt["pct"] = "Startbereich der Welt wird vorbereitet", int(mp_.group(1)) if mp_ else None
            elif "Enabling " in ln and "]: [" in ln:
                me_ = re.search(r"Enabling ([A-Za-z0-9_.\-]+) v", ln)
                if me_ and not rt.get("ready"):
                    rt["stage"] = "Plugin " + me_.group(1) + " wird geladen"
            m = GM_RE_JOIN.search(ln) or GM_RE_LOGIN.search(ln)
            if m:
                if m.group(1) not in rt["players"]:
                    rt["join_new"] = rt.get("join_new", []) + [m.group(1)]
                rt["players"].add(m.group(1))
                continue
            m = GM_RE_LEAVE.search(ln) or GM_RE_LOST.search(ln)
            if m:
                rt["players"].discard(m.group(1))
                continue
            m = GM_RE_TPS.search(ln)
            if m:                                                      # Paper/Purpur: /tps
                labels = [x.strip() for x in m.group(1).split(",")]            # Paper: 1m, 5m, 15m. Purpur zusätzlich 5s
                vals = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", m.group(2))]
                nums = [v for lb, v in zip(labels, vals) if lb in ("1m", "5m", "15m")]
                if nums:
                    rt["tps"], rt["tps_t"], rt["mspt"] = nums, time.time(), None
                continue
            m = GM_RE_TICKQ.search(ln)
            if m:                                                      # Vanilla/Fabric: /tick query
                ms_ = float(m.group(1))
                rt["mspt"], rt["tps"], rt["tps_t"] = ms_, [round(min(20.0, 1000 / ms_), 1) if ms_ > 0 else 20.0], time.time()
                continue
            m = GM_RE_LIST.search(ln)
            if m:                                                      # Antwort auf den Befehl list: das ist die genaueste Quelle
                rt["players"] = {x.strip() for x in m.group(3).split(",") if re.fullmatch(r"\w{2,24}", x.strip())}
            elif "]: Done (" in ln:
                rt["ready"] = True
                rt["stopped_clean"] = False
                rt["stage"], rt["pct"] = "", None
                if rt.get("started") and not rt.get("timed"):                # Startdauer merken (für die Zeitangabe beim Aufwecken)
                    d_ = time.time() - rt["started"]
                    if 3 < d_ < 1800:
                        old_ = rec.get("start_secs")
                        rec["start_secs"] = int(d_ if not old_ else (old_ + d_) / 2)
                        rt["timed"] = True
                        gm_rec_save(rec["id"], rec)
            elif "]: Stopping server" in ln:
                rt["ready"] = False
                rt["stage"] = "Welten werden gespeichert"
                rt["players"] = set()
                rt["stopped_clean"] = True
    return rt


GM_CPU = {}


def gm_stats(rec):
    pid = gm_java_pid(rec)
    if not pid:
        return {"pid": None, "rss_mb": None, "cpu": None, "uptime": None}
    rss = cpu = up = None
    try:
        for ln in open(f"/proc/{pid}/status"):
            if ln.startswith("VmRSS:"):
                rss = round(int(ln.split()[1]) / 1024)
        st = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()
        ticks = int(st[11]) + int(st[12])
        now = time.time()
        prev = GM_CPU.get(rec["id"])
        if prev and now > prev[0]:
            cpu = round(100 * (ticks - prev[1]) / os.sysconf("SC_CLK_TCK") / (now - prev[0]), 1)
        GM_CPU[rec["id"]] = (now, ticks)
        boot = float(open("/proc/uptime").read().split()[0])
        up = int(boot - int(st[19]) / os.sysconf("SC_CLK_TCK"))
    except (OSError, ValueError, IndexError):
        pass
    return {"pid": pid, "rss_mb": rss, "cpu": cpu, "uptime": up}


def gm_standby_info(rec, rt, running):
    """Ein Satz für die Oberfläche: wann (oder warum nicht) der Server in den Standby geht."""
    if not running or not rec.get("standby_on"):
        return ""
    if rec.get("game", "minecraft") != "minecraft":
        return ""
    if not rt.get("ready"):
        return "Schlafen: Der Server meldet sich noch nicht als „fertig gestartet“, darum läuft die Wartezeit noch nicht."
    if rt.get("players"):
        return "Schläft nicht ein, weil online ist: " + ", ".join(sorted(rt["players"])[:5]) + "."
    mins = max(1, int(rec.get("standby_min") or 10))
    return f"Niemand online: Die Wartezeit von {mins} Min läuft, danach schläft der Server ein."


def gm_view(rec):
    """Was die Oberfläche über einen Server wissen muss."""
    job = GM_JOBS.get(rec["id"]) or {}
    running = gm_running(rec) if rec.get("phase", "ready") == "ready" else False
    rt = gm_track(rec) if running else GM_RUNTIME.get(rec["id"], {})
    props = gm_props_read(rec["dir"]) if os.path.isdir(rec["dir"]) else {}
    st = gm_stats(rec) if running else {"pid": None, "rss_mb": None, "cpu": None, "uptime": None}
    if job.get("phase"):
        state = job["phase"]
    elif rec.get("phase") == "failed":
        state = "failed"
    elif running:
        state = "stopping" if rt.get("stopped_clean") else ("running" if rt.get("ready") or rt.get("seen_ready") else "starting")
    else:
        state = "crashed" if rec.get("want") and rec.get("gave_up") else ("standby" if rec.get("standby") else "stopped")
    return {"id": rec["id"], "name": rec["name"], "game": rec.get("game", "minecraft"), "kind": rec.get("kind", ""), "kind_name": GM_KINDS.get(rec.get("kind", ""), rec.get("kind", "")),
            "version": rec.get("version", ""), "dir": rec["dir"], "port": int(props.get("server-port") or rec.get("port") or 25565), "ram_mb": rec.get("ram_mb"), "state": state,
            "players": sorted(rt.get("players", [])) if running else [], "problems": [{k: v for k, v in x.items() if k != "_k"} for x in rt.get("problems", [])] if running else [], "max_players": int(props.get("max-players") or 20), "pct": job.get("pct"), "err": job.get("err") or rec.get("err", ""), "notice": rec.get("notice", ""),
            "autostart": bool(rec.get("autostart")), "autorestart": rec.get("autorestart") is not False,
            "tps": rt.get("tps") if running and time.time() - rt.get("tps_t", 0) < 180 else None, "mspt": rt.get("mspt") if running and time.time() - rt.get("tps_t", 0) < 180 else None, "icon": gm_icon_url(rec), "size_mb": (gm_sizes(rec) or {}).get("total_mb"), "worlds_mb": (gm_sizes(rec) or {}).get("worlds_mb"), "backup_days": int(rec.get("backup_days") or 0),
            "stage": rt.get("stage", "") if state in ("starting", "stopping") else "", "stage_pct": rt.get("pct") if state == "starting" else None, "standby_on": bool(rec.get("standby_on")), "standby_info": gm_standby_info(rec, rt, running) if state == "running" else "", "standby_min": int(rec.get("standby_min") or 10), "cores": os.cpu_count() or 1, "spar_on": bool(rec.get("spar_on")), "spar_min": int(rec.get("spar_min") or 5), "spar_pct": int(rec.get("spar_pct") or 100), "spar_active": bool(rt.get("spar_active")), "systemd": gm_tools()["systemd_run"],
            "backup_hours": int(rec.get("backup_hours") or 0), "backup_keep": int(rec.get("backup_keep") or 5), "last_backup": rec.get("last_backup"), "cpu_pct": int(rec.get("cpu_pct") or 0),
            "owned": bool(rec.get("owned")), "cmd": " ".join(rec["cmd"]) if rec.get("cmd") else "", "java_min": rec.get("java_min"), **st}


