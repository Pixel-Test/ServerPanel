# Datei: py/anmeldung.py
# Anmeldung: Prüfung von Benutzername und Passwort gegen das Linux-System (shadow, Rückfall PAM),
# Sitzungen, Administrator-Rechte, Sperre nach Fehlversuchen, Befehl anmeldecheck.

# ---------------------------------------------------------------- Anmeldung
_crypt = None
_crypt_lock = threading.Lock()


def _load_crypt():
    global _crypt
    if _crypt is None:
        for name in ("libcrypt.so.1", "libcrypt.so.2", ctypes.util.find_library("crypt")):
            if not name:
                continue
            try:
                lib = ctypes.CDLL(name)
                lib.crypt.restype = ctypes.c_char_p
                lib.crypt.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
                _crypt = lib
                break
            except OSError:
                continue
    if _crypt is None:
        raise ApiError("Die Systembibliothek libcrypt fehlt.", 500)
    return _crypt


def read_shadow():
    out = {}
    try:
        with open("/etc/shadow") as f:
            for line in f:
                p = line.rstrip("\n").split(":")
                if len(p) >= 8:
                    out[p[0]] = p
    except OSError:
        pass
    return out


def user_groups(name):
    try:
        gid = pwd.getpwnam(name).pw_gid
    except KeyError:
        return []
    names = {grp.getgrgid(gid).gr_name} if gid in {g.gr_gid for g in grp.getgrall()} else set()
    for g in grp.getgrall():
        if name in g.gr_mem:
            names.add(g.gr_name)
    return sorted(names)


def is_admin(name):
    try:
        if pwd.getpwnam(name).pw_uid == 0:
            return True
    except KeyError:
        return False
    return "sudo" in user_groups(name)


LOGIN_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,31}\$?")


def _pam_service():
    """Eigener PAM-Dienst für das ServerPanel (ohne „rootok“: ein Passwort wird immer geprüft). -> Name oder None"""
    path = "/etc/pam.d/serverpanel"
    if os.path.exists(path):
        return "serverpanel"
    for inc in ("common-auth", "system-auth"):
        if os.path.exists("/etc/pam.d/" + inc):
            acc = "common-account" if inc == "common-auth" else "system-auth"
            try:
                with open(path, "w") as f:
                    f.write(f"# Von ServerPanel erzeugt\nauth include {inc}\naccount include {acc}\n")
                os.chmod(path, 0o644)
                return "serverpanel"
            except OSError:
                return None
    return None


def _pam_auth(name, password):
    """Fragt das System (PAM) selbst. Das klappt auch bei Passwort-Verfahren, die libcrypt nicht kennt, und bei Konten aus LDAP oder SSSD."""
    try:
        svc = _pam_service()
        lib = ctypes.util.find_library("pam")
        if not svc or not lib:
            return False
        pam, libc = ctypes.CDLL(lib), ctypes.CDLL(ctypes.util.find_library("c"))

        class Msg(ctypes.Structure):
            _fields_ = [("style", ctypes.c_int), ("msg", ctypes.c_char_p)]

        class Resp(ctypes.Structure):
            _fields_ = [("resp", ctypes.c_void_p), ("retcode", ctypes.c_int)]
        Conv = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.POINTER(Msg)), ctypes.POINTER(ctypes.POINTER(Resp)), ctypes.c_void_p)

        class PamConv(ctypes.Structure):
            _fields_ = [("conv", Conv), ("data", ctypes.c_void_p)]
        libc.calloc.restype = ctypes.c_void_p
        libc.calloc.argtypes = [ctypes.c_size_t, ctypes.c_size_t]
        libc.strdup.restype = ctypes.c_void_p
        libc.strdup.argtypes = [ctypes.c_char_p]
        pam.pam_start.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.POINTER(PamConv), ctypes.POINTER(ctypes.c_void_p)]
        pam.pam_authenticate.argtypes = [ctypes.c_void_p, ctypes.c_int]
        pam.pam_acct_mgmt.argtypes = [ctypes.c_void_p, ctypes.c_int]
        pam.pam_end.argtypes = [ctypes.c_void_p, ctypes.c_int]
        pw = password.encode()

        def talk(n, msgs, resp, _data):
            arr = libc.calloc(n, ctypes.sizeof(Resp))
            resp[0] = ctypes.cast(arr, ctypes.POINTER(Resp))
            for i in range(n):
                if msgs[i].contents.style in (1, 2):                    # Passwort- oder Texteingabe: das Passwort geben
                    resp[0][i].resp = libc.strdup(pw)
            return 0
        conv = PamConv(Conv(talk), None)
        handle = ctypes.c_void_p()
        if pam.pam_start(svc.encode(), name.encode(), ctypes.byref(conv), ctypes.byref(handle)) != 0:
            return False
        rc = pam.pam_authenticate(handle, 0)
        if rc == 0:
            rc = pam.pam_acct_mgmt(handle, 0)
        pam.pam_end(handle, rc)
        return rc == 0
    except Exception:
        return False


