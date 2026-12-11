import sys, types, tempfile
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
rt = ro.release_type
ck("official", rt("Sonic (USA)") == "Official" and rt("Hackers (USA) (Rev A)") == "Official")
ck("hack/translation", rt("Mario (USA) (Hack)") == "Hacks & Translations" and rt("Chrono [T+Eng v1.0]") == "Hacks & Translations")
ck("beta/proto/demo/unl/homebrew", rt("Game (USA) (Beta)") == "Betas & Prototypes" and rt("Game (Japan) (Proto)") == "Betas & Prototypes"
   and rt("Game (USA) (Demo)") == "Demos" and rt("Game (USA) (Unl)") == "Unlicensed" and rt("Game (World) (Aftermarket) (Homebrew)") == "Homebrew", 
   [rt(x) for x in ("Game (USA) (Beta)","Game (Japan) (Proto)","Game (USA) (Demo)","Game (USA) (Unl)","Game (World) (Aftermarket)")])
lg = ro.letter_group
ck("groups", [lg(x) for x in ("Axelay","Eternal","Zelda","Mario","1942","Pac","Quake","Ultima")] == ["A-D","E-H","Z" and "U-Z","M-P","#","M-P","Q-T","U-Z"],
   [lg(x) for x in ("Axelay","Eternal","Zelda","Mario","1942","Pac","Quake","Ultima")])
class R:  # minimal ROM stand-in
    def __init__(s, n, region="USA", system="Super Nintendo"): s.path=Path(n); s.region=region; s.system=system; s.dup_of=None; s.size=1; s.companions=[]; s.hdr=""
roms = [R("Axelay (USA).sfc"), R("Zelda (Europe).sfc", "Europe"), R("Hack (USA) (Hack).sfc"), R("Beta (Japan) (Beta).sfc", "Japan")]
for st, want in [(ro.SUB_REGION_AZ, ["SNES/USA/A", "SNES/Europe/Z", "SNES/USA/H", "SNES/Japan/B"]),
                 (ro.SUB_GROUPS, ["SNES/A-D", "SNES/U-Z", "SNES/E-H", "SNES/A-D"]),
                 (ro.SUB_TYPE, ["SNES/Official", "SNES/Official", "SNES/Hacks & Translations", "SNES/Betas & Prototypes"])]:
    p = ro.Planner(ro.PROFILE_SD2SNES, st, ro.DUP_KEEP, None, roms)
    got = [str(p.rel_dir(r)).replace("\\", "/") for r in roms]
    ck(st, got == want, got)
pg = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_REGION_AZ, ro.DUP_KEEP, None, roms)
ck("generic System/Region/A-Z", str(pg.rel_dir(roms[0])).replace("\\", "/") == "Super Nintendo/USA/A", pg.rel_dir(roms[0]))
pp = ro.Planner(ro.PROFILE_POCKET, ro.SUB_REGION_AZ, ro.DUP_KEEP, None, roms)
ck("Pocket nested", str(pp.rel_dir(roms[0])).replace("\\", "/") == "Assets/snes/common/USA/A", pp.rel_dir(roms[0]))
print("FAILURES:", f)
