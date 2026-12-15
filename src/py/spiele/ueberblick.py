# Datei: py/spiele/ueberblick.py
# Spiele-Server: Übersicht aller Server, Ein/Aus der Funktion, Wächter und Menü.

# ---------------------------------------------------------------- Überblick, Ein/Aus, Wächter
def api_games(req):
    c = gm_cfg()
    if not c["enabled"]:
        return {"enabled": False}
    pw, why = gm_user_info()
    root = c["root"]
    try:
        free = round(shutil.disk_usage(root if os.path.isdir(root) else "/").free / 1024 ** 3, 1)
    except OSError:
        free = None
    return {"enabled": True, "tools": gm_tools(), "user": c["user"], "user_ok": bool(pw), "user_why": why if not pw else "", "install": dict(GM_JOB), "root": root, "free_gb": free, "ram_total_mb": gm_total_ram_mb(),
            "kinds": {k: v for k, v in GM_KINDS.items() if k != "custom"}, "servers": sorted((gm_view(r) for r in c["servers"].values()), key=lambda x: x["name"].lower()),
            "java_need": {"1.21.4": gm_need_java("1.21.4"), "1.20.4": gm_need_java("1.20.4"), "1.18.2": gm_need_java("1.18.2")}}


def api_games_set(req):
    on = bool(req.body.get("enabled"))
    c = gm_cfg()
    if not on:
        busy = [r["name"] for r in c["servers"].values() if gm_running(r) or r["id"] in GM_JOBS]
        if busy:
            raise ApiError("Es laufen noch Server (" + ", ".join(busy[:5]) + "). Stoppe sie zuerst, dann lässt sich der Bereich ausschalten.")
    if not on:
        for k_ in list(GM_STANDBY):
            gm_standby_close(k_)
    gm_save(enabled=on)
    audit(req.user, "Spiele-Server: " + ("AN" if on else "AUS"))
    return {"ok": True, "enabled": on}


MENU_OPTIONAL = ("nas", "files", "network")


def menu_hide():
    with cfg_lock:
        h_ = (CFG.get("menu") or {}).get("hide") or []
    return [x for x in h_ if x in MENU_OPTIONAL]


def api_menu_set(req):
    hide = req.body.get("hide")
    if not isinstance(hide, list) or any(x not in MENU_OPTIONAL for x in hide):
        raise ApiError("Ungültige Auswahl.")
    with cfg_lock:
        CFG["menu"] = {"hide": sorted(set(hide))}
        save_config()
    audit(req.user, "Menü angepasst: ausgeblendet " + (", ".join(sorted(set(hide))) or "nichts"))
    return {"ok": True}


def gm_alerts():
    out = []
    c = gm_cfg()
    if not c["enabled"]:
        return out
    for r in c["servers"].values():
        if r.get("phase") == "ready" and r.get("want") and r.get("gave_up") and not gm_running(r):
            out.append({"id": "game:" + r["id"], "level": "bad", "title": f"Server „{r['name']}“ ist abgestürzt", "text": "Das ServerPanel hat ihn mehrmals neu gestartet, aber er läuft nicht. Sieh in die Konsole.", "go": "#/games/" + r["id"]})
        if r.get("err") and r.get("phase") == "ready" and not gm_running(r) and r.get("err_show"):
            out.append({"id": "gamee:" + r["id"], "level": "warn", "title": f"Server „{r['name']}“: {r['err'][:60]}", "text": "", "go": "#/games/" + r["id"]})
    return out


GM_ICON = "server-icon.png"
GM_PNG_SIG = bytes.fromhex("89504e470d0a1a0a")
GM_ICON_CACHE = {}


def gm_icon_url(rec):
    """Das Server-Symbol als Daten-Adresse (oder leer)."""
    p = os.path.join(rec["dir"], GM_ICON)
    if not gm_inside(rec["dir"], p):
        return ""
    try:
        st = os.stat(p)
        if st.st_size > 200_000 or not os.path.isfile(p):
            return ""
        key = (p, st.st_mtime, st.st_size)
        if key not in GM_ICON_CACHE:
            with open(p, "rb") as f:
                data = f.read()
            GM_ICON_CACHE.clear()
            GM_ICON_CACHE[key] = "data:image/png;base64," + base64.b64encode(data).decode() if data[:8] == GM_PNG_SIG else ""
        return GM_ICON_CACHE[key]
    except OSError:
        return ""


