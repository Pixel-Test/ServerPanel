# Datei: py/sprache.py
# Sprache des ServerPanels (Deutsch / Englisch): Deutsch ist die Quellsprache im Programm, Englisch kommt aus der Tabelle EN
# (py/sprache_en.py). tr() übersetzt Texte, die der Server selbst verschickt (Telegram, Fehlermeldungen, Installer). Die Oberfläche
# bekommt dieselbe Tabelle über /api/sprache und übersetzt im Browser (web/js/sprache.js).

LANGS = ("de", "en")
LANG_OVERRIDE = None                                     # nur beim Installieren/Kommandozeile: dort gibt es noch keine Einstellungen
_tr_cache = {}
_ANY = r"((?:(?![.!?] [A-ZÄÖÜ(\[]| · |\n)[\s\S])+?)"                           # Platzhalter {}: beliebiger Text, aber nicht über ein Satzende, " · " oder eine Zeile hinweg
_NUM = r"([-+≈~]?\d[\d.,:]*(?:\s?(?:%|[A-Za-zµ°/]{1,6}))?)"      # Platzhalter {#}: eine Zahl, auch mit Einheit
_tr_index = {}


def lang():
    """Aktuelle Sprache des Servers: 'de' oder 'en' (Vorgabe: de)."""
    l = LANG_OVERRIDE or CFG.get("lang")
    return l if l in LANGS else "de"


def _tr_build():
    exact, pats = {}, []
    for k, v in EN.items():
        if "{}" in k or "{#}" in k:                      # {} = beliebiger Text, {#} = nur eine Zahl (mit Einheit)
            parts = re.split(r"(\{#?\})", k)
            rx = re.compile("^" + "".join((_ANY if x == "{}" else _NUM) if x in ("{}", "{#}") else re.escape(x) for x in parts) + "$", re.S)
            pats.append((len(re.sub(r"\{#?\}", "", k)), rx, v))
        else:
            exact[k] = v
    pats.sort(key=lambda p: -p[0])
    _tr_index["exact"], _tr_index["pats"] = exact, pats
    # Bruchstücke: bekannte Wortgruppen (mit Leerzeichen oder auf ":" "–" endend) werden auch mitten in einem zusammengesetzten Text ersetzt
    frags = sorted((k for k in exact if len(k) >= 6 and (" " in k or k[-1] in ":–")), key=len, reverse=True)
    _tr_index["frag"] = re.compile(r"(?<![^\W_])(?:" + "|".join(re.escape(k) for k in frags) + r")(?![^\W_])") if frags else None


def _tr_frag(core):
    """Ersetzt bekannte Bruchstücke in einem Text mit eingesetzten Werten (Zahlen, Namen). Mitten im Satz wird der Anfangsbuchstabe klein."""
    rx = _tr_index.get("frag")
    if not rx:
        return core

    def sub(m):
        t = _tr_index["exact"][m.group(0)]
        i = m.start()
        prev = core[i - 1] if i else ""
        if prev and (prev.isdigit() or prev in "),%" or (prev == " " and i > 1 and (core[i - 2].isdigit() or core[i - 2] in "),%" or core[i - 2].isalpha()))) \
                and len(t) > 1 and t[0].isupper() and t[1].islower() and not t.startswith("I "):
            t = t[0].lower() + t[1:]
        return t
    return rx.sub(sub, core)


def _tr_direct(core, depth):
    """Nur Tabelle: genauer Treffer oder Muster, sonst None."""
    r = _tr_index["exact"].get(core)
    if r is None and depth < 6:
        for _, rx, v in _tr_index["pats"]:
            m = rx.match(core)
            if m:
                gs = [_tr_dot(g, depth + 1, False) for g in m.groups()]     # eingesetzte Werte nur übersetzen, wenn sie selbst ein bekannter Text sind
                it = iter(gs)
                r = re.sub(r"\{(\d*)\}", lambda _m: gs[int(_m.group(1))] if _m.group(1) else next(it, ""), v)
                break
    return r


def _tr_dot(c, depth, direct):
    f = _tr_direct if direct else _tr_core
    t = f(c, depth)
    if (t is None or t == c) and not re.search(r"[.!?]$", c):
        t2 = f(c + ".", depth)
        if t2 is not None and t2 != c + ".":
            return re.sub(r"\.$", "", t2)
    return t


