"""SNES .mgd (Multi Game Doctor 2) files: detection, interleaved HiROM, device warnings."""
import sys, types, tempfile, queue, os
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

# ---------------- device cards: names, warnings, conversion
none = ro.read_card(d / "none")
W = lambda pl, n: pl.warning(by[n])
fx = ro.Planner(ro.PROFILE_SD2SNES, ro.SUB_NONE, ro.DUP_KEEP, none, roms)
check("SD2SNES places .mgd in SNES", str(fx.rel_dir(by["Lo Game (USA).mgd"])) == "SNES", fx.rel_dir(by["Lo Game (USA).mgd"]))
fixes = {n: fx.snes_fix(by[n]) for n in files}
check("fix kinds", fixes == {"Lo Game (USA).mgd": "rename", "Hi Game (Europe).mgd": "deinterleave",
                             "Hi Plain (Europe).sfc": "", "Hi Swapped (Europe).smc": "deinterleave",
                             "SF4LOGM.mgd": "rename", "SF8HIGM.mgd": "deinterleave"}, fixes)
names = {n: fx.file_name(by[n]) for n in files}
check("card names end in .sfc", names["Lo Game (USA).mgd"] == "Lo Game (USA).sfc"
      and names["Hi Swapped (Europe).smc"] == "Hi Swapped (Europe).sfc"
      and names["Hi Plain (Europe).sfc"] == "Hi Plain (Europe).sfc", names)
for n in files:
    check(f"SD2SNES: no warning for {n} (fixed on the way)",
          "Interleaved" not in W(fx, n) and "rename" not in W(fx, n), W(fx, n))
gen = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_SYSTEM, ro.DUP_KEEP, None, roms)
check("Generic keeps .mgd as is", gen.snes_fix(by["Hi Game (Europe).mgd"]) == ""
      and gen.file_name(by["Hi Game (Europe).mgd"]) == "Hi Game (Europe).mgd")

nt = ro.Planner(ro.PROFILE_SUPERNT, ro.SUB_NONE, ro.DUP_KEEP, none, roms)
check("Super Nt places .mgd in SNES", str(nt.rel_dir(by["Lo Game (USA).mgd"])) == "SNES")
check("Super Nt: converted files have no warning",
      all(W(nt, n) == "" for n in files), {n: W(nt, n) for n in files})
check("Super Nt names .sfc", nt.file_name(by["SF8HIGM.mgd"]) == "SF8HIGM.sfc")
sc = ro.Planner(ro.PROFILE_SC64, ro.SUB_NONE, ro.DUP_KEEP, none, roms)
check("SC64: .mgd becomes .sfc, no ext warning", ".sfc" not in W(sc, "Lo Game (USA).mgd")
      and sc.file_name(by["Lo Game (USA).mgd"]) == "Lo Game (USA).sfc", W(sc, "Lo Game (USA).mgd"))

# odd-sized interleaved file: can't convert, keeps its warning
(src / "Odd Size.mgd").write_bytes(mgd_interleave(hirom) + bytes(0x8000))
odd = ro.scan_folder(src, True)
oddr = next(r for r in odd if r.path.name == "Odd Size.mgd")
fo = ro.Planner(ro.PROFILE_SD2SNES, ro.SUB_NONE, ro.DUP_KEEP, none, odd)
check("odd size: flagged, not converted", oddr.hdr == "interleaved" and fo.snes_fix(oddr) == ""
      and "uCON64" in fo.warning(oddr), (oddr.hdr, fo.snes_fix(oddr), fo.warning(oddr)))
(src / "Odd Size.mgd").unlink()

