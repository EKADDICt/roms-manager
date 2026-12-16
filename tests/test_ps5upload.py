"""PS5 tab + PS5Upload: tab membership, which files are sent, and the calls made to a
stand-in PS5Upload engine (the routes of engine 13.x: /api/version, /api/queue)."""
import sys, types, json, queue, threading, tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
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

PS5, PS4, PS3 = "Sony PlayStation 5", "Sony PlayStation 4", "Sony PlayStation 3"

# ---- the PS5 tab
ck("PS5 tab sits right after Sony", ro.TABS.index(ro.TAB_PS5) == ro.TABS.index("Sony") + 1)
ck("PS5 tab: PS5 and PS4 games only",
   [ro.in_tab(s, ro.TAB_PS5) for s in (PS5, PS4, PS3, "Sony PSP", "Nintendo Switch")]
   == [True, True, False, False, False])
ck("PS5 / PS4 games stay in the Sony tab too", ro.in_tab(PS5, "Sony") and ro.in_tab(PS4, "Sony"))
c = ro.tab_counts([PS5, PS4, PS3, "Super Nintendo"])
ck("counts", (c["All"], c["Sony"], c[ro.TAB_PS5], c["Nintendo"]) == (4, 3, 2, 1), c)

# ---- which files are sent
tmp = Path(tempfile.mkdtemp())
def rom(name, system, pkg):
    p = tmp / name; p.write_bytes(b"x")
    return ro.Rom(path=p, system=system, size=1, region="", pkg=pkg)
game = rom("Game.pkg", PS5, {"title": "Some Game", "title_id": "PPSA01234"})
upd = rom("upd.pkg", PS4, {"title_id": "CUSA00001"})
ps3 = rom("ps3.pkg", PS3, {"title_id": "BLUS00001"})
iso = rom("x.iso", PS5, None)
ck("installable: PS4/PS5 .pkg only",
   [ro.ps5u_installable(r) for r in (game, upd, ps3, iso)] == [True, True, False, False])
item = ro.ps5u_queue_item(" 192.168.1.20 ", game)
ck("queue item body", item == {"console": "192.168.1.20", "kind": "install",
                               "label": "Some Game [PPSA01234]",
                               "request": {"source": {"host_file": str(game.path.resolve())}}},
   item)
ck("label falls back to the file name", ro.ps5u_queue_item("x", upd)["label"] == "upd [CUSA00001]")

# ---- engine address + app lookup
ck("engine url", (ro.ps5u_engine_url(""), ro.ps5u_engine_url("10.0.0.5:19113/"))
   == ("http://127.0.0.1:19113", "http://10.0.0.5:19113"))
exe = tmp / "PS5Upload.exe"; exe.write_bytes(b"MZ")
ck("saved app path wins", ro.find_ps5upload(str(exe)) == str(exe))
ck("missing saved path -> None", ro.find_ps5upload(str(tmp / "nope.exe")) is None)

