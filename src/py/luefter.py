# Datei: py/luefter.py
# Lüftersteuerung: Lüfter und Temperaturzonen erkennen, Kennlinien (leise, ausgewogen, kühl), Regelung mit
# Schutz vor Überhitzung, Treiber für Mainboard-Chips.

# ================================================================ LÜFTERSTEUERUNG
FC_BASE = "/sys/class/hwmon"
FC_CPU_CHIPS = ("k10temp", "coretemp", "zenpower", "cpu_thermal", "x86_pkg_temp")
FC_DISK_CHIPS = ("drivetemp", "nvme")
FC_BOARD_SKIP = re.compile(r"tsi|diode|peci|tctl|tdie|cpu|core|package|ccd", re.I)          # Fühler am Prozessor selbst zählen nicht zum Gehäuse
FC_HOT = 80.0                                                       # ab hier drehen alle geregelten Lüfter immer voll auf
FC_ZONES = ("auto", "cpu", "case", "both")
FC_MODES = {"leise": {"down": 60.0, "floor": 20}, "normal": {"floor": 35, "up": 10.0, "down": 30.0}, "kuehl": {"floor": 50, "up": 3.0, "down": 15.0}}
FC_CURVES = {"cpu": {"normal": [(0, 35), (45, 35), (55, 50), (65, 70), (72, 90), (78, 100), (80, 100)],
                     "kuehl": [(0, 50), (40, 50), (50, 65), (60, 85), (68, 100), (80, 100)]},
             "case": {"normal": [(0, 35), (36, 35), (44, 55), (52, 80), (60, 100)],
                      "kuehl": [(0, 50), (34, 50), (42, 70), (50, 90), (56, 100)]}}
FC_ORIG = os.path.join(DATA, "fan_orig.json")                       # was das Mainboard vorher eingestellt hatte (für die Rückgabe, auch nach einem Absturz)


