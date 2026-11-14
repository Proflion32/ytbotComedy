"""The cast, their faces and poses, the places they go, props and speech bubbles, in a soft, chubby pencil style.

Panel coordinates: PW x PH pixels, origin top-left. Characters are built in their own local coordinates
(origin at the feet, x toward the way they face, y down) and placed with a scale and a facing.

The dog (the narrator): round, floppy dark ears, an eye patch, a red neckerchief. Adventurous.
The cat: grey with a white face and belly, a bent ear, scruffy tufts, crooked whiskers. Chaotic and untidy.
(Original designs.)
"""
import math

import numpy as np

from . import config
from .sketch import Drawing, bezier, blob, capsule, chain, ellipse, fit_text, merge, rrect, _measure

C = config
PW, PH = 960, 1000
GROUND = 860
HEAD_Y, HEAD_RX, HEAD_RY = -250, 150, 126
EYE_Y, EYE_DX = -258, 60
LW = 8.0                       # the main pencil line

EXPRESSIONS = {
    #              eyes       brows      mouth      blush
    "neutral":    ("dot",     None,      "w",       True),
    "happy":      ("happy",   None,      "open",    True),
    "excited":    ("sparkle", None,      "open",    True),
    "proud":      ("happy",   None,      "w",       True),
    "determined": ("dot",     "angry",   "w",       False),
    "mischief":   ("flat",    "skeptic", "smirk",   True),
    "annoyed":    ("flat",    "cross",   "flat",    False),
    "shocked":    ("wide",    "high",    "o",       False),
    "sad":        ("dot",     "sad",     "frown",   False),
    "crying":     ("teary",   "sad",     "wail",    True),
    "sleepy":     ("closed",  None,      "small_o", True),
    "nervous":    ("dot",     "sad",     "wavy",    False),
    "dizzy":      ("cross",   None,      "wavy",    False),
}

# what the paws are doing. Two-pawed props are held in front; one-pawed props are carried at the side.
PAWS = {"down": ((-112, -78), (112, -78)), "up": ((-150, -232), (150, -232)),
        "point": ((-112, -78), (160, -160)), "wave": ((-112, -78), (165, -262)),
        "facepalm": ((-112, -78), (62, -262)), "crossed": ((28, -118), (-28, -128))}
HELD = ["map", "snack", "camera", "yarn"]                       # both paws, in front
CARRIED = ["flashlight", "rod", "umbrella", "marshmallow", "flower", "flag"]   # one paw, at the side
ARMS = list(PAWS) + HELD + CARRIED
POSES = ["stand", "flop"]
EXTRAS = ["sweat", "anger", "zzz", "question", "exclaim", "heart", "sparkle", "music", "dust"]
LOOKS = ["auto", "front", "away"]


class Critter:
    def __init__(self, who: str, x: float, ground: float, facing: int, scale: float = 1.0, look: float = 1.0):
        self.who, self.x, self.ground, self.f, self.s, self.look = who, x, ground, facing, scale, look
        self.flop = False

    def P(self, pts):
        p = np.atleast_2d(np.asarray(pts, float))
        return np.column_stack([self.x + self.f * self.s * p[:, 0], self.ground + self.s * p[:, 1]])

    @property
    def head(self):
        """Head centre in local coordinates (it moves when lying down)."""
        return (95, -112) if self.flop else (0, HEAD_Y)

    def head_point(self, dx=0.0, dy=0.0):
        hx, hy = self.head
        return self.P([(hx + dx, hy + dy)])[0]

    @property
    def head_top(self):
        return self.ground + self.s * (self.head[1] - HEAD_RY - (40 if self.who == "cat" else 10))


# ---------------- the cast ----------------
FRONT_ARMS = ("crossed", "facepalm")     # paws that rest on the body or face are drawn over it


def draw_critter(d: Drawing, p: Critter, pose="stand", arms="down", expr="neutral"):
    """Body, legs, tail and arms are merged into one silhouette and drawn as a single line, so the character
    reads as one soft shape rather than an assembly of parts."""
    arms = arms if arms in ARMS else "down"
    expr = expr if expr in EXPRESSIONS else "neutral"
    p.flop = pose == "flop"
    w = LW * p.s
    cat = p.who == "cat"
    coat = C.CAT_COAT if cat else C.PAPER
    P = p.P
    if p.flop:
        d.soft(*P([(-20, 0)])[0], 300 * p.s, 30 * p.s, C.G_DARK, 0.3)
        paws = [blob(150, -16, 44, 22, 0.3), blob(40, -16, 44, 22, 0.3)]
        parts, white = [blob(-55, -78, 185, 82, 0.3)] + paws, list(paws)
        if cat:
            tail, tip = _cat_tail((-222, -62))
            parts.append(tail)
            white.append(tip)
        else:
            d.shape(P(capsule((-222, -70), (-262, -116), 15)), fill=C.DOG_EAR, width=w)
        d.shape(P(merge(*parts)), fill=coat, width=w, inner=[(P(q), C.PAPER) for q in white] if cat else ())
        _head(d, p, expr, w)
        return
    d.soft(*P([(0, 0)])[0], 170 * p.s, 26 * p.s, C.G_DARK, 0.3)        # shadow on the ground
    forward = ("marshmallow", "flashlight")    # these reach toward the other one; the rest stay on the outside
    if arms in HELD:
        back = front = None
    elif arms in forward:
        back, front = (-112, -78), (150, -150)
    elif arms == "umbrella":
        back, front = (-122, -196), (112, -78)
    elif arms in CARRIED:
        back, front = (-150, -150), (112, -78)
    else:
        back, front = PAWS[arms]
    feet = [blob(-54, -14, 42, 22, 0.3), blob(54, -14, 42, 22, 0.3)]
    parts, white = [blob(0, -100, 110, 104, 0.22)] + feet, list(feet) + [blob(0, -84, 62, 74, 0.2)]
    if cat:
        tail, tip = _cat_tail((-98, -70))
        parts.append(tail)
        white.append(tip)
    else:
        d.shape(P(capsule((-90, -70), (-132, -116), 15)), fill=C.DOG_EAR, width=w)      # a short happy stump
    over = []
    for shoulder, hand in (((-86, -150), back), ((86, -150), front)):
        if hand is None:
            continue
        if arms in FRONT_ARMS and (arms == "crossed" or shoulder[0] > 0):
            over.append((shoulder, hand))
        else:
            parts.append(capsule(shoulder, hand, 25))
            white.append(ellipse(hand[0], hand[1], 27, 27))
    if arms in CARRIED and arms not in forward and arms != "umbrella":
        _prop(d, p, arms, back, w, -1)
    d.shape(P(merge(*parts)), fill=coat, width=w, inner=[(P(q), C.PAPER) for q in white] if cat else ())
    _head(d, p, expr, w)
    if not cat:
        _scarf(d, p, w)
    if arms in forward:
        _prop(d, p, arms, front, w)
        _mitt(d, p, front, w)
    if arms == "umbrella":
        _umbrella(d, p, back, w)
        _mitt(d, p, back, w)
    for shoulder, hand in over:
        _front_arm(d, p, shoulder, hand, w, coat)
    if arms in HELD:
        _prop(d, p, arms, (0, -112), w)
        for x in (-46, 46):
            d.shape(P(ellipse(x, -100, 24, 22)), fill=C.PAPER, width=w)


