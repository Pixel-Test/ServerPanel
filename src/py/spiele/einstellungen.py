# Datei: py/spiele/einstellungen.py
# Spiele-Server: Einstellungen (server.properties), Spieler, Whitelist, Dateien und Plugins bearbeiten.

# ---------------------------------------------------------------- Einstellungen (server.properties), Dateien, Plugins, Spieler
GM_PROPS = [
    ("motd", "text", "Beschreibung (MOTD)", "Der Text in der Serverliste."),
    ("max-players", "int:1:500", "Höchste Spielerzahl", ""),
    ("difficulty", "choice:peaceful,easy,normal,hard", "Schwierigkeit", ""),
    ("gamemode", "choice:survival,creative,adventure,spectator", "Spielmodus", "Für neue Spieler."),
    ("pvp", "bool", "Spieler dürfen sich bekämpfen (PvP)", ""),
    ("white-list", "bool", "Nur Spieler auf der Whitelist dürfen rein", ""),
    ("online-mode", "bool", "Nur gekaufte Konten (Online-Modus)", "Ausgeschaltet ist es unsicher: Jeder kann sich als jemand anderes ausgeben."),
    ("view-distance", "int:2:32", "Sichtweite (Chunks)", "Kleiner = weniger Last."),
    ("simulation-distance", "int:2:32", "Simulationsweite (Chunks)", "Kleiner = weniger Last."),
    ("spawn-protection", "int:0:256", "Schutzradius am Spawn", ""),
    ("allow-flight", "bool", "Fliegen erlauben", ""),
    ("allow-nether", "bool", "Nether erlauben", ""),
    ("hardcore", "bool", "Hardcore", ""),
    ("spawn-monsters", "bool", "Monster erscheinen lassen", ""),
    ("spawn-animals", "bool", "Tiere erscheinen lassen", ""),
    ("enable-command-block", "bool", "Befehlsblöcke erlauben", ""),
    ("force-gamemode", "bool", "Spielmodus bei jedem Betreten setzen", ""),
    ("level-name", "text", "Name der Welt (Ordner)", "Nur ändern, wenn du weißt, was du tust."),
    ("level-seed", "text", "Startwert der Welt (Seed)", "Gilt nur für neue Welten."),
]


def gm_prop_check(kind, val):
    if kind == "bool":
        if val not in (True, False, "true", "false"):
            raise ApiError("Ungültiger Wert (an/aus).")
        return "true" if val in (True, "true") else "false"
    if kind.startswith("int"):
        _, lo, hi = kind.split(":")
        try:
            n = int(val)
        except (TypeError, ValueError):
            raise ApiError("Hier muss eine Zahl stehen.")
        if not int(lo) <= n <= int(hi):
            raise ApiError(f"Die Zahl muss zwischen {lo} und {hi} liegen.")
        return str(n)
    if kind.startswith("choice"):
        if val not in kind.split(":", 1)[1].split(","):
            raise ApiError("Ungültige Auswahl.")
        return str(val)
    v = str(val)
    if len(v) > 200 or re.search(r"[\r\n\0]", v):
        raise ApiError("Der Text ist zu lang oder enthält einen Zeilenumbruch.")
    return v


def api_games_props(req):
    gm_need_enabled()
    rec = gm_rec(str(req.body.get("id") or ""))
    changes = req.body.get("set")
    pw, _ = gm_user_info()
    if changes is not None:
        if not isinstance(changes, dict):
            raise ApiError("Ungültige Einstellungen.")
        sch = {k: kind for k, kind, _, _ in GM_PROPS}
        clean = {}
        for k, v in changes.items():
            if k not in sch:
                raise ApiError(f"Die Einstellung „{k}“ gibt es hier nicht. Nutze den Datei-Editor.")
            clean[k] = gm_prop_check(sch[k], v)
        if "level-name" in clean and not re.fullmatch(r"[A-Za-z0-9 _.-]{1,60}", clean["level-name"]):
            raise ApiError("Der Name der Welt darf nur Buchstaben, Ziffern, Leerzeichen, _ - und . enthalten.")
        gm_props_write(rec["dir"], clean, pw.pw_uid if pw else None, pw.pw_gid if pw else None)
        audit(req.user, f"Spiele: Einstellungen von „{rec['name']}“ geändert: {', '.join(sorted(clean))}")
    cur = gm_props_read(rec["dir"])
    return {"schema": [{"key": k, "type": t, "label": l, "hint": h} for k, t, l, h in GM_PROPS], "values": {k: cur.get(k, "") for k, _, _, _ in GM_PROPS}, "running": gm_running(rec),
            "has_file": os.path.exists(os.path.join(rec["dir"], "server.properties"))}


GM_EDIT_EXT = (".properties", ".yml", ".yaml", ".json", ".txt", ".toml", ".conf", ".cfg", ".ini")
GM_EDIT_SKIP = {"logs", "libraries", "versions", "cache", ".screen", "crash-reports", "world", "world_nether", "world_the_end", "debug"}


def gm_edit_list(rec):
    out = []
    base = rec["dir"]
    for dp, dns, fns in os.walk(base):
        depth = os.path.relpath(dp, base).count(os.sep) + (0 if dp == base else 1)
        dns[:] = [x for x in dns if x not in GM_EDIT_SKIP and not x.startswith(".") and depth < 4 and not os.path.exists(os.path.join(dp, x, "level.dat"))]
        for fn in sorted(fns):
            p = os.path.join(dp, fn)
            if fn.lower().endswith(GM_EDIT_EXT) and not os.path.islink(p):
                try:
                    sz = os.path.getsize(p)
                except OSError:
                    continue
                if sz <= 1_000_000:
                    out.append({"path": os.path.relpath(p, base), "size": sz})
        if len(out) >= 600:
            break
    return sorted(out, key=lambda x: (x["path"].count("/"), x["path"].lower()))


