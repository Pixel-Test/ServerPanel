
# ======================= Platz-Finder: was macht die Platte voll? =======================
# Nur lesen: es wird nie etwas gelöscht, verschoben oder geändert. Nur für Verwalter.
# Die Oberfläche fragt Ordner über Nummern ab, nie über Pfade: so kommt von außen kein Pfad ins Dateisystem.

PLATZ_MIN = 1024 * 1024                  # kleinere Ordner werden nicht einzeln gemerkt (spart Speicher)
PLATZ_SHOW = 40                          # so viele Ordner bzw. Dateien je Ebene anzeigen
platz_lock = threading.Lock()
PLATZ = {"running": None, "done": {}}    # done: Einhängepunkt -> fertiger Durchlauf


def platz_volumes():
    return [d for d in disk_list() if not d["mount"].startswith("/boot")]


def _platz_clean(name):
    return name.encode("utf-8", "replace").decode()      # kaputte Zeichen in Dateinamen dürfen die Antwort nicht verhindern


def platz_skip_mounts(root):
    """Einhängepunkte unterhalb, die nicht mitgezählt werden: andere Platten und doppelt eingehängte Ordner.
    btrfs-Unterbereiche derselben Platte (z. B. /home) gehören dazu."""
    lines = [p for p in (l.split() for l in _read("/proc/mounts").splitlines()) if len(p) >= 3]
    mounts = {p[1].replace("\\040", " "): (p[0], p[2]) for p in lines}
    own = mounts.get(root, ("", ""))
    return {mp for mp, (dev, fs) in mounts.items() if mp != root and not (fs == "btrfs" and dev == own[0])}


def platz_scan(root, job):
    """Geht den Ordnerbaum ab (ohne Verknüpfungen zu folgen) und merkt sich die großen Ordner und Dateien."""
    skip, seen, nodes, big = platz_skip_mounts(root), set(), {}, []
    counter = [0]

    def open_dir(path, name):
        frame = {"name": name, "path": path, "todo": [], "size": 0, "files": [], "kids": []}
        try:
            with os.scandir(path) as it:
                for e in it:
                    try:
                        st_ = e.stat(follow_symlinks=False)
                    except OSError:
                        job["denied"] += 1
                        continue
                    if stat.S_ISDIR(st_.st_mode):
                        if e.path not in skip:
                            frame["todo"].append((e.path, e.name))
                            frame["size"] += st_.st_blocks * 512
                        continue
                    if st_.st_nlink > 1:                          # harte Verknüpfungen nur einmal zählen
                        key = (st_.st_dev, st_.st_ino)
                        if key in seen:
                            continue
                        seen.add(key)
                    size = st_.st_blocks * 512                    # wirklich belegter Platz (nicht die Länge)
                    frame["size"] += size
                    job["files"] += 1
                    job["bytes"] += size
                    if size >= PLATZ_MIN:
                        heapq.heappush(frame["files"], (size, e.name))
                        if len(frame["files"]) > PLATZ_SHOW:
                            heapq.heappop(frame["files"])
                        heapq.heappush(big, (size, e.path))
                        if len(big) > 20:
                            heapq.heappop(big)
        except OSError:
            job["denied"] += 1
        return frame

    stack = [open_dir(root, root)]
    while stack:
        if job["cancel"]:
            return None
        top = stack[-1]
        if top["todo"]:
            stack.append(open_dir(*top["todo"].pop()))
            continue
        stack.pop()
        counter[0] += 1
        nid = counter[0]
        if not stack or top["size"] >= PLATZ_MIN:
            nodes[nid] = {"name": _platz_clean(top["name"]), "path": _platz_clean(top["path"]), "size": top["size"], "kids": top["kids"],
                          "files": [(s, _platz_clean(n)) for s, n in sorted(top["files"], reverse=True)]}
            if stack:
                stack[-1]["kids"].append(nid)
        if stack:
            stack[-1]["size"] += top["size"]
    return {"root": nid, "nodes": nodes, "big": [(s, _platz_clean(p)) for s, p in sorted(big, reverse=True)], "total": nodes[nid]["size"]}


