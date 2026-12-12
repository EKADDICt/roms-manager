import sys, types, tempfile, queue, shutil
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
    global fails
    fails += (not ok)
    print(("OK   " if ok else "FAIL "), label, ("" if ok else f"  -> {detail}"))

d = Path(tempfile.mkdtemp()); pc = d/"pc"; sd = d/"sd"; pc.mkdir()
Z, V, N = b"\x80\x37\x12\x40", b"\x37\x80\x40\x12", b"\x40\x12\x37\x80"
def mk(name, data): (pc/name).write_bytes(data)
body = bytes(0x1000)
mk("Mario64 (USA).z64", Z+body); mk("Starfox (USA).z64", V+body); mk("Zelda (USA).n64", N+body)
mk("Odd (USA).bin", Z+body); mk("Badsize (USA).z64", Z+bytes(0x1001))
mk("Disk (Japan).ndd", bytes(0x3000))
mk("Mario (USA).nes", b"NES\x1a"+bytes([2,1,0,0])+bytes(64)); mk("NoHeader (USA).nes", bytes(200))
mk("Chrono (USA).sfc", bytes(0x400)); mk("Tetris (World).gb", bytes(300)); mk("Pac (USA).gg", bytes(300))
mk("Alex (USA).sms", bytes(300)); mk("Hang.sg", bytes(300)); mk("Channel (USA).chf", bytes(300))
mk("Sonic (USA).md", bytes(300)); mk("Pack (USA) (NES).zip", bytes(50)); mk("Old (USA).7z", bytes(50))
mk("Mario64 (USA).sav", bytes(10))   # PC-side save must never be treated as a ROM

# SC64 card: menu + two emulators, no IPL, existing N64 folder
(sd/"menu"/"emulators").mkdir(parents=True); (sd/"menu"/"64ddipl").mkdir()
for e in ("neon64bu.rom", "sodium64.z64"): (sd/"menu"/"emulators"/e).write_bytes(b"emu")
(sd/"menu"/"metadata").mkdir(); (sd/"sc64menu.n64").write_bytes(b"menu"); (sd/"N64").mkdir()

card = ro.read_card(sd)
check("card: menu detected", card["has_menu"] and card["emulators"] == ["neon64bu.rom", "sodium64.z64"] and card["ipl"] == [])
roms = ro.scan_folder(pc, True)
for i, r in enumerate(roms): r.uid = i
by = {r.path.name: r for r in roms}
check("PC .sav ignored", "Mario64 (USA).sav" not in by)
check("systems", by["Odd (USA).bin"].system == "Nintendo 64" and by["Disk (Japan).ndd"].system == "Nintendo 64DD"
      and by["Channel (USA).chf"].system == "Fairchild Channel F" and by["Hang.sg"].system == "Sega SG-1000",
      {k: v.system for k, v in by.items()})
check("N64 byte order read", (by["Mario64 (USA).z64"].hdr, by["Starfox (USA).z64"].hdr, by["Zelda (USA).n64"].hdr) == ("z64","v64","n64"))

pl = ro.Planner(ro.PROFILE_SC64, ro.SUB_AUTO, ro.DUP_KEEP, card, roms)
exp_dir = {"Mario64 (USA).z64":"N64","Disk (Japan).ndd":"64DD","Mario (USA).nes":"NES","Chrono (USA).sfc":"snes_rom",
           "Tetris (World).gb":"GBC","Pac (USA).gg":"smsPlus64","Alex (USA).sms":"smsPlus64","Hang.sg":"smsPlus64",
           "Channel (USA).chf":"ChannelF","Pack (USA) (NES).zip":"NES"}
for n, want in exp_dir.items():
    got = pl.rel_dir(by[n]); check(f"folder {n:24} -> {want}", str(got) == want, got)
check("Genesis unsupported", pl.rel_dir(by["Sonic (USA).md"]) is None)
check("existing 'N64' folder reused", str(pl.rel_dir(by["Zelda (USA).n64"])) == "N64")
W = lambda n: pl.warning(by[n])
check("ok N64 no warning", W("Mario64 (USA).z64") == "", W("Mario64 (USA).z64"))
check("ext/order mismatch", "v64" in W("Starfox (USA).z64"), W("Starfox (USA).z64"))
check(".bin N64 -> menu expects", W("Odd (USA).bin").startswith("Menu expects"), W("Odd (USA).bin"))
check("bad dump size", "multiple of 4" in W("Badsize (USA).z64"), W("Badsize (USA).z64"))
check("no IPL warning", "64ddipl" in W("Disk (Japan).ndd"), W("Disk (Japan).ndd"))
check("NES ok / bad header", W("Mario (USA).nes") == "" and "iNES" in W("NoHeader (USA).nes"))
check("SNES emulator present", W("Chrono (USA).sfc") == "")
check("GB emulator missing", "gb.v64" in W("Tetris (World).gb"), W("Tetris (World).gb"))
check("SMS/GG share smsPlus64.z64", "smsPlus64.z64" in W("Pac (USA).gg") and "smsPlus64.z64" in W("Alex (USA).sms"))
check("Channel F emulator missing", "Press-F.z64" in W("Channel (USA).chf"))
check("zip fine, 7z flagged", W("Pack (USA) (NES).zip") == "" and "Extract" in W("Old (USA).7z"))

