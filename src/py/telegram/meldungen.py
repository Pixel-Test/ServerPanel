# Datei: py/telegram/meldungen.py
# Telegram, Benachrichtigungen: Meldungen bei Ereignissen (Anmeldung, Ausfall, Warnungen) an den Bot
# senden.

# ================================================================ BENACHRICHTIGUNG per Telegram
TG_API = os.environ.get("SERVERPANEL_TELEGRAM_API", "https://api.telegram.org")
TG_TOKEN_RE = re.compile(r"^\d{5,14}:[A-Za-z0-9_-]{30,60}$")
TG_EVENTS = {"watch": True, "backup_fail": True, "backup_ok": False, "restore": True, "disk": True, "disk_health": True, "service_fail": True, "temp": True, "fan": True, "updates": True, "net": True, "game": True, "game_join": False, "login_fail": True, "login_ok": False}
tg_last_sent = {}
tg_lock = threading.Lock()


def tg_cfg():
    with cfg_lock:
        c = dict(CFG.get("telegram") or {})
    c.setdefault("token", "")
    c.setdefault("chat_id", "")
    c.setdefault("chat_name", "")
    c.setdefault("bot_name", "")
    c.setdefault("enabled", True)
    c["commands"] = c.get("commands") or []
    c["disk_pct"] = int(c.get("disk_pct") or 92)
    c["temp_c"] = int(c.get("temp_c") or 80)
    ev = dict(TG_EVENTS)
    ev.update({k: bool(v) for k, v in (c.get("events") or {}).items() if k in TG_EVENTS})
    c["events"] = ev
    return c


def tg_save(**kw):
    with cfg_lock:
        c = dict(CFG.get("telegram") or {})
        c.update(kw)
        CFG["telegram"] = c
        save_config()


def tg_call(token, method, payload=None, timeout=12):
    """Ruft die Telegram-Schnittstelle auf. -> (ok, daten-oder-fehlertext)"""
    import urllib.request
    import urllib.error
    url = f"{TG_API}/bot{token}/{method}"
    data = json.dumps(payload or {}).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            j = json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            j = json.loads(e.read() or b"{}")
        except Exception:
            j = {}
        if e.code in (401, 404):
            return False, "Der Schlüssel (Token) wird von Telegram nicht akzeptiert."
        return False, j.get("description") or f"Telegram meldet Fehler {e.code}."
    except Exception as e:
        return False, "Telegram ist nicht erreichbar. Hat der Server Internet? (" + str(getattr(e, "reason", e))[:60] + ")"
    if not j.get("ok"):
        return False, j.get("description") or "Telegram hat die Anfrage abgelehnt."
    return True, j.get("result")


def tg_send(text, token=None, chat_id=None):
    c = tg_cfg()
    token, chat_id = token or c["token"], chat_id or c["chat_id"]
    if not token or not chat_id:
        return False, "Telegram ist noch nicht eingerichtet."
    return tg_call(token, "sendMessage", {"chat_id": chat_id, "text": tr(text)[:3500], "disable_web_page_preview": True})


def notify(event, text, key=None, min_gap=0):
    """Schickt eine Nachricht im Hintergrund, wenn Telegram eingerichtet ist und das Ereignis eingeschaltet ist."""
    try:
        c = tg_cfg()
        if not (c["enabled"] and c["token"] and c["chat_id"] and c["events"].get(event)):
            return
        k = key or text
        now = time.time()
        with tg_lock:
            if min_gap and now - tg_last_sent.get(k, 0) < min_gap:
                return
            tg_last_sent[k] = now
        host = system_info().get("host", "Server")
        threading.Thread(target=lambda: tg_send(f"{host}: {tr(text)}"), daemon=True).start()
    except Exception:
        pass


