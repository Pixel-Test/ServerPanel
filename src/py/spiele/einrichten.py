# Datei: py/spiele/einrichten.py
# Spiele-Server: nötige Programme (Java) und den Benutzer für die Server einrichten.

# ---------------------------------------------------------------- Programme und Benutzer einrichten
def gm_install_worker(java=21):
    try:
        GM_JOB.update(running="install", err="", log=["Programme werden installiert …"])
        pk = ["screen"]
        have = gm_java_list(True)
        if not any(m >= java for m in have):
            pk.append(f"openjdk-{java}-jre-headless")
        rc, out, err = run(["env", "DEBIAN_FRONTEND=noninteractive", "LC_ALL=C", "apt-get", "update", "-q"], timeout=300)
        rc, out, err = run(APT + ["install", "-y", "-q", *pk], timeout=1800)
        if rc != 0 and java == 21 and "openjdk-21-jre-headless" in pk:
            GM_JOB["log"].append("Java 21 gibt es hier nicht, es wird die Standard-Java-Version versucht …")
            rc, out, err = run(APT + ["install", "-y", "-q", "screen", "default-jre-headless"], timeout=1800)
        if rc != 0 and java != 21:
            GM_JOB["err"] = f"Java {java} gibt es in deinem Debian nicht als Paket. Lade es von https://adoptium.net (Linux, x64, JRE, tar.gz), entpacke es nach /usr/lib/jvm/ und lade diese Seite neu."
        elif rc != 0:
            GM_JOB["err"] = "Die Installation hat nicht geklappt: " + _apt_msg(out, err)
        else:
            gm_java_list(True)
            GM_JOB["log"].append("Fertig.")
    finally:
        GM_JOB["running"] = ""


def api_games_install(req):
    gm_need_enabled()
    if not apt_ok():
        raise ApiError("Dieses System hat kein apt-get. Installiere „screen“ und Java 21 von Hand.")
    if GM_JOB["running"]:
        raise ApiError("Es läuft schon eine Installation.")
    try:
        jv = int(req.body.get("java") or 21)
    except (TypeError, ValueError):
        jv = 21
    if not 8 <= jv <= 30:
        raise ApiError("Diese Java-Version gibt es nicht.")
    threading.Thread(target=gm_install_worker, args=(jv,), daemon=True).start()
    audit(req.user, f"Spiele: Programme (screen, Java {jv}) werden installiert")
    return {"ok": True}


def gm_ensure_user():
    """Legt den Benutzer ohne Rechte an, falls es ihn noch nicht gibt. Er hat keine Anmeldung, kein Passwort und keine Administrator-Rechte."""
    name = gm_cfg()["user"]
    try:
        pw = pwd.getpwnam(name)
        if pw.pw_uid == 0 or is_admin(name):
            raise ApiError(f"Der Benutzer „{name}“ hat Administrator-Rechte und darf keine Spielserver betreiben.")
        return pw
    except KeyError:
        pass
    rc, out, err = run(["useradd", "--system", "--create-home", "--home-dir", f"/var/lib/{name}", "--shell", "/usr/sbin/nologin", "--user-group", name], timeout=30)
    if rc != 0:
        raise ApiError("Der Benutzer für die Spielserver konnte nicht angelegt werden: " + (err or out).strip()[-120:])
    audit("system", f"Spiele: Benutzer „{name}“ (ohne Rechte) angelegt")
    return pwd.getpwnam(name)


def gm_ensure_root():
    cfg = gm_cfg()
    pw, why = gm_user_info(cfg["user"])
    if not pw:
        raise ApiError(why)
    os.makedirs(cfg["root"], exist_ok=True)
    os.chmod(cfg["root"], 0o755)
    return pw, cfg["root"]


