# Datei: py/webserver.py
# Web-Server des ServerPanels: Routen (welche Adresse welche Funktion aufruft), Anfragen, Anmeldung,
# Berechtigungen, HTTPS und Betrieb.

# ================================================================ WEB-SERVER
def real_ip(handler):
    """Adresse des Besuchers. Hinter nginx oder dem Cloudflare-Tunnel (Verbindung kommt von 127.0.0.1) wird die vom Proxy gesetzte
    Adresse genommen, sonst immer die echte Gegenstelle: von außen lässt sich die Adresse so nicht fälschen."""
    peer = handler.client_address[0]
    if (peer[7:] if peer.startswith("::ffff:") else peer) not in ("127.0.0.1", "::1"):
        return peer
    cand = handler.headers.get("CF-Connecting-IP") or (handler.headers.get("X-Forwarded-For") or "").split(",")[-1]
    try:
        return str(ipaddress.ip_address(cand.strip()))
    except ValueError:
        return peer


class Req:
    def __init__(self, handler, parsed, body, sess):
        self.path, self.query, self.body = parsed.path, parse_qs(parsed.query), body
        self.sess = sess
        self.user = sess["user"] if sess else None
        self.ip = real_ip(handler)

    def q1(self, k):
        return (self.query.get(k) or [""])[0]


def api_me(req):
    if not req.sess:                                    # nicht angemeldet: kein Fehler, nur "niemand"
        return {"user": None}
    return {"user": req.user, "admin": req.sess["admin"], "host": system_info()["host"], "version": VERSION_FULL, "games": bool(req.sess["admin"] and gm_cfg()["enabled"]), "web": bool(req.sess["admin"] and web_cfg()["enabled"]), "hide": menu_hide()}


