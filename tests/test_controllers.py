"""Several controllers at once, and the 8BitDo SN30 / SN30 Pro in every connection mode, with a
stand-in hidapi module (no real controller in the tests). On Windows the device-tree lookup also
runs against the computer's own devices."""
import re, sys, types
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

class FakeDev:
    def __init__(self, hid): self.hid = hid
    def open_path(self, p):
        self.path = p
        if p in self.hid.busy: raise OSError("open failed")
    def get_feature_report(self, rid, n):
        if self.hid.flaky:
            self.hid.flaky -= 1
            raise OSError("try again")
        return [rid] + [0] * 15
    def read(self, n, timeout_ms=0): return self.hid.reports.get(self.path, [])
    def write(self, data): return len(data)
    def close(self): pass
class FakeHid:
    """devs: enumerate() rows; reports: path -> the input report that device keeps sending."""
    def __init__(self, devs, reports=None, busy=(), flaky=0):
        self.devs, self.reports, self.busy, self.flaky = devs, reports or {}, busy, flaky
    def enumerate(self, vid=0, pid=0): return list(self.devs)
    def device(self): return FakeDev(self)

def dev(vid, pid, path, name="", bus=1, usage=(1, 5), serial="", maker=""):
    return dict(vendor_id=vid, product_id=pid, path=path, product_string=name, bus_type=bus,
                usage_page=usage[0], usage=usage[1], serial_number=serial, manufacturer_string=maker)
def sn30(b, rid=4): r = [0] * 34; r[0] = rid; r[14] = b; return r
def ds4(b): r = [0] * 64; r[0] = 1; r[30] = b; return r
shown = lambda tab, hid: [s.short() for s in ro.controller_statuses(tab, hid, reads=2)]

# ---- several at once
A, B, C, D, M = b"a", b"b", b"c", b"d", b"m"
devs = [dev(0x2DC8, 0x6001, C, "8BitDo SN30 Pro"), dev(0x054C, 0x09CC, B, "Wireless Controller"),
        dev(0x054C, 0x05C4, A, "Wireless Controller"),
        dev(0x2DC8, 0x6101, D, "8BitDo SN30 Pro", bus=2, serial="e417d8000001"),
        dev(0x2DC8, 0x5006, M, "8BitDo M30 gamepad", bus=2, serial="e417d8000002"),
        dev(0x046D, 0xC52B, b"mouse", "USB Receiver", usage=(1, 2))]
reports = {A: ds4(0x16), B: ds4(0x04), C: sn30(0x80 | 55), D: sn30(81, 1)}
want_ps4 = ["PS4 controller #1: USB, 60% charging", "PS4 controller #2: USB, 50%"]
want_sn = ["8BitDo SN30 Pro #1: USB, 55% charging", "8BitDo SN30 Pro #2: Bluetooth, 81%"]
want_m30 = ["8BitDo M30: Bluetooth, battery not reported"]
got = shown("All", FakeHid(devs, reports))
ck("All: two PS4, two SN30 Pro and an M30, each with its own battery", got == want_m30 + want_sn + want_ps4, got)
ck("same order and numbers when they are found in another order", shown("All", FakeHid(devs[::-1], reports)) == got)
ck("Sony: the PS4 ones", shown("Sony", FakeHid(devs, reports)) == want_ps4)
ck("Nintendo: the SN30 Pro ones", shown("Nintendo", FakeHid(devs, reports)) == want_sn)
ck("Sega: the M30, not numbered", shown("Sega", FakeHid(devs, reports)) == want_m30)
got = shown("All", FakeHid(devs, reports, busy=(A, C)))
ck("two held by other programs: still listed, the others still read", got == want_m30 + [
    "8BitDo SN30 Pro #1: USB, in use by another program", want_sn[1],
    "PS4 controller #1: USB, in use by another program", want_ps4[1]], got)
ck("none connected: empty list", shown("All", FakeHid(devs[-1:])) == [])

