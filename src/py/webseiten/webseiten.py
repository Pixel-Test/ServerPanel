# Datei: py/webseiten/webseiten.py
# Webseiten (nginx): Webseiten anlegen und ausliefern, Passwortschutz, HTTPS (Let's Encrypt),
# Weiterleitungen, Vorderseite des Servers.

# ================================================================ WEBSEITEN (nginx: einfach und geschützt)
WEB_ROOT = "/srv/serverpanel-web"
WEB_CONF = "/etc/nginx/conf.d/serverpanel-web.conf"
WEB_FRONT = "/etc/nginx/conf.d/serverpanel-start.conf"
WEB_AUTH_DIR = "/etc/nginx/serverpanel-web-auth"
WEB_ACME = "/var/www/serverpanel-acme"
WEB_LOGS = "/var/log/nginx"
WEB_LE = "/etc/letsencrypt/live"
WEB_UPLOADS = os.path.join(DATA, "web_upload")
WEB_MAX_SITES = 30
WEB_SITE_MAX = 2 * 1024 ** 3
WEB_FW_ID = "5e8b1c74"
WEB_LOCK = threading.RLock()
WEB_HOST_RE = re.compile(r"^(?=.{1,253}$)[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*$")
WEB_NAME_RE = re.compile(r"^(?!\.)[^\x00-\x1f\x7f/\\<>:\"|?*]{1,200}\Z")                # Namen für neue Dateien
WEB_SEG_RE = re.compile(r"^(?!\.)[^\x00-\x1f\x7f/]{1,255}\Z")                          # vorhandene Dateien (auch aus ZIPs) müssen erreichbar bleiben
WEB_BLOCK_EXT = (".php", ".php3", ".php4", ".php5", ".php7", ".php8", ".phtml", ".phps", ".cgi", ".asp", ".aspx", ".jsp")
WEB_TEXT_EXT = (".html", ".htm", ".css", ".js", ".json", ".txt", ".xml", ".svg", ".md", ".webmanifest", ".csv")
WEB_LOCAL_TLD = (".local", ".lan", ".home", ".internal", ".localdomain", ".fritz.box", ".intranet", ".private", ".test", ".example", ".invalid", ".localhost")


def web_cfg():
    with cfg_lock:
        c = dict(CFG.get("web") or {})
    return {"enabled": bool(c.get("enabled")), "email": str(c.get("email") or ""), "tunnel_ext": bool(c.get("tunnel_ext")), "cf": dict(c["cf"]) if isinstance(c.get("cf"), dict) else {}, "sites": dict(c["sites"]) if isinstance(c.get("sites"), dict) else {}}


def web_save(**kw):
    with cfg_lock:
        c = dict(CFG.get("web") or {})
        c.update(kw)
        CFG["web"] = c
        save_config()


def web_need_enabled():
    if not web_cfg()["enabled"]:
        raise ApiError("Der Bereich „Webseiten“ ist in den Einstellungen ausgeschaltet.")


def web_nginx():
    return shutil.which("nginx") or ""


def web_certbot():
    return shutil.which("certbot") or ""


def web_group():
    for g in ("www-data", "nginx"):
        try:
            return grp.getgrnam(g).gr_gid
        except KeyError:
            pass
    return None


def web_site(sid):
    s = web_cfg()["sites"].get(str(sid))
    if not s:
        raise ApiError("Diese Webseite gibt es nicht.", 404)
    return s


def web_pub(sid):
    return os.path.join(WEB_ROOT, sid, "public")


def web_domain_clean(d):
    d = str(d or "").strip().lower().rstrip(".")
    if not d:
        raise ApiError("Bitte einen Namen oder eine Adresse eintragen.")
    try:
        return str(ipaddress.IPv4Address(d))
    except ValueError:
        pass
    if "*" in d or not WEB_HOST_RE.match(d):
        raise ApiError(f"„{d[:60]}“ ist kein gültiger Name. Erlaubt sind Buchstaben, Ziffern, Bindestriche und Punkte, zum Beispiel meine-seite.de (ohne http:// und ohne Schrägstrich).")
    return d


def web_public_name(d):
    """Kann es ein Zertifikat von Let's Encrypt geben? Nur für Namen im öffentlichen Internet."""
    if "." not in d or d.endswith(WEB_LOCAL_TLD):
        return False
    try:
        ipaddress.IPv4Address(d)
        return False
    except ValueError:
        return True


