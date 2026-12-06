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


SATA = "/sys/devices/pci0000:00/0000:00:17.0/ata3/host2/target2:0:0/2:0:0:0/block/sdb"
USB = "/sys/devices/pci0000:00/0000:00:14.0/usb2/2-3/2-3.1/2-3.1:1.0/host8/target8:0:0/8:0:0:0/block/sdc"
USB4 = "/sys/devices/pci0000:00/0000:00:14.0/usb2/2-3/2-3:1.0/host8/target8:0:0/8:0:0:4/block/sdd"
USBTB = "/sys/devices/pci0000:00/0000:00:07.0/0000:04:00.0/0000:05:00.0/0000:06:00.0/usb3/3-1/3-1:1.0/host9/target9:0:0/9:0:0:0/block/sde"
NVME_EXT = "/sys/devices/pci0000:00/0000:00:07.0/0000:04:01.0/0000:05:00.0/nvme/nvme1/nvme1n1"
NVME_INT = "/sys/devices/pci0000:00/0000:00:1d.0/0000:3d:00.0/nvme/nvme0/nvme0n1"
ATTR = {"/sys/devices/pci0000:00/0000:00:07.0/0000:04:01.0/untrusted": "1\n", "/sys/devices/pci0000:00/0000:00:07.0/0000:04:00.0/removable": "removable\n"}
rd = lambda p, d="": ATTR.get(p, "")

ok(sp.port_info(SATA, rd) == ("ata3", "sata"), "SATA: " + str(sp.port_info(SATA, rd)))
ok(sp.port_info(USB, rd) == ("usb:2-3.1", "usb"), "USB hinter einem Hub: " + str(sp.port_info(USB, rd)))
ok(sp.port_info(USB4, rd) == ("usb:2-3#4", "usb"), "USB-Gehäuse mit mehreren Schächten: Schacht 4: " + str(sp.port_info(USB4, rd)))
ok(sp.port_info(USBTB, rd) == ("usb:3-1", "tb"), "USB über Thunderbolt/USB4: " + str(sp.port_info(USBTB, rd)))
ok(sp.port_info(NVME_EXT, rd) == ("tb:0000:05:00.0", "tb"), "externe NVMe über Thunderbolt: " + str(sp.port_info(NVME_EXT, rd)))
ok(sp.port_info(NVME_INT, rd) == ("", ""), "interne NVMe-SSD ist kein NAS-Anschluss")
ok(sp.port_info("/sys/devices/virtual/block/loop0", rd) == ("", ""), "virtuelle Geräte: nichts")
ok(sp.port_label("ata3") == "SATA-Anschluss 3" and sp.port_label("usb:2-3.1", "usb") == "USB-Anschluss 2-3.1" and sp.port_label("usb:2-3#4", "usb") == "USB-Anschluss 2-3, Schacht 4"
   and sp.port_label("tb:0000:05:00.0", "tb") == "Thunderbolt-Anschluss 0000:05:00.0" and "Thunderbolt/USB4" in sp.port_label("usb:3-1", "tb"), "Beschriftungen")

# alle Anschlüsse eines Rechners
REAL = {"sda": "/sys/devices/pci0000:00/0000:00:17.0/ata1/host0/target0:0:0/0:0:0:0/block/sda", "sdb": SATA, "sdc": USB, "sdd": USB4, "sde": USBTB, "nvme1n1": NVME_EXT, "nvme0n1": NVME_INT}
real_listdir, real_realpath, real_read = sp.os.listdir, sp.os.path.realpath, sp._read
sp.os.listdir = lambda p: ["ata1", "ata2", "ata3"] if p == "/sys/class/ata_port" else sorted(list(REAL) + ["loop0", "md0"]) if p == "/sys/block" else real_listdir(p)
sp.os.path.realpath = lambda p: REAL.get(os.path.basename(p), real_realpath(p)) if p.startswith("/sys/block/") else real_realpath(p)
sp._read = lambda p, d="": ATTR.get(p, real_read(p, d)) if p.startswith("/sys/devices") else real_read(p, d)
sp.FAKE_PORTS.clear()
ports = sp.all_ports()
ok(list(ports) == ["ata1", "ata2", "ata3", "tb:0000:05:00.0", "usb:2-3#4", "usb:2-3.1", "usb:3-1"] or sorted(ports) == sorted(["ata1", "ata2", "ata3", "tb:0000:05:00.0", "usb:2-3#4", "usb:2-3.1", "usb:3-1"]), "Anschlüsse: " + ", ".join(ports))
ok(ports["ata1"] == ["sda"] and ports["ata2"] == [] and ports["usb:2-3.1"] == ["sdc"] and ports["tb:0000:05:00.0"] == ["nvme1n1"], "Zuordnung der Platten")
ok("nvme0n1" not in sum(ports.values(), []), "interne NVMe taucht nicht auf")
ok(list(ports)[:3] == ["ata1", "ata2", "ata3"], "SATA zuerst, in Zahlenreihenfolge")
ok(sp.kind_of_port("usb:3-1") == "tb" and sp.kind_of_port("usb:2-3.1") == "usb", "Art der Anschlüsse gemerkt")

