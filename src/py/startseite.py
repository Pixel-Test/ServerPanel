# Datei: py/startseite.py
# Anordnung der Startseite: welche Kacheln und Karten wo erscheinen.

# ---------------------------------------------------------------- Anordnung der Startseite
LAYOUT_IDS = ["watch", "cpu", "ram", "hist", "net", "temp", "disk", "health", "pwr", "grid", "nas", "proc"]
LAYOUT_SIZES = (4, 6, 8, 12)                                          # Breite in Zwölfteln: ein Drittel, halb, zwei Drittel, ganz


def layout_get():
    with cfg_lock:
        l = CFG.get("layout") or {}
    order = [x for x in l.get("order", []) if x in LAYOUT_IDS]
    for i, x in enumerate(LAYOUT_IDS):                            # neue Bausteine kommen hinter ihren Vorgänger aus der Standard-Reihenfolge
        if x not in order:
            prev = next((p for p in reversed(LAYOUT_IDS[:i]) if p in order), None)
            order.insert(order.index(prev) + 1 if prev else 0, x)
    sizes = {k: v for k, v in (l.get("sizes") or {}).items() if k in LAYOUT_IDS and v in LAYOUT_SIZES}
    hidden = [x for x in l.get("hidden", []) if x in LAYOUT_IDS]
    if "grid" not in (l.get("order") or []) and "grid" not in hidden:            # die Karte Netzstabilität ist neu: sie erscheint erst, wenn du sie hinzufügst
        hidden.append("grid")
    if "nas" not in (l.get("order") or []) and "nas" not in hidden and not nas_cfg()["uuid"]:      # die Karte NAS-Speicher erscheint von selbst, sobald es ein NAS gibt
        hidden.append("nas")
    return {"order": order, "hidden": hidden, "sizes": sizes}


def api_layout_add(req):
    """Legt eine Karte (zum Beispiel die Netzstabilität) auf die Startseite."""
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