def _mitt(d, p, hand, w):
    """The paw again, on top of whatever it's holding."""
    d.shape(p.P(ellipse(hand[0], hand[1], 25, 24)), fill=C.PAPER, width=w)


def _front_arm(d, p, shoulder, hand, w, coat):
    """An arm lying over the body or face: shaded in, with a line only round the paw end so it grows out of
    the body instead of sitting on it like a sticker."""
    s0, h = np.asarray(shoulder, float), np.asarray(hand, float)
    a = math.atan2(h[1] - s0[1], h[0] - s0[0])
    n = np.array([-math.sin(a), math.cos(a)]) * 25
    start = s0 + 0.45 * (h - s0)
    d.wash(p.P(capsule(shoulder, hand, 25)), coat, cover=True)
    if coat != C.PAPER:
        d.wash(p.P(ellipse(h[0], h[1], 25, 25)), C.PAPER)
    d.line(p.P(chain([start - n], ellipse(h[0], h[1], 25, 25, a - math.pi / 2, a + math.pi / 2, 14), [start + n])),
           w)


def _cat_tail(at):
    """Long, curled, white at the tip. Returns (tail outline, tip marking)."""
    x, y = at
    tail = chain(bezier((x + 30, y + 30), (x - 104, y + 34), (x - 100, y - 76), (x - 44, y - 122), n=30),
                 bezier((x - 44, y - 122), (x - 4, y - 150), (x + 8, y - 100), (x - 22, y - 92), n=14),
                 bezier((x - 22, y - 92), (x - 58, y - 66), (x - 52, y - 10), (x + 30, y - 20), n=24))
    return tail, ellipse(x - 20, y - 122, 34, 30)


def _scarf(d, p, w):
    """A red neckerchief tied at the side: band, knot and two tails."""
    band = chain(bezier((-94, -170), (0, -128), (94, -170)), bezier((100, -140), (0, -96), (-100, -140)))
    tails = [[(64, -136), (128, -150), (120, -108)], [(60, -128), (112, -84), (72, -78)]]
    d.shape(p.P(merge(band, *tails, soften=4)), fill=C.SCARF, width=w)
    d.shape(p.P(ellipse(64, -130, 17, 15)), fill=C.SCARF, width=w * 0.8)


def _head(d, p, expr, w):
    hx, hy = p.head
    lx = 16 * p.look
    eyes, brows, mouth, blush = EXPRESSIONS[expr]
    P = p.P
    head = blob(hx, hy, HEAD_RX, HEAD_RY, 0.08)
    if p.who == "cat":
        left_ear = chain([(hx - 136, hy - 40)], bezier((hx - 138, hy - 120), (hx - 128, hy - 176), (hx - 104, hy - 160), n=10),
                         [(hx - 40, hy - 112)])
        # the other ear is folded over at the tip; she has never noticed
        right_ear = [(hx + 40, hy - 112), (hx + 96, hy - 156), (hx + 138, hy - 132), (hx + 140, hy - 96),
                     (hx + 136, hy - 40)]
        tufts = [[(hx - 24, hy - 116), (hx - 16, hy - 152), (hx, hy - 120)],
                 [(hx - 4, hy - 118), (hx + 12, hy - 146), (hx + 22, hy - 116)]]
        fluff = [[(hx - 138, hy + 14), (hx - 172, hy + 30), (hx - 140, hy + 44)],       # scruffy cheeks
                 [(hx - 134, hy + 40), (hx - 162, hy + 62), (hx - 124, hy + 68)],
                 [(hx + 138, hy + 22), (hx + 170, hy + 44), (hx + 132, hy + 56)]]
        inner = [([(hx - 118, hy - 84), (hx - 116, hy - 138), (hx - 72, hy - 108)], C.BLUSH),
                 ([(hx + 72, hy - 108), (hx + 104, hy - 134), (hx + 120, hy - 84)], C.BLUSH),
                 (ellipse(hx + lx * 1.3, hy + 48, 50, 32), C.PAPER)]                     # white muzzle
        d.shape(P(merge(head, left_ear, right_ear, *tufts, *fluff, soften=5)), fill=C.CAT_COAT, width=w,
                inner=[(P(q), f) for q, f in inner])
        d.line(P([(hx + 96, hy - 154), (hx + 126, hy - 110)]), w * 0.6, color=C.G_DARK)   # the fold in the ear
        for k in (-1, 0, 1):   # soft tabby marks
            d.line(P([(hx + lx + k * 26, hy - 96 + abs(k) * 6), (hx + lx + k * 24, hy - 72 + abs(k) * 4)]),
                   w * 0.7, color=C.G_DARK)
        leaf = chain(bezier((hx - 86, hy - 132), (hx - 66, hy - 162), (hx - 40, hy - 150), n=10),
                     bezier((hx - 40, hy - 150), (hx - 62, hy - 126), (hx - 86, hy - 132), n=10))
        d.shape(P(leaf), fill=C.LEAF, width=w * 0.6)                                       # a leaf she picked up
        for x0, bend, tipx, tipy in ((-8, -30, -30, -176), (6, 10, 14, -186), (18, 46, 50, -170)):   # stray hairs
            d.line(P(bezier((hx + x0, hy - 130), (hx + bend, hy - 156), (hx + tipx, hy + tipy))), w * 0.5)
        for side in (-1, 1):                                                               # whiskers
            d.line(P([(hx + lx + side * 150, hy + 34), (hx + lx + side * 206, hy + 22)]), w * 0.5)
            d.line(P([(hx + lx + side * 148, hy + 54), (hx + lx + side * 200, hy + 62)]), w * 0.5)
    else:
        d.shape(P(head), fill=C.PAPER, width=w,
                inner=[(P(ellipse(hx + EYE_DX + lx, hy - 12, 56, 62)), C.DOG_PATCH)])        # eye patch
        for side in (-1, 1):   # floppy ears
            ear = chain(bezier((hx + side * 78, hy - 112), (hx + side * 150, hy - 132), (hx + side * 176, hy - 50), n=14),
                        bezier((hx + side * 176, hy - 50), (hx + side * 196, hy + 40), (hx + side * 150, hy + 52), n=14),
                        bezier((hx + side * 150, hy + 52), (hx + side * 108, hy + 40), (hx + side * 120, hy - 60), n=14))
            d.shape(P(ear), fill=C.DOG_EAR, width=w)
    if blush:
        for side in (-1, 1):
            d.soft(*P([(hx + side * 104 + lx * 0.6, hy + 36)])[0], 34 * p.s, 22 * p.s, C.BLUSH, 0.85)
    _eyes(d, p, eyes, lx, w)
    if brows:
        _brows(d, p, brows, lx, w)
    _muzzle(d, p, mouth, lx, w)


