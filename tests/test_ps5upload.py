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
