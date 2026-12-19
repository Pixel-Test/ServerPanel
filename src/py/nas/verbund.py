# Datei: py/nas/verbund.py
# NAS, Anschlüsse, Verbund, Ruhemodus: Platten zusammenfassen, vorbereiten und schlafen legen.

# ---------------------------------------------------------------- NAS: Anschlüsse, Verbund, Ruhemodus
def api_nas_ports(req):
    want = req.body.get("ports")
    if not isinstance(want, list):
        raise ApiError("Ungültige Angaben.")
    with NAS_LOCK:
        ports, md, mem = nas_scan()
        byp = {p["port"]: p for p in ports}
        want = [p for p in dict.fromkeys(x for x in want if isinstance(x, str)) if p in byp]
        for p in want:
            e = byp[p]
            if p not in nas_cfg()["ports"] and e.get("dev") and e.get("role") != "member" and e.get("reason"):
                raise ApiError(f"Anschluss {p}: Dort hängt {e['dev']} ({e['reason']}). Der darf nicht zum NAS gehören.")
        for p in nas_cfg()["ports"]:
            if p not in want and byp.get(p, {}).get("role") == "member":
                raise ApiError(f"Am Anschluss {p} hängt eine Platte des NAS-Speichers. Den Anschluss kann ich nicht freigeben.")
        cfg = nas_cfg()
        with cfg_lock:
            cfg["ports"] = want
            save_config()
    audit(req.user, "NAS-Anschlüsse: " + (", ".join(want) or "keine"))
    return {"ok": True}


def nas_spin_apply(devs):
    m = nas_cfg()["spin"]
    NAS_STATE["spin_fail"] = [x for x in NAS_STATE.get("spin_fail", []) if x not in devs]
    for d in devs:
        if is_rotational(d):
            spin_set(d, m)
            if shutil.which("hdparm"):
                rc = hdparm("-S", str(spin_code(m)), "/dev/" + d)[0]
                if rc != 0 and m:
                    NAS_STATE["spin_fail"].append(d)                   # typisch bei USB-Gehäusen: Sie reichen den Ruhemodus-Befehl nicht an die Platte weiter


def api_nas_spin(req):
    try:
        m = int(req.body.get("minutes"))
    except (TypeError, ValueError):
        raise ApiError("Ungültige Angabe.")
    if m not in NAS_SPIN_CHOICES:
        raise ApiError("Diese Zeit gibt es nicht.")
    cfg = nas_cfg()
    with cfg_lock:
        cfg["spin"] = m
        save_config()
    nas_spin_apply(nas_member_disks())
    audit(req.user, f"NAS-Platten gehen nach {m} Minuten ohne Zugriff schlafen" if m else "NAS-Ruhemodus ausgeschaltet")
    return {"ok": True}


def _nas_prepare_disk(dev, label):
    """Löscht die Platte und legt eine einzige Partition für den Verbund an. -> Partitionspfad"""
    path = "/dev/" + dev
    rc, out, err = run(["wipefs", "-a", "-f", path], timeout=60)
    if rc != 0:
        raise ApiError(f"Die alte Kennung von {dev} konnte nicht entfernt werden: " + (err or out).strip()[-120:])
    name = write_gpt(path, label)
    part = _wait_part(name)
    run(["mdadm", "--zero-superblock", "--force", part], timeout=30)       # Reste eines alten Verbunds, die genau an der gleichen Stelle liegen könnten
    run(["wipefs", "-a", "-f", part], timeout=60)
    return part


def _nas_check_disk(dev, ports, confirm):
    """Prüft frisch, ob diese Platte jetzt wirklich zum NAS gehören darf. -> Eintrag aus nas_scan"""
    e = next((p for p in ports if p["dev"] == dev), None)
    if not e or not e["selected"]:
        raise ApiError(f"Die Platte {dev} hängt nicht an einem NAS-Anschluss.")
    if e.get("role") == "member":
        raise ApiError(f"{dev} gehört schon zum NAS-Speicher.")
    if e.get("reason"):
        raise ApiError(f"{dev} darf nicht verwendet werden: {e['reason']}.")
    if not e.get("empty") and confirm != dev:
        raise ApiError(f"Auf {dev} sind schon Daten. Zur Sicherheit: Bitte tippe den Namen {dev} ein, um das Löschen zu bestätigen.")
    return e


