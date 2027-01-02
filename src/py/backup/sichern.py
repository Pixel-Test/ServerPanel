# Datei: py/backup/sichern.py
# Backup, Sichern: Dateien auf eine Backup-Platte kopieren (Schnappschüsse mit Hardlinks, Ausschlüsse,
# Metadaten).

# ================================================================ BACKUP
SNAP_RE = re.compile(r"\d{4}-\d\d-\d\d_\d{6}")
INFO_NAME = ".serverpanel.json"
BUILTIN_EXCLUDES = ["/proc", "/sys", "/dev", "/run", "lost+found"]
GOOD_FS = {"ext2", "ext3", "ext4", "xfs", "btrfs", "f2fs", "zfs"}

run_lock = threading.Lock()
job = {"kind": "", "running": False, "msg": "", "files": 0, "total": 0, "started": 0.0}
last = {"backup": {"ok": None, "msg": "Noch kein Backup gelaufen.", "time": ""},
        "restore": {"ok": None, "msg": "", "time": "", "errors": []}}


class DiskFull(Exception):
    pass


class Excluder:
    """Entscheidet, welche Ordner/Dateien beim Backup übersprungen werden."""

    def __init__(self, patterns):
        self.exact, self.globs, self.names = set(), [], []
        for p in patterns:
            p = (p or "").strip()
            if not p:
                continue
            if p.startswith("/"):
                p = "/" + p.strip("/")
                if p == "/":
                    continue
                if any(c in p for c in "*?["):
                    self.globs.append(p)
                else:
                    self.exact.add(p)
            else:
                self.names.append(p.rstrip("/"))

    def match(self, path, name):
        if path in self.exact:
            return True
        for n in self.names:
            if fnmatch.fnmatchcase(name, n):
                return True
        for g in self.globs:
            if fnmatch.fnmatchcase(path, g):
                return True
        return False


def copy_xattrs(src, dst):
    try:
        names = os.listxattr(src, follow_symlinks=False)
    except OSError:
        return
    for n in names:
        try:
            os.setxattr(dst, n, os.getxattr(src, n, follow_symlinks=False), follow_symlinks=False)
        except OSError:
            pass


def copy_meta(st, dst, src=None, link=False):
    """Besitzer, Rechte, Zeitstempel (und Zusatzattribute) übernehmen."""
    try:
        os.chown(dst, st.st_uid, st.st_gid, follow_symlinks=False)
    except OSError:
        pass
    if not link:
        try:
            os.chmod(dst, stat.S_IMODE(st.st_mode))
        except OSError:
            pass
        if src:
            copy_xattrs(src, dst)
    try:
        os.utime(dst, ns=(st.st_atime_ns, st.st_mtime_ns), follow_symlinks=False)
    except OSError:
        pass


COMP_SUFFIX = ".spz"
COMP_LEVELS = {"none": 0, "light": 1, "strong": 6}      # gzip-Stufe: 1 = kaum Prozessorlast, 6 = kleiner, aber langsamer
SKIP_COMP = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".mp3", ".mp4", ".m4a", ".mkv", ".avi", ".mov", ".webm", ".ogg", ".flac",
             ".zip", ".gz", ".tgz", ".bz2", ".xz", ".zst", ".7z", ".rar", ".deb", ".rpm", ".jar", ".apk", ".iso", ".pdf", ".docx", ".xlsx", ".pptx", ".odt"}


def gz_isize(path):
    """Originalgröße einer komprimierten Datei (steht in den letzten 4 Bytes, modulo 4 GiB)."""
    try:
        with open(path, "rb") as f:
            f.seek(-4, 2)
            return int.from_bytes(f.read(4), "little")
    except OSError:
        return -1


def real_path(root, sub):
    """Pfad im Snapshot; Dateien können dort mit Endung .spz (komprimiert) liegen."""
    p = os.path.join(root, sub) if sub else root
    if not os.path.lexists(p) and os.path.lexists(p + COMP_SUFFIX):
        return p + COMP_SUFFIX
    return p


def logical_name(dirpath, n):
    """Name, wie ihn die Originaldatei hatte (ohne .spz bei komprimierten Dateien)."""
    if n.endswith(COMP_SUFFIX):
        try:
            if stat.S_ISREG(os.lstat(os.path.join(dirpath, n)).st_mode):
                return n[:-len(COMP_SUFFIX)]
        except OSError:
            pass
    return n


