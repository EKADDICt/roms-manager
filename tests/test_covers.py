"""Game covers: cache, local images, PS4/PS5 package icons, libretro-thumbnails lookup.

The network is never used: online lookups go through a fake fetch function, and
http_get is checked against a tiny local HTTP server. Images are generated here.
"""
import sys, types, tempfile, queue, json, struct, zlib, threading, time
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


def png(w=4, h=4, rgb=(200, 30, 30)):
    """A real, tiny RGB PNG built without Pillow."""
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    rows = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def png_size(data):
    return struct.unpack(">II", data[16:24])


PIL = ro._pil()
print("Pillow:", "yes" if PIL else "no (Pillow-only checks skipped)")
d = Path(tempfile.mkdtemp())

# --- image helpers -------------------------------------------------------------
ck("image_kind png / jpeg / gif / junk",
   [ro.image_kind(x) for x in (png(), b"\xff\xd8\xff\xe0xx", b"GIF89a..", b"hello")] ==
   ["png", "jpeg", "gif", ""])
blob, ext = ro.normalize_cover(png())
ck("normalize: small PNG is kept as a PNG", blob is not None and ext == ".png"
   and ro.image_kind(blob) == "png", ext)
ck("normalize: junk is refused with a reason", ro.normalize_cover(b"nope")[0] is None)
real_pil = ro._pil
ro._pil = lambda: None
ck("no Pillow: PNG still accepted", ro.normalize_cover(png())[1] == ".png")
b2, why = ro.normalize_cover(b"\xff\xd8\xff\xe0" + b"\x00" * 50)
ck("no Pillow: JPEG refused and says Pillow is needed", b2 is None and "Pillow" in why, why)
ro._pil = real_pil
if PIL:
    import io
    big = io.BytesIO()
    PIL.new("RGB", (1200, 900), (10, 120, 200)).save(big, "JPEG")
    b3, e3 = ro.normalize_cover(big.getvalue())
    ck("Pillow: big JPEG -> PNG, longest side 512", e3 == ".png" and png_size(b3) == (512, 384),
       (e3, b3 and png_size(b3)))
    pal = io.BytesIO()
    PIL.new("P", (20, 10)).save(pal, "GIF")
    ck("Pillow: palette GIF converted", ro.normalize_cover(pal.getvalue())[1] == ".png")

# --- names -----------------------------------------------------------------------
ck("libretro_name replaces & : ? etc.",
   ro.libretro_name('Tom & Jerry: Yes? A/B') == "Tom _ Jerry_ Yes_ A_B")
n = ro.cover_names("Super Mario World (USA)", "USA")
ck("No-Intro name is tried first as is", n[0] == "Super Mario World (USA)", n)
n = ro.cover_names("Super Mario World (U) [!]", "USA")
ck("GoodTools (U) [!] -> (USA)", "Super Mario World (USA)" in n, n)
n = ro.cover_names("Sonic The Hedgehog (USA, Europe) (Rev 1)", "USA")
ck("extra tags dropped as a fallback", "Sonic The Hedgehog (USA, Europe)" in n, n)
n = ro.cover_names("The Legend of Zelda - A Link to the Past", "Europe")
ck("no tags: region guesses, your region first",
   n[1] == "The Legend of Zelda - A Link to the Past (Europe)", n)
ck("'The X' also tried as 'X, The'",
   any(x.startswith("Legend of Zelda, The - A Link") for x in n), n)
ck("at most 8 names", len(ro.cover_names("A (B) (C) (D) [x]", "Japan")) <= 8)
listing = ["Super Mario 3D Land (USA) (En,Fr,Es)", "Super Mario 3D Land (Europe) (En,Fr,De)",
           "Super Mario 3D Land (Japan)", "Super Mario 64 DS (USA)"]
ck("best_listed: same title, your region",
   ro.best_listed(listing, "Super Mario 3D Land (Europe)", "Europe") ==
   "Super Mario 3D Land (Europe) (En,Fr,De)")
