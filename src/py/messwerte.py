# Datei: py/messwerte.py
# Messwerte: Prozessor, Arbeitsspeicher, Temperaturen und Lüfter lesen; der Messfühler-Thread sammelt sie
# laufend für die Diagramme.

# ---------------------------------------------------------------- Messwerte
def _read(path, default=""):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return default


def cpu_times():
    out = {}
    for line in _read("/proc/stat").splitlines():
        if line.startswith("cpu"):
            p = line.split()
            v = [int(x) for x in p[1:9]]
            out[p[0]] = (v[3] + v[4], sum(v))
    return out


def read_temps():
    temps = []
    base = "/sys/class/hwmon"
    if os.path.isdir(base):
        for h in sorted(os.listdir(base)):
            hp = os.path.join(base, h)
            chip = _read(os.path.join(hp, "name")).strip() or h
            for fn in sorted(os.listdir(hp)):
                m = re.fullmatch(r"temp(\d+)_input", fn)
                if not m:
                    continue
                try:
                    c = int(_read(os.path.join(hp, fn)).strip()) / 1000
                except ValueError:
                    continue
                label = _read(os.path.join(hp, f"temp{m.group(1)}_label")).strip() or f"{chip} {m.group(1)}"
                if -40 < c < 150:
                    temps.append({"label": label, "chip": chip, "c": round(c, 1)})
    if not temps:
        base = "/sys/class/thermal"
        if os.path.isdir(base):
            for z in sorted(os.listdir(base)):
                if not z.startswith("thermal_zone"):
                    continue
                try:
                    c = int(_read(os.path.join(base, z, "temp")).strip()) / 1000
                except ValueError:
                    continue
                label = _read(os.path.join(base, z, "type")).strip() or z
                if -40 < c < 150:
                    temps.append({"label": label, "chip": "thermal", "c": round(c, 1)})
    return temps


FAN_HOT = 55                                           # ab dieser Temperatur (°C) muss ein Lüfter laufen
FAN_STATE = {}


def read_fans(base="/sys/class/hwmon"):
    """Drehzahlen aller Lüfter, die das Mainboard meldet: [{id, label, chip, rpm}]."""
    fans = []
    try:
        chips = sorted(os.listdir(base))
    except OSError:
        return fans
    for h in chips:
        hp = os.path.join(base, h)
        chip = _read(os.path.join(hp, "name")).strip() or h
        try:
            names = sorted(os.listdir(hp))
        except OSError:
            continue
        for fn in names:
            m = re.fullmatch(r"fan(\d+)_input", fn)
            if not m:
                continue
            try:
                rpm = int(_read(os.path.join(hp, fn)).strip())
            except ValueError:
                continue
            if 0 <= rpm < 40000:
                label = _read(os.path.join(hp, f"fan{m.group(1)}_label")).strip() or f"Lüfter {len(fans) + 1}"
                fans.append({"id": f"{chip}:{m.group(1)}", "label": label, "chip": chip, "rpm": rpm})
    return fans


def fc_cpu_fan_ids(fans):
    """Welche Lüfter sind Prozessor-Lüfter? Nach dem Namen des Anschlusses, sonst Anschluss 1; eine eigene Zuordnung in der Lüftersteuerung gilt vor allem anderen."""
    try:
        z = fc_cfg()["zones"]
    except Exception:
        z = {}
    out = set()
    for f in fans:
        w = z.get(f["id"])
        hw = "" if str(f.get("label", "")).startswith("Lüfter ") else f.get("label", "")
        if w in ("cpu", "both") or (w not in ("case",) and fc_zone_guess(hw, f["id"])[0] == "cpu"):
            out.add(f["id"])
    return out


def fan_assess(fans, tmax, now, seen=None, controlled=(), cpu_ids=(), cmd=None):
    """Bewertet jeden Lüfter: ok / idle (steht, aber es ist kühl: bei vielen Gehäuse-Lüftern normal) / unused (hat noch nie gedreht: leerer Anschluss) / bad.
    bad heißt: Ein Lüfter, der schon einmal gedreht hat, steht (oder dreht viel zu langsam) und das ist nicht gewollt. Das gilt immer für den Prozessor-Lüfter (auch wenn es kühl ist: so fällt ein abgesteckter
    Kühler auf), für Lüfter, die das ServerPanel gerade antreibt, und für alle anderen, sobald es warm ist. „bad“ gilt erst nach 20 Sekunden.
    seen: {Kennung: höchste bisher gesehene Drehzahl}, wird ergänzt. Gibt (Lüfter mit „state“, Änderung) zurück."""
    seen = seen if seen is not None else {}
    cmd = cmd or {}
    hot = tmax is not None and tmax >= FAN_HOT
    changed = False
    for f in fans:
        st = FAN_STATE.setdefault(f["id"], {"bad_since": None})
        top = max(seen.get(f["id"], 0), f["rpm"])
        if top >= 100 and top > seen.get(f["id"], 0) * 1.3:
            seen[f["id"]] = top
            changed = True
        top = max(top, seen.get(f["id"], 0))
        stopped = f["rpm"] < 30                                                   # „steht“: praktisch 0 U/min (es gibt Lüfter, die mit 100 U/min noch laufen)
        slow = top >= 600 and f["rpm"] < 0.25 * top and f["id"] not in controlled
        must = stopped and top >= 100 and (hot or f["id"] in cpu_ids or (cmd.get(f["id"]) or 0) >= 15)
        if must or (hot and top >= 100 and slow):
            if st["bad_since"] is None:
                st["bad_since"] = now
            f["state"] = "bad" if now - st["bad_since"] >= 20 else "ok"
        else:
            st["bad_since"] = None
            f["state"] = ("idle" if top >= 100 else "unused") if stopped else "ok"
        f["max"] = top
    return fans, changed


