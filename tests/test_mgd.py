"""SNES .mgd (Multi Game Doctor 2) files: detection, interleaved HiROM, device warnings."""
import sys, types, tempfile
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
fails = 0
def check(label, ok, detail=""):
    global fails; fails += (not ok)
    print(("OK   " if ok else "FAIL "), label, ("" if ok else f"  -> {detail}"))


def snes_rom(size, base, map_mode, dest=1):
    """Headerless SNES image with a valid internal header at `base`."""
    b = bytearray(size)
    b[base:base + 21] = b"TEST GAME".ljust(21)
    b[base + 0x15] = map_mode
    b[base + 0x19] = dest
    comp = 0x1234
    b[base + 0x1C:base + 0x1E] = comp.to_bytes(2, "little")
    b[base + 0x1E:base + 0x20] = (comp ^ 0xFFFF).to_bytes(2, "little")
    return bytes(b)


def mgd_interleave(rom):
    """uCON64 snes_int_blocks: low 32 KB of each 64 KB bank -> second half, high -> first."""
    n = len(rom) // 2
    out = bytearray(len(rom))
    for i in range(len(rom) // 0x10000):
        out[n + i * 0x8000:n + (i + 1) * 0x8000] = rom[i * 0x10000:i * 0x10000 + 0x8000]
        out[i * 0x8000:(i + 1) * 0x8000] = rom[i * 0x10000 + 0x8000:(i + 1) * 0x10000]
    return bytes(out)


d = Path(tempfile.mkdtemp())
src = d / "src"; src.mkdir()
lorom = snes_rom(0x80000, 0x7FC0, 0x20, dest=1)               # 4 Mbit LoROM, USA
hirom = snes_rom(0x100000, 0xFFC0, 0x21, dest=2)              # 8 Mbit HiROM, Europe
files = {
    "Lo Game (USA).mgd": lorom,
    "Hi Game (Europe).mgd": mgd_interleave(hirom),
    "Hi Plain (Europe).sfc": hirom,
    "Hi Swapped (Europe).smc": mgd_interleave(hirom),          # interleaved under another name
    "SF4LOGM.mgd": lorom,                                       # MGD2-style name, no tags
    "SF8HIGM.mgd": mgd_interleave(hirom),
}
for n, data in files.items():
    (src / n).write_bytes(data)

check(".mgd maps to SNES", ro.EXT_TO_SYSTEM.get(".mgd") == "Super Nintendo")
check("interleave test helper puts the header at 0x7FC0",
      mgd_interleave(hirom)[0x7FC0:0x7FC9] == b"TEST GAME")
check("plain HiROM is not interleaved", not ro.snes_interleaved(hirom[:0x10200], len(hirom)))
check("plain LoROM is not interleaved", not ro.snes_interleaved(lorom[:0x10200], len(lorom)))
check("MGD HiROM is interleaved", ro.snes_interleaved(mgd_interleave(hirom)[:0x10200], len(hirom)))
check("small file is never interleaved", not ro.snes_interleaved(lorom[:0x8000], 0x8000))

roms = ro.scan_folder(src, True)
for i, r in enumerate(roms):
    r.uid = i
by = {r.path.name: r for r in roms}
check("all files scanned", sorted(by) == sorted(files), sorted(by))
for n in files:
    check(f"{n}: Super Nintendo", by[n].system == "Super Nintendo", (by[n].system, by[n].how, by[n].note))
check("LoROM .mgd found by header", by["Lo Game (USA).mgd"].how == "Header", by["Lo Game (USA).mgd"].how)
check("interleaved .mgd found by header", by["Hi Game (Europe).mgd"].how == "Header", by["Hi Game (Europe).mgd"].note)
check("bare MGD2 name still SNES by header", by["SF4LOGM.mgd"].how == "Header", by["SF4LOGM.mgd"].how)
check("region from LoROM .mgd header", ro.detect_region(src / "SF4LOGM.mgd", "Super Nintendo")[0] == "USA",
      ro.detect_region(src / "SF4LOGM.mgd", "Super Nintendo"))
check("region from interleaved .mgd header", by["SF8HIGM.mgd"].region == "Europe",
      (by["SF8HIGM.mgd"].region, by["SF8HIGM.mgd"].region_how))
check("layout flags", (by["Hi Game (Europe).mgd"].hdr, by["Hi Swapped (Europe).smc"].hdr,
                       by["Lo Game (USA).mgd"].hdr, by["Hi Plain (Europe).sfc"].hdr)
      == ("interleaved", "interleaved", "", ""),
      [(n, r.hdr) for n, r in by.items()])

# .mgd without a readable SNES header falls back to the extension
(src / "Odd.mgd").write_bytes(bytes(0x20000))
sysname, how, _ = ro.identify(src / "Odd.mgd", src, 0x20000)
check("headerless .mgd -> SNES by extension", (sysname, how) == ("Super Nintendo", "Extension"), (sysname, how))

# ---------------- device warnings
none = ro.read_card(d / "none")
fx = ro.Planner(ro.PROFILE_SD2SNES, ro.SUB_NONE, ro.DUP_KEEP, none, roms)
W = lambda pl, n: pl.warning(by[n])
check("SD2SNES places .mgd in SNES", str(fx.rel_dir(by["Lo Game (USA).mgd"])) == "SNES", fx.rel_dir(by["Lo Game (USA).mgd"]))
check("SD2SNES: LoROM .mgd -> rename", "rename to .sfc" in W(fx, "Lo Game (USA).mgd"), W(fx, "Lo Game (USA).mgd"))
check("SD2SNES: interleaved -> convert", "Interleaved" in W(fx, "Hi Game (Europe).mgd"), W(fx, "Hi Game (Europe).mgd"))
check("SD2SNES: interleaved .smc flagged too", "Interleaved" in W(fx, "Hi Swapped (Europe).smc"), W(fx, "Hi Swapped (Europe).smc"))
check("SD2SNES: plain HiROM fine", "Interleaved" not in W(fx, "Hi Plain (Europe).sfc"), W(fx, "Hi Plain (Europe).sfc"))

nt = ro.Planner(ro.PROFILE_SUPERNT, ro.SUB_NONE, ro.DUP_KEEP, none, roms)
check("Super Nt places .mgd in SNES", str(nt.rel_dir(by["Lo Game (USA).mgd"])) == "SNES", nt.rel_dir(by["Lo Game (USA).mgd"]))
check("Super Nt: LoROM .mgd -> rename", "Rename to .sfc" in W(nt, "Lo Game (USA).mgd"), W(nt, "Lo Game (USA).mgd"))
check("Super Nt: interleaved -> convert", "Interleaved" in W(nt, "Hi Game (Europe).mgd"), W(nt, "Hi Game (Europe).mgd"))
check("Super Nt: plain .sfc no warning", W(nt, "Hi Plain (Europe).sfc") == "", W(nt, "Hi Plain (Europe).sfc"))

sc = ro.Planner(ro.PROFILE_SC64, ro.SUB_NONE, ro.DUP_KEEP, none, roms)
check("SC64: interleaved flagged", "Interleaved" in W(sc, "Hi Swapped (Europe).smc"), W(sc, "Hi Swapped (Europe).smc"))
check("SC64: .mgd extension flagged", ".sfc" in W(sc, "Lo Game (USA).mgd"), W(sc, "Lo Game (USA).mgd"))

check("Analogue + Nintendo tabs list .mgd games",
      ro.tab_of("Super Nintendo") == "Nintendo" and "Super Nintendo" in ro.ANALOGUE_SYSTEMS)

print("\nFAILURES:", fails)
