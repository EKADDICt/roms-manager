"""PlayStation .pkg support (PS4 / PS5 / PS3 / PSP / Vita) with synthetic headers.

The packages built here only contain what the parser reads in the clear: the header,
the entry table, PARAM.SFO and param.json. No real game data, no keys.
"""
import sys, types, tempfile, queue, json, struct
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


def sfo(params):
    """Build a PARAM.SFO: {key: str | int}."""
    keys, data, index = b"", b"", b""
    for k, v in params.items():
        if isinstance(v, int):
            raw, fmt = struct.pack("<I", v), 0x0404
        else:
            raw, fmt = v.encode() + b"\x00", 0x0204
        raw_pad = raw + b"\x00" * (-len(raw) % 4)
        index += struct.pack("<HHIII", len(keys), fmt, len(raw), len(raw_pad), len(data))
        keys += k.encode() + b"\x00"
        data += raw_pad
    keys += b"\x00" * (-len(keys) % 4)
    kstart = 20 + len(index)
    return (b"\x00PSF" + struct.pack("<IIII", 0x101, kstart, kstart + len(keys), len(params))
            + index + keys + data)


def cnt_pkg(content_id="UP0001-CUSA01234_00-SYNTHETICTEST001", ctype=0x1A, flags=0,
            entries=(), body_pad=0):
    """PS4/PS5 package: entries = [(id, bytes, encrypted?)]."""
    h = bytearray(0x1000)
    h[0:4] = b"\x7fCNT"
    table = 0x1000
    blobs_at = table + 32 * len(entries)
    tab, blobs = b"", b""
    for eid, blob, enc in entries:
        off = blobs_at + len(blobs)
        tab += struct.pack(">IIIIII8x", eid, 0, 0x80000000 if enc else 0, 0, off, len(blob))
        blobs += blob + b"\x00" * (-len(blob) % 16)
    struct.pack_into(">I", h, 0x10, len(entries))
    struct.pack_into(">I", h, 0x18, table)
    h[0x40:0x40 + len(content_id)] = content_id.encode()
    struct.pack_into(">III", h, 0x70, 0x3, ctype, flags)
    return bytes(h) + tab + blobs + bytes(body_pad)


def ps3_pkg(content_id, pkg_type=1, ctype=0x5):
    h = bytearray(0xC0)
    h[0:4] = b"\x7fPKG"
    struct.pack_into(">HHIII", h, 4, 0x8000, pkg_type, 0xC0, 2, 0x20)
    h[0x30:0x30 + len(content_id)] = content_id.encode()
    meta = struct.pack(">II I", 1, 4, 3) + struct.pack(">II I", 2, 4, ctype)
    return bytes(h) + meta + bytes(0x100)


d = Path(tempfile.mkdtemp()); src = d / "src"; src.mkdir()

# --- PS4 game / patch / DLC from PARAM.SFO ---------------------------------
game = sfo({"TITLE": "Synthetic Quest", "TITLE_ID": "CUSA01234", "CATEGORY": "gd",
            "APP_VER": "01.00", "VERSION": "01.00",
            "CONTENT_ID": "UP0001-CUSA01234_00-SYNTHETICTEST001"})
p = src / "UP0001-CUSA01234_00-SYNTHETICTEST001-A0100-V0100.pkg"
p.write_bytes(cnt_pkg(entries=[(0x1, b"digests", False), (0x1000, game, False)]))
info = ro.read_pkg(p)
ck("PS4 game: system", info["system"] == ro.PS4, info)
ck("PS4 game: title / id / kind / version",
   (info["title"], info["title_id"], info["kind"], info["version"]) ==
   ("Synthetic Quest", "CUSA01234", "Game", "01.00"), info)
ck("PS4 game: region from content ID", info["region"] == "USA", info)
ck("PS4 note", ro.pkg_note(info) == 'PS4 package: Game, CUSA01234, v01.00 - "Synthetic Quest"',
   ro.pkg_note(info))

