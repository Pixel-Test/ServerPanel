# Datei: py/webseiten/tunnel.py
# Webseiten, Tunnel (Cloudflare): Seiten ohne Portfreigabe im Router erreichbar machen.

# ---- Tunnel (Cloudflare): Webseiten erreichbar machen, ohne im Router Ports freizugeben
WT_BIN = "/usr/local/bin/cloudflared"
WT_ENV = "/etc/serverpanel-tunnel.env"
WT_UNIT_DIR = "/etc/systemd/system"
WT_PORT = 18081                                                      # nur auf 127.0.0.1: hier holt der Tunnel die Seiten ab
WT_OWN = "serverpanel-tunnel"
WT_TOKEN_RE = re.compile(r"^[A-Za-z0-9+/_=\-]{60,3000}$")
WT_URL_RE = re.compile(r"https://([a-z0-9][a-z0-9\-]{3,60})\.trycloudflare\.com")


def wt_bin():
    return WT_BIN if os.path.exists(WT_BIN) else (shutil.which("cloudflared") or "")


def wt_own_set():
    return os.path.exists(WT_ENV)


def wt_qname(sid):
    return f"serverpanel-qtunnel-{sid}"


def wt_unit_text(desc, execstart, env=False):
    L = ["[Unit]", f"Description={desc}", "After=network-online.target", "Wants=network-online.target", "", "[Service]", "DynamicUser=yes", "Environment=HOME=/tmp"]
    if env:
        L.append(f"EnvironmentFile={WT_ENV}")
    L += [f"ExecStart={execstart}", "Restart=on-failure", "RestartSec=5", "NoNewPrivileges=yes", "ProtectSystem=strict", "ProtectHome=yes", "PrivateTmp=yes", "PrivateDevices=yes", "ProtectKernelTunables=yes",
          "ProtectKernelModules=yes", "ProtectControlGroups=yes", "RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX AF_NETLINK", "CapabilityBoundingSet=", "SystemCallArchitectures=native", "MemoryMax=300M", "", "[Install]", "WantedBy=multi-user.target", ""]
    return "\n".join(L)


def wt_write_unit(name, text):
    with open(f"{WT_UNIT_DIR}/{name}.service", "w") as f:
        f.write(text)
    os.chmod(f"{WT_UNIT_DIR}/{name}.service", 0o644)
    run(["systemctl", "daemon-reload"], timeout=30)


def wt_remove_unit(name):
    run(["systemctl", "disable", "--now", name + ".service"], timeout=30)
    try:
        os.remove(f"{WT_UNIT_DIR}/{name}.service")
    except OSError:
        pass
    run(["systemctl", "daemon-reload"], timeout=30)


def wt_exec_own():
    return f"{wt_bin()} tunnel --no-autoupdate --metrics 127.0.0.1:0 run"


def wt_exec_quick(s):
    return f"{wt_bin()} tunnel --no-autoupdate --metrics 127.0.0.1:0 --url http://127.0.0.1:{WT_PORT} --http-host-header {s['domains'][0]}"


def wt_active(name):
    return run(["systemctl", "is-active", name + ".service"], timeout=15)[0] == 0


def wt_quick_url(sid):
    rc, out, err = run(["journalctl", "-u", wt_qname(sid) + ".service", "-n", "120", "--no-pager", "-o", "cat"], timeout=15)
    hits = WT_URL_RE.findall(out or "")
    hits = [h_ for h_ in hits if h_ != "api"]
    return f"https://{hits[-1]}.trycloudflare.com" if hits else ""


def wt_wanted(sites):
    return wt_own_set() or web_cfg()["tunnel_ext"] or any(s.get("quick") for s in sites)


def wt_sync():
    """Tunnel starten oder anhalten, je nachdem, ob Webseiten an sind."""
    c = web_cfg()
    on = c["enabled"] and bool(wt_bin())
    if wt_own_set():
        try:
            wt_write_unit(WT_OWN, wt_unit_text("ServerPanel Tunnel", wt_exec_own(), True))
        except OSError:
            pass
        run(["systemctl", "enable", "--now", WT_OWN + ".service"] if on else ["systemctl", "disable", "--now", WT_OWN + ".service"], timeout=60)
    for s in c["sites"].values():
        if s.get("quick"):
            try:
                wt_write_unit(wt_qname(s["id"]), wt_unit_text("ServerPanel Schnelltunnel " + s["id"], wt_exec_quick(s)))
            except OSError:
                pass
            run(["systemctl", "enable", "--now", wt_qname(s["id"]) + ".service"] if on else ["systemctl", "disable", "--now", wt_qname(s["id"]) + ".service"], timeout=60)


