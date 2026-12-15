# Datei: py/spiele/steuern.py
# Spiele-Server: Aktionen (Start, Stopp …), Befehle, Protokoll, Aktualisieren und Löschen.

# ---------------------------------------------------------------- Server steuern, ändern, aktualisieren, löschen
def api_games_action(req):
    gm_need_enabled()
    b = req.body
    rec = gm_rec(str(b.get("id") or ""))
    act = b.get("action")
    if rec.get("phase", "ready") != "ready":
        raise ApiError("Der Server ist noch nicht fertig eingerichtet.")
    if rec["id"] in GM_JOBS:
        raise ApiError("Es läuft gerade schon etwas bei diesem Server.")
    if act not in ("start", "stop", "restart", "kill"):
        raise ApiError("Ungültige Aktion.")
    if act == "start" and gm_running(rec):
        raise ApiError("Der Server läuft schon.")
    if act == "stop" and not gm_running(rec):
        if rec.get("standby"):                                       # schläft: „Stoppen“ heißt, dass er aus bleibt und nicht mehr von selbst aufwacht
            rec["standby"] = False
            gm_standby_close(rec["id"])
            gm_rec_save(rec["id"], rec)
            audit(req.user, f"Spiele: Standby von „{rec['name']}“ beendet")
            return {"ok": True}
        raise ApiError("Der Server läuft nicht.")
    if act in ("start", "restart") and rec.get("game", "minecraft") == "minecraft":
        ep = os.path.join(rec["dir"], "eula.txt")
        if "eula=true" not in _read(ep).replace(" ", "").lower():
            if b.get("eula") is not True:
                raise ApiError("Die Minecraft-EULA ist noch nicht angenommen.")
            pw_, _ = gm_user_info()
            with gm_open_new(rec["dir"], ep, "w", (pw_.pw_uid, pw_.pw_gid) if pw_ else None) as f_:
                f_.write("# Vom ServerPanel angelegt: die Minecraft-EULA (https://aka.ms/MinecraftEULA) wurde zugestimmt.\neula=true\n")
            audit(req.user, f"Spiele: Minecraft-EULA für „{rec['name']}“ akzeptiert")
    GM_JOBS[rec["id"]] = {"phase": {"start": "starting", "stop": "stopping", "restart": "restarting", "kill": "stopping"}[act], "pct": None}
    who = req.user

    def work():
        try:
            if act in ("stop", "restart", "kill"):
                rec["standby"] = False
                gm_standby_close(rec["id"])
                if act == "kill":
                    rec["want"] = False
                    gm_rec_save(rec["id"], rec)
                    for pid, n in gm_procs(rec):
                        try:
                            os.kill(pid, signal.SIGKILL)
                        except OSError:
                            pass
                    if gm_tools()["systemd_run"]:
                        run(["systemctl", "stop", gm_unit(rec)], timeout=60)
                else:
                    gm_stop(rec, who=who)
            if act in ("start", "restart"):
                GM_RUNTIME.setdefault(rec["id"], {})["stopped_clean"] = False
                rec["gave_up"] = False
                gm_start(rec, who=who)
        except ApiError as e:
            rec["err"] = e.msg
            gm_rec_save(rec["id"], rec)
            GM_RUNTIME.setdefault(rec["id"], {})["last_err"] = e.msg
            audit("system", f"Spiele: „{rec['name']}“: {e.msg}")
        finally:
            GM_JOBS.pop(rec["id"], None)
    threading.Thread(target=work, daemon=True).start()
    return {"ok": True}


def api_games_cmd(req):
    gm_need_enabled()
    rec = gm_rec(str(req.body.get("id") or ""))
    cmd = str(req.body.get("cmd") or "").strip().lstrip("/")
    if not cmd or len(cmd) > 250 or re.search(r"[\r\n\0\x1b]", cmd):
        raise ApiError("Der Befehl muss eine einzelne Zeile sein (höchstens 250 Zeichen).")
    gm_send(rec, cmd)
    audit(req.user, f"Spiele: „{rec['name']}“ Konsole: {cmd[:60]}")
    return {"ok": True}


def api_games_log(req):
    gm_need_enabled()
    rec = gm_rec(req.q1("id") or "")
    try:
        frm = int(req.q1("from") or -1)
    except ValueError:
        frm = -1
    txt, pos, size = gm_log_read(rec, frm)
    return {"text": txt, "pos": pos, "size": size, "running": gm_running(rec)}


