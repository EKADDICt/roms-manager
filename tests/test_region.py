"""Region detection: name tags, headers / serials, region-free consoles."""
import sys, types, tempfile, zipfile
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

P = ro.parse_region
cases = {
    "Super Mario World (USA).sfc": "USA",
    "Sonic (USA, Europe).md": "USA/Europe",
    "Tetris (Japan, USA, Europe).gb": "World",
    "Tetris (World).gb": "World",
    "Street Fighter II (UE) [!].smc": "USA/Europe",
    "Sonic 3 (JUE) [!].gen": "World",
    "Zelda (U) [!].nes": "USA",
    "Game (1993)(Sega)(US).md": "USA",
    "Game (1993)(Sega)(EU-US).md": "Europe/USA",
    "Game (JP).pce": "Japan",
    "Game [USA].iso": "USA",
    "Game (Region Free).iso": "World",
    "Game (PAL).iso": "Europe",
    "Game (NTSC-J).iso": "Japan",
    "Final Fantasy VII [SCUS-94163].bin": "USA",
    "Gran Turismo 4 (SCES-51719).iso": "Europe",
    "Ridge Racer [ULJS-00001].iso": "Japan",
    "Uncharted BCES00065.iso": "Europe",
    "Persona 4 Golden PCSE00120.vpk": "USA",
    "UP0001-CUSA00010_00-GAMETITLE0000001.pkg": "USA",
    "Super_Mario_World_USA_SNES-GRP.zip": "USA",
    "Game (En,Fr,De).gba": "Unknown",
    "Game (Collector's Edition) (Beta).sfc": "Unknown",
    "Zelda [0100000000010000][v0].nsp": "Unknown",
    "Game [b1][T+Eng].nes": "Unknown",
    "Game (GB Compatible).gbc": "Unknown",
}
for name, want in cases.items():
    ck(f"name: {name} -> {want}", P(name) == want, P(name))

H = ro.head_region
def gba(code):
    h = bytearray(0x200); h[4:8] = b"\x24\xff\xae\x51"; h[0xB2] = 0x96; h[0xAC:0xB0] = code
    return bytes(h)
ck("GBA game code E -> USA", H(gba(b"AXVE"), "Game Boy Advance") == "USA")
ck("GBA game code P -> Europe", H(gba(b"AXVP"), "Game Boy Advance") == "Europe")
ck("GBA game code J -> Japan", H(gba(b"AXVJ"), "Game Boy Advance") == "Japan")
ck("GBA garbage code -> ''", H(gba(b"\x00\x00\x00\x00"), "Game Boy Advance") == "")
nds = bytearray(0x200); nds[0xC0:0xC4] = b"\x24\xff\xae\x51"; nds[0x0C:0x10] = b"ADME"
ck("NDS game code -> USA", H(bytes(nds), "Nintendo DS") == "USA")
n64 = bytearray(0x40); n64[:4] = b"\x80\x37\x12\x40"; n64[0x3B:0x3F] = b"NSME"
ck("N64 z64 country E -> USA", H(bytes(n64), "Nintendo 64") == "USA")
v64 = bytes(b for i in range(0, 0x40, 2) for b in (n64[i + 1], n64[i]))
ck("N64 v64 byte order -> USA", H(v64, "Nintendo 64") == "USA", H(v64, "Nintendo 64"))
n64le = b"".join(bytes(n64[i:i + 4][::-1]) for i in range(0, 0x40, 4))
ck("N64 n64 byte order -> USA", H(n64le, "Nintendo 64") == "USA")
def snes(dest, base=0x7FC0):
    h = bytearray(0x8000); h[base + 0x19] = dest
    h[base + 0x1C:base + 0x20] = (0x1234).to_bytes(2, "little") + (0x1234 ^ 0xFFFF).to_bytes(2, "little")
    return bytes(h)
ck("SNES destination 1 -> USA", H(snes(1), "Super Nintendo", 0x8000) == "USA")
ck("SNES destination 0 -> Japan", H(snes(0), "Super Nintendo", 0x8000) == "Japan")
ck("SNES destination 2 -> Europe", H(snes(2), "Super Nintendo", 0x8000) == "Europe")
def gen(field):
    h = bytearray(0x200); h[0x100:0x110] = b"SEGA GENESIS    "; h[0x1F0:0x1F0 + len(field)] = field
    return bytes(h)
