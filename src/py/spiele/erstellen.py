# Datei: py/spiele/erstellen.py
# Spiele-Server: neuen Server anlegen (Version wählen, einrichten, Einstellungen vorbelegen).

# ---------------------------------------------------------------- Server erstellen
GM_UPLOADS = os.path.join(DATA, "games_upload")
GM_VER_CACHE = {}


def gm_total_ram_mb():
    try:
        return int(re.search(r"MemTotal:\s+(\d+)", _read("/proc/meminfo")).group(1)) // 1024
    except (AttributeError, ValueError):
        return 4096


def api_games_versions(req):
    gm_need_enabled()
    kind = str(req.body.get("kind") or "")
    if kind not in ("paper", "purpur", "vanilla", "fabric"):
        raise ApiError("Diese Art gibt es nicht.")
    c = GM_VER_CACHE.get(kind)
    if c and time.time() - c[0] < 600:
        return {"versions": c[1]}
    try:
        v = gm_versions(kind)[:60]
    except OSError as e:
        raise ApiError("Die Versionen konnten nicht geladen werden. Ist das Internet da? " + str(e)[:80])
    GM_VER_CACHE[kind] = (time.time(), v)
    return {"versions": v}


def gm_prop_val(k, v):
    return re.sub(r"[\r\n\0]", " ", str(v))[:200]


def gm_create_worker(rec, props, pw):
    sid = rec["id"]
    created = False
    try:
        os.makedirs(rec["dir"])
        created = True
        os.chmod(rec["dir"], 0o750)
        os.chown(rec["dir"], pw.pw_uid, pw.pw_gid)
        GM_JOBS[sid].update(phase="creating", pct=15)
        gm_download_jar(rec["kind"], rec["version"], os.path.join(rec["dir"], "server.jar"))
        GM_JOBS[sid]["pct"] = 85
        with gm_open_new(rec["dir"], os.path.join(rec["dir"], "eula.txt"), "w") as f:
            f.write("# Vom ServerPanel angelegt. Die Minecraft-EULA (https://aka.ms/MinecraftEULA) wurde beim Erstellen akzeptiert.\neula=true\n")
        gm_props_write(rec["dir"], {k: gm_prop_val(k, v) for k, v in props.items()})
        gm_chown_tree(rec["dir"], pw.pw_uid, pw.pw_gid)
        rec["phase"] = "ready"
        rec.pop("err", None)
        audit("system", f"Spiele: Server „{rec['name']}“ ({GM_KINDS[rec['kind']]} {rec['version']}) erstellt")
    except (ApiError, OSError) as e:
        rec["phase"], rec["err"] = "failed", (e.msg if isinstance(e, ApiError) else str(e))[:200]
        if created:
            shutil.rmtree(rec["dir"], ignore_errors=True)
    finally:
        gm_rec_save(sid, rec)
        GM_JOBS.pop(sid, None)


def api_games_create(req):
    gm_need_enabled()
    b = req.body
    kind, version, name = str(b.get("kind") or ""), str(b.get("version") or ""), str(b.get("name") or "").strip()
    if kind not in ("paper", "purpur", "vanilla", "fabric"):
        raise ApiError("Bitte eine Art wählen (Paper, Purpur, Vanilla oder Fabric).")
    if not GM_VER_RE.match(version):
        raise ApiError("Bitte eine Version wählen.")
    if not name or len(name) > 40 or any(ord(c) < 32 for c in name):
        raise ApiError("Bitte gib dem Server einen Namen (höchstens 40 Zeichen).")
    if b.get("eula") is not True:
        raise ApiError("Du musst der Minecraft-EULA zustimmen (https://aka.ms/MinecraftEULA), sonst startet der Server nicht.")
    try:
        ram = int(b.get("ram_mb") or 2048)
    except (TypeError, ValueError):
        raise ApiError("Der Arbeitsspeicher muss eine Zahl sein.")
    top = max(1024, gm_total_ram_mb() - 1536)
    if not 512 <= ram <= top:
        raise ApiError(f"Der Arbeitsspeicher muss zwischen 512 und {top} MB liegen (der Server hat {gm_total_ram_mb()} MB, ein Teil bleibt fürs System).")
    port = gm_port_check(b.get("port") or 25565)
    t = gm_tools()
    if not t["screen"] or not t["runuser"]:
        raise ApiError("Dafür fehlt das Programm „screen“. Installiere es oben unter „Programme installieren“.")
    props = {"server-port": port, "motd": str(b.get("motd") or name)}
    for k, vals in (("difficulty", ("peaceful", "easy", "normal", "hard")), ("gamemode", ("survival", "creative", "adventure", "spectator"))):
        if b.get(k):
            if b[k] not in vals:
                raise ApiError("Ungültige Einstellung: " + k)
            props[k] = b[k]
    if b.get("max_players"):
        try:
            props["max-players"] = max(1, min(500, int(b["max_players"])))
        except (TypeError, ValueError):
            raise ApiError("Die Spielerzahl muss eine Zahl sein.")
    pw = gm_ensure_user()
    pw, root = gm_ensure_root()
    sid = gm_new_id(name)
    rec = {"id": sid, "name": name, "game": "minecraft", "kind": kind, "version": version, "dir": os.path.join(root, sid), "jar": "server.jar", "ram_mb": ram, "port": port, "flags": "aikar",
           "autostart": bool(b.get("autostart")), "autorestart": True, "owned": True, "phase": "creating", "created": int(time.time()), "backup_keep": 5, "backup_days": 14, "backup_hours": 0}
    gm_rec_save(sid, rec)
    GM_JOBS[sid] = {"phase": "creating", "pct": 5}
    threading.Thread(target=gm_create_worker, args=(rec, props, pw), daemon=True).start()
    audit(req.user, f"Spiele: Server „{name}“ ({GM_KINDS[kind]} {version}) wird erstellt")
    return {"ok": True, "id": sid}