ck("best_listed: unknown region -> USA first",
   ro.best_listed(listing, "super mario 3d land", "") == "Super Mario 3D Land (USA) (En,Fr,Es)")
ck("best_listed: no match -> None", ro.best_listed(listing, "Zelda (USA)") is None)
ck("best_listed: 'The' and punctuation ignored",
   ro.best_listed(["Legend of Zelda, The (USA)"], "The Legend of Zelda (U) [!]") ==
   "Legend of Zelda, The (USA)")


# fuzzy matching
W = ro._title_words
ck("title words: tags, 'The', punctuation", W("The Legend of Zelda: A Link to the Past (USA) [!]")
   == W("Legend of Zelda, The - A Link to the Past (Europe) (Rev 1)"), W("The Legend of Zelda: A"))
ck("title words: accents, & and roman numerals",
   W("Pokémon Snap (USA)") == W("Pokemon Snap") and W("Tom & Jerry") == W("Tom and Jerry")
   and W("Final Fantasy VII (USA) (Disc 1)") == W("Final Fantasy 7"))
ck("title words: 'World' kept in a plain name", W("Super Mario World") == ["super", "mario", "world"])
ck("title words: scene style name", W("Super_Mario_World_USA_SNES") == W("Super Mario World (USA)"),
   W("Super_Mario_World_USA_SNES"))
lst2 = ["Legend of Zelda, The - A Link to the Past (USA)", "Final Fantasy III (USA)",
        "Final Fantasy II (USA)", "Teenage Mutant Ninja Turtles IV - Turtles in Time (USA)",
        "Street Fighter II Turbo (USA)", "Street Fighter II - The World Warrior (USA)",
        "Pokemon - Red Version (USA, Europe)", "Pokemon - Blue Version (USA, Europe)"]
ck("best_listed: ': ' vs ' - ' and 'The' moved",
   ro.best_listed(lst2, "The Legend of Zelda: A Link to the Past (U) [!]") == lst2[0])
ck("best_listed: III not confused with II", ro.best_listed(lst2, "Final Fantasy 3 (USA)") == lst2[1])
ck("best_listed: sequel number must match", ro.best_listed(lst2[2:3], "Final Fantasy III (USA)") is None)
ck("best_listed: small difference still found (subtitle missing a dash)",
   ro.best_listed(lst2, "Teenage Mutant Ninja Turtles IV Turtles in Time (USA)") == lst2[3])
ck("best_listed: different game in a series is not picked",
   ro.best_listed(lst2, "Pokemon - Yellow Version (USA)") is None,
   ro.rank_listed(lst2, "Pokemon - Yellow Version (USA)")[:2])
ck("rank_listed: Street Fighter II candidates come first",
   [n for _, n in ro.rank_listed(lst2, "Street Fighter II")][:2] ==
   ["Street Fighter II Turbo (USA)", "Street Fighter II - The World Warrior (USA)"] or
   {n for _, n in ro.rank_listed(lst2, "Street Fighter II")[:2]} ==
   {"Street Fighter II Turbo (USA)", "Street Fighter II - The World Warrior (USA)"},
   ro.rank_listed(lst2, "Street Fighter II"))

# --- PS4 / PS5 package icon ---------------------------------------------------------
def cnt_pkg(entries):
    h = bytearray(0x1000)
    h[0:4] = b"\x7fCNT"
    table = 0x1000
    at = table + 32 * len(entries)
    tab, blobs = b"", b""
    for eid, blob, enc in entries:
        tab += struct.pack(">IIIIII8x", eid, 0, 0x80000000 if enc else 0, 0, at + len(blobs), len(blob))
        blobs += blob + b"\x00" * (-len(blob) % 16)
    struct.pack_into(">I", h, 0x10, len(entries))
    struct.pack_into(">I", h, 0x18, table)
    return bytes(h) + tab + blobs