def _nas_need_tools():
    for t in ("mdadm", "mkfs.ext4", "wipefs", "smbd"):
        if not shutil.which(t):
            raise ApiError("Es fehlen noch Programme. Bitte oben auf „Programme installieren“ klicken.")


def _nas_fstab(uid):
    """Trägt den NAS-Speicher in /etc/fstab ein. Steht dort schon eine Zeile für den NAS-Ordner (altes NAS), wird sie auskommentiert und durch die neue ersetzt."""
    line = f"UUID={uid} {NAS_MP} ext4 defaults,noatime,nofail,x-systemd.device-timeout=15s 0 2\n"
    cur = _read("/etc/fstab")
    keep = []
    for l in cur.splitlines():
        f = l.split()
        if len(f) > 1 and not l.lstrip().startswith("#") and f[1] == NAS_MP:
            if f[0] == "UUID=" + uid:
                return                                                     # schon richtig eingetragen
            keep.append("# vom ServerPanel ersetzt (altes NAS): " + l)
        else:
            keep.append(l)
    try:
        shutil.copy2("/etc/fstab", "/etc/fstab.serverpanel-bak")
    except OSError:
        pass
    txt = "\n".join(keep) + ("\n" if keep else "")
    txt += "# vom ServerPanel eingerichteter NAS-Speicher\n" + line
    tmp = "/etc/fstab.serverpanel-neu"
    with open(tmp, "w") as f:
        f.write(txt)
    try:
        os.chmod(tmp, 0o644)
        os.replace(tmp, "/etc/fstab")
    except OSError:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise ApiError("Die Datei /etc/fstab konnte nicht geschrieben werden.")
    run(["systemctl", "daemon-reload"], timeout=30)


def _nas_mdconf(md):
    rc, out, _ = run(["mdadm", "--detail", "--scan", "/dev/" + md], timeout=20)
    line = next((l for l in out.splitlines() if l.startswith("ARRAY")), "")
    conf = "/etc/mdadm/mdadm.conf"
    if line and os.path.isdir("/etc/mdadm"):
        cur = _read(conf)
        u = re.search(r"UUID=(\S+)", line)
        if not u or u.group(1) not in cur:
            with open(conf, "a") as f:
                f.write(("" if cur.endswith("\n") or not cur else "\n") + "# vom ServerPanel (NAS)\n" + line + "\n")


def _nas_find_md(part):
    """Wartet, bis der neue Verbund da ist, und gibt seinen Namen (md127) zurück."""
    for _ in range(40):
        md = next((n for n in os.listdir("/sys/block") if re.fullmatch(r"md\d+", n) and os.path.isdir(f"/sys/block/{n}/md/dev-{os.path.basename(part)}")), "")
        if md:
            return md
        time.sleep(0.25)
    return ""


def api_nas_create(req):
    b = req.body
    devs = b.get("devs")
    level = b.get("level") or "raid1"
    confirm = b.get("confirm") or []
    if level not in ("raid1", "raid5"):
        raise ApiError("Diese RAID-Art gibt es nicht.")
    lo, hi = (1, 2) if level == "raid1" else (3, 6)
    if not isinstance(devs, list) or not lo <= len(devs) <= hi or len(set(devs)) != len(devs) or not all(isinstance(d, str) and re.fullmatch(r"[a-z0-9]+", d) for d in devs):
        raise ApiError("Bitte wähle eine oder zwei Platten." if level == "raid1" else "Für RAID 5 brauchst du drei bis sechs Platten.")
    if not isinstance(confirm, list):
        raise ApiError("Ungültige Angaben.")
    _nas_need_tools()
    if not run_lock.acquire(blocking=False):
        raise ApiError("Es läuft gerade ein Backup oder eine Wiederherstellung. Bitte später noch einmal.")
    made = {"parts": [], "md": ""}
    try:
        with NAS_LOCK:
            if nas_cfg()["uuid"] and nas_md():
                raise ApiError("Es gibt schon einen NAS-Speicher.")
            if os.path.ismount(NAS_MP):
                raise ApiError(f"{NAS_MP} ist schon belegt.")
            if os.path.isdir(NAS_MP) and os.listdir(NAS_MP):
                raise ApiError(f"Der Ordner {NAS_MP} ist nicht leer. Seine Dateien würden unter dem neuen NAS-Speicher verschwinden. Bitte räume ihn zuerst auf.")
            ports, _, _ = nas_scan()
            for d in devs:
                _nas_check_disk(d, ports, d if d in confirm else "")
            NAS_STATE["busy"] = "Der NAS-Speicher wird gerade eingerichtet. Das kann bei großen Platten lange dauern."
            try:
                md = _nas_create_locked(devs, level, made)
            except BaseException:
                _nas_create_undo(made)                               # halb fertigen Verbund wieder abbauen, damit man es noch einmal versuchen kann
                raise
            finally:
                NAS_STATE["busy"] = ""
    finally:
        run_lock.release()
    audit(req.user, f"NAS-Speicher eingerichtet auf {', '.join(devs)} ({'RAID 5' if level == 'raid5' else 'gespiegelt' if len(devs) == 2 else 'eine Platte, Spiegel später möglich'})")
    return {"ok": True, "md": md}


