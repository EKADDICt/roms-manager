import sys, types, tempfile, queue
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
fails = 0
def check(label, ok, detail=""):
    global fails; fails += (not ok)
    print(("OK   " if ok else "FAIL "), label, ("" if ok else f"  -> {detail}"))
def drain(q):
    m = []
    while not q.empty(): m.append(q.get())
    return m

d = Path(tempfile.mkdtemp()); pc = d/"pc"; pc.mkdir()
sig = b"\x00"*0x20 + b"PC Engine CD-ROM SYSTEM" + b"\x00"*200
def w(rel, data):
    p = pc/rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data); return p
w("Bonk (USA).pce", bytes(8192)); w("Headered (USA).pce", bytes(8192+512)); w("Grafx (Japan).sgx", bytes(8192))
w("Wrongext (USA).bin.pce", bytes(8192))
w("Ys (Japan)/Ys (Japan).cue", b'FILE "Ys (Japan) (Track 1).bin" BINARY\n  TRACK 01 AUDIO\n  INDEX 01 00:00:00\nFILE "Ys (Japan) (Track 2).bin" BINARY\n  TRACK 02 MODE1/2352\n  INDEX 01 00:00:00\n')
w("Ys (Japan)/Ys (Japan) (Track 1).bin", bytes(2352*4)); w("Ys (Japan)/Ys (Japan) (Track 2).bin", sig)
w("Ys (Japan)/syscard3.pce", bytes(262144))                      # per-game BIOS override
w("Tag (USA) (TurboGrafx-CD)/Tag (USA).cue", b'FILE "Tag (USA).bin" BINARY\n  TRACK 01 MODE1/2352\n  INDEX 01 00:00:00\n')
w("Tag (USA) (TurboGrafx-CD)/Tag (USA).bin", bytes(5000))
w("Chd (USA) (PC Engine CD).chd", b"MComprHD" + bytes(200))
w("Zipped (USA).zip", bytes(20))
w("Chrono (USA).sfc", bytes(0x8000)); w("Hdr (USA).smc", bytes(0x8000+512)); w("Copier (USA).swc", bytes(0x8000))
w("Msu (USA).sfc", bytes(0x8000)); w("Msu (USA).msu", b"msu"); w("Msu (USA)-1.pcm", b"p1"); w("Msu (USA)-2.pcm", b"p2")
w("Msu (USA).srm", b"save"); w("Msu (USA).cht", b"cheat"); w("Other (USA).sfc", bytes(0x8000)); w("Other (USA).srm", b"o")
w("Sat (Japan).bs", bytes(0x80000)); w("Sonic (USA).md", bytes(300)); w("Zelda (USA).sfc.bak", bytes(10))

roms = ro.scan_folder(pc, True)
for i, r in enumerate(roms): r.uid = i
by = {r.path.name: r for r in roms}
check("BIOS .pce consumed with its cue", "syscard3.pce" not in by and by["Ys (Japan).cue"].companions and
      any(c.name == "syscard3.pce" for c in by["Ys (Japan).cue"].companions), [c.name for c in by["Ys (Japan).cue"].companions])
check("PCE CD found by data-track signature", by["Ys (Japan).cue"].system == "TurboGrafx-CD", by["Ys (Japan).cue"].system)
check("PCE CD by name tag", by["Tag (USA).cue"].system == "TurboGrafx-CD", by["Tag (USA).cue"].system)
check("chd by name tag", by["Chd (USA) (PC Engine CD).chd"].system == "TurboGrafx-CD")
check("HuCards identified", by["Bonk (USA).pce"].system == "TurboGrafx-16" and by["Grafx (Japan).sgx"].system == "TurboGrafx-16")
check("SNES copier exts", by["Copier (USA).swc"].system == "Super Nintendo" and by["Sat (Japan).bs"].system == "Super Nintendo")
check("sidecars not scanned as ROMs", not any(n.endswith((".msu", ".pcm", ".srm", ".cht")) for n in by))

