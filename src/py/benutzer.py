# Datei: py/benutzer.py
# Benutzer und Gruppen: Linux-Benutzer anlegen, ändern, sperren, löschen; Gruppen und sudo-Rechte.

# ---------------------------------------------------------------- Benutzer & Gruppen
USER_RE = re.compile(r"[a-z_][a-z0-9_-]{0,31}")


def _human_users(all_=False):
    out = []
    shadow = read_shadow()
    groups = grp.getgrall()
    by_gid = {g.gr_gid: g.gr_name for g in groups}
    for p in sorted(pwd.getpwall(), key=lambda x: x.pw_uid):
        human = p.pw_uid == 0 or (1000 <= p.pw_uid < 60000)
        if not human and not all_:
            continue
        mem = sorted({g.gr_name for g in groups if p.pw_name in g.gr_mem})
        prim = by_gid.get(p.pw_gid, str(p.pw_gid))
        h = (shadow.get(p.pw_name) or ["", ""])[1]
        out.append({"name": p.pw_name, "uid": p.pw_uid, "gid": p.pw_gid, "home": p.pw_dir, "shell": p.pw_shell,
                    "comment": p.pw_gecos.split(",")[0], "primary": prim, "groups": mem,
                    "sudo": p.pw_uid == 0 or "sudo" in mem, "locked": bool(h) and h[0] in "!*",
                    "nopass": h == "", "can_login": not p.pw_shell.endswith(("nologin", "false")), "system": not human})
    return out


def api_users(req):
    gl = [{"name": g.gr_name, "gid": g.gr_gid, "members": list(g.gr_mem), "system": g.gr_gid < 1000 and g.gr_gid != 0}
          for g in sorted(grp.getgrall(), key=lambda x: x.gr_gid)]
    return {"users": _human_users(req.q1("all") == "1"), "groups": gl, "me": req.user, "panel": panel_access_cfg(),
            "shells": [s for s in _read("/etc/shells").split() if s.startswith("/") and "nologin" not in s]}


def _check_name(name):
    if not USER_RE.fullmatch(name or ""):
        raise ApiError("Benutzername: nur Kleinbuchstaben, Ziffern, _ und -, höchstens 32 Zeichen, beginnt mit Buchstabe.")


def _check_pw(pw):
    if not isinstance(pw, str) or len(pw) < 6:
        raise ApiError("Das Passwort muss mindestens 6 Zeichen lang sein.")
    if len(pw) > 200 or any(ord(c) < 32 for c in pw):
        raise ApiError("Das Passwort enthält ungültige Zeichen.")


def _get_user(name):
    _check_name(name)
    if name in nas_user_names():
        raise ApiError(f"„{name}“ ist ein NAS-Benutzer. Der wird auf der Seite NAS verwaltet.")
    try:
        return pwd.getpwnam(name)
    except KeyError:
        raise ApiError(f"Benutzer {name} gibt es nicht.", 404)


def _admin_count(excluding=None):
    n = 0
    for u in _human_users():
        if u["name"] != excluding and u["sudo"] and not u["locked"] and u["can_login"]:
            n += 1
    return n


def _set_password(name, pw):
    need(["chpasswd"], f"{name}:{pw}\n")


def api_user_create(req):
    b = req.body
    name, pw = str(b.get("name") or ""), b.get("password", "")
    _check_name(name)
    _check_pw(pw)
    try:
        pwd.getpwnam(name)
        raise ApiError(f"Den Benutzer {name} gibt es schon.")
    except KeyError:
        pass
    shell = b.get("shell") or "/bin/bash"
    if shell not in _read("/etc/shells").split():
        raise ApiError("Ungültige Shell.")
    sudo = bool(b.get("sudo"))
    if sudo:
        try:
            grp.getgrnam("sudo")
        except KeyError:
            raise ApiError("Die Gruppe 'sudo' gibt es nicht. Installiere zuerst das Paket sudo (apt install sudo).")
    cmd = ["useradd", "-m", "-s", shell]
    if b.get("comment"):
        cmd += ["-c", re.sub(r"[^\w .,@-]", "", str(b["comment"]))[:60]]
    need(cmd + [name])
    try:
        _set_password(name, pw)
        if sudo:
            need(["usermod", "-aG", "sudo", name])
    except ApiError:
        run(["userdel", "-r", name])
        raise
    audit(req.user, f"Benutzer {name} angelegt" + (" (Administrator)" if sudo else ""))
    return {"ok": True}


def api_user_password(req):
    name, pw = str(req.body.get("name") or ""), req.body.get("password", "")
    _get_user(name)
    _check_pw(pw)
    _set_password(name, pw)
    if name == req.user:                                      # die eigene, laufende Anmeldung bleibt; alle anderen dieses Kontos enden
        with _sess_lock:
            s = SESSIONS.get((getattr(req, "sess", None) or {}).get("tok"))
            if s:
                s["mark"] = account_mark(name)
    audit(req.user, f"Passwort von {name} geändert")
    return {"ok": True}