def web_hash(pw):
    lib = _load_crypt()
    with _crypt_lock:
        res = lib.crypt(pw.encode(), ("$6$" + secrets.token_hex(8)).encode())
    if not res:
        raise ApiError("Das Passwort konnte nicht verschlüsselt werden.", 500)
    return res.decode()


def web_site_clean(b, old, others):
    name = str(b.get("name") or "").strip()
    if not name or len(name) > 40 or any(ord(c) < 32 for c in name):
        raise ApiError("Bitte einen Namen eingeben (höchstens 40 Zeichen).")
    raw = b.get("domains")
    if isinstance(raw, str):
        raw = re.split(r"[,\s;]+", raw)
    if not isinstance(raw, list):
        raise ApiError("Bitte mindestens einen Namen oder eine Adresse eintragen.")
    doms = []
    for d in raw:
        if str(d).strip():
            d = web_domain_clean(d)
            if d not in doms:
                doms.append(d)
    if not doms or len(doms) > 5:
        raise ApiError("Bitte 1 bis 5 Namen oder Adressen eintragen.")
    for o in others:
        dup = set(doms) & set(o["domains"])
        if dup:
            raise ApiError(f"„{sorted(dup)[0]}“ gehört schon zur Webseite „{o['name']}“.")
    kind = b.get("kind") if b.get("kind") in ("static", "proxy") else (old or {}).get("kind", "static")
    port = 0
    if kind == "proxy":
        try:
            port = int(b.get("proxy_port"))
        except (TypeError, ValueError):
            raise ApiError("Bitte den Port des Programms angeben, zu dem weitergeleitet wird.")
        if not 1 <= port <= 65535 or port in (PORT, 80, 443, WT_PORT):
            raise ApiError("Dieser Port ist nicht erlaubt (nicht der des ServerPanels und nicht 80 oder 443).")
    auth = dict((old or {}).get("auth") or {})
    if b.get("auth_off") is True:
        auth = {}
    elif not str(b.get("auth_user") or "").strip() and (str(b.get("auth_pass") or "") or ("auth_user" in b and auth.get("hash"))):
        raise ApiError("Bitte auch einen Benutzernamen eingeben. Zum Ausschalten gibt es den Knopf „Passwortschutz ausschalten“.")
    elif str(b.get("auth_user") or "").strip():
        u = str(b["auth_user"]).strip()
        if not re.fullmatch(r"[A-Za-z0-9_.\-]{1,32}", u):
            raise ApiError("Der Benutzername darf nur Buchstaben, Ziffern, _ . und - enthalten (höchstens 32 Zeichen).")
        pw = str(b.get("auth_pass") or "")
        if pw:
            if len(pw) < 8 or len(pw) > 200 or any(ord(c) < 32 for c in pw):
                raise ApiError("Das Passwort braucht mindestens 8 Zeichen.")
            auth = {"user": u, "hash": web_hash(pw)}
        elif auth.get("hash"):
            auth["user"] = u
        else:
            raise ApiError("Bitte ein Passwort für den Schutz eingeben.")
    s = {"id": (old or {}).get("id") or secrets.token_hex(4), "name": name, "domains": doms, "kind": kind, "proxy_port": port, "listing": b.get("listing") is True and kind == "static", "auth": auth,
         "https": bool((old or {}).get("https")) and set(doms) == set((old or {}).get("domains") or []), "quick": bool((old or {}).get("quick")), "created": (old or {}).get("created") or int(time.time())}
    return s


