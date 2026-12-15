# Datei: py/firewall/ufw.py
# Firewall, ufw: ist ufw schon da, steuert das ServerPanel sie, statt eine zweite Firewall anzulegen.

# ---- ufw (Uncomplicated Firewall): ist sie schon da, steuert das ServerPanel sie, statt eine zweite Firewall daneben zu setzen
FWU_FILES = ["/etc/ufw/user.rules", "/etc/ufw/user6.rules", "/etc/ufw/ufw.conf"]
FWU_ACCESS_ID = "0a11ac35"
FWU_LAN = tuple(FW_LAN4) + tuple(FW_LAN6)


def fw_mode():
    if shutil.which("ufw"):
        return "ufw"
    if shutil.which("firewall-cmd"):
        return "firewalld"
    return "nft"


def fwu_snap_dir():
    return os.path.join(DATA, "fw_snap")


def fwu_active():
    rc, out, err = run(["ufw", "status"], timeout=20)
    return rc == 0 and bool(re.search(r"^Status:\s*active", out, re.M))


def fwu_defaults():
    rc, out, err = run(["ufw", "status", "verbose"], timeout=20)
    m = re.search(r"^Default:\s*(\w+)\s*\(incoming\)", out, re.M)
    return m.group(1) if m else ""


def fwu_ipv6():
    try:
        return not re.search(r"^\s*IPV6\s*=\s*no", _read("/etc/default/ufw"), re.M | re.I)
    except OSError:
        return True


def fwu_parse_line(line):
    """Eine Zeile aus „ufw show added“ als Regel. Alles Ungewöhnliche (Schnittstellen, Programme, Limit …) bleibt „raw“: sichtbar und löschbar, nicht änderbar."""
    try:
        tok = shlex.split(line)
    except ValueError:
        return None
    if len(tok) < 3 or tok[0] != "ufw":
        return None
    spec = list(tok[1:])
    comment = ""
    if "comment" in spec:
        i = spec.index("comment")
        comment, spec = " ".join(spec[i + 1:]), spec[:i]
    text = " ".join(shlex.quote(x) for x in spec)
    base = {"raw": True, "rawtext": text, "spec": spec, "comment": comment, "proto": "both", "ports": "", "src": "any", "cidr": "", "action": "drop" if spec[:1] in (["deny"], ["reject"]) else "accept", "on": True}
    if spec[:1] not in (["allow"], ["deny"]):
        return base
    rest, ports, proto, src, i = spec[1:], "", "", "any", 0
    if rest and re.fullmatch(r"[\d:,]+(/(tcp|udp))?", rest[0]):
        pp, _, pr = rest[0].partition("/")
        ports, proto, rest = pp, pr, rest[1:]
    while i < len(rest):
        t, nxt = rest[i], (rest[i + 1] if i + 1 < len(rest) else "")
        if t == "proto" and nxt in ("tcp", "udp"):
            proto, i = nxt, i + 2
        elif t == "from" and nxt:
            src, i = nxt, i + 2
        elif t == "to" and nxt in ("any", "Anywhere", "0.0.0.0/0", "::/0"):
            i += 2
        elif t == "port" and re.fullmatch(r"[\d:,]+", nxt) and i >= 2 and rest[i - 2] == "to":
            ports, i = nxt, i + 2
        else:
            return base
    if not ports:
        return base
    if src.lower() in ("any", "anywhere"):
        src = "any"
    else:
        try:
            src = str(ipaddress.ip_network(src, strict=False))
        except ValueError:
            return base
    kind = "any" if src == "any" else "lan" if src in FWU_LAN else "cidr"
    try:
        fw_ports_clean(ports.replace(":", "-"))
    except ApiError:
        return base
    return dict(base, raw=False, proto=proto or "both", ports=ports.replace(":", "-"), src=kind, cidr=src if kind == "cidr" else "")