def _eye_pos(p, lx):
    hx, hy = p.head
    return [(hx - EYE_DX + lx, hy - 8), (hx + EYE_DX + lx, hy - 8)]


def _eyes(d, p, kind, lx, w):
    cat = p.who == "cat"
    m = 1.2 if cat else 1.0                       # the cat's eyes are a little bigger
    skin = C.CAT_COAT if cat else C.PAPER
    for i, (ex, ey) in enumerate(_eye_pos(p, lx)):
        if kind in ("dot", "teary", "flat"):
            d.shape(p.P(ellipse(ex, ey, 13 * m, 17 * m)), fill=C.INK, width=w * 0.5)
            d.wash(p.P(ellipse(ex - 4 * m, ey - 6 * m, 4.8 * m, 5.4 * m)), C.PAPER)
            if kind == "flat":   # heavy eyelid
                d.wash(p.P([(ex - 22 * m, ey - 24 * m), (ex + 22 * m, ey - 24 * m), (ex + 22 * m, ey - 5),
                            (ex - 22 * m, ey - 5)]), skin, cover=True)
                d.line(p.P([(ex - 16 * m, ey - 5), (ex + 16 * m, ey - 5)]), w * 0.85)
            if kind == "teary":
                d.shape(p.P(blob(ex + 2, ey + 36 * m, 11, 15, 0.0)), fill=C.WATER, width=w * 0.5)
        elif kind == "happy":
            d.line(p.P(ellipse(ex, ey + 8, 19 * m, 17 * m, math.pi * 1.12, math.pi * 1.88, 16)), w)
        elif kind == "closed":
            d.line(p.P(ellipse(ex, ey - 6, 19 * m, 13 * m, math.pi * 0.12, math.pi * 0.88, 16)), w)
        elif kind == "sparkle":
            d.shape(p.P(ellipse(ex, ey, 24 * m, 26 * m)), fill=C.INK, width=w * 0.5)
            d.wash(p.P(ellipse(ex - 8 * m, ey - 9 * m, 8.5 * m, 9 * m)), C.PAPER)
            d.wash(p.P(ellipse(ex + 9 * m, ey + 9 * m, 4.5 * m, 4.5 * m)), C.PAPER)
        elif kind == "wide":
            d.shape(p.P(ellipse(ex, ey, 24 * m, 26 * m)), fill=C.PAPER, width=w * 0.8)
            d.wash(p.P(ellipse(ex + lx * 0.2, ey, 7 * m, 8 * m)), C.INK)
        elif kind == "cross":
            for a, b in (((-14, -14), (14, 14)), ((-14, 14), (14, -14))):
                d.line(p.P([(ex + a[0] * m, ey + a[1] * m), (ex + b[0] * m, ey + b[1] * m)]), w * 0.9)


def _brows(d, p, kind, lx, w):
    for side, (ex, ey) in zip((-1, 1), _eye_pos(p, lx)):
        by = ey - 40
        inner, outer = ex - side * 18, ex + side * 18
        if kind == "skeptic":
            y_in, y_out = (-10, -8) if side == 1 else (8, 2)
        else:
            y_in, y_out = {"high": (-16, -14), "angry": (14, -8), "cross": (9, -3), "sad": (-12, 6)}[kind]
        d.line(p.P([(inner, by + y_in), (outer, by + y_out)]), w * 0.9)


def _muzzle(d, p, kind, lx, w):
    hx, hy = p.head
    nx, ny = hx + lx * 1.3, hy + 26
    if p.who == "dog":
        d.shape(p.P(blob(nx, ny, 21, 15, 0.1)), fill=C.INK, width=w * 0.5)
    else:
        d.shape(p.P([(nx - 11, ny - 5), (nx + 11, ny - 5), (nx, ny + 8)]), fill=C.BLUSH, width=w * 0.5)
    my = ny + (20 if p.who == "dog" else 12)
    thin = w * 0.75
    if kind == "w":
        d.line(p.P(chain(bezier((nx - 26, my + 2), (nx - 14, my + 20), (nx, my + 2), n=10),
                         bezier((nx, my + 2), (nx + 14, my + 20), (nx + 26, my + 2), n=10))), thin)
    elif kind == "smirk":
        d.line(p.P(chain(bezier((nx - 22, my + 6), (nx - 10, my + 18), (nx, my + 4), n=10),
                         bezier((nx, my + 4), (nx + 18, my + 16), (nx + 34, my - 8), n=10))), thin)
    elif kind in ("open", "wail"):
        hgt = 34 if kind == "open" else 44
        d.shape(p.P(chain([(nx - 24, my + 2), (nx + 24, my + 2)],
                          bezier((nx + 24, my + 2), (nx, my + 2 * hgt), (nx - 24, my + 2)))), fill=C.G_DARK,
                width=thin)
        d.wash(p.P(ellipse(nx, my + hgt * 0.62, 12, 8)), C.BLUSH)
    elif kind == "flat":
        d.line(p.P([(nx - 20, my + 10), (nx + 20, my + 10)]), thin)
    elif kind == "frown":
        d.line(p.P(bezier((nx - 22, my + 18), (nx, my + 2), (nx + 22, my + 18))), thin)
    elif kind == "o":
        d.shape(p.P(ellipse(nx, my + 18, 13, 17)), fill=C.G_DARK, width=thin)
    elif kind == "small_o":
        d.shape(p.P(ellipse(nx, my + 12, 7, 8)), fill=C.G_DARK, width=thin * 0.8)
    elif kind == "wavy":
        x = np.linspace(nx - 24, nx + 24, 20)
        d.line(p.P(np.column_stack([x, my + 10 + 5 * np.sin((x - nx) / 5.0)])), thin)


