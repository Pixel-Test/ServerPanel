# Datei: py/firewall/firewall.py
# Firewall (nftables): eigene Tabelle mit Regeln; der Zugang zum ServerPanel und zu SSH bleibt immer
# offen, mit Rückfall bei Aussperrung.

# ================================================================ FIREWALL (nftables, eigene Tabelle)
FW_TABLE = "serverpanel_fw"
FW_FILE = "/etc/serverpanel-firewall.nft"
FW_UNIT = "/etc/systemd/system/serverpanel-firewall.service"
FW_WAIT = int(os.environ.get("SERVERPANEL_FW_WAIT", "60"))      # so lange hat man Zeit, eine neue Firewall zu bestätigen
FW_PENDING = {}
fw_lock = threading.RLock()
FW_LAN4 = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16")
FW_LAN6 = ("fe80::/10", "fc00::/7")
FW_PORTS_RE = re.compile(r"^\d{1,5}(-\d{1,5})?(,\d{1,5}(-\d{1,5})?)*$")


def fw_nft():
    return shutil.which("nft") or ""


def fw_cfg():
    with cfg_lock:
        c = dict(CFG.get("fw") or {})
    return {"enabled": bool(c.get("enabled")), "ping": c.get("ping") is not False, "lan_only": bool(c.get("lan_only")), "rules": [dict(r) for r in (c.get("rules") or []) if isinstance(r, dict)][:60]}


def fw_ports_clean(text):
    t = re.sub(r"\s+", "", str(text or "")).replace(";", ",")
    if not FW_PORTS_RE.match(t) or len(t.split(",")) > 20:
        raise ApiError("Bitte Ports so angeben: 22 oder 80,443 oder 25565-25570 (höchstens 20 Angaben).")
    out = []
    for part in t.split(","):
        a, _, b = part.partition("-")
        lo, hi = int(a), int(b or a)
        if not (1 <= lo <= 65535 and 1 <= hi <= 65535 and lo <= hi):
            raise ApiError("Die Ports müssen zwischen 1 und 65535 liegen (bei einem Bereich zuerst der kleinere).")
        out.append(str(lo) if lo == hi else f"{lo}-{hi}")
    return ",".join(out)


def fw_rule_clean(r):
    if not isinstance(r, dict):
        raise ApiError("Ungültige Regel.")
    name = str(r.get("name") or "").strip()
    if not name or len(name) > 40 or any(ord(c) < 32 for c in name):
        raise ApiError("Jede Regel braucht einen Namen (höchstens 40 Zeichen).")
    proto = r.get("proto")
    if proto not in ("tcp", "udp", "both"):
        raise ApiError("Bitte TCP, UDP oder beides wählen.")
    src = r.get("src") or "any"
    if src not in ("any", "lan", "cidr"):
        raise ApiError("Ungültige Quelle.")
    out = {"id": str(r.get("id") or ""), "name": name, "proto": proto, "ports": fw_ports_clean(r.get("ports")), "src": src, "action": "drop" if r.get("action") == "drop" else "accept", "on": r.get("on") is not False}
    if not re.fullmatch(r"[a-f0-9]{8}", out["id"]):
        out["id"] = secrets.token_hex(4)
    if src == "cidr":
        try:
            net = ipaddress.ip_network(str(r.get("cidr") or "").strip(), strict=False)
        except ValueError:
            raise ApiError("Die Adresse oder das Netz stimmt nicht (z. B. 192.168.1.20 oder 192.168.1.0/24).")
        out["cidr"] = str(net)
    return out


def fw_cfg_clean(b):
    rules = b.get("rules")
    if not isinstance(rules, list) or len(rules) > 60:
        raise ApiError("Es sind höchstens 60 Regeln möglich.")
    clean = [fw_rule_clean(x) for x in rules]
    if len({x["id"] for x in clean}) != len(clean):
        raise ApiError("Doppelte Regeln.")
    return {"enabled": bool(b.get("enabled")), "ping": b.get("ping") is not False, "lan_only": bool(b.get("lan_only")), "rules": clean}


