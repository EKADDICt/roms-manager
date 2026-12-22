"""8BitDo controller status: which model goes on which maker tab, battery parsing and the device
lookup, with a stand-in hidapi module (no real controller in the tests)."""
import sys, types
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

def rep(rid, b, n=34):
    r = bytearray(n); r[0] = rid
    if n > 14: r[14] = b
    return list(r)
usb = lambda b: rep(0x04, b)
bt = lambda b: rep(0x01, b)

# ---- report parsing
ck("USB, on battery 63%", ro.eightbitdo_battery_from_report(usb(63)) == (63, False, False))
ck("BT, charging 40%", ro.eightbitdo_battery_from_report(bt(0x80 | 40)) == (40, True, False))
ck("100 = charged (charging bit or not)", ro.eightbitdo_battery_from_report(usb(0x80 | 100)) == (100, False, True)
   and ro.eightbitdo_battery_from_report(usb(100)) == (100, False, True))
ck("0%", ro.eightbitdo_battery_from_report(bt(0)) == (0, False, False))
ck("level over 100: not a battery value", ro.eightbitdo_battery_from_report(usb(0x7F)) is None)
ck("old firmware 9-byte report: none", ro.eightbitdo_battery_from_report([0x01] + [0] * 8) is None)
ck("0x03 report (no enhanced mode): none", ro.eightbitdo_battery_from_report(rep(0x03, 50)) is None)
ck("empty read: none", ro.eightbitdo_battery_from_report([]) is None)

ck("Ultimate 2: 34-byte report has it, 12-byte (old firmware) doesn't",
   ro.eightbitdo_battery_from_report(rep(0x01, 70), "size") == (70, False, False)
   and ro.eightbitdo_battery_from_report(rep(0x01, 70, 20), "size") is None)
ck("Ultimate 3: plain 0x03 report counts", ro.eightbitdo_battery_from_report(rep(0x03, 50), "always") == (50, False, False))

# ---- which model, on which tab
def model(vid=0x2DC8, pid=0, name="", **kw):
    return ro.eightbitdo_model(dict(vendor_id=vid, product_id=pid, product_string=name, **kw))
