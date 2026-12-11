"""Smoke-test the built .exe: python tests/smoke_exe.py dist/ROMsManager.exe

1. the bundled nsz answers --help
2. the bundled nsz starts its worker processes and reports missing keys (error 703)
   the way the app expects (JSON lines on stdout), with no keys on this machine
3. the GUI starts and is still running after a few seconds (then it's closed)
"""
import os, subprocess, sys, tempfile, time
from pathlib import Path

exe = str(Path(sys.argv[1]).resolve())
home = tempfile.mkdtemp()  # no prod.keys anywhere nsz looks
env = dict(os.environ, HOME=home, USERPROFILE=home)
fails = 0


def ck(label, ok, detail=""):
    global fails
    fails += not ok
    print("OK  " if ok else "FAIL", label, "" if ok else f"\n{detail}")


p = subprocess.run([exe, "--run-nsz", "--help"], capture_output=True, text=True,
                   timeout=180, cwd=home, env=env)
ck("bundled nsz --help", "usage" in p.stdout.lower() and p.returncode == 0,
   f"exit {p.returncode}\n{p.stdout[-2000:]}\n{p.stderr[-2000:]}")

fake = Path(home) / "fake.nsp"
fake.write_bytes(b"PFS0" + b"\0" * 12)
p = subprocess.run([exe, "--run-nsz", "--machine-readable", "-i", str(fake)],
                   capture_output=True, text=True, timeout=180, cwd=home, env=env)
ck("bundled nsz reports missing keys as JSON (error 703)",
   '"code": 703' in p.stdout and p.returncode != 0,
   f"exit {p.returncode}\n{p.stdout[-2000:]}\n{p.stderr[-2000:]}")

gui = subprocess.Popen([exe], cwd=home, env=env)
time.sleep(15)
alive = gui.poll() is None
ck("GUI starts and keeps running", alive, f"exited with {gui.returncode}")
if alive:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(gui.pid)], capture_output=True)

print("FAILURES:", fails)
sys.exit(1 if fails else 0)
