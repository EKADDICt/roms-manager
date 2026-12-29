"""What the phone interface (assets/ui/index.html) can ask for.

call(method, json_args) -> json. The work is done by rom_organizer.App itself, running on
headless_tk; this file only turns taps into its methods and its state into JSON.
"""
import base64
import json
import os
import queue
import shutil
import threading
import traceback
from pathlib import Path

import headless_tk
headless_tk.install()
import rom_organizer as ro  # noqa: E402  (needs headless_tk in place first)

lock = threading.RLock()     # App isn't thread safe: every use of it holds this
app = None
_listener = None             # Java object with onBusy(bool), keeps the process alive

SHARED = Path(os.environ.get("NEON_SHARED", "/storage/emulated/0"))


# ---- differences between Android and a PC ----------------------------------------
_copystat = shutil.copystat


def _copystat_lenient(src, dst, **kw):
    """Android's shared storage has no Unix permissions and refuses to set them, which would
    make every copy fail after the data was already written."""
    try:
        _copystat(src, dst, **kw)
    except OSError:
        pass


def _volume_fs(path) -> str:
    """SD cards show up as 'fuse' under /storage/<id>; their real type is on the raw mount."""
    parts = Path(os.path.abspath(str(path))).parts
    if len(parts) < 3 or parts[1] != "storage" or parts[2] in ("emulated", "self"):
        return ""
    raw = f"/mnt/media_rw/{parts[2]}"
    try:
        with open("/proc/mounts", encoding="utf-8") as f:
            for line in f:
                p = line.split()
                if len(p) > 2 and p[1] == raw:
                    return {"vfat": "fat32", "msdos": "fat32"}.get(p[2], p[2])
    except OSError:
        pass
    return ""


shutil.copystat = _copystat_lenient
if os.environ.get("ANDROID_ROOT"):
    ro.volume_fs = _volume_fs


class PhoneApp(ro.App):
    """The desktop window without its window."""

    def __init__(self):
        self.reports = []  # long texts (NCA report, games without a cover)
        super().__init__()
        self._update_sidebar()

    def _poll(self):  # pump() does this from a thread
        pass

    def _schedule_refresh(self):
        self.refresh()

    def _show_tab_tools(self, name):  # Windows tools and USB controllers
        pass

    def _show_cover(self, rom=None, force=False):  # see cover()
        pass

    def _select_tab(self, name):
        super()._select_tab(name)
        self._update_sidebar(tabs=False)

    def _show_text(self, title, text, wrap="none"):
        self.reports.append((title, text))

    def _set_busy(self, busy, text="", indeterminate=False):
        super()._set_busy(busy, text, indeterminate)
        if _listener is not None:
            try:
                _listener.onBusy(bool(busy))
            except Exception:
                traceback.print_exc()


def pump():
    """Handle the workers' messages even while the screen is off or another app is open:
    the undo history is written when "org_done" arrives."""
    while True:
        try:
            msg = app.q.get(timeout=1)
        except queue.Empty:
            continue
        with lock:
            try:
                app._handle(msg)
            except Exception as e:
                traceback.print_exc()
                app._set_busy(False, f"Error: {e}")


def start(listener=None):
    global app, _listener
    with lock:
        _listener = listener
        if app is None:
            app = PhoneApp()
            threading.Thread(target=pump, daemon=True).start()


# ---- options shown on the Sort screen ----------------------------------------------
def _choices(var):
    if var == "structure":
        return ro.STRUCTURES if app.profile_var.get() == ro.PROFILE_GENERIC else ro.DEVICE_SUBS
    return {"profile": ro.PROFILES, "dup": ro.DUP_OPTIONS, "rename": ro.RENAME_OPTIONS,
            "mode": ["move", "copy"], "arc_category": ro.ARC_CAT_OPTIONS}.get(var)


BOOLS = ["recursive", "deep", "inplace", "extract", "delarch", "prune", "saves", "pergame",
         "maker", "savedirs", "pkgname", "covers_online", "arc_working", "arc_clones",
         "arc_nongames"]
TEXTS = ["src", "dst", "search", "profile", "structure", "dup", "rename", "mode",
         "arc_category"]


def _var(name):
    if name not in BOOLS and name not in TEXTS:
        raise ValueError(f"unknown option {name}")
    return getattr(app, name + "_var")


def set_option(name, value):
    var, choices = _var(name), _choices(name)
    if name in BOOLS:
        value = bool(value)
    elif choices and value not in choices:
        raise ValueError(f"{value!r} isn't an option for {name}")
    if app.busy and name != "search":
        raise ValueError("Wait for the current job to finish, or stop it, first.")
    var.set(value)
    if name == "profile":
        app._on_profile_change()
    elif name == "inplace":
        app._on_inplace()
    elif name == "extract":
        app._on_extract()
    else:
        app._card_key = None
        if name not in ("covers_online", "recursive", "deep"):
            app.refresh()
    if name != "search":
        app._save_config()