def fwu_rules():
    """Regeln aus ufw; Teile mit derselben Panel-Kennung (Heimnetz, TCP+UDP) sind eine Regel."""
    rc, out, err = run(["ufw", "show", "added"], timeout=20)
    if rc != 0:
        return []
    groups, order = {}, []
    for ln in out.splitlines():
        p = fwu_parse_line(ln.strip()) if ln.startswith("ufw ") else None
        if not p:
            continue
        m = re.match(r"^sp:([a-f0-9]{8}):(.*)$", p["comment"])
        rid = m.group(1) if m and not p["raw"] else hashlib.sha1(p["rawtext"].encode()).hexdigest()[:8]
        name = m.group(2) if m else (p["comment"] or ("Eigene Regel" if not p["raw"] else "Eigene ufw-Regel"))
        if rid in groups:
            g = groups[rid]
            g["members"].append(p["spec"])
            if p["proto"] != g["proto"]:
                g["proto"] = "both"
            if p["src"] == "lan":
                g["src"], g["cidr"] = "lan", ""
        else:
            groups[rid] = dict(p, id=rid, name=name[:40], members=[p["spec"]])
            order.append(rid)
    res = []
    for rid in order:
        g = groups[rid]
        g.pop("spec", None)
        g.pop("comment", None)
        res.append(g)
    return res


def fwu_name(n):
    return re.sub(r"[^\w .\-+()]", "", str(n))[:40].strip() or "Regel"


def fwu_add_cmds(r):
    """ufw-Befehle für eine Regel: Heimnetz = mehrere Quellen, Liste/Bereich mit „TCP und UDP“ = zwei Befehle."""
    ports = r["ports"].replace("-", ":")
    multi = "," in ports or ":" in ports
    protos = (["tcp", "udp"] if multi else [None]) if r["proto"] == "both" else [r["proto"]]
    srcs = [x for x in FWU_LAN if fwu_ipv6() or ":" not in x] if r["src"] == "lan" else [r["cidr"]] if r["src"] == "cidr" else ["any"]
    if r["src"] == "cidr" and ":" in r["cidr"] and not fwu_ipv6():
        raise ApiError("IPv6 ist in ufw ausgeschaltet. Bitte eine IPv4-Adresse angeben.")
    cmds = []
    for pr in protos:
        for sc in srcs:
            cmds.append(["ufw"] + (["insert", "1"] if r["action"] == "drop" else []) + ["allow" if r["action"] == "accept" else "deny"] + (["proto", pr] if pr else []) + ["from", sc, "to", "any", "port", ports, "comment", f"sp:{r['id']}:{fwu_name(r['name'])}"])
    return cmds


def fwu_del_cmds(r):
    return [["ufw", "--force", "delete"] + list(spec) for spec in r.get("members", [])]


def fwu_snapshot():
    d = fwu_snap_dir()
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, mode=0o700, exist_ok=True)
    for i, f in enumerate(FWU_FILES):
        if os.path.exists(f):
            shutil.copy2(f, os.path.join(d, str(i)))
    return d


def fwu_restore(snap, was_active):
    """Den Stand von vorher zurückholen (Regeldateien) und ufw darauf umstellen."""
    for i, f in enumerate(FWU_FILES):
        src = os.path.join(snap, str(i))
        if os.path.exists(src):
            shutil.copy2(src, f)
    if was_active:
        run(["ufw", "--force", "reload"], timeout=60)
    else:
        run(["ufw", "disable"], timeout=60)


def fwu_drop_snap():
    shutil.rmtree(fwu_snap_dir(), ignore_errors=True)


def fwu_same(a, b):
    return all((a.get(k) or "") == (b.get(k) or "") for k in ("proto", "ports", "src", "cidr", "action")) and fwu_name(a.get("name")) == fwu_name(b.get("name"))


def fwu_cfg():
    return {"enabled": fwu_active(), "ping": True, "lan_only": False, "rules": fwu_rules()}