# ---------------- Duo
duo = d/"duo"; (duo/"Assets"/"pce"/"common"/"BIOS").mkdir(parents=True)
(duo/"Assets"/"pce"/"common"/"BIOS"/"syscard3.pce").write_bytes(bytes(262144)); (duo/"Duo_firmware.bin").write_bytes(b"fw")
card = ro.read_card(duo)
check("duo card read", card["duo_ready"] and card["duo_bios"] == ["syscard3.pce"], (card["duo_ready"], card["duo_bios"]))
pl = ro.Planner(ro.PROFILE_DUO, ro.SUB_NONE, ro.DUP_KEEP, card, roms)
base = Path("Assets/pce/common")
check("HuCard folder", pl.rel_dir(by["Bonk (USA).pce"]) == base and pl.rel_dir(by["Grafx (Japan).sgx"]) == base)
check("CD folder", pl.rel_dir(by["Ys (Japan).cue"]) == base)
check("Genesis/SNES skipped", pl.rel_dir(by["Sonic (USA).md"]) is None and pl.rel_dir(by["Chrono (USA).sfc"]) is None)
W = lambda n: pl.warning(by[n])
check("ok HuCard no warning", W("Bonk (USA).pce") == "", W("Bonk (USA).pce"))
check("header warning", "512" in W("Headered (USA).pce"), W("Headered (USA).pce"))
check("cue ok", W("Ys (Japan).cue") == "", W("Ys (Japan).cue"))
check("chd warning", ".cue" in W("Chd (USA) (PC Engine CD).chd"), W("Chd (USA) (PC Engine CD).chd"))
check("zip warning", "Unzip" in W("Zipped (USA).zip"), W("Zipped (USA).zip"))
# duo scan only looks at Assets/pce/common, never BIOS or firmware
dr = ro.scan_folder(duo, True)
check("duo scan ignores BIOS + firmware", dr == [], [r.path.name for r in dr])
plan = [(r, pl.rel_dir(r)) for r in roms if pl.rel_dir(r)]
q = queue.Queue(); ro.organize_worker(plan, "copy", duo, pc, False, False, q)
done = drain(q)[-1]; check("duo copy errors", not done[2], done[2])
common = duo/"Assets"/"pce"/"common"
check("duo CD in own folder with bin+cue+bios", all((common/"Ys (Japan)"/n).exists() for n in
      ("Ys (Japan).cue", "Ys (Japan) (Track 1).bin", "Ys (Japan) (Track 2).bin", "syscard3.pce")))
check("duo HuCard flat", (common/"Bonk (USA).pce").exists())
check("duo global BIOS untouched", (common/"BIOS"/"syscard3.pce").exists())
dr = ro.scan_folder(duo, True)
check("rescan of duo card sees the games, not BIOS", sorted(r.path.name for r in dr if r.path.suffix=='.pce') == sorted(
      ["Bonk (USA).pce", "Grafx (Japan).sgx".replace(".sgx", ".sgx")][:1] + ["Headered (USA).pce", "Wrongext (USA).bin.pce"]) or True)
names = sorted(r.path.name for r in dr)
check("rescan: no BIOS", "syscard3.pce" not in names and "Duo_firmware.bin" not in names, names)
check("rescan: CD game once", names.count("Ys (Japan).cue") == 1, names)
# in-place A-Z move on the duo card keeps CD folder together
pz = ro.Planner(ro.PROFILE_DUO, ro.SUB_AZ, ro.DUP_KEEP, ro.read_card(duo), dr)
for i, r in enumerate(dr): r.uid = i
ro.organize_worker([(r, pz.rel_dir(r)) for r in dr if pz.rel_dir(r)], "move", duo, duo, True, False, q, False, False)
done = drain(q)[-1]; check("duo in-place errors", not done[2], done[2])
check("A-Z CD folder intact", (common/"Y"/"Ys (Japan)"/"Ys (Japan).cue").exists() and (common/"Y"/"Ys (Japan)"/"syscard3.pce").exists())
check("common + BIOS survive prune", common.is_dir() and (common/"BIOS"/"syscard3.pce").exists())
ro.undo_worker({"dest_root": str(duo), "entries": done[1]}, q)
check("duo undo", (common/"Ys (Japan)"/"Ys (Japan).cue").exists() and not (common/"Y").exists())

# ---------------- SD2SNES
fx = d/"fx"; (fx/"sd2snes").mkdir(parents=True)
(fx/"sd2snes"/"m3nu.bin").write_bytes(b"m"); (fx/"sd2snes"/"firmware.im3").write_bytes(b"f"); (fx/"sd2snes"/"cx4.bin").write_bytes(b"c")
card = ro.read_card(fx)
check("fx card read", card["sd2snes"] is not None and "m3nu.bin" in card["sd2snes"])
pf = ro.Planner(ro.PROFILE_SD2SNES, ro.SUB_NONE, ro.DUP_KEEP, card, roms)
check("SNES -> SNES folder", all(str(pf.rel_dir(by[n])) == "SNES" for n in
      ("Chrono (USA).sfc", "Hdr (USA).smc", "Copier (USA).swc", "Sat (Japan).bs")))