class _Mirrored:
    """A view of a character whose props are flipped left-to-right about x (for the back paw)."""
    def __init__(self, p, x):
        self._p, self._x, self.s = p, x, p.s

    def P(self, pts):
        q = np.atleast_2d(np.asarray(pts, float)).copy()
        q[:, 0] = 2 * self._x - q[:, 0]
        return self._p.P(q)


def _umbrella(d, p, hand, w):
    """Held up and over their own head."""
    x, y = hand
    d.line(p.P([(x, y + 30), (x + 70, -440)]), w * 0.9)
    cx, cy = 20, -430
    canopy = chain(ellipse(cx, cy, 200, 110, math.pi, 2 * math.pi, 40),
                   *[bezier((cx + 200 - k * 100, cy), (cx + 150 - k * 100, cy - 26), (cx + 100 - k * 100, cy), n=8)
                     for k in range(4)])
    d.shape(p.P(canopy), fill=C.SCARF, width=w)


def _prop(d, p, prop, at, w, side=1):
    x, y = at
    if side < 0:
        p = _Mirrored(p, x)
    if prop == "map":
        d.shape(p.P([(-84, -196), (84, -204), (88, -92), (-86, -84)]), fill=C.PARCHMENT, width=w)
        d.line(p.P(bezier((-52, -118), (-10, -176), (40, -128))), w * 0.5, color=C.G_DARK)
        for a, b in (((30, -170), (54, -146)), ((30, -146), (54, -170))):
            d.line(p.P([a, b]), w * 0.7, color=C.SCARF)
    elif prop == "snack":
        d.shape(p.P(ellipse(0, -138, 52, 46)), fill=C.PARCHMENT, width=w)
        for cx, cy in ((-18, -150), (16, -160), (6, -124), (-24, -122), (26, -132)):
            d.wash(p.P(ellipse(cx, cy, 7, 6)), C.G_DARK)
        d.wash(p.P(ellipse(44, -168, 20, 18)), C.PAPER)   # a bite already missing
    elif prop == "camera":
        d.shape(p.P(rrect(-58, -176, 116, 78, 14)), fill=C.G_MID, width=w)
        d.shape(p.P(ellipse(0, -136, 26, 26)), fill=C.PAPER, width=w)
        d.shape(p.P(rrect(-40, -192, 34, 18, 5)), fill=C.G_DARK, width=w * 0.7)
    elif prop == "yarn":
        d.shape(p.P(ellipse(0, -140, 48, 46)), fill=C.SCARF, width=w)
        for k in (-1, 0, 1):
            d.line(p.P(bezier((-38, -140 + k * 20), (0, -168 + k * 20), (38, -140 + k * 20))), w * 0.5)
        d.line(p.P(bezier((40, -120), (90, -70), (60, -30), (110, -10))), w * 0.6, color=C.SCARF)
    elif prop == "flashlight":
        d.wash(p.P([(x + 38, y - 18), (x + 250, y - 110), (x + 250, y + 60), (x + 38, y + 14)]), C.SUN, 0.5)
        d.shape(p.P(rrect(x - 30, y - 15, 62, 30, 8)), fill=C.G_DARK, width=w)
        d.shape(p.P([(x + 30, y - 20), (x + 52, y - 28), (x + 52, y + 26), (x + 30, y + 18)]), fill=C.G_LIGHT, width=w)
    elif prop == "rod":
        d.line(p.P(bezier((x - 14, y + 30), (x + 20, y - 130), (x + 96, y - 200))), w * 0.9)
        d.line(p.P(bezier((x + 96, y - 200), (x + 124, y - 120), (x + 112, y - 30))), w * 0.4, color=C.G_DARK)
        d.shape(p.P(ellipse(x + 112, y - 20, 9, 11)), fill=C.SCARF, width=w * 0.5)
    elif prop == "marshmallow":
        d.line(p.P([(x - 10, y + 20), (x + 120, y - 90)]), w * 0.7)
        d.shape(p.P(rrect(x + 102, y - 118, 44, 38, 12)), fill=C.PAPER, width=w)
    elif prop == "flower":
        d.line(p.P([(x, y + 20), (x + 6, y - 90)]), w * 0.7, color=C.LEAF)
        for a in np.linspace(0, 2 * math.pi, 6)[:-1]:
            d.shape(p.P(ellipse(x + 6 + 24 * math.cos(a), y - 104 + 24 * math.sin(a), 16, 16)), fill=C.BLUSH,
                    width=w * 0.6)
        d.shape(p.P(ellipse(x + 6, y - 104, 12, 12)), fill=C.SUN, width=w * 0.6)
    elif prop == "flag":
        d.line(p.P([(x, y + 30), (x, y - 200)]), w * 0.9)
        d.shape(p.P([(x, y - 200), (x + 110, y - 168), (x, y - 132)]), fill=C.SCARF, width=w)


def _heart(x, y, r):
    t = np.linspace(0, 2 * math.pi, 50)
    hx = 16 * np.sin(t) ** 3
    hy = -(13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t))
    return np.column_stack([x + hx * r / 16, y + hy * r / 16])