BY_NAME = {  # reported name -> (tab, model); the id is one the app doesn't know
    "8BitDo SN30 Pro": ("Nintendo", "SN30 Pro"), "8BitDo SN30 Pro+": ("Nintendo", "SN30 Pro+"),
    "8Bitdo SF30 Pro   8BitDo SN30 Pro+": ("Nintendo", "SN30 Pro+"),
    "8Bitdo SF30 Pro": ("Nintendo", "SF30 Pro"), "8BitDo SN30 Gamepad": ("Nintendo", "SN30"),
    "8Bitdo SNES30 GamePad": ("Nintendo", "SN30"), "8Bitdo SFC30 GamePad": ("Nintendo", "SF30"),
    "8Bitdo NES30 GamePad": ("Nintendo", "N30"), "8Bitdo FC30 II": ("Nintendo", "F30"),
    "8Bitdo NES30 Pro": ("Nintendo", "N30 Pro"), "8Bitdo FC30 Pro": ("Nintendo", "F30 Pro"),
    "8BitDo N30 Pro 2": ("Nintendo", "N30 Pro 2"), "8Bitdo N64 GamePad": ("Nintendo", "N64 (mod kit)"),
    "8BitDo 64 Bluetooth Controller": ("Nintendo", "64"), "8BitDo NGC Modkit": ("Nintendo", "GameCube (mod kit)"),
    "8BitDo GC Bluetooth Gamepad": ("Nintendo", "GC"), "8BitDo Dogbone Modkit": ("Nintendo", "Dogbone (NES mod kit)"),
    "8BitDo Pro 2": ("Nintendo", "Pro 2"), "Controller (8BitDo Pro 2)": ("Nintendo", "Pro 2"),
    "8BitDo Pro 3": ("Nintendo", "Pro 3"), "8BitDo Ultimate Wireless Controller": ("Nintendo", "Ultimate"),
    "8BitDo Ultimate 2.4G Wireless Controller": ("Nintendo", "Ultimate"),
    "8BitDo Ultimate C 2.4G Wireless Controller": ("Nintendo", "Ultimate C"),
    "8BitDo Ultimate 2 Wireless": ("Nintendo", "Ultimate 2"), "8BitDo Ultimate 2C Wired": ("Nintendo", "Ultimate 2C"),
    "8BitDo Ultimate 3C Bluetooth": ("Nintendo", "Ultimate 3C"), "8BitDo Ultimate 3C+": ("Nintendo", "Ultimate 3C+"),
    "8BitDo Lite": ("Nintendo", "Lite"), "8BitDo Lite 2": ("Nintendo", "Lite 2"), "8BitDo Lite SE": ("Nintendo", "Lite SE"),
    "8BitDo Micro gamepad": ("Nintendo", "Micro"), "8Bitdo Zero GamePad": ("Nintendo", "Zero"),
    "8BitDo Zero 2 gamepad": ("Nintendo", "Zero 2"), "8BitDo FlipPad": ("Nintendo", "FlipPad"),
    "8BitDo M30 gamepad": ("Sega", "M30"), "8BitDo M30 Wired Controller for Xbox": ("Sega", "M30"),
    "8BitDo S30 Modkit": ("Sega", "S30 (Saturn mod kit)"), "8Bitdo P30 Modkit": ("Sony", "P30 (PlayStation mod kit)"),
    "8BitDo NEOGEO GP": ("SNK", "NEOGEO"), "8BitDo PCE 2.4G": ("NEC", "PCE / TG16"),
    "8BitDo TG16 2.4G wireless gamepad": ("NEC", "PCE / TG16"),
    "8BitDo Arcade Stick": ("Arcade", "Arcade Stick"), "8BitDo Arcade Stick Receiver": ("Arcade", "Arcade Stick"),
    "8Bitdo NES30 Arcade": ("Arcade", "N30 Arcade"), "8Bitdo Joy": ("Arcade", "F30 Arcade"),
    "8BitDo Arcade Controller": ("Arcade", "Arcade Controller"),
    "8BitDo Ultimate 3-mode Controller for Xbox": ("Other", "Ultimate 3-mode for Xbox"),
    "8BitDo Ultimate 3 Controller for Xbox": ("Other", "Ultimate 3 for Xbox"),
    "8BitDo Ultimate C Wired Controller for Xbox": ("Other", "Ultimate C for Xbox"),
    "8BitDo Ultimate 3C+ Wired Controller for XBOX": ("Other", "Ultimate 3C+ for Xbox"),
    "8BitDo Ultimate Wired Controller for Xbox": ("Other", "Ultimate for Xbox"),
    "8BitDo Pro 2 Wired Controller for Xbox": ("Other", "Pro 2 for Xbox"),
    "8BitDo Lite SE 2.4G Wireless Controller for Xbox": ("Other", "Lite SE for Xbox")}
for n, want in BY_NAME.items():
    ck(f"name: {n}", model(pid=0xFFF0, name=n) == want, model(pid=0xFFF0, name=n))
for (vid, pid), want in {(0x2DC8, 0x6101): ("Nintendo", "SN30 Pro"), (0x2DC8, 0x5006): ("Sega", "M30"),
                         (0x2DC8, 0x6728): ("Sega", "S30 (Saturn mod kit)"), (0x2DC8, 0x5107): ("Sony", "P30 (PlayStation mod kit)"),
                         (0x2DC8, 0x9025): ("SNK", "NEOGEO"), (0x2DC8, 0x3207): ("Arcade", "Arcade Stick"),
                         (0x2DC8, 0x201B): ("Other", "Ultimate 3-mode for Xbox"), (0x2DC8, 0x3106): ("Nintendo", "Ultimate / Pro 2 Wired"),
                         (0x1235, 0xAB12): ("Nintendo", "N30"), (0x05A0, 0x3232): ("Nintendo", "Zero")}.items():
    ck(f"id {vid:04X}:{pid:04X}, no name", model(vid, pid) == want, model(vid, pid))
ck("name beats a shared id", model(pid=0x3106, name="8BitDo Pro 2 Wired") == ("Nintendo", "Pro 2")
   and model(pid=0x3109, name="8BitDo 8BitDo Arcade Reciever") == ("Arcade", "Arcade Controller"))