def fwu_apply(body):
    """Stellt ufw auf die gewünschten Regeln. Liefert (geändert, Rücksetz-Info). Bei einem Fehler wird alles zurückgesetzt."""
    cur = fwu_rules()
    curmap = {r["id"]: r for r in cur}
    rules = body.get("rules")
    if not isinstance(rules, list) or len(rules) > 100:
        raise ApiError("Es sind höchstens 100 Regeln möglich.")
    raw_keep = {str(r.get("id")) for r in rules if isinstance(r, dict) and curmap.get(str(r.get("id")), {}).get("raw")}
    want = [fw_rule_clean(r) for r in rules if isinstance(r, dict) and str(r.get("id")) not in raw_keep]
    if len({r["id"] for r in want} | raw_keep) != len(want) + len(raw_keep):
        raise ApiError("Doppelte Regeln.")
    enable = bool(body.get("enabled"))
    if enable:                                                           # Zugang zum ServerPanel und zu SSH nie aussperren
        ssh = fw_ssh_port()
        others = [dict(w, on=True) for w in want if w["id"] != FWU_ACCESS_ID]
        need = [p for p in (PORT, ssh) if fw_port_status({"lan_only": False, "rules": others}, p, "tcp", -1, False) == "no"]
        want = [w for w in want if w["id"] != FWU_ACCESS_ID]
        if need:
            want.append({"id": FWU_ACCESS_ID, "name": "Zugang (automatisch)", "proto": "tcp", "ports": ",".join(str(p) for p in sorted(set(need))), "src": "any", "action": "accept", "on": True})
    wmap = {w["id"]: w for w in want}
    delete = [r for r in cur if (r["id"] not in raw_keep and r["id"] not in wmap) or (r["id"] in wmap and not fwu_same(r, wmap[r["id"]]))]
    add = [w for w in want if w["id"] not in curmap or not fwu_same(curmap[w["id"]], w)]
    was_active = fwu_active()
    if not (delete or add) and enable == was_active:
        return False, None
    cmds = []
    for r in delete:
        cmds += fwu_del_cmds(r)
    for w in add:
        cmds += fwu_add_cmds(w)
    if enable and not was_active:
        cmds.append(["ufw", "--force", "enable"])
    elif not enable and was_active:
        cmds.append(["ufw", "disable"])
    snap = fwu_snapshot()
    for c in cmds:
        rc, out, err = run(c, timeout=60)
        if rc != 0 and c[1:2] == ["insert"]:                             # bei noch leerer Liste geht „insert 1“ nicht
            rc, out, err = run(["ufw"] + c[3:], timeout=60)
        if rc != 0:
            fwu_restore(snap, was_active)
            fwu_drop_snap()
            raise ApiError("ufw hat einen Befehl abgelehnt, alles wurde zurückgesetzt: " + ((err or out).strip()[-160:] or " ".join(c)[:80]))
    return True, {"snap": snap, "was_active": was_active}


def fwu_state(req_ip=""):
    cfg, lst = fwu_cfg(), fw_listening()
    ssh = fw_ssh_port(lst)
    deny_in = fwu_defaults() in ("deny", "reject", "")
    mine = dict(cfg, rules=[dict(r, on=True) for r in cfg["rules"] if not r.get("raw")])
    ports = []
    for p in lst:
        ports.append(dict(p, status=fw_port_status(mine, p["port"], p["proto"], -1, False) if cfg["enabled"] and deny_in else "any"))
    ver = (run(["ufw", "version"], timeout=10)[1] or "").strip().splitlines()[:1]
    return {"mode": "ufw", "installed": True, "version": ver[0] if ver else "ufw", "cfg": cfg, "applied": cfg["enabled"], "pending": fw_pending(), "listening": ports, "counters": {},
            "panel_port": PORT, "ssh_port": ssh, "my_ip": req_ip, "wait": FW_WAIT, "apt": False, "defaults": fwu_defaults()}


def fwu_save(req):
    with fw_lock:
        if FW_PENDING:
            raise ApiError("Es wartet noch eine Änderung auf Bestätigung. Bestätige oder setze sie zurück.")
        changed, info = fwu_apply(req.body)
        enable = bool(req.body.get("enabled"))
        if changed:
            audit(req.user, "Firewall (ufw): " + ("an" if enable else "aus") + ", Regeln geändert")
        if changed and enable:                                           # Schutz vor dem Aussperren: ohne Bestätigung wird zurückgesetzt
            until = time.time() + FW_WAIT
            FW_PENDING.clear()
            FW_PENDING.update(until=until, old=None, user=req.user, ufw=info)
            try:
                with open(os.path.join(info["snap"], "pending"), "w") as f:
                    json.dump({"was_active": info["was_active"]}, f)
            except OSError:
                pass
            threading.Thread(target=fw_timer, args=(until,), daemon=True).start()
        elif info:
            fwu_drop_snap()
    return fw_state(req.ip)


def fwu_boot():
    """Wurde das ServerPanel mitten in einer unbestätigten Änderung beendet, wird der alte Stand zurückgeholt."""
    marker = os.path.join(fwu_snap_dir(), "pending")
    try:
        with open(marker) as f:
            was = bool(json.load(f).get("was_active"))
    except (OSError, ValueError):
        return
    fwu_restore(fwu_snap_dir(), was)
    fwu_drop_snap()
    audit("system", "Firewall (ufw): unbestätigte Änderung nach Neustart zurückgesetzt")


