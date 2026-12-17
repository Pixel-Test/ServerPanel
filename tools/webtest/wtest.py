import json, urllib.request, http.cookiejar, base64, os, sys, zipfile, io, time, subprocess, hashlib
B="http://127.0.0.1:8097"; cj=http.cookiejar.CookieJar(); op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
def api(p, body=None, raw=False, ok=True):
    r=urllib.request.Request(B+p, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type":"application/json","X-Panel":"1"}, method="GET" if body is None else "POST")
    try: x=op.open(r, timeout=60)
    except urllib.error.HTTPError as e:
        x=e
    d=x.read()
    if raw: return x.status, dict(x.headers), d
    j=json.loads(d or b"{}")
    if x.status!=200 and ok: raise SystemExit(f"{p} -> {x.status} {j}")
    return x.status, j
print("login", api("/api/login",{"user":"tester","password":"Test-Pw-1234"},ok=False))
print("web", api("/api/web/set",{"enabled":True},ok=False))
s,j=api("/api/web/site_save",{"name":"Probe","domains":"probe.test","kind":"static"},ok=False); print("site",s,j); sid=j.get("id")
zb=open(sys.argv[1],"rb").read()
def up(data,name,folder,**kw):
    uid=os.urandom(8).hex(); api("/api/web/upload",{"upload":uid,"data":base64.b64encode(data).decode(),"offset":0,"last":True})
    return api("/api/web/deploy",dict({"id":sid,"upload":uid,"name":name,"folder":folder,"mode":"merge"},**kw),ok=False)
print("deploy keep", up(zb,"ordner.zip","",keep=True))
print("files root", [e["name"] for e in api("/api/web/files",{"id":sid,"path":""})[1]["entries"]])
print("files seite", [e["name"] for e in api("/api/web/files",{"id":sid,"path":"seite"})[1]["entries"]])
print("deploy keep in sub", up(zb,"ordner.zip","seite/css",keep=True))
print("files seite/css/seite", [e["name"] for e in api("/api/web/files",{"id":sid,"path":"seite/css/seite"})[1]["entries"]])
print("zip ohne keep (alte Regel: Ordner wird abgestreift)", up(zb,"ordner.zip","alt"), [e["name"] for e in api("/api/web/files",{"id":sid,"path":"alt"})[1]["entries"]])
bad=io.BytesIO(); 
with zipfile.ZipFile(bad,"w") as z: z.writestr("o/x.php","<?php"); z.writestr("o/a.html","x")
print("php im ZIP", up(bad.getvalue(),"o.zip","",keep=True))
# Downloads
def dl(path):
    s,j=api("/api/web/dl_token",{"id":sid,"path":path},ok=False)
    if s!=200: return s,j
    st,hd,d=api("/api/web/download?t="+j["token"],raw=True); return st,hd,d
st,hd,d=dl("seite/bild.bin"); print("datei", st, hd.get("Content-Disposition"), hd.get("Content-Length"), hashlib.sha256(d).hexdigest()[:12]==hashlib.sha256(bytes((i*7+13)&255 for i in range(300000))).hexdigest()[:12])
st,hd,d=dl("seite/Ünter ordner/ä ö.js"); print("umlaut", st, hd.get("Content-Disposition"), d)
st,hd,d=dl("seite"); z=zipfile.ZipFile(io.BytesIO(d)); print("ordner-zip", st, hd.get("Content-Disposition"), z.testzip(), sorted(z.namelist())[:4], len(z.namelist()))
st,hd,d=dl(""); z=zipfile.ZipFile(io.BytesIO(d)); print("ganze seite", st, hd.get("Content-Disposition"), z.testzip(), len(z.namelist()), z.namelist()[0])
print("nochmal selbe Kennung:", api("/api/web/download?t=xyz",raw=True)[0])
s,j=api("/api/web/dl_token",{"id":sid,"path":"../etc"},ok=False); print("pfad nach aussen", s, j)
s,j=api("/api/web/dl_token",{"id":sid,"path":"gibtsnicht"},ok=False); print("fehlt", s, j)
t=api("/api/web/dl_token",{"id":sid,"path":"seite"})[1]["token"]; api("/api/web/download?t="+t,raw=True); print("kennung zweimal", api("/api/web/download?t="+t,raw=True)[0])
# ohne Anmeldung
op2=urllib.request.build_opener(); 
try: op2.open(B+"/api/web/download?t="+api("/api/web/dl_token",{"id":sid,"path":""})[1]["token"])
except urllib.error.HTTPError as e: print("ohne Login", e.code)
api("/api/web/site_delete",{"id":sid,"files":True},ok=False)