def fw_ssh_port(lst=None):
    for p in (lst if lst is not None else fw_listening()):
        if p["program"] == "sshd" and p["proto"] == "tcp":
            return p["port"]
    try:
        m = re.search(r"^\s*Port\s+(\d{1,5})\s*$", _read("/etc/ssh/sshd_config"), re.M)
        if m:
            return int(m.group(1))
    except (ValueError, OSError):
        pass
    return 22


def fw_src_frags(src, cidr=""):
    """Quell-Bedingungen als nft-Bausteine: leer = von überall."""
    if src == "lan":
        return ["ip saddr { " + ", ".join(FW_LAN4) + " }", "ip6 saddr { " + ", ".join(FW_LAN6) + " }"]
    if src == "cidr":
        return [("ip6 saddr " if ":" in cidr else "ip saddr ") + cidr]
    return [""]


def fw_ports_nft(ports):
    return ports if "," not in ports else "{ " + ", ".join(ports.split(",")) + " }"


def fw_build(cfg, ssh_port, my_ip=""):
    """Der komplette nft-Text. Alte Tabelle wird im selben Schritt ersetzt (atomar)."""
    L = [f"table inet {FW_TABLE} {{", "}", f"delete table inet {FW_TABLE}", f"table inet {FW_TABLE} {{", "  chain input {", "    type filter hook input priority 0; policy drop;",
         '    iifname "lo" accept', "    ct state established,related accept", "    ct state invalid drop",
         "    ip protocol icmp icmp type { destination-unreachable, time-exceeded, parameter-problem } accept",
         "    ip6 nexthdr icmpv6 icmpv6 type { destination-unreachable, packet-too-big, time-exceeded, parameter-problem, nd-router-solicit, nd-router-advert, nd-neighbor-solicit, nd-neighbor-advert } accept",
         "    udp dport 68 accept"]                                      # Antworten des Routers auf DHCP
    if cfg["ping"]:
        L += ["    ip protocol icmp icmp type echo-request accept", "    ip6 nexthdr icmpv6 icmpv6 type echo-request accept"]

    def emit(rule_id, proto, ports, frags, action):
        for fr in frags:
            for pr in (("tcp", "udp") if proto == "both" else (proto,)):
                L.append(f"    {fr + ' ' if fr else ''}{pr} dport {fw_ports_nft(ports)} counter {action} comment \"sp:{rule_id}\"")
    rules = [r for r in cfg["rules"] if r.get("on", True)]
    for r in rules:                                                     # erst die Sperren
        if r["action"] == "drop":
            emit(r["id"], r["proto"], r["ports"], fw_src_frags(r["src"], r.get("cidr", "")), "drop")
    access = fw_ports_nft(f"{PORT},{ssh_port}" if ssh_port != PORT else str(PORT))   # Zugang zum ServerPanel und zu SSH bleibt immer offen
    if cfg["lan_only"]:
        frags = fw_src_frags("lan")
        if my_ip:
            try:
                frags.append(("ip6 saddr " if ":" in my_ip else "ip saddr ") + str(ipaddress.ip_address(my_ip)))
            except ValueError:
                pass
    else:
        frags = [""]
    for fr in frags:
        L.append(f"    {fr + ' ' if fr else ''}tcp dport {access} counter accept comment \"sp:zugang\"")
    for r in rules:
        if r["action"] == "accept":
            emit(r["id"], r["proto"], r["ports"], fw_src_frags(r["src"], r.get("cidr", "")), "accept")
    L += ['    counter drop comment "sp:blocked"', "  }", "}"]
    return "\n".join(L) + "\n"


def fw_applied():
    return bool(fw_nft()) and run([fw_nft(), "list", "table", "inet", FW_TABLE], timeout=15)[0] == 0