def web_body(s):
    L = ["    server_tokens off;", "    limit_req zone=sp_web burst=60 nodelay;", '    add_header X-Content-Type-Options "nosniff" always;', '    add_header Referrer-Policy "strict-origin-when-cross-origin" always;']
    if s.get("auth", {}).get("hash"):
        L += ['    auth_basic "Geschuetzt";', f"    auth_basic_user_file {WEB_AUTH_DIR}/{s['id']}.htpasswd;"]
    if s["kind"] == "proxy":
        return L + ["    client_max_body_size 20m;", "    location / {", f"        proxy_pass http://127.0.0.1:{int(s['proxy_port'])};", "        proxy_http_version 1.1;", "        proxy_set_header Host $host;", "        proxy_set_header X-Real-IP $remote_addr;",
                    "        proxy_set_header X-Forwarded-For $remote_addr;", "        proxy_set_header X-Forwarded-Proto $scheme;", "        proxy_set_header Upgrade $http_upgrade;", "        proxy_set_header Connection $sp_conn_upgrade;", "        proxy_read_timeout 120s;", "    }"]
    return L + [f"    root {web_pub(s['id'])};", "    index index.html index.htm;", f"    autoindex {'on' if s.get('listing') else 'off'};", "    client_max_body_size 1k;", '    add_header X-Frame-Options "SAMEORIGIN" always;',
                "    location ~ /\\. {", "        deny all;", "    }", "    location / {", "        try_files $uri $uri/ =404;", "        limit_except GET HEAD {", "            deny all;", "        }", "    }"]


def web_v6_filter(text):
    """Ohne IPv6 im System (zum Beispiel ipv6.disable=1) lehnt nginx jede Zeile „listen [::]:…“ ab: dann werden diese Zeilen weggelassen."""
    if os.path.exists("/proc/net/if_inet6"):
        return text
    return "\n".join(x for x in text.split("\n") if not x.strip().startswith("listen [::]"))


def web_build(sites, tunnel=False):
    out = ["# Von ServerPanel erzeugt. Änderungen von Hand gehen beim nächsten Speichern verloren.", "limit_req_zone $binary_remote_addr zone=sp_web:10m rate=20r/s;", "map $http_upgrade $sp_conn_upgrade {", "    default upgrade;", "    '' close;", "}", "",
           ] + ([] if os.path.exists(WEB_FRONT) else ["# Unbekannte Namen bekommen keine Antwort", "server {", "    listen 80;", "    listen [::]:80;", "    server_name _;", "    return 444;", "}", ""])
    for s in sites:
        sid = s["id"]
        head = [f"    server_name {' '.join(s['domains'])};", f"    access_log {WEB_LOGS}/sp-{sid}.access.log;", f"    error_log {WEB_LOGS}/sp-{sid}.error.log warn;"]
        acme = ["    location ^~ /.well-known/acme-challenge/ {", f"        root {WEB_ACME};", "        default_type text/plain;", "        auth_basic off;", "    }"]
        out += [f"# {sid}", "server {", "    listen 80;", "    listen [::]:80;"] + head + acme
        if s.get("https"):
            out += ["    location / {", "        return 301 https://$host$request_uri;", "    }", "}", "", "server {", "    listen 443 ssl;", "    listen [::]:443 ssl;"] + head
            out += [f"    ssl_certificate {WEB_LE}/sp-{sid}/fullchain.pem;", f"    ssl_certificate_key {WEB_LE}/sp-{sid}/privkey.pem;", "    ssl_protocols TLSv1.2 TLSv1.3;", "    ssl_session_cache shared:SPWEB:10m;", "    ssl_session_timeout 1d;", "    ssl_session_tickets off;"] + acme
        out += web_body(s) + ["}", ""]
    if tunnel:
        own, ext = wt_own_set(), web_cfg()["tunnel_ext"]
        out += ["# Tunnel: nur von diesem Server selbst erreichbar (127.0.0.1)", "server {", f"    listen 127.0.0.1:{WT_PORT} default_server;", "    server_name _;", "    return 444;", "}", ""]
        for s in sites:
            if own or ext or s.get("quick"):
                cf = wk_site_cf(s["id"]) or s.get("quick")                # Cloudflare nennt die Besucher-IP anders als andere Tunnel
                out += [f"# tunnel {s['id']}", "server {", f"    listen 127.0.0.1:{WT_PORT};", f"    server_name {' '.join(s['domains'])};", f"    access_log {WEB_LOGS}/sp-{s['id']}.access.log;", f"    error_log {WEB_LOGS}/sp-{s['id']}.error.log warn;",
                        "    set_real_ip_from 127.0.0.1;", "    real_ip_header CF-Connecting-IP;" if cf else "    real_ip_header X-Forwarded-For;"] + ([] if cf else ["    real_ip_recursive on;"]) + web_body(s) + ["}", ""]
    return web_v6_filter("\n".join(out) + "\n")


