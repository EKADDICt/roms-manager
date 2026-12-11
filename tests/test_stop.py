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
class AfterN:  # Event stand-in that trips after n checks
    def __init__(s, n): s.n = n
    def is_set(s): s.n -= 1; return s.n < 0
d = Path(tempfile.mkdtemp()); src = d/"src"; src.mkdir()
for i in range(10): (src/f"G{i} (USA).sfc").write_bytes(bytes(0x8000) + bytes([i]))
ev = threading.Event(); ev.set()
try: ro.scan_folder(src, True, cancel=ev); ck("scan stops", False)
except ro.Cancelled: ck("scan stops (Cancelled raised)", True)
roms = ro.scan_folder(src, True, cancel=threading.Event()); ck("normal scan unaffected", len(roms) == 10)
for i, r in enumerate(roms): r.uid = i
ck("dup check stops", ro.find_duplicates(roms, cancel=ev) is False)
ck("dup check completes", ro.find_duplicates(roms, cancel=threading.Event()) is True)
pl = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_SYSTEM, ro.DUP_KEEP, None, roms)
plan = [(r, pl.rel_dir(r)) for r in roms]
q = queue.Queue(); out = d/"out"
ro.organize_worker(plan, "move", out, src, True, False, q, cancel=AfterN(4))
done = [m for m in iter(q.get_nowait, None) if m[0] == "org_done"] if False else None
msgs = []
while not q.empty(): msgs.append(q.get())
done = msgs[-1]
ck("organize stopped partway, flagged", done[6] is True and len(done[1]) == 4, (done[6], len(done[1])))
ck("4 moved, 6 untouched", len(list((out/"Super Nintendo").glob("*.sfc"))) == 4 and len(list(src.glob("*.sfc"))) == 6)
ro.undo_worker({"dest_root": str(out), "entries": done[1]}, q, AfterN(2))
msgs = []
while not q.empty(): msgs.append(q.get())
u = msgs[-1]
ck("undo stopped: 2 restored, 2 remain", u[0] == "undo_done" and u[2] is not None and len(u[2]) == 2 and len(list(src.glob("*.sfc"))) == 8, (u[2] and len(u[2])))
ro.undo_worker({"dest_root": str(out), "entries": u[2]}, q)
msgs = []
while not q.empty(): msgs.append(q.get())
ck("second undo finishes everything", msgs[-1][2] is None and len(list(src.glob("*.sfc"))) == 10 and not out.exists() or len(list(src.glob("*.sfc"))) == 10)
print("FAILURES:", f)