def api_games_icon(req):
    gm_need_enabled()
    b = req.body
    rec = gm_rec(str(b.get("id") or ""))
    p = os.path.join(rec["dir"], GM_ICON)
    pw, _ = gm_user_info()
    op = b.get("op")
    if op == "set":
        try:
            data = base64.b64decode(str(b.get("data") or ""), validate=True)
        except (ValueError, TypeError):
            raise ApiError("Ungültige Bilddaten.")
        if len(data) > 200_000 or data[:8] != GM_PNG_SIG or data[12:16] != b"IHDR":
            raise ApiError("Das ist keine PNG-Datei (höchstens 200 KB).")
        w, h_ = struct.unpack(">II", data[16:24])
        if (w, h_) != (64, 64):
            raise ApiError("Das Symbol muss genau 64 mal 64 Pixel groß sein.")
        tmp = p + ".sp-tmp"
        with gm_open_new(rec["dir"], tmp, "wb", (pw.pw_uid, pw.pw_gid) if pw else None) as f:
            f.write(data)
        os.replace(tmp, p)
        audit(req.user, f"Spiele: Symbol von „{rec['name']}“ geändert")
    elif op == "delete":
        try:
            os.remove(p)
            audit(req.user, f"Spiele: Symbol von „{rec['name']}“ entfernt")
        except OSError:
            pass
    return {"icon": gm_icon_url(rec), "running": gm_running(rec)}


MC_COLORS = {"0": "black", "1": "dark_blue", "2": "dark_green", "3": "dark_aqua", "4": "dark_red", "5": "dark_purple", "6": "gold", "7": "gray", "8": "dark_gray", "9": "blue",
             "a": "green", "b": "aqua", "c": "red", "d": "light_purple", "e": "yellow", "f": "white"}
MC_CODE_RE = re.compile(r"&#[0-9a-fA-F]{6}|&[0-9a-fk-orA-FK-OR]")


def mc_components(text):
    """Text mit &-Farbcodes (&c, &l, &#ff8800 …) als Minecraft-Chattext (für die Serverliste im Standby)."""
    parts, cur, buf, i = [], {}, "", 0

    def flush():
        nonlocal buf
        if buf:
            d = {"text": buf}
            d.update(cur)
            parts.append(d)
            buf = ""
    while i < len(text):
        ch = text[i]
        if ch in "&§" and i + 1 < len(text):
            n = text[i + 1].lower()
            if n == "#" and re.fullmatch(r"[0-9a-fA-F]{6}", text[i + 2:i + 8]):
                flush()
                cur = {"color": "#" + text[i + 2:i + 8].lower()}
                i += 8
                continue
            if n in MC_COLORS:
                flush()
                cur = {"color": MC_COLORS[n]}
                i += 2
                continue
            if n in "lmnok":
                flush()
                cur = dict(cur, **{{"l": "bold", "m": "strikethrough", "n": "underlined", "o": "italic", "k": "obfuscated"}[n]: True})
                i += 2
                continue
            if n == "r":
                flush()
                cur = {}
                i += 2
                continue
        buf += ch
        i += 1
    flush()
    return {"text": "", "extra": parts or [{"text": ""}]}


def motd_decode(raw):
    """server.properties-Wert -> Text mit &-Codes zum Bearbeiten."""
    t = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), raw or "")
    try:
        t = t.encode("utf-16", "surrogatepass").decode("utf-16")
    except UnicodeError:
        pass
    t = t.replace("\\n", "\n").replace("\\\\", "\\")
    t = re.sub(r"§x((?:§[0-9a-fA-F]){6})", lambda m: "&#" + m.group(1).replace("§", ""), t)
    t = re.sub(r"§([0-9a-fk-orA-FK-OR])", lambda m: "&" + m.group(1).lower(), t)
    return t.replace("§", "&")


