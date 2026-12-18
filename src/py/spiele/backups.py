# Datei: py/spiele/backups.py
# Spiele-Server: Sicherungen anlegen, auflisten, wiederherstellen und den Server als ZIP herunterladen.

# ---------------------------------------------------------------- Backups
GM_BACKUP_SKIP = {"backups", "backup", "logs", "crash-reports", "cache", "libraries", "versions", ".screen", "debug"}
GM_BACKUP_RE = re.compile(r"^\d{8}-\d{6}[a-z0-9-]*\.zip$")


def gm_backup_dir(rec):
    d = os.path.join(gm_cfg()["root"], "_backups", rec["id"])
    os.makedirs(d, exist_ok=True)
    os.chmod(os.path.dirname(d), 0o700)
    os.chmod(d, 0o700)
    return d


def gm_backup_list(rec):
    d = gm_backup_dir(rec)
    out = []
    for fn in sorted(os.listdir(d), reverse=True):
        if GM_BACKUP_RE.match(fn):
            p = os.path.join(d, fn)
            out.append({"file": fn, "size": os.path.getsize(p), "t": int(os.path.getmtime(p)), "label": fn[16:-4].strip("-")})
    return out


def gm_wait_saved(rec, size0, timeout=30):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with open(gm_log_path(rec), "rb") as f:
                f.seek(size0)
                if b"Saved the game" in f.read():
                    return True
        except OSError:
            pass
        time.sleep(0.5)
    return False



def gm_worlds(rec):
    """Die Minecraft-Welten im Server-Ordner (oberste Ordner mit level.dat, dazu Nether und Ende der Haupt-Welt)."""
    base = rec["dir"]
    out = []
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return out
    lvl = gm_props_read(base).get("level-name") or "world"
    for n in names:
        p = os.path.join(base, n)
        if n in GM_BACKUP_SKIP or n.startswith(".") or not os.path.isdir(p) or os.path.islink(p):
            continue
        if os.path.exists(os.path.join(p, "level.dat")) or n in (lvl + "_nether", lvl + "_the_end"):
            out.append(n)
    return out


def gm_dir_size(path):
    tot, stack = 0, [path]
    while stack:
        p = stack.pop()
        try:
            with os.scandir(p) as it:
                for e in it:
                    try:
                        if e.is_symlink():
                            continue
                        if e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                        else:
                            tot += e.stat(follow_symlinks=False).st_size
                    except OSError:
                        continue
        except OSError:
            continue
    return tot


GM_SIZE = {}
GM_SIZE_BUSY = set()


def gm_sizes(rec, block=False):
    """Größe des Servers und der Welten. Wird im Hintergrund berechnet und kurz gemerkt (große Ordner brauchen Zeit)."""
    sid, now = rec["id"], time.time()
    c = GM_SIZE.get(sid)
    if c and now - c["t"] < 180 and not block:
        return c

    def calc():
        try:
            base = rec["dir"]
            ws = [{"name": w, "mb": round(gm_dir_size(os.path.join(base, w)) / 1048576)} for w in gm_worlds(rec)]
            tot = round(gm_dir_size(base) / 1048576)
            GM_SIZE[sid] = {"t": time.time(), "total_mb": tot, "worlds": ws, "worlds_mb": sum(w["mb"] for w in ws)}
        finally:
            GM_SIZE_BUSY.discard(sid)
    if block:
        GM_SIZE_BUSY.add(sid)
        calc()
        return GM_SIZE[sid]
    if sid not in GM_SIZE_BUSY:
        GM_SIZE_BUSY.add(sid)
        threading.Thread(target=calc, daemon=True).start()
    return c or {}


def gm_collect_files(rec, portable=False):
    """Dateien für ein ZIP. portable: der ganze Server (auch die .jar), damit er anderswo gleich läuft. Sonst nur die Minecraft-Welten (Sicherung)."""
    base = rec["dir"]
    files = []
    if not portable:
        for w in gm_worlds(rec):
            for dp, dns, fns in os.walk(os.path.join(base, w)):
                for fn in fns:
                    p = os.path.join(dp, fn)
                    if not os.path.islink(p) and not fn.endswith((".sp-tmp", ".part", ".sp-check")):
                        files.append(p)
        return files
    for dp, dns, fns in os.walk(base):
        rel = os.path.relpath(dp, base)
        if rel == ".":
            dns[:] = [x for x in dns if x not in GM_BACKUP_SKIP and x != ".sp-old"]
        for fn in fns:
            p = os.path.join(dp, fn)
            if os.path.islink(p) or (dp == base and fn.endswith(".jar") and not portable) or fn.endswith((".sp-tmp", ".part", ".sp-check")):
                continue
            files.append(p)
    return files