def api_notify(req):
    c = tg_cfg()
    return {"configured": bool(c["token"]), "token_hint": ("…" + c["token"][-4:]) if c["token"] else "", "bot_name": c["bot_name"],
            "chat_ok": bool(c["chat_id"]), "chat_name": c["chat_name"], "enabled": c["enabled"], "events": c["events"],
            "disk_pct": c["disk_pct"], "temp_c": c["temp_c"], "cmds_enabled": bool(c.get("cmds_enabled")), "commands": cmd_list()}


def api_notify_token(req):
    tok = str(req.body.get("token", "")).strip()
    if not TG_TOKEN_RE.match(tok):
        raise ApiError("Das sieht nicht wie ein Telegram-Schlüssel aus. Er hat die Form 123456789:ABC… und kommt vom BotFather.")
    ok, r = tg_call(tok, "getMe")
    if not ok:
        raise ApiError(r)
    tg_save(token=tok, bot_name=r.get("username", ""), chat_id="", chat_name="", cmds_enabled=False)
    audit(req.user, f"Telegram-Bot @{r.get('username', '')} eingetragen")
    return {"ok": True, "bot_name": r.get("username", "")}


def api_notify_find(req):
    c = tg_cfg()
    if not c["token"]:
        raise ApiError("Bitte trage zuerst den Schlüssel deines Bots ein.")
    ok, r = tg_call(c["token"], "getUpdates", {"timeout": 0, "limit": 50})
    if not ok:
        raise ApiError(r)
    chats = [u["message"]["chat"] for u in (r or []) if isinstance(u, dict) and isinstance(u.get("message"), dict) and u["message"].get("chat", {}).get("type") == "private"]
    if not chats:
        raise ApiError("Ich habe noch keine Nachricht an deinen Bot gefunden. Öffne deinen Bot in Telegram, drücke Start oder schreibe „Hallo“ und versuche es dann noch einmal.")
    ch = chats[-1]
    name = " ".join(x for x in (ch.get("first_name"), ch.get("last_name")) if x) or ch.get("username") or str(ch["id"])
    same = str(ch["id"]) == str(c["chat_id"])
    tg_save(chat_id=str(ch["id"]), chat_name=name, cmds_enabled=c.get("cmds_enabled", False) if same else False)
    if same:                                                    # schon verbunden: keine zweite Begrüßung (gegen Nachrichten-Spam)
        return {"ok": True, "chat_name": name, "sent": False}
    audit(req.user, "Telegram-Empfänger festgelegt")
    ok, e = tg_send("Hallo! ServerPanel ist jetzt mit diesem Chat verbunden. Ab jetzt melde ich Ausfälle und Backup-Fehler hier.")
    return {"ok": True, "chat_name": name, "sent": ok}


def api_notify_test(req):
    ok, r = tg_send("Test: Wenn du das liest, funktioniert die Benachrichtigung.")
    if not ok:
        raise ApiError(r if isinstance(r, str) else "Senden hat nicht geklappt.")
    return {"ok": True}


def api_notify_save(req):
    b = req.body
    ev = b.get("events") or {}
    if not isinstance(ev, dict) or any(k not in TG_EVENTS for k in ev):
        raise ApiError("Ungültige Einstellung.")
    extra = {}
    for key, lo, hi, label in (("disk_pct", 70, 99, "Festplatte"), ("temp_c", 50, 100, "Temperatur")):
        if key in b:
            try:
                v = int(b[key])
            except (TypeError, ValueError):
                raise ApiError(f"Ungültiger Wert für {label}.")
            if not lo <= v <= hi:
                raise ApiError(f"{label}: Der Wert muss zwischen {lo} und {hi} liegen.")
            extra[key] = v
    tg_save(enabled=bool(b.get("enabled", True)), events={k: bool(v) for k, v in ev.items()}, **extra)
    audit(req.user, "Telegram-Einstellungen geändert")
    return {"ok": True}


def api_notify_forget(req):
    tg_save(token="", chat_id="", chat_name="", bot_name="", cmds_enabled=False)
    audit(req.user, "Telegram-Verbindung entfernt")
    return {"ok": True}