icon = png(8, 8, (1, 2, 3))
p = d / "game.pkg"
p.write_bytes(cnt_pkg([(0x1000, b"\x00PSF", False), (0x1200, icon, False)]))
ck("PS4 pkg: icon0.png read from the clear entry", ro.read_pkg_icon(p) == icon)
p.write_bytes(cnt_pkg([(0x1200, icon, True)]))
ck("encrypted icon entry is not read", ro.read_pkg_icon(p) is None)
p.write_bytes(cnt_pkg([(0x1200, b"not a png at all", False)]))
ck("icon entry that isn't an image is ignored", ro.read_pkg_icon(p) is None)
inner = cnt_pkg([(0x1200, icon, False)])
fih = bytearray(0x200)
fih[0:4] = b"\x7fFIH"
fih[0x58:0x60] = (0x200).to_bytes(8, "little")
p.write_bytes(bytes(fih) + inner)
ck("PS5 FIH-wrapped pkg: icon read from the inner CNT", ro.read_pkg_icon(p) == icon)
(d / "short.pkg").write_bytes(b"\x7fCNT")
ck("truncated pkg: no crash", ro.read_pkg_icon(d / "short.pkg") is None)
ck("missing file: no crash", ro.read_pkg_icon(d / "nope.pkg") is None)

# --- local images -------------------------------------------------------------------
lib = d / "lib"; (lib / "covers").mkdir(parents=True)
rom1 = lib / "Alpha (USA).sfc"; rom1.write_bytes(b"x")
(lib / "Alpha (USA).png").write_bytes(png())
rom2 = lib / "Beta (Europe).sfc"; rom2.write_bytes(b"x")
(lib / "covers" / "Beta (Europe).jpg").write_bytes(b"\xff\xd8\xff")
ck("image with the same name next to the ROM", ro.local_cover_file(rom1) == lib / "Alpha (USA).png")
ck("image in a covers/ folder", ro.local_cover_file(rom2) == lib / "covers" / "Beta (Europe).jpg")
ck("no image -> None", ro.local_cover_file(lib / "Gamma.sfc") is None)


# --- cache + find_cover ---------------------------------------------------------------
def R(path, system="Super Nintendo", region="USA", pkg=None):
    return ro.Rom(Path(path), system, 1, region, pkg=pkg)


calls = []


def fake_fetch(table):
    def fetch(url, timeout=None):
        calls.append(url)
        v = table.get(url)
        if isinstance(v, Exception):
            raise v
        return v
    return fetch


cache = ro.CoverCache(d / "cache")
r1 = R(rom1)
pth, msg = ro.find_cover(r1, cache, online=False)
ck("local image is copied into the cache", pth is not None and pth.parent == d / "cache"
   and "Alpha (USA).png" in msg, msg)
ck("cache index records the source",
   cache.entry(cache.key(r1)).get("source") == "file: Alpha (USA).png", cache.entry(cache.key(r1)))
(lib / "Alpha (USA).png").unlink()
ck("cached cover is still there after the image is gone",
   ro.find_cover(r1, cache, online=False)[0] == pth)
ck("key survives a move to another folder",
   cache.key(R(d / "elsewhere" / "Alpha (USA).sfc")) == cache.key(r1))
ck("key depends on the system", cache.key(R(rom1, "Nintendo NES")) != cache.key(r1))
pk = {"title_id": "CUSA01234", "content_id": "UP0001-CUSA01234_00-SYNTHETICTEST001",
      "title": "Synthetic Quest"}
ck("pkg key follows the content ID, not the file name",
   cache.key(R(d / "a.pkg", ro.PS4, pkg=pk)) == cache.key(R(d / "renamed.pkg", ro.PS4, pkg=pk)))
ck("pkg cover title is the package title", ro.cover_title(R(d / "x.pkg", ro.PS4, pkg=pk)) ==
   "Synthetic Quest")

