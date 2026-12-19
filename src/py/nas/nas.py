# Datei: py/nas/nas.py
# NAS (Netzwerk-Speicher): Platten, Anschlüsse, Verbund und Zustand, Grundlage für Freigaben.

# ================================================================ NAS (Netzwerk-Speicher)
NAS_MP = "/srv/nas"
NAS_GROUP = "nasusers"
NAS_SMB = "/etc/samba/smb.conf"
NAS_DROPIN = "/etc/systemd/system/smbd.service.d"
NAS_MARK = "# Vom ServerPanel verwaltet. Von Hand geänderte Zeilen gehen beim nächsten Speichern verloren."
NAS_NAME_RE = re.compile(r"[a-z][a-z0-9_-]{0,31}")
NAS_RESERVED = {"global", "homes", "printers", "print", "ipc", "admin", "root", "nobody", "lost-found", "nasusers", "shares", "privat"}
NAS_LAN = "127.0.0.1 ::1 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 fe80::/10"      # nur das Heimnetz, nie das Internet
NAS_SPIN_CHOICES = (0, 1, 2, 5, 10, 30, 60)
NAS_LOCK = threading.RLock()                                  # immer nur eine Änderung am NAS gleichzeitig
NAS_STATE = {"install": "", "install_err": "", "alerts": {}, "spin_fail": [], "readd": [], "busy": "", "last": None}
NAS_UID_MIN, NAS_UID_MAX = 30000, 60000                       # NAS-Benutzer bekommen feste Nummern aus diesem Bereich, die nie wieder vergeben werden
FAKE_PORTS = json.loads(os.environ.get("SERVERPANEL_FAKE_PORTS") or "{}") if ALLOW_LOOP else {}      # nur für Tests: Platte -> Anschluss


def nas_cfg():
    with cfg_lock:
        n = CFG.setdefault("nas", {})
        n.setdefault("ports", [])
        n.setdefault("uuid", "")
        n.setdefault("users", [])
        n.setdefault("shares", [])
        n.setdefault("spin", 1)
        n.setdefault("replacing", None)                       # {"old", "new", "t"}: eine Platte wird gerade im laufenden Betrieb durch eine neue ersetzt
        n.setdefault("grow", None)                            # Ergebnis der letzten automatischen Vergrößerung
        n.setdefault("single", False)                         # Verbund wurde bewusst mit nur einer Platte angelegt (kein Alarm, bis die zweite dazukommt)
        n.setdefault("next_uid", NAS_UID_MIN)                 # nächste freie Benutzer-Nr. für NAS-Benutzer (wird nie zurückgesetzt)
        return n


def nas_next_uid():
    """Nächste Benutzer-Nr. für einen neuen NAS-Benutzer. Sie wurde noch nie vergeben: Sonst würde ein neuer Benutzer die Dateien eines gelöschten erben."""
    used = set()
    try:
        used.update(u.pw_uid for u in pwd.getpwall())
    except Exception:
        pass
    try:
        for n in os.listdir(f"{NAS_MP}/privat"):                          # Reste gelöschter Benutzer: ihre Ordner gehören noch der alten Nr.
            try:
                used.add(os.lstat(f"{NAS_MP}/privat/{n}").st_uid)
            except OSError:
                pass
    except OSError:
        pass
    with cfg_lock:
        n = nas_cfg()
        uid = max(int(n.get("next_uid") or 0), NAS_UID_MIN)
        while uid in used:
            uid += 1
        if uid >= NAS_UID_MAX:
            raise ApiError("Es sind keine NAS-Benutzer-Nummern mehr frei.")
        n["next_uid"] = uid + 1
        save_config()
    return uid


def nas_user_names():
    return list(nas_cfg()["users"])


PCI_RE = re.compile(r"^[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.\d$")
PORT_KIND = {}                                         # Anschluss -> sata / usb / tb (wird von all_ports gefüllt)


def _external_pci(real, read):
    """Hängt die Platte hinter einem von außen zugänglichen PCIe-Anschluss (Thunderbolt/USB4)? Das meldet die Firmware über die Eigenschaften „removable“ oder „untrusted“ eines PCI-Geräts."""
    d = real
    while d and d not in ("/", "/sys", "/sys/devices"):
        d = os.path.dirname(d)
        if PCI_RE.match(os.path.basename(d)) and (read(d + "/untrusted").strip() == "1" or read(d + "/removable").strip() == "removable"):
            return True
    return False