# --- per-game folders + saves dirs, copy PC -> card
pg = ro.Planner(ro.PROFILE_SC64, ro.SUB_AUTO, ro.DUP_KEEP, card, roms, game_folders=True)
check("per-game rel dir", pg.rel_dir(by["Mario64 (USA).z64"]).as_posix() == "N64/Mario64 (USA)", pg.rel_dir(by["Mario64 (USA).z64"]))
plan = [(r, pg.rel_dir(r)) for r in roms if pg.rel_dir(r)]
q = queue.Queue(); ro.organize_worker(plan, "copy", sd, pc, False, False, q, True, True)
msgs = []
while not q.empty(): msgs.append(q.get())
done = msgs[-1]; check("copy errors", not done[2], done[2])
for rel in ["N64/Mario64 (USA)/Mario64 (USA).z64", "N64/Mario64 (USA)/saves", "snes_rom/Chrono (USA)/Chrono (USA).sfc",
            "GBC/Tetris (World)/Tetris (World).gb", "smsPlus64/Pac (USA)/Pac (USA).gg", "64DD/Disk (Japan)/Disk (Japan).ndd",
            "ChannelF/Channel (USA)/saves"]:
    check(f"card has {rel}", (sd/rel).exists())
check("menu files untouched", (sd/"menu"/"emulators"/"neon64bu.rom").exists() and (sd/"sc64menu.n64").exists())

# --- card scan ignores menu/, emulators, saves
cr = ro.scan_folder(sd, True)
names = sorted(r.path.name for r in cr)
check("card scan: no menu/emulator/save files", not any(n in names for n in ("sc64menu.n64","neon64bu.rom","sodium64.z64")) and "Mario64 (USA).sav" not in names, names)
check("card scan finds the copied ROMs", "Mario64 (USA).z64" in names and "Chrono (USA).sfc" in names)

# --- in-place: per-game -> A-Z + per-game, saves migrate, old folder pruned
(sd/"N64"/"Mario64 (USA)"/"saves"/"Mario64 (USA).sav").write_bytes(b"save")
for i, r in enumerate(cr): r.uid = i
card2 = ro.read_card(sd)
pz = ro.Planner(ro.PROFILE_SC64, ro.SUB_AZ, ro.DUP_KEEP, card2, cr, game_folders=True)
plan = [(r, pz.rel_dir(r)) for r in cr if pz.rel_dir(r)]
ro.organize_worker(plan, "move", sd, sd, True, "sc64", q, True, True)
msgs = []
while not q.empty(): msgs.append(q.get())
done = msgs[-1]; check("in-place errors", not done[2], done[2])
check("ROM moved to A-Z folder", (sd/"N64"/"M"/"Mario64 (USA)"/"Mario64 (USA).z64").exists())
check("save followed the ROM", (sd/"N64"/"M"/"Mario64 (USA)"/"saves"/"Mario64 (USA).sav").exists())
check("old game folder pruned, N64 kept", not (sd/"N64"/"Mario64 (USA)").exists() and (sd/"N64").is_dir())
check("top folders intact", all((sd/x).is_dir() for x in ("N64","snes_rom","GBC","menu")))
# --- undo restores everything
ro.undo_worker({"dest_root": str(sd), "entries": done[1]}, q)
check("undo: ROM back", (sd/"N64"/"Mario64 (USA)"/"Mario64 (USA).z64").exists() and not (sd/"N64"/"M").exists(),
      sorted(str(p.relative_to(sd)) for p in (sd/"N64").rglob("*")))
check("undo: save back", (sd/"N64"/"Mario64 (USA)"/"saves"/"Mario64 (USA).sav").exists())

# --- flat card with saves/ folder and alongside saves -> per-game migration
flat = d/"flat"; (flat/"menu").mkdir(parents=True); (flat/"sc64menu.n64").write_bytes(b"m")
(flat/"snes_rom"/"saves").mkdir(parents=True)
(flat/"snes_rom"/"A (USA).sfc").write_bytes(bytes(400)); (flat/"snes_rom"/"B (USA).sfc").write_bytes(bytes(401))
(flat/"snes_rom"/"saves"/"A (USA).sav").write_bytes(b"a"); (flat/"snes_rom"/"B (USA).sav").write_bytes(b"b")
fr = ro.scan_folder(flat, True)
check("flat scan finds only the 2 ROMs", sorted(r.path.name for r in fr) == ["A (USA).sfc", "B (USA).sfc"], [r.path.name for r in fr])
for i, r in enumerate(fr): r.uid = i
pf = ro.Planner(ro.PROFILE_SC64, ro.SUB_NONE, ro.DUP_KEEP, ro.read_card(flat), fr, game_folders=True)
ro.organize_worker([(r, pf.rel_dir(r)) for r in fr], "move", flat, flat, True, "sc64", q, True, False)
while not q.empty(): msgs = [q.get()]
check("saves/ save moved into game folder", (flat/"snes_rom"/"A (USA)"/"saves"/"A (USA).sav").exists())
check("alongside save stays alongside", (flat/"snes_rom"/"B (USA)"/"B (USA).sav").exists())
check("empty old saves/ removed", not (flat/"snes_rom"/"saves").exists())

# --- regressions: Pocket / jailbreak planners still behave
pp = ro.Planner(ro.PROFILE_POCKET, ro.SUB_AUTO, ro.DUP_KEEP, ro.read_card(d/"nonexistent"), roms)
check("Pocket planner unchanged", pp.rel_dir(by["Mario (USA).nes"]).as_posix() == "Assets/nes/common")
pn = ro.Planner(ro.PROFILE_NTMINI, ro.SUB_NONE, ro.DUP_KEEP, ro.read_card(d/"nonexistent"), roms)
check("Nt mini planner unchanged", str(pn.rel_dir(by["Mario (USA).nes"])) == "NES" and pn.rel_dir(by["Mario64 (USA).z64"]) is None)
print("\nFAILURES:", fails)