def api_games_files(req):
    gm_need_enabled()
    b = req.body
    rec = gm_rec(str(b.get("id") or ""))
    op = b.get("op")
    if op == "list":
        return {"files": gm_edit_list(rec)}
    rel = str(b.get("path") or "")
    if not rel.lower().endswith(GM_EDIT_EXT):
        raise ApiError("Diese Dateiart lässt sich hier nicht bearbeiten.")
    if rel.split("/")[0] in GM_EDIT_SKIP:
        raise ApiError("Dieser Ordner lässt sich hier nicht bearbeiten.")
    full = gm_in_dir(rec["dir"], rel)
    if op == "get":
        if not os.path.isfile(full) or os.path.getsize(full) > 1_000_000:
            raise ApiError("Diese Datei gibt es nicht oder sie ist zu groß (über 1 MB).")
        return {"path": rel, "text": open(full, encoding="utf-8", errors="replace").read()}
    if op == "put":
        text = b.get("text")
        if not isinstance(text, str) or len(text) > 1_000_000 or "\0" in text:
            raise ApiError("Der Text ist ungültig oder zu groß.")
        if not os.path.isfile(full):
            raise ApiError("Diese Datei gibt es nicht. Neue Dateien legt der Server selbst an.")
        st = os.stat(full)
        tmp = full + ".sp-tmp"
        with gm_open_new(rec["dir"], tmp, "w", (st.st_uid, st.st_gid), st.st_mode & 0o777, encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(tmp, full)
        audit(req.user, f"Spiele: Datei {rel} von „{rec['name']}“ gespeichert")
        return {"ok": True, "running": gm_running(rec)}
    raise ApiError("Ungültige Aktion.")


def gm_plugin_meta(path):
    for member in ("plugin.yml", "paper-plugin.yml", "fabric.mod.json", "quilt.mod.json"):
        txt = gm_zip_peek(path, member, 200_000)
        if not txt:
            continue
        if member.endswith(".json"):
            try:
                j = json.loads(txt)
                return str(j.get("name") or j.get("id") or "")[:60], str(j.get("version") or "")[:30]
            except ValueError:
                continue
        n = re.search(r"^name:\s*['\"]?([^'\"\r\n]+)", txt, re.M)
        v = re.search(r"^version:\s*['\"]?([^'\"\r\n]+)", txt, re.M)
        return (n.group(1).strip()[:60] if n else ""), (v.group(1).strip()[:30] if v else "")
    return "", ""


def gm_plugin_dirs(rec):
    return [f for f in ("plugins", "mods") if os.path.isdir(os.path.join(rec["dir"], f))]


def gm_plugin_states(rec, entries):
    """Pro Plugin: geladen, Fehler oder nicht geladen, aus dem Protokoll des letzten Starts. entries: [(Datei, Name)]"""
    txt = gm_log_fresh(rec, 800_000)
    i = txt.rfind("Starting minecraft server version")
    if i >= 0:
        txt = txt[i:]
    ok_n = {gm_norm(m.group(1)) for m in re.finditer(r"Enabling ([A-Za-z0-9_.\-]+) v", txt)}
    bad, why = {}, {}

    def line_of(pos):
        return txt[txt.rfind("\n", 0, pos) + 1:(txt.find("\n", pos) if txt.find("\n", pos) >= 0 else len(txt))]
    for rx in GM_BAD_RES:
        for m in rx.finditer(txt):
            k = gm_norm(m.group(1).replace(".jar", ""))
            bad[k] = True
            why.setdefault(k, re.sub(r"^\[[^\]]*\]\s*(\[[^\]]*\]:?\s*)?", "", line_of(m.start()).strip())[:160])
    tmp = {}
    try:
        gm_scan_problems(rec, tmp, txt.splitlines())              # Fehler, die auf ein zu altes/neues Plugin hindeuten (nur mit Beleg im Protokoll)
    except Exception:
        pass
    incompat = {gm_norm(x["plugin"]): x["text"] for x in tmp.get("problems", []) if x.get("plugin") and x.get("kind") not in ("java", "untested")}
    untested = {gm_norm(x["plugin"]): x["text"] for x in tmp.get("problems", []) if x.get("plugin") and x.get("kind") == "untested"}
    out = {}
    for fn, name in entries:
        if fn.endswith(".disabled"):
            out[fn] = ("off", "")
            continue
        keys = [gm_norm(fn[:-4]), gm_norm(name)]
        inc = next((v for k, v in incompat.items() if any(k == x or (len(k) >= 4 and x.startswith(k)) for x in keys if x)), None)
        if inc and not any(k in bad for k in keys):
            out[fn] = ("incompat", inc)
            continue
        unt = next((v for k, v in untested.items() if any(k == x for x in keys if x)), None)
        if unt and not any(k in bad for k in keys):
            out[fn] = ("untested", unt)
            continue
        hit = next((k for k in bad if any(k == x or (len(k) >= 4 and x.startswith(k)) for x in keys if x)), None)
        if hit:
            out[fn] = ("failed", why.get(hit, ""))
        elif any(x in ok_n for x in keys if x):
            out[fn] = ("loaded", "")
        elif ok_n:
            out[fn] = ("missing", "Im Protokoll des letzten Starts wird dieses Plugin nicht geladen.")
        else:
            out[fn] = ("unknown", "")
    return out


def api_games_plugins(req):
    gm_need_enabled()
    b = req.body
    rec = gm_rec(str(b.get("id") or ""))
    op = b.get("op") or "list"
    if op in ("toggle", "delete"):
        folder, name = str(b.get("folder") or ""), str(b.get("name") or "")
        if folder not in ("plugins", "mods") or not re.fullmatch(r"[A-Za-z0-9_. +()\-]{1,120}\.jar(\.disabled)?", name):
            raise ApiError("Ungültige Datei.")
        full = gm_in_dir(rec["dir"], f"{folder}/{name}")
        if not os.path.isfile(full):
            raise ApiError("Diese Datei gibt es nicht.")
        if op == "delete":
            os.remove(full)
            audit(req.user, f"Spiele: {folder}/{name} von „{rec['name']}“ gelöscht")
        else:
            new = name[:-9] if name.endswith(".disabled") else name + ".disabled"
            os.rename(full, os.path.join(rec["dir"], folder, new))
            audit(req.user, f"Spiele: {folder}/{name} von „{rec['name']}“ {'eingeschaltet' if name.endswith('.disabled') else 'ausgeschaltet'}")
    out = []
    for folder in gm_plugin_dirs(rec):
        for fn in sorted(os.listdir(os.path.join(rec["dir"], folder))):
            if re.fullmatch(r".+\.jar(\.disabled)?", fn):
                p = os.path.join(rec["dir"], folder, fn)
                n, v = gm_plugin_meta(p)
                out.append({"folder": folder, "file": fn, "name": n or fn.split(".jar")[0], "version": v, "enabled": not fn.endswith(".disabled"), "size": os.path.getsize(p)})
    st = gm_plugin_states(rec, [(x["file"], x["name"]) for x in out if x["folder"] == "plugins"]) if rec.get("kind") != "fabric" else {}
    lg = gm_log_fresh(rec, 800_000)
    lg = lg[max(0, lg.rfind("Starting minecraft server version")):]
    su = gm_plugin_selfupd(rec, lg)
    for x in out:
        x["state"], x["why"] = st.get(x["file"], ("", "")) if x["folder"] == "plugins" else ("", "")
        x["selfupd"] = su.get(gm_norm(x["name"]), "") if x["folder"] == "plugins" else ""
    return {"items": out, "running": gm_running(rec), "kind": rec.get("kind"), "folders": gm_plugin_dirs(rec)}


def api_games_plugin_add(req):
    gm_need_enabled()
    b = req.body
    rec = gm_rec(str(b.get("id") or ""))
    uid_, name, folder = str(b.get("upload") or ""), str(b.get("name") or ""), str(b.get("folder") or "")
    if folder not in ("plugins", "mods") or not re.fullmatch(r"[A-Za-z0-9_. +()\-]{1,120}\.jar", name):
        raise ApiError("Ungültiger Dateiname (er muss auf .jar enden).")
    src = os.path.join(GM_UPLOADS, uid_ + ".zip") if re.fullmatch(r"[a-f0-9]{16}", uid_) else ""
    if not src or not os.path.isfile(src):
        raise ApiError("Die hochgeladene Datei wurde nicht gefunden.")
    pw, _ = gm_user_info()
    d = os.path.join(rec["dir"], folder)
    os.makedirs(d, exist_ok=True)
    dest = gm_in_dir(rec["dir"], f"{folder}/{name}")
    gm_copy_in(rec["dir"], src, dest, (pw.pw_uid, pw.pw_gid) if pw else None)
    os.remove(src)
    if pw:
        os.chown(d, pw.pw_uid, pw.pw_gid, follow_symlinks=False)
    audit(req.user, f"Spiele: {folder}/{name} zu „{rec['name']}“ hinzugefügt")
    return {"ok": True}


GM_MR = "https://api.modrinth.com/v2"
GM_UPD_CACHE = {}
GM_SRC_NAMES = {"modrinth": "Modrinth", "hangar": "Hangar", "github": "GitHub", "spiget": "SpigotMC"}
GM_DL_HOSTS = re.compile(r"^https://(cdn\.modrinth\.com|hangarcdn\.papermc\.io|github\.com|objects\.githubusercontent\.com)/")
GM_FILE_RE = r"[A-Za-z0-9_. +()\-]{1,120}\.jar"


def gm_post_json(url, body):
    import urllib.request
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"User-Agent": "ServerPanel/" + VERSION_FULL, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read(30 * 1024 * 1024).decode("utf-8", "replace"))


