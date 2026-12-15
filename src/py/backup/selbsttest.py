# Datei: py/backup/selbsttest.py
# Backup, Selbsttest: testet Sichern und Wiederherstellen mit Probedateien direkt auf der
# Backup-Festplatte.

# ---------------------------------------------------------------- Selbsttest
def run_selftest(target):
    """Testet Backup + Wiederherstellen mit Probedateien direkt auf der Backup-Festplatte."""
    results = []

    def chk(name, ok, detail=""):
        results.append({"name": name, "ok": bool(ok), "detail": detail})
        return ok

    def sha(p):
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for blk in iter(lambda: f.read(1 << 20), b""):
                h.update(blk)
        return h.hexdigest()

    def tree(root):
        d = {}
        for r, ds, fs in os.walk(root):
            for n in ds + fs:
                p = os.path.join(r, n)
                rel = os.path.relpath(p, root)
                st = os.lstat(p)
                if stat.S_ISLNK(st.st_mode):
                    d[rel] = ("link", os.readlink(p))
                elif stat.S_ISDIR(st.st_mode):
                    d[rel] = ("dir", stat.S_IMODE(st.st_mode))
                else:
                    d[rel] = ("file", sha(p), stat.S_IMODE(st.st_mode), st.st_uid)
        return d

    base = tempfile.mkdtemp(prefix=".sp-selftest-", dir=target)
    try:
        src = os.path.join(base, "quelle")
        os.makedirs(os.path.join(src, "Dokumente", "Unter ordner"))
        os.makedirs(os.path.join(src, "Bilder"))
        os.makedirs(os.path.join(src, "Downloads"))
        os.makedirs(os.path.join(src, "projekt", "node_modules"))
        files = {
            "Dokumente/Brief.txt": b"Hallo Welt\n" * 500,
            "Dokumente/Unter ordner/Ärger & Übung ß.txt": "Umlaute ÄÖÜ ß €".encode(),
            "Dokumente/leer.txt": b"",
            "Bilder/foto.bin": os.urandom(3 * 1024 * 1024),
            "Downloads/riesig.iso": os.urandom(100_000),
            "projekt/code.py": b"print('hi')\n",
            "projekt/node_modules/lib.js": b"//lib",
        }
        for rel, data in files.items():
            with open(os.path.join(src, rel), "wb") as f:
                f.write(data)
        os.chmod(os.path.join(src, "Dokumente/Brief.txt"), 0o600)
        os.chmod(os.path.join(src, "Dokumente/Unter ordner"), 0o750)
        os.symlink("Brief.txt", os.path.join(src, "Dokumente/Link-zum-Brief"))
        if os.geteuid() == 0:
            os.chown(os.path.join(src, "Dokumente/Brief.txt"), 1234, 1234)
        os.utime(os.path.join(src, "Dokumente/Brief.txt"), (1_600_000_000, 1_600_000_000))
        excl = ["/" + os.path.join(src, "Downloads").strip("/"), "node_modules"]

        n1, c1 = build_snapshot([src], excl, base, name="2000-01-01_000001")
        chk("Erstes Backup wird angelegt", c1.files >= 5 and not c1.errors, f"{c1.files} Dateien")
        s1 = os.path.join(base, "snapshots", n1, src.lstrip("/"))
        chk("Ordner „Downloads“ wird wie eingestellt übersprungen", not os.path.exists(os.path.join(s1, "Downloads")))
        chk("Ordner „node_modules“ wird übersprungen", not os.path.exists(os.path.join(s1, "projekt/node_modules")))
        ok = True
        for rel, data in files.items():
            if rel.startswith("Downloads") or "node_modules" in rel:
                continue
            p = os.path.join(s1, rel)
            ok = ok and os.path.isfile(p) and sha(p) == hashlib.sha256(data).hexdigest()
        chk("Alle Dateien sind im Backup und identisch (Prüfsumme)", ok)
        b1 = os.stat(os.path.join(s1, "Dokumente/Brief.txt"))
        chk("Dateirechte (600) bleiben erhalten", stat.S_IMODE(b1.st_mode) == 0o600)
        chk("Änderungsdatum bleibt erhalten", int(b1.st_mtime) == 1_600_000_000)
        if os.geteuid() == 0:
            chk("Besitzer der Datei bleibt erhalten", b1.st_uid == 1234 and b1.st_gid == 1234)
        chk("Verknüpfungen (Symlinks) bleiben erhalten", os.path.islink(os.path.join(s1, "Dokumente/Link-zum-Brief")))
        chk("Umlaute und Leerzeichen in Namen funktionieren", os.path.exists(os.path.join(s1, "Dokumente/Unter ordner/Ärger & Übung ß.txt")))
        expected1 = tree(s1)

        # Dateien ändern, löschen, hinzufügen
        with open(os.path.join(src, "projekt/code.py"), "wb") as f:
            f.write(b"print('neu und anders')\n")
        os.remove(os.path.join(src, "Dokumente/leer.txt"))
        with open(os.path.join(src, "Bilder/neu.txt"), "wb") as f:
            f.write(b"neue Datei")
        os.utime(os.path.join(src, "projekt/code.py"), (1_700_000_000, 1_700_000_000))
        n2, c2 = build_snapshot([src], excl, base, name="2000-01-01_000002", prev_name=n1)
        s2 = os.path.join(base, "snapshots", n2, src.lstrip("/"))
        chk("Zweites Backup kopiert nur das Geänderte", c2.copied == 2 and c2.linked >= 3,
            f"{c2.copied} neu, {c2.linked} unverändert verlinkt")
        a, b = os.stat(os.path.join(s1, "Bilder/foto.bin")), os.stat(os.path.join(s2, "Bilder/foto.bin"))
        chk("Unveränderte Dateien belegen keinen doppelten Platz (Hardlink)", a.st_ino == b.st_ino and a.st_nlink >= 2)
        chk("Geänderte Datei: altes Backup behält die alte Version",
            open(os.path.join(s1, "projekt/code.py"), "rb").read() == b"print('hi')\n"
            and open(os.path.join(s2, "projekt/code.py"), "rb").read() == b"print('neu und anders')\n")
        chk("Gelöschte Datei fehlt im neuen, aber nicht im alten Backup",
            not os.path.exists(os.path.join(s2, "Dokumente/leer.txt")) and os.path.exists(os.path.join(s1, "Dokumente/leer.txt")))
        chk("Das erste Backup blieb unverändert", tree(s1) == expected1)

        # Wiederherstellen in neuen Ordner
        rdir = os.path.join(base, "wiederhergestellt")
        os.makedirs(rdir)
        rc = restore_tree(os.path.join(base, "snapshots", n1), "", rdir)
        chk("Wiederherstellen in einen neuen Ordner", not rc.errors and tree(os.path.join(rdir, src.lstrip("/"))) == expected1,
            f"{rc.copied} Dateien")
        # nur ein Unterordner
        rdir2 = os.path.join(base, "nur-dokumente")
        os.makedirs(rdir2)
        sub = os.path.join(src.lstrip("/"), "Dokumente")
        rc = restore_tree(os.path.join(base, "snapshots", n1), sub, rdir2)
        chk("Einzelnen Ordner wiederherstellen",
            not rc.errors and os.path.exists(os.path.join(rdir2, sub, "Brief.txt")) and not os.path.exists(os.path.join(rdir2, src.lstrip("/"), "Bilder")))
        # Wiederherstellen am Originalort
        os.remove(os.path.join(src, "Bilder/foto.bin"))
        with open(os.path.join(src, "Dokumente/Brief.txt"), "wb") as f:
            f.write(b"kaputt")
        rc = restore_tree(os.path.join(base, "snapshots", n1), "", "/")
        cur = tree(src)
        okorig = (not rc.errors and cur.get("Bilder/foto.bin") == expected1.get("Bilder/foto.bin")
                  and cur.get("Dokumente/Brief.txt") == expected1.get("Dokumente/Brief.txt")
                  and cur.get("Dokumente/leer.txt") == expected1.get("Dokumente/leer.txt"))
        chk("Wiederherstellen am Originalort (gelöschte & kaputte Dateien kommen zurück)", okorig,
            "; ".join(rc.errors[:2]))
        chk("Neuere Datei bleibt beim Wiederherstellen unangetastet", os.path.exists(os.path.join(src, "Bilder/neu.txt")))
        rc2 = restore_tree(os.path.join(base, "snapshots", n1), "", "/")
        chk("Zweites Wiederherstellen erkennt: alles schon in Ordnung", rc2.skipped >= 5 and rc2.copied <= 1,
            f"{rc2.skipped} übersprungen")
    except Exception as e:
        chk("Test ist abgebrochen", False, f"{type(e).__name__}: {e}")
    finally:
        shutil.rmtree(base, ignore_errors=True)
    return results


def api_backup_selftest(req):
    with cfg_lock:
        cfg = dict(CFG)
    tc = check_target(cfg["target"], cfg["allow_system_disk"])
    if not tc["ok"]:
        raise ApiError(tc["problems"][0])
    if not run_lock.acquire(blocking=False):
        raise ApiError("Es läuft gerade ein Backup. Bitte später testen.")
    job.update(kind="selftest", running=True, msg="Selbsttest läuft …", files=0, total=0, started=time.time())
    try:
        res = run_selftest(cfg["target"])
    finally:
        job["running"] = False
        run_lock.release()
    audit(req.user, f"Backup-Selbsttest: {sum(r['ok'] for r in res)}/{len(res)} bestanden")
    return {"results": res, "ok": all(r["ok"] for r in res)}


