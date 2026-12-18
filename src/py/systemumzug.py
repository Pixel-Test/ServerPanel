# Datei: py/systemumzug.py
# System auf eine neue Festplatte klonen (Umzug): Dateien kopieren, Startprogramm (GRUB) und Kennungen
# anpassen.

# ---------------------------------------------------------------- System auf eine neue Festplatte klonen (Umzug)
# Dateiweise (rsync) statt Block für Block: Das läuft bei laufendem System sicher, die neue Platte darf eine andere Größe haben,
# bekommt neue Kennungen (UUID) und ein eigenes Startprogramm (GRUB). Die alte Platte wird nur gelesen, nie verändert.
CLONE_MP = "/mnt/.serverpanel-clone"
BIOS_BOOT_GUID = "21686148-6449-6E6F-744E-656564454649"
CLONE_STEPS = ["Platte prüfen", "Partitionen anlegen", "Dateisysteme anlegen", "Dateien kopieren", "Startdateien anpassen", "Startprogramm installieren", "Ergebnis prüfen"]
CLONE_BAD_BLOCK = ("ram", "zram", "sr", "fd", "nbd", "dm-", "md")
CLONE_ROOT_FS = ("ext2", "ext3", "ext4", "xfs")
clone_job = {"running": False, "dry": False, "kind": "clone", "target": "", "steps": [], "pct": 0, "log": [], "result": None, "started": 0.0, "cancel": False, "root_uuid": "", "source": {}}
clone_proc = [None]


def _mounts():
    out = []
    for line in _read("/proc/mounts").splitlines():
        p = line.split()
        if len(p) >= 3:
            out.append((p[0], p[1].replace("\\040", " "), p[2]))
    return out


def _blk_name_of(path):
    """Gerätename (sda2, nvme0n1p3, dm-0) des Dateisystems, auf dem ein Pfad liegt."""
    try:
        st = os.stat(path)
        return os.path.basename(os.path.realpath(f"/sys/dev/block/{os.major(st.st_dev)}:{os.minor(st.st_dev)}"))
    except OSError:
        return ""


def _disk_of_blk(name):
    """sda2 -> sda, nvme0n1p3 -> nvme0n1, sda -> sda."""
    p = os.path.realpath(f"/sys/class/block/{name}")
    return os.path.basename(os.path.dirname(p)) if os.path.exists(os.path.join(p, "partition")) else name


def _blk_size(name):
    try:
        return int(_read(f"/sys/class/block/{name}/size").strip() or 0) * 512
    except ValueError:
        return 0


def _part_name(disk, n):
    return f"{disk}p{n}" if disk[-1].isdigit() else f"{disk}{n}"


def system_disk_name():
    root = _blk_name_of("/")
    return _disk_of_blk(root) if root and not root.startswith(CLONE_BAD_BLOCK) else ""


def clone_source():
    """Untersucht das laufende System. -> {problems, disk, uefi, ptt, mounts, swaps}"""
    import platform
    s = {"problems": [], "disk": "", "uefi": os.path.isdir("/sys/firmware/efi"), "ptt": "", "mounts": [], "swaps": [], "elsewhere": []}
    if platform.machine().lower() not in ("x86_64", "amd64"):
        s["problems"].append("Das Klonen geht bisher nur auf normalen PCs (x86-64), nicht auf Raspberry Pi und ähnlichen Geräten.")
        return s
    root = _blk_name_of("/")
    if not root or root.startswith(CLONE_BAD_BLOCK):
        s["problems"].append("Dein System liegt auf LVM, RAID oder einer verschlüsselten Platte. Das kann das ServerPanel noch nicht klonen.")
        return s
    disk = _disk_of_blk(root)
    s["disk"] = disk
    s["ptt"] = run(["lsblk", "-dno", "PTTYPE", "/dev/" + disk], timeout=15)[1].strip()
    seen = set()
    for src, mp, fs in _mounts():
        if not src.startswith("/dev/") or mp.startswith(("/run", "/snap", "/proc", "/sys", "/dev")) or mp in seen or mp == CLONE_MP or mp.startswith(CLONE_MP + "/"):
            continue
        name = _blk_name_of(mp)
        if name and _disk_of_blk(name) != disk and not name.startswith(("loop", "ram", "zram")):
            s["elsewhere"].append({"mp": mp, "fs": fs, "name": name})                  # liegt auf einer anderen Platte: bleibt, wo es ist
            continue
        if not name or _disk_of_blk(name) != disk:
            continue
        try:
            sv = os.statvfs(mp)
        except OSError:
            continue
        seen.add(mp)
        s["mounts"].append({"name": name, "mp": mp, "fs": fs, "size": _blk_size(name), "used": (sv.f_blocks - sv.f_bfree) * sv.f_frsize})
    rootm = next((m for m in s["mounts"] if m["mp"] == "/"), None)
    if not rootm:
        s["problems"].append("Das Wurzel-Dateisystem deines Systems wurde nicht gefunden.")
    elif rootm["fs"] not in CLONE_ROOT_FS:
        s["problems"].append(f"Dein System liegt auf {rootm['fs']}. Geklont werden kann bisher nur ext4 (und ext2, ext3, xfs).")
    for m in s["mounts"]:
        if m["mp"] != "/boot/efi" and m["fs"] not in ("ext2", "ext3", "ext4", "xfs", "vfat"):
            s["problems"].append(f"{m['mp']} liegt auf {m['fs']}. Das kann das ServerPanel noch nicht klonen.")
    if s["uefi"] and not any(m["mp"] == "/boot/efi" and m["fs"] == "vfat" for m in s["mounts"]):
        s["problems"].append("Der Server startet über UEFI, aber die EFI-Partition (/boot/efi) wurde nicht gefunden.")
    for line in _read("/proc/swaps").splitlines()[1:]:
        f = line.split()
        if f and f[0].startswith("/dev/") and not f[0].startswith(("/dev/zram", "/dev/dm-")):
            nm = os.path.basename(os.path.realpath(f[0]))
            if _disk_of_blk(nm) == disk:
                s["swaps"].append({"name": nm, "size": _blk_size(nm)})
    return s