def platz_run(job):
    try:
        res = platz_scan(job["mount"], job)
        if res:
            with platz_lock:
                PLATZ["done"][job["mount"]] = dict(res, when=int(time.time()), denied=job["denied"])
    except Exception as e:                                                   # z. B. zu wenig Arbeitsspeicher
        job["error"] = f"{type(e).__name__}: {e}"
        audit("system", "Platz-Finder: " + job["error"])
    finally:
        job["running"] = False


def platz_label(path):
    """Verständliche Erklärung für bekannte Ordner, sonst ''."""
    with cfg_lock:
        tgt = CFG.get("target") or ""
    known = {"/home": "Persönliche Ordner der Benutzer", "/var": "Daten der Programme", "/usr": "Installierte Programme", "/var/log": "Protokolle",
             "/var/cache": "Zwischenspeicher", "/var/cache/apt": "Heruntergeladene Installations-Pakete", "/var/lib/docker": "Docker (Programme in Containern)",
             "/root": "Ordner des Verwalters", "/tmp": "Vorübergehende Dateien", WEB_ROOT: "Webseiten", NAS_MP: "NAS-Speicher",
             gm_cfg()["root"]: "Spiele-Server", DATA: "Daten des ServerPanel"}
    if tgt:
        known[tgt.rstrip("/")] = "Backup-Ziel"
    return known.get(path, "")


def api_space(req):
    vols = platz_volumes()
    job = PLATZ["running"]
    state = None
    if job:
        used = next((v["used"] for v in vols if v["mount"] == job["mount"]), 0)
        state = {"mount": job["mount"], "running": job["running"], "files": job["files"], "error": job["error"],
                 "pct": min(99, int(job["bytes"] * 100 / used)) if used else 0}
    with platz_lock:
        have = {m: r["when"] for m, r in PLATZ["done"].items()}
    return {"volumes": [dict(v, scanned=have.get(v["mount"])) for v in vols], "job": state, "now": int(time.time())}


def api_space_scan(req):
    if req.body.get("stop"):
        job = PLATZ["running"]
        if job:
            job["cancel"] = True
        return {"ok": True}
    mount = str(req.body.get("mount") or "")
    if mount not in [v["mount"] for v in platz_volumes()]:
        raise ApiError("Dieses Laufwerk kenne ich nicht.")
    with platz_lock:
        cur = PLATZ["running"]
        if cur and cur["running"]:
            raise ApiError("Es wird schon ein Laufwerk durchsucht. Bitte warte, bis das fertig ist.")
        job = PLATZ["running"] = {"mount": mount, "running": True, "cancel": False, "files": 0, "bytes": 0, "denied": 0, "error": ""}
    threading.Thread(target=platz_run, args=(job,), daemon=True).start()
    audit(req.user, "Platz-Finder gestartet für " + mount)
    return {"ok": True}


def api_space_tree(req):
    mount = req.q1("mount")
    with platz_lock:
        res = PLATZ["done"].get(mount)
    if not res:
        raise ApiError("Dieses Laufwerk wurde noch nicht durchsucht.")
    try:
        nid = int(req.q1("id") or res["root"])
        node = res["nodes"][nid]
    except (ValueError, KeyError):
        raise ApiError("Diesen Ordner kenne ich nicht.")
    kids = sorted(((res["nodes"][k]["size"], k) for k in node["kids"]), reverse=True)[:PLATZ_SHOW]
    dirs = [{"id": k, "name": res["nodes"][k]["name"], "size": s, "label": platz_label(res["nodes"][k]["path"])} for s, k in kids]
    files = [{"name": n, "size": s} for s, n in node["files"]]
    used = next((v["used"] for v in platz_volumes() if v["mount"] == mount), 0)
    return {"id": nid, "path": node["path"], "size": node["size"], "dirs": dirs, "files": files,
            "rest": max(0, node["size"] - sum(d["size"] for d in dirs) - sum(f["size"] for f in files)),
            "big": [{"path": p, "size": s} for s, p in res["big"]] if nid == res["root"] else [],
            "hidden": max(0, used - res["total"]) if nid == res["root"] else 0, "denied": res["denied"], "when": res["when"]}
