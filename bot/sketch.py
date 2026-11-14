"""Soft-pencil drawing engine: thick, soft-edged graphite lines, smudged graphite shading, handwriting, and
the "being drawn" reveal (strokes appear one after another as if sketched, a pencil following the tip).

A Drawing is a list of operations in drawing order. finish() works out when each one is drawn and
pre-computes three slightly different wobbles of every line, which are cycled a few times a second
("line boil", the classic hand-animated look).
"""
import math
import os
import shutil
import subprocess
from pathlib import Path

import cairo
import numpy as np

from . import config

BOIL_PHASES = 3
BOIL_EVERY_FRAMES = 4          # a new wobble ~7.5 times a second


def rgb(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


# ---------------- point helpers ----------------
def resample(pts, step: float = 7.0) -> np.ndarray:
    """Evenly spaced points along a polyline, so wobble and reveal speed don't depend on how it was built."""
    pts = np.asarray(pts, dtype=float)
    if len(pts) < 2:
        return pts
    seg = np.hypot(*np.diff(pts, axis=0).T)
    s = np.concatenate([[0], np.cumsum(seg)])
    if s[-1] == 0:
        return pts[:1]
    n = max(int(s[-1] / step), 2)
    t = np.linspace(0, s[-1], n + 1)
    return np.column_stack([np.interp(t, s, pts[:, 0]), np.interp(t, s, pts[:, 1])])


def ellipse(cx, cy, rx, ry=None, a0=0.0, a1=2 * math.pi, n=60, rot=0.0):
    ry = rx if ry is None else ry
    a = np.linspace(a0, a1, n)
    x, y = rx * np.cos(a), ry * np.sin(a)
    c, s = math.cos(rot), math.sin(rot)
    return np.column_stack([cx + x * c - y * s, cy + x * s + y * c])


def bezier(*p, n=30):
    """Quadratic (3 points) or cubic (4 points) curve."""
    p = [np.asarray(q, float) for q in p]
    t = np.linspace(0, 1, n)[:, None]
    if len(p) == 3:
        return (1 - t) ** 2 * p[0] + 2 * (1 - t) * t * p[1] + t ** 2 * p[2]
    return (1 - t) ** 3 * p[0] + 3 * (1 - t) ** 2 * t * p[1] + 3 * (1 - t) * t ** 2 * p[2] + t ** 3 * p[3]


def chain(*parts):
    return np.vstack([np.asarray(p, float) for p in parts])


def rrect(x, y, w, h, r=18):
    """Rounded rectangle outline, clockwise from the top-left corner."""
    r = min(r, w / 2, h / 2)
    q = math.pi / 2
    return chain(ellipse(x + w - r, y + r, r, r, -q, 0, 8), ellipse(x + w - r, y + h - r, r, r, 0, q, 8),
                 ellipse(x + r, y + h - r, r, r, q, 2 * q, 8), ellipse(x + r, y + r, r, r, 2 * q, 3 * q, 8),
                 [[x + w - r, y]])


def mirror(pts, cx):
    pts = np.asarray(pts, float).copy()
    pts[:, 0] = 2 * cx - pts[:, 0]
    return pts


# ---------------- fonts ----------------
_fonts_ready = [False]


def ensure_fonts():
    """Makes the handwritten fonts visible to cairo (via fontconfig) without installing anything system-wide."""
    if _fonts_ready[0]:
        return
    have = subprocess.run(["fc-list", ":", "family"], capture_output=True, text=True).stdout
    if config.FONT not in have or config.TITLE_FONT not in have:
        dest = Path(os.path.expanduser("~/.local/share/fonts"))
        dest.mkdir(parents=True, exist_ok=True)
        for f in config.FONTS_DIR.glob("*.ttf"):
            shutil.copy(f, dest / f.name)
        subprocess.run(["fc-cache", "-f", str(dest)], capture_output=True)
    _fonts_ready[0] = True


def wrap(ctx, text: str, family: str, size: float, max_w: float) -> list[str]:
    ctx.select_font_face(family)
    ctx.set_font_size(size)
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if cur and ctx.text_extents(trial).x_advance > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


_measure = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 4, 4))


def fit_text(text, family, max_w, max_h, size=60, min_size=30, line_gap=1.12):
    """Largest size (down to min_size) at which the text wraps into the box; returns (size, lines)."""
    ensure_fonts()
    while True:
        lines = wrap(_measure, text, family, size, max_w)
        widest = max((_measure.text_extents(l).x_advance for l in lines), default=0)
        if (len(lines) * size * line_gap <= max_h and widest <= max_w) or size <= min_size:
            return size, lines
        size -= 2


