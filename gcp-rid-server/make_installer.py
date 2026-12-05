import base64
import gzip
import hashlib
import pathlib
import py_compile
import shutil

srv = pathlib.Path(r"d:\新款RID\gcp-rid-server\server.py").read_bytes()
sha = hashlib.sha256(srv).hexdigest()
b64 = base64.b64encode(gzip.compress(srv, 9)).decode("ascii")

installer = f'''import base64, gzip, hashlib, os, pathlib, secrets, subprocess, time, urllib.request

EXPECTED_SHA = "{sha}"
B64_GZ = "{b64}"

raw = gzip.decompress(base64.b64decode(B64_GZ))
actual_sha = hashlib.sha256(raw).hexdigest()
assert actual_sha == EXPECTED_SHA, f"SHA mismatch: {{actual_sha}}"

os.makedirs("/opt/findrid/data", exist_ok=True)
pathlib.Path("/opt/findrid/server.py").write_bytes(raw)
os.chmod("/opt/findrid/server.py", 0o755)

env_path = pathlib.Path("/opt/findrid/.env")
if not env_path.exists():
    pw = "FindRid@" + secrets.token_hex(3)
    env_path.write_text(
        f"FINDRID_DB=/opt/findrid/data/rid.db\\n"
        f"FINDRID_PORTS=80,8080\\n"
        f"FINDRID_ADMIN_USER=findrid\\n"
        f"FINDRID_ADMIN_PASS={{pw}}\\n"
        f"FINDRID_ALLOW_REGISTER=true\\n"
    )
    os.chmod(env_path, 0o600)

unit = """[Unit]
Description=FindRID 4G and App Relay Server
After=network.target

[Service]
Type=simple
EnvironmentFile=/opt/findrid/.env
ExecStart=/usr/bin/python3 /opt/findrid/server.py
Restart=always
RestartSec=3
MemoryMax=256M

[Install]
WantedBy=multi-user.target
"""
pathlib.Path("/etc/systemd/system/findrid.service").write_text(unit)
subprocess.run(["systemctl", "daemon-reload"], check=True)
subprocess.run(["systemctl", "enable", "--now", "findrid"], check=True)
subprocess.run(["systemctl", "restart", "findrid"], check=True)
time.sleep(2)

print("=== SHA256 ===", actual_sha)
print(subprocess.check_output(["systemctl", "is-active", "findrid"], text=True).strip())
print(subprocess.check_output(["ss", "-tlnp"], text=True))
for url in ("http://127.0.0.1/api/health", "http://<YOUR_GCP_SERVER_IP>/api/health", "http://<YOUR_GCP_SERVER_IP>:8080/api/health"):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            print(url, r.status, r.read().decode())
    except Exception as e:
        print(url, "ERR", e)
print(env_path.read_text())
'''

out = pathlib.Path(r"d:\新款RID\gcp-rid-server\deploy_findrid.py")
out.write_text(installer, encoding="utf-8")
py_compile.compile(str(out), doraise=True)

ref_dir = pathlib.Path(r"C:\Users\lee\.gemini\antigravity\brain\7452780a-7788-40cc-93e7-3775b90ea61b\browser_sandbox\references")
ref_dir.mkdir(parents=True, exist_ok=True)
shutil.copy2(out, ref_dir / "deploy_findrid.py")
print("READY bytes:", out.stat().st_size, "sha:", sha)
