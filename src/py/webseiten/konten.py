# Datei: py/webseiten/konten.py
# Webseiten, Konten: mehrere Konten je Anbieter (Tunnel: Cloudflare, ngrok, Tailscale; Domain/DNS: IONOS, GoDaddy, Strato).
# Jedes Konto hat seinen eigenen Schlüssel (nur root lesbar, wird nie angezeigt oder protokolliert) und, bei Tunneln, einen eigenen Dienst.

# ---- Konten: Verwaltung
def wk_migrate():
    """Das bisherige einzelne Cloudflare-Konto wird zum Konto „alt“ (gleiche Dateien, gleicher Dienst: nichts geht kaputt)."""
    with cfg_lock:
        w = dict(CFG.get("web") or {})
        k = dict(w.get("konten") or {})
        cf = w.get("cf") if isinstance(w.get("cf"), dict) else {}
        if "alt" in k or not (cf or os.path.exists(WT_ENV) or os.path.exists(CF_TOKEN_FILE)):
            return
        k["alt"] = {"prov": "cloudflare", "label": "Cloudflare", "hosts": dict(cf.get("hosts") or {}), "meta": {"account": cf.get("account") or "", "tunnel": cf.get("tunnel") or "", "manual": not cf.get("tunnel")}}
        w["konten"], w["cf"] = k, {}
        CFG["web"] = w
        save_config()


def wk_all():
    wk_migrate()
    with cfg_lock:
        k = (CFG.get("web") or {}).get("konten")
        return {a: dict(b) for a, b in k.items() if WK_KID_RE.match(str(a)) and isinstance(b, dict) and b.get("prov") in WK_PROV} if isinstance(k, dict) else {}


def wk_get(kid):
    r = wk_all().get(str(kid or ""))
    if not r:
        raise ApiError("Dieses Konto gibt es nicht.", 404)
    r["id"] = str(kid)
    return r


def wk_kind(rec):
    return WK_PROV[rec["prov"]][1]


def wk_put(kid, rec):
    with cfg_lock:
        w = dict(CFG.get("web") or {})
        k = dict(w.get("konten") or {})
        k[kid] = {x: y for x, y in rec.items() if x != "id"}
        w["konten"] = k
        CFG["web"] = w
        save_config()


def wk_drop(kid):
    with cfg_lock:
        w = dict(CFG.get("web") or {})
        k = dict(w.get("konten") or {})
        k.pop(kid, None)
        w["konten"] = k
        CFG["web"] = w
        save_config()


def wk_unit(kid):
    return WT_OWN if kid == "alt" else "serverpanel-tunnel-" + kid


def wk_envf(kid):
    return WT_ENV if kid == "alt" else f"{WK_DIR}/{kid}.env"


def wk_tokf(kid):
    return CF_TOKEN_FILE if kid == "alt" else f"{WK_DIR}/{kid}.token"