# ---- state --------------------------------------------------------------------------
def state():
    prof = app.profile_var.get()
    alerts, headless_tk.alerts[:] = list(headless_tk.alerts), []
    reports, app.reports[:] = list(app.reports), []
    counts = ro.tab_counts(r.system for r in app.roms if app._visible_by_filters(r))
    side = [{"id": i, "text": r["text"], "level": 1 if r["parent"] else 0}
            for i, r in app.side.rows.items()]
    prog = app.progress.options
    keys = app._switch_keys()
    return {
        "version": ro.APP_VERSION, "busy": app.busy, "status": app.status_var.get(),
        "stopping": app.busy and app.cancel.is_set(),
        "progress": None if prog.get("mode") == "indeterminate" else
        [prog.get("value", 0), prog.get("maximum", 1)],
        "alerts": alerts, "reports": reports,
        "options": {n: _var(n).get() for n in BOOLS + TEXTS},
        "choices": {n: _choices(n) for n in TEXTS if _choices(n)},
        "note": ro.DEVICE_NOTES[prof], "device": prof != ro.PROFILE_GENERIC,
        "saves_apply": prof in (ro.PROFILE_POCKET, ro.PROFILE_SC64),
        "sc64": prof == ro.PROFILE_SC64,
        "tab": app.tab, "tabs": [[t, counts[t]] for t in ro.TABS],
        "side": side, "side_sel": (app.side.selection() or ("__all__",))[0],
        "total": len(app.roms), "listed": len(app.tree.rows),
        "selected": len(app.tree.selected), "count": app.count_var.get(),
        "sort": [app.sort_col, app.sort_rev],
        "hidden": {"region": sorted(app.hidden_regions), "type": sorted(app.hidden_types)},
        "filters": {"region": ro.FILTER_REGIONS, "type": ro.FILTER_TYPES},
        "undo": ro.UNDO_FILE.exists() and not app.busy,
        "arcade": any(r.system == ro.ARCADE for r in app.roms),
        "arcade_status": app.arc_status_var.get(),
        "has_pkg": any(r.pkg for r in app.roms),
        "switch": sum(1 for i in app.tree.rows if app.by_uid[int(i)].path.suffix.lower()
                      in ro.NCA_CHECK_EXT) if app.roms else 0,
        "keys": str(keys) if keys else "",
    }


def rows(offset=0, limit=100):
    ids = list(app.tree.rows)[offset:offset + limit]
    out = []
    for i in ids:
        r = app.tree.rows[i]
        name, system, region, size, dest, status = r["values"]
        out.append({"id": i, "name": name, "system": system, "region": region, "size": size,
                    "dest": dest, "status": status,
                    "tag": next((t for t in r.get("tags", ()) if t != "odd"), ""),
                    "sel": i in app.tree.selected})
    return {"rows": out, "total": len(app.tree.rows)}


def _rom(uid):
    return app.by_uid[int(uid)]


def _data_uri(path):
    if not path:
        return ""
    data = Path(path).read_bytes()
    return f"data:image/{ro.image_kind(data) or 'png'};base64," + base64.b64encode(data).decode()


def detail(uid):
    r = _rom(uid)
    pk = r.pkg or {}
    info = [["System", r.system], ["Identified by", r.how + (f": {r.note}" if r.note else "")],
            ["Region", r.region + (f" ({r.region_how})" if r.region_how else "")],
            ["Type", ro.rom_type(r)], ["Size", ro.human(r.size)], ["Folder", str(r.path.parent)]]
    if r.companions:
        info.append(["Disc files", ", ".join(c.name for c in r.companions)])
    info += [[label, pk[k]] for label, k in (("Title", "title"), ("Title ID", "title_id"),
             ("Content ID", "content_id"), ("Version", "version")) if pk.get(k)]
    row = app.tree.rows.get(str(uid))
    if row:
        info.append(["Goes to", row["values"][4]])
        if row["values"][5]:
            info.append(["Status", row["values"][5]])
    p = app.covers.path(app.covers.key(r))
    return {"id": str(uid), "name": r.path.name, "title": app._cover_name(r), "info": info,
            "cover": _data_uri(p), "systems": ro.ALL_SYSTEMS, "system": r.system}


def cover(uid, force=False):
    """Slow (file reads, maybe the network), so it runs without the lock."""
    with lock:
        rom, online, keys = _rom(uid), app.covers_online_var.get(), app._switch_keys()
    path, why = ro.find_cover(rom, app.covers, online, force=force, keys=keys)
    why = why.replace("Settings >", "Tools >").replace("Set from file", "Cover from file")
    return {"cover": _data_uri(path), "text": why[:1].upper() + why[1:]}


def set_cover(uid, path):
    p, why = app.covers.store(app.covers.key(_rom(uid)), Path(path).read_bytes(), "set by you")
    if not p:
        raise ValueError(f"Couldn't use that image: {why}")
    return detail(uid)


