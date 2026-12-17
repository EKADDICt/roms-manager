# nsz (NSP/XCI <-> NSZ/XCZ) integration: a fake nsz program stands in for the real one,
# speaking the same --machine-readable JSON-lines protocol. If the real nsz is installed,
# its "no keys" error is checked too.
import sys, types, tempfile, queue, threading, time, os, shutil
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
def drain(q):
    m = []
    while not q.empty(): m.append(q.get())
    return m

d = Path(tempfile.mkdtemp()); lib = d/"lib"; lib.mkdir()
fake = d/"tools"/"fake_nsz.py"; fake.parent.mkdir()
fake.write_text(r'''
import sys, json, time, os
from pathlib import Path
a = sys.argv[1:]
def out(**k): print(json.dumps(k), flush=True)
assert a[0] == "--machine-readable", a
src = Path(a[-1]); name = src.name
log = Path(os.environ["FAKE_NSZ_LOG"]); log.write_text(log.read_text() + " ".join(a) + "\n" if log.exists() else " ".join(a) + "\n")
outdir = Path(a[a.index("-o") + 1]) if "-o" in a else src.parent
if "bad" in name:
    out(type="error", code=703, message="Failed to load default keys files:\nx\ny")
    print("Traceback (most recent call last):\nException: Could not load keys file.", flush=True)
    sys.exit(1)
if "dupe" in name:
    out(type="warning", message="A file with the same output name already exists.")
    out(type="summary", success=True, errorCount=0, errors=[]); sys.exit(0)
if "-i" in a:
    out(type="info", message=str(src)); out(type="info", message="TitleId: 0100000000010000")
    out(type="summary", success=True, errorCount=0, errors=[]); sys.exit(0)
if "-V" in a or ("-Q" in a and "-C" not in a):
    if "corrupt" in name:
        out(type="error", code=100, message="[BAD VERIFY] " + name)
        out(type="summary", success=False, errorCount=1, errors=[{"filename": str(src), "message": "hash mismatch"}])
        sys.exit(1)
    out(type="summary", success=True, errorCount=0, errors=[]); sys.exit(0)
ext = {".nsp": ".nsz", ".xci": ".xcz", ".nsz": ".nsp", ".xcz": ".xci"}[src.suffix]
dst = outdir / (src.stem + ext)
data = src.read_bytes()
with open(dst, "wb") as fh:
    for i in range(1, 5):
        if "slow" in name: time.sleep(0.5)
        out(type="progress", step="Compressing" if "-C" in a else "Decompressing", file=str(dst),
            totalWrite=4, currentWrite=i, percent=i * 25.0)
        out(type="heartbeat", time=0)
        fh.write(data[:len(data) // 2] if "-C" in a else data * 2)
out(type="complete", file=str(dst))
out(type="summary", success=True, errorCount=0, errors=[]); sys.exit(0)
''')
os.environ["FAKE_NSZ_LOG"] = str(d/"calls.log")
cmd = ro.nsz_command(str(fake))
ck("custom .py nsz runs with this Python", cmd == [sys.executable, str(fake)], cmd)
ck("missing custom path falls back (PATH / package / None)", ro.nsz_command(str(d/"nope")) != [str(d/"nope")])

# extensions / identification
ck("nsz/xcz map to Switch", ro.EXT_TO_SYSTEM[".nsz"] == ro.EXT_TO_SYSTEM[".xcz"] == "Nintendo Switch")
(lib/"Zelda [0100000000010000][v0].nsp").write_bytes(b"PFS0" + bytes(4000))
(lib/"Mario Kart [0100152000022000][v0].xci").write_bytes(bytes(0x100) + b"HEAD" + bytes(4000))
(lib/"Metroid [010093801237C000][v0].nsz").write_bytes(b"PFS0" + bytes(4000))
(lib/"bad keys [0100000000020000].nsp").write_bytes(b"PFS0" + bytes(100))
(lib/"dupe [0100000000030000].nsp").write_bytes(b"PFS0" + bytes(100))
(lib/"corrupt [0100000000040000].nsz").write_bytes(b"PFS0" + bytes(100))
(lib/"Tetris (USA).gb").write_bytes(bytes(0x150))
roms = ro.scan_folder(lib, True)
by = {r.path.name: r for r in roms}
ck("NSP/XCI/NSZ scanned as Switch", all(by[n].system == "Nintendo Switch" for n in by if not n.endswith(".gb")),
   {n: r.system for n, r in by.items()})
ck("NSP identified by PFS0 header", by["Zelda [0100000000010000][v0].nsp"].how == "Header", by["Zelda [0100000000010000][v0].nsp"].how)
ck("XCI identified by HEAD magic", by["Mario Kart [0100152000022000][v0].xci"].how == "Header")