patch = sfo({"TITLE": "Synthetic Quest", "TITLE_ID": "CUSA01234", "CATEGORY": "gp",
             "APP_VER": "01.05", "CONTENT_ID": "EP0001-CUSA01234_00-SYNTHETICTEST001"})
pp = src / "patch.pkg"
pp.write_bytes(cnt_pkg("EP0001-CUSA01234_00-SYNTHETICTEST001", entries=[(0x1000, patch, False)]))
ip = ro.read_pkg(pp)
ck("PS4 patch: kind Update + EU region", (ip["kind"], ip["region"], ip["version"]) ==
   ("Update", "Europe", "01.05"), ip)

dlc = sfo({"TITLE": "Synthetic Quest - Extra Swords", "TITLE_ID": "CUSA01234", "CATEGORY": "ac",
           "VERSION": "01.00"})
pd = src / "dlc.pkg"
pd.write_bytes(cnt_pkg("JP0001-CUSA01234_00-SYNTHSWORDS00001", ctype=0x1B,
                       entries=[(0x1000, dlc, False)]))
idl = ro.read_pkg(pd)
ck("PS4 DLC: kind DLC + JP region", (idl["kind"], idl["region"]) == ("DLC", "Japan"), idl)

app = sfo({"TITLE": "Media Player", "TITLE_ID": "CUSA09999", "CATEGORY": "gde", "APP_VER": "02.00"})
pa = src / "app.pkg"
pa.write_bytes(cnt_pkg("UP0002-CUSA09999_00-MEDIAPLAYER00000", entries=[(0x1000, app, False)]))
ck("PS4 app: kind App", ro.read_pkg(pa)["kind"] == "App", ro.read_pkg(pa))

# --- no readable PARAM.SFO: fall back to the header ------------------------
pe = src / "enc.pkg"
pe.write_bytes(cnt_pkg("UP0001-CUSA05555_00-ENCRYPTEDSFO0000", ctype=0x1E,
                       entries=[(0x1000, b"\x00PSF garbage, flagged encrypted", True)]))
ie = ro.read_pkg(pe)
ck("encrypted entry is not read; header type DP -> Update",
   (ie["title"], ie["title_id"], ie["kind"], ie["system"]) == ("", "CUSA05555", "Update", ro.PS4), ie)
ph = src / "hdr_patchflag.pkg"
ph.write_bytes(cnt_pkg("UP0001-CUSA05556_00-PATCHFLAGS000000", ctype=0x1A, flags=0x40000000))
ck("GD with patch flag -> Update", ro.read_pkg(ph)["kind"] == "Update", ro.read_pkg(ph))
pdl = src / "hdr_ac.pkg"
pdl.write_bytes(cnt_pkg("UP0001-CUSA05557_00-ADDCONT000000000", ctype=0x1B))
ck("header AC -> DLC", ro.read_pkg(pdl)["kind"] == "DLC", ro.read_pkg(pdl))

# --- PS5 -------------------------------------------------------------------
pj = {"titleId": "PPSA04321", "contentId": "UP9000-PPSA04321_00-SYNTHETICPS50000",
      "contentVersion": "01.000.002", "masterVersion": "01.00", "applicationCategoryType": 0,
      "localizedParameters": {"defaultLanguage": "en-US",
                              "en-US": {"titleName": "Prospero Test"},
                              "fr-FR": {"titleName": "Test Prospero"}}}
p5 = src / "ps5.pkg"
p5.write_bytes(cnt_pkg("UP9000-PPSA04321_00-SYNTHETICPS50000", ctype=0x20,
                       entries=[(0x2000, json.dumps(pj).encode(), False)]))
i5 = ro.read_pkg(p5)
ck("PS5 from param.json: system / title / id / version",
   (i5["system"], i5["title"], i5["title_id"], i5["version"], i5["kind"]) ==
   (ro.PS5, "Prospero Test", "PPSA04321", "01.000.002", "Game"), i5)
p5b = src / "ps5_sfo.pkg"
p5b.write_bytes(cnt_pkg("UP9000-PPSA07777_00-SYNTHETICPS50001",
                        entries=[(0x1000, sfo({"TITLE": "Dual", "TITLE_ID": "PPSA07777",
                                               "CATEGORY": "gd"}), False)]))
