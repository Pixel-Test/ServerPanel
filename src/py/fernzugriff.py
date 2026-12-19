# Datei: py/fernzugriff.py
# Fernzugriff über NetBird (Open Source, WireGuard): den Server von außen erreichen, ohne Ports im Router freizugeben.
# Sicherheit zuerst: alles nur für Administratoren, nichts wird ins Internet geöffnet, der Schlüssel wird nie gespeichert oder protokolliert.

NB_BIN = "/usr/local/bin/netbird"
NB_KEY_RE = re.compile(r"^[A-Za-z0-9_\-]{8,200}$")
NB_URL_RE = re.compile(r"^https://[A-Za-z0-9]([A-Za-z0-9.\-]{0,200}[A-Za-z0-9])?(:\d{1,5})?(/[A-Za-z0-9._~\-/]{0,100})?$")
NB_LOCK = threading.Lock()
NB_LOGIN = {"state": "idle", "url": "", "msg": "", "t": 0.0, "proc": None}      # Anmeldung mit dem NetBird-Konto (SSO): idle / waiting / ok / fail
NB_LOGIN_URL = re.compile(r"https://[^\s\"'<>]{8,400}")
NB_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
NB_LOGIN_MAX = 600                                                              # so lange wartet das Panel auf die Anmeldung im Browser (Sekunden)


def nb_ssh_pref():
    """Gewünschter Zustand des NetBird-SSH-Zugangs. Standard: an."""
    with cfg_lock:
        return (CFG.get("netbird") or {}).get("ssh") is not False


def nb_ssh_flag():
    return "--allow-server-ssh=" + ("true" if nb_ssh_pref() else "false")


def nb_bin():
    return NB_BIN if os.path.exists(NB_BIN) else (shutil.which("netbird") or "")


def nb_status():
    b = nb_bin()
    if not b:
        return None
    rc, out, err = run([b, "status", "--json"], timeout=20)
    if rc != 0:
        return {"daemon": False, "text": (err or out).strip()[-200:]}
    try:
        d = json.loads(out)
    except ValueError:
        return {"daemon": False, "text": "Unerwartete Antwort von NetBird."}
    peers = d.get("peers") or {}
    det = peers.get("details") or []
    return {"daemon": True, "ip": str(d.get("netbirdIp") or "").split("/")[0], "fqdn": str(d.get("fqdn") or ""), "mgm": bool((d.get("management") or {}).get("connected")),
            "mgm_url": str((d.get("management") or {}).get("url") or ""), "peers_total": int(peers.get("total") or 0), "peers_up": int(peers.get("connected") or 0),
            "ssh": bool(d.get("sshServer", {}).get("enabled")) if isinstance(d.get("sshServer"), dict) else None,
            "peers": [{"name": str(p.get("fqdn") or p.get("ip") or "")[:80], "ip": str(p.get("netbirdIp") or ""), "status": str(p.get("status") or "")[:20]} for p in det[:50]]}


def nb_version():
    b = nb_bin()
    if not b:
        return ""
    rc, out, err = run([b, "version"], timeout=10)
    return (out or err).strip().splitlines()[0][:30] if rc == 0 and (out or err).strip() else ""


def nb_sshd():
    for n in ("ssh", "sshd"):
        if run(["systemctl", "is-active", n + ".service"], timeout=10)[0] == 0:
            return True
    return False


def nb_login_run(b, env):
    """Läuft im Hintergrund: „netbird up“ ohne Schlüssel, liest den Anmelde-Link aus der Ausgabe und wartet, bis der Nutzer sich angemeldet hat."""
    try:
        proc = subprocess.Popen([b, "up", nb_ssh_flag()], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, env=env)
    except OSError as e:
        with NB_LOCK:
            NB_LOGIN.update(state="fail", msg="NetBird ließ sich nicht starten: " + str(e)[:100], proc=None)
        return
    with NB_LOCK:
        NB_LOGIN["proc"] = proc
    killer = threading.Timer(NB_LOGIN_MAX, lambda: proc.poll() is None and proc.kill())
    killer.daemon = True
    killer.start()
    tail = []
    try:
        for line in proc.stdout:
            line = NB_ANSI.sub("", line).strip()
            if not line:
                continue
            tail = (tail + [line])[-3:]
            m = NB_LOGIN_URL.search(line)
            if m:
                with NB_LOCK:
                    if not NB_LOGIN["url"]:
                        NB_LOGIN["url"] = m.group(0).rstrip(".,)")
        rc = proc.wait()
    finally:
        killer.cancel()
    with NB_LOCK:
        cancelled = NB_LOGIN["state"] != "waiting"
        if not cancelled:
            if rc == 0:
                NB_LOGIN.update(state="ok", url="", msg="")
            else:
                NB_LOGIN.update(state="fail", url="", msg=("Die Anmeldung hat nicht geklappt oder dauerte zu lange. " + " ".join(tail))[:200])
        NB_LOGIN["proc"] = None


