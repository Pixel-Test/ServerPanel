D=$(cd "$(dirname "$0")" && pwd)
for p in $(pgrep -f sp_wrap.py); do kill $p; done; sleep 1
id tester >/dev/null 2>&1 || (useradd -m -s /bin/bash tester && usermod -aG sudo tester); echo 'tester:Test-Pw-1234' | chpasswd
rm -rf /root/spdata; mkdir -p /root/spdata; cp $D/../../serverpanel.py /root/sp_run.py
SERVERPANEL_DIR=/root/spdata SERVERPANEL_PORT=8097 setsid python3 $D/sp_wrap.py >/root/sp_run.log 2>&1 </dev/null &
sleep 4
python3 - <<'PY'
import json,urllib.request,http.cookiejar
cj=http.cookiejar.CookieJar();op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
def api(p,b):
    r=urllib.request.Request("http://127.0.0.1:8097"+p,data=json.dumps(b).encode(),headers={"Content-Type":"application/json","X-Panel":"1"});return json.load(op.open(r))
api("/api/login",{"user":"tester","password":"Test-Pw-1234"});api("/api/web/set",{"enabled":True})
print(api("/api/web/site_save",{"name":"Meine Seite","domains":"seite.test","kind":"static"}))
PY