ck("PPSA title ID -> PS5 even with a PARAM.SFO", ro.read_pkg(p5b)["system"] == ro.PS5)
p5c = src / "ps5_hdr.pkg"
p5c.write_bytes(cnt_pkg("XX0000-ABCD00000_00-0000000000000000", ctype=0x20))
ck("content type 0x20 (PS5GD) -> PS5", ro.read_pkg(p5c)["system"] == ro.PS5)
fih = bytearray(0x200); fih[0:4] = b"\x7fFIH"; struct.pack_into("<Q", fih, 0x58, 0x200)
pf = src / "ps5_fih.pkg"
pf.write_bytes(bytes(fih) + cnt_pkg("UP9000-PPSA04322_00-FIHWRAPPED000000"))
iff = ro.read_pkg(pf)
ck("FIH-wrapped PS5 package", (iff["system"], iff["title_id"]) == (ro.PS5, "PPSA04322"), iff)

# --- PS3 / PSP / Vita ------------------------------------------------------
p3 = src / "ps3.pkg"; p3.write_bytes(ps3_pkg("UP0001-NPUB30123_00-SYNTHETICPS30000"))
i3 = ro.read_pkg(p3)
ck("PS3 package", (i3["system"], i3["title_id"], i3["kind"]) == (ro.PS3, "NPUB30123", "Game"), i3)
pv = src / "vita.pkg"; pv.write_bytes(ps3_pkg("EP0001-PCSB00123_00-SYNTHETICVITA000", 2, 0x15))
iv = ro.read_pkg(pv)
ck("Vita package", (iv["system"], iv["kind"], iv["region"]) == (ro.VITA, "Game", "Europe"), iv)
pvd = src / "vita_dlc.pkg"; pvd.write_bytes(ps3_pkg("EP0001-PCSB00123_00-SYNTHVITADLC0000", 2, 0x16))
ck("Vita DLC", ro.read_pkg(pvd)["kind"] == "DLC")
pq = src / "psp.pkg"; pq.write_bytes(ps3_pkg("UP0001-NPUH10001_00-SYNTHETICPSP0000", 2, 0x7))
ck("PSP package", ro.read_pkg(pq)["system"] == ro.PSP, ro.read_pkg(pq))

# --- not a PlayStation package / malformed ---------------------------------
mac = src / "Installer.pkg"; mac.write_bytes(b"xar!" + bytes(200))
ck("macOS installer .pkg is not a PS package", ro.read_pkg(mac) is None)
tr = d / "trunc.pkg"; tr.write_bytes(b"\x7fCNT" + bytes(20))
ck("truncated header -> None, no crash", ro.read_pkg(tr) is None)
bad = d / "bad.pkg"
bad.write_bytes(cnt_pkg(entries=[(0x1000, b"\x00PSF" + b"\xff" * 40, False)]))
ib = ro.read_pkg(bad)
ck("corrupt PARAM.SFO -> header data only", ib and ib["title"] == "" and ib["title_id"] == "CUSA01234", ib)
huge = bytearray(cnt_pkg()); struct.pack_into(">I", huge, 0x10, 0xFFFFFFFF)
hb = d / "huge.pkg"; hb.write_bytes(bytes(huge))
ck("absurd entry count is capped", ro.read_pkg(hb) is not None)
ck("parse_sfo ints", ro.parse_sfo(sfo({"ATTRIBUTE": 7, "TITLE": "x"})) == {"ATTRIBUTE": 7, "TITLE": "x"})

# --- scan, identify, organize ----------------------------------------------
roms = ro.scan_folder(src, True)
by = {r.path.name: r for r in roms}
for i, r in enumerate(roms): r.uid = i
ck("scan: PS4 game identified by header",
   (by[p.name].system, by[p.name].how) == (ro.PS4, "Header"), (by[p.name].system, by[p.name].how))