# helpers
ck("compress output name", ro.nsz_output(Path("/x/a.xci"), "compress") == Path("/x/a.xcz"))
ck("decompress output to folder", ro.nsz_output(Path("/x/a.nsz"), "decompress", "/o") == Path("/o/a.nsp"))
ck("no output for verify", ro.nsz_output(Path("/x/a.nsz"), "verify") is None)
ck("applies", ro.nsz_applies(Path("a.nsp"), "compress") and not ro.nsz_applies(Path("a.nsz"), "compress")
   and ro.nsz_applies(Path("a.xcz"), "decompress") and not ro.nsz_applies(Path("a.gb"), "verify"))
args = ro.nsz_args("compress", Path("g.nsp"), {"keys": "k.keys", "level": 22, "block": True, "out_dir": "/o"})
ck("compress args", args[:2] == ["--machine-readable", "-C"] and "-B" in args and args[args.index("-l")+1] == "22"
   and "-Q" in args and args[args.index("--keys")+1] == "k.keys" and args[-1] == "g.nsp" and "-o" in args, args)
ck("verify off -> no -Q", "-Q" not in ro.nsz_args("compress", Path("g.nsp"), {"verify": False}))
ck("parse json", ro.parse_nsz_line('{"type": "progress", "percent": 5.0}\n')["percent"] == 5.0)
ck("parse text", ro.parse_nsz_line("Traceback (most")["type"] == "text")
ck("parse broken json", ro.parse_nsz_line("{oops")["type"] == "text")
ck("error help", "prod.keys" in ro.nsz_error_text({"code": 703, "message": "Failed\nmore"}))
kd = d/"keys"; kd.mkdir(); (kd/"prod.keys").write_text("x = 00\n")
ck("find keys in a folder", ro.find_keys(str(kd)) == kd/"prod.keys")
ck("find keys as file", ro.find_keys(str(kd/"prod.keys")) == kd/"prod.keys")

# compress all, into an output folder, deleting originals
paths = sorted(r.path for r in roms)
q = queue.Queue()
out = d/"out"
ro.nsz_worker("compress", paths, {"keys": str(kd/"prod.keys"), "out_dir": str(out), "delete_source": True}, q, threading.Event(), cmd)
msgs = drain(q)
done = msgs[-1]
ck("done message", done[0] == "nsz_done" and done[1] == "compress", done[:2])
res = {r.path.name: r for r in done[2]}
ck("only NSP/XCI compressed", set(res) == {"Zelda [0100000000010000][v0].nsp", "Mario Kart [0100152000022000][v0].xci",
                                          "bad keys [0100000000020000].nsp", "dupe [0100000000030000].nsp"}, set(res))
z = res["Zelda [0100000000010000][v0].nsp"]
ck("nsp -> nsz written", z.ok and z.output == out/"Zelda [0100000000010000][v0].nsz" and z.output.exists(), z)
ck("xci -> xcz written", res["Mario Kart [0100152000022000][v0].xci"].output == out/"Mario Kart [0100152000022000][v0].xcz")
b = res["bad keys [0100000000020000].nsp"]
ck("keys error reported with advice", not b.ok and "prod.keys" in b.message, b.message)
dp = res["dupe [0100000000030000].nsp"]
ck("nsz skip reported as skipped", dp.skipped and "already exists" in dp.message, dp)
ck("originals deleted only on success", not (lib/"Zelda [0100000000010000][v0].nsp").exists()
   and (lib/"bad keys [0100000000020000].nsp").exists() and (lib/"dupe [0100000000030000].nsp").exists())
ck("deleted list", len(done[4]) == 2, done[4])
prog = [m for m in msgs if m[0] == "nsz_progress" and m[5] is not None]
ck("progress with percent", any(m[5] == 100.0 for m in prog) and all(m[2] == 4 for m in prog), prog[:3])
ck("in_size kept after delete", z.in_size == 4004, z.in_size)

# second run: output exists -> skipped without starting nsz; overwrite -> runs
(lib/"Zelda2 [0100000000050000].nsp").write_bytes(b"PFS0" + bytes(10))
(out/"Zelda2 [0100000000050000].nsz").write_bytes(b"old")
calls = (d/"calls.log").read_text().count("\n")
ro.nsz_worker("compress", [lib/"Zelda2 [0100000000050000].nsp"], {"out_dir": str(out)}, q, None, cmd)
r = drain(q)[-1][2][0]
ck("existing output skipped", r.skipped and (d/"calls.log").read_text().count("\n") == calls, r)
ro.nsz_worker("compress", [lib/"Zelda2 [0100000000050000].nsp"], {"out_dir": str(out), "overwrite": True}, q, None, cmd)
r = drain(q)[-1][2][0]
ck("overwrite runs with -w", r.ok and "-w" in (d/"calls.log").read_text().splitlines()[-1], r)

# decompress, verify, info
ro.nsz_worker("decompress", [out/"Zelda [0100000000010000][v0].nsz"], {}, q, None, cmd)
r = drain(q)[-1][2][0]
ck("nsz -> nsp beside the file", r.ok and r.output == out/"Zelda [0100000000010000][v0].nsp" and r.output.exists(), r)
ro.nsz_worker("verify", [lib/"Metroid [010093801237C000][v0].nsz", lib/"corrupt [0100000000040000].nsz"], {}, q, None, cmd)
rs = drain(q)[-1][2]
ck("verify ok", rs[0].ok and rs[0].message == "verified OK", rs[0])
ck("verify failure", not rs[1].ok and "BAD VERIFY" in rs[1].message, rs[1])
ro.nsz_worker("info", [lib/"Metroid [010093801237C000][v0].nsz"], {}, q, None, cmd)
r = drain(q)[-1][2][0]
ck("info lines collected", r.ok and any("TitleId" in l for l in r.lines), r.lines)