def api_user_sudo(req):
    name, on = str(req.body.get("name") or ""), bool(req.body.get("on"))
    u = _get_user(name)
    if u.pw_uid == 0:
        raise ApiError("root ist immer Administrator.")
    if not on:
        if name == req.user:
            raise ApiError("Du kannst dir die Administrator-Rechte nicht selbst wegnehmen (sonst sperrst du dich aus).")
        if _admin_count(excluding=name) < 1:
            raise ApiError("Es muss mindestens ein Administrator übrig bleiben.")
        need(["gpasswd", "-d", name, "sudo"])
    else:
        try:
            grp.getgrnam("sudo")
        except KeyError:
            raise ApiError("Die Gruppe 'sudo' gibt es nicht. Installiere zuerst das Paket sudo (apt install sudo).")
        need(["usermod", "-aG", "sudo", name])
    audit(req.user, f"Administrator-Rechte für {name}: {'AN' if on else 'AUS'}")
    return {"ok": True}


def api_user_lock(req):
    name, lock = str(req.body.get("name") or ""), bool(req.body.get("lock"))
    u = _get_user(name)
    if lock:
        if name == req.user:
            raise ApiError("Du kannst dich nicht selbst sperren.")
        if u.pw_uid == 0:
            raise ApiError("root wird hier nicht gesperrt.")
        if "sudo" in user_groups(name) and _admin_count(excluding=name) < 1:
            raise ApiError("Es muss mindestens ein Administrator übrig bleiben.")
        need(["usermod", "-L", name])
    else:
        need(["usermod", "-U", name])
    audit(req.user, f"Benutzer {name} {'gesperrt' if lock else 'entsperrt'}")
    return {"ok": True}


def api_user_delete(req):
    name = str(req.body.get("name") or "")
    u = _get_user(name)
    if u.pw_uid == 0 or name == req.user:
        raise ApiError("Diesen Benutzer kannst du nicht löschen.")
    if u.pw_uid < 1000:
        raise ApiError("Systembenutzer werden hier nicht gelöscht.")
    if "sudo" in user_groups(name) and _admin_count(excluding=name) < 1:
        raise ApiError("Es muss mindestens ein Administrator übrig bleiben.")
    cmd = ["userdel"] + (["-r"] if req.body.get("remove_home") else []) + [name]
    rc, out, err = run(cmd)
    if rc not in (0, 12):                          # 12 = Home konnte nicht (ganz) entfernt werden
        raise ApiError((err or out).strip() or "Löschen fehlgeschlagen")
    audit(req.user, f"Benutzer {name} gelöscht" + (" (mit Home-Ordner)" if req.body.get("remove_home") else ""))
    return {"ok": True}


def api_user_groups(req):
    name, want = str(req.body.get("name") or ""), req.body.get("groups", [])
    u = _get_user(name)
    if not isinstance(want, list):
        raise ApiError("Ungültige Gruppenliste.")
    existing = {g.gr_name: g for g in grp.getgrall()}
    prim = grp.getgrgid(u.pw_gid).gr_name if u.pw_gid in {g.gr_gid for g in existing.values()} else None
    want = sorted({str(g) for g in want} - {prim})
    for g in want:
        if g not in existing:
            raise ApiError(f"Die Gruppe {g} gibt es nicht.")
    if name == req.user and "sudo" in user_groups(name) and "sudo" not in want and u.pw_uid != 0:
        raise ApiError("Du kannst dir die Gruppe 'sudo' nicht selbst wegnehmen.")
    if "sudo" in user_groups(name) and "sudo" not in want and u.pw_uid != 0 and _admin_count(excluding=name) < 1:
        raise ApiError("Es muss mindestens ein Administrator übrig bleiben.")
    need(["usermod", "-G", ",".join(want), name])
    audit(req.user, f"Gruppen von {name}: {', '.join(want) or '(keine)'}")
    return {"ok": True}


def api_group_create(req):
    name = str(req.body.get("name") or "")
    if not USER_RE.fullmatch(name or ""):
        raise ApiError("Gruppenname: nur Kleinbuchstaben, Ziffern, _ und -.")
    need(["groupadd", name])
    audit(req.user, f"Gruppe {name} angelegt")
    return {"ok": True}


def api_group_delete(req):
    name = str(req.body.get("name") or "")
    try:
        g = grp.getgrnam(name)
    except KeyError:
        raise ApiError("Diese Gruppe gibt es nicht.", 404)
    if g.gr_gid < 1000:
        raise ApiError("Systemgruppen werden hier nicht gelöscht.")
    need(["groupdel", name])
    audit(req.user, f"Gruppe {name} gelöscht")
    return {"ok": True}