ck("scan: metadata attached", by[p.name].pkg and by[p.name].pkg["title"] == "Synthetic Quest")
ck("scan: region from the content ID", by[pp.name].region == "Europe", by[pp.name].region)
ck("scan: PS5 / PS3 / Vita", (by["ps5.pkg"].system, by["ps3.pkg"].system, by["vita.pkg"].system)
   == (ro.PS5, ro.PS3, ro.VITA))
ck("scan: macOS .pkg stays Unknown", by["Installer.pkg"].system == "Unknown" and not by["Installer.pkg"].pkg)
ck("Sony maker folder for PS4/PS5", ro.maker_of(ro.PS4) == ro.maker_of(ro.PS5) == "Sony")
ck("ps4 / ps5 folder aliases", ro.FOLDER_ALIASES["ps4"] == ro.PS4 and ro.FOLDER_ALIASES["ps5"] == ro.PS5)
nodeep = {r.path.name: r for r in ro.scan_folder(src, True, deep=False)}
ck("no content check: not read", nodeep[p.name].pkg is None)

pt = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_TYPE, ro.DUP_KEEP, None, roms, by_maker=True)
rel = lambda pl, n: pl.rel_dir(by[n]).as_posix()
ck("release type: Games / Updates / DLC",
   (rel(pt, p.name), rel(pt, pp.name), rel(pt, pd.name)) ==
   ("Sony/Sony PlayStation 4/Games", "Sony/Sony PlayStation 4/Updates", "Sony/Sony PlayStation 4/DLC"),
   (rel(pt, p.name), rel(pt, pp.name), rel(pt, pd.name)))
paz = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_AZ, ro.DUP_KEEP, None, roms)
ck("A-Z uses the package title, not the content ID file name",
   rel(paz, p.name) == "Sony PlayStation 4/S", rel(paz, p.name))
ck("no rename by default", pt.file_name(by[p.name]) == p.name)
pr = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_SYSTEM, ro.DUP_KEEP, None, roms, rename_pkg=True)
ck("rename: game", pr.file_name(by[p.name]) == "Synthetic Quest [CUSA01234] [v01.00].pkg",
   pr.file_name(by[p.name]))
ck("rename: update", pr.file_name(by[pp.name]) == "Synthetic Quest [CUSA01234] [Update] [v01.05].pkg",
   pr.file_name(by[pp.name]))
ck("rename: no title -> keep name", pr.file_name(by["enc.pkg"]) == "enc.pkg")
ck("rename: unsafe characters", ro.pkg_file_name({"title": 'A: B/C?', "title_id": "CUSA1"})
   == "A_ B_C_ [CUSA1].pkg", ro.pkg_file_name({"title": 'A: B/C?', "title_id": "CUSA1"}))
ck("rename leaves other systems alone", pr.file_name(by["Installer.pkg"]) == "Installer.pkg")
pdev = ro.Planner(ro.PROFILE_POCKET, ro.SUB_NONE, ro.DUP_KEEP, None, roms)
ck("device profiles skip PS packages", pdev.rel_dir(by[p.name]) is None)

out = d / "lib"
plan = [(by[n], pr.rel_dir(by[n]), pr.file_name(by[n])) for n in (p.name, pp.name, "enc.pkg")]
q = queue.Queue(); ro.organize_worker(plan, "move", out, src, False, False, q)
msg = q.get()
while msg[0] != "org_done": msg = q.get()
log, errors = msg[1], msg[2]
want = ["Sony PlayStation 4/Synthetic Quest [CUSA01234] [v01.00].pkg",
        "Sony PlayStation 4/Synthetic Quest [CUSA01234] [Update] [v01.05].pkg",
        "Sony PlayStation 4/enc.pkg"]
got = sorted(Path(e["dst"]).relative_to(out).as_posix() for e in log)
ck("organize moves + renames", not errors and got == sorted(want), (errors, got))
ck("renamed file is the same package", ro.read_pkg(out / want[0])["title_id"] == "CUSA01234")
q = queue.Queue(); ro.undo_worker({"entries": log, "dest_root": str(out)}, q)
while q.get()[0] != "undo_done": pass
ck("undo restores original names", p.exists() and pp.exists() and not (out / want[0]).exists())
print("FAILURES:", f)
