"""Mesin perintah interaktif ala AutoCAD (tanpa widget): perintah = generator Python yang `yield` prompt.

    @command("LINE", "L", cat="Draw")
    def cmd_line(c):
        p1 = yield from c.point("Specify first point:")
        ...

`yield from c.point(...)` mengembalikan: (x, y) titik | str (nama opsi) | None (Enter).  Esc menutup generator.
Host (kanvas) menyediakan: cd (CadDoc), cursor_w, sel, say(), set_prompt(), pick_entity(), dst.
"""
from __future__ import annotations
import math
import re
from dataclasses import dataclass, field

REGISTRY: dict = {}        # NAMA -> Entry
ALIASES: dict = {}         # alias -> NAMA
OSNAP_WORDS = {"END": "endpoint", "ENDP": "endpoint", "MID": "midpoint", "CEN": "center", "INT": "intersection", "PER": "perpendicular", "TAN": "tangent", "NEA": "nearest",
               "QUA": "quadrant", "NOD": "node", "INS": "insertion", "NON": "none", "NONE": "none"}


class CadCancel(Exception):
    pass


@dataclass
class Entry:
    name: str
    fn: object
    cat: str = ""
    doc: str = ""


def command(name, *aliases, cat="", doc=""):
    def deco(fn):
        REGISTRY[name.upper()] = Entry(name.upper(), fn, cat, doc or (fn.__doc__ or ""))
        for a in aliases: ALIASES[a.upper()] = name.upper()
        return fn
    return deco


def resolve(text: str):
    t = text.strip().upper().lstrip("'-_")
    if t in REGISTRY: return t
    if t in ALIASES: return ALIASES[t]
    return None


@dataclass
class Prompt:
    kind: str                       # point | dist | angle | number | int | string | select | entity | keyword
    msg: str
    base: tuple | None = None
    opts: list = field(default_factory=list)
    default: object = None
    preview: object = None          # fn(pt) -> daftar item gambar
    allow_none: bool = True
    filt: object = None             # fn(entity) -> bool (select/entity)
    single: bool = False
    pick_first: bool = True
    rubber: bool = True             # gambar garis karet dari base ke kursor
    text_ok: bool = False           # spasi dianggap bagian teks (prompt string)
    extra: dict = field(default_factory=dict)

    def label(self):
        s = self.msg
        if self.opts and "[" not in s: s += " [" + "/".join(self.opts) + "]"
        if self.default is not None and "<" not in s:
            d = self.default
            s += " <" + (f"{d:g}" if isinstance(d, (int, float)) and not isinstance(d, bool) else (f"{d[0]:g},{d[1]:g}" if isinstance(d, tuple) else str(d))) + ">"
        return s


def match_option(text: str, opts: list):
    """Pencocokan opsi gaya AutoCAD: huruf kapital = singkatan; awalan unik juga diterima."""
    t = text.strip()
    if not t: return None
    tl = t.lower(); exact = [o for o in opts if o.lower() == tl]
    if exact: return exact[0]
    short = [o for o in opts if "".join(ch for ch in o if ch.isupper()).lower() == tl]
    if short: return short[0]
    pref = [o for o in opts if o.lower().startswith(tl)]
    if len(pref) >= 1 and (len(pref) == 1 or all(len(p) == len(pref[0]) for p in pref) is False): return pref[0]
    return None


def clean_opt(o: str) -> str: return o


# ------------------------------------------------------------------ parsing
_num = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"


def parse_point(text, base, last, dir_pt=None):
    """-> (x, y) atau None.  Mendukung x,y  @dx,dy  @d<a  #x,y  d<a  dan jarak langsung (d) searah dir_pt dari base."""
    t = text.strip().replace(" ", "")
    rel = t.startswith("@"); absol = t.startswith("#")
    if rel or absol: t = t[1:]
    if t == "" and rel and (last or base): return last or base
    ref = (base or last or (0.0, 0.0)) if rel else (0.0, 0.0)
    m = re.fullmatch(rf"({_num}),({_num})(?:,{_num})?", t)
    if m: return (ref[0] + float(m.group(1)), ref[1] + float(m.group(2)))
    m = re.fullmatch(rf"({_num})<({_num})", t)
    if m and (rel or base is not None or last is not None):
        d, a = float(m.group(1)), math.radians(float(m.group(2))); r0 = ref if rel else (base or last)
        return (r0[0] + d * math.cos(a), r0[1] + d * math.sin(a))
    if re.fullmatch(_num, t) and base is not None and dir_pt is not None and not rel:
        d = float(t); dx, dy = dir_pt[0] - base[0], dir_pt[1] - base[1]; L = math.hypot(dx, dy)
        if L < 1e-12: dx, dy, L = 1.0, 0.0, 1.0
        return (base[0] + d * dx / L, base[1] + d * dy / L)
    return None


