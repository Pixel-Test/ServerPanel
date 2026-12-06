"""Vortraining und Prüfung der Früherkennung mit simulierten Netzstörungen (nach den Störungsklassen von EN 50160, IEEE 1159 und ENTSO-E).
Aufruf: python3 grid_train.py tune | eval"""
import os, sys, math, random, tempfile, json, time, itertools
os.environ["SERVERPANEL_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, "/root/sp")
import serverpanel as sp
sp.init_config()
sp.save_config = lambda: None
sp.notify = lambda *a, **k: None
sp.time.sleep = lambda s: None
if os.environ.get('GRID_TUNE_JSON'):
    sp.GRID_TUNE.update(json.loads(os.environ['GRID_TUNE_JSON']))
T0 = 1_700_000_000.0


class Sim:
    """Ein simuliertes Stromnetz: Grundrauschen, Tagesgang, harmlose Geräteeinbrüche und Störungsszenarien."""

    def __init__(self, seed):
        self.r = random.Random(seed)

    def base(self, n, start_hour=18):
        r = self.r
        v, hz = 0.0, 0.0
        out = []
        for i in range(n):
            v = 0.95 * v + r.gauss(0, 0.25)                 # träge Schwankung, etwa 0,5 V Streuung
            hz = 0.98 * hz + r.gauss(0, 0.004)
            load = -1.5 * math.sin((start_hour + i / 3600.0 - 6) / 24 * 2 * math.pi)   # abends etwas niedriger
            out.append([230.0 + load + v, 50.0 + hz])
        return out

    def benign(self, arr):
        """Harmlose Dinge, wie sie in jedem Haushalt vorkommen."""
        r, n = self.r, len(arr)
        t = r.uniform(300, 900)
        while t < n:                                       # Kühlschrank, Pumpen: kurze, kleine Einbrüche alle 15 bis 40 Minuten
            d, L = r.uniform(3, 14), int(r.uniform(1, 4))
            for k in range(L):
                if t + k < n:
                    arr[int(t) + k][0] -= d * (1 if k else 0.7)
            t += r.uniform(900, 2400)
        t = r.uniform(600, 3600)
        while t < n:                                       # Backofen, Trockner, Wasserkocher: mittlere Einbrüche für Sekunden bis Minuten
            d, L = r.uniform(6, 22), int(r.uniform(5, 240))
            for k in range(L):
                if t + k < n:
                    arr[int(t) + k][0] -= d
            t += r.uniform(3600, 14400)
        t = r.uniform(900, 7200)
        while t < n:                                       # selten: Spannungsspitzen beim Abschalten großer Lasten
            d, L = r.uniform(4, 12), int(r.uniform(1, 3))
            for k in range(L):
                if t + k < n:
                    arr[int(t) + k][0] += d
            t += r.uniform(7200, 30000)
        return arr

    def scenario(self, kind, n=600, t_start=150):
        """Gibt (Werte, Zeitpunkt des Ausfalls) zurück. Der Ausfall ist der Moment, an dem die Steckdose (und der Server) weg ist."""
        r = self.r
        arr = self.benign(self.base(n))
        k = t_start
        if kind == "absinken":                             # Netz wird schwach: stetiges Absinken, dann Ausfall
            rate = r.uniform(0.2, 1.5)
            floor = r.uniform(120, 185)
            v = 0.0
            while k < n:
                v += rate
                for q in range(k, min(n, k + 1)):
                    arr[q][0] -= v
                if 230 - v < floor:
                    return arr[:k + int(r.uniform(0, 8))], k + int(r.uniform(0, 8))
                k += 1
        if kind == "stufe":                                # Einbruch auf ein tiefes Niveau, hält, dann Ausfall
            depth, hold = r.uniform(40, 90), int(r.uniform(15, 100))
            for q in range(k, min(n, k + hold)):
                arr[q][0] -= depth
            return arr[:k + hold], k + hold
        if kind == "frequenz":                             # Frequenz fällt, Spannung leicht mit
            rate = r.uniform(0.02, 0.1)
            f, k0 = 0.0, k
            while k < n:
                f += rate
                arr[k][1] -= f
                arr[k][0] -= min(15.0, 0.1 * (k - k0))
                if 50 - f < 49.0 - r.uniform(0, 0.3):
                    return arr[:k + 2], k + 2
                k += 1
        if kind == "flackern":                             # starkes Flackern, dann Ausfall
            L = int(r.uniform(12, 60))
            a = r.uniform(15, 35)
            for q in range(k, min(n, k + L)):
                arr[q][0] += a * (1 if (q - k) % 2 else -1) * r.uniform(0.6, 1.0)
            return arr[:k + L], k + L
        if kind == "ueberspannung":                        # Spannung steigt, dann Ausfall
            rate = r.uniform(0.2, 1.4)
            ceil = r.uniform(256, 290)
            v = 0.0
            while k < n:
                v += rate
                arr[k][0] += v
                if 230 + v > ceil:
                    return arr[:k + 2], k + 2
                k += 1
        if kind == "schlagartig":                          # kein Vorbote: von jetzt auf gleich weg
            return arr[:k], k
        return arr, None


def make_guard(tune=None):
    T = [T0]
    DOWN = []
    sp.CFG["grid"] = {"mode": "shutdown", "sens": "normal", "fast": True}
    g = sp.GridGuard(shutdown_fn=lambda w: DOWN.append((T[0], w)), now_fn=lambda: T[0], uptime_fn=lambda: 99999, reread_fn=None, gateway_fn=lambda: True)
    g.presync = lambda: None
    g.last_cur = [230.0, 50.0]
    g.reread = lambda n: [(g.last_cur[0], g.last_cur[1], True)] * n
    g.save_learn = lambda: None
    for h in range(24):                                   # „eingelernt“: so, als wäre der Wächter schon Tage in Betrieb
        g.lv[h], g.lvar[h], g.ln[h] = 230.0, 0.5, 5000
        g.lh[h], g.lhvar[h], g.lhn[h] = 50.0, 0.0008, 5000
    g.base = 230.0
    return g, T, DOWN


def run_series(arr, t_out=None, warm=120):
    g, T, DOWN = make_guard()
    for i in range(warm):                                 # kurzes Einschwingen mit ruhigen Werten
        T[0] += 1.0
        g.last_cur = [230.0, 50.0]
        g.feed(230.0, 50.0, True, True)
    t_a = T[0]
    for i, (v, hz) in enumerate(arr):
        T[0] += 1.0
        g.last_cur = [v, hz]
        g.feed(round(v, 1), round(hz, 2), True, True)
        if DOWN:
            break
    trip = DOWN[0][0] - t_a if DOWN else None
    return trip, g, DOWN


def evaluate(n_per=40, benign_hours=6, seed=1, kinds=("absinken", "stufe", "frequenz", "flackern", "ueberspannung")):
    res = {}
    for kind in kinds + ("schlagartig",):
        det, leads = 0, []
        for i in range(n_per):
            sim = Sim(seed * 100000 + hash(kind) % 1000 * 100 + i)
            arr, t_out = sim.scenario(kind)
            trip, g, D = run_series(arr, t_out)
            if trip is not None and t_out is not None and trip < t_out:
                det += 1
                leads.append(t_out - trip)
        res[kind] = {"n": n_per, "erkannt": det, "lead_med": sorted(leads)[len(leads) // 2] if leads else None, "lead_min": min(leads) if leads else None}
    fa, secs = 0, 0
    for i in range(benign_hours):
        sim = Sim(seed * 7919 + i)
        arr = sim.benign(sim.base(3600, start_hour=(18 + i) % 24))
        trip, g, D = run_series(arr, None)
        secs += 3600
        if trip is not None:
            fa += 1
    res["benign"] = {"hours": benign_hours, "false": fa, "per_day": round(fa / (secs / 86400), 2)}
    return res


def score(res):
    kinds = [k for k in res if k not in ("benign", "schlagartig")]
    det = sum(res[k]["erkannt"] for k in kinds) / max(1, sum(res[k]["n"] for k in kinds))
    leads = [res[k]["lead_med"] or 0 for k in kinds]
    return det, sum(leads) / len(leads), res["benign"]["per_day"]


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "eval"
    if mode == "speed":
        sim = Sim(1)
        arr = sim.benign(sim.base(3600))
        t = time.time()
        run_series(arr)
        print("3600 Messwerte:", round(time.time() - t, 2), "s")
    elif mode == "eval":
        t = time.time()
        res = evaluate(int(sys.argv[2]) if len(sys.argv) > 2 else 40, int(sys.argv[3]) if len(sys.argv) > 3 else 12)
        print(json.dumps(res, indent=1, ensure_ascii=False))
        print("Erkennung %.0f %%, mittlere Vorlaufzeit %.0f s, Fehlalarme pro Tag %.2f" % (score(res)[0] * 100, score(res)[1], score(res)[2]), "(%.0f s Rechenzeit)" % (time.time() - t))
    elif mode == "tune":
        grid = {"tr_crit": [0.5, 0.8, 1.2], "horizon": [8, 10, 15], "depth": [0.95, 0.93, 0.90], "persist": [0.3, 0.5, 0.7]}
        best = None
        rows = []
        base_tune = dict(sp.GRID_TUNE)
        for combo in itertools.product(*grid.values()):
            sp.GRID_TUNE.update(dict(zip(grid.keys(), combo)))
            res = evaluate(12, 6, seed=3)
            det, lead, fa = score(res)
            rows.append((combo, det, lead, fa))
            print(combo, "Erkennung %.0f %%  Vorlauf %.0f s  Fehlalarme/Tag %.2f" % (det * 100, lead, fa), flush=True)
        ok_rows = [r_ for r_ in rows if r_[3] <= 0.25]
        pick = max(ok_rows or rows, key=lambda r_: (r_[1] + r_[2] / 300.0 - r_[3]))
        print("GEWÄHLT:", dict(zip(grid.keys(), pick[0])), "Erkennung %.0f %%, Vorlauf %.0f s, Fehlalarme/Tag %.2f" % (pick[1] * 100, pick[2], pick[3]))


def fa_reasons(hours=24, seed=1):
    out = []
    for i in range(hours):
        sim = Sim(seed * 7919 + i)
        arr = sim.benign(sim.base(3600, start_hour=(18 + i) % 24))
        trip, g, D = run_series(arr, None)
        if D:
            # was lief davor? die letzten Ereignisse
            ev = [(round(t - D[0][0]), k) for t, k in list(g.events)[-8:]]
            out.append((i, round(trip), D[0][1], ev))
    return out


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "fa":
    for row in fa_reasons(int(sys.argv[2]) if len(sys.argv) > 2 else 24):
        print(row)
