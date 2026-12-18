# Datei: py/backup/wiederherstellen.py
# Backup, Wiederherstellen: Dateien oder Ordner aus einem Schnappschuss zurückholen.

# ---------------------------------------------------------------- Wiederherstellen
def count_tree(path):
    files = size = 0
    stack = [path]
    while stack:
        p = stack.pop()
        try:
            st = os.lstat(p)
        except OSError:
            continue
        if stat.S_ISDIR(st.st_mode):
            try:
                with os.scandir(p) as it:
                    stack.extend(e.path for e in it)
            except OSError:
                pass
        else:
            files += 1
            if stat.S_ISREG(st.st_mode):
                size += gz_isize(p) if p.endswith(COMP_SUFFIX) else st.st_size
    return files, size


def restore_node(src, dst, ctx):
    if ctx.skip and dst in ctx.skip:                          # z.B. fstab beim Komplett-Restore: gehört zur neuen Platte
        ctx.skipped += 1
        ctx.files += 1
        return
    try:
        st = os.lstat(src)
    except OSError as e:
        ctx.err(src, e)
        return
    m = st.st_mode
    try:
        if stat.S_ISDIR(m):
            if os.path.lexists(dst) and (os.path.islink(dst) or not os.path.isdir(dst)):
                os.unlink(dst)
            os.makedirs(dst, exist_ok=True)
            ctx.dirs += 1
            try:
                with os.scandir(src) as it:
                    names = sorted(e.name for e in it)
            except OSError as e:
                ctx.err(src, e)
                names = []
            for n in names:
                restore_node(os.path.join(src, n), os.path.join(dst, logical_name(src, n)), ctx)
            copy_meta(st, dst, src)
        elif stat.S_ISLNK(m):
            target = os.readlink(src)
            if os.path.lexists(dst):
                if os.path.islink(dst) and os.readlink(dst) == target:
                    ctx.skipped += 1
                    ctx.files += 1
                    return
                if os.path.isdir(dst) and not os.path.islink(dst):
                    ctx.err(dst, "Ein Ordner steht im Weg")
                    return
                os.unlink(dst)
            os.symlink(target, dst)
            copy_meta(st, dst, link=True)
            ctx.files += 1
            ctx.copied += 1
        elif stat.S_ISREG(m):
            ctx.files += 1
            comp = src.endswith(COMP_SUFFIX)
            osize = gz_isize(src) if comp else st.st_size
            if ctx.files % 100 == 0:
                job["files"] = ctx.files
            try:
                dst_st = os.lstat(dst)
            except OSError:
                dst_st = None
            if dst_st is not None:
                if stat.S_ISDIR(dst_st.st_mode):
                    ctx.err(dst, "Ein Ordner steht im Weg")
                    return
                if (stat.S_ISREG(dst_st.st_mode) and dst_st.st_size % (1 << 32) == osize % (1 << 32) and dst_st.st_mtime_ns == st.st_mtime_ns
                        and dst_st.st_mode == st.st_mode and dst_st.st_uid == st.st_uid and dst_st.st_gid == st.st_gid):
                    ctx.skipped += 1                          # ist schon genau so da
                    return
            tmp = f"{dst}.sp-tmp-{secrets.token_hex(3)}"
            try:
                if comp:
                    decompress_file(src, tmp)
                else:
                    shutil.copyfile(src, tmp)
                copy_meta(st, tmp, src)
                os.replace(tmp, dst)
            except BaseException:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise
            ctx.copied += 1
            ctx.bytes_new += osize
        else:
            ctx.skipped += 1
    except OSError as e:
        if e.errno == errno.ENOSPC:
            raise DiskFull()
        ctx.err(dst, e)


def restore_tree(snap_root, sub, target_root, skip=None):
    """Stellt `sub` (relativer Pfad im Snapshot, "" = alles) unter `target_root` wieder her."""
    ctx = Ctx(kind="restore", skip=skip)
    src = real_path(snap_root, sub)
    if not os.path.lexists(src):
        raise RuntimeError("Dieser Pfad ist in dem Backup nicht vorhanden.")
    if sub:                                                   # fehlende Elternordner mit Original-Rechten anlegen
        parts = sub.split("/")[:-1]
        cs, cd = snap_root, target_root
        for p in parts:
            cs, cd = os.path.join(cs, p), os.path.join(cd, p)
            if not os.path.lexists(cd):
                os.mkdir(cd, 0o755)
                copy_meta(os.lstat(cs), cd)
        restore_node(src, os.path.join(target_root, sub), ctx)
    else:
        for n in sorted(os.listdir(snap_root)):
            if n != INFO_NAME:
                restore_node(os.path.join(snap_root, n), os.path.join(target_root, logical_name(snap_root, n)), ctx)
    return ctx


def _clean_sub(sub):
    sub = (sub or "").strip().strip("/")
    comps = [c for c in sub.split("/") if c]
    if any(c in ("..", ".") for c in comps) or "\0" in sub or sub == INFO_NAME:
        raise ApiError("Ungültiger Pfad.")
    return "/".join(comps)


def _snap_root(name):
    with cfg_lock:
        target = CFG["target"]
    if not SNAP_RE.fullmatch(name or ""):
        raise ApiError("Ungültiges Backup.")
    root = os.path.join(snapshots_dir(target), name)
    if not target or not os.path.isdir(root):
        raise ApiError("Dieses Backup gibt es nicht (Festplatte angeschlossen?).", 404)
    return root, target


