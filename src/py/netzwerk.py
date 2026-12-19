# Datei: py/netzwerk.py
# Netzwerk: Anschlüsse, IP-Adressen (DHCP oder fest), DNS und Gateway ändern, mit Rückfall bei
# Verbindungsverlust.

# ================================================================ NETZWERK
NET_SYS = "/sys/class/net"
NET_DIR = os.path.join(DATA, "net")
NET_IF_FILE = "/etc/network/interfaces"
NET_IF_DIR = "/etc/network/interfaces.d"
NET_HOSTS = "/etc/hosts"
NET_NAME_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
NET_SKIP = re.compile(r"^(lo|docker\d*|veth.*|br-.*|virbr.*|tun\d*|tap.*|wg\d*|vnet.*|dummy.*|bond\d*|ifb.*|sit\d*|ip6tnl.*|gre.*|erspan.*|vxlan.*|zt.*)$")
NET_CACHE = {"t": 0.0, "v": None}
NET_PENDING = {}                                                    # eine Änderung, die noch bestätigt werden muss
NET_SEEN_UP = set()
NET_DOWN = set()
NET_WAIT = 120                                                      # so lange hat man Zeit, eine Änderung zu bestätigen
net_lock = threading.Lock()


def net_json(cmd):
    rc, out, _ = run(cmd, timeout=10)
    try:
        return json.loads(out) if rc == 0 and out.strip() else []
    except ValueError:
        return []


