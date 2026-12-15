# Datei: py/spiele/dateien.py
# Spiele-Server: sichere Dateizugriffe im Serverordner (keine Pfade nach außen, keine Verknüpfungen),
# Rechte und Besitzer.

# ---------------------------------------------------------------- Dateien, Rechte, Pfade
# Wichtig: In den Server-Ordnern darf das Spiel-Programm (samt Plugins) selbst Dateien und Verknüpfungen anlegen. Das ServerPanel schreibt dort als root.
# Deshalb nie in eine vorhandene Datei hineinschreiben und nie einer Verknüpfung folgen, sonst ließe sich root auf beliebige Systemdateien lenken.
def gm_inside(base, path):
    real, rbase = os.path.realpath(path), os.path.realpath(base)
    return real == rbase or real.startswith(rbase.rstrip("/") + "/")


def gm_dirfd(base, path):
    """Öffnet den Ordner `path` unterhalb von `base` Stück für Stück. Wird unterwegs etwas gegen eine Verknüpfung getauscht, bricht es ab."""
    if not gm_inside(base, path):
        raise ApiError("Dieser Ordner führt aus dem Server-Ordner heraus.")
    rel = os.path.relpath(os.path.realpath(path), os.path.realpath(base))
    fd = os.open(os.path.realpath(base), os.O_RDONLY | os.O_DIRECTORY)
    for part in ([] if rel == "." else rel.split("/")):
        try:
            nxt = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
        finally:
            os.close(fd)
        fd = nxt
    return fd


def gm_open_new(base, path, mode="w", owner=None, perm=0o644, **kw):
    """Legt die Datei neu an (was vorher so hieß, auch eine Verknüpfung, wird entfernt) und setzt Besitzer und Rechte an der offenen Datei. owner: (uid, gid)"""
    d = gm_dirfd(base, os.path.dirname(path))
    try:
        name = os.path.basename(path)
        try:
            os.unlink(name, dir_fd=d)
        except FileNotFoundError:
            pass
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=d)
    finally:
        os.close(d)
    try:
        if owner:
            os.fchown(fd, *owner)
        os.fchmod(fd, perm)
        return os.fdopen(fd, mode, **kw)
    except BaseException:
        os.close(fd)
        raise


def gm_copy_in(base, src, dst, owner=None, perm=0o644):
    with open(src, "rb") as fi, gm_open_new(base, dst, "wb", owner, perm) as fo:
        shutil.copyfileobj(fi, fo, 1024 * 1024)


