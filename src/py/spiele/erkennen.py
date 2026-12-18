# Datei: py/spiele/erkennen.py
# Spiele-Server: vorhandene Server erkennen und untersuchen (Art, Version, Java-Aufruf), Grundlage für den
# Import.

# ---------------------------------------------------------------- Server erkennen (Import)
def gm_parse_java_args(args):
    """Aus einem Java-Aufruf: Speicher, Zusatz-Optionen, Server-Datei."""
    ram, jvm, jar = None, [], None
    i = 0
    while i < len(args):
        a = args[i]
        m = re.match(r"^-Xmx(\d+)([kKmMgG]?)$", a)
        if m:
            n, u = int(m.group(1)), m.group(2).lower()
            ram = n * 1024 if u == "g" else n if u in ("m", "") else max(1, n // 1024)
        elif a == "-jar" and i + 1 < len(args):
            jar = os.path.basename(args[i + 1])
            i += 1
        elif a.startswith(("-XX:", "-D")) and re.match(r"^-(XX:|D)[A-Za-z0-9_.:=+\-/]{1,80}$", a):
            jvm.append(a)
        i += 1
    return ram, jvm, jar


def gm_running_java_cmd(d):
    """Läuft in diesem Ordner gerade ein Java-Server? Dann sein Aufruf."""
    real = os.path.realpath(d)
    try:
        pids = [int(x) for x in os.listdir("/proc") if x.isdigit()]
    except OSError:
        return None
    for pid in pids:
        try:
            if os.path.realpath(f"/proc/{pid}/cwd") != real or open(f"/proc/{pid}/comm").read().strip() == "screen":
                continue
            args = [x for x in open(f"/proc/{pid}/cmdline", "rb").read().decode("utf-8", "replace").split("\0") if x]
            if args:
                return {"pid": pid, "args": args}
        except OSError:
            continue
    return None


def gm_zip_peek(path, member, limit=300_000):
    try:
        with zipfile.ZipFile(path) as z:
            info = z.getinfo(member)
            if info.file_size > limit:
                return ""
            return z.read(member).decode("utf-8", "replace")
    except (OSError, KeyError, zipfile.BadZipFile, RuntimeError):
        return ""


def gm_inspect(d):
    """Liest einen Server-Ordner aus, ohne etwas zu verändern."""
    out = {"dir": d, "kind": "", "kind_name": "", "version": "", "jar": "", "port": 25565, "level": "world", "worlds": [], "plugins": 0, "mods": 0, "ram_mb": None, "jvm": [], "java_min": None,
           "eula": False, "has_props": False, "cmd": [], "running": False, "owner": "", "size_mb": 0, "warnings": [], "max_players": 20}
    try:
        files = os.listdir(d)
    except OSError:
        raise ApiError("Dieser Ordner lässt sich nicht lesen.")
    jars = sorted(f for f in files if f.endswith(".jar") and os.path.isfile(os.path.join(d, f)))

    def pick():
        for pat in ("server.jar", "paper", "purpur", "fabric-server-launch", "spigot", "forge", "minecraft_server"):
            for f in jars:
                if f.lower() == pat or f.lower().startswith(pat):
                    return f
        return max(jars, key=lambda f: os.path.getsize(os.path.join(d, f))) if jars else ""
    jar = pick()
    out["jar"] = jar
    ex = lambda *p: os.path.exists(os.path.join(d, *p))
    forge = ex("libraries", "net", "minecraftforge") or ex("libraries", "net", "neoforged") or ex("user_jvm_args.txt")
    if ex("purpur.yml") or "purpur" in jar.lower():
        out["kind"] = "purpur"
    elif ex("config", "paper-global.yml") or ex("paper.yml") or "paper" in jar.lower():
        out["kind"] = "paper"
    elif ex(".fabric") or "fabric" in jar.lower():
        out["kind"] = "fabric"
    elif forge:
        out["kind"] = "custom"
        out["warnings"].append("Forge/NeoForge erkannt: Der Server wird mit dem Start-Befehl aus deinen Dateien gestartet.")
    elif ex("spigot.yml") or "spigot" in jar.lower() or "bukkit" in jar.lower():
        out["kind"] = "custom"
    elif jar:
        out["kind"] = "vanilla" if (ex("server.properties") or "server" in jar.lower() or "minecraft" in jar.lower()) else "custom"
    if not out["kind"]:
        out["warnings"].append("Hier wurde keine Server-Datei (.jar) gefunden.")
    out["kind_name"] = GM_KINDS.get(out["kind"], "")
    ver = ""
    m = re.search(r"(\d+\.\d+(?:\.\d+)?)", jar)
    if m:
        ver = m.group(1)
    if not ver:
        m = re.search(r"MC: ([\d.]+)", _read(os.path.join(d, "version_history.json")))
        ver = m.group(1) if m else ""
    if not ver:
        m = re.search(r"Starting minecraft server version ([\d.]+)", _read(os.path.join(d, "logs", "latest.log"))[:20000])
        ver = m.group(1) if m else ""
    if not ver and jar:
        txt = gm_zip_peek(os.path.join(d, jar), "version.json")
        m = re.search(r'"(?:id|name)"\s*:\s*"(\d+\.\d+(?:\.\d+)?)"', txt)
        ver = m.group(1) if m else ""
    out["version"] = ver
    props = gm_props_read(d)
    out["has_props"] = ex("server.properties")
    try:
        out["port"] = int(props.get("server-port") or 25565)
        out["max_players"] = int(props.get("max-players") or 20)
    except ValueError:
        pass
    out["level"] = props.get("level-name") or "world"
    for n in sorted(files):
        if os.path.isdir(os.path.join(d, n)) and os.path.exists(os.path.join(d, n, "level.dat")):
            out["worlds"].append(n)
    out["plugins"] = len([f for f in (os.listdir(os.path.join(d, "plugins")) if ex("plugins") else []) if f.endswith(".jar")])
    out["mods"] = len([f for f in (os.listdir(os.path.join(d, "mods")) if ex("mods") else []) if f.endswith(".jar")])
    out["eula"] = "eula=true" in _read(os.path.join(d, "eula.txt")).replace(" ", "").lower()
    args = None
    run_ = gm_running_java_cmd(d)
    if run_:
        out["running"] = True
        args = run_["args"]
    else:
        for f in sorted(files):
            if f.endswith(".sh") and os.path.getsize(os.path.join(d, f)) < 20000:
                for ln in _read(os.path.join(d, f)).splitlines():
                    if "java" in ln and "-jar" in ln and not ln.lstrip().startswith("#"):
                        try:
                            args = shlex.split(ln.strip())
                        except ValueError:
                            args = None
                        break
            if args:
                break
    if args:
        ram, jvm, jar2 = gm_parse_java_args(args)
        out["ram_mb"], out["jvm"] = ram, jvm
        if jar2 and not out["jar"]:
            out["jar"] = jar2
    if out["kind"] == "custom":
        if forge:
            ua = sorted(glob.glob(os.path.join(d, "libraries", "net", "*", "*", "*", "unix_args.txt")))
            if ua:
                out["cmd"] = ["java", "@user_jvm_args.txt" if ex("user_jvm_args.txt") else "-Xmx2G", "@" + os.path.relpath(ua[-1], d), "nogui"]
        elif jar:
            out["cmd"] = ["java"] + ([f"-Xmx{out['ram_mb']}M"] if out["ram_mb"] else ["-Xmx2G"]) + out["jvm"] + ["-jar", jar, "nogui"]
    out["java_min"] = gm_need_java(ver) if ver else None
    try:
        out["owner"] = pwd.getpwuid(os.stat(d).st_uid).pw_name
    except (KeyError, OSError):
        pass
    tot = 0
    for dp, dns, fns in os.walk(d):
        for fn in fns:
            try:
                tot += os.lstat(os.path.join(dp, fn)).st_size
            except OSError:
                pass
        if tot > 2 ** 40:
            break
    out["size_mb"] = round(tot / 1024 / 1024)
    if out["running"]:
        out["warnings"].append("In diesem Ordner läuft gerade ein Server. Beende ihn zuerst, damit die Welt vollständig gespeichert ist.")
    for bd in ("backups", "backup"):
        if ex(bd) and os.path.isdir(os.path.join(d, bd)):
            bsz = sum(os.lstat(os.path.join(dp, f)).st_size for dp, _, fs in os.walk(os.path.join(d, bd)) for f in fs if os.path.exists(os.path.join(dp, f)))
            if bsz > 500 * 1024 * 1024:
                out["warnings"].append(f"Der Ordner „{bd}“ ist {round(bsz / 1024 ** 3, 1)} GB groß (Sicherungen eines Plugins). Beim Kopieren wird er mitkopiert; das ServerPanel selbst nimmt ihn nicht in seine Sicherungen auf.")
    if not out["has_props"] and out["kind"]:
        out["warnings"].append("Es gibt noch keine server.properties (der Server wurde noch nie gestartet). Das ist in Ordnung, sie wird beim ersten Start angelegt.")
    return out


def api_games_inspect(req):
    gm_need_enabled()
    d = gm_safe_dir(str(req.body.get("path") or ""))
    return gm_inspect(d)


