"""PS4 controller (DualShock 4) status: battery parsing of USB / Bluetooth input reports and
the device lookup, with a stand-in hidapi module (no real controller in the tests)."""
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

def usb(b):
    r = bytearray(64); r[0] = 0x01; r[30] = b; return list(r)
def bt(b):
    r = bytearray(78); r[0] = 0x11; r[32] = b; return list(r)

# ---- report parsing
ck("USB, on cable, level 5 -> 50% charging", ro.ds4_battery_from_report(usb(0x15)) == ("USB", 50, True, False))
ck("USB, cable, level 11 -> full", ro.ds4_battery_from_report(usb(0x1B)) == ("USB", 100, False, True))
ck("USB, cable, level 10 -> 100% still charging", ro.ds4_battery_from_report(usb(0x1A)) == ("USB", 100, True, False))
ck("BT, on battery, level 9 -> 100%", ro.ds4_battery_from_report(bt(0x09)) == ("Bluetooth", 100, False, False))
ck("BT, on battery, level 3 -> 40%", ro.ds4_battery_from_report(bt(0x03)) == ("Bluetooth", 40, False, False))
ck("BT, on battery, level 0 -> 10%", ro.ds4_battery_from_report(bt(0x00))[1] == 10)
ck("high bits ignored", ro.ds4_battery_from_report(usb(0xE5)) == ("USB", 60, False, False) and ro.ds4_battery_from_report(usb(0xF5)) == ("USB", 50, True, False))
short = bytearray(10); short[0] = 0x01
ck("short BT 0x01 report: no battery", ro.ds4_battery_from_report(list(short)) is None)
ck("empty read: no battery", ro.ds4_battery_from_report([]) is None)
ck("other report id: no battery", ro.ds4_battery_from_report([0x05] + [0] * 80) is None)

# ---- device lookup with a fake hidapi
def first(hid, **kw):  # the first controller found, or a "not connected" status
    found = ro.ds4_statuses(hid, **kw)
    return found[0] if found else ro.DS4Status()

class FakeDev:
    def __init__(self, hid): self.hid = hid; self.features = []; self.closed = False
    def open_path(self, p):
        if self.hid.busy: raise OSError("open failed")
        self.hid.opened.append(p)
    def get_feature_report(self, rid, n): self.hid.features.append(rid); return [rid] + [0] * (n - 1)
    def read(self, n, timeout_ms=0): return self.hid.reports.pop(0) if self.hid.reports else []
    def close(self): self.hid.closed += 1

class FakeHid:
    def __init__(self, devs, reports=(), busy=False):
        self.devs, self.reports, self.busy = devs, list(reports), busy
        self.opened, self.features, self.closed = [], [], 0
    def enumerate(self, vid=0, pid=0): return list(self.devs)
    def device(self): return FakeDev(self)

dev = lambda pid, bus=None, path=b"p1": dict(vendor_id=0x054C, product_id=pid, path=path,
                                            **({} if bus is None else {"bus_type": bus}))

s = first(FakeHid([]))
ck("none plugged in", not s.connected and s.label() == "PS4 controller: not connected", s.label())
s = first(FakeHid([dict(vendor_id=0x045E, product_id=0x02EA, path=b"x")]))
ck("an Xbox pad is not a DS4", not s.connected)

h = FakeHid([dev(0x09CC, bus=1)], [usb(0x17)])
s = first(h)
ck("USB v2 pad: 70% charging", (s.connected, s.connection, s.battery, s.charging) == (True, "USB", 70, True), s)
ck("USB: no feature report asked", h.features == [])
ck("label", s.label() == "PS4 controller: connected (USB), battery 70% - charging", s.label())
ck("device closed", h.closed == 1)

h = FakeHid([dev(0x05C4)], [list(short), list(short), bt(0x06)])
s = first(h)
ck("BT v1 pad (bus unknown): feature 0x05 read, full report parsed",
   h.features == [0x05] and (s.connection, s.battery, s.charging) == ("Bluetooth", 70, False), (h.features, s))
ck("label on battery", s.label() == "PS4 controller: connected (Bluetooth), battery 70%", s.label())

h = FakeHid([dev(0x05C4, bus=2)], [list(short)] * 10)
s = first(h, reads=3)
ck("BT short reports only: connected, battery unknown", s.connected and s.battery is None
   and "battery unknown" in s.label() and "Bluetooth" in s.label(), s.label())

s = first(FakeHid([dev(0x09CC, bus=1)], busy=True))
ck("held by another program", s.connected and "in use by another program" in s.label(), s.label())

h = FakeHid([dev(0x05C4, bus=1, path=b"a"), dev(0x09CC, bus=1, path=b"b")], [[], [], usb(0x1B)])
two = ro.ds4_statuses(h, reads=2)
ck("two pads: both listed, first silent, second full", [(s.battery, s.full) for s in two] == [(None, False), (100, True)]
   and h.opened == [b"a", b"b"] and h.closed == 2, two)
ck("full label", two[1].label().endswith("battery 100% - full"), two[1].label())

# one paired pad that is also on its USB cable is listed once (feature 0x12 = its address)
class AddrDev(FakeDev):
    def get_feature_report(self, rid, n):
        return [rid] + list(bytes.fromhex("a1b2c3d4e5f6")[::-1]) + [0] * 9 if rid == 0x12 else [rid]
class AddrHid(FakeHid):
    def device(self): return AddrDev(self)
btpad = lambda mac, path: dict(dev(0x09CC, bus=2, path=path), serial_number=mac)
one = ro.ds4_statuses(AddrHid([btpad("a1b2c3d4e5f6", b"a"), dev(0x09CC, bus=1, path=b"b")], [bt(5), usb(0x16)]))
ck("paired pad on its cable: once, as USB", [(s.connection, s.battery) for s in one] == [("USB", 60)], one)
both = ro.ds4_statuses(AddrHid([btpad("a1b2c3000000", b"a"), dev(0x09CC, bus=1, path=b"b")], [bt(5), usb(0x16)]))
ck("another paired pad: both", [s.connection for s in both] == ["Bluetooth", "USB"], both)

class Broken:
    def enumerate(self, *a): raise OSError("boom")
ck("enumerate errors: not connected, no crash", not first(Broken()).connected)

ck("no hidapi: says so", "hidapi" in ro.controller_statuses("Sony")[0].label() if ro._hid() is None else True)

print("FAILURES:", f)
sys.exit(1 if f else 0)