def api_games_edit(req):
    gm_need_enabled()
    b = req.body
    rec = gm_rec(str(b.get("id") or ""))
    if rec["id"] in GM_JOBS:
        raise ApiError("Es läuft gerade schon etwas bei diesem Server.")
    run_ = gm_running(rec)
    if "name" in b:
        n = str(b["name"]).strip()
        if not n or len(n) > 40 or any(ord(c) < 32 for c in n):
            raise ApiError("Bitte einen Namen mit höchstens 40 Zeichen eingeben.")
        rec["name"] = n
    if "ram_mb" in b:
        try:
            ram = int(b["ram_mb"])
        except (TypeError, ValueError):
            raise ApiError("Der Arbeitsspeicher muss eine Zahl sein.")
        top = max(1024, gm_total_ram_mb() - 1536)
        if not 512 <= ram <= top:
            raise ApiError(f"Der Arbeitsspeicher muss zwischen 512 und {top} MB liegen.")
        if run_ and ram != rec.get("ram_mb"):
            raise ApiError("Stoppe den Server, um den Arbeitsspeicher zu ändern.")
        rec["ram_mb"] = ram
    if "port" in b:
        port = gm_port_check(b["port"], ignore=rec["id"])
        if run_ and port != rec.get("port"):
            raise ApiError("Stoppe den Server, um den Port zu ändern.")
        rec["port"] = port
        pw, _ = gm_user_info()
        gm_props_write(rec["dir"], {"server-port": str(port)}, pw.pw_uid if pw else None, pw.pw_gid if pw else None)
    for k in ("autostart", "autorestart"):
        if k in b:
            rec[k] = bool(b[k])
    if "backup_hours" in b:
        try:
            h_ = int(b["backup_hours"])
        except (TypeError, ValueError):
            raise ApiError("Ungültiger Wert.")
        if not 0 <= h_ <= 720:
            raise ApiError("Der Abstand muss zwischen 0 (aus) und 720 Stunden liegen.")
        rec["backup_hours"] = h_
    if "backup_days" in b:
        try:
            bd_ = int(b["backup_days"])
        except (TypeError, ValueError):
            raise ApiError("Ungültiger Wert.")
        if not 0 <= bd_ <= 3650:
            raise ApiError("Die Tage müssen zwischen 0 (nie löschen) und 3650 liegen.")
        rec["backup_days"] = bd_
    if "backup_keep" in b:
        try:
            k_ = int(b["backup_keep"])
        except (TypeError, ValueError):
            raise ApiError("Ungültiger Wert.")
        if not 1 <= k_ <= 50:
            raise ApiError("Es können 1 bis 50 Sicherungen aufgehoben werden.")
        rec["backup_keep"] = k_
    if "standby_on" in b:
        rec["standby_on"] = bool(b["standby_on"])
        if not rec["standby_on"]:
            rec["standby"] = False
            gm_standby_close(rec["id"])
    if "standby_min" in b:
        try:
            sm_ = int(b["standby_min"])
        except (TypeError, ValueError):
            raise ApiError("Ungültiger Wert.")
        if not 1 <= sm_ <= 1440:
            raise ApiError("Die Wartezeit muss zwischen 1 und 1440 Minuten liegen.")
        rec["standby_min"] = sm_
    if "spar_on" in b:
        rec["spar_on"] = bool(b["spar_on"])
    for k_, lo_, hi_, nm_ in (("spar_min", 1, 240, "Die Wartezeit"), ("spar_pct", 10, 3200, "Die Prozessor-Grenze im Sparmodus")):
        if k_ in b:
            try:
                v_ = int(b[k_])
            except (TypeError, ValueError):
                raise ApiError("Ungültiger Wert.")
            if not lo_ <= v_ <= hi_:
                raise ApiError(f"{nm_} muss zwischen {lo_} und {hi_} liegen.")
            rec[k_] = v_
    if "cpu_pct" in b:
        try:
            c_ = int(b["cpu_pct"])
        except (TypeError, ValueError):
            raise ApiError("Ungültiger Wert.")
        if not 0 <= c_ <= 3200:
            raise ApiError("Die Prozessor-Grenze muss zwischen 0 (keine) und 3200 Prozent liegen (100 = ein Kern).")
        rec["cpu_pct"] = c_
    gm_rec_save(rec["id"], rec)
    audit(req.user, f"Spiele: Server „{rec['name']}“ geändert")
    return {"ok": True}


def gm_ver_key(v):
    return [int(x) if x.isdigit() else 0 for x in re.split(r"[.\-]", v or "")]