def _do_restore(user, name, root, sub, mode, dest):
    t0 = time.time()
    job.update(kind="restore", running=True, msg="Wiederherstellung läuft …", files=0, total=0, started=t0)
    try:
        total_files, total_bytes = count_tree(real_path(root, sub))
        job["total"] = total_files
        blog(f"=== Wiederherstellen: {name} /{sub} -> {dest} ===")
        ctx = restore_tree(root, sub, "/" if mode == "original" else dest)
        msg = (f"{ctx.copied} Datei(en) wiederhergestellt, {ctx.skipped} waren schon in Ordnung"
               + (f", {len(ctx.errors)} Fehler" if ctx.errors else "") + f" ({time.time() - t0:.0f} s)")
        blog(msg)
        audit(user, f"Backup {name} wiederhergestellt ({'/' + sub if sub else 'alles'} -> {dest}): {msg}")
        last["restore"] = {"ok": not ctx.errors, "msg": msg, "time": f"{datetime.now():%d.%m.%Y %H:%M}",
                           "errors": ctx.errors[:10], "dest": dest}
    except DiskFull:
        last["restore"] = {"ok": False, "msg": "Der Zielplatz ist voll.", "time": f"{datetime.now():%d.%m.%Y %H:%M}", "errors": []}
    except Exception as e:
        blog(f"FEHLER beim Wiederherstellen: {e}")
        last["restore"] = {"ok": False, "msg": str(e), "time": f"{datetime.now():%d.%m.%Y %H:%M}", "errors": []}
    finally:
        job["running"] = False
        run_lock.release()
        notify_restore()


def api_backup_restore(req):
    b = req.body
    root, target = _snap_root(b.get("snapshot", ""))
    sub = _clean_sub(b.get("path", ""))
    mode = b.get("mode")
    if mode not in ("folder", "original"):
        raise ApiError("Bitte wähle, wohin wiederhergestellt werden soll.")
    if not os.path.lexists(real_path(root, sub)):
        raise ApiError("Dieser Pfad ist in dem Backup nicht vorhanden.", 404)
    dest = ""
    if mode == "original":
        if not b.get("confirm"):
            raise ApiError("Bitte bestätige, dass vorhandene Dateien überschrieben werden dürfen.")
        dest = "/"
    else:
        dest = _norm_abs(b.get("dest") or f"/restore/{b['snapshot']}")
        real = os.path.realpath(dest)
        tr = os.path.realpath(target)
        if real == tr or real.startswith(tr + "/"):
            raise ApiError("Bitte nicht in den Backup-Ordner selbst wiederherstellen.")
        if any(dest == x or dest.startswith(x + "/") for x in NO_TOUCH):
            raise ApiError("Hier kann nicht wiederhergestellt werden.")
        try:
            os.makedirs(dest, exist_ok=True)
            _, size = count_tree(real_path(root, sub))
            fs = os.statvfs(dest)
            if size > fs.f_bavail * fs.f_frsize - 50 * 1024 * 1024:
                raise ApiError("Im Zielordner ist nicht genug Platz frei.")
        except OSError as e:
            raise ApiError(f"Zielordner nicht nutzbar: {e.strerror}")
    if not run_lock.acquire(blocking=False):
        raise ApiError("Es läuft gerade ein Backup oder eine Wiederherstellung. Bitte warten.")
    job.update(kind="restore", running=True, msg="Wiederherstellung läuft …", files=0, total=0, started=time.time())
    threading.Thread(target=_do_restore, args=(req.user, b["snapshot"], root, sub, mode, dest), daemon=True).start()
    return {"ok": True, "dest": dest}


def api_backup_browse(req):
    root, _ = _snap_root(req.q1("snapshot"))
    sub = _clean_sub(req.q1("path"))
    p = os.path.join(root, sub) if sub else root
    if not os.path.isdir(p):
        raise ApiError("Kein Ordner.", 404)
    out = []
    try:
        with os.scandir(p) as it:
            for e in it:
                if e.name == INFO_NAME and not sub:
                    continue
                try:
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                isdir, comp = stat.S_ISDIR(st.st_mode), e.name.endswith(COMP_SUFFIX) and stat.S_ISREG(st.st_mode)
                out.append({"name": e.name[:-len(COMP_SUFFIX)] if comp else e.name, "dir": isdir, "link": stat.S_ISLNK(st.st_mode),
                            "size": (gz_isize(e.path) if comp else st.st_size) if stat.S_ISREG(st.st_mode) else 0, "mtime": int(st.st_mtime)})
                if len(out) >= 3000:
                    break
    except OSError as e:
        raise ApiError(e.strerror)
    out.sort(key=lambda x: (not x["dir"], x["name"].lower()))
    return {"path": sub, "entries": out}


def api_backup_delete(req):
    root, _ = _snap_root(req.body.get("snapshot", ""))
    if job["running"]:
        raise ApiError("Es läuft gerade etwas. Bitte warten.")
    shutil.rmtree(root, ignore_errors=True)
    snap_cache_clear()
    audit(req.user, f"Backup {os.path.basename(root)} gelöscht")
    return {"ok": True}