def parse_float(text):
    try: return float(text.strip().replace(",", ".")) if re.fullmatch(rf"\s*{_num}\s*", text.replace(",", ".")) else None
    except ValueError: return None


# ------------------------------------------------------------------ konteks perintah
class Ctx:
    def __init__(self, eng):
        self.eng = eng; self.h = eng.h

    # --- akses
    @property
    def doc(self): return self.h.cd
    @property
    def msp(self): return self.h.cd.msp
    @property
    def cv(self): return self.h
    def say(self, text): self.h.say(text)
    def changed(self): self.eng.modified = True; self.h.invalidate()
    def sysvar(self, name, default=None): return self.h.sysvars.get(name, default)

    # --- prompt dasar
    def _ask(self, p: Prompt):
        v = yield p
        return v

    def point(self, msg, base=None, opts=(), default=None, preview=None, allow_none=True, rubber=True, number_ok=False):
        return self._ask(Prompt("point", msg, base, list(opts), default, preview, allow_none, rubber=rubber, extra=dict(number_ok=number_ok)))

    def dist(self, msg, base=None, opts=(), default=None, preview=None, allow_none=True):
        return self._ask(Prompt("dist", msg, base, list(opts), default, preview, allow_none))

    def angle(self, msg, base=None, opts=(), default=None, preview=None, allow_none=True):
        return self._ask(Prompt("angle", msg, base, list(opts), default, preview, allow_none))

    def number(self, msg, opts=(), default=None, allow_none=True):
        return self._ask(Prompt("number", msg, None, list(opts), default, None, allow_none))

    def integer(self, msg, opts=(), default=None, allow_none=True):
        return self._ask(Prompt("int", msg, None, list(opts), default, None, allow_none))

    def string(self, msg, default=None, allow_none=True):
        return self._ask(Prompt("string", msg, None, [], default, None, allow_none, text_ok=True))

    def keyword(self, msg, opts, default=None):
        return self._ask(Prompt("keyword", msg, None, list(opts), default, None, default is not None or True))

    def select(self, msg="Select objects:", filt=None, single=False, pick_first=True, opts=()):
        return self._ask(Prompt("select", msg, None, list(opts), None, None, True, filt, single, pick_first))

    def entity(self, msg, filt=None, opts=(), preview=None):
        """satu objek: -> (handle, (x,y)) | str opsi | None"""
        return self._ask(Prompt("entity", msg, None, list(opts), None, preview, True, filt))

    def dialog(self, name, **kw):
        """buka dialog sinkron di host -> hasil dialog atau None"""
        return self.h.run_dialog(name, **kw)