def gm_loaders(rec, folder):
    k = rec.get("kind")
    if k == "paper":
        return ["paper", "spigot", "bukkit"]
    if k == "purpur":
        return ["purpur", "paper", "spigot", "bukkit"]
    if k == "fabric":
        return ["fabric"]
    return None


def gm_file_hash(path, algo="sha1"):
    h_ = hashlib.new(algo)
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h_.update(chunk)
    return h_.hexdigest()


def gm_vkey(v):
    v = re.sub(r"^[vV]", "", str(v or "").strip())
    return [int(x) for x in re.findall(r"\d+", re.split(r"[-+ ]", v)[0])]


def gm_newer(latest, cur):
    """True: neuer, False: gleich oder älter, None: nicht vergleichbar."""
    a, b = gm_vkey(latest), gm_vkey(cur)
    if not a or not b:
        return None
    n = max(len(a), len(b))
    return a + [0] * (n - len(a)) > b + [0] * (n - len(b))


def gm_plugin_info(path):
    """Name, Version und Internetseite aus der Plugin-Beschreibung in der Jar-Datei."""
    n, v = gm_plugin_meta(path)
    site = ""
    txt = gm_zip_peek(path, "plugin.yml", 200_000) or gm_zip_peek(path, "paper-plugin.yml", 200_000)
    if txt:
        m = re.search(r"^website:\s*['\"]?([^'\"\r\n]+)", txt, re.M)
        site = m.group(1).strip() if m else ""
    else:
        try:
            j = json.loads(gm_zip_peek(path, "fabric.mod.json", 200_000) or "{}")
            c = j.get("contact") or {}
            site = str(c.get("sources") or c.get("homepage") or "")
        except ValueError:
            pass
    return n, v, site[:200]