def api_games_update(req):
    gm_need_enabled()
    b = req.body
    rec = gm_rec(str(b.get("id") or ""))
    version = str(b.get("version") or "")
    if rec.get("kind") not in ("paper", "purpur", "vanilla", "fabric"):
        raise ApiError("Bei diesem Server geht das nur von Hand (Datei austauschen).")
    kind = str(b.get("kind") or rec["kind"])
    if kind not in ("paper", "purpur", "vanilla", "fabric"):
        raise ApiError("Diese Art gibt es nicht.")
    switching = kind != rec["kind"]
    if switching and "fabric" in (kind, rec["kind"]) and b.get("ack_incompat") is not True:
        raise ApiError("Fabric nutzt Mods, Paper und Purpur nutzen Plugins: Plugins und Mods passen nicht zueinander. Bestätige ausdrücklich, dass du das willst (die alten Dateien bleiben liegen, laufen aber nicht mehr).")
    if not GM_VER_RE.match(version):
        raise ApiError("Bitte eine Version wählen.")
    if gm_running(rec):
        raise ApiError("Stoppe den Server, bevor du die Version änderst.")
    if rec["id"] in GM_JOBS:
        raise ApiError("Es läuft gerade schon etwas bei diesem Server.")
    if gm_ver_key(version) < gm_ver_key(rec.get("version")) and b.get("downgrade") is not True:
        raise ApiError("Das ist eine ältere Version. Welten, die in einer neueren Version gespielt wurden, lassen sich oft nicht mehr laden. Bestätige das ausdrücklich.")
    GM_JOBS[rec["id"]] = {"phase": "updating", "pct": 5}
    pw, _ = gm_user_info()

    def work():
        try:
            gm_backup_create(rec, "vor-update", job=False, allow_empty=True)
            GM_JOBS[rec["id"]]["pct"] = 40
            old_name = rec.get("jar") or "server.jar"
            new_name = f"{kind}-{version}.jar" if switching else old_name
            dest = os.path.join(rec["dir"], new_name)
            gm_download_jar(kind, version, dest + ".new")
            os.replace(dest + ".new", dest)
            if pw:
                os.chown(dest, pw.pw_uid, pw.pw_gid, follow_symlinks=False)
            if switching and new_name != old_name and os.path.exists(os.path.join(rec["dir"], old_name)):
                od = gm_subdir(rec["dir"], ".sp-old", (pw.pw_uid, pw.pw_gid) if pw else None)
                os.replace(os.path.join(rec["dir"], old_name), os.path.join(od, old_name))
            was = rec["kind"]
            rec["kind"], rec["jar"], rec["version"] = kind, new_name, version
            rec.pop("err", None)
            gm_rec_save(rec["id"], rec)
            audit("system", f"Spiele: „{rec['name']}“ " + (f"von {GM_KINDS[was]} auf {GM_KINDS[kind]} {version} gewechselt" if switching else f"auf {version} aktualisiert"))
        except (ApiError, OSError) as e:
            rec["err"] = (e.msg if isinstance(e, ApiError) else str(e))[:200]
            gm_rec_save(rec["id"], rec)
        finally:
            GM_JOBS.pop(rec["id"], None)
    threading.Thread(target=work, daemon=True).start()
    return {"ok": True}


def api_games_delete(req):
    gm_need_enabled()
    b = req.body
    rec = gm_rec(str(b.get("id") or ""))
    if str(b.get("confirm") or "").strip() != rec["name"]:
        raise ApiError("Zur Sicherheit musst du den Namen des Servers genau eintippen.")
    if rec["id"] in GM_JOBS:
        raise ApiError("Es läuft gerade schon etwas bei diesem Server.")
    gm_standby_close(rec["id"])
    if gm_running(rec):
        gm_stop(rec)
    root = os.path.realpath(gm_cfg()["root"])
    removed = False
    if b.get("files") is True and rec.get("owned") and os.path.realpath(rec["dir"]).startswith(root + os.sep):
        shutil.rmtree(rec["dir"], ignore_errors=True)
        removed = True
    if b.get("backups") is True:
        shutil.rmtree(os.path.join(root, "_backups", rec["id"]), ignore_errors=True)
    with cfg_lock:
        c = dict(CFG.get("games") or {})
        sv = dict(c.get("servers") or {})
        sv.pop(rec["id"], None)
        c["servers"] = sv
        CFG["games"] = c
        save_config()
    GM_RUNTIME.pop(rec["id"], None)
    audit(req.user, f"Spiele: Server „{rec['name']}“ entfernt{' (Dateien gelöscht)' if removed else ''}")
    return {"ok": True, "files_removed": removed}


