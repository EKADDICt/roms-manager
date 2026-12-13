"""Switch NCA integrity check + sort, on synthetic NSP / XCI / NSZ files.

Nintendo's private key obviously isn't available, so the NCA headers here are signed
with a throwaway RSA-2048 key made by this test, and check_switch_file is given that
key's modulus instead of Nintendo's (the `moduli` argument). Everything else - the
header crypto (AES-XTS), the Meta NCA (AES-CTR, PFS0 hash table, CNMT), the PFS0 /
HFS0 containers - is built the way the console's files are laid out.
Needs pycryptodome (comes with nsz).
"""
import sys, types, tempfile, os, struct, hashlib, queue, json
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
f = 0
def ck(l, ok, d=""):
    global f; f += (not ok); print("OK  " if ok else "FAIL", l, "" if ok else f"-> {d}")

try:
    from Crypto.Cipher import AES
    from Crypto.PublicKey import RSA
    from Crypto.Signature import pss
    from Crypto.Hash import SHA256
except ImportError:
    print("pycryptodome not installed (pip install nsz) - skipped\nFAILURES: 0")
    sys.exit(0)

R = os.urandom
RSA_KEY = RSA.generate(2048)
MODULI = (RSA_KEY.n.to_bytes(256, "big"),)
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


def kak(gen):
    kek = ecb_dec(K[f"master_key_{gen:02x}"], K["aes_kek_generation_source"])
    return ecb_dec(ecb_dec(kek, K["key_area_key_application_source"]), K["aes_key_generation_source"])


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


def pfs0(files):
    strings, table, data = b"", b"", b""
    for name, blob in files:
        table += struct.pack("<QQII", len(data), len(blob), len(strings), 0)
        strings += name.encode() + b"\0"
        data += blob
    strings += b"\0" * (-(16 + len(table) + len(strings)) % 0x20)
    return b"PFS0" + struct.pack("<III", len(files), len(strings), 0) + table + strings + data


def hfs0(files, hashed=0x200):
    strings, table, data = b"", b"", b""
    for name, blob in files:
        hs = min(hashed, len(blob))
        table += struct.pack("<QQIIQ", len(data), len(blob), len(strings), hs, 0)
        table += hashlib.sha256(blob[:hs]).digest()
        strings += name.encode() + b"\0"
        data += blob
    return b"HFS0" + struct.pack("<III", len(files), len(strings), 0) + table + strings + data


def sign(hdr):
    hdr[0:0x100] = pss.new(RSA_KEY, salt_bytes=32).sign(SHA256.new(bytes(hdr[0x200:0x400])))


