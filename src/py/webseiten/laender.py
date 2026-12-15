# Datei: py/webseiten/laender.py
# Webseiten, Länder der Besucher: Herkunft der Aufrufe lokal bestimmen (DB-IP Country Lite), keine Adresse
# verlässt den Server.

# ---- Länder der Besucher (lokal: DB-IP Country Lite, keine Adresse verlässt den Server)
WEB_GEO = os.path.join(DATA, "geo", "country.mmdb")
WEB_GEO_R = {"r": None, "mt": 0.0}
WEB_LOG_RE = re.compile(r'^(\S+) \S+ \S+ \[(\d{2})/(\w{3})/(\d{4}):(\d{2}):\d{2}:\d{2} [+-]\d{4}\] "(\S+) (\S+)[^"]*" (\d{3}) ')
WEB_MONTHS = {m: i + 1 for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])}


class Mmdb:
    """Kleiner Leser für MaxMind-DB-Dateien (Format der Länder-Datenbank)."""

    def __init__(self, data):
        self.d = data
        i = data.rfind(b"\xab\xcd\xefMaxMind.com")
        if i < 0:
            raise ValueError("keine MMDB-Datei")
        self.meta, _ = self._dec(i + 14, i + 14)
        self.nodes, self.rec, self.ipv = self.meta["node_count"], self.meta["record_size"], self.meta["ip_version"]
        self.nb = self.rec * 2 // 8
        self.dstart = self.nodes * self.nb + 16
        self._v4 = None

    def _dec(self, off, base):
        d = self.d
        ctrl = d[off]
        off += 1
        t = ctrl >> 5
        if t == 1:
            ps = ((ctrl >> 3) & 3) + 1
            if ps == 1:
                p = ((ctrl & 7) << 8) | d[off]
            elif ps == 2:
                p = (((ctrl & 7) << 16) | int.from_bytes(d[off:off + 2], "big")) + 2048
            elif ps == 3:
                p = (((ctrl & 7) << 24) | int.from_bytes(d[off:off + 3], "big")) + 526336
            else:
                p = int.from_bytes(d[off:off + 4], "big")
            v, _ = self._dec(base + p, base)
            return v, off + ps
        if t == 0:
            t = 7 + d[off]
            off += 1
        size = ctrl & 31
        if size == 29:
            size = 29 + d[off]
            off += 1
        elif size == 30:
            size = 285 + int.from_bytes(d[off:off + 2], "big")
            off += 2
        elif size == 31:
            size = 65821 + int.from_bytes(d[off:off + 3], "big")
            off += 3
        if t == 2:
            return d[off:off + size].decode("utf-8", "replace"), off + size
        if t == 3:
            return struct.unpack(">d", d[off:off + 8])[0], off + 8
        if t == 15:
            return struct.unpack(">f", d[off:off + 4])[0], off + 4
        if t in (5, 6, 9, 10):
            return int.from_bytes(d[off:off + size], "big"), off + size
        if t == 8:
            return int.from_bytes(d[off:off + size], "big", signed=True), off + size
        if t == 7:
            m = {}
            for _ in range(size):
                k, off = self._dec(off, base)
                m[k], off = self._dec(off, base)
            return m, off
        if t == 11:
            a = []
            for _ in range(size):
                v, off = self._dec(off, base)
                a.append(v)
            return a, off
        if t == 14:
            return bool(size), off
        return d[off:off + size], off + size

    def _rec(self, node, bit):
        o = node * self.nb
        b = self.d[o:o + self.nb]
        if self.rec == 24:
            return int.from_bytes(b[3:6] if bit else b[0:3], "big")
        if self.rec == 28:
            return (((b[3] & 0x0F) << 24) | int.from_bytes(b[4:7], "big")) if bit else (((b[3] & 0xF0) << 20) | int.from_bytes(b[0:3], "big"))
        return int.from_bytes(b[4:8] if bit else b[0:4], "big")

    def get(self, ip):
        a = ipaddress.ip_address(ip)
        raw = a.packed
        node = 0
        if a.version == 4 and self.ipv == 6:
            if self._v4 is None:
                n = 0
                for _ in range(96):
                    if n >= self.nodes:
                        break
                    n = self._rec(n, 0)
                self._v4 = n
            node = self._v4
        for i in range(len(raw) * 8):
            if node >= self.nodes:
                break
            node = self._rec(node, (raw[i >> 3] >> (7 - (i & 7))) & 1)
        if node <= self.nodes:
            return None
        return self._dec(node - self.nodes - 16 + self.dstart, self.dstart)[0]