def web_front_text():
    """Port 80 ohne Webseite: Aufruf per IP-Adresse oder Servername geht zur Anmeldung des ServerPanels (nur aus dem Heimnetz, alles andere bekommt keine Antwort)."""
    hn = socket.gethostname().strip().lower()
    name = ""
    if hn and WEB_HOST_RE.match(hn):
        name = '"~^' + re.escape(hn) + r'(\.(local|lan|home|internal|localdomain|fritz\.box))?$" 1;'
    scheme = "https" if TLS_ON else "http"
    return web_v6_filter("\n".join([
        "# Von ServerPanel erzeugt. Wer die Adresse des Servers ohne Port aufruft, landet bei der Anmeldung des ServerPanels.",
        "map $host $sp_start_host {", "    default 0;", "    localhost 1;", '    "~^[0-9]{1,3}(\\.[0-9]{1,3}){3}$" 1;', '    "~^\\[[0-9a-f:.]+\\]$" 1;'] + (["    " + name] if name else []) + ["}",
        "geo $sp_start_lan {", "    default 0;", "    127.0.0.0/8 1;", "    10.0.0.0/8 1;", "    172.16.0.0/12 1;", "    192.168.0.0/16 1;", "    169.254.0.0/16 1;", "    ::1/128 1;", "    fe80::/10 1;", "    fc00::/7 1;", "}",
        'map "$sp_start_host:$sp_start_lan" $sp_start_go {', "    default 0;", '    "1:1" 1;', "}", "",
        "server {", "    listen 80 default_server;", "    listen [::]:80 default_server;", "    server_name _;", "    server_tokens off;", "    access_log off;",
        "    if ($sp_start_go = 0) {", "        return 444;", "    }", "    location / {", f"        return 302 {scheme}://$host:{PORT}/;", "    }", "}", ""]))


def web_is_stock(path):
    """Ist das die mitgelieferte Willkommensseite von nginx? (Bei Debian steht „Welcome to nginx“ nur in der HTML-Datei, die Einstellung verweist darauf.)"""
    try:
        t = _read(path)
    except OSError:
        return False
    return "Welcome to nginx" in t or "index.nginx-debian.html" in t or "/usr/share/nginx/html" in t


def web_stock_off():
    """Die Willkommensseite von nginx braucht niemand. Gibt zurück, wie sich das rückgängig machen lässt."""
    undo = []
    stock = "/etc/nginx/sites-enabled/default"
    try:
        if os.path.islink(stock) and web_is_stock(os.path.realpath(stock)):
            tgt = os.readlink(stock)
            os.remove(stock)
            undo.append(lambda: os.symlink(tgt, stock))
        elif os.path.isfile(stock) and web_is_stock(stock):
            away = "/etc/nginx/sites-available/default.vom-serverpanel-aus"
            os.replace(stock, away)
            undo.append(lambda: os.replace(away, stock))
        confd = "/etc/nginx/conf.d/default.conf"
        if os.path.isfile(confd) and web_is_stock(confd):
            away = "/etc/nginx/default.conf.vom-serverpanel-aus"
            os.replace(confd, away)
            undo.append(lambda: os.replace(away, confd))
    except OSError:
        pass
    return undo


def web_front_sync():
    ng = web_nginx()
    if not ng:
        return
    with WEB_LOCK:
        text = web_front_text()
        had = _read(WEB_FRONT, None) if os.path.exists(WEB_FRONT) else None
        undo = web_stock_off()
        if had == text and not undo:
            return
        try:
            if had != text:
                web_write(WEB_FRONT, text, 0o644)
            rc, out, err = run([ng, "-t"], timeout=30)
        except OSError:
            rc, out, err = 1, "", "Schreiben nicht möglich"
        if rc != 0:                                                    # nginx mag es nicht (zum Beispiel hat eine eigene Seite schon Port 80): alles wie vorher lassen
            try:
                if had is None:
                    os.remove(WEB_FRONT)
                else:
                    web_write(WEB_FRONT, had, 0o644)
            except OSError:
                pass
            for u in undo:
                try:
                    u()
                except OSError:
                    pass
            audit("system", "Startadresse: nginx lehnt sie ab, es bleibt alles beim Alten: " + (err or out).strip()[-150:])
            return
        if web_active():
            run(["systemctl", "reload", "nginx"], timeout=60)
        audit("system", "Startadresse: die IP-Adresse ohne Port führt jetzt zur Anmeldung des ServerPanels")


