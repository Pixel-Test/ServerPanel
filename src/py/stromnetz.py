# Datei: py/stromnetz.py
# Stromnetz-Wächter: erkennt Ausfälle, Spannungseinbrüche und Schwankungen am Netz (Messung per Steckdose)
# und fährt den Server bei Bedarf geordnet herunter.

# ---------------------------------------------------------------- Stromnetz-Wächter
GRID_SENS = {"ruhig": (190.0, 6, 14), "normal": (200.0, 4, 10), "empfindlich": (207.0, 3, 7)}     # Spannung (V), ab wie vielen Störungen warnen, ab wie vielen herunterfahren
GRID_WINDOW = 600                                                                                # so viele Sekunden zählen Störungen
GRID_PAT_MAX = 12
PUSH_ALIVE = 5.0                                                                                  # so lange gilt das Shelly-Skript als „lebt“ (es meldet sich mindestens alle 2 Sekunden)
GRID_TRAINING = {"text": "Geprüft mit 300 simulierten Netzstörungen nach den Klassen von EN 50160, IEEE 1159 und ENTSO-E und mit 72 Stunden simuliertem Normalbetrieb: 97 % der Vorboten erkannt, im Mittel 33 Sekunden vor dem Ausfall, keine Fehlalarme. Am schwächsten ist der Frequenzabfall (87 %, nur wenige Sekunden Vorlauf). Ein Ausfall ganz ohne Vorbote wird nie erkannt. Das ist eine Simulation, keine Garantie; die Werte lernt der Wächter bei dir weiter."}                                                                      # Ergebnis des Vortrainings mit simulierten Netzstörungen (wird nach dem Training eingetragen)
GRID_HI = {"ruhig": 260.0, "normal": 253.0, "empfindlich": 250.0}                                # Obergrenze der Spannung (EN 50160 erlaubt +10 %, das sind 253 Volt)
def classify_event(ref, direction, amp, dur, ramp):
    """Ordnet eine Störung nach den Klassen der Normen ein (IEEE 1159 / EN 50160, Restspannung und Dauer) und schätzt die Gefahr: 0 harmlos, 1 beobachten, 2 gefährlich.
    -> (Name, Gefahr)"""
    word = "kurzer" if dur < 3 else "vorübergehender" if dur < 60 else "dauerhafter"
    if direction == "down":
        res = max(0.0, 1 - amp / max(ref, 1.0))                  # Restspannung in Prozent der normalen Spannung
        if ramp:
            return ("stetiges Absinken (bis " + str(int(round(res * 100))) + " % Restspannung)", 2 if res < 0.85 else 1 if res < 0.93 else 0)
        if res < 0.1:
            return (word + " Ausfall (Unterbrechung)", 2)
        if res < 0.4:
            return (word + " tiefer Einbruch (unter 40 % Restspannung)", 2)
        if res < 0.7:
            return (word + " mittlerer Einbruch (40 bis 70 %)", 1 if dur < 3 else 2)
        if res < 0.9:
            return (word + " flacher Einbruch (70 bis 90 %)" + (", typisch: ein Gerät läuft an" if dur < 10 else ""), 0 if dur < 60 else 1)
        return (word + " kleine Schwankung (über 90 %)", 0)
    res = 1 + amp / max(ref, 1.0)
    if ramp:
        return ("stetiges Ansteigen (bis " + str(int(round(res * 100))) + " %)", 2 if res > 1.1 else 1 if res > 1.05 else 0)
    if res > 1.1:
        return (word + " Überspannung (Swell, über 110 %)", 2 if dur >= 3 else 1)
    return (word + " Spannungsspitze (bis " + str(int(round(res * 100))) + " %)", 0 if res < 1.06 else 1)


GRID_TUNE = {"tr_min": 0.15, "tr_crit": 0.8, "hz_tr_min": 0.01, "hz_tr_crit": 0.04, "horizon": 10, "noise_k": 4.0, "persist": 0.5, "depth": 0.95}      # Stellschrauben der Früherkennung (siehe Vortraining)
GRID_RATES = {"4hz": 0.25, "1s": 1.0, "adaptiv": 5.0}                                            # Abfrage-Takt der Steckdose in Sekunden (adaptiv: 5 s, bei Verdacht 1 s)
NUT_RE = re.compile(r"[A-Za-z0-9_.@:-]{1,64}")
GRID_MIN_UPTIME = 600                                                                            # in den ersten 10 Minuten nach dem Start wird nie automatisch heruntergefahren


def grid_cfg():
    with cfg_lock:
        g = CFG.get("grid") or {}
    sens = g.get("sens") if g.get("sens") in GRID_SENS else "normal"
    try:
        grace = max(1, min(300, int(g.get("grace", 3))))
    except (TypeError, ValueError):
        grace = 3
    nut = g.get("nut") if isinstance(g.get("nut"), str) and NUT_RE.fullmatch(g.get("nut") or "") else ""
    return {"mode": g.get("mode") if g.get("mode") in ("off", "warn", "shutdown") else "off", "sens": sens, "usv": bool(g.get("usv")), "grace": grace,
            "last_trip": g.get("last_trip"), "safe_write": bool(g.get("safe_write")), "rate": g.get("rate") if g.get("rate") in GRID_RATES else "4hz", "nut": nut, "fast": g.get("fast") is not False,
            "source": "push" if g.get("source") == "push" else "poll", "push_token": str(g.get("push_token") or "")}


def _uptime():
    try:
        return float(_read("/proc/uptime").split()[0])
    except (ValueError, IndexError):
        return 0.0


def grid_reread(n=3):
    """Befragt die Steckdose n-mal kurz hintereinander neu. -> [(Volt, Hertz, antwortet?)]"""
    ec = eco_cfg()
    out = []
    for i in range(n):
        if i:
            time.sleep(0.3)
        if not ec["plug_url"]:
            out.append((None, None, False))
            continue
        w, idx, err = plug_watts(ec["plug_url"], METER.plug_idx if METER else None, ec.get("plug_user", ""), ec.get("plug_pass", ""), quick=True)
        a = plug_aux()
        out.append((a["v"], a["hz"], True) if w is not None else (None, None, False))
    return out


def _sysrq(ch):
    try:
        with open("/proc/sysrq-trigger", "w") as f:
            f.write(ch)
        return True
    except OSError:
        return False


def grid_gateway_up():
    """Antwortet der Router (Standard-Gateway) noch? Fällt bei einem Stromausfall im Haus meist gleichzeitig mit der Steckdose aus."""
    gw = ""
    for ln in _read("/proc/net/route").splitlines()[1:]:
        f = ln.split()
        if len(f) > 2 and f[1] == "00000000" and f[2] != "00000000":
            try:
                gw = ".".join(str(int(f[2][i:i + 2], 16)) for i in (6, 4, 2, 0))
            except ValueError:
                pass
            break
    if not gw:
        return False
    return run(["ping", "-c", "1", "-W", "1", gw], timeout=5)[0] == 0


def grid_presync():
    """Schon beim Start des Countdowns alles Zwischengespeicherte auf die Platten schreiben, damit am Ende weniger zu tun ist."""
    run(["sync"], timeout=120)


def grid_poweroff(reason):
    """Fährt den Server schnell und datensicher herunter. 1) Alles auf die Platten schreiben. 2) Normal herunterfahren: Dienste (zum Beispiel der Minecraft-Server)
    speichern und beenden sich sauber. 3) Dauert das länger als 25 Sekunden, werden alle Platten sofort auf „nur lesen“ gestellt (dann kann der Strom jederzeit weg,
    ohne dass Daten kaputtgehen) und der Server wird erzwungen ausgeschaltet."""
    audit("system", f"Stromnetz-Wächter fährt den Server herunter: {reason}")
    run(["sync"], timeout=60)
    rc, out, err = run(["systemctl", "--no-block", "poweroff"], timeout=20)
    if rc != 0:
        audit("system", f"Herunterfahren über systemd klappt nicht ({(err or out).strip()[-120:]}). Ich gehe direkt zum harten, aber datensicheren Weg.")
    else:
        for _ in range(25):                                          # bis zu 25 Sekunden auf das saubere Herunterfahren warten
            time.sleep(1)
    audit("system", "Stromnetz-Wächter: Herunterfahren dauert zu lange, ich sichere die Platten und erzwinge es")
    run(["sync"], timeout=30)
    _sysrq("s")
    _sysrq("u")                                                      # alle Platten auf „nur lesen“: ab jetzt ist ein Stromausfall ungefährlich
    run(["systemctl", "--force", "--no-block", "poweroff"], timeout=20)
    time.sleep(5)
    _sysrq("o")


WB_FILES = {"dirty_writeback_centisecs": "100", "dirty_expire_centisecs": "300"}      # Zwischengespeichertes wird nach 1 s geprüft und nach spätestens 3 s geschrieben (Standard: 5 s / 30 s)


def grid_writeback(on):
    """„Daten schneller sichern“: Linux schreibt Zwischengespeichertes viel früher auf die Platte. Bei einem plötzlichen Stromausfall gehen so höchstens die
    letzten Sekunden verloren statt einer halben Minute. Die alten Werte werden gemerkt und beim Ausschalten wiederhergestellt."""
    with cfg_lock:
        g = dict(CFG.get("grid") or {})
        old = dict(g.get("wb_old") or {})
    if on:
        for k, val in WB_FILES.items():
            p = "/proc/sys/vm/" + k
            cur = _read(p).strip()
            if k not in old and cur and cur != val:
                old[k] = cur
            _sysw(p, val)
    else:
        for k, val in old.items():
            _sysw("/proc/sys/vm/" + k, val)
        old = {}
    with cfg_lock:
        CFG["grid"] = dict(CFG.get("grid") or {}, wb_old=old)
        save_config()