# (Methode, Pfad): (Funktion, Berechtigung)   user = jeder Angemeldete, admin = nur Administratoren
ROUTES = {
    ("GET", "/api/me"): (api_me, "user"),
    ("POST", "/api/sprache"): (api_sprache_set, "admin"),
    ("POST", "/api/ping/set"): (api_ping_set, "admin"),
    ("GET", "/api/nas"): (api_nas, "admin"),
    ("POST", "/api/nas/install"): (api_nas_install, "admin"),
    ("POST", "/api/nas/ports"): (api_nas_ports, "admin"),
    ("POST", "/api/nas/create"): (api_nas_create, "admin"),
    ("POST", "/api/nas/add"): (api_nas_add, "admin"),
    ("POST", "/api/nas/spin"): (api_nas_spin, "admin"),
    ("POST", "/api/nas/usage/scan"): (api_nas_usage_scan, "admin"),
    ("POST", "/api/nas/replace"): (api_nas_replace, "admin"),
    ("POST", "/api/nas/remove"): (api_nas_remove, "admin"),
    ("POST", "/api/nas/users/create"): (api_nas_user_create, "admin"),
    ("POST", "/api/nas/users/password"): (api_nas_user_password, "admin"),
    ("POST", "/api/nas/users/delete"): (api_nas_user_delete, "admin"),
    ("POST", "/api/nas/shares/save"): (api_nas_share_save, "admin"),
    ("POST", "/api/nas/shares/delete"): (api_nas_share_delete, "admin"),
    ("GET", "/api/watches"): (api_watches, "user"),
    ("GET", "/api/notify"): (api_notify, "admin"),
    ("POST", "/api/eco"): (api_eco_set, "admin"),
    ("GET", "/api/power/history"): (api_power_history, "user"),
    ("POST", "/api/power/history/reset"): (api_power_history_reset, "admin"),
    ("POST", "/api/notify/token"): (api_notify_token, "admin"),
    ("POST", "/api/notify/find"): (api_notify_find, "admin"),
    ("POST", "/api/notify/test"): (api_notify_test, "admin"),
    ("POST", "/api/notify/commands"): (api_notify_commands, "admin"),
    ("POST", "/api/notify/commands/run"): (api_notify_cmd_run, "admin"),
    ("POST", "/api/notify/save"): (api_notify_save, "admin"),
    ("POST", "/api/notify/forget"): (api_notify_forget, "admin"),
    ("POST", "/api/layout/save"): (api_layout_save, "admin"),
    ("POST", "/api/layout/add"): (api_layout_add, "admin"),
    ("GET", "/api/disks"): (api_disks, "admin"),
    ("GET", "/api/space"): (api_space, "admin"),
    ("GET", "/api/space/tree"): (api_space_tree, "admin"),
    ("POST", "/api/space/scan"): (api_space_scan, "admin"),
    ("GET", "/api/clone/targets"): (api_clone_targets, "admin"),
    ("POST", "/api/clone/plan"): (api_clone_plan, "admin"),
    ("GET", "/api/clone/help"): (api_clone_help, "admin"),
    ("POST", "/api/clone/start"): (api_clone_start, "admin"),
    ("POST", "/api/clone/repair"): (api_clone_repair, "admin"),
    ("GET", "/api/clone/status"): (api_clone_status, "admin"),
    ("POST", "/api/clone/cancel"): (api_clone_cancel, "admin"),
    ("POST", "/api/disks/check"): (api_disks_check, "admin"),
    ("POST", "/api/disks/schedule"): (api_disks_schedule, "admin"),
    ("POST", "/api/disks/protect"): (api_disks_protect, "admin"),
    ("POST", "/api/disks/trace"): (api_disks_trace, "admin"),
    ("POST", "/api/disks/test"): (api_disks_test, "admin"),
    ("POST", "/api/disks/install"): (api_disks_install, "admin"),
    ("POST", "/api/watches/save"): (api_watches_save, "admin"),
    ("POST", "/api/watches/test"): (api_watches_test, "admin"),
    ("GET", "/api/watches/listening"): (api_watches_listening, "admin"),
    ("GET", "/api/metrics"): (api_metrics, "user"),
    ("GET", "/api/users"): (api_users, "admin"),
    ("GET", "/api/users/sec"): (api_user_sec, "admin"),
    ("POST", "/api/users/policy"): (api_user_policy, "admin"),
    ("POST", "/api/users/key/add"): (api_user_key_add, "admin"),
    ("POST", "/api/users/key/del"): (api_user_key_del, "admin"),
    ("POST", "/api/users/panel"): (api_user_panel, "admin"),
    ("POST", "/api/panel/adminsonly"): (api_panel_admins_only, "admin"),
    ("POST", "/api/groups/members"): (api_group_members, "admin"),
    ("GET", "/api/sessions"): (api_sessions, "admin"),
    ("POST", "/api/sessions/end"): (api_session_end, "admin"),
    ("POST", "/api/users/create"): (api_user_create, "admin"),
    ("POST", "/api/users/password"): (api_user_password, "admin"),
    ("POST", "/api/users/sudo"): (api_user_sudo, "admin"),
    ("POST", "/api/users/lock"): (api_user_lock, "admin"),
    ("POST", "/api/users/delete"): (api_user_delete, "admin"),
    ("POST", "/api/users/groups"): (api_user_groups, "admin"),
    ("POST", "/api/groups/create"): (api_group_create, "admin"),
    ("POST", "/api/groups/delete"): (api_group_delete, "admin"),
    ("GET", "/api/fs/list"): (api_fs_list, "admin"),
    ("POST", "/api/fs/set"): (api_fs_set, "admin"),
    ("GET", "/api/services"): (api_services, "admin"),
    ("POST", "/api/services/action"): (api_service_action, "admin"),
    ("GET", "/api/services/log"): (api_service_log, "admin"),
    ("POST", "/api/system/power"): (api_power, "admin"),
    ("GET", "/api/fanctl"): (api_fanctl, "admin"),
    ("POST", "/api/fanctl/set"): (api_fanctl_set, "admin"),
    ("POST", "/api/fanctl/calibrate"): (api_fanctl_calibrate, "admin"),
    ("POST", "/api/fanctl/reset"): (api_fanctl_reset, "admin"),
    ("POST", "/api/fanctl/driver"): (api_fanctl_driver, "admin"),
    ("POST", "/api/settings/full/export"): (api_full_export, "admin"),
    ("POST", "/api/settings/full/import"): (api_full_import, "admin"),
    ("GET", "/api/settings/export"): (api_settings_export, "admin"),
    ("POST", "/api/settings/import"): (api_settings_import, "admin"),
    ("GET", "/api/selfupdate"): (api_selfupdate, "admin"),
    ("POST", "/api/selfupdate/set"): (api_selfupdate_set, "admin"),
    ("POST", "/api/selfupdate/check"): (api_selfupdate_check, "admin"),
    ("POST", "/api/selfupdate/install"): (api_selfupdate_install, "admin"),
    ("POST", "/api/selfupdate/rollback"): (api_selfupdate_rollback, "admin"),
    ("GET", "/api/net"): (api_net, "admin"),
    ("GET", "/api/net/ports"): (api_net_ports, "admin"),
    ("GET", "/api/nb"): (api_nb, "admin"),
    ("POST", "/api/nb/install"): (api_nb_install, "admin"),
    ("POST", "/api/nb/up"): (api_nb_up, "admin"),
    ("POST", "/api/nb/login"): (api_nb_login, "admin"),
    ("POST", "/api/nb/login/cancel"): (api_nb_login_cancel, "admin"),
    ("POST", "/api/nb/down"): (api_nb_down, "admin"),
    ("POST", "/api/nb/remove"): (api_nb_remove, "admin"),
    ("POST", "/api/net/check"): (api_net_check, "admin"),
    ("POST", "/api/net/tool"): (api_net_tool, "admin"),
    ("POST", "/api/net/hostname"): (api_net_hostname, "admin"),
    ("POST", "/api/net/ip"): (api_net_ip, "admin"),
    ("POST", "/api/net/confirm"): (api_net_confirm, "admin"),
    ("GET", "/api/fw"): (api_fw, "admin"),
    ("POST", "/api/fw/save"): (api_fw_save, "admin"),
    ("POST", "/api/fw/confirm"): (api_fw_confirm, "admin"),
    ("POST", "/api/fw/revert"): (api_fw_revert, "admin"),
    ("POST", "/api/fw/install"): (api_fw_install, "admin"),
    ("POST", "/api/net/revert"): (api_net_revert, "admin"),
    ("POST", "/api/net/wol"): (api_net_wol, "admin"),
    ("POST", "/api/net/ethtool"): (api_net_ethtool, "admin"),
    ("GET", "/api/games"): (api_games, "admin"),
    ("POST", "/api/games/set"): (api_games_set, "admin"),
    ("GET", "/api/web"): (api_web, "admin"),
    ("POST", "/api/web/set"): (api_web_set, "admin"),
    ("POST", "/api/web/install"): (api_web_install, "admin"),
    ("POST", "/api/web/site_save"): (api_web_site_save, "admin"),
    ("POST", "/api/web/site_delete"): (api_web_site_delete, "admin"),
    ("POST", "/api/web/https"): (api_web_https, "admin"),
    ("POST", "/api/web/https_off"): (api_web_https_off, "admin"),
    ("POST", "/api/web/firewall"): (api_web_firewall, "admin"),
    ("POST", "/api/web/files"): (api_web_files, "admin"),
    ("POST", "/api/web/file_get"): (api_web_file_get, "admin"),
    ("POST", "/api/web/file_put"): (api_web_file_put, "admin"),
    ("POST", "/api/web/file_delete"): (api_web_file_delete, "admin"),
    ("POST", "/api/web/upload"): (api_web_upload, "admin"),
    ("POST", "/api/web/dl_token"): (api_web_dl_token, "admin"),
    ("POST", "/api/web/deploy"): (api_web_deploy, "admin"),
    ("POST", "/api/web/log"): (api_web_log, "admin"),
    ("POST", "/api/web/stats"): (api_web_stats, "admin"),
    ("POST", "/api/web/geo_install"): (api_web_geo_install, "admin"),
    ("POST", "/api/web/cf_connect"): (api_web_cf_connect, "admin"),
    ("POST", "/api/web/cf_token"): (api_web_cf_token, "admin"),
    ("POST", "/api/web/cf_zones"): (api_web_cf_zones, "admin"),
    ("POST", "/api/web/rollback"): (api_web_rollback, "admin"),
    ("POST", "/api/web/tunnel_install"): (api_web_tunnel_install, "admin"),
    ("POST", "/api/web/tunnel_token"): (api_web_tunnel_token, "admin"),
    ("POST", "/api/web/quick"): (api_web_quick, "admin"),
    ("POST", "/api/web/konto_add"): (api_web_konto_add, "admin"),
    ("POST", "/api/web/konto_del"): (api_web_konto_del, "admin"),
    ("POST", "/api/web/dns_connect"): (api_web_dns_connect, "admin"),
    ("POST", "/api/web/dns_sync"): (api_web_dns_sync, "admin"),
    ("POST", "/api/web/tunnel_ext"): (api_web_tunnel_ext, "admin"),
    ("POST", "/api/web/tunnel_log"): (api_web_tunnel_log, "admin"),
    ("POST", "/api/games/install"): (api_games_install, "admin"),
    ("POST", "/api/games/versions"): (api_games_versions, "admin"),
    ("POST", "/api/games/create"): (api_games_create, "admin"),
    ("POST", "/api/games/inspect"): (api_games_inspect, "admin"),
    ("POST", "/api/games/import"): (api_games_import, "admin"),
    ("POST", "/api/games/upload"): (api_games_upload, "admin"),
    ("POST", "/api/games/action"): (api_games_action, "admin"),
    ("POST", "/api/games/cmd"): (api_games_cmd, "admin"),
    ("GET", "/api/games/log"): (api_games_log, "admin"),
    ("POST", "/api/games/props"): (api_games_props, "admin"),
    ("POST", "/api/games/files"): (api_games_files, "admin"),
    ("POST", "/api/games/plugins"): (api_games_plugins, "admin"),
    ("POST", "/api/games/plugin_add"): (api_games_plugin_add, "admin"),
    ("POST", "/api/games/fs"): (api_games_fs, "admin"),
    ("POST", "/api/games/motd"): (api_games_motd, "admin"),
    ("POST", "/api/games/icon"): (api_games_icon, "admin"),
    ("POST", "/api/games/zip_token"): (api_games_zip_token, "admin"),
    ("POST", "/api/games/plugin_check"): (api_games_plugin_check, "admin"),
    ("POST", "/api/games/plugin_update"): (api_games_plugin_update, "admin"),
    ("POST", "/api/games/plugin_replace"): (api_games_plugin_replace, "admin"),
    ("POST", "/api/games/players"): (api_games_players, "admin"),
    ("POST", "/api/games/backup"): (api_games_backup, "admin"),
    ("POST", "/api/games/edit"): (api_games_edit, "admin"),
    ("POST", "/api/games/update"): (api_games_update, "admin"),
    ("POST", "/api/games/delete"): (api_games_delete, "admin"),
    ("POST", "/api/menu/set"): (api_menu_set, "admin"),
    ("GET", "/api/updates"): (api_updates, "admin"),
    ("POST", "/api/updates/check"): (api_updates_check, "admin"),
    ("POST", "/api/updates/install"): (api_updates_install, "admin"),
    ("POST", "/api/updates/set"): (api_updates_set, "admin"),
    ("GET", "/api/server"): (api_server_info, "admin"),
    ("GET", "/api/server/verlauf"): (api_verlauf, "admin"),
    ("GET", "/api/disks/new"): (api_disks_new, "admin"),
    ("POST", "/api/disks/setup"): (api_disk_setup, "admin"),
    ("GET", "/api/disks/power"): (api_disks_power, "admin"),
    ("POST", "/api/disks/power"): (api_disks_power_set, "admin"),
    ("GET", "/api/backup/status"): (api_backup_status, "admin"),
    ("POST", "/api/backup/config"): (api_backup_config, "admin"),
    ("POST", "/api/backup/auto"): (api_backup_auto, "admin"),
    ("POST", "/api/backup/run"): (api_backup_run, "admin"),
    ("GET", "/api/backup/check"): (api_backup_check, "admin"),
    ("GET", "/api/backup/browse"): (api_backup_browse, "admin"),
    ("POST", "/api/backup/restore"): (api_backup_restore, "admin"),
    ("GET", "/api/restore/scan"): (api_restore_scan, "admin"),
    ("POST", "/api/restore/system"): (api_restore_system, "admin"),
    ("POST", "/api/backup/delete"): (api_backup_delete, "admin"),
    ("POST", "/api/backup/selftest"): (api_backup_selftest, "admin"),
    ("GET", "/api/cloud/status"): (api_cloud_status, "admin"),
    ("POST", "/api/cloud/install"): (api_cloud_install, "admin"),
    ("POST", "/api/cloud/connect"): (api_cloud_connect, "admin"),
    ("POST", "/api/cloud/disconnect"): (api_cloud_disconnect, "admin"),
    ("POST", "/api/cloud/settings"): (api_cloud_settings, "admin"),
    ("POST", "/api/cloud/run"): (api_cloud_run, "admin"),
    ("POST", "/api/cloud/cancel"): (api_cloud_cancel, "admin"),
    ("GET", "/api/cloud/versions"): (api_cloud_versions, "admin"),
    ("GET", "/api/cloud/browse"): (api_cloud_browse, "admin"),
    ("POST", "/api/cloud/restore"): (api_cloud_restore, "admin"),
    ("GET", "/api/restore/cloud/info"): (api_restore_cloud_info, "admin"),
    ("POST", "/api/restore/cloud/system"): (api_restore_cloud_system, "admin"),
}

