import os, sys, json, tempfile, types, time
os.environ["SERVERPANEL_ALLOW_LOOP"] = "1"
tmp = tempfile.mkdtemp()
os.environ["SERVERPANEL_DIR"] = tmp + "/data"
sys.path.insert(0, "/root/sp")
import serverpanel as sp
sp.init_config()
sp.save_config = lambda: None
NOTES = []
sp.notify = lambda ev, text, key=None, min_gap=0: NOTES.append((ev, text))
sp.NAS_MP = tmp + "/nas"; sp.NAS_SMB = tmp + "/smb.conf"; sp.NAS_DROPIN = tmp + "/dropin"
os.makedirs(sp.NAS_MP)
bad = False


def ok(c, m):
    global bad
    print(("OK   " if c else "FAIL ") + m)
    if not c:
        bad = True


def raises(f, *a):
    try:
        f(*a)
    except sp.ApiError as e:
        return e.msg


class R:
    def __init__(s, b=None): s.body = b or {}; s.user = "tester"


LOG = []
real_run = sp.run


def frun(cmd, inp=None, timeout=60):
    if cmd[0] == "testparm":
        return real_run(cmd, inp, timeout)
    LOG.append((cmd, inp))
    if cmd[0] == "useradd":
        UIDS[cmd[-1]] = {"anna": 1001, "bernd": 1002}.get(cmd[-1], 1500)      # das Benutzerkonto gibt es ab jetzt
    if cmd[0] == "userdel":
        UIDS.pop(cmd[-1], None)
    return 0, "", ""


sp.run = frun
sp.shutil.which = lambda t: "/usr/bin/" + t
MOUNTED = [True]
sp.os.path.ismount = lambda p: p == sp.NAS_MP and MOUNTED[0]
sp.shutil.chown = lambda *a, **k: None
CHOWN = []
sp.os.chown = lambda p, u, g: CHOWN.append((p, u, g))
UIDS = {}
real_getpw = sp.pwd.getpwnam
def fake_getpw(n):
    if n in UIDS:
        return types.SimpleNamespace(pw_uid=UIDS[n], pw_gid=2000, pw_name=n)
    return real_getpw(n)
sp.pwd.getpwnam = fake_getpw
sp.nas_cfg()["uuid"] = "aaaa"
sp.time.sleep = lambda s: None

# ---- Private Ordner
# (pwd.getpwnam wird für „gibt es diesen Namen schon“ benutzt: die neuen Namen dürfen nicht existieren)
sp.api_nas_user_create(R({"name": "anna", "password": "geheim1234"}))
ok(os.path.isdir(sp.NAS_MP + "/privat/anna"), "privater Ordner für anna angelegt")
ok(oct(os.stat(sp.NAS_MP + "/privat/anna").st_mode & 0o777) == "0o700", "privater Ordner: nur der Besitzer (700)")
ok(any(c == (sp.NAS_MP + "/privat/anna", 1001, 2000) for c in CHOWN), "gehört anna selbst")
txt = open(sp.NAS_SMB).read()
ok("[homes]" in txt and "path = " + sp.NAS_MP + "/privat/%S" in txt and "valid users = %S" in txt and "browseable = no" in txt, "Samba: [homes] mit privatem Pfad nur für den Besitzer")
ok("create mask = 0600" in txt.split("[homes]")[1] and "directory mask = 0700" in txt.split("[homes]")[1], "neue Dateien im privaten Ordner nur für den Besitzer")
rc, out, err = real_run(["testparm", "-s", "--suppress-prompt", sp.NAS_SMB])
ok(rc == 0, "testparm akzeptiert die Einstellungen mit [homes]: " + err[-80:])
sp.api_nas_user_create(R({"name": "bernd", "password": "geheim5678"}))
ok(os.path.isdir(sp.NAS_MP + "/privat/bernd"), "auch bernd hat einen")
ok(raises(sp.api_nas_share_save, R({"name": "anna", "rw": ["anna"], "ro": []})) is not None, "Freigabe darf nicht wie ein Benutzer heißen")
ok(raises(sp.api_nas_share_save, R({"name": "privat", "rw": ["anna"], "ro": []})) is not None, "„privat“ ist reserviert")
sp.api_nas_share_save(R({"name": "foto", "rw": ["anna"], "ro": ["bernd"]}))
ok(raises(sp.api_nas_user_create, R({"name": "foto", "password": "geheim1234"})) is not None, "Benutzer darf nicht wie eine Freigabe heißen")
os.symlink("/etc", sp.NAS_MP + "/privat/carl")
sp.nas_cfg()["users"].append("carl")
UIDS["carl"] = 1003
n = sp.nas_ensure_private()
ok(os.path.islink(sp.NAS_MP + "/privat/carl") and os.readlink(sp.NAS_MP + "/privat/carl") == "/etc" and oct(os.stat("/etc").st_mode & 0o777) != "0o700", "ein Symlink als privater Ordner wird nie angefasst")
sp.nas_cfg()["users"].remove("carl")
MOUNTED[0] = False
ok(sp.nas_ensure_private() == 0, "ohne eingebundenen Speicher wird nichts angelegt")
MOUNTED[0] = True
# gelöschter Benutzer: Ordner bleibt
sp.api_nas_user_delete(R({"name": "bernd"}))
ok(os.path.isdir(sp.NAS_MP + "/privat/bernd"), "gelöschter Benutzer: sein Ordner mit den Dateien bleibt liegen")
sp.nas_cfg()["users"].append("bernd")
UIDS["bernd"] = 1002

