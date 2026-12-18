# Datei: py/strom.py
# Strom und Öko-Modus: Leistungsmessung (Sensoren, Steckdose), Sparmaßnahmen und Strompreis.

# ---------------------------------------------------------------- Strom und Öko-Modus
ECO_DEFAULTS = {"on": False, "saved": {}, "price": 0.35, "hdd_w": 4.0, "extras": {},
                "base_w": None, "idle_w": 25.0, "max_w": 70.0, "plug_url": "", "plug_user": "", "plug_pass": ""}      # base_w None = Zuschlag automatisch schätzen
# Zusätzliche Sparmaßnahmen im Öko-Modus: Schlüssel -> (Name, Erklärung, Risiko, standardmäßig an)
ECO_EXTRAS = {
    "sata": ("SATA-Anschlüsse sparsam", "Die Anschlüsse der Festplatten und SSDs gehen bei Pause in einen Schlafzustand. Bringt nur 0,5 bis 1,5 Watt pro Platte und kann bei manchen Platten zu kurzen Hängern führen, deshalb standardmäßig aus.", "gering", False),
    "audio": ("Soundchip schlafen legen", "Der Soundchip schaltet sich ab, wenn nichts abgespielt wird.", "gering", True),
    "nmi": ("Kernel-Wächter abschalten", "Ein Prüfdienst des Kernels weckt den Prozessor nicht mehr unnötig auf (nur für Fehlersuche gedacht).", "gering", True),
    "usb": ("USB-Geräte schlafen legen", "Ungenutzte USB-Geräte werden abgeschaltet. Tastaturen, Mäuse und USB-Festplatten bleiben unberührt.", "mittel", False),
    "pci": ("Steckkarten und Chips schlafen legen", "Ungenutzte Chips auf dem Mainboard werden abgeschaltet. Netzwerk und Festplatten-Controller bleiben unberührt. Bei manchen Boards macht das Probleme.", "mittel", False),
    "aspm": ("PCIe-Sparmodus", "Die Verbindungen zu Steckkarten und SSDs sparen Strom. Manche Mainboards oder Karten vertragen das nicht.", "höher", False),
    "writeback": ("Seltener auf Platte schreiben", "Das System sammelt Schreibvorgänge länger. Das lässt Platten länger schlafen, bei Stromausfall gehen aber bis zu 15 Sekunden Daten verloren statt 5.", "mittel", False),
}
RAPL_DIR, HWMON_DIR, PSU_DIR, CPU_DIR = "/sys/class/powercap", "/sys/class/hwmon", "/sys/class/power_supply", "/sys/devices/system/cpu"
POWER_INTERVAL = int(os.environ.get("SERVERPANEL_POWER_INTERVAL", "5"))
CPU_BINS = (3, 10, 25, 50, 101)               # Auslastungsstufen für den Vergleich mit und ohne Öko-Modus
power_lock = threading.Lock()
POWER = {"watts": None, "kind": "none", "source": "", "full": False, "sensors": [], "detect": {}, "plug": "none"}
METER = None


def eco_cfg():
    with cfg_lock:
        c = dict(ECO_DEFAULTS)
        c.update(CFG.get("eco") or {})
        c["saved"] = dict(c.get("saved") or {})
    return c


def eco_on():
    return bool((CFG.get("eco") or {}).get("on"))


def _num(path):
    try:
        with open(path) as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return None


