"""Arcade (MAME / FBNeo) sorting: catver.ini, DATs, folders, no renaming (model side)."""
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
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import rom_organizer as ro
f = 0
def ck(l, ok, d=""):
    global f; f += (not ok); print("OK  " if ok else "FAIL", l, "" if ok else f"-> {d}")


CATVER = """;; CatVer 0.270 / sample
[FOLDER_SETTINGS]
RootFolderIcon mame
[ROOT_FOLDER]

[Category]
sf2=Fighter / Versus
sf2ce=Fighter / Versus
mk=Fighter / Versus * Mature *
1942=Shooter / Flying Vertical
mslug=Shooter / Run and Gun
pacman=Maze / Collect
neogeo=System / BIOS
z80=System / Device
mjgottub=Tabletop / Mahjong * Mature *
slots=Slot Machine / Video Slot
qcrayon=Quiz / Japanese
wackgator=Electromechanical / Misc.
brokengame=Platform / Run Jump

[VerAdded]
sf2=0.26
"""
cats = ro.parse_catver(CATVER)
ck("catver: [Category] entries read", cats.get("sf2") == "Fighter / Versus" and len(cats) == 13, cats)
ck("catver: '* Mature *' stripped", cats["mk"] == "Fighter / Versus")
ck("catver: [VerAdded] ignored", cats["sf2"] != "0.26")
cats2 = ro.parse_catver("[Fighter / Versus]\nsf2\nsf2ce\n\n[Maze / Collect]\npacman\n")
ck("category.ini layout read", cats2 == {"sf2": "Fighter / Versus", "sf2ce": "Fighter / Versus",
                                         "pacman": "Maze / Collect"}, cats2)

LISTXML = """<?xml version="1.0"?>
<!DOCTYPE mame [<!ELEMENT mame (machine+)>]>
<mame build="0.270">
 <machine name="sf2" sourcefile="capcom/cps1.cpp"><description>Street Fighter II</description>
  <rom name="a.bin" size="1"/><driver status="good" emulation="good" savestate="supported"/></machine>
 <machine name="sf2ce" cloneof="sf2" romof="sf2"><driver status="good"/></machine>
 <machine name="sf2j" cloneof="sf2" romof="sf2"><driver status="imperfect"/></machine>
 <machine name="mslug" romof="neogeo"><driver status="good"/></machine>
 <machine name="neogeo" isbios="yes"><driver status="good"/></machine>
 <machine name="z80" isdevice="yes" runnable="no"/>
 <machine name="brokengame"><driver status="preliminary" emulation="preliminary"/></machine>
 <machine name="protgame"><feature type="protection" status="unemulated"/><driver status="good"/></machine>
 <machine name="wackgator" ismechanical="yes"><driver status="good"/></machine>
 <machine name="1942"><driver status="good"/></machine>
 <machine name="1942a" cloneof="1942"><driver status="preliminary"/></machine>
 <machine name="orphan" cloneof="notinlist"><driver status="good"/></machine>
</mame>"""
td = Path(tempfile.mkdtemp())
(td / "mame.xml").write_text(LISTXML)
dat = ro.parse_dat_file(td / "mame.xml")
ck("listxml: all machines", len(dat) == 12, sorted(dat))
ck("listxml: clone parent", dat["sf2ce"].get("parent") == "sf2" and "parent" not in dat["mslug"])
ck("listxml: romof alone is not a clone (Neo Geo BIOS)", "parent" not in dat["mslug"])
ck("listxml: bios / device / mech flags", dat["neogeo"].get("bios") and dat["z80"].get("device")
   and dat["wackgator"].get("mech"))
ck("listxml: unemulated protection", dat["protgame"].get("prot") == 1)

LOGIQX = """<?xml version="1.0"?>
<!DOCTYPE datafile PUBLIC "-//Logiqx//DTD ROM Management Datafile//EN" "http://www.logiqx.com/Dats/datafile.dtd">
<datafile><header><name>FinalBurn Neo - Arcade Games</name></header>
 <game name="neogeo" isbios="yes"><description>Neo Geo</description></game>
 <game name="mslug" romof="neogeo"><description>Metal Slug</description></game>
 <game name="mslugb" cloneof="mslug" romof="mslug"><description>Metal Slug (bootleg)</description></game>
</datafile>"""
(td / "fbneo.dat").write_text(LOGIQX)
fb = ro.parse_dat_file(td / "fbneo.dat")
ck("Logiqx (FBNeo) DAT", fb == {"neogeo": {"bios": 1}, "mslug": {}, "mslugb": {"parent": "mslug"}}, fb)

