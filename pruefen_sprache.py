#!/usr/bin/env python3
"""Prüft, ob jeder deutsche Text im Quellcode ins Englische übersetzt wird.

Aufruf (im Hauptordner):   python3 pruefen_sprache.py [--alle] [--json]

Was passiert: Alle Text-Literale in src/py/**/*.py und src/web/js/*.js werden gesammelt (auch die Teile von f-Strings und von
Zusammensetzungen wie 'a ' + x + ' b'). Jedes Literal, das deutsch aussieht, wird mit dem echten Übersetzer aus serverpanel.py
(Funktion _tr_core) übersetzt. Bleibt im Ergebnis ein deutsches Wort stehen, wird das Literal als FEHLEND gemeldet.
Endet mit Exitcode 1, wenn etwas fehlt (zum Einbau in eine Prüfung). Voraussetzung: serverpanel.py ist frisch gebaut (python3 bauen.py).
Neue sichtbare Texte gehören in src/py/sprache_en.py (deutscher Text -> englischer Text, {} = eingesetzter Wert)."""
import ast, importlib.util, json, os, re, sys, tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("SERVERPANEL_DIR", tempfile.mkdtemp(prefix="sp-lang-"))

# typische deutsche Wörter (ohne Wörter, die im Englischen genauso geschrieben werden)
GERMAN = set("""aber alle allen alles auch auf aus bei beim bis bitte dann das dass dein deine deinem deinen deiner dem den der des diese diesem diesen dieser dieses doch durch eine einem einen einer eines einmal euch für gerade gibt haben hier ich ihr immer ist jede jeden jetzt kann keine keinen kein mehr mit nach nicht noch nur oder ohne sich sie sind soll sollen sonst über und uns unter von vom vor weil wenn wer wie wieder wird wirst wurde wurden zu zum zur zwischen datei dateien ordner platte festplatte festplatten benutzer passwort einstellungen speichern löschen abbrechen starten stoppen läuft aktiv gestartet gestoppt fehler gefunden gespeichert geändert erstellt verbunden installiert wird werden wurde angelegt entfernt prüfen geprüft zuletzt heute gestern minuten stunden tagen jahre sekunden""".split())
UMLAUT = re.compile(r"[äöüÄÖÜß]")
WORD = re.compile(r"[A-Za-zÄÖÜäöüß]+")
# Wörter, die zwar deutsch aussehen, aber gewollt stehen bleiben (Namen, Fachwörter, Einheiten)
OK_WORDS = set("""backup nas ssh smart http https dns ip usb sata ssd hdd raid wake lan telegram cloudflare ngrok tailscale netbird ionos godaddy strato nginx minecraft paper purpur fabric vanilla java server serverpanel linux debian ubuntu root sudo pam html css js zip tcp udp port ping uefi efi bios mb gb kb tb wh kwh watt mhz ghz cpu ram dhcp ntp ufw tls ssl fstab systemd apt dpkg python""".split())


IGNORE_START = ("Description=", "Dokumente/Unter", "Umlaute ", "Ungültige Sprache / Invalid", "e sind", "ssh BENUTZER@", "Im Handy-Browser http", "Öffne deinen Bot in Telegram (https://t.me/", "Windows: im Explorer \\\\", "\\\\Freigabe eingeben", "Privater Ordner: \\\\", "^[")
IGNORE_ANY = ("echo STARTET-NICHT", "Description=ServerPanel")


LEXICON = set()                      # deutsche Wörter, die im Englischen nicht vorkommen (wird aus der Tabelle und den Literalen gebaut)


def build_lexicon(EN, literals):
    """Deutsche Wörter = Wörter aus den deutschen Schlüsseln und Literalen, die in keiner englischen Übersetzung vorkommen."""
    ev = set(OK_WORDS)
    for v in EN.values():
        ev.update(w.lower() for w in WORD.findall(v))
    gv = set()
    for k in EN:
        gv.update(w.lower() for w in WORD.findall(k))
    for t in literals:
        if is_german(t):
            gv.update(w.lower() for w in WORD.findall(t))
    LEXICON.clear()
    LEXICON.update(w for w in gv if len(w) >= 3 and w not in ev)