# ---- a stand-in engine
seen = []
class Engine(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        seen.append(("GET", self.path, None))
        if self.path == "/api/version":
            self._send(200, {"version": "13.1.37", "default_console": "192.168.1.20"})
        elif self.path.startswith("/api/queue"):
            self._send(200, {"items": [{"id": "q-1", "label": "Some Game", "status": "done",
                                        "verdict": "installed"},
                                       {"id": "q-2", "label": "Bad", "status": "failed",
                                        "error": "not enough space"}]})
        else:
            self._send(404, {"error": "no such route", "code": "not_found"})
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        seen.append(("POST", self.path, body))
        if "upd" in body["label"]:
            self._send(400, {"error": "request does not fit /api/pkg/install", "code": "bad_request"})
        else:
            self._send(201, dict(body, id="q-" + str(len(seen)), status="queued"))
srv = ThreadingHTTPServer(("127.0.0.1", 0), Engine)
threading.Thread(target=srv.serve_forever, daemon=True).start()
eng = f"http://127.0.0.1:{srv.server_address[1]}"

st, rep = ro.ps5u_call(eng, "GET", "/api/version")
ck("version", st == 200 and rep["version"] == "13.1.37", (st, rep))
q, cancel = queue.Queue(), threading.Event()
ro.ps5u_send_worker(eng, "192.168.1.20", [game, upd], q, cancel)
msgs = []
while not q.empty():
    msgs.append(q.get())
done = msgs[-1]
ck("progress then done", [m[0] for m in msgs] == ["ps5u_progress", "ps5u_progress", "ps5u_done"],
   msgs)
ck("one POST /api/queue per package", [(m, p) for m, p, _ in seen if m == "POST"]
   == [("POST", "/api/queue")] * 2, seen)
ck("body sent as built", seen[-2][2] == ro.ps5u_queue_item("192.168.1.20", game), seen[-2])
ck("results: ok + engine error", [(n, ok) for n, ok, _ in done[1]]
   == [("Game.pkg", True), ("upd.pkg", False)] and "HTTP 400" in done[1][1][2]
   and "does not fit" in done[1][1][2], done)
st, rep = ro.ps5u_call(eng, "GET", "/api/queue?console=192.168.1.20")
report = ro.ps5u_queue_report(rep)
ck("queue report", "[done] Some Game - installed" in report and "not enough space" in report,
   report)
ck("empty queue", ro.ps5u_queue_report({"items": []}) == "The queue is empty.")

cancel.set(); q = queue.Queue()
ro.ps5u_send_worker(eng, "x", [game], q, cancel)
m = [q.get() for _ in range(q.qsize())]
ck("Stop before sending", m == [("ps5u_done", [], True)], m)

# ---- making a package (Workshop) with the recommended compression
ck("Balanced is the default level", ro.PS5U_PKG_LEVEL == "balanced"
   and "recommended" in ro.PS5U_PKG_LEVELS["balanced"])
ck("unknown level -> balanced", ro.ps5u_level("ultra") == "balanced" and ro.ps5u_level("stored") == "stored")
game_dir = tmp / "PPSA01234-app"; (game_dir / "sce_sys").mkdir(parents=True)
ck("folder check: eboot missing", "eboot.bin" in ro.ps5u_game_folder_problem(game_dir))
(game_dir / "eboot.bin").write_bytes(b"x")
ck("folder check: ok", ro.ps5u_game_folder_problem(game_dir) == "")
ck("build body", ro.ps5u_build_body(game_dir, "", "balanced")
   == {"source": str(game_dir.resolve()), "compression": "balanced"})
polls = {"n": 0}
def jobs_get(self):
    polls["n"] += 1
    if polls["n"] < 3:
        self._send(200, {"status": "running", "stage": {"id": "compress", "index": 2, "count": 5,
                                                         "done": polls["n"], "total": 4}})
    else:
        self._send(200, {"status": "done", "dest": "/out/PPSA01234.pkg"})
old_get, old_post = Engine.do_GET, Engine.do_POST
def do_GET(self):
    if self.path.startswith("/api/jobs/"):
        seen.append(("GET", self.path, None)); return jobs_get(self)
    return old_get(self)
def do_POST(self):
    if self.path == "/api/fpkg/build":
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        seen.append(("POST", self.path, body))
        if not body["source"].endswith("-app"):
            return self._send(400, {"error": "no param.json", "code": "bad_request"})
        return self._send(202, {"job_id": "job-1"})
    if self.path.startswith("/api/jobs/"):
        self.rfile.read(int(self.headers["Content-Length"]))
        seen.append(("POST", self.path, None))
        return self._send(200, {"ok": True})
    return old_post(self)
Engine.do_GET, Engine.do_POST = do_GET, do_POST
seen.clear(); q = queue.Queue()
ro.ps5u_build_worker(eng, game_dir, "", "balanced", "192.168.1.20", q, threading.Event(), poll=0)
m = [q.get() for _ in range(q.qsize())]
ck("build: sent balanced", seen[0][:2] == ("POST", "/api/fpkg/build")
   and seen[0][2]["compression"] == "balanced", seen[:1])
ck("build: progress words", m[0] == ("ps5u_build_progress", "Compressing", 1, 4), m[:1])
ck("build: done with the package", m[-1][:3] == ("ps5u_build_done", True, "/out/PPSA01234.pkg"), m[-1])
ck("build: install queued", seen[-1][1] == "/api/queue" and seen[-1][2]["request"]
   == {"source": {"host_file": "/out/PPSA01234.pkg"}} and "Queued" in m[-1][3], (seen[-1], m[-1]))
seen.clear(); polls["n"] = 9; q = queue.Queue()
ro.ps5u_build_worker(eng, game_dir, "", "fast", "", q, threading.Event(), poll=0)
m = [q.get() for _ in range(q.qsize())]
ck("build without a console: nothing queued", all(p != "/api/queue" for _, p, _ in seen)
   and m[-1][1] and m[-1][3] == "", (seen, m))
q = queue.Queue()
ro.ps5u_build_worker(eng, tmp, "", "balanced", "", q, threading.Event(), poll=0)
m = [q.get() for _ in range(q.qsize())]
ck("build refused -> error words", m == [("ps5u_build_done", False,
   "no param.json (HTTP 400)", "", False)], m)
seen.clear(); polls["n"] = 0; c2 = threading.Event(); c2.set(); q = queue.Queue()
ro.ps5u_build_worker(eng, game_dir, "", "balanced", "", q, c2, poll=0)
m = [q.get() for _ in range(q.qsize())]
ck("Stop cancels the job", ("POST", "/api/jobs/job-1/cancel") in [(a, b) for a, b, _ in seen]
   and m[-1][-1] is True, (seen, m))

srv.shutdown(); srv.server_close()
st, rep = ro.ps5u_call(eng, "GET", "/api/version", timeout=2)
ck("engine gone -> 0", st == 0 and rep is None, (st, rep))
ck("words for it", "isn't running" in ro.ps5u_error(0, None))
q = queue.Queue()
ro.ps5u_send_worker(eng, "x", [game, game, game], q, threading.Event())
m = [q.get() for _ in range(q.qsize())]
ck("engine gone: stops after the first failure", len(m[-1][1]) == 1 and not m[-1][1][0][1], m)

print("FAILURES:", f)
sys.exit(1 if f else 0)
