"""Smoke-test the built .exe: python tests/smoke_exe.py dist/NeonRomManager/NeonRomManager.exe

1. the bundled nsz answers --help
2. the bundled nsz starts its worker processes and reports missing keys (error 703)
   the way the app expects (JSON lines on stdout), with no keys on this machine
3. a multiprocessing worker spawned by the windowed .exe can print without crashing
4. Pillow, pycryptodome and hidapi are bundled; Pillow can read, shrink and show a cover (--selftest-covers)
5. the GUI starts and is still running after a few seconds (then it's closed)
"""
import os, subprocess, sys, tempfile, time
from pathlib import Path

exe = str(Path(sys.argv[1]).resolve())
home = tempfile.mkdtemp()  # no prod.keys anywhere nsz looks
env = dict(os.environ, HOME=home, USERPROFILE=home)
fails = 0


def run(args, timeout=180):
    """Run the exe; on timeout kill the whole process tree (the bootloader
    starts a child, and nsz starts workers) so the pipes close and we don't hang."""
    p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         cwd=home, env=env)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        out, err = p.communicate(timeout=30)
        err += f"\n[timed out after {timeout}s]"
    return subprocess.CompletedProcess(args, p.returncode, out, err)


def ck(label, ok, detail=""):
    global fails
    fails += not ok
    print("OK  " if ok else "FAIL", label, "" if ok else f"\n{detail}")


p = run([exe, "--run-nsz", "--help"])
ck("bundled nsz --help", "usage" in p.stdout.lower() and p.returncode == 0,
   f"exit {p.returncode}\n{p.stdout[-2000:]}\n{p.stderr[-2000:]}")

fake = Path(home) / "fake.nsp"
fake.write_bytes(b"PFS0" + b"\0" * 12)
p = run([exe, "--run-nsz", "--machine-readable", "-i", str(fake)])
ck("bundled nsz reports missing keys as JSON (error 703), exits 1 without hanging",
   '"code": 703' in p.stdout and p.returncode == 1,
   f"exit {p.returncode}\n{p.stdout[-2000:]}\n{p.stderr[-2000:]}")

p = run([exe, "--selftest-worker"])
ck("a multiprocessing worker can print (what nsz's compression workers do)",
   p.returncode == 0 and "worker exit code: 0" in p.stdout,
   f"exit {p.returncode}\n{p.stdout[-2000:]}\n{p.stderr[-3000:]}")

p = run([exe, "--selftest-covers"])
ck("covers: bundled Pillow reads, shrinks and shows an image",
   p.returncode == 0 and "covers ok" in p.stdout,
   f"exit {p.returncode}\n{p.stdout[-2000:]}\n{p.stderr[-3000:]}")

gui = subprocess.Popen([exe], cwd=home, env=env)
time.sleep(15)
alive = gui.poll() is None
ck("GUI starts and keeps running", alive, f"exited with {gui.returncode}")
if alive:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(gui.pid)], capture_output=True)

print("FAILURES:", fails)
sys.exit(1 if fails else 0)
