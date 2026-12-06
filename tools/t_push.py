import os, sys, tempfile, json
os.environ["SERVERPANEL_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, "/root/sp")
import serverpanel as sp
sp.init_config()
sp.save_config = lambda: None
NOTES = []
sp.notify = lambda ev, text, key=None, min_gap=0: NOTES.append((ev, text))
bad = False


def ok(c, m):
    global bad
    print(("OK   " if c else "FAIL ") + m)
    if not c:
        bad = True


class R:
    def __init__(s, b): s.body = b; s.user = "t"


def raises(f, *a):
    try:
        f(*a)
    except sp.ApiError as e:
        return e.msg


T = [5000.0]
sp.GRID = sp.GridGuard(shutdown_fn=lambda w: None, now_fn=lambda: T[0], uptime_fn=lambda: 3600, reread_fn=lambda n: [(230.0, 50.0, True)] * n, gateway_fn=lambda: True)
sp.GRID.presync = lambda: None
G = sp.GRID
sp.CFG["grid"] = {"mode": "warn", "sens": "normal", "source": "poll", "push_token": "geheim123"}
body = json.dumps({"voltage": 231.2, "frequency": 50.01}).encode()
a, w = sp.grid_push_accept("192.168.1.50", "geheim123", body)
ok(not a and "nicht eingeschaltet" in w, "Push aus: abgelehnt")
sp.CFG["grid"]["source"] = "push"
a, w = sp.grid_push_accept("192.168.1.50", "geheim123", body)
ok(a and G.last_v == 231.2 and G.last_hz == 50.01 and G.push_n == 1, "gültiger Push: Werte beim Wächter angekommen")
T[0] += 0.5
sp.grid_push_accept("192.168.1.50", "geheim123", body)
ok(abs(G.push_hz - 2.0) < 0.1, "Rate gemessen: " + str(G.push_hz))
ok(G.push_age() < 1, "Alter des letzten Pakets")
a, w = sp.grid_push_accept("192.168.1.50", "falsch", body)
ok(not a and "Schlüssel" in w, "falscher Schlüssel abgelehnt")
a, w = sp.grid_push_accept("192.168.1.50", "", body)
ok(not a, "kein Schlüssel abgelehnt")
a, w = sp.grid_push_accept("8.8.8.8", "geheim123", body)
ok(not a and "Heimnetz" in w, "Absender aus dem Internet abgelehnt")
a, w = sp.grid_push_accept("2001:4860:4860::8888", "geheim123", body)
ok(not a, "IPv6 aus dem Internet abgelehnt")
a, w = sp.grid_push_accept("::ffff:192.168.1.50", "geheim123", body)
ok(a, "IPv4 als IPv6 geschrieben (Heimnetz) geht")
for raw, name in ((b"", "leer"), (b"{", "kaputtes JSON"), (b"[]", "Liste"), (b'{"voltage":"abc"}', "Text statt Zahl"), (b'{"voltage":9999}', "Spannung unmöglich"), (b'{"voltage":230,"frequency":500}', "Frequenz unmöglich"), (b'{"voltage":-5}', "negativ"), (b'{"frequency":50}', "ohne Spannung")):
    a, w = sp.grid_push_accept("192.168.1.50", "geheim123", raw)
    ok(not a, f"Ungültiger Inhalt abgelehnt: {name}")
a, w = sp.grid_push_accept("192.168.1.50", "geheim123", json.dumps({"voltage": 230.5}).encode())
ok(a, "ohne Frequenz geht (Spannung genügt)")
# Absender muss die Steckdose sein
sp.eco_cfg = lambda: {"plug_url": "http://192.168.1.77", "plug_user": "", "plug_pass": ""}
a, w = sp.grid_push_accept("192.168.1.50", "geheim123", body)
ok(not a and "Steckdose" in w, "anderes Gerät im Heimnetz abgelehnt (nicht die eingetragene Steckdose)")
a, w = sp.grid_push_accept("192.168.1.77", "geheim123", body)
ok(a, "die Steckdose selbst darf")
sp.eco_cfg = lambda: {"plug_url": "http://shelly-plug.local", "plug_user": "", "plug_pass": ""}
a, w = sp.grid_push_accept("192.168.1.50", "geheim123", body)
ok(a, "Steckdose per Name eingetragen: Schlüssel + Heimnetz genügen")
# Fehlversuche begrenzen
sp.PUSH_FAILS.clear()
res = [sp.grid_push_accept("192.168.1.99", "x", body)[1] for _ in range(14)]
ok(res[-1] == "Zu viele Fehlversuche." and res[0] == "Falscher Schlüssel.", "nach 10 Fehlversuchen gesperrt (60 s)")
a, w = sp.grid_push_accept("192.168.1.99", "geheim123", body)
ok(not a, "auch der richtige Schlüssel wird von dieser Adresse kurz gesperrt")
# Wächter reagiert auf Push-Daten wie auf abgefragte
sp.CFG["grid"] = {"mode": "shutdown", "sens": "normal", "source": "push", "push_token": "geheim123", "fast": True}
sp.PUSH_FAILS.clear()
sp.eco_cfg = lambda: {"plug_url": "", "plug_user": "", "plug_pass": ""}
G2 = sp.GRID = sp.GridGuard(shutdown_fn=lambda w: DOWN.append(w), now_fn=lambda: T[0], uptime_fn=lambda: 3600, reread_fn=lambda n: [(150.0, 50.0, True)] * n, gateway_fn=lambda: True)
G2.presync = lambda: None
DOWN = []
for i in range(60):
    T[0] += 0.5
    sp.grid_push_accept("192.168.1.50", "geheim123", json.dumps({"voltage": 230.0, "frequency": 50.0}).encode())
ok(G2.summary()["state"] == "ok" and G2.summary()["push"]["n"] == 60, "60 Pushs, ruhig: Zustand ok")
sp.grid_push_accept("192.168.1.50", "geheim123", json.dumps({"voltage": 150.0, "frequency": 50.0}).encode())
ok(G2.countdown is None, "ein einzelnes schweres Paket reicht noch nicht (wartet auf das nächste, ca. 0,3 s)")
T[0] += 0.3
sp.grid_push_accept("192.168.1.50", "geheim123", json.dumps({"voltage": 150.0, "frequency": 50.0}).encode())
ok(G2.countdown is not None and "Sofort" in G2.countdown["reason"] and G2.countdown["at"] - T[0] <= 0.25, "zweites schweres Paket 0,3 s später: Sofort-Auslösung ohne Abfrage")
ok(not DOWN, "…und noch nicht heruntergefahren, bis der Mini-Countdown (0,2 s) abgelaufen ist")
T[0] += 0.3
sp.grid_push_accept("192.168.1.50", "geheim123", json.dumps({"voltage": 150.0, "frequency": 50.0}).encode())
ok(len(DOWN) == 1, "Herunterfahren ausgelöst, genau einmal")
# Push-Pakete ohne Kontroll-Abfrage: die Abfrage wird gar nicht benutzt
calls = []
G3 = sp.GRID = sp.GridGuard(shutdown_fn=lambda w: DOWN.append(w), now_fn=lambda: T[0], uptime_fn=lambda: 3600, reread_fn=lambda n: calls.append(1) or [(230.0, 50.0, True)] * n, gateway_fn=lambda: True)
G3.presync = lambda: None
DOWN.clear()
for i in range(40):
    T[0] += 0.3
    sp.grid_push_accept("192.168.1.50", "geheim123", json.dumps({"voltage": 230.0, "frequency": 50.0}).encode())
T[0] += 0.3; sp.grid_push_accept("192.168.1.50", "geheim123", json.dumps({"voltage": 140.0}).encode())
T[0] += 0.3; sp.grid_push_accept("192.168.1.50", "geheim123", json.dumps({"voltage": 140.0}).encode())
ok(G3.countdown is not None and not calls, "Push: Entscheidung nach zwei Paketen, ohne eine einzige Abfrage der Steckdose (%d)" % len(calls))
# Änderungsrate: Steckdose misst nur 1x pro Sekunde, Skript sendet alle 0,3 s
G4 = sp.GRID = sp.GridGuard(shutdown_fn=lambda w: None, now_fn=lambda: T[0], uptime_fn=lambda: 3600, reread_fn=lambda n: [(230.0, 50.0, True)] * n, gateway_fn=lambda: True)
G4.presync = lambda: None
val = 230.0
for i in range(120):
    T[0] += 0.3
    if i % 3 == 0:
        val += 0.1
    sp.grid_push_accept("192.168.1.50", "geheim123", json.dumps({"voltage": round(val, 1), "frequency": 50.0}).encode())
ok(abs(G4.push_chg_hz - 1.1) < 0.3 and abs(G4.push_hz - 3.3) < 0.5, "echte Messrate erkannt: %.1f neue Werte/s bei %.1f Paketen/s" % (G4.push_chg_hz, G4.push_hz))
# Datenquelle in den Einstellungen und Schlüssel bleibt
sp.GRID = G
sp.CFG["grid"] = {"mode": "warn", "sens": "normal", "push_token": "geheim123"}
sp.api_grid_set(R({"mode": "warn", "sens": "normal", "source": "push"}))
ok(sp.grid_cfg()["source"] == "push" and sp.grid_cfg()["push_token"] == "geheim123", "Schlüssel bleibt beim Speichern erhalten")
sp.api_grid_set(R({"mode": "warn", "sens": "normal", "source": "poll"}))
ok(sp.grid_cfg()["source"] == "poll", "zurück auf Abfragen")
sp.CFG["grid"] = {"mode": "warn", "sens": "normal"}
sp.api_grid_set(R({"mode": "warn", "sens": "normal", "source": "push"}))
ok(len(sp.grid_cfg()["push_token"]) >= 30, "beim ersten Mal wird ein Schlüssel erzeugt")
t1 = sp.grid_cfg()["push_token"]
info = sp.api_grid_push_info(R({}))
ok(info["token"] == t1 and "port" in info, "Info liefert den Schlüssel")
k = sp.api_grid_push_key(R({}))
ok(k["token"] != t1 and sp.grid_cfg()["push_token"] == k["token"], "neuer Schlüssel erzeugt")
a, w = sp.grid_push_accept("192.168.1.50", t1, body)
ok(not a, "alter Schlüssel funktioniert nicht mehr")

# ---- Skript sendet nur bei Änderung (plus Lebenszeichen alle 2 s)
def push(v, hz=50.0):
    return sp.grid_push_accept("192.168.1.50", "geheim123", json.dumps({"voltage": v, "frequency": hz}).encode())

def mkguard(reread=None):
    sp.CFG["grid"] = {"mode": "shutdown", "sens": "normal", "source": "push", "push_token": "geheim123", "fast": True}
    sp.PUSH_FAILS.clear()
    d = []
    g = sp.GRID = sp.GridGuard(shutdown_fn=lambda w: d.append(w), now_fn=lambda: T[0], uptime_fn=lambda: 3600, reread_fn=reread or (lambda n: [(230.0, 50.0, True)] * n), gateway_fn=lambda: True)
    g.presync = lambda: None
    return g, d

def tick(g, secs, step=0.25):
    for _ in range(int(secs / step)):
        T[0] += step
        g.hold()

g, d = mkguard()
for i in range(8):
    push(230.0 + (i % 2) * 0.1); T[0] += 0.3
n0 = len(g.samples)
push(230.0); T[0] += 0.3
tick(g, 6)
ok(len(g.samples) > n0 + 15, "zwischen den Paketen wird der letzte Wert wiederholt (%d neue Messpunkte in 6 s ohne ein Paket)" % (len(g.samples) - n0))
ok(g.summary()["state"] == "ok" and g.countdown is None, "ruhig, nur Lebenszeichen: alles ok")
T[0] += 4.0
g.hold()
n1 = len(g.samples)
T[0] += 1.0; g.hold()
ok(len(g.samples) == n1, "Skript seit über 5 Sekunden still: nichts mehr wiederholen (das ServerPanel fragt dann selbst ab)")
ok(g.push_age() >= sp.PUSH_ALIVE, "Skript gilt als nicht mehr aktiv")

# Wert bleibt tief, es kommt nur EIN Paket: die Grenze (2 s unter 200 V) wird trotzdem erkannt
g, d = mkguard(reread=lambda n: [(196.0, 50.0, True)] * n)
for i in range(40):
    push(230.0 + (i % 2) * 0.1); T[0] += 0.3
push(196.0)
tick(g, 3.0)
ok(g.countdown is not None or d, "ein einziges Paket mit 196 V, danach Stille: nach 2 s unter der Grenze ausgelöst (%s)" % (g.countdown and g.countdown["reason"][:30]))

# schwerer Einbruch, nur ein Paket: nach 0,2 s Nachmessen (Abfrage)
calls = []
g, d = mkguard(reread=lambda n: calls.append(1) or [(150.0, 50.0, True)] * n)
for i in range(40):
    push(230.0 + (i % 2) * 0.1); T[0] += 0.3
push(150.0)
ok(g.countdown is None and not calls, "ein einzelnes schweres Paket: noch nicht, erst nachmessen")
T[0] += 0.3
g._tick_fast()
ok(g.countdown is not None and "Sofort" in g.countdown["reason"] and len(calls) == 1, "nach 0,3 s: eine Abfrage bestätigt, Sofort-Auslösung (%d Abfrage)" % len(calls))
# Abfrage widerspricht -> nichts
g, d = mkguard(reread=lambda n: [(229.0, 50.0, True)] * n)
for i in range(40):
    push(230.0 + (i % 2) * 0.1); T[0] += 0.3
push(150.0); T[0] += 0.3; g._tick_fast()
ok(g.countdown is None, "Abfrage sagt 229 V: Fehlmeldung, nichts passiert")
# der Wächter selbst verlangt keine Pakete in dichtem Takt
g, d = mkguard()
for i in range(10):
    push(230.0); T[0] += 2.0
tick(g, 2.0)
ok(g.summary()["state"] == "ok", "Lebenszeichen alle 2 s: Zustand ok")

print("\nFERTIG:", "FEHLER" if bad else "alles ok")
sys.exit(1 if bad else 0)
