"""Renderer: turns a validated storyboard into a looping GIF in the reference style.

Coordinates are in the reference's native design units (264x198). Drawing is
done on a supersampled canvas and downscaled, which gives the soft, clean
anti-aliasing of the reference clips.

Every text and shape registers a bounding box. After rendering, :func:`render_frames`
checks the boxes so text never overlaps other text, overlaps a shape it does not
belong to, or runs off the canvas.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw

from . import theme as T
from .schema import Storyboard

Box = tuple[float, float, float, float]

TONE_FILL = {
    "ink": T.INK,
    "dark": T.DARK,
    "mid": T.MID,
    "light": T.LIGHT,
    "pale": T.PALE,
}

MARGIN = 8.0


class LayoutError(ValueError):
    """Raised when the rendered layout would overlap, crowd or clip."""

    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


def ease(t: float) -> float:
    """Smooth ease-in-out (cubic)."""
    t = max(0.0, min(1.0, t))
    return 4 * t * t * t if t < 0.5 else 1 - ((-2 * t + 2) ** 3) / 2


def seg(t: float, a: float, b: float) -> float:
    """Progress of t through the window [a, b], clamped to 0..1."""
    if b <= a:
        return 1.0 if t >= b else 0.0
    return max(0.0, min(1.0, (t - a) / (b - a)))


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def fade_ends(t: float, edge: float = 0.05) -> float:
    """Opacity that fades to 0 at both ends of the loop so it restarts cleanly."""
    return min(seg(t, 0.0, edge), 1.0 - seg(t, 1.0 - edge, 1.0))


@dataclass
class Tracked:
    kind: str  # "text" or "shape"
    box: Box
    name: str
    owner: str | None = None


class Canvas:
    def __init__(self, theme: T.Theme):
        self.theme = theme
        self.u = theme.unit
        w, h = theme.out_size
        self.img = Image.new("RGBA", (w * theme.supersample, h * theme.supersample), T.grey(T.BG))
        self.draw = ImageDraw.Draw(self.img)
        self.tracked: list[Tracked] = []

    # -- helpers -----------------------------------------------------------
    def p(self, v: float) -> float:
        return v * self.u

    def _font(self, size: float, weight: int):
        return T.font(max(1, int(round(size * self.u))), weight)

    def text_width(self, s: str, size: float, weight: int) -> float:
        f = self._font(size, weight)
        return f.getlength(s) / self.u

    # -- primitives --------------------------------------------------------
    def text(self, x: float, y: float, s: str, size: float = T.LABEL_SIZE, weight: int = T.LABEL_WEIGHT,
             color: float = T.LABEL, alpha: float = 1.0, anchor: str = "lm", name: str | None = None,
             owner: str | None = None, track: bool = True) -> Box:
        """Draw text. ``anchor`` follows Pillow (lm = left-middle, mm = centre)."""
        if not s or alpha <= 0.01:
            return (x, y, x, y)
        f = self._font(size, weight)
        self.draw.text((self.p(x), self.p(y)), s, font=f, fill=T.grey(color, alpha), anchor=anchor)
        bb = self.draw.textbbox((self.p(x), self.p(y)), s, font=f, anchor=anchor)
        box = (bb[0] / self.u, bb[1] / self.u, bb[2] / self.u, bb[3] / self.u)
        if track and alpha > 0.35:
            self.tracked.append(Tracked("text", box, name or s, owner))
        return box

    def rrect(self, box: Box, fill: float | None = None, outline: float | None = None, width: float = T.STROKE,
              radius: float = T.RADIUS, alpha: float = 1.0, name: str | None = None, track: bool = False) -> None:
        if alpha <= 0.01:
            return
        x0, y0, x1, y1 = box
        if x1 <= x0 or y1 <= y0:
            return
        self.draw.rounded_rectangle(
            [self.p(x0), self.p(y0), self.p(x1), self.p(y1)],
            radius=self.p(radius),
            fill=None if fill is None else T.grey(fill, alpha),
            outline=None if outline is None else T.grey(outline, alpha),
            width=max(1, int(round(width * self.u))),
        )
        if track and name and alpha > 0.35:
            self.tracked.append(Tracked("shape", box, name))

    def token(self, cx: float, cy: float, tone: float = T.LIGHT, size: float = T.TOKEN, alpha: float = 1.0,
              outline: float | None = None, name: str | None = None, track: bool = False) -> None:
        h = size / 2
        self.rrect((cx - h, cy - h, cx + h, cy + h), fill=None if outline is not None and tone is None else tone,
                   outline=outline, alpha=alpha, name=name, track=track)

    def line(self, pts: list[tuple[float, float]], color: float = T.HAIRLINE, width: float = T.STROKE,
             alpha: float = 1.0) -> None:
        if alpha <= 0.01 or len(pts) < 2:
            return
        self.draw.line([(self.p(x), self.p(y)) for x, y in pts], fill=T.grey(color, alpha),
                       width=max(1, int(round(width * self.u))), joint="curve")

    def circle(self, cx: float, cy: float, r: float, fill: float | None = None, outline: float | None = None,
               width: float = T.STROKE, alpha: float = 1.0) -> None:
        if alpha <= 0.01:
            return
        self.draw.ellipse([self.p(cx - r), self.p(cy - r), self.p(cx + r), self.p(cy + r)],
                          fill=None if fill is None else T.grey(fill, alpha),
                          outline=None if outline is None else T.grey(outline, alpha),
                          width=max(1, int(round(width * self.u))))

    def check(self, cx: float, cy: float, s: float = 4.0, color: float = T.DARK, alpha: float = 1.0) -> None:
        self.line([(cx - s * 0.5, cy), (cx - s * 0.12, cy + s * 0.38), (cx + s * 0.55, cy - s * 0.42)],
                  color=color, width=1.1, alpha=alpha)

    def cross(self, cx: float, cy: float, s: float = 3.6, color: float = T.DARK, alpha: float = 1.0) -> None:
        h = s / 2
        self.line([(cx - h, cy - h), (cx + h, cy + h)], color=color, width=1.1, alpha=alpha)
        self.line([(cx - h, cy + h), (cx + h, cy - h)], color=color, width=1.1, alpha=alpha)

    def finish(self) -> Image.Image:
        w, h = self.theme.out_size
        return self.img.convert("L").resize((w, h), Image.LANCZOS)


# ---------------------------------------------------------------------------
# Common furniture
# ---------------------------------------------------------------------------

def draw_title(c: Canvas, sb: Storyboard) -> None:
    c.text(T.TITLE_X, T.TITLE_BASELINE - T.TITLE_SIZE * 0.36, sb.title, size=T.TITLE_SIZE,
           weight=T.TITLE_WEIGHT, color=T.TITLE, anchor="lm", name="title")


def draw_caption(c: Canvas, sb: Storyboard, alpha: float = 1.0) -> None:
    if sb.caption:
        c.text(T.BASE_W / 2, 186, sb.caption, size=T.LABEL_SIZE, weight=T.LABEL_WEIGHT,
               color=T.FAINT_LABEL, anchor="mm", alpha=alpha, name="caption")


def node_box(c: Canvas, cx: float, cy: float, label: str, w: float, h: float, active: float,
            name: str) -> None:
    """A labelled rounded box. ``active`` 0..1 blends from outlined to filled ink."""
    box = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
    if active < 0.999:
        c.rrect(box, fill=T.BG, outline=T.DARK, width=1.0, radius=T.BOX_RADIUS, name=name, track=True)
    if active > 0.001:
        c.rrect(box, fill=T.INK, radius=T.BOX_RADIUS, alpha=active)
    color = T.mix(T.DARK, 255, active)
    c.text(cx, cy + 0.3, label, size=T.LABEL_SIZE, weight=600, color=color, anchor="mm",
           name=f"label:{label}", owner=name)


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------

def draw_flow(c: Canvas, sb: Storyboard, t: float) -> None:
    steps = sb.steps
    n = len(steps)
    left, right = 14.0, T.BASE_W - 14.0
    gap = 16.0 if n <= 4 else 13.0
    w = min(58.0, (right - left - gap * (n - 1)) / n)
    h = 26.0
    cy = 104.0
    total = w * n + gap * (n - 1)
    x0 = (T.BASE_W - total) / 2 + w / 2
    centers = [x0 + i * (w + gap) for i in range(n)]

    # timeline: token travels through n-1 hops, then a hold, then fade out
    travel_end = 0.82
    hop = travel_end / (n - 1)
    pos = None
    active_until = -1.0
    if t < travel_end:
        k = min(n - 2, int(t / hop))
        local = (t - k * hop) / hop
        move = ease(seg(local, 0.25, 1.0))
        ax = centers[k] + w / 2
        bx = centers[k + 1] - w / 2
        pos = lerp(ax, bx, move)
        active_until = k + (1 if local >= 0.2 else 0)
    else:
        active_until = n - 1
    vis = fade_ends(t, 0.04)

    for i in range(n - 1):
        c.line([(centers[i] + w / 2, cy), (centers[i + 1] - w / 2, cy)], color=T.HAIRLINE, width=1.0)
    for i, label in enumerate(steps):
        act = 1.0 if i <= active_until else 0.0
        # soften the switch
        node_box(c, centers[i], cy, label, w, h, act, name=f"node{i}")
    if pos is not None:
        c.token(pos, cy, T.INK, size=8.0, alpha=vis)
    elif t >= travel_end:
        c.check(centers[-1] + w / 2 + 0.0, cy - h / 2 - 7.0, s=5.0, alpha=seg(t, travel_end, travel_end + 0.05) * vis)
    draw_caption(c, sb)


def _inside_grown_node(x: float, y: float, pts: list[tuple[float, float]], hw: float, hh: float) -> bool:
    return any(abs(x - px) <= hw and abs(y - py) <= hh for px, py in pts)


def loop_arcs(cx: float, cy: float, rx: float, ry: float, angles: list[float],
             pts: list[tuple[float, float]], nw: float, nh: float,
             clearance: float) -> list[tuple[float, float]]:
    """For each hop k -> k+1, the (start, end) angles of the orbit arc that lies outside every node.

    Nodes are grown by ``clearance`` (token half-size plus a gap), so a token on
    the arc never enters a node box and never touches a node label.
    """
    n = len(angles)
    hw, hh = nw / 2 + clearance, nh / 2 + clearance
    samples = 240
    arcs = []
    for k in range(n):
        a0 = angles[k]
        a1 = angles[(k + 1) % n] + (2 * math.pi if k + 1 == n else 0.0)
        free = []
        for s_i in range(samples + 1):
            a = a0 + (a1 - a0) * s_i / samples
            x, y = cx + rx * math.cos(a), cy + ry * math.sin(a)
            free.append(not _inside_grown_node(x, y, pts, hw, hh))
        idx = [i for i, f in enumerate(free) if f]
        if not idx:  # pragma: no cover - cannot happen with the fixed geometry
            mid = (a0 + a1) / 2
            arcs.append((mid, mid))
            continue
        arcs.append((a0 + (a1 - a0) * idx[0] / samples, a0 + (a1 - a0) * idx[-1] / samples))
    return arcs


def draw_loop(c: Canvas, sb: Storyboard, t: float) -> None:
    steps = sb.steps
    n = len(steps)
    cx, cy = T.BASE_W / 2, 112.0
    rx, ry = 84.0, 50.0
    nw, nh = 54.0, 22.0
    tok = 7.0

    # nodes evenly spaced, first at the top, clockwise
    angles = [-math.pi / 2 + 2 * math.pi * i / n for i in range(n)]
    pts = [(cx + rx * math.cos(a), cy + ry * math.sin(a)) for a in angles]
    arcs = loop_arcs(cx, cy, rx, ry, angles, pts, nw, nh, clearance=tok / 2 + 1.5)

    # faint orbit ring
    c.draw.ellipse([c.p(cx - rx), c.p(cy - ry), c.p(cx + rx), c.p(cy + ry)], outline=T.grey(T.HAIRLINE),
                   width=max(1, int(round(1.0 * c.u))))

    travel_end = 0.9
    prog = seg(t, 0.04, travel_end) * n  # 0..n, one unit per hop
    k = min(n - 1, int(prog))
    local = prog - k
    vis = fade_ends(t, 0.04)

    # Each hop: dwell at node k, travel along the open orbit arc, arrive and dwell at k+1.
    # The token is only drawn while it is on the open arc between two nodes.
    depart, arrive = 0.30, 0.82
    token_pos = None
    if t < travel_end and depart <= local < arrive:
        move = ease(seg(local, depart, arrive))
        a0, a1 = arcs[k]
        a = lerp(a0, a1, move)
        token_pos = (cx + rx * math.cos(a), cy + ry * math.sin(a))

    if t >= travel_end:
        current = 0
    elif local >= arrive:
        current = (k + 1) % n
    else:
        current = k

    # arrival pulse: a soft outer ring around the destination node that fades away
    if t < travel_end and local >= arrive:
        pulse = 1.0 - seg(local, arrive, min(1.0, arrive + 0.18))
        if pulse > 0.01:
            px, py = pts[(k + 1) % n]
            g = 2.0 + 3.0 * (1.0 - pulse)
            c.rrect((px - nw / 2 - g, py - nh / 2 - g, px + nw / 2 + g, py + nh / 2 + g),
                    outline=T.mix(T.BG, T.MID, pulse), width=1.0, radius=T.BOX_RADIUS + g)

    for i, label in enumerate(steps):
        node_box(c, pts[i][0], pts[i][1], label, nw, nh, 1.0 if i == current else 0.0, name=f"node{i}")

    if token_pos is not None:
        tx, ty = token_pos
        c.token(tx, ty, T.INK, size=tok, alpha=vis)
        if vis > 0.35:
            h = tok / 2
            c.tracked.append(Tracked("shape", (tx - h, ty - h, tx + h, ty + h), "loop token"))

    # step counter in the middle
    c.text(cx, cy + 0.5, f"{current + 1} / {n}", size=11.0, weight=600, color=T.MID, anchor="mm", name="counter")
    draw_caption(c, sb)


def draw_compare(c: Canvas, sb: Storyboard, t: float) -> None:
    lanes = sb.lanes
    n = len(lanes)
    label_right = 62.0
    x_start = 72.0
    pitch = T.TOKEN + T.TOKEN_GAP
    ys = {2: [88.0, 136.0], 3: [76.0, 116.0, 156.0]}[n]
    vis = fade_ends(t, 0.04)
    slot = 0.8 / n
    for i, lane in enumerate(lanes):
        y = ys[i]
        start = 0.05 + i * slot
        grow = ease(seg(t, start, start + slot * 0.8))
        c.text(label_right, y, lane.label, size=T.LABEL_SIZE, weight=T.LABEL_WEIGHT, color=T.LABEL,
               anchor="rm", name=f"lane:{lane.label}")
        shown = lane.count * grow
        for j in range(lane.count):
            a = max(0.0, min(1.0, shown - j))
            if a <= 0:
                continue
            cx = x_start + T.TOKEN / 2 + j * pitch
            if lane.tone == "outline":
                c.rrect((cx - T.TOKEN / 2, cy0 := y - T.TOKEN / 2, cx + T.TOKEN / 2, y + T.TOKEN / 2),
                        fill=T.BG, outline=T.DARK, width=1.0, alpha=a * vis)
            else:
                c.token(cx, y, TONE_FILL[lane.tone], alpha=a * vis)
        if grow >= 0.999 and lane.tone != "outline":
            end_x = x_start + lane.count * pitch - T.TOKEN_GAP + 6.0
            c.check(end_x + 2.0, y, s=5.0, alpha=seg(t, start + slot * 0.8, start + slot * 0.9) * vis)
    draw_caption(c, sb)


def draw_gate(c: Canvas, sb: Storyboard, t: float) -> None:
    items = sb.items
    n = len(items)
    gx0, gx1 = 126.0, 138.0          # slim vertical gate bar in the middle
    gtop, gbot = 64.0, 172.0
    size = 13.0
    gap = 4.0                        # space between a token and its label

    # gate label sits cleanly above the bar, never inside it
    c.text((gx0 + gx1) / 2, 52.0, sb.gate, size=T.LABEL_SIZE, weight=600, color=T.DARK,
           anchor="mm", name=f"label:{sb.gate}")
    c.rrect((gx0, gtop, gx1, gbot), fill=T.PALE, radius=3.0, name="gate", track=True)
    c.rrect((gx0, gtop, gx1, gbot), outline=T.DARK, width=1.0, radius=3.0)

    vis = fade_ends(t, 0.04)
    slot = 0.86 / n
    top_lane, bot_lane = 80.0, 160.0
    pitch = (bot_lane - top_lane) / max(1, n - 1) if n > 1 else 0.0

    for i, it in enumerate(items):
        start = 0.03 + i * slot
        y = (top_lane + bot_lane) / 2 if n == 1 else top_lane + i * pitch
        p = seg(t, start, start + slot)
        if p <= 0.0:
            continue
        alpha = seg(p, 0.0, 0.12) * vis
        lw = c.text_width(it.label, T.LABEL_SIZE, T.LABEL_WEIGHT)

        if it.passes:
            # left -> gate -> through to the right side
            x_start = 16.0 + lw + gap + size / 2
            x_gate = gx0 - size / 2 - 2.0
            x_end = gx1 + 32.0 + size / 2
            appr = ease(seg(p, 0.0, 0.42))
            go = ease(seg(p, 0.46, 0.86))
            x = lerp(lerp(x_start, x_gate, appr), x_end, go)
            tone = T.INK if go > 0.5 else T.MID
            c.token(x, y, tone, size=size, alpha=alpha)
            if x + size / 2 <= gx0:
                # label to the left of the token while it is on the incoming side
                c.text(x - size / 2 - gap, y + 0.3, it.label, size=T.LABEL_SIZE, color=T.LABEL,
                       anchor="rm", alpha=alpha, name=f"item:{it.label}")
            else:
                # once through, the label sits under the token, clear of the gate
                la = alpha * ease(seg(x - lw / 2, gx1 + 3.0, gx1 + 11.0))
                c.text(x, y + size / 2 + 7.0, it.label, size=T.LABEL_SIZE, color=T.LABEL,
                       anchor="mm", alpha=la, name=f"item:{it.label}")
            if go >= 0.999:
                c.check(x + size / 2 + 8.0, y, s=5.0, alpha=vis)
        else:
            # left -> gate -> bounced back to the left
            x_start = 16.0 + lw + gap + size / 2
            x_gate = gx0 - size / 2 - 2.0
            x_back = gx0 - size / 2 - 18.0
            appr = ease(seg(p, 0.0, 0.42))
            back = ease(seg(p, 0.5, 0.9))
            x = lerp(lerp(x_start, x_gate, appr), x_back, back)
            c.token(x, y, T.LIGHT, size=size, alpha=alpha)
            c.text(x - size / 2 - gap, y + 0.3, it.label, size=T.LABEL_SIZE, color=T.LABEL,
                   anchor="rm", alpha=alpha, name=f"item:{it.label}")
            if back > 0.05:
                c.cross(gx0 - 6.0, y - size / 2 - 4.5, s=4.0, alpha=back * vis)
    draw_caption(c, sb)


DRAWERS = {"flow": draw_flow, "compare": draw_compare, "gate": draw_gate, "loop": draw_loop}


# ---------------------------------------------------------------------------
# Layout checks
# ---------------------------------------------------------------------------

def _overlap(a: Box, b: Box, pad: float = 0.0) -> bool:
    return not (a[2] + pad <= b[0] or b[2] + pad <= a[0] or a[3] + pad <= b[1] or b[3] + pad <= a[1])


def _inside(inner: Box, outer: Box, tol: float = 0.5) -> bool:
    return inner[0] >= outer[0] - tol and inner[1] >= outer[1] - tol and inner[2] <= outer[2] + tol and inner[3] <= outer[3] + tol


def check_layout(tracked: list[Tracked]) -> list[str]:
    problems: list[str] = []
    texts = [x for x in tracked if x.kind == "text"]
    shapes = [x for x in tracked if x.kind == "shape"]
    for x in tracked:
        b = x.box
        if b[0] < MARGIN - 4 or b[1] < 4 or b[2] > T.BASE_W - (MARGIN - 4) or b[3] > T.BASE_H - 4:
            problems.append(f"'{x.name}' is clipped by the canvas edge")
    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            if _overlap(texts[i].box, texts[j].box, pad=1.0):
                problems.append(f"text '{texts[i].name}' overlaps or crowds text '{texts[j].name}'")
    for tx in texts:
        for sh in shapes:
            if tx.owner == sh.name:
                if not _inside(tx.box, sh.box):
                    problems.append(f"label '{tx.name}' does not fit inside its box")
            elif _overlap(tx.box, sh.box):
                problems.append(f"text '{tx.name}' overlaps shape '{sh.name}'")
    return sorted(set(problems))


def render_frames(sb: Storyboard, theme: T.Theme | None = None, strict: bool = True) -> tuple[list[Image.Image], list[str]]:
    theme = theme or T.Theme()
    n_frames = int(round(sb.fps * sb.duration))
    frames: list[Image.Image] = []
    problems: list[str] = []
    for i in range(n_frames):
        t = i / n_frames
        c = Canvas(theme)
        draw_title(c, sb)
        DRAWERS[sb.template](c, sb, t)
        problems.extend(check_layout(c.tracked))
        frames.append(c.finish())
    problems = sorted(set(problems))
    if problems and strict:
        raise LayoutError(problems)
    return frames, problems


GREY_LEVELS = 64


def _grey_palette() -> list[int]:
    step = 255 / (GREY_LEVELS - 1)
    pal: list[int] = []
    for i in range(GREY_LEVELS):
        v = int(round(i * step))
        pal += [v, v, v]
    return pal + [0] * (768 - len(pal))


def save_gif(frames: list[Image.Image], path: str | Path, fps: int) -> None:
    """Save greyscale frames as an infinitely looping GIF with one fixed grey palette."""
    palette = _grey_palette()
    q = []
    for f in frames:
        idx = f.convert("L").point(lambda v: min(GREY_LEVELS - 1, int(round(v * (GREY_LEVELS - 1) / 255))))
        p = idx.convert("P")
        p.putpalette(palette)
        q.append(p)
    q[0].save(path, save_all=True, append_images=q[1:], duration=int(round(1000 / fps)), loop=0, optimize=False)


def render_gif(sb: Storyboard, path: str | Path, scale: int = 3, strict: bool = True) -> list[str]:
    frames, problems = render_frames(sb, T.Theme(scale=scale), strict=strict)
    save_gif(frames, path, sb.fps)
    return problems