class GridGuard:
    """Beobachtet Spannung, Frequenz und Aussetzer der smarten Steckdose und fährt den Server herunter, BEVOR das Netz ganz ausfällt.
    Wichtig: Ein plötzlicher Ausfall lässt sich ohne Notstrom nicht vorhersagen. Erkannt werden die Vorboten: Spannungseinbruch, starkes Flackern,
    falsche Frequenz und (mit Notstrom-Modus) das Verschwinden der Steckdose."""

    def __init__(self, shutdown_fn=None, now_fn=time.time, uptime_fn=_uptime, reread_fn=None, gateway_fn=None):
        self.lock = threading.RLock()
        self.reread = reread_fn or grid_reread
        self.presync = grid_presync
        self.gateway = gateway_fn or grid_gateway_up
        self.plug_warned = False
        self.noise_ref = None                                 # gelernte „normale“ Unruhe der Spannung (Volt)
        self.last_trend = 0.0
        self.last_early = 0.0
        self.fast_until = 0.0                                 # bis dahin wird die Steckdose jede Sekunde statt alle 5 Sekunden befragt
        self.last_presync = 0.0
        self.shutdown_fn, self.now, self.uptime = shutdown_fn or grid_poweroff, now_fn, uptime_fn
        self.samples = collections.deque(maxlen=400)          # (Zeit, Volt, Hertz)
        self.events = collections.deque(maxlen=400)           # (Zeit, Art)
        self.log = collections.deque(maxlen=30)               # (Zeit, Text) für die Anzeige
        self.base = None
        self.down_since = None
        self.countdown = None                                 # {"at", "reason", "dry"} solange heruntergefahren werden soll
        self.snooze_until = 0.0
        self.last_v = self.last_hz = None
        self.last_seen = 0.0
        self.calm_since = None
        self.warned = ""
        self.learn_path = None                                # wird beim ersten Speichern/Laden aus DATA gebildet
        self.lv, self.lvar, self.ln = [None] * 24, [None] * 24, [0] * 24      # pro Uhrzeit (0 bis 23 Uhr): normale Spannung, Streuung, Anzahl der Messwerte
        self.lh, self.lhvar, self.lhn = [None] * 24, [None] * 24, [0] * 24    # pro Uhrzeit: normale Netzfrequenz und ihre Streuung
        self.pats = []                                        # erkannte Muster (wiederkehrende Störungen): gelernt, mit Häufigkeit, Uhrzeiten und Gefahr
        self.ep = None                                        # die gerade laufende Störung
        self.ep_end_t = 0.0
        self.pat_hit = None                                   # {"pat", "strong"}: die laufende Störung ähnelt einem gefährlichen Muster
        self.rate = [0.0] * 24                                # pro Uhrzeit: wie viele Störungen in 10 Minuten bei dir normal sind
        self.ev_win = [0.0, 0]                                # [Beginn, Anzahl] des laufenden 10-Minuten-Fensters
        self.tn = [None] * 24                                 # pro Uhrzeit: wie stark die Spannung sich bei dir von selbst „neigt“ (Rauschen des Trends)
        self.fp = 0.0                                         # Fehlalarm-Korrektur in Volt: wächst, wenn du einen Alarm abbrichst
        self.learn_sec = 0
        self.learn_saved = 0.0
        self.ups = None                                       # {"status", "t"} der USV (über NUT)
        self.ups_bad = 0
        self.hist = collections.deque(maxlen=140)             # alle 5 Sekunden ein Punkt: [Zeit, Volt, Hertz] für die Anzeige
        self._hb = None
        self.obs_min, self.bad_min = set(), set()             # Minuten mit Messung / Minuten mit Störung (24 Stunden): Stabilität in Prozent
        self.last_ev = None                                   # (Zeit, Art) der letzten Störung
        self.poll_fail = 0
        self.last_fast_check = 0.0
        self._gw = (0.0, True)
        self._last_summary = None
        self.push_recent = collections.deque(maxlen=4)        # die letzten Pakete des Shelly-Skripts: (Ankunft, Volt, Hertz)
        self.push_chg_hz = 0.0                                # wie oft pro Sekunde die Steckdose einen NEUEN Messwert liefert (nicht nur wiederholt)
        self._last_pv = None
        self._last_chg = 0.0
        self.last_push = 0.0                                  # wann das Shelly-Skript zuletzt Daten geschickt hat
        self.push_n = 0
        self.push_hz = 0.0
        self._load_learn()                                    # zuletzt, damit nichts davon wieder überschrieben wird
        self.poll_ms = 0

    def _hist_add(self, now, v, hz):
        """Die Messwerte der letzten Minuten in 5-Sekunden-Schritten für die Kurve auf der Startseite."""
        tb = int(now // 5) * 5
        b = self._hb
        if b is not None and b[0] != tb:
            self.hist.append([b[0], round(b[1] / b[2], 1), round(b[3] / b[4], 2) if b[4] else None])
            b = self._hb = None
        if b is None:
            b = self._hb = [tb, 0.0, 0, 0.0, 0]
        b[1] += v
        b[2] += 1
        if hz is not None:
            b[3] += hz
            b[4] += 1

    def stability(self):
        """Wie viel Prozent der letzten 24 Stunden war das Netz ruhig? None, solange noch zu wenig gemessen wurde."""
        cut = int(self.now() // 60) - 1440
        if len(self.obs_min) > 1500:
            self.obs_min = {m for m in self.obs_min if m > cut}
            self.bad_min = {m for m in self.bad_min if m > cut}
        obs = [m for m in self.obs_min if m > cut]
        if len(obs) < 10:
            return None, len(obs), 0
        bad = len([m for m in self.bad_min if m > cut and m in self.obs_min])
        return int(round(100 * (1 - bad / len(obs)))), len(obs), bad

    def _lpath(self):
        return os.path.join(DATA, "grid_learn.json")

    def _load_learn(self):
        try:
            with open(self._lpath()) as f:
                j = json.load(f)
            if all(isinstance(j.get(k), list) and len(j[k]) == 24 for k in ("v", "var", "n")):
                self.lv, self.lvar, self.ln = j["v"], j["var"], [int(x) for x in j["n"]]
                self.fp = max(0.0, min(30.0, float(j.get("fp", 0.0))))
                if isinstance(j.get("pat"), list):
                    self.pats = [x for x in j["pat"] if isinstance(x, dict) and x.get("dir") in ("down", "up") and isinstance(x.get("hours"), list) and len(x["hours"]) == 24][:GRID_PAT_MAX]
                for key, attr in (("lh", "lh"), ("lhvar", "lhvar"), ("rate", "rate"), ("tn", "tn")):
                    if isinstance(j.get(key), list) and len(j[key]) == 24:
                        setattr(self, attr, j[key])
                if isinstance(j.get("lhn"), list) and len(j["lhn"]) == 24:
                    self.lhn = [int(x) for x in j["lhn"]]
                cut = int(self.now() // 60) - 1440
                self.obs_min = {int(m) for m in (j.get("obs") or []) if int(m) > cut}
                self.bad_min = {int(m) for m in (j.get("bad") or []) if int(m) > cut}
                le = j.get("last_ev")
                self.last_ev = (float(le[0]), str(le[1])) if isinstance(le, list) and len(le) == 2 else None
                known = [x for x in self.lv if isinstance(x, (int, float))]
                if known:
                    self.base = sum(known) / len(known)
        except (OSError, ValueError, TypeError):
            pass

    def save_learn(self):
        try:
            tmp = self._lpath() + ".tmp"
            with open(tmp, "w") as f:
                json.dump({"pat": self.pats, "v": self.lv, "var": self.lvar, "n": self.ln, "lh": self.lh, "lhvar": self.lhvar, "lhn": self.lhn, "rate": self.rate, "tn": self.tn, "fp": round(self.fp, 2), "obs": sorted(self.obs_min), "bad": sorted(self.bad_min), "last_ev": list(self.last_ev) if self.last_ev else None}, f)
            os.replace(tmp, self._lpath())
        except OSError:
            pass
        self.learn_saved = self.now()

    def _hour(self):
        return time.localtime(self.now()).tm_hour

    def _ready(self, h=None):
        return self.ln[self._hour() if h is None else h] >= 300 and self.lv[self._hour() if h is None else h] is not None

    def _ref(self):
        """Die normale Spannung zu dieser Uhrzeit (gelernt), solange noch nichts gelernt ist die langsam mitlaufende Grundspannung."""
        h = self._hour()
        return self.lv[h] if self._ready(h) else (self.base or 230.0)

    def _sigma(self):
        """Wie stark die Spannung zu dieser Uhrzeit normalerweise schwankt (Volt)."""
        h = self._hour()
        if self._ready(h) and self.lvar[h] is not None:
            return min(6.0, max(0.4, self.lvar[h] ** 0.5))
        return 1.5

    def _learn(self, v, hz=None):
        """Einmal pro Sekunde, nur bei ruhigem Netz: normale Spannung, Frequenz und Streuung dieser Uhrzeit lernen. Fehlalarm-Korrektur klingt langsam ab."""
        now = self.now()
        if int(now) == self.learn_sec:
            return
        self.learn_sec = int(now)
        self.fp = max(0.0, self.fp - 0.5 / 3600)
        if now - self.ev_win[0] >= 600:                       # alle 10 Minuten: wie viele Störungen waren es in dieser Uhrzeit?
            if self.ev_win[0]:
                hh = self._hour()
                self.rate[hh] = min(20.0, (self.rate[hh] or 0.0) + 0.1 * (self.ev_win[1] - (self.rate[hh] or 0.0)))
            self.ev_win = [now, 0]
        if any(now - ts <= 10 for ts, _ in self.events):
            return
        h = self._hour()
        tr = self.trend()
        if tr is not None:                                    # wie stark „neigt“ sich die Spannung bei dir im Ruhezustand von selbst?
            self.tn[h] = abs(tr) if self.tn[h] is None else self.tn[h] + 0.02 * (abs(tr) - self.tn[h])
        if hz is not None and 49.5 <= hz <= 50.5:
            nh = self.lhn[h]
            ah = max(0.002, 1.0 / (nh + 1))
            if self.lh[h] is None:
                self.lh[h], self.lhvar[h] = hz, 0.0
            else:
                dh = hz - self.lh[h]
                self.lh[h] += ah * dh
                self.lhvar[h] = (1 - ah) * (self.lhvar[h] or 0.0) + ah * dh * dh
            self.lhn[h] = nh + 1
        if self.lv[h] is not None and abs(v - self.lv[h]) > 0.08 * self.lv[h]:
            return
        n = self.ln[h]
        a = max(0.002, 1.0 / (n + 1))
        if self.lv[h] is None:
            self.lv[h], self.lvar[h] = v, 0.0
        else:
            d = v - self.lv[h]
            self.lv[h] += a * d
            self.lvar[h] = (1 - a) * (self.lvar[h] or 0.0) + a * d * d
        self.ln[h] = n + 1
        if now - self.learn_saved > 600:
            self.save_learn()

    def _episode(self, now, v):
        """Verfolgt eine Störung von Anfang bis Ende (Spannung weicht deutlich vom Normalwert ab). Am Ende wird sie als Muster eingeordnet und gemerkt."""
        ref, sg = self._ref(), self._sigma()
        dv = v - ref
        dev = abs(dv) > max(4 * sg, 4.0)
        ep = self.ep
        if ep is None:
            if dev:
                self.ep = {"t0": now, "last": now, "ext": dv, "te": now, "ref": ref}
            return
        if abs(dv) > abs(ep["ext"]):
            ep["ext"], ep["te"] = dv, now
        if dev:
            ep["last"] = now
        elif now - ep["last"] >= 5.0 or now - ep["t0"] > 600:
            self._episode_end(now)

    def _match(self, direction, A, D, ramp):
        import math
        best, bd = None, 1.0
        for p in self.pats:
            if p["dir"] != direction or bool(p.get("ramp")) != ramp:
                continue
            d = abs(math.log(A / max(p["A"], 0.1))) / 0.45 + abs(math.log(max(D, 1.0) / max(p["D"], 1.0))) / 0.9
            if d < bd:
                best, bd = p, d
        return best

    def _episode_end(self, now, bad=False):
        ep, self.ep = self.ep, None
        self.ep_end_t = now
        if not ep:
            return None
        A = abs(ep["ext"])
        if A < 5.0:
            return None                                       # zu klein, um ein Muster zu sein
        D = max(1.0, ep["last"] - ep["t0"])
        direction = "down" if ep["ext"] < 0 else "up"
        ramp = D >= 20 and (ep["te"] - ep["t0"]) >= 0.7 * D
        pat = self._match(direction, A, D, ramp)
        h = time.localtime(ep["t0"]).tm_hour
        if pat is None:
            if len(self.pats) >= GRID_PAT_MAX:                # voll: das seltenste, ungefährliche Muster geht
                cand = sorted((x for x in self.pats if not x.get("bad")), key=lambda x: x["n"])
                if not cand:
                    return None
                self.pats.remove(cand[0])
            pat = {"dir": direction, "A": A, "D": D, "ramp": ramp, "n": 0, "bad": 0, "hours": [0] * 24, "last": None, "ints": []}
            self.pats.append(pat)
        pat["A"] = (pat["A"] * pat["n"] + A) / (pat["n"] + 1)
        pat["D"] = (pat["D"] * pat["n"] + D) / (pat["n"] + 1)
        pat["n"] += 1
        pat["hours"][h] += 1
        if pat["last"]:
            pat["ints"] = (pat["ints"] + [int(ep["t0"] - pat["last"])])[-8:]
        pat["last"] = ep["t0"]
        pat["wins"] = (pat.get("wins") or [])[-7:] + [[ep["t0"] - 2, now]]
        if bad:
            pat["bad"] += 1
        pat["name"], pat["dg"] = classify_event(ep["ref"], direction, pat["A"], pat["D"], ramp)
        if pat["n"] >= 3 and not pat["bad"] and pat["dg"] == 0:
            for a, b in pat["wins"]:                          # bekanntes, harmloses Muster (zum Beispiel ein Gerät, das immer wieder anläuft): zählt nicht als Störung, auch rückwirkend
                self._forget(a, b)
        if bad or pat["n"] in (1, 3) or pat["n"] % 5 == 0:
            self.save_learn()
        return pat

    def _forget(self, t_a, t_b):
        keep = [(t, k) for t, k in self.events if not t_a <= t <= t_b]
        self.events.clear()
        self.events.extend(keep)
        left = {int(t // 60) for t, _ in keep}
        for m in range(int(t_a // 60), int(t_b // 60) + 1):
            if m not in left:
                self.bad_min.discard(m)

    def _mark_trip(self):
        """Eine Abschaltung wurde ausgelöst: Das Muster der laufenden Störung wird als gefährlich gemerkt und sofort gespeichert (der Server fährt gleich herunter)."""
        if self.ep:
            self._episode_end(self.now(), bad=True)
        self.save_learn()

    def _pattern_hit(self):
        """Ähnelt die laufende Störung einem Muster, nach dem schon einmal abgeschaltet wurde? -> (Muster, stark?) oder None"""
        ep = self.ep
        if not ep:
            return None
        now = self.now()
        A_so, el = abs(ep["ext"]), now - ep["t0"]
        direction = "down" if ep["ext"] < 0 else "up"
        best = None
        for p in self.pats:
            if p.get("bad") and p["dir"] == direction and A_so >= 0.5 * p["A"] and el >= 0.5 * p["D"] and (best is None or p["bad"] > best["bad"]):
                best = p
        if not best:
            return None
        return best, best["bad"] >= 2 and A_so >= 0.5 * best["A"]

    def _pat_view(self):
        out = []
        for p in sorted(self.pats, key=lambda x: (-(x.get("bad") or 0), -x["n"]))[:6]:
            hrs = sorted(range(24), key=lambda i: -p["hours"][i])[:2]
            hrs = [h for h in hrs if p["hours"][h]]
            ints = sorted(p.get("ints") or [])
            out.append({"name": p.get("name", "Störung"), "dir": p["dir"], "A": round(p["A"], 1), "D": round(p["D"], 1), "n": p["n"], "bad": p.get("bad", 0), "hours": sorted(hrs),
                        "every": ints[len(ints) // 2] if len(ints) >= 2 else None, "last": int(p["last"]) if p.get("last") else None,
                        "state": "gefährlich" if p.get("bad") else "harmlos" if (p["n"] >= 3 and p.get("dg", 1) == 0) else "beobachten"})
        return out

    def reset_learn(self):
        """Alles Gelernte vergessen (zum Beispiel nach einem Umzug oder einer neuen Steckdose): normale Spannung und Frequenz, Muster, Stabilität, Verlauf."""
        with self.lock:
            self.lv, self.lvar, self.ln = [None] * 24, [None] * 24, [0] * 24
            self.lh, self.lhvar, self.lhn = [None] * 24, [None] * 24, [0] * 24
            self.rate, self.tn = [0.0] * 24, [None] * 24
            self.pats, self.ep, self.pat_hit = [], None, None
            self.fp, self.base, self.noise_ref = 0.0, None, None
            self.obs_min, self.bad_min, self.last_ev = set(), set(), None
            self.events.clear()
            self.samples.clear()
            self.hist.clear()
            self._hb = None
            self.ev_win = [0.0, 0]
            self.warned, self.last_trend = "", 0.0
            self._last_summary = None
            try:
                os.remove(self._lpath())
            except OSError:
                pass
            with cfg_lock:
                g = dict(CFG.get("grid") or {})
                g.pop("last_trip", None)
                CFG["grid"] = g
                save_config()

    def _hz_ready(self, h=None):
        h = self._hour() if h is None else h
        return self.lhn[h] >= 300 and self.lh[h] is not None

    def _hz_ref(self):
        h = self._hour()
        return self.lh[h] if self._hz_ready(h) else 50.0

    def _hz_sigma(self):
        h = self._hour()
        if self._hz_ready(h) and self.lhvar[h] is not None:
            return min(0.1, max(0.01, self.lhvar[h] ** 0.5))
        return 0.03

    def _thr(self, cfg):
        """(Warnschwelle, Abschaltschwelle) in Störungen pro 10 Minuten. Wer ein bewegtes Netz hat, bekommt höhere Schwellen als jemand mit einem ruhigen."""
        r = self.rate[self._hour()] or 0.0
        return GRID_SENS[cfg["sens"]][1] + int(round(r)), GRID_SENS[cfg["sens"]][2] + int(round(1.5 * r))

    def _tr_min(self):
        """Ab welcher Steigung (Volt pro Sekunde) gilt ein Trend als echt? Mindestens 0,15, bei einem Netz mit viel Eigenbewegung entsprechend mehr."""
        tn = self.tn[self._hour()] or 0.0
        return max(GRID_TUNE["tr_min"], GRID_TUNE["noise_k"] * tn)

    def _fast_bad(self, v, hz):
        """Ist dieser eine Messwert so schlimm, dass sofort gehandelt werden muss? Gibt den Grund zurück. Die Grenzen richten sich nach dem, was bei dir normal ist."""
        ref, sg = self._ref(), self._sigma()
        if v is not None and v < ref - max(40.0 + self.fp, 10 * sg):
            return f"Schwerer Spannungseinbruch ({v:.0f} Volt, normal sind bei dir {ref:.0f})"
        if v is not None and v > ref + max(35.0 + self.fp, 10 * sg):
            return f"Schwere Überspannung ({v:.0f} Volt, normal sind bei dir {ref:.0f})"
        if hz is not None and not 48.8 <= hz <= 51.2:
            return f"Die Netzfrequenz ist weit daneben ({hz:.2f} Hertz)"
        return ""

    def _tick_fast(self):
        with self.lock:
            self._fast(grid_cfg())

    def _tick(self):
        """Prüft nach dem Ablauf des Mini-Countdowns sofort, ob heruntergefahren werden muss (ohne auf den nächsten Messwert zu warten)."""
        with self.lock:
            if self.countdown:
                self._step(grid_cfg())

    def _fast(self, cfg):
        """Schnellpfad: Ein einziger schwerer Messwert reicht, wenn er sofort noch einmal bestätigt wird (eine frische Abfrage, ein paar Millisekunden). So geht
        es innerhalb von etwa einer Sekunde nach dem ersten Messwert los, der es zeigt, statt nach 2 bis 3 Sekunden."""
        now = self.now()
        if not cfg["fast"] or cfg["mode"] != "shutdown" or self.countdown or now < self.snooze_until or self.uptime() < GRID_MIN_UPTIME:
            return
        why = self._fast_bad(self.last_v, self.last_hz)
        if not why:
            return
        confirmed = False
        if self.push_age() < PUSH_ALIVE and self.push_recent:
            b = self.push_recent[-1]
            a = self.push_recent[-2] if len(self.push_recent) >= 2 else None
            if a and self._fast_bad(a[1], a[2]) and self._fast_bad(b[1], b[2]) and 0.08 <= b[0] - a[0] < 2.5:
                confirmed = True                                        # zwei schwere Pakete hintereinander: das erste ist schon die Bestätigung, ohne Abfrage
            elif now - b[0] < 0.2:
                tm0 = threading.Timer(0.25, self._tick_fast)            # ein einzelnes schweres Paket: ein zweites kommt nur, wenn sich der Wert ändert. Darum nach 0,2 s selbst nachmessen
                tm0.daemon = True
                tm0.start()
                return
        if not confirmed:
            if now - self.last_fast_check < 1.0:                         # höchstens einmal pro Sekunde nachmessen
                return
            self.last_fast_check = now
            reads = self._reads(1)
            if self.countdown or self.now() < self.snooze_until:        # währenddessen hat sich etwas getan
                return
            v2, h2, ok = reads[0] if reads else (None, None, False)
            if not ok or not self._fast_bad(v2, h2):
                self._note(why + ", aber die sofortige Kontrollmessung bestätigt es nicht.")
                return
        self._mark_trip()
        self.countdown = {"at": now + 0.2, "reason": why + " (Sofort-Auslösung)", "dry": False}
        tm = threading.Timer(0.25, self._tick)                           # nicht erst auf das nächste Paket warten
        tm.daemon = True
        tm.start()
        self.calm_since = None
        threading.Thread(target=self.presync, daemon=True).start()
        self._note(f"{why}. Sofort-Auslösung: Der Server fährt sofort herunter.")
        notify("grid", f"⚡ {why}. Der Server fährt sofort herunter.", key="grid-fast")

    def _note(self, text):
        self.log.append((self.now(), text))

    def _reads(self, n):
        """Frische Messungen holen. Währenddessen wird die Sperre freigegeben, damit die Anzeige und das Abbrechen nie auf das Netzwerk warten müssen."""
        try:
            st = self.lock._release_save()
        except (AttributeError, RuntimeError):
            return self.reread(n)
        try:
            return self.reread(n)
        finally:
            self.lock._acquire_restore(st)

    def _gateway_up(self):
        """Router erreichbar? Das Ergebnis gilt 5 Sekunden (ein Ping dauert bis zu einer Sekunde)."""
        t = self.now()
        if t - self._gw[0] > 5:
            try:
                st = self.lock._release_save()
            except (AttributeError, RuntimeError):
                st = None
            try:
                val = bool(self.gateway())
            finally:
                if st is not None:
                    self.lock._acquire_restore(st)
            self._gw = (t, val)
        return self._gw[1]

    def _ev(self, kind):
        t = self.now()
        if kind == "abweichung" and any(k == kind and t - ts < 2.0 for ts, k in self.events):
            return
        for ts, k in reversed(self.events):                   # pro Art höchstens eine Störung pro Sekunde (sonst zählt ein schneller Takt alles mehrfach)
            if k == kind:
                if t - ts < (5.0 if kind in ("einbruch", "frequenz", "frequenz-sinkt", "frequenz-steigt", "ueberspannung") else 1.0):          # ein anhaltender Einbruch zählt alle 5 Sekunden einmal
                    return
                break
        self.events.append((t, kind))
        self.ev_win[1] += 1
        self.bad_min.add(int(t // 60))
        if kind != "abweichung":
            self.last_ev = (t, kind)
        self.fast_until = t + 60                              # Verdacht: ab jetzt genauer hinsehen
        if t - self.last_presync > 3:                         # und sofort (dann alle 3 Sekunden wieder) alles Zwischengespeicherte auf die Platten schreiben
            self.last_presync = t
            threading.Thread(target=self.presync, daemon=True).start()

    @property
    def fast(self):
        return self.now() < self.fast_until

    def _recent(self, sec, minn):
        """Die Messwerte der letzten sec Sekunden, mindestens aber die letzten minn."""
        t = self.now()
        a = [x for x in self.samples if t - x[0] <= sec]
        b = list(self.samples)[-minn:]
        return a if len(a) >= len(b) else b

    def _buckets(self, span):
        """Pro ganzer Sekunde der letzte Messwert (die Steckdose selbst liefert ohnehin nur etwa einmal pro Sekunde einen neuen Wert)."""
        t, out = self.now(), {}
        for ts, v, _ in self.samples:
            if v is not None and t - ts <= span:
                out[int(ts)] = (ts, v)
        return [out[k] for k in sorted(out)]

    def _hz_buckets(self, span):
        t, out = self.now(), {}
        for ts, _, hz in self.samples:
            if hz is not None and t - ts <= span:
                out[int(ts)] = (ts, hz)
        return [out[k] for k in sorted(out)]

    def hz_trend(self):
        """Steigung der Netzfrequenz in Hertz pro Sekunde. Die Frequenz ändert sich viel langsamer als die Spannung, deshalb ein längeres Fenster. None, wenn zu wenig Werte da sind."""
        pts = self._hz_buckets(15)
        if len(pts) < 6 or pts[-1][0] - pts[0][0] < 5:
            return None
        n = len(pts)
        mt, mv = sum(t for t, _ in pts) / n, sum(v for _, v in pts) / n
        den = sum((t - mt) ** 2 for t, _ in pts)
        return sum((t - mt) * (v - mv) for t, v in pts) / den if den else None

    def _fit2(self, pts):
        """Parabel durch die Messpunkte (Zeit relativ zu jetzt). So erkennt man, ob ein Absinken schneller wird. -> (a, b, c, Abweichung) oder None"""
        n = len(pts)
        if n < 7:
            return None
        t0 = pts[-1][0]
        xs = [p[0] - t0 for p in pts]
        ys = [p[1] for p in pts]
        S = [sum(x ** k for x in xs) for k in range(5)]
        T = [sum((x ** k) * y for x, y in zip(xs, ys)) for k in range(3)]
        M = [[S[0], S[1], S[2], T[0]], [S[1], S[2], S[3], T[1]], [S[2], S[3], S[4], T[2]]]
        for i in range(3):
            piv = max(range(i, 3), key=lambda q: abs(M[q][i]))
            if abs(M[piv][i]) < 1e-9:
                return None
            M[i], M[piv] = M[piv], M[i]
            for q in range(3):
                if q != i:
                    f = M[q][i] / M[i][i]
                    M[q] = [x - f * y for x, y in zip(M[q], M[i])]
        a, b, c = (M[i][3] / M[i][i] for i in range(3))
        rms = (sum((a + b * x + c * x * x - y) ** 2 for x, y in zip(xs, ys)) / n) ** 0.5
        return a, b, c, rms

    def _eta_v(self, limit, down):
        """Sekunden, bis die Spannung die Grenze erreicht (Gerade und Parabel, der vorsichtigere Wert zählt), und wie sicher das ist (0 bis 100)."""
        tr = self.trend()
        v = self.last_v
        cands, conf = [], None
        trm = self._tr_min()
        tr4 = self.trend(4)                                                            # läuft die Bewegung JETZT noch? Nach einem Anstieg, der aufgehört hat, gibt es keine Vorhersage mehr
        now_ok = tr4 is not None and ((down and tr4 < -trm * 0.5) or (not down and tr4 > trm * 0.5))
        if now_ok and tr is not None and ((down and tr < -trm and v > limit) or (not down and tr > trm and v < limit)):
            cands.append((limit - v) / tr)
        fit = self._fit2(self._buckets(14))
        if fit:
            a, b, c, rms = fit
            conf = int(max(0.0, min(100.0, 100 * (1 - rms / 1.5))))
            if now_ok and rms <= 1.2 and ((down and c < -0.002 and b < -trm) or (not down and c > 0.002 and b > trm)):      # nur wenn die Spannung JETZT in diese Richtung läuft und die Kurve schneller wird
                disc = b * b - 4 * c * (a - limit)
                if disc >= 0:
                    roots = [(-b + sg * disc ** 0.5) / (2 * c) for sg in (1, -1)]
                    pos = [x for x in roots if x > 0.5]
                    if pos:
                        cands.append(min(pos))
        cands = [e for e in cands if 0 < e < 300]
        return (min(cands) if cands else None), conf

    def forecast(self, cfg):
        """Prognose aus Spannung UND Frequenz, nach unten wie nach oben: Wie weit ist das Netz von den Grenzen weg, und wie lange dauert es bei diesem Trend, sie zu erreichen?
        -> {"risk": 0..100, "eta": Sekunden bis zur Grenze oder None, "what": "Spannung"/"Frequenz", "dir": "down"/"up", "conf": Sicherheit 0..100 oder None}"""
        v_crit = GRID_SENS[cfg["sens"]][0]
        v_hi = GRID_HI[cfg["sens"]]
        risk, eta, what, dr, conf = 0.0, None, "", "", None
        if self.last_v is not None and self.base:
            risk = max(risk, min(1.0, max(0.0, (self.base - self.last_v) / max(1.0, self.base - v_crit))) * 100)
            risk = max(risk, min(1.0, max(0.0, (self.last_v - self.base) / max(1.0, v_hi - self.base))) * 100)
            for down, limit in ((True, v_crit), (False, v_hi)):
                e, cf = self._eta_v(limit, down)
                if e is not None and (eta is None or e < eta):
                    eta, what, dr, conf = e, "Spannung", "down" if down else "up", cf
        if self.last_hz is not None:
            ref = self._hz_ref()
            risk = max(risk, min(1.0, max(0.0, (ref - self.last_hz) / 1.0)) * 100, min(1.0, max(0.0, (self.last_hz - ref) / 1.0)) * 100)
            ht = self.hz_trend()
            if ht is not None and ht < -GRID_TUNE["hz_tr_min"] and self.last_hz > 49.0:
                e = (self.last_hz - 49.0) / -ht
                if e < 300 and (eta is None or e < eta):
                    eta, what, dr, conf = e, "Frequenz", "down", None
            if ht is not None and ht > GRID_TUNE["hz_tr_min"] and self.last_hz < 51.0:
                e = (51.0 - self.last_hz) / ht
                if e < 300 and (eta is None or e < eta):
                    eta, what, dr, conf = e, "Frequenz", "up", None
        risk = max(risk, min(100.0, self.score() / max(1, self._thr(cfg)[1]) * 100))
        ph = self._pattern_hit()
        if ph:
            risk = max(risk, 85 if ph[1] else 70)
        if eta is not None:
            risk = max(risk, min(100.0, 100.0 * (1 - eta / 150)))                     # unter 2,5 Minuten bis zur Grenze wird es ernst
        return {"risk": int(round(risk)), "eta": int(eta) if eta is not None else None, "what": what, "dir": dr, "conf": conf, "pattern": ph[0].get("name") if ph else None}

    def trend(self, span=10):
        """Steigung der Spannung in Volt pro Sekunde über die letzten Sekunden (Ausgleichsgerade). None, wenn zu wenig Werte da sind."""
        pts = self._buckets(span)
        if len(pts) < (5 if span >= 8 else 4) or pts[-1][0] - pts[0][0] < 3:
            return None
        n = len(pts)
        mt, mv = sum(t for t, _ in pts) / n, sum(v for _, v in pts) / n
        den = sum((t - mt) ** 2 for t, _ in pts)
        return sum((t - mt) * (v - mv) for t, v in pts) / den if den else None

    def noise(self):
        vs = [v for _, v in self._buckets(20)]
        if len(vs) < 10:
            return None
        m = sum(vs) / len(vs)
        return (sum((x - m) ** 2 for x in vs) / len(vs)) ** 0.5

    def _early(self):
        """Vorboten erkennen, lange bevor es ernst wird: Spannung sinkt langsam ab, Spannung wird unruhig."""
        now = self.now()
        if now - self.last_early < 15 or self.last_v is None or not self.base:
            return
        tr, nz = self.trend(), self.noise()
        self.last_trend = tr or 0.0
        ht = self.hz_trend()
        trm = self._tr_min()
        if ht is not None and ht < -GRID_TUNE["hz_tr_min"] and self.last_hz is not None and self.last_hz < 49.85:
            self.last_early = now
            self._ev("frequenz-sinkt")                             # die Netzfrequenz sinkt: im Verbundnetz ein Zeichen für Überlastung
        if ht is not None and ht > GRID_TUNE["hz_tr_min"] and self.last_hz is not None and self.last_hz > 50.15:
            self.last_early = now
            self._ev("frequenz-steigt")                            # die Frequenz steigt: zu viel Erzeugung im Netz
        if tr is not None and tr > trm and self.last_v > self.base * 1.03:
            self.last_early = now
            self._ev("ansteigen")                                  # die Spannung steigt und liegt schon spürbar über dem Normalwert
        if tr is not None and tr < -trm and self.last_v < self.base * 0.97:
            self.last_early = now
            self._ev("absinken")                                   # die Spannung sinkt und liegt schon spürbar unter dem Normalwert
        elif nz is not None:
            ref = self.noise_ref
            if ref is not None and nz > max(2.0, GRID_TUNE["noise_k"] * ref) and self.ep is None and self.now() - self.ep_end_t > 25:    # das Rauschen kommt nicht von einer Störung, die wir schon als Muster sehen
                self.last_early = now
                self._ev("rauschen")                               # viel unruhiger als sonst
            elif nz < 1.5:                                         # ruhig: Vergleichswert langsam mitlernen
                self.noise_ref = nz if ref is None else ref + 0.02 * (nz - ref)

    def score(self):
        t = self.now()
        return sum(1 for ts, _ in self.events if t - ts <= GRID_WINDOW)

    def flicker_score(self):
        """Nur das, was wirklich nach Flackern aussieht (Sprünge, Rauschen, Aussetzer). Ein stetiges Absinken ist kein Flackern."""
        t = self.now()
        return sum(1 for ts, k in self.events if t - ts <= GRID_WINDOW and k in ("sprung", "rauschen", "aussetzer", "frequenz", "frequenz-sinkt", "frequenz-steigt"))

    def _crit(self, cfg):
        """Gibt den Grund zurück, wenn es jetzt ernst ist, sonst ''."""
        v_crit = GRID_SENS[cfg["sens"]][0]
        v_hi = GRID_HI[cfg["sens"]]
        warn, trip = self._thr(cfg)
        hit = self._pattern_hit()
        self.pat_hit = hit
        if hit and hit[1]:
            return f"Muster erkannt: Das sieht aus wie vor {hit[0]['bad']} früheren Abschaltungen ({hit[0].get('name', 'Störung')})"
        if self.ups_bad >= 2:
            lb = self.ups and "LB" in self.ups["status"].split()
            return "Die USV läuft auf Batterie (Stromausfall)" + (", der Akku ist fast leer" if lb else "")
        last = self._recent(2.0, 3)
        vs = [s[1] for s in last if s[1] is not None]
        if len(vs) >= 3 and all(v < v_crit for v in vs):
            return f"Die Spannung ist zu niedrig ({vs[-1]:.0f} Volt)"
        if len(vs) >= 3 and all(v > v_hi for v in vs):
            return f"Die Spannung ist zu hoch ({vs[-1]:.0f} Volt, erlaubt sind bis {v_hi:.0f})"
        tr = self.trend()
        seq = [v for _, v in self._buckets(8)]
        diffs = [y - x for x, y in zip(seq, seq[1:])]
        gradual = len(diffs) >= 5 and sum(1 for d in diffs if d < 0) >= 4 and all(-8 <= d <= 0.5 for d in diffs)          # stetiges Absinken, kein plötzlicher Sprung (den fangen die festen Grenzen ab)
        hz_low = self.last_hz is not None and self.last_hz < 49.8                       # sinkt gleichzeitig die Frequenz, schauen wir weiter voraus
        horizon = GRID_TUNE["horizon"] + (5 if hz_low else 0)
        rising = len(diffs) >= 5 and sum(1 for d in diffs if d > 0) >= 4 and all(-0.5 <= d <= 8 for d in diffs)
        tr4 = self.trend(4)                                                            # die Richtung muss JETZT noch anhalten (eine Treppe aus mehreren Geräten, die schon aufgehört hat, ist kein Absinken)
        if rising and tr is not None and tr > GRID_TUNE["tr_crit"] and tr4 is not None and tr4 > tr * GRID_TUNE["persist"] and vs and vs[-1] > self.base * (2 - GRID_TUNE["depth"] + 0.02) and vs[-1] + tr * horizon > v_hi:
            return f"Die Spannung steigt schnell ({vs[-1]:.0f} Volt, in {horizon} Sekunden wären es über {v_hi:.0f})"
        if gradual and tr is not None and tr < -GRID_TUNE["tr_crit"] and tr4 is not None and tr4 < tr * GRID_TUNE["persist"] and vs and vs[-1] < self.base * GRID_TUNE["depth"] and vs[-1] + tr * horizon < v_crit:
            return f"Die Spannung sinkt schnell ({vs[-1]:.0f} Volt, in {horizon} Sekunden wären es unter {v_crit:.0f})" + (", dazu sinkt die Netzfrequenz" if hz_low else "")
        hz = [s[2] for s in self._recent(2.0, 2) if s[2] is not None]
        if len(hz) >= 2 and all(not 49.0 <= x <= 51.0 for x in hz):
            return f"Die Netzfrequenz stimmt nicht ({hz[-1]:.2f} Hertz)"
        hseq = [h for _, h in self._hz_buckets(12)]
        hd = [y - x for x, y in zip(hseq, hseq[1:])]
        ht = self.hz_trend()
        if len(hd) >= 5 and sum(1 for d in hd if d < 0) >= 3 and all(-0.3 <= d <= 0.03 for d in hd) and ht is not None and ht < -GRID_TUNE["hz_tr_crit"] and hseq[-1] < 49.7 and hseq[-1] + ht * 10 < 49.0:
            return f"Die Netzfrequenz sinkt (jetzt {hseq[-1]:.2f} Hertz, in 10 Sekunden wären es unter 49,0)"
        if len(hd) >= 5 and sum(1 for d in hd if d > 0) >= 3 and all(-0.03 <= d <= 0.3 for d in hd) and ht is not None and ht > GRID_TUNE["hz_tr_crit"] and hseq[-1] > 50.3 and hseq[-1] + ht * 10 > 51.0:
            return f"Die Netzfrequenz steigt (jetzt {hseq[-1]:.2f} Hertz, in 10 Sekunden wären es über 51,0)"
        t = self.now()
        if self.flicker_score() >= trip and sum(1 for ts, k in self.events if t - ts <= 30 and k in ("sprung", "rauschen", "aussetzer", "frequenz", "frequenz-sinkt", "frequenz-steigt")) >= 2:        # viele Sprünge UND es geht gerade noch weiter
            return "Das Stromnetz flackert stark"
        if cfg["usv"] and self.down_since and self.now() - self.down_since >= 60:
            if not self._gateway_up():
                return "Die smarte Steckdose und der Router sind seit über einer Minute weg (Stromausfall im Haus)"
            if not self.plug_warned:                                # nur die Steckdose ist weg, der Router antwortet: eher ein WLAN-Problem, deshalb nur eine Warnung
                self.plug_warned = True
                self._note("Die smarte Steckdose ist weg, aber der Router antwortet noch. Das sieht nach einem WLAN-Problem der Steckdose aus, ich fahre nicht herunter.")
                notify("grid", "⚠️ Die smarte Steckdose antwortet nicht mehr, der Router schon. Ich fahre den Server deshalb nicht herunter.", key="grid-plugonly", min_gap=3600)
        return ""

    def feed(self, v, hz, plug_ok, plug_expected):
        """Ein neuer Messwert der Steckdose (alle paar Sekunden)."""
        cfg = grid_cfg()
        with self.lock:
            now = self.now()
            if plug_expected and not plug_ok:
                self.down_since = self.down_since or now
            else:
                self.plug_warned = False
                if self.down_since and 3 <= now - self.down_since <= 600 and plug_ok:
                    self._ev("aussetzer")
                    self._note(f"Die Steckdose war {int(now - self.down_since)} Sekunden weg")
                self.down_since = None
            if v is not None and v < 40:
                v = None                                      # eine Steckdose, die 0 Volt meldet, hat keinen Wert (kein Netzproblem: der Server liefe sonst nicht)
            if hz is not None and hz < 30:
                hz = None                                     # dasselbe bei 0 Hertz: manche Steckdosen melden die Frequenz nicht und schreiben 0
            if plug_ok and v is not None:
                prev = self.last_v
                self.last_v, self.last_hz, self.last_seen = v, hz, now
                if self.base is None:
                    self.base = v
                elif abs(v - self.base) <= 0.08 * self.base:
                    self.base += 0.002 * (v - self.base)
                if v < self.base * 0.93:
                    self._ev("einbruch")
                if prev is not None and abs(v - prev) > 10:
                    self._ev("sprung")
                if v > self.base * 1.06:
                    self._ev("ueberspannung")                      # über 244 Volt: die Obergrenze (253) rückt näher
                if hz is not None and ((abs(hz - self._hz_ref()) > max(0.12, 4 * self._hz_sigma())) if self._hz_ready() else not 49.8 <= hz <= 50.2):
                    self._ev("frequenz")
                self.samples.append((now, v, hz))
                self._hist_add(now, v, hz)
                self.obs_min.add(int(now // 60))
                if self._ready() and abs(v - self._ref()) > max(5 * self._sigma(), 4.0):
                    self._ev("abweichung")                         # deutlich neben dem, was bei dir um diese Uhrzeit normal ist (unten wie oben)
                self._episode(now, v)
                self._early()
                self._learn(v, hz)
                self._fast(cfg)
            elif plug_ok:
                self.last_seen = now
            self._step(cfg)

    def _step(self, cfg):
        now = self.now()
        if cfg["mode"] == "off":
            if self.countdown and not self.countdown["dry"]:
                self._cancel("Der Wächter wurde ausgeschaltet.")
            self.warned = ""
            return
        reason = self._crit(cfg)
        warn, trip = self._thr(cfg)
        if self.countdown:
            if self.countdown["dry"] and now >= self.countdown["at"]:
                self._note("Test beendet: Der Server wäre jetzt heruntergefahren worden.")
                notify("grid", "🧪 Test des Stromnetz-Wächters beendet. Der Server wäre jetzt heruntergefahren worden.", key="grid-test")
                self.countdown = None
                return
            if not self.countdown["dry"]:
                self.calm_since = None if reason else (self.calm_since or now)
                if self.calm_since and now - self.calm_since >= 8 and not self.down_since:
                    self.fp = min(30.0, self.fp + 1.0)               # der Alarm war zumindest nicht nötig: ein wenig gelassener werden
                    self._cancel("Das Netz hat sich beruhigt.")
                    return
                if now >= self.countdown["at"]:
                    why = self.countdown["reason"]
                    with cfg_lock:
                        CFG["grid"] = dict(CFG.get("grid") or {}, last_trip={"t": int(now), "reason": why})
                        save_config()
                    self._note("Der Server wird jetzt heruntergefahren.")
                    notify("grid", f"🔌 Der Server fährt jetzt herunter: {why}.", key="grid-down")
                    self.countdown = None
                    self.snooze_until = now + 600                    # der Server fährt gerade herunter: nichts doppelt auslösen
                    if self.shutdown_fn is grid_poweroff:            # im Hintergrund, damit nichts (Anzeige, Pakete) darauf warten muss
                        threading.Thread(target=self.shutdown_fn, args=(why,), daemon=True).start()
                    else:
                        self.shutdown_fn(why)
            return
        if reason:
            if cfg["mode"] == "shutdown" and now >= self.snooze_until and self.uptime() >= GRID_MIN_UPTIME and self._confirmed(cfg, reason):
                v = self.last_v
                severe = (v is not None and (v < 170 or (self.base and v < self.base * 0.75))) or "Akku ist fast leer" in reason
                self._mark_trip()
                self.countdown = {"at": now + (0.5 if severe else cfg["grace"]), "reason": reason, "dry": False}
                self.calm_since = None
                threading.Thread(target=self.presync, daemon=True).start()
                self._note(f"{reason}. Der Server fährt in {int(self.countdown['at'] - now)} Sekunden herunter.")
                notify("grid", f"🔴 {reason}. Der Server fährt in {int(self.countdown['at'] - now)} Sekunden sicher herunter. Abbrechen geht im ServerPanel.", key="grid-trip")
            elif self.warned != reason:
                self.warned = reason
                self._note(reason + (" (nur Warnung)" if cfg["mode"] == "warn" else ""))
                notify("grid", f"⚠️ {reason}.", key="grid-warn", min_gap=1800)
        elif self.score() >= warn:
            if self.warned != "unruhig":
                self.warned = "unruhig"
                self._note("Das Stromnetz ist unruhig")
                notify("grid", "⚠️ Das Stromnetz ist unruhig (Spannung schwankt). Ich beobachte weiter.", key="grid-unruhig", min_gap=3600)
        else:
            self.warned = ""

    def _confirmed(self, cfg, reason):
        """Wie _confirmed_raw, aber das Ergebnis gilt eine Sekunde lang (sonst würde bei jedem Messwert neu nachgemessen)."""
        t = self.now()
        c = getattr(self, "_conf_cache", None)
        if c and c[1] == reason and t - c[0] < 1.0:
            return c[2]
        res = self._confirmed_raw(cfg, reason)
        self._conf_cache = (self.now(), reason, res)
        return res

    def _confirmed_raw(self, cfg, reason):
        """Letzte Sicherheitsprüfung, bevor heruntergefahren wird: Die Steckdose wird jetzt noch dreimal frisch befragt. Nur wenn das Problem
        wirklich noch da ist, geht es los. Ein einzelner Ausreißer oder ein schon vorbeigezogenes Flackern löst nichts aus."""
        v_crit = GRID_SENS[cfg["sens"]][0]
        v_hi = GRID_HI[cfg["sens"]]
        if reason.startswith("Die USV"):
            return True                                                    # die USV selbst ist die Bestätigung (sie schaltet in Millisekunden um)
        if reason.startswith("Muster erkannt"):
            ep = self.ep
            if not ep:
                return False
            reads = self._reads(3)
            sgn = -1 if ep["ext"] < 0 else 1
            good = [v for v, _, ok in reads if ok and v is not None and (v - self._ref()) * sgn >= 0.5 * abs(ep["ext"])]
            return len(good) >= 2                                          # die Abweichung muss jetzt immer noch da sein
        if reason.startswith("Das Stromnetz flackert"):
            t = self.now()
            return sum(1 for ts, _ in self.events if t - ts <= 30) >= 2     # das Flackern muss gerade eben noch passiert sein
        reads = self._reads(3)
        if reason.startswith("Die Spannung sinkt"):
            vs = [v for v, _, ok in reads if ok and v is not None]
            return len(vs) >= 2 and all(v < self.base * 0.95 for v in vs) and vs[-1] <= vs[0] + 1
        if reason.startswith("Die Spannung steigt"):
            vs = [v for v, _, ok in reads if ok and v is not None]
            return len(vs) >= 2 and all(v > self.base * 1.03 for v in vs) and vs[-1] >= vs[0] - 1
        if reason.startswith("Die Netzfrequenz sinkt"):
            hs = [hz for _, hz, ok in reads if ok and hz is not None]
            return len(hs) >= 2 and all(h < 49.75 for h in hs) and hs[-1] <= hs[0] + 0.02
        if reason.startswith("Die Netzfrequenz steigt"):
            hs = [hz for _, hz, ok in reads if ok and hz is not None]
            return len(hs) >= 2 and all(h > 50.25 for h in hs) and hs[-1] >= hs[0] - 0.02
        if reason.startswith("Die smarte Steckdose"):
            return not any(ok for _, _, ok in reads) and not self._gateway_up()   # antwortet sie oder der Router jetzt doch, ist es nur ein Aussetzer
        bad = 0
        for v, hz, ok in reads:
            if not ok:
                continue
            if reason.startswith("Die Spannung ist zu niedrig") and v is not None and v < v_crit:
                bad += 1
            elif reason.startswith("Die Spannung ist zu hoch") and v is not None and v > v_hi:
                bad += 1
            elif reason.startswith("Die Netzfrequenz") and hz is not None and not 49.0 <= hz <= 51.0:
                bad += 1
        if bad < 2:
            self._note(reason + ", aber die Kontrollmessung bestätigt es nicht. Ich warte weiter ab.")
            return False
        return True

    def push_age(self):
        return self.now() - self.last_push if self.last_push else 1e9

    def hold(self):
        """Das Shelly-Skript sendet nur bei Änderung (und alle 2 Sekunden ein Lebenszeichen). Dazwischen gilt der letzte Wert weiter: Er wird hier als neuer Messpunkt
        wiederholt, damit alle Zeitfenster des Wächters (2 Sekunden unter der Grenze, Trend, Muster) genau so laufen, als käme das Skript im Dauertakt."""
        with self.lock:
            if not self.push_recent or self.push_age() >= PUSH_ALIVE or self.now() - self.last_push < 0.2:
                return
            _, v, hz = self.push_recent[-1]
            self.feed(v, hz, True, True)

    def on_push(self, v, hz):
        """Ein Messwert vom Shelly-Skript (Push). Zählt für die Anzeige mit und läuft dann wie jeder andere Messwert durch den Wächter."""
        with self.lock:
            now = self.now()
            if self.last_push and now > self.last_push:
                rate = 1.0 / (now - self.last_push)
                self.push_hz = rate if not self.push_hz else self.push_hz + 0.2 * (rate - self.push_hz)
            self.last_push = now
            self.push_n += 1
            self.push_recent.append((now, v, hz))
            if self._last_pv is None or v != self._last_pv:
                if self._last_chg and now > self._last_chg:
                    rate = 1.0 / (now - self._last_chg)
                    self.push_chg_hz = rate if not self.push_chg_hz else self.push_chg_hz + 0.2 * (rate - self.push_chg_hz)
                self._last_chg, self._last_pv = now, v
            self.feed(v, hz, True, True)

    def feed_ups(self, status):
        """Der Zustand der USV (NUT, ups.status): OL = Netzbetrieb, OB = Batterie, LB = Akku fast leer. None = nicht erreichbar."""
        with self.lock:
            if status is None:
                self.ups, self.ups_bad = None, 0
            else:
                st = status.split()
                self.ups = {"status": status, "t": self.now()}
                self.ups_bad = self.ups_bad + 1 if ("OB" in st or "LB" in st) else 0
            self._step(grid_cfg())

    def _cancel(self, why):
        self.countdown = None
        self._note("Herunterfahren abgebrochen: " + why)
        notify("grid", "✅ Herunterfahren abgebrochen: " + why, key="grid-cancel", min_gap=30)

    def cancel(self, minutes=30):
        with self.lock:
            if self.countdown and self.countdown["dry"]:
                self.countdown = None
                self._note("Test abgebrochen.")
                return True
            if self.countdown:
                self.fp = min(30.0, self.fp + 4.0)                  # von Hand abgebrochen = Fehlalarm: der Wächter wird beim Schnellpfad etwas gelassener
                self.save_learn()
                self.snooze_until = self.now() + minutes * 60
                self._cancel(f"von Hand abgebrochen, der Wächter pausiert {minutes} Minuten")
                return True
        return False

    def test(self):
        with self.lock:
            if self.countdown:
                return False
            self.countdown = {"at": self.now() + 15, "reason": "Test", "dry": True}
            self._note("Test gestartet (der Server wird NICHT heruntergefahren).")
            return True

    def summary(self):
        if not self.lock.acquire(timeout=0.5):
            return dict(self._last_summary) if self._last_summary else {"mode": grid_cfg()["mode"], "state": "ok", "has_v": False, "v": None, "hz": None, "forecast": None, "push": None, "learn": None}
        try:
            s = self._summary()
            self._last_summary = s
            return s
        finally:
            self.lock.release()

    def _summary(self):
        cfg = grid_cfg()
        if True:
            now = self.now()
            seen = now - self.last_seen < 60
            cd = self.countdown
            state = "off" if cfg["mode"] == "off" else "countdown" if cd else "warn" if self.warned else "ok"
            fc, st3 = self.forecast(cfg), self.stability()
            return {"mode": cfg["mode"], "sens": cfg["sens"], "usv": cfg["usv"], "grace": cfg["grace"], "safe_write": cfg["safe_write"], "state": state,
                    "has_v": seen and self.last_v is not None, "v": round(self.last_v, 1) if seen and self.last_v is not None else None,
                    "hz": round(self.last_hz, 2) if seen and self.last_hz is not None else None, "base": round(self.base, 1) if self.base else None,
                    "fast": cfg["fast"], "source": cfg["source"], "push": {"age": round(self.push_age(), 1) if self.push_age() < 3600 else None, "hz": round(self.push_hz, 1), "chg": round(self.push_chg_hz, 1), "n": self.push_n}, "learn": {"hz_hours": sum(1 for i in range(24) if self._hz_ready(i)), "rate": round(self.rate[self._hour()], 1), "hours": sum(1 for i in range(24) if self._ready(i)), "ref": round(self._ref(), 1), "sigma": round(self._sigma(), 2), "ready": self._ready(), "fp": round(self.fp, 1)},
                    "series": [[int(t - now), v, h] for t, v, h in list(self.hist) if now - t <= 600], "v_crit": GRID_SENS[cfg["sens"]][0], "v_hi": GRID_HI[cfg["sens"]], "trend_v": round(self.trend() or 0.0, 3),
                    "stability": st3[0], "obs_h": round(st3[1] / 60, 1), "bad_min": st3[2], "last_event": [int(self.last_ev[0]), self.last_ev[1]] if self.last_ev else None,
                    "eta_at": int(now + fc["eta"]) if fc["eta"] is not None else None,
                    "training": GRID_TRAINING if GRID_TRAINING["text"] else None, "patterns": self._pat_view(), "pat_hit": (self.pat_hit[0].get("name"), self.pat_hit[1]) if self.pat_hit else None,
                    "forecast": fc, "hz_trend": round(self.hz_trend() or 0.0, 3), "trend": round(self.last_trend, 2), "noise": round(self.noise() or 0, 2), "score": self.score(), "warn_at": self._thr(cfg)[0], "trip_at": self._thr(cfg)[1],
                    "countdown": max(0, int(cd["at"] - now)) if cd else None, "dry": bool(cd and cd["dry"]), "reason": cd["reason"] if cd else self.warned,
                    "snoozed": max(0, int(self.snooze_until - now)), "last_trip": cfg["last_trip"], "rate": cfg["rate"], "nut": cfg["nut"], "poll_ms": self.poll_ms,
                    "ups": self.ups["status"] if self.ups and now - self.ups["t"] < 30 else None, "log": [[int(t), x] for t, x in list(self.log)[-8:]]}


GRID = GridGuard()
PUSH_FAILS = collections.defaultdict(list)


def grid_push_accept(ip, token, raw):
    """Nimmt einen Messwert vom Shelly-Skript entgegen. -> (ok, Fehlertext). Geprüft wird: Push eingeschaltet, Schlüssel richtig, Absender im Heimnetz
    (und bei einer IP-Adresse der Steckdose genau diese), Inhalt eine kleine, gültige Zahlenangabe."""
    cfg = grid_cfg()
    if cfg["source"] != "push" or not cfg["push_token"]:
        return False, "Das Shelly-Skript ist im ServerPanel nicht eingeschaltet."
    now = time.time()
    fl = [t for t in PUSH_FAILS[ip] if now - t < 60]
    PUSH_FAILS[ip] = fl
    if len(fl) >= 10:
        return False, "Zu viele Fehlversuche."
    if not hmac.compare_digest(str(token or "").encode(), cfg["push_token"].encode()):
        PUSH_FAILS[ip].append(now)
        if len(fl) == 0:
            audit("system", f"Stromnetz-Wächter: Push mit falschem Schlüssel von {ip}")
        return False, "Falscher Schlüssel."
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
        a = a.ipv4_mapped or a if getattr(a, "ipv4_mapped", None) else a
        if not (a.is_private or a.is_loopback or a.is_link_local):
            return False, "Nur aus dem Heimnetz erlaubt."
    except ValueError:
        return False, "Ungültiger Absender."
    host = (urlparse(eco_cfg().get("plug_url") or "").hostname or "")
    try:
        plug_ip = ipaddress.ip_address(host)
        if plug_ip != a and not a.is_loopback:
            return False, "Das kommt nicht von der eingetragenen Steckdose."
    except ValueError:
        pass                                                           # eingetragen ist ein Name, nicht eine IP: dann prüfen wir nur Heimnetz und Schlüssel
    try:
        j = json.loads(raw.decode("utf-8", "replace") or "{}")
        v = float(j["voltage"])
        hz = float(j["frequency"]) if j.get("frequency") is not None else None
    except (ValueError, KeyError, TypeError, AttributeError):
        return False, "Ungültige Daten."
    if not 0 <= v <= 500 or (hz is not None and not 0 <= hz <= 100):
        return False, "Werte außerhalb des möglichen Bereichs."
    GRID.on_push(v, hz)
    return True, ""


def api_grid_push_info(req):
    cfg = grid_cfg()
    token = cfg["push_token"]
    if not token:
        token = secrets.token_urlsafe(24)
        with cfg_lock:
            CFG["grid"] = dict(CFG.get("grid") or {}, push_token=token)
            save_config()
    return {"token": token, "tls": TLS_ON, "port": PORT, "ip": server_ip(), "age": GRID.push_age() if GRID.last_push else None, "hz": round(GRID.push_hz, 1), "chg": round(GRID.push_chg_hz, 1), "n": GRID.push_n}


def api_grid_push_key(req):
    token = secrets.token_urlsafe(24)
    with cfg_lock:
        CFG["grid"] = dict(CFG.get("grid") or {}, push_token=token)
        save_config()
    audit(req.user, "Stromnetz-Wächter: neuer Schlüssel für das Shelly-Skript erzeugt (das Skript muss neu eingetragen werden)")
    return {"ok": True, "token": token}


def grid_watcher():
    """Fragt die Steckdose (und die USV) ständig ab, solange der Wächter an ist. Das läuft in einem eigenen Thread, unabhängig von der Strom-Messung."""
    idx, last_ups = None, 0.0
    while True:
        try:
            cfg, ec = grid_cfg(), eco_cfg()
            if cfg["mode"] == "off" or not (ec["plug_url"] or cfg["nut"]):
                time.sleep(2)
                continue
            t0 = time.time()
            if cfg["source"] == "push" and GRID.push_age() < PUSH_ALIVE:
                GRID.hold()                                          # das Shelly-Skript liefert selbst (nur bei Änderung): der letzte Wert gilt weiter
            elif ec["plug_url"]:
                w, idx, err = plug_watts(ec["plug_url"], idx, ec.get("plug_user", ""), ec.get("plug_pass", ""), quick=True)
                a = plug_aux()
                GRID.poll_ms = int((time.time() - t0) * 1000)
                GRID.poll_fail = 0 if w is not None else GRID.poll_fail + 1
                GRID.feed(a["v"] if w is not None else None, a["hz"] if w is not None else None, w is not None, True)
            if cfg["nut"] and t0 - last_ups >= 1:
                last_ups = t0
                rc, out, _ = run(["upsc", cfg["nut"], "ups.status"], timeout=3)
                GRID.feed_ups(out.strip() if rc == 0 and out.strip() else None)
            iv = 1.0 if (cfg["rate"] == "adaptiv" and GRID.fast) else GRID_RATES[cfg["rate"]]
            if cfg["source"] == "push" and GRID.push_age() < PUSH_ALIVE:
                iv = 0.25
            elif ec["plug_url"] and GRID.poll_fail >= 3:
                iv = max(iv, 1.0)                                    # die Steckdose antwortet nicht: nicht auf sie einhämmern
            time.sleep(max(0.02, iv - (time.time() - t0)))
        except Exception as e:
            audit("system", f"Stromnetz-Wächter: {type(e).__name__}: {e}")
            time.sleep(2)


def api_grid_set(req):
    b = req.body
    mode, sens = b.get("mode"), b.get("sens")
    if mode not in ("off", "warn", "shutdown") or sens not in GRID_SENS:
        raise ApiError("Ungültige Angaben.")
    try:
        grace = int(b.get("grace", 3))
    except (TypeError, ValueError):
        raise ApiError("Die Wartezeit muss eine Zahl sein.")
    if not 1 <= grace <= 300:
        raise ApiError("Die Wartezeit vor dem Herunterfahren muss zwischen 1 und 300 Sekunden liegen.")
    rate, nut = b.get("rate") or "4hz", str(b.get("nut") or "").strip()
    if rate not in GRID_RATES:
        raise ApiError("Diesen Messtakt gibt es nicht.")
    if nut and not NUT_RE.fullmatch(nut):
        raise ApiError("Der USV-Name darf nur Buchstaben, Ziffern und . _ - @ : enthalten (zum Beispiel ups@localhost).")
    with cfg_lock:
        old = CFG.get("grid") or {}
        CFG["grid"] = {"mode": mode, "sens": sens, "usv": bool(b.get("usv")), "grace": grace, "last_trip": old.get("last_trip"),
                       "safe_write": bool(b.get("safe_write")), "wb_old": old.get("wb_old") or {}, "rate": rate, "nut": nut, "fast": b.get("fast") is not False,
                       "source": "push" if b.get("source") == "push" else "poll", "push_token": old.get("push_token") or secrets.token_urlsafe(24)}
        save_config()
    grid_writeback(bool(b.get("safe_write")))
    audit(req.user, f"Stromnetz-Wächter: {mode}, Empfindlichkeit {sens}, Notstrom-Modus {'AN' if b.get('usv') else 'AUS'}, Wartezeit {grace} s")
    return {"ok": True}


def api_grid(req):
    return {"grid": GRID.summary(), "plug": bool(eco_cfg().get("plug_url"))}


def api_grid_reset(req):
    if GRID.countdown and not GRID.countdown["dry"]:
        raise ApiError("Es läuft gerade ein Herunterfahren. Bitte erst abbrechen oder abwarten.")
    GRID.reset_learn()
    audit(req.user, "Stromnetz-Wächter: Gelerntes zurückgesetzt")
    return {"ok": True}


def api_grid_cancel(req):
    if not GRID.cancel():
        raise ApiError("Es läuft gerade kein Herunterfahren.")
    audit(req.user, "Stromnetz-Wächter: Herunterfahren von Hand abgebrochen")
    return {"ok": True}


def api_grid_test(req):
    if not GRID.test():
        raise ApiError("Es läuft schon ein Herunterfahren oder ein Test.")
    notify("grid", "🧪 Test des Stromnetz-Wächters gestartet. Der Server wird nicht heruntergefahren.", key="grid-test0")
    return {"ok": True}


def api_power_history(req):
    """Verlauf des Stromverbrauchs: Linie über die Zeit, Zusammenfassung und „Wann verbrauchst du viel?“ nach Uhrzeit."""
    rng = req.q1("range") or "24h"
    spans = {"24h": (86400, 300), "7d": (7 * 86400, 3600), "30d": (30 * 86400, 3 * 3600), "90d": (90 * 86400, 6 * 3600)}
    if rng not in spans:
        raise ApiError("Ungültiger Zeitraum.")
    span, step = spans[rng]
    m, now = METER, time.time()
    empty = {"range": rng, "step": step, "points": [], "summary": None, "byhour": [], "price": eco_cfg()["price"], "est_share": 0}
    if not m:
        return empty
    raw_min, raw_hour = list(m.hmin), list(m.hhour)
    if m.am and m.am[2] >= 6:                                             # die laufende Minute zählt erst mit, wenn sie halbwegs voll ist (sonst gibt es am Rand einen falschen Knick)
        raw_min.append([m.am[0], round(m.am[1] / m.am[2], 1), round(m.am[3], 1), 1 if m.am[4] * 2 >= m.am[2] else 0, 1 if m.am[5] * 2 >= m.am[2] else 0])
    src, unit = (raw_min, 60) if rng == "24h" else (raw_hour, 3600)
    src = [x for x in src if x[0] >= now - span]
    groups = {}
    for t, avg, mx, eco, est in src:
        g = groups.setdefault(t // step * step, [0.0, 0, 0.0, 0.0, 0.0])    # Summe, Anzahl, Spitze, Öko, geschätzt
        g[0] += avg
        g[1] += 1
        g[2] = max(g[2], mx)
        g[3] += eco
        g[4] += est
    pts = [[t, round(g[0] / g[1], 1), round(g[2], 1), 1 if g[3] * 2 >= g[1] else 0, 1 if g[4] * 2 >= g[1] else 0] for t, g in sorted(groups.items())]
    summary = None
    if src:
        peak = max(src, key=lambda x: x[2])
        kwh = sum(x[1] for x in src) * unit / 3600 / 1000
        summary = {"avg": round(sum(x[1] for x in src) / len(src), 1), "min": round(min(x[1] for x in src), 1), "peak": peak[2], "peak_t": peak[0],
                   "kwh": round(kwh, 3), "eco_share": round(sum(1 for x in src if x[3]) / len(src), 2), "from": src[0][0]}
    hours = [x for x in raw_hour if x[0] >= now - 30 * 86400] or [x for x in raw_min if x[0] >= now - 2 * 86400]
    by = {}
    for x in hours:
        by.setdefault(datetime.fromtimestamp(x[0]).hour, []).append(x[1])
    byhour = [round(sum(by[h]) / len(by[h]), 1) if h in by else None for h in range(24)]
    allrec = [x for x in raw_hour + raw_min]
    since = min((x[0] for x in allrec), default=None)
    recent = [x for x in raw_hour if x[0] >= now - 7 * 86400] or raw_min
    avg_recent = sum(x[1] for x in recent) / len(recent) if recent else None   # Grundlage für die Hochrechnung
    with power_lock:
        pw = dict(POWER)
    ec = eco_cfg()
    forecast = None
    if avg_recent is not None and since is not None and now - since >= 3600:
        kwh_m = avg_recent * 24 * 30 / 1000
        forecast = {"avg": round(avg_recent, 1), "kwh_month": round(kwh_m, 1), "kwh_year": round(avg_recent * 24 * 365 / 1000), "basis_h": round((now - since) / 3600, 1)}
    return {"range": rng, "step": step, "points": pts, "summary": summary, "byhour": byhour, "price": ec["price"],
            "est_share": round(sum(1 for x in src if x[4]) / len(src), 2) if src else 0,
            "since": since, "forecast": forecast, "now_w": pw.get("watts"), "reset": reset_info(m),
            "source": {"text": pw.get("source", ""), "kind": pw.get("kind", ""), "full": bool(pw.get("full")), "base_w": round(base_w_of(ec), 1), "base_auto": ec["base_w"] is None}}


def _hist_avg(m, since=0):
    """Durchschnittliche Leistung (Watt) und Zahl der Stunden Messzeit seit einem Zeitpunkt; Stundenwerte, sonst Minutenwerte."""
    rows, per_h = [x for x in list(m.hhour) if x[0] >= since], 1
    if not rows:
        rows, per_h = [x for x in list(m.hmin) if x[0] >= since], 60
    if not rows:
        return None, 0.0
    return sum(x[1] for x in rows) / len(rows), len(rows) / per_h


def reset_info(m):
    """Vergleich vorher/nachher seit dem letzten Zurücksetzen, oder None, wenn nie zurückgesetzt wurde."""
    r = CFG.get("power_reset")
    if not r or not m:
        return None
    avg, hours = _hist_avg(m, r["t"])
    return {"t": r["t"], "before_w": r.get("before_w"), "before_h": r.get("before_h"), "after_w": round(avg, 1) if avg is not None and hours >= 1 else None}


def api_power_history_reset(req):
    """Verlauf löschen (z. B. nach einem Umbau). Der alte Durchschnitt wird gemerkt, damit man danach den Unterschied sieht."""
    m = METER
    if not m:
        raise ApiError("Es wird noch nichts gemessen.")
    prev = (CFG.get("power_reset") or {}).get("t", 0)
    avg, hours = _hist_avg(m, prev)
    now = int(time.time())
    with cfg_lock:
        CFG["power_reset"] = {"t": now, "before_w": round(avg, 1) if avg is not None and hours >= 1 else None, "before_h": round(hours, 1)}
        save_config()
    m.hmin.clear()
    m.hhour.clear()
    m.am = m.ah = None
    m.save()
    audit(req.user, "Stromverlauf zurückgesetzt")
    return {"ok": True}


def power_month(days, price):
    """Kosten dieses Monats bisher, Hochrechnung bis Monatsende und Trend (letzte 24 h gegen die 6 Tage davor)."""
    now_dt = datetime.now()
    prefix = now_dt.strftime("%Y-%m")
    wh = sum(d.get("wh", 0) for k, d in days.items() if k.startswith(prefix))
    out = {"wh": round(wh), "forecast_wh": None, "trend": None, "since": None}
    if not METER:
        return out
    now = time.time()
    rec = list(METER.hhour) + list(METER.hmin)
    recent = [x[1] for x in rec if x[0] >= now - 7 * 86400]
    since = min((x[0] for x in rec), default=now)
    if since > now_dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp():
        out["since"] = since                                           # der Monat ist noch nicht von Anfang an aufgezeichnet
    if recent and now - since >= 3600:
        day = [x[1] for x in rec if x[0] >= now - 86400]                  # was zuletzt los war ...
        longer = [x[1] for x in rec if x[0] >= now - 30 * 86400]          # ... und was das Panel über die Zeit gelernt hat
        day = day or longer                                                # war der Server länger als einen Tag aus, gibt es „zuletzt“ nicht: dann zählt alles Gelernte
        a, b = sum(day) / len(day), sum(longer) / len(longer)
        avg = b if now - since < 2 * 86400 else 0.5 * a + 0.5 * b         # in den ersten 2 Tagen gibt es nichts Älteres zum Mischen
        out["forecast_wh"] = round(avg * 24 * 30)                          # auf einen Monat (30 Tage) hochgerechnet
    last = [x[1] for x in rec if x[0] >= now - 86400]
    before = [x[1] for x in rec if now - 7 * 86400 <= x[0] < now - 86400]
    if last and len(before) >= 6 and now - since >= 2 * 86400:
        a, b = sum(last) / len(last), sum(before) / len(before)
        out["trend"] = {"now": round(a, 1), "before": round(b, 1), "pct": round((a - b) / b * 100) if b > 0 else 0}
    return out


def power_summary(admin):
    with power_lock:
        p = dict(POWER)
    ec = eco_cfg()
    days = dict(METER.stats["days"]) if METER else {}
    today = days.get(datetime.now().strftime("%Y-%m-%d"), {})

    def tot(key, ds):
        return sum(d.get(key, 0) for d in ds)
    allv = list(days.values())
    off = (METER.stats["bins"]["off"] if METER else {})
    p["eco"] = {"on": ec["on"], "price": ec["price"], "month": power_month(days, ec["price"]),
                "turbo": turbo_state(), "failed": list((CFG.get("eco") or {}).get("failed", [])),
                "applied": [ECO_EXTRAS[k][0] for k in (CFG.get("eco") or {}).get("applied", []) if k in ECO_EXTRAS],
                "baseline_ready": any(v[1] >= 12 for v in off.values()),
                "today": {"wh": round(tot("wh", [today])), "saved_wh": round(max(0, tot("hdd_wh", [today])) + max(0, tot("cpu_wh", [today]))),
                          "hdd_wh": round(max(0, tot("hdd_wh", [today]))), "cpu_wh": round(max(0, tot("cpu_wh", [today])))},
                "total": {"wh": round(tot("wh", allv)), "saved_wh": round(max(0, tot("hdd_wh", allv)) + max(0, tot("cpu_wh", allv))),
                          "hdd_wh": round(max(0, tot("hdd_wh", allv))), "cpu_wh": round(max(0, tot("cpu_wh", allv))),
                          "days": len(days), "eco_h": round(tot("eco_s", allv) / 3600, 1)}}
    p["grid"] = GRID.summary() if (ec["plug_url"] or GRID.last_seen or grid_cfg()["nut"]) else None
    if admin:
        p["settings"] = {k: ec[k] for k in ("hdd_w", "base_w", "idle_w", "max_w", "plug_url", "plug_user")}
        p["settings"]["plug_pass_set"] = bool(ec.get("plug_pass"))     # das Passwort selbst geht nie zurück ins Browserfenster
        p["settings"]["base_auto"] = {"w": AUTO_BASE[0], "text": AUTO_BASE[1]}
        groups = eco_groups()
        p["settings"]["extras"] = [{"key": k, "label": v[0], "text": v[1], "risk": v[2], "avail": bool(groups.get(k)),
                                    "on": bool(ec["extras"].get(k, v[3]))} for k, v in ECO_EXTRAS.items()]
    return p


def _sysw(path, val):
    try:
        with open(path, "w") as f:
            f.write(str(val))
        return True
    except OSError:
        return False


def _usb_sleepable(dev):
    """Tastaturen/Mäuse (HID) und USB-Speicher nie schlafen legen: sie würden hängen oder Daten verzögern."""
    classes = {_read(p).strip() for p in glob.glob(dev + "/*:*/bInterfaceClass")}
    return not classes & {"03", "08"} and _read(dev + "/bDeviceClass").strip() not in ("03", "08")


def eco_groups():
    """Alle Einstellungen, die der Öko-Modus ändern kann, nach Maßnahme geordnet: {Schlüssel: [(Datei, Öko-Wert)]}.
    Leere Liste = auf diesem Server nicht möglich."""
    g = {k: [] for k in ("cpu", "turbo") + tuple(ECO_EXTRAS)}
    for pol in sorted(glob.glob(CPU_DIR + "/cpu[0-9]*/cpufreq")):
        drv = _read(pol + "/scaling_driver").strip()
        avail = _read(pol + "/scaling_available_governors").split()
        pref = _read(pol + "/energy_performance_available_preferences").split()
        epb = os.path.dirname(pol) + "/power/energy_perf_bias"
        if "balance_power" in pref:                                   # intel_pstate (HWP), amd-pstate-epp: Energie-Vorgabe statt Taktbremse
            if "powersave" in avail:                                  # im Regler „performance“ nimmt der Treiber die Energie-Vorgabe nicht an: erst umstellen
                g["cpu"].append((pol + "/scaling_governor", "powersave"))
            g["cpu"].append((pol + "/energy_performance_preference", "balance_power"))
        elif drv.endswith("pstate") and "powersave" in avail:
            g["cpu"].append((pol + "/scaling_governor", "powersave"))
        else:
            gov = next((x for x in ("schedutil", "ondemand", "conservative") if x in avail), None)
            if gov:
                g["cpu"].append((pol + "/scaling_governor", gov))
        if "balance_power" not in pref and os.path.exists(epb):       # ältere Intel-Prozessoren ohne HWP: Energie-Vorgabe im Prozessor (0 schnell … 15 sparsam)
            g["cpu"].append((epb, "8"))
    if os.path.exists(CPU_DIR + "/intel_pstate/no_turbo"):
        g["turbo"].append((CPU_DIR + "/intel_pstate/no_turbo", "1"))
    elif os.path.exists(CPU_DIR + "/cpufreq/boost"):
        g["turbo"].append((CPU_DIR + "/cpufreq/boost", "0"))
    else:                                                             # neuere Kernel (AMD): Turbo je Prozessorgruppe
        for f in sorted(glob.glob(CPU_DIR + "/cpu[0-9]*/cpufreq/boost")):
            g["turbo"].append((f, "0"))
    for f in sorted(glob.glob("/sys/class/scsi_host/host*/link_power_management_policy")):
        if _read(f).strip():
            g["sata"].append((f, "med_power_with_dipm"))
    if os.path.exists("/sys/module/snd_hda_intel/parameters/power_save"):
        g["audio"].append(("/sys/module/snd_hda_intel/parameters/power_save", "1"))
    if os.path.exists("/proc/sys/kernel/nmi_watchdog"):
        g["nmi"].append(("/proc/sys/kernel/nmi_watchdog", "0"))
    for dev in sorted(glob.glob("/sys/bus/usb/devices/*")):
        if os.path.exists(dev + "/power/control") and _usb_sleepable(dev):
            g["usb"].append((dev + "/power/control", "auto"))
    for dev in sorted(glob.glob("/sys/bus/pci/devices/*")):
        cls = _read(dev + "/class").strip()[:4]                       # 0x01 Speicher-Controller, 0x02 Netzwerk: bleiben unberührt
        if os.path.exists(dev + "/power/control") and cls not in ("0x01", "0x02"):
            g["pci"].append((dev + "/power/control", "auto"))
    if os.path.exists("/sys/module/pcie_aspm/parameters/policy"):
        g["aspm"].append(("/sys/module/pcie_aspm/parameters/policy", "powersave"))
    if os.path.exists("/proc/sys/vm/dirty_writeback_centisecs") and not bool((CFG.get("grid") or {}).get("safe_write")):
        g["writeback"].append(("/proc/sys/vm/dirty_writeback_centisecs", "1500"))
    return g


def _read_val(path):
    s = _read(path).strip()
    m = re.search(r"\[([^\]]+)\]", s)
    return m.group(1) if m else s


def turbo_state():
    """True = Turbo-Takt an, False = aus, None = auf diesem Server nicht schaltbar."""
    g = eco_groups()["turbo"]
    vals = [_read_val(p) == ("0" if v == "1" and "no_turbo" in p else "1") for p, v in g if _read_val(p) != ""]
    return None if not vals else any(vals)


def eco_apply(on):
    """Öko-Modus ein- oder ausschalten. Die alten Werte werden gemerkt und beim Ausschalten zurückgeschrieben."""
    ec = eco_cfg()
    saved = ec["saved"]
    failed = []
    if on:
        g = eco_groups()
        keys = ["cpu", "turbo"] + [k for k, v in ECO_EXTRAS.items() if ec["extras"].get(k, v[3])]   # Turbo-Takt ist im Öko-Modus immer aus
        for key in keys:
            bad = False
            for path, val in g[key]:
                if path not in saved:
                    old = _read(path).strip()
                    m = re.search(r"\[([^\]]+)\]", old)               # z.B. "[default] performance powersave" -> "default"
                    old = m.group(1) if m else old
                    if old:
                        saved[path] = old
                bad |= not _sysw(path, val) or _read_val(path) != val   # nachlesen: manche Treiber nehmen den Wert stillschweigend nicht an
            if bad and key in ("cpu", "turbo"):
                failed.append(key)
    else:
        for path, old in reversed(list(saved.items())):               # umgekehrt: erst Energie-Vorgabe, dann Regler
            _sysw(path, old)
        saved = {}
    g = eco_groups() if on else {}                                      # nicht unter der Sperre berechnen (liest Dateien und die Einstellungen)
    with cfg_lock:
        e = dict(ECO_DEFAULTS)
        e.update(CFG.get("eco") or {})
        e.update(saved=saved, on=bool(on), failed=failed, applied=[k for k, v in ECO_EXTRAS.items() if e["extras"].get(k, v[3]) and g.get(k)] if on else [])
        CFG["eco"] = e
        save_config()


def api_eco_set(req):
    b = req.body
    new = {}
    if "calibrate_w" in b:                                               # „Mein Messgerät zeigt X Watt“: den Zuschlag (oder die Schätzung) so verschieben, dass es stimmt
        try:
            real = float(str(b["calibrate_w"]).replace(",", "."))
        except ValueError:
            raise ApiError("Bitte eine Zahl eintragen, zum Beispiel 42.")
        if not 1 <= real <= 2000:
            raise ApiError("Der Wert muss zwischen 1 und 2000 Watt liegen.")
        with power_lock:
            p = dict(POWER)
        if p["watts"] is None:
            raise ApiError("Es gibt noch keinen Messwert. Bitte warte einen Moment.")
        if p["full"] and p["kind"] == "measured":
            raise ApiError("Dein Wert kommt schon vom ganzen Server (Steckdose oder Plattform-Sensor). Da muss nichts abgeglichen werden.")
        ec0, delta = eco_cfg(), real - p["watts"]
        if p["kind"] == "estimated":
            new["idle_w"] = round(max(1.0, ec0["idle_w"] + delta), 1)
            new["max_w"] = round(max(new["idle_w"], ec0["max_w"] + delta), 1)
        else:
            new["base_w"] = round(min(500.0, max(0.0, base_w_of(ec0) + delta)), 1)
        audit(req.user, f"Stromanzeige abgeglichen: Messgerät {real:g} W, Panel zeigte {p['watts']:g} W")
    if "base_w" in b and str(b["base_w"] if b["base_w"] is not None else "").strip() == "":
        new["base_w"] = None                                           # leer = automatisch schätzen
    if isinstance(b.get("extras"), dict):
        new["extras"] = {k: bool(b["extras"][k]) for k in ECO_EXTRAS if k in b["extras"]}
    for k, lo, hi, label in (("price", 0, 5, "Strompreis"), ("hdd_w", 0, 30, "Ersparnis pro Festplatte"), ("base_w", 0, 500, "Zuschlag"),
                             ("idle_w", 1, 1000, "Leerlauf-Leistung"), ("max_w", 1, 2000, "Volllast-Leistung")):
        if k in b and k not in new:
            try:
                v = float(b[k])
            except (TypeError, ValueError):
                raise ApiError(f"Ungültiger Wert: {label}.")
            if not lo <= v <= hi:
                raise ApiError(f"{label}: Der Wert muss zwischen {lo} und {hi} liegen.")
            new[k] = v
    if "plug_url" in b:
        u = str(b["plug_url"]).strip().rstrip("/")
        if u and not re.fullmatch(r"https?://[A-Za-z0-9.\-]{1,200}(:\d{1,5})?", u):
            raise ApiError("Die Adresse der Steckdose muss so aussehen: http://192.168.178.50")
        new["plug_url"] = u
    if "plug_user" in b:
        new["plug_user"] = str(b["plug_user"]).strip()[:64]
        if not new["plug_user"]:
            new["plug_pass"] = ""                                      # ohne Benutzername kein Passwort
    if b.get("plug_pass"):                                             # leer = unverändert lassen
        new["plug_pass"] = str(b["plug_pass"])[:128]
    ec = eco_cfg()
    if new.get("max_w", ec["max_w"]) < new.get("idle_w", ec["idle_w"]):
        raise ApiError("Die Volllast-Leistung darf nicht kleiner sein als die Leerlauf-Leistung.")
    with cfg_lock:
        e = dict(ECO_DEFAULTS)
        e.update(CFG.get("eco") or {})
        e.update(new)
        CFG["eco"] = e
        save_config()
    if "on" in b or ("extras" in new and ec["on"]):
        want = bool(b["on"]) if "on" in b else ec["on"]
        if ec["on"]:
            eco_apply(False)
        if want:
            eco_apply(True)
        audit(req.user, "Öko-Modus " + ("eingeschaltet" if want else "ausgeschaltet"))
    elif new:
        audit(req.user, "Strom-Einstellungen geändert")
    return power_summary(True)


def server_alerts(admin, nas=None):
    """Alles, was der Server dir zu sagen hat, an einer Stelle (für die Statuszeile oben auf der Startseite). Prozessor, Speicher, Platten, Dienste und Backup zeigt die Startseite selbst."""
    out = []

    def add(i, lvl, title, text, go=""):
        out.append({"id": i, "level": lvl, "title": title, "text": text, "go": go})
    fans = (SAMPLER.snapshot(False).get("fans") if SAMPLER else None) or []
    for f in fans:
        if f.get("state") == "bad":
            add("fan:" + f["id"], "bad", f"{f['label']} steht still" if f["rpm"] < 30 else f"{f['label']} dreht kaum",
                (f"Der Lüfter meldet {f['rpm']} U/min, hat aber früher gedreht. Ist er abgesteckt oder defekt? Ohne Kühlung kann der Server zu heiß werden." if f["rpm"] < 100 else f"Er dreht nur mit {f['rpm']} U/min, obwohl es warm ist."), "#/server")
    if admin and FANCTL and fc_cfg()["on"] and FANCTL.err:
        add("fanctl", "warn", "Lüftersteuerung", FANCTL.err, "#/server")
    try:
        p = PING.summary()
        if p.get("lvl") == "bad":
            add("ping", "warn", "Internet: " + str(p.get("q") or "gestört"), "Der Server erreicht das Internet nicht richtig. Prüfe Router und Kabel.", "#/overview")
    except Exception:
        pass
    if admin:
        if nas:
            if not nas.get("mounted"):
                add("nas-mount", "bad", "NAS nicht erreichbar", "Der NAS-Speicher ist nicht eingehängt. Prüfe die Platten und Kabel.", "#/nas")
            elif nas.get("degraded"):
                add("nas-deg", "bad", "NAS: eine Platte fehlt oder ist defekt", "Die Daten sind noch da, aber nicht mehr doppelt gesichert. Stecke eine Ersatzplatte an.", "#/nas")
            elif nas.get("pct") is not None and not nas.get("growing"):
                add("nas-sync", "warn", "NAS gleicht gerade ab", f"Der Abgleich ist bei {nas['pct']:.0f} %. In der Zeit sind die Daten weniger sicher.", "#/nas")
        try:
            g = grid_cfg()
            if g["mode"] != "off":
                gs = GRID.summary()
                if gs.get("state") == "countdown":
                    add("grid", "bad", "Stromnetz-Problem", "Der Server fährt gleich sicher herunter." if not gs.get("dry") else "Test des Stromnetz-Wächters.", "#/server")
                elif gs.get("state") == "warn":
                    add("grid", "warn", "Stromnetz unruhig", "Spannung oder Frequenz schwanken. Der Wächter beobachtet es.", "#/server")
                elif (gs.get("forecast") or {}).get("risk", 0) >= 70:
                    add("grid", "warn", "Stromausfall könnte drohen", "Die Prognose sieht ein hohes Risiko.", "#/server")
        except Exception:
            pass
        sec = sum(1 for x in UPD["pkgs"] if x.get("security"))
        if sec:
            add("upd-sec", "warn", f"{sec} Sicherheitsupdate{'s' if sec > 1 else ''} offen", "Installiere sie unter Server → Updates.", "#/server")
        if UPD["checked"] and reboot_needed():
            add("reboot", "warn", "Neustart nötig", "Ein Update (zum Beispiel der Kernel) wirkt erst nach einem Neustart.", "#/server")
        if SU.get("found"):
            add("su-new", "info", "Neue ServerPanel-Version", f"Version {SU['found']['build']} liegt bereit. Installieren unter Server → Neue ServerPanel-Version.", "#/server")
        out.extend(net_alerts(True))
        out.extend(gm_alerts())
        now = time.time()
        n_fail = sum(1 for ts in _fails.values() for t in ts if now - t < 600)
        if n_fail >= 3:
            add("logins", "warn", "Falsche Anmeldungen", f"In den letzten 10 Minuten gab es {n_fail} falsche Anmeldeversuche am ServerPanel.", "#/server")
    return out


def api_metrics(req):
    d = SAMPLER.snapshot(req.q1("history") == "1")
    d["power"] = power_summary(req.sess.get("admin", False))
    d["health"] = health_brief() if req.sess.get("admin", False) else None
    d["info"] = system_info()
    d["disks"] = disk_list()
    d["failed_services"] = failed_services()
    d["ping"] = PING.summary()
    d["nas"] = nas_brief() if req.sess.get("admin", False) else None
    d["alerts"] = server_alerts(req.sess.get("admin", False), d["nas"])
    d["version"] = VERSION_FULL                                  # damit eine offene Seite merkt, dass das ServerPanel aktualisiert wurde
    d["now"] = int(time.time())
    return d


