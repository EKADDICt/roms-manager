"""Maker tabs (model side): which tab each system lands on, and the counts."""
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


ck("every system has a tab", all(ro.tab_of(s) in ro.TABS for s in ro.ALL_SYSTEMS + ["Unknown"]))
ck("SNES -> Nintendo, PS5 -> Sony, Saturn -> Sega",
   (ro.tab_of("Super Nintendo"), ro.tab_of("Sony PlayStation 5"), ro.tab_of("Sega Saturn"))
   == ("Nintendo", "Sony", "Sega"))
ck("TG-16 -> NEC, Neo Geo -> SNK, Amiga -> Commodore, Arcade -> Arcade",
   [ro.tab_of(s) for s in ("TurboGrafx-16", "Neo Geo", "Commodore Amiga", "Arcade")]
   == ["NEC", "SNK", "Commodore", "Arcade"])
ck("Vectrex, WonderSwan, Unknown -> Other",
   {ro.tab_of(s) for s in ("Vectrex", "WonderSwan", "Unknown")} == {"Other"})
ck("every maker tab is a real maker", set(ro.MAKER_TABS) <= set(ro._MAKER_SOURCES))
ck("All shows everything", all(ro.in_tab(s, ro.TAB_ALL) for s in ro.ALL_SYSTEMS))
A = ro.TAB_ANALOGUE
ck("Analogue: Pocket, Duo, Super Nt, Mega Sg, Nt mini systems",
   all(ro.in_tab(s, A) for s in ("Game Boy Advance", "TurboGrafx-CD", "Super Nintendo",
                                 "Sega Genesis", "Atari 7800", "Megaduck")))
ck("Analogue: no Switch, PS5 or N64",
   not any(ro.in_tab(s, A) for s in ("Nintendo Switch", "Sony PlayStation 5", "Nintendo 64")))
ck("Analogue systems are all known systems", ro.ANALOGUE_SYSTEMS <= set(ro.ALL_SYSTEMS))
c = ro.tab_counts(["Super Nintendo", "Nintendo Switch", "Sony PSP", "Vectrex", "Unknown"])
ck("counts", (c["All"], c["Nintendo"], c["Sony"], c["Other"], c[A], c["Sega"])
   == (5, 2, 1, 2, 1, 0), c)
ck("in_tab agrees with tab_counts", all(
   sum(ro.in_tab(s, t) for s in ["Super Nintendo", "Nintendo Switch", "Sony PSP", "Vectrex",
                                 "Unknown"]) == c[t] for t in ro.TABS))
ck("NSP/XCI tools only on the Nintendo tab",
   [t for t in ro.TABS if ro.switch_tools_on(t)] == ["Nintendo"])
print("FAILURES:", f)
sys.exit(1 if f else 0)