def gm_mr_latest(rec, folder, hashes):
    """Fragt Modrinth nach der neuesten passenden Version zu jeder Datei (Hash -> Version)."""
    ld = gm_loaders(rec, folder)
    if not ld:
        raise ApiError("Bei diesem Servertyp kann das ServerPanel keine Updates suchen. Tausche die Datei von Hand aus.")
    body = {"hashes": hashes, "algorithm": "sha1", "loaders": ld}
    if rec.get("version"):
        body["game_versions"] = [rec["version"]]
    try:
        r = gm_post_json(GM_MR + "/version_files/update", body)
    except (OSError, ValueError) as e:
        raise ApiError("Modrinth ist nicht erreichbar. Ist das Internet da? " + str(e)[:80])
    return r if isinstance(r, dict) else {}


def gm_mr_file(ver):
    fl = [f for f in (ver.get("files") or []) if isinstance(f, dict)]
    prim = [f for f in fl if f.get("primary")] or fl
    return prim[0] if prim else None


def gm_norm(x):
    return re.sub(r"[^a-z0-9]", "", str(x).lower())


def gm_src_hangar(rec, name, cur):
    if rec.get("kind") not in ("paper", "purpur") or not name:
        return None
    q = quote(name)
    hits = (gm_json(f"https://hangar.papermc.io/api/v1/projects?q={q}&limit=8") or {}).get("result") or []
    hit = next((x for x in hits if gm_norm(x.get("name")) == gm_norm(name)), None)
    if not hit:
        return None
    slug = (hit.get("namespace") or {}).get("slug") or hit.get("name")
    pv = f"&platformVersion={quote(rec['version'])}" if rec.get("version") else ""
    vs = (gm_json(f"https://hangar.papermc.io/api/v1/projects/{quote(str(slug))}/versions?limit=5&platform=PAPER{pv}") or {}).get("result") or []
    for v in vs:
        d = ((v.get("downloads") or {}).get("PAPER") or {})
        url = d.get("downloadUrl")
        fi = d.get("fileInfo") or {}
        if url and fi.get("name"):
            page = f"https://hangar.papermc.io/{(hit.get('namespace') or {}).get('owner', '')}/{slug}"
            return {"source": "hangar", "version": str(v.get("name") or ""), "url": url, "filename": fi["name"], "hashes": {"sha256": fi.get("sha256Hash")} if fi.get("sha256Hash") else {}, "page": page, "compat": "yes" if pv else "unknown"}
    return None


def gm_src_github(rec, site, cur):
    m = re.match(r"^https?://(?:www\.)?github\.com/([\w.\-]+)/([\w.\-]+?)(?:\.git)?(?:/.*)?$", site or "")
    if not m:
        return None
    rel = gm_json(f"https://api.github.com/repos/{m.group(1)}/{m.group(2)}/releases/latest")
    assets = [a for a in (rel.get("assets") or []) if str(a.get("name", "")).endswith(".jar") and not re.search(r"sources|javadoc|api\.jar", str(a.get("name", "")), re.I)]
    if not assets:
        return None
    a = assets[0]
    return {"source": "github", "version": str(rel.get("tag_name") or ""), "url": a.get("browser_download_url") or "", "filename": a["name"], "hashes": {}, "page": f"https://github.com/{m.group(1)}/{m.group(2)}/releases", "gh": f"{m.group(1)}/{m.group(2)}"}


def gm_src_spiget(rec, name, cur):
    """SpigotMC: Neue Version erkennen. Das Herunterladen geht dort oft nicht automatisch, darum nur ein Hinweis mit Link."""
    if not name:
        return None
    res = gm_json(f"https://api.spiget.org/v2/search/resources/{quote(name)}?field=name&size=8&sort=-downloads") or []
    n_ = gm_norm(name)
    hit = next((x for x in res if isinstance(x, dict) and len(n_) >= 4 and n_ in gm_norm(x.get("name"))), None)
    if not hit or not hit.get("id"):
        return None
    v = gm_json(f"https://api.spiget.org/v2/resources/{int(hit['id'])}/versions/latest") or {}
    if not v.get("name"):
        return None
    det = gm_json(f"https://api.spiget.org/v2/resources/{int(hit['id'])}") or {}
    tested = [str(x) for x in (det.get("testedVersions") or []) if re.fullmatch(r"[\w.\-]{1,20}", str(x))][:40]
    mg = re.match(r"^https://github\.com/([\w.\-]+/[\w.\-]+?)(?:\.git)?(?:/.*)?$", str(det.get("sourceCodeLink") or ""))
    return {"source": "spiget", "version": str(v["name"]), "url": "", "filename": "", "hashes": {}, "page": f"https://www.spigotmc.org/resources/{int(hit['id'])}/", "auto": False,
            "tested": tested, "gh": mg.group(1) if mg else ""}