def port_info(real, read=None):
    """Aus dem Gerätepfad der Platte (/sys/devices/…) den Anschluss lesen. -> (Kennung, Art) oder ("", "").
    SATA: ata3 · USB: usb:2-3.1 (bei Gehäusen mit mehreren Schächten usb:2-3.1#1) · Thunderbolt/extern per PCIe (NVMe): tb:0000:05:00.0
    Interne NVMe-SSDs sind absichtlich nicht dabei."""
    read = read or _read
    m = re.search(r"/(ata\d+)/", real)
    if m:
        return m.group(1), "sata"
    m = re.search(r"/(\d+-\d+(?:\.\d+)*):\d+\.\d+/", real)
    if m:
        pid = "usb:" + m.group(1)
        lun = re.search(r"/\d+:\d+:\d+:(\d+)/block/", real)
        if lun and lun.group(1) != "0":
            pid += "#" + lun.group(1)
        return pid, ("tb" if _external_pci(real, read) else "usb")
    m = re.search(r"/([0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.\d)/nvme/", real)
    if m and _external_pci(real, read):
        return "tb:" + m.group(1), "tb"
    return "", ""


def port_of(dev):
    """Der Anschluss (ata3, usb:2-3.1, tb:…), an dem eine Platte hängt, oder ''. Er ändert sich nur, wenn man die Platte an einen anderen Anschluss steckt."""
    if dev in FAKE_PORTS:
        return FAKE_PORTS[dev]
    try:
        pid, kind = port_info(os.path.realpath(f"/sys/block/{dev}"))
    except OSError:
        return ""
    if pid:
        PORT_KIND[pid] = kind
    return pid


sata_port_of = port_of                                  # alter Name, wird an einigen Stellen noch benutzt


def kind_of_port(pid):
    return PORT_KIND.get(pid) or ("sata" if pid.startswith("ata") else "usb" if pid.startswith("usb:") else "tb" if pid.startswith("tb:") else "")


def port_label(pid, kind=None):
    kind = kind or kind_of_port(pid)
    if pid.startswith("ata"):
        return "SATA-Anschluss " + pid[3:]
    if pid.startswith("usb:"):
        a, _, lun = pid[4:].partition("#")
        return ("Thunderbolt/USB4-Anschluss " if kind == "tb" else "USB-Anschluss ") + a + (f", Schacht {lun}" if lun else "")
    if pid.startswith("tb:"):
        return "Thunderbolt-Anschluss " + pid[3:]
    return pid


def _port_sort(pid):
    return (0, int(pid[3:]), "") if pid.startswith("ata") and pid[3:].isdigit() else (1, 0, pid)


def all_ports():
    """Alle Anschlüsse mit Platte (SATA, USB, Thunderbolt) und alle freien SATA-Anschlüsse -> {ata1: [sda], usb:2-3: [sdc], …}.
    Freie USB- und Thunderbolt-Anschlüsse kann Linux nicht aufzählen: Sie erscheinen, sobald eine Platte angesteckt ist."""
    ports = {}
    try:
        for n in os.listdir("/sys/class/ata_port"):
            if re.fullmatch(r"ata\d+", n):
                ports[n] = []
    except OSError:
        pass
    try:
        blocks = os.listdir("/sys/block")
    except OSError:
        blocks = []
    for d in sorted(blocks) + [x for x in FAKE_PORTS if x not in blocks]:
        if d.startswith(VIRTUAL_BLOCK):
            continue
        p = port_of(d)
        if p:
            ports.setdefault(p, []).append(d)
    return dict(sorted(ports.items(), key=lambda kv: _port_sort(kv[0])))


