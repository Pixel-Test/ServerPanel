# Datei: py/benutzer_sicherheit.py
# Benutzer, Sicherheit: Passwort-Ablauf, Konto-Ablauf, letzte Anmeldung, SSH-Schlüssel, Zugang zum ServerPanel, Gruppenmitglieder.

SSH_KEY_RE = re.compile(r"^(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp(?:256|384|521)|sk-ssh-ed25519@openssh\.com) ([A-Za-z0-9+/]{20,3000}={0,2})(?: ([^\x00-\x1f]{0,80}))?$")


def panel_access_cfg():
    with cfg_lock:
        c = dict(CFG.get("panel_access") or {})
    return {"admins_only": bool(c.get("admins_only")), "deny": sorted({str(x) for x in (c.get("deny") or [])})}


def panel_access_save(**kw):
    with cfg_lock:
        c = dict(CFG.get("panel_access") or {})
        c.update(kw)
        CFG["panel_access"] = c
        save_config()


def panel_denied(name):
    """Warum darf dieser Benutzer das ServerPanel nicht benutzen? -> Text oder ""."""
    c = panel_access_cfg()
    if name in c["deny"]:
        return "Dieser Benutzer darf das ServerPanel nicht benutzen (vom Administrator gesperrt)."
    if c["admins_only"] and not is_admin(name):
        return "Im ServerPanel dürfen sich nur Administratoren anmelden."
    return ""


def ssh_fp(blob_b64):
    try:
        raw = base64.b64decode(blob_b64, validate=True)
    except ValueError:
        return ""
    return "SHA256:" + base64.b64encode(hashlib.sha256(raw).digest()).decode().rstrip("=")


def ssh_parse(lines):
    keys = []
    for ln in lines:
        m = SSH_KEY_RE.match(ln.strip())
        if m:
            keys.append({"type": m.group(1).replace("ssh-", "").replace("ecdsa-sha2-", "ecdsa-"), "fp": ssh_fp(m.group(2)), "comment": m.group(3) or "", "line": ln.strip()})
    return keys


def _ssh_open(u, create):
    """Öffnet ~/.ssh ohne Verknüpfungen zu folgen (der Benutzer darf dem Panel, das als root läuft, keinen fremden Ordner unterschieben)."""
    home = os.path.realpath(u.pw_dir)
    if not u.pw_dir.startswith("/") or home in ("/", "") or not os.path.isdir(home):
        raise ApiError("Der Benutzer hat keinen Home-Ordner.")
    hfd = os.open(home, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            return os.open(".ssh", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=hfd)
        except FileNotFoundError:
            if not create:
                return None
            os.mkdir(".ssh", 0o700, dir_fd=hfd)
            sfd = os.open(".ssh", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=hfd)
            os.fchown(sfd, u.pw_uid, u.pw_gid)
            return sfd
        except OSError:
            raise ApiError("Der Ordner .ssh ist eine Verknüpfung oder nicht lesbar. Das wird aus Sicherheitsgründen nicht angefasst.")
    finally:
        os.close(hfd)


def _ssh_read(sfd):
    try:
        fd = os.open("authorized_keys", os.O_RDONLY | os.O_NOFOLLOW, dir_fd=sfd)
    except FileNotFoundError:
        return []
    except OSError:
        raise ApiError("Die Datei authorized_keys ist eine Verknüpfung. Das wird aus Sicherheitsgründen nicht angefasst.")
    with os.fdopen(fd, "r", errors="replace") as f:
        return [ln.rstrip("\n") for ln in f.read(200000).splitlines()]


def _ssh_write(u, sfd, lines):
    tmp = "authorized_keys.sp-neu"
    try:
        os.unlink(tmp, dir_fd=sfd)
    except FileNotFoundError:
        pass
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=sfd)
    with os.fdopen(fd, "w") as f:
        os.fchown(f.fileno(), u.pw_uid, u.pw_gid)
        f.write("".join(x + "\n" for x in lines))
    os.rename(tmp, "authorized_keys", src_dir_fd=sfd, dst_dir_fd=sfd)


