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



def draw_batch(c: Canvas, sb: Storyboard, t: float) -> None:
    """Continuous batching: parallel slot lanes that refill immediately when a request finishes."""
    slots = sb.slots
    base_lengths = sb.lengths if len(sb.lengths) == slots else [7, 13, 10, 5, 11][:slots]
    x0, x1 = 14.0, T.BASE_W - 14.0
    track_h = 18.0 if slots <= 4 else 15.0
    gap = 8.0 if slots <= 4 else 6.0
    total_h = slots * track_h + (slots - 1) * gap
    y_start = 108.0 - total_h / 2
    tok = 6.2
    pitch = 8.4
    max_toks = int((x1 - x0 - 10.0) // pitch)
    vis = fade_ends(t, 0.04)

    for i in range(slots):
        ty0 = y_start + i * (track_h + gap)
        ty1 = ty0 + track_h
        cy = (ty0 + ty1) / 2
        c.rrect((x0, ty0, x1, ty1), fill=T.BG, outline=T.HAIRLINE, width=1.0, radius=3.5, name=f"slot{i}")

        # Build a repeating stream of staggered requests in this lane so lanes never wait on each other
        l0 = max(3, min(max_toks, base_lengths[i]))
        l1 = max(3, min(max_toks, ((l0 * 5 + i * 3) % 11) + 5))
        l2 = max(3, min(max_toks, ((l1 * 3 + i * 5) % 10) + 4))
        req_lens = [l0, l1, l2]
        # Total ticks in lane cycle (tokens + 2 pause ticks per request)
        total_ticks = sum(r + 2 for r in req_lens)
        phase_offset = (i * 0.23) % 1.0
        pos = ((t + phase_offset) % 1.0) * total_ticks

        # Find active request and local progress
        acc = 0.0
        req_idx = 0
        local = 0.0
        for idx, rlen in enumerate(req_lens):
            span = rlen + 2
            if pos < acc + span:
                req_idx = idx
                local = pos - acc
                break
            acc += span
        rlen = req_lens[req_idx]
        # Slight shade alternation per request so refills are visually obvious
        tone = T.INK if req_idx % 2 == 0 else T.DARK
        if local < rlen:
            shown = local + 1.0
            fade_out = 1.0
        else:
            shown = float(rlen)
            fade_out = max(0.0, 1.0 - (local - rlen) / 2.0)

        for j in range(rlen):
            a = max(0.0, min(1.0, shown - j)) * fade_out * vis
            if a <= 0.02:
                continue
            cx = x0 + 8.0 + j * pitch
            c.token(cx, cy, tone, size=tok, alpha=a)

    draw_caption(c, sb)


def draw_experts(c: Canvas, sb: Storyboard, t: float) -> None:
    """Mixture of Experts: fan-out to N expert bars with only top-k active per token."""
    n = sb.experts
    k = sb.active
    in_x, out_x = 58.0, 206.0
    mid_x = T.BASE_W / 2
    bar_w = 38.0
    bar_h = 9.0 if n >= 7 else 11.0
    gap = 4.5 if n >= 7 else 6.0
    total_h = n * bar_h + (n - 1) * gap
    cy = 108.0
    y0 = cy - total_h / 2
    bar_ys = [y0 + i * (bar_h + gap) + bar_h / 2 for i in range(n)]

    # 3 distinct token routing phases per loop
    phases = 3
    prog = t * phases
    p_idx = min(phases - 1, int(prog))
    local = prog - p_idx
    vis = fade_ends(t, 0.04)

    # Deterministic distinct active expert indices per phase
    active_set = {(p_idx * 2 + j * max(2, n // (k + 1))) % n for j in range(k)}
    while len(active_set) < k:
        active_set.add((len(active_set) + p_idx) % n)

    # Arrival -> route highlight -> output depart
    arrive = ease(seg(local, 0.0, 0.24))
    route_a = ease(seg(local, 0.20, 0.36)) * (1.0 - ease(seg(local, 0.72, 0.90)))
    depart = ease(seg(local, 0.68, 0.96))

    # Draw inactive fan lines first
    for i, by in enumerate(bar_ys):
        if i not in active_set:
            c.line([(in_x, cy), (mid_x - bar_w / 2, by)], color=T.HAIRLINE, width=0.8)
            c.line([(mid_x + bar_w / 2, by), (out_x, cy)], color=T.HAIRLINE, width=0.8)

    # Draw active fan lines on top
    for i in sorted(active_set):
        by = bar_ys[i]
        col = T.mix(T.HAIRLINE, T.DARK, route_a)
        w = lerp(0.8, 1.4, route_a)
        c.line([(in_x, cy), (mid_x - bar_w / 2, by)], color=col, width=w)
        c.line([(mid_x + bar_w / 2, by), (out_x, cy)], color=col, width=w)

    # Draw expert bars
    for i, by in enumerate(bar_ys):
        box = (mid_x - bar_w / 2, by - bar_h / 2, mid_x + bar_w / 2, by + bar_h / 2)
        act = route_a if i in active_set else 0.0
        c.rrect(box, fill=T.BG, outline=T.DARK, width=1.0, radius=2.0, name=f"expert{i}")
        if act > 0.02:
            c.rrect(box, fill=T.INK, radius=2.0, alpha=act * vis)

    # Router input/output nodes
    c.circle(in_x, cy, 3.2, fill=T.INK)
    c.circle(out_x, cy, 3.2, fill=T.INK)

    # Incoming token square
    if local < 0.30:
        tx = lerp(24.0, in_x - 8.0, arrive)
        ta = (1.0 - seg(local, 0.22, 0.30)) * vis
        c.token(tx, cy, T.INK, size=9.0, alpha=ta)

    # Outgoing token square
    if local > 0.66:
        tx = lerp(out_x + 8.0, 240.0, depart)
        ta = seg(local, 0.66, 0.74) * (1.0 - seg(local, 0.90, 1.0)) * vis
        c.token(tx, cy, T.DARK, size=9.0, alpha=ta)

    draw_caption(c, sb)


def draw_speculate(c: Canvas, sb: Storyboard, t: float) -> None:
    """Speculative decoding: small draft emits burst of tokens; big verifier checks in parallel."""
    n = sb.tokens
    acc = sb.accepted
    vis = fade_ends(t, 0.04)

    # Draft (small) box top-left, Verify (big) box bottom-left
    dx, dy, dw, dh = 36.0, 72.0, 40.0, 20.0
    vx, vy, vw, vh = 38.0, 146.0, 44.0, 28.0

    # Candidate tokens row
    tok = 15.0
    pitch = 23.0
    row_x0 = 92.0
    row_y = 100.0
    tok_xs = [row_x0 + i * pitch for i in range(n)]

    # Phases: 0..0.38 draft emits; 0.38..0.54 verifier comb extends; 0.54..0.88 verdicts hold
    draft_act = 0.25 if t < 0.38 else 0.0
    c.rrect((dx - dw / 2, dy - dh / 2, dx + dw / 2, dy + dh / 2), fill=T.BG, outline=T.DARK,
            width=1.0 + draft_act, radius=T.BOX_RADIUS, name="draft", track=True)
    c.text(dx, dy + 0.3, sb.draft, size=T.LABEL_SIZE, weight=600, color=T.DARK, anchor="mm",
           name=f"label:{sb.draft}", owner="draft")

    c.rrect((vx - vw / 2, vy - vh / 2, vx + vw / 2, vy + vh / 2), fill=T.INK,
            radius=T.BOX_RADIUS, name="verify", track=True)
    c.text(vx, vy + 0.3, sb.verify, size=T.LABEL_SIZE, weight=600, color=255, anchor="mm",
           name=f"label:{sb.verify}", owner="verify")

    # Emit draft tokens one by one
    draft_prog = seg(t, 0.04, 0.38) * n
    verify_bus = ease(seg(t, 0.40, 0.52))
    verdict_a = ease(seg(t, 0.52, 0.62)) * vis

    # Verification bus from big box across underneath all tokens
    if verify_bus > 0.01:
        bus_x0 = vx + vw / 2 + 2.0
        bus_x1 = lerp(bus_x0, tok_xs[-1] + 8.0, verify_bus)
        c.line([(bus_x0, vy), (bus_x1, vy)], color=T.DARK, width=1.1, alpha=vis)
        for tx in tok_xs:
            if bus_x1 >= tx:
                tine_top = lerp(vy, row_y + tok / 2 + 22.0, seg(t, 0.46, 0.55))
                c.line([(tx, vy), (tx, tine_top)], color=T.DARK, width=1.0, alpha=vis)

    # Candidate tokens + check/cross verdicts
    for i, tx in enumerate(tok_xs):
        a = max(0.0, min(1.0, draft_prog - i)) * vis
        if a <= 0.02:
            continue
        is_accepted = i < acc
        if not is_accepted and verdict_a > 0.02:
            # Rejected token transitions to outlined white
            c.rrect((tx - tok / 2, row_y - tok / 2, tx + tok / 2, row_y + tok / 2),
                    fill=T.BG, outline=T.DARK, width=1.0, radius=T.RADIUS, alpha=a)
            rem = max(0.0, 1.0 - verdict_a)
            if rem > 0.02:
                c.token(tx, row_y, T.INK, size=tok, alpha=a * rem)
        else:
            c.token(tx, row_y, T.INK, size=tok, alpha=a)

        if verdict_a > 0.02:
            mark_y = row_y + tok / 2 + 12.0
            if is_accepted:
                c.check(tx, mark_y, s=5.0, color=T.DARK, alpha=verdict_a)
            else:
                c.cross(tx, mark_y, s=4.4, color=T.DARK, alpha=verdict_a)

    draw_caption(c, sb)


def draw_compress(c: Canvas, sb: Storyboard, t: float) -> None:
    """Quantization / Compression: wide high-precision grid compresses into narrow block + memory bar."""
    vis = fade_ends(t, 0.04)
    ratio = sb.ratio
    cols_l, rows = 8, 4
    gx0, gy0 = 18.0, 56.0
    gw, gh = 104.0, 52.0
    cw, ch = gw / cols_l, gh / rows

    # Deterministic varied greyscale pattern for the high-precision matrix
    tones_16 = [
        [24, 150, 70, 210, 45, 175, 95, 30],
        [185, 60, 220, 35, 140, 20, 195, 110],
        [80, 195, 30, 165, 220, 90, 40, 170],
        [205, 50, 130, 85, 30, 200, 155, 65],
    ]

    # Draw left (before) matrix
    scan = ease(seg(t, 0.04, 0.30))
    for r in range(rows):
        for col in range(cols_l):
            cx0 = gx0 + col * cw + 1.0
            cy0 = gy0 + r * ch + 1.0
            cx1 = gx0 + (col + 1) * cw - 1.0
            cy1 = gy0 + (r + 1) * ch - 1.0
            tone = tones_16[r][col]
            c.rrect((cx0, cy0, cx1, cy1), fill=tone, radius=1.2, alpha=vis)
    c.rrect((gx0, gy0, gx0 + gw, gy0 + gh), outline=T.DARK, width=1.1, radius=2.0, name="before_grid", track=True)
    c.text(gx0 + gw / 2, gy0 + gh + 12.0, sb.before, size=T.LABEL_SIZE, weight=600, color=T.LABEL,
           anchor="mm", name=f"before:{sb.before}")

    # Compression progress -> right (after) narrow matrix
    comp = ease(seg(t, 0.24, 0.56))
    rw = gw / ratio
    rx0 = 192.0
    if comp > 0.01:
        # Subtle transfer arrow between grids
        arr_x0 = gx0 + gw + 12.0
        arr_x1 = rx0 - 12.0
        cur_x = lerp(arr_x0, arr_x1, comp)
        c.line([(arr_x0, gy0 + gh / 2), (cur_x, gy0 + gh / 2)], color=T.MID, width=1.1, alpha=vis * comp)

        # Quantized coarse cells (4 shades only)
        cols_r = max(2, cols_l // ratio)
        rcw = rw / cols_r
        for r in range(rows):
            for col in range(cols_r):
                src_v = tones_16[r][min(cols_l - 1, col * ratio)]
                q_v = 25 if src_v < 70 else (105 if src_v < 140 else (175 if src_v < 200 else 225))
                cx0 = rx0 + col * rcw + 0.8
                cy0 = gy0 + r * ch + 1.0
                cx1 = rx0 + (col + 1) * rcw - 0.8
                cy1 = gy0 + (r + 1) * ch - 1.0
                c.rrect((cx0, cy0, cx1, cy1), fill=q_v, radius=1.0, alpha=vis * comp)
        c.rrect((rx0, gy0, rx0 + rw, gy0 + gh), outline=T.DARK, width=1.1, radius=2.0, name="after_grid", track=True)
        c.text(rx0 + rw / 2, gy0 + gh + 12.0, sb.after, size=T.LABEL_SIZE, weight=600, color=T.DARK,
               anchor="mm", alpha=comp * vis, name=f"after:{sb.after}")

    # Memory comparison bars underneath
    bar_y = 148.0
    bar_h = 8.0
    c.rrect((gx0, bar_y - bar_h / 2, gx0 + gw, bar_y + bar_h / 2), fill=T.LIGHT, radius=3.0, alpha=vis)
    c.text(gx0 + gw + 8.0, bar_y + 0.3, sb.bar_label, size=T.LABEL_SIZE, color=T.FAINT_LABEL,
           anchor="lm", alpha=vis, name=f"bar:{sb.bar_label}")
    if comp > 0.01:
        cur_rw = lerp(gw * 0.45, rw, comp)
        c.rrect((rx0, bar_y - bar_h / 2, rx0 + cur_rw, bar_y + bar_h / 2), fill=T.DARK, radius=3.0, alpha=vis * comp)

    draw_caption(c, sb)


def _quad_bezier(p0: tuple[float, float], p1: tuple[float, float], p2: tuple[float, float], steps: int = 24) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    for i in range(steps + 1):
        u = i / steps
        v = 1.0 - u
        x = v * v * p0[0] + 2 * v * u * p1[0] + u * u * p2[0]
        y = v * v * p0[1] + 2 * v * u * p1[1] + u * u * p2[1]
        pts.append((x, y))
    return pts


def draw_window(c: Canvas, sb: Storyboard, t: float) -> None:
    """Sliding window attention: token row with moving frame and curved look-back arcs."""
    n = sb.tokens
    win = sb.window
    vis = fade_ends(t, 0.04)

    tok = 14.0
    pitch = min(22.0, (T.BASE_W - 36.0) / max(1, n))
    total_w = (n - 1) * pitch + tok
    x0 = (T.BASE_W - total_w) / 2 + tok / 2
    cy = 128.0
    xs = [x0 + i * pitch for i in range(n)]

    max_shift = n - win
    # Discrete step-and-hold motion so the window cleanly frames full tokens
    step_prog = seg(t, 0.06, 0.88) * max_shift
    step_i = min(max_shift - 1, int(step_prog)) if max_shift > 0 else 0
    step_local = step_prog - step_i
    shift_f = float(max_shift) if step_prog >= max_shift else step_i + ease(seg(step_local, 0.45, 0.92))
    head_idx = min(n - 1, int(round(shift_f)) + win - 1)

    # Frame around [shift_f .. shift_f + win - 1]
    pad = 4.5
    fx0 = x0 + shift_f * pitch - tok / 2 - pad
    fx1 = x0 + (shift_f + win - 1) * pitch + tok / 2 + pad
    fy0 = cy - tok / 2 - pad
    fy1 = cy + tok / 2 + pad

    # Curved look-back arcs from rightmost token in window to the previous win-1 tokens
    head_x = x0 + (shift_f + win - 1) * pitch
    arc_y0 = fy0 - 1.0
    for back in range(1, win):
        target_x = head_x - back * pitch
        mid_x = (head_x + target_x) / 2
        arc_h = 16.0 + back * 12.0
        pts = _quad_bezier((head_x, arc_y0), (mid_x, arc_y0 - arc_h), (target_x, arc_y0))
        arc_col = T.DARK if back <= 2 else T.MID
        c.line(pts, color=arc_col, width=1.1, alpha=vis)

    # Draw tokens
    for i, tx in enumerate(xs):
        if i < shift_f - 0.35:
            # Dropped out behind window
            c.token(tx, cy, T.PALE, size=tok, alpha=vis)
        elif i <= shift_f + win - 0.65:
            # Inside active window
            tone = T.INK if i == head_idx else T.DARK
            c.token(tx, cy, tone, size=tok, alpha=vis)
        else:
            # Future tokens not yet reached
            c.rrect((tx - tok / 2, cy - tok / 2, tx + tok / 2, cy + tok / 2),
                    fill=T.BG, outline=T.LIGHT, width=1.0, radius=T.RADIUS, alpha=vis)

    # Crisp window frame on top
    c.rrect((fx0, fy0, fx1, fy1), outline=T.DARK, width=1.3, radius=4.5, alpha=vis, name="window_frame")
    draw_caption(c, sb)


def draw_cache(c: Canvas, sb: Storyboard, t: float) -> None:
    """Prompt / Prefix caching: shared cached prefix bracket + cascading latency bars."""
    pref = sb.prefix
    suff = sb.suffix
    total = pref + suff
    runs = sb.runs or ["1st ask", "2nd ask", "3rd ask"]
    vis = fade_ends(t, 0.04)

    tok = 14.0
    pitch = min(20.0, (T.BASE_W - 44.0) / max(1, total))
    x0 = 24.0 + tok / 2
    row_y = 66.0
    xs = [x0 + i * pitch for i in range(total)]

    # Timeline: 3 runs animate in sequence
    # Run 0 (1st ask): 0.04..0.38 -> scans all tokens (full bar)
    # Run 1 (2nd ask): 0.42..0.64 -> prefix stays cached grey, only suffix computes (short bar)
    # Run 2 (3rd ask): 0.68..0.88 -> prefix stays cached grey, only suffix computes (short bar)
    r0 = ease(seg(t, 0.04, 0.36))
    r1 = ease(seg(t, 0.42, 0.62)) if len(runs) >= 2 else 0.0
    r2 = ease(seg(t, 0.68, 0.86)) if len(runs) >= 3 else 0.0

    # Determine which tokens are currently highlighted
    for i, tx in enumerate(xs):
        is_prefix = i < pref
        if t < 0.38:
            # First pass computes every token left-to-right
            prog = r0 * total
            if i < int(prog):
                tone = T.MID if is_prefix else T.INK
                c.token(tx, row_y, tone, size=tok, alpha=vis)
            elif i == int(prog) and r0 > 0.01:
                c.token(tx, row_y, T.INK, size=tok, alpha=vis)
                c.line([(tx - tok / 2, row_y + tok / 2 + 3.0), (tx + tok / 2, row_y + tok / 2 + 3.0)],
                       color=T.INK, width=1.4, alpha=vis)
            else:
                c.rrect((tx - tok / 2, row_y - tok / 2, tx + tok / 2, row_y + tok / 2),
                        fill=T.BG, outline=T.DARK, width=1.0, radius=T.RADIUS, alpha=vis)
        else:
            if is_prefix:
                c.token(tx, row_y, T.MID, size=tok, alpha=vis)
            else:
                # Suffix flashes ink on each repeat run
                active_run = (0.42 <= t <= 0.62) or (0.68 <= t <= 0.86)
                tone = T.INK if active_run else T.DARK
                c.token(tx, row_y, tone, size=tok, alpha=vis)

    # Cached prefix bracket (appears once 1st pass finishes prefix)
    br_a = ease(seg(t, 0.28, 0.36)) * vis
    if br_a > 0.02:
        bx0 = xs[0] - tok / 2
        bx1 = xs[pref - 1] + tok / 2
        by = row_y + tok / 2 + 5.0
        c.line([(bx0, by - 2.5), (bx0, by), (bx1, by), (bx1, by - 2.5)], color=T.MID, width=1.0, alpha=br_a)
        c.text((bx0 + bx1) / 2, by + 8.0, sb.prefix_label, size=T.LABEL_SIZE - 0.5, color=T.FAINT_LABEL,
               anchor="mm", alpha=br_a, name=f"prefix:{sb.prefix_label}")

    # Cascading work/latency bars
    bar_x0 = 74.0
    full_w = 166.0
    short_w = max(28.0, full_w * (suff / total))
    bar_h = 8.0
    bar_ys = [116.0, 136.0, 156.0]
    bar_progs = [r0, r1, r2]
    bar_widths = [full_w, short_w, short_w]

    for idx, label in enumerate(runs):
        bp = bar_progs[idx]
        if bp <= 0.01:
            continue
        by = bar_ys[idx]
        c.text(bar_x0 - 8.0, by + 0.3, label, size=T.LABEL_SIZE, color=T.LABEL, anchor="rm",
               alpha=min(1.0, bp * 3.0) * vis, name=f"run:{label}")
        bw = max(4.0, bar_widths[idx] * bp)
        c.rrect((bar_x0, by - bar_h / 2, bar_x0 + bw, by + bar_h / 2), fill=T.INK, radius=3.0, alpha=vis)

    draw_caption(c, sb)


def draw_route(c: Canvas, sb: Storyboard, t: float) -> None:
    """Model routing: diamond router splits easy requests to small model and hard to big model."""
    vis = fade_ends(t, 0.04)
    rx, ry = 76.0, 108.0
    dr = 9.0

    sx, sy, sw, sh = 164.0, 72.0, 54.0, 24.0
    bx, by, bw, bh = 164.0, 144.0, 58.0, 32.0

    # Branch paths
    c.line([(16.0, ry), (rx - dr, ry)], color=T.HAIRLINE, width=1.0)
    c.line([(rx + dr * 0.5, ry - dr * 0.5), (sx - sw / 2, sy)], color=T.HAIRLINE, width=1.0)
    c.line([(sx + sw / 2, sy), (248.0, sy)], color=T.HAIRLINE, width=1.0)
    c.line([(rx + dr * 0.5, ry + dr * 0.5), (bx - bw / 2, by)], color=T.HAIRLINE, width=1.0)
    c.line([(bx + bw / 2, by), (248.0, by)], color=T.HAIRLINE, width=1.0)

    # Branch labels clear of lines
    c.text(106.0, 68.0, sb.easy_label, size=T.LABEL_SIZE, color=T.FAINT_LABEL, anchor="mm", name=f"easy:{sb.easy_label}")
    c.text(106.0, 148.0, sb.hard_label, size=T.LABEL_SIZE, color=T.FAINT_LABEL, anchor="mm", name=f"hard:{sb.hard_label}")

    # Diamond router
    diamond = [(rx, ry - dr), (rx + dr, ry), (rx, ry + dr), (rx - dr, ry), (rx, ry - dr)]
    c.draw.polygon([(c.p(x), c.p(y)) for x, y in diamond[:-1]], fill=T.grey(T.BG))
    c.line(diamond, color=T.DARK, width=1.2)

    # Small (outlined) and Big (solid ink) model boxes
    c.rrect((sx - sw / 2, sy - sh / 2, sx + sw / 2, sy + sh / 2), fill=T.BG, outline=T.DARK,
            width=1.1, radius=T.BOX_RADIUS, name="small_box", track=True)
    c.text(sx, sy + 0.3, sb.small_label, size=T.LABEL_SIZE, weight=600, color=T.DARK,
           anchor="mm", name=f"small:{sb.small_label}", owner="small_box")

    c.rrect((bx - bw / 2, by - bh / 2, bx + bw / 2, by + bh / 2), fill=T.INK,
            radius=T.BOX_RADIUS, name="big_box", track=True)
    c.text(bx, by - 3.0, sb.big_label, size=T.LABEL_SIZE, weight=600, color=255,
           anchor="mm", name=f"big:{sb.big_label}", owner="big_box")

    # 3 sequential requests: easy, hard, easy
    reqs = [("easy", 0.0, 0.32), ("hard", 0.33, 0.68), ("easy", 0.69, 0.99)]
    for kind, t0, t1 in reqs:
        if not (t0 <= t <= t1):
            continue
        p = (t - t0) / (t1 - t0)
        tok_sz = 6.5 if kind == "easy" else 11.5
        if p < 0.28:
            # Approach router
            u = ease(p / 0.28)
            c.token(lerp(20.0, rx - dr - 4.0, u), ry, T.INK, size=tok_sz, alpha=vis)
        elif p < 0.56:
            # Route to target box
            u = ease((p - 0.28) / 0.28)
            tx = lerp(rx + dr, (sx - sw / 2) if kind == "easy" else (bx - bw / 2), u)
            ty = lerp(ry, sy if kind == "easy" else by, u)
            c.token(tx, ty, T.INK, size=tok_sz, alpha=vis)
        elif p < 0.72:
            # Processing inside box
            if kind == "hard":
                # Subtle 3 dots inside big box
                for di in range(3):
                    dot_a = 0.4 + 0.6 * math.sin(((p - 0.56) / 0.16) * math.pi + di * 0.8) ** 2
                    c.circle(bx - 7.0 + di * 7.0, by + 7.5, 1.8, fill=255, alpha=dot_a * vis)
        else:
            # Exit right
            u = ease((p - 0.72) / 0.28)
            ex = lerp((sx + sw / 2 + 4.0) if kind == "easy" else (bx + bw / 2 + 4.0), 244.0, u)
            ey = sy if kind == "easy" else by
            c.circle(ex, ey, tok_sz / 2.2, fill=T.INK, alpha=(1.0 - seg(p, 0.90, 1.0)) * vis)

    draw_caption(c, sb)


DRAWERS = {
    "flow": draw_flow,
    "compare": draw_compare,
    "gate": draw_gate,
    "loop": draw_loop,
    "batch": draw_batch,
    "experts": draw_experts,
    "speculate": draw_speculate,
    "compress": draw_compress,
    "window": draw_window,
    "cache": draw_cache,
    "route": draw_route,
}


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