REAL_FS = {"ext2", "ext3", "ext4", "xfs", "btrfs", "f2fs", "vfat", "exfat", "ntfs", "ntfs3", "fuseblk", "zfs", "nfs", "nfs4", "cifs"}


def disk_list():
    out, seen = [], set()
    for line in _read("/proc/mounts").splitlines():
        p = line.split()
        if len(p) < 3:
            continue
        dev, mp, fs = p[0], p[1].replace("\\040", " "), p[2]
        if fs not in REAL_FS or dev in seen:
            continue
        if mp.startswith(("/boot", "/snap", "/var/lib/docker", "/run")) and mp != "/boot":
            continue
        seen.add(dev)
        try:
            s = os.statvfs(mp)
        except OSError:
            continue
        total = s.f_blocks * s.f_frsize
        free = s.f_bavail * s.f_frsize
        if total <= 0:
            continue
        out.append({"mount": mp, "device": dev, "fs": fs, "total": total, "used": total - s.f_bfree * s.f_frsize,
                    "free": free})
    return out


_uidcache = {}


def _uname(uid):
    if uid not in _uidcache:
        try:
            _uidcache[uid] = pwd.getpwuid(uid).pw_name
        except KeyError:
            _uidcache[uid] = str(uid)
    return _uidcache[uid]


class Sampler(threading.Thread):
    """Misst alle paar Sekunden die Auslastung und merkt sich den Verlauf."""
    INTERVAL = 3

    def __init__(self):
        super().__init__(daemon=True)
        self.lock = threading.Lock()
        self.hist = collections.deque(maxlen=200)
        self.cur = {}
        self.prev_cpu = cpu_times()
        self.prev_net, self.prev_t = self.read_net(), time.time()
        self.prev_proc = {}
        self.ncpu = max(1, len([k for k in self.prev_cpu if k != "cpu"]))
        self.page = os.sysconf("SC_PAGE_SIZE")

    @staticmethod
    def read_net():
        out = {}
        for line in _read("/proc/net/dev").splitlines()[2:]:
            if ":" not in line:
                continue
            name, rest = line.split(":", 1)
            name = name.strip()
            if name == "lo" or name.startswith(("veth", "docker", "br-")):
                continue
            f = rest.split()
            out[name] = (int(f[0]), int(f[8]))
        return out

    def procs(self, dtotal):
        cur, rows = {}, []
        for pid in os.listdir("/proc"):
            if not pid.isdigit():
                continue
            try:
                raw = _read(f"/proc/{pid}/stat")
                if not raw:
                    continue
                name = raw[raw.index("(") + 1:raw.rindex(")")]
                f = raw[raw.rindex(")") + 2:].split()
                ticks, rss = int(f[11]) + int(f[12]), int(f[21]) * self.page
                cur[pid] = ticks
                d = ticks - self.prev_proc.get(pid, ticks)
                cpu = (d / dtotal * 100) if dtotal > 0 else 0
                rows.append({"pid": int(pid), "name": name, "cpu": round(min(cpu, 100), 1), "mem": rss,
                             "user": _uname(os.stat(f"/proc/{pid}").st_uid)})
            except (OSError, ValueError, IndexError):
                continue
        self.prev_proc = cur
        return rows

    def run(self):
        while True:
            time.sleep(self.INTERVAL)
            try:
                self.sample()
            except Exception as e:                      # Messung darf nie abstürzen
                audit("system", f"Messfehler: {e}")

    def sample(self):
        now = time.time()
        c = cpu_times()
        pc = self.prev_cpu

        def pct(k):
            if k not in c or k not in pc:
                return 0.0
            di, dt = c[k][0] - pc[k][0], c[k][1] - pc[k][1]
            return round(100 * (1 - di / dt), 1) if dt > 0 else 0.0

        cpu = pct("cpu")
        cores = [pct(f"cpu{i}") for i in range(self.ncpu)]
        dtotal = c["cpu"][1] - pc["cpu"][1] if "cpu" in c and "cpu" in pc else 0
        self.prev_cpu = c

        mi = {}
        for line in _read("/proc/meminfo").splitlines():
            k, _, v = line.partition(":")
            mi[k] = int(v.split()[0]) * 1024 if v.split() else 0
        mt, ma = mi.get("MemTotal", 0), mi.get("MemAvailable", 0)
        st, sf = mi.get("SwapTotal", 0), mi.get("SwapFree", 0)

        net = self.read_net()
        dt = max(now - self.prev_t, 0.1)
        ifs, rx, tx = [], 0.0, 0.0
        for n, (r, t) in net.items():
            pr, pt = self.prev_net.get(n, (r, t))
            ifs.append({"name": n, "rx": max(0, (r - pr) / dt), "tx": max(0, (t - pt) / dt), "rx_total": r, "tx_total": t})
            rx += ifs[-1]["rx"]
            tx += ifs[-1]["tx"]
        self.prev_net, self.prev_t = net, now

        rows = self.procs(dtotal)
        temps = read_temps()
        tmax = max((t["c"] for t in temps), default=None)
        try:
            with cfg_lock:
                seen = dict(CFG.get("fan_seen") or {})
            fans_raw = read_fans()
            fans, changed = fan_assess(fans_raw, tmax, now, seen, FANCTL.controlled() if FANCTL else (), fc_cpu_fan_ids(fans_raw), dict(FANCTL.chpct) if FANCTL else None)
            if changed:
                with cfg_lock:
                    CFG["fan_seen"] = seen
                    save_config()
        except Exception:
            fans = []
        load = _read("/proc/loadavg").split()[:3]
        up = float(_read("/proc/uptime", "0 0").split()[0])
        cur = {
            "t": int(now), "cpu": cpu, "cores": cores, "ncpu": self.ncpu, "mhz": cpu_mhz(),
            "load": [float(x) for x in load] if len(load) == 3 else [0, 0, 0],
            "mem": {"total": mt, "used": mt - ma, "swap_total": st, "swap_used": st - sf},
            "net": {"rx": rx, "tx": tx, "ifs": ifs},
            "temps": temps, "tmax": tmax, "fans": fans, "uptime": up,
            "top_cpu": sorted(rows, key=lambda r: (-r["cpu"], -r["mem"]))[:8],
            "top_mem": sorted(rows, key=lambda r: -r["mem"])[:8],
            "nproc": len(rows),
        }
        with self.lock:
            self.cur = cur
            self.hist.append([int(now), cpu, round(100 * (mt - ma) / mt, 1) if mt else 0, round(rx), round(tx), tmax])

    def snapshot(self, with_history):
        with self.lock:
            d = dict(self.cur)
            if with_history:
                d["history"] = list(self.hist)
        return d