def motd_encode(text):
    """Text mit &-Codes -> Wert für server.properties (§-Codes und Unicode-Escapes, wie Minecraft es selbst schreibt)."""
    t = text.replace("\r", "")
    t = re.sub(r"&#([0-9a-fA-F]{6})", lambda m: "§x" + "".join("§" + c.lower() for c in m.group(1)), t)
    t = re.sub(r"&([0-9a-fk-orA-FK-OR])", lambda m: "§" + m.group(1).lower(), t)
    out = ""
    for ch in t:
        if ch == "\n":
            out += "\\n"
        elif ch == "\\":
            out += "\\\\"
        elif ord(ch) < 32:
            continue
        elif ord(ch) > 126:
            u = ch.encode("utf-16-be")
            out += "".join("\\u%02x%02x" % (u[i], u[i + 1]) for i in range(0, len(u), 2))
        else:
            out += ch
    return out


def motd_check(text, what="Die Beschreibung"):
    if not isinstance(text, str) or len(text) > 600 or "\0" in text:
        raise ApiError(f"{what} ist ungültig oder zu lang.")
    lines = text.replace("\r", "").split("\n")
    if len(lines) > 2:
        raise ApiError(f"{what} darf höchstens zwei Zeilen haben.")
    for ln in lines:
        if len(MC_CODE_RE.sub("", ln)) > 120:
            raise ApiError(f"Eine Zeile von {what[0].lower() + what[1:]} ist zu lang (höchstens 120 sichtbare Zeichen, Minecraft zeigt etwa 59 an).")
    return text.replace("\r", "")


def api_games_motd(req):
    gm_need_enabled()
    b = req.body
    rec = gm_rec(str(b.get("id") or ""))
    pw, _ = gm_user_info()
    if b.get("op") == "set":
        motd = motd_check(b.get("motd", ""))
        frames = b.get("frames") or []
        if not isinstance(frames, list) or len(frames) > 8:
            raise ApiError("Für die Animation sind höchstens 8 Bilder möglich.")
        frames = [motd_check(f, "Ein Bild der Animation") for f in frames if str(f).strip()]
        gm_props_write(rec["dir"], {"motd": motd_encode(motd)}, pw.pw_uid if pw else None, pw.pw_gid if pw else None)
        rec["standby_frames"] = frames
        gm_rec_save(rec["id"], rec)
        audit(req.user, f"Spiele: Beschreibung von „{rec['name']}“ geändert")
    return {"motd": motd_decode(gm_props_read(rec["dir"]).get("motd", "")), "frames": list(rec.get("standby_frames") or []), "running": gm_running(rec)}


GM_STANDBY = {}                                                   # Server-Kennung -> wartender Anschluss
GM_STANDBY_LOCK = threading.Lock()


def _mc_vi(n):
    out = b""
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out += bytes([b | 0x80])
        else:
            return out + bytes([b])


def _mc_pack(pid, payload=b""):
    body = _mc_vi(pid) + payload
    return _mc_vi(len(body)) + body


def _mc_str(t):
    b = t.encode("utf-8")
    return _mc_vi(len(b)) + b


class _McBuf:
    def __init__(self, data):
        self.d, self.p = data, 0

    def vi(self):
        n = 0
        for i in range(5):
            if self.p >= len(self.d):
                raise ValueError("zu kurz")
            b = self.d[self.p]
            self.p += 1
            n |= (b & 0x7F) << (7 * i)
            if not b & 0x80:
                return n
        raise ValueError("VarInt zu lang")

    def raw(self, n):
        if n < 0 or self.p + n > len(self.d):
            raise ValueError("zu kurz")
        b = self.d[self.p:self.p + n]
        self.p += n
        return b

    def string(self, mx=300):
        n = self.vi()
        if n > mx * 4:
            raise ValueError("Text zu lang")
        return self.raw(n).decode("utf-8", "replace")