def _last_login(name):
    rc, out, _ = run(["lastlog", "-u", name], timeout=10)
    rows = [x for x in (out or "").splitlines()[1:] if x.strip()]
    if rc != 0 or not rows or "Never logged in" in rows[0] or "Nie" in rows[0][-12:]:
        return ""
    return " ".join(rows[0].split()[1:])[:80]


def api_user_sec(req):
    name = req.q1("name")
    u = _get_user(name)
    sh = read_shadow().get(name) or []
    day = int(time.time() // 86400)
    chg = int(sh[2]) if len(sh) > 2 and sh[2].isdigit() else None
    mx = int(sh[4]) if len(sh) > 4 and sh[4].isdigit() and int(sh[4]) < 99999 else 0
    exp = ""
    if len(sh) > 7 and sh[7].lstrip("-").isdigit() and int(sh[7]) >= 0:
        exp = time.strftime("%Y-%m-%d", time.gmtime(int(sh[7]) * 86400))
    keys, ssh_err = [], ""
    try:
        sfd = _ssh_open(u, False)
        if sfd is not None:
            try:
                keys = [{k: v for k, v in x.items() if k != "line"} for x in ssh_parse(_ssh_read(sfd))]
            finally:
                os.close(sfd)
    except ApiError as e:
        ssh_err = e.msg
    return {"name": name, "pw_age": (day - chg) if chg is not None else None, "pw_max": mx, "expire": exp, "last": _last_login(name), "keys": keys, "keys_err": ssh_err,
            "panel_ok": not panel_denied(name), "sshd_pw": None}


def api_user_policy(req):
    name = str(req.body.get("name") or "")
    u = _get_user(name)
    if u.pw_uid == 0 or name == req.user:
        raise ApiError("Für root und für dich selbst lässt sich das hier nicht ändern (sonst sperrst du dich aus).")
    mx = req.body.get("max_days", 0)
    exp = str(req.body.get("expire") or "")
    if not isinstance(mx, int) or isinstance(mx, bool) or not 0 <= mx <= 3650:
        raise ApiError("Das Passwort-Alter muss zwischen 0 (nie) und 3650 Tagen liegen.")
    if exp and not re.fullmatch(r"\d{4}-\d\d-\d\d", exp):
        raise ApiError("Das Datum muss so aussehen: 2027-01-31.")
    if exp:
        try:
            if time.mktime(time.strptime(exp, "%Y-%m-%d")) < time.time() - 86400:
                raise ApiError("Das Datum liegt in der Vergangenheit.")
        except ValueError:
            raise ApiError("Das ist kein gültiges Datum.")
    if "sudo" in user_groups(name) and exp and _admin_count(excluding=name) < 1:
        raise ApiError("Es muss mindestens ein Administrator ohne Ablaufdatum übrig bleiben.")
    need(["chage", "-M", str(mx or 99999), "-E", exp or "-1", name])
    audit(req.user, f"Benutzer {name}: Passwort-Alter {mx or 'unbegrenzt'}, Konto läuft ab: {exp or 'nie'}")
    return {"ok": True}


def api_user_key_add(req):
    name = str(req.body.get("name") or "")
    u = _get_user(name)
    if u.pw_uid < 1000 and u.pw_uid != 0:
        raise ApiError("Für Systembenutzer gibt es hier keine Schlüssel.")
    key = " ".join(str(req.body.get("key") or "").split())
    m = SSH_KEY_RE.match(key)
    if not m:
        raise ApiError("Das sieht nicht nach einem öffentlichen SSH-Schlüssel aus. Er beginnt mit ssh-ed25519 oder ssh-rsa und steht in der Datei .pub (nie den privaten Schlüssel einfügen).")
    try:
        blob = base64.b64decode(m.group(2), validate=True)
        tlen = int.from_bytes(blob[:4], "big")
        if blob[4:4 + tlen].decode("ascii") != m.group(1):
            raise ValueError
    except ValueError:
        raise ApiError("Der Schlüssel ist beschädigt (Text abgeschnitten?).")
    sfd = _ssh_open(u, True)
    try:
        lines = _ssh_read(sfd)
        fp = ssh_fp(m.group(2))
        if any(k["fp"] == fp for k in ssh_parse(lines)):
            raise ApiError("Dieser Schlüssel ist schon eingetragen.")
        if len(lines) >= 100:
            raise ApiError("Es sind höchstens 100 Schlüssel möglich.")
        _ssh_write(u, sfd, lines + [key])
    finally:
        os.close(sfd)
    audit(req.user, f"SSH-Schlüssel für {name} hinzugefügt ({fp})")
    return {"ok": True}


def api_user_key_del(req):
    name, fp = str(req.body.get("name") or ""), str(req.body.get("fp") or "")
    u = _get_user(name)
    sfd = _ssh_open(u, False)
    if sfd is None:
        raise ApiError("Es gibt keine Schlüssel.")
    try:
        lines = _ssh_read(sfd)
        keep = [ln for ln in lines if not any(k["fp"] == fp and k["line"] == ln.strip() for k in ssh_parse([ln]))]
        if len(keep) == len(lines):
            raise ApiError("Diesen Schlüssel gibt es nicht mehr.")
        _ssh_write(u, sfd, keep)
    finally:
        os.close(sfd)
    audit(req.user, f"SSH-Schlüssel von {name} entfernt ({fp})")
    return {"ok": True}


def api_user_panel(req):
    """Darf dieser Benutzer das ServerPanel benutzen? (Das Linux-Konto bleibt unberührt.)"""
    name, allow = str(req.body.get("name") or ""), bool(req.body.get("allow"))
    _get_user(name)
    if not allow and name == req.user:
        raise ApiError("Du kannst dir den Zugang nicht selbst wegnehmen.")
    deny = set(panel_access_cfg()["deny"])
    deny.discard(name) if allow else deny.add(name)
    panel_access_save(deny=sorted(deny))
    if not allow:
        with _sess_lock:
            for t in [t for t, v in SESSIONS.items() if v["user"] == name]:
                SESSIONS.pop(t, None)
    audit(req.user, f"Benutzer {name}: Zugang zum ServerPanel {'erlaubt' if allow else 'gesperrt'}")
    return {"ok": True}


def api_panel_admins_only(req):
    on = bool(req.body.get("on"))
    panel_access_save(admins_only=on)
    if on:
        with _sess_lock:
            for t in [t for t, v in SESSIONS.items() if not v.get("admin")]:
                SESSIONS.pop(t, None)
    audit(req.user, "ServerPanel: " + ("nur noch Administratoren dürfen sich anmelden" if on else "alle Benutzer dürfen sich anmelden"))
    return {"ok": True}


def api_group_members(req):
    name = str(req.body.get("name") or "")
    mem = req.body.get("members", [])
    try:
        g = grp.getgrnam(name)
    except KeyError:
        raise ApiError("Diese Gruppe gibt es nicht.", 404)
    if g.gr_gid < 1000:
        raise ApiError("Bei Systemgruppen ändert man die Mitglieder in der Benutzer-Ansicht.")
    if not isinstance(mem, list) or len(mem) > 200:
        raise ApiError("Ungültige Mitgliederliste.")
    users = {p.pw_name for p in pwd.getpwall()}
    mem = sorted({str(x) for x in mem})
    for m in mem:
        if m not in users:
            raise ApiError(f"Den Benutzer {m} gibt es nicht.")
    need(["gpasswd", "-M", ",".join(mem), name])
    audit(req.user, f"Gruppe {name}: Mitglieder {', '.join(mem) or '(keine)'}")
    return {"ok": True}