# ---- one pad seen as several devices, two pads of one model (Windows paths)
G = "{4d1e55b2-f16f-11cf-88cb-001111000030}"
col = lambda h, n: rf"\\?\HID#VID_2DC8&PID_6001&Col0{n+1}#8&{h}&0&000{n}#{G}".encode()
two = [dev(0x2DC8, 0x6001, col(h, n), usage=(1, 5) if n == 0 else (1, 6)) for h in ("1a2b", "3c4d") for n in (0, 1)]
ck("two pads of two parts each: two", len(shown("Nintendo", FakeHid(two))) == 2, shown("Nintendo", FakeHid(two)))
novend = [dict(d, usage_page=0, usage=0) for d in two]
ck("same without usages", len(shown("Nintendo", FakeHid(novend))) == 2)
linux = [dev(0x2DC8, 0x6001, b"/dev/hidraw3", usage=u) for u in ((1, 6), (1, 5))]
ck("Linux: one path listed per usage, keyboard first: one pad", len(shown("Nintendo", FakeHid(linux))) == 1)

# ---- SN30 / SN30 Pro in every mode. identity = what Windows' device tree and paired list say
real_identity = ro._pad_identity
def mode(vid, pid, name, bus, mac="", real="", report=None, **kw):
    ro._pad_identity = lambda info: (mac, real)
    try: return shown("Nintendo", FakeHid([dev(vid, pid, b"p", name, bus)], {b"p": report or []}, **kw))
    finally: ro._pad_identity = real_identity
MAC, XBT, X360 = "e417d89795fa", "Bluetooth XINPUT compatible input device", "Controller (XBOX 360 For Windows)"
for label, args, want in [
    ("Pro, D-input USB", (0x2DC8, 0x6001, "8BitDo SN30 Pro", 1, "", "", sn30(70)), "8BitDo SN30 Pro: USB, 70%"),
    ("Pro, D-input USB, no names", (0x2DC8, 0x6001, "", 1, "", "", sn30(70)), "8BitDo SN30 Pro: USB, 70%"),
    ("Pro, D-input Bluetooth", (0x2DC8, 0x6101, "", 2, MAC, "8BitDo SN30 Pro", sn30(70, 1)), "8BitDo SN30 Pro: Bluetooth, 70%"),
    ("Pro, X-input Bluetooth", (0x045E, 0x02E0, XBT, 2, MAC, "8BitDo SN30 Pro"), "8BitDo SN30 Pro: Bluetooth, no battery info in X-input mode"),
    ("Pro, X-input USB, own name", (0x045E, 0x028E, X360, 1, "", "8BitDo SN30 Pro"), "8BitDo SN30 Pro: USB, no battery info in X-input mode"),
    ("Pro, Switch Bluetooth", (0x057E, 0x2009, "Pro Controller", 2, MAC, "Pro Controller"), "8BitDo controller: Bluetooth, no battery report"),
    ("Pro, macOS Bluetooth", (0x054C, 0x05C4, "Wireless Controller", 2, MAC, "Wireless Controller"), "8BitDo controller: Bluetooth, no battery info in macOS mode"),
    ("SN30, D-input Bluetooth", (0x2DC8, 0x2862, "", 2, MAC, "8BitDo SN30 GamePad"), "8BitDo SN30: Bluetooth, battery only in Switch mode (Start + Y)"),
    ("SN30, X-input Bluetooth", (0x045E, 0x02E0, XBT, 2, MAC, "8Bitdo SNES30 GamePad(x)"), "8BitDo SN30: Bluetooth, battery only in Switch mode (Start + Y)"),
    ("SN30, X-input Bluetooth, name unreadable", (0x045E, 0x02E0, XBT, 2, MAC), "8BitDo controller: Bluetooth, no battery info in X-input mode")]:
    got = mode(*args)
    ck(label, got == [want], got)