pk_path = d / "Quest.pkg"
pk_path.write_bytes(cnt_pkg([(0x1200, icon, False)]))
pth, msg = ro.find_cover(R(pk_path, ro.PS4, pkg=pk), cache, online=True,
                         fetch=fake_fetch({}))
ck("PS4 pkg icon used before going online", pth is not None and "package" in msg and not calls,
   (msg, calls))

# online: off -> nothing fetched
r3 = R(lib / "Super Mario World (USA).sfc")
calls.clear()
pth, msg = ro.find_cover(r3, cache, online=False, fetch=fake_fetch({}))
ck("online off: nothing is downloaded", pth is None and not calls and "online" in msg, msg)

# online: exact No-Intro name on GitHub raw
url = ro.LIBRETRO_RAW.format(repo="Nintendo_-_Super_Nintendo_Entertainment_System",
                             name="Super%20Mario%20World%20%28USA%29")
calls.clear()
pth, msg = ro.find_cover(r3, cache, online=True, fetch=fake_fetch({url: png(6, 6)}))
ck("online: libretro-thumbnails URL built from system + name", calls[:1] == [url], calls[:1])
ck("online: cover cached", pth is not None and pth.is_file() and "libretro" in msg, msg)
calls.clear()
ck("second time: from the cache, no download",
   ro.find_cover(r3, cache, online=True, fetch=fake_fetch({}))[0] == pth and not calls, calls)

# online: offline -> clear message, no miss recorded, no crash
r4 = R(lib / "Earthbound (USA).sfc")
def offline(url, timeout=None):
    raise ro.CoverOffline("no network")


pth, msg = ro.find_cover(r4, cache, online=True, fetch=offline)
ck("offline: says so and returns no cover", pth is None and msg.startswith("offline"), msg)
ck("offline: not remembered as a miss", not cache.recent_miss(cache.key(r4)))

# online: GitHub down -> libretro server is tried
site = ro.LIBRETRO_SITE.format(system="Nintendo%20-%20Super%20Nintendo%20Entertainment%20System",
                               name="Earthbound%20%28USA%29")
calls.clear()
tbl = {u: ro.CoverOffline("blocked") for u in
       [ro.LIBRETRO_RAW.format(repo="Nintendo_-_Super_Nintendo_Entertainment_System",
                               name="Earthbound%20%28USA%29")]}
tbl[site] = png()
pth, msg = ro.find_cover(r4, cache, online=True, fetch=fake_fetch(tbl))
ck("GitHub unreachable: falls back to thumbnails.libretro.com", pth is not None and site in calls,
   calls)

# online: not found -> listing (GitHub trees API) picks the closest name
r5 = R(lib / "Super Mario 3D Land (USA).3ds", "Nintendo 3DS")
repo = "Nintendo_-_Nintendo_3DS"
tree_top = json.dumps({"tree": [{"path": "Named_Boxarts", "type": "tree", "sha": "abc"},
                                {"path": "Named_Snaps", "type": "tree", "sha": "def"}]}).encode()
tree_box = json.dumps({"tree": [{"path": n + ".png", "type": "blob"} for n in listing]}).encode()
good = ro.LIBRETRO_RAW.format(repo=repo, name="Super%20Mario%203D%20Land%20%28USA%29%20%28En%2CFr%2CEs%29")
tbl = {ro.LIBRETRO_TREE.format(repo=repo, sha="master"): tree_top,
       ro.LIBRETRO_TREE.format(repo=repo, sha="abc"): tree_box, good: png()}
calls.clear()
pth, msg = ro.find_cover(r5, cache, online=True, fetch=fake_fetch(tbl))
ck("name list used when the exact name is missing", pth is not None and
   "(En,Fr,Es)" in msg, (msg, calls))
ck("name list is cached on disk", (d / "cache" / "lists" / f"{repo}.json").is_file())
calls.clear()
cache.listing(repo, fake_fetch({}))
ck("cached name list is reused (no download)", not calls, calls)