# ---------------- reaction marks around a head ----------------
def draw_extra(d: Drawing, p: Critter, kind: str):
    s, f = p.s, p.f
    hx, hy = p.head_point()
    rx, ry = HEAD_RX * s, HEAD_RY * s
    away = -f
    w = LW * s * 0.8
    if kind == "sweat":
        x, y = hx + away * (rx - 6), hy - ry * 0.7
        d.shape(chain(bezier((x, y - 40 * s), (x + 26 * s, y + 4 * s), (x, y + 16 * s)),
                      bezier((x, y + 16 * s), (x - 26 * s, y + 4 * s), (x, y - 40 * s))), fill=C.WATER, width=w)
    elif kind == "anger":
        x, y = hx + away * rx * 0.72, hy - ry * 0.95
        for a in range(4):
            ang = a * math.pi / 2 + math.pi / 4
            cx, cy = x + 17 * s * math.cos(ang), y + 17 * s * math.sin(ang)
            d.line(ellipse(cx, cy, 14 * s, 14 * s, ang + math.pi * 0.6, ang + math.pi * 1.4, 10), w * 1.1,
                   color=C.SCARF)
    elif kind == "zzz":
        for k, size in enumerate((46, 62, 80)):
            d.text(hx + away * (rx * 0.5 + k * 44 * s), hy - ry - 36 * s - k * 54 * s, "Z", size * s, C.TITLE_FONT,
                   C.G_DARK)
    elif kind in ("question", "exclaim"):
        d.text(hx + away * rx * 0.9, hy - ry - 20 * s, "?" if kind == "question" else "!", 120 * s, C.TITLE_FONT,
               C.SCARF if kind == "exclaim" else C.INK)
    elif kind == "heart":
        d.shape(_heart(hx + away * rx * 0.8, hy - ry - 46 * s, 28 * s), fill=C.SCARF, width=w)
    elif kind == "sparkle":
        for dx, dy, r in ((rx + 34, -ry * 0.7, 20), (rx + 6, -ry * 1.25, 13), (-rx - 30, -ry * 0.9, 16)):
            x, y = hx + dx, hy + dy
            star = [(x, y - r * 1.5), (x + r * 0.32, y - r * 0.32), (x + r * 1.5, y), (x + r * 0.32, y + r * 0.32),
                    (x, y + r * 1.5), (x - r * 0.32, y + r * 0.32), (x - r * 1.5, y), (x - r * 0.32, y - r * 0.32)]
            d.shape(np.array(star) * 1.0, fill=C.SUN, width=w * 0.7)
    elif kind == "music":
        x, y = hx + away * (rx + 40 * s), hy - ry * 0.8
        d.shape(ellipse(x, y, 15 * s, 11 * s, rot=-0.4), fill=C.INK, width=w * 0.6)
        d.line([(x + 13 * s, y - 2 * s), (x + 13 * s, y - 66 * s), (x + 40 * s, y - 52 * s)], w)
    elif kind == "dust":   # the cloud of chaos kicked up around the feet
        gx, gy = p.P([(0, 0)])[0]
        for dx, dy, r in ((-150, -28, 44), (-205, -52, 30), (150, -24, 40), (200, -56, 26), (-110, -70, 22)):
            d.shape(blob(gx + dx * s, gy + dy * s, r * s, r * 0.8 * s, 0.1), fill=C.G_LIGHT, width=w * 0.7,
                    color=C.G_DARK)
        for dx, dy in ((-250, -110), (238, -118), (-170, -128)):
            d.line([(gx + dx * s, gy + dy * s), (gx + (dx * 1.08) * s, gy + (dy - 22) * s)], w * 0.7)


# ---------------- speech and thought bubbles ----------------
def draw_bubble(d: Drawing, text: str, speaker: Critter | None, kind: str = "speech", slot: int = 0, n_slots: int = 1,
                top: float = 36, row: int = 0):
    """A bubble across the top of the panel, its tail pointing at the speaker's head."""
    max_w = 410 if n_slots > 1 else 640
    size, lines = fit_text(text, C.FONT, max_w - 50, 190, size=58, min_size=34)
    _measure.select_font_face(C.FONT)
    _measure.set_font_size(size)
    tw = max(_measure.text_extents(l).x_advance for l in lines)
    bw, bh = tw + 76, len(lines) * size * 1.12 + 48
    sx = speaker.x if speaker else PW / 2
    cx = PW * (0.27 if slot == 0 else 0.73) if n_slots > 1 else sx
    cx = min(max(cx, bw / 2 + 26), PW - bw / 2 - 26)
    y0 = top + row * 46
    cy = y0 + bh / 2
    if speaker is not None:
        hx, _ = speaker.head_point()
        tip_y = min(speaker.head_top - 14, y0 + bh + 110)
        if kind == "thought":
            for k, r in enumerate((17, 11)):
                t = (k + 1) / 3
                d.shape(ellipse(cx + (hx - cx) * t * 0.9, y0 + bh + (tip_y - y0 - bh) * t, r, r), fill=C.PAPER,
                        width=LW * 0.7)
        else:
            base = min(max(hx, cx - bw / 2 + 56), cx + bw / 2 - 56)
            d.shape([(base - 34, cy), (base + 34, cy), (base + (hx - base) * 0.5, tip_y)], fill=C.PAPER, width=LW * 0.85)
    if kind == "thought":   # a cloud: puffs around the edge, then a clean middle that hides their inner lines
        rx, ry = bw / 2 + 4, bh / 2 + 6
        n = max(int((rx + ry) / 34), 8)
        for a in np.linspace(0, 2 * math.pi, n, endpoint=False):
            d.shape(ellipse(cx + rx * math.cos(a), cy + ry * math.sin(a), 40, 34), fill=C.PAPER, width=LW * 0.8)
        d.wash(ellipse(cx, cy, rx + 2, ry + 2), C.PAPER)
    else:
        d.shape(rrect(cx - bw / 2, y0, bw, bh, 40), fill=C.PAPER, width=LW * 0.85)
    for k, line in enumerate(lines):
        d.text(cx, y0 + 24 + size * 0.86 + k * size * 1.12, line, size)
    return y0 + bh


# ---------------- places ----------------
BACKDROPS = {   # place: (sky or wall colour, ground colour, where the ground starts)
    "home": ("#F8E4C4", "#EBCB9F", GROUND - 60), "kitchen": ("#FBE9D2", "#E6CBA6", GROUND),
    "forest": (C.SKY, C.GRASS, GROUND), "beach": (C.SKY, C.SAND, 722), "mountain": (C.SKY, C.GRASS, GROUND),
    "camp": ("#56628A", "#7FA076", GROUND), "lake": (C.SKY, None, 0), "market": (C.SKY, "#EBD9B8", GROUND),
    "snow": ("#D7E8F5", None, 0), "rain": ("#C3CCD8", "#B4BBC6", GROUND),
}