def wk_write(path, text):
    """Geheimnis speichern: Ordner nur für root, Datei 0600, keine Links."""
    d = os.path.dirname(path)
    if d == WK_DIR:
        os.makedirs(WK_DIR, mode=0o700, exist_ok=True)
        os.chmod(WK_DIR, 0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.chmod(path, 0o600)


def wk_secret(kid):
    try:
        return open(wk_tokf(kid)).read().strip()
    except OSError:
        return ""


def wk_rm_files(kid):
    for p in (wk_envf(kid), wk_tokf(kid)):
        try:
            os.remove(p)
        except OSError:
            pass


def wk_tunnels():
    return {a: b for a, b in wk_all().items() if wk_kind(b) == "tunnel"}


def wt_own_set():
    return any(os.path.exists(wk_envf(a)) for a in wk_tunnels())


def wt_wanted(sites):
    return wt_own_set() or web_cfg()["tunnel_ext"] or any(s.get("quick") for s in sites)


def wk_site_cf(sid):
    """Kommen die Besucher dieser Webseite über Cloudflare (dann steht die Besucher-IP im Cloudflare-Kopf)?"""
    t = wk_tunnels()
    cfk = [b for b in t.values() if b["prov"] == "cloudflare"]
    own = any(sid in (b.get("hosts") or {}).values() for b in cfk)
    manual = any((b.get("meta") or {}).get("manual") for b in cfk)
    other = any(sid in (b.get("hosts") or {}).values() for b in t.values() if b["prov"] != "cloudflare")
    return own or manual or (bool(cfk) and not other)


def wk_live_hosts(rec, sites):
    """Nur Adressen, die noch bei ihrer Webseite stehen (gelöschte oder entfernte zählen nicht)."""
    return {h_: s_ for h_, s_ in (rec.get("hosts") or {}).items() if s_ in sites and h_ in sites[s_]["domains"]}


def wk_forget_site(sid):
    for kid, rec in wk_all().items():
        hosts = rec.get("hosts") or {}
        if sid in hosts.values():
            rec["hosts"] = {h_: s_ for h_, s_ in hosts.items() if s_ != sid}
            wk_put(kid, rec)


def wk_hosts_of(sid):
    res = []
    for a, b in wk_all().items():
        for h_, s_ in (b.get("hosts") or {}).items():
            if s_ == sid:
                res.append({"host": h_, "konto": a, "prov": b["prov"], "name": WK_PROV[b["prov"]][0], "label": b.get("label") or WK_PROV[b["prov"]][0], "kind": wk_kind(b)})
    return res


# ---- Dienste der Tunnel-Konten
def wt_unit_text(desc, execstart, env="", extra=None):
    L = ["[Unit]", f"Description={desc}", "After=network-online.target", "Wants=network-online.target", "", "[Service]", "DynamicUser=yes", "Environment=HOME=/tmp"]
    if env:
        L.append(f"EnvironmentFile={env}")
    L += list(extra or [])
    L += [f"ExecStart={execstart}", "Restart=on-failure", "RestartSec=5", "NoNewPrivileges=yes", "ProtectSystem=strict", "ProtectHome=yes", "PrivateTmp=yes", "PrivateDevices=yes", "ProtectKernelTunables=yes",
          "ProtectKernelModules=yes", "ProtectControlGroups=yes", "RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX AF_NETLINK", "CapabilityBoundingSet=", "SystemCallArchitectures=native", "MemoryMax=300M", "", "[Install]", "WantedBy=multi-user.target", ""]
    return "\n".join(L)


def wk_prog(prov):
    """Programm des Anbieters: Pfad, sonst leer."""
    if prov == "cloudflare":
        return wt_bin()
    if prov == "ngrok":
        return shutil.which("ngrok") or ""
    if prov == "tailscale":
        return (shutil.which("tailscale") or "") if shutil.which("tailscaled") else ""
    return "x"


def wk_unit_for(kid, rec):
    """Dienstdatei eines Tunnel-Kontos. Gibt (Text, Umgebungs-Datei) zurück."""
    p, m = rec["prov"], rec.get("meta") or {}
    prog = wk_prog(p)
    if p == "cloudflare":
        return wt_unit_text("ServerPanel Tunnel (Cloudflare) " + kid, f"{prog} tunnel --no-autoupdate --metrics 127.0.0.1:0 run", wk_envf(kid))
    if p == "ngrok":
        return wt_unit_text("ServerPanel Tunnel (ngrok) " + kid, f"{prog} http --url=https://{m['host']} --log=stdout 127.0.0.1:{WT_PORT}", wk_envf(kid))
    tsd, name = shutil.which("tailscaled"), "serverpanel-ts-" + kid
    sock = f"/run/{name}/ts.sock"
    script = (f"{tsd} --tun=userspace-networking --state=/var/lib/{name}/ts.state --socket={sock} & sleep 4; "
              f"{prog} --socket={sock} up --authkey=$$TS_AUTHKEY --hostname={m['hostname']} --accept-dns=false; {prog} --socket={sock} funnel --bg {WT_PORT}; wait")
    return wt_unit_text("ServerPanel Tunnel (Tailscale) " + kid, "/bin/sh -c '" + script + "'", wk_envf(kid), [f"StateDirectory={name}", f"RuntimeDirectory={name}"])


def wk_start(kid, rec, restart=False):
    wt_write_unit(wk_unit(kid), wk_unit_for(kid, rec))
    rc, out, err = run(["systemctl", "enable", "--now", wk_unit(kid) + ".service"], timeout=60)
    if restart:
        run(["systemctl", "restart", wk_unit(kid) + ".service"], timeout=60)
    if rc != 0:
        raise ApiError("Der Tunnel lässt sich nicht starten: " + (err or out).strip()[-200:])


def wt_sync():
    """Tunnel starten oder anhalten, je nachdem, ob Webseiten an sind."""
    c = web_cfg()
    for kid, rec in wk_tunnels().items():
        on = c["enabled"] and bool(wk_prog(rec["prov"]))
        if not os.path.exists(wk_envf(kid)):
            continue
        try:
            wt_write_unit(wk_unit(kid), wk_unit_for(kid, rec))
        except (OSError, KeyError):
            pass
        run(["systemctl", "enable", "--now", wk_unit(kid) + ".service"] if on else ["systemctl", "disable", "--now", wk_unit(kid) + ".service"], timeout=60)
    on = c["enabled"] and bool(wt_bin())
    for s in c["sites"].values():
        if s.get("quick"):
            try:
                wt_write_unit(wt_qname(s["id"]), wt_unit_text("ServerPanel Schnelltunnel " + s["id"], wt_exec_quick(s)))
            except OSError:
                pass
            run(["systemctl", "enable", "--now", wt_qname(s["id"]) + ".service"] if on else ["systemctl", "disable", "--now", wt_qname(s["id"]) + ".service"], timeout=60)


def wk_install(kid, rec, envtext):
    """Schlüssel für den Dienst speichern, nginx-Abholstelle anlegen, Dienst starten. Bei einem Fehler bleibt alles wie vorher."""
    envp = wk_envf(kid)
    old = _read(envp, None) if os.path.exists(envp) else None
    wk_write(envp, envtext)
    try:
        web_apply()
    except ApiError:
        if old is None:
            os.remove(envp)
        else:
            wk_write(envp, old)
        raise
    wk_start(kid, rec, restart=True)


def wk_status(kid, rec):
    if wk_kind(rec) == "tunnel":
        return {"set": os.path.exists(wk_envf(kid)), "active": os.path.exists(wk_envf(kid)) and wt_active(wk_unit(kid))}
    return {"set": True, "active": True}


def wt_view():
    b = wt_bin()
    ver = ""
    if b:
        rc, out, err = run([b, "--version"], timeout=10)
        m = re.search(r"version\s+(\S+)", out or "")
        ver = m.group(1) if m else ""
    c = web_cfg()
    konten, hosts, any_active = [], [], False
    for kid, rec in sorted(wk_all().items(), key=lambda x: (WK_PROV[x[1]["prov"]][1] != "tunnel", x[0])):
        st = wk_status(kid, rec)
        hs = [{"host": h_, "site": s_, "name": c["sites"][s_]["name"]} for h_, s_ in (rec.get("hosts") or {}).items() if s_ in c["sites"] and h_ in c["sites"][s_]["domains"]]
        meta = rec.get("meta") or {}
        k = wk_kind(rec)
        if k == "tunnel":
            hosts += hs
            any_active = any_active or st["active"]
        konten.append({"id": kid, "prov": rec["prov"], "name": WK_PROV[rec["prov"]][0], "kind": k, "label": str(rec.get("label") or WK_PROV[rec["prov"]][0]), "hosts": hs, "set": st["set"], "active": st["active"],
                       "prog": bool(wk_prog(rec["prov"])), "token": os.path.exists(wk_tokf(kid)), "manual": bool(meta.get("manual")), "ip": str(meta.get("ip") or ""), "at": meta.get("at") or 0, "err": str(meta.get("err") or ""), "host": str(meta.get("host") or "")})
    return {"installed": bool(b), "version": ver, "ext": c["tunnel_ext"], "hosts": hosts, "konten": konten, "own": {"set": wt_own_set(), "active": any_active},
            "progs": {"cloudflare": bool(b), "ngrok": bool(wk_prog("ngrok")), "tailscale": bool(wk_prog("tailscale"))}, "port": WT_PORT,
            "provs": [{"id": a, "name": n, "kind": k} for a, (n, k) in WK_PROV.items()]}


def wk_label(b, prov):
    t = re.sub(r"[\x00-\x1f\x7f<>]", "", str(b.get("label") or "")).strip()[:40]
    return t or WK_PROV[prov][0]


def wk_new_id():
    taken = set(wk_all())
    while True:
        k = "k" + secrets.token_hex(3)
        if k not in taken:
            return k


# ---- Cloudflare (API-Token, ein Tunnel je Cloudflare-Konto)
def wk_cf_zone(tok, host):
    zones = wt_cf("GET", "/zones?per_page=50", tok, what="Schritt 1 von 5 (Domain suchen)") or []
    fit = [z for z in zones if host == z.get("name") or host.endswith("." + str(z.get("name")))]
    return zones, (max(fit, key=lambda z: len(z["name"])) if fit else None)


def api_web_cf_token(req):
    """Cloudflare-Token prüfen und (wenn ein Konto angegeben ist) für dieses Konto speichern. Leer = vergessen."""
    web_need_enabled()
    kid = str(req.body.get("konto") or "")
    tok = str(req.body.get("token") or "").strip()
    if not tok:
        rec = wk_get(kid)
        try:
            os.remove(wk_tokf(kid))
        except OSError:
            pass
        audit(req.user, f"Webseiten: gespeicherter Token von „{rec.get('label')}“ gelöscht")
        return {"ok": True, "zones": []}
    if not CF_TOKEN_RE.match(tok):
        raise ApiError("Das sieht nicht wie ein Cloudflare-API-Token aus (Buchstaben, Ziffern, - und _).")
    zones = wt_cf("GET", "/zones?per_page=50", tok, what="Token prüfen") or []
    if kid:
        rec = wk_get(kid)
        wk_write(wk_tokf(kid), tok + "\n")
        audit(req.user, f"Webseiten: Token von „{rec.get('label')}“ ersetzt")
    return {"ok": True, "zones": [str(z.get("name")) for z in zones]}


def api_web_cf_zones(req):
    web_need_enabled()
    tok = wk_secret(str(req.body.get("konto") or ""))
    if not tok:
        raise ApiError("Für dieses Konto ist kein Token gespeichert.")
    zones = wt_cf("GET", "/zones?per_page=50", tok, what="Domains lesen") or []
    return {"zones": [str(z.get("name")) for z in zones]}


def api_web_cf_connect(req):
    """Domain mit einem Klick über Cloudflare an die Webseite binden: Konto finden oder anlegen, Tunnel anlegen, Adresse eintragen, DNS setzen, Tunnel starten."""
    web_need_enabled()
    b = req.body
    given = str(b.get("token") or "").strip()
    kid0 = str(b.get("konto") or "")
    rec0 = wk_get(kid0) if kid0 else None
    if rec0 and rec0["prov"] != "cloudflare":
        raise ApiError("Dieses Konto gehört nicht zu Cloudflare.")
    tok = given or (wk_secret(kid0) if kid0 else "")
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
        if host not in s["domains"] and len(s["domains"]) >= 5:         # vorher prüfen: sonst bleiben Tunnel und DNS-Eintrag bei Cloudflare liegen
            raise ApiError("Eine Webseite kann höchstens 5 Adressen haben.")
        zones, zone = wk_cf_zone(tok, host)
        if not zone:
            raise ApiError(f"Die Domain „{host}“ wurde in diesem Cloudflare-Konto nicht gefunden. Prüfe: Liegt die Domain bei Cloudflare, und darf der Token „Zone: Lesen“ für sie (Zonen-Ressource „Alle Zonen“ oder genau diese Domain)?" + (f" Gefundene Domains: {', '.join(str(z.get('name')) for z in zones[:5])}." if zones else " Der Token sieht gar keine Domains."))
        if zone.get("status") not in (None, "active"):
            raise ApiError(f"Die Domain „{zone['name']}“ ist bei Cloudflare noch nicht aktiv (Status „{zone.get('status')}“). Stelle zuerst bei deinem Domain-Anbieter die Nameserver auf die von Cloudflare um und warte, bis Cloudflare „Aktiv“ anzeigt.")
        acc = (zone.get("account") or {}).get("id")
        if not acc:
            raise ApiError("Cloudflare hat die Konto-Kennung nicht geliefert.")
        kid, rec = kid0, rec0
        if rec and (rec.get("meta") or {}).get("account") not in (None, "", acc):
            raise ApiError(f"Die Domain „{host}“ liegt in einem anderen Cloudflare-Konto als „{rec.get('label')}“. Wähle „Neues Konto“ und füge den Token des richtigen Kontos ein.")
        if not rec:                                                      # ein Token aus einem schon bekannten Cloudflare-Konto gehört zu diesem Konto
            for a_, r_ in wk_all().items():
                if r_["prov"] == "cloudflare" and (r_.get("meta") or {}).get("account") == acc:
                    kid, rec = a_, dict(r_, id=a_)
                    break
        new_konto = rec is None
        if new_konto:
            kid = wk_new_id()
            rec = {"prov": "cloudflare", "label": wk_label(b, "cloudflare") if str(b.get("label") or "").strip() else "Cloudflare " + str(zone["name"]), "hosts": {}, "meta": {"account": acc, "tunnel": ""}}
        meta = dict(rec.get("meta") or {})
        reuse = bool(meta.get("tunnel")) and os.path.exists(wk_envf(kid))
        created, tid, tunnel_token = False, meta.get("tunnel") if reuse else "", ""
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
            dns = {"type": "CNAME", "name": host, "content": f"{tid}.cfargotunnel.com", "proxied": True, "comment": "ServerPanel"}
            clash = [r for r in have if r.get("type") != "CNAME"]
            if clash:
                raise ApiError(f"Bei Cloudflare gibt es für „{host}“ schon einen {clash[0].get('type')}-Eintrag. Lösche ihn dort oder nimm eine andere Adresse.")
            if have:
                wt_cf("PUT", f"/zones/{zone['id']}/dns_records/{have[0]['id']}", tok, dns, what="Schritt 4 von 5 (DNS ändern)")
            else:
                wt_cf("POST", f"/zones/{zone['id']}/dns_records", tok, dns, what="Schritt 4 von 5 (DNS eintragen)")
        except Exception:
            if created:
                try:
                    wt_cf("DELETE", f"/accounts/{acc}/cfd_tunnel/{tid}", tok)
                except ApiError:
                    pass
            raise
        if host not in s["domains"]:
            s["domains"] = s["domains"] + [host]
            s["https"] = False                                           # ein vorhandenes Zertifikat deckt die neue Adresse nicht ab
        sites[s["id"]] = s
        web_commit(sites)
        meta.update({"account": acc, "tunnel": tid})
        rec["meta"] = meta
        hosts = dict(rec.get("hosts") or {})
        hosts[host] = s["id"]
        rec["hosts"] = hosts
        wk_put(kid, rec)                                                 # erst das Konto, dann der Dienst: wt_unit_for liest es von hier
        if created:
            wk_install(kid, rec, f"TUNNEL_TOKEN={tunnel_token}\n")
        if given and b.get("remember") is not False:                     # Token merken (nur root lesbar), damit weitere Adressen nur die Adresse brauchen
            wk_write(wk_tokf(kid), given + "\n")
    status = ""
    for _ in range(12):                                                  # bis zu 24 Sekunden warten, bis sich der Tunnel bei Cloudflare meldet
        try:
            status = str((wt_cf("GET", f"/accounts/{acc}/cfd_tunnel/{tid}", tok, what="Schritt 5 von 5 (Tunnel prüfen)") or {}).get("status") or "")
        except ApiError:
            break
        if status == "healthy":
            break
        time.sleep(2)
    audit(req.user, f"Webseiten: Domain {host} über Cloudflare-Konto „{rec.get('label')}“ mit „{s['name']}“ verbunden (Tunnel: {status or 'unbekannt'})")
    return {"ok": True, "url": "https://" + host, "konto": kid, "new_tunnel": created, "status": status, "healthy": status == "healthy", "log": wt_log(wk_unit(kid)) if status != "healthy" else []}


def api_web_tunnel_token(req):
    """Cloudflare-Tunnel mit dem Schlüssel aus dem Cloudflare-Konto von Hand. Mit „konto“ wird der Schlüssel dieses Kontos ersetzt, sonst entsteht ein neues Konto."""
    web_need_enabled()
    tok = str(req.body.get("token") or "").strip()
    kid = str(req.body.get("konto") or "")
    with WEB_LOCK:
        if not tok:
            raise ApiError("Bitte den Tunnel-Schlüssel einfügen.")
        if not wt_bin():
            raise ApiError("Dafür muss zuerst das Tunnel-Programm installiert werden.")
        if tok.lower().startswith(("cloudflared ", "sudo ")) or " " in tok:
            m = re.search(r"(eyJ[A-Za-z0-9+/_=\-]{50,})", tok)
            tok = m.group(1) if m else tok                              # Aus dem Installationsbefehl von Cloudflare den Schlüssel herausholen
        if not WT_TOKEN_RE.match(tok):
            raise ApiError("Das sieht nicht wie ein Tunnel-Schlüssel aus. Er beginnt mit „eyJ“ und ist sehr lang (aus dem Cloudflare-Konto kopieren).")
        if kid:
            rec = wk_get(kid)
        else:
            kid = wk_new_id()
            rec = {"prov": "cloudflare", "label": wk_label(req.body, "cloudflare") if str(req.body.get("label") or "").strip() else "Cloudflare (Tunnel-Schlüssel)", "hosts": {}, "meta": {"manual": True}}
            wk_put(kid, rec)
        try:
            wk_install(kid, rec, f"TUNNEL_TOKEN={tok}\n")
        except ApiError:
            if not wk_all().get(kid, {}).get("hosts") and not os.path.exists(wk_envf(kid)):
                wk_drop(kid)
            raise
    audit(req.user, f"Webseiten: Tunnel „{rec.get('label')}“ mit Schlüssel eingerichtet")
    return {"ok": True, "konto": kid}


# ---- Tunnel mit Authtoken: ngrok, Tailscale
KT_RE = {"ngrok": re.compile(r"^[A-Za-z0-9_]{20,120}$"), "tailscale": re.compile(r"^tskey-[A-Za-z0-9_\-]{10,200}$")}
KT_VAR = {"ngrok": "NGROK_AUTHTOKEN", "tailscale": "TS_AUTHKEY"}


def api_web_konto_add(req):
    """Neues Konto. Tunnel (ngrok, Tailscale): Schlüssel und öffentliche Adresse, der Dienst startet sofort. Domain-Anbieter (IONOS, GoDaddy, Strato): nur die Zugangsdaten."""
    web_need_enabled()
    b = req.body
    prov = str(b.get("prov") or "")
    if prov not in WK_PROV or prov == "cloudflare":
        raise ApiError("Diesen Anbieter gibt es nicht.")
    a, c_ = str(b.get("a") or "").strip(), str(b.get("b") or "").strip()
    if WK_PROV[prov][1] == "dns":
        sec = wk_dns_secret(prov, a, c_)
        with WEB_LOCK:
            kid = wk_new_id()
            rec = {"prov": prov, "label": wk_label(b, prov), "hosts": {}, "meta": {}}
            if prov in ("ionos", "godaddy"):
                try:
                    wk_dns_domains(prov, sec)                            # Zugang gleich prüfen
                except ApiError:
                    raise
            wk_write(wk_tokf(kid), sec + "\n")
            wk_put(kid, rec)
        audit(req.user, f"Webseiten: Konto „{rec['label']}“ ({WK_PROV[prov][0]}) angelegt")
        return {"ok": True, "konto": kid}
    if not wk_prog(prov):
        raise ApiError(f"{WK_PROV[prov][0]} ist auf diesem Server noch nicht installiert. Die Anleitung (!) zeigt, wie.")
    if not KT_RE[prov].match(a):
        raise ApiError("Das sieht nicht wie ein " + ("ngrok-Authtoken" if prov == "ngrok" else "Tailscale-Auth-Key (beginnt mit „tskey-“)") + " aus.")
    host = web_domain_clean(b.get("host"))
    if not web_public_name(host):
        raise ApiError("Bitte die öffentliche Adresse eintragen, zum Beispiel " + ("dein-name.ngrok-free.app." if prov == "ngrok" else "mein-server.dein-tailnet.ts.net."))
    with WEB_LOCK:
        s = dict(web_site(b.get("id")))
        sites = dict(web_cfg()["sites"])
        for o in sites.values():
            if o["id"] != s["id"] and host in o["domains"]:
                raise ApiError(f"„{host}“ gehört schon zur Webseite „{o['name']}“.")
        for r_ in wk_all().values():
            if wk_live_hosts(r_, sites).get(host, s["id"]) != s["id"]:
                raise ApiError(f"„{host}“ ist schon mit einem anderen Konto verbunden.")
        old_sites = dict(sites)
        if host not in s["domains"]:
            if len(s["domains"]) >= 5:
                raise ApiError("Eine Webseite kann höchstens 5 Adressen haben.")
            s["domains"] = s["domains"] + [host]
            s["https"] = False
        sites[s["id"]] = s
        kid = wk_new_id()
        rec = {"prov": prov, "label": wk_label(b, prov) if str(b.get("label") or "").strip() else f"{WK_PROV[prov][0]} {host}", "hosts": {host: s["id"]}, "meta": {"host": host, "hostname": re.sub(r"[^a-z0-9\-]+", "-", host.split(".")[0])[:40] or "serverpanel"}}
        web_commit(sites)
        wk_put(kid, rec)
        try:
            wk_install(kid, rec, f"{KT_VAR[prov]}={a}\n")
        except ApiError:
            wk_drop(kid)
            wk_rm_files(kid)
            try:
                web_commit(old_sites)
            except ApiError:
                pass
            raise
        wk_write(wk_tokf(kid), a + "\n")
    audit(req.user, f"Webseiten: {WK_PROV[prov][0]}-Konto „{rec['label']}“ mit {host} und „{s['name']}“ verbunden")
    time.sleep(3)
    return {"ok": True, "konto": kid, "active": wt_active(wk_unit(kid)), "log": wt_log(wk_unit(kid))}


def api_web_konto_del(req):
    """Konto entfernen: Dienst, Schlüssel und Einträge hier. Bei Cloudflare, ngrok, IONOS usw. bleiben Tunnel und DNS-Einträge im Konto selbst bestehen."""
    web_need_enabled()
    with WEB_LOCK:
        kid = str(req.body.get("id") or "")
        rec = wk_get(kid)
        if wk_kind(rec) == "tunnel":
            wt_remove_unit(wk_unit(kid))
        wk_rm_files(kid)
        wk_drop(kid)
        if rec["prov"] in ("ngrok", "tailscale"):                        # diese Adresse gibt es nur über das Konto: aus der Webseite entfernen (eine Adresse bleibt immer)
            sites = dict(web_cfg()["sites"])
            for h_, sid_ in (rec.get("hosts") or {}).items():
                o = sites.get(sid_)
                if o and h_ in o["domains"] and len(o["domains"]) > 1:
                    sites[sid_] = dict(o, domains=[x for x in o["domains"] if x != h_])
            try:
                web_commit(sites)
            except ApiError:
                pass
        else:
            try:
                web_apply()
            except ApiError:
                pass
    audit(req.user, f"Webseiten: Konto „{rec.get('label')}“ ({WK_PROV[rec['prov']][0]}) entfernt")
    return {"ok": True}


def wt_log(name):
    rc, out, err = run(["journalctl", "-u", name + ".service", "-n", "25", "--no-pager", "-o", "cat"], timeout=15)
    return [re.sub(r"(eyJ|tskey-|authtoken[=: ]+)[A-Za-z0-9+/_=\-]{16,}", "…", x)[:240] for x in (out or "").splitlines()[-25:]]


def api_web_tunnel_log(req):
    web_need_enabled()
    sid = str(req.body.get("id") or "")
    kid = str(req.body.get("konto") or "")
    name = wt_qname(web_site(sid)["id"]) if sid else (wk_unit(wk_get(kid)["id"]) if kid else WT_OWN)
    return {"lines": wt_log(name), "active": wt_active(name)}


# ---- Domain/DNS-Anbieter: IONOS, GoDaddy, Strato (Domain zeigt per A-Eintrag auf den Server; im Router müssen Port 80 und 443 offen sein)
KD_KEY = re.compile(r"^[A-Za-z0-9._\-]{16,200}$")
KD_GD = re.compile(r"^[A-Za-z0-9_\-]{6,100}$")
KD_USER = re.compile(r"^[A-Za-z0-9._@\-]{2,100}$")


def wk_dns_secret(prov, a, b):
    if prov == "ionos":
        if not KD_KEY.match(a):
            raise ApiError("Das sieht nicht wie ein IONOS-API-Schlüssel aus (Form „Präfix.Schlüssel“, nur Buchstaben, Ziffern, Punkt, - und _).")
        return a
    if prov == "godaddy":
        if not KD_GD.match(a) or not KD_GD.match(b):
            raise ApiError("GoDaddy: Bitte Key und Secret aus dem Entwicklerportal einfügen (nur Buchstaben, Ziffern, - und _).")
        return a + ":" + b
    if not KD_USER.match(a) or not b or len(b) > 100 or re.search(r"[\x00-\x1f\x7f]", b):
        raise ApiError("Strato: Bitte den DynDNS-Benutzernamen (meist die Domain) und das DynDNS-Passwort eintragen.")
    return a + ":" + b


def wk_http(method, url, hdr, body=None, what="", limit=2 * 1024 * 1024):
    import urllib.request, urllib.error
    h2 = {"User-Agent": "ServerPanel/" + VERSION_FULL}
    h2.update(hdr)
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h2["Content-Type"] = "application/json"
    req = urllib.request.Request(url, method=method, data=data, headers=h2)
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, r.read(limit).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read(64 * 1024).decode("utf-8", "replace")
    except OSError as e:
        raise ApiError((what + ": " if what else "") + "Keine Verbindung: " + str(e)[:80])


def wk_json(txt):
    try:
        return json.loads(txt)
    except ValueError:
        return None


def wk_ip():
    """Öffentliche IPv4-Adresse dieses Anschlusses (fragt api.ipify.org, sendet nichts außer der Anfrage)."""
    code, txt = wk_http("GET", "https://api.ipify.org", {}, what="Eigene Adresse ermitteln", limit=200)
    try:
        ip = ipaddress.IPv4Address(txt.strip())
    except ValueError:
        raise ApiError("Die öffentliche Adresse dieses Anschlusses konnte nicht ermittelt werden.")
    if not ip.is_global:
        raise ApiError("Dieser Anschluss hat keine öffentliche Adresse (" + str(ip) + "). Vermutlich Mobilfunk oder DS-Lite: Nimm dann einen Tunnel statt einer Domain beim Anbieter.")
    return str(ip)


def wk_ionos_hdr(sec):
    return {"X-API-Key": sec, "Accept": "application/json"}


def wk_dns_domains(prov, sec):
    if prov == "ionos":
        code, txt = wk_http("GET", "https://api.hosting.ionos.com/dns/v1/zones", wk_ionos_hdr(sec), what="IONOS")
        j = wk_json(txt)
        if code != 200 or not isinstance(j, list):
            raise ApiError("IONOS lehnt den Schlüssel ab" + (" (Antwort " + str(code) + ")." if code else ".") + " Hat der Schlüssel Zugriff auf die DNS-Schnittstelle?")
        return [{"id": str(z.get("id")), "name": str(z.get("name"))} for z in j if isinstance(z, dict)]
    code, txt = wk_http("GET", "https://api.godaddy.com/v1/domains?statuses=ACTIVE", {"Authorization": "sso-key " + sec, "Accept": "application/json"}, what="GoDaddy")
    j = wk_json(txt)
    if code != 200 or not isinstance(j, list):
        raise ApiError("GoDaddy lehnt Key und Secret ab (Antwort " + str(code) + "). Ist es ein Produktions-Schlüssel (nicht „OTE“)? GoDaddy erlaubt die Schnittstelle nur bei Konten mit mindestens 10 Domains.")
    return [{"id": str(z.get("domain")), "name": str(z.get("domain"))} for z in j if isinstance(z, dict)]


def wk_dns_set(kid, rec, host, ip):
    """Den A-Eintrag von host auf ip setzen. Gibt einen kurzen Satz zurück, wirft ApiError bei Fehlern."""
    sec, prov = wk_secret(kid), rec["prov"]
    if not sec:
        raise ApiError("Für dieses Konto ist kein Zugang gespeichert.")
    if prov == "strato":
        u, _, p = sec.partition(":")
        import base64
        auth = "Basic " + base64.b64encode((u + ":" + p).encode()).decode()
        code, txt = wk_http("GET", f"https://dyndns.strato.com/nic/update?hostname={host}&myip={ip}", {"Authorization": auth}, what="Strato", limit=500)
        w = txt.strip().split()[:1]
        if w and w[0] in ("good", "nochg"):
            return "Strato hat die Adresse übernommen."
        raise ApiError("Strato meldet: " + (txt.strip()[:80] or str(code)) + {"badauth": " (Benutzername oder DynDNS-Passwort falsch)", "nohost": " (DynDNS ist für diese Adresse bei Strato nicht eingerichtet)"}.get(w[0] if w else "", ""))
    doms = wk_dns_domains(prov, sec)
    fit = [d for d in doms if host == d["name"] or host.endswith("." + d["name"])]
    if not fit:
        raise ApiError(f"Die Domain „{host}“ gehört nicht zu diesem {WK_PROV[prov][0]}-Konto." + (" Gefunden: " + ", ".join(d["name"] for d in doms[:5]) + "." if doms else ""))
    d = max(fit, key=lambda x: len(x["name"]))
    if prov == "godaddy":
        sub = "@" if host == d["name"] else host[:-len(d["name"]) - 1]
        code, txt = wk_http("PUT", f"https://api.godaddy.com/v1/domains/{d['name']}/records/A/{sub}", {"Authorization": "sso-key " + sec}, [{"data": ip, "ttl": 600}], what="GoDaddy")
        if code not in (200, 204):
            raise ApiError("GoDaddy lehnt die Änderung ab: " + str((wk_json(txt) or {}).get("message") or code)[:100])
        return "GoDaddy hat den Eintrag gesetzt."
    base = f"https://api.hosting.ionos.com/dns/v1/zones/{d['id']}"
    code, txt = wk_http("GET", f"{base}?recordName={host}&recordType=A", wk_ionos_hdr(sec), what="IONOS")
    j = wk_json(txt) or {}
    have = [r for r in (j.get("records") or []) if isinstance(r, dict) and r.get("type") == "A" and str(r.get("name")).lower() == host]
    if code != 200:
        raise ApiError("IONOS meldet Antwort " + str(code) + " beim Lesen der Einträge.")
    body = {"content": ip, "ttl": 300, "prio": 0, "disabled": False}
    if have:
        code, txt = wk_http("PUT", f"{base}/records/{have[0]['id']}", wk_ionos_hdr(sec), body, what="IONOS")
    else:
        code, txt = wk_http("POST", f"{base}/records", wk_ionos_hdr(sec), [dict(body, name=host, type="A")], what="IONOS")
    if code not in (200, 201, 204):
        raise ApiError("IONOS lehnt die Änderung ab (Antwort " + str(code) + ").")
    return "IONOS hat den Eintrag gesetzt."


def api_web_dns_connect(req):
    """Eine Adresse über ein Domain-Konto auf diesen Server zeigen lassen und der Webseite zuweisen."""
    web_need_enabled()
    b = req.body
    kid = str(b.get("konto") or "")
    rec = wk_get(kid)
    if wk_kind(rec) != "dns":
        raise ApiError("Dieses Konto ist ein Tunnel-Konto.")
    host = web_domain_clean(b.get("hostname"))
    if not web_public_name(host):
        raise ApiError("Bitte eine Adresse deiner Domain angeben, zum Beispiel www.meine-seite.de.")
    with WEB_LOCK:
        s = dict(web_site(b.get("id")))
        sites = dict(web_cfg()["sites"])
        for o in sites.values():
            if o["id"] != s["id"] and host in o["domains"]:
                raise ApiError(f"„{host}“ gehört schon zur Webseite „{o['name']}“.")
        if host not in s["domains"] and len(s["domains"]) >= 5:         # vorher prüfen: sonst ist der Eintrag beim Anbieter schon geändert
            raise ApiError("Eine Webseite kann höchstens 5 Adressen haben.")
        ip = wk_ip()
        msg = wk_dns_set(kid, rec, host, ip)
        if host not in s["domains"]:
            s["domains"] = s["domains"] + [host]
            s["https"] = False
        sites[s["id"]] = s
        web_commit(sites)
        hosts = dict(rec.get("hosts") or {})
        hosts[host] = s["id"]
        rec["hosts"] = hosts
        rec["meta"] = dict(rec.get("meta") or {}, ip=ip, at=int(time.time()), err="")
        wk_put(kid, rec)
    audit(req.user, f"Webseiten: {host} über {WK_PROV[rec['prov']][0]}-Konto „{rec.get('label')}“ auf {ip} gesetzt")
    return {"ok": True, "ip": ip, "msg": msg, "url": "http://" + host, "fw": web_fw_status()}


def wk_dns_run(kid, force=False):
    """Alle Adressen dieses Domain-Kontos abgleichen (nur wenn sich die öffentliche Adresse geändert hat, oder mit force)."""
    rec = wk_get(kid)
    hosts = wk_live_hosts(rec, web_cfg()["sites"])
    if not hosts:
        return "Keine Adressen verbunden."
    ip = wk_ip()
    meta = dict(rec.get("meta") or {})
    if not force and meta.get("ip") == ip and not meta.get("err"):
        return "Unverändert (" + ip + ")."
    errs = []
    for h_ in hosts:
        try:
            wk_dns_set(kid, rec, h_, ip)
        except ApiError as e:
            errs.append(h_ + ": " + e.msg[:80])
    meta.update({"ip": ip if not errs else meta.get("ip", ""), "at": int(time.time()), "err": "; ".join(errs)[:300]})
    if kid in wk_all():                                                  # inzwischen entfernte Konten nicht wieder anlegen
        wk_put(kid, dict(wk_get(kid), meta=meta))
    if errs:
        raise ApiError("; ".join(errs))
    return "Aktualisiert auf " + ip + "."


def api_web_dns_sync(req):
    web_need_enabled()
    kid = str(req.body.get("id") or "")
    if wk_kind(wk_get(kid)) != "dns":
        raise ApiError("Dieses Konto ist ein Tunnel-Konto.")
    with WEB_LOCK:
        msg = wk_dns_run(kid, True)
    return {"ok": True, "msg": msg}


def wk_dns_loop():
    """Im Hintergrund: ändert sich die öffentliche Adresse (DynDNS), werden die Einträge aller Domain-Konten nachgezogen."""
    time.sleep(90)
    while True:
        try:
            if web_cfg()["enabled"]:
                for kid, rec in wk_all().items():
                    if wk_kind(rec) == "dns" and rec.get("hosts"):
                        try:
                            wk_dns_run(kid)
                        except ApiError:
                            pass
        except Exception:
            pass
        time.sleep(900)