def gm_resolve_plugin(rec, folder, fn, mr):
    """Ergebnis für ein Plugin: Quelle, neueste Version, ob ein Update da ist."""
    p = os.path.join(rec["dir"], folder, fn)
    h1 = gm_file_hash(p)
    name, cur, site = gm_plugin_info(p)
    v = mr.get(h1)
    f = gm_mr_file(v) if isinstance(v, dict) else None
    if f:
        hs = f.get("hashes") or {}
        res = {"source": "modrinth", "version": str(v.get("version_number") or ""), "url": f.get("url") or "", "filename": f.get("filename") or "", "hashes": hs, "page": ""}
        res["status"] = "ok" if hs.get("sha1") == h1 else "update"
        res["compat"] = "yes"
        return res
    for fnc, arg in ((gm_src_hangar, name), (gm_src_github, site), (gm_src_spiget, name)):
        ck = (fnc.__name__, rec.get("kind"), rec.get("version"), arg)
        c = GM_UPD_CACHE.get(ck)
        if c and time.time() - c[0] < 600:
            res = c[1]
        else:
            try:
                res = fnc(rec, arg, cur)
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                res = None
            GM_UPD_CACHE[ck] = (time.time(), res)
        if res:
            res = dict(res)
            nw = gm_newer(res["version"], cur)
            res["status"] = "update" if nw else ("ok" if nw is False else "unknown")
            if "compat" not in res:                                   # was die Quelle über die Minecraft-Version sagt
                tl, ver = res.get("tested"), str(rec.get("version") or "")
                res["compat"] = "unknown" if not tl or not ver else ("tested" if any(ver == t or ver.startswith(t + ".") or t.startswith(ver) for t in tl) else "untested")
            if not res.get("gh"):
                mg = re.match(r"^https?://(?:www\.)?github\.com/([\w.\-]+/[\w.\-]+?)(?:\.git)?(?:/.*)?$", site or "")
                res["gh"] = mg.group(1) if mg else ""
            if res["status"] == "update" and res.get("auto") is not False:
                res["auto"] = bool(res.get("url"))
            return res
    return {"status": "unknown", "source": "", "version": "", "url": "", "filename": "", "hashes": {}, "page": ""}


GM_DEV_CACHE = {}


def gm_dev_build(repo):
    """Neuester Entwickler-Build (Vorabversion mit .jar) auf GitHub, wenn er neuer ist als die letzte normale Version. Nur zum einzelnen Holen, nie automatisch."""
    if not re.fullmatch(r"[\w.\-]+/[\w.\-]+", repo or ""):
        return None
    c = GM_DEV_CACHE.get(repo)
    if c and time.time() - c[0] < 600:
        return c[1]
    res = None
    try:
        rels = gm_json(f"https://api.github.com/repos/{repo}/releases?per_page=15")
        rels = [r for r in rels if isinstance(r, dict) and not r.get("draft")] if isinstance(rels, list) else []
        stable = max([str(r.get("published_at") or "") for r in rels if not r.get("prerelease")] or [""])
        for r in sorted((r for r in rels if r.get("prerelease")), key=lambda r: str(r.get("published_at") or ""), reverse=True):
            assets = [a for a in (r.get("assets") or []) if isinstance(a, dict) and str(a.get("name", "")).endswith(".jar") and not re.search(r"sources|javadoc|api\.jar", str(a.get("name", "")), re.I)]
            if assets and str(r.get("published_at") or "") > stable:
                a = assets[0]
                dg = str(a.get("digest") or "")
                res = {"version": str(r.get("tag_name") or r.get("name") or "")[:60], "date": str(r.get("published_at") or "")[:10], "url": a.get("browser_download_url") or "", "filename": a["name"],
                       "hashes": {"sha256": dg[7:]} if re.fullmatch(r"sha256:[0-9a-f]{64}", dg) else {}, "page": f"https://github.com/{repo}/releases/tag/{quote(str(r.get('tag_name') or ''))}"}
                break
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        res = None
    GM_DEV_CACHE[repo] = (time.time(), res)
    return res


def api_games_plugin_check(req):
    gm_need_enabled()
    rec = gm_rec(str(req.body.get("id") or ""))
    files = [(folder, fn) for folder in gm_plugin_dirs(rec) for fn in sorted(os.listdir(os.path.join(rec["dir"], folder))) if re.fullmatch(r".+\.jar(\.disabled)?", fn)]
    if not files:
        return {"items": []}
    mr = gm_mr_latest(rec, "", [gm_file_hash(os.path.join(rec["dir"], a, b)) for a, b in files])
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(lambda t: gm_resolve_plugin(rec, t[0], t[1], mr), files))
    items = []
    for (folder, fn), r in zip(files, res):
        dv = gm_dev_build(r.get("gh")) if r.get("gh") else None
        items.append({"folder": folder, "file": fn, "compat": r.get("compat", "unknown"), "tested": (r.get("tested") or [])[-4:],
                      "dev": {"version": dv["version"], "date": dv["date"], "page": dv["page"] if dv["page"].startswith("https://") else "", "auto": bool(dv["url"])} if dv else None, "status": r["status"], "version": r["version"] if r["status"] == "update" else "", "source": r["source"], "source_name": GM_SRC_NAMES.get(r["source"], ""),
                      "auto": bool(r.get("auto", True)) and bool(r.get("url")), "page": r.get("page") if str(r.get("page", "")).startswith("https://") else ""})
    return {"items": items}