CMP = """clrmamepro (
\tname "MAME"
)

game (
\tname sf2
\tdescription "Street Fighter II"
\trom ( name sf2.bin size 1 crc 00000000 )
\tdriver ( status good )
)

game (
\tname sf2ce
\tcloneof sf2
\tromof sf2
\tdriver ( status preliminary )
)

resource (
\tname neogeo
)
"""
(td / "cmp.dat").write_text(CMP)
cm = ro.parse_dat_file(td / "cmp.dat")
ck("ClrMamePro DAT", cm == {"sf2": {"status": "good"}, "sf2ce": {"parent": "sf2", "status": "preliminary"},
                            "neogeo": {"bios": 1}}, cm)

info = ro.ArcadeInfo(cats, dat)
ck("working: good / imperfect yes, preliminary / protection no, missing None",
   [info.working(n) for n in ("sf2", "sf2j", "brokengame", "protgame", "pacman")]
   == [True, True, False, False, None])
ck("clone uses its parent's category", ro.ArcadeInfo({"sf2": "Fighter / Versus",
   "sf2ce": "Fighter / 2D"}, dat).category("sf2ce") == "Fighter / Versus")
ck("non-games", [info.non_game(n) for n in ("neogeo", "z80", "mjgottub", "slots", "qcrayon",
   "wackgator", "sf2")] == ["BIOS", "Devices", "Mahjong", "Gambling", "Quiz", "Mechanical", None])
ck("BIOS name list used only without a DAT", ro.ArcadeInfo(cats, {}).non_game("pgm") == "BIOS"
   and ro.ArcadeInfo(cats, {"pgm": {}}).non_game("pgm") is None)


def A(name, system=ro.ARCADE):
    return ro.Rom(Path("/roms/mame") / name, system, 1, "Unknown")


names = ["sf2", "sf2ce", "sf2j", "mslug", "neogeo", "z80", "brokengame", "protgame",
         "wackgator", "1942", "1942a", "orphan", "mjgottub", "pacman", "unlisted"]
roms = [A(n + ".zip") for n in names] + [A("Super Mario World (USA).sfc", "Super Nintendo")]
opts = dict(ro.ARCADE_DEFAULTS)
pl = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_AZ, ro.DUP_KEEP, None, roms, by_maker=False,
                arcade=(info, opts))
where = {r.path.name: pl.rel_dir(r).as_posix() for r in roms}
exp = {
    "sf2.zip": "Arcade/Fighter",
    "sf2ce.zip": "Arcade/Fighter/Clones",
    "sf2j.zip": "Arcade/Fighter/Clones",
    "mslug.zip": "Arcade/Shooter",
    "neogeo.zip": "Arcade/_Non-games/BIOS",
    "z80.zip": "Arcade/_Non-games/Devices",
    "brokengame.zip": "Arcade/_Not working/Platform",
    "protgame.zip": "Arcade/_Not working/_Uncategorized",
    "wackgator.zip": "Arcade/_Non-games/Mechanical",
    "1942.zip": "Arcade/Shooter",
    "1942a.zip": "Arcade/_Not working/Shooter/Clones",
    "orphan.zip": "Arcade/_Uncategorized",  # parent not in the list: not hidden in Clones
    "mjgottub.zip": "Arcade/_Non-games/Mahjong",
    "pacman.zip": "Arcade/Maze",  # no DAT entry: status unknown, kept with the games
    "unlisted.zip": "Arcade/_Uncategorized",
    "Super Mario World (USA).sfc": "Super Nintendo/S",
}
for k, v in exp.items():
    ck(f"default layout: {k} -> {v}", where[k] == v, where[k])

pl2 = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_AZ, ro.DUP_KEEP, None, roms, by_maker=True,
                 arcade=(info, dict(opts, category=ro.ARC_CAT_FULL)))
ck("full category + maker folder", pl2.rel_dir(roms[1]).as_posix() == "Arcade/Arcade/Fighter/Versus/Clones",
   pl2.rel_dir(roms[1]))
off = dict(opts, working=False, category=ro.ARC_CAT_OFF, clones=False, nongames=False)
pl3 = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_AZ, ro.DUP_KEEP, None, roms, arcade=(info, off))
ck("all arcade options off -> normal A-Z folders", pl3.rel_dir(roms[0]).as_posix() == "Arcade/S")
pl4 = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_AZ, ro.DUP_KEEP, None, roms,
                 arcade=(info, dict(off, clones=True)))
ck("clones only", (pl4.rel_dir(roms[0]).as_posix(), pl4.rel_dir(roms[1]).as_posix())
   == ("Arcade", "Arcade/Clones"))
pl5 = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_AZ, ro.DUP_KEEP, None, roms,
                 arcade=(ro.ArcadeInfo(), opts))
