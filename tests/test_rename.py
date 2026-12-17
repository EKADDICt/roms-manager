"""Rename while sorting: the same parts in different orders, safe names, collisions."""
import sys, types, tempfile, queue
from pathlib import Path
try:
    import tkinter
except Exception:
    for n in ("tkinter", "tkinter.ttk", "tkinter.filedialog", "tkinter.messagebox"):
        sys.modules[n] = types.ModuleType(n)
    sys.modules["tkinter"].Tk = object
    for n in ("filedialog", "messagebox", "ttk"):
        setattr(sys.modules["tkinter"], n, sys.modules["tkinter." + n])
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import rom_organizer as ro
f = 0
def ck(l, ok, d=""):
    global f; f += (not ok); print("OK  " if ok else "FAIL", l, "" if ok else f"-> {d}")


def rom(name, system="Super Nintendo", region="USA", **kw):
    return ro.Rom(Path("/src") / name, system, 1, region, **kw)


snes = rom("Chrono Trigger (USA) (Rev 1).sfc")
sw = rom("Zelda BOTW [01007EF00011E000][v0].nsp", "Nintendo Switch", "World")
upd = rom("Zelda BOTW [01007EF00011E800][v786432].nsp", "Nintendo Switch", "World")
pkg = rom("x.pkg", "Sony PlayStation 4", "USA",
          pkg={"title": "Bloodborne", "title_id": "CUSA00900", "kind": "Update", "version": "01.09"})
disc = rom("Final Fantasy VII (USA) (Disc 1).chd", "Sony PlayStation", "USA")
multi = rom("Sonic (USA, Europe) (En,Fr).md", "Sega Genesis", "USA/Europe")
unk = rom("Homebrew Thing.gba", "Game Boy Advance", "Unknown")

N = lambda r, p: ro.renamed_file(r, p)
ck("keep = no rename", N(snes, ro.RENAME_KEEP) == "")
ck("Title [Region]", N(snes, "Title [Region]") == "Chrono Trigger [USA].sfc", N(snes, "Title [Region]"))
ck("[Region] Title", N(snes, "[Region] Title") == "[USA] Chrono Trigger.sfc", N(snes, "[Region] Title"))
ck("Title [ID] [vVersion] no ID", N(snes, "Title [ID] [vVersion]") == "Chrono Trigger [Rev 1].sfc",
   N(snes, "Title [ID] [vVersion]"))
ck("Switch Title [ID] [v]", N(sw, "Title [ID] [vVersion]") == "Zelda BOTW [01007EF00011E000] [v0].nsp",
   N(sw, "Title [ID] [vVersion]"))
ck("Switch [ID] Title [v]", N(sw, "[ID] Title [vVersion]") == "[01007EF00011E000] Zelda BOTW [v0].nsp",
   N(sw, "[ID] Title [vVersion]"))
ck("Switch update keeps its kind", N(upd, "Title [Region]") == "Zelda BOTW [Update] [World].nsp",
   N(upd, "Title [Region]"))
ck("full order", N(sw, "Title [Region] [ID] [vVersion]") == "Zelda BOTW [World] [01007EF00011E000] [v0].nsp",
   N(sw, "Title [Region] [ID] [vVersion]"))
ck("[ID] [Region] Title [v]", N(sw, "[ID] [Region] Title [vVersion]")
   == "[01007EF00011E000] [World] Zelda BOTW [v0].nsp", N(sw, "[ID] [Region] Title [vVersion]"))
ck("pkg parts", N(pkg, "[ID] Title [vVersion]") == "[CUSA00900] Bloodborne [Update] [v01.09].pkg",
   N(pkg, "[ID] Title [vVersion]"))
ck("disc tag stays with title", N(disc, "[Region] Title") == "[USA] Final Fantasy VII (Disc 1).chd",
   N(disc, "[Region] Title"))
ck("multi region, languages kept", N(multi, "Title [Region]") == "Sonic (En,Fr) [USA, Europe].md",
   N(multi, "Title [Region]"))
