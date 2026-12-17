import importlib.util, sys
sp = importlib.util.spec_from_file_location("spx", "/root/sp_run.py"); m = importlib.util.module_from_spec(sp); sys.modules["spx"] = m; sp.loader.exec_module(m)
m.web_apply = lambda *a, **k: None
m.web_nginx = lambda: "/usr/sbin/nginx"
sys.argv = ["x", "serve"]; m.main()