ck("Genesis JUE -> World", H(gen(b"JUE"), "Sega Genesis") == "World")
ck("Genesis U -> USA", H(gen(b"U  "), "Sega Genesis") == "USA")
ck("Genesis hex 4 -> USA", H(gen(b"4"), "Sega Genesis") == "USA")
ck("Genesis hex F -> World", H(gen(b"F"), "Sega Genesis") == "World")
ck("Genesis blank -> ''", H(gen(b"   "), "Sega Genesis") == "")
gc = bytearray(0x440); gc[:6] = b"GALE01"; gc[0x1C:0x20] = b"\xc2\x33\x9f\x3d"
ck("GameCube game ID -> USA", H(bytes(gc), "Nintendo GameCube & Wii") == "USA")
wii = bytearray(0x440); wii[:6] = b"RMGP01"; wii[0x18:0x1C] = b"\x5d\x1c\x9e\xa3"
ck("Wii game ID -> Europe", H(bytes(wii), "Nintendo GameCube & Wii") == "Europe")
wbfs = bytearray(0x400); wbfs[:4] = b"WBFS"; wbfs[0x200:0x206] = b"RMGJ01"
ck("WBFS game ID -> Japan", H(bytes(wbfs), "Nintendo GameCube & Wii") == "Japan")
ds3 = bytearray(0x4200); ds3[0x100:0x104] = b"NCSD"; ds3[0x120:0x124] = (0x20).to_bytes(4, "little")
ds3[0x4100:0x4104] = b"NCCH"; ds3[0x4150:0x415A] = b"CTR-P-AXCE"
ck("3DS product code -> USA", H(bytes(ds3), "Nintendo 3DS") == "USA")
gb = bytearray(0x150); gb[0x104:0x10C] = ro._GB_LOGO; gb[0x14A] = 0; gb[0x14B] = 0x01
ck("Game Boy destination 0 + licensee -> Japan", H(bytes(gb), "Game Boy") == "Japan")
gb[0x14B] = 0
ck("Game Boy homebrew (no licensee) -> ''", H(bytes(gb), "Game Boy") == "")

S = ro.serial_region
ck("serials", [S(c) for c in ("SLUS", "SLES", "SLPM", "ULUS", "ULES", "ULJM", "BLUS", "BCES",
                              "BLJM", "NPUB", "NPEB", "PCSE", "PCSB", "PCSG", "CUSA", "GAME")]
   == ["USA", "Europe", "Japan", "USA", "Europe", "Japan", "USA", "Europe", "Japan", "USA",
       "Europe", "USA", "Europe", "Japan", "", ""])

D = ro.detect_region
tmp = Path(tempfile.mkdtemp())
def w(name, data):
    p = tmp / name; p.write_bytes(data); return p
ck("detect: name wins", D(w("Game (Europe).gba", gba(b"AXVE")), "Game Boy Advance") == ("Europe", "Name"))
ck("detect: header when no tag", D(w("Game.gba", gba(b"AXVE")), "Game Boy Advance") == ("USA", "Header"))
ck("detect: header off (quick scan) -> region-free World",
   D(w("Game2.gba", gba(b"AXVE")), "Game Boy Advance", deep=False) == ("World", "Region-free console"))
ck("detect: Switch with no tag -> World",
   D(w("Zelda [0100000000010000][v0].nsp", b"PFS0" + b"\0" * 60), "Nintendo Switch")[0] == "World")
ck("detect: Switch tagged (USA) stays USA",
   D(w("Zelda (USA) [0100000000010000].nsp", b"PFS0" + b"\0" * 60), "Nintendo Switch")[0] == "USA")
ck("detect: WonderSwan -> Japan", D(w("Game.ws", b"\0" * 64), "WonderSwan")[0] == "Japan")
ck("detect: NES with nothing stays Unknown", D(w("Game.nes", b"NES\x1a" + b"\0" * 60), "Nintendo NES") == ("Unknown", ""))
zp = tmp / "Game.zip"
with zipfile.ZipFile(zp, "w") as z:
    z.writestr("Game.sfc", snes(2))
ck("detect: header inside a zip", D(zp, "Super Nintendo") == ("Europe", "Header"), D(zp, "Super Nintendo"))