ck("SN30 Pro written without a space", mode(0x045E, 0x02E0, XBT, 2, MAC, "8BitDo SN30Pro")[0].startswith("8BitDo SN30 Pro:"))
ck("battery feature answers on the third try", mode(0x2DC8, 0x6001, "", 1, "", "", sn30(70), flaky=2) == ["8BitDo SN30 Pro: USB, 70%"])
ck("a real Xbox pad is not an 8BitDo", mode(0x045E, 0x02E0, XBT, 2, "9c aa1b000001".replace(" ", ""), "Xbox Wireless Controller") == [])
ck("a plain Xbox 360 pad on USB is not an 8BitDo", mode(0x045E, 0x028E, X360, 1, "", "Controller") == [])
ck("a Switch-mode pad with another address is listed without the 8BitDo name",
   mode(0x057E, 0x2009, "Pro Controller", 2, "98b6e9000001", "Pro Controller") == ["Switch controller: Bluetooth, no battery report"])
fake = FakeHid([dev(0x054C, 0x05C4, b"p", "Wireless Controller", 2, serial=MAC)])
ck("an SN30 in macOS mode is not a PS4 controller", shown("Sony", fake) == [], shown("Sony", fake))
ck("address from the serial number, with or without colons",
   [real_identity(dev(1, 1, b"p", bus=2, serial=s))[0] for s in (MAC, "E4:17:D8:97:95:FA")] == [MAC, MAC])
ck("a USB serial number is not an address", real_identity(dev(1, 1, b"p", serial="000000000001"))[0] == "")

# ---- report to copy
text = ro.controller_report(FakeHid(devs + [dev(0x1234, 0x0001, b"q", "Mystery Pad")]))
ck("report: every pad, the unknown one too, not the mouse", len([l for l in text.splitlines() if l[0] != " "]) == 6
   and text.count("battery check:") == 2  # the Bluetooth ones
   and '1234:0001, USB, usage 1/5, name "Mystery Pad"' in text and "recognised as: nothing" in text
   and "046D" not in text, text)
ck("report: no full address", "e417d8," in text and "e417d8000001" not in text, text)
ck("report: nothing connected", ro.controller_report(FakeHid([])) == "No game controller found")

note = ""
# ---- the real Windows calls, on the computer's own devices
if sys.platform == "win32":
    import subprocess
    ps = lambda c: subprocess.run(["powershell", "-NoProfile", "-Command", c], capture_output=True, text=True).stdout
    ck("an unknown path gives nothing", ro._win_pad_identity(rf"\\?\hid#nope#1#{G}") == ("", ""))
    ck("an unpaired address has no name", ro._win_paired_name("000000000000") == "")
    n = 0
    for line in ps("Get-PnpDevice -PresentOnly | % InstanceId").splitlines():
        parts = line.strip().split("\\")
        if len(parts) == 3:  # as an interface path: the lookup has to walk up from each one
            n += 1
            got = ro._win_pad_identity("\\\\?\\" + "#".join(parts) + "#" + G)
            if not (isinstance(got, tuple) and len(got) == 2 and re.fullmatch(r"([0-9a-f]{12})?", got[0])):
                ck(f"device tree lookup of {line}", False, got)
            level = ro._win_battery("\\\\?\\" + "#".join(parts) + "#" + G)
            if not (level is None or 0 < level <= 100):
                ck(f"Windows battery of {line}", False, level)
    ck("device tree lookup of every present device", n > 5, n)
    slots = ro._xinput_batteries()
    ck("X-input batteries: at most four", len(slots) <= 4 and all(len(x) == 2 for x in slots), slots)
    # names read by the app against the same property read by PowerShell
    import ctypes
    cfg, named = ctypes.WinDLL("cfgmgr32"), 0
    for line in ps("Get-PnpDevice -PresentOnly | Get-PnpDeviceProperty -KeyName "
                   "DEVPKEY_Device_BusReportedDeviceDesc | ? { $_.Type -eq 'String' } | "
                   "% { $_.InstanceId + '|' + $_.Data }").splitlines():
        inst, _, want = line.partition("|")
        node = ctypes.c_ulong()
        if want.strip() and not cfg.CM_Locate_DevNodeW(ctypes.byref(node), ctypes.c_wchar_p(inst), 0):
            named += 1
            got = ro._win_bus_name(cfg, node)
            ck(f"name of {inst}", got == want.strip(), (got, want))
    note = f" (Windows: {n} devices looked up, {named} names compared)"

print(f"FAILURES: {f}{note}")
sys.exit(1 if f else 0)