ck("another vendor id, name says 8BitDo", model(0x057E, 0x2009, "8BitDo SN30 Pro") == ("Nintendo", "SN30 Pro"))
ck("maker string only", model(0x1234, 1, "M30 gamepad", manufacturer_string="8BitDo") == ("Sega", "M30"))
ck("new 8BitDo pad: unknown, on Other", model(pid=0xFFF0, name="8BitDo Nova", usage_page=1, usage=5) == ("Other", "controller"))
for n in ("8BitDo Retro Mechanical Keyboard", "8BitDo Retro R8 Mouse", "8BitDo Wireless USB Adapter 2", "8BitDo Receiver",
          "8BitDo Retro Receiver for N64"):
    ck(f"not a pad: {n}", model(pid=0xFFF0, name=n) is None)
ck("not a pad: firmware-update mode, unnamed keyboard", model(pid=0x5750) is None
   and model(pid=0xFFF0, usage_page=1, usage=6) is None)
ck("not 8BitDo: Switch Pro, DS4, Xbox 360", model(0x057E, 0x2009, "Pro Controller") is None
   and model(0x054C, 0x09CC, "Wireless Controller") is None
   and model(0x045E, 0x028E, "Controller (XBOX 360 For Windows)") is None)
ids = [p for m in ro.EIGHTBITDO_MODELS for p in m[3]]
ck("no id listed twice", len(ids) == len(set(ids)))
ck("every model's tab exists", {m[0] for m in ro.EIGHTBITDO_MODELS} <= set(ro.TABS))
ck("battery ids are known models", set(ro.EIGHTBITDO_BATTERY) <= set(ids))

# ---- device lookup with a fake hidapi
def first(tab, hid, **kw):  # the first 8BitDo pad found, or a "not connected" status
    found = ro.eightbitdo_statuses(hid, tab, **kw)
    return found[0] if found else ro.EightBitDoStatus()

class FakeDev:
    def __init__(self, hid): self.hid = hid
    def open_path(self, p):
        if self.hid.busy: raise OSError("open failed")
        self.hid.opened.append(p)
    def get_feature_report(self, rid, n):
        self.hid.features.append(rid)
        if not self.hid.enhanced: raise OSError("not supported")
        return [rid] + [0] * (n - 1)
    def read(self, n, timeout_ms=0): return self.hid.reports.pop(0) if self.hid.reports else []
    def close(self): self.hid.closed += 1

class FakeHid:
    def __init__(self, devs, reports=(), busy=False, enhanced=True):
        self.devs, self.reports, self.busy, self.enhanced = devs, list(reports), busy, enhanced
        self.opened, self.features, self.closed, self.enum_args = [], [], 0, []
    def enumerate(self, vid=0, pid=0):
        self.enum_args.append((vid, pid)); return list(self.devs)
    def device(self): return FakeDev(self)

def dev(pid=0x6001, vid=0x2DC8, name="8BitDo SN30 Pro", bus=None, path=b"p1"):
    d = dict(vendor_id=vid, product_id=pid, path=path, product_string=name)
    if bus is not None: d["bus_type"] = bus
    return d

s = first("Nintendo", FakeHid([]))
ck("nothing plugged in", not s.connected and s.label() == "8BitDo controller: not connected", s.label())
s = first("Nintendo", FakeHid([dev(0x09CC, 0x054C, "Wireless Controller")]))
ck("only a DS4: not connected", not s.connected)

h = FakeHid([dev(bus=1)], [[0x04] + [0] * 5, usb(0x80 | 55)])
s = first("Nintendo", h)
ck("all devices enumerated", h.enum_args == [(0, 0)], h.enum_args)
ck("USB SN30 Pro: 55% charging", (s.connected, s.connection, s.battery, s.charging) == (True, "USB", 55, True), s)
ck("enhanced feature 0x06 asked", h.features == [0x06], h.features)
ck("label", s.label() == "8BitDo SN30 Pro: connected (USB), battery 55% - charging", s.label())
ck("device closed", h.closed == 1)

h = FakeHid([dev(0x6101)], [bt(81)])
s = first("Nintendo", h)
ck("BT (bus unknown) from report id", (s.connection, s.battery) == ("Bluetooth", 81), s)
ck("BT label", s.label() == "8BitDo SN30 Pro: connected (Bluetooth), battery 81%", s.label())

s = first("Nintendo", FakeHid([dev(bus=1)], [usb(100)]))
ck("full", s.label().endswith("battery 100% - full"), s.label())

h = FakeHid([dev(bus=2)], [[0x01] + [0] * 8] * 5, enhanced=False)
s = first("Nintendo", h)
ck("old firmware: connected, battery unknown, says firmware", s.connected and s.battery is None
   and "firmware" in s.label() and "Bluetooth" in s.label(), s.label())