def nas_md():
    """Kernel-Name (md127) des NAS-Verbunds oder ''."""
    uid = nas_cfg()["uuid"]
    if not uid:
        return ""
    try:
        names = sorted(n for n in os.listdir("/sys/block") if re.fullmatch(r"md\d+", n))
    except OSError:
        return ""
    for n in names:
        rc, out, _ = run(["mdadm", "--detail", "--export", "/dev/" + n], timeout=15)
        m = re.search(r"MD_UUID=(\S+)", out)
        if rc == 0 and m and m.group(1).replace(":", "").lower() == uid:
            return n
    return ""


def _md_read(md, name):
    return _read(f"/sys/block/{md}/md/{name}").strip()


def nas_members(md):
    """Die Platten im Verbund -> [{part, disk, state}]. state: ok, aufbau (wird gerade gefüllt), reserve, defekt"""
    out = []
    base = f"/sys/block/{md}/md"
    try:
        entries = sorted(n for n in os.listdir(base) if n.startswith("dev-"))
    except OSError:
        return out
    for e in entries:
        part = e[4:]
        st = _read(f"{base}/{e}/state").strip().split(",")
        slot = _read(f"{base}/{e}/slot").strip()
        disk = _disk_of_blk(part)
        rep = (nas_cfg().get("replacing") or {}).get("old")
        k = ("ersetzt" if rep == disk else "defekt") if "faulty" in st else "ersetzen" if "want_replacement" in st else "reserve" if "spare" in st and slot in ("none", "") else "ok" if "in_sync" in st else "aufbau"
        out.append({"part": part, "disk": disk, "state": k})
    return out


def nas_member_disks():
    md = nas_md() if nas_cfg()["uuid"] else ""
    return {m["disk"] for m in nas_members(md)} if md else set()


def md_status(md):
    n = _md_read(md, "raid_disks")
    sync, comp = _md_read(md, "sync_action"), _md_read(md, "sync_completed")
    pct, eta, speed = None, None, 0
    m = re.match(r"(\d+)\s*/\s*(\d+)", comp)
    if sync in ("recover", "resync") and m and int(m.group(2)):
        pct = round(int(m.group(1)) * 100 / int(m.group(2)), 1)
        sp_s = _md_read(md, "sync_speed")                              # KiB pro Sekunde
        speed = int(sp_s) if sp_s.isdigit() else 0
        if speed > 0:
            eta = int((int(m.group(2)) - int(m.group(1))) / 2 / speed)   # Sektoren à 512 Byte -> KiB -> Sekunden
    return {"eta": eta, "speed": speed, "md": md, "level": _md_read(md, "level"), "raid_disks": int(n) if n.isdigit() else 2,
            "degraded": int(_md_read(md, "degraded") or 0) if _md_read(md, "degraded").isdigit() else 0,
            "sync": sync, "pct": pct, "state": _md_read(md, "array_state")}


def nas_forbidden(node, sysd, bdisk, swaps):
    """Grund, warum eine Platte nie zum NAS gehören darf (lsblk-Eintrag der ganzen Platte), sonst ''."""
    name = node.get("name", "")
    if str(node.get("rm")) in ("1", "True", "true") and str(node.get("rota")) not in ("1", "True", "true") and int(node.get("size") or 0) < 128 * 1024 ** 3:
        return "USB-Stick (wechselbarer Datenträger)"
    if name == sysd:
        return "System-Platte"
    if bdisk and name == bdisk:
        return "Backup-Platte"
    for c in _walk(node):
        mp = c.get("mountpoint") or ""
        if mp == NAS_MP:
            continue
        if mp and (mp == "/mnt/backup" or mp.startswith("/mnt/backup")):
            return "Backup-Platte"
        if mp:
            return f"wird benutzt ({mp})"
        if c.get("path") in swaps:
            return "Auslagerung (Swap)"
        if (c is not node and c.get("type") in ("lvm", "crypt")) or str(c.get("type", "")).startswith("raid"):
            return "gehört zu LVM, RAID oder Verschlüsselung"
    return ""