def compress_file(src, dst, level):
    import gzip
    with open(src, "rb") as fi, open(dst, "wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, compresslevel=level, mtime=0) as fo:
            shutil.copyfileobj(fi, fo, 1 << 20)


def decompress_file(src, dst):
    import gzip
    with gzip.open(src, "rb") as fi, open(dst, "wb") as fo:
        shutil.copyfileobj(fi, fo, 1 << 20)


class Ctx:
    def __init__(self, ex=None, kind="backup", comp=0, skip=None):
        self.skip = skip or set()
        self.comp = comp
        self.ex = ex
        self.kind = kind
        self.files = self.dirs = self.links = self.linked = self.copied = 0
        self.bytes_total = self.bytes_new = self.excluded = self.skipped = self.bytes_stored = 0
        self.errors = []

    def err(self, path, e):
        msg = f"{path}: {getattr(e, 'strerror', None) or e}"
        if len(self.errors) < 50:
            self.errors.append(msg)
        if len(self.errors) == 1:
            blog("Warnung: " + msg)

    def tick(self):
        job["files"] = self.files


def ensure_ancestors(src_abs, dst_root):
    """Übergeordnete Ordner (z.B. /home) mit ihren echten Rechten anlegen, falls noch nicht da."""
    parts = [p for p in os.path.dirname(src_abs).split("/") if p]
    cur_real, cur_dst = "/", dst_root
    for p in parts:
        cur_real = os.path.join(cur_real, p)
        cur_dst = os.path.join(cur_dst, p)
        if not os.path.lexists(cur_dst):
            os.mkdir(cur_dst, 0o700)
            try:
                copy_meta(os.stat(cur_real), cur_dst)
            except OSError:
                pass


def snap_node(src, dst, prev, ctx, root_dev):
    name = os.path.basename(src)
    if ctx.ex.match(src, name):
        ctx.excluded += 1
        return
    try:
        st = os.lstat(src)
    except OSError as e:
        ctx.err(src, e)
        return
    m = st.st_mode
    try:
        if stat.S_ISDIR(m):
            if st.st_dev != root_dev:                        # anderes Laufwerk -> nicht mitsichern
                ctx.excluded += 1
                return
            os.makedirs(dst, exist_ok=True)
            ctx.dirs += 1
            try:
                with os.scandir(src) as it:
                    names = sorted(e.name for e in it)
            except OSError as e:
                ctx.err(src, e)
                names = []
            for n in names:
                snap_node(os.path.join(src, n), os.path.join(dst, n), os.path.join(prev, n) if prev else None, ctx, root_dev)
            copy_meta(st, dst, src)
        elif stat.S_ISLNK(m):
            os.symlink(os.readlink(src), dst)
            copy_meta(st, dst, link=True)
            ctx.links += 1
            ctx.files += 1
        elif stat.S_ISREG(m):
            ctx.files += 1
            ctx.bytes_total += st.st_size
            if ctx.files % 200 == 0:
                ctx.tick()
            forced = name.endswith(COMP_SUFFIX)                     # Namen mit .spz werden immer komprimiert gespeichert (eindeutig)
            use_comp = forced or (ctx.comp > 0 and st.st_size > 256 and os.path.splitext(name)[1].lower() not in SKIP_COMP)
            if prev:
                pp = prev + COMP_SUFFIX if use_comp else prev
                try:
                    pst = os.lstat(pp)
                except OSError:
                    pst = None
                if pst and stat.S_ISREG(pst.st_mode):
                    same_size = (gz_isize(pp) == st.st_size % (1 << 32)) if use_comp else (pst.st_size == st.st_size)
                    if (same_size and pst.st_mtime_ns == st.st_mtime_ns and pst.st_mode == st.st_mode
                            and pst.st_uid == st.st_uid and pst.st_gid == st.st_gid):
                        try:
                            os.link(pp, dst + (COMP_SUFFIX if use_comp else ""))      # unverändert: kostet keinen Platz
                            ctx.linked += 1
                            return
                        except OSError:
                            pass
            out = dst + COMP_SUFFIX if use_comp else dst
            try:
                if use_comp:
                    compress_file(src, out, 1 if ctx.comp <= 0 else ctx.comp)
                else:
                    shutil.copyfile(src, out)
                copy_meta(st, out, src)
            except BaseException:
                try:
                    os.unlink(out)
                except OSError:
                    pass
                raise
            if use_comp:
                ctx.bytes_stored += os.lstat(out).st_size
            else:
                ctx.bytes_stored += st.st_size
            ctx.copied += 1
            ctx.bytes_new += st.st_size
        else:
            ctx.skipped += 1                                 # Sockets, Geräte, Pipes
    except OSError as e:
        if e.errno == errno.ENOSPC:
            raise DiskFull()
        ctx.err(src, e)


def snapshots_dir(target):
    return os.path.join(target, "snapshots")


def list_snapshot_names(target):
    d = snapshots_dir(target)
    if not target or not os.path.isdir(d):
        return []
    return sorted((n for n in os.listdir(d) if SNAP_RE.fullmatch(n) and os.path.isdir(os.path.join(d, n))), reverse=True)


FULL_EXCLUDES = ["/tmp", "/var/tmp", "/swapfile", "/swap.img", "/var/cache/apt/archives", "/var/lib/apt/lists"]
SYSTEM_FS = {"ext2", "ext3", "ext4", "xfs", "btrfs", "f2fs", "vfat"} | set(filter(None, os.environ.get("SERVERPANEL_EXTRA_FS", "").split(",")))


def system_sources(target):
    """Ganzes System: '/' plus alle echten, eigenen Partitionen des Systems (z.B. /boot, /home, /var),
    aber nicht die Backup-Platte und keine Wechsel-/Datenplatten unter /mnt und /media."""
    srcs = ["/"]
    try:
        tdev = os.stat(target).st_dev
    except OSError:
        tdev = None
    for line in _read("/proc/mounts").splitlines():
        p = line.split()
        if len(p) < 3 or p[2] not in SYSTEM_FS:
            continue
        mp = p[1].replace("\\040", " ")
        if mp == "/" or mp.startswith(("/mnt", "/media", "/run", "/snap", "/proc", "/sys", "/dev")):
            continue
        try:
            if os.stat(mp).st_dev == tdev:
                continue
        except OSError:
            continue
        srcs.append(mp)
    return srcs


def gm_backup_auto_excludes():
    """Backup-Ordner von Minecraft-Servern (eigene Sicherungen der Plugins und des ServerPanels) gehören nicht ins Server-Backup: das wären Sicherungen von Sicherungen."""
    out = []
    try:
        c = gm_cfg()
    except Exception:
        return out
    if not c.get("enabled"):
        return out
    root = os.path.realpath(c.get("root") or GM_ROOT_DEFAULT)
    out.append(os.path.join(root, "_backups"))
    for r in (c.get("servers") or {}).values():
        d = r.get("dir")
        if not d or not os.path.isdir(d):
            continue
        d = os.path.realpath(d)
        bases = [d]
        try:
            bases += [os.path.join(d, "plugins", x) for x in os.listdir(os.path.join(d, "plugins")) if os.path.isdir(os.path.join(d, "plugins", x))]
        except OSError:
            pass
        for b in bases:
            try:
                for n in os.listdir(b):
                    if n.lower() in ("backups", "backup") and os.path.isdir(os.path.join(b, n)):
                        out.append(os.path.join(b, n))
            except OSError:
                pass
    return out


def build_snapshot(sources, excludes, target, name=None, prev_name=None, nested=False, compression="none"):
    """Legt einen neuen Snapshot an. Gibt (name, ctx) zurück."""
    snaps = snapshots_dir(target)
    os.makedirs(snaps, exist_ok=True)
    os.chmod(snaps, 0o700)
    for n in os.listdir(snaps):                              # Reste abgebrochener Läufe wegräumen
        if n.endswith(".partial"):
            shutil.rmtree(os.path.join(snaps, n), ignore_errors=True)
    name = name or datetime.now().strftime("%Y-%m-%d_%H%M%S")
    partial, final = os.path.join(snaps, name + ".partial"), os.path.join(snaps, name)
    if os.path.exists(final):
        raise RuntimeError("Ein Backup mit diesem Zeitstempel gibt es schon. Bitte kurz warten.")
    prev_dir = os.path.join(snaps, prev_name) if prev_name else None
    tgt_real = os.path.realpath(target)
    ctx = Ctx(Excluder(BUILTIN_EXCLUDES + (FULL_EXCLUDES + [DATA] if nested else []) + list(excludes) + gm_backup_auto_excludes() + [target, tgt_real]), comp=COMP_LEVELS.get(compression, 0))
    srcs = sorted({os.path.normpath(s) for s in sources})
    if not nested:                                           # Unterordner ausgewählter Ordner nicht doppelt sichern
        srcs = [s for s in srcs if not any(s != o and (s.startswith(o.rstrip("/") + "/")) for o in srcs)]
    os.mkdir(partial, 0o700)
    try:
        for s in srcs:
            try:
                st = os.lstat(s)
            except OSError as e:
                ctx.err(s, e)
                continue
            rel = s.lstrip("/")
            ensure_ancestors(s, partial)
            snap_node(s, os.path.join(partial, rel), os.path.join(prev_dir, rel) if prev_dir else None, ctx, st.st_dev)
        info = {"version": 1, "created": int(time.time()), "sources": srcs, "full": bool(nested), "excludes": list(excludes),
                "compression": compression, "stored": ctx.bytes_stored, "files": ctx.files, "bytes": ctx.bytes_total, "new_bytes": ctx.bytes_new, "linked": ctx.linked,
                "errors": len(ctx.errors)}
        with open(os.path.join(partial, INFO_NAME), "w") as f:
            json.dump(info, f)
        os.rename(partial, final)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    return name, ctx


def check_target(target, allow_system=False):
    """Prüft, ob die Backup-Festplatte taugt. -> {ok, problems:[...], fs, free, total}"""
    res = {"ok": False, "problems": [], "fs": "", "free": 0, "total": 0}
    if not target or not os.path.isabs(target):
        res["problems"].append("Es ist noch keine Festplatte ausgewählt.")
        return res
    if not os.path.isdir(target):
        res["problems"].append(f"Der Ordner {target} gibt es nicht. Ist die Festplatte angeschlossen und eingehängt?")
        return res
    if not os.access(target, os.W_OK):
        res["problems"].append("In diesen Ordner darf nicht geschrieben werden.")
        return res
    if os.path.realpath(target) == NAS_MP or os.path.realpath(target).startswith(NAS_MP + "/"):
        res["problems"].append("Das ist der Speicher des NAS. Backups gehören auf eine eigene Backup-Platte, nicht auf das NAS.")
        return res
    try:
        if not allow_system and os.stat(target).st_dev == os.stat("/").st_dev:
            res["problems"].append("Dieser Ordner liegt auf der Systemfestplatte. Wahrscheinlich ist die Backup-Festplatte "
                                   "nicht eingehängt. Ein Backup auf derselben Platte schützt nicht vor einem Plattenausfall.")
        s = os.statvfs(target)
        res["free"], res["total"] = s.f_bavail * s.f_frsize, s.f_blocks * s.f_frsize
        if res["free"] < 100 * 1024 * 1024:
            res["problems"].append("Auf der Festplatte ist weniger als 100 MB frei.")
    except OSError as e:
        res["problems"].append(f"Festplatte nicht lesbar: {e.strerror}")
        return res
    real, best = os.path.realpath(target), ""
    for line in _read("/proc/mounts").splitlines():            # Dateisystem-Art anzeigen (längster passender Mountpoint)
        p = line.split()
        if len(p) < 3:
            continue
        mp = p[1].replace("\\040", " ")
        if (real == mp or real.startswith(mp.rstrip("/") + "/")) and len(mp) >= len(best):
            best, res["fs"] = mp, p[2]
    # Praxistest: Hardlinks und Rechte
    td = tempfile.mkdtemp(prefix=".sp-test-", dir=target)
    try:
        a, b = os.path.join(td, "a"), os.path.join(td, "b")
        with open(a, "w") as f:
            f.write("x")
        os.chmod(a, 0o640)
        try:
            os.link(a, b)
            if os.stat(a).st_nlink != 2:
                raise OSError()
        except OSError:
            res["problems"].append(f"Dieses Laufwerk ({res['fs'] or 'unbekanntes Format'}) unterstützt keine Hardlinks. "
                                   "Bitte ein Linux-Format wie ext4 verwenden (NTFS, exFAT und FAT gehen nicht).")
        if stat.S_IMODE(os.stat(a).st_mode) != 0o640:
            res["problems"].append("Dieses Laufwerk speichert keine Linux-Dateirechte. Bitte ext4 verwenden.")
    except OSError as e:
        res["problems"].append(f"Schreibtest fehlgeschlagen: {e.strerror}")
    finally:
        shutil.rmtree(td, ignore_errors=True)
    res["ok"] = not res["problems"]
    return res


def do_backup(trigger, locked=False):
    """locked=True: der Aufrufer hat run_lock schon gesichert (wird hier freigegeben)."""
    if not locked and not run_lock.acquire(blocking=False):
        return False
    job.update(kind="backup", running=True, msg="Backup läuft …", files=0, total=0, started=time.time())
    t0 = time.time()
    try:
        os.setpriority(os.PRIO_PROCESS, 0, 10)   # Backup soll den Server nicht ausbremsen
    except (OSError, AttributeError):
        pass
    try:
        with cfg_lock:
            cfg = json.loads(json.dumps(CFG))
        blog(f"=== Backup gestartet ({trigger}) ===")
        target = cfg["target"]
        chk = check_target(target, cfg["allow_system_disk"])
        if not chk["ok"]:
            raise RuntimeError(chk["problems"][0])
        full = bool(cfg.get("full_system"))
        wanted = system_sources(target) if full else cfg["sources"]
        if full:
            blog("Ganzes System: " + ", ".join(wanted))
        sources = [s for s in wanted if os.path.lexists(s)]
        for s in wanted:
            if s not in sources:
                blog(f"Warnung: {s} gibt es nicht - übersprungen.")
        if not sources:
            raise RuntimeError("Es ist nichts zum Sichern ausgewählt.")
        prev = (list_snapshot_names(target) or [None])[0]
        try:
            name, ctx = build_snapshot(sources, cfg["excludes"], target, prev_name=prev, nested=full, compression=cfg.get("compression", "none"))
        except DiskFull:
            raise RuntimeError("Die Backup-Festplatte ist voll. Bitte weniger Backups aufheben oder eine größere Platte nehmen.")
        for old in list_snapshot_names(target)[max(1, int(cfg["keep"])):]:
            shutil.rmtree(os.path.join(snapshots_dir(target), old), ignore_errors=True)
            blog(f"Altes Backup gelöscht: {old}")
        dur = time.time() - t0
        blog(f"  {ctx.files} Dateien, {ctx.copied} neu kopiert ({ctx.bytes_new / 1e6:.1f} MB), "
             f"{ctx.linked} unverändert verlinkt, {dur:.0f} s")
        warn = f" – {len(ctx.errors)} Datei(en) nicht lesbar" if ctx.errors else ""
        msg = f"Backup {name} fertig{warn}"
        blog(msg)
        last["backup"] = {"ok": True, "msg": msg, "time": f"{datetime.now():%d.%m.%Y %H:%M}", "warnings": ([f"{s}: Ordner gibt es nicht (übersprungen)" for s in wanted if s not in sources and not full] + ctx.errors)[:10]}
        notify("backup_ok", f"✅ {msg}. {ctx.files} Dateien, {ctx.copied} neu.")
    except Exception as e:
        blog(f"FEHLER: {e}")
        last["backup"] = {"ok": False, "msg": str(e), "time": f"{datetime.now():%d.%m.%Y %H:%M}"}
        notify("backup_fail", f"❌ Backup fehlgeschlagen: {e}")
    finally:
        job["running"] = False
        run_lock.release()
    snap_cache_clear()
    hdd_touch(disk_of_path(CFG.get("target") or "/") or "")    # die Backup-Platte war gerade aktiv: Schlaf-Schätzung beginnt neu
    health_kick.set()                                          # die Backup-Platte ist jetzt wach: gute Gelegenheit für die Gesundheitsprüfung
    try:
        if CFG.get("sleep_after_backup") and CFG.get("target"):
            dev = disk_of_path(CFG["target"])
            if dev and is_rotational(dev):
                time.sleep(5)
                if hdparm("-y", "/dev/" + dev)[0] == 0:
                    blog(f"Backup-Festplatte {dev} wurde in den Ruhemodus geschickt.")
    except Exception:
        pass
    return True


def scheduler():
    while True:
        time.sleep(30)
        try:
            with cfg_lock:
                on, at, lastd = CFG["schedule_enabled"], CFG["schedule_time"], CFG["last_auto_date"]
            now = datetime.now()
            today = now.strftime("%Y-%m-%d")
            if on and CFG["target"] and lastd != today and now.strftime("%H:%M") >= at:
                with cfg_lock:
                    CFG["last_auto_date"] = today
                    save_config()
                do_backup("automatisch")
        except Exception as e:
            blog(f"Zeitplan-Fehler: {e}")