def find_power_sensors():
    """Sucht alle lesbaren Stromsensoren. -> (Zähler in µJ, Momentanwerte in µW, Akkus)"""
    counters, inst, bats, seen = [], [], [], set()
    try:
        for n in sorted(os.listdir(RAPL_DIR)):                       # Intel und neuere AMD-Prozessoren (RAPL)
            if not re.fullmatch(r"intel-rapl:\d+", n):
                continue
            p = os.path.join(RAPL_DIR, n)
            name = _read(os.path.join(p, "name")).strip() or n
            if _num(os.path.join(p, "energy_uj")) is None:
                continue
            counters.append({"id": n, "label": name, "grp": "psys" if name == "psys" else "pkg", "path": os.path.join(p, "energy_uj"),
                             "max": _num(os.path.join(p, "max_energy_range_uj")) or 2 ** 32})
    except OSError:
        pass
    try:
        for hm in sorted(os.listdir(HWMON_DIR)):                     # hwmon: amd_energy, Grafikkarten u. a.
            base = os.path.join(HWMON_DIR, hm)
            hname = _read(os.path.join(base, "name")).strip() or hm
            for f in sorted(os.listdir(base)):
                m = re.fullmatch(r"(energy|power)(\d+)_(input|average)", f)
                if not m or (hm, m.group(1), m.group(2)) in seen:
                    continue
                path = os.path.join(base, f)
                if _num(path) is None:
                    continue
                seen.add((hm, m.group(1), m.group(2)))
                lab = _read(os.path.join(base, f"{m.group(1)}{m.group(2)}_label")).strip() or f
                if m.group(1) == "energy":
                    if hname == "amd_energy" and lab.startswith("Esocket"):
                        counters.append({"id": f"{hm}:{f}", "label": f"{hname} {lab}", "grp": "pkg2", "path": path, "max": 2 ** 63})
                else:
                    inst.append({"id": f"{hm}:{f}", "label": f"{hname} {lab}", "path": path})
    except OSError:
        pass
    try:
        for n in sorted(os.listdir(PSU_DIR)):
            p = os.path.join(PSU_DIR, n)
            if _read(os.path.join(p, "type")).strip() == "Battery" and (os.path.exists(os.path.join(p, "power_now")) or os.path.exists(os.path.join(p, "current_now"))):
                bats.append(p)
    except OSError:
        pass
    return counters, inst, bats


def battery_uw(p):
    w = _num(os.path.join(p, "power_now"))
    if w:
        return w
    v, i = _num(os.path.join(p, "voltage_now")), _num(os.path.join(p, "current_now"))
    return v * i / 1e6 if v and i else None


PLUG_PROBES = (("/rpc/Switch.GetStatus?id=0", lambda j: j["apower"], lambda j: (j.get("voltage"), j.get("freq"))),                    # Shelly Gen2/3
               ("/status", lambda j: j["meters"][0]["power"], lambda j: (None, None)),                                              # Shelly Gen1 (meldet keine Spannung)
               ("/cm?cmnd=Status%208", lambda j: j["StatusSNS"]["ENERGY"]["Power"], lambda j: (j["StatusSNS"]["ENERGY"].get("Voltage"), j["StatusSNS"]["ENERGY"].get("Frequency"))))     # Tasmota
_PLUG_TL = threading.local()                        # Spannung (V) und Frequenz (Hz) der letzten Abfrage dieses Threads, wenn die Steckdose sie meldet


def plug_aux():
    return getattr(_PLUG_TL, "aux", None) or {"v": None, "hz": None}


def _plug_get(url, path, user, pw, timeout=2):
    """GET mit Passwort-Unterstützung: erst ohne Anmeldung, bei 401 mit Digest (Shelly Gen2/3) oder Basic (Shelly Gen1, Tasmota)."""
    import urllib.request, urllib.error, base64, hashlib, secrets

    def go(extra):
        hdr = {"User-Agent": "ServerPanel"}
        hdr.update(extra)
        with urllib.request.urlopen(urllib.request.Request(url + path, headers=hdr), timeout=timeout) as r:
            return json.loads(r.read(20000))
    try:
        return go({})
    except urllib.error.HTTPError as e:
        if e.code != 401 or not user:
            raise
        chal = " ".join(e.headers.get_all("WWW-Authenticate") or [])
    if chal.lower().startswith("digest"):
        p = dict(re.findall(r'(\w+)="?([^",]+)"?', chal))
        algo = p.get("algorithm", "MD5")
        hf = hashlib.sha256 if "256" in algo else hashlib.md5
        H = lambda s: hf(s.encode()).hexdigest()
        cn, nc, qop = secrets.token_hex(8), "00000001", p.get("qop", "auth").split(",")[0].strip()
        realm, nonce = p["realm"], p["nonce"]
        ha1, ha2 = H(user + ":" + realm + ":" + pw), H("GET:" + path)
        resp = H(":".join((ha1, nonce, nc, cn, qop, ha2)))
        auth = ('Digest username="%s", realm="%s", nonce="%s", uri="%s", algorithm=%s, qop=%s, nc=%s, cnonce="%s", response="%s"'
                % (user, realm, nonce, path, algo, qop, nc, cn, resp))
    else:
        auth = "Basic " + base64.b64encode(f"{user}:{pw}".encode()).decode()
    return go({"Authorization": auth})