def fw_counters():
    out = {}
    if not fw_nft():
        return out
    rc, o, e = run([fw_nft(), "-j", "list", "table", "inet", FW_TABLE], timeout=15)
    if rc != 0:
        return out
    try:
        for it in json.loads(o).get("nftables", []):
            r = it.get("rule")
            if not r or not str(r.get("comment", "")).startswith("sp:"):
                continue
            for ex in r.get("expr", []):
                if "counter" in ex:
                    k = r["comment"][3:]
                    cur = out.setdefault(k, {"packets": 0, "bytes": 0})
                    cur["packets"] += int(ex["counter"].get("packets", 0))
                    cur["bytes"] += int(ex["counter"].get("bytes", 0))
    except (ValueError, TypeError, AttributeError):
        pass
    return out


def fw_parse_net(lines, proto, state, inodes, seen):
    """Zeilen aus /proc/net/tcp usw. lesen: wartende Anschlüsse mit Programm und der Angabe, ob sie nur lokal erreichbar sind."""
    for ln in lines:
        f = ln.split()
        if len(f) > 9 and f[3] == state:
            addr, hexport = f[1].rsplit(":", 1)
            port = int(hexport, 16)
            local = addr in ("0100007F", "00000000000000000000000001000000")
            cur = seen.get((port, proto))
            if cur is None or (cur["local_only"] and not local):
                seen[(port, proto)] = {"port": port, "proto": proto, "program": inodes.get(f[9], ""), "local_only": local}


def fw_listening():
    """Auf welchen Ports (TCP und UDP) wartet dieser Server, und welches Programm gehört dazu?"""
    inodes = {}
    for p in os.listdir("/proc"):
        if not p.isdigit():
            continue
        try:
            comm = open(f"/proc/{p}/comm").read().strip()
            for fd in os.listdir(f"/proc/{p}/fd"):
                try:
                    l = os.readlink(f"/proc/{p}/fd/{fd}")
                except OSError:
                    continue
                if l.startswith("socket:["):
                    inodes[l[8:-1]] = comm
        except OSError:
            continue
    seen = {}
    for fn, proto, state in (("/proc/net/tcp", "tcp", "0A"), ("/proc/net/tcp6", "tcp", "0A"), ("/proc/net/udp", "udp", "07"), ("/proc/net/udp6", "udp", "07")):
        try:
            lines = open(fn).read().splitlines()[1:]
        except OSError:
            continue
        fw_parse_net(lines, proto, state, inodes, seen)
    return [seen[k] for k in sorted(seen)][:120]


def fw_port_status(cfg, port, proto, ssh_port, builtin=True):
    """Kommt man von außen auf diesen Port? -> 'any', 'lan', 'ip' oder 'no'"""
    if builtin and proto == "tcp" and port in (PORT, ssh_port):
        return "lan" if cfg["lan_only"] else "any"
    best = "no"
    rank = {"no": 0, "ip": 1, "lan": 2, "any": 3}
    for r in cfg["rules"]:
        if not r.get("on", True) or r["action"] != "accept" or r["proto"] not in (proto, "both") or not r.get("ports"):
            continue
        for part in r["ports"].split(","):
            a, _, b = part.partition("-")
            if int(a) <= port <= int(b or a):
                lvl = {"any": "any", "lan": "lan", "cidr": "ip"}[r["src"]]
                if rank[lvl] > rank[best]:
                    best = lvl
    return best


def fw_write_persist(cfg, ssh_port):
    text = fw_build(cfg, ssh_port)
    with open(FW_FILE, "w") as f:
        f.write(text)
    os.chmod(FW_FILE, 0o600)
    nftbin = fw_nft() or "/usr/sbin/nft"
    with open(FW_UNIT, "w") as f:
        f.write(f"[Unit]\nDescription=ServerPanel-Firewall\nBefore=network-pre.target\nWants=network-pre.target\n\n[Service]\nType=oneshot\nRemainAfterExit=yes\nExecStart={nftbin} -f {FW_FILE}\nExecStop=-{nftbin} delete table inet {FW_TABLE}\n\n[Install]\nWantedBy=multi-user.target\n")
    run(["systemctl", "daemon-reload"], timeout=30)
    run(["systemctl", "enable", "serverpanel-firewall.service"], timeout=30)