def net_dns():
    names = []
    for ln in _read("/etc/resolv.conf").splitlines():
        p = ln.split()
        if len(p) >= 2 and p[0] == "nameserver" and p[1] not in names:
            names.append(p[1])
    stub = bool(names) and all(n.startswith("127.") for n in names)
    if stub:                                                          # systemd-resolved: die echten Server stehen in resolvectl
        rc, out, _ = run(["resolvectl", "dns"], timeout=5)
        found = re.findall(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", out) if rc == 0 else []
        names = list(dict.fromkeys(found)) or names
    return {"servers": names[:6], "stub": stub}


def net_backend():
    """Womit wird das Netzwerk auf diesem Server eingerichtet? networkmanager / ifupdown / networkd / unknown"""
    if shutil.which("nmcli") and run(["systemctl", "is-active", "NetworkManager"], timeout=5)[1].strip() == "active":
        return "networkmanager"
    if re.search(r"^\s*iface\s+(?!lo\b)\S+\s+inet\b", _read(NET_IF_FILE), re.M):
        return "ifupdown"
    if run(["systemctl", "is-active", "systemd-networkd"], timeout=5)[1].strip() == "active":
        return "networkd"
    return "unknown"


def net_interfaces():
    """Alle echten Netzwerkkarten (Kabel und WLAN) mit Zustand, Geschwindigkeit und Adressen."""
    addrs = {a.get("ifname"): a for a in net_json(["ip", "-j", "addr"])}
    gw = {}
    for rt in net_json(["ip", "-j", "route"]):
        if rt.get("dst") == "default" and rt.get("gateway"):
            gw.setdefault(rt.get("dev"), rt["gateway"])
    out = []
    try:
        names = sorted(os.listdir(NET_SYS))
    except OSError:
        names = []
    for name in names:
        if NET_SKIP.match(name):
            continue
        base = f"{NET_SYS}/{name}"
        wl = os.path.isdir(base + "/wireless")
        if not (os.path.exists(base + "/device") or wl):
            continue
        a = addrs.get(name, {})
        v4 = [{"addr": x["local"], "prefix": x["prefixlen"], "dynamic": bool(x.get("dynamic"))} for x in a.get("addr_info", []) if x.get("family") == "inet"]
        v6 = [{"addr": x["local"], "prefix": x["prefixlen"]} for x in a.get("addr_info", []) if x.get("family") == "inet6" and x.get("scope") == "global"]
        try:
            speed = int(_read(base + "/speed").strip())
        except ValueError:
            speed = -1
        drv = os.path.basename(os.path.realpath(base + "/device/driver")) if os.path.exists(base + "/device/driver") else ""
        out.append({"name": name, "kind": "wlan" if wl else "ethernet", "mac": _read(base + "/address").strip(), "state": _read(base + "/operstate").strip() or "unknown",
                    "carrier": _read(base + "/carrier").strip() == "1", "speed": speed if speed > 0 else None, "duplex": _read(base + "/duplex").strip(), "mtu": _read(base + "/mtu").strip(),
                    "driver": drv, "v4": v4, "v6": v6, "gateway": gw.get(name, ""), "dhcp": any(x["dynamic"] for x in v4)})
    return out


def net_interfaces_cached():
    now = time.time()
    if NET_CACHE["v"] is None or now - NET_CACHE["t"] > 8:
        NET_CACHE.update(t=now, v=net_interfaces())
    return NET_CACHE["v"]


def net_ping(host, timeout=2):
    ms = ping_once(host, float(timeout))
    return ms


def net_resolve(name, timeout=4.0):
    res = []

    def work():
        try:
            res.append(socket.getaddrinfo(name, 443, socket.AF_INET)[0][4][0])
        except OSError:
            pass
    t = threading.Thread(target=work, daemon=True)
    t0 = time.time()
    t.start()
    t.join(timeout)
    return (res[0], (time.time() - t0) * 1000) if res else (None, None)


def net_web(url="https://www.debian.org/", timeout=6):
    import urllib.request
    t0 = time.time()
    try:
        urllib.request.urlopen(urllib.request.Request(url, method="HEAD", headers={"User-Agent": "ServerPanel"}), timeout=timeout).close()
        return (time.time() - t0) * 1000
    except Exception:
        return None


def net_check():
    """Prüft Schritt für Schritt, wo es hakt: Kabel, Router, Internet, Namensauflösung, Webseite. -> (Schritte, Fazit)"""
    nics = net_interfaces()
    steps = []
    up = [n for n in nics if n["kind"] == "ethernet" and n["state"] == "up"] or [n for n in nics if n["state"] == "up"]
    steps.append({"id": "link", "name": "Netzwerkkabel", "ok": bool(up), "text": (f"{up[0]['name']} verbunden" + (f", {up[0]['speed']} MBit/s" if up[0]["speed"] else "")) if up else "Kein Kabel verbunden (oder die Karte ist aus)"})
    gw = default_gateway()
    ms = net_ping(gw) if gw else None
    steps.append({"id": "router", "name": "Router", "ok": ms is not None, "text": (f"{gw} antwortet in {ms:.0f} ms" if ms is not None else (f"{gw} antwortet nicht" if gw else "Kein Router (Standard-Gateway) eingetragen")), "ms": ms})
    ims = None
    for h_ in PING_TARGETS:
        ims = net_ping(h_)
        if ims is not None:
            break
    steps.append({"id": "inet", "name": "Internet", "ok": ims is not None, "text": f"antwortet in {ims:.0f} ms" if ims is not None else "Keine Antwort aus dem Internet", "ms": ims})
    ip, dms = net_resolve("debian.org")
    steps.append({"id": "dns", "name": "Namen auflösen (DNS)", "ok": ip is not None, "text": f"debian.org = {ip} ({dms:.0f} ms)" if ip else "Namen werden nicht aufgelöst", "ms": dms})
    wms = net_web() if ip else None
    steps.append({"id": "web", "name": "Webseite abrufen", "ok": wms is not None, "text": f"https://www.debian.org in {wms:.0f} ms" if wms is not None else ("nicht erreichbar" if ip else "übersprungen")})
    ok_ = {x["id"]: x["ok"] for x in steps}
    if all(ok_.values()):
        fazit = "Alles in Ordnung."
    elif not ok_["link"]:
        fazit = "Die Netzwerkkarte hat keine Verbindung. Prüfe das Kabel und den Anschluss am Router oder Switch."
    elif not ok_["router"]:
        fazit = "Der Router antwortet nicht. Prüfe den Router und die IP-Einstellungen dieses Servers."
    elif not ok_["inet"]:
        fazit = "Der Router ist da, aber das Internet nicht. Das Problem liegt beim Router oder beim Anbieter."
    elif not ok_["dns"]:
        fazit = "Das Internet geht, aber Namen werden nicht aufgelöst. Prüfe die DNS-Server."
    else:
        fazit = "Namen werden aufgelöst, aber Webseiten nicht erreicht. Eine Firewall oder der Anbieter blockiert vielleicht."
    return steps, fazit


def net_wol(name):
    """Wake-on-LAN: lässt sich der Server aus dem Netzwerk einschalten?"""
    if not shutil.which("ethtool"):
        return {"installed": False, "supported": False, "on": False}
    rc, out, _ = run(["ethtool", name], timeout=10)
    sup = re.search(r"Supports Wake-on:\s*(\S+)", out or "")
    cur = re.search(r"^\s*Wake-on:\s*(\S+)", out or "", re.M)
    return {"installed": True, "supported": bool(sup and "g" in sup.group(1)), "on": bool(cur and "g" in cur.group(1)),
            "persist": os.path.exists(f"/etc/systemd/system/multi-user.target.wants/serverpanel-wol@{name}.service")}


def net_pending():
    p = dict(NET_PENDING)
    if p and time.time() > p.get("until", 0) + 30:
        NET_PENDING.clear()
        return None
    return p or None


def api_net(req):
    nics = net_interfaces()
    be = net_backend()
    host = system_info().get("host", "")
    cip = getattr(req, "ip", "")
    return {"backend": be, "writable": be in ("networkmanager", "ifupdown"), "interfaces": nics, "dns": net_dns(), "hostname": host, "gateway": default_gateway(),
            "client_ip": cip, "pending": net_pending(), "port": PORT, "tls": TLS_ON,
            "wol": {n["name"]: net_wol(n["name"]) for n in nics if n["kind"] == "ethernet"}, "ethtool": bool(shutil.which("ethtool"))}


NET_PORT_NAMES = {22: "SSH (Fernzugriff per Terminal)", 25: "Mail", 53: "DNS", 80: "Webseiten (HTTP)", 443: "Webseiten (HTTPS)", 445: "Windows-Freigaben (SMB)", 139: "Windows-Freigaben (SMB)",
                  2049: "NFS-Freigaben", 3306: "MySQL/MariaDB", 5432: "PostgreSQL", 25565: "Minecraft", 51820: "WireGuard"}


def net_ports():
    """Alle Programme, die auf einen Port warten (TCP und UDP). Nur lesen, nichts ändern."""
    rc, out, _ = run(["ss", "-H", "-tulnp"], timeout=10)
    if rc != 0:
        return None
    seen, res = set(), []
    for line in out.splitlines():
        f = line.split()
        if len(f) < 5:
            continue
        proto, local = f[0], f[4]
        addr, _, port = local.rpartition(":")
        addr = addr.strip("[]").split("%")[0]
        if not port.isdigit():
            continue
        port = int(port)
        m = re.search(r'\(\("([^"]+)"', line)
        prog = m.group(1) if m else ""
        if addr in ("127.0.0.1", "::1") or addr.startswith("127."):
            where = "intern"                                  # nur von diesem Server selbst erreichbar
        elif addr in ("0.0.0.0", "::", "*"):
            where = "alle"                                    # von jedem Gerät im Netzwerk erreichbar
        else:
            where = "adresse"
        key = (proto, port, prog, where)
        if key in seen:
            continue
        seen.add(key)
        name = "ServerPanel (diese Seite)" if port == PORT and proto == "tcp" else NET_PORT_NAMES.get(port, "")
        res.append({"proto": proto, "port": port, "addr": addr, "where": where, "prog": prog, "name": name})
    order = {"alle": 0, "adresse": 1, "intern": 2}
    res.sort(key=lambda x: (order[x["where"]], x["port"], x["proto"]))
    return res


def api_net_ports(req):
    ports = net_ports()
    if ports is None:
        raise ApiError("Die Liste der offenen Ports lässt sich auf diesem Server nicht lesen (Programm „ss“ fehlt).")
    return {"ports": ports}


def api_net_check(req):
    steps, fazit = net_check()
    return {"steps": steps, "fazit": fazit}


def api_net_tool(req):
    tool, host = str(req.body.get("tool") or ""), str(req.body.get("host") or "").strip()
    if tool not in ("ping", "dns", "trace"):
        raise ApiError("Dieses Werkzeug gibt es nicht.")
    if not HOST_RE.match(host) or host.startswith("-"):
        raise ApiError("Bitte einen Rechnernamen oder eine IP-Adresse eintragen, zum Beispiel debian.org oder 8.8.8.8.")
    if tool == "dns":
        ip, ms = net_resolve(host, 5.0)
        return {"text": f"{host} → {ip}  ({ms:.0f} ms)" if ip else f"{host} konnte nicht aufgelöst werden."}
    if tool == "ping":
        if not shutil.which("ping"):
            raise ApiError("Das Programm „ping“ fehlt auf dem Server.")
        rc, out, err = run(["ping", "-n", "-c", "4", "-W", "2", host], timeout=20)
        return {"text": (out or err).strip()[-1500:] or "keine Antwort"}
    exe = shutil.which("traceroute")
    cmd = [exe, "-n", "-m", "15", "-w", "2", host] if exe else (["tracepath", "-n", "-m", "15", host] if shutil.which("tracepath") else None)
    if not cmd:
        raise ApiError("Dafür fehlt das Programm „traceroute“. Installiere es mit: sudo apt install traceroute")
    rc, out, err = run(cmd, timeout=60)
    return {"text": (out or err).strip()[-2500:] or "keine Antwort"}


def api_net_hostname(req):
    name = str(req.body.get("name") or "").strip().lower()
    if not NET_NAME_RE.match(name):
        raise ApiError("Der Name darf nur Kleinbuchstaben, Ziffern und Bindestriche enthalten, höchstens 63 Zeichen, und nicht mit einem Bindestrich beginnen oder enden.")
    old = system_info().get("host", "")
    if name == old:
        return {"ok": True, "hostname": name}
    rc, out, err = run(["hostnamectl", "set-hostname", name], timeout=15)
    if rc != 0:
        raise ApiError("Der Name konnte nicht geändert werden: " + (err or out).strip()[-120:])
    try:                                                              # der alte Name soll in /etc/hosts nicht stehen bleiben
        txt = _read(NET_HOSTS)
        if txt:
            new, n = re.subn(r"^(127\.0\.1\.1\s+).*$", r"\g<1>" + name, txt, flags=re.M)
            if n == 0:
                new = txt.rstrip("\n") + f"\n127.0.1.1\t{name}\n"
            with open(NET_HOSTS + ".tmp", "w") as f:
                f.write(new)
            os.replace(NET_HOSTS + ".tmp", NET_HOSTS)
    except OSError:
        pass
    audit(req.user, f"Name des Servers geändert: {old} → {name}")
    _static_cache.clear()
    return {"ok": True, "hostname": name}


def net_ifupdown_text(old, iface, mode, addr=None, prefix=None, gw=None, dns=()):
    """Setzt in /etc/network/interfaces den Block der Karte neu und lässt alles andere unverändert."""
    out, skip = [], False
    for ln in old.splitlines():
        st = ln.strip()
        if not ln[:1].isspace() and st:
            skip = False
            m = re.match(r"^(auto|allow-hotplug)\s+(.+)$", st)
            if m and iface in m.group(2).split():
                rest = [x for x in m.group(2).split() if x != iface]
                if rest:
                    out.append(f"{m.group(1)} {' '.join(rest)}")
                continue
            if re.match(rf"^iface\s+{re.escape(iface)}\s+inet\s", st):
                skip = True
                continue
        elif skip:
            continue
        out.append(ln)
    while out and not out[-1].strip():
        out.pop()
    blk = ["", "# vom ServerPanel gesetzt", f"auto {iface}"]
    if mode == "dhcp":
        blk.append(f"iface {iface} inet dhcp")
    else:
        blk += [f"iface {iface} inet static", f"    address {addr}/{prefix}", f"    gateway {gw}"]
        if dns:
            blk.append("    dns-nameservers " + " ".join(dns))
    return "\n".join(out + blk) + "\n"


def net_validate(nics, b):
    iface, mode = str(b.get("iface") or ""), b.get("mode")
    nic = next((n for n in nics if n["name"] == iface), None)
    if not nic or nic["kind"] != "ethernet":
        raise ApiError("Diese Netzwerkkarte gibt es nicht, oder sie ist keine Kabel-Karte. WLAN kann das ServerPanel nicht einstellen.")
    if mode not in ("dhcp", "static"):
        raise ApiError("Bitte „Automatisch (DHCP)“ oder „Feste Adresse“ wählen.")
    if mode == "dhcp":
        return nic, None
    import ipaddress
    try:
        ifc = ipaddress.ip_interface(f"{str(b.get('address') or '').strip()}/{int(b.get('prefix') or 24)}")
        gw = ipaddress.ip_address(str(b.get("gateway") or "").strip())
        dns = [str(ipaddress.ip_address(str(x).strip())) for x in (b.get("dns") or []) if str(x).strip()]
    except ValueError:
        raise ApiError("Eine Adresse ist ungültig. Beispiel: Adresse 192.168.178.50, Router 192.168.178.1, Netzmaske 24.")
    if ifc.version != 4 or gw.version != 4 or any(":" in d for d in dns):
        raise ApiError("Hier geht nur IPv4.")
    if not 8 <= ifc.network.prefixlen <= 30:
        raise ApiError("Die Netzmaske muss zwischen 8 und 30 liegen (meist 24).")
    if ifc.ip in (ifc.network.network_address, ifc.network.broadcast_address) or ifc.ip.is_loopback or ifc.ip.is_multicast:
        raise ApiError("Das ist keine nutzbare Adresse für einen Rechner.")
    if gw not in ifc.network or gw == ifc.ip:
        raise ApiError("Der Router muss im selben Netz liegen wie der Server und darf nicht dieselbe Adresse haben.")
    if len(dns) > 3:
        raise ApiError("Höchstens drei DNS-Server.")
    if not any(a["addr"] == str(ifc.ip) for a in nic["v4"]) and net_ping(str(ifc.ip), 1) is not None:
        raise ApiError(f"Die Adresse {ifc.ip} wird schon von einem anderen Gerät benutzt.")
    return nic, {"address": str(ifc.ip), "prefix": ifc.network.prefixlen, "gateway": str(gw), "dns": dns}


def net_nm_con(iface):
    rc, out, _ = run(["nmcli", "-g", "GENERAL.CONNECTION", "dev", "show", iface], timeout=10)
    name = out.strip()
    return name if rc == 0 and name and name != "--" else ""


def net_script(ts, apply_cmds, revert_cmds):
    """Ein Skript, das unabhängig vom ServerPanel läuft: ändert nach zwei Sekunden, wartet auf die Bestätigung und stellt sonst alles wieder her."""
    ok_, rv = shlex.quote(f"{NET_DIR}/ok-{ts}"), shlex.quote(f"{NET_DIR}/revert-{ts}")
    return (f"sleep 2; {apply_cmds}; i=0; while [ $i -lt {NET_WAIT // 2} ]; do [ -f {ok_} ] && exit 0; [ -f {rv} ] && break; sleep 2; i=$((i+1)); done; "
            f"[ -f {ok_} ] && exit 0; {revert_cmds}")


def api_net_ip(req):
    b = req.body
    with net_lock:
        if net_pending():
            raise ApiError("Es wartet noch eine Änderung auf deine Bestätigung. Bestätige sie oder setze sie zurück.")
        be = net_backend()
        if be not in ("networkmanager", "ifupdown"):
            raise ApiError("Auf diesem Server kann das ServerPanel die IP-Adresse nicht ändern (" + ("systemd-networkd" if be == "networkd" else "unbekannte Netzwerk-Einrichtung") + "). Du siehst sie hier nur.")
        if not shutil.which("systemd-run"):
            raise ApiError("Dafür braucht der Server „systemd-run“.")
        nics = net_interfaces()
        nic, st = net_validate(nics, b)
        iface = nic["name"]
        ts = int(time.time())
        os.makedirs(NET_DIR, exist_ok=True)
        os.chmod(NET_DIR, 0o700)
        bdir = os.path.join(NET_DIR, f"backup-{ts}")
        os.makedirs(bdir, exist_ok=True)
        if be == "ifupdown":
            for fn in sorted(os.listdir(NET_IF_DIR)) if os.path.isdir(NET_IF_DIR) else []:
                if re.search(rf"^\s*iface\s+{re.escape(iface)}\s+inet\s", _read(os.path.join(NET_IF_DIR, fn)), re.M):
                    raise ApiError(f"Die Einstellung für {iface} steht in {NET_IF_DIR}/{fn}. Ändere sie bitte dort von Hand.")
            old = _read(NET_IF_FILE)
            with open(os.path.join(bdir, "interfaces"), "w") as f:
                f.write(old)
            new = net_ifupdown_text(old, iface, b["mode"], *( (st["address"], st["prefix"], st["gateway"], st["dns"]) if st else () ))
            tmp = NET_IF_FILE + ".new"
            with open(tmp, "w") as f:
                f.write(new)
            qi, qb = shlex.quote(iface), shlex.quote(os.path.join(bdir, "interfaces"))
            resolv_new = ""
            dns_file = os.path.realpath("/etc/resolv.conf")
            if st and st["dns"] and not os.path.islink("/etc/resolv.conf") and not shutil.which("resolvconf"):
                with open(os.path.join(bdir, "resolv.conf"), "w") as f:
                    f.write(_read("/etc/resolv.conf"))
                with open(os.path.join(bdir, "resolv.new"), "w") as f:
                    f.write("# vom ServerPanel gesetzt\n" + "".join(f"nameserver {d}\n" for d in st["dns"]))
                resolv_new = f"cp {shlex.quote(os.path.join(bdir, 'resolv.new'))} {shlex.quote(dns_file)}; "
            apply_cmds = f"{resolv_new}mv {shlex.quote(tmp)} {shlex.quote(NET_IF_FILE)}; ifdown --force {qi}; ifup {qi}"
            revert_cmds = (f"cp {qb} {shlex.quote(NET_IF_FILE)}; " + (f"cp {shlex.quote(os.path.join(bdir, 'resolv.conf'))} {shlex.quote(dns_file)}; " if resolv_new else "") + f"ifdown --force {qi}; ifup {qi}")
        else:
            con = net_nm_con(iface)
            if not con:
                raise ApiError(f"Für {iface} gibt es keine NetworkManager-Verbindung.")
            props = "ipv4.method,ipv4.addresses,ipv4.gateway,ipv4.dns,ipv4.ignore-auto-dns"
            rc, out, _ = run(["nmcli", "-t", "-g", props, "con", "show", con], timeout=10)
            prev = (out or "").split("\n")
            with open(os.path.join(bdir, "nm.json"), "w") as f:
                json.dump({"con": con, "props": props, "values": prev}, f)
            qc = shlex.quote(con)
            if st:
                apply_cmds = (f"nmcli con modify {qc} ipv4.method manual ipv4.addresses {shlex.quote(st['address'] + '/' + str(st['prefix']))} ipv4.gateway {shlex.quote(st['gateway'])} "
                              f"ipv4.dns {shlex.quote(' '.join(st['dns']))} ipv4.ignore-auto-dns {'yes' if st['dns'] else 'no'}; nmcli con up {qc}")
            else:
                apply_cmds = f"nmcli con modify {qc} ipv4.method auto ipv4.addresses '' ipv4.gateway '' ipv4.dns '' ipv4.ignore-auto-dns no; nmcli con up {qc}"
            pv = [x for x in (prev + [""] * 5)[:5]]
            revert_cmds = (f"nmcli con modify {qc} ipv4.method {shlex.quote(pv[0] or 'auto')} ipv4.addresses {shlex.quote(pv[1])} ipv4.gateway {shlex.quote(pv[2])} ipv4.dns {shlex.quote(pv[3])} "
                           f"ipv4.ignore-auto-dns {shlex.quote(pv[4] or 'no')}; nmcli con up {qc}")
        script = net_script(ts, apply_cmds, revert_cmds)
        rc, out, err = run(["systemd-run", "--unit", f"serverpanel-net-{ts}", "--collect", "--no-block", "/bin/sh", "-c", script], timeout=30)
        if rc != 0:
            if be == "ifupdown":
                try:
                    os.remove(tmp)
                except OSError:
                    pass
            raise ApiError("Die Änderung ließ sich nicht starten: " + (err or out).strip()[-150:])
        new_ip = st["address"] if st else ""
        NET_PENDING.clear()
        NET_PENDING.update(ts=ts, until=ts + NET_WAIT, iface=iface, mode=b["mode"], new_ip=new_ip, new_url=(f"{'https' if TLS_ON else 'http'}://{new_ip}:{PORT}" if new_ip else ""))
        NET_CACHE["v"] = None
    audit(req.user, f"Netzwerk: {iface} auf {'automatisch (DHCP)' if b['mode'] == 'dhcp' else 'feste Adresse ' + st['address']} gestellt, wartet auf Bestätigung")
    return {"ok": True, "pending": dict(NET_PENDING)}


def api_net_confirm(req):
    p = net_pending()
    if not p:
        raise ApiError("Es wartet keine Änderung auf eine Bestätigung.")
    os.makedirs(NET_DIR, exist_ok=True)
    with open(os.path.join(NET_DIR, f"ok-{p['ts']}"), "w") as f:
        f.write("ok")
    NET_PENDING.clear()
    NET_CACHE["v"] = None
    audit(req.user, "Netzwerk: Änderung bestätigt")
    return {"ok": True}


def api_net_revert(req):
    p = net_pending()
    if not p:
        raise ApiError("Es wartet keine Änderung.")
    os.makedirs(NET_DIR, exist_ok=True)
    with open(os.path.join(NET_DIR, f"revert-{p['ts']}"), "w") as f:
        f.write("x")
    NET_PENDING.clear()
    NET_CACHE["v"] = None
    audit(req.user, "Netzwerk: Änderung zurückgesetzt")
    return {"ok": True}


def api_net_wol(req):
    name, on = str(req.body.get("iface") or ""), bool(req.body.get("on"))
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,15}", name) or not any(n["name"] == name and n["kind"] == "ethernet" for n in net_interfaces()):
        raise ApiError("Diese Netzwerkkarte gibt es nicht.")
    if not shutil.which("ethtool"):
        raise ApiError("Dafür fehlt das Programm „ethtool“. Installiere es mit: sudo apt install ethtool")
    w = net_wol(name)
    if not w["supported"]:
        raise ApiError("Diese Netzwerkkarte kann Wake-on-LAN nicht (oder es ist im BIOS ausgeschaltet).")
    rc, out, err = run(["ethtool", "-s", name, "wol", "g" if on else "d"], timeout=15)
    if rc != 0:
        raise ApiError("Das hat nicht geklappt: " + (err or out).strip()[-120:])
    unit = "/etc/systemd/system/serverpanel-wol@.service"
    if on:
        with open(unit, "w") as f:
            f.write("[Unit]\nDescription=Wake-on-LAN fuer %i (ServerPanel)\nAfter=network.target\n\n[Service]\nType=oneshot\nRemainAfterExit=yes\nExecStart=" + (shutil.which("ethtool") or "/usr/sbin/ethtool") + " -s %i wol g\n\n[Install]\nWantedBy=multi-user.target\n")
        run(["systemctl", "daemon-reload"], timeout=20)
        run(["systemctl", "enable", f"serverpanel-wol@{name}.service"], timeout=20)
    else:
        run(["systemctl", "disable", f"serverpanel-wol@{name}.service"], timeout=20)
    audit(req.user, f"Wake-on-LAN auf {name}: {'AN' if on else 'AUS'}")
    return {"ok": True, "wol": net_wol(name)}


