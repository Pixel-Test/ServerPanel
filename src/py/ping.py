# Datei: py/ping.py
# Ping in die Außenwelt: prüft laufend die Verbindung ins Internet und zeigt Ausfälle.

# ---------------------------------------------------------------- Ping in die Außenwelt
PING_TARGETS = ("1.1.1.1", "8.8.8.8")                    # Cloudflare und Google: zwei Ziele, damit nicht ein einzelner Ausfall als „Internet weg“ gilt
PING_EVERY = int(os.environ.get("SERVERPANEL_PING_EVERY", "10"))
PING_RE = re.compile(r"time[=<]\s*([\d.,]+)\s*ms")


def default_gateway():
    for ln in _read("/proc/net/route").splitlines()[1:]:
        f = ln.split()
        if len(f) > 2 and f[1] == "00000000" and f[2] != "00000000":
            try:
                return ".".join(str(int(f[2][i:i + 2], 16)) for i in (6, 4, 2, 0))
            except ValueError:
                return ""
    return ""


def ping_once(host, timeout=2.0):
    """Antwortzeit in Millisekunden oder None. Erst echtes Ping (ICMP), geht das nicht, die Zeit für den Verbindungsaufbau zu einem offenen Port."""
    if shutil.which("ping"):
        rc, out, _ = run(["ping", "-n", "-c", "1", "-W", str(int(timeout)), host], timeout=timeout + 2)
        m = PING_RE.search(out)
        if rc == 0 and m:
            try:
                return float(m.group(1).replace(",", "."))
            except ValueError:
                return None
        if rc == 1:                                       # das Programm läuft, das Ziel antwortet nicht
            return None
    for port in (443, 53, 80):
        t0 = time.time()
        try:
            socket.create_connection((host, port), timeout).close()
            return (time.time() - t0) * 1000
        except OSError:
            continue
    return None


class PingMonitor(threading.Thread):
    """Misst alle paar Sekunden, wie schnell das Internet antwortet (und der Router), und merkt sich eine Stunde lang."""

    def __init__(self, ping_fn=ping_once, now_fn=time.time):
        super().__init__(daemon=True)
        self.ping, self.now = ping_fn, now_fn
        self.hist = collections.deque(maxlen=360)          # (Zeit, ms oder None) für das beste Ziel
        self.gw = collections.deque(maxlen=60)             # (Zeit, ms oder None) für den Router
        self.lock = threading.Lock()

    def cycle(self, targets=PING_TARGETS, gw=None):
        res = [self.ping(t) for t in targets]
        ok = [x for x in res if x is not None]
        g = self.ping(gw, 1.0) if gw else None
        with self.lock:
            self.hist.append((self.now(), min(ok) if ok else None))
            if gw:
                self.gw.append((self.now(), g))

    def run(self):
        while True:
            try:
                if not (CFG.get("ping_off")):
                    self.cycle(PING_TARGETS, default_gateway())
            except Exception:
                pass
            time.sleep(PING_EVERY)

    def summary(self):
        with self.lock:
            h, gw = list(self.hist), list(self.gw)
        if CFG.get("ping_off"):
            return {"on": False}
        if not h:
            return {"on": True, "ms": None, "n": 0}
        now = self.now()
        recent = [x for t, x in h if now - t <= 300]
        vals = [x for x in recent if x is not None]
        cur = [x for t, x in h if now - t <= 60] or [x for _, x in h[-3:]]            # „jetzt“: die letzte Minute (mindestens drei Messungen)
        cur_vals = [x for x in cur if x is not None]
        last = [x for _, x in h[-3:] if x is not None]
        ms = sorted(last)[len(last) // 2] if last else None
        loss = round(100 * (len(recent) - len(vals)) / len(recent)) if recent else 0           # Verlust der letzten 5 Minuten (nur zur Anzeige)
        loss_now = round(100 * (len(cur) - len(cur_vals)) / len(cur)) if cur else 0           # Verlust jetzt: danach richtet sich die Bewertung, damit ein behobener Ausfall nicht minutenlang „schlecht“ bleibt
        j = [abs(a - b) for a, b in zip(cur_vals, cur_vals[1:])]
        jitter = round(sum(j) / len(j), 1) if j else 0.0
        hour = [x for t, x in h if now - t <= 3600 and x is not None]
        gms = [x for _, x in gw[-3:] if x is not None]
        if ms is None:
            q = "keine Verbindung" if not gms else "Internet gestört"
            lvl = "bad"
        elif loss_now >= 10 or ms > 200:
            q, lvl = "schlecht", "bad"
        elif loss_now >= 2 or ms > 100 or jitter > 30:
            q, lvl = "mäßig", "warn"
        elif ms > 40 or jitter > 10:
            q, lvl = "gut", "ok"
        else:
            q, lvl = "sehr gut", "ok"
        note = "kurzer Ausfall vor Kurzem, jetzt stabil" if ms is not None and loss >= 10 and loss_now == 0 else ""
        return {"on": True, "ms": round(ms, 1) if ms is not None else None, "loss": loss, "loss_now": loss_now, "note": note, "jitter": jitter, "avg": round(sum(hour) / len(hour), 1) if hour else None,
                "max": round(max(hour), 1) if hour else None, "gw_ms": round(sorted(gms)[len(gms) // 2], 1) if gms else None, "q": q, "lvl": lvl, "n": len(h),
                "series": [round(x, 1) if x is not None else None for _, x in h[-60:]]}


PING = PingMonitor()


def api_ping_set(req):
    on = bool(req.body.get("on"))
    with cfg_lock:
        if on:
            CFG.pop("ping_off", None)
        else:
            CFG["ping_off"] = True
        save_config()
    audit(req.user, "Internet-Ping: " + ("AN" if on else "AUS"))
    return {"ok": True}