# ---------------- the drawing ----------------
class Op:
    def __init__(self):
        self.fill = self.text = None
        self.kind, self.closed, self.width, self.alpha, self.wobble = "shape", False, 0.0, 1.0, 0.0
        self.inner, self.cover = [], False
        self.color = None


def capsule(p0, p1, r, n=12):
    """A sausage shape from p0 to p1 with radius r (stubby arms and legs)."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    a = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    return chain(ellipse(p1[0], p1[1], r, r, a - math.pi / 2, a + math.pi / 2, n),
                 ellipse(p0[0], p0[1], r, r, a + math.pi / 2, a + 1.5 * math.pi, n))


def blob(cx, cy, rx, ry, squash=0.0, n=70):
    """A soft rounded shape: an ellipse that is flatter underneath, like something sitting on the ground."""
    a = np.linspace(0, 2 * math.pi, n)
    y = np.sin(a)
    y = np.where(y > 0, y * (1 - squash), y)
    return np.column_stack([cx + rx * np.cos(a), cy + ry * y])


def merge(*shapes, soften=9.0):
    """One outline around several overlapping shapes, with the joins between them rounded off, so a body,
    its legs, arms and tail are drawn as a single continuous line."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    u = unary_union([Polygon(np.asarray(q, float)).buffer(0) for q in shapes])
    u = u.buffer(soften, join_style=1).buffer(-2 * soften, join_style=1).buffer(soften, join_style=1)
    if u.geom_type != "Polygon":
        u = max(u.geoms, key=lambda g: g.area)
    return np.asarray(u.exterior.coords)[:-1]


_SMUDGE = []


def smudge_mask(size=1200):
    """The texture graphite shading is rubbed through: cloudy (uneven pressure) and grainy (paper tooth)."""
    if not _SMUDGE:
        from PIL import Image
        rng = np.random.default_rng(5)
        cloud = np.asarray(Image.fromarray((rng.random((14, 14)) * 255).astype(np.uint8)).resize(
            (size, size), Image.BICUBIC), float) / 255
        mid = np.asarray(Image.fromarray((rng.random((90, 90)) * 255).astype(np.uint8)).resize(
            (size, size), Image.BICUBIC), float) / 255
        grain = rng.random((size, size))
        m = (0.72 + 0.22 * cloud + 0.10 * mid) * (1.0 - 0.38 * (grain > 0.82) - 0.22 * (grain > 0.6))
        surf = cairo.ImageSurface(cairo.FORMAT_A8, size, size)
        np.frombuffer(surf.get_data(), np.uint8).reshape(size, surf.get_stride())[:, :size] = \
            np.clip(m * 255, 0, 255).astype(np.uint8)
        surf.mark_dirty()
        _SMUDGE.append(surf)
    return _SMUDGE[0]


