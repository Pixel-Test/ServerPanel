# Datei: py/spiele/downloads.py
# Spiele-Server: Serverprogramme (Vanilla, Paper, Fabric …) und Versionen von den offiziellen Seiten
# abfragen und laden.

# ---------------------------------------------------------------- Downloads von den offiziellen Seiten
def gm_http(url, limit=GM_MAX_JAR):
    return su_get(url, limit, 120)


def gm_json(url):
    try:
        return json.loads(gm_http(url, 20 * 1024 * 1024).decode("utf-8", "replace"))
    except ValueError:
        raise OSError("Unerwartete Antwort von " + url.split("/")[2])


def gm_versions(kind):
    """Verfügbare Minecraft-Versionen, neueste zuerst."""
    if kind == "paper":
        try:
            v = gm_json("https://api.papermc.io/v2/projects/paper")["versions"]
        except (OSError, KeyError):
            d = gm_json("https://fill.papermc.io/v3/projects/paper")
            v = [x for grp in d.get("versions", {}).values() for x in grp] if isinstance(d.get("versions"), dict) else []
        out = [x for x in v if re.fullmatch(r"\d+\.\d+(\.\d+)?", x)]
        return sorted(out, key=lambda s_: [int(p) for p in s_.split(".")], reverse=True)
    if kind == "purpur":
        v = gm_json("https://api.purpurmc.org/v2/purpur")["versions"]
        return sorted([x for x in v if re.fullmatch(r"\d+\.\d+(\.\d+)?", x)], key=lambda s_: [int(p) for p in s_.split(".")], reverse=True)
    if kind == "vanilla":
        return [x["id"] for x in gm_json("https://launchermeta.mojang.com/mc/game/version_manifest_v2.json")["versions"] if x.get("type") == "release"]
    if kind == "fabric":
        return [x["version"] for x in gm_json("https://meta.fabricmc.net/v2/versions/game") if x.get("stable")]
    raise ApiError("Diese Art gibt es nicht.")


def gm_resolve(kind, version):
    """Wo liegt die Server-Datei? -> {url, hash_kind, hash}"""
    if not GM_VER_RE.match(version or ""):
        raise ApiError("Ungültige Version.")
    if kind == "paper":
        try:
            bl = gm_json(f"https://api.papermc.io/v2/projects/paper/versions/{version}/builds")["builds"]
            b = next((x for x in reversed(bl) if x.get("channel") == "default"), bl[-1])
            name = b["downloads"]["application"]["name"]
            return {"url": f"https://api.papermc.io/v2/projects/paper/versions/{version}/builds/{b['build']}/downloads/{name}", "hash_kind": "sha256", "hash": b["downloads"]["application"].get("sha256", "")}
        except (OSError, KeyError, IndexError):
            d = gm_json(f"https://fill.papermc.io/v3/projects/paper/versions/{version}/builds/latest")
            dl = next((v for k, v in (d.get("downloads") or {}).items() if k.startswith("server") and isinstance(v, dict) and v.get("url")), None)
            if not dl:
                raise ApiError("Für diese Paper-Version gibt es keine Server-Datei.")
            return {"url": dl["url"], "hash_kind": "sha256", "hash": (dl.get("checksums") or {}).get("sha256", "")}
    if kind == "purpur":
        d = gm_json(f"https://api.purpurmc.org/v2/purpur/{version}")
        build = (d.get("builds") or {}).get("latest")
        if not build:
            raise ApiError("Für diese Purpur-Version gibt es keine Server-Datei.")
        md5 = ""
        try:
            md5 = gm_json(f"https://api.purpurmc.org/v2/purpur/{version}/{build}").get("md5", "")
        except OSError:
            pass
        return {"url": f"https://api.purpurmc.org/v2/purpur/{version}/{build}/download", "hash_kind": "md5", "hash": md5}
    if kind == "vanilla":
        man = gm_json("https://launchermeta.mojang.com/mc/game/version_manifest_v2.json")["versions"]
        ent = next((x for x in man if x["id"] == version), None)
        if not ent:
            raise ApiError("Diese Vanilla-Version gibt es nicht.")
        dl = gm_json(ent["url"]).get("downloads", {}).get("server")
        if not dl:
            raise ApiError("Für diese Version gibt es keine Server-Datei.")
        return {"url": dl["url"], "hash_kind": "sha1", "hash": dl.get("sha1", "")}
    if kind == "fabric":
        loader = next((x["version"] for x in gm_json("https://meta.fabricmc.net/v2/versions/loader") if x.get("stable")), None)
        inst = next((x["version"] for x in gm_json("https://meta.fabricmc.net/v2/versions/installer") if x.get("stable")), None)
        if not loader or not inst:
            raise ApiError("Fabric ist gerade nicht erreichbar.")
        return {"url": f"https://meta.fabricmc.net/v2/versions/loader/{version}/{loader}/{inst}/server/jar", "hash_kind": "", "hash": ""}
    raise ApiError("Diese Art gibt es nicht.")


def gm_download_jar(kind, version, dest):
    """Lädt die Server-Datei und prüft sie. Schreibt erst in eine Zwischendatei."""
    info = gm_resolve(kind, version)
    try:
        data = gm_http(info["url"])
    except OSError as e:
        raise ApiError("Der Download hat nicht geklappt: " + str(e)[:120])
    if len(data) < 500_000 or data[:2] != b"PK":
        raise ApiError("Die heruntergeladene Datei ist keine gültige Server-Datei.")
    if info["hash"]:
        got = hashlib.new(info["hash_kind"], data).hexdigest()
        if got.lower() != info["hash"].lower():
            raise ApiError("Die Prüfsumme der heruntergeladenen Datei stimmt nicht. Es wurde nichts gespeichert.")
    tmp = dest + ".part"
    with gm_open_new(os.path.dirname(dest), tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, dest)
    return hashlib.sha256(data).hexdigest()