# Stop: kills nsz and removes the half-written file
(lib/"slow [0100000000060000].nsp").write_bytes(b"PFS0" + bytes(1000))
cancel = threading.Event()
t = threading.Thread(target=ro.nsz_worker, args=("compress", [lib/"slow [0100000000060000].nsp"], {}, q, cancel, cmd))
t0 = time.time(); t.start(); time.sleep(0.8); cancel.set(); t.join(10)
done = drain(q)[-1]
ck("stop ends quickly", not t.is_alive() and time.time() - t0 < 5, time.time() - t0)
ck("stop reported", done[3] is True and done[2][0].message == "stopped", done)
ck("partial output removed", not (lib/"slow [0100000000060000].nsz").exists())


# the real nsz, if installed: no keys -> readable error, nothing written
real = shutil.which("nsz")
if real:
    home = d/"home"; home.mkdir(); old = os.environ.get("HOME"); os.environ["HOME"] = str(home)
    os.environ.pop("XDG_CONFIG_HOME", None)
    (lib/"real [0100000000070000][v0].nsp").write_bytes(b"PFS0" + bytes(1000))
    r = ro.nsz_one([real], "compress", lib/"real [0100000000070000][v0].nsp", {})
    if old: os.environ["HOME"] = old
    ck("real nsz: missing keys explained", not r.ok and "keys" in r.message.lower(), r.message)
    ck("real nsz: no output left", not (lib/"real [0100000000070000][v0].nsz").exists())
else:
    print("SKIP real nsz checks (pip install nsz to run them)")

# compression options (level presets, solid/block, block size, long, threads, keep)
A = lambda o: ro.nsz_args("compress", Path("g.nsp"), o)
ck("level clamped to 1..22", A({"level": 40})[A({"level": 40}).index("-l")+1] == "22")
ck("auto mode: neither -B nor -S", "-B" not in A({}) and "-S" not in A({}))
ck("solid mode -> -S, no block size", "-S" in A({"mode": "solid", "block_size": 16}) and "-s" not in A({"mode": "solid", "block_size": 16}))
a = A({"mode": "block", "block_size": 22})
ck("block mode + size -> -B -s 22", "-B" in a and a[a.index("-s")+1] == "22", a)
ck("default block size not passed", "-s" not in A({"mode": "block", "block_size": 20}))
ck("old 'block' setting still means block", "-B" in A({"block": True}))
ck("long -> -L, threads -> -t", "-L" in A({"long": True}) and A({"threads": 6})[A({"threads": 6}).index("-t")+1] == "6")
ck("threads 0 = auto (no -t)", "-t" not in A({"threads": 0}))
a = A({"keep": True})
ck("keep -> -K and full verify -V", "-K" in a and "-V" in a and "-Q" not in a, a)
ck("decompress ignores compression options", not {"-l", "-B", "-S", "-L", "-K"} & set(ro.nsz_args("decompress", Path("g.nsz"), {"mode": "block", "long": True, "keep": True})))
ck("level notes", "default" in ro.nsz_level_note(18) and "Max" in ro.nsz_level_note(22) and "Fast" in ro.nsz_level_note(1))
ck("block sizes 16 KB..4 GB", ro.NSZ_BLOCK_SIZES[14] == "16 KB" and ro.NSZ_BLOCK_SIZES[20] == "1 MB" and ro.NSZ_BLOCK_SIZES[32] == "4 GB")

# keys folder (Settings > Open keys folder)
home = d/"khome"; home.mkdir(); oldx = os.environ.pop("XDG_CONFIG_HOME", None)
old_home = Path.home; Path.home = classmethod(lambda cls: home)  # HOME alone isn't used on Windows
ck("keys folder default = ~/.switch", ro.keys_folder() == home/".switch", ro.keys_folder())
(home/".config"/"nsz").mkdir(parents=True); (home/".config"/"nsz"/"prod.keys").write_text("x")
ck("keys folder = where keys were found", ro.keys_folder() == home/".config"/"nsz", ro.keys_folder())
ck("keys folder = picked folder", ro.keys_folder(str(kd)) == kd)
ck("keys folder = picked file's folder", ro.keys_folder(str(kd/"prod.keys")) == kd)
ck("keys folder = picked folder not made yet", ro.keys_folder(str(d/"newkeys")) == d/"newkeys")
Path.home = old_home
if oldx: os.environ["XDG_CONFIG_HOME"] = oldx
ck("Settings has Open keys folder", hasattr(ro.App, "open_keys_folder"))

shutil.rmtree(d, ignore_errors=True)
print("FAILURES:", f)