def web_chown(path, mode):
    gid = web_group()
    try:
        os.chmod(path, mode)
        if gid is not None:
            os.chown(path, 0, gid)
    except OSError:
        pass


def web_fix_perms(sid):
    base = os.path.join(WEB_ROOT, sid)
    for d, dirs, files in os.walk(base):
        web_chown(d, 0o750)
        for f in files:
            web_chown(os.path.join(d, f), 0o640)


def web_write(path, text, mode=0o640):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(text)
    web_chown(tmp, mode)
    os.replace(tmp, path)


def web_active():
    return run(["systemctl", "is-active", "nginx"], timeout=15)[0] == 0


def web_apply():
    """Schreibt die nginx-Einstellungen, prüft sie und lädt nginx neu. Bei einem Fehler bleibt der alte Stand."""
    web_front_sync()
    c = web_cfg()
    ng = web_nginx()
    sites = sorted(c["sites"].values(), key=lambda x: x["name"].lower())
    old = _read(WEB_CONF, None) if os.path.exists(WEB_CONF) else None
    if c["enabled"] and sites:
        if not ng:
            raise ApiError("nginx ist nicht installiert.")
        os.makedirs(WEB_ACME, exist_ok=True)
        web_chown(WEB_ACME, 0o755)
        os.makedirs(WEB_AUTH_DIR, exist_ok=True)
        web_chown(WEB_AUTH_DIR, 0o750)
        keep = set()
        for s in sites:
            if s.get("auth", {}).get("hash"):
                web_write(f"{WEB_AUTH_DIR}/{s['id']}.htpasswd", f"{s['auth']['user']}:{s['auth']['hash']}\n")
                keep.add(s["id"] + ".htpasswd")
        for f in os.listdir(WEB_AUTH_DIR):
            if f not in keep:
                try:
                    os.remove(os.path.join(WEB_AUTH_DIR, f))
                except OSError:
                    pass
        web_write(WEB_CONF, web_build(sites, wt_wanted(sites)), 0o644)
        rc, out, err = run([ng, "-t"], timeout=30)
        if rc != 0:
            if old is None:
                try:
                    os.remove(WEB_CONF)
                except OSError:
                    pass
            else:
                web_write(WEB_CONF, old, 0o644)
            raise ApiError("nginx hat die Einstellungen abgelehnt, es bleibt alles beim Alten: " + (err or out).strip()[-300:])
    else:
        try:
            os.remove(WEB_CONF)
        except OSError:
            pass
        if not ng or not web_active():
            return
    if not ng:
        return
    if web_active():
        rc, out, err = run(["systemctl", "reload", "nginx"], timeout=60)
    else:
        rc, out, err = run(["systemctl", "enable", "--now", "nginx"], timeout=60)
    if rc != 0:
        raise ApiError("nginx lässt sich nicht starten: " + (err or out).strip()[-300:] + " (Oft belegt ein anderes Programm Port 80 oder 443.)")


def web_commit(sites):
    """Neue Webseiten-Liste übernehmen und anwenden; scheitert das, wird die alte wiederhergestellt."""
    old = web_cfg()["sites"]
    web_save(sites=sites)
    try:
        web_apply()
    except ApiError:
        web_save(sites=old)
        try:
            web_apply()
        except ApiError:
            pass
        raise


def web_index_html(name):
    n = name.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return f"""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{n}</title>
<style>
body{{font-family:system-ui,sans-serif;margin:0;min-height:100vh;display:grid;place-items:center;background:#0f172a;color:#e2e8f0}}
main{{max-width:34rem;padding:2rem;text-align:center}}
h1{{font-size:2.2rem;margin:0 0 .5rem}}
p{{color:#94a3b8;line-height:1.6}}
</style>
</head>
<body>
<main>
<h1>{n}</h1>
<p>Diese Webseite läuft auf deinem eigenen Server. Ersetze diese Startseite im ServerPanel unter „Webseiten“ durch deine eigene.</p>
</main>
</body>
</html>
"""