def api_nb_login(req):
    """Startet die Anmeldung mit dem NetBird-Konto. Der Link wird nur hier (nur Administratoren) angezeigt, nie gespeichert oder protokolliert."""
    b = nb_bin()
    if not b:
        raise ApiError("NetBird ist nicht installiert.")
    url = str((req.body or {}).get("url") or "").strip()
    if url and not NB_URL_RE.match(url):
        raise ApiError("Die Adresse des Management-Servers muss mit https:// beginnen.")
    env = dict(os.environ)
    env.pop("NB_SETUP_KEY", None)
    if url:
        env["NB_MANAGEMENT_URL"] = url
    with NB_LOCK:
        if NB_LOGIN["state"] == "waiting":
            raise ApiError("Eine Anmeldung läuft schon. Öffne den Link weiter unten oder brich sie ab.")
        NB_LOGIN.update(state="waiting", url="", msg="", t=time.time(), proc=None)
    threading.Thread(target=nb_login_run, args=(b, env), daemon=True).start()
    audit(req.user, "Fernzugriff: Anmeldung mit NetBird-Konto gestartet" + (" (eigener Management-Server)" if url else ""))
    return {"ok": True}


def api_nb_login_cancel(req):
    with NB_LOCK:
        proc = NB_LOGIN["proc"]
        NB_LOGIN.update(state="idle", url="", msg="")
    if proc and proc.poll() is None:
        proc.kill()
    audit(req.user, "Fernzugriff: Anmeldung abgebrochen")
    return {"ok": True}


def nb_login_view():
    with NB_LOCK:
        return {"state": NB_LOGIN["state"], "url": NB_LOGIN["url"] if NB_LOGIN["state"] == "waiting" else "", "msg": NB_LOGIN["msg"], "left": max(0, int(NB_LOGIN_MAX - (time.time() - NB_LOGIN["t"]))) if NB_LOGIN["state"] == "waiting" else 0}


def api_nb(req):
    st = nb_status()
    if st and st.get("daemon") and st.get("ssh") is None:             # ältere NetBird-Versionen melden den SSH-Zustand nicht: dann gilt die Einstellung des Panels
        st["ssh"] = nb_ssh_pref()
    return {"login": nb_login_view(), "installed": bool(nb_bin()), "version": nb_version(), "st": st, "sshd": nb_sshd(), "port": PORT, "tls": TLS_ON, "fw": bool(fw_cfg_enabled())}


def fw_cfg_enabled():
    try:
        return bool(fw_cfg()["enabled"])
    except (OSError, KeyError, ValueError, TypeError):
        return False


def api_nb_install(req):
    import platform
    arch = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64", "armv7l": "armv6", "armv6l": "armv6"}.get(platform.machine().lower())
    if not arch:
        raise ApiError("Für diesen Prozessor gibt es kein fertiges NetBird-Programm.")
    with NB_LOCK:
        try:
            rel = gm_json("https://api.github.com/repos/netbirdio/netbird/releases/latest")
            tag = str(rel.get("tag_name") or "")
            if not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
                raise ApiError("Bei NetBird wurde keine gültige Version gefunden. Es wurde nichts installiert.")
            ver = tag[1:]
            tarname, sumname = f"netbird_{ver}_linux_{arch}.tar.gz", f"netbird_{ver}_checksums.txt"
            base = f"https://github.com/netbirdio/netbird/releases/download/{tag}/"
            names = [a.get("name") for a in rel.get("assets", [])]
            if tarname not in names or sumname not in names:
                raise ApiError("Bei NetBird wurde kein prüfbarer Download gefunden. Es wurde nichts installiert.")
            sums = gm_http(base + sumname, 1024 * 1024).decode("utf-8", "replace")
            m = re.search(r"^([0-9a-f]{64})\s+\*?" + re.escape(tarname) + r"\s*$", sums, re.M)
            if not m:
                raise ApiError("Die Prüfsumme fehlt. Es wurde nichts installiert.")
            data = gm_http(base + tarname, 150 * 1024 * 1024)
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise ApiError("Der Download hat nicht geklappt: " + str(e)[:100])
        if hashlib.sha256(data).hexdigest() != m.group(1):
            raise ApiError("Die geladene Datei ist nicht echt (Prüfsumme stimmt nicht). Es wurde nichts installiert.")
        import tarfile, io
        try:
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tf:
                mem = tf.getmember("netbird")
                if not mem.isfile() or mem.size > 150 * 1024 * 1024:
                    raise ValueError("kein Programm")
                prog = tf.extractfile(mem).read()
        except (KeyError, ValueError, tarfile.TarError, OSError):
            raise ApiError("Das Paket enthält nicht das erwartete Programm. Es wurde nichts installiert.")
        tmp = NB_BIN + ".part"
        with open(tmp, "wb") as f:
            f.write(prog)
        os.chmod(tmp, 0o755)
        rc, out, err = run([tmp, "version"], timeout=20)
        if rc != 0:
            os.remove(tmp)
            raise ApiError("Das geladene Programm lässt sich nicht starten. Es wurde nichts installiert.")
        os.replace(tmp, NB_BIN)
        run([NB_BIN, "service", "install"], timeout=60)
        run([NB_BIN, "service", "start"], timeout=60)
    audit(req.user, f"Fernzugriff: NetBird {ver} installiert")
    return {"ok": True}


