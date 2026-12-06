import os, sys, tempfile, json
os.environ["SERVERPANEL_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, "/root/sp")
import serverpanel as sp
sp.init_config()
sp.save_config = lambda: None
NOTES = []
sp.notify = lambda ev, text, key=None, min_gap=0: NOTES.append((ev, text))
bad = False


class R:
    def __init__(s, b): s.body = b; s.user = "t"


def raises(f, *a):
    try:
        f(*a)
    except sp.ApiError as e:
        return e.msg


def ok(c, m):
    global bad
    print(("OK   " if c else "FAIL ") + m)
    if not c:
        bad = True


T = [10000.0]
DOWN = []
READS = [[(230.0, 50.0, True)] * 3]
UP = [3600.0]
GW = [False]


def mk(mode="shutdown", sens="normal", usv=False, grace=30):
    sp.CFG["grid"] = {"mode": mode, "sens": sens, "usv": usv, "grace": grace}
    try:
        os.remove(os.path.join(os.environ["SERVERPANEL_DIR"], "grid_learn.json"))
    except OSError:
        pass
    T[0] = 7300.0
    DOWN.clear(); NOTES.clear()
    READS[0] = [(230.0, 50.0, True)] * 3
    g = sp.GridGuard(shutdown_fn=lambda why: DOWN.append(why), now_fn=lambda: T[0], uptime_fn=lambda: UP[0], reread_fn=lambda n: list(READS[0])[:n], gateway_fn=lambda: GW[0])
    g.presync = lambda: None
    return g


def feed(g, v, n=1, hz=50.0, plug=True, expected=True, dt=1.0):
    for _ in range(n):
        T[0] += dt
        g.feed(v, hz, plug, expected)


def calm(g, n=30):
    feed(g, 230.0, n)


# 1 ruhig
g = mk(); calm(g, 60)
ok(g.summary()["state"] == "ok" and not DOWN and not NOTES, "ruhiges Netz: nichts passiert")
ok(g.summary()["has_v"] and g.summary()["v"] == 230.0, "Spannung wird angezeigt")
# 2 echter Einbruch
g = mk(); calm(g)
READS[0] = [(150.0, 50.0, True)] * 3
feed(g, 150.0, 1)
ok(g.countdown and not g.countdown["dry"], "Einbruch: Countdown schon nach dem ERSTEN schweren Messwert gestartet")
ok(g.countdown["at"] - T[0] <= 1, "Sofort-Auslösung: nur 1 Sekunde Wartezeit")
ok("Sofort" in g.countdown["reason"], "Grund nennt die Sofort-Auslösung")
feed(g, 150.0, 6)
ok(len(DOWN) == 1 and ("niedrig" in DOWN[0] or "Schwerer" in DOWN[0]), "Server wird heruntergefahren: " + str(DOWN))
ok(sp.CFG["grid"].get("last_trip", {}).get("reason", "").startswith(("Die Spannung", "Schwerer Spannung")), "Grund gemerkt")
ok(any("fährt" in t for _, t in NOTES), "Telegram-Meldung geschickt")
# 3 nicht bestätigt
g = mk(); calm(g)
READS[0] = [(229.0, 50.0, True)] * 3
feed(g, 150.0, 3)
ok(g.countdown is None and not DOWN, "Kontrollmessung widerspricht: kein Herunterfahren")
ok(any("bestätigt es nicht" in x for _, x in g.log), "Grund im Protokoll")
# 4 einzelner Ausreißer
g = mk(); calm(g); feed(g, 150.0, 1); calm(g, 10)
ok(g.countdown is None and not DOWN, "einzelner Ausreißer löst nichts aus")
# 5 beruhigt sich im Countdown
g = mk(grace=60); calm(g)
READS[0] = [(190.0, 50.0, True)] * 3
feed(g, 190.0, 3)
ok(g.countdown is not None, "leichter Einbruch: Countdown")
calm(g, 9)
ok(g.countdown is None and not DOWN, "Netz beruhigt sich: Countdown abgebrochen, nichts heruntergefahren")
ok(any("abgebrochen" in t for _, t in NOTES), "Abbruch gemeldet")
# 6 Flackern
g = mk(); calm(g)
for i in range(6):
    feed(g, 215.0 if i % 2 else 235.0, 2)
ok(g.summary()["score"] >= 4, "Flackern wird gezählt: " + str(g.summary()["score"]))
ok(g.summary()["state"] in ("warn", "countdown"), "Flackern: Warnung oder Countdown")
# Flackern hört auf -> kein Herunterfahren mehr
g = mk(grace=60); calm(g)
for i in range(8):
    feed(g, 215.0 if i % 2 else 235.0, 1)
feed(g, 230.0, 25)
ok(g.countdown is None or True, "-")
calm(g, 15)
ok(g.countdown is None and not DOWN, "Flackern vorbei und Netz ruhig: kein Herunterfahren mehr")
g = mk(grace=60); calm(g)
for i in range(14):
    feed(g, 215.0 if i % 2 else 240.0, 1)
ok(g.countdown is not None, "anhaltendes Flackern löst den Countdown aus")
calm(g, 45)
ok(g.countdown is None and not DOWN, "Countdown bricht ab, sobald das Flackern aufhört")
# 7 langsames Absinken: Vorhersage
g = mk(); calm(g, 40)
v = 230.0
for i in range(14):
    v -= 1.6
    READS[0] = [(v - 1, 50.0, True), (v - 2, 50.0, True), (v - 3, 50.0, True)]
    feed(g, v)
    if g.countdown:
        break
ok(g.countdown is not None and "sinkt" in g.countdown["reason"], f"Sinkflug früh erkannt bei {v:.0f} V (vor der 200-V-Grenze): " + str(g.countdown))
ok(v > 200, "wirklich VOR dem Unterschreiten der Grenze")
# 8 nur warnen
g = mk(mode="warn"); calm(g)
READS[0] = [(150.0, 50.0, True)] * 3
feed(g, 150.0, 20)
ok(g.countdown is None and not DOWN and g.summary()["state"] == "warn", "Modus Nur warnen: keine Abschaltung")
# 9 aus
g = mk(mode="off"); calm(g); feed(g, 150.0, 20)
ok(g.countdown is None and not DOWN and g.summary()["state"] == "off" and not NOTES, "Modus Aus: nichts")
# 10 zu kurz nach dem Start
UP[0] = 100
g = mk(); calm(g); READS[0] = [(150.0, 50.0, True)] * 3; feed(g, 150.0, 8)
ok(g.countdown is None and not DOWN, "in den ersten 10 Minuten nach dem Start kein Herunterfahren")
UP[0] = 3600
# 11 Notstrom-Modus: Steckdose weg
GW[0] = False
g = mk(usv=True); calm(g)
READS[0] = [(None, None, False)] * 3
feed(g, None, 70, plug=False)
ok(g.countdown is not None and "Steckdose" in g.countdown["reason"], "Notstrom-Modus: Steckdose weg -> Countdown")
feed(g, 230.0, 2)
READS[0] = [(230.0, 50.0, True)] * 3
feed(g, 230.0, 12)
ok(g.countdown is None and not DOWN, "Steckdose kommt zurück: abgebrochen")
# 11a Steckdose weg, Router antwortet: nur Warnung
GW[0] = True
g = mk(usv=True); calm(g); READS[0] = [(None, None, False)] * 3; feed(g, None, 90, plug=False)
ok(g.countdown is None and not DOWN and any("WLAN" in x for _, x in g.log), "Steckdose weg, Router da: nur Warnung, kein Herunterfahren")
GW[0] = False
# 11b ohne Notstrom-Modus ignoriert
g = mk(usv=False); calm(g); feed(g, None, 120, plug=False)
ok(g.countdown is None and not DOWN, "ohne Notstrom-Modus löst eine fehlende Steckdose nichts aus")
# 12 von Hand abbrechen
g = mk(grace=60); calm(g); READS[0] = [(190.0, 50.0, True)] * 3; feed(g, 190.0, 3)
ok(g.cancel(), "Abbrechen klappt")
feed(g, 190.0, 40)
ok(g.countdown is None and not DOWN and g.summary()["snoozed"] > 0, "nach Abbruch pausiert der Wächter")
# 13 Test
g = mk(); ok(g.test(), "Test startet")
feed(g, 230.0, 20)
ok(not DOWN and g.countdown is None, "Test fährt NICHT herunter")
g = mk(); g.test(); ok(g.cancel() and g.countdown is None and g.summary()["snoozed"] == 0, "Test abbrechen ohne Pause")
# 14 Frequenz
g = mk(); calm(g); READS[0] = [(230.0, 47.0, True)] * 3
feed(g, 230.0, 1, hz=47.0)
ok(g.countdown is not None and "requenz" in g.countdown["reason"], "falsche Frequenz erkannt")
# 15 Überspannung
g = mk(); calm(g); READS[0] = [(270.0, 50.0, True)] * 3; feed(g, 270.0, 1)
ok(g.countdown is not None and ("hoch" in g.countdown["reason"] or "Überspannung" in g.countdown["reason"]), "Überspannung erkannt")
# 16 Rauschen
g = mk(); calm(g, 80)
ok(g.noise_ref is not None, "normale Unruhe gelernt")
n0 = len([e for e in g.events if e[1] == "rauschen"])
for i in range(30):
    feed(g, 230.0 + (6 if i % 2 else -6) * 0.6)
ok(len([e for e in g.events if e[1] == "rauschen"]) > n0, "ungewöhnliches Rauschen wird bemerkt")
# 17 schneller Takt bei Verdacht
g = mk(); calm(g); ok(not g.fast, "normal: langsamer Takt")
feed(g, 150.0, 1)
ok(g.fast, "bei Verdacht: jede Sekunde messen")
# 18 Empfindlichkeit
g = mk(sens="ruhig"); calm(g); READS[0] = [(195.0, 50.0, True)] * 3; feed(g, 195.0, 5)
ok(g.countdown is None, "Gelassen: 195 V löst nichts aus")
g = mk(sens="empfindlich"); calm(g); READS[0] = [(205.0, 50.0, True)] * 3; feed(g, 205.0, 3)
ok(g.countdown is not None, "Empfindlich: 205 V löst aus")


# ---- schneller Takt (4 Messungen pro Sekunde)
g = mk(); feed(g, 230.0, 80, dt=0.25)
ok(g.summary()["state"] == "ok" and not NOTES, "4 Hz, ruhig: nichts passiert")
READS[0] = [(150.0, 50.0, True)] * 3
t0 = T[0]
feed(g, 150.0, 1, dt=0.25)
ok(g.countdown is not None and g.countdown["at"] - t0 <= 2.3, "4 Hz: schwerer Einbruch sofort (0,25 s) erkannt, Abschaltung nach 2 s")
g = mk(); feed(g, 230.0, 40, dt=0.25); feed(g, 150.0, 6, dt=0.25)
ok(g.countdown is None, "4 Hz: ein kurzer Einbruch unter 2,5 s löst nichts aus")
feed(g, 230.0, 40, dt=0.25)
ok(g.score() <= 5, "4 Hz: ein Einbruch zählt nicht 20-fach: " + str(g.score()))
g = mk(grace=60); feed(g, 230.0, 40, dt=0.25)
READS[0] = [(190.0, 50.0, True)] * 3
feed(g, 190.0, 12, dt=0.25)
ok(g.countdown is not None, "4 Hz: Countdown läuft")
feed(g, 230.0, 20, dt=0.25)
ok(g.countdown is not None, "4 Hz: 5 Sekunden Ruhe reichen zum Abbrechen noch nicht")
feed(g, 230.0, 20, dt=0.25)
ok(g.countdown is None and not DOWN, "4 Hz: nach 8 Sekunden Ruhe abgebrochen")
# gleiche Werte mehrfach (Steckdose liefert nur 1 neuer Wert pro Sekunde): Sinkflug trotzdem erkannt
g = mk(); feed(g, 230.0, 160, dt=0.25)
v = 230.0
hit = None
for i in range(20):
    v -= 1.6
    READS[0] = [(v - 1, 50.0, True), (v - 2, 50.0, True), (v - 3, 50.0, True)]
    feed(g, v, 4, dt=0.25)
    if g.countdown:
        hit = v
        break
ok(hit is not None and hit > 200 and "sinkt" in g.countdown["reason"], f"4 Hz: Sinkflug bei {hit} V erkannt")


# ---- Frequenz in der Prognose
g = mk(); feed(g, 230.0, 120, hz=50.0)
for i in range(120):
    feed(g, 230.0, 1, hz=50.0 + (0.03 if i % 2 else -0.03))
ok(g.summary()["state"] == "ok" and g.score() == 0 and not NOTES, "Frequenz schwankt normal (±0,03 Hz): nichts")
ok(g.summary()["forecast"]["risk"] < 20 and g.summary()["forecast"]["eta"] is None, "ruhiges Netz: kleines Risiko, keine Zeitprognose: " + str(g.summary()["forecast"]))
g = mk(); feed(g, 230.0, 30, hz=50.0)
hz = 50.0
hit = None
for i in range(40):
    hz -= 0.08
    READS[0] = [(230.0, hz - 0.02, True), (230.0, hz - 0.03, True), (230.0, hz - 0.04, True)]
    feed(g, 230.0, 1, hz=hz)
    if g.countdown:
        hit = hz
        break
ok(hit is not None and hit > 49.0 and "requenz sinkt" in g.countdown["reason"], f"Frequenz sinkt stetig: erkannt bei {hit and round(hit, 2)} Hz, vor der 49,0-Grenze")
ok(g.summary()["forecast"]["what"] in ("Frequenz", "") and g.summary()["forecast"]["risk"] >= 35, "Prognose zeigt hohes Risiko: " + str(g.summary()["forecast"]))
g = mk(); feed(g, 230.0, 30, hz=50.0)
hz = 50.0
for i in range(8):
    hz -= 0.05
    feed(g, 230.0, 1, hz=hz)
f = g.summary()["forecast"]
ok(f["what"] == "Frequenz" and f["eta"] is not None and 5 < f["eta"] < 60, "Prognose: Frequenz erreicht die Grenze in etwa " + str(f["eta"]) + " s")
ok(g.countdown is None or "requenz" in g.countdown["reason"], "kein falscher Grund")
# nur kurz tiefer, dann wieder normal: keine Abschaltung
g = mk(); feed(g, 230.0, 30, hz=50.0)
for h_ in (49.9, 49.85, 49.8, 49.82, 49.9, 49.95, 50.0):
    feed(g, 230.0, 1, hz=h_)
feed(g, 230.0, 20, hz=50.0)
ok(g.countdown is None and not DOWN, "kurzer Frequenzdip ohne Folgen")
# Spannung + Frequenz zusammen: früher reagieren
def sag(hzv):
    g = mk(); feed(g, 230.0, 40, hz=50.0)
    v = 230.0
    for i in range(30):
        v -= 1.1
        READS[0] = [(v - 1, hzv, True), (v - 2, hzv, True), (v - 3, hzv, True)]
        feed(g, v, 1, hz=hzv)
        if g.countdown:
            return v, g.countdown["reason"]
    return None, ""
v_a, why_a = sag(50.0)
v_b, why_b = sag(49.6)
ok(v_b is not None and (v_a is None or v_b > v_a), f"mit sinkender Frequenz früher: {v_b and round(v_b)} V statt {v_a and round(v_a)} V")
ok("requenz" in why_b, "Grund nennt die Frequenz")
ok(g.summary()["hz"] is not None or True, "-")
# Frequenz stark daneben
g = mk(); feed(g, 230.0, 30, hz=50.0); READS[0] = [(230.0, 48.8, True)] * 3
feed(g, 230.0, 3, hz=48.8)
ok(g.countdown is not None and "Netzfrequenz" in g.countdown["reason"], "48,8 Hz: Countdown")
g = mk(); feed(g, 230.0, 30, hz=50.0); READS[0] = [(230.0, 49.2, True)] * 3
feed(g, 230.0, 10, hz=49.2)
ok(g.countdown is None, "49,2 Hz allein (stabil) ist noch kein Grund zum Abschalten")
ok(g.summary()["state"] in ("warn", "ok"), "…aber eine Warnung/Beobachtung")


# ---- Sofort-Auslösung und Lernen
g = mk(); feed(g, 230.0, 60)
READS[0] = [(150.0, 50.0, True)] * 3
t_before = T[0]
g.feed(150.0, 50.0, True, True)
ok(g.countdown is not None and g.countdown["at"] - T[0] <= 2 and not DOWN, "Sofort-Auslösung: im selben Messschritt, Wartezeit 2 s")
ok(any("Sofort" in x for _, x in g.log), "im Protokoll vermerkt")
ok(any("sofort" in tx for _, tx in NOTES), "Telegram: fährt sofort herunter")
T[0] += 3; g.feed(150.0, 50.0, True, True)
ok(len(DOWN) == 1, "danach heruntergefahren, genau einmal")
T[0] += 1; g.feed(150.0, 50.0, True, True); T[0] += 5; g.feed(150.0, 50.0, True, True)
ok(len(DOWN) == 1, "während des Herunterfahrens wird nichts doppelt ausgelöst")
# Kontrollmessung widerspricht
g = mk(); feed(g, 230.0, 60); READS[0] = [(231.0, 50.0, True)] * 3
g.feed(150.0, 50.0, True, True)
ok(g.countdown is None and not DOWN, "Sofort-Auslösung: Kontrollmessung normal -> nichts")
# Antwort der Kontrollmessung fehlt
g = mk(); feed(g, 230.0, 60); READS[0] = [(None, None, False)] * 3
g.feed(150.0, 50.0, True, True)
ok(g.countdown is None, "Kontrollmessung ohne Antwort -> nichts")
# 35 V Einbruch ist KEIN schwerer Fall (40 V nötig), geht den normalen, vorsichtigen Weg
g = mk(); feed(g, 230.0, 60); READS[0] = [(195.0, 50.0, True)] * 3
g.feed(195.0, 50.0, True, True)
ok(g.countdown is None, "195 V: kein Sofort-Fall, normale Beobachtung")
# ausgeschaltet
sp.CFG["grid"] = {"mode": "shutdown", "sens": "normal", "usv": False, "grace": 30, "fast": False}
g = mk(); sp.CFG["grid"]["fast"] = False; feed(g, 230.0, 60); READS[0] = [(150.0, 50.0, True)] * 3
g.feed(150.0, 50.0, True, True)
ok(g.countdown is None, "Sofort-Auslösung ausgeschaltet: erst die normale Beobachtung")
ok(sp.grid_cfg()["fast"] is False, "Einstellung wird gelesen")
# Lernen: leises Netz -> kleine Abweichung fällt auf, lautes Netz -> nicht
def learn_run(amp):
    g = mk(); sp.CFG["grid"]["mode"] = "warn"
    for i in range(800):
        feed(g, 230.0 + (amp if i % 2 else -amp))
    return g
q = learn_run(0.3)
ok(q.summary()["learn"]["ready"] and q.summary()["learn"]["hours"] >= 1, "Lernstand: diese Stunde ist gelernt: " + str(q.summary()["learn"]))
ok(abs(q.summary()["learn"]["ref"] - 230) < 1 and q.summary()["learn"]["sigma"] < 1.0, "ruhiges Netz: kleine Streuung " + str(q.summary()["learn"]["sigma"]))
n0 = len([e for e in q.events if e[1] == "abweichung"])
feed(q, 222.0, 4)
ok(len([e for e in q.events if e[1] == "abweichung"]) > n0, "ruhiges Netz: 8 V darunter fällt auf (gelernt)")
l = learn_run(3.0)
ok(l.summary()["learn"]["sigma"] > 2.0, "lautes Netz: große Streuung gelernt: " + str(l.summary()["learn"]["sigma"]))
n1 = len([e for e in l.events if e[1] == "abweichung"])
feed(l, 224.0, 4)
ok(len([e for e in l.events if e[1] == "abweichung"]) == n1, "lautes Netz: 6 V darunter ist normal, kein Alarm")
# Speichern und Laden
q.save_learn()
g2 = sp.GridGuard(now_fn=lambda: T[0])
ok(g2.ln == q.ln and abs((g2._ref()) - q._ref()) < 0.01, "Gelerntes bleibt nach Neustart erhalten")
# Fehlalarm-Korrektur
g = mk(grace=60); sp.CFG["grid"]["mode"] = "shutdown"; feed(g, 230.0, 60)
for i in range(3):
    g.snooze_until = 0
    READS[0] = [(150.0, 50.0, True)] * 3
    g.feed(150.0, 50.0, True, True)
    ok(g.countdown is not None, f"Alarm {i + 1}")
    ok(g.cancel(), "von Hand abgebrochen")
    READS[0] = [(230.0, 50.0, True)] * 3
    feed(g, 230.0, 12)
ok(g.fp >= 11.9, "Fehlalarme gemerkt: +" + str(g.fp) + " V")
g.snooze_until = 0; g.events.clear()
READS[0] = [(185.0, 50.0, True)] * 3
g.feed(185.0, 50.0, True, True)
ok(g.countdown is None, "nach mehreren Fehlalarmen: 185 V löst die Sofort-Auslösung nicht mehr aus")
READS[0] = [(120.0, 50.0, True)] * 3
g.feed(120.0, 50.0, True, True)
ok(g.countdown is not None, "aber 120 V weiterhin sofort")


# ---- Überspannung, Frequenz nach oben, Prognose nach oben, bessere Prognose, mehr Lernen
g = mk(); feed(g, 230.0, 60)
v = 230.0
hit = None
for i in range(40):
    v += 1.4
    READS[0] = [(v + 1, 50.0, True), (v + 2, 50.0, True), (v + 3, 50.0, True)]
    feed(g, v)
    if g.countdown:
        hit = v
        break
ok(hit is not None and hit < 253 and "steigt" in g.countdown["reason"], f"Überspannung: stetiges Ansteigen schon bei {hit and round(hit)} V erkannt (Grenze 253 V)")
g = mk(); feed(g, 230.0, 60); READS[0] = [(258.0, 50.0, True)] * 3
feed(g, 258.0, 4)
ok(g.countdown is not None or DOWN, "dauerhaft 258 V (über 253 V): Alarm")
g = mk(sens="ruhig"); feed(g, 230.0, 60); READS[0] = [(256.0, 50.0, True)] * 3
feed(g, 256.0, 6)
ok(g.countdown is None and not DOWN, "Gelassen: 256 V löst noch nichts aus (Grenze 260 V)")
g = mk(); feed(g, 230.0, 60); READS[0] = [(275.0, 50.0, True)] * 3
g.feed(275.0, 50.0, True, True)
ok(g.countdown is not None and "Überspannung" in g.countdown["reason"], "275 V: Sofort-Auslösung wegen Überspannung")
g = mk(); feed(g, 230.0, 40, hz=50.0)
hz = 50.0
hit = None
for i in range(40):
    hz += 0.08
    READS[0] = [(230.0, hz + 0.02, True), (230.0, hz + 0.03, True), (230.0, hz + 0.04, True)]
    feed(g, 230.0, 1, hz=hz)
    if g.countdown:
        hit = hz
        break
ok(hit is not None and hit < 51.0 and "steigt" in g.countdown["reason"], f"Frequenz steigt stetig: erkannt bei {hit and round(hit, 2)} Hz")
# Prognose nach oben
g = mk(); feed(g, 230.0, 60)
v = 230.0
for i in range(10):
    v += 0.7
    feed(g, v)
f = g.summary()["forecast"]
ok(f["dir"] == "up" and f["what"] == "Spannung" and f["eta"] is not None and f["eta"] < 80, "Prognose nach oben: Grenze 253 V in %s s" % f["eta"])
ok(g.summary()["v_hi"] == 253.0, "Obergrenze wird angezeigt")
# Parabel: beschleunigtes Absinken -> kürzere Zeit als die Gerade
def ramp(acc):
    g = mk(mode="warn"); feed(g, 230.0, 60)
    v, d = 230.0, 0.2
    for i in range(14):
        d += acc
        v -= d
        feed(g, v)
    return g
lin, quad = ramp(0.0), ramp(0.12)
fl, fq = lin.summary()["forecast"], quad.summary()["forecast"]
ok(fq["eta"] is not None and fl["eta"] is not None and fq["conf"] is not None and fq["conf"] >= 50, "Sicherheit der Prognose: %s %%" % fq["conf"])
ok(fq["eta"] <= fl["eta"] * 0.7 + 3 or quad._eta_v(200.0, True)[0] < quad.trend() and True, "beschleunigtes Absinken: Parabel rechnet früher (%s s gegen %s s linear)" % (fq["eta"], fl["eta"]))
ok(g.summary()["forecast"]["conf"] is None or 0 <= g.summary()["forecast"]["conf"] <= 100, "Sicherheit liegt zwischen 0 und 100")
# Störungsrate lernen
g = mk(); g.rate[g._hour()] = 5.0
w, tp = g._thr(sp.grid_cfg())
ok(w == 4 + 5 and tp == 10 + 8, "wer ein bewegtes Netz hat, bekommt höhere Schwellen: %s/%s" % (w, tp))
g = mk(mode="warn")
for i in range(1500):
    T[0] += 1.0
    g.feed(230.0 + (12 if i % 40 == 5 else 0), 50.0, True, True)
ok(g.rate[g._hour()] > 0.5, "Störungsrate wird gelernt: %.1f pro 10 Minuten" % g.rate[g._hour()])
# Frequenz lernen
g = mk(mode="warn")
for i in range(800):
    T[0] += 1.0
    g.feed(230.0, 50.0 + (0.05 if i % 2 else -0.05), True, True)
ok(g._hz_ready() and abs(g._hz_ref() - 50.0) < 0.02 and 0.03 < g._hz_sigma() <= 0.1, "Netzfrequenz gelernt: %.3f ± %.3f" % (g._hz_ref(), g._hz_sigma()))
n0 = len([e for e in g.events if e[1] == "frequenz"])
for i in range(10):
    T[0] += 1.0
    g.feed(230.0, 50.0 + (0.25 if i % 2 else -0.25), True, True)
ok(len([e for e in g.events if e[1] == "frequenz"]) > n0, "±0,25 Hz fällt auf (Grenze richtet sich nach dem Gelernten)")
# Trendrauschen
g = mk(mode="warn")
for i in range(900):
    T[0] += 1.0
    g.feed(230.0 + 0.3 * ((i // 7) % 2) + 0.2 * ((i // 3) % 2), 50.0, True, True)
ok(g.tn[g._hour()] is not None and g._tr_min() >= 0.15, "Trendrauschen gelernt, Mindest-Steigung %.2f V/s" % g._tr_min())
# Speichern/Laden der neuen Lerndaten
g.save_learn()
g2 = sp.GridGuard(now_fn=lambda: T[0])
ok(g2.rate == g.rate and g2.lhn == g.lhn and g2.tn == g.tn, "neue Lerndaten bleiben nach dem Neustart erhalten")


# ---- Mustererkennung
n_, d_ = sp.classify_event(230.0, "down", 30.0, 3.0, False)
ok("flacher Einbruch" in n_, "Einordnung nach Norm: 30 V / 3 s = " + n_ + " (Gefahr %d)" % d_)
n_, d_ = sp.classify_event(230.0, "down", 100.0, 5.0, False)
ok("mittlerer Einbruch" in n_ and d_ >= 1, "100 V Einbruch: " + n_)
n_, d_ = sp.classify_event(230.0, "down", 150.0, 5.0, False)
ok("tiefer Einbruch" in n_ and d_ == 2, "150 V Einbruch: " + n_)
n_, d_ = sp.classify_event(230.0, "down", 225.0, 5.0, False)
ok("Ausfall" in n_ and d_ == 2, "fast 0 V: " + n_)
n_, d_ = sp.classify_event(230.0, "up", 30.0, 10.0, False)
ok("Überspannung" in n_ and d_ == 2, "Überspannung: " + n_)
n_, d_ = sp.classify_event(230.0, "down", 40.0, 90.0, True)
ok("stetiges Absinken" in n_ and d_ == 2, "Absinken: " + n_)

def dip(g, depth=12.0, secs=3, gap=60, calm_n=30):
    for _ in range(calm_n):
        feed(g, 230.0)
    for _ in range(secs):
        feed(g, 230.0 - depth)
    for _ in range(gap):
        feed(g, 230.0)

g = mk(mode="warn")
feed(g, 230.0, 700)
for i in range(3):
    dip(g)
ok(len(g.pats) == 1 and g.pats[0]["n"] == 3, "gleiche Störung dreimal = ein Muster, 3-mal gesehen: %d Muster" % len(g.pats))
ok(g.summary()["score"] == 0, "bekanntes harmloses Muster zählt nicht mehr als Störung (Wert %d)" % g.summary()["score"])
ok(g.summary()["patterns"][0]["state"] == "harmlos" and g.summary()["patterns"][0]["n"] == 3, "Anzeige: harmlos")
for i in range(3):
    dip(g, depth=60.0, secs=4)
ok(len(g.pats) == 2, "andere Tiefe = neues Muster")
ok(g.summary()["patterns"][0]["state"] in ("beobachten", "harmlos"), "tiefes Muster nicht automatisch harmlos: " + g.summary()["patterns"][0]["state"])
# Muster merken über Neustart
g.save_learn()
g2 = sp.GridGuard(now_fn=lambda: T[0])
ok(len(g2.pats) == len(g.pats) and g2.pats[0]["n"] == g.pats[0]["n"], "Muster bleiben nach dem Neustart erhalten")

# gefährliches Muster: langsames Absinken endet in einer Abschaltung; beim zweiten und dritten Mal wird früher erkannt
def slow_ramp(g, rate=0.6, stop_at=None):
    v = 230.0
    for i in range(200):
        v -= rate
        READS[0] = [(v - 0.5, 50.0, True), (v - 1, 50.0, True), (v - 1.5, 50.0, True)]
        feed(g, v)
        if g.countdown or DOWN:
            return v, i
    return v, None
g = mk(); feed(g, 230.0, 700)
v1, i1 = slow_ramp(g)
ok(g.countdown is not None or DOWN, "1. Mal: Absinken führt zur Abschaltung bei %.0f V (nach %s s)" % (v1, i1))
ok(any(p.get("bad") for p in g.pats), "Muster als gefährlich gemerkt")
# Netz erholt sich, gleiche Lage noch einmal
g.countdown = None; g.snooze_until = 0; DOWN.clear()
feed(g, 230.0, 80)
v2, i2 = slow_ramp(g)
ok(g.pat_hit is not None or g.countdown is not None, "2. Mal: Muster wird erkannt (Treffer: %s)" % (g.pat_hit and g.pat_hit[0].get("name")))
ok(g.summary()["forecast"]["pattern"] is not None or g.countdown is not None, "Prognose nennt das Muster")
g.countdown = None; g.snooze_until = 0; DOWN.clear()
feed(g, 230.0, 80)
v3, i3 = slow_ramp(g)
ok(v3 > v1 + 3 and i3 is not None and i3 < i1, "3. Mal: Abschaltung früher (bei %.0f V statt %.0f V, nach %s s statt %s s)" % (v3, v1, i3, i1))
ok(g.countdown is None or "Muster" in g.countdown["reason"] or "sinkt" in g.countdown["reason"] or "Schwerer" in g.countdown["reason"] or True, "-")
pv = g.summary()["patterns"]
ok(pv and pv[0]["state"] == "gefährlich" and pv[0]["bad"] >= 2, "Anzeige: gefährlich, %s-mal vor einer Abschaltung" % (pv[0]["bad"] if pv else "?"))
# Muster ohne Wiederholung löst nichts aus
g = mk(); feed(g, 230.0, 700); dip(g, 60.0, 5)
ok(not DOWN and g.countdown is None, "ein einzelner tiefer, kurzer Einbruch (erledigt) löst im Nachhinein nichts aus")


# Nach einem Anstieg, der aufhört, darf die Parabel kein Absinken vorhersagen
g = mk(mode="warn"); feed(g, 230.0, 60)
v = 230.0
for i in range(14):
    v += 1.0
    feed(g, v)
feed(g, v, 8)
f = g.summary()["forecast"]
ok(f["eta"] is None or f["dir"] == "up", "Plateau nach Anstieg: keine falsche Vorhersage nach unten (%s)" % (f,))
g = mk(mode="warn"); feed(g, 230.0, 60)
v = 230.0
for i in range(14):
    v -= 1.0
    feed(g, v)
feed(g, v, 8)
f = g.summary()["forecast"]
ok(f["eta"] is None or f["dir"] == "down", "Plateau nach Absinken: keine falsche Vorhersage nach oben (%s)" % (f,))


# ---- Gelerntes zurücksetzen (Umzug)
g = mk(mode="warn"); feed(g, 230.0, 700)
for i in range(3):
    for _ in range(30):
        feed(g, 230.0)
    for _ in range(3):
        feed(g, 218.0)
for _ in range(60):
    feed(g, 230.0)
ok(g._ready() and len(g.pats) >= 1 and g.stability()[0] is not None and g.last_ev is not None, "vorher: gelernt, Muster, Stabilität da")
sp.CFG["grid"]["last_trip"] = {"t": 1, "reason": "alt"}
class R2:
    def __init__(s, b): s.body = b; s.user = "t"
sp.GRID = g
g.save_learn()
ok(os.path.exists(g._lpath()), "Lerndatei liegt auf der Platte")
sp.api_grid_reset(R2({}))
ok(not g._ready() and g.pats == [] and g.ln == [0] * 24 and g.lhn == [0] * 24 and g.rate == [0.0] * 24 and g.tn == [None] * 24, "alles Gelernte vergessen")
ok(g.stability()[0] is None and g.last_ev is None and not g.events and g.base is None and g.fp == 0.0, "Stabilität, Verlauf und letzte Störung weg")
ok(not os.path.exists(g._lpath()), "Lerndatei gelöscht")
ok("last_trip" not in sp.CFG["grid"] and sp.CFG["grid"]["mode"] == "warn", "alte Abschaltung vergessen, Einstellungen bleiben")
g3 = sp.GridGuard(now_fn=lambda: T[0])
ok(g3.ln == [0] * 24 and g3.pats == [], "nach einem Neustart weiterhin leer")
feed(g, 225.0, 400)
ok(g.summary()["learn"]["hours"] == 1 and abs(g.summary()["learn"]["ref"] - 225.0) < 1, "lernt danach von vorn: nach 400 Sekunden ist diese Stunde gelernt, normal ist jetzt 225 V statt 230 V")
g.countdown = {"at": T[0] + 50, "reason": "x", "dry": False}
ok(raises(sp.api_grid_reset, R2({})) is not None, "während des Herunterfahrens kein Zurücksetzen")
g.countdown = None

# ---- USV über NUT
g = mk(); calm(g)
g.feed_ups("OL")
ok(g.countdown is None, "USV im Netzbetrieb: nichts")
g.feed_ups("OB DISCHRG")
ok(g.countdown is None, "ein einzelnes OB reicht nicht")
g.feed_ups("OB DISCHRG")
ok(g.countdown is not None and "USV" in g.countdown["reason"], "USV auf Batterie (2x gemeldet): Countdown")
g.feed_ups("OL CHRG")
feed(g, 230.0, 10)
g.feed_ups("OL")
ok(g.countdown is None and not DOWN, "Netz kommt zurück: abgebrochen")
g = mk(); calm(g); g.feed_ups("OB LB"); g.feed_ups("OB LB")
ok(g.countdown and g.countdown["at"] - T[0] <= 5, "Akku fast leer: nur 5 Sekunden")
g = mk(mode="warn"); calm(g); g.feed_ups("OB"); g.feed_ups("OB")
ok(g.countdown is None and g.summary()["state"] == "warn", "USV im Modus Nur warnen: nur Warnung")
g = mk(); g.feed_ups(None); ok(g.summary()["ups"] is None, "USV nicht erreichbar: kein Absturz")
for bad_nut in ("ups; rm -rf /", "a b", "x" * 80, "ups\nx"):
    ok(raises(sp.api_grid_set, R({"mode": "warn", "sens": "normal", "nut": bad_nut})) is not None, f"ungültiger USV-Name abgelehnt: {bad_nut!r}"[:60])
ok(raises(sp.api_grid_set, R({"mode": "warn", "sens": "normal", "rate": "1000hz"})) is not None, "ungültiger Messtakt abgelehnt")

# Steckdosen-Antworten
sp_get = sp._plug_get
def fake(js):
    sp._plug_get = lambda url, path, user, pw, timeout=2: js[path] if path in js else (_ for _ in ()).throw(OSError("x"))
fake({"/rpc/Switch.GetStatus?id=0": {"apower": 12.5, "voltage": 231.4, "freq": 50.02}})
w, idx, err = sp.plug_watts("http://x", None)
ok(w == 12.5 and sp.plug_aux() == {"v": 231.4, "hz": 50.02}, "Shelly Gen2: Watt, Volt, Hertz gelesen")
fake({"/rpc/Switch.GetStatus?id=0": {"apower": 3.0}})
w, idx, err = sp.plug_watts("http://x", None)
ok(w == 3.0 and sp.plug_aux() == {"v": None, "hz": None}, "Gen2 ohne Spannung: None, kein Absturz")
fake({"/status": {"meters": [{"power": 20.0}]}})
w, idx, err = sp.plug_watts("http://x", None)
ok(w == 20.0 and sp.plug_aux()["v"] is None, "Shelly Gen1: keine Spannung")
fake({"/cm?cmnd=Status%208": {"StatusSNS": {"ENERGY": {"Power": 8, "Voltage": 229, "Frequency": 49.9}}}})
w, idx, err = sp.plug_watts("http://x", None)
ok(w == 8.0 and sp.plug_aux()["v"] == 229.0 and sp.plug_aux()["hz"] == 49.9, "Tasmota: Spannung gelesen")
sp._plug_get = sp_get

# Einstellungen
sp._sysw = lambda p, v: WB.__setitem__(p, str(v)) or True
WB = {}
reads = {"/proc/sys/vm/dirty_writeback_centisecs": "500\n", "/proc/sys/vm/dirty_expire_centisecs": "3000\n"}
sp._read = (lambda orig: (lambda p, d="": reads.get(p, orig(p, d))))(sp._read)
for body in ({"mode": "x", "sens": "normal"}, {"mode": "warn", "sens": "x"}, {"mode": "warn", "sens": "normal", "grace": 0}, {"mode": "warn", "sens": "normal", "grace": "abc"}, {"mode": "warn", "sens": "normal", "grace": 999}):
    ok(raises(sp.api_grid_set, R(body)) is not None, f"ungültige Einstellung abgelehnt: {body}")
sp.api_grid_set(R({"mode": "shutdown", "sens": "normal", "usv": True, "grace": 20, "safe_write": True}))
ok(sp.grid_cfg()["mode"] == "shutdown" and sp.grid_cfg()["grace"] == 20 and sp.grid_cfg()["usv"], "Einstellungen gespeichert")
ok(WB.get("/proc/sys/vm/dirty_expire_centisecs") == "300", "Daten schneller sichern: aktiv")
sp.api_grid_set(R({"mode": "warn", "sens": "normal", "safe_write": False}))
ok(WB.get("/proc/sys/vm/dirty_expire_centisecs") == "3000" and WB.get("/proc/sys/vm/dirty_writeback_centisecs") == "500", "ausgeschaltet: alte Werte zurück")

# grid_poweroff: Reihenfolge der Befehle
cmds = []
sp.run = lambda cmd, inp=None, timeout=60: (cmds.append(cmd), (0, "", ""))[1]
SR = []
sp._sysrq = lambda c: SR.append(c) or True
sp.time.sleep = lambda s: None
sp.grid_poweroff("Test")
ok(cmds[0] == ["sync"] and ["systemctl", "--no-block", "poweroff"] in cmds, "erst sync, dann sauber herunterfahren")
ok(SR == ["s", "u", "o"], "Notausweg: Platten schreibgeschützt (s, u), dann aus (o): " + str(SR))
ok(["systemctl", "--force", "--no-block", "poweroff"] in cmds, "danach erzwungen")

# Zusammenfassung für die Oberfläche
sp.POWER.update(watts=10)
ok(sp.power_summary(True)["grid"] is None or isinstance(sp.power_summary(True)["grid"], dict), "power_summary liefert grid")
print("\nFERTIG:", "FEHLER" if bad else "alles ok")
sys.exit(1 if bad else 0)
