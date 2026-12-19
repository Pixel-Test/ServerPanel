# Datei: py/ruhemodus.py
# Festplatten-Ruhemodus: drehende Platten nach Zeit in den Ruhezustand schicken (hdparm), Aufwecken und
# Zustandsanzeige.

# ---------------------------------------------------------------- Festplatten-Ruhemodus (HDD)
def hdparm(*args):
    return run(["hdparm", *args], timeout=30)


def is_rotational(dev):
    try:
        return open(f"/sys/block/{dev}/queue/rotational").read().strip() == "1"
    except OSError:
        return False


def disk_of_path(path):
    """Name der ganzen Festplatte (z.B. sda), auf der ein Ordner liegt."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    maj, mnr = os.major(st.st_dev), os.minor(st.st_dev)
    try:
        p = os.path.realpath(f"/sys/dev/block/{maj}:{mnr}")
        return os.path.basename(os.path.dirname(p)) if os.path.exists(os.path.join(p, "partition")) else os.path.basename(p)
    except OSError:
        return None


def spin_code(minutes):
    m = int(minutes)
    if m <= 0:
        return 0
    return m * 12 if m <= 20 else 240 + min(11, -(-m // 30))


def eff_minutes(dev, m):
    """Automatik (-1): Backup-Festplatte nach 2 Minuten, alle anderen drehenden Platten nach 10 Minuten."""
    if int(m) != -1:
        return int(m)
    return 2 if dev == disk_of_path(CFG.get("target") or "/") and CFG.get("target") else 10


def list_hdds():
    out = []
    for d in sorted(os.listdir("/sys/block")):
        if d.startswith(("loop", "ram", "zram", "dm-", "sr", "md", "nbd", "fd")) or not is_rotational(d):
            continue
        try:
            size = int(open(f"/sys/block/{d}/size").read()) * 512
        except (OSError, ValueError):
            size = 0
        try:
            model = open(f"/sys/block/{d}/device/model").read().strip()
        except OSError:
            model = ""
        state = "schläft" if hdd_inferred_asleep(d) else "läuft"          # geschätzt, ohne die Platte zu fragen
        out.append({"dev": d, "model": model, "size": size, "state": state, "minutes": spin_get(d), "system": d == system_disk_name()})
    return out


def apply_spindown():
    if not shutil.which("hdparm"):
        return
    spin_migrate()
    sysd = system_disk_name()
    for d in [x for x in os.listdir("/sys/block") if not x.startswith(VIRTUAL_BLOCK) and is_rotational(x)]:
        m = spin_get(d, None)
        if m is not None:                                                # nur Platten, für die etwas eingestellt wurde
            hdparm("-S", "0" if d == sysd else str(spin_code(eff_minutes(d, m))), "/dev/" + d)       # die System-Platte schläft nie


def _io_counters(dev):
    """(gelesene + geschriebene Sektoren, Anfragen in Arbeit) aus /sys/block/<dev>/stat"""
    try:
        f = open(f"/sys/block/{dev}/stat").read().split()
        return int(f[2]) + int(f[6]), int(f[8])
    except (OSError, ValueError, IndexError):
        return None, 0


IO_IDLE = {}                                          # Platte -> [Zählerstand, Zeitpunkt der letzten Bewegung]: so erkennen wir Schlaf, ohne die Platte zu fragen


UPDATEDB_CONF = "/etc/updatedb.conf"


def backup_mountpoint():
    """Der Einhängepunkt der Backup-Platte (z.B. /mnt/backup) oder ''."""
    with cfg_lock:
        t = CFG.get("target") or ""
    if not t or not os.path.isdir(t):
        return ""
    p = os.path.realpath(t)
    while p != "/" and not os.path.ismount(p):
        p = os.path.dirname(p)
    return "" if p == "/" else p


def updatedb_state(mp=None):
    """Ist die Backup-Platte von der täglichen Dateisuche (locate/updatedb) ausgenommen? -> (unterstützt, ausgenommen, Pfad)"""
    mp, txt = mp or backup_mountpoint(), _read(UPDATEDB_CONF)
    if not txt or not mp:
        return False, False, mp
    m = re.search(r'^PRUNEPATHS="([^"]*)"', txt, re.M)
    return True, bool(m and mp in m.group(1).split()), mp


def updatedb_protect(on, mp=None):
    """Nimmt die Backup-Platte aus der Dateisuche (updatedb/mlocate/plocate) aus oder wieder hinein. Das System durchsucht sonst jede Nacht
    die ganze Backup-Platte und weckt sie dafür auf. Die alte Datei bleibt als .serverpanel-alt liegen."""
    supported, now_on, mp = updatedb_state(mp)
    if not supported or now_on == bool(on):
        return supported and now_on == bool(on)
    txt = _read(UPDATEDB_CONF)
    m = re.search(r'^PRUNEPATHS="([^"]*)"', txt, re.M)
    cur = (m.group(1).split() if m else [])
    cur = [p for p in cur if p != mp] + ([mp] if on else [])
    line = 'PRUNEPATHS="' + " ".join(cur) + '"'
    new = re.sub(r'^PRUNEPATHS="[^"]*"', lambda _: line, txt, count=1, flags=re.M) if m else txt.rstrip("\n") + "\n" + line + "\n"
    try:
        if not os.path.exists(UPDATEDB_CONF + ".serverpanel-alt"):
            with open(UPDATEDB_CONF + ".serverpanel-alt", "w") as f:
                f.write(txt)
        with open(UPDATEDB_CONF, "w") as f:
            f.write(new)
    except OSError:
        return False
    audit("system", f"Dateisuche (updatedb): {mp} {'ausgenommen' if on else 'wieder eingeschlossen'}")
    return True


def protect_backup_apply():
    with cfg_lock:
        on = (CFG.get("protect_backup") is not False)
    try:
        updatedb_protect(on)
    except Exception:
        pass


def _proc_io():
    """Pro Prozess: gelesene + geschriebene Bytes auf Datenträgern (aus /proc/<pid>/io)."""
    out = {}
    try:
        pids = [p for p in os.listdir("/proc") if p.isdigit()]
    except OSError:
        return out
    for pid in pids:
        try:
            tot = 0
            with open(f"/proc/{pid}/io") as f:
                for ln in f:
                    if ln.startswith(("read_bytes:", "write_bytes:")):
                        tot += int(ln.split()[1])
            out[int(pid)] = tot
        except (OSError, ValueError):
            continue
    return out


def _procs_using(mounts):
    """Welche Prozesse haben gerade Dateien oder Ordner auf diesen Einhängepunkten offen?"""
    res = {}
    if not mounts:
        return res
    for pid in [p for p in os.listdir("/proc") if p.isdigit()]:
        fds = [f"/proc/{pid}/cwd"]
        try:
            fds += [f"/proc/{pid}/fd/{fd}" for fd in os.listdir(f"/proc/{pid}/fd")]
        except OSError:
            pass
        for f in fds:
            try:
                p = os.readlink(f)
            except OSError:
                continue
            if any(p == m or p.startswith(m.rstrip("/") + "/") for m in mounts):
                res[int(pid)] = p
                break
    return res


def _disk_mounts(dev):
    out = []
    for src, mp, fs in _mounts():
        if src.startswith("/dev/"):
            nm = _blk_name_of(mp)
            if nm and _disk_of_blk(nm) == dev:
                out.append(mp)
    return out


TRACE = {"running": False, "dev": "", "start": 0.0, "secs": 0, "procs": {}, "error": "", "done": False}
TRACE_RE = re.compile(r"^\s*\d+,\d+\s+\d+\s+\d+\s+([\d.]+)\s+(\d+)\s+Q\s+(\S+)\s+(\d+)\s+\+\s+(\d+)\s+\[(.+?)\]")
trace_procs = {"a": None, "b": None}


def trace_parse_line(line, procs):
    """Eine Zeile von blkparse: Wer hat diese Anfrage an die Platte gestellt? (Q = Anfrage wurde gestellt)"""
    m = TRACE_RE.match(line)
    if not m:
        return False
    _, pid, rwbs, sector, nsec, comm = m.groups()
    p = procs.setdefault(comm, {"count": 0, "read": 0, "write": 0, "sectors": 0, "pid": int(pid), "first": None, "parent": ""})
    if not p["parent"]:                                                  # Wer hat dieses Programm gestartet? (solange es noch läuft; kurze Programme sind oft schon weg)
        chain, cur = [], int(pid)
        for _ in range(4):
            try:
                with open(f"/proc/{cur}/status") as f:
                    ppid = int(next((l.split()[1] for l in f if l.startswith("PPid:")), "0"))
            except (OSError, ValueError):
                break
            if ppid <= 1:
                break
            nm = _read(f"/proc/{ppid}/cmdline").replace("\0", " ").strip() or _read(f"/proc/{ppid}/comm").strip()
            chain.append(nm[:90])
            cur = ppid
        p["parent"] = " ← ".join(chain)
    p["count"] += 1
    p["sectors"] += int(nsec)
    p["read" if "R" in rwbs else "write"] += 1
    return True


def trace_worker(dev, secs):
    """Zeichnet für einige Minuten auf, WER Anfragen an genau diese Platte stellt (blktrace). Das ist die genaue Antwort auf „Wer weckt die Platte?“."""
    t = TRACE
    try:
        if not shutil.which("blktrace") or not shutil.which("blkparse"):
            _apt_install(["blktrace"])
        if not shutil.which("blktrace") or not shutil.which("blkparse"):
            raise RuntimeError("Das Messprogramm blktrace konnte nicht eingerichtet werden.")
        if not os.path.isdir("/sys/kernel/debug/block"):
            run(["mount", "-t", "debugfs", "debugfs", "/sys/kernel/debug"], timeout=15)
        p1 = subprocess.Popen(["blktrace", "-d", "/dev/" + dev, "-w", str(secs), "-o", "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        p2 = subprocess.Popen(["blkparse", "-i", "-"], stdin=p1.stdout, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
        trace_procs["a"], trace_procs["b"] = p1, p2
        p1.stdout.close()
        for line in p2.stdout:
            trace_parse_line(line, t["procs"])
        p2.wait()
        p1.wait()
        if p1.returncode not in (0, None) and not t["procs"]:
            err = (p1.stderr.read() or b"").decode(errors="replace").strip().splitlines()
            raise RuntimeError("blktrace: " + (err[-1] if err else f"Fehler {p1.returncode}"))
    except Exception as e:
        t["error"] = str(e) or type(e).__name__
    finally:
        t["running"], t["done"] = False, True
        audit("system", f"Zugriffs-Messung auf {dev} beendet: " + (", ".join(f"{k} ({v['count']})" for k, v in sorted(t['procs'].items(), key=lambda x: -x[1]['count'])[:4]) or "keine Zugriffe"))


def api_disks_trace(req):
    b = req.body
    if b.get("stop"):
        for p in (trace_procs["a"], trace_procs["b"]):
            try:
                p and p.terminate()
            except OSError:
                pass
        return {"ok": True}
    dev, mins = str(b.get("dev") or ""), int(b.get("minutes") or 10)
    if dev not in smart_disk_names() or mins not in (5, 10, 30):
        raise ApiError("Ungültige Anfrage.")
    if TRACE["running"]:
        raise ApiError("Es läuft schon eine Messung.")
    TRACE.update(running=True, dev=dev, start=time.time(), secs=mins * 60, procs={}, error="", done=False)
    audit(req.user, f"Zugriffs-Messung auf {dev} gestartet ({mins} Min)")
    threading.Thread(target=trace_worker, args=(dev, mins * 60), daemon=True).start()
    return {"ok": True}


def trace_summary():
    t = TRACE
    return {"running": t["running"], "dev": t["dev"], "done": t["done"], "error": t["error"], "secs": t["secs"], "elapsed": int(time.time() - t["start"]) if t["start"] else 0,
            "procs": [dict(name=k, **{x: v[x] for x in ("count", "read", "write", "sectors", "parent")}) for k, v in sorted(t["procs"].items(), key=lambda x: -x[1]["count"])[:10]]}


def wake_probe(dev, idle_s):
    """Eine drehende Platte wurde nach langer Ruhe wieder angefasst: Wer war das? Schaut ein paar Sekunden lang, welche Prozesse
    Datenträger-Zugriffe machen oder Dateien auf dieser Platte offen haben, und trägt das ins Aufweck-Protokoll ein."""
    try:
        mounts = _disk_mounts(dev)
        before = _proc_io()
        time.sleep(8)
        after, using = _proc_io(), _procs_using(mounts)
        cand = {}
        for pid in set(after) | set(using):
            delta = after.get(pid, 0) - before.get(pid, after.get(pid, 0))
            if delta >= 128 * 1024 or pid in using:
                cand[pid] = (delta, using.get(pid, ""))
        procs = []
        for pid, (delta, path) in sorted(cand.items(), key=lambda x: (x[0] not in using, -x[1][0])):      # erst die mit offenen Dateien auf DIESER Platte, dann die übrigen
            name, on = _read(f"/proc/{pid}/comm").strip() or str(pid), pid in using
            if name.startswith("jbd2/"):                                  # Dateisystem-Protokoll: gehört fest zu einer Partition, also eindeutig zuordenbar
                part = name[5:].rsplit("-", 1)[0]
                if _disk_of_blk(part) != dev:
                    continue                                              # Protokoll einer anderen Platte: hat mit dieser nichts zu tun
                on = True
            procs.append({"name": name, "cmd": _read(f"/proc/{pid}/cmdline").replace("\0", " ").strip()[:140], "kb": int(delta // 1024), "path": path[:120], "on": on})
        procs = procs[:6]
        with health_lock:
            HEALTH["wakes"].append({"t": int(time.time()), "dev": dev, "key": disk_key(dev), "idle": int(idle_s), "procs": procs, "job": clone_job["running"] or job.get("running")})
            del HEALTH["wakes"][:-80]
            health_save()
    except Exception:
        pass


def io_idle_update():
    """Merkt sich für jede drehende Platte, wann zuletzt etwas gelesen oder geschrieben wurde (aus /sys, weckt nie eine Platte).
    Wird eine Platte nach langer Ruhe wieder angefasst, startet eine Untersuchung, wer das war."""
    now = time.time()
    try:
        names = os.listdir("/sys/block")
    except OSError:
        return
    for d in names:
        if d.startswith(("loop", "ram", "zram", "dm-", "sr", "md", "nbd", "fd")) or not is_rotational(d):
            continue
        cnt, busy = _io_counters(d)
        old = IO_IDLE.get(d)
        if cnt is not None and (old is None or cnt != old[0] or busy):
            if old is not None and now - old[1] >= 150 and hdd_minutes(d):         # nach mindestens 2,5 Minuten Ruhe wieder angefasst = Aufwecker
                threading.Thread(target=wake_probe, args=(d, now - old[1]), daemon=True).start()
            IO_IDLE[d] = [cnt, now]


def disk_key(dev):
    """Stabile Kennung einer ganzen Platte (Hersteller, Modell, Seriennummer). Sie bleibt gleich, auch wenn Linux die Platte nach einem
    Neustart plötzlich anders nennt (sda <-> sdb). Alles, was einer bestimmten Platte gehört, wird unter dieser Kennung gemerkt."""
    try:
        names = sorted(os.listdir("/dev/disk/by-id"))
        for skip in (("wwn-", "dm-", "lvm-", "md-"), ()):
            for n in names:
                if "-part" not in n and not n.startswith(skip) and os.path.basename(os.path.realpath("/dev/disk/by-id/" + n)) == dev:
                    return n
    except OSError:
        pass
    return f"{(_read(f'{BLOCK_DIR}/{dev}/device/model') or '').strip()}|{_blk_size(dev)}"


def spin_get(dev, default=0):
    """Ruhemodus-Einstellung dieser Platte in Minuten (-1 = Smart, 0 = aus). Gemerkt wird sie unter der stabilen Kennung."""
    sp = CFG.get("spindown", {})
    k = "id:" + disk_key(dev)
    v = sp[k] if k in sp else sp.get(dev, default)
    return int(v) if v is not None else None


def spin_set(dev, m):
    with cfg_lock:
        sp = CFG.setdefault("spindown", {})
        sp["id:" + disk_key(dev)] = int(m)
        sp.pop(dev, None)
        save_config()


def spin_migrate():
    """Alte Einstellungen wurden unter dem Gerätenamen (sda, sdb) gemerkt. Das geht schief, wenn sich die Namen ändern. Hier wird auf die stabile Kennung umgestellt.
    Zeigt ein alter Name inzwischen auf eine SSD (die nie einen Ruhemodus hat), gehört die Einstellung zur einzigen drehenden Platte."""
    try:
        hdds = [d for d in os.listdir("/sys/block") if not d.startswith(VIRTUAL_BLOCK) and is_rotational(d)]
    except OSError:
        return
    with cfg_lock:
        sp = CFG.setdefault("spindown", {})
        legacy = {k: v for k, v in sp.items() if not str(k).startswith("id:")}
        if not legacy:
            return
        for name, m in legacy.items():
            target = name if name in hdds else (hdds[0] if len(hdds) == 1 else None)
            if target and "id:" + disk_key(target) not in sp:
                sp["id:" + disk_key(target)] = int(m)
            sp.pop(name, None)
        save_config()


def hdd_minutes(dev):
    """Nach wie vielen Minuten ohne Zugriff schläft die Platte laut Einstellung? 0 = nie."""
    if dev == system_disk_name():
        return 0                                                         # die System-Platte schläft nie
    m = spin_get(dev)
    return eff_minutes(dev, -1) if (m == -1 or (eco_on() and m == 0)) else max(0, m)


def hdd_inferred_asleep(dev):
    """Schläft die Platte wahrscheinlich? Geschätzt aus der Zeit ohne Zugriff, OHNE die Platte zu fragen (Fragen kann sie wecken)."""
    mins, old = hdd_minutes(dev), IO_IDLE.get(dev)
    return bool(mins and old and time.time() - old[1] >= mins * 60 + 30)


def hdd_touch(dev):
    """Die Platte wurde absichtlich geweckt: die Schlaf-Schätzung beginnt von vorn."""
    IO_IDLE[dev] = [(IO_IDLE.get(dev) or [0])[0], time.time()]


def smart_sleeper():
    """Smart-Modus: Schickt eine Festplatte erst schlafen, wenn wirklich nichts mehr auf sie zugreift
    (kein Lesen, kein Schreiben, kein Backup). Wacht sie durch einen Zugriff auf, beginnt die Wartezeit von vorn."""
    seen = {}                                         # Platte -> (Zähler, letzte Bewegung, schläft schon)
    while True:
        time.sleep(15)
        try:
            io_idle_update()
            if not shutil.which("hdparm"):
                continue
            now = time.time()
            eco = eco_on()                            # im Öko-Modus gilt Smart auch für Platten, die sonst „nie schlafen“ hätten
            hdds = [d for d in os.listdir("/sys/block") if not d.startswith(("loop", "ram", "zram", "dm-", "sr", "md", "nbd", "fd")) and is_rotational(d)]
            for d in set(seen) - set(hdds):
                seen.pop(d, None)
            sysd = system_disk_name()
            for d in hdds:
                m = spin_get(d)
                if d == sysd:                                             # nie die Platte schlafen legen, auf der Linux selbst läuft
                    seen.pop(d, None)
                    continue
                if m != -1 and not (eco and m == 0):
                    seen.pop(d, None)
                    continue
                cnt, busy = _io_counters(d)
                if cnt is None:
                    continue
                old = seen.get(d)
                if old is None or cnt != old[0] or busy or job.get("running"):
                    seen[d] = (cnt, now, False)
                    continue
                if old[2] or now - old[1] < eff_minutes(d, -1) * 60:
                    continue
                if hdparm("-y", "/dev/" + d)[0] == 0:                    # nicht vorher fragen (hdparm -C weckt manche Platten auf)
                    blog(f"Smart-Modus: Festplatte {d} schläft jetzt (kein Zugriff seit {int((now - old[1]) // 60)} Min).")
                seen[d] = (_io_counters(d)[0], old[1], True)
        except Exception:
            pass


def api_disks_power(req):
    return {"hdparm": bool(shutil.which("hdparm")), "disks": list_hdds(), "sleep_after_backup": bool(CFG.get("sleep_after_backup"))}


def api_disks_power_set(req):
    b = req.body
    if not shutil.which("hdparm"):
        raise ApiError("Dafür fehlt das Programm hdparm. Auf dem Server eintippen:  sudo apt install hdparm", 400)
    if "sleep_after_backup" in b:
        with cfg_lock:
            CFG["sleep_after_backup"] = bool(b["sleep_after_backup"])
            save_config()
    dev = b.get("dev")
    sysd = system_disk_name()
    if (dev and dev == sysd and int(b.get("minutes", 0) or 0) != 0) or (b.get("sleep_now") and b.get("sleep_now") == sysd):
        raise ApiError("Das ist deine System-Platte, auf ihr läuft dein Linux. Sie darf nicht schlafen gehen, sonst hängt der Server.")
    if dev:
        if dev not in [d["dev"] for d in list_hdds()]:
            raise ApiError("Diese Festplatte kenne ich nicht oder sie ist keine drehende Festplatte (HDD).")
        try:
            m = int(b.get("minutes", 0))
        except (TypeError, ValueError):
            raise ApiError("Ungültige Minutenzahl.")
        if m not in (-1, 0, 2, 5, 10, 20, 30, 60):
            raise ApiError("Bitte einen Wert aus der Liste wählen.")
        rc, out, err = hdparm("-S", str(spin_code(eff_minutes(dev, m))), "/dev/" + dev)
        if rc != 0:
            raise ApiError("Die Festplatte lässt sich nicht einstellen: " + ((err or out).strip().splitlines() or ["unbekannter Fehler"])[-1])
        spin_set(dev, m)                                                 # unter der stabilen Kennung der Platte merken, nicht unter sda/sdb
        audit(req.user, f"Ruhemodus {dev}: " + ("im Smart-Modus" if m == -1 else f"nach {m} Minuten" if m else "aus"))
    if b.get("sleep_now"):
        rc, out, err = hdparm("-y", "/dev/" + b["sleep_now"]) if b["sleep_now"] in [d["dev"] for d in list_hdds()] else (1, "", "unbekannt")
        if rc != 0:
            raise ApiError("Das Schlafenlegen hat nicht geklappt: " + (err or out).strip()[-120:])
        audit(req.user, f"Festplatte {b['sleep_now']} schlafen gelegt")
    return {"ok": True}