def fc_interp(curve, x):
    if x <= curve[0][0]:
        return float(curve[0][1])
    for (x0, y0), (x1, y1) in zip(curve, curve[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0) if x1 > x0 else float(y1)
    return float(curve[-1][1])


def fc_knee(zone, idle, adj=0.0):
    """Ab welcher Temperatur der Leise-Modus überhaupt anfängt hochzudrehen: etwas über dem gelernten Leerlauf, dazu die Anpassung, die das ServerPanel aus den Tageshöchstwerten gelernt hat."""
    if zone == "cpu":
        return max(48.0, min(60.0, (max(52.0, min(58.0, idle + 18)) if idle is not None else 54.0) + adj))
    return max(34.0, min(48.0, (max(38.0, min(46.0, idle + 8)) if idle is not None else 42.0) + adj))


def fc_curve(zone, mode, knee):
    """Kennlinie Temperatur -> Lüfter in Prozent. Im Leise-Modus sind die Werte „Prozent über dem Minimum“: bis zum Knie bleibt der Lüfter auf seinem Minimum."""
    if mode == "leise":
        k = knee
        return [(0, 0), (k, 0), (k + 7, 15), (k + 13, 40), (k + 19, 70), (80, 100)] if zone == "cpu" else [(0, 0), (k, 0), (k + 6, 15), (k + 12, 40), (k + 18, 70), (k + 24, 100)]
    return FC_CURVES[zone][mode]


def fc_heat(temps):
    """Die Fühler, nach denen geregelt wird. cpu: Prozessor. disk: heißeste Platte. case: Gehäuse = Mainboard-Fühler (ohne die am Prozessor), Platte +5 Grad,
    und der Prozessor mit 25 Grad Abstand (wird er heiß, hilft auch das Gehäuse). None = kein Prozessor-Fühler."""
    cpu = max((t["c"] for t in temps if t.get("chip") in FC_CPU_CHIPS), default=None)
    if cpu is None:
        return None
    disk = max((t["c"] for t in temps if t.get("chip") in FC_DISK_CHIPS), default=None)
    board = max((t["c"] for t in temps if t.get("chip") not in FC_CPU_CHIPS + FC_DISK_CHIPS and not FC_BOARD_SKIP.search(t.get("label", "")) and 10 < t["c"] < 90), default=None)
    case = max([cpu - 25] + ([board] if board is not None else []) + ([disk + 5] if disk is not None else []))
    return {"heat": cpu, "cpu": cpu, "disk": disk, "board": board, "case": case}


def fc_zone_guess(hw, cid):
    """Welcher Fühler gehört zu diesem Lüfter? -> (Zone, Grund). Der Name des Anschlusses verrät es oft; sonst gilt die Regel: Anschluss 1 ist meist der Prozessor-Lüfter."""
    t = (hw or "").lower()
    if re.search(r"pump|aio", t):
        return "pump", "Name: Pumpe"
    if "cpu" in t:
        return "cpu", "am Namen erkannt"
    if re.search(r"sys|chassis|case|geh|cha|rear|front|exhaust|intake", t):
        return "case", "am Namen erkannt"
    return ("cpu", "vermutet: Anschluss 1 ist meist der Prozessor-Lüfter") if cid.split(":")[-1] == "1" else ("case", "vermutet: ein Gehäuse-Lüfter")


def fc_channels(base=FC_BASE):
    """Alle Lüfteranschlüsse, die Linux regeln darf (Mainboard-Chip mit pwm und pwm_enable)."""
    out = []
    try:
        chips = sorted(os.listdir(base))
    except OSError:
        return out
    for h in chips:
        hp = os.path.join(base, h)
        try:
            names = sorted(os.listdir(hp))
        except OSError:
            continue
        chip = _read(os.path.join(hp, "name")).strip() or h
        for fn in names:
            m = re.fullmatch(r"pwm(\d+)", fn)
            if not m:
                continue
            pw, en = os.path.join(hp, fn), os.path.join(hp, f"pwm{m.group(1)}_enable")
            try:
                if not (os.stat(pw).st_mode & 0o200 and os.stat(en).st_mode & 0o200):          # nur Anschlüsse, die der Treiber beschreibbar anbietet (os.access würde für root immer „ja“ sagen)
                    continue
            except OSError:
                continue
            fan = os.path.join(hp, f"fan{m.group(1)}_input")
            out.append({"id": f"{chip}:{m.group(1)}", "pwm": pw, "enable": en, "fan": fan if os.path.exists(fan) else "",
                        "hw": _read(os.path.join(hp, f"fan{m.group(1)}_label")).strip()})
    return out


def fc_cfg():
    with cfg_lock:
        c = dict(CFG.get("fanctl") or {})
    z = c.get("zones") if isinstance(c.get("zones"), dict) else {}
    return {"on": bool(c.get("on")), "mode": c.get("mode") if c.get("mode") in FC_MODES else "leise",
            "ch": [x for x in (c.get("ch") or []) if isinstance(x, str)][:16], "zones": {k: v for k, v in z.items() if isinstance(k, str) and v in FC_ZONES},
            "cal": c.get("cal") if isinstance(c.get("cal"), dict) else {}, "learn": c.get("learn") if isinstance(c.get("learn"), dict) else {},
            "autocal": c.get("autocal") is not False}


def fc_save(**kw):
    with cfg_lock:
        c = dict(CFG.get("fanctl") or {})
        c.update(kw)
        CFG["fanctl"] = c
        save_config()


class FcZone:
    """Ein Temperaturbereich (Prozessor oder Gehäuse) mit eigenem Lernen und eigener Glättung."""

    def __init__(self, name, now):
        self.name, self.t_start = name, now
        self.idle, self.spikes, self.low, self.spike_t, self.last_min, self.pct, self.hist = None, [], collections.deque(), None, 0.0, None, collections.deque()
        self.peaks, self.spike_peak, self.day_max, self.day_t0, self.adj = [], 0.0, None, None, 0.0
        self.hi, self.lo = (8.0, 4.0) if name == "cpu" else (4.0, 2.0)               # ab wann eine Lastspitze beginnt und endet (über dem Leerlauf)
        self.cap, self.blocked = (50.0, False) if name == "cpu" else (42.0, False)     # wärmer als das kann kein Leerlauf sein: dann wird (noch) nichts gelernt
        self.ceil, self.cool = (72.0, 60.0) if name == "cpu" else (52.0, 44.0)         # Tageshöchstwert, ab dem der Lüfter früher reagieren soll, und darunter, ab dem er später reagieren darf
        self.rate = 0.0

    def load(self, d):
        try:
            self.idle = float(d["idle"]) if d.get("idle") is not None else None
            self.spikes = [float(x) for x in (d.get("spikes") or [])][-40:]
            self.peaks = [float(x) for x in (d.get("peaks") or [])][-40:]
            self.adj = max(-6.0, min(4.0, float(d.get("adj") or 0.0)))
        except (TypeError, ValueError, AttributeError):
            self.idle, self.spikes, self.peaks, self.adj = None, [], [], 0.0

    def dump(self):
        return {"idle": round(self.idle, 1) if self.idle is not None else None, "spikes": self.spikes, "peaks": self.peaks, "adj": round(self.adj, 1)}

    def tau_up(self):
        """Wie träge der Lüfter beim Hochdrehen sein darf: Dauern Lastspitzen bei dir meist nur kurz, wartet er länger (leiser), sind sie lang, reagiert er schneller."""
        if len(self.spikes) < 4:
            return 25.0
        t = 120.0 / (1 + statistics.median(self.spikes) / 20.0)
        if len(self.peaks) >= 4:                                                    # Spitzen, die hoch hinaus gehen, ernster nehmen
            pk = statistics.median(self.peaks)
            t *= 0.6 if pk >= 20 else 0.8 if pk >= 12 else 1.0
        return max(6.0, min(60.0, t))

    def feed_day(self, now, x):
        """Lernt aus dem Tageshöchstwert: wurde es bei Mega leise zu heiß, setzt es die Schwelle tiefer (früher reagieren), blieb es lange kühl, darf sie langsam wieder höher."""
        self.day_max = x if self.day_max is None else max(self.day_max, x)
        if self.day_t0 is None:
            self.day_t0 = now
        elif now - self.day_t0 >= 86400:
            if self.day_max >= self.ceil:
                self.adj = max(-6.0, self.adj - 1.0)
            elif self.day_max < self.cool:
                self.adj = min(4.0, self.adj + 0.5)
            self.day_max, self.day_t0 = None, now
            return True
        return False

    def trend(self, now, x):
        """Anstieg in Grad pro Sekunde über die letzten 20 Sekunden."""
        self.hist.append((now, x))
        while self.hist and now - self.hist[0][0] > 20:
            self.hist.popleft()
        return (x - self.hist[0][1]) / max(1.0, now - self.hist[0][0]) if len(self.hist) > 3 else 0.0

    def learn(self, now, x):
        """True, wenn sich etwas Gelerntes geändert hat."""
        changed = False
        self.low.append((now, x))
        while self.low and now - self.low[0][0] > 600:
            self.low.popleft()
        if now - self.last_min >= 60:
            self.last_min = now
            if self.low and now - self.low[0][0] >= 540:
                low = min(v for _, v in self.low)
                if self.idle is None:
                    self.blocked = low > self.cap                                              # Server war die ganze Zeit zu warm oder ausgelastet: kein Leerlauf erkennbar, später noch einmal
                    if not self.blocked:
                        self.idle, changed = low, True
                else:
                    self.idle += (0.03 if low < self.idle else 0.004) * (low - self.idle)      # nach unten schnell (kühlere Tage), nach oben nur langsam (damit Dauerlast den Leerlauf nicht verschiebt)
                    changed = True
        if self.idle is not None:
            if self.spike_t is None and x > self.idle + self.hi:
                self.spike_t, self.spike_peak = now, x - self.idle
            elif self.spike_t is not None:
                self.spike_peak = max(self.spike_peak, x - self.idle)
                if x < self.idle + self.lo:
                    dur, self.spike_t = now - self.spike_t, None
                    if dur >= 3:
                        self.spikes = (self.spikes + [round(dur)])[-40:]
                        self.peaks = (self.peaks + [round(self.spike_peak)])[-40:]
                        changed = True
        return changed

    def reset(self, now):
        self.idle, self.spikes, self.low, self.spike_t, self.pct, self.hist, self.t_start = None, [], collections.deque(), None, None, collections.deque(), now
        self.peaks, self.day_max, self.day_t0, self.adj, self.blocked = [], None, None, 0.0, False
        self.rate = 0.0


class FanCtl:
    """Regelt die Lüfter nach der Temperatur, jeden Lüfter nach seinem passenden Fühler (Prozessor-Lüfter nach dem Prozessor, Gehäuse-Lüfter nach Gehäuse, Platten und Mainboard).
    Sicherheitsregeln: ab 80 Grad am Prozessor immer Vollgas, nie unter die gemessene Mindestdrehzahl, bei jedem Problem (kein Sensor, Schreibfehler,
    Beenden des ServerPanels) bekommt das Mainboard die Regelung zurück."""

    def __init__(self, base=FC_BASE, temps_fn=None, now_fn=time.time, sleep_fn=time.sleep, orig_file=None):
        self.base, self.temps, self.now, self.sleep = base, temps_fn or read_temps, now_fn, sleep_fn
        self.orig_file = orig_file or FC_ORIG
        self.lock = threading.RLock()
        self.active = {}                     # Anschluss -> {enable, pwm, o_en, o_pwm}
        self.t_last, self.last_w, self.chpct = None, {}, {}
        self.err, self.fail_until = "", 0.0
        self.zones = {"cpu": FcZone("cpu", 0.0), "case": FcZone("case", 0.0)}
        self.last_save, self.loaded = 0.0, False
        self.pr = {}                         # Selbstfindung des Mindestwerts je Anschluss
        self.resp, self.unresp = {}, set()   # Reaktionsprüfung: Lüfter, die beim Aufdrehen nicht schneller werden, bekommt das Mainboard zurück
        self.seen_spin, self.lowrpm, self.boost, self.kick = {}, {}, {}, {}      # Stillstands-Schutz: steht ein Lüfter auf dem Mindestwert still, wird der Wert angehoben
        self.kicks, self.dead = {}, set()    # Lüfter, die auch nach dem Anheben nicht anlaufen (abgesteckt oder defekt)
        self.cal = {"running": False, "pct": 100, "msg": "", "ok": None}
        self.info = {}

    # ---- Merken, was das Mainboard vorher eingestellt hatte
    def _orig_load(self):
        try:
            with open(self.orig_file) as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _orig_save(self, d):
        try:
            if d:
                tmp = self.orig_file + ".tmp"
                with open(tmp, "w") as f:
                    json.dump(d, f)
                os.replace(tmp, self.orig_file)
            elif os.path.exists(self.orig_file):
                os.remove(self.orig_file)
        except OSError:
            pass

    @staticmethod
    def _w(path, val):
        with open(path, "w") as f:
            f.write(str(val))

    def controlled(self):
        return set(self.active)

    def _restore(self, o):
        try:
            self._w(o["enable"], o["o_en"])
            if o["o_en"] == 1:
                self._w(o["pwm"], o["o_pwm"])
        except (OSError, KeyError):
            pass

    def _save_learn(self):
        fc_save(learn={k: z.dump() for k, z in self.zones.items()})

    def release(self, msg=""):
        """Gibt alle Lüfter ans Mainboard zurück."""
        with self.lock:
            orig = self._orig_load()
            for o in list(self.active.values()) + [x for k, x in orig.items() if k not in self.active and isinstance(x, dict)]:
                self._restore(o)
            self.active.clear()
            self._orig_save({})
            self.last_w, self.chpct = {}, {}
            for z in self.zones.values():
                z.pct = None
            if msg:
                self.err = msg
            if self.loaded and any(z.idle is not None for z in self.zones.values()):
                self._save_learn()

    def _takeover(self, ch):
        if ch["id"] in self.active:
            return
        orig = self._orig_load()
        o = orig.get(ch["id"])
        if not isinstance(o, dict) or "o_en" not in o:
            try:
                o = {"enable": ch["enable"], "pwm": ch["pwm"], "o_en": int(_read(ch["enable"]).strip()), "o_pwm": int(_read(ch["pwm"]).strip())}
            except ValueError:
                raise OSError("Der Lüfteranschluss meldet keinen gültigen Wert.")
            orig[ch["id"]] = o
            self._orig_save(orig)                                   # zuerst merken, dann übernehmen
        self._w(ch["enable"], 1)
        self.active[ch["id"]] = o

    def _load(self, cfg):
        l = cfg["learn"]
        if "cpu" not in l and "idle" in l:                           # altes Format (nur Prozessor)
            l = {"cpu": l}
        for k, z in self.zones.items():
            z.load(l.get(k) or {})
        now = self.now()
        for z in self.zones.values():
            z.t_start = now
        self.loaded = True

    def reset_learn(self):
        with self.lock:
            for z in self.zones.values():
                z.reset(self.now())
            self.pr, self.resp, self.unresp = {}, {}, set()
            self.seen_spin, self.lowrpm, self.boost, self.kick = {}, {}, {}, {}
            self.kicks, self.dead = {}, set()
            self.cal = {"running": False, "pct": 100, "msg": "", "ok": None}
            fc_save(learn={}, cal={})

    def zone_of(self, ch, cfg):
        """Welcher Fühler gilt für diesen Lüfter? -> (Zone, Grund). Eigene Wahl vor Automatik."""
        want = cfg["zones"].get(ch["id"], "auto")
        guess, why = fc_zone_guess(ch.get("hw", ""), ch["id"])
        if want in ("cpu", "case", "both"):
            return want, "von dir gewählt"
        return guess, why

    def _probe_step(self, ch, cfg, now, calm, floor):
        """Findet den Mindestwert eines Lüfters selbst heraus: Im ruhigen, kühlen Betrieb senkt es die Drehzahl in kleinen Schritten, bis der Lüfter zu stocken beginnt,
        geht dann mit etwas Abstand wieder hoch, prüft zehn Minuten lang, ob er stabil dreht, und beobachtet später, ob er langsamer wird (Staub, Alter).
        Gibt die Drehzahl in Prozent zurück, die gerade erprobt werden soll, oder None."""
        cid = ch["id"]
        cal = cfg["cal"].get(cid) or {}
        p = self.pr.setdefault(cid, {"phase": "wait", "since": None})
        rpm = self._rpm(ch) if ch["fan"] else 0

        def save(pct, rpm_ref, plateau=False):
            c = dict(fc_cfg()["cal"])
            c[cid] = {"min_pct": round(pct, 1), "min_rpm": rpm_ref, "auto": True, "t": int(now), "rpm_full": (cal or {}).get("rpm_full"), "plateau": plateau}
            fc_save(cal=c)
            if not self.cal.get("running"):
                self.cal = {"running": False, "pct": 100, "msg": "", "ok": None}           # die Meldung vom Einmessen von Hand ist damit überholt
        forced = bool(p.get("forced"))
        if not ch["fan"] or (not cfg["autocal"] and not forced) or cfg["mode"] != "leise" or (cal and not cal.get("auto") and not forced):
            p.update(phase="off" if not (cal and not cal.get("auto")) else "manual", since=None, forced=False)
            return None
        ph = p["phase"]
        if ph in ("off", "manual"):
            p.update(phase="wait", since=None)
            ph = "wait"
        if ph == "wait":
            if cal.get("auto") and now - cal.get("t", 0) < 30 * 86400:
                p.update(phase="done", drift=0, next=now + 600, forced=False)
                return None
            if not calm or rpm < 60:
                p["since"] = None
                return None
            if p["since"] is None:
                p["since"] = now
            if now - p["since"] >= 60:                                                # erst nach einer ruhigen Minute loslegen
                p.update(phase="down", ref_pct=floor, ref_rpm=rpm, pct=max(2.0, floor - 1.0), next=now + 45, plateau=False)
            return None
        if ph == "down":
            if not calm:
                p.update(phase="wait", since=None)                                    # nicht mehr ruhig: zurück zum bisherigen Wert
                return None
            if now < p["next"]:
                return p["pct"]
            expect = p["ref_rpm"] * p["pct"] / p["ref_pct"]
            hard = rpm < max(40, 0.55 * expect)                                       # der Lüfter stockt: viel langsamer als die Kennlinie erwarten lässt oder praktisch Stillstand
            if hard:                                                                  # hier ist die Grenze. Eine feste Drehzahl-Grenze gibt es nicht: manche Lüfter laufen noch mit 100 U/min
                p.update(phase="restart", new=max(2.0, p["pct"] + 5.0), next=now + 12)
                return 60.0
            if p["pct"] <= p["ref_pct"] - 4 and rpm >= 0.93 * p["ref_rpm"]:
                p["plateau"] = True                                                   # bei weniger Prozent gleich schnell: eingebaute Mindestdrehzahl, aber weiter nach unten schauen (viele Lüfter werden ganz unten doch noch langsamer)
            if p["pct"] <= 2.0:
                p.update(phase="verify", new=2.0, vstart=now, vtry=0)
                return 2.0
            p["pct"] = max(2.0, p["pct"] - (3.0 if p.get("plateau") else 1.0))      # solange sich nichts ändert, gröbere und schnellere Schritte
            p["next"] = now + (30 if p.get("plateau") else 45)
            return p["pct"]
        if ph == "restart":
            if now < p["next"]:
                return 60.0
            p.update(phase="verify", vstart=now, vtry=0)
            return p["new"]
        if ph == "verify":
            if not calm:
                p["vstart"] = now                                                     # Prüfung pausiert, bis es wieder ruhig ist
                return None
            if now - p["vstart"] < 600:
                return p["new"]
            expect = p["ref_rpm"] * p["new"] / p["ref_pct"]
            if rpm >= 0.8 * expect or p["vtry"] >= 3:
                save(p["new"] + (6.0 if rpm < 0.8 * expect else 0.0), rpm, bool(p.get("plateau")) and rpm >= 0.8 * expect)
                p.update(phase="done", drift=0, next=now + 600, forced=False)
                return None
            p.update(new=min(40.0, p["new"] + 3.0), vstart=now, vtry=p["vtry"] + 1)    # nicht stabil: etwas höher und noch einmal prüfen
            return p["new"]
        if ph == "done":
            if cal.get("auto") and now - cal.get("t", 0) >= 30 * 86400 and calm:
                p.update(phase="wait", since=None)                                    # nach einem Monat noch einmal nach unten tasten
                return None
            if now >= p.get("next", 0) and calm and cal.get("min_rpm") and rpm:
                p["next"] = now + 600
                p["drift"] = p.get("drift", 0) + 1 if rpm < 0.8 * cal["min_rpm"] else 0
                if p["drift"] >= 3:                                                   # läuft bei gleichem Wert langsamer als früher: Wert anheben
                    newp = min(40.0, cal["min_pct"] + 2.0)
                    save(newp, cal["min_rpm"] * newp / cal["min_pct"])
                    p["drift"] = 0
            return None
        return None

    def probe_text(self, cid):
        p = self.pr.get(cid)
        if not p:
            return ""
        ph = p["phase"]
        if ph == "down":
            return f"Tastet sich nach unten: {p['pct']:.0f} % …"
        if ph == "restart":
            return "Hat die Grenze gefunden, läuft kurz wieder an …"
        if ph == "verify":
            return f"Prüft den Mindestwert ({p['new']:.0f} %), noch {max(0, round((600 - (self.now() - p['vstart'])) / 60))} Min …"
        if ph == "wait":
            return "Wartet auf eine ruhige, kühle Phase, um den Mindestwert zu finden."
        return ""

    # ---- Regeln
    def tick(self):
        with self.lock:
            now = self.now()
            cfg = fc_cfg()
            if not self.loaded:
                self._load(cfg)
            if not cfg["on"]:
                if self.active or os.path.exists(self.orig_file):
                    self.release()
                return
            if self.cal["running"] or now < self.fail_until:
                return
            chans = {c["id"]: c for c in fc_channels(self.base)}
            sel = [chans[i] for i in cfg["ch"] if i in chans and i not in self.unresp]
            if not sel:
                self.release("Der gewählte Lüfteranschluss ist nicht mehr da oder reagiert nicht auf die Steuerung. Das Mainboard regelt wieder." if not self.unresp else self.err)
                self.fail_until = now + 30
                return
            hi = fc_heat(self.temps())
            if hi is None:
                self.release("Kein Temperatursensor für den Prozessor gefunden. Das Mainboard regelt wieder.")
                self.fail_until = now + 30
                return
            self.info = hi
            try:
                for i in [i for i in self.active if i not in {c["id"] for c in sel}]:           # abgewählter Lüfter: zurückgeben
                    self._restore(self.active.pop(i))
                    self.last_w.pop(i, None)
                for ch in sel:
                    self._takeover(ch)
                self.err = self.err if (self.unresp or self.dead) else ""
                mode = cfg["mode"]
                m = FC_MODES[mode]
                dt = max(0.1, min(10.0, now - self.t_last)) if self.t_last else 2.0
                self.t_last = now
                dirty = False
                urgent_all = False
                for zn, z in self.zones.items():
                    x = hi[zn]
                    dirty = z.learn(now, x) or dirty
                    z.rate = z.trend(now, x)
                    dirty = z.feed_day(now, x) or dirty
                    rate = z.rate
                    xe = x + (min(5.0, rate * 8.0) if mode != "leise" and rate > 0.3 else 0.0)        # schnell steigend: schon etwas früher reagieren (nicht im Leise-Modus, dort zählt nur, was bleibt)
                    target = fc_interp(fc_curve(zn, mode, fc_knee(zn, z.idle, z.adj)), xe)
                    if hi["disk"] is not None and hi["disk"] >= 52:
                        target = max(target, 80.0)
                    if hi["cpu"] >= FC_HOT or (hi["disk"] is not None and hi["disk"] >= 58):
                        target = 100.0
                    urgent = target >= 85 or hi["cpu"] >= 72
                    urgent_all = urgent_all or urgent
                    if z.pct is None:
                        z.pct = max(target, 30.0)                                                  # beim Start erst sicher, dann sanft herunter
                    elif target > z.pct:
                        z.pct = target if urgent else z.pct + (target - z.pct) * min(1.0, dt / (m.get("up") or z.tau_up()))
                    else:
                        z.pct += (target - z.pct) * min(1.0, dt / m["down"])
                if dirty and now - self.last_save >= 600:
                    self.last_save = now
                    self._save_learn()
                for ch in sel:
                    zone, _ = self.zone_of(ch, cfg)
                    zl = {"cpu": ["cpu"], "case": ["case"], "both": ["cpu", "case"], "pump": ["cpu"]}[zone]
                    zp = [self.zones[k].pct for k in zl]
                    calm_ch = (not urgent_all and (hi["disk"] is None or hi["disk"] < 45) and hi["cpu"] < 50
                               and all(self.zones[k].idle is not None and hi[k] < self.zones[k].idle + 6 and self.zones[k].pct < 3 for k in zl))
                    calv = float(cfg["cal"].get(ch["id"], {}).get("min_pct") or 0)
                    floor = (calv if calv and mode == "leise" else max(calv, float(m["floor"]))) if zone != "pump" else max(calv, float(m["floor"]), 60.0)   # nie unter den gefundenen Mindestwert
                    floor = min(70.0, floor + self.boost.get(ch["id"], 0.0))
                    forced_ok = bool(self.pr.get(ch["id"], {}).get("forced")) and hi["cpu"] < 60 and (hi["disk"] is None or hi["disk"] < 50) and not urgent_all
                    pr = self._probe_step(ch, cfg, now, calm_ch or forced_ok, floor) if zone != "pump" else None
                    pct = pr if pr is not None else max(max(zp), floor)
                    if pr is None and self.kick.get(ch["id"], 0) > now:
                        pct = max(pct, 60.0)                                                  # steht der Lüfter, braucht er zum Wiederanlaufen mehr als den Mindestwert
                    if ch["fan"] and pr is None and self.kick.get(ch["id"], 0) <= now:
                        rpm_c = self._rpm(ch)
                        if rpm_c >= 100:
                            self.seen_spin[ch["id"]], self.lowrpm[ch["id"]] = True, None
                            self.dead.discard(ch["id"])
                        elif rpm_c < 30 and self.seen_spin.get(ch["id"]) and pct >= 8 and self.last_w.get(ch["id"]) is not None and ch["id"] not in self.dead:
                            t0 = self.lowrpm.get(ch["id"]) or now
                            self.lowrpm[ch["id"]] = t0
                            if now - t0 >= 20:                                                # steht seit 20 Sekunden still: Mindestwert um 5 Prozent anheben und neu anlaufen lassen
                                self.kicks[ch["id"]] = [x for x in self.kicks.get(ch["id"], []) if now - x < 600] + [now]
                                if len(self.kicks[ch["id"]]) >= 3:                              # auch nach dem Anheben dreht er nicht: abgesteckt oder defekt, nicht endlos weiter anheben
                                    self.dead.add(ch["id"])
                                    self.boost.pop(ch["id"], None)
                                    self.err = f"Der Lüfter an Anschluss {ch['id'].split(':')[-1]} dreht nicht, auch nicht mit mehr Leistung. Ist er abgesteckt oder defekt?"
                                    continue
                                self.boost[ch["id"]] = min(40.0, self.boost.get(ch["id"], 0.0) + 5.0)
                                self.kick[ch["id"]] = now + 12
                                self.lowrpm[ch["id"]] = None
                                self.last_w.pop(ch["id"], None)
                                self.pr.pop(ch["id"], None)
                                audit("system", f"Lüftersteuerung: {ch['id']} stand beim Mindestwert still, Mindestwert angehoben")
                    self.chpct[ch["id"]] = pct
                    val = round(pct * 2.55)
                    last = self.last_w.get(ch["id"])
                    if ch["fan"] and last is not None and val - last >= 80 and ch["id"] not in self.resp:
                        self.resp[ch["id"]] = {"t": now, "rpm0": self._rpm(ch)}                  # größerer Sprung nach oben: gleich prüfen, ob der Lüfter folgt
                    if last is None or urgent_all or pr is not None or abs(val - last) >= 8 or val >= 255 or (pct <= floor + 0.5 and val != last):         # auf dem Minimum immer genau auf den Mindestwert stellen
                        self._w(ch["pwm"], max(0, min(255, val)))
                        self.last_w[ch["id"]] = val
                    rs = self.resp.get(ch["id"])
                    if rs and now - rs["t"] >= 25:
                        self.resp.pop(ch["id"], None)
                        rpm_now = self._rpm(ch)
                        if rs["rpm0"] >= 100 and (self.last_w.get(ch["id"]) or 0) >= 150 and rpm_now < 1.25 * rs["rpm0"]:
                            self._restore(self.active.pop(ch["id"], {}) or {})
                            self.unresp.add(ch["id"])
                            self.last_w.pop(ch["id"], None)
                            self.err = f"Der Lüfter an Anschluss {ch['id'].split(':')[-1]} wird nicht schneller, wenn das ServerPanel ihn aufdreht ({rs['rpm0']} → {rpm_now} U/min). Er wird nicht geregelt, das Mainboard übernimmt ihn wieder."
                            notify("fan", "🌀 " + self.err, key="unresp" + ch["id"])
            except OSError as e:
                self.release("Das Mainboard hat die Steuerung abgelehnt (" + str(e)[:80] + "). Es regelt wieder.")
                self.fail_until = now + 300

    def _rpm(self, ch):
        try:
            return int(_read(ch["fan"]).strip())
        except ValueError:
            return 0

    # ---- Mindestwert jetzt suchen: dieselbe Suche wie die automatische, nur sofort (so kommt immer derselbe Wert heraus)
    def calibrate(self):
        with self.lock:
            cfg = fc_cfg()
            if not cfg["on"]:
                raise ApiError("Schalte zuerst die Lüftersteuerung ein.")
            if cfg["mode"] != "leise":
                raise ApiError("Der Mindestwert wird im Modus „Mega leise“ gesucht. Wähle ihn zuerst.")
            chans = {c["id"]: c for c in fc_channels(self.base)}
            sel = [chans[i] for i in cfg["ch"] if i in chans and chans[i]["fan"] and i not in self.unresp]
            if not sel:
                raise ApiError("Wähle zuerst mindestens einen Lüfter aus, der seine Drehzahl meldet.")
            hi = fc_heat(self.temps())
            if hi is None:
                raise ApiError("Kein Temperatursensor für den Prozessor gefunden.")
            if hi["cpu"] > 60:
                raise ApiError(f"Der Server ist gerade zu warm ({hi['cpu']:.0f} °C). Suche den Mindestwert, wenn er kühler ist.")
            c = dict(cfg["cal"])
            for ch in sel:
                c.pop(ch["id"], None)
                self.pr[ch["id"]] = {"phase": "wait", "since": self.now() - 61, "forced": True}
            fc_save(cal=c)
            self.cal = {"running": False, "pct": 100, "msg": "", "ok": None}

    def state(self):
        cfg = fc_cfg()
        chans = fc_channels(self.base)
        fans = {f["id"]: f for f in read_fans(self.base)}
        rows = []
        for c in chans:
            f = fans.get(c["id"])
            zone, why = self.zone_of(c, cfg)
            rows.append({"id": c["id"], "label": f["label"] if f else "Anschluss " + c["id"].split(":")[-1], "hw": c["hw"], "rpm": f["rpm"] if f else None, "has_fan": bool(f),
                         "selected": c["id"] in cfg["ch"], "cal_min": (cfg["cal"].get(c["id"]) or {}).get("min_pct"),
                         "zone": zone, "zone_set": cfg["zones"].get(c["id"], "auto"), "zone_why": why, "pct": round(self.chpct[c["id"]]) if c["id"] in self.chpct else None,
                         "unresp": c["id"] in self.unresp, "plateau": bool((cfg["cal"].get(c["id"]) or {}).get("plateau")),
                         "cal_rpm": (cfg["cal"].get(c["id"]) or {}).get("min_rpm"), "cal_auto": bool((cfg["cal"].get(c["id"]) or {}).get("auto")), "probe": self.probe_text(c["id"]) if cfg["on"] and cfg["autocal"] and cfg["mode"] == "leise" else ""})
        hi = fc_heat(self.temps())
        with self.lock:
            lr = {k: {"idle": round(z.idle, 1) if z.idle is not None else None, "n": len(z.spikes), "tau_up": round(z.tau_up()), "median": round(statistics.median(z.spikes)) if z.spikes else None,
                      "peak": round(statistics.median(z.peaks)) if z.peaks else None, "adj": round(z.adj, 1), "blocked": z.blocked and z.idle is None} for k, z in self.zones.items()}
            return {"supported": bool(chans), "on": cfg["on"], "autocal": cfg["autocal"], "active": bool(self.active), "mode": cfg["mode"], "channels": rows,
                    "heat": round(hi["cpu"], 1) if hi else None, "cpu": hi["cpu"] if hi else None, "disk": hi["disk"] if hi else None, "case": round(hi["case"], 1) if hi else None, "board": hi["board"] if hi else None,
                    "pct": round(max(self.chpct.values())) if self.chpct else None, "err": self.err, "learn": lr,
                    "cal": dict(self.cal, msg="" if (not self.cal.get("running") and self.cal.get("t") and time.time() - self.cal["t"] > 600) else self.cal.get("msg", "")),
                    "diag": fc_diag(self.base) if not chans else {"code": "", "chip": "", "text": ""},
                    "driver": {"running": DRV["running"], "step": DRV["step"], "err": DRV["err"], "ok": DRV["ok"], "log": DRV["log"][-10:], "secure_boot": secure_boot(), "installed": os.path.exists(DRV_LOAD)}}


FANCTL = FanCtl()


# ---- Treiber für Mainboards, deren Standard-Treiber die Lüfter nur anzeigt (Chip NCT6687)
DRV_URL = "https://github.com/Fred78290/nct6687d"
DRV_CHIPS = ("nct6687", "nct6683")
DRV_CONF = "/etc/modprobe.d/serverpanel-nct6687.conf"
DRV_LOAD = "/etc/modules-load.d/serverpanel-nct6687.conf"
DRV_DIR = os.path.join(DATA, "nct6687d")
DRV = {"running": "", "step": "", "err": "", "ok": None, "log": []}
drv_lock = threading.Lock()


class DrvFail(Exception):
    pass


def secure_boot():
    """Ist Secure Boot an? Dann lädt Linux keine selbst gebauten Treiber."""
    try:
        for n in os.listdir("/sys/firmware/efi/efivars"):
            if n.startswith("SecureBoot-"):
                with open("/sys/firmware/efi/efivars/" + n, "rb") as f:
                    return f.read()[-1:] == b"\x01"
    except OSError:
        pass
    return False


def fc_diag(base=FC_BASE):
    """Warum gibt es keine Lüftersteuerung? -> {code, chip, text} (leer, wenn es welche gibt)."""
    if fc_channels(base):
        return {"code": "", "chip": "", "text": ""}
    chips, fan_chips = [], []
    try:
        names = sorted(os.listdir(base))
    except OSError:
        names = []
    for h in names:
        hp = os.path.join(base, h)
        try:
            fs = os.listdir(hp)
        except OSError:
            continue
        nm = _read(os.path.join(hp, "name")).strip() or h
        if any(re.fullmatch(r"pwm\d+", f) for f in fs):
            chips.append(nm)
        elif any(re.fullmatch(r"fan\d+_input", f) for f in fs):
            fan_chips.append(nm)
    for c in chips:
        if c in DRV_CHIPS:
            return {"code": "readonly_nct", "chip": c, "text": f"Der Treiber deines Mainboard-Chips ({c}) zeigt die Lüfter nur an und darf sie nicht regeln. Ein anderer Treiber kann das ändern."}
    if chips:
        return {"code": "readonly", "chip": chips[0], "text": f"Der Treiber deines Mainboard-Chips ({chips[0]}) erlaubt unter Linux nur das Lesen der Lüfter. Stelle sie im BIOS ein."}
    if fan_chips:
        return {"code": "fan_only", "chip": fan_chips[0], "text": f"Dein Mainboard ({fan_chips[0]}) meldet nur die Drehzahlen, aber Linux kann keine Lüfter regeln. Stelle sie im BIOS ein."}
    return {"code": "none", "chip": "", "text": "Linux findet auf diesem Mainboard keinen Lüfterchip. Stelle die Lüfter im BIOS ein."}


def drv_log(msg):
    DRV["step"] = msg
    DRV["log"] = (DRV["log"] + [msg])[-40:]


def _tail(out, err, n=6):
    t = [l for l in ((err or "") + "\n" + (out or "")).splitlines() if l.strip()]
    return " | ".join(l.strip()[:160] for l in t[-n:])


def drv_install(user):
    if not drv_lock.acquire(blocking=False):
        return
    loaded_before = "nct6683" in _read("/proc/modules")
    try:
        DRV.update(running="install", err="", ok=None, log=[])
        try:
            if secure_boot():
                raise DrvFail("Secure Boot ist an. Dann lädt Linux keine selbst gebauten Treiber. Schalte Secure Boot im BIOS aus oder lass die Lüfter vom BIOS regeln.")
            if not apt_ok():
                raise DrvFail("Dieses System hat kein apt-get. Die Installation klappt nur unter Debian oder Ubuntu.")
            fc_save(on=False)
            FANCTL.release()
            kern = os.uname().release
            drv_log("Programme zum Bauen installieren …")
            pk = ["build-essential", f"linux-headers-{kern}", "dkms", "dh-dkms", "git"]
            meta = {"x86_64": "linux-headers-amd64", "aarch64": "linux-headers-arm64"}.get(os.uname().machine)
            if meta:
                pk.append(meta)                                                  # damit der Treiber nach Kernel-Updates neu gebaut wird
            rc, out, err = run(["env", "DEBIAN_FRONTEND=noninteractive", "LC_ALL=C", "apt-get", "update", "-q"], timeout=300)
            rc, out, err = run(APT + ["install", "-y", "-q", *pk], timeout=1800)
            if rc != 0:
                if re.search(r"Unable to locate package linux-headers|has no installation candidate", (err or "") + (out or "")):
                    raise DrvFail(f"Die Kernel-Header für deinen Kernel ({kern}) gibt es nicht mehr. Installiere zuerst die Updates (Karte Updates), starte neu und versuche es dann noch einmal.")
                raise DrvFail("Die Bau-Programme ließen sich nicht installieren: " + _apt_msg(out, err))
            drv_log("Treiber von GitHub laden …")
            shutil.rmtree(DRV_DIR, ignore_errors=True)
            rc, out, err = run(["git", "clone", "--depth", "1", DRV_URL, DRV_DIR], timeout=300)
            if rc != 0:
                raise DrvFail("Der Treiber ließ sich nicht von GitHub laden. Ist das Internet da? " + _tail(out, err, 2))
            drv_log("Treiber bauen und einrichten (das dauert einige Minuten) …")
            rc, out, err = run(["make", "dkms/install"], timeout=1800, cwd=DRV_DIR)
            if rc != 0:
                raise DrvFail("Der Treiber ließ sich nicht bauen: " + _tail(out, err))
            rc, out, err = run(["modinfo", "nct6687"], timeout=30)
            if rc != 0:
                raise DrvFail("Der Treiber wurde gebaut, aber Linux findet ihn nicht: " + _tail(out, err, 2))
            drv_log("Neuen Treiber testen …")
            run(["modprobe", "-r", "nct6683"], timeout=30)
            rc, out, err = run(["modprobe", "nct6687"], timeout=30)
            time.sleep(2)
            if rc != 0 or not fc_channels(FANCTL.base):
                run(["modprobe", "-r", "nct6687"], timeout=30)
                if loaded_before:
                    run(["modprobe", "nct6683"], timeout=30)                       # alles wie vorher
                raise DrvFail("Der neue Treiber lief nicht oder zeigt auf deinem Board keine regelbaren Lüfter. Der alte Treiber ist wieder geladen, es wurde nichts verändert. " + _tail(out, err, 2))
            drv_log("Beim Start automatisch laden …")
            with open(DRV_CONF, "w") as f:
                f.write("# vom ServerPanel angelegt: der Standard-Treiber nct6683 würde sich mit nct6687 um denselben Chip streiten\nblacklist nct6683\n")
            with open(DRV_LOAD, "w") as f:
                f.write("# vom ServerPanel angelegt\nnct6687\n")
            DRV["ok"] = True
            audit(user, "Treiber nct6687 installiert (Lüftersteuerung)")
            drv_log("Fertig. Die Lüftersteuerung ist jetzt möglich.")
        except DrvFail as e:
            DRV.update(err=str(e), ok=False)
            audit(user, "Treiber nct6687: Installation fehlgeschlagen")
        except OSError as e:
            DRV.update(err="Dateifehler: " + str(e)[:150], ok=False)
    finally:
        DRV["running"] = ""
        drv_lock.release()


def drv_remove(user):
    if not drv_lock.acquire(blocking=False):
        return
    try:
        DRV.update(running="remove", err="", ok=None, log=[])
        fc_save(on=False)
        FANCTL.release()
        drv_log("Treiber entfernen …")
        rc, out, err = run(["dkms", "status"], timeout=60)
        for m in re.finditer(r"^(nct6687d?)[/,]\s*([^,:\s]+)", out or "", re.M):
            run(["dkms", "remove", f"{m.group(1)}/{m.group(2)}", "--all"], timeout=300)
        for p in (DRV_CONF, DRV_LOAD):
            try:
                os.remove(p)
            except OSError:
                pass
        run(["modprobe", "-r", "nct6687"], timeout=30)
        run(["modprobe", "nct6683"], timeout=30)
        shutil.rmtree(DRV_DIR, ignore_errors=True)
        DRV["ok"] = True
        audit(user, "Treiber nct6687 entfernt")
        drv_log("Entfernt. Der Standard-Treiber ist wieder aktiv.")
    finally:
        DRV["running"] = ""
        drv_lock.release()




def fanctl_loop():
    while True:
        try:
            FANCTL.tick()
        except Exception as e:
            audit("system", f"Lüftersteuerung: {type(e).__name__}: {e}")
            try:
                FANCTL.release("Ein Fehler ist aufgetreten. Das Mainboard regelt wieder.")
            except Exception:
                pass
        time.sleep(2)


def api_fanctl(req):
    return FANCTL.state()


def api_fanctl_set(req):
    b = req.body
    mode = b.get("mode")
    if mode not in FC_MODES:
        raise ApiError("Diesen Modus gibt es nicht.")
    ids = {c["id"] for c in fc_channels(FANCTL.base)}
    ch = b.get("channels")
    if not isinstance(ch, list) or any(not isinstance(x, str) or x not in ids for x in ch):
        raise ApiError("Ungültige Lüfter-Auswahl.")
    zones = b.get("zones") or {}
    if not isinstance(zones, dict) or any(k not in ids or v not in FC_ZONES for k, v in zones.items()):
        raise ApiError("Ungültige Zuordnung der Lüfter.")
    on = bool(b.get("on"))
    if on and not ch:
        raise ApiError("Wähle mindestens einen Lüfter aus.")
    if on and fc_heat(read_temps()) is None:
        raise ApiError("Für die Regelung braucht das ServerPanel den Temperatursensor des Prozessors. Der wurde nicht gefunden.")
    fc_save(on=on, mode=mode, ch=sorted(set(ch)), zones={k: v for k, v in zones.items() if v != "auto"}, autocal=b.get("autocal") is not False)
    audit(req.user, f"Lüftersteuerung: {'AN, Modus ' + mode if on else 'AUS'}")
    FANCTL.err = ""
    FANCTL.fail_until = 0.0
    FANCTL.unresp.clear()
    FANCTL.resp.clear()
    FANCTL.tick()
    return FANCTL.state()


def api_fanctl_calibrate(req):
    FANCTL.calibrate()
    audit(req.user, "Lüftersteuerung: Lüfter werden eingemessen")
    return {"ok": True}


def api_fanctl_driver(req):
    act = req.body.get("action")
    if act not in ("install", "remove"):
        raise ApiError("Ungültige Aktion.")
    if DRV["running"]:
        raise ApiError("Es läuft gerade schon etwas.")
    if act == "install":
        d = fc_diag(FANCTL.base)
        if d["code"] != "readonly_nct":
            raise ApiError("Für dein Mainboard kenne ich keinen passenden Treiber.")
        threading.Thread(target=drv_install, args=(req.user,), daemon=True).start()
    else:
        if not os.path.exists(DRV_LOAD):
            raise ApiError("Der Treiber wurde nicht vom ServerPanel installiert.")
        threading.Thread(target=drv_remove, args=(req.user,), daemon=True).start()
    audit(req.user, "Lüftersteuerung: Treiber " + ("installieren" if act == "install" else "entfernen"))
    return {"ok": True}


def api_fanctl_reset(req):
    FANCTL.reset_learn()
    audit(req.user, "Lüftersteuerung: Gelerntes zurückgesetzt")
    return {"ok": True}


def _fc_exit(*a):
    try:
        FANCTL.release()
    finally:
        os._exit(0)