# Abfrage mit lsblk-Daten
def disk(n, size, model, rota=True, rm=False, ch=()):
    return {"name": n, "path": "/dev/" + n, "type": "disk", "size": size, "model": model, "rota": rota, "rm": rm, "children": list(ch)}
LSB = [disk("sda", 500 << 30, "SYS SSD", False, ch=[{"name": "sda1", "path": "/dev/sda1", "type": "part", "size": 1, "fstype": "ext4", "mountpoint": "/"}]),
       disk("sdb", 4000 << 30, "WD Red"), disk("sdc", 4000 << 30, "USB HDD 4TB"), disk("sdd", 4000 << 30, "Fach 4"), disk("sde", 32 << 30, "SanDisk Stick", False, True),
       disk("nvme1n1", 1000 << 30, "Externe NVMe", False), disk("nvme0n1", 1000 << 30, "Interne NVMe", False)]
sp._lsblk = lambda: LSB
sp.system_disk_name = lambda: "sda"
sp.CFG["target"] = ""
LOG = []
real_run = sp.run
def frun(cmd, inp=None, timeout=60):
    LOG.append((cmd, inp))
    if cmd[:2] == ["lsblk", "-dn"]:
        return 0, "sdb S1\nsdc S2\n", ""
    return 0, "", ""
sp.run = frun
sp.nas_md = lambda: ""
sp.hdd_inferred_asleep = lambda d: False
res, md, mem = sp.nas_scan()
P = {p["port"]: p for p in res}
ok(P["usb:2-3.1"]["dev"] == "sdc" and P["usb:2-3.1"]["kind"] == "usb" and P["usb:2-3.1"]["label"] == "USB-Anschluss 2-3.1" and P["usb:2-3.1"]["reason"] == "", "USB-Platte: wählbar, Art und Beschriftung")
ok(P["usb:3-1"]["reason"].startswith("USB-Stick"), "USB-Stick (klein, wechselbar) wird abgelehnt: " + P["usb:3-1"]["reason"])
ok(P["tb:0000:05:00.0"]["dev"] == "nvme1n1" and P["tb:0000:05:00.0"]["kind"] == "tb" and P["tb:0000:05:00.0"]["reason"] == "", "externe NVMe: wählbar")
ok(P["ata1"]["reason"] == "System-Platte", "System-Platte bleibt gesperrt, auch wenn andere Anschlüsse da sind")
ok(P["ata2"]["dev"] == "", "freier SATA-Anschluss ohne Platte")
# wählen, abwählen, fehlender Anschluss
sp.nas_cfg()["uuid"] = ""
ok(sp.api_nas_ports(R({"ports": ["usb:2-3.1", "tb:0000:05:00.0", "ata3"]}))["ok"], "USB-, Thunderbolt- und SATA-Anschluss gewählt")
ok(sp.nas_cfg()["ports"] == ["usb:2-3.1", "tb:0000:05:00.0", "ata3"], "gemerkt")
ok(raises(sp.api_nas_ports, R({"ports": ["usb:3-1"]})) is not None, "USB-Stick darf nicht gewählt werden")
ok(raises(sp.api_nas_ports, R({"ports": ["ata1"]})) is not None, "System-Anschluss auch nicht")
sp.nas_cfg()["ports"] = ["usb:2-3.1", "usb:9-9"]
res, md, mem = sp.nas_scan()
miss = next(p for p in res if p["port"] == "usb:9-9")
ok(miss["missing"] and miss["selected"] and miss["dev"] == "" and "USB" in miss["label"], "gewählter, gerade nicht angesteckter USB-Anschluss bleibt in der Liste")
ok(sp.api_nas_ports(R({"ports": ["usb:2-3.1"]}))["ok"] and sp.nas_cfg()["ports"] == ["usb:2-3.1"], "und lässt sich abwählen")
# Backup/Klonen: USB-Platte am NAS-Anschluss ist geschützt
sp.nas_cfg()["ports"] = ["usb:2-3.1"]
sp.list_new_disks = lambda: [{"dev": "sdc", "path": "/dev/sdc", "size": 1, "busy": False, "busy_why": "", "empty": True, "contents": []}]
ok("NAS" in (raises(sp.api_disk_setup, R({"dev": "sdc"})) or ""), "USB-Platte am NAS-Anschluss kann nicht als Backup-Platte eingerichtet werden")