def api_nb_up(req):
    b = nb_bin()
    if not b:
        raise ApiError("NetBird ist nicht installiert.")
    b_ = req.body or {}
    key = str(b_.get("key") or "").strip()
    url = str(b_.get("url") or "").strip()
    if not NB_KEY_RE.match(key):
        raise ApiError("Der Schlüssel (Setup-Key) sieht nicht richtig aus.")
    if url and not NB_URL_RE.match(url):
        raise ApiError("Die Adresse des Management-Servers muss mit https:// beginnen.")
    env = dict(os.environ, NB_SETUP_KEY=key)                         # Schlüssel nur per Umgebung, nicht in der Prozessliste
    if url:
        env["NB_MANAGEMENT_URL"] = url
    try:
        p = subprocess.run([b, "up", nb_ssh_flag()], capture_output=True, text=True, timeout=90, env=env)
        rc, out, err = p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        rc, out, err = 124, "", "Zeitüberschreitung"
    if rc != 0:
        raise ApiError("Verbinden hat nicht geklappt: " + (err or out).replace(key, "***").strip()[-160:])
    audit(req.user, "Fernzugriff: NetBird verbunden" + (" (eigener Management-Server)" if url else ""))
    return {"ok": True}


def api_nb_down(req):
    b = nb_bin()
    if not b:
        raise ApiError("NetBird ist nicht installiert.")
    need([b, "down"], timeout=40)
    audit(req.user, "Fernzugriff: NetBird getrennt")
    return {"ok": True}


def api_nb_ssh(req):
    """NetBird-SSH ein- oder ausschalten. Die Wahl wird gemerkt und gilt auch bei jedem neuen Verbinden."""
    b = nb_bin()
    if not b:
        raise ApiError("NetBird ist nicht installiert.")
    on = bool((req.body or {}).get("on"))
    with cfg_lock:
        c = dict(CFG.get("netbird") or {})
        c["ssh"] = on
        CFG["netbird"] = c
        save_config()
    flag = "--allow-server-ssh=" + ("true" if on else "false")
    rc, out, err = run([b, "up", flag], timeout=60)
    st = nb_status() or {}
    if (rc != 0 or (st.get("ssh") is not None and st["ssh"] != on)) and st.get("daemon"):
        rc, out, err = run([b, "down"], timeout=40)                      # Einstellung greift erst nach neuem Start der Verbindung (gespeicherte Anmeldung, kein neuer Key nötig)
        rc, out, err = run([b, "up", flag], timeout=90)
    if rc != 0:
        raise ApiError("Das Umschalten hat nicht geklappt: " + ((err or out).strip().splitlines() or ["unbekannter Fehler"])[-1][:160])
    audit(req.user, "Fernzugriff: NetBird-SSH " + ("erlaubt" if on else "abgeschaltet"))
    return {"ok": True}


def api_nb_remove(req):
    b = nb_bin()
    if not b:
        return {"ok": True}
    run([b, "down"], timeout=40)
    run([b, "service", "stop"], timeout=40)
    run([b, "service", "uninstall"], timeout=40)
    try:
        os.remove(NB_BIN)
    except OSError:
        pass
    audit(req.user, "Fernzugriff: NetBird entfernt")
    return {"ok": True}