COOKIE = "sp_session"
TLS_ON = False


class Handler(BaseHTTPRequestHandler):
    server_version = "ServerPanel"
    protocol_version = "HTTP/1.1"
    timeout = 60                                  # träge/hängende Verbindungen werden getrennt

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json", extra=None):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if ctype == "text/html":                          # die Seite darf nichts von fremden Servern laden und nirgends eingebettet werden
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
                             "connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        for k, v in (extra or []):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _json(self, code, obj, extra=None):
        if isinstance(obj, dict) and isinstance(obj.get("error"), str):          # Fehlertexte kommen auf Deutsch aus dem Programm und werden hier in die gewählte Sprache gebracht
            obj = {**obj, "error": tr(obj["error"])}
        self._send(code, json.dumps(obj, default=str), extra=extra)

    def _session(self):
        c = SimpleCookie(self.headers.get("Cookie", ""))
        tok = c[COOKIE].value if COOKIE in c else None
        return tok, get_session(tok)

    def _handle(self, method):
        u = urlparse(self.path)
        try:
            if method == "GET" and u.path == "/":
                return self._send(200, PAGE, "text/html")
            if method == "GET" and u.path == "/api/sprache":
                return self._json(200, api_sprache(u))
            if method == "GET" and u.path == "/favicon.ico":
                return self._send(204, b"")
            if method == "GET" and u.path == "/api/games/zip":
                return gm_zip_http(self, u)
            if method == "GET" and u.path == "/api/web/download":
                return web_dl_http(self, u)
            if not u.path.startswith("/api/"):
                return self._json(404, {"error": "Nicht gefunden"})

            body = {}
            if method == "POST":
                if self.headers.get("Transfer-Encoding"):
                    self.close_connection = True
                    return self._json(411, {"error": "Anfrage ohne Längenangabe."})
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    n = -1
                if n < 0 or n > 1_000_000:
                    self.close_connection = True
                    return self._json(413, {"error": "Anfrage zu groß oder ungültig."})
                raw = self.rfile.read(n) if n else b""          # immer zuerst lesen, damit die Verbindung sauber bleibt
                if self.headers.get("X-Panel") != "1":
                    return self._json(403, {"error": "Anfrage abgelehnt."})
                try:
                    body = json.loads(raw) if raw else {}
                except ValueError:
                    return self._json(400, {"error": "Ungültige Anfrage."})
                if not isinstance(body, dict):
                    return self._json(400, {"error": "Ungültige Anfrage."})

            ip = real_ip(self)
            if method == "POST" and u.path == "/api/login":
                wait, mark = login_reserve(ip)
                if wait:
                    return self._json(429, {"error": f"Zu viele Fehlversuche. Bitte in {wait} Sekunden noch einmal versuchen.", "wait": wait})
                name, pw = str(body.get("user", "")).strip(), str(body.get("password", ""))
                if check_login(name, pw):
                    login_release(ip, mark)
                    tok = new_session(name, ip)
                    audit(name, f"Angemeldet von {ip}")
                    notify("login_ok", f"🔑 {name} hat sich von {ip} am ServerPanel angemeldet.")
                    ck = f"{COOKIE}={tok}; HttpOnly; SameSite=Strict; Path=/; Max-Age={SESSION_SECONDS}" + ("; Secure" if TLS_ON else "")
                    return self._json(200, {"ok": True, "admin": is_admin(name)}, [("Set-Cookie", ck)])
                time.sleep(0.8)
                audit("?", f"Fehlgeschlagene Anmeldung für '{name[:32]}' von {ip}: " + login_check(name, pw)[1][:200])
                if len([t for t in _fails[ip] if time.time() - t < 600]) >= 3:
                    notify("login_fail", f"⚠️ Mehrere falsche Anmeldungen am ServerPanel (zuletzt für „{name[:32]}“) von {ip}.", key="lf" + ip, min_gap=600)
                return self._json(401, {"error": "Benutzername oder Passwort stimmt nicht. Es gelten Name und Passwort eines Linux-Benutzers dieses Servers. Fehlersuche auf dem Server: sudo python3 /usr/local/bin/serverpanel anmeldecheck BENUTZER"})
            if method == "POST" and u.path == "/api/logout":
                tok, _ = self._session()
                with _sess_lock:
                    SESSIONS.pop(tok, None)
                return self._json(200, {"ok": True}, [("Set-Cookie", f"{COOKIE}=; HttpOnly; Path=/; Max-Age=0")])

            route = ROUTES.get((method, u.path))
            if not route:
                return self._json(404, {"error": "Nicht gefunden"})
            _, sess = self._session()
            if u.path == "/api/me":
                return self._json(200, api_me(Req(self, u, body, sess)))
            if not sess:
                return self._json(401, {"error": "Bitte anmelden."})
            fn, perm = route
            if perm == "admin" and not sess["admin"]:
                return self._json(403, {"error": "Dafür brauchst du Administrator-Rechte."})
            return self._json(200, fn(Req(self, u, body, sess)))
        except ApiError as e:
            return self._json(e.code, {"error": e.msg})
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as e:
            audit("system", f"Interner Fehler bei {u.path}: {type(e).__name__}: {e}")
            return self._json(500, {"error": "Interner Fehler. Details stehen im Protokoll."})

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], OSError):        # abgebrochene Verbindungen und missglückte HTTPS-Begrüßungen sind normal
            super().handle_error(request, client_address)