ck("unknown region left out", N(unk, "[Region] Title") == "Homebrew Thing.gba", N(unk, "[Region] Title"))
bad = rom('What?: "Game" <1> (USA).sfc')
ck("filesystem-safe", N(bad, "Title [Region]") == "What__ _Game_ _1_ [USA].sfc", N(bad, "Title [Region]"))
long = rom("A" * 300 + " (USA).sfc")
ck("length capped", len(Path(N(long, "Title [Region]")).stem) <= ro.RENAME_MAX)
con = rom("CON.nes", "Nintendo NES", "Unknown")
ck("reserved name avoided", N(con, "Title [Region]") == "CON_.nes", N(con, "Title [Region]"))
cue = rom("Game (USA).cue", "Sony PlayStation", companions=[Path("/src/Game (USA).bin")])
ck("disc sets keep their names", N(cue, "Title [Region]") == "")

# planner: default unchanged, collisions numbered
a = rom("Tetris (USA).gb", "Game Boy")
b = rom("Tetris (USA) (Rev 1).gb", "Game Boy")
c = rom("Tetris [USA].gb", "Game Boy")  # already has the name the pattern makes
d = rom("Tetris (U).gb", "Game Boy")
roms = [a, b, c, d]
p0 = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_SYSTEM, ro.DUP_KEEP, None, roms)
ck("default keeps names", [p0.file_name(r) for r in roms] == [r.path.name for r in roms])
p1 = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_SYSTEM, ro.DUP_KEEP, None, roms, rename="Title [Region]")
names = [p1.file_name(r) for r in roms]
ck("collisions numbered", names == ["Tetris [USA].gb", "Tetris [USA] (2).gb", "Tetris [USA] (3).gb",
                                    "Tetris [USA] (4).gb"], names)
ck("all distinct", len({n.lower() for n in names}) == 4, names)
p2 = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_SYSTEM, ro.DUP_KEEP, None, roms, rename="Title [ID] [vVersion]")
ck("version keeps them apart", p2.file_name(b) == "Tetris [Rev 1].gb", p2.file_name(b))
pk = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_SYSTEM, ro.DUP_KEEP, None, [pkg], rename_pkg=True)
ck("old pkg checkbox unchanged", pk.file_name(pkg) == "Bloodborne [CUSA00900] [Update] [v01.09].pkg",
   pk.file_name(pkg))
ck("unknown pattern falls back", ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_SYSTEM, ro.DUP_KEEP, None, roms,
                                            rename="nope").file_name(a) == a.path.name)

# end to end: rename on disk, existing file not overwritten, undo restores
with tempfile.TemporaryDirectory() as t:
    src, dst = Path(t) / "src", Path(t) / "dst"
    src.mkdir()
    (src / "Chrono Trigger (USA) (Rev 1).sfc").write_bytes(b"x" * 1024)
    (dst / "Super Nintendo").mkdir(parents=True)
    (dst / "Super Nintendo" / "[USA] Chrono Trigger.sfc").write_bytes(b"old")
    r = ro.Rom(src / "Chrono Trigger (USA) (Rev 1).sfc", "Super Nintendo", 1024, "USA")
    pl = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_SYSTEM, ro.DUP_KEEP, None, [r], rename="[Region] Title")
    q = queue.Queue()
    ro.organize_worker([(r, pl.rel_dir(r), pl.file_name(r))], "move", dst, src, False, False, q)
    msgs = []
    while not q.empty():
        msgs.append(q.get())
    end = msgs[-1]
    ck("no errors", not end[2], end[2])
    ck("existing file untouched", (dst / "Super Nintendo" / "[USA] Chrono Trigger.sfc").read_bytes() == b"old")
    ck("renamed copy numbered", (dst / "Super Nintendo" / "[USA] Chrono Trigger (1).sfc").exists(),
       list((dst / "Super Nintendo").iterdir()))
    q = queue.Queue()
    ro.undo_worker({"entries": end[1], "dest_root": str(dst)}, q)
    ck("undo restores original name", (src / "Chrono Trigger (USA) (Rev 1).sfc").exists())

print("FAILURES:", f)
sys.exit(1 if f else 0)
