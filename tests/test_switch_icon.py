"""Switch covers: icon + title read from the Control NCA of synthetic NSP / NSZ / XCI files.

Everything is built here with made-up keys (random bytes, not real console keys):
an NCA3 header (AES-XTS), a key area or a ticket title key, and a RomFS with
control.nacp + icon_AmericanEnglish.dat (AES-CTR). Needs pycryptodome (comes with nsz).
"""
import sys, types, tempfile, os, struct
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

try:
    from Crypto.Cipher import AES
except ImportError:
    print("pycryptodome not installed (pip install nsz) - skipped\nFAILURES: 0")
    sys.exit(0)

R = os.urandom
K = {n: R(16) for n in ("master_key_00", "master_key_04", "aes_kek_generation_source",
                         "aes_key_generation_source", "titlekek_source",
                         "key_area_key_application_source", "key_area_key_ocean_source",
                         "key_area_key_system_source")}
K["header_key"] = R(32)
d = Path(tempfile.mkdtemp())
keys = d / "prod.keys"
keys.write_text("".join(f"{k} = {v.hex().upper()}\n" for k, v in K.items()))


def ecb_enc(k, b): return AES.new(k, AES.MODE_ECB).encrypt(b)
def ecb_dec(k, b): return AES.new(k, AES.MODE_ECB).decrypt(b)


def kak(gen, src="key_area_key_application_source"):
    kek = ecb_dec(K[f"master_key_{gen:02x}"], K["aes_kek_generation_source"])
    return ecb_dec(ecb_dec(kek, K[src]), K["aes_key_generation_source"])


def xts_enc(key, data, sector=0):
    k1, k2 = AES.new(key[:16], AES.MODE_ECB), AES.new(key[16:], AES.MODE_ECB)
    out = bytearray()
    for s in range(0, len(data), 0x200):
        t = int.from_bytes(k2.encrypt(sector.to_bytes(16, "big")), "little")
        for b in range(s, s + 0x200, 16):
            tb = t.to_bytes(16, "little")
            out += bytes(x ^ y for x, y in zip(k1.encrypt(bytes(x ^ y for x, y in zip(data[b:b+16], tb))), tb))
            t <<= 1
            if t >> 128:
                t = (t & ((1 << 128) - 1)) ^ 0x87
        sector += 1
    return bytes(out)


def romfs(files):
    """Flat RomFS: [(name, bytes)] all in the root folder."""
    meta, data = b"", b""
    for i, (name, blob) in enumerate(files):
        nb = name.encode()
        nxt = 0xFFFFFFFF if i == len(files) - 1 else len(meta) + 0x20 + ((len(nb) + 3) & ~3)
        meta += struct.pack("<IIQQII", 0, nxt, len(data), len(blob), 0xFFFFFFFF, len(nb))
        meta += nb + b"\0" * (-len(nb) % 4)
        data += blob + b"\0" * (-len(blob) % 16)
    meta_off = 0x200
    data_off = (meta_off + len(meta) + 0xF) & ~0xF
    h = struct.pack("<10Q", 0x50, 0x50, 0, 0x50, 0, 0x50, 0, meta_off, len(meta), data_off)
    return (h + b"\0" * (meta_off - len(h)) + meta + b"\0" * (data_off - meta_off - len(meta))
            + data)


try:  # a real 256x256 JPEG like the console's icons; a stand-in without Pillow
    import io
    from PIL import Image
    _b = io.BytesIO(); Image.new("RGB", (256, 256), (230, 0, 18)).save(_b, "JPEG"); JPEG = _b.getvalue()
    HAVE_PIL = True
except ImportError:
    JPEG, HAVE_PIL = b"\xff\xd8\xff\xe0" + R(400), False
nacp = bytearray(0x4000)
nacp[0:0x200] = b"Synthetic Switch Quest".ljust(0x200, b"\0")
nacp[0x200:0x300] = b"Nobody Games".ljust(0x100, b"\0")