def serve():
    global SAMPLER, TLS_ON, METER
    os.environ["PATH"] = ":".join(dict.fromkeys([p for p in os.environ.get("PATH", "").split(":") if p] + ["/usr/local/sbin", "/usr/sbin", "/sbin", "/usr/local/bin", "/usr/bin", "/bin"]))   # Programme wie hdparm, sfdisk, grub-install liegen in sbin
    init_config()
    METER = PowerMeter()
    METER.start()
    if eco_on():                                      # nach einem Neustart sind die Energie-Einstellungen des Kernels wieder zurückgesetzt
        threading.Thread(target=eco_apply, args=(True,), daemon=True).start()
    threading.Thread(target=apply_spindown, daemon=True).start()
    threading.Thread(target=nas_watcher, daemon=True).start()
    threading.Thread(target=updates_watcher, daemon=True).start()
    threading.Thread(target=selfupdate_watcher, daemon=True).start()
    threading.Thread(target=gm_watcher, daemon=True).start()
    threading.Thread(target=fw_boot, daemon=True).start()
    signal.signal(signal.SIGTERM, _fc_exit)                    # beim Beenden bekommt das Mainboard die Lüfter zurück
    atexit.register(FANCTL.release)
    threading.Thread(target=fanctl_loop, daemon=True).start()
    PING.start()
    nas_usage_load()
    threading.Thread(target=nas_startup, daemon=True).start()                                    # einmal nach dem Start (die Platten laufen dann ohnehin)
    threading.Thread(target=smart_sleeper, daemon=True).start()
    health_load()
    threading.Thread(target=health_poller, daemon=True).start()
    threading.Thread(target=protect_backup_apply, daemon=True).start()
    SAMPLER = Sampler()
    SAMPLER.sample()
    SAMPLER.start()
    threading.Thread(target=scheduler, daemon=True).start()
    cloud_load()
    threading.Thread(target=cloud_scheduler, daemon=True).start()
    threading.Thread(target=watcher, daemon=True).start()
    threading.Thread(target=tg_poller, daemon=True).start()
    srv = Server(("0.0.0.0", PORT), Handler)
    crt, key = os.path.join(DATA, "tls.crt"), os.path.join(DATA, "tls.key")
    if os.path.exists(crt) and os.path.exists(key):
        import ssl
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(crt, key)
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True, do_handshake_on_connect=False)   # die Begrüßung läuft im eigenen Faden: ein stummer Besucher hält sonst alle auf
        TLS_ON = True
    load_log()
    audit("system", f"ServerPanel {VERSION_FULL} gestartet auf Port {PORT}" + (" (HTTPS)" if TLS_ON else ""))
    print(tr(f"ServerPanel {VERSION_FULL} läuft auf Port {PORT}"), flush=True)
    threading.Thread(target=web_front_sync, daemon=True).start()
    threading.Thread(target=wk_dns_loop, daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


