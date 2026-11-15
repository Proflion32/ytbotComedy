"""Turns a plan's panels into video: each scene is one page of the dog's sketchbook, drawn in soft pencil while
he narrates, then the page scrolls down to the next panel like reading a comic.

Screen layout (1080x1920): the title at the top, the current panel in the middle, the narration captions just
under the panel (burned in later), and the bottom of the screen left clear for YouTube's buttons.
"""
import math
import subprocess
import zlib
from pathlib import Path

import cairo
import numpy as np

from . import art, config
from .art import PH, PW, Critter
from .sketch import Drawing, ensure_fonts, fit_text, pencil, rrect, rgb

C = config
PANEL_X, PANEL_Y = (C.WIDTH - PW) // 2, 350
GAP = 70
SLIDE_S = 0.45                 # the scroll from one panel to the next
HEADER_TOP, HEADER_H = 110, 220
CAST = ("dog", "cat")


def min_duration(scene: dict) -> float:
    return 2.2


# ---------------- building a panel ----------------
def _cast(scene: dict, layout: dict) -> dict[str, Critter]:
    present = [w for w in CAST if isinstance(scene.get(w), dict)]
    out = {}
    xs = layout["xs"]
    for who in present:
        if len(present) == 2:
            x = xs[0 if who == "dog" else 1]
            facing = 1 if x < xs[1 if who == "dog" else 0] else -1   # they face each other
            look = {"front": 0.0, "away": -1.0}.get(scene[who].get("look"), 1.0)
        else:
            x = (xs[0] + xs[1]) / 2
            facing, look = 1, {"away": -1.0}.get(scene[who].get("look"), 0.0)
        out[who] = Critter(who, x, layout["ground"], facing, layout.get("scale", 0.88), look)
    return out


def build_panel(scene: dict, seed: int, same_set: bool = False) -> Drawing:
    d = Drawing(seed)
    d.shape(rrect(0, 0, PW, PH, 26), width=8, color=C.INK, wobble=0.8)      # a soft rounded frame
    kind = scene.get("set") if scene.get("set") in art.SETS else "home"
    if kind == "map":
        art.draw_map(d, scene.get("labels") or [])
        return d
    art.backdrop(d, kind)
    layout = art.SETS[kind](d)
    d.split, d.split_share = len(d.ops), (0.12 if same_set else 0.35)   # a repeated place is sketched quickly
    cast = _cast(scene, layout)
    for who in sorted(cast, key=lambda w: scene[w].get("pose") != "flop"):   # whoever is lying down goes behind
        spec, p = scene[who], cast[who]
        art.draw_critter(d, p, spec.get("pose", "stand"), spec.get("arms", "down"), spec.get("expr", "neutral"))
    if layout.get("front"):
        layout["front"](d)
    for who, p in cast.items():
        for extra in (scene[who].get("extra") or [])[:2]:
            if extra in art.EXTRAS:
                art.draw_extra(d, p, extra)
    bubbles = [b for b in (scene.get("bubbles") or []) if b.get("text")][:2]
    # the first line said is the higher one; each bubble sits on its speaker's side so the tails don't cross
    cols = [0 if (cast.get(b.get("who")) or Critter("cat", PW, 0, 1)).x < PW / 2 else 1 for b in bubbles]
    if len(cols) == 2 and cols[0] == cols[1]:
        cols = [0, 1]
    for k, b in enumerate(bubbles):
        art.draw_bubble(d, b["text"], cast.get(b.get("who")), b.get("kind", "speech"), cols[k], len(bubbles), row=k)
    return d


def build_header(text: str) -> Drawing:
    d = Drawing(7)
    size, lines = fit_text(text, C.TITLE_FONT, PW - 40, HEADER_H - 30, size=78, min_size=46, line_gap=1.15)
    from .sketch import _measure
    _measure.select_font_face(C.TITLE_FONT)
    _measure.set_font_size(size)
    total = len(lines) * size * 1.15
    y = HEADER_TOP + (HEADER_H - total) / 2 + size * 0.85
    for line in lines:
        w = _measure.text_extents(line).x_advance
        x0 = C.WIDTH / 2 - w / 2
        d.soft(C.WIDTH / 2, y - size * 0.22, w * 0.62, size * 0.6, C.SUN, 0.55)       # a rub of yellow pencil
        d.text(C.WIDTH / 2, y, line, size, C.TITLE_FONT)
        y += size * 1.15
    return d