s = first("Nintendo", FakeHid([dev(bus=1)], [[]] * 10), reads=3)
ck("no reports: battery unknown", s.connected and "no battery report" in s.label(), s.label())

s = first("Nintendo", FakeHid([dev(bus=1)], busy=True))
ck("held by another program", s.connected and "in use by another program" in s.label(), s.label())

# ---- Switch mode over Bluetooth (the original SN30's only battery route)
def sw(rid, b, n=49):
    r = bytearray(n); r[0], r[2] = rid, b
    return list(r)
SHORT = [0x3F] + [0] * 11
sb = ro.switch_battery_from_report
ck("Switch report: the five levels", [sb(sw(0x30, n << 5)) for n in range(5)]
   == [(n * 25, False, False) for n in range(5)])
ck("Switch report: charging, full on the cable", sb(sw(0x21, 0x50)) == (50, True, False)
   and sb(sw(0x21, 0x90)) == (100, False, True))
ck("Switch report: connection bits ignored", sb(sw(0x31, 0x6E)) == (75, False, False))
ck("Switch report: short report, impossible level, too short, empty: none",
   sb(SHORT) is None and sb(sw(0x30, 0xA0)) is None and sb([0x30, 0]) is None and sb([]) is None)

class SwitchDev(FakeDev):
    """Queued reports first, then answers a device-info request with `reply` and a request for
    full reports with `full`. Refuses packets longer than `longest`, as Windows does."""
    def write(self, data):
        self.hid.written.append(bytes(data))
        if len(data) > self.hid.longest: return -1
        answer = {2: self.hid.reply, 3: self.hid.full if data[11:12] == b"\x30" else None}[data[10]]
        if answer: self.hid.reports += [SHORT, answer]
        return len(data)
class SwitchHid(FakeHid):
    def __init__(self, devs, reports=(), reply=None, full=None, longest=49, **kw):
        super().__init__(devs, reports, **kw)
        self.reply, self.full, self.longest, self.written = reply, full, longest, []
        ro._switch_last.clear()
    def device(self): return SwitchDev(self)
def swpad(name="8BitDo SN30", bus=2): return [dev(0x2009, 0x057E, name, bus=bus)]

h = SwitchHid(swpad(), reply=sw(0x21, 0x60))
s = first("Nintendo", h)
ck("SN30 in Switch mode: about 75%", s.short() == "8BitDo SN30: Bluetooth, about 75%" and h.closed == 1, s.short())
ck("long label", s.label() == "8BitDo SN30: connected (Bluetooth), battery about 75%", s.label())
ck("asked once for device info: 49 bytes, command 0x02, rumble off",
   h.written == [bytes([1, 0, 0, 1, 0x40, 0x40, 0, 1, 0x40, 0x40, 2]) + bytes(38)], h.written)
h = SwitchHid(swpad(), [SHORT, sw(0x30, 0x30)])
s = first("Nintendo", h)
ck("full reports already on: read without asking", s.short() == "8BitDo SN30: Bluetooth, about 25% charging"
   and h.written == [], s.short())
s = first("Nintendo", SwitchHid(swpad(), reply=sw(0x21, 0)))
ck("blank battery byte is not shown as 0%", s.battery is None and "empty or not reported" in s.short(), s.short())
h = SwitchHid(swpad())
s = first("Nintendo", h, timeout_ms=5)
cmds = lambda h: [w[10:12].hex() for w in h.written]
ck("no answer: says so, asked twice each way, back to short reports", "no battery report" in s.short()
   and cmds(h) == ["0200", "0200", "0330", "0330", "033f"] and h.closed == 1, (s.short(), cmds(h)))
h = SwitchHid(swpad(), full=sw(0x30, 0x60))
s = first("Nintendo", h, timeout_ms=5)
ck("no answer to device info: read from full reports, then put back", s.short() == "8BitDo SN30: Bluetooth, about 75%"
   and cmds(h) == ["0200", "0200", "0330", "033f"], (s.short(), cmds(h)))