def web_dirsize(p, limit=10 ** 12):
    n = c = 0
    for d, dirs, files in os.walk(p):
        for f in files:
            try:
                n += os.lstat(os.path.join(d, f)).st_size
                c += 1
            except OSError:
                pass
        if n > limit:
            break
    return n, c


def web_cert_end(sid):
    pem = f"{WEB_LE}/sp-{sid}/fullchain.pem"
    rc, out, err = run(["openssl", "x509", "-enddate", "-noout", "-in", pem], timeout=10)
    m = re.search(r"notAfter=(.+)", out or "")
    if rc != 0 or not m:
        return 0
    try:
        return int(datetime.strptime(m.group(1).strip(), "%b %d %H:%M:%S %Y %Z").replace(tzinfo=_tz.utc).timestamp())
    except ValueError:
        return 0


def web_fw_status():
    mode = fw_mode()
    res = {"mode": mode, "http": "any", "https": "any"}
    try:
        if mode == "ufw":
            cfg = fwu_cfg()
            if cfg["enabled"] and fwu_defaults() in ("deny", "reject", ""):
                mine = {"lan_only": False, "rules": [dict(r, on=True) for r in cfg["rules"] if not r.get("raw")]}
                for k, p in (("http", 80), ("https", 443)):
                    res[k] = fw_port_status(mine, p, "tcp", -1, False)
        elif mode == "nft":
            cfg = fw_cfg()
            if cfg["enabled"]:
                ssh = fw_ssh_port()
                for k, p in (("http", 80), ("https", 443)):
                    res[k] = fw_port_status(cfg, p, "tcp", ssh)
    except (ApiError, OSError, ValueError):
        pass
    return res


def web_view(s):
    sid = s["id"]
    size, files = web_dirsize(web_pub(sid)) if s["kind"] == "static" else (0, 0)
    urls = [("https://" if s.get("https") else "http://") + d for d in s["domains"]]
    return {"id": sid, "name": s["name"], "domains": s["domains"], "kind": s["kind"], "proxy_port": s.get("proxy_port") or 0, "listing": bool(s.get("listing")), "auth_user": (s.get("auth") or {}).get("user", "") if (s.get("auth") or {}).get("hash") else "",
            "https": bool(s.get("https")), "cert_end": web_cert_end(sid) if s.get("https") else 0, "https_possible": all(web_public_name(d) for d in s["domains"]), "size": size, "files": files, "urls": urls,
            "quick": {"on": bool(s.get("quick")), "active": bool(s.get("quick")) and wt_active(wt_qname(sid)), "url": wt_quick_url(sid) if s.get("quick") and wt_active(wt_qname(sid)) else ""},
            "cf_hosts": [x["host"] for x in wk_hosts_of(sid) if x["kind"] == "tunnel" and x["host"] in s["domains"]],
            "verb": [x for x in wk_hosts_of(sid) if x["host"] in s["domains"]],
            "has_prev": s["kind"] == "static" and os.path.isdir(web_pub(sid) + ".prev"),
            "has_index": os.path.exists(os.path.join(web_pub(sid), "index.html")) or os.path.exists(os.path.join(web_pub(sid), "index.htm")) if s["kind"] == "static" else True}


def web_busy_ports():
    res = {}
    try:
        for p in fw_listening():
            if p["proto"] == "tcp" and p["port"] in (80, 443) and "nginx" not in (p.get("program") or ""):
                res[p["port"]] = p.get("program") or "ein anderes Programm"
    except (OSError, ValueError, KeyError):
        pass
    return res


def api_web(req):
    c = web_cfg()
    if not c["enabled"]:
        return {"enabled": False}
    ng = web_nginx()
    ver = ""
    if ng:
        _rc, _out, _err = run([ng, "-v"], timeout=10)
        ver = (_err or _out or "").strip().replace("nginx version: ", "")
    return {"enabled": True, "nginx": {"installed": bool(ng), "version": ver, "active": bool(ng) and web_active()}, "certbot": bool(web_certbot()), "email": c["email"], "apt": apt_ok(), "root": WEB_ROOT,
            "sites": [web_view(s) for s in sorted(c["sites"].values(), key=lambda x: x["name"].lower())], "fw": web_fw_status(), "busy": web_busy_ports(), "panel_port": PORT, "tunnel": wt_view()}