def fw_remove_persist():
    run(["systemctl", "disable", "serverpanel-firewall.service"], timeout=30)
    for p in (FW_FILE, FW_UNIT):
        try:
            os.remove(p)
        except OSError:
            pass
    run(["systemctl", "daemon-reload"], timeout=30)


def fw_load(cfg, my_ip=""):
    """Regeln in den Kernel laden (oder die Tabelle entfernen). Wirft ApiError bei Fehlern, ohne etwas zu ändern."""
    if not cfg["enabled"]:
        run([fw_nft(), "delete", "table", "inet", FW_TABLE], timeout=15)
        return
    text = fw_build(cfg, fw_ssh_port(), my_ip)
    rc, out, err = run([fw_nft(), "-c", "-f", "-"], inp=text, timeout=30)
    if rc != 0:
        raise ApiError("Die Firewall-Regeln wurden von nft abgelehnt: " + (err or out).strip()[-200:])
    rc, out, err = run([fw_nft(), "-f", "-"], inp=text, timeout=30)
    if rc != 0:
        raise ApiError("Die Firewall ließ sich nicht laden: " + (err or out).strip()[-200:])


def fw_pending():
    with fw_lock:
        p = dict(FW_PENDING)
    return {"left": max(0, int(p["until"] - time.time())), "wait": FW_WAIT} if p else None


def fw_revert(user="system", why="zurückgesetzt"):
    with fw_lock:
        p = dict(FW_PENDING)
        if not p:
            return False
        FW_PENDING.clear()
        if not p.get("ufw"):
            with cfg_lock:
                CFG["fw"] = p["old"]
                save_config()
    if p.get("ufw"):
        fwu_restore(p["ufw"]["snap"], p["ufw"]["was_active"])
        fwu_drop_snap()
    else:
        try:
            fw_load(p["old"])
        except ApiError:
            run([fw_nft(), "delete", "table", "inet", FW_TABLE], timeout=15)
    audit(user, f"Firewall: Änderung {why}")
    return True


def fw_timer(until):
    while time.time() < until:
        time.sleep(0.5)
        with fw_lock:
            if not FW_PENDING or FW_PENDING.get("until") != until:
                return
    fw_revert("system", "nicht bestätigt, automatisch zurückgesetzt")


def api_fw_confirm(req):
    with fw_lock:
        if not FW_PENDING:
            raise ApiError("Es wartet keine Firewall-Änderung auf Bestätigung.")
        was_ufw = bool(FW_PENDING.get("ufw"))
        FW_PENDING.clear()
    if was_ufw:                                                          # ufw behält die Regeln selbst, auch nach einem Neustart
        fwu_drop_snap()
        audit(req.user, "Firewall (ufw): Änderung bestätigt")
        return {"ok": True}
    cfg = fw_cfg()
    if cfg["enabled"]:
        fw_write_persist(cfg, fw_ssh_port())
    else:
        fw_remove_persist()
    audit(req.user, "Firewall: Änderung bestätigt")
    return {"ok": True}


def api_fw_revert(req):
    if not fw_revert(req.user, "zurückgesetzt"):
        raise ApiError("Es wartet keine Firewall-Änderung.")
    return {"ok": True}