# discs: Saturn / Dreamcast area symbols, PS1 SYSTEM.CNF serial
sat = bytearray(0x9000); sat[:15] = b"SEGA SEGASATURN"; sat[0x40:0x50] = b"JT".ljust(16)
ck("detect: Saturn JT -> Japan", D(w("Saturn.iso", bytes(sat)), "Sega Saturn") == ("Japan", "Header"))
sat[0x40:0x50] = b"JTUBKAEL".ljust(16)
ck("detect: Saturn all areas -> World", D(w("Saturn2.iso", bytes(sat)), "Sega Saturn")[0] == "World")
dc = bytearray(0x9000); dc[:15] = b"SEGA SEGAKATANA"; dc[0x30:0x38] = b"U       "
ck("detect: Dreamcast U -> USA", D(w("DC.iso", bytes(dc)), "Sega Dreamcast")[0] == "USA")
def ps1_iso(boot):
    iso = bytearray(2048 * 24)
    pvd = bytearray(2048); pvd[:6] = b"\x01CD001"
    rec = bytearray(34); rec[0] = 34; rec[2:6] = (20).to_bytes(4, "little"); rec[10:14] = (2048).to_bytes(4, "little")
    pvd[156:190] = rec
    iso[16 * 2048:17 * 2048] = pvd
    name = b"SYSTEM.CNF;1"
    ent = bytearray(33 + len(name) + 1); ent[0] = len(ent); ent[2:6] = (21).to_bytes(4, "little")
    ent[10:14] = len(boot).to_bytes(4, "little"); ent[32] = len(name); ent[33:33 + len(name)] = name
    iso[20 * 2048:20 * 2048 + len(ent)] = ent
    iso[21 * 2048:21 * 2048 + len(boot)] = boot
    return bytes(iso)
ck("detect: PS1 SYSTEM.CNF SLUS -> USA",
   D(w("FF7.bin", ps1_iso(b"BOOT = cdrom:\\SLUS_005.94;1\r\n")), "Sony PlayStation") == ("USA", "Header"))
ck("detect: PS2 SYSTEM.CNF SLES -> Europe",
   D(w("GT4.iso", ps1_iso(b"BOOT2 = cdrom0:\\SCES_517.19;1\r\n")), "Sony PlayStation 2")[0] == "Europe")
pbp_sfo = None
# EBOOT.PBP with a PARAM.SFO holding DISC_ID
def sfo(d):
    keys = b"".join(k.encode() + b"\0" for k in d); vals = b"".join(v.encode().ljust(16, b"\0") for v in d.values())
    hdr = bytearray(20 + 16 * len(d)); hdr[:4] = b"\x00PSF"
    hdr[8:12] = len(hdr).to_bytes(4, "little"); hdr[12:16] = (len(hdr) + len(keys)).to_bytes(4, "little")
    hdr[16:20] = len(d).to_bytes(4, "little")
    ko = vo = 0
    for i, (k, v) in enumerate(d.items()):
        e = 20 + 16 * i
        hdr[e:e + 2] = ko.to_bytes(2, "little"); hdr[e + 2:e + 4] = (0x0204).to_bytes(2, "little")
        hdr[e + 4:e + 8] = (len(v) + 1).to_bytes(4, "little"); hdr[e + 12:e + 16] = vo.to_bytes(4, "little")
        ko += len(k) + 1; vo += 16
    return bytes(hdr) + keys + vals
s_ = sfo({"DISC_ID": "ULES00151"})
pbp = bytearray(0x28); pbp[:4] = b"\x00PBP"; pbp[8:12] = (0x28).to_bytes(4, "little")
pbp[12:16] = (0x28 + len(s_)).to_bytes(4, "little")
ck("detect: EBOOT.PBP DISC_ID -> Europe", D(w("EBOOT.PBP", bytes(pbp) + s_ + b"\0" * 64), "Sony PSP") == ("Europe", "Header"))

# scan sets region_how
lib = tmp / "lib"; lib.mkdir()
(lib / "Metroid.gba").write_bytes(gba(b"BMXP") + b"\0" * 0x200)
(lib / "Zelda.nsp").write_bytes(b"PFS0" + b"\0" * 0x200)
roms = {r.path.name: r for r in ro.scan_folder(lib, True)}
ck("scan: GBA region from header", (roms["Metroid.gba"].region, roms["Metroid.gba"].region_how) == ("Europe", "Header"),
   (roms["Metroid.gba"].region, roms["Metroid.gba"].region_how))
ck("scan: Switch -> World", roms["Zelda.nsp"].region == "World", roms["Zelda.nsp"].region)

print("FAILURES:", f)
sys.exit(1 if f else 0)