def api_web_set(req):
    on = bool(req.body.get("enabled"))
    with WEB_LOCK:
        web_save(enabled=on)
        try:
            web_apply()
        except ApiError as e:
            if on:
                raise
            audit(req.user, "Webseiten: ausgeschaltet, nginx meldet: " + e.msg[:100])
        wt_sync()
    audit(req.user, "Webseiten: " + ("AN" if on else "AUS"))
    return {"ok": True, "enabled": on}


def api_web_install(req):
    what = req.body.get("what")
    if what not in ("nginx", "certbot"):
        raise ApiError("Ungültige Auswahl.")
    if not apt_ok():
        raise ApiError("Dieses System hat kein apt-get. Installiere " + what + " von Hand.")
    with WEB_LOCK:
        rc, out, err = run(APT + ["install", "-y", "-q", what], timeout=900)
        if rc != 0:
            raise ApiError("Die Installation hat nicht geklappt: " + _apt_msg(out, err))
        if what == "nginx":
            web_stock_off()                                               # Die Willkommensseite von nginx braucht niemand
            web_front_sync()
            run(["systemctl", "enable", "--now", "nginx"], timeout=60)
    audit(req.user, "Webseiten: " + what + " installiert")
    return {"ok": True}


def api_web_site_save(req):
    web_need_enabled()
    b = req.body
    with WEB_LOCK:
        c = web_cfg()
        sites = dict(c["sites"])
        sid = str(b.get("id") or "")
        old = sites.get(sid) if sid else None
        if sid and not old:
            raise ApiError("Diese Webseite gibt es nicht.", 404)
        if not old and len(sites) >= WEB_MAX_SITES:
            raise ApiError("Es sind höchstens 30 Webseiten möglich.")
        s = web_site_clean(b, old, [x for k, x in sites.items() if k != sid])
        if not old and not web_nginx():
            raise ApiError("Dafür muss zuerst nginx installiert werden.")
        if s["kind"] == "static":
            pub = web_pub(s["id"])
            os.makedirs(pub, exist_ok=True)
            if not old and not os.listdir(pub):
                with open(os.path.join(pub, "index.html"), "w") as f:
                    f.write(web_index_html(s["name"]))
            web_fix_perms(s["id"])
        sites[s["id"]] = s
        web_commit(sites)
        if s.get("quick") and wt_bin():                                  # Adresse geändert: Schnelltunnel mit neuem Namen neu starten
            wt_write_unit(wt_qname(s["id"]), wt_unit_text("ServerPanel Schnelltunnel " + s["id"], wt_exec_quick(s)))
            run(["systemctl", "restart", wt_qname(s["id"]) + ".service"], timeout=60)
    audit(req.user, f"Webseiten: „{s['name']}“ {'geändert' if old else 'angelegt'} ({', '.join(s['domains'])})")
    return {"ok": True, "id": s["id"]}


def api_web_site_delete(req):
    web_need_enabled()
    b = req.body
    with WEB_LOCK:
        s = web_site(b.get("id"))
        sites = dict(web_cfg()["sites"])
        sites.pop(s["id"], None)
        web_commit(sites)
        wk_forget_site(s["id"])
        if s.get("quick"):
            wt_remove_unit(wt_qname(s["id"]))
        if s.get("https") and web_certbot():
            run(["certbot", "delete", "--cert-name", "sp-" + s["id"], "--non-interactive"], timeout=120)
        if b.get("files") is True:
            shutil.rmtree(os.path.join(WEB_ROOT, s["id"]), ignore_errors=True)
    audit(req.user, f"Webseiten: „{s['name']}“ entfernt{' (Dateien gelöscht)' if b.get('files') is True else ''}")
    return {"ok": True}