def backdrop(d, kind):
    """Colours the whole panel in: sky or wall above, ground below."""
    if kind not in BACKDROPS:
        return
    sky, ground, gy = BACKDROPS[kind]
    d.wash(rrect(5, 5, PW - 10, PH - 10, 22), sky, 0.95)
    if ground:
        r = 22
        q = math.pi / 2
        d.wash(chain([(5, gy), (PW - 5, gy)], ellipse(PW - 5 - r, PH - 5 - r, r, r, 0, q, 8),
                     ellipse(5 + r, PH - 5 - r, r, r, q, 2 * q, 8)), ground, 0.95, cover=True)

def _ground(d, y=GROUND, wobble=14):
    x = np.linspace(-10, PW + 10, 40)
    d.line(np.column_stack([x, y + wobble * np.sin(x / 150.0)]), LW * 0.8, color=C.G_DARK)


def _grass(d, xs, y=GROUND):
    for x in xs:
        d.line([(x - 12, y + 2), (x - 18, y - 22)], LW * 0.5, color=C.LEAF)
        d.line([(x, y + 2), (x, y - 30)], LW * 0.5, color=C.LEAF)
        d.line([(x + 12, y + 2), (x + 20, y - 20)], LW * 0.5, color=C.LEAF)


def _cloud(d, x, y, s=1.0):
    pts = chain(ellipse(x - 50 * s, y, 44 * s, 34 * s, math.pi * 0.5, math.pi * 1.5, 14),
                ellipse(x - 10 * s, y - 30 * s, 46 * s, 38 * s, math.pi * 1.1, math.pi * 1.9, 14),
                ellipse(x + 50 * s, y - 4 * s, 44 * s, 36 * s, math.pi * 1.4, math.pi * 2.5, 14),
                [(x - 50 * s, y + 34 * s)])
    d.shape(pts, fill=C.PAPER, width=LW * 0.7, color=C.G_DARK)


def _pine(d, x, y, h):
    d.shape(rrect(x - 12, y - h * 0.18, 24, h * 0.18, 4), fill=C.DOG_EAR, width=LW * 0.7)
    for k in range(3):
        top = y - h + k * h * 0.24
        half = h * (0.2 + k * 0.07)
        d.shape([(x, top), (x + half, top + h * 0.36), (x - half, top + h * 0.36)], fill=C.LEAF, width=LW * 0.7)


def _sun(d, x, y, r=58):
    d.shape(ellipse(x, y, r, r), fill=C.SUN, width=LW * 0.7)
    for a in np.linspace(0, 2 * math.pi, 9)[:-1]:
        d.line([(x + (r + 16) * math.cos(a), y + (r + 16) * math.sin(a)),
                (x + (r + 38) * math.cos(a), y + (r + 38) * math.sin(a))], LW * 0.6, color=C.SUN)


def set_home(d):
    d.shape(rrect(375, 300, 210, 220, 14), fill=C.SKY, width=LW)            # window
    d.line([(480, 300), (480, 520)], LW * 0.7)
    d.line([(375, 410), (585, 410)], LW * 0.7)
    d.shape(rrect(355, 272, 250, 32, 10), fill=C.G_LIGHT, width=LW * 0.8)      # pelmet
    d.line([(0, GROUND - 60), (PW, GROUND - 60)], LW * 0.6, color=C.G_DARK)   # skirting
    d.shape(blob(480, GROUND + 36, 400, 58, 0.0), fill=C.PARCHMENT, width=LW * 0.7, color=C.G_DARK)   # rug
    # her corner: the pile
    d.shape(blob(850, GROUND - 26, 84, 46, 0.3), fill=C.G_MID, width=LW * 0.8)
    d.shape(capsule((790, GROUND - 60), (840, GROUND - 96), 17), fill=C.SCARF, width=LW * 0.7)   # a sock
    d.shape(ellipse(905, GROUND - 76, 24, 24), fill=C.SUN, width=LW * 0.7)                         # a ball
    for x, y in ((760, GROUND - 6), (735, GROUND + 8), (780, GROUND + 14)):
        d.wash(ellipse(x, y, 6, 5), C.G_DARK)
    return {"ground": GROUND, "xs": (290, 670)}


def set_kitchen(d):
    d.line([(0, 640), (PW, 640)], LW * 0.8)                                    # counter behind them
    d.wash([(0, 640), (PW, 640), (PW, 668), (0, 668)], C.G_LIGHT)
    d.line([(0, 668), (PW, 668)], LW * 0.6, color=C.G_DARK)
    d.line([(60, 400), (420, 400)], LW * 0.8)                                  # shelf and jars
    for x, h, c in ((100, 80, C.SUN), (190, 110, C.PAPER), (290, 70, C.BLUSH)):
        d.shape(rrect(x, 396 - h, 62, h, 12), fill=c, width=LW * 0.7)
        d.shape(rrect(x - 4, 396 - h - 14, 70, 18, 6), fill=C.G_MID, width=LW * 0.6)
    d.shape(rrect(640, 560, 190, 84, 18), fill=C.G_MID, width=LW)              # pot
    d.shape(rrect(622, 544, 226, 26, 10), fill=C.G_DARK, width=LW * 0.8)
    for k in range(3):
        x = 690 + k * 46
        d.line(bezier((x, 520), (x - 22, 480), (x + 14, 450), (x - 6, 410)), LW * 0.5, color=C.G_LIGHT)
    d.shape([(470, 640), (566, 640), (552, 540), (486, 540)], fill=C.PAPER, width=LW * 0.8)   # flour, spilt
    d.soft(520, 646, 110, 22, C.G_LIGHT, 0.6)
    _ground(d, GROUND, 0)
    return {"ground": GROUND, "xs": (290, 670)}


def set_forest(d):
    for x, h in ((90, 420), (860, 470), (480, 330), (700, 300), (270, 280)):
        _pine(d, x, GROUND - 40 - (30 if h < 340 else 0), h)
    _ground(d)
    _grass(d, (60, 190, 470, 800, 910))
    d.shape(blob(130, GROUND - 14, 70, 44, 0.3), fill=C.LEAF, width=LW * 0.7)
    return {"ground": GROUND + 10, "xs": (290, 670)}


