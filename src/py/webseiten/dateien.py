# Datei: py/webseiten/dateien.py
# Webseiten, Dateien: Dateiliste, Bearbeiten, Löschen, Hochladen (Datei, ZIP, Ordner als ZIP) und
# Einspielen, frühere Version zurückholen.

# ---- Dateien
def web_rel(rel):
    rel = str(rel or "").replace("\\", "/").strip("/")
    if not rel:
        return ""
    parts = rel.split("/")
    if len(parts) > 32 or any(not WEB_SEG_RE.match(p) for p in parts):
        raise ApiError("Dieser Pfad ist nicht erlaubt.")
    return "/".join(parts)


def web_path(s, rel):
    if s["kind"] != "static":
        raise ApiError("Diese Webseite leitet nur weiter, sie hat keine eigenen Dateien.")
    base = os.path.realpath(web_pub(s["id"]))
    os.makedirs(base, exist_ok=True)
    p = os.path.realpath(os.path.join(base, web_rel(rel)))
    if p != base and not p.startswith(base + os.sep):
        raise ApiError("Dieser Pfad ist nicht erlaubt.")
    return base, p


def web_ext_ok(name):
    low = name.lower()
    if low.endswith(WEB_BLOCK_EXT):
        raise ApiError("PHP und andere Programmdateien (" + name[-20:] + ") werden nicht unterstützt. Das Webseiten-Hosting liefert nur fertige Seiten aus (HTML, CSS, JavaScript, Bilder). Eine PHP-Datei würde als Text sichtbar und nicht ausgeführt.")


def web_scan(root):
    """Entfernt versteckte Dateien (.git, .env, .htaccess …) und Verknüpfungen, lehnt PHP & Co. ab."""
    for d, dirs, files in os.walk(root, topdown=True):
        for x in list(dirs):
            full = os.path.join(d, x)
            if x.startswith(".") or x == "__MACOSX" or os.path.islink(full):
                shutil.rmtree(full, ignore_errors=True) if not os.path.islink(full) else os.remove(full)
                dirs.remove(x)
        for f in files:
            full = os.path.join(d, f)
            if f.startswith(".") or os.path.islink(full):
                os.remove(full)
                continue
            web_ext_ok(f)


def web_merge(src, dst):
    """Inhalt von src in dst kopieren, gleiche Namen überschreiben (copytree mit dirs_exist_ok gibt es erst ab Python 3.8)."""
    os.makedirs(dst, exist_ok=True)
    for n in os.listdir(src):
        a, b = os.path.join(src, n), os.path.join(dst, n)
        if os.path.isdir(a):
            web_merge(a, b)
        else:
            shutil.copy2(a, b)


def web_find_root(tmp):
    cur = tmp
    for _ in range(3):
        ents = [x for x in os.listdir(cur) if x != "__MACOSX"]
        if "index.html" in ents or "index.htm" in ents:
            break
        if len(ents) == 1 and os.path.isdir(os.path.join(cur, ents[0])):
            cur = os.path.join(cur, ents[0])
        else:
            break
    return cur


def api_web_files(req):
    web_need_enabled()
    s = web_site(req.body.get("id"))
    base, p = web_path(s, req.body.get("path"))
    if not os.path.isdir(p):
        raise ApiError("Diesen Ordner gibt es nicht.")
    ents = []
    for n in sorted(os.listdir(p), key=str.lower)[:500]:
        try:
            st = os.lstat(os.path.join(p, n))
        except OSError:
            continue
        ents.append({"name": n, "dir": stat.S_ISDIR(st.st_mode), "size": st.st_size, "mtime": int(st.st_mtime), "text": n.lower().endswith(WEB_TEXT_EXT)})
    ents.sort(key=lambda e: (not e["dir"], e["name"].lower()))
    return {"path": "" if p == base else os.path.relpath(p, base), "entries": ents, "more": max(0, len(os.listdir(p)) - 500)}