def gm_flush_begin(rec):
    """Speichern anhalten und alles auf die Platte schreiben lassen (nur wenn der Server läuft). Gibt zurück, ob danach save-on nötig ist."""
    if not gm_running(rec):
        return False
    try:
        size0 = os.path.getsize(gm_log_path(rec))
    except OSError:
        size0 = 0
    gm_send(rec, "save-off")
    gm_send(rec, "save-all flush")
    gm_wait_saved(rec, size0)
    return True


def gm_backup_prune(rec):
    """Alte Sicherungen löschen: mehr als „aufheben“ oder älter als „Tage“. Die neueste bleibt immer."""
    keep = max(1, int(rec.get("backup_keep") or 5))
    days = int(rec.get("backup_days") or 0)
    items = gm_backup_list(rec)                                      # neueste zuerst
    gone = 0
    for i, it in enumerate(items):
        if i == 0:
            continue
        if i >= keep or (days and time.time() - it["t"] > days * 86400):
            try:
                os.remove(os.path.join(gm_backup_dir(rec), it["file"]))
                gone += 1
            except OSError:
                pass
    return gone


def gm_backup_create(rec, label="", job=True, allow_empty=False):
    """Sichert die Minecraft-Welten als ZIP (Plugins und Einstellungen sichert das zentrale Server-Backup). Läuft der Server, wird das Speichern kurz angehalten, damit die Welt sauber ist."""
    sid = rec["id"]
    if not gm_worlds(rec):
        if job:
            GM_JOBS.pop(sid, None)                                    # sonst bliebe der Server für immer auf „Sicherung läuft“ und ließe sich nicht mehr stoppen
        if label == "auto":
            rec["last_backup"] = int(time.time())                    # noch keine Welt: nicht jede Runde neu versuchen
            gm_rec_save(sid, rec)
            return None
        if allow_empty:
            return None
        raise ApiError("Es gibt noch keine Welt zum Sichern. Starte den Server einmal, damit eine Welt entsteht.")
    if job:
        GM_JOBS[sid] = {"phase": "backup", "pct": 5}
    running = gm_running(rec)
    out = None
    try:
        if running:
            try:
                size0 = os.path.getsize(gm_log_path(rec))
            except OSError:
                size0 = 0
            gm_send(rec, "save-off")
            gm_send(rec, "save-all flush")
            gm_wait_saved(rec, size0)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        out = os.path.join(gm_backup_dir(rec), stamp + ("-" + re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-") if label else "") + ".zip")
        files = gm_collect_files(rec)
        total = sum(os.path.getsize(p) for p in files if os.path.exists(p)) or 1
        done = 0
        with zipfile.ZipFile(out + ".part", "w", zipfile.ZIP_DEFLATED, compresslevel=1, allowZip64=True) as z:
            z.writestr(".sp-backup.json", json.dumps({"id": sid, "name": rec["name"], "kind": rec.get("kind"), "version": rec.get("version"), "t": int(time.time()), "scope": "worlds", "worlds": gm_worlds(rec)}))
            for p in files:
                try:
                    z.write(p, os.path.relpath(p, rec["dir"]))
                    done += os.path.getsize(p)
                except OSError:
                    continue                                          # eine Datei, die gerade verschwindet, soll die Sicherung nicht abbrechen
                if sid in GM_JOBS:
                    GM_JOBS[sid]["pct"] = 5 + int(90 * done / total)
        os.replace(out + ".part", out)
        os.chmod(out, 0o600)
        gm_backup_prune(rec)
        rec["last_backup"] = int(time.time())
        gm_rec_save(sid, rec)
        audit("system", f"Spiele: Sicherung von „{rec['name']}“ erstellt ({os.path.basename(out)})")
        return out
    except (OSError, zipfile.BadZipFile) as e:
        if out:
            for x in (out + ".part", out):
                try:
                    os.remove(x)
                except OSError:
                    pass
        notify("game", f"❌ Sicherung von „{rec['name']}“ ist fehlgeschlagen: {str(e)[:100]}", key="gm-bk" + sid)
        raise ApiError("Die Sicherung ist fehlgeschlagen: " + str(e)[:120])
    finally:
        if running:
            try:
                gm_send(rec, "save-on")
            except ApiError:
                pass
        if job:
            GM_JOBS.pop(sid, None)


GM_ZIP_TOKENS = {}


class GmChunkOut:
    """Schreibt in Stücken (Transfer-Encoding: chunked), damit ein ZIP unbekannter Größe direkt zum Browser fließt."""

    def __init__(self, w):
        self.w, self.buf = w, bytearray()

    def write(self, b):
        self.buf += b
        if len(self.buf) >= 65536:
            self._flush()
        return len(b)

    def _flush(self):
        if self.buf:
            self.w.write(b"%x\r\n" % len(self.buf) + bytes(self.buf) + b"\r\n")
            self.buf.clear()

    def flush(self):
        pass

    def finish(self):
        self._flush()
        self.w.write(b"0\r\n\r\n")


def gm_zip_to(rec, out):
    """Packt den Server in das (nicht suchbare) Ziel. Läuft er, wird das Speichern kurz angehalten."""
    need_on = gm_flush_begin(rec)
    try:
        files = gm_collect_files(rec, portable=True)
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=1, allowZip64=True) as z:
            for p in files:
                try:
                    z.write(p, os.path.relpath(p, rec["dir"]))
                except OSError:
                    continue
    finally:
        if need_on:
            try:
                gm_send(rec, "save-on")
            except ApiError:
                pass


def api_games_zip_token(req):
    gm_need_enabled()
    rec = gm_rec(str(req.body.get("id") or ""))
    if not os.path.isdir(rec["dir"]):
        raise ApiError("Der Ordner des Servers existiert nicht mehr.")
    now = time.time()
    for k in [k for k, v in GM_ZIP_TOKENS.items() if v[1] < now]:
        GM_ZIP_TOKENS.pop(k, None)
    tok = secrets.token_urlsafe(18)
    GM_ZIP_TOKENS[tok] = (rec["id"], now + 120, req.user)
    return {"token": tok, "running": gm_running(rec)}


def gm_zip_http(h, u):
    """GET /api/games/zip?t=…: sendet den Server als ZIP-Datei."""
    _, sess = h._session()
    if not sess or not sess["admin"]:
        return h._json(401, {"error": "Bitte als Administrator anmelden."})
    tok = (parse_qs(u.query).get("t") or [""])[0]
    ent = GM_ZIP_TOKENS.pop(tok, None)
    if not ent or ent[1] < time.time() or not gm_cfg()["enabled"]:
        return h._json(403, {"error": "Der Download-Link ist abgelaufen. Starte den Download noch einmal."})
    rec = gm_cfg()["servers"].get(ent[0])
    if not rec or not os.path.isdir(rec["dir"]):
        return h._json(404, {"error": "Diesen Server gibt es nicht mehr."})
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", rec["name"]).strip("-") or "server"
    fn = f"{name}-{time.strftime('%Y%m%d')}.zip"
    h.send_response(200)
    h.send_header("Content-Type", "application/zip")
    h.send_header("Content-Disposition", f'attachment; filename="{fn}"')
    h.send_header("Transfer-Encoding", "chunked")
    h.send_header("Cache-Control", "no-store")
    h.send_header("X-Content-Type-Options", "nosniff")
    h.end_headers()
    h.close_connection = True
    out = GmChunkOut(h.wfile)
    audit(ent[2], f"Spiele: „{rec['name']}“ als ZIP heruntergeladen")
    try:
        gm_zip_to(rec, out)
        out.finish()
    except (BrokenPipeError, ConnectionResetError, OSError):
        pass


def gm_backup_restore(rec, fn):
    pw, _ = gm_user_info()
    if not GM_BACKUP_RE.match(fn):
        raise ApiError("Ungültige Sicherung.")
    path = os.path.join(gm_backup_dir(rec), fn)
    if not os.path.isfile(path):
        raise ApiError("Diese Sicherung gibt es nicht.")
    sid = rec["id"]
    GM_JOBS[sid] = {"phase": "restore", "pct": 5}
    try:
        if gm_running(rec):
            gm_stop(rec)
        gm_backup_create(rec, "vor-wiederherstellung", job=False, allow_empty=True)           # zur Sicherheit den jetzigen Stand sichern
        with zipfile.ZipFile(path) as z:
            worlds = {n.split("/")[0] for n in z.namelist() if n.endswith("/level.dat") and n.count("/") == 1}
            try:
                meta = json.loads(z.read(".sp-backup.json").decode("utf-8", "replace"))
                if meta.get("scope") == "worlds":
                    worlds |= {w for w in meta.get("worlds", []) if isinstance(w, str) and re.fullmatch(r"[A-Za-z0-9 _.\-]{1,80}", w)}
            except (KeyError, ValueError):
                pass
        for w in worlds:
            shutil.rmtree(os.path.join(rec["dir"], w), ignore_errors=True)
        tmp = rec["dir"] + ".restore-tmp"
        shutil.rmtree(tmp, ignore_errors=True)
        gm_unzip(path, tmp, GM_JOBS.get(sid))
        for dp, dns, fns in os.walk(tmp):
            rel = os.path.relpath(dp, tmp)
            target = os.path.join(rec["dir"], rel) if rel != "." else rec["dir"]
            if not gm_inside(rec["dir"], target):
                raise ApiError(f"„{rel[:60]}“ ist eine Verknüpfung nach außerhalb des Server-Ordners. Bitte entferne sie und stelle noch einmal wieder her.")
            os.makedirs(target, exist_ok=True)
            for f in fns:
                if f == ".sp-backup.json":
                    continue
                dst = os.path.join(target, f)
                if os.path.islink(dst):
                    os.remove(dst)
                shutil.move(os.path.join(dp, f), dst)
        shutil.rmtree(tmp, ignore_errors=True)
        if pw:
            gm_chown_tree(rec["dir"], pw.pw_uid, pw.pw_gid)
        audit("system", f"Spiele: „{rec['name']}“ aus {fn} wiederhergestellt")
    finally:
        GM_JOBS.pop(sid, None)


def api_games_backup(req):
    gm_need_enabled()
    b = req.body
    rec = gm_rec(str(b.get("id") or ""))
    op = b.get("op") or "list"
    if op in ("create", "restore") and rec["id"] in GM_JOBS:
        raise ApiError("Es läuft gerade schon etwas bei diesem Server.")
    if op == "create":
        if not gm_worlds(rec):
            raise ApiError("Es gibt noch keine Welt zum Sichern. Starte den Server einmal, damit eine Welt entsteht.")
        GM_JOBS[rec["id"]] = {"phase": "backup", "pct": 5}
        threading.Thread(target=lambda: _gm_try(lambda: gm_backup_create(rec, "", job=True)), daemon=True).start()
    elif op == "restore":
        fn = str(b.get("file") or "")
        if not GM_BACKUP_RE.match(fn) or not os.path.isfile(os.path.join(gm_backup_dir(rec), fn)):
            raise ApiError("Diese Sicherung gibt es nicht.")
        GM_JOBS[rec["id"]] = {"phase": "restore", "pct": 5}
        threading.Thread(target=lambda: _gm_try(lambda: gm_backup_restore(rec, fn)), daemon=True).start()
        audit(req.user, f"Spiele: „{rec['name']}“ wird aus {fn} wiederhergestellt")
    elif op == "delete":
        fn = str(b.get("file") or "")
        if not GM_BACKUP_RE.match(fn):
            raise ApiError("Ungültige Sicherung.")
        try:
            os.remove(os.path.join(gm_backup_dir(rec), fn))
        except OSError:
            raise ApiError("Diese Sicherung gibt es nicht.")
    elif op != "list":
        raise ApiError("Ungültige Aktion.")
    sz = gm_sizes(rec, block=True)
    return {"items": gm_backup_list(rec), "worlds": sz.get("worlds", []), "worlds_mb": sz.get("worlds_mb", 0), "total_mb": sz.get("total_mb", 0), "keep": int(rec.get("backup_keep") or 5), "days": int(rec.get("backup_days") or 0), "auto_hours": int(rec.get("backup_hours") or 0), "dir": gm_backup_dir(rec), "free_gb": round(shutil.disk_usage(gm_backup_dir(rec)).free / 1024 ** 3, 1)}


def _gm_try(fn):
    try:
        fn()
    except Exception as e:
        audit("system", "Spiele: " + (e.msg if isinstance(e, ApiError) else f"{type(e).__name__}: {e}")[:150])