def remove_cover(uid):
    app.covers.remove(app.covers.key(_rom(uid)))
    return detail(uid)


# ---- actions ------------------------------------------------------------------------
def _confirmed(fn, yes, file=""):
    """Run a desktop action; its yes / no question comes back as {"confirm": text}."""
    headless_tk.answers.update(yes=bool(yes), file=file)
    try:
        fn()
        return {}
    except headless_tk.NeedConfirm as q:
        return {"confirm": str(q)}
    finally:
        headless_tk.answers.update(yes=False, file="")


def select(ids=(), on=True, every=None):
    if every is not None:
        app.tree.selection_set(app.tree.get_children() if every else ())
    for i in ids:
        if on and app.tree.exists(i):
            app.tree.selected[str(i)] = True
        else:
            app.tree.selected.pop(str(i), None)
    return len(app.tree.selected)


def choose_tab(name):
    if name not in ro.TABS:
        raise ValueError(name)
    app.cfg["tab"] = name
    app.tree.selection_set(())
    app._select_tab(name)
    app.refresh()


def choose_system(iid):
    if app.side.exists(iid):
        app.side.selection_set(iid)
        app.tree.selection_set(())
        app._on_side_select()


def set_filter(which, hidden):
    app._set_filter(which, set(hidden))
    app._save_config()


def assign(ids, system):
    if system not in ro.ALL_SYSTEMS:
        raise ValueError(f"unknown system {system}")
    for i in ids:
        r = _rom(i)
        r.system, r.how, r.note = system, "Manual", "set by you"
    app._update_sidebar()
    app.refresh()


def nca_check(sort=False, mode="move"):
    paths, _sel = app._switch_targets()
    paths = [p for p in paths if p.suffix.lower() in ro.NCA_CHECK_EXT]
    if not paths:
        raise ValueError("No Switch files in the list.")
    app.run_nca_check(paths, app._switch_keys(),
                      {"sort": bool(sort), "mode": "copy" if mode == "copy" else "move",
                       "dest": ""})


def set_keys(path):
    if not ro.load_switch_keys(path):
        raise ValueError("That file has no Switch keys in it.")
    app.cfg["nsz"] = dict(app.cfg.get("nsz") or {}, keys=path)
    app._save_config()


def export_csv():
    folder = SHARED / "Download"
    folder.mkdir(parents=True, exist_ok=True)
    _confirmed(app.export_csv, True, str(ro.unique_file(folder / "roms.csv")))


def browse(path, exts=None):
    """Folders (and files with these extensions) inside path, for the folder picker."""
    here = Path(path)
    dirs, files = [], []
    with os.scandir(here) as it:
        for e in it:
            if e.name.startswith("."):
                continue
            try:
                if e.is_dir():
                    dirs.append(e.name)
                elif exts and (Path(e.name).suffix.lower() in exts or "*" in exts):
                    files.append(e.name)
            except OSError:
                pass
    return {"path": str(here), "parent": str(here.parent), "dirs": sorted(dirs, key=str.lower),
            "files": sorted(files, key=str.lower)}


def make_folder(path, name):
    p = Path(path) / ro.safe(name)
    p.mkdir()
    return browse(str(p))


METHODS = {
    "state": state, "rows": rows, "set": set_option, "detail": detail,
    "set_cover": set_cover, "remove_cover": remove_cover, "select": select,
    "tab": choose_tab, "system": choose_system, "filter": set_filter, "assign": assign,
    "sort": lambda col: app.sort_by(col if col in ro.COLUMNS else "name"),
    "scan": lambda: app.scan(), "stop": lambda: app.stop(),
    "duplicates": lambda: app.start_dup_scan(), "check_card": lambda: app.check_card(),
    "organize": lambda yes=False: _confirmed(app.organize, yes),
    "undo": lambda yes=False: _confirmed(app.undo, yes),
    "all_covers": lambda yes=False: _confirmed(app.get_all_covers, yes),
    "remove": lambda: app.remove_selected(),
    "nca_check": nca_check, "set_keys": set_keys, "export_csv": export_csv,
    "arcade_file": lambda kind, path: _confirmed(
        lambda: app._pick_arcade_file("catver" if kind == "catver" else "dat"), True, path),
    "arcade_clear": lambda: app._clear_arcade_files(),
}
UNLOCKED = {"cover": cover, "browse": browse, "make_folder": make_folder}


def call(method, args="{}"):
    try:
        kw = json.loads(args or "{}")
        if method in UNLOCKED:
            result = UNLOCKED[method](**kw)
        else:
            with lock:
                result = METHODS[method](**kw)
        return json.dumps({"ok": True, "result": result})
    except Exception as e:
        traceback.print_exc()
        text = str(e) if isinstance(e, (ValueError, OSError)) else f"{e.__class__.__name__}: {e}"
        return json.dumps({"ok": False, "error": text})