class Drawing:
    """A soft pencil drawing: thick rounded graphite outlines, shapes shaded with smudged graphite (or left as
    clean paper), soft patches of tone for shadows and blush."""

    def __init__(self, seed: int = 0):
        self.ops: list[Op] = []
        self.seed = seed
        self.duration = 0.0

    # --- adding things ---
    def shape(self, pts, fill=None, width=8.0, color=None, closed=True, wobble=0.55, outline=True, alpha=1.0,
              tone=1.0, inner=(), cover=False):
        """An outlined shape. fill=None leaves it open; a fill shades it with graphite of that tone (use
        config.PAPER for clean white areas, which still hide whatever is behind them)."""
        op = Op()
        op.kind, op.closed, op.fill, op.alpha, op.tone = "shape", closed, fill, alpha, tone
        op.color = None if not outline else (color or config.INK)
        op.width, op.wobble = width, wobble
        # markings inside the shape (a white tummy, a patch): shaded with it, under its outline, no line of their own
        op.inner = [(np.asarray(q, float), f) for q, f in inner]
        op.cover = cover
        pts = resample(pts)
        if closed and len(pts) > 3:   # close the loop with a small overlap, as a pencil would
            pts = np.vstack([pts, pts[1:3]])
        op.pts = pts
        op.seed = self.seed * 1000 + len(self.ops)
        self.ops.append(op)
        return op

    def line(self, pts, width=8.0, color=None, wobble=0.55, alpha=1.0):
        return self.shape(pts, None, width, color, closed=False, wobble=wobble, alpha=alpha)

    def wash(self, pts, fill, alpha=1.0, cover=False):
        """Graphite shading with no outline. cover=True hides what's underneath first."""
        return self.shape(pts, fill, outline=False, alpha=alpha, cover=cover)

    def soft(self, cx, cy, rx, ry, color, alpha=0.5):
        """A soft-edged patch of tone that fades out: ground shadows, blush, mist."""
        op = Op()
        op.kind, op.fill, op.alpha = "soft", color, alpha
        op.pts = np.array([[cx, cy], [rx, ry]], float)
        op.seed = self.seed * 1000 + len(self.ops)
        self.ops.append(op)
        return op

    def text(self, x, y, text, size=56, family=None, color=None, align="center"):
        """One line of handwriting; (x, y) is the baseline anchor. It is 'written' letter by letter."""
        op = Op()
        op.kind, op.text, op.size, op.family, op.align = "text", text, size, family or config.FONT, align
        op.color, op.alpha, op.pts = color or config.INK, 1.0, np.array([[x, y]], float)
        op.seed = self.seed * 1000 + len(self.ops)
        self.ops.append(op)
        return op

    # --- timing ---
    def finish(self, duration: float, start: float = 0.0, scale: float = 1.0):
        """Spreads the drawing of every op over `duration` seconds, in order, proportional to how much pencil
        each takes, and pre-computes the line boil and pencil pressure."""
        ensure_fonts()
        for op in self.ops:
            if op.kind == "text":
                op.length = 30.0 * len(op.text) + 40
            elif op.kind == "soft" or op.color is None:
                op.length = 40.0          # shading goes on quickly
            else:
                op.length = float(np.hypot(*np.diff(op.pts, axis=0).T).sum()) + 30
        # the background (everything before `self.split`) gets only `self.split_share` of the time, so the
        # characters and their lines appear early in the narration
        split = getattr(self, "split", 0) or 0
        share = getattr(self, "split_share", 0.0) if split else 0.0
        groups = [(self.ops[:split], duration * share), (self.ops[split:], duration * (1 - share))]
        t = start
        for ops, budget in groups:
            total = sum(op.length for op in ops) or 1.0
            for op in ops:
                op.start = t
                t += budget * op.length / total
                op.end = t
        for op in self.ops:
            if op.kind != "shape":
                continue
            op.phases = [self._wobbled(op, k, scale) for k in range(BOIL_PHASES)]
            rng = np.random.default_rng(op.seed + 99)
            s = np.arange(len(op.pts))
            ends = np.ones(len(s)) if op.closed else np.minimum(np.minimum(s, s[::-1]) / 3.0, 1.0)
            op.press = (0.7 + 0.3 * ends) * (0.92 + 0.1 * np.sin(s / 9.0 + rng.uniform(0, 6)))
        self.duration = start + duration
        return self

    def _wobbled(self, op, phase, scale):
        if len(op.pts) < 2 or not op.wobble:
            return op.pts
        rng = np.random.default_rng(op.seed * 31 + phase)
        p = op.pts
        d = np.gradient(p, axis=0)
        n = np.column_stack([-d[:, 1], d[:, 0]])
        n /= np.maximum(np.hypot(n[:, 0], n[:, 1]), 1e-6)[:, None]
        s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
        a = op.wobble * scale
        ph = rng.uniform(0, 2 * math.pi, 2)
        off = a * (1.5 * np.sin(s / 110 + ph[0]) + 0.8 * np.sin(s / 37 + ph[1]))
        return p + n * off[:, None] + rng.normal(0, 0.6 * a, 2)

    # --- drawing a frame ---
    def draw(self, ctx: cairo.Context, t: float, phase: int = 0) -> tuple | None:
        """Draws everything that has been sketched by time t; returns the pencil tip if something is mid-stroke."""
        tip = None
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        for op in self.ops:
            if t <= op.start:
                break
            p = 1.0 if t >= op.end else (t - op.start) / max(op.end - op.start, 1e-6)
            if op.kind == "text":
                tip = self._draw_text(ctx, op, p) or tip
                continue
            if op.kind == "soft":
                self._soft(ctx, op, p)
                continue
            pts = op.phases[phase]
            if op.fill:   # shaded once its outline is done
                fa = op.alpha * (p if op.color is None else min(max((p - 0.5) / 0.5, 0), 1))
                if fa > 0:
                    self._shade(ctx, op, pts, fa)
            if op.color is None:
                continue
            k = max(int(round(p * len(pts))), 1)
            if k < 2:
                continue
            self._graphite(ctx, op, pts[:k], op.press[:k])
            if p < 1:
                tip = tuple(pts[k - 1])
        return tip

    @staticmethod
    def _graphite(ctx, op, pts, press, chunk=9):
        """A soft pencil line: a wide faint halo, then the body, then a darker core, weight following pressure."""
        col = rgb(op.color)
        _path(ctx, pts, False)
        ctx.set_source_rgba(*col, 0.16 * op.alpha)
        ctx.set_line_width(op.width * 1.45)
        ctx.stroke()
        for i in range(0, len(pts) - 1, chunk):
            seg = pts[i:i + chunk + 1]
            if len(seg) < 2:
                break
            pr = float(press[min(i + chunk // 2, len(press) - 1)])
            _path(ctx, seg, False)
            ctx.set_source_rgba(*col, 0.78 * op.alpha)
            ctx.set_line_width(op.width * (0.62 + 0.38 * pr))
            ctx.stroke()
        _path(ctx, pts, False)
        ctx.set_source_rgba(*col, 0.5 * op.alpha)
        ctx.set_line_width(op.width * 0.5)
        ctx.stroke()

    @staticmethod
    def _shade(ctx, op, pts, fa):
        ctx.save()
        _path(ctx, pts, True)
        ctx.clip()
        ox, oy = -60 - (op.seed % 7) * 9, -60 - (op.seed % 5) * 11
        clean = op.fill.upper() == config.PAPER.upper()
        if op.color is not None or clean or op.cover:   # hides what's behind it
            ctx.set_source_rgba(*rgb(config.PAPER), fa)
            ctx.paint()
        if not clean:
            ctx.set_source_rgba(*rgb(op.fill), fa * op.tone)
            ctx.mask_surface(smudge_mask(), ox, oy)
        for q, fill in op.inner:
            ctx.save()
            _path(ctx, q, True)
            ctx.clip()
            ctx.set_source_rgba(*rgb(config.PAPER), fa)
            ctx.paint()
            if fill.upper() != config.PAPER.upper():
                ctx.set_source_rgba(*rgb(fill), fa)
                ctx.mask_surface(smudge_mask(), ox, oy)
            ctx.restore()
        ctx.restore()

    @staticmethod
    def _soft(ctx, op, p):
        (cx, cy), (rx, ry) = op.pts
        ctx.save()
        ctx.translate(cx, cy)
        ctx.scale(rx, ry)
        g = cairo.RadialGradient(0, 0, 0, 0, 0, 1)
        r, gr, b = rgb(op.fill)
        g.add_color_stop_rgba(0, r, gr, b, op.alpha * p)
        g.add_color_stop_rgba(0.55, r, gr, b, op.alpha * p * 0.6)
        g.add_color_stop_rgba(1, r, gr, b, 0)
        ctx.set_source(g)
        ctx.arc(0, 0, 1, 0, 2 * math.pi)
        ctx.fill()
        ctx.restore()

    @staticmethod
    def _draw_text(ctx, op, p):
        ctx.select_font_face(op.family)
        ctx.set_font_size(op.size)
        full = ctx.text_extents(op.text).x_advance
        x, y = op.pts[0]
        x = x - full / 2 if op.align == "center" else x - full if op.align == "right" else x
        shown = op.text[:int(round(p * len(op.text)))]
        ctx.move_to(x, y)
        ctx.set_source_rgba(*rgb(op.color), op.alpha)
        ctx.show_text(shown)
        return (x + ctx.text_extents(shown).x_advance, y) if p < 1 else None


def _path(ctx, pts, close):
    ctx.move_to(*pts[0])
    for q in pts[1:]:
        ctx.line_to(*q)
    if close:
        ctx.close_path()


def pencil(ctx, x, y):
    """A small pencil whose point sits on the line being drawn."""
    ctx.save()
    ctx.translate(x, y)
    ctx.rotate(-0.75)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    for path, color in (([(0, 0), (22, -9), (22, 9)], "#F2D3A6"), ([(0, 0), (8, -3.3), (8, 3.3)], config.INK),
                        ([(22, -9), (120, -9), (120, 9), (22, 9)], "#F5B83D"),
                        ([(120, -9), (138, -9), (138, 9), (120, 9)], "#E88AA0")):
        ctx.move_to(*path[0])
        for q in path[1:]:
            ctx.line_to(*q)
        ctx.close_path()
        ctx.set_source_rgb(*rgb(color))
        ctx.fill_preserve()
        ctx.set_source_rgb(*rgb(config.INK))
        ctx.set_line_width(2.5)
        ctx.stroke()
    ctx.restore()