def left_german(text):
    """Deutsche Wörter, die nach der Übersetzung noch im Text stehen."""
    return [w for w in WORD.findall(text) if w.lower() in LEXICON or (UMLAUT.search(w) and w.lower() not in OK_WORDS)]


def is_german(text):
    if UMLAUT.search(text):
        return True
    for w in WORD.findall(text):
        lw = w.lower()
        if lw in OK_WORDS:
            continue
        if lw in GERMAN:
            return True
    return False


# ---------- Literale sammeln ----------
def py_literals(path):
    out = []
    try:
        tree = ast.parse(open(path, encoding="utf-8").read())
    except SyntaxError:
        return out
    doc = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            b = n.body[:1]
            if b and isinstance(b[0], ast.Expr) and isinstance(getattr(b[0], "value", None), ast.Constant):
                doc.add(id(b[0].value))
    joined = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.JoinedStr):
            parts = []
            for v in n.values:
                if isinstance(v, ast.Constant) and isinstance(v.value, str):
                    parts.append(v.value); joined.add(id(v))
                else:
                    parts.append("{}")
            out.append((n.lineno, "".join(parts)))
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in doc and id(n) not in joined:
            out.append((n.lineno, n.value))
    return out


def py_templates(path):
    """Zusammensetzungen 'a ' + x + ' b' und 'a {}'.format(x) / 'a %s' % x als Vorlagen mit {}"""
    out = []
    try:
        tree = ast.parse(open(path, encoding="utf-8").read())
    except SyntaxError:
        return out

    def variants(n):
        if isinstance(n, ast.Constant):
            return [n.value] if isinstance(n.value, str) else ["{}"]
        if isinstance(n, ast.JoinedStr):
            res = [""]
            for v in n.values:
                if isinstance(v, ast.Constant) and isinstance(v.value, str):
                    res = [r + v.value for r in res]
                else:
                    res = [r + "{}" for r in res]
            return res
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
            return list(dict.fromkeys(a + b for a in variants(n.left) for b in variants(n.right)))[:12]
        if isinstance(n, ast.IfExp):
            return list(dict.fromkeys(variants(n.body) + variants(n.orelse)))
        return ["{}"]

    inner = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
            for c in (n.left, n.right):
                if isinstance(c, ast.BinOp) and isinstance(c.op, ast.Add):
                    inner.add(id(c))
    for n in ast.walk(tree):
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add) and id(n) not in inner:
            for v in variants(n):
                out.append((n.lineno, re.sub(r"(\{\})+", "{}", v)))
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "format" and isinstance(n.func.value, ast.Constant) and isinstance(n.func.value.value, str):
            out.append((n.lineno, re.sub(r"\{[^}]*\}", "{}", n.func.value.value)))
    return out


JS_TOKEN = re.compile(r"""//[^\n]*|/\*.*?\*/|'((?:[^'\\\n]|\\.)*)'|"((?:[^"\\\n]|\\.)*)"|`((?:[^`\\]|\\.)*)`""", re.S)


def js_literals(path):
    src = open(path, encoding="utf-8").read()
    out = []
    for m in JS_TOKEN.finditer(src):
        if m.group(0).startswith(("//", "/*")):
            continue
        s = next((g for g in m.groups() if g is not None), None)
        if s is None:
            continue
        line = src.count("\n", 0, m.start()) + 1
        s = re.sub(r"\$\{[^}]*\}", "{}", s)
        s = s.replace("\\'", "'").replace('\\"', '"').replace("\\n", "\n").replace("\\u00a0", " ")
        out.append((line, s))
    return out


def skip_literal(s):
    t = s.strip()
    if len(t) < 3 or not is_german(t):
        return True
    if re.fullmatch(r"[\w./:#\[\]=\-,*+>~()%{}\s|^$\\?!<@&;]+", t) and " " not in t and not UMLAUT.search(t):
        return True                                           # Kennung, Pfad, Selektor
    if t.startswith(("http://", "https://", "/api/", "#", "<", "SELECT ", "function")) or "=>" in t or "\\d" in t or "[^" in t:
        return True
    if t[0] in ".,)·" or t.endswith(".{}") or t.startswith(IGNORE_START) or any(x in t for x in IGNORE_ANY):
        return True                                           # Bruchstück einer Zusammensetzung, Code, Beispieldaten des Selbsttests
    return False


