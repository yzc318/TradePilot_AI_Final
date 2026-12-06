"""Native DPI startup and retained Tk canvas rendering for TradePilot Studio."""
import os
import math
import ctypes

def enable_dpi():
    # Must run before Tk creates its first window.
    if os.name != "nt":
        return
    try:
        if ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except (AttributeError, OSError):
        pass
    try:
        if ctypes.windll.shcore.SetProcessDpiAwareness(1) == 0:
            return
    except (AttributeError, OSError):
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except (AttributeError, OSError):
        pass

SCALES = (.75, .85, 1., 1.25, 1.5, 1.75, 2., 2.25, 2.5, 3.)

def display_scale(win, override=None):
    win.update_idletasks()
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    dpi = 96.
    if os.name == "nt":
        try:
            user32 = ctypes.windll.user32
            user32.GetDpiForWindow.argtypes = [ctypes.c_void_p]
            user32.GetDpiForWindow.restype = ctypes.c_uint
            dpi = user32.GetDpiForWindow(win.winfo_id()) or 96
        except (AttributeError, OSError):
            dpi = float(win.winfo_fpixels("1i"))
    if override is not None:
        dpi = float(override)
    target = max(.75, min(3., dpi/96.))
    fit = min((sw-28)/960., (sh-112)/600.)
    options = [v for v in SCALES if v <= fit+1e-6 and v <= target+.025]
    return (max(options) if options else .75), sw, sh

class RetainedCanvas:
    """Retain canvas item IDs; update only changed coordinates and properties."""
    def __init__(self, widget):
        self.widget = widget
        self.items = []
        self.index = 0
        self.reorder = False
        self.created = self.updated = self.deleted = 0

    def __getattr__(self, name):
        return getattr(self.widget, name)

    def begin(self):
        self.index = 0
        self.reorder = False

    def end(self):
        if self.index < len(self.items):
            for typ, ident, xy, opts in self.items[self.index:]:
                self.widget.delete(ident)
                self.deleted += 1
            del self.items[self.index:]
        if self.reorder:
            for _, ident, _, _ in self.items:
                self.widget.tag_raise(ident)

    def _item(self, typ, args, kwargs):
        index = self.index
        self.index += 1
        xy = tuple(args)
        if index < len(self.items):
            oldtyp, ident, oldxy, oldopts = self.items[index]
            if oldtyp == typ and oldopts.keys() == kwargs.keys():
                if xy != oldxy:
                    self.widget.coords(ident, *xy)
                    self.updated += 1
                changed = {k:v for k,v in kwargs.items() if v != oldopts[k]}
                if changed:
                    self.widget.itemconfigure(ident, **changed)
                    self.updated += 1
                self.items[index] = (typ, ident, xy, kwargs.copy())
                return ident
            self.widget.delete(ident)
            self.deleted += 1
            self.reorder = True
        ident = getattr(self.widget, "create_"+typ)(*xy, **kwargs)
        self.created += 1
        item = (typ, ident, xy, kwargs.copy())
        if index < len(self.items):
            self.items[index] = item
        else:
            self.items.append(item)
        return ident

    def create_text(self,*a,**kw): return self._item("text",a,kw)
    def create_polygon(self,*a,**kw): return self._item("polygon",a,kw)
    def create_line(self,*a,**kw): return self._item("line",a,kw)
    def create_oval(self,*a,**kw): return self._item("oval",a,kw)
    def create_image(self,*a,**kw): return self._item("image",a,kw)

def ease(value, target, dt, tau=.045):
    v=target+(value-target)*math.exp(-max(0.,dt)/tau)
    return target if abs(v-target)<.006 else v