def api_games_plugin_update(req):
    gm_need_enabled()
    b = req.body
    rec = gm_rec(str(b.get("id") or ""))
    folder, name = str(b.get("folder") or ""), str(b.get("file") or "")
    if folder not in ("plugins", "mods") or not re.fullmatch(GM_FILE_RE + r"(\.disabled)?", name):
        raise ApiError("Ungültige Datei.")
    if gm_running(rec):
        raise ApiError("Stoppe den Server, bevor du Plugins oder Mods aktualisierst.")
    if rec["id"] in GM_JOBS:
        raise ApiError("Es läuft gerade schon etwas bei diesem Server.")
    full = gm_in_dir(rec["dir"], f"{folder}/{name}")
    if not os.path.isfile(full):
        raise ApiError("Diese Datei gibt es nicht.")
    cur = gm_file_hash(full)
    r = gm_resolve_plugin(rec, folder, name, gm_mr_latest(rec, folder, [cur]))
    if b.get("dev") is True:                                          # Entwickler-Build: nur einzeln und nur auf ausdrücklichen Wunsch
        dv = gm_dev_build(r.get("gh")) if r.get("gh") else None
        if not dv:
            raise ApiError("Für dieses Plugin wurde kein Entwickler-Build gefunden.")
        r = dict(dv, status="update", source="github")
    elif r["status"] == "ok":
        raise ApiError("Das ist schon die neueste Version.")
    if r["status"] != "update":
        raise ApiError("Dafür wurde keine passende neuere Version gefunden.")
    url, fname = str(r.get("url") or ""), str(r.get("filename") or "")
    if not url:
        raise ApiError("Diese Quelle erlaubt kein automatisches Laden. Öffne die Seite und lade die Datei von Hand.")
    if not GM_DL_HOSTS.match(url) or not re.fullmatch(GM_FILE_RE, fname):
        raise ApiError("Die Quelle hat eine unerwartete Antwort geschickt. Es wurde nichts geändert.")
    try:
        data = gm_http(url, GM_MAX_JAR)
    except OSError as e:
        raise ApiError("Der Download hat nicht geklappt: " + str(e)[:100])
    hs = r.get("hashes") or {}
    if hs.get("sha512"):
        okh = hashlib.sha512(data).hexdigest() == hs["sha512"]
    elif hs.get("sha256"):
        okh = hashlib.sha256(data).hexdigest() == hs["sha256"]
    elif hs.get("sha1"):
        okh = hashlib.sha1(data).hexdigest() == hs["sha1"]
    else:
        okh = None                                                     # keine Prüfsumme der Quelle: Es zählt die Prüfung unten (gleicher Plugin-Name)
    if okh is False or data[:2] != b"PK":
        raise ApiError("Die geladene Datei ist nicht echt (Prüfsumme stimmt nicht). Es wurde nichts geändert.")
    tmp = full + ".sp-check"
    with gm_open_new(rec["dir"], tmp, "wb") as f_:
        f_.write(data)
    try:
        old_n = gm_plugin_info(full)[0]
        new_n = gm_plugin_info(tmp)[0]
    finally:
        os.remove(tmp)
    if old_n and new_n and gm_norm(old_n) != gm_norm(new_n):
        raise ApiError(f"Die geladene Datei ist ein anderes Plugin („{new_n}“ statt „{old_n}“). Es wurde nichts geändert.")
    if okh is None and not new_n:
        raise ApiError("Die geladene Datei sieht nicht wie ein Plugin aus. Es wurde nichts geändert.")
    pw, _ = gm_user_info()
    who = (pw.pw_uid, pw.pw_gid) if pw else None
    old = gm_subdir(rec["dir"], ".sp-old", who)
    gm_copy_in(rec["dir"], full, os.path.join(old, name), who)
    dest_name = fname + (".disabled" if name.endswith(".disabled") else "")
    dest = gm_in_dir(rec["dir"], f"{folder}/{dest_name}")
    with gm_open_new(rec["dir"], dest + ".sp-tmp", "wb", who) as out_:
        out_.write(data)
    os.replace(dest + ".sp-tmp", dest)
    if dest != full:
        os.remove(full)
    audit(req.user, f"Spiele: {folder}/{name} von „{rec['name']}“ auf {str(r.get('version') or '')[:30]} aktualisiert ({GM_SRC_NAMES.get(r['source'], '')}{', Entwickler-Build' if b.get('dev') is True else ''})")
    return {"ok": True, "file": dest_name}


def api_games_plugin_replace(req):
    """Ein Plugin oder einen Mod durch eine selbst hochgeladene Version ersetzen (für Plugins ohne automatisches Update)."""
    gm_need_enabled()
    b = req.body
    rec = gm_rec(str(b.get("id") or ""))
    folder, name, new_name, uid_ = str(b.get("folder") or ""), str(b.get("file") or ""), str(b.get("name") or ""), str(b.get("upload") or "")
    if folder not in ("plugins", "mods") or not re.fullmatch(GM_FILE_RE + r"(\.disabled)?", name) or not re.fullmatch(GM_FILE_RE, new_name):
        raise ApiError("Ungültiger Dateiname (er muss auf .jar enden).")
    if gm_running(rec):
        raise ApiError("Stoppe den Server, bevor du Plugins oder Mods ersetzt.")
    if rec["id"] in GM_JOBS:
        raise ApiError("Es läuft gerade schon etwas bei diesem Server.")
    full = gm_in_dir(rec["dir"], f"{folder}/{name}")
    src = os.path.join(GM_UPLOADS, uid_ + ".zip") if re.fullmatch(r"[a-f0-9]{16}", uid_) else ""
    if not os.path.isfile(full):
        raise ApiError("Diese Datei gibt es nicht.")
    if not src or not os.path.isfile(src):
        raise ApiError("Die hochgeladene Datei wurde nicht gefunden.")
    try:
        zipfile.ZipFile(src).close()
    except (zipfile.BadZipFile, OSError):
        raise ApiError("Das ist keine gültige .jar-Datei.")
    old_n, old_v, _ = gm_plugin_info(full)
    new_n, new_v, _ = gm_plugin_info(src)
    if old_n and new_n and gm_norm(old_n) != gm_norm(new_n) and b.get("force") is not True:
        raise ApiError(f"Die Datei ist ein anderes Plugin („{new_n}“ statt „{old_n}“). Bestätige das ausdrücklich, wenn es richtig ist.")
    pw, _ = gm_user_info()
    who = (pw.pw_uid, pw.pw_gid) if pw else None
    old = gm_subdir(rec["dir"], ".sp-old", who)
    gm_copy_in(rec["dir"], full, os.path.join(old, name), who)
    dest_name = new_name + (".disabled" if name.endswith(".disabled") else "")
    dest = gm_in_dir(rec["dir"], f"{folder}/{dest_name}")
    gm_copy_in(rec["dir"], src, dest + ".sp-tmp", who)
    os.replace(dest + ".sp-tmp", dest)
    if dest != full:
        os.remove(full)
    try:
        os.remove(src)
    except OSError:
        pass
    audit(req.user, f"Spiele: {folder}/{name} von „{rec['name']}“ von Hand ersetzt ({old_v or '?'} → {new_v or '?'})")
    return {"ok": True, "file": dest_name}