h.written.clear()
s = first("Nintendo", h, timeout_ms=5)
ck("next check: remembered, mode not switched again", s.battery == 75 and "0330" not in cmds(h), (s.short(), cmds(h)))
h = SwitchHid(swpad(), reply=sw(0x21, 0), full=sw(0x30, 0x40))
s = first("Nintendo", h)
ck("blank level in device info: read from full reports", s.battery == 50 and cmds(h) == ["0200", "0330", "033f"], (s.short(), cmds(h)))
h = SwitchHid(swpad(), [sw(0x30, 0)] * 3)
s = first("Nintendo", h)
ck("a game has full reports on, level blank: mode left alone", s.battery is None and h.written == []
   and "not reported" in s.short(), (s.short(), cmds(h)))
h = SwitchHid(swpad(), reply=sw(0x21, 0x60), longest=12)
s = first("Nintendo", h)
ck("49 bytes refused: sent short for hidapi to fill up", s.battery == 75 and [len(w) for w in h.written] == [49, 11], s.short())
s = first("Nintendo", SwitchHid(swpad(), busy=True))
ck("Switch mode, held by another program", "in use by another program" in s.short(), s.short())
s = first("Nintendo", FakeHid(swpad()))  # its device has no write()
ck("write fails: no crash", s.connected and "read failed" in s.short(), s.short())
h = SwitchHid(swpad("8BitDo SN30 Pro", bus=1), reply=sw(0x21, 0x60))
s = first("Nintendo", h)
ck("Switch mode over USB: connection only, not opened", h.opened == [] and "no battery info in Switch mode" in s.short(), s.short())
s = first("Nintendo", SwitchHid(swpad("Pro Controller"), reply=sw(0x21, 0x60)))
ck("Switch mode, address not 8BitDo's: still listed, with its battery", s.short() == "Switch controller: Bluetooth, about 75%", s.short())
ck("the same on USB: a real Switch Pro, not listed", ro.eightbitdo_statuses(SwitchHid(swpad("Pro Controller", bus=1))) == [])
h = SwitchHid(swpad(), reply=sw(0x21, 0), full=sw(0x30, 0x60))
t = ro.controller_report(h)
ck("details: what the pad answers", "device info (sent): report 3F (12 bytes) 0000, report 21 (49 bytes) 0000" in t
   and "full reports (sent): " in t and "report 30 (49 bytes) 0060" in t and cmds(h) == ["0200", "0330", "033f"], t)
h = SwitchHid(swpad(), [sw(0x30, 0x60)] * 3)
ck("details: pad used by a game is only listened to", "report 30" in ro.controller_report(h) and h.written == [])

# ---- what Windows knows, when the pad itself can't be asked
def windows(infos, percent=None, slots=(), **kw):
    keep = ro._win_battery, ro._xinput_batteries
    ro._win_battery, ro._xinput_batteries = lambda path: percent, lambda: list(slots)
    try: return ro.eightbitdo_statuses(SwitchHid([], **kw), infos=infos)[0].short()
    finally: ro._win_battery, ro._xinput_batteries = keep
xpad = lambda path=b"p1", mac="e417d8000001", name="8BitDo SN30 GamePad", bus=2: dict(
    dev(0x02E0, 0x045E, "Bluetooth XINPUT compatible input device", bus=bus, path=path),
    usage_page=1, usage=5, mac=mac, real_name=name)
dpad = dict(dev(0x2840, name="8BitDo SN30 GamePad", bus=2), mac="", real_name="")
ck("percent kept by Windows, D-input", windows([dpad], 60) == "8BitDo SN30: Bluetooth, 60%")
ck("percent kept by Windows, X-input", windows([xpad()], 40, [(2, 3)]) == "8BitDo SN30: Bluetooth, 40%")
ck("percent kept by Windows, pad held by another program", windows([dict(d, mac="", real_name="") for d in swpad()], 70, busy=True)
   == "8BitDo SN30: Bluetooth, 70%")
ck("X-input level", windows([xpad()], None, [(3, 2)]) == "8BitDo SN30: Bluetooth, battery medium", windows([xpad()], None, [(3, 2)]))
HINT = "8BitDo SN30: Bluetooth, battery only in Switch mode (Start + Y)"
ck("X-input, Windows says wired or unknown: no level", {windows([xpad()], None, [(t, 3)]) for t in (0, 1, 255)} == {HINT})
ck("two X-input slots: can't tell which", windows([xpad()], None, [(2, 3), (2, 1)]) == HINT)
ck("another X-input pad connected: can't tell which",
   windows([xpad(), xpad(b"p2", "9caa1b000001", "Xbox Wireless Controller")], None, [(2, 3)]) == HINT)