def plug_watts(url, first, user="", pw="", quick=False):
    """-> (Watt oder None, Nummer der passenden Abfrage, Fehler: "auth" = Passwort nötig oder falsch)
    quick: nur die schon bekannte Abfrage und höchstens eine Sekunde warten (für den Stromnetz-Wächter, der oft fragt)."""
    import urllib.error
    order = [first] + [i for i in range(len(PLUG_PROBES)) if i != first] if first is not None else list(range(len(PLUG_PROBES)))
    if quick and first is not None:
        order = [first]
    auth_err = False
    for i in order:
        path, pick, aux = PLUG_PROBES[i]
        try:
            j = _plug_get(url, path, user, pw, 1 if quick else 2)
            w = float(pick(j))
            try:
                v, hz = aux(j)
                _PLUG_TL.aux = {"v": float(v) if v is not None else None, "hz": float(hz) if hz is not None else None}
            except (KeyError, TypeError, ValueError):
                _PLUG_TL.aux = {"v": None, "hz": None}
            return w, i, None
        except urllib.error.HTTPError as e:
            auth_err |= e.code == 401
        except Exception:
            continue
    return None, first, "auth" if auth_err else None


def _energy_path():
    return os.path.join(DATA, "energy.json")


def hdd_sleep_count():
    """Wie viele drehende Festplatten schlafen gerade? (hdparm -C weckt keine Platte auf)"""
    n = 0
    for d in os.listdir("/sys/block"):
        if d.startswith(("loop", "ram", "zram", "dm-", "sr", "md", "nbd", "fd")) or not is_rotational(d):
            continue
        if hdd_inferred_asleep(d):                                       # geschätzt aus der Zeit ohne Zugriff: hdparm -C weckt manche Platten
            n += 1
    return n


AUTO_BASE = [None, ""]                              # [Watt, Erklärung] des automatisch geschätzten Zuschlags
VIRTUAL_BLOCK = ("loop", "ram", "zram", "dm-", "sr", "md", "nbd", "fd")


def estimate_base_w():
    """Grobe Schätzung, was der Server außer dem Prozessor verbraucht: Mainboard, RAM, Platten, Netzteil-Verluste."""
    try:
        laptop = any(_read(os.path.join(PSU_DIR, n, "type")).strip() == "Battery" for n in os.listdir(PSU_DIR))
    except OSError:
        laptop = False
    parts = [("Mainboard, Lüfter, Netzwerk", 4.0 if laptop else 8.0)]
    m = re.search(r"MemTotal:\s+(\d+)", _read("/proc/meminfo"))
    gb = int(m.group(1)) / 1048576 if m else 0
    if gb:
        parts.append((f"{gb:.0f} GB Arbeitsspeicher", gb * 0.4))
    n_hdd = n_ssd = n_nvme = 0
    try:
        for d in os.listdir("/sys/block"):
            if d.startswith(VIRTUAL_BLOCK) or _read(f"/sys/block/{d}/removable").strip() == "1":
                continue
            if d.startswith("nvme"):
                n_nvme += 1
            elif is_rotational(d):
                n_hdd += 1
            else:
                n_ssd += 1
    except OSError:
        pass
    for n, w, name in ((n_hdd, 5.0, "Festplatte(n)"), (n_ssd, 1.5, "SSD(s)"), (n_nvme, 2.0, "NVMe-SSD(s)")):
        if n:
            parts.append((f"{n} {name}", n * w))
    loss = sum(w for _, w in parts) * 0.1
    parts.append(("Netzteil-Verluste", loss))
    return round(sum(w for _, w in parts), 1), " + ".join(f"{name} {w:.0f} W" for name, w in parts)


def base_w_of(ec):
    return ec["base_w"] if ec["base_w"] is not None else (AUTO_BASE[0] or 0.0)