def clone_need(src):
    """Wie viel Platz das System auf der neuen Platte mindestens braucht (mit Reserve)."""
    used = sum(m["used"] for m in src["mounts"] if m["mp"] != "/boot/efi")
    return int(used * 1.15) + (1 << 30) + ((512 << 20) if src["uefi"] else 0) + sum(min(w["size"], 16 << 30) for w in src["swaps"][:1])


def clone_targets(src):
    """Alle Platten, auf die geklont werden könnte, mit Hinweis, ob sie geeignet sind."""
    need, swaps = clone_need(src), _swap_devs()
    with cfg_lock:
        tgt = CFG.get("target") or ""
    bdisk = disk_of_path(tgt) if tgt and os.path.exists(tgt) else None
    out = []
    for d in _lsblk():
        n = d.get("name", "")
        if d.get("type") not in (("disk", "loop") if ALLOW_LOOP else ("disk",)) or n.startswith(CLONE_BAD_BLOCK) or n == src["disk"]:
            continue
        parts, busy = [], bool(d.get("mountpoint"))
        for c in _walk(d):
            if c is d:
                continue
            fst = c.get("fstype") or (run(["blkid", "-p", "-s", "TYPE", "-o", "value", c["path"]], timeout=15)[1].strip() if c.get("path") else "")
            parts.append({"name": c.get("name"), "size": int(c.get("size") or 0), "fstype": fst, "label": c.get("label") or "", "mp": c.get("mountpoint") or ""})
            if c.get("mountpoint") or c.get("path") in swaps:
                busy = True
        size = int(d.get("size") or 0)
        reason = ""
        if n == bdisk:
            reason = "Das ist deine Backup-Festplatte."
        elif busy:
            reason = "Auf dieser Platte ist etwas eingebunden oder in Benutzung."
        elif size < need:
            reason = f"Zu klein: das System braucht mindestens etwa {fmt_bytes(need)}."
        out.append({"name": n, "path": d.get("path") or "/dev/" + n, "size": size, "model": (d.get("model") or "").strip(), "parts": parts,
                    "rotational": str(d.get("rota")) in ("1", "True", "true"), "removable": str(d.get("rm")) in ("1", "True", "true"),
                    "has_data": any(p["fstype"] for p in parts) or bool(d.get("fstype")), "usable": not reason, "reason": reason})
    return out


def fmt_bytes(n):
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1000 or u == "TB":
            return f"{n:.0f} {u}" if u == "B" else f"{n:.1f} {u}".replace(".", ",")
        n /= 1000


