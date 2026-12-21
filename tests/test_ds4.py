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
    def enumerate(self, vid, pid):
        return [d for d in self.devs if d["vendor_id"] == vid and d["product_id"] == pid]
    def device(self): return FakeDev(self)

dev = lambda pid, bus=None, path=b"p1": dict(vendor_id=0x054C, product_id=pid, path=path,
                                            **({} if bus is None else {"bus_type": bus}))

s = ro.ds4_status(FakeHid([]))
ck("none plugged in", not s.connected and s.label() == "PS4 controller: not connected", s.label())
s = ro.ds4_status(FakeHid([dict(vendor_id=0x045E, product_id=0x02EA, path=b"x")]))
ck("an Xbox pad is not a DS4", not s.connected)

h = FakeHid([dev(0x09CC, bus=1)], [usb(0x17)])
s = ro.ds4_status(h)
ck("USB v2 pad: 70% charging", (s.connected, s.connection, s.battery, s.charging) == (True, "USB", 70, True), s)
ck("USB: no feature report asked", h.features == [])
ck("label", s.label() == "PS4 controller: connected (USB), battery 70% - charging", s.label())
ck("device closed", h.closed == 1)

h = FakeHid([dev(0x05C4)], [list(short), list(short), bt(0x06)])
s = ro.ds4_status(h)
ck("BT v1 pad (bus unknown): feature 0x05 read, full report parsed",
   h.features == [0x05] and (s.connection, s.battery, s.charging) == ("Bluetooth", 70, False), (h.features, s))
ck("label on battery", s.label() == "PS4 controller: connected (Bluetooth), battery 70%", s.label())

h = FakeHid([dev(0x05C4, bus=2)], [list(short)] * 10)
s = ro.ds4_status(h, reads=3)
ck("BT short reports only: connected, battery unknown", s.connected and s.battery is None
   and "battery unknown" in s.label() and "Bluetooth" in s.label(), s.label())

s = ro.ds4_status(FakeHid([dev(0x09CC, bus=1)], busy=True))
ck("held by another program", s.connected and "in use by another program" in s.label(), s.label())

h = FakeHid([dev(0x05C4, bus=1, path=b"a"), dev(0x09CC, bus=1, path=b"b")], [[], [], usb(0x1B)])
s = ro.ds4_status(h, reads=2)
ck("two pads: first silent, second full", s.full and s.battery == 100 and h.opened == [b"a", b"b"], s)
ck("full label", s.label().endswith("battery 100% - full"), s.label())

class Broken:
    def enumerate(self, *a): raise OSError("boom")
ck("enumerate errors: not connected, no crash", not ro.ds4_status(Broken()).connected)

ck("no hidapi: says so", "hidapi" in ro.ds4_status(hid=None).label() if ro._hid() is None else True)

print("PASS" if not f else f"{f} FAILED"); sys.exit(1 if f else 0)
