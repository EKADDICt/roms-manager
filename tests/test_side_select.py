"""Systems sidebar: picking "All", a maker or a system selects its games (no window)."""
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


S = ro.side_filter
ck("sidebar entry -> filter", (S("__all__"), S("mk:Nintendo"), S("sys:Super Nintendo"))
   == (None, "@Nintendo", "Super Nintendo"))

GAMES = {None: ["1", "2", "3"], "@Nintendo": ["1", "2"], "Super Nintendo": ["1", "2"],
         "Sega Genesis": ["3"]}


class Side:  # stands in for the sidebar Treeview
    def __init__(self):
        self.sel = ("__all__",)
    def selection(self):
        return self.sel
    def identify_row(self, _y):
        return self.sel[0]
    def identify_element(self, _x, _y):
        return "text"


class Tree:  # stands in for the game list Treeview
    def __init__(self):
        self.rows, self.sel = [], ()
    def get_children(self):
        return tuple(self.rows)
    def selection(self):
        return self.sel
    def selection_set(self, items):
        self.sel = tuple(items)
    def see(self, _iid):
        pass


class Fake:
    def __init__(self):
        self.side, self.tree, self.system_filter, self._side_user = Side(), Tree(), None, False
        self.tree.rows = GAMES[None]
    def refresh(self):  # like App.refresh: keeps what is still listed selected
        self.tree.rows = GAMES[self.system_filter]
        self.tree.sel = tuple(i for i in self.tree.sel if i in self.tree.rows)
for name in ("_on_side_select", "_mark_side_user", "_on_side_release", "select_all_listed"):
    setattr(Fake, name, getattr(ro.App, name))


def click(app, iid, select_event=True):
    app._mark_side_user()
    if select_event:
        app.side.sel = (iid,)
        app._on_side_select()
    app._on_side_release(types.SimpleNamespace(x=5, y=5))


a = Fake()
click(a, "sys:Super Nintendo")
ck("click a system -> its games listed and selected",
   (a.system_filter, a.tree.selection()) == ("Super Nintendo", ("1", "2")), a.tree.selection())
click(a, "sys:Sega Genesis")
ck("click another system -> only its games selected", a.tree.selection() == ("3",))
click(a, "mk:Nintendo")
ck("click a maker -> all its games selected", a.tree.selection() == ("1", "2"))
click(a, "__all__")
ck("click All -> every game selected", a.tree.selection() == ("1", "2", "3"))

a.tree.selection_set(["2"])
click(a, "__all__", select_event=False)  # same entry again: Tk sends no select event
ck("click the picked entry again -> its games selected again", a.tree.selection() == ("1", "2", "3"))

b = Fake()
b.tree.selection_set(["2"])
b.side.sel = ("sys:Super Nintendo",)
b._on_side_select()  # the app re-selecting the entry after a rescan, no click
ck("app's own re-selection only filters, keeps the picked games",
   (b.system_filter, b.tree.selection()) == ("Super Nintendo", ("2",)), b.tree.selection())

c = Fake()
c.system_filter, c.tree.rows = "Sega Genesis", GAMES["Sega Genesis"]
c._mark_side_user()
c.side.sel = ("__all__",)
c._on_side_release(types.SimpleNamespace(x=5, y=5))  # release seen before the select event
ck("release before the select event leaves it to the select event", c.tree.selection() == ())
c._on_side_select()
ck("... which then selects every game", c.tree.selection() == ("1", "2", "3"))
print("FAILURES:", f)
sys.exit(1 if f else 0)