def set_beach(d):
    _sun(d, 800, 360)
    d.wash([(0, 600), (PW, 600), (PW, 720), (0, 720)], C.WATER)
    d.line([(0, 600), (PW, 600)], LW * 0.7, color=C.G_DARK)
    for k, y in enumerate((640, 684)):
        x = np.linspace(40 + k * 60, PW - 40, 60)
        d.line(np.column_stack([x, y + 7 * np.sin(x / 26.0 + k)]), LW * 0.5, color=C.PAPER)
    x = np.linspace(0, PW, 50)
    d.line(np.column_stack([x, 722 + 8 * np.sin(x / 60.0)]), LW * 0.7, color=C.G_DARK)
    d.shape(chain([(428, GROUND + 20)], [(442, GROUND - 60)], [(466, GROUND - 60)], [(466, GROUND - 90)],
                  [(492, GROUND - 90)], [(492, GROUND - 60)], [(518, GROUND - 60)], [(532, GROUND + 20)]),
            fill=C.PARCHMENT, width=LW * 0.8)                                   # sandcastle
    d.shape(_star(880, GROUND + 40, 30), fill=C.BLUSH, width=LW * 0.6)
    return {"ground": GROUND + 20, "xs": (290, 670)}


def _star(x, y, r):
    pts = []
    for k in range(10):
        a = -math.pi / 2 + k * math.pi / 5
        rr = r if k % 2 == 0 else r * 0.45
        pts.append((x + rr * math.cos(a), y + rr * math.sin(a)))
    return pts


def set_mountain(d):
    for x, top, half, shade in ((300, 300, 300, C.G_LIGHT), (700, 380, 260, C.G_MID)):
        d.shape([(x - half, GROUND - 30), (x, top), (x + half, GROUND - 30)], fill=shade, width=LW)
        cap = [(x - half * 0.27, top + 0.27 * (GROUND - 30 - top)), (x, top), (x + half * 0.27, top + 0.27 * (GROUND - 30 - top)),
               (x + half * 0.1, top + 0.2 * (GROUND - 30 - top)), (x, top + 0.3 * (GROUND - 30 - top)),
               (x - half * 0.12, top + 0.2 * (GROUND - 30 - top))]
        d.shape(cap, fill=C.PAPER, width=LW * 0.7)
    d.line([(300, 300), (300, 240)], LW * 0.6)
    d.shape([(300, 240), (350, 256), (300, 272)], fill=C.SCARF, width=LW * 0.6)
    _cloud(d, 800, 330, 0.9)
    _ground(d)
    _grass(d, (80, 480, 880))
    return {"ground": GROUND + 10, "xs": (290, 670)}


def set_camp(d):
    d.shape(ellipse(800, 350, 52, 52), fill=C.SUN, width=LW * 0.7)             # moon
    d.wash(ellipse(822, 338, 44, 44), C.PAPER)
    for x, y, r in ((120, 330, 13), (330, 300, 9), (560, 350, 12), (680, 300, 8), (230, 400, 8), (900, 440, 9)):
        d.shape(_star(x, y, r), fill=C.SUN, width=LW * 0.4)
    d.shape([(330, GROUND - 20), (480, 500), (630, GROUND - 20)], fill=C.SUN, width=LW)        # tent
    d.shape([(440, GROUND - 20), (480, 640), (520, GROUND - 20)], fill=C.G_DARK, width=LW * 0.8)
    _ground(d)
    return {"ground": GROUND + 14, "xs": (230, 730), "front": _campfire}


def _campfire(d):
    x, y = 480, GROUND + 60
    d.soft(x, y - 40, 190, 120, C.SUN, 0.35)
    d.shape(chain(bezier((x - 46, y - 10), (x - 70, y - 80), (x - 12, y - 120)),
                  bezier((x - 12, y - 120), (x - 6, y - 80), (x + 10, y - 150)),
                  bezier((x + 10, y - 150), (x + 76, y - 70), (x + 44, y - 10))), fill=C.SCARF, width=LW * 0.8)
    d.shape(chain(bezier((x - 20, y - 10), (x - 30, y - 50), (x + 4, y - 84)),
                  bezier((x + 4, y - 84), (x + 36, y - 44), (x + 20, y - 10))), fill=C.SUN, width=LW * 0.6)
    d.shape(capsule((x - 70, y + 6), (x + 60, y - 14), 13), fill=C.DOG_EAR, width=LW * 0.8)
    d.shape(capsule((x - 60, y - 14), (x + 70, y + 6), 13), fill=C.DOG_EAR, width=LW * 0.8)


def set_lake(d):
    _sun(d, 150, 350, 50)
    _cloud(d, 720, 360, 0.9)
    d.line([(0, 640), (PW, 640)], LW * 0.7, color=C.G_DARK)                    # far shore
    for x in (60, 90, 880, 915):
        d.line([(x, 640), (x - 6, 540)], LW * 0.6, color=C.LEAF)
        d.shape(capsule((x - 6, 560), (x - 7, 525), 9), fill=C.G_DARK, width=LW * 0.5)
    d.wash([(0, 642), (PW, 642), (PW, PH), (0, PH)], C.WATER)
    return {"ground": 842, "xs": (290, 670), "front": _boat, "no_shadow": True}


def _boat(d):
    hull = chain([(130, 760)], bezier((130, 760), (180, 930), (480, 930)), bezier((480, 930), (780, 930), (830, 760)))
    d.shape(hull, fill=C.PARCHMENT, width=LW)
    d.line([(160, 812), (800, 812)], LW * 0.6, color=C.G_DARK)
    for k, y in enumerate((950, 978)):
        x = np.linspace(30 + k * 70, PW - 30, 60)
        d.line(np.column_stack([x, y + 7 * np.sin(x / 26.0 + k)]), LW * 0.5, color=C.PAPER)


def set_market(d):
    for k in range(8):                                                         # bunting
        x = 50 + k * 112
        y = 300 + 26 * math.sin(k * 0.7 + 0.4)
        d.shape([(x, y), (x + 60, y + 6), (x + 30, y + 62)], fill=(C.SCARF, C.SUN, C.WATER)[k % 3], width=LW * 0.6)
    d.shape(rrect(40, 600, 240, 230, 8), fill=C.PARCHMENT, width=LW)           # stall
    d.shape([(24, 510), (296, 510), (282, 600), (38, 600)], fill=C.PAPER, width=LW)
    for k in range(0, 4, 2):
        x0 = 30 + k * 66
        d.wash([(x0 + 2, 514), (x0 + 66, 514), (x0 + 64, 596), (x0 + 8, 596)], C.SCARF, 0.9)
    for k, c in enumerate((C.SCARF, C.SUN, C.LEAF)):
        d.shape(ellipse(96 + k * 66, 634, 28, 26), fill=c, width=LW * 0.6)
    _ground(d, GROUND, 0)
    return {"ground": GROUND + 14, "xs": (460, 770), "scale": 0.8}


