for p in $(pgrep -f sp_wrap.py); do kill $p; done; sleep 1
userdel -r tester 2>/dev/null; rm -rf /root/spdata /root/sp_run.py /root/sp_run.log /srv/serverpanel-web
pgrep -f sp_wrap.py | wc -l; id tester 2>&1 | head -1