def api_net_ethtool(req):
    if shutil.which("ethtool"):
        return {"ok": True}
    if not apt_ok():
        raise ApiError("Dieses System hat kein apt-get.")
    rc, out, err = run(APT + ["install", "-y", "-q", "ethtool"], timeout=300)
    if rc != 0 or not shutil.which("ethtool"):
        raise ApiError("Die Installation hat nicht geklappt: " + _apt_msg(out, err))
    return {"ok": True}


def net_alerts(admin):
    """Meldungen für die Statuszeile: Netzwerkkabel ab."""
    out = []
    for n in net_interfaces_cached():
        if n["kind"] != "ethernet":
            continue
        if n["state"] == "up":
            NET_SEEN_UP.add(n["name"])
        elif n["name"] in NET_SEEN_UP:
            out.append({"id": "net:" + n["name"], "level": "bad", "title": f"Netzwerkkabel an {n['name']} nicht verbunden", "text": "Die Netzwerkkarte hatte Verbindung und hat sie verloren. Prüfe Kabel, Router und Switch.", "go": "#/network"})
    p = net_pending() if admin else None
    if p:
        out.append({"id": "net-pending", "level": "warn", "title": "Netzwerk-Änderung wartet auf Bestätigung", "text": "Bestätige sie, sonst wird sie nach kurzer Zeit zurückgenommen.", "go": "#/network"})
    return out


