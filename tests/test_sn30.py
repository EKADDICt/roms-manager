"""8BitDo SN30 status: battery parsing of the SN30 Pro's enhanced input reports and the device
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
    r = bytearray(n); r[0] = rid; r[14] = b; return list(r)
usb = lambda b: rep(0x04, b)
bt = lambda b: rep(0x01, b)

# ---- report parsing
ck("USB, on battery 63%", ro.sn30_battery_from_report(usb(63)) == (63, False, False))
ck("BT, charging 40%", ro.sn30_battery_from_report(bt(0x80 | 40)) == (40, True, False))
ck("100 = charged (charging bit or not)", ro.sn30_battery_from_report(usb(0x80 | 100)) == (100, False, True)
   and ro.sn30_battery_from_report(usb(100)) == (100, False, True))
ck("0%", ro.sn30_battery_from_report(bt(0)) == (0, False, False))
ck("level over 100: not a battery value", ro.sn30_battery_from_report(usb(0x7F)) is None)
ck("old firmware 9-byte report: none", ro.sn30_battery_from_report([0x01] + [0] * 8) is None)
ck("0x03 report (no enhanced mode): none", ro.sn30_battery_from_report(rep(0x03, 50)) is None)
ck("empty read: none", ro.sn30_battery_from_report([]) is None)

# ---- which devices count as an SN30
nm = lambda **d: ro._sn30_name(d)
ck("SN30 Pro USB id", nm(vendor_id=0x2DC8, product_id=0x6001, product_string="8BitDo SN30 Pro") == "SN30 Pro")
ck("SN30 Pro BT id, no name", nm(vendor_id=0x2DC8, product_id=0x6101) == "SN30 Pro")
ck("other 8BitDo id named SN30 Pro+", nm(vendor_id=0x2DC8, product_id=0x6002, product_string="8BitDo SN30 Pro+") == "SN30 Pro+")
ck("another vendor id, name says 8BitDo SN30", nm(vendor_id=0x057E, product_id=0x2009, product_string="8BitDo SN30 Pro") == "SN30 Pro")
ck("8BitDo maker string + SN30 product", nm(vendor_id=0x1234, product_id=1, manufacturer_string="8BitDo", product_string="SN30 Gamepad") == "SN30 Gamepad")
ck("8BitDo Pro 2: not an SN30", nm(vendor_id=0x2DC8, product_id=0x6003, product_string="8BitDo Pro 2") == "")
ck("Switch Pro Controller: not an SN30", nm(vendor_id=0x057E, product_id=0x2009, product_string="Pro Controller") == "")
ck("DS4: not an SN30", nm(vendor_id=0x054C, product_id=0x09CC, product_string="Wireless Controller") == "")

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

s = ro.sn30_status(FakeHid([]))
ck("nothing plugged in", not s.connected and s.label() == "8BitDo SN30: not connected", s.label())
s = ro.sn30_status(FakeHid([dev(0x09CC, 0x054C, "Wireless Controller")]))
ck("only a DS4: not connected", not s.connected)

h = FakeHid([dev(bus=1)], [[0x04] + [0] * 5, usb(0x80 | 55)])
s = ro.sn30_status(h)
ck("all devices enumerated", h.enum_args == [(0, 0)], h.enum_args)
ck("USB SN30 Pro: 55% charging", (s.connected, s.connection, s.battery, s.charging) == (True, "USB", 55, True), s)
ck("enhanced feature 0x06 asked", h.features == [0x06], h.features)
ck("label", s.label() == "8BitDo SN30 Pro: connected (USB), battery 55% - charging", s.label())
ck("device closed", h.closed == 1)

h = FakeHid([dev(0x6101)], [bt(81)])
s = ro.sn30_status(h)
ck("BT (bus unknown) from report id", (s.connection, s.battery) == ("Bluetooth", 81), s)
ck("BT label", s.label() == "8BitDo SN30 Pro: connected (Bluetooth), battery 81%", s.label())

s = ro.sn30_status(FakeHid([dev(bus=1)], [usb(100)]))
ck("full", s.label().endswith("battery 100% - full"), s.label())

h = FakeHid([dev(bus=2)], [[0x01] + [0] * 8] * 5, enhanced=False)
s = ro.sn30_status(h)
ck("old firmware: connected, battery unknown, says firmware", s.connected and s.battery is None
   and "firmware" in s.label() and "Bluetooth" in s.label(), s.label())

s = ro.sn30_status(FakeHid([dev(bus=1)], [[]] * 10), reads=3)
ck("no reports: battery unknown", s.connected and "no battery report" in s.label(), s.label())

s = ro.sn30_status(FakeHid([dev(bus=1)], busy=True))
ck("held by another program", s.connected and "in use by another program" in s.label(), s.label())

h = FakeHid([dev(0x2009, 0x057E, "8BitDo SN30 Pro", bus=2)])
s = ro.sn30_status(h)
ck("Switch-mode SN30 by name: connection only, not opened", s.connected and s.battery is None
   and h.opened == [] and "no battery info in this mode" in s.label(), s.label())

h = FakeHid([dev(0x6002, name="8BitDo SN30 Pro+", path=b"a"), dev(path=b"b", bus=1)], [usb(30)])
s = ro.sn30_status(h)
ck("two pads: the one with a battery wins", s.title == "8BitDo SN30 Pro" and s.battery == 30
   and h.opened == [b"b"], s)

class Broken:
    def enumerate(self, *a): raise OSError("boom")
ck("enumerate errors: not connected, no crash", not ro.sn30_status(Broken()).connected)
ck("no hidapi: says so", "hidapi" in ro.sn30_status(hid=None).label() if ro._hid() is None else True)

# ---- short label (the filter row)
S = ro.SN30Status
ck("short: charging", S(connected=True, title="8BitDo SN30 Pro", connection="USB", battery=55, charging=True).short()
   == "8BitDo SN30 Pro: USB, 55% charging")
ck("short: full", S(connected=True, title="8BitDo SN30 Pro", connection="Bluetooth", battery=100, full=True).short()
   == "8BitDo SN30 Pro: Bluetooth, 100% full")
ck("short: unknown with note", S(connected=True, title="8BitDo SN30 Pro", note="needs newer controller firmware").short()
   == "8BitDo SN30 Pro: connected, needs newer controller firmware")
ck("short: not connected", S().short() == "8BitDo SN30: not connected")
ck("short: DS4", ro.DS4Status(connected=True, connection="USB", battery=70).short() == "PS4 controller: USB, 70%")

# ---- registry
tabs = {k: t for k, t, _n, _fn in ro.CONTROLLER_PADS}
ck("SN30 on the Nintendo tab, DS4 on Sony", tabs == {"ds4": "Sony", "sn30": "Nintendo"}, tabs)
ck("DS4 label unchanged", ro.DS4Status().label() == "PS4 controller: not connected")

print("FAILURES:", f)
sys.exit(1 if f else 0)