def _nas_create_undo(made):
    """Nach einem Fehler beim Einrichten: Einbindung lösen, Verbund stoppen und seine Kennung von den neuen Partitionen löschen. Die Platten sind dann wieder frei (und leer)."""
    try:
        if os.path.ismount(NAS_MP):
            run(["umount", NAS_MP], timeout=60)
        if made.get("md"):
            run(["mdadm", "--stop", "/dev/" + made["md"]], timeout=60)
        for part in made.get("parts", []):
            run(["mdadm", "--zero-superblock", "--force", part], timeout=30)
        with cfg_lock:
            if nas_cfg().get("uuid") and not nas_md():
                nas_cfg()["uuid"] = ""
                nas_cfg()["single"] = False
                save_config()
    except Exception:
        pass


def _nas_create_locked(devs, level, made):
    parts = []
    for d in devs:
        blog(f"NAS: Platte {d} wird vorbereitet …")
        parts.append(_nas_prepare_disk(d, "nas"))
    made["parts"] = parts
    n = 2 if level == "raid1" else len(parts)
    cmd = ["mdadm", "--create", "/dev/md/serverpanel-nas", "--run", "--metadata=1.2", "--level=" + level[4:], f"--raid-devices={n}", "--bitmap=internal", "--name=nas"] + parts + (["missing"] if len(parts) < n else [])
    rc, out, err = run(cmd, timeout=120)
    if rc != 0:
        raise ApiError("Der Verbund konnte nicht angelegt werden: " + (err or out).strip()[-150:])
    md = _nas_find_md(parts[0])
    made["md"] = md
    if not md:
        raise ApiError("Der Verbund ist nicht aufgetaucht. Bitte starte den Server neu und versuche es noch einmal.")
    uid = (re.search(r"MD_UUID=(\S+)", run(["mdadm", "--detail", "--export", "/dev/" + md], timeout=15)[1]) or [None, ""])[1].replace(":", "").lower()
    if not uid:
        raise ApiError("Die Kennung des Verbunds konnte nicht gelesen werden.")
    rc, out, err = run(["mkfs.ext4", "-F", "-q", "-m", "1", "-L", "nas", "/dev/" + md], timeout=3600)
    if rc != 0:
        raise ApiError("Formatieren hat nicht geklappt: " + (err or out).strip()[-150:])
    os.makedirs(NAS_MP, exist_ok=True)
    run(["chattr", "+i", NAS_MP], timeout=10)                 # solange nichts eingebunden ist, kann niemand versehentlich auf die System-Platte schreiben
    rc, out, err = run(["mount", "-o", "noatime", "/dev/" + md, NAS_MP], timeout=60)
    if rc != 0:
        raise ApiError("Einbinden hat nicht geklappt: " + (err or out).strip()[-150:])
    os.chmod(NAS_MP, 0o755)
    fsu = run(["blkid", "-s", "UUID", "-o", "value", "/dev/" + md], timeout=20)[1].strip()
    if not fsu:
        raise ApiError("Die Kennung des Dateisystems konnte nicht gelesen werden. Bitte versuche es noch einmal.")
    _nas_fstab(fsu)
    cfg = nas_cfg()
    with cfg_lock:
        cfg["uuid"] = uid
        cfg["single"] = level == "raid1" and len(parts) == 1
        save_config()
    made["parts"], made["md"] = [], ""                        # ab hier ist alles eingerichtet: nichts mehr abbauen
    _nas_mdconf(md)
    nas_spin_apply({_disk_of_blk(os.path.basename(p)) for p in parts})
    try:
        updatedb_protect(True, NAS_MP)
    except Exception:
        pass
    nas_ensure_private()
    try:
        nas_write_samba()
    except ApiError:
        pass
    return md