def wt_view():
    b = wt_bin()
    ver = ""
    if b:
        rc, out, err = run([b, "--version"], timeout=10)
        m = re.search(r"version\s+(\S+)", out or "")
        ver = m.group(1) if m else ""
    c = web_cfg()
    hosts = [{"host": h_, "site": sid_, "name": c["sites"][sid_]["name"]} for h_, sid_ in (c["cf"].get("hosts") or {}).items() if sid_ in c["sites"] and h_ in c["sites"][sid_]["domains"]]
    return {"installed": bool(b), "version": ver, "ext": c["tunnel_ext"], "hosts": hosts, "cf_token": bool(wt_cf_saved()), "own": {"set": wt_own_set(), "active": wt_own_set() and wt_active(WT_OWN)}, "port": WT_PORT}


def api_web_tunnel_install(req):
    import platform
    web_need_enabled()
    arch = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64", "armv7l": "arm", "armv6l": "arm", "i686": "386", "i386": "386"}.get(platform.machine().lower())
    if not arch:
        raise ApiError("Für diesen Prozessor gibt es kein fertiges Tunnel-Programm.")
    name = "cloudflared-linux-" + arch
    with WEB_LOCK:
        try:
            rel = gm_json("https://api.github.com/repos/cloudflare/cloudflared/releases/latest")
            asset = next((a for a in rel.get("assets", []) if a.get("name") == name), None)
            url = str((asset or {}).get("browser_download_url") or "")
            want = str((asset or {}).get("digest") or "").replace("sha256:", "")
            if not re.fullmatch(r"[0-9a-f]{64}", want):
                m = re.search(re.escape(name) + r":\s*([0-9a-f]{64})", str(rel.get("body") or ""))
                want = m.group(1) if m else ""
            if not url.startswith("https://github.com/cloudflare/cloudflared/") or not re.fullmatch(r"[0-9a-f]{64}", want):
                raise ApiError("Bei Cloudflare wurde kein prüfbarer Download gefunden. Es wurde nichts installiert.")
            data = gm_http(url, 150 * 1024 * 1024)
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise ApiError("Der Download hat nicht geklappt: " + str(e)[:100])
        if hashlib.sha256(data).hexdigest() != want:
            raise ApiError("Die geladene Datei ist nicht echt (Prüfsumme stimmt nicht). Es wurde nichts installiert.")
        os.makedirs(os.path.dirname(WT_BIN), exist_ok=True)
        tmp = WT_BIN + ".part"
        with open(tmp, "wb") as f:
            f.write(data)
        os.chmod(tmp, 0o755)
        rc, out, err = run([tmp, "--version"], timeout=20)
        if rc != 0 or "cloudflared" not in (out + err):
            os.remove(tmp)
            raise ApiError("Die geladene Datei lässt sich nicht starten. Es wurde nichts installiert.")
        os.replace(tmp, WT_BIN)
    audit(req.user, "Webseiten: cloudflared (Tunnel) installiert")
    return {"ok": True}