def api_web_file_get(req):
    web_need_enabled()
    s = web_site(req.body.get("id"))
    base, p = web_path(s, req.body.get("path"))
    if not os.path.isfile(p) or not p.lower().endswith(WEB_TEXT_EXT):
        raise ApiError("Diese Datei lässt sich hier nicht bearbeiten.")
    if os.path.getsize(p) > 512 * 1024:
        raise ApiError("Die Datei ist zu groß zum Bearbeiten (über 512 KB).")
    try:
        with open(p, encoding="utf-8") as f:
            return {"text": f.read()}
    except UnicodeDecodeError:
        raise ApiError("Diese Datei ist nicht als UTF-8 gespeichert. Beim Bearbeiten hier gingen Umlaute verloren. Lade sie herunter, ändere sie und lade sie wieder hoch.")


def api_web_file_put(req):
    web_need_enabled()
    s = web_site(req.body.get("id"))
    base, p = web_path(s, req.body.get("path"))
    text = req.body.get("text")
    if not isinstance(text, str) or len(text.encode("utf-8")) > 512 * 1024:
        raise ApiError("Der Text ist zu groß (über 512 KB).")
    if p == base or not p.lower().endswith(WEB_TEXT_EXT) or os.path.isdir(p):
        raise ApiError("Dateiname bitte mit .html, .css, .js, .txt … angeben.")
    if req.body.get("new") is True and os.path.exists(p):
        raise ApiError("Diese Datei gibt es schon. Nimm einen anderen Namen oder bearbeite die vorhandene.")
    if not os.path.exists(p) and not WEB_NAME_RE.match(os.path.basename(p)):
        raise ApiError("Dieser Dateiname ist nicht erlaubt (keine Schrägstriche, kein Punkt am Anfang).")
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
    except OSError:
        raise ApiError("Die Datei lässt sich nicht speichern (Name zu lang, Ordner mit gleichem Namen oder kein Platz).")
    web_fix_perms(s["id"])
    audit(req.user, f"Webseiten: „{s['name']}“ Datei {os.path.relpath(p, base)} gespeichert")
    return {"ok": True}


def api_web_file_delete(req):
    web_need_enabled()
    s = web_site(req.body.get("id"))
    base, p = web_path(s, req.body.get("path"))
    if p == base:
        raise ApiError("Der Hauptordner lässt sich nicht löschen.")
    if os.path.isdir(p) and not os.path.islink(p):
        shutil.rmtree(p)
    elif os.path.exists(p):
        os.remove(p)
    else:
        raise ApiError("Das gibt es nicht mehr.")
    audit(req.user, f"Webseiten: „{s['name']}“ {os.path.relpath(p, base)} gelöscht")
    return {"ok": True}


def api_web_upload(req):
    web_need_enabled()
    b = req.body
    uid_ = str(b.get("upload") or "")
    if not re.fullmatch(r"[a-f0-9]{16}", uid_):
        raise ApiError("Ungültige Kennung.")
    try:
        data = base64.b64decode(str(b.get("data") or ""), validate=True)
        offset = int(b.get("offset") or 0)
    except (ValueError, TypeError):
        raise ApiError("Ungültiges Stück.")
    if len(data) > 900_000:
        raise ApiError("Das Stück ist zu groß.")
    os.makedirs(WEB_UPLOADS, exist_ok=True)
    os.chmod(WEB_UPLOADS, 0o700)
    for n in os.listdir(WEB_UPLOADS):                                  # abgebrochene Uploads nach einem Tag wegräumen
        try:
            if os.path.getmtime(os.path.join(WEB_UPLOADS, n)) < time.time() - 86400:
                os.remove(os.path.join(WEB_UPLOADS, n))
        except OSError:
            pass
    part = os.path.join(WEB_UPLOADS, uid_ + ".part")
    cur = os.path.getsize(part) if os.path.exists(part) else 0
    if offset != cur:
        raise ApiError("Das Stück kommt in der falschen Reihenfolge an. Starte den Upload neu.")
    if cur + len(data) > WEB_SITE_MAX:
        raise ApiError("Die Datei ist größer als 2 GB.")
    if len(data) * 3 > shutil.disk_usage(WEB_UPLOADS).free:
        raise ApiError("Nicht genug freier Platz für den Upload.")
    with open(part, "ab") as f:
        f.write(data)
    done = b.get("last") is True
    if done:
        os.replace(part, os.path.join(WEB_UPLOADS, uid_ + ".bin"))
    return {"upload": uid_, "size": cur + len(data), "done": done}


