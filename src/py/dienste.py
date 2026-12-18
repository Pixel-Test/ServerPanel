# Datei: py/dienste.py
# Dienste und Autostart (systemd): auflisten, starten, stoppen, neu starten, Protokoll lesen;
# Herunterfahren und Neustart.

# ---------------------------------------------------------------- Dienste / Autostart
SVC_RE = re.compile(r"[A-Za-z0-9:_.@\\-]+\.service")
PROTECTED_UNIT = UNIT_NAME


def api_services(req):
    rc, out, err = run(["systemctl", "list-unit-files", "--type=service", "--no-legend", "--no-pager"], timeout=20)
    if rc != 0:
        raise ApiError("systemd ist auf diesem System nicht erreichbar: " + (err.strip() or "unbekannter Fehler"), 503)
    svc = {}
    for line in out.splitlines():
        p = line.split()
        if len(p) >= 2 and p[0].endswith(".service") and "@." not in p[0]:
            svc[p[0]] = {"name": p[0], "enabled": p[1], "active": "inactive", "sub": "dead", "desc": ""}
    rc, out, _ = run(["systemctl", "list-units", "--type=service", "--all", "--no-legend", "--no-pager", "--plain"], timeout=20)
    for line in out.splitlines():
        p = line.split(None, 4)
        if len(p) >= 4 and p[0].endswith(".service"):
            s = svc.setdefault(p[0], {"name": p[0], "enabled": "-", "active": "", "sub": "", "desc": ""})
            s["active"], s["sub"] = p[2], p[3]
            s["desc"] = p[4].strip() if len(p) > 4 else ""
    res = sorted(svc.values(), key=lambda s: s["name"])
    for s in res:
        s["toggle"] = s["enabled"] in ("enabled", "disabled", "enabled-runtime")
        s["self"] = s["name"] == PROTECTED_UNIT
    return {"services": res}


def api_service_action(req):
    name, act = str(req.body.get("name") or ""), req.body.get("action", "")
    if act == "reset-failed" and name == "*":                            # alle Störungen auf einmal quittieren
        rc, out, err = run(["systemctl", "reset-failed"], timeout=30)
        if rc != 0:
            raise ApiError((err or out).strip().splitlines()[-1] if (err or out).strip() else "Das Quittieren hat nicht geklappt.")
        _failed_cache[0] = 0
        audit(req.user, "Alle Dienst-Störungen quittiert")
        return {"ok": True}
    if not SVC_RE.fullmatch(name or ""):
        raise ApiError("Ungültiger Dienstname.")
    if act not in ("start", "stop", "restart", "enable", "disable", "reset-failed"):
        raise ApiError("Ungültige Aktion.")
    if name == PROTECTED_UNIT and act in ("stop", "disable"):
        raise ApiError("Das ServerPanel kann sich nicht selbst ausschalten, sonst kommst du nicht mehr rein.")
    rc, out, err = run(["systemctl", act, name], timeout=90)
    if rc != 0 and act == "reset-failed" and "not loaded" in (err + out).lower():
        rc = 0                                                           # den Dienst gibt es nicht mehr: es ist nichts mehr zu quittieren
    if rc != 0:
        msg = (err or out).strip().splitlines()[-1] if (err or out).strip() else "Fehlgeschlagen"
        if act in ("start", "restart"):                                  # „Job failed … see journalctl“ sagt nichts: die letzten echten Meldungen mitschicken
            _, jl, _ = run(["journalctl", "-u", name, "-n", "6", "--no-pager", "-o", "cat"], timeout=15)
            lines = [l.strip() for l in jl.splitlines() if l.strip()][-4:]
            if lines:
                msg += " | Letzte Meldungen: " + " / ".join(lines)
        raise ApiError(msg[:600])
    if act == "reset-failed":
        _failed_cache[0] = 0                                             # Zähler auf der Startseite gleich neu bestimmen
        audit(req.user, f"Störung von {name} quittiert")
        return {"ok": True}
    audit(req.user, f"Dienst {name}: {act}")
    return {"ok": True}


def api_service_log(req):
    name = req.q1("name")
    if not SVC_RE.fullmatch(name or ""):
        raise ApiError("Ungültiger Dienstname.")
    rc, out, err = run(["journalctl", "-u", name, "-n", "150", "--no-pager", "-o", "short-iso"], timeout=20)
    return {"log": out if rc == 0 else (err or out)}


def _power_fallback(act, first_err):
    """Der normale Weg über systemd hat nicht geklappt (z.B. weil systemd gestört ist): Schritt für Schritt härtere Wege, bis der Server wirklich neu startet."""
    word = "reboot" if act == "reboot" else "poweroff"
    audit("system", f"{word} über systemd fehlgeschlagen ({first_err}). Ich versuche härtere Wege.")
    for cmd in (["systemctl", "--force", act], ["sync"], [word, "-f"]):
        rc, out, err = run(cmd, timeout=60)
        if rc != 0:
            audit("system", f"{' '.join(cmd)} fehlgeschlagen: {(err or out).strip()[-150:]}")
        time.sleep(10)
    for ch in ("s", "u", "b" if act == "reboot" else "o"):               # letzter Ausweg: Magic SysRq (Platten sichern, nur-lesen, dann neu starten/aus)
        try:
            with open("/proc/sysrq-trigger", "w") as f:
                f.write(ch)
        except OSError:
            pass
        time.sleep(2)


def api_power(req):
    act = req.body.get("action")
    if act not in ("reboot", "poweroff"):
        raise ApiError("Ungültige Aktion.")
    audit(req.user, f"Server: {'Neustart' if act == 'reboot' else 'Herunterfahren'}")
    word = "startet neu" if act == "reboot" else "fährt herunter"
    time.sleep(1.5)                                                      # Die Antwort an den Browser soll vorher noch rausgehen
    rc, out, err = run(["systemctl", act], timeout=30)
    if rc == 0:
        return {"ok": True, "forced": False, "note": f"Der Server {word} …"}
    why = ((err or out).strip().splitlines() or ["systemctl antwortet nicht"])[-1][:150]
    threading.Thread(target=_power_fallback, args=(act, why), daemon=True).start()
    return {"ok": True, "forced": True, "note": f"Der normale Weg ging nicht ({why}). Ich erzwinge es jetzt, der Server {word} gleich."}


def api_server_info(req):
    d = dict(system_info())
    d["version"] = VERSION_FULL
    d["log"] = list(panel_log)[-120:]
    d["sessions"] = len(SESSIONS)
    return d