# name list from the libretro site's directory page when the GitHub API can't be used
cs = ro.CoverCache(d / "cache_site")
page = ('<html><a href="../">../</a><a href="Wario%20Land%20%28Japan%2C%20USA%29.png">W</a>'
        '<a href="Mario%27s%20Tennis%20%28Japan%2C%20USA%29.png">M</a></html>').encode()
site_dir = ro.LIBRETRO_SITE_DIR.format(system="Nintendo%20-%20Virtual%20Boy")
rate = {ro.LIBRETRO_TREE.format(repo="Nintendo_-_Virtual_Boy", sha="master"):
        ro.CoverOffline("HTTP 403"), site_dir: page}
names = cs.listing("Nintendo - Virtual Boy", fake_fetch(rate))
ck("name list from thumbnails.libretro.com directory page",
   names == ["Wario Land (Japan, USA)", "Mario's Tennis (Japan, USA)"], names)
cands, why = ro.search_covers("Virtual Boy", "wario land", "USA", cs, fake_fetch({}))
ck("search_covers: ranked candidates from the cached list",
   cands and cands[0][:2] == ("Nintendo - Virtual Boy", "Wario Land (Japan, USA)"), (cands, why))
ck("search_covers: system with no source explains why",
   ro.search_covers("Nintendo Switch", "x", "", cs, fake_fetch({}))[1].startswith("No free"))
c_off = ro.CoverCache(d / "cache_off")
ck("search_covers: offline says so", "Offline" in ro.search_covers(
   "Virtual Boy", "wario", "", c_off, offline)[1] or
   "couldn't be read" in ro.search_covers("Virtual Boy", "wario", "", c_off, offline)[1])
ck("offline list is not cached as empty", not (d / "cache_off" / "lists").exists())
ck("libretro_fetch: exact name", ro.libretro_fetch(
   "Nintendo - Virtual Boy", "Wario Land (Japan, USA)", fake_fetch({ro.LIBRETRO_RAW.format(
       repo="Nintendo_-_Virtual_Boy", name="Wario%20Land%20%28Japan%2C%20USA%29"): png()})) == png())

# misses from an older matching version are retried
co = ro.CoverCache(d / "cache_old")
ro_old = R(lib / "Old Miss (USA).sfc")
co._set(co.key(ro_old), {"source": "miss", "time": int(time.time())})
ck("miss recorded by an older version is retried", not co.recent_miss(co.key(ro_old)))

# online: nothing anywhere -> a miss, not asked again, force retries
r6 = R(lib / "Unknown Thing (USA).sfc")
calls.clear()
pth, msg = ro.find_cover(r6, cache, online=True, fetch=fake_fetch({}))
ck("not found: no cover, says to try Search cover", pth is None and "Search cover" in msg, msg)
n_calls = len(calls)
ck("not found: at most 8 names + 2 list requests", 0 < n_calls <= 10, calls)
calls.clear()
pth, msg = ro.find_cover(r6, cache, online=True, fetch=fake_fetch({}))
ck("miss remembered: no new downloads, same reason", not calls and "recently" in msg
   and "no match" in msg, (msg, calls))
calls.clear()
ro.find_cover(r6, cache, online=True, fetch=fake_fetch({}), force=True)
ck("force: looks again", len(calls) > 0)
ck("system without online box art: no download",
   ro.find_cover(R(d / "x.nsp", "Nintendo Switch"), cache, True, fake_fetch({}))[1]
   .startswith("no free online box art"))

# manual cover + remove
r7 = R(lib / "Manual (USA).sfc")
k7 = cache.key(r7)
p7, _ = cache.store(k7, png(3, 3), "set by you")
ck("manual cover stored", p7 is not None and cache.entry(k7)["source"] == "set by you")
cache.remove(k7)
calls.clear()
pth, msg = ro.find_cover(r7, cache, online=True, fetch=fake_fetch({}))
ck("removed cover: gone and not looked up again automatically",
   pth is None and not calls and "removed" in msg, (msg, calls))