ck("no files loaded -> normal folders", pl5.rel_dir(roms[0]).as_posix() == "Arcade/S")
pl6 = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_AZ, ro.DUP_KEEP, None, roms,
                 arcade=(ro.ArcadeInfo({}, dat), opts))
ck("DAT only: no category folders, clones still apart",
   (pl6.rel_dir(roms[0]).as_posix(), pl6.rel_dir(roms[1]).as_posix()) == ("Arcade", "Arcade/Clones"))
dup = A("sf2 (copy).zip"); dup.dup_of = "/roms/mame/sf2.zip"
pl7 = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_AZ, ro.DUP_FOLDER, None, roms + [dup], arcade=(info, opts))
ck("duplicates policy still wins", pl7.rel_dir(dup).as_posix() == "_Duplicates/Arcade")

# never renamed, even with the .pkg rename option on
pl8 = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_AZ, ro.DUP_KEEP, None, roms, rename_pkg=True,
                 arcade=(info, opts))
ck("arcade zips keep their names", all(pl8.file_name(r) == r.path.name for r in roms))
if "rename" in ro.Planner.__init__.__code__.co_varnames and hasattr(ro, "RENAME_PATTERNS"):
    pat = next(iter(ro.RENAME_PATTERNS))
    pl9 = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_AZ, ro.DUP_KEEP, None, roms, rename=pat,
                     arcade=(info, opts))
    ck("'Rename files' pattern skips arcade", all(pl9.file_name(r) == r.path.name
                                                   for r in roms if r.system == ro.ARCADE))

# organize: arcade zips are moved as zips even with Extract archives on
src = td / "src" / "mame"; src.mkdir(parents=True)
for n in ("sf2", "sf2ce"):
    with ro.zipfile.ZipFile(src / f"{n}.zip", "w") as z:
        z.writestr(f"{n}.bin", b"x")
lib = td / "lib"
rr = [A("sf2.zip"), A("sf2ce.zip")]
for r in rr:
    r.path = src / r.path.name
pl10 = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_SYSTEM, ro.DUP_KEEP, None, rr, arcade=(info, opts))
plan = [(r, pl10.rel_dir(r), pl10.file_name(r)) for r in rr]
q = queue.Queue()
ro.organize_worker(plan, "copy", lib, td / "src", False, False, q, extract=True)
ck("organize: copied as zips into category / Clones",
   (lib / "Arcade/Fighter/sf2.zip").is_file() and (lib / "Arcade/Fighter/Clones/sf2ce.zip").is_file()
   and not list(lib.rglob("*.bin")), sorted(p.relative_to(lib).as_posix() for p in lib.rglob("*")))

# load + cache
ro.ARCADE_CACHE = td / "arcade-cache.json"
(td / "catver.ini").write_text(CATVER)
i1, p1 = ro.load_arcade_info(str(td / "catver.ini"), str(td / "mame.xml"))
ck("load_arcade_info reads both", len(i1.cats) == 13 and len(i1.dat) == 12 and not p1, p1)
ck("cache written", ro.ARCADE_CACHE.is_file())
orig = ro.parse_dat_file
ro.parse_dat_file = lambda p: (_ for _ in ()).throw(AssertionError("parsed again"))
i2, p2 = ro.load_arcade_info(str(td / "catver.ini"), str(td / "mame.xml"))
ro.parse_dat_file = orig
ck("second load comes from the cache", i2.dat == i1.dat and not p2, p2)
(td / "bad.xml").write_text("<mame><machine name='x'>")
i3, p3 = ro.load_arcade_info("", str(td / "bad.xml"))
ck("broken DAT reported, not raised", p3 and not i3.dat, p3)
i4, p4 = ro.load_arcade_info(str(td / "missing.ini"), "")
ck("missing file reported", p4 and "missing.ini" in p4[0], p4)

# Rename while sorting (PR 21) never touches arcade zips, and they keep their name slot
plr = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_AZ, ro.DUP_KEEP, None, roms,
                 rename="Title [Region]", arcade=(info, opts))
ck("rename pattern leaves arcade zips alone", plr.file_name(roms[0]) == "sf2.zip", plr.file_name(roms[0]))
ck("rename pattern still applies to other ROMs (region Unknown -> left out)",
   plr.file_name(roms[-1]) == "Super Mario World.sfc", plr.file_name(roms[-1]))
plr2 = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_AZ, ro.DUP_KEEP, None, roms, rename="Title [Region]")
ck("rename pattern without arcade files leaves arcade zips alone", plr2.file_name(roms[0]) == "sf2.zip",
   plr2.file_name(roms[0]))

print("FAILURES:", f)
sys.exit(1 if f else 0)