GM_FS_TEXT_MAX = 2_000_000


def gm_fs_path(rec, rel, root_ok=True):
    rel = str(rel or "").strip("/")
    if rel in ("", "."):
        if not root_ok:
            raise ApiError("Das geht mit dem Server-Ordner selbst nicht.")
        return rec["dir"]
    if rel.split("/")[0] == ".screen":
        raise ApiError("Dieser Ordner gehört dem ServerPanel.")
    return gm_in_dir(rec["dir"], rel)


def gm_fs_name(n):
    n = str(n or "").strip()
    if not n or len(n) > 120 or any(c in n for c in "/\\\0") or n in (".", "..") or n == ".screen" or any(ord(c) < 32 for c in n):
        raise ApiError("Ungültiger Name (keine Schrägstriche, höchstens 120 Zeichen).")
    return n


def api_games_fs(req):
    """Datei-Verwaltung im Ordner eines Servers: ansehen, bearbeiten, hochladen, herunterladen, umbenennen, entpacken, löschen."""
    gm_need_enabled()
    b = req.body
    rec = gm_rec(str(b.get("id") or ""))
    op = b.get("op")
    pw, _ = gm_user_info()
    own = lambda p: os.chown(p, pw.pw_uid, pw.pw_gid, follow_symlinks=False) if pw else None
    base = os.path.realpath(rec["dir"])
    if op == "list":
        p = gm_fs_path(rec, b.get("path"))
        if not os.path.isdir(p):
            raise ApiError("Diesen Ordner gibt es nicht.")
        rel = os.path.relpath(os.path.realpath(p), base)
        out, trunc = [], False
        with os.scandir(p) as it:
            for e in it:
                if rel == "." and e.name == ".screen":
                    continue
                try:
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                out.append({"name": e.name, "dir": stat.S_ISDIR(st.st_mode), "link": stat.S_ISLNK(st.st_mode), "size": 0 if stat.S_ISDIR(st.st_mode) else st.st_size, "mtime": int(st.st_mtime)})
                if len(out) >= 3000:
                    trunc = True
                    break
        return {"path": "" if rel == "." else rel, "entries": out, "truncated": trunc, "running": gm_running(rec), "free_gb": round(shutil.disk_usage(p).free / 1024 ** 3, 1)}
    if op == "read":
        p = gm_fs_path(rec, b.get("path"), False)
        if not os.path.isfile(p):
            raise ApiError("Diese Datei gibt es nicht.")
        if os.path.getsize(p) > GM_FS_TEXT_MAX:
            raise ApiError("Die Datei ist größer als 2 MB. Lade sie herunter, um sie zu bearbeiten.")
        with open(p, "rb") as f:
            data = f.read()
        try:
            if b"\0" in data[:8000]:
                raise UnicodeDecodeError("utf-8", b"", 0, 1, "binär")
            txt = data.decode("utf-8")
        except UnicodeDecodeError:
            raise ApiError("Das ist keine Textdatei (oder nicht in UTF-8). Sie lässt sich hier nicht bearbeiten.")
        return {"text": txt, "size": len(data), "running": gm_running(rec)}
    if op == "write":
        p = gm_fs_path(rec, b.get("path"), False)
        text = b.get("text")
        if not isinstance(text, str) or len(text.encode("utf-8")) > GM_FS_TEXT_MAX or "\0" in text:
            raise ApiError("Der Text ist ungültig oder größer als 2 MB.")
        if os.path.isdir(p):
            raise ApiError("Das ist ein Ordner.")
        if not os.path.isdir(os.path.dirname(p)):
            raise ApiError("Der Ordner dafür gibt es nicht.")
        mode, st = 0o644, None
        if os.path.exists(p):
            st = os.stat(p)
            mode = st.st_mode & 0o777
        tmp = p + ".sp-tmp"
        who = (st.st_uid, st.st_gid) if st else ((pw.pw_uid, pw.pw_gid) if pw else None)
        with gm_open_new(rec["dir"], tmp, "w", who, mode, encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(tmp, p)
        audit(req.user, f"Spiele: Datei {str(b.get('path'))[:80]} von „{rec['name']}“ gespeichert")
        return {"ok": True, "running": gm_running(rec)}
    if op == "mkdir":
        parent = gm_fs_path(rec, b.get("path"))
        d = os.path.join(parent, gm_fs_name(b.get("name")))
        if os.path.exists(d):
            raise ApiError("Das gibt es hier schon.")
        os.mkdir(d, 0o755)
        own(d)
        return {"ok": True}
    if op == "rename":
        p = gm_fs_path(rec, b.get("path"), False)
        if not os.path.lexists(p):
            raise ApiError("Das gibt es nicht.")
        dst = os.path.join(os.path.dirname(p), gm_fs_name(b.get("name")))
        if os.path.lexists(dst):
            raise ApiError("Dieser Name ist schon vergeben.")
        os.rename(p, dst)
        audit(req.user, f"Spiele: „{rec['name']}“: {str(b.get('path'))[:60]} umbenannt in {os.path.basename(dst)[:60]}")
        return {"ok": True}
    if op == "delete":
        paths = b.get("paths")
        if not isinstance(paths, list) or not paths or len(paths) > 200:
            raise ApiError("Nichts ausgewählt.")
        n = 0
        for rel in paths:
            p = gm_fs_path(rec, rel, False)
            if os.path.isdir(p) and not os.path.islink(p):
                shutil.rmtree(p)
            elif os.path.lexists(p):
                os.remove(p)
            else:
                continue
            n += 1
        audit(req.user, f"Spiele: „{rec['name']}“: {n} Datei(en)/Ordner gelöscht (z. B. {str(paths[0])[:60]})")
        return {"ok": True, "deleted": n}
    if op == "read_chunk":
        p = gm_fs_path(rec, b.get("path"), False)
        if not os.path.isfile(p):
            raise ApiError("Diese Datei gibt es nicht.")
        try:
            off = max(0, int(b.get("offset") or 0))
        except (TypeError, ValueError):
            raise ApiError("Ungültige Stelle.")
        size = os.path.getsize(p)
        with open(p, "rb") as f:
            f.seek(off)
            data = f.read(600_000)
        return {"data": base64.b64encode(data).decode(), "size": size, "done": off + len(data) >= size}
    if op == "import_upload":
        dirp = gm_fs_path(rec, b.get("path"))
        name = gm_fs_name(b.get("name"))
        uid_ = str(b.get("upload") or "")
        src = os.path.join(GM_UPLOADS, uid_ + ".zip") if re.fullmatch(r"[a-f0-9]{16}", uid_) else ""
        if not src or not os.path.isfile(src):
            raise ApiError("Die hochgeladene Datei wurde nicht gefunden.")
        if not os.path.isdir(dirp):
            raise ApiError("Diesen Ordner gibt es nicht.")
        dest = os.path.join(dirp, name)
        if os.path.lexists(dest) and (b.get("overwrite") is not True or os.path.isdir(dest) or os.path.islink(dest)):
            raise ApiError(f"„{name}“ gibt es hier schon.")
        gm_copy_in(rec["dir"], src, dest, (pw.pw_uid, pw.pw_gid) if pw else None)
        os.remove(src)
        audit(req.user, f"Spiele: „{rec['name']}“: Datei {name[:60]} hochgeladen")
        return {"ok": True, "running": gm_running(rec)}
    if op == "unzip":
        p = gm_fs_path(rec, b.get("path"), False)
        if not os.path.isfile(p) or not p.lower().endswith(".zip"):
            raise ApiError("Das ist keine ZIP-Datei.")
        stem = os.path.basename(p)[:-4] or "entpackt"
        dest, i = os.path.join(os.path.dirname(p), stem), 2
        while os.path.exists(dest):
            dest = os.path.join(os.path.dirname(p), f"{stem}-{i}")
            i += 1
        try:
            gm_unzip(p, dest)
        except (ApiError, OSError):
            shutil.rmtree(dest, ignore_errors=True)
            raise
        if pw:
            gm_chown_tree(dest, pw.pw_uid, pw.pw_gid)
        audit(req.user, f"Spiele: „{rec['name']}“: {os.path.basename(p)[:60]} entpackt")
        return {"ok": True, "folder": os.path.basename(dest)}
    raise ApiError("Ungültige Aktion.")


def gm_json_names(d, fn):
    try:
        j = json.loads(_read(os.path.join(d, fn)) or "[]")
        return [{"name": x.get("name", ""), "level": x.get("level"), "reason": x.get("reason", "")} for x in j if isinstance(x, dict)]
    except ValueError:
        return []


def api_games_players(req):
    gm_need_enabled()
    b = req.body
    rec = gm_rec(str(b.get("id") or ""))
    op, name = b.get("op") or "list", str(b.get("name") or "").strip()
    cmds = {"op": "op {}", "deop": "deop {}", "wl_add": "whitelist add {}", "wl_remove": "whitelist remove {}", "ban": "ban {}", "pardon": "pardon {}", "kick": "kick {}"}
    if op in cmds:
        if not GM_NAME_RE.match(name):
            raise ApiError("Der Spielername darf nur Buchstaben, Ziffern, _ und . enthalten (3 bis 20 Zeichen).")
        if not gm_running(rec):
            raise ApiError("Der Server läuft nicht. Diese Befehle gehen nur, solange er läuft.")
        gm_send(rec, cmds[op].format(name))
        audit(req.user, f"Spiele: „{rec['name']}“: {cmds[op].format(name)}")
        time.sleep(0.6)
    d = rec["dir"]
    return {"online": sorted(gm_track(rec)["players"]) if gm_running(rec) else [], "ops": gm_json_names(d, "ops.json"), "whitelist": gm_json_names(d, "whitelist.json"),
            "banned": gm_json_names(d, "banned-players.json"), "running": gm_running(rec), "whitelist_on": gm_props_read(d).get("white-list") == "true"}