# deinterleave round trips (standard, 24 Mbit, Extended HiROM) using uCON64's forward schemes
MB = 0x20000
def ucon_interleave(rom):
    size = len(rom); out = bytearray(size)
    def blocks(srcoff, lo, hi, n):
        for k in range(n):
            out[lo + k * 0x8000:lo + (k + 1) * 0x8000] = rom[srcoff + k * 0x10000:srcoff + k * 0x10000 + 0x8000]
            out[hi + k * 0x8000:hi + (k + 1) * 0x8000] = rom[srcoff + k * 0x10000 + 0x8000:srcoff + (k + 1) * 0x10000]
    if size == 24 * MB:
        blocks(0, 16 * MB, 0, 16 * MB // 0x10000)
        blocks(16 * MB, 12 * MB, 8 * MB, (size - 16 * MB) // 0x10000)
    elif size > 32 * MB:
        size2 = size - 32 * MB
        blocks(0, size2 + 16 * MB, size2, 32 * MB // 0x10000)
        blocks(32 * MB, size2 // 2, 0, size2 // 0x10000)
    else:
        blocks(0, size // 2, 0, size // 0x10000)
    return bytes(out)
for mbit in (8, 16, 24, 32, 48):
    rom = bytes((i * 7 + (i >> 15)) & 0xFF for i in range(mbit * MB))
    il = ucon_interleave(rom)
    check(f"{mbit} Mbit: deinterleave matches the original", ro.snes_deinterleave(il) == rom)
    check(f"{mbit} Mbit: reinterleave restores the file", ro.snes_reinterleave(rom) == il)
check("copier header dropped", ro.snes_deinterleave(bytes(512) + mgd_interleave(hirom)) == hirom)

# copy to an SD2SNES card: interleaved -> plain .sfc, .mgd renamed, others untouched
card = d / "fx"; (card / "sd2snes").mkdir(parents=True)
fx = ro.Planner(ro.PROFILE_SD2SNES, ro.SUB_NONE, ro.DUP_KEEP, ro.read_card(card), roms)
plan = [(r, fx.rel_dir(r), fx.file_name(r), fx.snes_fix(r)) for r in roms]
q = queue.Queue()
ro.organize_worker(plan, "copy", card, src, False, "sd2snes", q, True)
msgs = []
while not q.empty(): msgs.append(q.get())
done = msgs[-1]
check("copy: no errors", not done[2], done[2])
g = card / "SNES"
check("copy: interleaved written plain", (g / "Hi Game (Europe).sfc").read_bytes() == hirom)
check("copy: interleaved .smc written plain", (g / "Hi Swapped (Europe).sfc").read_bytes() == hirom)
check("copy: LoROM .mgd renamed, bytes kept", (g / "Lo Game (USA).sfc").read_bytes() == lorom)
check("copy: no .mgd on the card", not list(g.glob("*.mgd")), sorted(p.name for p in g.iterdir()))
check("copy: sources untouched", (src / "Hi Game (Europe).mgd").read_bytes() == mgd_interleave(hirom))
ro.undo_worker({"dest_root": str(card), "entries": done[1]}, q)
check("copy undo empties the card", not g.exists() or not any(g.iterdir()))

# move (in place onto the card) + undo rebuilds the originals byte for byte
mv = d / "mv"; mv.mkdir()
orig = {"Hi Move (Europe).mgd": mgd_interleave(hirom), "Hdr Move (Europe).smc": b"\x07" * 512 + mgd_interleave(hirom),
        "Lo Move (USA).mgd": lorom}
for n, data in orig.items():
    (mv / n).write_bytes(data)
mr = ro.scan_folder(mv, True)
pm = ro.Planner(ro.PROFILE_SD2SNES, ro.SUB_NONE, ro.DUP_KEEP, ro.read_card(mv), mr)
plan = [(r, pm.rel_dir(r), pm.file_name(r), pm.snes_fix(r)) for r in mr]
ro.organize_worker(plan, "move", mv, mv, True, "sd2snes", q, True)
msgs = []
while not q.empty(): msgs.append(q.get())
done = msgs[-1]
check("move: no errors", not done[2], done[2])
g = mv / "SNES"
check("move: plain files on the card", (g / "Hi Move (Europe).sfc").read_bytes() == hirom
      and (g / "Hdr Move (Europe).sfc").read_bytes() == hirom and (g / "Lo Move (USA).sfc").read_bytes() == lorom,
      sorted(p.name for p in mv.rglob("*")))
check("move: originals gone", not any((mv / n).exists() for n in orig))
ro.undo_worker({"dest_root": str(mv), "entries": done[1]}, q)
msgs = []
while not q.empty(): msgs.append(q.get())
check("move undo: no errors", not msgs[-1][1], msgs[-1][1])
check("move undo: originals rebuilt byte for byte", all((mv / n).read_bytes() == data for n, data in orig.items()),
      sorted(p.name for p in mv.rglob("*")))
check("move undo: converted files removed", not list(mv.rglob("*.sfc")))

check("Analogue + Nintendo tabs list .mgd games",
      ro.tab_of("Super Nintendo") == "Nintendo" and "Super Nintendo" in ro.ANALOGUE_SYSTEMS)

print("\nFAILURES:", fails)