ck("store refuses junk", cache.store(k7, b"junk", "x")[0] is None)
ck("index survives a reload", ro.CoverCache(d / "cache").entry(k7).get("source") == "removed")
(d / "cache2").mkdir()
(d / "cache2" / "index.json").write_text("{broken")
ck("broken index.json: no crash", ro.CoverCache(d / "cache2").entry("x") == {})

# bulk worker
q = queue.Queue()
c3 = ro.CoverCache(d / "cache3")
alpha = lib / "Alpha2 (USA).sfc"; alpha.write_bytes(b"x"); (lib / "Alpha2 (USA).png").write_bytes(png())
ro.cover_worker([R(alpha), R(lib / "Zeta (USA).sfc")], c3, False, q)
msgs = [q.get_nowait() for _ in range(q.qsize())]
ck("bulk: progress + done (1 of 2 found)", msgs[-1][:5] == ("cover_bulk_done", 1, 2, False, "")
   and msgs[0] == ("cover_progress", 1, 2), msgs)
ck("bulk: lists the game still missing a cover, with the reason",
   [m[:2] for m in msgs[-1][5]] == [("Super Nintendo", "Zeta (USA).sfc")]
   and "online lookup is off" in msgs[-1][5][0][2], msgs[-1])
q = queue.Queue()
ro.cover_worker([R(lib / f"G{i} (USA).sfc") for i in range(5)], ro.CoverCache(d / "c4"), True, q,
                fetch=offline)
msgs = [q.get_nowait() for _ in range(q.qsize())]
ck("bulk: stops at the first offline error", msgs[-1][0] == "cover_bulk_done"
   and msgs[-1][4].startswith("offline") and len(msgs) == 1, msgs)
ev = threading.Event(); ev.set(); q = queue.Queue()
ro.cover_worker([R(alpha)], c3, False, q, ev)
ck("bulk: Stop is honoured", q.get_nowait() == ("cover_bulk_done", 0, 1, True, "", []))
rep_txt = ro.missing_report([("Super Nintendo", "Zeta (USA).sfc", "no match in libretro-thumbnails"),
                             ("Nintendo Switch", "Game [0100].nsp", "no free online box art"),
                             ("Nintendo Switch", "Other [0100].nsz", "no free online box art")])
ck("missing report: grouped by system, biggest first, Switch flagged as having no source",
   rep_txt.splitlines()[0].startswith("3 game") and rep_txt.index("Nintendo Switch: 2")
   < rep_txt.index("Super Nintendo: 1") and "no free online box art" in rep_txt
   and "Zeta (USA).sfc" in rep_txt, rep_txt)

# --- http_get against a local server (no internet needed) -----------------------------
import http.server
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.endswith("/ok.png"):
            body = png(); self.send_response(200)
        elif self.path.endswith("/boom"):
            body = b""; self.send_response(500)
        else:
            body = b""; self.send_response(404)
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): pass
srv = http.server.HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}"
ck("http_get: 200 -> bytes", ro.http_get(base + "/ok.png", 5) == png())
ck("http_get: 404 -> None", ro.http_get(base + "/missing.png", 5) is None)
try:
    ro.http_get(base + "/boom", 5); ck("http_get: 500 -> CoverOffline", False)
except ro.CoverOffline:
    ck("http_get: 500 -> CoverOffline", True)
srv.shutdown(); srv.server_close()
t0 = time.time()
try:
    ro.http_get(base + "/ok.png", 2); ck("http_get: server gone -> CoverOffline", False)
except ro.CoverOffline:
    ck("http_get: server gone -> CoverOffline quickly", time.time() - t0 < 5)

ck("every system mapped to libretro is a known system",
   set(ro.LIBRETRO_SYSTEMS) <= set(ro.ALL_SYSTEMS), set(ro.LIBRETRO_SYSTEMS) - set(ro.ALL_SYSTEMS))
print("FAILURES:", f)
sys.exit(1 if f else 0)