def api_web_deploy(req):
    """Eine hochgeladene Datei oder ein ZIP in die Webseite legen."""
    web_need_enabled()
    b = req.body
    uid_ = str(b.get("upload") or "")
    if not re.fullmatch(r"[a-f0-9]{16}", uid_):
        raise ApiError("Ungültige Kennung.")
    up = os.path.join(WEB_UPLOADS, uid_ + ".bin")
    if not os.path.exists(up):
        raise ApiError("Der Upload ist nicht vollständig angekommen.")
    tmp = ""
    try:
        s = web_site(b.get("id"))
        name = str(b.get("name") or "")
        base, dest = web_path(s, b.get("folder"))
        replace = b.get("mode") == "replace"
        os.makedirs(dest, exist_ok=True)
        if name.lower().endswith(".zip"):
            tmp = tempfile.mkdtemp(dir=WEB_ROOT if os.path.isdir(WEB_ROOT) else None)
            gm_unzip(up, tmp, max_bytes=WEB_SITE_MAX)
            root_ = tmp if b.get("keep") is True else web_find_root(tmp)       # keep: ein hochgeladener Ordner behält seinen Namen
            web_scan(root_)
            if replace and dest == base and b.get("keep") is not True:
                prev = base + ".prev"                                    # die bisherige Version bleibt als Sicherung (nur eine)
                shutil.rmtree(prev, ignore_errors=True)
                os.rename(base, prev)
                try:
                    shutil.move(root_, base)
                except OSError:
                    os.rename(prev, base)
                    raise
            else:
                web_merge(root_, dest)
            msg = "ZIP ausgepackt"
        else:
            if not WEB_NAME_RE.match(name) or name.startswith("."):
                raise ApiError("Dieser Dateiname ist nicht erlaubt (keine Schrägstriche, kein Punkt am Anfang).")
            web_ext_ok(name)
            if os.path.isdir(os.path.join(dest, name)):
                raise ApiError("Es gibt schon einen Ordner mit diesem Namen.")
            shutil.copyfile(up, os.path.join(dest, name))
            msg = "Datei gespeichert"
        size, cnt = web_dirsize(base)
        if size > WEB_SITE_MAX:
            raise ApiError("Die Webseite wäre größer als 2 GB.")
        web_fix_perms(s["id"])
    except (OSError, shutil.Error):
        raise ApiError("Das Einspielen hat nicht geklappt: Eine Datei und ein Ordner haben denselben Namen, ein Name ist zu lang oder der Platz reicht nicht.")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        try:
            os.remove(up)
        except OSError:
            pass
    audit(req.user, f"Webseiten: „{s['name']}“ {msg}: {name[:60]}")
    return {"ok": True, "msg": msg}


def api_web_rollback(req):
    """Die Sicherung (frühere Version) wieder online nehmen; die jetzige wird zur Sicherung."""
    web_need_enabled()
    with WEB_LOCK:
        s = web_site(req.body.get("id"))
        base = os.path.realpath(web_pub(s["id"]))
        prev, tmp = base + ".prev", base + ".swap"
        if s["kind"] != "static" or not os.path.isdir(prev):
            raise ApiError("Es gibt keine frühere Version.")
        shutil.rmtree(tmp, ignore_errors=True)
        os.rename(base, tmp)
        os.rename(prev, base)
        os.rename(tmp, prev)
        web_fix_perms(s["id"])
    audit(req.user, f"Webseiten: „{s['name']}“ frühere Version zurückgeholt")
    return {"ok": True}


def api_web_log(req):
    web_need_enabled()
    s = web_site(req.body.get("id"))
    path = f"{WEB_LOGS}/sp-{s['id']}.access.log"
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 262144))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return {"lines": [], "today": 0, "ips": 0}
    day = datetime.now().strftime("[%d/%b/%Y:")
    today = [x for x in lines if day in x]
    return {"lines": [x[:300] for x in lines[-40:]][::-1], "today": len(today), "ips": len({x.split(" ", 1)[0] for x in today})}


