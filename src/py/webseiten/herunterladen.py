# Datei: py/webseiten/herunterladen.py
# Webseiten, Download: einzelne Dateien oder Ordner (als ZIP) mit einmaliger Kennung herunterladen.

# ---- Webseiten: Dateien und Ordner herunterladen
# Ablauf wie bei den Spiele-Servern: Die Oberfläche holt sich per POST eine einmalige Kennung (2 Minuten gültig)
# und ruft damit GET /api/web/download?t=… auf. Eine Datei kommt unverändert, ein Ordner (oder die ganze Seite) als ZIP.
WEB_DL_TOKENS = {}


def web_dl_header(n):
    """Dateiname für den Download-Kopf: einfache Form für alte Browser plus die echte Schreibweise (Umlaute)."""
    simple = re.sub(r"[^A-Za-z0-9._-]+", "_", n).strip("._") or "download"
    return f"attachment; filename=\"{simple}\"; filename*=UTF-8''{quote(n, safe='')}"


def api_web_dl_token(req):
    web_need_enabled()
    s = web_site(req.body.get("id"))
    base, p = web_path(s, req.body.get("path"))
    if not os.path.exists(p):
        raise ApiError("Das gibt es nicht mehr.")
    now = time.time()
    for k in [k for k, v in WEB_DL_TOKENS.items() if v[2] < now]:
        WEB_DL_TOKENS.pop(k, None)
    tok = secrets.token_urlsafe(18)
    WEB_DL_TOKENS[tok] = (s["id"], "" if p == base else os.path.relpath(p, base), now + 120, req.user)
    return {"token": tok, "dir": os.path.isdir(p)}


def web_dl_http(h, u):
    """GET /api/web/download?t=…: sendet eine Datei oder einen Ordner (als ZIP)."""
    _, sess = h._session()
    if not sess or not sess["admin"]:
        return h._json(401, {"error": "Bitte als Administrator anmelden."})
    tok = (parse_qs(u.query).get("t") or [""])[0]
    ent = WEB_DL_TOKENS.pop(tok, None)
    if not ent or ent[2] < time.time() or not web_cfg()["enabled"]:
        return h._json(403, {"error": "Der Download-Link ist abgelaufen. Starte den Download noch einmal."})
    s = web_cfg()["sites"].get(ent[0])
    try:
        if not s:
            raise ApiError("Diese Webseite gibt es nicht mehr.")
        base, p = web_path(s, ent[1])
    except ApiError as e:
        return h._json(404, {"error": e.msg})
    if not os.path.exists(p):
        return h._json(404, {"error": "Das gibt es nicht mehr."})
    what = ent[1] or "ganze Webseite"
    if os.path.isfile(p):
        try:
            size = os.path.getsize(p)
            src = open(p, "rb")
        except OSError:
            return h._json(404, {"error": "Die Datei lässt sich nicht lesen."})
        with src:
            h.send_response(200)
            h.send_header("Content-Type", "application/octet-stream")
            h.send_header("Content-Length", str(size))
            h.send_header("Content-Disposition", web_dl_header(os.path.basename(p)))
            h.send_header("Cache-Control", "no-store")
            h.send_header("X-Content-Type-Options", "nosniff")
            h.end_headers()
            h.close_connection = True
            audit(ent[3], f"Webseiten: „{s['name']}“ {what} heruntergeladen")
            try:
                shutil.copyfileobj(src, h.wfile, 1024 * 1024)
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
        return
    top = re.sub(r"[^A-Za-z0-9._-]+", "-", os.path.basename(p) if p != base else s["name"]).strip("-") or "webseite"
    h.send_response(200)
    h.send_header("Content-Type", "application/zip")
    h.send_header("Content-Disposition", web_dl_header(f"{top}-{time.strftime('%Y%m%d')}.zip"))
    h.send_header("Transfer-Encoding", "chunked")
    h.send_header("Cache-Control", "no-store")
    h.send_header("X-Content-Type-Options", "nosniff")
    h.end_headers()
    h.close_connection = True
    out = GmChunkOut(h.wfile)
    audit(ent[3], f"Webseiten: „{s['name']}“ {what} als ZIP heruntergeladen")
    try:
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=1, allowZip64=True) as z:
            for d, dirs, files in os.walk(p):
                dirs[:] = [x for x in dirs if not os.path.islink(os.path.join(d, x))]
                for f in sorted(files):
                    full = os.path.join(d, f)
                    if os.path.islink(full):
                        continue
                    try:
                        z.write(full, os.path.join(top, os.path.relpath(full, p)))
                    except OSError:
                        continue
        out.finish()
    except (BrokenPipeError, ConnectionResetError, OSError):
        pass