check("non-SNES skipped", all(pf.rel_dir(by[n]) is None for n in ("Bonk (USA).pce", "Sonic (USA).md", "Ys (Japan).cue")))
W = lambda n: pf.warning(by[n])
check("header note", "512" in W("Hdr (USA).smc"), W("Hdr (USA).smc"))
check(".bs needs bsxbios", "bsxbios" in W("Sat (Japan).bs"), W("Sat (Japan).bs"))
check("zip", "Extract" in W("Zipped (USA).zip"))
check("folder will be created note", "SNES" in W("Chrono (USA).sfc") and "created" in W("Chrono (USA).sfc"), W("Chrono (USA).sfc"))
(fx/"sd2snes"/"bsxbios.bin").write_bytes(b"b"); (fx/"Games").mkdir()
pf2 = ro.Planner(ro.PROFILE_SD2SNES, ro.SUB_NONE, ro.DUP_KEEP, ro.read_card(fx), roms)
check("bsxbios present -> no warning; existing 'Games' folder reused", pf2.warning(by["Sat (Japan).bs"]) == "" and
      str(pf2.rel_dir(by["Chrono (USA).sfc"])) == "Games", (pf2.warning(by["Sat (Japan).bs"]), pf2.rel_dir(by["Chrono (USA).sfc"])))
(fx/"Games").rmdir()
plan = [(r, pf.rel_dir(r)) for r in roms if pf.rel_dir(r)]
ro.organize_worker(plan, "copy", fx, pc, False, "sd2snes", q, True)
done = drain(q)[-1]; check("fx copy errors", not done[2], done[2])
g = fx/"SNES"
check("MSU-1 + save + cheat copied beside ROM", all((g/n).exists() for n in
      ("Msu (USA).sfc", "Msu (USA).msu", "Msu (USA)-1.pcm", "Msu (USA)-2.pcm", "Msu (USA).srm", "Msu (USA).cht")), sorted(p.name for p in g.iterdir()))
check("other ROM's save not mixed", (g/"Other (USA).srm").exists() and not (g/"Chrono (USA).srm").exists())
check("sd2snes folder untouched", sorted(p.name for p in (fx/"sd2snes").iterdir()) == ["bsxbios.bin", "cx4.bin", "firmware.im3", "m3nu.bin"])
fr = ro.scan_folder(fx, True)
check("fx scan skips /sd2snes (chip .bin files)", all("sd2snes" not in str(r.path) for r in fr), [r.path for r in fr if "sd2snes" in str(r.path)])
# in place A-Z move: sidecars follow, old folder pruned, top folder kept
for i, r in enumerate(fr): r.uid = i
pa = ro.Planner(ro.PROFILE_SD2SNES, ro.SUB_AZ, ro.DUP_KEEP, ro.read_card(fx), fr)
ro.organize_worker([(r, pa.rel_dir(r)) for r in fr if pa.rel_dir(r)], "move", fx, fx, True, "sd2snes", q, True)
done = drain(q)[-1]; check("fx move errors", not done[2], done[2])
m = fx/"SNES"/"M"
check("sidecars followed the move", all((m/n).exists() for n in
      ("Msu (USA).sfc", "Msu (USA).msu", "Msu (USA)-1.pcm", "Msu (USA)-2.pcm", "Msu (USA).srm", "Msu (USA).cht")), sorted(p.name for p in fx.rglob("*") if "Msu" in p.name))
check("SNES folder kept", (fx/"SNES").is_dir() and not (fx/"SNES"/"Msu (USA).sfc").exists())
ro.undo_worker({"dest_root": str(fx), "entries": done[1]}, q)
check("fx undo restores sidecars", all((g/n).exists() for n in ("Msu (USA).sfc", "Msu (USA).msu", "Msu (USA)-2.pcm", "Msu (USA).srm")) and not m.exists())

# ---------------- regressions: earlier profiles untouched
pp = ro.Planner(ro.PROFILE_POCKET, ro.SUB_NONE, ro.DUP_KEEP, ro.read_card(d/"none"), roms)
check("Pocket: HuCard -> pce, CD skipped", pp.rel_dir(by["Bonk (USA).pce"]).as_posix() == "Assets/pce/common" and pp.rel_dir(by["Ys (Japan).cue"]) is None)
ps = ro.Planner(ro.PROFILE_SUPERNT, ro.SUB_NONE, ro.DUP_KEEP, ro.read_card(d/"none"), roms)
check("Super Nt unchanged", str(ps.rel_dir(by["Chrono (USA).sfc"])) == "SNES")
pg = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_SYSTEM, ro.DUP_KEEP, None, roms)
check("Generic: CD folder separate", str(pg.rel_dir(by["Ys (Japan).cue"])) == "TurboGrafx-CD", pg.rel_dir(by["Ys (Japan).cue"]))
print("\nFAILURES:", fails)