def api_web_https(req):
    web_need_enabled()
    b = req.body
    if b.get("accept") is not True:
        raise ApiError("Bitte stimme den Nutzungsbedingungen von Let's Encrypt zu.")
    if not web_certbot():
        raise ApiError("Dafür muss zuerst certbot installiert werden.")
    email = str(b.get("email") or "").strip()
    if email and not re.fullmatch(r"[^@\s,;'\"\\]{1,64}@[A-Za-z0-9.-]{1,200}\.[A-Za-z]{2,}", email):
        raise ApiError("Die E-Mail-Adresse stimmt nicht.")
    with WEB_LOCK:
        s = dict(web_site(b.get("id")))
        if not all(web_public_name(d) for d in s["domains"]):
            raise ApiError("Ein Zertifikat gibt es nur für Namen im Internet (zum Beispiel meine-seite.de), nicht für IP-Adressen oder Namen wie .local oder .lan.")
        for d in s["domains"]:
            try:
                socket.getaddrinfo(d, 80)
            except OSError:
                raise ApiError(f"Der Name „{d}“ zeigt noch nirgendwohin. Lege beim Anbieter deiner Domain einen A-Eintrag auf die öffentliche IP-Adresse deines Routers an und warte einige Minuten.")
        sites = dict(web_cfg()["sites"])
        s["https"] = False
        sites[s["id"]] = s
        web_commit(sites)                                              # Zuerst muss die Seite über HTTP erreichbar sein (Prüfdatei)
        cmd = ["certbot", "certonly", "--webroot", "-w", WEB_ACME, "--cert-name", "sp-" + s["id"], "--non-interactive", "--agree-tos", "--keep-until-expiring", "--deploy-hook", "systemctl reload nginx"]
        cmd += ["--email", email] if email else ["--register-unsafely-without-email"]
        for d in s["domains"]:
            cmd += ["-d", d]
        rc, out, err = run(cmd, timeout=300)
        if rc != 0:
            tail = ((err or "") + (out or "")).strip().splitlines()
            msg = " ".join(x.strip() for x in tail[-4:])[-400:]
            raise ApiError("Let's Encrypt hat kein Zertifikat ausgestellt: " + msg + " (Prüfe: Zeigt der Name auf deine IP? Sind Port 80 und 443 im Router auf diesen Server weitergeleitet und in der Firewall offen?)")
        s["https"] = True
        sites[s["id"]] = s
        try:
            web_commit(sites)
        except ApiError:
            raise
        if email:
            web_save(email=email)
    audit(req.user, f"Webseiten: HTTPS für „{s['name']}“ eingerichtet")
    return {"ok": True}


def api_web_https_off(req):
    web_need_enabled()
    with WEB_LOCK:
        s = dict(web_site(req.body.get("id")))
        sites = dict(web_cfg()["sites"])
        s["https"] = False
        sites[s["id"]] = s
        web_commit(sites)
        if web_certbot():
            run(["certbot", "delete", "--cert-name", "sp-" + s["id"], "--non-interactive"], timeout=120)
    audit(req.user, f"Webseiten: HTTPS für „{s['name']}“ ausgeschaltet")
    return {"ok": True}


def api_web_firewall(req):
    """Port 80 und 443 in der vorhandenen Firewall freigeben."""
    web_need_enabled()
    mode = fw_mode()
    rule = {"id": WEB_FW_ID, "name": "Webseiten", "proto": "tcp", "ports": "80,443", "src": "any", "action": "accept", "on": True}
    with fw_lock:
        if mode == "ufw":
            if not fwu_active():
                raise ApiError("Die Firewall ist aus, es ist nichts blockiert.")
            if any(r["id"] == WEB_FW_ID for r in fwu_rules()):
                return {"ok": True}
            for c in fwu_add_cmds(rule):
                rc, out, err = run(c, timeout=60)
                if rc != 0:
                    raise ApiError("ufw hat die Freigabe abgelehnt: " + (err or out).strip()[-200:])
        elif mode == "nft":
            cfg = fw_cfg()
            if not cfg["enabled"]:
                raise ApiError("Die Firewall ist aus, es ist nichts blockiert.")
            if FW_PENDING:
                raise ApiError("In der Firewall wartet noch eine Änderung auf Bestätigung. Bestätige sie zuerst im Bereich Netzwerk.")
            if not any(r.get("id") == WEB_FW_ID for r in cfg["rules"]):
                cfg["rules"].append(rule)
                fw_load(cfg)
                with cfg_lock:
                    CFG["fw"] = cfg
                    save_config()
                fw_write_persist(cfg, fw_ssh_port())
        else:
            raise ApiError("Auf diesem Server läuft firewalld. Gib dort die Dienste „http“ und „https“ frei (firewall-cmd --permanent --add-service=http --add-service=https).")
    audit(req.user, "Webseiten: Port 80 und 443 in der Firewall freigegeben")
    return {"ok": True}


