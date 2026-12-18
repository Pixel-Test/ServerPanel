# Datei: py/notfall.py
# Notfall: ganzen Server aus einem Backup wiederherstellen (Platten suchen, Backups lesen, Zielplatte
# vorbereiten).

# ---------------------------------------------------------------- Notfall: ganzen Server wiederherstellen
RESTORE_ROOT = os.environ.get("SERVERPANEL_RESTORE_ROOT", "/")        # nur für Tests ein anderer Ordner
SYSTEM_SKIP = ["/etc/fstab", "/etc/crypttab", "/etc/mtab", "/etc/initramfs-tools/conf.d/resume", "/boot/grub/grub.cfg"]
SCAN_FS = {"ext2", "ext3", "ext4", "xfs", "btrfs"}


def _snap_read(root, rel):
    """Textdatei aus einem Snapshot lesen (auch komprimiert, Verknüpfungen bleiben innerhalb des Snapshots)."""
    import gzip
    for _ in range(4):
        p = real_path(root, rel)
        if os.path.islink(p):
            t = os.readlink(p)
            rel = os.path.normpath(os.path.join(os.path.dirname(rel), t)).lstrip("/") if not t.startswith("/") else t.lstrip("/")
            continue
        try:
            if p.endswith(COMP_SUFFIX):
                with gzip.open(p, "rt", errors="replace") as f:
                    return f.read()
            with open(p, errors="replace") as f:
                return f.read()
        except OSError:
            return ""
    return ""


def _os_release(root, snapshot=False):
    d = {}
    for name in ("etc/os-release", "usr/lib/os-release"):
        txt = _snap_read(root, name) if snapshot else _read(os.path.join(root, name))
        if txt:
            for line in txt.splitlines():
                if "=" in line:
                    k, v = line.strip().split("=", 1)
                    d[k] = v.strip('"')
            break
    return d


def scan_backup_disks():
    """Sucht alle angeschlossenen Festplatten nach ServerPanel-Backups (auch nicht eingebundene)."""
    found, seen = [], set()
    tmp_idx = 0
    for d in _lsblk():
        for c in _walk(d):
            if c.get("type") not in ("part", "disk", "loop") or not c.get("path") or c["path"] in seen:
                continue
            seen.add(c["path"])
            fst = c.get("fstype")
            if not fst:
                rc, t, _ = run(["blkid", "-p", "-s", "TYPE", "-o", "value", c["path"]], timeout=15)
                fst = t.strip() if rc == 0 else ""
            if fst and not c.get("label"):
                c["label"] = run(["blkid", "-p", "-s", "LABEL", "-o", "value", c["path"]], timeout=15)[1].strip()
            if fst not in SCAN_FS or c.get("mountpoint") in ("/", "/boot", "/boot/efi", "/usr", "/var", "/home"):
                continue
            mp, tmp = c.get("mountpoint"), None
            if not mp:
                tmp = f"/mnt/.serverpanel-scan-{os.getpid()}-{tmp_idx}"
                tmp_idx += 1
                os.makedirs(tmp, exist_ok=True)
                if run(["mount", "-o", "ro", c["path"], tmp], timeout=60)[0] != 0:
                    os.rmdir(tmp)
                    continue
                mp = tmp
            try:
                snaps = snapshot_infos(mp)
            finally:
                if tmp:
                    run(["umount", tmp], timeout=60)
                    try:
                        os.rmdir(tmp)
                    except OSError:
                        pass
            if snaps:
                found.append({"path": c["path"], "name": c.get("name"), "label": c.get("label") or "", "size": int(c.get("size") or 0),
                              "mount": c.get("mountpoint") or "", "fs": fst, "snapshots": snaps[:30]})
    return found


def api_restore_scan(req):
    if job["running"]:
        raise ApiError("Es läuft gerade ein Backup oder eine Wiederherstellung. Bitte warten.")
    return {"disks": scan_backup_disks()}


def _post_steps():
    """Nach dem Zurückspielen: Startdateien für dieses Gerät neu erzeugen."""
    res = []

    def step(name, cmd, timeout=900):
        rc, out, err = run(cmd, timeout=timeout)
        msg = ((err or out).strip().splitlines() or [""])[-1][:160]
        res.append({"step": name, "ok": rc == 0, "msg": msg})
        blog(f"{'OK' if rc == 0 else 'WARNUNG'}: {name} {msg}")
        return rc == 0
    step("Systemdienste neu einlesen", ["systemctl", "daemon-reload"], 60)
    if shutil.which("update-initramfs"):
        step("Startabbild (initramfs) erneuern", ["update-initramfs", "-u", "-k", "all"])
    else:
        res.append({"step": "Startabbild (initramfs) erneuern", "ok": False, "msg": "update-initramfs nicht gefunden"})
    if shutil.which("update-grub"):
        step("Startmenü (GRUB) neu erzeugen", ["update-grub"])
    elif shutil.which("grub-mkconfig"):
        step("Startmenü (GRUB) neu erzeugen", ["grub-mkconfig", "-o", "/boot/grub/grub.cfg"])
    else:
        res.append({"step": "Startmenü (GRUB) neu erzeugen", "ok": False, "msg": "update-grub nicht gefunden"})
    if shutil.which("grub-install"):
        if os.path.isdir("/sys/firmware/efi"):
            step("Bootloader (GRUB, UEFI) installieren", ["grub-install"])
        else:
            rc, src, _ = run(["findmnt", "-no", "SOURCE", "/"], timeout=15)
            rc2, tree, _ = run(["lsblk", "-s", "-n", "-r", "-o", "NAME,TYPE", src.strip()], timeout=15) if rc == 0 else (1, "", "")
            disk = next((l.split()[0] for l in tree.splitlines() if len(l.split()) == 2 and l.split()[1] == "disk"), "")
            if disk:
                step("Bootloader (GRUB) installieren", ["grub-install", "/dev/" + disk])
            else:
                res.append({"step": "Bootloader (GRUB) installieren", "ok": False, "msg": "Startplatte nicht erkannt"})
    return res