def api_nas_add(req):
    dev, confirm = str(req.body.get("dev") or ""), str(req.body.get("confirm") or "")
    if not re.fullmatch(r"[a-z0-9]+", dev):
        raise ApiError("Ungültige Platte.")
    _nas_need_tools()
    if not run_lock.acquire(blocking=False):
        raise ApiError("Es läuft gerade ein Backup oder eine Wiederherstellung. Bitte später noch einmal.")
    try:
        with NAS_LOCK:
            md = nas_md()
            if not md:
                raise ApiError("Es gibt noch keinen NAS-Speicher.")
            ports, _, _ = nas_scan()
            e = _nas_check_disk(dev, ports, confirm)
            mem = nas_members(md)
            have = [m for m in mem if m["state"] in ("ok", "aufbau")]
            ms = md_status(md)
            if ms["level"] == "raid5" and ms["degraded"] >= 2:
                raise ApiError("Bei RAID 5 sind zwei Platten weg. Der Verbund kann nicht mehr von selbst repariert werden. Bitte schalte den Server aus und lass die Platten dran. Hier darf ich nichts mehr verändern.")
            if not have:
                raise ApiError("Im Verbund ist keine gesunde Platte mehr. Hier darf ich nichts automatisch machen, bitte melde dich bei mir mit dem Fehler.")
            try:
                comp = int(_md_read(md, "component_size") or 0)          # KiB
            except ValueError:
                comp = 0
            if comp and (e["size"] // 1024) < comp:
                raise ApiError(f"Die neue Platte ({fmtsize(e['size'])}) ist kleiner als die Plattenhälfte im Verbund. Bitte nimm eine gleich große oder größere.")
            blog(f"NAS: Platte {dev} wird hinzugefügt …")
            NAS_STATE["busy"] = "Eine Platte wird gerade hinzugefügt."
            try:
                part = _nas_prepare_disk(dev, "nas")
            finally:
                NAS_STATE["busy"] = ""
            run(["mdadm", "--manage", "/dev/" + md, "--remove", "failed"], timeout=30)
            run(["mdadm", "--manage", "/dev/" + md, "--remove", "detached"], timeout=30)
            rc, out, err = run(["mdadm", "--manage", "/dev/" + md, "--add", part], timeout=60)
            if rc != 0:
                raise ApiError("Die Platte konnte nicht hinzugefügt werden: " + (err or out).strip()[-150:])
            with cfg_lock:
                nas_cfg()["single"] = False                          # ab jetzt zählt der Verbund als Spiegel und meldet Ausfälle
                save_config()
            nas_spin_apply([dev])
            _nas_mdconf(md)
    finally:
        run_lock.release()
    audit(req.user, f"NAS: Platte {dev} (Anschluss {e['port']}) zum Verbund hinzugefügt")
    NAS_STATE["alerts"].clear()
    return {"ok": True}


def api_nas(req):
    return nas_state()



_NAS_BRIEF = [0.0, None]


def nas_brief():
    """Kurzfassung des NAS für die Startseite (aus dem Zwischenspeicher, ohne eine Platte anzufassen). None, wenn es kein NAS gibt."""
    if not nas_cfg()["uuid"]:
        return None
    now = time.time()
    if _NAS_BRIEF[1] is not None and now - _NAS_BRIEF[0] < 10:
        return _NAS_BRIEF[1]
    out = {"mounted": os.path.ismount(NAS_MP), "total": 0, "free": 0, "level": "", "degraded": False, "pct": None, "usage": nas_usage_view(), "growing": False}
    try:
        if out["mounted"]:
            s_ = os.statvfs(NAS_MP)
            out["total"], out["free"] = s_.f_blocks * s_.f_frsize, s_.f_bavail * s_.f_frsize
    except OSError:
        pass
    md = NAS_MD_CACHE.get("md") if now - NAS_MD_CACHE.get("t", 0) < 30 else None
    if md is None:
        md = nas_md()
        NAS_MD_CACHE.update(md=md, t=now)
    if md:
        ms = md_status(md)
        out.update(level=ms["level"], degraded=ms["degraded"] > 0 and ms["level"] != "raid1" or any(m["state"] == "defekt" for m in nas_members(md)), pct=ms["pct"], eta=ms["eta"])
        g_ = nas_cfg().get("grow") or {}
        out["growing"] = bool(g_.get("ok") and now - g_.get("t", 0) < 7 * 86400 and ms["pct"] is not None)
    _NAS_BRIEF[0], _NAS_BRIEF[1] = now, out
    return out


NAS_MD_CACHE = {}


def nas_startup():
    """Einmal nach dem Start: private Ordner für alle NAS-Benutzer sicherstellen (auch für Benutzer aus älteren Versionen) und die Samba-Einstellungen auffrischen."""
    time.sleep(20)
    try:
        if nas_cfg()["users"] and os.path.ismount(NAS_MP):
            nas_ensure_private()
            cur = _read(NAS_SMB)
            if NAS_MARK.splitlines()[0] in cur and "[homes]" not in cur and shutil.which("smbd"):
                nas_write_samba()
    except Exception as e:
        audit("system", f"NAS-Start: {type(e).__name__}: {e}")


def nas_watcher():
    """Schaut ab und zu nach dem Verbund und meldet: Platte ausgefallen, neue Platte erkannt, Spiegel fertig."""
    while True:
        time.sleep(60)
        try:
            if not nas_cfg()["uuid"]:
                continue
            st, al = nas_state(), NAS_STATE["alerts"]
            if st.get("busy"):
                continue                                             # gerade wird eingerichtet oder vergrößert
            pool = st["pool"]
            if not pool:
                if "gone" not in al:
                    al["gone"] = 1
                    notify("disk", "🔴 Der NAS-Speicher ist nicht da. Sind die Platten angeschlossen?", key="nas-gone", min_gap=3600)
                continue
            al.pop("gone", None)
            nas_replace_finish()
            if pool["degraded"] > 0 or any(m["state"] == "defekt" for m in pool["members"]):
                nas_readd_try(st["ports"])
            nas_grow_try()
            if (time.time() - NAS_USAGE["t"] > 12 * 3600 and pool["mounted"] and not NAS_USAGE["scanning"]
                    and not any(p.get("asleep") for p in st["ports"] if p.get("role") == "member")):         # nur auffrischen, wenn die Platten sowieso laufen (sonst würden wir sie wecken)
                threading.Thread(target=nas_usage_scan, daemon=True).start()
            single = nas_cfg().get("single") and pool["level"] == "raid1" and not any(m["state"] == "defekt" for m in pool["members"])
            deg = (pool["degraded"] > 0 and not single) or any(m["state"] == "defekt" for m in pool["members"])
            if deg and "deg" not in al:
                al["deg"] = 1
                notify("disk", "🔴 NAS: Eine Platte im Verbund fehlt oder ist defekt. Die Daten sind noch da, aber nicht mehr gesichert. Stecke eine neue Platte an einen NAS-Anschluss und bestätige sie auf der Seite NAS.", key="nas-deg", min_gap=3600)
            if not deg and "deg" in al:
                al.pop("deg")
                al.pop("cand", None)
                notify("disk", "✅ NAS: Der Spiegel ist wieder vollständig.", key="nas-ok", min_gap=60)
            if deg and st["candidates"] and "cand" not in al:
                al["cand"] = 1
                notify("disk", f"🔵 NAS: Neue Platte {', '.join(st['candidates'])} erkannt. Auf der Seite NAS kannst du sie als Ersatz bestätigen.", key="nas-cand", min_gap=600)
        except Exception:
            pass