DISK_ALERT = {}
_alert_checked = [0.0]
SVC_SEEN = [0]
TEMP_ALERT = [False]
FAN_ALERT = set()


def check_alerts():
    """Läuft im Wächter-Takt: Festplatten, gestörte Dienste, Temperatur."""
    if time.time() - _alert_checked[0] < int(os.environ.get("SERVERPANEL_ALERT_INTERVAL", "60")):
        return
    _alert_checked[0] = time.time()
    try:
        c = tg_cfg()
        if not (c["token"] and c["chat_id"]):
            return
        lim = c["disk_pct"]
        for d in disk_list():
            if not d.get("total"):
                continue
            p = d["used"] / d["total"] * 100
            if p >= lim and not DISK_ALERT.get(d["mount"]):
                DISK_ALERT[d["mount"]] = True
                notify("disk", f"🟠 Festplatte {d['mount']} ist zu {p:.0f} % voll.", key="disk" + d["mount"])
            elif p < lim - 7:
                DISK_ALERT[d["mount"]] = False
        n_fail = failed_services()
        if n_fail > SVC_SEEN[0]:
            notify("service_fail", f"🔴 {n_fail} Dienst{'e sind' if n_fail > 1 else ' ist'} gestört. Details unter Dienste.", key="svc", min_gap=600)
        SVC_SEEN[0] = n_fail
        t = SAMPLER.snapshot(False).get("tmax") if SAMPLER else None
        if t is not None:
            if t >= c["temp_c"] and not TEMP_ALERT[0]:
                TEMP_ALERT[0] = True
                notify("temp", f"🌡️ Temperatur zu hoch: {t:.0f} °C.", key="temp")
            elif t < c["temp_c"] - 5:
                TEMP_ALERT[0] = False
        bad = {f["id"]: f for f in (SAMPLER.snapshot(False).get("fans") if SAMPLER else None) or [] if f.get("state") == "bad"}
        for fid, f in bad.items():
            if fid not in FAN_ALERT:
                FAN_ALERT.add(fid)
                if t is not None and t >= FAN_HOT:
                    txt = f"🌀 {f['label']} steht still oder dreht kaum ({f['rpm']} U/min), obwohl der Server warm ist ({t:.0f} °C). Bitte den Lüfter prüfen."
                elif f["rpm"] < 30:
                    txt = f"🌀 {f['label']} steht still (0 U/min). Ist er abgesteckt oder defekt? Bitte nachsehen."
                else:
                    txt = f"🌀 {f['label']} dreht kaum ({f['rpm']} U/min). Bitte den Lüfter prüfen."
                notify("fan", txt, key="fan" + fid)
        FAN_ALERT.intersection_update(bad)
        for n in net_interfaces_cached():
            if n["kind"] != "ethernet":
                continue
            if n["state"] == "up":
                if n["name"] in NET_DOWN:
                    NET_DOWN.discard(n["name"])
                    notify("net", f"🟢 Netzwerkkabel an {n['name']} ist wieder verbunden.", key="netup" + n["name"])
                NET_SEEN_UP.add(n["name"])
            elif n["name"] in NET_SEEN_UP and n["name"] not in NET_DOWN:
                NET_DOWN.add(n["name"])
                notify("net", f"🔴 Netzwerkkabel an {n['name']} nicht mehr verbunden. Prüfe Kabel, Router und Switch.", key="netdown" + n["name"])
    except Exception:
        pass


def notify_restore(r=None):
    r = r or last.get("restore") or {}
    if r.get("ok"):
        notify("restore", "✅ Wiederherstellung fertig. " + r.get("msg", "") + (" Bitte den Server neu starten." if r.get("needs_reboot") else ""))
    else:
        notify("restore", "❌ Wiederherstellung fehlgeschlagen: " + r.get("msg", ""))