def clone_plan(target):
    """Prüft alles und beschreibt genau, was passieren würde. Verändert nichts."""
    src = clone_source()
    plan = {"ok": False, "problems": list(src["problems"]), "warnings": [], "src": src, "target": target, "layout": [], "script": "", "label": "gpt"}
    if plan["problems"]:
        return plan
    t = next((x for x in clone_targets(src) if x["name"] == target), None)
    if not t:
        plan["problems"].append("Diese Platte gibt es nicht oder sie ist nicht geeignet.")
        return plan
    if not t["usable"]:
        plan["problems"].append(t["reason"])
        return plan
    size = t["size"]
    mbr = src["ptt"] == "dos" and not src["uefi"] and size < (2 << 40) - (1 << 30)
    lines, layout = [], []
    if src["uefi"]:
        lines.append("size=512MiB, type=U")
        layout.append({"role": "efi", "size": 512 << 20, "fs": "vfat", "mp": "/boot/efi"})
    elif not mbr:
        lines.append(f"size=1MiB, type={BIOS_BOOT_GUID}")
        layout.append({"role": "biosboot", "size": 1 << 20, "fs": "", "mp": ""})
    if src["swaps"]:
        mib = -(-min(src["swaps"][0]["size"], 16 << 30) // (1 << 20))
        lines.append(f"size={mib}MiB, type=S")
        layout.append({"role": "swap", "size": mib << 20, "fs": "swap", "mp": "swap"})
    lines.append("type=L" + (", bootable" if mbr else ""))
    root_size = size - sum(p["size"] for p in layout) - (3 << 20)
    layout.append({"role": "root", "size": root_size, "fs": "ext4", "mp": "/"})
    for i, p in enumerate(layout):
        p["name"] = _part_name(target, i + 1)
    plan.update(layout=layout, label="dos" if mbr else "gpt", script=("label: dos\n" if mbr else "label: gpt\n") + "\n".join(lines) + "\n")
    if t["has_data"]:
        plan["warnings"].append("Auf der Zielplatte sind noch Daten (" + ", ".join(sorted({p["fstype"] for p in t["parts"] if p["fstype"]}) or ["Partitionen"]) + "). Alles darauf wird gelöscht.")
    if t["removable"]:
        plan["warnings"].append("Das ist eine USB-Platte. Prüfe, ob dein Server von USB starten kann, sonst bootet die neue Platte später nicht.")
    if t["rotational"] and size < 120 << 30:
        plan["warnings"].append("Die Platte ist ziemlich klein. Nach dem Umzug bleibt wenig Platz übrig.")
    plan["ok"] = True
    return plan


def rewrite_fstab(text, sysnames, resolve, new_lines):
    """Die alte fstab: Zeilen, die auf Partitionen der alten Systemplatte zeigen, werden durch die neuen ersetzt; alles andere bleibt."""
    out = []
    for line in text.splitlines():
        s = line.strip()
        if s and not s.startswith("#") and resolve(s.split()[0]) in sysnames:
            out.append("# vom ServerPanel beim Klonen ersetzt: " + line)
        else:
            out.append(line)
    out += ["", "# vom ServerPanel beim Klonen erzeugt"] + new_lines
    return "\n".join(out) + "\n"


def _fstab_resolve(spec):
    for pre, d in (("UUID=", "by-uuid"), ("PARTUUID=", "by-partuuid"), ("LABEL=", "by-label")):
        if spec.startswith(pre):
            p = f"/dev/disk/{d}/{spec[len(pre):]}"
            return os.path.basename(os.path.realpath(p)) if os.path.exists(p) else ""
    return os.path.basename(os.path.realpath(spec)) if spec.startswith("/dev/") else ""


def _c_log(msg):
    clone_job["log"].append(f"{datetime.now():%H:%M:%S} {msg}")
    del clone_job["log"][:-600]


def _c_step(i, state):
    clone_job["steps"][i]["state"] = state


def _c_run(cmd, inp=None, timeout=900, dry=False, ok=(0,)):
    _c_log("$ " + " ".join(cmd))
    if clone_job["cancel"]:
        raise RuntimeError("Abgebrochen.")
    if dry:
        return ""
    rc, out, err = run(cmd, inp, timeout)
    if rc not in ok:
        raise RuntimeError(f"{os.path.basename(cmd[0])}: " + ((err or out).strip().splitlines() or ["Fehler"])[-1][:220])
    return out


def _c_rsync(src, dst, args, base, span, dry):
    cmd = ["rsync", *args, "--info=progress2", "--no-inc-recursive", src, dst]
    _c_log("$ " + " ".join(cmd))
    if dry:
        return
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    clone_proc[0] = p
    errs = []
    threading.Thread(target=lambda: errs.extend(l.decode(errors="replace").strip() for l in p.stderr), daemon=True).start()
    while True:
        chunk = os.read(p.stdout.fileno(), 4096)
        if not chunk:
            break
        m = re.findall(rb"(\d+)%", chunk)
        if m:
            clone_job["pct"] = base + min(100, int(m[-1])) * span // 100
        if clone_job["cancel"]:
            p.terminate()
    rc = p.wait()
    clone_proc[0] = None
    if clone_job["cancel"]:
        raise RuntimeError("Abgebrochen.")
    if rc not in (0, 24):                                                # 24 = Dateien sind während des Kopierens verschwunden (normal bei laufendem System)
        raise RuntimeError("rsync: " + ("; ".join(errs[-2:])[:250] or f"Fehler {rc}"))


def _apt_install(pkgs):
    cmd = ["env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "install", "-y", "-q", *pkgs]
    if run(cmd, timeout=900)[0] != 0:
        run(["apt-get", "update", "-q"], timeout=300)
        return run(cmd, timeout=900)[0] == 0
    return True


def _host_mounts():
    return {mp for _, mp, _ in _mounts() if not mp.startswith(CLONE_MP)}


def _c_binds(mounted, dry):
    """Für das Arbeiten im „Mini-Linux“ der neuen Platte (chroot): /dev, /sys, /run und /proc einbinden.
    WICHTIG: Kopien von /dev, /sys und /run sofort auf „slave“ stellen. Sonst teilen sie sich Ereignisse mit den Originalen,
    und das spätere Aushängen würde auf dem laufenden Server /dev/pts, /sys/fs/cgroup & Co. mit aushängen (Dienste fallen dann aus)."""
    for a in (["--rbind", "/dev", CLONE_MP + "/dev"], ["--rbind", "/sys", CLONE_MP + "/sys"], ["--rbind", "/run", CLONE_MP + "/run"], ["-t", "proc", "proc", CLONE_MP + "/proc"]):
        _c_run(["mount", *a], dry=dry)
        mounted.append(a[-1])
        _c_run(["mount", "--make-rslave", a[-1]], dry=dry)


def _c_grub(uefi, dev, dry):
    """Initramfs, Startmenü und Startprogramm (GRUB) auf der neuen Platte neu erzeugen."""
    ch = ["chroot", CLONE_MP]
    _c_run([*ch, "update-initramfs", "-u", "-k", "all"], timeout=1200, dry=dry)
    _c_run([*ch, "update-grub"] if shutil.which("update-grub") else [*ch, "grub-mkconfig", "-o", "/boot/grub/grub.cfg"], timeout=600, dry=dry)
    if uefi:
        bid = next((n for n in sorted(os.listdir(CLONE_MP + "/boot/efi/EFI")) if n.upper() != "BOOT"), "debian") if os.path.isdir(CLONE_MP + "/boot/efi/EFI") else "debian"
        _c_run([*ch, "grub-install", "--target=x86_64-efi", "--efi-directory=/boot/efi", f"--bootloader-id={bid}"], timeout=600, dry=dry, ok=(0, 1))   # Eintrag im Firmware-Menü (darf scheitern)
        _c_run([*ch, "grub-install", "--target=x86_64-efi", "--efi-directory=/boot/efi", "--removable", "--no-nvram"], timeout=600, dry=dry)
    else:
        _c_run([*ch, "grub-install", "--target=i386-pc", "--recheck", dev], timeout=600, dry=dry)


def _c_cleanup(mounted, dry, host_before):
    """Alles wieder aushängen, den Einhängeordner entfernen und prüfen, dass auf dem laufenden Server nichts verloren ging."""
    if dry:
        return
    run(["sync"], timeout=300)
    for mp in reversed(mounted):
        if run(["umount", "-R", mp], timeout=120)[0] != 0:
            run(["umount", "-R", "-l", mp], timeout=120)
    try:
        os.rmdir(CLONE_MP)
    except OSError:
        pass
    lost = sorted(host_before - _host_mounts())                          # Sicherheitsnetz: hat das Aushängen etwas auf dem laufenden Server mit weggenommen?
    if lost:
        _c_log("WARNUNG: Auf dem Server fehlen jetzt Einhängepunkte: " + ", ".join(lost[:12]))
        r = clone_job["result"] or {"ok": False, "dry": False, "checks": [], "msg": ""}
        r["checks"] = list(r.get("checks", [])) + [{"name": "Server", "ok": False, "text": "Auf dem laufenden Server fehlen nach dem Klonen Einhängepunkte (" + ", ".join(lost[:6]) + "). Starte den Server bald neu, dann ist wieder alles in Ordnung."}]
        r["ok"] = False
        clone_job["result"] = r


def _verify_clone(dev, uefi, new_uuid, chk):
    """Die Prüfungen am Ende: Kommt die neue Platte allein hoch?"""
    boot, fpath = CLONE_MP + "/boot", CLONE_MP + "/etc/fstab"
    try:
        names = os.listdir(boot)
    except OSError:
        names = []
    chk("Systemkern", any(n.startswith("vmlinuz") for n in names), "Der Linux-Kern liegt auf der neuen Platte.")
    chk("Startabbild", any(n.startswith("initrd.img") for n in names), "Das Startabbild (initramfs) liegt auf der neuen Platte.")
    ft = _read(fpath)
    chk("fstab", new_uuid["root"] in ft, "Die neue Platte ist in der fstab eingetragen.")
    byu = {n.upper() for n in os.listdir("/dev/disk/by-uuid")} if os.path.isdir("/dev/disk/by-uuid") else set()
    known = byu | {u.upper() for u in new_uuid.values()}
    wanted = []
    for l in ft.splitlines():                                            # Zeilen mit nofail dürfen fehlen (der Start geht trotzdem weiter)
        f = l.split()
        if len(f) >= 2 and f[0].startswith("UUID=") and not f[0].startswith("#") and "nofail" not in (f[3] if len(f) > 3 else ""):
            wanted.append(f[0][5:])
    missing = [u for u in wanted if u.upper() not in known]
    chk("fstab-Kennungen", not missing, "Alle Platten in der fstab gibt es." if not missing else "Diese Kennungen aus der fstab gibt es nicht: " + ", ".join(missing) + ". Sonst landet der Server beim Start im Notfallmodus.")
    chk("Startmenü", new_uuid["root"] in _read(boot + "/grub/grub.cfg"), "Das GRUB-Startmenü zeigt auf die neue Platte.")
    if uefi:
        chk("EFI-Startdatei", os.path.exists(CLONE_MP + "/boot/efi/EFI/BOOT/BOOTX64.EFI"), "Die Startdatei liegt auf der neuen EFI-Partition.")
    else:
        with open(dev, "rb") as f:
            chk("Boot-Sektor", f.read(440).strip(b"\0") != b"", "Auf der neuen Platte liegt ein Startprogramm.")


def fstab_rebuild(text, sysnames, resolve, new_lines):
    """Für die Reparatur: Wurzel, EFI und Auslagerung werden immer neu geschrieben, Zeilen für die alte Systemplatte fliegen raus, alles andere (z.B. die Backup-Platte) bleibt."""
    out = []
    for line in text.splitlines():
        f = line.split()
        if not f or f[0].startswith("#"):
            out.append(line)
            continue
        spec, mp, fst = f[0], (f[1] if len(f) > 1 else ""), (f[2] if len(f) > 2 else "")
        devlike = spec.startswith(("UUID=", "PARTUUID=", "LABEL=", "/dev/"))
        if resolve(spec) in sysnames or mp in ("/", "/boot/efi") or (fst == "swap" and devlike):
            out.append("# vom ServerPanel ersetzt: " + line)
        else:
            out.append(line)
    return "\n".join(out + ["", "# vom ServerPanel erzeugt"] + new_lines) + "\n"


def _clone_worker(target, dry):
    mounted = []
    plan = clone_plan(target)
    if not plan["ok"]:
        raise RuntimeError(plan["problems"][0])
    host_before = _host_mounts()
    src, layout, dev = plan["src"], plan["layout"], "/dev/" + target
    clone_job["source"] = disk_identity(src["disk"])
    by = {p["role"]: p for p in layout}
    new_uuid = {}
    # 1. prüfen und fehlende Programme selbst einrichten
    _c_step(0, "run")
    need = {"rsync": "rsync", "sfdisk": "fdisk", "mkfs.ext4": "e2fsprogs", "mkswap": "util-linux", "blkid": "util-linux", "chroot": "coreutils", "grub-install": ""}
    if "efi" in by:
        need["mkfs.vfat"] = "dosfstools"
    missing = [pkg for tool, pkg in need.items() if pkg and not shutil.which(tool)]
    if missing and not dry:
        _c_log("Fehlende Programme werden eingerichtet: " + ", ".join(sorted(set(missing))))
        _apt_install(sorted(set(missing)))
    for tool in need:
        if not shutil.which(tool) and not dry:
            raise RuntimeError(f"Das Programm {tool} fehlt und ließ sich nicht einrichten.")
    _c_log(f"Ziel: {dev}, Partitionstabelle {plan['label'].upper()}, Start per {'UEFI' if src['uefi'] else 'BIOS'}")
    _c_step(0, "ok")
    try:
        # 2. Partitionen
        _c_step(1, "run")
        _c_run(["sfdisk", "--wipe", "always", "--wipe-partitions", "always", dev], inp=plan["script"], dry=dry)
        if not dry:
            run(["udevadm", "settle"], timeout=60)
            if shutil.which("partprobe"):
                run(["partprobe", dev], timeout=60)
            for _ in range(30):
                if all(os.path.exists("/dev/" + p["name"]) for p in layout):
                    break
                time.sleep(0.5)
            else:
                raise RuntimeError("Die neuen Partitionen sind nicht aufgetaucht.")
        _c_step(1, "ok")
        # 3. Dateisysteme
        _c_step(2, "run")
        for p in layout:
            pd = "/dev/" + p["name"]
            if p["role"] == "efi":
                _c_run(["mkfs.vfat", "-F", "32", "-n", "EFI", pd], dry=dry)
            elif p["role"] == "swap":
                _c_run(["mkswap", pd], dry=dry)
            elif p["role"] == "root":
                _c_run(["mkfs.ext4", "-F", "-q", pd], timeout=1800, dry=dry)
            if p["role"] != "biosboot":
                new_uuid[p["role"]] = "DRYRUN" if dry else _c_run(["blkid", "-p", "-s", "UUID", "-o", "value", pd], dry=False).strip()
        if not dry:
            clone_job["root_uuid"] = new_uuid.get("root", "")
        _c_step(2, "ok")
        # 4. Dateien kopieren
        _c_step(3, "run")
        if not dry:
            os.makedirs(CLONE_MP, exist_ok=True)
        _c_run(["mount", "/dev/" + by["root"]["name"], CLONE_MP], dry=dry)
        mounted.append(CLONE_MP)
        _c_run(["mount", "--make-rprivate", CLONE_MP], dry=dry)          # nichts von hier soll in andere Bereiche des Servers durchsickern
        # /mnt und /media werden mitkopiert (nur der Einhängeordner der Zielplatte nicht): Was dort auf der System-Platte liegt, gehört zum System.
        # Andere eingebundene Platten (z.B. die Backup-Platte) überspringt rsync von selbst (-x), ihre Ordner bleiben leer.
        excl = [f"--exclude={x}" for x in ("/proc/*", "/sys/*", "/dev/*", "/run/*", "/tmp/*", "/lost+found", "/mnt/.serverpanel-clone")]
        full = ["-aHAXx", "--numeric-ids"]
        others = [m for m in src["mounts"] if m["mp"] not in ("/", "/boot/efi")]
        efi = "efi" in by
        _c_rsync("/", CLONE_MP + "/", full + excl, 2, 80 if not others and not efi else 70, dry)
        for k, m in enumerate(others):
            _c_rsync(m["mp"].rstrip("/") + "/", CLONE_MP + m["mp"].rstrip("/") + "/", full, 72 + k * 4, 4, dry)
        if efi:
            if not dry:
                os.makedirs(CLONE_MP + "/boot/efi", exist_ok=True)
            _c_run(["mount", "/dev/" + by["efi"]["name"], CLONE_MP + "/boot/efi"], dry=dry)
            mounted.append(CLONE_MP + "/boot/efi")
            _c_rsync("/boot/efi/", CLONE_MP + "/boot/efi/", ["-rt", "--modify-window=1", "--no-perms", "--no-owner", "--no-group"], 84, 4, dry)
        clone_job["pct"] = 88
        _c_step(3, "ok")
        # 5. fstab und Co. auf die neuen Kennungen umstellen
        _c_step(4, "run")
        if not dry:
            for role, u in new_uuid.items():                             # ohne gültige Kennung darf keine fstab entstehen (der Server käme sonst nicht hoch)
                if not re.fullmatch(r"[0-9A-Fa-f-]{8,40}", u or ""):
                    raise RuntimeError(f"Für die neue Partition ({role}) konnte keine Kennung gelesen werden.")
        new_lines = [f"UUID={new_uuid['root']} / ext4 errors=remount-ro 0 1"]
        if efi:                                                         # nofail und keine Dateisystem-Prüfung: Probleme hier dürfen den Start nie in den Notfallmodus werfen
            new_lines.append(f"UUID={new_uuid['efi']} /boot/efi vfat umask=0077,nofail 0 0")
        if "swap" in by:
            new_lines.append(f"UUID={new_uuid['swap']} none swap sw,nofail 0 0")
        sysnames = {m["name"] for m in src["mounts"]} | {w["name"] for w in src["swaps"]}
        fpath = CLONE_MP + "/etc/fstab"
        _c_log("fstab wird angepasst:")
        for l in new_lines:
            _c_log("  " + l)
        if not dry:
            with open(fpath) as f:
                old = f.read()
            with open(fpath, "w") as f:
                f.write(rewrite_fstab(old, sysnames, _fstab_resolve, new_lines))
            rp = CLONE_MP + "/etc/initramfs-tools/conf.d/resume"
            if os.path.exists(rp):                                       # Ruhezustand zeigte auf die alte Auslagerung
                with open(rp, "w") as f:
                    f.write("RESUME=" + (f"UUID={new_uuid['swap']}" if "swap" in by else "none") + "\n")
        _c_step(4, "ok")
        # 6. Startprogramm
        _c_step(5, "run")
        _c_binds(mounted, dry)
        _c_grub(src["uefi"], dev, dry)
        _c_step(5, "ok")
        # 7. prüfen
        _c_step(6, "run")
        checks = []

        def chk(name, ok, text):
            checks.append({"name": name, "ok": bool(ok), "text": text})
            _c_log(("✓ " if ok else "✕ ") + name + ": " + text)
        if dry:
            chk("Testlauf", True, "Es wurde nichts auf die Platte geschrieben.")
        else:
            _verify_clone(dev, src["uefi"], new_uuid, chk)
        _c_step(6, "ok")
        clone_job["pct"] = 100
        bad = [c for c in checks if not c["ok"]]
        clone_job["result"] = {"ok": not bad, "dry": dry, "checks": checks,
                               "msg": ("Der Testlauf ist fertig. Es wurde nichts verändert." if dry else
                                       "Die Platte ist geklont." if not bad else "Das Klonen ist durchgelaufen, aber nicht alles ist in Ordnung. Bitte schau dir die Prüfungen an.")}
    finally:
        _c_cleanup(mounted, dry, host_before)


REPAIR_STEPS = ["Platte prüfen", "Einhängen", "fstab erneuern", "Startprogramm erneuern", "Ergebnis prüfen"]
BOOT_CHECKS = ("Systemkern", "Startabbild", "fstab", "fstab-Kennungen", "Startmenü", "EFI-Startdatei", "Boot-Sektor")


def _target_parts(target):
    """Die Partitionen einer (geklonten) Platte: root, efi, swap (Namen) und ihre Kennungen. Wirft RuntimeError mit verständlichem Grund."""
    if any(mp == CLONE_MP or mp.startswith(CLONE_MP + "/") for _, mp, _ in _mounts()):      # Rest eines abgebrochenen Klonens: erst sauber aufräumen
        run(["umount", "-R", "-l", CLONE_MP], timeout=60)
    d = next((x for x in _lsblk() if x.get("name") == target and x.get("type") == "disk"), None)
    if not d or target == system_disk_name() or target.startswith(CLONE_BAD_BLOCK):
        raise RuntimeError("Diese Platte gibt es nicht oder es ist deine laufende System-Platte.")
    parts = []
    for c in _walk(d):
        if c is d:
            continue
        if c.get("mountpoint"):
            raise RuntimeError(f"Auf {c.get('name')} ist etwas eingebunden ({c['mountpoint']}). Bitte erst aushängen.")
        fst = c.get("fstype") or run(["blkid", "-p", "-s", "TYPE", "-o", "value", c["path"]], timeout=15)[1].strip()
        parts.append({"name": c["name"], "size": int(c.get("size") or 0), "fs": fst})
    root = max((p for p in parts if p["fs"] in CLONE_ROOT_FS), key=lambda p: p["size"], default=None)
    if not root:
        raise RuntimeError(f"Auf {target} habe ich kein Linux-System gefunden. Bitte das Klonen noch einmal ganz von vorn machen.")
    efi = next((p for p in parts if p["fs"] == "vfat" and p["size"] <= (2 << 30)), None)
    swap = next((p for p in parts if p["fs"] == "swap"), None)
    ids = {}
    for role, p in (("root", root), ("efi", efi), ("swap", swap)):
        if p:
            u = run(["blkid", "-p", "-s", "UUID", "-o", "value", "/dev/" + p["name"]], timeout=15)[1].strip()
            if not re.fullmatch(r"[0-9A-Fa-f-]{8,40}", u):
                raise RuntimeError(f"Für {p['name']} konnte keine Kennung gelesen werden.")
            ids[role] = u
    return {"root": root, "efi": efi, "swap": swap, "ids": ids}


def _repair_worker(target):
    """Macht eine geklonte Platte startfähig: fstab neu, Startabbild, Startmenü, GRUB. Läuft vom laufenden (alten) System aus und verändert nur die Zielplatte."""
    mounted = []
    host_before = _host_mounts()
    clone_job.update(kind="repair", steps=[{"name": n, "state": "wait"} for n in REPAIR_STEPS], pct=0)
    dev = "/dev/" + target
    _c_step(0, "run")
    tp = _target_parts(target)
    by, ids = {"root": tp["root"], "efi": tp["efi"], "swap": tp["swap"]}, tp["ids"]
    clone_job["root_uuid"] = ids["root"]
    for tool in ("chroot", "grub-install", "blkid"):
        if not shutil.which(tool):
            raise RuntimeError(f"Das Programm {tool} fehlt.")
    _c_log(f"Reparatur von {dev}: System {by['root']['name']}" + (f", EFI {by['efi']['name']}" if by["efi"] else ", BIOS-Start") + (f", Auslagerung {by['swap']['name']}" if by["swap"] else ""))
    _c_step(0, "ok")
    try:
        _c_step(1, "run")
        os.makedirs(CLONE_MP, exist_ok=True)
        _c_run(["mount", "/dev/" + by["root"]["name"], CLONE_MP])
        mounted.append(CLONE_MP)
        _c_run(["mount", "--make-rprivate", CLONE_MP])
        if by["efi"]:
            os.makedirs(CLONE_MP + "/boot/efi", exist_ok=True)
            _c_run(["mount", "/dev/" + by["efi"]["name"], CLONE_MP + "/boot/efi"])
            mounted.append(CLONE_MP + "/boot/efi")
        _c_binds(mounted, False)
        clone_job["pct"] = 20
        _c_step(1, "ok")
        _c_step(2, "run")
        new_lines = [f"UUID={ids['root']} / ext4 errors=remount-ro 0 1"]
        if by["efi"]:
            new_lines.append(f"UUID={ids['efi']} /boot/efi vfat umask=0077,nofail 0 0")
        if by["swap"]:
            new_lines.append(f"UUID={ids['swap']} none swap sw,nofail 0 0")
        sysnames = {m["name"] for m in clone_source()["mounts"]} | {p["name"] for p in (by["root"], by["efi"], by["swap"]) if p}
        fpath = CLONE_MP + "/etc/fstab"
        for l in new_lines:
            _c_log("  " + l)
        with open(fpath) as f:
            old = f.read()
        if not os.path.exists(fpath + ".vor-reparatur"):
            with open(fpath + ".vor-reparatur", "w") as f:
                f.write(old)                                             # die alte fstab bleibt als Sicherung liegen
        with open(fpath, "w") as f:
            f.write(fstab_rebuild(old, sysnames, _fstab_resolve, new_lines))
        rp = CLONE_MP + "/etc/initramfs-tools/conf.d/resume"
        if os.path.exists(rp):
            with open(rp, "w") as f:
                f.write("RESUME=" + (f"UUID={ids['swap']}" if by["swap"] else "none") + "\n")
        clone_job["pct"] = 35
        _c_step(2, "ok")
        _c_step(3, "run")
        _c_grub(bool(by["efi"]), dev, False)
        clone_job["pct"] = 90
        _c_step(3, "ok")
        _c_step(4, "run")
        checks = []

        def chk(name, ok, text):
            checks.append({"name": name, "ok": bool(ok), "text": text})
            _c_log(("✓ " if ok else "✕ ") + name + ": " + text)
        _verify_clone(dev, bool(by["efi"]), ids, chk)
        _c_step(4, "ok")
        clone_job["pct"] = 100
        bad = [c for c in checks if not c["ok"]]
        clone_job["result"] = {"ok": not bad, "dry": False, "checks": checks, "msg": "Die Platte ist repariert und sollte jetzt allein starten." if not bad else "Die Reparatur ist durchgelaufen, aber nicht alles ist in Ordnung. Bitte schau dir die Prüfungen an."}
    finally:
        _c_cleanup(mounted, False, host_before)


BY_UUID_DIR = os.environ.get("SERVERPANEL_BY_UUID_DIR", "/dev/disk/by-uuid")


def disk_identity(name):
    """Modell, Seriennummer und Größe einer Platte (für die Anzeige und das Wiedererkennen, auch wenn sich der Gerätename ändert)."""
    ent = health_get(name) or {}
    return {"name": name, "model": (ent.get("model") or _read(f"{BLOCK_DIR}/{name}/device/model") or "").strip(), "serial": ent.get("serial", ""),
            "size": ent.get("size") or _blk_size(name)}


def clone_register(target, ok):
    """Merkt sich, dass diese Platte ein Klon ist (Schlüssel: Kennung der Hauptpartition, bleibt auch bei anderem Gerätenamen gleich)."""
    uid = clone_job.get("root_uuid") or ""
    if not uid:
        return
    with cfg_lock:
        old = dict((CFG.get("clones") or {}).get(uid) or {})
        info = dict(old, ok=bool(ok), time=old.get("time") or int(time.time()), target=disk_identity(target))
        if clone_job.get("kind") == "repair":
            info["repaired"] = int(time.time())
        else:
            info.update(time=int(time.time()), source=clone_job.get("source") or {})
        CFG.setdefault("clones", {})[uid] = info
        save_config()


def clone_marks():
    """Gerätename -> Klon-Eintrag und Gerätename -> „von hier wurde geklont“. Erkennt die Platten über die Kennungen, nicht über sdX."""
    clones, copied = {}, {}
    with cfg_lock:
        entries = dict(CFG.get("clones") or {})
    for uid, info in entries.items():
        p = f"{BY_UUID_DIR}/{uid}"
        if not os.path.exists(p):
            continue
        disk = _disk_of_blk(os.path.basename(os.path.realpath(p)))
        clones[disk] = info
        src = info.get("source") or {}
        for d in smart_disk_names():
            if d == disk:
                continue
            ident = disk_identity(d)
            if (src.get("serial") and ident["serial"] == src["serial"]) or (not src.get("serial") and src.get("model") and ident["model"] == src["model"] and ident["size"] == src.get("size")):
                copied[d] = {"time": info.get("time"), "target": info.get("target") or {}}
    return clones, copied


def _clone_thread(target, dry, repair=False):
    try:
        if repair:
            _repair_worker(target)
        else:
            _clone_worker(target, dry)
            r = clone_job["result"] or {}
            if not dry and not r.get("ok") and any((not c["ok"]) and c["name"] in BOOT_CHECKS for c in r.get("checks", [])):
                _c_log("Die Prüfung am Ende war nicht ganz in Ordnung. Das ServerPanel versucht, die Platte selbst zu reparieren …")
                _repair_worker(target)
                r2 = clone_job["result"] or {}
                if r2.get("ok"):
                    r2["msg"] = "Die Platte ist geklont. Beim ersten Prüfen war etwas nicht in Ordnung, das ServerPanel hat es automatisch repariert."
    except Exception as e:
        msg = str(e) or type(e).__name__
        _c_log("FEHLER: " + msg)
        for s in clone_job["steps"]:
            if s["state"] == "run":
                s["state"] = "fail"
        clone_job["result"] = {"ok": False, "dry": dry, "checks": [], "msg": msg}
    finally:
        r = clone_job["result"] or {}
        if not dry and r.get("checks"):                                  # das Ende wurde erreicht: diese Platte ist jetzt als Klon vermerkt
            try:
                clone_register(target, r.get("ok"))
            except Exception as e:
                _c_log(f"Hinweis: Der Klon konnte nicht vermerkt werden ({e}).")
        clone_job["running"] = False
        run_lock.release()
        if not dry:
            notify("restore", ("✅ Klonen auf " if r.get("ok") else "❌ Klonen auf ") + f"{target}: {r.get('msg', '')}")


def clone_help(target):
    """Befehle, mit denen man das Startprogramm einer geklonten Platte reparieren kann (vom alten System oder vom Rettungsstick aus)."""
    cands = []
    for d in _lsblk():
        if d.get("type") != "disk" or d.get("name", "").startswith(CLONE_BAD_BLOCK) or d.get("name") == system_disk_name():
            continue
        parts = []
        for c in _walk(d):
            if c is d:
                continue
            fst = c.get("fstype") or (run(["blkid", "-p", "-s", "TYPE", "-o", "value", c["path"]], timeout=15)[1].strip() if c.get("path") else "")
            parts.append({"name": c.get("name"), "size": int(c.get("size") or 0), "fs": fst})
        cands.append({"name": d["name"], "model": (d.get("model") or "").strip(), "size": int(d.get("size") or 0), "parts": parts})
    t = next((c for c in cands if c["name"] == target), cands[0] if cands else None)
    out = {"targets": [{"name": c["name"], "model": c["model"], "size": c["size"]} for c in cands], "target": t["name"] if t else "", "commands": [], "rescue": [], "problem": ""}
    if not t:
        out["problem"] = "Es ist keine zweite Platte angeschlossen. Schließe die neue Platte an, dann zeige ich dir die passenden Befehle."
        return out
    root = max((p for p in t["parts"] if p["fs"] in ("ext4", "ext3", "ext2", "xfs")), key=lambda p: p["size"], default=None)
    efi = next((p for p in t["parts"] if p["fs"] == "vfat" and p["size"] <= (2 << 30)), None)
    if not root:
        out["problem"] = f"Auf {t['name']} habe ich kein Linux-Dateisystem gefunden. Das Klonen ist wohl nicht fertig geworden."
        return out
    tn, rn = t["name"], root["name"]
    grub = (["sudo chroot /mnt/neu grub-install --target=x86_64-efi --efi-directory=/boot/efi --removable --no-nvram", "sudo chroot /mnt/neu grub-install --target=x86_64-efi --efi-directory=/boot/efi"]
            if efi else [f"sudo chroot /mnt/neu grub-install --target=i386-pc --recheck /dev/{tn}"])
    out["commands"] = ["sudo mkdir -p /mnt/neu", f"sudo mount /dev/{rn} /mnt/neu"] + ([f"sudo mount /dev/{efi['name']} /mnt/neu/boot/efi"] if efi else []) + [
        "for d in dev sys proc run; do sudo mount --rbind /$d /mnt/neu/$d; done", "sudo chroot /mnt/neu update-initramfs -u -k all", "sudo chroot /mnt/neu update-grub", *grub, "sudo umount -R /mnt/neu", "sync"]
    out["rescue"] = ["mount | grep ' / '   # zeigt, welche Platte der Rettungsmodus schon eingebunden hat"] + ([f"mount /dev/{efi['name']} /boot/efi   # nur falls noch nicht eingebunden"] if efi else []) + (
        ["grub-install --target=x86_64-efi --efi-directory=/boot/efi --removable", "grub-install --target=x86_64-efi --efi-directory=/boot/efi"] if efi else [f"grub-install /dev/{tn}"]) + ["update-grub", "exit"]
    return out


def api_clone_help(req):
    return clone_help(req.q1("target") or "")


def api_clone_targets(req):
    src = clone_source()
    ok = not src["problems"]
    return {"problems": src["problems"], "source": {k: src[k] for k in ("disk", "uefi", "ptt", "mounts", "swaps")}, "need": clone_need(src) if ok else 0,
            "targets": clone_targets(src) if ok else [], "running": clone_job["running"]}


def api_clone_plan(req):
    p = clone_plan(str(req.body.get("target") or ""))
    p["src"] = {k: p["src"][k] for k in ("disk", "uefi", "ptt", "mounts", "elsewhere")}
    return p


def api_clone_start(req):
    target, dry = str(req.body.get("target") or ""), bool(req.body.get("dry"))
    if not dry and str(req.body.get("confirm") or "") != target:
        raise ApiError("Bitte tippe zur Bestätigung den Namen der Platte ab.")
    if sata_port_of(target) in nas_cfg()["ports"] or target in nas_member_disks():
        raise ApiError("Diese Festplatte gehört zum NAS. Darauf wird nicht geklont.")
    if not run_lock.acquire(blocking=False):
        raise ApiError("Es läuft gerade ein Backup, eine Wiederherstellung oder ein Klonen. Bitte warte, bis es fertig ist.")
    try:
        plan = clone_plan(target)
        if not plan["ok"]:
            raise ApiError(plan["problems"][0])
        clone_job.update(running=True, dry=dry, kind="clone", target=target, steps=[{"name": n, "state": "wait"} for n in CLONE_STEPS], pct=0, log=[], result=None, started=time.time(), cancel=False, root_uuid="", source={})
    except BaseException:
        run_lock.release()
        raise
    audit(req.user, f"Klonen des Systems auf {target} gestartet" + (" (Testlauf)" if dry else ""))
    threading.Thread(target=_clone_thread, args=(target, dry), daemon=True).start()
    return {"ok": True}


def api_clone_repair(req):
    """Eine geklonte Platte automatisch startfähig machen (fstab, Startabbild, Startmenü, GRUB)."""
    target = str(req.body.get("target") or "")
    if not re.fullmatch(r"[a-z0-9]{2,16}", target):
        raise ApiError("Ungültige Platte.")
    if not run_lock.acquire(blocking=False):
        raise ApiError("Es läuft gerade ein Backup, eine Wiederherstellung oder ein Klonen. Bitte warte, bis es fertig ist.")
    clone_job.update(running=True, dry=False, kind="repair", target=target, steps=[{"name": n, "state": "wait"} for n in REPAIR_STEPS], pct=0, log=[], result=None, started=time.time(), cancel=False, root_uuid="", source={})
    audit(req.user, f"Reparatur der geklonten Platte {target} gestartet")
    threading.Thread(target=_clone_thread, args=(target, False, True), daemon=True).start()
    return {"ok": True}


def api_clone_status(req):
    d = {k: v for k, v in clone_job.items() if k != "log"}
    d["log"] = clone_job["log"][-250:]
    return d


def api_clone_cancel(req):
    clone_job["cancel"] = True
    p = clone_proc[0]
    if p:
        try:
            p.terminate()
        except OSError:
            pass
    audit(req.user, "Klonen abgebrochen")
    return {"ok": True}


