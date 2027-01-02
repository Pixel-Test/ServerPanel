# Datei: py/startseite.py
# Anordnung der Startseite: welche Kacheln und Karten wo erscheinen.

# ---------------------------------------------------------------- Anordnung der Startseite
LAYOUT_IDS = ["watch", "disk", "perf", "pwr", "net", "temp", "nas", "proc"]
LAYOUT_OLD = {"cpu": "perf", "ram": "perf", "hist": "perf", "health": "disk"}   # Karten bis Release 2026110203
LAYOUT_SIZES = (4, 6, 8, 12)                                          # Breite in Zwölfteln: ein Drittel, halb, zwei Drittel, ganz


def layout_upgrade(l):
    """Macht aus einer Anordnung mit den alten Karten eine neue: Reihenfolge und Breiten beginnen beim neuen Standard,
    ausgeblendet bleibt eine Karte, wenn alles ausgeblendet war, was jetzt in ihr steckt."""
    order, hidden = l.get("order") or [], l.get("hidden") or []
    if not any(x in LAYOUT_OLD for x in list(order) + list(hidden)):
        return l
    gone = []
    for new in LAYOUT_IDS:
        parts = [o for o, n in LAYOUT_OLD.items() if n == new] + ([new] if new == "disk" else [])
        if all(x in hidden for x in (parts or [new])):
            gone.append(new)
    keep_nas = ["nas"] if "nas" in order else []                     # wer die NAS-Karte schon hatte, behält sie
    return {"order": [x for x in LAYOUT_IDS if x != "nas" or keep_nas], "hidden": gone, "sizes": {}}


def layout_get():
    with cfg_lock:
        l = layout_upgrade(CFG.get("layout") or {})
    order = [x for x in l.get("order", []) if x in LAYOUT_IDS]
    for i, x in enumerate(LAYOUT_IDS):                            # neue Bausteine kommen hinter ihren Vorgänger aus der Standard-Reihenfolge
        if x not in order:
            prev = next((p for p in reversed(LAYOUT_IDS[:i]) if p in order), None)
            order.insert(order.index(prev) + 1 if prev else 0, x)
    sizes = {k: v for k, v in (l.get("sizes") or {}).items() if k in LAYOUT_IDS and v in LAYOUT_SIZES}
    hidden = [x for x in l.get("hidden", []) if x in LAYOUT_IDS]
    if "nas" not in (l.get("order") or []) and "nas" not in hidden and not nas_cfg()["uuid"]:      # die Karte NAS-Speicher erscheint von selbst, sobald es ein NAS gibt
        hidden.append("nas")
    return {"order": order, "hidden": hidden, "sizes": sizes}


def api_layout_add(req):
    """Legt eine Karte auf die Startseite."""
    cid = str(req.body.get("id") or "")
    if cid not in LAYOUT_IDS:
        raise ApiError("Diese Karte gibt es nicht.")
    cur = layout_get()
    with cfg_lock:
        CFG["layout"] = {"order": cur["order"], "hidden": sorted(x for x in cur["hidden"] if x != cid), "sizes": cur["sizes"]}
        save_config()
    audit(req.user, f"Karte {cid} auf die Startseite gelegt")
    return {"ok": True, "layout": layout_get()}


def api_layout_save(req):
    b = req.body
    order, hidden, sizes = b.get("order", []), b.get("hidden", []), b.get("sizes") or {}
    if not isinstance(order, list) or not isinstance(hidden, list) or not isinstance(sizes, dict) or any(x not in LAYOUT_IDS for x in order + hidden) or len(set(order)) != len(order):
        raise ApiError("Ungültige Anordnung.")
    if any(k not in LAYOUT_IDS or v not in LAYOUT_SIZES for k, v in sizes.items()):
        raise ApiError("Ungültige Größe.")
    with cfg_lock:
        CFG["layout"] = {"order": order, "hidden": sorted(set(hidden)), "sizes": sizes}
        save_config()
    audit(req.user, "Startseite angepasst")
    return {"ok": True, "layout": layout_get()}