class PowerMeter(threading.Thread):
    """Misst den Stromverbrauch (so genau wie die Hardware es hergibt) und rechnet die Ersparnis mit."""

    def __init__(self):
        super().__init__(daemon=True)
        self.counters, self.inst, self.bats = [], [], []
        self.prev, self.found_at, self.plug_idx, self.plug_state = {}, 0.0, None, "none"
        self.t_last, self.t_hdd, self.t_save = time.time(), time.time(), time.time()
        self.stats = {"days": {}, "bins": {"on": {}, "off": {}}, "src": ""}
        try:
            with open(_energy_path()) as f:
                self.stats.update(json.load(f))
        except (OSError, ValueError):
            pass
        self.hmin, self.hhour = collections.deque(maxlen=2880), collections.deque(maxlen=24 * 400)   # Verlauf: Minutenwerte (2 Tage) und Stundenwerte (400 Tage)
        self.am = self.ah = None                                          # laufende Minute / Stunde
        try:
            with open(os.path.join(DATA, "powerhist.json")) as f:
                hj = json.load(f)
            self.hmin.extend(x for x in hj.get("min", []) if isinstance(x, list) and len(x) == 5)
            self.hhour.extend(x for x in hj.get("hour", []) if isinstance(x, list) and len(x) == 5)
        except (OSError, ValueError, AttributeError):
            pass

    def hist_add(self, now, w, eco, est):
        """Einen Messwert in den Verlauf einsortieren (Mittelwert und Spitze pro Minute, daraus pro Stunde)."""
        tm = int(now // 60) * 60
        a = self.am
        if a is None or a[0] != tm:
            if a is not None:
                self._hist_flush(a)
            a = self.am = [tm, 0.0, 0, 0.0, 0, 0]                        # Minute, Summe, Anzahl, Spitze, davon Öko, davon geschätzt
        a[1] += w
        a[2] += 1
        a[3] = max(a[3], w)
        a[4] += 1 if eco else 0
        a[5] += 1 if est else 0

    def _hist_flush(self, a):
        t, s, n, mx, e, es = a
        avg, eco, est = round(s / n, 1), (1 if e * 2 >= n else 0), (1 if es * 2 >= n else 0)
        self.hmin.append([t, avg, round(mx, 1), eco, est])
        th = t // 3600 * 3600
        h = self.ah
        if h is not None and h[0] != th:
            self.hhour.append([h[0], round(h[1] / h[2], 1), round(h[3], 1), round(h[4] / h[2], 2), round(h[5] / h[2], 2)])
            h = self.ah = None
        if h is None:
            h = self.ah = [th, 0.0, 0, 0.0, 0.0, 0.0]                    # Stunde, Summe, Anzahl Minuten, Spitze, Öko-Minuten, geschätzte Minuten
        h[1] += avg
        h[2] += 1
        h[3] = max(h[3], mx)
        h[4] += eco
        h[5] += est

    def discover(self):
        self.counters, self.inst, self.bats = find_power_sensors()
        self.found_at = time.time()
        AUTO_BASE[0], AUTO_BASE[1] = estimate_base_w()
        names = [c["label"] + " (Zähler)" for c in self.counters] + [i["label"] for i in self.inst] + ["Akku " + os.path.basename(b) for b in self.bats]
        with power_lock:
            POWER["sensors"] = names
            POWER["detect"] = {"cpu": any(c["grp"] in ("pkg", "pkg2") for c in self.counters), "psys": any(c["grp"] == "psys" for c in self.counters),
                               "gpu": bool(self.inst), "battery": bool(self.bats)}

    def measure(self, cpu, ec):
        """-> (Watt, Art, Quelle, ganzes Gerät?) oder None, wenn gerade nichts Neues da ist"""
        now = time.time()
        if ec["plug_url"]:
            w, self.plug_idx, err = plug_watts(ec["plug_url"], self.plug_idx, ec.get("plug_user", ""), ec.get("plug_pass", ""))
            self.plug_state = "ok" if w is not None else err or "fail"
            if w is not None:
                return w, "measured", "Smarte Steckdose (ganzer Server)", True
        else:
            self.plug_state = "none"
        for b in self.bats:
            if _read(os.path.join(b, "status")).strip() == "Discharging":
                uw = battery_uw(b)
                if uw:
                    return uw / 1e6, "measured", "Akku-Sensor (ganzes Gerät)", True
        watts = {}
        for c in self.counters:
            val = _num(c["path"])
            if val is None:
                continue
            old, self.prev[c["id"]] = self.prev.get(c["id"]), (val, now)
            if not old or now - old[1] <= 0:
                continue
            d = val - old[0]
            if d < 0:
                d += c["max"]
            watts[c["grp"]] = watts.get(c["grp"], 0.0) + d / (now - old[1]) / 1e6
        if self.counters and not watts:
            return None                                               # erster Durchlauf: noch kein Unterschied messbar
        if "psys" in watts:
            return watts["psys"], "measured", "Plattform-Sensor (ganzer Server)", True
        cpu_w = watts.get("pkg", watts.get("pkg2"))
        if cpu_w is not None:
            gpu = sum(v for v in (_num(i["path"]) for i in self.inst) if v) / 1e6
            base = base_w_of(ec)
            src = "Prozessor-Sensor" + (" + Grafikkarte" if gpu else "") + (" + Zuschlag (automatisch geschätzt)" if ec["base_w"] is None and base
                                                                           else f" + {base:.0f} W Zuschlag" if base else "")
            return cpu_w + gpu + base, "measured", src, False
        return ec["idle_w"] + (ec["max_w"] - ec["idle_w"]) * cpu / 100, "estimated", "Schätzung nach Auslastung (kein Sensor gefunden)", False

    def account(self, w, kind, source, cpu, dt, ec):
        st = self.stats
        if st.get("src") != source:                                   # andere Messart: alter Vergleichswert passt nicht mehr
            st["src"], st["bins"] = source, {"on": {}, "off": {}}
        day = st["days"].setdefault(datetime.now().strftime("%Y-%m-%d"), {"wh": 0.0, "hdd_wh": 0.0, "cpu_wh": 0.0, "hdd_s": 0, "eco_s": 0})
        day["wh"] += w * dt / 3600
        on = bool(ec["on"])
        if on:
            day["eco_s"] += dt
        if kind == "measured":
            b = str(next(i for i, lim in enumerate(CPU_BINS) if cpu < lim))
            s = st["bins"]["on" if on else "off"].setdefault(b, [0.0, 0])
            s[0] += w
            s[1] += 1
            if s[1] > 20000:
                s[0], s[1] = s[0] / 2, s[1] // 2
            off = st["bins"]["off"].get(b)
            if on and off and off[1] >= 12:
                day["cpu_wh"] += (off[0] / off[1] - w) * dt / 3600
        if time.time() - self.t_hdd >= 60:                            # Festplatten-Schlaf: pro schlafender Platte ca. ec["hdd_w"] Watt gespart
            span, self.t_hdd = time.time() - self.t_hdd, time.time()
            n = hdd_sleep_count()
            day["hdd_s"] += int(span * n)
            day["hdd_wh"] += ec["hdd_w"] * n * span / 3600

    def save(self):
        days = sorted(self.stats["days"])
        for d in days[:-400]:
            self.stats["days"].pop(d, None)
        tmp = _energy_path() + ".tmp"
        try:
            with open(tmp, "w") as f:
                json.dump(self.stats, f)
            os.replace(tmp, _energy_path())
            hp = os.path.join(DATA, "powerhist.json")
            with open(hp + ".tmp", "w") as f:
                json.dump({"min": list(self.hmin), "hour": list(self.hhour)}, f)
            os.replace(hp + ".tmp", hp)
        except OSError:
            pass
        self.t_save = time.time()

    def run(self):
        while True:
            time.sleep(POWER_INTERVAL)
            try:
                if time.time() - self.found_at > 600:
                    self.discover()
                ec = eco_cfg()
                cpu = (SAMPLER.snapshot(False).get("cpu", 0) if SAMPLER else 0) or 0
                now = time.time()
                dt, self.t_last = min(now - self.t_last, 60), now
                r = self.measure(cpu, ec)
                if (ec["plug_url"] or GRID.last_seen) and grid_cfg()["mode"] == "off":          # ist der Wächter an, fragt er die Steckdose selbst (viel öfter)
                    a = plug_aux()
                    GRID.feed(a["v"] if self.plug_state == "ok" else None, a["hz"] if self.plug_state == "ok" else None, self.plug_state == "ok", bool(ec["plug_url"]))
                if r is None:
                    continue
                w, kind, source, full = r
                with power_lock:
                    POWER.update(watts=round(w, 1), kind=kind, source=source, full=full, plug=self.plug_state)
                self.account(w, kind, source, cpu, dt, ec)
                self.hist_add(now, w, ec["on"], kind == "estimated")
                if now - self.t_save > 120:
                    self.save()
            except Exception as e:
                audit("system", f"Strom-Messung: {type(e).__name__}: {e}")