def nas_scan():
    """Alle SATA-Anschlüsse mit der Platte daran, was sie ist und ob sie zum NAS gehören darf."""
    nodes = {d["name"]: d for d in _lsblk() if d.get("type") == "disk"}
    swaps, sysd = _swap_devs(), system_disk_name()
    with cfg_lock:
        tgt = CFG.get("target") or ""
    bdisk = disk_of_path(tgt) if tgt and os.path.isdir(tgt) else None
    md = nas_md()
    mem = {m["disk"]: m for m in nas_members(md)} if md else {}
    cfg = nas_cfg()
    serial = {}
    rc, out, _ = run(["lsblk", "-dn", "-o", "NAME,SERIAL"], timeout=15)
    for ln in out.splitlines():
        p = ln.split(None, 1)
        if len(p) == 2:
            serial[p[0]] = p[1].strip()
    res, seen = [], set()
    for port, devs in all_ports().items():
        seen.add(port)
        ent = {"port": port, "selected": port in cfg["ports"], "dev": "", "extra": len(devs) > 1, "kind": kind_of_port(port), "label": port_label(port)}
        if len(devs) == 1 and devs[0] in nodes:
            d = nodes[devs[0]]
            ent.update(dev=d["name"], model=(d.get("model") or "").strip(), size=int(d.get("size") or 0), serial=serial.get(d["name"], ""),
                       rota=str(d.get("rota")) in ("1", "True", "true"))
            if d["name"] in mem:
                ent.update(role="member", mstate=mem[d["name"]]["state"], reason="")
            else:
                parts = [c for c in _walk(d) if c is not d]
                ent.update(role="free", reason=nas_forbidden(d, sysd, bdisk, swaps), empty=not parts and not d.get("fstype"),
                           contents=[f"{c.get('name')} ({c.get('fstype') or 'ohne Dateisystem'})" for c in parts][:4])
            ent["asleep"] = bool(ent["rota"] and hdd_inferred_asleep(d["name"]))
        elif len(devs) > 1:
            ent.update(role="free", reason="Mehrere Platten an einem Anschluss (Port-Multiplier) werden nicht unterstützt")
        res.append(ent)
    for port in cfg["ports"]:                                          # ein gewählter USB-/Thunderbolt-Anschluss, an dem gerade nichts steckt, bleibt in der Liste (sonst könnte man ihn nicht mehr abwählen)
        if port not in seen:
            res.append({"port": port, "selected": True, "dev": "", "extra": False, "kind": kind_of_port(port), "label": port_label(port), "missing": True})
    return res, md, mem


def _smb_sections(txt):
    return [s.strip().lower() for s in re.findall(r"^\s*\[([^\]]+)\]", txt, re.M)]


def nas_ensure_private():
    """Jeder NAS-Benutzer hat einen eigenen, privaten Ordner (/srv/nas/privat/<name>): Nur er selbst kommt hinein, kein anderer NAS-Benutzer."""
    if not os.path.ismount(NAS_MP):
        return 0
    base = f"{NAS_MP}/privat"
    try:
        os.makedirs(base, exist_ok=True)
        os.chmod(base, 0o755)
    except OSError:
        return 0
    n = 0
    for u in nas_cfg()["users"]:
        p = f"{base}/{u}"
        try:
            if os.path.islink(p):
                continue
            os.makedirs(p, exist_ok=True)
            pw = pwd.getpwnam(u)
            os.chown(p, pw.pw_uid, pw.pw_gid)
            os.chmod(p, 0o700)
            n += 1
        except (OSError, KeyError):
            continue
    return n


NAS_USAGE = {"t": 0.0, "users": {}, "private": {}, "other": 0, "scanning": False, "err": ""}


def _usage_path():
    return os.path.join(DATA, "nas_usage.json")


def nas_usage_load():
    try:
        with open(_usage_path()) as f:
            j = json.load(f)
        NAS_USAGE.update(t=float(j.get("t", 0)), users=dict(j.get("users") or {}), private=dict(j.get("private") or {}), other=int(j.get("other", 0)))
    except (OSError, ValueError, TypeError):
        pass


