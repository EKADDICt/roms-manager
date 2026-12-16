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
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import rom_organizer as ro
f = 0
def ck(l, ok, d=""):
    global f; f += (not ok); print("OK  " if ok else "FAIL", l, "" if ok else f"-> {d}")
class R:
    def __init__(s, n, system, size=1): s.path=Path(n); s.system=system; s.region="USA"; s.dup_of=None; s.size=size; s.companions=[]; s.hdr=""; s.pkg=None

P = ro.PROFILE_SWITCH
ck("profile listed before Generic", ro.PROFILES.index(P) == ro.PROFILES.index(ro.PROFILE_GENERIC) - 1)
ck("has a note", P in ro.DEVICE_NOTES)
rs = [R("Zelda [0100000000000000][v0].nsp", "Nintendo Switch"), R("Mario.xcz", "Nintendo Switch"),
      R("a.sfc", "Super Nintendo")]
p = ro.Planner(P, ro.SUB_NONE, ro.DUP_KEEP, None, rs)
ck("empty card -> /Games", str(p.rel_dir(rs[0])) == "Games", p.rel_dir(rs[0]))
ck("non-Switch skipped", p.rel_dir(rs[2]) is None)
ck("no file cap", p.limit is None)
pa = ro.Planner(P, ro.SUB_AZ, ro.DUP_KEEP, None, rs)
ck("A-Z subfolders", str(pa.rel_dir(rs[1])).replace("\\", "/") == "Games/M", pa.rel_dir(rs[1]))
ck("not an Analogue system", "Nintendo Switch" not in ro.ANALOGUE_SYSTEMS)

with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    for d in ("atmosphere", "bootloader", "switch/DBI", "Nintendo/Contents", "emuMMC", "NSP"):
        (root / d).mkdir(parents=True)
    (root / "atmosphere" / "package3").write_bytes(b"x")
    (root / "bootloader" / "hekate_ipl.ini").write_text("[config]")
    (root / "switch" / "DBI" / "DBI.nro").write_bytes(b"x")
    (root / "switch" / "hbmenu.nro").write_bytes(b"x")
    (root / "payload.bin").write_bytes(b"x")
    # files that must never be picked up as games
    (root / "switch" / "forwarder.nsp").write_bytes(b"PFS0" + b"\0" * 60)
    (root / "atmosphere" / "x.nsp").write_bytes(b"PFS0" + b"\0" * 60)
    (root / "Nintendo" / "Contents" / "y.nsp").write_bytes(b"PFS0" + b"\0" * 60)
    (root / "NSP" / "Game.nsp").write_bytes(b"PFS0" + b"\0" * 60)
    card = ro.read_card(root)
    sw = card["switch"]
    ck("card: atmosphere", sw and sw["atmosphere"] and sw["package3"], sw)
    ck("card: hekate + payload + emummc", sw["hekate"] and sw["payload"] and sw["emummc"], sw)
    ck("card: homebrew + installer", sw["homebrew"] == 2 and sw["installers"] == ["DBI"], sw)
    ck("card: fs string", isinstance(card["fs"], str))
    pc = ro.Planner(P, ro.SUB_NONE, ro.DUP_KEEP, card, rs)
    ck("reuses existing NSP folder", str(pc.rel_dir(rs[0])) == "NSP", pc.rel_dir(rs[0]))
    found = ro.scan_folder(root, True)
    names = sorted(r.path.name for r in found)
    ck("scan skips /switch, /atmosphere, /Nintendo", names == ["Game.nsp"], names)
    ck("non-Switch card has no switch info", ro.read_card(root / "NSP")["switch"] is None)

big = R("Huge.xci", "Nintendo Switch", size=5 * 1024 ** 3)
pf = ro.Planner(P, ro.SUB_NONE, ro.DUP_KEEP, {"is_card": False, "platforms": set(), "exts": {},
                "cores": [], "dirs": ["Games"], "exists": True, "fs": "fat32"}, [big])
ck("FAT32 >4GB warns", "4 GB" in pf.warning(big), pf.warning(big))
pe = ro.Planner(P, ro.SUB_NONE, ro.DUP_KEEP, {"is_card": False, "platforms": set(), "exts": {},
                "cores": [], "dirs": ["Games"], "exists": True, "fs": "exfat"}, [big])
ck("exFAT >4GB fine", pe.warning(big) == "", pe.warning(big))
ck("archives warn", pe.warning(R("g.zip", "Nintendo Switch")).startswith("Unzip"))
print("FAILURES:", f)