def _tr_core(core, depth=0):
    r = _tr_cache.get(core)
    if r is not None:
        return r
    if not _tr_index:
        _tr_build()
    r = _tr_direct(core, depth)
    if r is None and depth < 6:                           # zusammengesetzte Texte: Zeichen vorn, Teile an " · ", Satzenden, " + " und ", " einzeln übersetzen
        sym = re.match(r"^([ℹ⚠✓✗✔✖❗❌⚡🔒]\ufe0f?) ([\s\S]+)$", core)
        if sym:
            t = _tr_core(sym.group(2), depth + 1)
            if t != sym.group(2):
                r = sym.group(1) + " " + t
        for sep in (("S", " · ", " + ", ", ") if r is None else ()):
            if sep == "S":
                sp = re.split(r"((?<=[.!?]) (?=[A-ZÄÖÜ(\[])| · )", core)
                ps, sg = sp[0::2], sp[1::2] + [""]
                if len(ps) < 2:
                    continue
                out, i, anyt = [], 0, False
                while i < len(ps):
                    took = False
                    for j in range(len(ps), i, -1):
                        c = "".join(ps[k] + (sg[k] if k < j - 1 else "") for k in range(i, j))
                        t = _tr_dot(c, depth + 1, j - i != 1)
                        if t is not None and t != c:
                            out.append(t + (sg[j - 1] if j < len(ps) else ""))
                            i, took, anyt = j, True, True
                            break
                    if not took:
                        out.append(ps[i] + (sg[i] if i < len(ps) - 1 else ""))
                        i += 1
                if anyt:
                    r = "".join(out)
                    break
                continue
            parts = core.split(sep)
            if len(parts) < 2:
                continue
            tp = [_tr_dot(x, depth + 1, False) for x in parts]
            if tp != parts:
                r = sep.join(tp)
                break
    if r is None:
        f = _tr_frag(core)
        if f != core:
            r = f
    if r is None and depth == 0 and "\n" in core:
        flat = re.sub(r"\s+", " ", core)                  # Text mit Zeilenumbrüchen: erst als ein Satz versuchen (so stehen die Schlüssel in der Tabelle), dann Zeile für Zeile
        r = _tr_core(flat, 1) if flat != core else None
        if r == flat:
            r = None
    if r is None and depth == 0 and "\n" in core:
        r = "\n".join(_tr_core(norm_ws(z)) if z.strip() else z for z in core.split("\n"))
    if r is None:
        r = core
    else:
        r = re.sub(r"(\d) Std\b", r"\1 h", re.sub(r"(\d) Min\b", r"\1 min", r))
    if len(_tr_cache) > 20000:
        _tr_cache.clear()
    _tr_cache[core] = r
    return r


def norm_ws(s):
    return re.sub(r"[ \t\r\f\v]+", " ", s).strip()


def tr(text, to=None):
    """Übersetzt einen deutschen Text ins Englische, wenn die Sprache Englisch ist. Unbekanntes bleibt unverändert."""
    if not isinstance(text, str) or (to or lang()) != "en" or not text.strip():
        return text
    m = re.match(r"^(\s*)(.*?)(\s*)$", text, re.S)
    core = m.group(2)
    if "\n" in core:
        return m.group(1) + _tr_core(core) + m.group(3)
    return m.group(1) + _tr_core(norm_ws(core)) + m.group(3)


def api_sprache(u):
    """Öffentlich (auch vor der Anmeldung): Sprache des Servers; mit ?dict=1 zusätzlich die englische Tabelle für die Oberfläche."""
    q = parse_qs(u.query)
    out = {"lang": lang(), "langs": list(LANGS)}
    if (q.get("dict") or [""])[0] == "1":
        out["dict"] = EN
    return out


def api_sprache_set(req):
    l = str(req.body.get("lang", ""))
    if l not in LANGS:
        raise ApiError("Ungültige Sprache.")
    with cfg_lock:
        CFG["lang"] = l
        save_config()
    _tr_cache.clear()
    audit(req.user, "Sprache geändert: " + ("English" if l == "en" else "Deutsch"))
    return {"ok": True, "lang": l}
