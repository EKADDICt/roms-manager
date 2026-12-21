"""Behaviour that only matters in the Windows .exe (PyInstaller, sys.frozen)."""
import sys, types, tempfile, importlib.util
from pathlib import Path
try:
    import tkinter
except Exception:
    for n in ("tkinter","tkinter.ttk","tkinter.filedialog","tkinter.messagebox"):
        sys.modules[n] = types.ModuleType(n)
    sys.modules["tkinter"].Tk = object
    for n in ("filedialog","messagebox","ttk"):
        setattr(sys.modules["tkinter"], n, sys.modules["tkinter."+n])
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import rom_organizer as ro
f = 0
def ck(l, ok, d=""):
    global f; f += (not ok); print("OK  " if ok else "FAIL", l, "" if ok else f"-> {d}")

ck("not frozen when run as a script", ro.FROZEN is False)
ck("APP_DIR is the script folder", ro.APP_DIR == Path(ro.__file__).resolve().parent, ro.APP_DIR)

old_which, old_spec = ro.shutil.which, importlib.util.find_spec
try:
    ro.FROZEN = True
    ro.shutil.which = lambda n: None
    importlib.util.find_spec = lambda n, *a: object() if n == "nsz" else old_spec(n, *a)
    ck("frozen: bundled nsz runs through the exe",
       ro.nsz_command() == [sys.executable, ro.RUN_NSZ_FLAG], ro.nsz_command())
    importlib.util.find_spec = lambda n, *a: None if n == "nsz" else old_spec(n, *a)
    ck("frozen without nsz -> None (never relaunch the GUI)", ro.nsz_command() is None, ro.nsz_command())
    ro.shutil.which = lambda n: "C:/nsz/nsz.exe" if n == "nsz" else None
    ck("frozen: nsz on PATH still wins", ro.nsz_command() == ["C:/nsz/nsz.exe"])
    d = Path(tempfile.mkdtemp()); script = d / "nsz.py"; script.write_text("")
    ro.shutil.which = lambda n: None
    ck("frozen: picked .py without Python on PATH is skipped",
       ro.nsz_command(str(script)) is None, ro.nsz_command(str(script)))
    ro.shutil.which = lambda n: "C:/Python/python.exe" if n == "python" else None
    ck("frozen: picked .py runs with Python from PATH",
       ro.nsz_command(str(script)) == ["C:/Python/python.exe", str(script)])
finally:
    ro.FROZEN, ro.shutil.which, importlib.util.find_spec = False, old_which, old_spec
ck("script mode: picked .py runs with this Python",
   ro.nsz_command(str(script)) == [sys.executable, str(script)])
# windowed .exe: sys.stdout / sys.stderr are None in the app and in nsz's workers
import io
saved = sys.stdout, sys.stderr
try:
    sys.stdout = sys.stderr = None
    ro.ensure_stdio()
    out_ok = sys.stdout is not None and sys.stderr is not None
    print("written to the replacement stdout")  # must not raise
    sys.stderr.write("x\n"); sys.stdout.flush()
    tty = sys.stdout.isatty()
finally:
    sys.stdout, sys.stderr = saved
ck("ensure_stdio replaces None streams with writable ones", out_ok and tty is False)

class Broken(io.StringIO):
    def write(self, s): raise OSError("handle closed")
    def flush(self): raise OSError("handle closed")
s = ro._SafeStream(Broken())
ok = True
try:
    s.write("hello\n"); s.flush(); s.write("again\n")
except Exception as e:
    ok = False
ck("broken console handle: writes are dropped, never raise", ok)
buf = io.StringIO(); ro._SafeStream(buf).write("kept")
ck("working handle: writes go through", buf.getvalue() == "kept")
sys.stdout = saved[0]
before = sys.stdout; ro.ensure_stdio()
ck("ensure_stdio leaves real streams alone", sys.stdout is before)

# app name and the Windows file properties stay in step
vi = (Path(__file__).resolve().parent.parent / "assets" / "version_info.txt").read_text(encoding="utf-8")
ck("APP_NAME is Neon Rom Manager", ro.APP_NAME == "Neon Rom Manager", ro.APP_NAME)
ck("version_info: product name", f"'ProductName', '{ro.APP_NAME}'" in vi)
ck("version_info: exe name", "'OriginalFilename', 'NeonRomManager.exe'" in vi)
ck("version_info: version matches APP_VERSION",
   f"'ProductVersion', '{ro.APP_VERSION}" in vi, ro.APP_VERSION)
ck("settings keep their old file names (no lost config after the rename)",
   ro.CONFIG_FILE.name == ".rom_organizer_config.json" and ro.UNDO_FILE.name == ".rom_organizer_undo.json"
   and ro.COVERS_DIR.name == ".rom_organizer_covers")
print("FAILURES:", f)
sys.exit(1 if f else 0)