SAMPLER = None
_static_cache = {}


def cpu_mhz():
    """Aktueller Takt je Kern in MHz: {"cores": [...], "max": höchstmöglicher Takt oder None}; None, wenn der Server das nicht verrät (z. B. virtuelle Maschine)."""
    cores = []
    for p in sorted(glob.glob(CPU_DIR + "/cpu[0-9]*/cpufreq/scaling_cur_freq"), key=lambda s: int(re.search(r"cpu(\d+)/", s).group(1))):
        v = _num(p)
        if v:
            cores.append(round(v / 1000))
    if not cores:                                                     # Ersatz: „cpu MHz“ aus /proc/cpuinfo
        try:
            cores = [round(float(l.split(":", 1)[1])) for l in _read("/proc/cpuinfo").splitlines() if l.lower().startswith("cpu mhz")]
        except ValueError:
            cores = []
    if not cores:
        return None
    mx = _num(CPU_DIR + "/cpu0/cpufreq/cpuinfo_max_freq")
    lim = _num(CPU_DIR + "/cpu0/cpufreq/scaling_max_freq")
    return {"cores": cores, "max": round(mx / 1000) if mx else None, "limit": round(lim / 1000) if lim else None}


def system_info():
    if "info" not in _static_cache:
        model = ""
        for line in _read("/proc/cpuinfo").splitlines():
            low = line.lower()
            if low.startswith(("model name", "hardware", "model\t")):
                val = line.split(":", 1)[1].strip()
                if val and not val.isdigit():                  # x86: „model : 207“ ist nur eine Nummer, der Name steht in „model name“
                    model = val
                    break
        osn = ""
        for line in _read("/etc/os-release").splitlines():
            if line.startswith("PRETTY_NAME="):
                osn = line.split("=", 1)[1].strip('"')
        _static_cache["info"] = {"host": socket.gethostname(), "os": osn, "kernel": os.uname().release,
                                 "cpu_model": model, "arch": os.uname().machine}
    return _static_cache["info"]


_failed_cache = [0, 0]


def failed_services():
    if time.time() - _failed_cache[0] > 20:
        rc, out, _ = run(["systemctl", "--failed", "--no-legend", "--plain", "--no-pager"], timeout=10)
        _failed_cache[0] = time.time()
        _failed_cache[1] = len([l for l in out.splitlines() if l.strip()]) if rc == 0 else 0
    return _failed_cache[1]