def _nas_find_sums(path):
    """Belegter Platz pro Besitzer (Benutzer-Nr.) unter einem Ordner, in Byte (wirklich belegte Blöcke). Läuft mit niedrigster Priorität."""
    pre = (["ionice", "-c", "3"] if shutil.which("ionice") else []) + (["nice", "-n", "19"] if shutil.which("nice") else [])
    p = subprocess.Popen(pre + ["find", path, "-xdev", "-type", "f", "-printf", "%U %b\n"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    tot = {}
    for ln in p.stdout:
        a = ln.split()
        if len(a) == 2 and a[0].isdigit() and a[1].isdigit():
            tot[int(a[0])] = tot.get(int(a[0]), 0) + int(a[1]) * 512
    p.wait()
    return tot


def nas_usage_scan():
    """Zählt, wie viel Platz jeder NAS-Benutzer belegt (alle Dateien, die ihm gehören). Das liest alle Dateinamen der Platten, deshalb nur auf Knopfdruck oder wenn die Platten sowieso laufen."""
    if NAS_USAGE["scanning"] or not os.path.ismount(NAS_MP):
        return False
    NAS_USAGE["scanning"] = True
    try:
        allu = _nas_find_sums(NAS_MP)
        priv = _nas_find_sums(f"{NAS_MP}/privat") if os.path.isdir(f"{NAS_MP}/privat") else {}
        names = {}
        for u in nas_cfg()["users"]:
            try:
                names[pwd.getpwnam(u).pw_uid] = u
            except KeyError:
                pass
        users, other = {}, 0
        for uid, b in allu.items():
            if uid in names:
                users[names[uid]] = b
            else:
                other += b
        NAS_USAGE.update(t=time.time(), users=users, private={names[u]: b for u, b in priv.items() if u in names}, other=other, err="")
        try:
            tmp = _usage_path() + ".tmp"
            with open(tmp, "w") as f:
                json.dump({k: NAS_USAGE[k] for k in ("t", "users", "private", "other")}, f)
            os.replace(tmp, _usage_path())
        except OSError:
            pass
        return True
    except Exception as e:
        NAS_USAGE["err"] = f"{type(e).__name__}: {e}"
        return False
    finally:
        NAS_USAGE["scanning"] = False


def nas_usage_view():
    users = nas_cfg()["users"]
    rows = []
    for u in users:
        t, p = int(NAS_USAGE["users"].get(u, 0)), int(NAS_USAGE["private"].get(u, 0))
        rows.append({"name": u, "total": t, "private": min(p, t), "shared": max(0, t - p)})
    rows.sort(key=lambda x: -x["total"])
    return {"t": int(NAS_USAGE["t"]) if NAS_USAGE["t"] else None, "scanning": NAS_USAGE["scanning"], "users": rows, "other": int(NAS_USAGE["other"]), "err": NAS_USAGE["err"]}


def api_nas_usage_scan(req):
    if NAS_USAGE["scanning"]:
        raise ApiError("Die Belegung wird gerade berechnet.")
    if not os.path.ismount(NAS_MP):
        raise ApiError("Der NAS-Speicher ist nicht eingebunden.")
    threading.Thread(target=nas_usage_scan, daemon=True).start()
    audit(req.user, "NAS: Belegung pro Benutzer wird berechnet")
    return {"ok": True}


def nas_part_kib(part):
    """Größe einer Partition in KiB."""
    try:
        return int(_read(f"/sys/class/block/{part}/size").strip() or 0) // 2
    except ValueError:
        return 0


def nas_offset_kib(md, part):
    try:
        return int(_read(f"/sys/block/{md}/md/dev-{part}/offset").strip() or 0) // 2
    except ValueError:
        return 0


def nas_capacity(md, mem):
    """-> (jetzt genutzte Größe pro Platte in KiB, mögliche Größe pro Platte in KiB). Möglich ist so viel wie die kleinste aktive Platte hergibt."""
    try:
        comp = int(_md_read(md, "component_size") or 0)
    except ValueError:
        comp = 0
    act = [m for m in mem if m["state"] in ("ok", "aufbau")]
    pots = [nas_part_kib(m["part"]) - nas_offset_kib(md, m["part"]) - 8192 for m in act]
    return comp, (min(pots) if pots and all(x > 0 for x in pots) else 0)


def nas_grow_try(force=False):
    """Haben ALLE Platten im Verbund mehr Platz als der Verbund nutzt (nach dem Austausch gegen größere), wird der Verbund und das Dateisystem automatisch vergrößert.
    Das passiert nur, wenn alles gesund und ruhig ist: kein Ausfall, kein Abgleich, kein Austausch."""
    with NAS_LOCK:
        cfg = nas_cfg()
        md = nas_md()
        if not md or not os.path.ismount(NAS_MP) or cfg.get("replacing") or not shutil.which("mdadm") or not shutil.which("resize2fs"):
            return None
        ms = md_status(md)
        mem = nas_members(md)
        if ms["sync"] not in ("idle", "") or any(m["state"] in ("aufbau", "defekt", "ersetzen") for m in mem):
            return None
        if ms["level"] != "raid1" and ms["degraded"]:                 # ein Spiegel mit einer Platte ist „degraded“, soll aber auch wachsen dürfen
            return None
        comp, pot = nas_capacity(md, mem)
        if not comp or pot <= comp * 1.02 or pot - comp < 1048576:   # mindestens 2 % und 1 GiB mehr, sonst lohnt es nicht
            return None
        if not force and time.time() < (cfg.get("grow") or {}).get("next", 0):
            return None
        if not run_lock.acquire(blocking=False):
            return None
        NAS_STATE["busy"] = "Der Speicher wird gerade vergrößert. Das kann eine Weile dauern, das NAS bleibt nutzbar."
        try:
            blog(f"NAS: Der Verbund wird von {fmtsize(comp * 1024)} auf {fmtsize(pot * 1024)} pro Platte vergrößert …")
            rc, out, err = run(["mdadm", "--grow", "/dev/" + md, "--size=max"], timeout=180)
            if rc != 0:
                res = {"t": int(time.time()), "ok": False, "msg": "Vergrößern des Verbunds: " + (err or out).strip()[-160:], "next": time.time() + 6 * 3600}
            else:
                time.sleep(2)
                rc2, out2, err2 = run(["resize2fs", "/dev/" + md], timeout=3600)
                comp2 = int(_md_read(md, "component_size") or comp)
                if rc2 != 0:
                    res = {"t": int(time.time()), "ok": False, "msg": "Vergrößern des Dateisystems: " + (err2 or out2).strip()[-160:], "next": time.time() + 6 * 3600}
                else:
                    res = {"t": int(time.time()), "ok": True, "from": comp * 1024, "to": comp2 * 1024, "msg": "", "next": 0}
            with cfg_lock:
                cfg["grow"] = res
                save_config()
        finally:
            NAS_STATE["busy"] = ""
            run_lock.release()
    if res["ok"]:
        audit("system", f"NAS vergrößert: pro Platte {fmtsize(res['from'])} -> {fmtsize(res['to'])}")
        notify("disk", f"✅ NAS: Der Speicher ist gewachsen (pro Platte jetzt {fmtsize(res['to'])}). Das Auffüllen der neuen Fläche läuft im Hintergrund.", key="nas-grow", min_gap=60)
    else:
        audit("system", "NAS konnte nicht vergrößert werden: " + res["msg"])
        notify("disk", "⚠️ NAS: Das automatische Vergrößern hat nicht geklappt: " + res["msg"], key="nas-growfail", min_gap=3600)
    return res


def api_nas_replace(req):
    """Eine gesunde Platte im laufenden Betrieb durch eine neue (zuvor als Reserve übernommene) ersetzen. Der Verbund bleibt dabei die ganze Zeit vollständig (mdadm --replace)."""
    old, new = str(req.body.get("old") or ""), str(req.body.get("new") or "")
    if not re.fullmatch(r"[a-z0-9]+", old) or not re.fullmatch(r"[a-z0-9]+", new) or old == new:
        raise ApiError("Ungültige Platten.")
    _nas_need_tools()
    with NAS_LOCK:
        md = nas_md()
        if not md:
            raise ApiError("Es gibt noch keinen NAS-Speicher.")
        ms, mem = md_status(md), nas_members(md)
        if nas_cfg().get("replacing"):
            raise ApiError("Es läuft schon ein Austausch. Bitte warte, bis er fertig ist.")
        if ms["degraded"] or ms["sync"] not in ("idle", ""):
            raise ApiError("Der Verbund ist gerade nicht vollständig oder baut sich noch auf. Ein Austausch geht erst, wenn alles fertig ist.")
        mo = next((m for m in mem if m["disk"] == old and m["state"] == "ok"), None)
        mn = next((m for m in mem if m["disk"] == new and m["state"] == "reserve"), None)
        if not mo:
            raise ApiError(f"{old} ist keine gesunde Platte im Verbund.")
        if not mn:
            raise ApiError(f"{new} ist keine Reserve-Platte. Stecke die neue Platte an einen NAS-Anschluss und übernimm sie zuerst als Reserve.")
        if nas_part_kib(mn["part"]) - nas_offset_kib(md, mn["part"]) < int(_md_read(md, "component_size") or 0):
            raise ApiError(f"Die neue Platte {new} ist kleiner als der Platz, den der Verbund pro Platte nutzt. Nimm eine gleich große oder größere.")
        rc, out, err = run(["mdadm", "/dev/" + md, "--replace", "/dev/" + mo["part"], "--with", "/dev/" + mn["part"]], timeout=60)
        if rc != 0:
            raise ApiError("Der Austausch konnte nicht gestartet werden: " + (err or out).strip()[-150:])
        with cfg_lock:
            nas_cfg()["replacing"] = {"old": old, "new": new, "t": int(time.time())}
            save_config()
    audit(req.user, f"NAS: Platte {old} wird durch {new} ersetzt")
    return {"ok": True}


def api_nas_remove(req):
    """Bei einem Spiegel mit zwei gesunden Platten eine davon herausnehmen (zum Beispiel die kleine alte, nachdem die große neue fertig abgeglichen ist)."""
    dev = str(req.body.get("dev") or "")
    if not re.fullmatch(r"[a-z0-9]+", dev):
        raise ApiError("Ungültige Platte.")
    _nas_need_tools()
    with NAS_LOCK:
        md = nas_md()
        if not md:
            raise ApiError("Es gibt noch keinen NAS-Speicher.")
        ms, mem = md_status(md), nas_members(md)
        if ms["level"] != "raid1":
            raise ApiError("Das geht nur bei einem Spiegel. Bei RAID 5 tauschst du eine Platte mit „Ersetzen“ aus.")
        good = [m for m in mem if m["state"] == "ok"]
        mo = next((m for m in good if m["disk"] == dev), None)
        if not mo:
            raise ApiError(f"{dev} ist keine gesunde Platte im Verbund.")
        if len(good) < 2 or ms["sync"] not in ("idle", ""):
            raise ApiError("Es muss noch eine zweite gesunde Platte fertig abgeglichen da sein. Sonst wären deine Daten nicht mehr gesichert.")
        for cmd in (["--fail"], ["--remove"]):
            rc, out, err = run(["mdadm", "--manage", "/dev/" + md] + cmd + ["/dev/" + mo["part"]], timeout=60)
            if rc != 0:
                raise ApiError("Die Platte konnte nicht herausgenommen werden: " + (err or out).strip()[-150:])
    audit(req.user, f"NAS: Platte {dev} aus dem Spiegel genommen")
    return {"ok": True}


def nas_readd_try(ports):
    """Eine Platte des Verbunds war kurz weg (typisch bei USB: Kabel, Strom, Standby) und ist wieder da. Erkennt das ServerPanel an der Kennung auf der Platte, dass sie zu diesem Verbund gehört,
    nimmt es sie wieder auf. Dank der Änderungsliste (Bitmap) werden nur die Unterschiede nachgezogen, nicht die ganze Platte. Es wird nichts gelöscht."""
    md = nas_md()
    if not md or not shutil.which("mdadm"):
        return False
    uid = nas_cfg()["uuid"]
    tried = NAS_STATE["readd"]
    cands = [p["dev"] for p in ports if p.get("role") == "free" and p.get("dev") and p.get("selected") and not p.get("reason")]
    tried[:] = [d for d in tried if d in cands]
    for dev in cands:
        if dev in tried:
            continue
        tried.append(dev)
        part = "/dev/" + (f"{dev}p1" if dev[-1].isdigit() else f"{dev}1")
        rc, out, _ = run(["mdadm", "--examine", "--export", part], timeout=30)
        m = re.search(r"MD_UUID=(\S+)", out)
        if rc != 0 or not m or m.group(1).replace(":", "").lower() != uid:
            continue
        rc, out, err = run(["mdadm", "--manage", "/dev/" + md, "--re-add", part], timeout=60)
        if rc == 0:
            audit("system", f"NAS: Platte {dev} war kurz weg und wurde wieder aufgenommen")
            notify("disk", f"✅ NAS: Die Platte {dev} war kurz weg und ist wieder im Verbund. Es werden nur die Unterschiede nachgezogen.", key="nas-readd", min_gap=60)
            return True
    return False


def nas_replace_finish():
    """Ist ein Austausch fertig, wird die alte Platte aus dem Verbund entfernt. Danach darf man sie abziehen."""
    rep = nas_cfg().get("replacing")
    if not rep:
        return
    md = nas_md()
    if not md:
        return
    mem, ms = nas_members(md), md_status(md)
    old = next((m for m in mem if m["disk"] == rep["old"]), None)
    if old is None or time.time() - rep.get("t", 0) > 7 * 86400:
        done = True
    elif old["state"] == "ersetzt" and ms["sync"] in ("idle", ""):
        run(["mdadm", "--manage", "/dev/" + md, "--remove", "failed"], timeout=60)
        done = True
        notify("disk", f"✅ NAS: Der Austausch ist fertig. Die alte Platte {rep['old']} kann jetzt abgezogen werden. Ist die neue größer, wächst der Speicher von selbst.", key="nas-repl", min_gap=60)
        audit("system", f"NAS: Austausch fertig, alte Platte {rep['old']} aus dem Verbund entfernt")
    else:
        done = False
    if done:
        with cfg_lock:
            nas_cfg()["replacing"] = None
            save_config()


def nas_samba_state():
    return run(["systemctl", "is-active", "smbd"], timeout=10)[1].strip()


def nas_state():
    """Zustand des NAS. Läuft gerade eine lange Arbeit (Einrichten, Formatieren, Vergrößern), wartet die Seite nicht ewig, sondern bekommt den letzten bekannten Stand mit dem Hinweis „busy“."""
    if not NAS_LOCK.acquire(timeout=3):
        last = NAS_STATE.get("last")
        return dict(last or {}, busy=NAS_STATE.get("busy") or "Das NAS wird gerade bearbeitet. Das kann dauern.")
    try:
        st = _nas_state_locked()
    finally:
        NAS_LOCK.release()
    NAS_STATE["last"] = st
    return st


def _nas_state_locked():
    ports, md, mem = nas_scan()
    cfg = nas_cfg()
    pool = None
    if md:
        pool = md_status(md)
        pool["members"] = [{"disk": m["disk"], "state": m["state"]} for m in mem.values()]
        pool["mounted"] = os.path.ismount(NAS_MP)
        comp, pot = nas_capacity(md, list(mem.values()))
        pool["capacity"] = {"now": comp * 1024, "possible": pot * 1024, "will_grow": bool(comp and pot > comp * 1.02 and pot - comp >= 1048576), "last": nas_cfg().get("grow"),
                            "replacing": nas_cfg().get("replacing")}
        try:
            s = os.statvfs(NAS_MP) if pool["mounted"] else None
            pool["total"], pool["free"] = (s.f_blocks * s.f_frsize, s.f_bavail * s.f_frsize) if s else (0, 0)
        except OSError:
            pool["total"] = pool["free"] = 0
    pkgs = {"samba": bool(shutil.which("smbd")), "mdadm": bool(shutil.which("mdadm")), "hdparm": bool(shutil.which("hdparm"))}
    cand = [p["dev"] for p in ports if p["selected"] and p.get("role") == "free" and not p.get("reason") and p["dev"]]
    return {"pkgs": pkgs, "install": NAS_STATE["install"], "install_err": NAS_STATE["install_err"], "ports": ports, "pool": pool, "candidates": cand,
            "users": list(cfg["users"]), "usage": nas_usage_view(), "shares": [dict(s) for s in cfg["shares"]], "spin": cfg["spin"], "smb": nas_samba_state() if pkgs["samba"] else "",
            "lan": NAS_LAN, "mount": NAS_MP, "spin_fail": list(NAS_STATE.get("spin_fail", [])), "busy": ""}


