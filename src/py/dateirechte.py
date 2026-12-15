# Datei: py/dateirechte.py
# Dateien und Rechte: Ordner durchsehen, Besitzer, Gruppe und Zugriffsrechte ändern.

# ---------------------------------------------------------------- Dateien & Rechte
NO_RECURSIVE = {"/", "/bin", "/boot", "/dev", "/etc", "/home", "/lib", "/lib32", "/lib64", "/proc", "/root", "/run",
                "/sbin", "/srv", "/sys", "/usr", "/var", "/mnt", "/media", "/opt"}
NO_TOUCH = ("/proc", "/sys", "/dev")


def _norm_abs(p):
    if not isinstance(p, str) or not p.startswith("/") or "\0" in p:
        raise ApiError("Der Pfad muss mit / beginnen.")
    return os.path.normpath(p) if p != "/" else "/"


def api_fs_list(req):
    p = _norm_abs(req.q1("path") or "/")
    dirs_only = req.q1("dirs") == "1"
    out = {"path": p, "entries": [], "parent": os.path.dirname(p) if p != "/" else None}
    try:
        with os.scandir(p) as it:
            for e in it:
                try:
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                is_link = stat.S_ISLNK(st.st_mode)
                is_dir = e.is_dir(follow_symlinks=True) if is_link else stat.S_ISDIR(st.st_mode)
                if dirs_only and not is_dir:
                    continue
                if dirs_only and is_link:
                    continue
                out["entries"].append({
                    "name": e.name, "dir": is_dir, "link": is_link, "size": 0 if is_dir else st.st_size,
                    "mode": stat.S_IMODE(st.st_mode), "owner": _uname(st.st_uid), "uid": st.st_uid,
                    "group": _gname(st.st_gid), "mtime": int(st.st_mtime)})
                if len(out["entries"]) >= 3000:
                    out["truncated"] = True
                    break
    except NotADirectoryError:
        raise ApiError("Das ist kein Ordner.")
    except OSError as e:
        raise ApiError(f"Kann Ordner nicht lesen: {e.strerror}")
    out["entries"].sort(key=lambda x: (not x["dir"], x["name"].lower()))
    try:
        st = os.stat(p)
        out["self"] = {"mode": stat.S_IMODE(st.st_mode), "owner": _uname(st.st_uid), "group": _gname(st.st_gid)}
    except OSError:
        pass
    return out


_gcache = {}


def _gname(gid):
    if gid not in _gcache:
        try:
            _gcache[gid] = grp.getgrgid(gid).gr_name
        except KeyError:
            _gcache[gid] = str(gid)
    return _gcache[gid]


def api_fs_set(req):
    b = req.body
    p = _norm_abs(b.get("path", ""))
    if p == "/" and b.get("recursive"):
        raise ApiError("Auf '/' kann man nichts rekursiv ändern.")
    if any(p == x or p.startswith(x + "/") for x in NO_TOUCH):
        raise ApiError("Hier werden keine Rechte geändert (Systemordner).")
    try:
        st = os.lstat(p)
    except OSError:
        raise ApiError("Diesen Pfad gibt es nicht.", 404)
    if stat.S_ISLNK(st.st_mode):
        raise ApiError("Das ist eine Verknüpfung (Symlink). Wähle das Ziel direkt aus.")
    recursive = bool(b.get("recursive"))
    if recursive and p in NO_RECURSIVE:
        raise ApiError(f"Für {p} ist 'Auch alle Unterordner' gesperrt, das wäre zu gefährlich. Wähle einen tieferen Ordner.")
    mode = b.get("mode")
    if mode is not None:
        if not isinstance(mode, int) or not 0 <= mode <= 0o777:
            raise ApiError("Ungültige Rechte.")
    uid = gid = -1
    if b.get("owner"):
        try:
            uid = pwd.getpwnam(b["owner"]).pw_uid
        except KeyError:
            raise ApiError(f"Benutzer {b['owner']} gibt es nicht.")
    if b.get("group"):
        try:
            gid = grp.getgrnam(b["group"]).gr_gid
        except KeyError:
            raise ApiError(f"Gruppe {b['group']} gibt es nicht.")

    count = [0, 0]

    def apply(path, isdir):
        try:
            if uid != -1 or gid != -1:
                os.chown(path, uid, gid, follow_symlinks=False)
            if mode is not None:
                m = mode
                if isdir and recursive:
                    m |= (mode & 0o444) >> 2         # Ordner brauchen x, damit man hineinschauen kann
                os.chmod(path, m)
            count[0] += 1
        except OSError:
            count[1] += 1

    apply(p, stat.S_ISDIR(st.st_mode))
    if recursive and stat.S_ISDIR(st.st_mode):
        for root, dirs, files in os.walk(p, followlinks=False):
            for n in dirs:
                fp = os.path.join(root, n)
                if not os.path.islink(fp):
                    apply(fp, True)
            for n in files:
                fp = os.path.join(root, n)
                if not os.path.islink(fp):
                    apply(fp, False)
    audit(req.user, f"Rechte geändert: {p}" + (" (rekursiv)" if recursive else "") +
          (f" Modus {mode:o}" if mode is not None else "") + (f" Besitzer {b.get('owner') or '-'}:{b.get('group') or '-'}"))
    return {"ok": True, "changed": count[0], "failed": count[1]}