def web_geo():
    try:
        mt = os.path.getmtime(WEB_GEO)
    except OSError:
        WEB_GEO_R["r"] = None
        return None
    if WEB_GEO_R["r"] is None or WEB_GEO_R["mt"] != mt:
        try:
            with open(WEB_GEO, "rb") as f:
                WEB_GEO_R["r"], WEB_GEO_R["mt"] = Mmdb(f.read()), mt
        except (OSError, ValueError, KeyError):
            WEB_GEO_R["r"] = None
    return WEB_GEO_R["r"]


def web_cc(ip, rd):
    """Ländercode des Besuchers: 'LAN' für das Heimnetz, '??' wenn unbekannt."""
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return "??"
    if a.is_private or a.is_loopback or a.is_link_local:
        return "LAN"
    if rd is None:
        return "??"
    try:
        v = rd.get(ip) or {}
        c = (v.get("country") or {}).get("iso_code")
        return c if isinstance(c, str) and re.fullmatch(r"[A-Z]{2}", c) else "??"
    except (ValueError, IndexError, KeyError, struct.error):
        return "??"


def api_web_geo_install(req):
    import gzip
    web_need_enabled()
    data = None
    last = ""
    for back in (0, 1, 2):
        y, m = datetime.now().year, datetime.now().month - back
        while m < 1:
            y, m = y - 1, m + 12
        try:
            raw = su_get(f"https://download.db-ip.com/free/dbip-country-lite-{y}-{m:02d}.mmdb.gz", 30 * 1024 * 1024, 120)
            data = gzip.decompress(raw)
            break
        except (OSError, EOFError) as e:
            last = str(e)[:80]
    if data is None:
        raise ApiError("Der Download hat nicht geklappt: " + last)
    if len(data) > 120 * 1024 * 1024:
        raise ApiError("Die Datei ist ungewöhnlich groß. Es wurde nichts gespeichert.")
    try:
        r = Mmdb(data)
        probe = r.get("8.8.8.8") or {}
        if not (probe.get("country") or {}).get("iso_code"):
            raise ValueError("Probe")
    except (ValueError, KeyError, IndexError, struct.error):
        raise ApiError("Die geladene Datei ist keine gültige Länder-Datenbank. Es wurde nichts gespeichert.")
    os.makedirs(os.path.dirname(WEB_GEO), exist_ok=True)
    tmp = WEB_GEO + ".part"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, WEB_GEO)
    WEB_GEO_R["r"] = None
    audit(req.user, "Webseiten: Länder-Datenbank (DB-IP) geladen")
    return {"ok": True}


def api_web_stats(req):
    web_need_enabled()
    s = web_site(req.body.get("id"))
    path = f"{WEB_LOGS}/sp-{s['id']}.access.log"
    rd = web_geo()
    out = {"geo": rd is not None, "hours": [0] * 24, "days": [0] * 14, "today": 0, "visitors": 0, "errors": 0, "total": 0, "countries": [], "paths": [], "lines": []}
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 4 * 1024 * 1024))
            lines = f.read().decode("utf-8", "replace").splitlines()[-60000:]
    except OSError:
        return out
    now = datetime.now()
    today = now.date()
    ips_today, cc_hits, cc_ips, paths = set(), collections.Counter(), collections.defaultdict(set), collections.Counter()
    cache = {}
    for ln in lines:
        m = WEB_LOG_RE.match(ln)
        if not m:
            continue
        ip, dd, mon, yy, hh, meth, pth, code = m.groups()
        try:
            dt = datetime(int(yy), WEB_MONTHS[mon], int(dd), int(hh))
        except (KeyError, ValueError):
            continue
        days_ago = (today - dt.date()).days
        if not 0 <= days_ago < 14:
            continue
        out["days"][13 - days_ago] += 1
        out["total"] += 1
        hrs = int((now.replace(minute=0, second=0, microsecond=0) - dt).total_seconds() // 3600)
        if 0 <= hrs < 24:
            out["hours"][23 - hrs] += 1
        if ip not in cache:
            cache[ip] = web_cc(ip, rd)
        cc_hits[cache[ip]] += 1
        cc_ips[cache[ip]].add(ip)
        if days_ago == 0:
            out["today"] += 1
            ips_today.add(ip)
            if code[0] in "45":
                out["errors"] += 1
        if meth == "GET" and code[0] in "23" and not re.search(r"\.(css|js|png|jpe?g|gif|svg|ico|webp|woff2?|ttf|map|txt|xml|json)(\?|$)", pth, re.I):
            paths[pth.split("?")[0][:80]] += 1
    out["visitors"] = len(ips_today)
    out["countries"] = [{"cc": c, "hits": n, "visitors": len(cc_ips[c])} for c, n in cc_hits.most_common(40)]
    out["paths"] = [{"path": p, "hits": n} for p, n in paths.most_common(6)]
    out["lines"] = [x[:300] for x in lines[-25:]][::-1]
    return out