def nca(ctype, body=None, meta_pfs=None, gen=5, sign_it=True, sig_gen=0):
    """NCA3 with one section. Meta NCAs (meta_pfs given) get a CTR-encrypted PFS0
    section with a hash table, like the real thing; the others get plain bytes."""
    hdr = bytearray(0xC00)
    hdr[0x200:0x204] = b"NCA3"
    hdr[0x205] = ctype
    hdr[0x220] = gen
    hdr[0x221] = sig_gen
    fsh = bytearray(0x200)
    fsh[0:2] = b"\x02\x00"
    sec_start = 0xC00
    key = R(16)
    hdr[0x300:0x340] = ecb_enc(kak(max(gen - 1, 0)), R(32) + key + R(16))
    if meta_pfs is not None:
        block = 0x1000
        table = b"".join(hashlib.sha256(meta_pfs[i:i + block]).digest()
                         for i in range(0, len(meta_pfs), block))
        ht_size = len(table)
        p_off = (ht_size + 0x1FF) & ~0x1FF
        plain = table + b"\0" * (p_off - ht_size) + meta_pfs
        plain += b"\0" * (-len(plain) % 0x200)
        fsh[2], fsh[3], fsh[4] = 1, 2, 3
        fsh[0x08:0x28] = hashlib.sha256(table).digest()
        struct.pack_into("<IIQQQQ", fsh, 0x28, block, 2, 0, ht_size, p_off, len(meta_pfs))
        secure = R(8)
        fsh[0x140:0x148] = secure
        iv = secure[::-1] + (sec_start >> 4).to_bytes(8, "big")
        section = AES.new(key, AES.MODE_CTR, nonce=b"", initial_value=iv).encrypt(plain)
    else:
        section = body if body is not None else R(0x1400)
        section += b"\0" * (-len(section) % 0x200)
        fsh[2], fsh[3], fsh[4] = 0, 3, 1
    struct.pack_into("<II", hdr, 0x240, sec_start // 0x200, (sec_start + len(section)) // 0x200)
    hdr[0x400:0x600] = fsh
    hdr[0x280:0x2A0] = hashlib.sha256(bytes(fsh)).digest()
    struct.pack_into("<Q", hdr, 0x208, 0xC00 + len(section))
    if sign_it:
        sign(hdr)
    return xts_enc(K["header_key"], bytes(hdr)) + section


def cnmt(contents, title_id=0x0100000000001000):
    """contents = [(nca bytes, cnmt content type)]"""
    data = struct.pack("<QIBBHHHB11x", title_id, 0, 0x80, 0, 0x10, len(contents), 0, 0)
    data += b"\0" * 0x10  # extended header (application)
    for blob, t in contents:
        h = hashlib.sha256(blob).digest()
        data += h + h[:16] + len(blob).to_bytes(6, "little") + bytes([t, 0])
    return data


def title(extra_types=()):
    """{file name: nca bytes} for a small game: program + control + meta."""
    prog = nca(0)
    ctl = nca(2)
    contents = [(prog, 1), (ctl, 3)]
    c = cnmt(contents)
    meta = nca(1, meta_pfs=pfs0([("Application_0100000000001000.cnmt", c)]))
    name = lambda b: hashlib.sha256(b).hexdigest()[:32]
    return {name(prog) + ".nca": prog, name(ctl) + ".nca": ctl,
            name(meta) + ".cnmt.nca": meta}


def check(p, k=keys, moduli=MODULI):
    return ro.check_switch_file(p, k, moduli=moduli)


T = title()
names = list(T)


def nsp(files, fname):
    p = d / fname
    p.write_bytes(pfs0(list(files.items())))
    return p


# --- clean NSP --------------------------------------------------------------------------
fr = []
r = ro.check_switch_file(nsp(T, "Clean.nsp"), keys, lambda x: fr.append(x), moduli=MODULI)
ck("clean NSP -> Original", r.verdict == ro.NCA_ORIGINAL, r.report())
ck("progress reaches 100%", fr and abs(fr[-1] - 1.0) < 1e-9, fr[-3:])
ck("report lists every NCA with its signature", sum("signature OK" in x for x in r.ncas) == 3,
   r.ncas)

# --- content byte flipped (signed header intact) -> Corrupted ---------------------------
bad = dict(T)
b = bytearray(bad[names[0]]); b[0x1000] ^= 1; bad[names[0]] = bytes(b)
r = check(nsp(bad, "Flipped.nsp"))
ck("one flipped byte in a Program NCA -> Corrupted", r.verdict == ro.NCA_CORRUPTED
   and any("SHA-256" in x for x in r.corrupted), r.report())

# --- header edited without Nintendo's key -> Modified -------------------------------------
bad = dict(T)
hdr = bytearray(ro._xts_decrypt(K["header_key"], bad[names[1]][:0xC00]))
hdr[0x230:0x240] = R(16)  # e.g. a tool that changes the rights ID / key generation
bad[names[1]] = xts_enc(K["header_key"], bytes(hdr)) + bad[names[1]][0xC00:]
r = check(nsp(bad, "Edited.nsp"))
ck("edited NCA header (not re-signable) -> Modified",
   r.verdict == ro.NCA_MODIFIED and any("signature" in x for x in r.modified), r.report())

# --- real Nintendo key: our self-signed header must NOT pass --------------------------------
r = check(nsp(T, "SelfSigned.nsp"), moduli=None)
ck("self-signed headers fail against Nintendo's real key -> Modified",
   r.verdict == ro.NCA_MODIFIED, r.report())
ck("Nintendo moduli are the hactool / Atmosphere retail ones",
   [m[:8].hex() for m in ro.NCA_HDR_MODULI] == ["bfbe406cf4a780e9", "ade3e1fa0435e5b6"]
   and [m[-4:].hex() for m in ro.NCA_HDR_MODULI] == ["9de4f403", "98685aad"]
   and all(len(m) == 256 for m in ro.NCA_HDR_MODULI))
ck("unknown signature key generation fails",
   not ro.nca_header_signature_ok(bytes(0x221) + b"\x05" + bytes(0x400 - 0x222), MODULI))

# --- truncated file -----------------------------------------------------------------------
p = nsp(T, "Cut.nsp")
p.write_bytes(p.read_bytes()[:-0x800])
r = check(p)
ck("truncated NSP -> Corrupted", r.verdict == ro.NCA_CORRUPTED
   and any("cut short" in x for x in r.corrupted), r.report())

# --- missing NCA --------------------------------------------------------------------------
r = check(nsp({k: v for k, v in T.items() if k != names[1]}, "Missing.nsp"))
ck("NCA listed in the CNMT but missing -> Corrupted",
   r.verdict == ro.NCA_CORRUPTED and any("missing" in x for x in r.corrupted), r.report())

# --- extra NCA not in the CNMT -----------------------------------------------------------
extra = nca(0)
r = check(nsp(dict(T, **{hashlib.sha256(extra).hexdigest()[:32] + ".nca": extra}), "Extra.nsp"))
ck("extra NCA not in any CNMT -> Modified",
   r.verdict == ro.NCA_MODIFIED and any("not listed" in x for x in r.modified), r.report())

# --- CNMT edited inside the Meta NCA (hash table no longer matches) -----------------------
bad = dict(T)
m = bytearray(bad[names[2]]); m[0xC00 + 0x10] ^= 0xFF  # inside the encrypted hash table
bad[names[2]] = bytes(m)
r = check(nsp(bad, "MetaHit.nsp"))
ck("damaged Meta NCA -> Corrupted", r.verdict == ro.NCA_CORRUPTED
   and any("master hash" in x for x in r.corrupted), r.report())

# --- size in header doesn't match the file -----------------------------------------------
bad = dict(T)
bad[names[0]] = bad[names[0]] + b"\0" * 0x200
r = check(nsp(bad, "Padded.nsp"))
ck("NCA bigger than its header says -> Corrupted",
   r.verdict == ro.NCA_CORRUPTED and any("header says" in x for x in r.corrupted), r.report())

# --- no Meta NCA --------------------------------------------------------------------------
r = check(nsp({k: v for k, v in T.items() if k != names[2]}, "NoMeta.nsp"))
ck("no .cnmt.nca -> Corrupted (incomplete)", r.verdict == ro.NCA_CORRUPTED, r.report())

# --- renamed Meta NCA is only a note ------------------------------------------------------
ren = {(("f" * 32 + ".cnmt.nca") if k == names[2] else k): v for k, v in T.items()}
r = check(nsp(ren, "Renamed.nsp"))
ck("renamed Meta NCA -> still Original, with a note",
   r.verdict == ro.NCA_ORIGINAL and any("renamed" in x for x in r.notes), r.report())

# --- keys ------------------------------------------------------------------------------------
r = check(nsp(T, "NoKeys.nsp"), k=None)
ck("no keys -> Not fully checked", r.verdict == ro.NCA_UNCHECKED, r.report())
k2 = d / "old.keys"
k2.write_text("".join(f"{k} = {v.hex()}\n" for k, v in K.items() if k != "master_key_04"))
r = check(nsp(T, "OldKeys.nsp"), k=k2)
ck("master key missing -> Not fully checked (unlisted NCAs not called Modified)",
   r.verdict == ro.NCA_UNCHECKED and not r.modified and any("master_key_04" in x for x in r.unchecked),
   r.report())

# --- NSZ: .ncz content can't be hashed ---------------------------------------------------------
z = {(k[:-4] + ".ncz" if k == names[0] else k): (v[:0x4000] + b"NCZSECTN" + R(64) if k == names[0] else v)
     for k, v in T.items()}
r = check(nsp(z, "Game.nsz"))
ck("NSZ: headers checked, NCZ content -> Not fully checked",
   r.verdict == ro.NCA_UNCHECKED and any("NCZ" in x for x in r.unchecked), r.report())

# --- XCI: HFS0 secure partition -------------------------------------------------------------
def xci(files, fname, flip=None):
    sec = hfs0(list(files.items()))
    root = hfs0([("update", hfs0([])), ("normal", hfs0([])), ("secure", sec)])
    xh = bytearray(0x200)
    xh[0x100:0x104] = b"HEAD"
    struct.pack_into("<QQ", xh, 0x130, 0x200, len(root))
    data = bytearray(bytes(xh) + root)
    if flip is not None:
        data[flip] ^= 1
    p = d / fname
    p.write_bytes(bytes(data))
    return p, data

p, data = xci(T, "Clean.xci")
r = check(p)
ck("clean XCI -> Original", r.verdict == ro.NCA_ORIGINAL, r.report())
# flip a byte inside the hashed start (first 0x200) of the second NCA, past its header sig
first = data.find(T[names[1]][:64])
p, _ = xci(T, "Bad.xci", flip=first + 0x150)
r = check(p)
ck("XCI: entry doesn't match the partition hash -> flagged",
   r.verdict in (ro.NCA_MODIFIED, ro.NCA_CORRUPTED)
   and any("partition hash" in x for x in r.corrupted), r.report())

# --- not a Switch file at all -------------------------------------------------------------------
junk = d / "junk.nsp"
junk.write_bytes(R(4096))
ck("garbage -> Corrupted", check(junk).verdict == ro.NCA_CORRUPTED)

# --- worker + sort + undo ----------------------------------------------------------------------
lib = d / "lib"
lib.mkdir()
good = nsp(T, "lib/Good Game.nsp")
bad = dict(T); b = bytearray(bad[names[0]]); b[0x1200] ^= 1; bad[names[0]] = bytes(b)
broken = nsp(bad, "lib/Broken Game.nsp")
nokeys = nsp(z, "lib/Packed Game.nsz")
q = queue.Queue()
ro.nca_check_worker([good, broken, nokeys], str(keys), q, moduli=MODULI)
msgs = []
while not q.empty():
    msgs.append(q.get())
done = [m for m in msgs if m[0] == "nca_done"][0]
res = done[1]
ck("worker: one result per file, progress sent",
   len(res) == 3 and any(m[0] == "nca_progress" for m in msgs) and not done[2])
ck("worker verdicts", [r.verdict for r in res] ==
   [ro.NCA_ORIGINAL, ro.NCA_CORRUPTED, ro.NCA_UNCHECKED], [r.verdict for r in res])
plan = ro.nca_sort_plan(res)
ck("sort plan: next to each file, unchecked files stay",
   [(s.name, t.parent.name) for s, t in plan] ==
   [("Good Game.nsp", "Original"), ("Broken Game.nsp", "Modified or corrupted")],
   [(s.name, t.parent.relative_to(d).as_posix()) for s, t in plan])
plan2 = ro.nca_sort_plan(res, d / "out")
ck("sort plan: into a chosen folder",
   [t.parent.relative_to(d).as_posix() for s, t in plan2] == ["out/Original",
                                                              "out/Modified or corrupted"])
q = queue.Queue()
ro.nca_sort_worker(plan, "move", q)
msgs = []
while not q.empty():
    msgs.append(q.get())
od = msgs[-1]
ck("sort worker moves files and reports org_done for Undo",
   od[0] == "org_done" and len(od[1]) == 2 and not od[2]
   and (lib / "Original" / "Good Game.nsp").is_file()
   and (lib / "Modified or corrupted" / "Broken Game.nsp").is_file()
   and not good.exists() and nokeys.exists(), od)
ck("undo root is the common folder", Path(od[4]) == lib, od[4])
again = ro.nca_sort_plan([ro.NcaCheck(lib / "Original" / "Good Game.nsp",
                                      verdict=ro.NCA_ORIGINAL)])
ck("re-checking an already sorted file doesn't nest folders", again == [], again)
q = queue.Queue()
ro.undo_worker({"dest_root": od[4], "mode": "move", "entries": od[1]}, q)
ck("Undo puts them back and removes the empty folders",
   good.is_file() and broken.is_file() and not (lib / "Original").exists()
   and not (lib / "Modified or corrupted").exists())

print(f"FAILURES: {f}")
sys.exit(1 if f else 0)
