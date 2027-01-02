# Datei: py/webseiten/tunnel.py
# Webseiten, Tunnel und Konten: Seiten ohne Portfreigabe im Router erreichbar machen. Mehrere Anbieter-Konten, je Konto eigener Schlüssel und eigener Dienst.

# ---- Tunnel (Cloudflare): Webseiten erreichbar machen, ohne im Router Ports freizugeben
WT_BIN = "/usr/local/bin/cloudflared"
WT_ENV = "/etc/serverpanel-tunnel.env"
WT_UNIT_DIR = "/etc/systemd/system"
WT_PORT = 18081                                                      # nur auf 127.0.0.1: hier holt der Tunnel die Seiten ab
WT_OWN = "serverpanel-tunnel"
WT_TOKEN_RE = re.compile(r"^[A-Za-z0-9+/_=\-]{60,3000}$")
WK_DIR = "/etc/serverpanel/konten"                                   # Schlüssel und Dienst-Umgebungen neuer Konten (Ordner 0700, Dateien 0600, nur root)
CF_TOKEN_FILE = "/etc/serverpanel-cf.token"                          # das erste Konto („alt“) behält seine bisherigen Dateien
CF_TOKEN_RE = re.compile(r"^[A-Za-z0-9_\-]{20,80}$")
WK_KID_RE = re.compile(r"^(alt|[a-z0-9]{4,12})$")
WK_PROV = {"cloudflare": ("Cloudflare", "tunnel"), "ngrok": ("ngrok", "tunnel"), "tailscale": ("Tailscale", "tunnel"),
           "ionos": ("IONOS", "dns"), "godaddy": ("GoDaddy", "dns"), "strato": ("Strato", "dns")}
WT_URL_RE = re.compile(r"https://([a-z0-9][a-z0-9\-]{3,60})\.trycloudflare\.com")


def wt_bin():
    return WT_BIN if os.path.exists(WT_BIN) else (shutil.which("cloudflared") or "")


def wt_qname(sid):
    return f"serverpanel-qtunnel-{sid}"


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


def wt_exec_quick(s):
    return f"{wt_bin()} tunnel --no-autoupdate --metrics 127.0.0.1:0 --url http://127.0.0.1:{WT_PORT} --http-host-header {s['domains'][0]}"


def wt_active(name):
    return run(["systemctl", "is-active", name + ".service"], timeout=15)[0] == 0


def wt_quick_url(sid):
    rc, out, err = run(["journalctl", "-u", wt_qname(sid) + ".service", "-n", "120", "--no-pager", "-o", "cat"], timeout=15)
    hits = WT_URL_RE.findall(out or "")
    hits = [h_ for h_ in hits if h_ != "api"]
    return f"https://{hits[-1]}.trycloudflare.com" if hits else ""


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
                wt_remove_unit(wt_qname(s["id"]))
                sites[s["id"]] = dict(s, quick=False)
                web_commit(sites)
                raise ApiError("Der Tunnel lässt sich nicht starten: " + (err or out).strip()[-200:])
        else:
            wt_remove_unit(wt_qname(s["id"]))
    audit(req.user, f"Webseiten: Schnelltunnel für „{s['name']}“ {'an' if on else 'aus'}")
    return {"ok": True}