def api_fw_install(req):
    if fw_mode() != "nft":
        raise ApiError("Auf diesem Server gibt es schon eine Firewall (" + fw_mode() + "). Das ServerPanel benutzt sie.")
    if fw_nft():
        raise ApiError("nftables ist schon installiert.")
    if not apt_ok():
        raise ApiError("Dieses System hat kein apt-get. Installiere nftables von Hand.")
    rc, out, err = run(["env", "DEBIAN_FRONTEND=noninteractive", "LC_ALL=C", "apt-get", "install", "-y", "-q", "nftables"], timeout=900)
    if rc != 0:
        raise ApiError("Die Installation hat nicht geklappt: " + _apt_msg(out, err))
    audit(req.user, "Firewall: nftables installiert")
    return {"ok": True}


def fw_state(req_ip=""):
    mode = fw_mode()
    if mode == "ufw":
        return fwu_state(req_ip)
    if mode == "firewalld":
        rc, out, err = run(["firewall-cmd", "--state"], timeout=15)
        return {"mode": "firewalld", "installed": True, "version": "firewalld", "cfg": {"enabled": rc == 0, "ping": True, "lan_only": False, "rules": []}, "applied": rc == 0, "pending": None, "listening": [], "counters": {},
                "panel_port": PORT, "ssh_port": fw_ssh_port(), "my_ip": req_ip, "wait": FW_WAIT, "apt": False}
    cfg, lst = fw_cfg(), fw_listening()
    ssh = fw_ssh_port(lst)
    ports = []
    for p in lst:
        ports.append(dict(p, status=fw_port_status(cfg, p["port"], p["proto"], ssh)))
    ver = ""
    if fw_nft():
        ver = (run([fw_nft(), "--version"], timeout=10)[1] or "").strip()
    return {"mode": "nft", "installed": bool(fw_nft()), "version": ver, "cfg": cfg, "applied": fw_applied(), "pending": fw_pending(), "listening": ports, "counters": fw_counters(),
            "panel_port": PORT, "ssh_port": ssh, "my_ip": req_ip, "wait": FW_WAIT, "apt": apt_ok()}


def api_fw(req):
    return fw_state(req.ip)


def api_fw_save(req):
    mode = fw_mode()
    if mode == "ufw":
        return fwu_save(req)
    if mode == "firewalld":
        raise ApiError("Auf diesem Server läuft firewalld. Stelle die Regeln dort ein (firewall-cmd), das ServerPanel ändert sie nicht.")
    if not fw_nft():
        raise ApiError("Dafür muss zuerst nftables installiert werden.")
    cfg = fw_cfg_clean(req.body)
    with fw_lock:
        if FW_PENDING:
            raise ApiError("Es wartet noch eine Änderung auf Bestätigung. Bestätige oder setze sie zurück.")
        old = fw_cfg()
        fw_load(cfg, req.ip)                                           # bei Fehler: nichts ist geändert
        with cfg_lock:
            CFG["fw"] = cfg
            save_config()
        audit(req.user, "Firewall: " + ("an, " + str(len(cfg["rules"])) + " Regeln" if cfg["enabled"] else "aus"))
        if cfg["enabled"] and cfg != old:                              # Schutz vor dem Aussperren: ohne Bestätigung wird zurückgesetzt
            until = time.time() + FW_WAIT
            FW_PENDING.clear()
            FW_PENDING.update(until=until, old=old, user=req.user)
            threading.Thread(target=fw_timer, args=(until,), daemon=True).start()
            return fw_state(req.ip)
    if cfg["enabled"]:
        fw_write_persist(cfg, fw_ssh_port())
    else:
        fw_remove_persist()
    return fw_state(req.ip)


def fw_boot():
    """Nach dem Start des ServerPanels: Firewall wieder laden, falls sie an sein soll und die Tabelle fehlt."""
    try:
        if fw_mode() == "ufw":
            fwu_boot()
            return
        cfg = fw_cfg()
        if cfg["enabled"] and fw_nft() and not fw_applied():
            fw_load(cfg)
    except (ApiError, OSError) as e:
        audit("system", f"Firewall: Start fehlgeschlagen: {str(e)[:120]}")


