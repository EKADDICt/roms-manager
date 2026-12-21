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

s = ro.eightbitdo_status("Nintendo", FakeHid([]))
ck("nothing plugged in", not s.connected and s.label() == "8BitDo controller: not connected", s.label())
s = ro.eightbitdo_status("Nintendo", FakeHid([dev(0x09CC, 0x054C, "Wireless Controller")]))
ck("only a DS4: not connected", not s.connected)

h = FakeHid([dev(bus=1)], [[0x04] + [0] * 5, usb(0x80 | 55)])
s = ro.eightbitdo_status("Nintendo", h)
ck("all devices enumerated", h.enum_args == [(0, 0)], h.enum_args)
ck("USB SN30 Pro: 55% charging", (s.connected, s.connection, s.battery, s.charging) == (True, "USB", 55, True), s)
ck("enhanced feature 0x06 asked", h.features == [0x06], h.features)
ck("label", s.label() == "8BitDo SN30 Pro: connected (USB), battery 55% - charging", s.label())
ck("device closed", h.closed == 1)

h = FakeHid([dev(0x6101)], [bt(81)])
s = ro.eightbitdo_status("Nintendo", h)
ck("BT (bus unknown) from report id", (s.connection, s.battery) == ("Bluetooth", 81), s)
ck("BT label", s.label() == "8BitDo SN30 Pro: connected (Bluetooth), battery 81%", s.label())

s = ro.eightbitdo_status("Nintendo", FakeHid([dev(bus=1)], [usb(100)]))
ck("full", s.label().endswith("battery 100% - full"), s.label())

h = FakeHid([dev(bus=2)], [[0x01] + [0] * 8] * 5, enhanced=False)
s = ro.eightbitdo_status("Nintendo", h)
ck("old firmware: connected, battery unknown, says firmware", s.connected and s.battery is None
   and "firmware" in s.label() and "Bluetooth" in s.label(), s.label())

s = ro.eightbitdo_status("Nintendo", FakeHid([dev(bus=1)], [[]] * 10), reads=3)
ck("no reports: battery unknown", s.connected and "no battery report" in s.label(), s.label())

s = ro.eightbitdo_status("Nintendo", FakeHid([dev(bus=1)], busy=True))
ck("held by another program", s.connected and "in use by another program" in s.label(), s.label())

h = FakeHid([dev(0x2009, 0x057E, "8BitDo SN30 Pro", bus=2)])
s = ro.eightbitdo_status("Nintendo", h)
ck("Switch-mode SN30 by name: connection only, not opened", s.connected and s.battery is None
   and h.opened == [] and "no battery info in this mode" in s.label(), s.label())

h = FakeHid([dev(0x6002, name="8BitDo SN30 Pro+", path=b"a"), dev(path=b"b", bus=1)], [usb(30)])
s = ro.eightbitdo_status("Nintendo", h)
ck("two pads: the one with a battery wins", s.title == "8BitDo SN30 Pro" and s.battery == 30
   and h.opened == [b"b"], s)

h = FakeHid([dev(0x5006, name="8BitDo M30 gamepad", bus=2)])
s = ro.eightbitdo_status("Sega", h)
ck("M30 on Sega: connection only, not opened", s.short() == "8BitDo M30: Bluetooth, battery not reported" and h.opened == [], s.short())
ck("M30 not on Nintendo", not ro.eightbitdo_status("Nintendo", h).connected)
ck("M30 on All", ro.eightbitdo_status(None, h).connected)
s = ro.eightbitdo_status(None, FakeHid([dev(0x5006, name="8BitDo M30 gamepad", path=b"a"), dev(path=b"b", bus=1)], [usb(30)]))
ck("All tab, two models", s.short() == "8BitDo SN30 Pro: USB, 30% (+1 more)", s.short())
for pid, name in ((0x6003, "Pro 2"), (0x6009, "Pro 3"), (0x6000, "SF30 Pro")):
    s = ro.eightbitdo_status("Nintendo", FakeHid([dev(pid, name="", bus=1)], [usb(44)]))
    ck(f"{name} battery", s.short() == f"8BitDo {name}: USB, 44%", s.short())
h = FakeHid([dev(0x6012, name="", bus=2)], [rep(1, 0, 12), rep(1, 66)], enhanced=False)
s = ro.eightbitdo_status("Nintendo", h)
ck("Ultimate 2 battery, no feature report asked", s.short() == "8BitDo Ultimate 2: Bluetooth, 66%" and h.features == [], s.short())
s = ro.eightbitdo_status("Nintendo", FakeHid([dev(0x6012, name="", bus=2)], [rep(1, 0, 12)] * 6))
ck("Ultimate 2 old firmware", s.note == "needs newer controller firmware" and h.closed == 1, s)
s = ro.eightbitdo_status("Other", FakeHid([dev(0x202F, name="", bus=2)], [rep(3, 0x80 | 20)], enhanced=False))
ck("Ultimate 3 battery on Other", s.short() == "8BitDo Ultimate 3 for Xbox: Bluetooth, 20% charging", s.short())
parts = [dict(dev(path=b"kbd", bus=1), usage_page=1, usage=6), dict(dev(path=b"pad", bus=1), usage_page=1, usage=5)]
h = FakeHid(parts, [usb(12)])
s = ro.eightbitdo_status("Nintendo", h)
ck("one pad in several parts: game pad part read, counted once", h.opened == [b"pad"] and s.battery == 12 and s.more == 0, s)

class Broken:
    def enumerate(self, *a): raise OSError("boom")
ck("enumerate errors: not connected, no crash", not ro.eightbitdo_status("Nintendo", Broken()).connected)
ck("no hidapi: says so", "hidapi" in ro.eightbitdo_status(hid=None).label() if ro._hid() is None else True)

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

# ---- registry
tabs = {t: k for k, t, _n, _fn in ro.CONTROLLER_PADS if k != "ds4"}
ck("an 8BitDo label on each system tab with a pad, and on All",
   set(tabs) == {"All", "Nintendo", "Sony", "Sega", "NEC", "SNK", "Arcade", "Other"}, tabs)
ck("keys are unique", len({p[0] for p in ro.CONTROLLER_PADS}) == len(ro.CONTROLLER_PADS))
ck("DS4 label unchanged", ro.DS4Status().label() == "PS4 controller: not connected")

print("FAILURES:", f)
sys.exit(1 if f else 0)
