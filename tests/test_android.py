"""The Android app's Python side (android/app/src/main/python), run on this computer."""
import json, os, sys, tempfile, time, zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
tmp = Path(tempfile.mkdtemp())
os.environ["HOME"] = os.environ["USERPROFILE"] = str(tmp / "home")
os.environ["NEON_SHARED"] = str(tmp / "shared")
(tmp / "home").mkdir()
sys.path[:0] = [str(ROOT), str(ROOT / "android/app/src/main/python")]
import bridge
f = 0
def ck(l, ok, d=""):
    global f; f += (not ok); print("OK  " if ok else "FAIL", l, "" if ok else f"-> {d}")

def api(method, **kw):
    r = json.loads(bridge.call(method, json.dumps(kw)))
    if not r["ok"]:
        raise RuntimeError(r["error"])
    return r["result"]

def wait():
    alerts, reports = [], []
    for _ in range(400):
        s = api("state")
        alerts += s["alerts"]; reports += s["reports"]
        if not s["busy"]:
            return dict(s, alerts=alerts, reports=reports)
        time.sleep(0.025)
    raise RuntimeError("still busy: " + s["status"])

busy = []
class Listener:
    def onBusy(self, b): busy.append(b)

src, dst = tmp / "roms", tmp / "sorted"
src.mkdir(); dst.mkdir()
gba = bytearray(0x200); gba[0xB2] = 0x96; gba[0xAC:0xB0] = b"AXVE"
(src / "Game A (USA).gba").write_bytes(gba)
(src / "Game B (Japan).nes").write_bytes(b"NES\x1a\x01\x01" + bytes(10 + 16384 + 8192))
(src / "Game B copy (Japan).nes").write_bytes((src / "Game B (Japan).nes").read_bytes())
with zipfile.ZipFile(src / "Game C (Europe).zip", "w") as z:
    z.writestr("Game C (Europe).sms", b"x" * 100)

bridge.start(Listener())
ck("starts without tkinter or a window", api("state")["total"] == 0)
s = api("state")
ck("every choice list holds the current value",
   all(s["options"][k] in v for k, v in s["choices"].items()), s["options"])
api("scan"); s = wait()
ck("scan without a folder explains itself", s["alerts"] and "folder" in s["alerts"][0][2], s["alerts"])
api("set", name="src", value=str(src)); api("set", name="dst", value=str(dst))
api("set", name="profile", value=bridge.ro.PROFILE_GENERIC)
api("scan"); s = wait()
ck("scan finds the games", s["total"] == 4, s["status"])
ck("busy start / stop reach Android", busy[:2] == [True, False], busy)
rows = api("rows")["rows"]
by = {r["name"]: r for r in rows}
ck("systems identified", by["Game A (USA).gba"]["system"] == "Game Boy Advance"
   and by["Game C (Europe).zip"]["system"] == "Sega Master System", by)
ck("tabs have counts", dict(s["tabs"])["Nintendo"] == 3, s["tabs"])
ck("rows page", len(api("rows", offset=3, limit=2)["rows"]) == 1)

api("tab", name="Sega"); s = api("state")
ck("tab filters the list", s["listed"] == 1 and s["tab"] == "Sega", s)
api("tab", name="All")
api("system", iid="sys:Nintendo NES"); ck("system filter", api("state")["listed"] == 2)
api("system", iid="__all__")
api("set", name="search", value="game a"); ck("search", api("state")["listed"] == 1)
api("set", name="search", value="")
api("filter", which="region", hidden=["Japan"]); ck("region filter", api("state")["listed"] == 2)
api("filter", which="region", hidden=[])
api("duplicates"); s = wait(); ck("duplicates found", "1 exact" in s["status"], s["status"])

d = api("detail", uid=by["Game A (USA).gba"]["id"])
ck("game details", ["System", "Game Boy Advance"] in d["info"] and d["cover"] == "", d["info"])
png = bridge.base64.b64decode("".join(bridge.ro.APP_ICON_PNG))
(tmp / "c.png").write_bytes(png)
d = api("set_cover", uid=d["id"], path=str(tmp / "c.png"))
ck("cover from a file", d["cover"].startswith("data:image/png;base64,"), d["cover"][:40])
ck("cover removed", api("remove_cover", uid=d["id"])["cover"] == "")

# sort one selected game, then everything, then undo
before = sorted(p.name for p in src.iterdir())
q = api("organize")
ck("organize asks first", "Move 4 listed" in q.get("confirm", ""), q)
ck("nothing moved before the answer", sorted(p.name for p in src.iterdir()) == before)
ck("one game selected", api("select", ids=[by["Game A (USA).gba"]["id"]]) == 1)
ck("organize uses the selection", "Move 1 selected" in api("organize")["confirm"])
api("select", every=False)
ck("confirmed organize starts", api("organize", yes=True) == {})
s = wait(); s2 = wait()
ck("moved into maker / system folders",
   (dst / "Nintendo/Game Boy Advance/Game A (USA).gba").is_file(), sorted(dst.rglob("*")))
ck("result is announced", any("Moved 4" in a[2] for a in s["alerts"] + s2["alerts"]), s["alerts"])
ck("undo is offered", api("state")["undo"])
ck("undo asks first", "Undo the last" in api("undo").get("confirm", ""))
api("undo", yes=True); wait(); s = wait()
ck("undo puts everything back", sorted(p.name for p in src.iterdir()) == before)
ck("undo is used up", not s["undo"])

# copies must survive Android's storage refusing chmod
old = bridge._copystat
def refuse(*a, **k): raise PermissionError("Operation not permitted")
bridge._copystat = refuse
api("set", name="mode", value="copy"); api("organize", yes=True); s = wait(); wait()
bridge._copystat = old
ck("copy works where permissions can't be set",
   not any(a[0] == "warning" for a in s["alerts"]) and len(list(dst.rglob("*.nes"))) == 2, s["alerts"])

api("set", name="profile", value=bridge.ro.PROFILE_POCKET)
s = api("state")
ck("device profile changes the folders", s["device"] and s["options"]["structure"] in s["choices"]["structure"])
api("check_card"); s = api("state")
ck("SD card check", any("Pocket SD card" in a[2] for a in s["alerts"]), s["alerts"])
for name in bridge.ro.PROFILES:
    api("set", name="profile", value=name); api("check_card")
    ck(f"card check: {name}", len(api("state")["alerts"]) == 1)
api("export_csv")
ck("CSV export", (tmp / "shared/Download/roms.csv").read_text("utf-8").count("\n") == 5)
b = api("browse", path=str(tmp))
ck("folder picker lists folders", "roms" in b["dirs"] and not b["files"], b)
ck("folder picker lists wanted files", api("browse", path=str(tmp), exts=[".png"])["files"] == ["c.png"])
ck("new folder", api("make_folder", path=str(tmp), name="a/b")["path"].endswith("a_b"))
for bad in (("set", {"name": "cfg", "value": 1}), ("set", {"name": "profile", "value": "x"}),
            ("set_keys", {"path": str(tmp / "c.png")}), ("browse", {"path": "/nope"}), ("nope", {})):
    ck(f"bad call is refused: {bad}", json.loads(bridge.call(bad[0], json.dumps(bad[1])))["ok"] is False)
ck("settings are saved", json.loads(bridge.ro.CONFIG_FILE.read_text())["source"] == str(src))
print(f"\nFAILURES: {f}")
