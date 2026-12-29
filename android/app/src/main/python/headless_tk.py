"""A tkinter that draws nothing.

rom_organizer.py keeps its state in Tk variables and list widgets. Android's Python has no
Tk, so install() puts this module in tkinter's place: variables, tables and tabs really hold
their contents (the phone interface reads them from there) and everything else accepts any
call and does nothing. That way the Android app runs the desktop app's own code, and a new
option added there works here too.
"""
import sys
import types


class NeedConfirm(Exception):
    """A yes / no question came up that the user hasn't answered yet."""


class TclError(Exception):
    pass


alerts = []          # [(kind, title, text)] messages waiting to be shown
answers = {"yes": False, "file": ""}  # what the next question / file dialog returns


class Widget:
    def __init__(self, *_a, **kw):
        self.options = dict(kw)

    def config(self, *_a, **kw):
        self.options.update(kw)
    configure = config

    def cget(self, k):
        return self.options.get(k, "")

    def __getitem__(self, k):
        return self.cget(k)

    def __setitem__(self, k, v):
        self.options[k] = v

    def winfo_manager(self):
        return ""

    def winfo_width(self):
        return 1
    winfo_height = winfo_width

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: None


class Variable:
    def __init__(self, _master=None, value=None, **_kw):
        self._value = self.default if value is None else value

    default = ""

    def get(self):
        return self._value

    def set(self, value):
        self._value = value

    def trace_add(self, *_a):
        return ""


class StringVar(Variable):
    pass


class BooleanVar(Variable):
    default = False


class IntVar(Variable):
    default = 0


class Treeview(Widget):
    """Rows by id, in order, with their options and the selection."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.rows, self.selected = {}, {}

    def insert(self, parent, _index, iid=None, **kw):
        iid = str(len(self.rows) if iid is None else iid)
        self.rows[iid] = dict(kw, parent=parent)
        return iid

    def delete(self, *ids):
        for i in ids:
            self.rows.pop(i, None)
            self.selected.pop(i, None)

    def get_children(self, item=""):
        return tuple(i for i, r in self.rows.items() if r["parent"] == item)

    def exists(self, iid):
        return str(iid) in self.rows

    def selection(self):
        return tuple(self.selected)

    def selection_set(self, *ids):
        if len(ids) == 1 and not isinstance(ids[0], str):
            ids = ids[0]
        self.selected = {str(i): True for i in ids}


class Notebook(Widget):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.pages, self.current = {}, None

    def add(self, child, **kw):
        self.pages[child] = dict(kw)
        self.current = self.current or child

    def tab(self, child, option=None, **kw):
        page = self.pages.setdefault(child, {})
        page.update(kw)
        return page.get(option) if option else page

    def select(self, child=None):
        if child is None:
            return self.current
        self.current = child


class Tk:
    """Base class of the desktop window. Only what App calls: App uses hasattr() on itself."""

    def __init__(self, *_a, **_kw):
        pass

    def after(self, *_a):
        return ""

    def _nothing(self, *_a, **_kw):
        return None
    title = iconphoto = geometry = minsize = configure = option_add = protocol = _nothing
    after_cancel = destroy = clipboard_clear = clipboard_append = wait_window = _nothing


def _show(kind):
    def show(title="", message="", **_kw):
        alerts.append((kind, str(title), str(message)))
        return "ok"
    return show


def _ask(_title="", message="", **_kw):
    if not answers["yes"]:
        raise NeedConfirm(message)
    return True


def _file(*_a, **_kw):
    return answers["file"]


def install():
    tk = types.ModuleType("tkinter")
    ttk = types.ModuleType("tkinter.ttk")
    box = types.ModuleType("tkinter.messagebox")
    dlg = types.ModuleType("tkinter.filedialog")
    for cls in (Tk, StringVar, BooleanVar, IntVar, TclError):
        setattr(tk, cls.__name__, cls)
    for n in ("Canvas", "Frame", "Label", "Listbox", "Menu", "PhotoImage", "Text", "Toplevel"):
        setattr(tk, n, Widget)
    for n in ("Button", "Checkbutton", "Combobox", "Entry", "Frame", "Label", "LabelFrame",
              "Menubutton", "PanedWindow", "Progressbar", "Radiobutton", "Scrollbar", "Spinbox",
              "Style"):
        setattr(ttk, n, Widget)
    ttk.Treeview, ttk.Notebook = Treeview, Notebook
    box.showinfo, box.showwarning, box.showerror = _show("info"), _show("warning"), _show("error")
    box.askyesno = _ask
    dlg.askdirectory = dlg.askopenfilename = dlg.asksaveasfilename = _file
    tk.ttk, tk.messagebox, tk.filedialog = ttk, box, dlg
    for m in (tk, ttk, box, dlg):
        sys.modules[m.__name__] = m