def js_templates(jsdir):
    """Zusammengesetzte Texte der Oberfläche über node + acorn (npm install acorn). Fehlt das, werden nur die einzelnen Literale geprüft."""
    import subprocess, shutil
    script = os.path.join(ROOT, "pruefen_sprache_js.js")
    if not shutil.which("node") or not os.path.exists(script):
        return []
    env = dict(os.environ)
    try:
        g = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True, timeout=30).stdout.strip()
        env["NODE_PATH"] = os.pathsep.join(x for x in (env.get("NODE_PATH", ""), g, os.path.join(ROOT, "node_modules")) if x)
    except Exception:
        pass
    r = subprocess.run(["node", script, jsdir], capture_output=True, text=True, env=env, timeout=120)
    if r.returncode != 0 or not r.stdout.strip():
        print("Hinweis: JS-Vorlagen übersprungen (node/acorn nicht verfügbar):", (r.stderr or "")[:120].strip(), file=sys.stderr)
        return []
    return [(d["file"], d["line"], d["t"]) for d in json.loads(r.stdout)]


def load_translator():
    spec = importlib.util.spec_from_file_location("serverpanel_mod", os.path.join(ROOT, "serverpanel.py"))
    m = importlib.util.module_from_spec(spec)
    sys.modules["serverpanel_mod"] = m
    spec.loader.exec_module(m)
    m.LANG_OVERRIDE = "en"
    return m


def main():
    show_all = "--alle" in sys.argv
    m = load_translator()
    files = []
    for base, _, names in os.walk(os.path.join(ROOT, "src")):
        for n in names:
            p = os.path.join(base, n)
            rel = os.path.relpath(p, ROOT)
            if rel.endswith((os.path.join("py", "sprache_en.py"), os.path.join("py", "sprache.py"), os.path.join("js", "sprache.js"))):
                continue
            if n.endswith(".py") or (n.endswith(".js") and os.sep + "web" + os.sep in p):
                files.append(p)
    missing, seen, total = [], set(), 0
    allfiles = [(p, (py_literals(p) + py_templates(p)) if p.endswith(".py") else js_literals(p)) for p in sorted(files)]
    build_lexicon(m.EN, [t for _, ls in allfiles for _, t in ls])
    if "--lexicon" in sys.argv:
        json.dump(sorted(LEXICON), open(sys.argv[sys.argv.index("--lexicon") + 1], "w", encoding="utf-8"), ensure_ascii=False)
    jsdir = os.path.join(ROOT, "src", "web", "js")
    jstpl = js_templates(jsdir)
    for p, lits in allfiles:
        for line, s in lits:
            if skip_literal(s):
                continue
            total += 1
            # Zeilen einzeln prüfen (mehrzeilige Texte), Rand-Leerzeichen weg, {} durch eine Beispielzahl ersetzen
            for part in [x for x in s.split("\n") if x.strip()]:
                core = re.sub(r"\s+", " ", part).strip()
                key = core
                if key in seen:
                    continue
                seen.add(key)
                sample = core.replace("{}", "5")
                en = m._tr_core(sample)
                if left_german(en):
                    missing.append((os.path.relpath(p, ROOT), line, core, en))
    for f, line, t in jstpl:
        if skip_literal(t):
            continue
        total += 1
        for part in [x for x in t.split("\n") if x.strip()]:
            core = re.sub(r"\s+", " ", part).strip()
            if core in seen:
                continue
            seen.add(core)
            en = m._tr_core(core.replace("{}", "5"))
            if left_german(en):
                missing.append(("src/web/js/" + f, line, core, en))
    if "--json" in sys.argv:
        print(json.dumps([{"file": f, "line": l, "text": t, "result": e} for f, l, t, e in missing], ensure_ascii=False, indent=1))
    else:
        for f, l, t, e in missing:
            print(f"FEHLT {f}:{l}: {t[:160]}" + (f"\n        -> {e[:160]}" if show_all and e != t else ""))
        print(f"\n{total} deutsche Literale geprüft, {len(missing)} ohne (vollständige) Übersetzung.")
    sys.exit(1 if missing else 0)


if __name__ == "__main__":
    main()