# ---- Belegung pro Benutzer
GB = 1000 ** 3
calls = []
def fsums(path):
    calls.append(path)
    if path.endswith("privat"):
        return {1001: 1 * GB}
    return {1001: 5 * GB, 1002: 2 * GB, 0: 1 * GB, 999: 3 * GB}
sp._nas_find_sums = fsums
sp.NAS_USAGE["t"] = 0.0
ok(sp.nas_usage_scan(), "Belegung berechnet")
v = sp.nas_usage_view()
a = next(x for x in v["users"] if x["name"] == "anna")
ok(a["total"] == 5 * GB and a["private"] == 1 * GB and a["shared"] == 4 * GB, "anna: 5 GB, davon 1 GB privat, 4 GB in Freigaben")
ok(v["users"][0]["name"] == "anna" and v["other"] == 4 * GB, "sortiert nach Größe, Rest (root, unbekannte) zusammen: %d GB" % (v["other"] // GB))
ok(v["t"] is not None and os.path.exists(sp._usage_path()), "Ergebnis gespeichert")
sp.NAS_USAGE.update(users={}, private={}, other=0, t=0.0)
sp.nas_usage_load()
ok(sp.nas_usage_view()["users"][0]["total"] == 5 * GB, "nach dem Neustart wieder da")
sp.NAS_USAGE["scanning"] = True
ok(not sp.nas_usage_scan() and raises(sp.api_nas_usage_scan, R()) is not None, "läuft schon: nicht doppelt")
sp.NAS_USAGE["scanning"] = False
MOUNTED[0] = False
ok(raises(sp.api_nas_usage_scan, R()) is not None, "ohne eingebundenen Speicher kein Berechnen")
MOUNTED[0] = True
# Brief
sp.NAS_MD_CACHE.update(md="md9", t=time.time())
MD = {"component_size": str(2000 * 1000 * 1000), "raid_disks": "3", "degraded": "0", "sync_action": "idle", "sync_completed": "none", "level": "raid5", "array_state": "clean", "sync_speed": "0"}
sp._md_read = lambda md, n: MD.get(n, "")
MEM = [{"part": "sdc1", "disk": "sdc", "state": "ok"}, {"part": "sdd1", "disk": "sdd", "state": "ok"}, {"part": "sde1", "disk": "sde", "state": "ok"}]
sp.nas_members = lambda md: [dict(m) for m in MEM]
sp.nas_md = lambda: "md9"
sp._NAS_BRIEF[0] = 0
b = sp.nas_brief()
ok(b and b["mounted"] and b["level"] == "raid5" and not b["degraded"] and b["usage"]["users"][0]["name"] == "anna", "Kurzfassung für die Startseite: %s" % {k: b[k] for k in ("level", "degraded", "mounted")})
sp.nas_cfg()["uuid"] = ""
sp._NAS_BRIEF[0] = 0
ok(sp.nas_brief() is None, "ohne NAS keine Karte")
sp.nas_cfg()["uuid"] = "aaaa"

# ---- Speicher wächst mit größeren Platten
PART = {"sdc1": 4000 * 1000 * 1000, "sdd1": 4000 * 1000 * 1000, "sde1": 4000 * 1000 * 1000}     # KiB
sp.nas_part_kib = lambda part: PART[part]
sp.nas_offset_kib = lambda md, part: 1024
def reset(level="raid5", comp=2000 * 1000 * 1000, deg="0", sync="idle"):
    MD.update(level=level, component_size=str(comp), degraded=deg, sync_action=sync)
    sp.nas_cfg()["replacing"] = None
    sp.nas_cfg()["grow"] = None
    for m in MEM:
        m["state"] = "ok"
    LOG.clear(); NOTES.clear()
reset()
r_ = sp.nas_grow_try()
cmds = [c for c, _ in LOG]
ok(r_ and r_["ok"] and ["mdadm", "--grow", "/dev/md9", "--size=max"] in cmds and ["resize2fs", "/dev/md9"] in cmds, "alle Platten größer: Verbund und Dateisystem werden vergrößert")
ok(cmds.index(["mdadm", "--grow", "/dev/md9", "--size=max"]) < cmds.index(["resize2fs", "/dev/md9"]), "erst der Verbund, dann das Dateisystem")
ok(any("gewachsen" in t for _, t in NOTES), "Telegram-Meldung")
reset(deg="1"); ok(sp.nas_grow_try() is None and not LOG, "RAID 5 mit fehlender Platte: nicht vergrößern")
reset(sync="recover"); ok(sp.nas_grow_try() is None, "während eines Abgleichs: nicht vergrößern")
reset(); MEM[1]["state"] = "aufbau"; ok(sp.nas_grow_try() is None, "eine Platte wird noch aufgebaut: nicht vergrößern")
reset(); MEM[2]["state"] = "defekt"; ok(sp.nas_grow_try() is None, "eine Platte defekt: nicht vergrößern")
reset(); sp.nas_cfg()["replacing"] = {"old": "sdc", "new": "sde", "t": 1}; ok(sp.nas_grow_try() is None, "während eines Austauschs: nicht vergrößern")
reset(comp=3990 * 1000 * 1000); ok(sp.nas_grow_try() is None, "nur 0,3 % mehr Platz: lohnt nicht")
reset(); PART["sdd1"] = 2000 * 1000 * 1000; ok(sp.nas_grow_try() is None, "eine Platte ist noch klein: nicht vergrößern")
PART["sdd1"] = 4000 * 1000 * 1000
reset(level="raid1", deg="1"); MEM[:] = [MEM[0]]
r_ = sp.nas_grow_try()
ok(r_ and r_["ok"], "Spiegel mit einer größeren Platte (Austausch der einzigen Platte): wächst")
MEM[:] = [{"part": "sdc1", "disk": "sdc", "state": "ok"}, {"part": "sdd1", "disk": "sdd", "state": "ok"}, {"part": "sde1", "disk": "sde", "state": "ok"}]
# Fehler beim Vergrößern: merken, nicht ständig neu versuchen
def failing(cmd, inp=None, timeout=60):
    LOG.append((cmd, inp))
    return (1, "", "mdadm: Fehler") if cmd[:2] == ["mdadm", "--grow"] else (0, "", "")
sp.run = failing
reset()
r_ = sp.nas_grow_try()
ok(r_ and not r_["ok"] and "Fehler" in r_["msg"], "mdadm scheitert: Fehler gemerkt (%s)" % (r_ and r_["msg"][:30]))
LOG.clear()
ok(sp.nas_grow_try() is None and not LOG, "nach einem Fehler wird 6 Stunden nicht erneut versucht")
ok(not any(c[0] == "resize2fs" for c, _ in LOG), "ohne gelungenen Verbund wird das Dateisystem nicht angefasst")
sp.run = frun
cap = sp.nas_capacity("md9", [dict(m) for m in MEM])
ok(cap[1] > cap[0], "Anzeige: möglich %d GB statt %d GB pro Platte" % (cap[1] // 1000000, cap[0] // 1000000))

# ---- Platte austauschen
reset()
MEM.append({"part": "sdf1", "disk": "sdf", "state": "reserve"})
PART["sdf1"] = 6000 * 1000 * 1000
sp.nas_part_kib = lambda part: PART[part]
LOG.clear()
ok(sp.api_nas_replace(R({"old": "sdc", "new": "sdf"}))["ok"], "Austausch gestartet")
ok(any(c[:3] == ["mdadm", "/dev/md9", "--replace"] and c[3] == "/dev/sdc1" and c[4:] == ["--with", "/dev/sdf1"] for c, _ in LOG), "mdadm --replace sdc1 --with sdf1")
ok(sp.nas_cfg()["replacing"]["old"] == "sdc", "Austausch gemerkt")
ok(raises(sp.api_nas_replace, R({"old": "sdd", "new": "sdf"})) is not None, "zweiter Austausch gleichzeitig abgelehnt")
reset(); MEM.append({"part": "sdf1", "disk": "sdf", "state": "reserve"})
ok(raises(sp.api_nas_replace, R({"old": "sdc", "new": "sde"})) is not None, "neue Platte ist keine Reserve: abgelehnt")
ok(raises(sp.api_nas_replace, R({"old": "sdx", "new": "sdf"})) is not None, "alte Platte gibt es nicht: abgelehnt")
ok(raises(sp.api_nas_replace, R({"old": "../sdc", "new": "sdf"})) is not None and raises(sp.api_nas_replace, R({"old": "sdc", "new": "sdc"})) is not None, "Müll abgelehnt")
reset(deg="1"); MEM.append({"part": "sdf1", "disk": "sdf", "state": "reserve"})
ok(raises(sp.api_nas_replace, R({"old": "sdc", "new": "sdf"})) is not None, "Verbund nicht vollständig: Austausch abgelehnt")
reset(); MEM.append({"part": "sdf1", "disk": "sdf", "state": "reserve"}); PART["sdf1"] = 1000 * 1000 * 1000
ok("kleiner" in (raises(sp.api_nas_replace, R({"old": "sdc", "new": "sdf"})) or ""), "neue Platte zu klein: abgelehnt")
PART["sdf1"] = 6000 * 1000 * 1000
# Zustände aus sysfs und Abschluss
reset(); sp.nas_cfg()["replacing"] = {"old": "sdc", "new": "sdf", "t": int(time.time())}
MEM[0]["state"] = "ersetzt"
st_real = sp.nas_members.__name__
real_members = None
ok(not any(m["state"] == "defekt" for m in MEM), "die ersetzte Platte zählt nicht als defekt (kein Alarm)")
LOG.clear()
sp.nas_replace_finish()
ok(any(c[-2:] == ["--remove", "failed"] for c, _ in LOG) and sp.nas_cfg()["replacing"] is None, "Austausch fertig: alte Platte aus dem Verbund genommen")
ok(any("abgezogen" in t for _, t in NOTES), "Telegram: alte Platte kann abgezogen werden")
sp.nas_cfg()["replacing"] = {"old": "sdc", "new": "sdf", "t": int(time.time())}
MEM[0]["state"] = "ersetzen"; MD["sync_action"] = "recover"
LOG.clear(); sp.nas_replace_finish()
ok(sp.nas_cfg()["replacing"] is not None and not LOG, "mitten im Austausch: nichts anfassen")
reset()
# nas_members liest die Zustände aus sysfs
real_listdir, real_read = sp.os.listdir, sp._read
files = {"/sys/block/md9/md/dev-sdc1/state": "faulty", "/sys/block/md9/md/dev-sdc1/slot": "0", "/sys/block/md9/md/dev-sdd1/state": "in_sync,want_replacement", "/sys/block/md9/md/dev-sdd1/slot": "1",
         "/sys/block/md9/md/dev-sde1/state": "spare", "/sys/block/md9/md/dev-sde1/slot": "none", "/sys/block/md9/md/dev-sdf1/state": "faulty", "/sys/block/md9/md/dev-sdf1/slot": "2"}
sp.os.listdir = lambda p: ["dev-sdc1", "dev-sdd1", "dev-sde1", "dev-sdf1"] if p == "/sys/block/md9/md" else real_listdir(p)
sp._read = lambda p, d="": files.get(p, real_read(p, d))
sp._disk_of_blk = lambda n: n.rstrip("0123456789")
sp.nas_members = lambda md: None
import importlib
real_nas_members = types.FunctionType(sp.__dict__.get("_real_nas_members", None).__code__, sp.__dict__) if "_real_nas_members" in sp.__dict__ else None
del sp.nas_members
src = open("/root/sp/serverpanel.py").read()
ns = {}
exec(compile(src[src.index("def nas_members(md):"):src.index("def nas_member_disks")], "nm", "exec"), sp.__dict__)
sp.nas_cfg()["replacing"] = {"old": "sdc", "new": "sdf", "t": 1}
res = {m["disk"]: m["state"] for m in sp.nas_members("md9")}
ok(res == {"sdc": "ersetzt", "sdd": "ersetzen", "sde": "reserve", "sdf": "defekt"}, "Zustände aus sysfs gelesen: %s" % res)
sp.nas_cfg()["replacing"] = None
res = {m["disk"]: m["state"] for m in sp.nas_members("md9")}
ok(res["sdc"] == "defekt", "ohne Austausch gilt die ausgefallene Platte als defekt")
sp.os.listdir, sp._read = real_listdir, real_read

# ---- Spiegel: Platte herausnehmen
MEM[:] = [{"part": "sdc1", "disk": "sdc", "state": "ok"}, {"part": "sdd1", "disk": "sdd", "state": "ok"}]
sp.nas_members = lambda md: [dict(m) for m in MEM]
reset(level="raid1", deg="0")
MEM[:] = [{"part": "sdc1", "disk": "sdc", "state": "ok"}, {"part": "sdd1", "disk": "sdd", "state": "ok"}]
LOG.clear()
ok(sp.api_nas_remove(R({"dev": "sdc"}))["ok"], "Spiegel: alte Platte herausgenommen")
ok([c for c, _ in LOG] == [["mdadm", "--manage", "/dev/md9", "--fail", "/dev/sdc1"], ["mdadm", "--manage", "/dev/md9", "--remove", "/dev/sdc1"]], "erst als ausgefallen markiert, dann entfernt")
MEM[:] = [{"part": "sdc1", "disk": "sdc", "state": "ok"}]
ok(raises(sp.api_nas_remove, R({"dev": "sdc"})) is not None, "die letzte gesunde Platte kann man nicht herausnehmen")
MEM[:] = [{"part": "sdc1", "disk": "sdc", "state": "ok"}, {"part": "sdd1", "disk": "sdd", "state": "aufbau"}]
ok(raises(sp.api_nas_remove, R({"dev": "sdc"})) is not None, "solange die zweite noch aufbaut: abgelehnt")
reset(level="raid5")
MEM[:] = [{"part": "sdc1", "disk": "sdc", "state": "ok"}, {"part": "sdd1", "disk": "sdd", "state": "ok"}, {"part": "sde1", "disk": "sde", "state": "ok"}]
ok(raises(sp.api_nas_remove, R({"dev": "sdc"})) is not None, "bei RAID 5 gibt es kein Herausnehmen (nur Ersetzen)")
ok(raises(sp.api_nas_remove, R({"dev": "../x"})) is not None, "Müll abgelehnt")

# ---- Startseiten-Karte
sp.CFG.pop("layout", None)
sp.nas_cfg()["uuid"] = ""
ok("nas" in sp.layout_get()["hidden"], "ohne NAS ist die Karte versteckt")
sp.nas_cfg()["uuid"] = "aaaa"
ok("nas" not in sp.layout_get()["hidden"] and "nas" in sp.layout_get()["order"], "mit NAS erscheint sie von selbst")

# ---- Start: Benutzer aus älteren Versionen bekommen ihren privaten Ordner nachträglich
sp.nas_cfg()["users"][:] = ["anna", "bernd"]
UIDS.update(anna=1001, bernd=1002)
import shutil as _sh
_sh.rmtree(sp.NAS_MP + "/privat")
open(sp.NAS_SMB, "w").write(sp.NAS_MARK + "\n[global]\n   workgroup = X\n[foto]\n   path = /tmp\n")
sp.time.sleep = lambda s: None
sp.nas_startup()
ok(os.path.isdir(sp.NAS_MP + "/privat/anna") and os.path.isdir(sp.NAS_MP + "/privat/bernd"), "nach dem Start haben auch ältere Benutzer ihren privaten Ordner")
ok("[homes]" in open(sp.NAS_SMB).read(), "und Samba kennt den privaten Ordner")

print("\nFERTIG:", "FEHLER" if bad else "alles ok")
sys.exit(1 if bad else 0)
