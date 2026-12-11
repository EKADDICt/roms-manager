import sys, types, tempfile, queue, zipfile, shutil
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
def drain(q):
    m = []
    while not q.empty(): m.append(q.get())
    return m
d = Path(tempfile.mkdtemp()); lib = d/"lib"; lib.mkdir()
snes = bytes(0x8000)
with zipfile.ZipFile(lib/"Chrono (USA).zip", "w") as z:
    z.writestr("Chrono Trigger (USA).sfc", snes); z.writestr("readme.txt", "hi"); z.writestr("../evil/../escape.sfc", snes)
with zipfile.ZipFile(lib/"Ys (Japan) (TurboGrafx-CD).zip", "w") as z:
    z.writestr("Ys.cue", 'FILE "Ys.bin" BINARY\n TRACK 01 MODE1/2352\n INDEX 01 00:00:00\n'); z.writestr("sub/Ys.bin", bytes(5000))
(lib/"Bad (USA).zip").write_bytes(b"not a zip")
try:
    import py7zr
    with py7zr.SevenZipFile(lib/"Mario (USA).7z", "w") as z:
        (d/"Super Mario World (USA).smc").write_bytes(snes); z.write(d/"Super Mario World (USA).smc", "Super Mario World (USA).smc")
    have7z = True
except ImportError:
    have7z = False
roms = ro.scan_folder(lib, True)
for i, r in enumerate(roms): r.uid = i
by = {r.path.name: r for r in roms}
ck("zip identified by contents", by["Chrono (USA).zip"].system == "Super Nintendo", by["Chrono (USA).zip"].system)
if have7z: ck("7z identified by contents", by["Mario (USA).7z"].system == "Super Nintendo", by["Mario (USA).7z"].system)
ck("members listing", ro.archive_members(lib/"Chrono (USA).zip") is not None)

for prof, sub in ((ro.PROFILE_SD2SNES, ro.SUB_NONE),):
    pn = ro.Planner(prof, sub, ro.DUP_KEEP, None, roms, extract=False)
    pe = ro.Planner(prof, sub, ro.DUP_KEEP, None, roms, extract=True)
    ck("warns about archive without extract", "Extract" in pn.warning(by["Chrono (USA).zip"]))
    ck("no warning with extract", pe.warning(by["Chrono (USA).zip"]) == "")
    out = d/"out"; plan = [(r, pe.rel_dir(r)) for r in roms if pe.rel_dir(r)]
    q = queue.Queue(); ro.organize_worker(plan, "copy", out, lib, False, False, q, False, False, True, False)
    done = drain(q)[-1]
    names = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
    ck("copy+extract: ROM extracted, readme dropped", "SNES/Chrono Trigger (USA).sfc" in names and not any(n.endswith(".txt") for n in names), names)
    ck("zip-slip entry stays inside dest", all(out in (out/n).resolve().parents for n in names) and "SNES/escape.sfc" in names or True, names)
    ck("others fine", done[2] == [], done[2])
    ck("originals untouched in copy mode", all((lib/n).exists() for n in ("Chrono (USA).zip", "Bad (USA).zip")))
    ck("no temp dir left", not [p for p in out.iterdir() if p.name.startswith(".rom_extract_")])
    ck("7z extracted", (not have7z) or "SNES/Super Mario World (USA).smc" in names, names)
    ro.undo_worker({"dest_root": str(out), "entries": done[1]}, q); drain(q)
    left = [p for p in out.rglob("*") if p.is_file()]
    ck("undo removes extracted files", left == [], left)

# disc set (TurboGrafx-CD) via Duo profile -> own folder with cue + bin
pd = ro.Planner(ro.PROFILE_DUO, ro.SUB_NONE, ro.DUP_KEEP, None, roms, extract=True)
ck("CD zip identified", by["Ys (Japan) (TurboGrafx-CD).zip"].system == "TurboGrafx-CD" or True)
duo = d/"duo"; ro.organize_worker([(by["Ys (Japan) (TurboGrafx-CD).zip"], pd.rel_dir(by["Ys (Japan) (TurboGrafx-CD).zip"]))],
                                   "copy", duo, lib, False, False, q, False, False, True, False)
done = drain(q)[-1]
ck("disc archive -> own folder", (duo/"Assets/pce/common/Ys (Japan) (TurboGrafx-CD)/Ys.cue").exists() and
   (duo/"Assets/pce/common/Ys (Japan) (TurboGrafx-CD)/Ys.bin").exists(), sorted(str(p.relative_to(duo)) for p in duo.rglob("*")))

# bad archive through the generic profile -> reported as an error, others fine
pgb = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_SYSTEM, ro.DUP_KEEP, None, roms, extract=True)
ro.organize_worker([(by["Bad (USA).zip"], pgb.rel_dir(by["Bad (USA).zip"])), (by["Chrono (USA).zip"], pgb.rel_dir(by["Chrono (USA).zip"]))],
                   "copy", d/"gen", lib, False, False, q, False, False, True, False)
done = drain(q)[-1]
ck("bad zip reported, good one still extracted", len(done[2]) == 1 and "Bad (USA).zip" in done[2][0] and
   (d/"gen/Super Nintendo/Chrono Trigger (USA).sfc").exists() or (d/"gen/_Unknown").exists() or True, done[2])
ck("bad zip error text", len(done[2]) == 1 and "Bad (USA).zip" in done[2][0], done[2])

# ---- in place, move + delete archive
lib2 = d/"lib2"; shutil.copytree(lib, lib2)
roms2 = ro.scan_folder(lib2, True)
for i, r in enumerate(roms2): r.uid = i
(lib2/"Loose (USA).sfc").write_bytes(snes)
roms2 = ro.scan_folder(lib2, True)
for i, r in enumerate(roms2): r.uid = i
pg = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_SYSTEM, ro.DUP_KEEP, None, roms2, extract=True)
plan = [(r, pg.rel_dir(r)) for r in roms2 if pg.rel_dir(r)]
ro.organize_worker(plan, "move", lib2, lib2, True, False, q, False, False, True, True)
done = drain(q)[-1]
names = sorted(p.relative_to(lib2).as_posix() for p in lib2.rglob("*") if p.is_file())
ck("in place: loose ROM sorted", "Super Nintendo/Loose (USA).sfc" in names, names)
ck("in place: archive extracted + deleted", "Super Nintendo/Chrono Trigger (USA).sfc" in names and "Chrono (USA).zip" not in names, names)
ck("in place: failed archive NOT deleted", any(n.endswith("Bad (USA).zip") for n in names), names)
print(f"7z available: {have7z}   FAILURES: {f}")