def gm_subdir(base, name, owner=None, perm=None):
    """Ein Ordner des ServerPanels im Server-Ordner (.screen, .sp-old). Liegt dort eine Verknüpfung oder Datei, wird sie entfernt."""
    p = os.path.join(base, name)
    if os.path.islink(p) or (os.path.lexists(p) and not os.path.isdir(p)):
        os.remove(p)
    os.makedirs(p, exist_ok=True)
    fd = os.open(p, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        if owner:
            os.fchown(fd, *owner)
        if perm is not None:
            os.fchmod(fd, perm)
    finally:
        os.close(fd)
    return p


def gm_chown_tree(path, uid, gid):
    try:
        os.lchown(path, uid, gid)
    except OSError:
        pass
    for dp, dns, fns in os.walk(path):
        for n in dns + fns:
            try:
                os.lchown(os.path.join(dp, n), uid, gid)
            except OSError:
                pass


def gm_safe_dir(path, allow_root_sub=True):
    """Ein Ordner, den man importieren darf: kein Systemordner, nichts vom ServerPanel selbst."""
    if not isinstance(path, str) or not path.startswith("/") or "\0" in path:
        raise ApiError("Bitte einen Ordner mit vollständigem Pfad angeben (er beginnt mit /).")
    real = os.path.realpath(path)
    if real in GM_FORBIDDEN_DIRS or any(real == f or real.startswith(f.rstrip("/") + "/") for f in ("/etc", "/boot", "/bin", "/sbin", "/lib", "/lib32", "/lib64", "/usr", "/proc", "/sys", "/dev", "/run", "/root")):
        raise ApiError("Dieser Ordner gehört zum System und kann kein Spielserver sein.")
    for guard in (DATA, SERVICE_DIR):
        if real == os.path.realpath(guard) or real.startswith(os.path.realpath(guard) + "/"):
            raise ApiError("Dieser Ordner gehört dem ServerPanel selbst.")
    if not os.path.isdir(real):
        raise ApiError("Diesen Ordner gibt es nicht.")
    return real


def gm_in_dir(base, rel):
    """Löst eine relative Datei im Server-Ordner auf und prüft, dass sie wirklich dort liegt (keine .., keine Verknüpfungen nach draußen)."""
    if not isinstance(rel, str) or not rel or len(rel) > 200 or "\0" in rel or rel.startswith("/") or any(p in ("..", "") for p in rel.split("/")):
        raise ApiError("Ungültiger Dateiname.")
    full = os.path.join(base, rel)
    real, rbase = os.path.realpath(full), os.path.realpath(base)
    if not (real == rbase or real.startswith(rbase + "/")) or os.path.islink(full):
        raise ApiError("Diese Datei liegt nicht im Server-Ordner.")
    return full


def gm_slug(name):
    s_ = re.sub(r"[^a-z0-9]+", "-", name.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")).strip("-")[:20] or "server"
    return s_ if len(s_) >= 2 else s_ + "-1"


def gm_new_id(name):
    base, sv = "mc-" + gm_slug(name), gm_cfg()["servers"]
    sid, n = base, 2
    while sid in sv:
        sid, n = f"{base}-{n}", n + 1
    return sid[:24].rstrip("-")


def gm_port_free(port):
    """Hört gerade niemand auf diesem Port?"""
    for fam, addr in ((socket.AF_INET, "0.0.0.0"),):
        s_ = socket.socket(fam, socket.SOCK_STREAM)
        s_.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s_.bind((addr, port))
        except OSError:
            return False
        finally:
            s_.close()
    return True


def gm_port_check(port, ignore=None):
    try:
        port = int(port)
    except (TypeError, ValueError):
        raise ApiError("Der Port muss eine Zahl sein.")
    if not 1024 <= port <= 65535:
        raise ApiError("Der Port muss zwischen 1024 und 65535 liegen (Minecraft nutzt meist 25565).")
    for sid, r_ in gm_cfg()["servers"].items():
        if sid != ignore and int(r_.get("port") or 0) == port:
            raise ApiError(f"Der Port {port} ist schon für „{r_.get('name', sid)}“ eingetragen.")
    return port


def gm_props_read(d):
    out = {}
    if not gm_inside(d, os.path.join(d, "server.properties")):
        return out
    try:
        with open(os.path.join(d, "server.properties"), encoding="utf-8", errors="replace") as f:
            for ln in f:
                if ln.strip() and not ln.lstrip().startswith("#") and "=" in ln:
                    k, _, v = ln.rstrip("\n").partition("=")
                    out[k.strip()] = v
    except OSError:
        pass
    return out


def gm_props_write(d, changes, uid=None, gid=None):
    """Ändert Werte in server.properties und lässt alles andere (Reihenfolge, Kommentare) unverändert."""
    p = os.path.join(d, "server.properties")
    if not gm_inside(d, p):
        raise ApiError("„server.properties“ ist eine Verknüpfung nach außerhalb des Server-Ordners. Aus Sicherheitsgründen wird sie nicht angefasst.")
    try:
        lines = open(p, encoding="utf-8", errors="replace").read().splitlines()
    except OSError:
        lines = []
    done = set()
    for i, ln in enumerate(lines):
        if ln.strip() and not ln.lstrip().startswith("#") and "=" in ln:
            k = ln.split("=", 1)[0].strip()
            if k in changes:
                lines[i] = f"{k}={changes[k]}"
                done.add(k)
    for k, v in changes.items():
        if k not in done:
            lines.append(f"{k}={v}")
    tmp = p + ".tmp"
    with gm_open_new(d, tmp, "w", None if uid is None else (uid, gid), encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(tmp, p)


