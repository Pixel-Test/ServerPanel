# Datei: py/neue_festplatte.py
# Neue Festplatte einrichten: unbenutzte Platten finden, formatieren, einhängen.

# ---------------------------------------------------------------- Neue Festplatte einrichten
import struct, uuid, fcntl

ALLOW_LOOP = bool(os.environ.get("SERVERPANEL_ALLOW_LOOP"))      # nur für Tests mit virtuellen Platten
BLKRRPART = 0x125F
LINUX_FS_GUID = uuid.UUID("0FC63DAF-8483-4772-8E79-3D69D8477DE4")


def _lsblk():
    rc, out, err = run(["lsblk", "-J", "-b", "-o", "NAME,PATH,TYPE,SIZE,FSTYPE,LABEL,MOUNTPOINT,MODEL,PKNAME,ROTA,RM"], timeout=20)
    if rc != 0:
        raise ApiError("Festplatten konnten nicht gelesen werden: " + (err or out).strip()[-120:])
    try:
        return json.loads(out).get("blockdevices", [])
    except ValueError:
        raise ApiError("Festplatten konnten nicht gelesen werden.")


def _walk(dev):
    yield dev
    for c in dev.get("children") or []:
        yield from _walk(c)


def _swap_devs():
    return {l.split()[0] for l in _read("/proc/swaps").splitlines()[1:] if l.strip()}


def list_new_disks():
    """Alle ganzen Festplatten, die das Panel einrichten könnte, mit Hinweis, ob schon etwas drauf ist."""
    swaps = _swap_devs()
    out = []
    for d in _lsblk():
        if d.get("type") not in (("disk", "loop") if ALLOW_LOOP else ("disk",)):
            continue
        if d["name"].startswith(("ram", "zram", "sr", "fd", "nbd")):
            continue
        for c in _walk(d):                                  # ohne udev kennt lsblk keine Dateisysteme: direkt nachsehen
            if not c.get("fstype") and c.get("path"):
                rc, t, _ = run(["blkid", "-p", "-s", "TYPE", "-o", "value", c["path"]], timeout=15)
                if rc == 0 and t.strip():
                    c["fstype"] = t.strip()
        parts = [c for c in _walk(d) if c is not d]
        busy = [c for c in _walk(d) if c.get("mountpoint") or (c.get("path") in swaps)]
        has_data = bool(parts) or bool(d.get("fstype"))
        info = [f"{c.get('name')} ({c.get('fstype') or 'ohne Dateisystem'}{', ' + c['label'] if c.get('label') else ''})" for c in parts if c.get("type") in ("part", "loop")]
        out.append({"dev": d["name"], "path": d["path"], "size": int(d.get("size") or 0), "model": (d.get("model") or "").strip(),
                    "rotational": str(d.get("rota")) in ("1", "True", "true"), "removable": str(d.get("rm")) in ("1", "True", "true"),
                    "empty": not has_data, "busy": bool(busy), "busy_why": (busy[0].get("mountpoint") or "Auslagerung") if busy else "",
                    "contents": info or ([d["fstype"]] if d.get("fstype") else [])})
    return out