def login_check(name, password):
    """Prüft Benutzername + Passwort. -> (ok, Grund); der Grund steht bei einem Fehlschlag im Protokoll, damit man sieht, woran es liegt."""
    if not LOGIN_NAME_RE.fullmatch(name or ""):
        return False, "Der Benutzername enthält Zeichen, die es bei Linux-Benutzern nicht gibt."
    if not password:
        return False, "Es wurde kein Passwort eingegeben."
    if len(password) > 256:
        return False, "Das Passwort ist zu lang."
    try:
        pw = pwd.getpwnam(name)
    except KeyError:
        return False, "Diesen Benutzer gibt es auf dem Server nicht."
    if pw.pw_shell.endswith(("nologin", "false")):
        return False, f"Das Konto hat keine Anmelde-Shell ({pw.pw_shell})."
    if pw.pw_uid != 0 and pw.pw_uid < 1000:
        return False, "Das ist ein Systemkonto (Benutzernummer unter 1000)."
    why = panel_denied(name)
    if why:
        return False, why
    sh = read_shadow().get(name)
    if not sh:
        return (True, "") if _pam_auth(name, password) else (False, "Kein Passwort-Eintrag in /etc/shadow, und das System (PAM) lehnt die Anmeldung ab.")
    h = sh[1]
    if not h:
        return False, "Das Konto hat kein Passwort."
    if h[0] in "!*":
        return False, f"Das Konto ist gesperrt oder hat noch kein Passwort (zum Beispiel bei Cloud-Images). Passwort setzen: sudo passwd {name}"
    if sh[7].isdigit() and int(sh[7]) < int(time.time() // 86400):
        return False, "Das Konto ist abgelaufen."
    res = None
    try:
        lib = _load_crypt()
        with _crypt_lock:
            res = lib.crypt(password.encode(), h.encode())
    except ApiError:
        pass
    if res and not res.startswith(b"*"):
        if hmac.compare_digest(res.decode(errors="replace"), h):
            return True, ""
        return False, "Das Passwort stimmt nicht."
    if _pam_auth(name, password):                          # libcrypt kennt das Verfahren nicht: das System selbst fragen
        return True, ""
    return False, "Das Passwort-Verfahren des Kontos kennt die Systembibliothek nicht, und das System (PAM) lehnt die Anmeldung ab (falsches Passwort?)."


def check_login(name, password):
    return login_check(name, password)[0]


SESSIONS = {}
_sess_lock = threading.Lock()
_fails = collections.defaultdict(list)


LOGIN_WINDOW = 120
LOGIN_LIMIT = int(os.environ.get("SERVERPANEL_LOGIN_LIMIT", "5"))


def login_wait(ip):
    """Sekunden, die man nach zu vielen Fehlversuchen noch warten muss (0 = darf versuchen)."""
    now = time.time()
    _fails[ip] = [t for t in _fails[ip] if now - t < LOGIN_WINDOW]
    if len(_fails[ip]) >= LOGIN_LIMIT:
        return int(LOGIN_WINDOW - (now - _fails[ip][0])) + 1
    return 0


_fail_lock = threading.Lock()


def login_reserve(ip):
    """Zählt den Versuch, BEVOR das Passwort geprüft wird: sonst kommen viele gleichzeitige Versuche an der Sperre vorbei. -> (Wartezeit, Marke)"""
    with _fail_lock:
        wait = login_wait(ip)
        if wait:
            return wait, None
        if len(_fails) > 5000:                                  # alte Einträge wegräumen
            for k in [k for k, v in _fails.items() if not v or time.time() - v[-1] > 600]:
                _fails.pop(k, None)
        mark = time.time()
        _fails[ip].append(mark)
        return 0, mark


def login_release(ip, mark):
    """Der Versuch war richtig: er zählt nicht als Fehlversuch."""
    with _fail_lock:
        if mark in _fails.get(ip, []):
            _fails[ip].remove(mark)


def account_mark(name):
    """Fingerabdruck des Kontos: ändert sich bei neuem Passwort, Sperre oder Ablauf. Dann gilt eine alte Anmeldung nicht mehr."""
    sh = read_shadow().get(name)
    if not sh:
        return ""
    expired = bool(sh[7].isdigit() and int(sh[7]) < int(time.time() // 86400))
    return hashlib.sha256(f"{sh[1]}|{sh[7]}|{expired}".encode()).hexdigest()


def new_session(user, ip):
    tok = secrets.token_urlsafe(32)
    mark = account_mark(user)
    with _sess_lock:
        SESSIONS[tok] = {"user": user, "admin": is_admin(user), "exp": time.time() + SESSION_SECONDS, "ip": ip, "mark": mark}
    return tok


def get_session(tok):
    if not tok:
        return None
    with _sess_lock:
        s = SESSIONS.get(tok)
        if not s:
            return None
        if s["exp"] < time.time() or s.get("mark", "") != account_mark(s["user"]) or panel_denied(s["user"]):
            SESSIONS.pop(tok, None)
            return None
        s["exp"] = time.time() + SESSION_SECONDS
        try:
            s["admin"] = is_admin(s["user"])           # Rechte immer aktuell halten
            pwd.getpwnam(s["user"])
        except KeyError:
            SESSIONS.pop(tok, None)
            return None
        return dict(s, tok=tok)




def sess_id(tok):
    return hashlib.sha256(tok.encode()).hexdigest()[:16]               # Kennung statt Token: das Token selbst verlässt den Server nie


def api_sessions(req):
    """Alle Anmeldungen im Panel (nur ansehen)."""
    now = time.time()
    with _sess_lock:
        items = [{"id": sess_id(t), "user": v["user"], "ip": v.get("ip", ""), "admin": bool(v.get("admin")), "idle": max(0, int(now - (v["exp"] - SESSION_SECONDS))), "me": t == (req.sess or {}).get("tok")}
                 for t, v in SESSIONS.items() if v["exp"] >= now]
    items.sort(key=lambda x: (not x["me"], x["idle"]))
    return {"sessions": items}


def api_session_end(req):
    """Beendet eine fremde Anmeldung. Die eigene endet nur über „Abmelden“."""
    sid = str(req.body.get("id") or "")
    with _sess_lock:
        tok = next((t for t in SESSIONS if sess_id(t) == sid), None)
        if tok is None:
            raise ApiError("Diese Anmeldung gibt es nicht mehr.")
        if tok == (req.sess or {}).get("tok"):
            raise ApiError("Das ist deine eigene Anmeldung. Zum Beenden nutze „Abmelden“.")
        v = SESSIONS.pop(tok)
    audit(req.user, f"Anmeldung von {v['user']} ({v.get('ip', '?')}) beendet")
    return {"ok": True}