ck("X-input level is not used in D-input mode", windows([dpad], None, [(2, 3)]) == HINT)
infos = [dict(swpad("Wireless Gamepad")[0], mac="e417d8000001", real_name="Pro Controller")]
s = ro.eightbitdo_statuses(SwitchHid([], reply=sw(0x21, 0x80)), infos=infos)[0]
ck("known by its address only: battery too", s.short() == "8BitDo controller: Bluetooth, about 100%", s.short())
s = first("Nintendo", FakeHid([dev(0x2840, name="8BitDo SN30 GamePad", bus=2)]))
ck("SN30 in D-input mode: points to Switch mode", "Switch mode (Start + Y)" in s.short(), s.short())

h = FakeHid([dev(0x5006, name="8BitDo M30 gamepad", bus=2)])
s = first("Sega", h)
ck("M30 on Sega: connection only, not opened", s.short() == "8BitDo M30: Bluetooth, battery not reported" and h.opened == [], s.short())
ck("M30 not on Nintendo", not first("Nintendo", h).connected)
ck("M30 on All", first(None, h).connected)
for pid, name in ((0x6003, "Pro 2"), (0x6009, "Pro 3"), (0x6000, "SF30 Pro")):
    s = first("Nintendo", FakeHid([dev(pid, name="", bus=1)], [usb(44)]))
    ck(f"{name} battery", s.short() == f"8BitDo {name}: USB, 44%", s.short())
h = FakeHid([dev(0x6012, name="", bus=2)], [rep(1, 0, 12), rep(1, 66)], enhanced=False)
s = first("Nintendo", h)
ck("Ultimate 2 battery, no feature report asked", s.short() == "8BitDo Ultimate 2: Bluetooth, 66%" and h.features == [], s.short())
s = first("Nintendo", FakeHid([dev(0x6012, name="", bus=2)], [rep(1, 0, 12)] * 6))
ck("Ultimate 2 old firmware", s.note == "needs newer controller firmware" and h.closed == 1, s)
s = first("Other", FakeHid([dev(0x202F, name="", bus=2)], [rep(3, 0x80 | 20)], enhanced=False))
ck("Ultimate 3 battery on Other", s.short() == "8BitDo Ultimate 3 for Xbox: Bluetooth, 20% charging", s.short())
parts = [dict(dev(path=b"kbd", bus=1), usage_page=1, usage=6), dict(dev(path=b"pad", bus=1), usage_page=1, usage=5)]
h = FakeHid(parts, [usb(12)])
s = first("Nintendo", h)
ck("one pad in several parts: game pad part read, counted once", h.opened == [b"pad"] and s.battery == 12
   and len(ro.eightbitdo_statuses(FakeHid(parts, [usb(12)]))) == 1, s)

class Broken:
    def enumerate(self, *a): raise OSError("boom")
ck("enumerate errors: not connected, no crash", not first("Nintendo", Broken()).connected)
ck("no hidapi: says so", "hidapi" in ro.controller_statuses("Nintendo")[0].label() if ro._hid() is None else True)

# ---- short label (the filter row)
S = ro.EightBitDoStatus
ck("short: charging", S(connected=True, title="8BitDo SN30 Pro", connection="USB", battery=55, charging=True).short()
   == "8BitDo SN30 Pro: USB, 55% charging")
ck("short: full", S(connected=True, title="8BitDo SN30 Pro", connection="Bluetooth", battery=100, full=True).short()
   == "8BitDo SN30 Pro: Bluetooth, 100% full")
ck("short: unknown with note", S(connected=True, title="8BitDo SN30 Pro", note="needs newer controller firmware").short()
   == "8BitDo SN30 Pro: connected, needs newer controller firmware")
ck("short: not connected", S().short() == "8BitDo controller: not connected")
ck("short: DS4", ro.DS4Status(connected=True, connection="USB", battery=70).short() == "PS4 controller: USB, 70%")

# ---- which tabs show controllers
ck("8BitDo on each system tab with a pad, and on All",
   set(ro.PAD_TABS) == {"All", "Nintendo", "Sony", "Sega", "NEC", "SNK", "Arcade", "Other"}, ro.PAD_TABS)

print("FAILURES:", f)
sys.exit(1 if f else 0)