def nca(ctype, gen=5, rights=b"\0" * 16, key=None, files=None, ka_index=0):
    """NCA3 with one RomFS section (CTR). Returns (nca bytes, ctr key)."""
    key = key or R(16)
    body = romfs(files or [("control.nacp", bytes(nacp)), ("icon_AmericanEnglish.dat", JPEG),
                           ("icon_Japanese.dat", b"\xff\xd8\xff\xe0japan")])
    ivfc_data_off = 0x4000  # romfs data level offset inside the section
    section = b"\0" * ivfc_data_off + body
    section += b"\0" * (-len(section) % 0x200)
    sec_start = 0xC00
    hdr = bytearray(0xC00)
    hdr[0x200:0x204] = b"NCA3"
    hdr[0x205] = ctype
    hdr[0x206] = 0
    hdr[0x207] = ka_index
    hdr[0x220] = gen
    hdr[0x230:0x240] = rights
    struct.pack_into("<II", hdr, 0x240, sec_start // 0x200, (sec_start + len(section)) // 0x200)
    mk = max(gen - 1, 0)
    src = ("key_area_key_application_source", "key_area_key_ocean_source",
           "key_area_key_system_source")[ka_index]
    hdr[0x300:0x340] = ecb_enc(kak(mk, src), R(32) + key + R(16))
    fsh = bytearray(0x200)
    fsh[0:2] = b"\x02\x00"
    fsh[2], fsh[3], fsh[4] = 0, 3, 3
    fsh[0x8:0xC] = b"IVFC"
    struct.pack_into("<Q", fsh, 0x18 + 5 * 0x18, ivfc_data_off)
    secure = R(8)
    fsh[0x140:0x148] = secure
    hdr[0x400:0x600] = fsh
    iv = secure[::-1] + (sec_start >> 4).to_bytes(8, "big")
    enc_section = AES.new(key, AES.MODE_CTR, nonce=b"", initial_value=iv).encrypt(section)
    return xts_enc(K["header_key"], bytes(hdr)) + enc_section, key


def pfs0(files):
    strings, table, data = b"", b"", b""
    for name, blob in files:
        table += struct.pack("<QQII", len(data), len(blob), len(strings), 0)
        strings += name.encode() + b"\0"
        data += blob
    strings += b"\0" * (-(16 + len(table) + len(strings)) % 0x20)
    return b"PFS0" + struct.pack("<III", len(files), len(strings), 0) + table + strings + data


def hfs0(files):
    strings, table, data = b"", b"", b""
    for name, blob in files:
        table += struct.pack("<QQII8x32x", len(data), len(blob), len(strings), 0)
        strings += name.encode() + b"\0"
        data += blob
    return b"HFS0" + struct.pack("<III", len(files), len(strings), 0) + table + strings + data


def ticket(rights, enc_key, personal=False):
    t = bytearray(4 + 0x13C + 0x180)
    struct.pack_into("<I", t, 0, 0x10004)
    body = 4 + 0x13C
    t[body + 0x40:body + 0x50] = enc_key
    t[body + 0x141] = 1 if personal else 0
    t[body + 0x160:body + 0x170] = rights
    return bytes(t)


program, _ = nca(0, files=[("x", b"\0" * 64)])
meta, _ = nca(1, files=[("y", b"\0" * 64)])

# --- NSP: eShop style, rights ID + ticket --------------------------------------------
rights = R(8) + b"\0" * 7 + b"\x04"
title_key = R(16)
ctl, _ = nca(2, gen=5, rights=rights, key=title_key)
enc_tk = ecb_enc(ecb_dec(K["master_key_04"], K["titlekek_source"]), title_key)
nsp = d / "Synthetic [0100000000001000][v0].nsp"
nsp.write_bytes(pfs0([("aaaa.nca", program), ("bbbb.cnmt.nca", meta), ("cccc.nca", ctl),
                      (rights.hex() + ".tik", ticket(rights, enc_tk))]))
out = ro.read_switch_control(nsp, keys)
ck("NSP: icon from icon_AmericanEnglish.dat", out["icon"] == JPEG and out["lang"] == "AmericanEnglish")
ck("NSP: title + publisher from control.nacp",
   (out["title"], out["publisher"]) == ("Synthetic Switch Quest", "Nobody Games"), out["title"])

# --- NSZ: same container, the program NCA would be an .ncz; control stays .nca --------
nsz = d / "Synthetic.nsz"
nsz.write_bytes(pfs0([("aaaa.ncz", b"NCZSECTN" + R(200)), ("cccc.nca", ctl),
                      (rights.hex() + ".tik", ticket(rights, enc_tk))]))
ck("NSZ: icon read without decompressing anything", ro.read_switch_control(nsz, keys)["icon"] == JPEG)

# --- XCI: gamecard, no rights ID, key area ----------------------------------------------
ctl2, _ = nca(2, gen=1)
secure = hfs0([("p.nca", program), ("c.nca", ctl2)])
root = hfs0([("update", hfs0([])), ("normal", hfs0([])), ("secure", secure)])
xh = bytearray(0x200)
xh[0x100:0x104] = b"HEAD"
struct.pack_into("<QQ", xh, 0x130, 0x200, len(root))
xci = d / "Synthetic.xci"
xci.write_bytes(bytes(xh) + root)
out = ro.read_switch_control(xci, keys)
ck("XCI: icon via the key area (master_key_00)", out["icon"] == JPEG and out["title"] ==
   "Synthetic Switch Quest")
xcz = d / "Synthetic.xcz"
xcz.write_bytes(R(0x1000)[:0] + bytes(0x1000) + bytes(xh) + root)  # dump with a 0x1000 key area
ck("XCI with a 0x1000-byte key area in front", ro.read_switch_control(xcz, keys)["icon"] == JPEG)

# --- language fallback -------------------------------------------------------------------
ctl3, _ = nca(2, gen=1, files=[("control.nacp", bytes(nacp)), ("icon_Japanese.dat", JPEG)])
p3 = d / "jp.nsp"
p3.write_bytes(pfs0([("c.nca", ctl3)]))
ck("no English icon: falls back to another language",
   ro.read_switch_control(p3, keys)["lang"] == "Japanese")


# --- errors are clear, never crash ---------------------------------------------------------
def err(path, k):
    try:
        ro.read_switch_control(path, k)
        return ""
    except ro.SwitchIconError as e:
        return str(e)


ck("no keys -> asks for prod.keys", "prod.keys" in err(nsp, None))
bad = d / "bad.keys"
bad.write_text(f"header_key = {R(32).hex()}\n")
ck("wrong header_key -> says so", "header_key" in err(nsp, bad), err(nsp, bad))
nok = d / "nomaster.keys"
nok.write_text("".join(f"{k} = {v.hex()}\n" for k, v in K.items() if k != "master_key_04"))
ck("missing master key -> names it", "master_key_04" in err(nsp, nok), err(nsp, nok))
nt = d / "noticket.nsp"
nt.write_bytes(pfs0([("cccc.nca", ctl)]))
ck("ticket missing -> says so", ".tik" in err(nt, keys), err(nt, keys))
pt = d / "personal.nsp"
pt.write_bytes(pfs0([("cccc.nca", ctl), (rights.hex() + ".tik", ticket(rights, enc_tk, True))]))
ck("personalised ticket -> says so", "personalised" in err(pt, keys))
dlc = d / "dlc.nsp"
dlc.write_bytes(pfs0([("a.nca", program), ("m.cnmt.nca", meta)]))
ck("no Control NCA (DLC) -> says so", "Control NCA" in err(dlc, keys))
junk = d / "junk.nsp"
junk.write_bytes(b"hello" * 100)
ck("not a Switch file -> says so", "not a readable" in err(junk, keys))
trunc = d / "trunc.nsp"
trunc.write_bytes(nsp.read_bytes()[:0x900])
ck("truncated file -> no crash", err(trunc, keys) != "")

# --- through find_cover: cached, title remembered, nothing else written ------------------------
if not HAVE_PIL:
    print("Pillow not installed: JPEG icons can't be cached - find_cover checks skipped")
cache = ro.CoverCache(d / "cache")
rom = ro.Rom(nsp, "Nintendo Switch", 1, "USA")
pth, msg = ro.find_cover(rom, cache, online=False, keys=keys)
HAVE_PIL and ck("find_cover: Switch icon cached", pth is not None and msg == "icon inside the file", msg)
HAVE_PIL and ck("find_cover: NACP title kept for the panel",
   cache.entry(cache.key(rom)).get("title") == "Synthetic Switch Quest")
written = sorted(p.name for p in (d / "cache").rglob("*") if p.is_file())
HAVE_PIL and ck("only the icon (+ index) is written", len(written) == 2 and "index.json" in written, written)
r2 = ro.Rom(junk, "Nintendo Switch", 1, "USA")
pth, msg = ro.find_cover(r2, cache, online=True, keys=keys)
ck("find_cover: unreadable Switch file -> reason in the panel", pth is None
   and msg.startswith("Switch icon:"), msg)

# cross-check the XTS and key derivation with nsz's own code, when nsz is installed
try:
    from nsz.nut import aes128, Keys
    blob = R(0xC00)
    ck("XTS decrypt matches nsz", ro._xts_decrypt(K["header_key"], blob) ==
       aes128.AESXTS(K["header_key"]).decrypt(blob))
    ck("key-area key derivation matches nsz", ro._derived_key(
       ro.load_switch_keys(keys), "key_area_key_application", 0) == Keys.generateKek(
       K["key_area_key_application_source"], K["master_key_00"],
       K["aes_kek_generation_source"], K["aes_key_generation_source"]))
except ImportError:
    print("nsz not installed: cross-check skipped")

print("FAILURES:", f)
sys.exit(1 if f else 0)