# ------------------------------------------------------------------ mesin
class Engine:
    def __init__(self, host):
        self.h = host; self.gen = None; self.prompt: Prompt | None = None; self.name = ""; self.last = ""; self.modified = False
        self.ovr = None; self.last_point = None; self.recent = []

    def active(self): return self.gen is not None

    # ---- mulai / selesai
    def start(self, text: str):
        name = resolve(text)
        if name is None: self.h.say(f'Unknown command "{text.strip()}".  Press F1 for help.'); return False
        if self.active(): self.cancel(silent=True)
        self.name = name; self.last = name; self.modified = False; self.ovr = None
        self.h.say(f"Command: {name}")
        self.gen = REGISTRY[name].fn(Ctx(self)); self._advance(None, first=True); return True

    def _advance(self, value, first=False):
        try:
            self.prompt = next(self.gen) if first else self.gen.send(value)
        except StopIteration:
            self._finish(); return
        except CadCancel as e:
            self.h.say(f"*{e or 'Cancel'}*"); self._finish(); return
        except Exception as e:           # kesalahan perintah: jangan matikan aplikasi
            import traceback; traceback.print_exc(); self.h.say(f"** Command failed: {type(e).__name__}: {e} **"); self._finish(); return
        self.h.set_prompt(self.prompt)

    def _finish(self):
        self.gen = None; self.prompt = None; self.ovr = None
        self.h.cmd_end(self.modified); self.modified = False; self.h.set_prompt(None)

    def cancel(self, silent=False):
        if self.gen is not None:
            try: self.gen.close()
            except Exception: pass
            if not silent: self.h.say("*Cancel*")
            self._finish()

    # ---- masukan
    def feed(self, value):
        if self.gen is not None: self._advance(value)

    def on_point(self, pt):
        """klik / titik terproses dari kanvas."""
        p = self.prompt
        if p is None: return
        self.ovr = None
        if p.kind == "point": self.last_point = pt; self.feed(pt)
        elif p.kind == "dist":
            if p.base is None: self.h.say("Requires a base point."); return
            self.feed(math.hypot(pt[0] - p.base[0], pt[1] - p.base[1]))
        elif p.kind == "angle":
            b = p.base if p.base is not None else self.last_point
            if b is None: return
            self.feed(math.atan2(pt[1] - b[1], pt[0] - b[0]))
        elif p.kind == "entity":
            h = self.h.pick_entity(pt, p.filt)
            if h is None: self.h.say("Nothing selected."); return
            self.last_point = pt; self.feed((h, pt))
        elif p.kind == "select": self.h.select_click(pt, p)

    def on_window(self, p1, p2, crossing, remove=False):
        if self.prompt is not None and self.prompt.kind == "select": self.h.select_window(p1, p2, crossing, self.prompt, remove)

    def on_text(self, text: str):
        """teks dari command line (Enter ditekan)."""
        p = self.prompt
        if p is None: return
        t = text.strip() if not p.text_ok else text
        self.h.say(f"{p.label()} {text}")
        if t == "" or (p.text_ok and t.strip() == ""):
            if p.kind == "select": self.feed(self.h.finish_select(p)); return
            if p.default is not None: self.feed(p.default); return
            if p.allow_none: self.feed(None)
            else: self.h.say("Value required.")
            return
        if p.kind == "string": self.feed(t); return
        up = t.upper()
        if p.kind in ("point", "entity", "select") and up in OSNAP_WORDS:
            self.ovr = OSNAP_WORDS[up]; self.h.say(f"Osnap override: {self.ovr}"); self.h.update(); return
        opt = match_option(t, p.opts)
        if opt is not None and not (p.kind in ("number", "dist", "int", "angle") and parse_float(t) is not None):
            if p.kind == "select": self.h.select_option(opt, p); return
            self.feed(opt); return
        if p.kind == "point":
            pt = parse_point(t, p.base, self.last_point, self.h.cursor_w)
            if pt is None and p.extra.get("number_ok") and parse_float(t) is not None: self.feed(parse_float(t)); return
            if pt is None and p.extra.get("number_ok") and re.fullmatch(r"\s*[-+]?[\d.]+\s*[xX][pP]?\s*", t): self.feed(t.strip().lower()); return
            if pt is None: self.h.say("Point or option keyword required."); return
            self.last_point = pt; self.feed(pt); return
        if p.kind in ("dist", "number", "int", "angle"):
            if p.kind == "dist":
                pt = parse_point(t, p.base, self.last_point, self.h.cursor_w) if ("," in t or "<" in t or t.startswith("@")) else None
                if pt is not None and p.base is not None: self.feed(math.hypot(pt[0] - p.base[0], pt[1] - p.base[1])); return
            v = parse_float(t)
            if v is None: self.h.say("Requires numeric value."); return
            if p.kind == "int": v = int(round(v))
            if p.kind == "angle": v = math.radians(v)
            self.feed(v); return
        if p.kind == "keyword": self.h.say("Invalid option keyword."); return
        if p.kind == "select":
            self.h.say("Invalid selection. Expects a point or Window/Last/Crossing/All/Previous."); return
        self.h.say("Invalid input.")