# Ruhemodus bei USB-Hülle
sp.is_rotational = lambda d: True
sp.spin_set = lambda d, m: None
sp.shutil.which = lambda t: "/usr/bin/" + t
sp.hdparm = lambda *a: (1, "", "SG_IO: bad/missing sense data") if "/dev/sdc" in a else (0, "", "")
sp.nas_cfg()["spin"] = 1
sp.nas_spin_apply(["sdb", "sdc"])
ok(sp.NAS_STATE["spin_fail"] == ["sdc"], "USB-Hülle ohne Ruhemodus wird gemerkt: " + str(sp.NAS_STATE["spin_fail"]))
sp.nas_spin_apply(["sdc"])
ok(sp.NAS_STATE["spin_fail"] == ["sdc"], "nicht doppelt eingetragen")
sp.hdparm = lambda *a: (0, "", "")
sp.nas_spin_apply(["sdc"])
ok(sp.NAS_STATE["spin_fail"] == [], "klappt es später, verschwindet der Hinweis")

# Platte war kurz weg: ohne Neuaufbau wieder aufnehmen
sp.nas_cfg()["uuid"] = "aaaabbbbcccc00001111222233334444"
sp.nas_md = lambda: "md9"
LOG.clear()
def frun2(cmd, inp=None, timeout=60):
    LOG.append((cmd, inp))
    if cmd[:3] == ["mdadm", "--examine", "--export"]:
        return 0, "MD_LEVEL=raid1\nMD_UUID=aaaabbbb:cccc0000:11112222:33334444\n", ""
    return 0, "", ""
sp.run = frun2
ports_ = [{"port": "usb:2-3.1", "selected": True, "role": "free", "dev": "sdc", "reason": ""}]
sp.NAS_STATE["readd"] = []
ok(sp.nas_readd_try(ports_), "Platte mit der Kennung dieses Verbunds wird wieder aufgenommen")
ok(any(c[:4] == ["mdadm", "--manage", "/dev/md9", "--re-add"] and c[4] == "/dev/sdc1" for c, _ in LOG), "mdadm --re-add /dev/sdc1")
ok(not any(c[0] in ("wipefs", "mkfs.ext4") for c, _ in LOG), "dabei wird nichts gelöscht")
LOG.clear()
ok(not sp.nas_readd_try(ports_) and not LOG, "dieselbe Platte wird nicht ständig neu probiert")
sp.NAS_STATE["readd"] = []
def frun3(cmd, inp=None, timeout=60):
    LOG.append((cmd, inp))
    if cmd[:3] == ["mdadm", "--examine", "--export"]:
        return 0, "MD_UUID=11111111:22222222:33333333:44444444\n", ""
    return 0, "", ""
sp.run = frun3
LOG.clear()
ok(not sp.nas_readd_try(ports_) and not any("--re-add" in c for c, _ in LOG), "Platte eines FREMDEN Verbunds wird nie angefasst")
sp.NAS_STATE["readd"] = []
def frun4(cmd, inp=None, timeout=60):
    LOG.append((cmd, inp))
    return (1, "", "kein md-Superblock") if cmd[:2] == ["mdadm", "--examine"] else (0, "", "")
sp.run = frun4
LOG.clear()
ok(not sp.nas_readd_try(ports_) and not any("--re-add" in c for c, _ in LOG), "Platte ohne Kennung: nicht angefasst (bleibt als neue Platte zur Auswahl)")
sp.NAS_STATE["readd"] = []
sp.run = frun2
ports_[0]["reason"] = "System-Platte"
LOG.clear()
ok(not sp.nas_readd_try(ports_) and not LOG, "gesperrte Platte: gar nicht erst untersucht")
ports_[0].update(reason="", dev="nvme1n1")
sp.NAS_STATE["readd"] = []
LOG.clear()
sp.nas_readd_try(ports_)
ok(any(c[:3] == ["mdadm", "--examine", "--export"] and c[3] == "/dev/nvme1n1p1" for c, _ in LOG), "NVMe: Partition heißt nvme1n1p1")
sp.os.listdir, sp.os.path.realpath, sp._read = real_listdir, real_realpath, real_read
print("\nFERTIG:", "FEHLER" if bad else "alles ok")
sys.exit(1 if bad else 0)