def wt_install_token(tok):
    """Schlüssel speichern (nur für root lesbar), nginx-Abholstelle anlegen, Tunnel-Dienst starten."""
    old = _read(WT_ENV, None) if os.path.exists(WT_ENV) else None
    fd = os.open(WT_ENV, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(f"TUNNEL_TOKEN={tok}\n")
    os.chmod(WT_ENV, 0o600)
    try:
        web_apply()
    except ApiError:
        if old is None:
            os.remove(WT_ENV)
        else:
            with open(WT_ENV, "w") as f:
                f.write(old)
        raise
    wt_write_unit(WT_OWN, wt_unit_text("ServerPanel Tunnel", wt_exec_own(), True))
    rc, out, err = run(["systemctl", "enable", "--now", WT_OWN + ".service"], timeout=60)
    run(["systemctl", "restart", WT_OWN + ".service"], timeout=60)
    if rc != 0:
        raise ApiError("Der Tunnel lässt sich nicht starten: " + (err or out).strip()[-200:])


CF_API = "https://api.cloudflare.com/client/v4"


def wt_cf(method, path, token, body=None, what=""):
    import urllib.request, urllib.error
    hdr = {"Authorization": "Bearer " + token, "User-Agent": "ServerPanel/" + VERSION_FULL}
    if body is not None:
        hdr["Content-Type"] = "application/json"
    req = urllib.request.Request(CF_API + path, method=method, data=json.dumps(body).encode() if body is not None else None, headers=hdr)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read(5 * 1024 * 1024)
    except urllib.error.HTTPError as e:
        raw = e.read(1024 * 1024)
    except OSError as e:
        raise ApiError((f"{what}: " if what else "") + "Keine Verbindung zu Cloudflare: " + str(e)[:80])
    try:
        j = json.loads(raw.decode("utf-8", "replace"))
    except ValueError:
        raise ApiError("Unerwartete Antwort von Cloudflare.")
    if not j.get("success"):
        msg = "; ".join(str(e.get("message")) for e in (j.get("errors") or []) if isinstance(e, dict))[:200]
        if "Invalid request headers" in msg or "Authorization header" in msg:
            raise ApiError((f"{what}: " if what else "") + f"Cloudflare erkennt den eingefügten Text nicht als API-Token (er hat {len(token)} Zeichen, ein Token hat meist 40). Kopiere beim Erstellen den langen „Token“-Wert aus dem grünen Feld ohne Leerzeichen, nicht die Token-ID oder Konto-ID.")
        raise ApiError((f"{what}: " if what else "") + "Cloudflare meldet: " + (msg or "Anfrage abgelehnt") + (" (Hat der Token die Rechte „Argo Tunnel (Legacy)“ (oder „Cloudflare One Connectors“) mit Edit sowie DNS · Edit und Zone · Read?)" if "uthenticat" in msg or "ermission" in msg else ""))
    return j.get("result")


CF_TOKEN_FILE = "/etc/serverpanel-cf.token"
CF_TOKEN_RE = re.compile(r"^[A-Za-z0-9_\-]{20,80}$")


def wt_cf_saved():
    try:
        t = open(CF_TOKEN_FILE).read().strip()
    except OSError:
        return ""
    return t if CF_TOKEN_RE.match(t) else ""


def wt_cf_store(tok):
    fd = os.open(CF_TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(tok + "\n")
    os.chmod(CF_TOKEN_FILE, 0o600)


def api_web_cf_token(req):
    """Cloudflare-Token für alle Webseiten speichern (nur für root lesbar). Leer = vergessen."""
    web_need_enabled()
    tok = str(req.body.get("token") or "").strip()
    if not tok:
        try:
            os.remove(CF_TOKEN_FILE)
        except OSError:
            pass
        audit(req.user, "Webseiten: gespeicherter Cloudflare-Token gelöscht")
        return {"ok": True, "zones": []}
    if not CF_TOKEN_RE.match(tok):
        raise ApiError("Das sieht nicht wie ein Cloudflare-API-Token aus (Buchstaben, Ziffern, - und _).")
    zones = wt_cf("GET", "/zones?per_page=50", tok, what="Token prüfen") or []
    wt_cf_store(tok)
    audit(req.user, "Webseiten: Cloudflare-Token gespeichert")
    return {"ok": True, "zones": [str(z.get("name")) for z in zones]}


def api_web_cf_zones(req):
    web_need_enabled()
    tok = wt_cf_saved()
    if not tok:
        raise ApiError("Es ist noch kein Cloudflare-Token gespeichert.")
    zones = wt_cf("GET", "/zones?per_page=50", tok, what="Domains lesen") or []
    return {"zones": [str(z.get("name")) for z in zones]}


def api_web_cf_connect(req):
    """Domain mit einem Klick über Cloudflare an die Webseite binden: Tunnel anlegen, Adresse eintragen, DNS setzen, Tunnel starten."""
    web_need_enabled()
    b = req.body
    given = str(b.get("token") or "").strip()
    tok = given or wt_cf_saved()
    if not tok:
        raise ApiError("Bitte den Cloudflare-API-Token einfügen.")
    if not CF_TOKEN_RE.match(tok):
        raise ApiError("Das sieht nicht wie ein Cloudflare-API-Schlüssel aus (Buchstaben, Ziffern, - und _).")
    host = web_domain_clean(b.get("hostname"))
    if not web_public_name(host):
        raise ApiError("Bitte eine Adresse deiner Domain angeben, zum Beispiel www.meine-seite.de.")
    if not wt_bin():
        raise ApiError("Dafür muss zuerst das Tunnel-Programm installiert werden.")
    with WEB_LOCK:
        s = dict(web_site(b.get("id")))
        sites = dict(web_cfg()["sites"])
        for o in sites.values():
            if o["id"] != s["id"] and host in o["domains"]:
                raise ApiError(f"„{host}“ gehört schon zur Webseite „{o['name']}“.")
        zones = wt_cf("GET", "/zones?per_page=50", tok, what="Schritt 1 von 5 (Domain suchen)") or []
        fit = [z for z in zones if host == z.get("name") or host.endswith("." + str(z.get("name")))]
        if not fit:
            raise ApiError(f"Die Domain „{host}“ wurde in diesem Cloudflare-Konto nicht gefunden. Prüfe: Liegt die Domain bei Cloudflare, und darf der Token „Zone: Lesen“ für sie (Zonen-Ressource „Alle Zonen“ oder genau diese Domain)?" + (f" Gefundene Domains: {', '.join(str(z.get('name')) for z in zones[:5])}." if zones else " Der Token sieht gar keine Domains."))
        zone = max(fit, key=lambda z: len(z["name"]))
        if zone.get("status") not in (None, "active"):
            raise ApiError(f"Die Domain „{zone['name']}“ ist bei Cloudflare noch nicht aktiv (Status „{zone.get('status')}“). Stelle zuerst bei deinem Domain-Anbieter die Nameserver auf die von Cloudflare um und warte, bis Cloudflare „Aktiv“ anzeigt.")
        acc = (zone.get("account") or {}).get("id")
        if not acc:
            raise ApiError("Cloudflare hat die Konto-Kennung nicht geliefert.")
        known = web_cfg()["cf"]
        reuse = bool(known.get("tunnel")) and known.get("account") == acc and wt_own_set()
        created, tid, tunnel_token = False, known.get("tunnel") if reuse else "", ""
        try:
            if reuse:
                cfg_ = wt_cf("GET", f"/accounts/{acc}/cfd_tunnel/{tid}/configurations", tok, what="Schritt 2 von 5 (Tunnel lesen)") or {}
                ing = [dict(i, service=f"http://127.0.0.1:{WT_PORT}") for i in ((cfg_.get("config") or {}).get("ingress") or []) if i.get("hostname") and i.get("hostname") != host]
            else:
                t = wt_cf("POST", f"/accounts/{acc}/cfd_tunnel", tok, {"name": "serverpanel-" + re.sub(r"[^a-z0-9]+", "-", host)[:40] + "-" + secrets.token_hex(2), "config_src": "cloudflare"}, what="Schritt 2 von 5 (Tunnel anlegen)")
                tid, created = t["id"], True
                tunnel_token = t.get("token") or wt_cf("GET", f"/accounts/{acc}/cfd_tunnel/{tid}/token", tok, what="Schritt 2 von 5 (Tunnel-Schlüssel holen)")
                ing = []
            wt_cf("PUT", f"/accounts/{acc}/cfd_tunnel/{tid}/configurations", tok, {"config": {"ingress": ing + [{"hostname": host, "service": f"http://127.0.0.1:{WT_PORT}"}, {"service": "http_status:404"}]}}, what="Schritt 3 von 5 (Adresse im Tunnel eintragen)")
            have = wt_cf("GET", f"/zones/{zone['id']}/dns_records?name={host}&per_page=10", tok, what="Schritt 4 von 5 (DNS prüfen)") or []
            rec = {"type": "CNAME", "name": host, "content": f"{tid}.cfargotunnel.com", "proxied": True, "comment": "ServerPanel"}
            clash = [r for r in have if r.get("type") != "CNAME"]
            if clash:
                raise ApiError(f"Bei Cloudflare gibt es für „{host}“ schon einen {clash[0].get('type')}-Eintrag. Lösche ihn dort oder nimm eine andere Adresse.")
            if have:
                wt_cf("PUT", f"/zones/{zone['id']}/dns_records/{have[0]['id']}", tok, rec, what="Schritt 4 von 5 (DNS ändern)")
            else:
                wt_cf("POST", f"/zones/{zone['id']}/dns_records", tok, rec, what="Schritt 4 von 5 (DNS eintragen)")
        except Exception:
            if created:
                try:
                    wt_cf("DELETE", f"/accounts/{acc}/cfd_tunnel/{tid}", tok)
                except ApiError:
                    pass
            raise
        if host not in s["domains"]:
            if len(s["domains"]) >= 5:
                raise ApiError("Eine Webseite kann höchstens 5 Adressen haben.")
            s["domains"] = s["domains"] + [host]
            s["https"] = False                                           # ein vorhandenes Zertifikat deckt die neue Adresse nicht ab
        sites[s["id"]] = s
        web_commit(sites)
        if created:
            wt_install_token(tunnel_token)
        hosts = dict(known.get("hosts") or {}) if reuse else {}
        hosts[host] = s["id"]
        web_save(cf={"account": acc, "tunnel": tid, "hosts": hosts})
        if given and b.get("remember") is True:                           # ein Token für alle Webseiten: merken, nur für root lesbar
            wt_cf_store(given)
    status = ""
    for _ in range(12):                                                  # bis zu 24 Sekunden warten, bis sich der Tunnel bei Cloudflare meldet
        try:
            status = str((wt_cf("GET", f"/accounts/{acc}/cfd_tunnel/{tid}", tok, what="Schritt 5 von 5 (Tunnel prüfen)") or {}).get("status") or "")
        except ApiError:
            break
        if status == "healthy":
            break
        time.sleep(2)
    audit(req.user, f"Webseiten: Domain {host} über Cloudflare mit „{s['name']}“ verbunden (Tunnel: {status or 'unbekannt'})")
    return {"ok": True, "url": "https://" + host, "new_tunnel": created, "status": status, "healthy": status == "healthy", "log": wt_log(WT_OWN) if status != "healthy" else []}


def api_web_tunnel_token(req):
    """Eigener Tunnel mit dem Schlüssel aus dem Cloudflare-Konto. Leer = entfernen."""
    web_need_enabled()
    tok = str(req.body.get("token") or "").strip()
    with WEB_LOCK:
        if not tok:
            wt_remove_unit(WT_OWN)
            try:
                os.remove(WT_ENV)
            except OSError:
                pass
            web_save(cf={})
            web_apply()
            audit(req.user, "Webseiten: eigener Tunnel entfernt")
            return {"ok": True}
        if not wt_bin():
            raise ApiError("Dafür muss zuerst das Tunnel-Programm installiert werden.")
        if tok.lower().startswith(("cloudflared ", "sudo ")) or " " in tok:
            m = re.search(r"(eyJ[A-Za-z0-9+/_=\-]{50,})", tok)
            tok = m.group(1) if m else tok                              # Aus dem Installationsbefehl von Cloudflare den Schlüssel herausholen
        if not WT_TOKEN_RE.match(tok):
            raise ApiError("Das sieht nicht wie ein Tunnel-Schlüssel aus. Er beginnt mit „eyJ“ und ist sehr lang (aus dem Cloudflare-Konto kopieren).")
        wt_install_token(tok)
    audit(req.user, "Webseiten: eigener Tunnel eingerichtet")
    return {"ok": True}


def wt_log(name):
    rc, out, err = run(["journalctl", "-u", name + ".service", "-n", "25", "--no-pager", "-o", "cat"], timeout=15)
    return [re.sub(r"eyJ[A-Za-z0-9+/_=\-]{20,}", "…", x)[:240] for x in (out or "").splitlines()[-25:]]


def api_web_tunnel_log(req):
    web_need_enabled()
    sid = str(req.body.get("id") or "")
    name = wt_qname(web_site(sid)["id"]) if sid else WT_OWN
    return {"lines": wt_log(name), "active": wt_active(name)}


def api_web_tunnel_ext(req):
    """Anderer Tunnel (playit, eigener …): Das ServerPanel hält nur die Abholstelle auf 127.0.0.1 bereit, um den Rest kümmert sich der Nutzer."""
    web_need_enabled()
    on = bool(req.body.get("on"))
    with WEB_LOCK:
        old = web_cfg()["tunnel_ext"]
        if on and not web_nginx():
            raise ApiError("Dafür muss zuerst nginx installiert werden.")
        web_save(tunnel_ext=on)
        try:
            web_apply()
        except ApiError:
            web_save(tunnel_ext=old)
            raise
    audit(req.user, "Webseiten: Abholstelle für eigenen Tunnel " + ("an" if on else "aus"))
    return {"ok": True}


def api_web_quick(req):
    web_need_enabled()
    on = bool(req.body.get("on"))
    with WEB_LOCK:
        s = dict(web_site(req.body.get("id")))
        if on:
            if not wt_bin():
                raise ApiError("Dafür muss zuerst das Tunnel-Programm installiert werden.")
            if not web_nginx():
                raise ApiError("Dafür muss zuerst nginx installiert werden.")
        sites = dict(web_cfg()["sites"])
        s["quick"] = on
        sites[s["id"]] = s
        web_commit(sites)
        if on:
            wt_write_unit(wt_qname(s["id"]), wt_unit_text("ServerPanel Schnelltunnel " + s["id"], wt_exec_quick(s)))
            rc, out, err = run(["systemctl", "enable", "--now", wt_qname(s["id"]) + ".service"], timeout=60)
            if rc != 0:
                raise ApiError("Der Tunnel lässt sich nicht starten: " + (err or out).strip()[-200:])
        else:
            wt_remove_unit(wt_qname(s["id"]))
    audit(req.user, f"Webseiten: Schnelltunnel für „{s['name']}“ {'an' if on else 'aus'}")
    return {"ok": True}