def write_gpt(path, label="backup"):
    """Schreibt eine GPT mit einer einzigen Linux-Partition über die ganze Platte (ab 1 MiB)."""
    name = os.path.basename(os.path.realpath(path))
    try:
        lba = int(open(f"/sys/block/{name}/queue/logical_block_size").read())
    except (OSError, ValueError):
        lba = 512
    fd = os.open(path, os.O_RDWR)
    try:
        total_bytes = os.lseek(fd, 0, os.SEEK_END)
        total = total_bytes // lba
        if total < 4096:
            raise ApiError("Die Festplatte ist zu klein.")
        entries_sec = -(-(128 * 128) // lba)
        first_usable, last_usable = 2 + entries_sec, total - 2 - entries_sec
        part_first = max(first_usable, (1 << 20) // lba)
        part_last = last_usable
        disk_guid, part_guid = uuid.uuid4(), uuid.uuid4()
        entry = (LINUX_FS_GUID.bytes_le + part_guid.bytes_le + struct.pack("<QQQ", part_first, part_last, 0)
                 + label.encode("utf-16-le")[:72].ljust(72, b"\0"))
        entries = entry.ljust(128 * 128, b"\0")
        ecrc = zlib.crc32(entries) & 0xFFFFFFFF

        def header(cur, other, ent_lba):
            h = struct.pack("<8sIIIIQQQQ16sQIII", b"EFI PART", 0x00010000, 92, 0, 0, cur, other, first_usable, last_usable,
                            disk_guid.bytes_le, ent_lba, 128, 128, ecrc)
            crc = zlib.crc32(h) & 0xFFFFFFFF
            h = h[:16] + struct.pack("<I", crc) + h[20:]
            return h.ljust(lba, b"\0")
        mbr = bytearray(lba)
        mbr[446:462] = struct.pack("<BBBBBBBBII", 0, 0, 2, 0, 0xEE, 0xFF, 0xFF, 0xFF, 1, min(total - 1, 0xFFFFFFFF))
        mbr[510:512] = b"\x55\xAA"
        zero = b"\0" * (1 << 20)
        os.pwrite(fd, zero, 0)                                              # alte Reste am Anfang
        os.pwrite(fd, zero[: min(len(zero), total_bytes)], max(0, total_bytes - len(zero)))   # ... und am Ende
        os.pwrite(fd, bytes(mbr), 0)
        os.pwrite(fd, header(1, total - 1, 2), lba)
        os.pwrite(fd, entries, 2 * lba)
        os.pwrite(fd, entries, (total - 1 - entries_sec) * lba)
        os.pwrite(fd, header(total - 1, 1, total - 1 - entries_sec), (total - 1) * lba)
        os.fsync(fd)
        try:
            fcntl.ioctl(fd, BLKRRPART)                                      # Kernel liest die Partitionen neu ein
        except OSError:
            pass
    finally:
        os.close(fd)
    return name


def _wait_part(name):
    cands = [f"/dev/{name}p1" if name[-1].isdigit() else f"/dev/{name}1"]
    for i in range(40):
        if os.path.exists(cands[0]):
            return cands[0]
        if i in (6, 16):
            run(["partx", "-a", "/dev/" + name], timeout=15)
            run(["partprobe", "/dev/" + name], timeout=15)
            run(["udevadm", "settle", "--timeout=5"], timeout=10)
        time.sleep(0.25)
    raise ApiError("Die neue Partition ist nicht aufgetaucht. Bitte die Platte kurz ab- und wieder anstecken oder den Server neu starten.")


def free_mountpoint():
    mounted = {l.split()[1] for l in _read("/proc/mounts").splitlines() if len(l.split()) > 1}
    for i in range(1, 50):
        p = "/mnt/backup" if i == 1 else f"/mnt/backup{i}"
        if p not in mounted and (not os.path.isdir(p) or not os.listdir(p)):
            return p
    raise ApiError("Es gibt schon zu viele Backup-Ordner unter /mnt.")


def add_fstab(uuid_s, mp):
    line = f"UUID={uuid_s} {mp} ext4 defaults,nofail 0 2\n"
    cur = ""
    try:
        cur = open("/etc/fstab").read()
    except OSError:
        pass
    if uuid_s in cur:
        return
    try:
        shutil.copy2("/etc/fstab", "/etc/fstab.serverpanel-bak")
    except OSError:
        pass
    with open("/etc/fstab", "a") as f:
        f.write(("" if cur.endswith("\n") or not cur else "\n") + "# vom ServerPanel eingerichtete Backup-Platte\n" + line)
    run(["systemctl", "daemon-reload"], timeout=20)


def api_disks_new(req):
    return {"disks": list_new_disks()}


def api_disk_setup(req):
    b = req.body
    dev = str(b.get("dev", ""))
    disk = next((d for d in list_new_disks() if d["dev"] == dev), None)
    if not disk:
        raise ApiError("Diese Festplatte kenne ich nicht.")
    if disk["busy"]:
        raise ApiError(f"Diese Festplatte wird gerade benutzt ({disk['busy_why']}). Sie kann nicht eingerichtet werden.")
    if not disk["empty"] and b.get("confirm_name") != dev:
        raise ApiError("Zur Sicherheit: Bitte tippe den Namen der Festplatte ein, um das Löschen zu bestätigen.")
    if CFG.get("target") and disk_of_path(CFG["target"]) == dev:
        raise ApiError("Auf dieser Festplatte liegen gerade deine Backups. Sie kann nicht gelöscht werden.")
    if sata_port_of(dev) in nas_cfg()["ports"]:
        raise ApiError("Dieser SATA-Anschluss gehört zum NAS. Diese Festplatte kann nicht als Backup-Platte eingerichtet werden.")
    label =re.sub(r"[^A-Za-z0-9_-]", "", str(b.get("label") or "backup"))[:16] or "backup"
    if not run_lock.acquire(blocking=False):
        raise ApiError("Es läuft gerade ein Backup oder eine Wiederherstellung. Bitte später noch einmal.")
    try:
        path = disk["path"]
        blog(f"Festplatte {dev} wird eingerichtet ({fmtsize(disk['size'])}) …")
        rc, out, err = run(["wipefs", "-a", "-f", path], timeout=60)
        if rc != 0:
            raise ApiError("Die alte Kennung konnte nicht entfernt werden: " + (err or out).strip()[-150:])
        name = write_gpt(path, label)
        part = _wait_part(name)
        rc, out, err = run(["mkfs.ext4", "-F", "-q", "-m", "1", "-L", label, part], timeout=1800)
        if rc != 0:
            raise ApiError("Formatieren hat nicht geklappt: " + (err or out).strip()[-150:])
        mp = free_mountpoint()
        os.makedirs(mp, exist_ok=True)
        rc, out, err = run(["mount", part, mp], timeout=60)
        if rc != 0:
            raise ApiError("Einbinden hat nicht geklappt: " + (err or out).strip()[-150:])
        os.chmod(mp, 0o755)
        rc, uid, _ = run(["blkid", "-s", "UUID", "-o", "value", part], timeout=20)
        fstab_ok = True
        try:
            if uid.strip():
                add_fstab(uid.strip(), mp)
            else:
                fstab_ok = False
        except OSError:
            fstab_ok = False
        with cfg_lock:
            CFG["target"] = mp
            CFG["allow_system_disk"] = False
            save_config()
        blog(f"Festplatte {dev} ist eingerichtet und unter {mp} eingebunden.")
        audit(req.user, f"Festplatte {dev} eingerichtet (ext4) und als Backup-Ziel {mp} gesetzt")
        return {"ok": True, "mount": mp, "partition": part, "uuid": uid.strip(), "fstab": fstab_ok}
    finally:
        run_lock.release()


def fmtsize(n):
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1000 or u == "TB":
            return f"{n:.0f} {u}" if u == "B" else f"{n:.1f} {u}"
        n /= 1000