def _mc_read_packet(conn):
    n = 0
    for i in range(3):
        b = conn.recv(1)
        if not b:
            raise ValueError("Verbindung zu")
        n |= (b[0] & 0x7F) << (7 * i)
        if not b[0] & 0x80:
            break
    else:
        raise ValueError("Paket zu lang")
    if n < 1 or n > 4096:
        raise ValueError("Paketgröße unzulässig")
    data = b""
    while len(data) < n:
        c = conn.recv(n - len(data))
        if not c:
            raise ValueError("Verbindung zu")
        data += c
    return _McBuf(data)


def gm_wake_json(rec):
    """Der Wecktext als farbiger Minecraft-Chattext."""
    est = int(rec.get("start_secs") or 60) + 10
    if est < 90:
        wait = f"{-(-est // 5) * 5} Sekunden"
    else:
        m = -(-est // 60)
        wait = "1 Minute" if m == 1 else f"{m} Minuten"
    t = time.strftime("%H:%M:%S", time.localtime(time.time() + est))
    return {"text": "💤 Der Server wacht gerade auf", "color": "gold", "bold": True, "extra": [
        {"text": "\n\nBitte in etwa ", "color": "gray", "bold": False}, {"text": wait, "color": "green", "bold": True}, {"text": " (ab ", "color": "gray", "bold": False},
        {"text": t + " Uhr", "color": "aqua", "bold": False}, {"text": ")\nnoch einmal verbinden.", "color": "gray", "bold": False}]}


def gm_standby_conn(sid, conn):
    """Ein Spieler klopft an, während der Server im Standby ist: Serverliste zeigen oder aufwecken."""
    try:
        conn.settimeout(5)
        p = _mc_read_packet(conn)
        if p.vi() != 0:
            return
        proto = p.vi()
        p.string()
        p.raw(2)
        state = p.vi()
        rec = gm_cfg()["servers"].get(sid)
        if not rec:
            return
        if state == 1:
            _mc_read_packet(conn)                                   # Status-Anfrage
            mx = 20
            try:
                mx = int(gm_props_read(rec["dir"]).get("max-players") or 20)
            except (ValueError, OSError):
                pass
            fr = [f for f in (rec.get("standby_frames") or []) if isinstance(f, str) and f.strip()]
            if fr:                                                  # eigene Animation: bei jeder Anfrage das nächste Bild
                desc = mc_components(fr[int(time.time() / 1.5) % len(fr)])
            else:
                desc = {"text": "💤 Der Server schläft. ", "color": "gray", "extra": [{"text": "Verbinde dich, dann wacht er auf.", "color": "green"}]}
            st_ = {"version": {"name": "Standby", "protocol": proto}, "players": {"max": mx, "online": 0, "sample": []}, "description": desc}
            ic_ = gm_icon_url(rec)
            if ic_:
                st_["favicon"] = ic_
            js = json.dumps(st_)
            conn.sendall(_mc_pack(0, _mc_str(js)))
            try:
                q = _mc_read_packet(conn)                           # Ping zurückschicken
                if q.vi() == 1:
                    conn.sendall(_mc_pack(1, q.raw(8)))
            except (ValueError, OSError):
                pass
        elif state in (2, 3):
            q = _mc_read_packet(conn)
            if q.vi() != 0:
                return
            name = q.string(16)
            if not re.fullmatch(r"[A-Za-z0-9_]{3,16}", name):
                return
            props = gm_props_read(rec["dir"])
            if props.get("white-list") == "true" and name.lower() not in [x["name"].lower() for x in gm_json_names(rec["dir"], "whitelist.json")]:
                msg = "Dieser Server schläft und weckt sich nur für Spieler auf der Whitelist."
                wake = False
            else:
                msg = gm_wake_json(rec)
                wake = True
            conn.sendall(_mc_pack(0, _mc_str(json.dumps(msg if isinstance(msg, dict) else {"text": msg, "color": "red"}))))
            conn.close()
            if wake:
                gm_standby_wake(sid, name)
    except (ValueError, OSError, UnicodeError):
        pass
    finally:
        try:
            conn.close()
        except OSError:
            pass


GM_SB_SLOTS = threading.BoundedSemaphore(32)              # so viele Anklopfende gleichzeitig; jeder hat höchstens 20 Sekunden


def gm_standby_guarded(sid, conn):
    def cut():
        try:
            conn.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
    timer = threading.Timer(20, cut)
    timer.daemon = True
    timer.start()
    try:
        gm_standby_conn(sid, conn)
    finally:
        timer.cancel()
        GM_SB_SLOTS.release()


def gm_standby_loop(sid, ent):
    srv = ent["sock"]
    while not ent["stop"].is_set():
        try:
            conn, addr = srv.accept()
        except socket.timeout:
            continue
        except OSError:
            break
        if not GM_SB_SLOTS.acquire(blocking=False):
            conn.close()
            continue
        threading.Thread(target=gm_standby_guarded, args=(sid, conn), daemon=True).start()


def gm_standby_open(rec):
    """Hält den Minecraft-Anschluss besetzt, solange der Server im Standby ist."""
    with GM_STANDBY_LOCK:
        if rec["id"] in GM_STANDBY:
            return True
        try:
            port = int(gm_props_read(rec["dir"]).get("server-port") or rec.get("port") or 25565)
        except ValueError:
            port = 25565
        srv = socket.socket()
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            srv.bind(("0.0.0.0", port))
            srv.listen(16)
        except OSError:
            srv.close()
            return False
        srv.settimeout(1.0)
        ent = {"sock": srv, "stop": threading.Event(), "port": port}
        ent["thread"] = threading.Thread(target=gm_standby_loop, args=(rec["id"], ent), daemon=True)
        GM_STANDBY[rec["id"]] = ent
    ent["thread"].start()
    return True


def gm_standby_close(sid):
    with GM_STANDBY_LOCK:
        ent = GM_STANDBY.pop(sid, None)
    if ent:
        ent["stop"].set()
        try:
            ent["sock"].shutdown(socket.SHUT_RDWR)                   # weckt das wartende accept(); sonst bleibt der Anschluss noch bis zu einer Sekunde belegt
        except OSError:
            pass
        try:
            ent["sock"].close()
        except OSError:
            pass
        th = ent.get("thread")
        if th and th is not threading.current_thread():
            th.join(3)


def gm_standby_wake(sid, name):
    rec = gm_cfg()["servers"].get(sid)
    if not rec or sid in GM_JOBS or gm_running(rec):
        return
    gm_standby_close(sid)
    rec["standby"] = False
    gm_rec_save(sid, rec)
    GM_JOBS[sid] = {"phase": "starting", "pct": None}
    notify("game", f"▶️ Server „{rec['name']}“ wacht auf, weil {name} verbinden wollte.", key="gm-wake" + sid, min_gap=60)

    def work():
        try:
            try:
                gm_start(rec, who="auto")
            except ApiError as e:
                if "belegt" not in e.msg:
                    raise
                time.sleep(4)                                       # der Anschluss wird gerade erst frei: noch einmal versuchen
                gm_start(rec, who="auto")
        except ApiError as e:
            rec["err"] = e.msg
            gm_rec_save(sid, rec)
            audit("system", f"Spiele: „{rec['name']}“ ließ sich nicht aufwecken: {e.msg}")
        finally:
            GM_JOBS.pop(sid, None)
    threading.Thread(target=work, daemon=True).start()


def gm_standby_enter(rec):
    """Server beenden (Welt wird gespeichert) und dann auf Spieler warten."""
    sid = rec["id"]
    GM_JOBS[sid] = {"phase": "stopping", "pct": None}
    try:
        rec["standby"] = True
        gm_rec_save(sid, rec)
        gm_stop(rec, who="auto")
        rec["standby"] = True                                       # gm_stop setzt nur "want"
        gm_rec_save(sid, rec)
        if not gm_standby_open(rec):
            rec["standby"] = False
            rec["err"] = "Standby ging nicht: Der Anschluss ist belegt."
            gm_rec_save(sid, rec)
        else:
            audit("system", f"Spiele: „{rec['name']}“ ist leer und schläft jetzt (Standby)")
            notify("game", f"💤 Server „{rec['name']}“ schläft (niemand online). Er wacht auf, sobald jemand verbindet.", key="gm-sb" + sid, min_gap=300)
    finally:
        GM_JOBS.pop(sid, None)


def gm_standby_step(rec, rt, now):
    if not rec.get("standby_on") or not rt.get("ready"):
        rt.pop("empty2", None)
        return
    if rt.get("players"):
        rt.pop("empty2", None)
        return
    rt.setdefault("empty2", now)
    if now - rt["empty2"] >= max(1, int(rec.get("standby_min") or 10)) * 60 and rec["id"] not in GM_JOBS:
        rt.pop("empty2", None)
        threading.Thread(target=lambda: _gm_try(lambda: gm_standby_enter(rec)), daemon=True).start()


def gm_poll_tps(rec, rt, now):
    """Alle 30 Sekunden den Server nach seiner Geschwindigkeit fragen (Paper/Purpur: tps, Vanilla/Fabric: tick query)."""
    cmd = {"paper": "tps", "purpur": "tps", "vanilla": "tick query", "fabric": "tick query"}.get(rec.get("kind"))
    if not cmd or not rt.get("ready") or now - rt.get("last_tps", 0) < 30:
        return False
    rt["last_tps"] = now
    threading.Thread(target=lambda: _gm_try(lambda: gm_send(rec, cmd)), daemon=True).start()
    return True


def gm_spar_set(rec, pct):
    """Prozessor-Grenze des laufenden Servers ändern (systemd, ohne Neustart). pct = 0: Grenze aufheben."""
    if not gm_tools()["systemd_run"]:
        return False
    rc, out, err = run(["systemctl", "set-property", "--runtime", gm_unit(rec), "CPUQuota=" + (f"{int(pct)}%" if pct else "")], timeout=20)
    return rc == 0


def gm_spar_step(rec, rt, now):
    """Sparmodus: ist eine Weile niemand online, bekommt der Server weniger Prozessorzeit; sobald jemand beitritt, wieder normal."""
    if not rec.get("spar_on") or not rt.get("ready"):
        if rt.get("spar_active") and gm_spar_set(rec, int(rec.get("cpu_pct") or 0)):
            rt["spar_active"] = False
        rt.pop("empty_since", None)
        return
    if rt.get("players"):
        rt.pop("empty_since", None)
        if rt.get("spar_active") and gm_spar_set(rec, int(rec.get("cpu_pct") or 0)):
            rt["spar_active"] = False
        return
    rt.setdefault("empty_since", now)
    if not rt.get("spar_active") and now - rt["empty_since"] >= max(1, int(rec.get("spar_min") or 5)) * 60:
        if gm_spar_set(rec, int(rec.get("spar_pct") or 100)):
            rt["spar_active"] = True
            audit("system", f"Spiele: „{rec['name']}“ ist leer: Sparmodus an (Prozessor auf {int(rec.get('spar_pct') or 100)} % begrenzt)")


def gm_watch_once(state):
    """Ein Durchlauf des Wächters: Abstürze erkennen und neu starten, Spieler verfolgen, geplante Sicherungen, alte Uploads wegräumen."""
    c = gm_cfg()
    if not c["enabled"]:
        return
    now = time.time()
    for sid, r in list(c["servers"].items()):
        if r.get("phase") != "ready" or sid in GM_JOBS:
            continue
        running = gm_running(r)
        rt = GM_RUNTIME.setdefault(sid, {"players": set(), "pos": 0, "ready": False})
        if running:
            try:
                if os.path.getsize(gm_screen_log_path(r)) > 30 * 1024 * 1024:
                    os.truncate(gm_screen_log_path(r), 0)
            except OSError:
                pass
            gm_track(r)
            gm_spar_step(r, rt, now)
            gm_standby_step(r, rt, now)
            gm_poll_tps(r, rt, now)
            if rt.get("ready"):
                rt["seen_ready"] = True
                if now - rt.get("last_list", 0) > 45:                  # alle 45 Sekunden nachfragen, wer online ist (auch wenn Plugins die Beitritts-Meldung ändern oder ein Tunnel davor liegt)
                    rt["last_list"] = now
                    threading.Thread(target=lambda rr=r: _gm_try(lambda: gm_send(rr, "list")), daemon=True).start()
            for nm in rt.pop("join_new", []):
                if rt.get("ready"):
                    notify("game_join", f"🎮 {nm} ist „{r['name']}“ beigetreten.", key=f"gj{sid}{nm}", min_gap=120)
        else:
            rt["seen_ready"] = False
            if r.get("standby"):
                if r["id"] not in GM_STANDBY and r.get("standby_on") and not gm_standby_open(r):
                    r["standby"] = False
                    gm_rec_save(sid, r)
                continue
            if state.get("first") and r.get("autostart") and not r.get("want"):
                try:
                    gm_start(r, who="auto")
                except ApiError as e:
                    r["err"] = e.msg
                    gm_rec_save(sid, r)
                    notify("game", f"❌ Server „{r['name']}“ ließ sich nicht starten: {e.msg[:120]}", key="gm-st" + sid)
            elif r.get("want"):
                gm_track(r)
                if rt.get("stopped_clean") or "]: Stopping server" in _read(gm_log_path(r))[-2000:]:
                    r["want"] = False                                  # im Spiel mit /stop beendet: gewollt, kein Absturz
                    gm_rec_save(sid, r)
                elif r.get("autorestart") is not False and not r.get("gave_up"):
                    r["err"] = gm_why(r)[:200]
                    tries = [t for t in rt.get("restarts", []) if now - t < 600]
                    if len(tries) >= 3:
                        r["gave_up"] = True
                        gm_rec_save(sid, r)
                        notify("game", f"🔴 Server „{r['name']}“ ist abgestürzt und startet nicht wieder. Bitte nachsehen.", key="gm-dead" + sid)
                    else:
                        rt["restarts"] = tries + [now]
                        notify("game", f"⚠️ Server „{r['name']}“ ist abgestürzt und wird neu gestartet.", key="gm-crash" + sid, min_gap=60)
                        try:
                            gm_start(r, who="auto")
                        except ApiError as e:
                            r["err"] = e.msg
                            gm_rec_save(sid, r)
                elif not r.get("gave_up"):
                    r["gave_up"] = True
                    gm_rec_save(sid, r)
                    notify("game", f"🔴 Server „{r['name']}“ ist abgestürzt.", key="gm-dead" + sid)
        hrs = int(r.get("backup_hours") or 0)
        if hrs and sid not in GM_JOBS and now - (r.get("last_backup") or 0) >= hrs * 3600:
            GM_JOBS[sid] = {"phase": "backup", "pct": 5}
            threading.Thread(target=lambda rr=r: _gm_try(lambda: gm_backup_create(rr, "auto", job=True)), daemon=True).start()
    state["first"] = False
    if now - state.get("last_clean", 0.0) > 3600:
        state["last_clean"] = now
        for r_ in list(c["servers"].values()):
            try:
                if r_.get("phase") == "ready" and os.path.isdir(gm_backup_dir(r_)):
                    gm_backup_prune(r_)
            except (OSError, ApiError):
                pass
        try:
            for fn in os.listdir(GM_UPLOADS):
                p_ = os.path.join(GM_UPLOADS, fn)
                if now - os.path.getmtime(p_) > 86400:
                    os.remove(p_)
        except OSError:
            pass


def gm_watcher():
    time.sleep(int(os.environ.get("SERVERPANEL_GM_DELAY", "30")))
    state = {"first": True, "last_clean": 0.0}
    while True:
        try:
            gm_watch_once(state)
        except Exception as e:
            audit("system", f"Spiele-Wächter: {type(e).__name__}: {e}")
        time.sleep(10)