def _do_restore_system(user, name, root, dest_root):
    t0 = time.time()
    job.update(kind="restore", running=True, msg="Server wird wiederhergestellt …", files=0, total=0, started=t0)
    try:
        total_files, _ = count_tree(root)
        job["total"] = total_files
        blog(f"=== Ganzen Server wiederherstellen: {name} -> {dest_root} ===")
        skip = {os.path.join(dest_root, p.lstrip("/")) if dest_root != "/" else p for p in SYSTEM_SKIP}
        ctx = restore_tree(root, "", dest_root, skip=skip)
        msg = (f"{ctx.copied} Datei(en) wiederhergestellt, {ctx.skipped} waren schon in Ordnung"
               + (f", {len(ctx.errors)} Fehler" if ctx.errors else "") + f" ({time.time() - t0:.0f} s)")
        blog(msg)
        post = _post_steps()
        audit(user, f"Ganzer Server aus Backup {name} wiederhergestellt: {msg}")
        last["restore"] = {"ok": not ctx.errors, "msg": msg, "time": f"{datetime.now():%d.%m.%Y %H:%M}", "errors": ctx.errors[:10],
                           "dest": dest_root, "system": True, "post": post, "needs_reboot": True}
    except DiskFull:
        last["restore"] = {"ok": False, "msg": "Auf dem Server ist nicht genug Platz frei.", "time": f"{datetime.now():%d.%m.%Y %H:%M}", "errors": []}
    except Exception as e:
        blog(f"FEHLER beim Wiederherstellen: {e}")
        last["restore"] = {"ok": False, "msg": str(e), "time": f"{datetime.now():%d.%m.%Y %H:%M}", "errors": []}
    finally:
        job["running"] = False
        run_lock.release()
        notify_restore()


def api_restore_system(req):
    b = req.body
    if not b.get("confirm"):
        raise ApiError("Bitte bestätige, dass das System überschrieben werden darf.")
    path, mp = str(b.get("path") or ""), str(b.get("mount") or "")
    name = b.get("snapshot", "")
    if not SNAP_RE.fullmatch(name or ""):
        raise ApiError("Ungültiges Backup.")
    if not run_lock.acquire(blocking=False):
        raise ApiError("Es läuft gerade ein Backup oder eine Wiederherstellung. Bitte warten.")
    started = False
    try:
        if not mp:                                                 # Platte ist noch nicht eingebunden -> jetzt einbinden
            known = {c["path"]: c for d in _lsblk() for c in _walk(d) if c.get("path")}
            if path not in known or known[path].get("mountpoint") in ("/", "/boot", "/boot/efi"):
                raise ApiError("Diese Festplatte kenne ich nicht.")
            mp = known[path].get("mountpoint") or free_mountpoint()
            if not known[path].get("mountpoint"):
                os.makedirs(mp, exist_ok=True)
                rc, out, err = run(["mount", path, mp], timeout=60)
                if rc != 0:
                    raise ApiError("Einbinden hat nicht geklappt: " + (err or out).strip()[-150:])
                rc, uid, _ = run(["blkid", "-s", "UUID", "-o", "value", path], timeout=20)
                try:
                    if uid.strip():
                        add_fstab(uid.strip(), mp)
                except OSError:
                    pass
        else:
            if not os.path.ismount(mp):
                raise ApiError("Diese Festplatte ist nicht eingebunden.")
        root = os.path.join(snapshots_dir(mp), name)
        if not os.path.isdir(root):
            raise ApiError("Dieses Backup gibt es nicht auf der Festplatte.", 404)
        cur, old = _os_release("/"), _os_release(root, snapshot=True)
        if old and cur and not b.get("ignore_version") and (old.get("ID"), old.get("VERSION_ID")) != (cur.get("ID"), cur.get("VERSION_ID")):
            raise ApiError(f"Das Backup stammt von {old.get('PRETTY_NAME', 'einem anderen System')}, dieser Server hat aber "
                           f"{cur.get('PRETTY_NAME', 'ein anderes System')}. Installiere zuerst dieselbe Version, "
                           "sonst kann das System nach der Wiederherstellung kaputt sein.", 409)
        _, size = count_tree(root)
        try:
            fs_ = os.statvfs(RESTORE_ROOT)
            if size > fs_.f_bavail * fs_.f_frsize + 200 * 1024 * 1024 and RESTORE_ROOT != "/":
                raise ApiError("Auf dem Server ist nicht genug Platz frei.")
        except OSError as e:
            raise ApiError(f"Zielordner nicht nutzbar: {e.strerror}")
        with cfg_lock:                                             # diese Platte ist ab jetzt das Backup-Ziel
            CFG["target"] = mp
            CFG["allow_system_disk"] = False
            save_config()
        job.update(kind="restore", running=True, msg="Server wird wiederhergestellt …", files=0, total=0, started=time.time())
        threading.Thread(target=_do_restore_system, args=(req.user, name, root, RESTORE_ROOT), daemon=True).start()
        started = True
        return {"ok": True, "mount": mp}
    finally:
        if not started:
            run_lock.release()