def set_snow(d):
    x = np.linspace(-10, PW + 10, 50)
    d.shape(chain(np.column_stack([x, 700 + 46 * np.sin(x / 190.0 + 1.0)]), [(PW + 10, PH), (-10, PH)]),
            fill=C.PAPER, width=LW * 0.7, color=C.G_DARK)
    _pine(d, 110, 720, 300)
    for cy, r in ((GROUND - 60, 76), (GROUND - 170, 54)):                      # snowman
        d.shape(ellipse(830, cy, r, r), fill=C.PAPER, width=LW)
    d.shape([(830, GROUND - 172), (886, GROUND - 160), (830, GROUND - 152)], fill=C.SCARF, width=LW * 0.5)
    for ex in (814, 846):
        d.wash(ellipse(ex, GROUND - 186, 6, 7), C.INK)
    rng = np.random.default_rng(4)
    for _ in range(26):
        d.wash(ellipse(rng.uniform(30, PW - 30), rng.uniform(300, 760), 7, 7), C.G_LIGHT)
    _ground(d, GROUND + 6, 10)
    return {"ground": GROUND + 14, "xs": (290, 670)}


def set_rain(d):
    for x, y, s in ((230, 330, 1.5), (640, 310, 1.7)):
        pts = chain(ellipse(x - 50 * s, y, 44 * s, 34 * s, math.pi * 0.5, math.pi * 1.5, 14),
                    ellipse(x - 10 * s, y - 30 * s, 46 * s, 38 * s, math.pi * 1.1, math.pi * 1.9, 14),
                    ellipse(x + 50 * s, y - 4 * s, 44 * s, 36 * s, math.pi * 1.4, math.pi * 2.5, 14),
                    [(x - 50 * s, y + 34 * s)])
        d.shape(pts, fill=C.G_MID, width=LW * 0.8)
    rng = np.random.default_rng(8)
    for _ in range(34):
        x, y = rng.uniform(40, PW - 40), rng.uniform(420, 800)
        d.line([(x, y), (x - 12, y + 38)], LW * 0.45, color=C.WATER)
    _ground(d, GROUND, 0)
    for x, r in ((150, 90), (800, 110), (500, 60)):
        d.shape(ellipse(x, GROUND + 70, r, 20), fill=C.WATER, width=LW * 0.6, color=C.G_DARK)
    return {"ground": GROUND + 10, "xs": (290, 670)}


def set_cave(d):
    d.wash(rrect(4, 4, PW - 8, PH - 8, 8), C.G_DARK)
    mouth = chain([(60, PH - 6)], bezier((60, PH - 6), (40, 330), (480, 290)), bezier((480, 290), (920, 330), (900, PH - 6)))
    d.shape(mouth, fill=C.PAPER, width=LW)
    for x, h in ((240, 70), (420, 50), (610, 80), (760, 56)):
        top = 300 + abs(x - 480) * 0.16
        d.shape([(x - 26, top), (x + 26, top), (x, top + h)], fill=C.G_DARK, width=LW * 0.7)
    for x, y, r in ((140, 760, 26), (820, 720, 30), (850, 790, 18)):
        d.shape([(x, y - r * 1.6), (x + r, y), (x, y + r * 0.5), (x - r, y)], fill=C.WATER, width=LW * 0.6)
    d.soft(480, GROUND + 30, 420, 60, C.G_LIGHT, 0.5)
    return {"ground": GROUND + 10, "xs": (290, 670)}


SETS = {"home": set_home, "kitchen": set_kitchen, "forest": set_forest, "beach": set_beach,
        "mountain": set_mountain, "camp": set_camp, "lake": set_lake, "market": set_market, "snow": set_snow,
        "rain": set_rain, "cave": set_cave, "map": None}


# ---------------- the map close-up ----------------
def draw_map(d: Drawing, labels: list[str]):
    """The dog's hand-drawn map: a dotted route from the house to an X, with up to three handwritten labels."""
    sheet = chain(bezier((70, 110), (300, 80), (480, 120)), bezier((480, 120), (700, 150), (890, 100)),
                  [(900, 880)], bezier((900, 880), (680, 920), (480, 880)), bezier((480, 880), (260, 850), (60, 900)))
    d.shape(sheet, fill=C.PARCHMENT, width=LW)
    d.shape([(150, 760), (150, 700), (190, 664), (230, 700), (230, 760)], fill=C.PAPER, width=LW * 0.7)   # home
    route = bezier((230, 720), (420, 820), (430, 560), (560, 520), n=40)
    route2 = bezier((560, 520), (720, 470), (600, 330), (760, 270), n=40)
    for seg in (route, route2):
        for k in range(0, len(seg) - 3, 6):
            d.line(seg[k:k + 3], LW * 0.7, color=C.G_DARK)
    for a, b in (((726, 236), (794, 304)), ((726, 304), (794, 236))):
        d.line([a, b], LW * 1.1, color=C.SCARF)
    for x, y in ((300, 400), (360, 430)):
        d.shape([(x - 60, y + 60), (x, y - 40), (x + 60, y + 60)], fill=C.G_LIGHT, width=LW * 0.7)
    _pine(d, 640, 720, 130)
    _pine(d, 710, 760, 110)
    d.wash(blob(420, 690, 90, 40, 0.0), C.WATER)
    d.shape(ellipse(170, 250, 58, 58), fill=C.PAPER, width=LW * 0.7)                 # compass
    d.shape([(170, 200), (186, 250), (170, 300), (154, 250)], fill=C.SCARF, width=LW * 0.5)
    spots = ((190, 640), (420, 790), (700, 390))
    for (x, y), label in zip(spots, labels[:3]):
        size, lines = fit_text(str(label), C.FONT, 260, 100, size=46, min_size=30)
        for k, line in enumerate(lines[:2]):
            d.text(x, y + k * size * 1.05, line, size)
