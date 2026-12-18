# Datei: py/spiele/import.py
# Spiele-Server: bestehenden Server übernehmen (Ordner, ZIP oder Upload); sicheres Auspacken von
# ZIP-Dateien.

# ---------------------------------------------------------------- Import: Ordner, ZIP, Upload
def gm_unzip(zpath, dest, job=None, max_bytes=30 * 1024 ** 3, max_files=300_000):
    """Packt ein ZIP sicher aus: keine Pfade nach draußen, keine Verknüpfungen, begrenzte Größe."""
    try:
        z = zipfile.ZipFile(zpath)
    except (zipfile.BadZipFile, OSError):
        raise ApiError("Das ist keine gültige ZIP-Datei.")
    with z:
        infos = z.infolist()
        if len(infos) > max_files:
            raise ApiError("Das ZIP enthält zu viele Dateien.")
        total = sum(i.file_size for i in infos)
        comp = sum(i.compress_size for i in infos) or 1
        if total > max_bytes:
            raise ApiError("Das ZIP ist entpackt zu groß.")
        if total > 2 * 1024 ** 3 and total / comp > 500:
            raise ApiError("Das ZIP sieht wie eine „ZIP-Bombe“ aus und wird nicht ausgepackt.")
        free = shutil.disk_usage(os.path.dirname(dest) if os.path.isdir(os.path.dirname(dest)) else "/").free
        if total * 1.1 > free:
            raise ApiError(f"Nicht genug freier Platz (gebraucht {total // 1024 // 1024} MB, frei {free // 1024 // 1024} MB).")
        done = 0
        base = os.path.realpath(dest)
        os.makedirs(dest, exist_ok=True)
        for i in infos:
            name = i.filename.replace("\\", "/")
            if name.startswith("__MACOSX/") or name.endswith(".DS_Store"):
                continue
            if name.startswith("/") or re.match(r"^[A-Za-z]:", name) or ".." in name.split("/") or "\0" in name:
                raise ApiError("Das ZIP enthält unsichere Pfade und wird nicht ausgepackt.")
            if ((i.external_attr >> 16) & 0o170000) == 0o120000:
                raise ApiError("Das ZIP enthält Verknüpfungen und wird nicht ausgepackt.")
            target = os.path.join(dest, name)
            if not os.path.realpath(target).startswith(base + os.sep) and os.path.realpath(target) != base:
                raise ApiError("Das ZIP enthält unsichere Pfade und wird nicht ausgepackt.")
            if i.is_dir() or name.endswith("/"):
                os.makedirs(target, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            written = 0
            with z.open(i) as src, open(target, "wb") as out:
                while True:
                    chunk = src.read(1024 * 1024)
                    if not chunk:
                        break
                    written += len(chunk)
                    if written > i.file_size + 1024:
                        raise ApiError("Das ZIP ist beschädigt.")
                    out.write(chunk)
            done += written
            if job is not None and total:
                job["pct"] = 10 + int(70 * done / total)


def gm_find_root(d):
    """Der eigentliche Server-Ordner: oft liegt alles noch in einem Unterordner des ZIPs."""
    def looks(x):
        try:
            fs = os.listdir(x)
        except OSError:
            return False
        return "server.properties" in fs or any(f.endswith(".jar") for f in fs) or any(os.path.exists(os.path.join(x, f, "level.dat")) for f in fs if os.path.isdir(os.path.join(x, f)))
    cur = d
    for _ in range(4):
        if looks(cur):
            return cur
        subs = [f for f in os.listdir(cur) if os.path.isdir(os.path.join(cur, f))]
        if len(subs) == 1:
            cur = os.path.join(cur, subs[0])
        else:
            hit = [s_ for s_ in subs if looks(os.path.join(cur, s_))]
            if len(hit) == 1:
                return os.path.join(cur, hit[0])
            break
    return d


def gm_copy_tree(src, dst, job=None):
    total = 0
    for dp, dns, fns in os.walk(src):
        for fn in fns:
            try:
                total += os.lstat(os.path.join(dp, fn)).st_size
            except OSError:
                pass
    free = shutil.disk_usage(os.path.dirname(dst)).free
    if total * 1.1 > free:
        raise ApiError(f"Nicht genug freier Platz (gebraucht {total // 1024 // 1024} MB, frei {free // 1024 // 1024} MB).")
    done = 0
    for dp, dns, fns in os.walk(src):
        dns[:] = [x for x in dns if x != ".screen"]
        rel = os.path.relpath(dp, src)
        os.makedirs(os.path.join(dst, rel) if rel != "." else dst, exist_ok=True)
        for fn in fns:
            s_, t_ = os.path.join(dp, fn), os.path.join(dst, rel, fn) if rel != "." else os.path.join(dst, fn)
            if os.path.islink(s_):
                os.symlink(os.readlink(s_), t_)
                continue
            shutil.copy2(s_, t_)
            done += os.path.getsize(t_)
            if job is not None and total:
                job["pct"] = 10 + int(70 * done / total)


def gm_import_worker(rec, src_kind, src, pw, opts):
    sid = rec["id"]
    job = GM_JOBS[sid]
    cleanup = None
    try:
        if src_kind == "folder" and opts.get("mode") == "inplace":
            d = src
        else:
            dest = rec["dir"]
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            if src_kind == "folder":
                job.update(phase="copying", pct=10)
                gm_copy_tree(src, dest, job)
            else:
                job.update(phase="unpacking", pct=10)
                gm_unzip(src, dest, job)
                if src_kind == "upload":
                    cleanup = src
            sub = gm_find_root(dest)
            if sub != dest:                                          # alles liegt in einem Unterordner: nach oben holen
                tmp = dest + ".tmp-root"
                os.rename(sub, tmp)
                shutil.rmtree(dest)
                os.rename(tmp, dest)
            d = dest
            rec["owned"] = True
        rec["dir"] = d
        job.update(phase="checking", pct=85)
        info = gm_inspect(d)
        if not info["kind"]:
            raise ApiError("Hier wurde keine Server-Datei gefunden. Wähle den Ordner, in dem die .jar-Datei des Servers liegt.")
        rec.update(kind=info["kind"], version=info["version"], jar=info["jar"] or "server.jar", port=info["port"], flags="aikar" if not info["jvm"] else "own", jvm=info["jvm"],
                   java_min=info["java_min"] or 8)
        rec["ram_mb"] = info["ram_mb"] or 2048
        if info["kind"] == "custom":
            if not info["cmd"]:
                raise ApiError("Der Start-Befehl dieses Servers konnte nicht erkannt werden.")
            rec["cmd"] = info["cmd"]
        if opts.get("ram_mb"):
            rec["ram_mb"] = int(opts["ram_mb"])
        if opts.get("eula") and not info["eula"]:
            with gm_open_new(d, os.path.join(d, "eula.txt"), "w") as f:
                f.write("# Vom ServerPanel angelegt: die Minecraft-EULA (https://aka.ms/MinecraftEULA) wurde beim Import akzeptiert.\neula=true\n")
        job.update(phase="rights", pct=92)
        if opts.get("mode") != "inplace" or opts.get("fix_owner"):
            gm_chown_tree(d, pw.pw_uid, pw.pw_gid)
            try:
                os.chmod(d, 0o750)
            except OSError:
                pass
        rec["phase"] = "ready"
        rec.pop("err", None)
        audit("system", f"Spiele: Server „{rec['name']}“ importiert ({info['kind_name']} {info['version']}, {'an Ort und Stelle' if opts.get('mode') == 'inplace' else 'kopiert'})")
    except (ApiError, OSError, zipfile.BadZipFile) as e:
        rec["phase"], rec["err"] = "failed", (e.msg if isinstance(e, ApiError) else str(e))[:200]
        if rec.get("owned") and os.path.isdir(rec["dir"]) and os.path.realpath(rec["dir"]).startswith(os.path.realpath(gm_cfg()["root"]) + os.sep):
            shutil.rmtree(rec["dir"], ignore_errors=True)
    finally:
        if cleanup:
            try:
                os.remove(cleanup)
            except OSError:
                pass
        gm_rec_save(sid, rec)
        GM_JOBS.pop(sid, None)


def api_games_import(req):
    gm_need_enabled()
    b = req.body
    src_kind = str(b.get("source") or "")
    name = str(b.get("name") or "").strip()
    if not name or len(name) > 40 or any(ord(c) < 32 for c in name):
        raise ApiError("Bitte gib dem Server einen Namen (höchstens 40 Zeichen).")
    mode = b.get("mode") if b.get("mode") in ("copy", "inplace") else "copy"
    if src_kind == "folder":
        src = gm_safe_dir(str(b.get("path") or ""))
        if gm_running_java_cmd(src):
            raise ApiError("In diesem Ordner läuft gerade ein Server. Beende ihn zuerst (im Spiel mit /stop), sonst kann die Welt beschädigt kopiert werden.")
        gm_root = os.path.realpath(gm_cfg()["root"])
        if src == gm_root or src.startswith(gm_root + os.sep) or gm_root.startswith(src + os.sep):
            raise ApiError("Dieser Ordner liegt im Spiele-Ordner des ServerPanels oder enthält ihn.")
    elif src_kind == "zip":
        src = str(b.get("path") or "")
        if not src.startswith("/") or not src.lower().endswith(".zip") or not os.path.isfile(src):
            raise ApiError("Bitte den vollständigen Pfad zu einer ZIP-Datei auf dem Server angeben (sie endet auf .zip).")
        mode = "copy"
    elif src_kind == "upload":
        uid_ = str(b.get("upload") or "")
        if not re.fullmatch(r"[a-f0-9]{16}", uid_) or not os.path.isfile(os.path.join(GM_UPLOADS, uid_ + ".zip")):
            raise ApiError("Die hochgeladene Datei wurde nicht gefunden. Lade sie noch einmal hoch.")
        src = os.path.join(GM_UPLOADS, uid_ + ".zip")
        mode = "copy"
    else:
        raise ApiError("Bitte Ordner oder ZIP wählen.")
    pw = gm_ensure_user()
    pw, root = gm_ensure_root()
    sid = gm_new_id(name)
    rec = {"id": sid, "name": name, "game": "minecraft", "kind": "", "version": "", "dir": os.path.join(root, sid) if mode == "copy" else src, "jar": "server.jar", "ram_mb": 2048, "port": 25565,
           "autostart": bool(b.get("autostart")), "autorestart": True, "owned": mode == "copy", "phase": "importing", "created": int(time.time()), "backup_keep": 5, "backup_days": 14, "backup_hours": 0}
    gm_rec_save(sid, rec)
    GM_JOBS[sid] = {"phase": "copying" if src_kind == "folder" else "unpacking", "pct": 5}
    opts = {"mode": mode, "eula": b.get("eula") is True, "fix_owner": b.get("fix_owner") is True, "ram_mb": b.get("ram_mb")}
    threading.Thread(target=gm_import_worker, args=(rec, src_kind, src, pw, opts), daemon=True).start()
    audit(req.user, f"Spiele: Server „{name}“ wird importiert ({src_kind})")
    return {"ok": True, "id": sid}


def api_games_upload(req):
    """Nimmt eine große Datei in Stücken entgegen (der Browser schickt sie Stück für Stück)."""
    gm_need_enabled()
    b = req.body
    uid_ = str(b.get("upload") or "")
    if not re.fullmatch(r"[a-f0-9]{16}", uid_):
        raise ApiError("Ungültige Kennung.")
    try:
        data = base64.b64decode(str(b.get("data") or ""), validate=True)
        offset = int(b.get("offset") or 0)
    except (ValueError, TypeError):
        raise ApiError("Ungültiges Stück.")
    if len(data) > 900_000:
        raise ApiError("Das Stück ist zu groß.")
    os.makedirs(GM_UPLOADS, exist_ok=True)
    os.chmod(GM_UPLOADS, 0o700)
    part = os.path.join(GM_UPLOADS, uid_ + ".part")
    cur = os.path.getsize(part) if os.path.exists(part) else 0
    if offset != cur:
        raise ApiError("Das Stück kommt in der falschen Reihenfolge an. Starte den Upload neu.")
    if cur + len(data) > 8 * 1024 ** 3:
        raise ApiError("Die Datei ist größer als 8 GB.")
    if cur == 0 and data[:2] != b"PK" and b.get("raw") is not True:
        raise ApiError("Das ist keine ZIP-Datei.")
    free = shutil.disk_usage(GM_UPLOADS).free
    if len(data) * 3 > free:
        raise ApiError("Nicht genug freier Platz für den Upload.")
    with open(part, "ab") as f:
        f.write(data)
    size = cur + len(data)
    done = b.get("last") is True
    if done:
        os.replace(part, os.path.join(GM_UPLOADS, uid_ + ".zip"))
    return {"upload": uid_, "size": size, "done": done}


