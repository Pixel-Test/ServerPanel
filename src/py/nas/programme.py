# Datei: py/nas/programme.py
# NAS, Programme und Freigaben: Samba einrichten, Benutzer und Freigaben verwalten.

# ---------------------------------------------------------------- NAS: Programme, Samba, Benutzer, Freigaben
def _nas_install_worker():
    NAS_STATE.update(install="running", install_err="")
    rc, out, err = run(["env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "install", "-y", "-o", "Dpkg::Options::=--force-confold", "samba", "mdadm", "hdparm"], timeout=1800)
    if rc != 0 and "Unable to locate" in (err + out):
        run(["apt-get", "update"], timeout=600)
        rc, out, err = run(["env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "install", "-y", "-o", "Dpkg::Options::=--force-confold", "samba", "mdadm", "hdparm"], timeout=1800)
    if rc == 0 and shutil.which("smbd") and shutil.which("mdadm"):
        run(["systemctl", "disable", "--now", "nmbd"], timeout=60)         # NetBIOS-Namensdienst brauchen wir nicht
        NAS_STATE.update(install="ok")
        audit("system", "NAS-Programme (samba, mdadm, hdparm) installiert")
    else:
        NAS_STATE.update(install="failed", install_err=(err or out).strip()[-200:])


def api_nas_install(req):
    if NAS_STATE["install"] == "running":
        raise ApiError("Die Installation läuft schon.")
    if not shutil.which("apt-get"):
        raise ApiError("Hier gibt es kein apt-get. Bitte installiere samba, mdadm und hdparm von Hand.")
    threading.Thread(target=_nas_install_worker, daemon=True).start()
    audit(req.user, "NAS-Programme werden installiert")
    return {"ok": True}


def smb_conf_text(cfg):
    g = ["[global]", "   workgroup = WORKGROUP", "   server string = ServerPanel NAS", "   server role = standalone server", "   security = user", "   passdb backend = tdbsam",
         "   map to guest = Never", "   restrict anonymous = 2", "   invalid users = root", "   server min protocol = SMB2_02", "   client min protocol = SMB2_02",
         "   ntlm auth = ntlmv2-only", "   smb encrypt = desired", "   disable netbios = yes", "   smb ports = 445", "   dns proxy = no", "   unix password sync = no",
         "   obey pam restrictions = no", "   load printers = no", "   printing = bsd", "   printcap name = /dev/null", "   disable spoolss = yes",
         "   usershare allow guests = no", "   follow symlinks = no", "   wide links = no", "   unix extensions = no", "   hosts allow = " + NAS_LAN, "   hosts deny = ALL",
         "   log file = /var/log/samba/log.%m", "   max log size = 1000", ""]
    for s in cfg["shares"]:
        rw = [u for u in s["rw"] if u in cfg["users"]]
        ro = [u for u in s["ro"] if u in cfg["users"] and u not in rw]
        who = rw + ro
        if not who:
            continue
        g += [f"[{s['name']}]", f"   path = {NAS_MP}/{s['name']}", "   browseable = yes", "   guest ok = no", "   read only = yes", "   valid users = " + " ".join(who)]
        if rw:
            g.append("   write list = " + " ".join(rw))
        g += ["   create mask = 0660", "   directory mask = 0770", f"   force group = {NAS_GROUP}", ""]
    if cfg["users"]:                                          # jeder Benutzer sieht unter seinem eigenen Namen seinen privaten Ordner
        g += ["[homes]", "   comment = Privater Ordner", f"   path = {NAS_MP}/privat/%S", "   browseable = no", "   read only = no", "   guest ok = no", "   valid users = %S",
              "   create mask = 0600", "   directory mask = 0700", "   follow symlinks = no", ""]
    return NAS_MARK + "\n" + "\n".join(g) + "\n"


def nas_write_samba():
    """Schreibt die Samba-Einstellungen (zuerst prüfen, dann übernehmen). Fremde Samba-Freigaben werden nie überschrieben."""
    if not shutil.which("smbd"):
        raise ApiError("Samba ist noch nicht installiert.")
    cur = _read(NAS_SMB)
    if cur and NAS_MARK.splitlines()[0] not in cur and any(s not in ("global", "homes", "printers", "print$") for s in _smb_sections(cur)):
        raise ApiError("Auf diesem Server gibt es schon eigene Samba-Freigaben. Die fasse ich nicht an. Bitte entferne sie zuerst oder nutze das NAS ohne das ServerPanel.")
    txt = smb_conf_text(nas_cfg())
    tmp = NAS_SMB + ".serverpanel-neu"
    with open(tmp, "w") as f:
        f.write(txt)
    os.chmod(tmp, 0o644)
    rc, out, err = run(["testparm", "-s", "--suppress-prompt", tmp], timeout=30)
    if rc != 0:
        os.remove(tmp)
        raise ApiError("Die Samba-Einstellungen sind ungültig: " + (err or out).strip()[-150:])
    if cur and NAS_MARK.splitlines()[0] not in cur and not os.path.exists(NAS_SMB + ".serverpanel-alt"):
        shutil.copy2(NAS_SMB, NAS_SMB + ".serverpanel-alt")
    os.replace(tmp, NAS_SMB)
    dropin = NAS_DROPIN
    try:
        os.makedirs(dropin, exist_ok=True)
        with open(dropin + "/serverpanel-nas.conf", "w") as f:
            f.write(f"[Unit]\nRequiresMountsFor={NAS_MP}\n")         # Samba startet nur, wenn die NAS-Platten wirklich eingebunden sind
        run(["systemctl", "daemon-reload"], timeout=30)
    except OSError:
        pass
    if os.path.ismount(NAS_MP):
        run(["systemctl", "enable", "smbd"], timeout=30)
        if run(["systemctl", "is-active", "smbd"], timeout=10)[1].strip() == "active":
            run(["smbcontrol", "smbd", "reload-config"], timeout=15)
        else:
            run(["systemctl", "start", "smbd"], timeout=60)


def _nas_pw(pw):
    if not isinstance(pw, str) or len(pw) < 8:
        raise ApiError("Das Passwort muss mindestens 8 Zeichen lang sein.")
    if len(pw) > 100 or any(ord(c) < 32 for c in pw):
        raise ApiError("Das Passwort enthält ungültige Zeichen.")


def _nas_name(name, what):
    if not isinstance(name, str) or not NAS_NAME_RE.fullmatch(name) or name in NAS_RESERVED:
        raise ApiError(f"{what}: nur Kleinbuchstaben, Ziffern, _ und -, beginnt mit einem Buchstaben, höchstens 32 Zeichen.")


def api_nas_user_create(req):
    name, pw = req.body.get("name", ""), req.body.get("password", "")
    _nas_name(name, "Benutzername")
    _nas_pw(pw)
    with NAS_LOCK:
        cfg = nas_cfg()
        if name in cfg["users"]:
            raise ApiError(f"Den NAS-Benutzer {name} gibt es schon.")
        if any(x["name"] == name for x in cfg["shares"]):
            raise ApiError(f"Es gibt schon eine Freigabe mit dem Namen {name}. Der private Ordner eines Benutzers heißt wie er selbst. Bitte nimm einen anderen Namen.")
        try:
            pwd.getpwnam(name)
            raise ApiError(f"Den Namen {name} gibt es auf dem Server schon als normalen Benutzer. Bitte nimm einen anderen Namen.")
        except KeyError:
            pass
        if not shutil.which("smbpasswd"):
            raise ApiError("Samba ist noch nicht installiert.")
        run(["groupadd", "-f", NAS_GROUP], timeout=20)
        need(["useradd", "-M", "-N", "-u", str(nas_next_uid()), "-g", NAS_GROUP, "-s", shutil.which("nologin") or "/usr/sbin/nologin", "-c", "NAS-Benutzer (ServerPanel)", name], timeout=30)
        rc, out, err = run(["smbpasswd", "-a", "-s", name], pw + "\n" + pw + "\n", timeout=30)
        if rc != 0:
            run(["userdel", name], timeout=30)
            raise ApiError("Das Passwort konnte nicht gesetzt werden: " + (err or out).strip()[-120:])
        run(["passwd", "-l", name], timeout=20)                     # kein Anmelden am Server, nur am NAS
        with cfg_lock:
            cfg["users"].append(name)
            save_config()
        nas_ensure_private()
        try:
            nas_write_samba()                                  # damit der private Ordner gleich da ist
        except ApiError:
            pass
    audit(req.user, f"NAS-Benutzer {name} angelegt (mit privatem Ordner)")
    return {"ok": True}


def api_nas_user_password(req):
    name, pw = req.body.get("name", ""), req.body.get("password", "")
    _nas_pw(pw)
    with NAS_LOCK:
        if name not in nas_cfg()["users"]:
            raise ApiError("Diesen NAS-Benutzer gibt es nicht.", 404)
        rc, out, err = run(["smbpasswd", "-s", name], pw + "\n" + pw + "\n", timeout=30)
        if rc != 0:
            raise ApiError("Das Passwort konnte nicht geändert werden: " + (err or out).strip()[-120:])
    audit(req.user, f"NAS-Passwort von {name} geändert")
    return {"ok": True}


def api_nas_user_delete(req):
    name = req.body.get("name", "")
    with NAS_LOCK:
        cfg = nas_cfg()
        if name not in cfg["users"]:
            raise ApiError("Diesen NAS-Benutzer gibt es nicht.", 404)
        with cfg_lock:
            cfg["users"].remove(name)
            for s in cfg["shares"]:
                s["rw"] = [u for u in s["rw"] if u != name]
                s["ro"] = [u for u in s["ro"] if u != name]
            gone = [s["name"] for s in cfg["shares"] if not s["rw"] and not s["ro"]]
            cfg["shares"] = [s for s in cfg["shares"] if s["rw"] or s["ro"]]      # eine Freigabe ohne einen einzigen Benutzer wäre nutzlos und nicht mehr speicherbar
            save_config()
        run(["smbpasswd", "-x", name], timeout=30)
        run(["userdel", name], timeout=30)
        try:
            nas_write_samba()
        except ApiError:
            pass
    audit(req.user, f"NAS-Benutzer {name} gelöscht (sein privater Ordner mit den Dateien bleibt liegen: {NAS_MP}/privat/{name})" + (f"; Freigaben ohne Benutzer entfernt (Dateien bleiben): {', '.join(gone)}" if gone else ""))
    return {"ok": True}


def api_nas_share_save(req):
    b = req.body
    name = b.get("name", "")
    _nas_name(name, "Name der Freigabe")
    rw, ro = b.get("rw") or [], b.get("ro") or []
    if not isinstance(rw, list) or not isinstance(ro, list):
        raise ApiError("Ungültige Angaben.")
    with NAS_LOCK:
        cfg = nas_cfg()
        if name in cfg["users"]:
            raise ApiError(f"„{name}“ ist schon der private Ordner eines Benutzers. Bitte nimm einen anderen Namen für die Freigabe.")
        for u in rw + ro:
            if u not in cfg["users"]:
                raise ApiError(f"Den NAS-Benutzer {u} gibt es nicht.")
        rw = [u for u in dict.fromkeys(rw)]
        ro = [u for u in dict.fromkeys(ro) if u not in rw]
        if not rw and not ro:
            raise ApiError("Wähle mindestens einen Benutzer, der die Freigabe nutzen darf.")
        if not os.path.ismount(NAS_MP):
            raise ApiError("Der NAS-Speicher ist nicht eingebunden. Bitte erst den Speicher einrichten.")
        path = f"{NAS_MP}/{name}"
        new = not any(s["name"] == name for s in cfg["shares"])
        if new and len(cfg["shares"]) >= 40:
            raise ApiError("Das sind zu viele Freigaben.")
        if os.path.lexists(path):
            if os.path.islink(path) or not os.path.isdir(path):
                raise ApiError("Unter diesem Namen liegt schon etwas anderes auf dem NAS.")
            if new and os.listdir(path) and not b.get("adopt"):
                raise ApiError(f"Den Ordner „{name}“ gibt es auf dem NAS schon und er ist nicht leer. Als Freigabe bekommt er neue Zugriffsrechte (nur NAS-Benutzer). Möchtest du ihn trotzdem freigeben?", 409)
        else:
            os.mkdir(path)
        try:
            shutil.chown(path, group=NAS_GROUP)
            os.chmod(path, 0o2770)
        except (OSError, LookupError):
            raise ApiError("Der Ordner konnte nicht eingerichtet werden. Gibt es schon einen NAS-Benutzer?")
        with cfg_lock:
            cfg["shares"] = [s for s in cfg["shares"] if s["name"] != name] + [{"name": name, "rw": rw, "ro": ro}]
            save_config()
        nas_write_samba()
    audit(req.user, f"NAS-Freigabe {name} gespeichert (schreiben: {', '.join(rw) or '-'}; lesen: {', '.join(ro) or '-'})")
    return {"ok": True}


def api_nas_share_delete(req):
    name = req.body.get("name", "")
    with NAS_LOCK:
        cfg = nas_cfg()
        if not any(s["name"] == name for s in cfg["shares"]):
            raise ApiError("Diese Freigabe gibt es nicht.", 404)
        with cfg_lock:
            cfg["shares"] = [s for s in cfg["shares"] if s["name"] != name]
            save_config()
        nas_write_samba()
    audit(req.user, f"NAS-Freigabe {name} entfernt (die Dateien bleiben liegen)")
    return {"ok": True}