# ---------------- frames ----------------
PAD = 30   # room around a panel for lines that run past its border


def _paper(w, h):
    """A sketchbook page: cool paper with plenty of tooth, and the spiral binding along the top."""
    rng = np.random.default_rng(3)
    base = np.array(rgb(C.PAPER)[::-1]) * 255                               # BGR for cairo's byte order
    fibres = np.repeat(rng.normal(0, 1, (h, w // 6 + 1)), 6, axis=1)[:, :w]   # faint horizontal fibres
    grain = rng.normal(0, 5.5, (h, w)) + 2.0 * fibres
    img = np.clip(base + grain[..., None], 0, 255).astype(np.uint8)
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
    buf = np.frombuffer(surf.get_data(), np.uint8).reshape(h, surf.get_stride() // 4, 4)
    buf[:, :w, :3], buf[:, :w, 3] = img, 255
    surf.mark_dirty()
    ctx = cairo.Context(surf)
    for x in np.arange(46, w - 20, 58):                                      # spiral binding
        ctx.arc(x, 52, 9, 0, 2 * math.pi)
        ctx.set_source_rgb(*rgb("#4A463F"))
        ctx.fill()
        ctx.set_line_width(5)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.move_to(x - 2, 52)
        ctx.curve_to(x - 4, 20, x + 14, 6, x + 16, -4)
        ctx.set_source_rgb(*rgb("#9A9893"))
        ctx.stroke()
    return surf


def _tooth(w, h):
    """An alpha mask that knocks tiny gaps out of the graphite and colour, like pencil skipping over the
    paper's texture."""
    rng = np.random.default_rng(11)
    fibres = np.repeat(rng.normal(0, 1, (h, w // 5 + 1)), 5, axis=1)[:, :w]
    speck = rng.random((h, w))
    m = 1.0 - 0.16 * np.clip(fibres, 0, None) - 0.45 * (speck > 0.9) - 0.25 * (speck > 0.75)
    surf = cairo.ImageSurface(cairo.FORMAT_A8, w, h)
    stride = surf.get_stride()
    np.frombuffer(surf.get_data(), np.uint8).reshape(h, stride)[:, :w] = np.clip(m * 255, 70, 255).astype(np.uint8)
    surf.mark_dirty()
    return surf


_CACHE = {}


def _assets():
    if not _CACHE:
        ensure_fonts()
        _CACHE["paper"] = _paper(C.WIDTH, C.HEIGHT)
        _CACHE["tooth"] = _tooth(PW + 2 * PAD, PH + 2 * PAD)
    return _CACHE


def _layer(d: Drawing, t: float, phase: int, surf=None):
    """The panel drawn on its own transparent sheet (so the paper's tooth can be applied to it)."""
    if surf is None:
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, PW + 2 * PAD, PH + 2 * PAD)
    ctx = cairo.Context(surf)
    ctx.set_operator(cairo.OPERATOR_CLEAR)
    ctx.paint()
    ctx.set_operator(cairo.OPERATOR_OVER)
    ctx.translate(PAD, PAD)
    tip = d.draw(ctx, t, phase)
    return surf, tip


def _toothed(surf):
    """Bakes the paper tooth into a finished layer."""
    out = cairo.ImageSurface(cairo.FORMAT_ARGB32, surf.get_width(), surf.get_height())
    ctx = cairo.Context(out)
    ctx.set_source_surface(surf, 0, 0)
    ctx.mask_surface(_assets()["tooth"], 0, 0)
    return out


def _put(ctx, surf, y, toothed=True):
    ctx.set_source_surface(surf, PANEL_X - PAD, y - PAD)
    if toothed:
        ctx.paint()
    else:
        ctx.mask_surface(_assets()["tooth"], PANEL_X - PAD, y - PAD)


def _snapshot_header(d: Drawing):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, C.WIDTH, HEADER_TOP + HEADER_H)
    d.draw(cairo.Context(surf), 99, 0)
    return surf


def _ease(x):
    x = min(max(x, 0.0), 1.0)
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


class _Speaker:
    """Where a bubble's tail points when the picture was generated: we only know the dog was asked to be on the
    left and the cat on the right, so the tail is short and points down on that side."""
    def __init__(self, who):
        self.x = PW * (0.3 if who == "dog" else 0.7)
        self.head_top = 9999

    def head_point(self):
        return self.x, 0


def build_overlay(scene: dict, seed: int) -> Drawing:
    """What the bot adds on top of a generated picture: the crayon frame and the speech bubbles."""
    d = Drawing(seed)
    d.shape(rrect(0, ART_Y, PW, PW, 26), width=8, color=C.INK, wobble=0.8)
    d.split, d.split_share = len(d.ops), 0.25
    bubbles = [b for b in (scene.get("bubbles") or []) if b.get("text")][:2]
    cols = [0 if b.get("who") == "dog" else 1 for b in bubbles]
    if len(cols) == 2 and cols[0] == cols[1]:
        cols = [0, 1]
    for k, b in enumerate(bubbles):
        art.draw_bubble(d, b["text"], _Speaker(b.get("who")), b.get("kind", "speech"), cols[k], len(bubbles),
                        top=ART_Y + 26, row=k)
    return d


ART_Y = (PH - PW) // 2          # generated pictures are square; centred in the panel space
COLOUR_IN_S = 1.0               # how long the crayon takes to colour a generated picture in


class _DrawnPanel:
    """A panel drawn in code, stroke by stroke."""
    def __init__(self, scene, seed, same, reveal, start):
        self.d = build_panel(scene, seed, same).finish(reveal, start)
        self.duration, self._done, self._live = self.d.duration, {}, None

    def frame(self, t, phase):
        """Returns (layer, pencil tip or None, whether the paper tooth is already baked in)."""
        if t >= self.duration:
            if phase not in self._done:
                self._done[phase] = _toothed(_layer(self.d, 99, phase)[0])
            return self._done[phase], None, True
        self._live, tip = _layer(self.d, t, phase, self._live)
        return self._live, tip, False


class _GeneratedPanel:
    """A generated picture, coloured in by a crayon scribbling across it, then framed and given its bubbles."""
    def __init__(self, scene, path, seed, reveal, start):
        from PIL import Image
        im = Image.open(path).convert("RGB").resize((PW, PW))
        raw = np.asarray(im)[:, :, ::-1]                                  # BGR for cairo
        self.pic = cairo.ImageSurface(cairo.FORMAT_RGB24, PW, PW)
        np.frombuffer(self.pic.get_data(), np.uint8).reshape(PW, self.pic.get_stride() // 4, 4)[:, :, :3] = raw
        self.pic.mark_dirty()
        self.start = start
        self.over = build_overlay(scene, seed).finish(max(reveal - 0.4, 0.6), start + COLOUR_IN_S * 0.7)
        self.duration = max(self.over.duration, start + COLOUR_IN_S)
        rows = np.arange(70, PW + 140, 150)                               # the scribble: wide zigzag strokes
        zig = [(-80 if k % 2 == 0 else PW + 80, y) for k, y in enumerate(rows)]
        from .sketch import resample
        self.path = resample([(-80, -40)] + zig, 24)
        self._done, self._live = {}, None

    def _draw(self, t, phase, surf=None):
        if surf is None:
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, PW + 2 * PAD, PH + 2 * PAD)
        ctx = cairo.Context(surf)
        ctx.set_operator(cairo.OPERATOR_CLEAR)
        ctx.paint()
        ctx.set_operator(cairo.OPERATOR_OVER)
        ctx.translate(PAD, PAD)
        q = min(max((t - self.start) / COLOUR_IN_S, 0.0), 1.0)
        tip = None
        if q > 0:
            ctx.save()
            _rounded(ctx, 0, ART_Y, PW, PW, 26)
            ctx.clip()
            if q >= 1:
                ctx.set_source_surface(self.pic, 0, ART_Y)
                ctx.paint()
            else:
                k = max(int(q * len(self.path)), 2)
                ctx.push_group()
                ctx.set_line_cap(cairo.LINE_CAP_ROUND)
                ctx.set_line_join(cairo.LINE_JOIN_ROUND)
                ctx.set_line_width(215)
                ctx.move_to(self.path[0][0], self.path[0][1] + ART_Y)
                for px, py in self.path[1:k]:
                    ctx.line_to(px, py + ART_Y)
                ctx.stroke()
                mask = ctx.pop_group()
                ctx.set_source_surface(self.pic, 0, ART_Y)
                ctx.mask(mask)
                tx, ty = self.path[k - 1]
                tip = (min(max(tx, 20), PW - 20), min(ty + ART_Y, ART_Y + PW - 10))
            ctx.restore()
        tip = self.over.draw(ctx, t, phase) or tip
        return surf, tip

    def frame(self, t, phase):
        if t >= self.duration:
            if phase not in self._done:
                self._done[phase] = self._draw(99, phase)[0]
            return self._done[phase], None, True
        self._live, tip = self._draw(t, phase, self._live)
        return self._live, tip, True


def _rounded(ctx, x, y, w, h, r):
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    ctx.close_path()


def _panel(plan, i, seed, reveal, start):
    scenes = plan["scenes"]
    pictures = plan.get("art") or []
    if i < len(pictures) and pictures[i]:
        return _GeneratedPanel(scenes[i], pictures[i], seed + i, reveal, start)
    same = i > 0 and scenes[i - 1].get("set") == scenes[i].get("set")
    return _DrawnPanel(scenes[i], seed + i, same, reveal, start)


def render(plan: dict, i: int, dur: float, out_dir: Path) -> Path:
    """Renders scene i as its own mp4 of exactly `dur` seconds (no audio)."""
    paper = _assets()["paper"]
    seed = zlib.crc32(plan.get("title", "").encode()) % 997
    reveal = min(max(0.3 * dur, 1.1), 1.8)
    start = SLIDE_S * 0.4 if i else 0.25
    panel = _panel(plan, i, seed, reveal, start)
    prev = _panel(plan, i - 1, seed, 1, 0).frame(99, 0)[0] if i else None
    header = build_header(plan.get("header") or plan.get("title", "")).finish(0.9 if i == 0 else 0.01, 0)
    header_done = _snapshot_header(header)

    n = int(round(dur * C.FPS))
    tmp = out_dir / f"scene_{i:02d}.part.mp4"
    final = out_dir / f"scene_{i:02d}.mp4"
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra",
                           "-s", f"{C.WIDTH}x{C.HEIGHT}", "-r", str(C.FPS), "-i", "-", "-c:v", "libx264",
                           "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(tmp)],
                          stdin=subprocess.PIPE)
    frame = cairo.ImageSurface(cairo.FORMAT_RGB24, C.WIDTH, C.HEIGHT)
    ctx = cairo.Context(frame)
    for k in range(n):
        t = k / C.FPS
        phase = (k // 4) % 3
        ctx.set_source_surface(paper, 0, 0)
        ctx.paint()
        e = _ease(t / SLIDE_S) if i else 1.0
        y_cur = PANEL_Y + (1 - e) * (PH + GAP)
        if prev is not None and e < 1:
            _put(ctx, prev, PANEL_Y - e * (PH + GAP))
        layer, tip, baked = panel.frame(t, phase)
        _put(ctx, layer, y_cur, toothed=baked)
        # the header sits on its own strip of paper, above the scrolling page
        ctx.save()
        ctx.rectangle(0, 0, C.WIDTH, HEADER_TOP + HEADER_H + 10)
        ctx.clip()
        ctx.set_source_surface(paper, 0, 0)
        ctx.paint()
        ctx.restore()
        if t >= header.duration:
            ctx.set_source_surface(header_done, 0, 0)
            ctx.paint()
        else:
            htip = header.draw(ctx, t, 0)
            if htip:
                pencil(ctx, *htip)
        if tip is not None and not (i == 0 and t < header.duration):
            pencil(ctx, PANEL_X + tip[0], y_cur + tip[1])
        frame.flush()
        ff.stdin.write(bytes(frame.get_data()))
    ff.stdin.close()
    if ff.wait() != 0:
        raise RuntimeError(f"ffmpeg failed rendering scene {i}")
    tmp.replace(final)
    return final


def still(plan: dict, i: int, t: float, path: Path) -> None:
    """One frame of scene i at time t, as a PNG (for checking a layout without a render)."""
    paper = _assets()["paper"]
    seed = zlib.crc32(plan.get("title", "").encode()) % 997
    panel = build_panel(plan["scenes"][i], seed + i).finish(2.0, 0)
    header = build_header(plan.get("header") or plan.get("title", "")).finish(0.9, 0)
    frame = cairo.ImageSurface(cairo.FORMAT_RGB24, C.WIDTH, C.HEIGHT)
    ctx = cairo.Context(frame)
    ctx.set_source_surface(paper, 0, 0)
    ctx.paint()
    layer, tip = _layer(panel, t, 0)
    _put(ctx, layer, PANEL_Y, toothed=False)
    if tip:
        pencil(ctx, PANEL_X + tip[0], PANEL_Y + tip[1])
    header.draw(ctx, 99, 0)
    frame.write_to_png(str(path))
