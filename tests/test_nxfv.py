import sys, types, tempfile, queue, threading
from pathlib import Path
try:
    import tkinter
except Exception:
    for n in ("tkinter","tkinter.ttk","tkinter.filedialog","tkinter.messagebox"):
        sys.modules[n] = types.ModuleType(n)
    sys.modules["tkinter"].Tk = object
    for n in ("filedialog","messagebox","ttk"):
        setattr(sys.modules["tkinter"], n, sys.modules["tkinter."+n])
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))
import rom_organizer as ro
f = 0
def ck(l, ok, d=""):
    global f; f += (not ok); print("OK  " if ok else "FAIL", l, "" if ok else f"-> {d}")
import os, shutil, stat
d = Path(tempfile.mkdtemp())

# which files count as Switch files
got = ro.switch_files([d/"a.nsp", d/"b.NSZ", d/"c.xci", d/"d.xcz", d/"e.sfc", d/"f.zip"])
ck("switch_files picks nsp/nsz/xci/xcz", [p.name for p in got] == ["a.nsp", "b.NSZ", "c.xci", "d.xcz"], got)
for ext in (".nsz", ".xcz"):
    ck(f"{ext} identified as Switch", ro.EXT_TO_SYSTEM.get(ext) == "Nintendo Switch")

# find_nxfv: saved path wins, missing saved path -> None, otherwise search
exe = d/"NxFileViewer.exe"; exe.write_bytes(b"MZ")
ck("saved path used", ro.find_nxfv(str(exe)) == str(exe))
ck("missing saved path -> None", ro.find_nxfv(str(d/"nope.exe")) is None)
old_c, old_w = ro.nxfv_candidates, shutil.which
ro.nxfv_candidates = lambda: [d/"x"/"NxFileViewer.exe", exe]
ro.shutil.which = lambda n: None
ck("found in a usual folder", ro.find_nxfv() == str(exe))
ro.nxfv_candidates = lambda: [d/"x"/"NxFileViewer.exe"]
ck("not found -> None", ro.find_nxfv() is None)
ro.shutil.which = lambda n: "/usr/bin/NxFileViewer" if n == "NxFileViewer" else None
ck("PATH lookup", ro.find_nxfv() == "/usr/bin/NxFileViewer")
ro.nxfv_candidates, ro.shutil.which = old_c, old_w
ck("default candidates are .exe paths", all(p.name == "NxFileViewer.exe" for p in ro.nxfv_candidates()))

# nxfv_command per platform
g = Path("G:/Games/Zelda [0100000000000000][v0].nsz")
ck("windows: exe + file", ro.nxfv_command("C:/t/NxFileViewer.exe", g, "win32") == ["C:/t/NxFileViewer.exe", str(g)])
ck("linux + wine", ro.nxfv_command("/t/NxFileViewer.exe", g, "linux", wine="/usr/bin/wine")
   == ["/usr/bin/wine", "/t/NxFileViewer.exe", str(g)])
ck("linux, no wine -> None", ro.nxfv_command("/t/NxFileViewer.exe", g, "linux", wine="") is None)
ck("wrapper script run as is", ro.nxfv_command("/t/nxfv.sh", g, "darwin") == ["/t/nxfv.sh", str(g)])

# end to end: a stand-in "viewer" script receives the file path as its only argument
if os.name != "nt":
    log = d/"args.txt"; fake = d/"nxfv-fake"
    fake.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$@\" > '{log}'\n")
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    rom = d/"My Game [0100ABCDEF000000][v0].nsp"; rom.write_bytes(b"PFS0")
    import subprocess
    subprocess.run(ro.nxfv_command(str(fake), rom), check=True)
    ck("viewer got the file path", log.read_text().splitlines() == [str(rom)], log.read_text())

print("FAILURES:", f)
sys.exit(1 if f else 0)
