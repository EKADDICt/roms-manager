"""Region / type filters of the ROM list (model side)."""
import sys, types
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


def R(name, system="Super Nintendo", pkg=None):
    return ro.Rom(Path("/x") / name, system, 1, ro.parse_region(name), pkg=pkg)


B = ro.region_buckets
ck("USA", B("USA") == {"USA"})
ck("USA/Europe -> both", B("USA/Europe") == {"USA", "Europe"})
ck("Germany -> Europe, China -> Asia, Canada -> USA",
   (B("Germany"), B("China"), B("Canada")) == ({"Europe"}, {"Asia"}, {"USA"}))
ck("Australia -> Other, empty -> Unknown", B("Australia") == {"Other"} and B("") == {"Unknown"})
ck("every bucket is a filter value", all(b in ro.FILTER_REGIONS for b in
   set(ro._REGION_BUCKET.values()) | {"Other"}))

T = ro.rom_type
ck("plain No-Intro name -> Games", T(R("Super Mario World (USA).sfc")) == "Games")
ck("(Beta) -> Betas & Prototypes", T(R("Star Fox 2 (Japan) (Beta).sfc")) == "Betas & Prototypes")
ck("(Demo) -> Demos", T(R("Kirby (USA) (Demo).sfc")) == "Demos")
ck("[T+Eng] -> Hacks & Translations", T(R("Mother 3 (Japan) [T+Eng].gba")) == "Hacks & Translations")
ck("(Unl) -> Unlicensed", T(R("Pirate Game (Unl).nes")) == "Unlicensed")
S = "Nintendo Switch"
ck("Switch base title ID -> Games", T(R("Zelda [01007EF00011E000][v0].nsp", S)) == "Games")
ck("Switch title ID ending 800 -> Updates", T(R("Zelda [01007EF00011E800][v786432].nsz", S)) == "Updates")
ck("Switch other title ID -> DLC", T(R("Zelda [01007EF00011F001][v0].nsp", S)) == "DLC")
ck("Switch [UPD] tag -> Updates", T(R("Mario Kart [UPD].nsp", S)) == "Updates")
ck("Switch [DLC] tag -> DLC", T(R("Mario Kart [DLC].nsz", S)) == "DLC")
ck("PS4 pkg kinds", [T(R("a.pkg", ro.PS4, {"kind": k})) for k in ("Game", "Update", "DLC", "Theme")]
   == ["Games", "Updates", "DLC", "Apps & other"])
ck("every type is a filter value", all(T(R(n)) in ro.FILTER_TYPES for n in
   ("a (Proto).sfc", "a (Homebrew).sfc", "a (Hack).sfc", "a.sfc")))

P = ro.passes_filters
usa_eu = R("Sonic (USA, Europe).md", "Sega Genesis")
jp = R("Rockman (Japan).nes", "Nintendo NES")
beta = R("Star Fox 2 (Japan) (Beta).sfc")
ck("nothing hidden -> shown", P(usa_eu) and P(jp) and P(beta))
ck("hide Japan -> Japan-only hidden", not P(jp, {"Japan"}))
ck("hide Europe -> USA/Europe still shown (USA is on)", P(usa_eu, {"Europe"}))
ck("hide USA + Europe -> USA/Europe hidden", not P(usa_eu, {"USA", "Europe"}))
ck("hide Betas -> beta hidden, games shown", not P(beta, (), {"Betas & Prototypes"})
   and P(jp, (), {"Betas & Prototypes"}))
ck("region and type combine", not P(beta, {"USA"}, {"Betas & Prototypes"}) and not P(beta, {"Japan"}, ()) and P(usa_eu, {"Japan"}, {"Demos"}))
ck("unknown region hidden with Unknown", not P(R("Game.sfc"), {"Unknown"}))
print("FAILURES:", f)
sys.exit(1 if f else 0)
