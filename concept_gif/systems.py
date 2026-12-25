"""v2 engineering and systems templates in the same greyscale explainer style."""
from __future__ import annotations

from . import theme as T
from .renderer import Canvas, _arrow_head, draw_caption, ease, fade_ends, lerp, node_box, seg
from .schema import Storyboard


def _edge(c: Canvas, x0: float, y0: float, x1: float, y1: float, alpha: float = 1.0) -> None:
    c.line([(x0, y0), (x1, y1)], color=T.HAIRLINE, width=1.0, alpha=alpha)
    _arrow_head(c, x1, y1, x1 - x0, y1 - y0, s=3.2, color=T.MID, alpha=alpha)


def _packet(c: Canvas, x: float, y: float, vis: float, size: float = 7.0) -> None:
    c.token(x, y, T.INK, size=size, alpha=vis)


def draw_edge_cache_swr(c: Canvas, sb: Storyboard, t: float) -> None:
    """CDN / edge cache: fresh hit, then stale serve with async revalidate."""
    vis = fade_ends(t, 0.04)
    client = (40.0, 108.0, 50.0, 24.0)
    edge = (132.0, 108.0, 50.0, 24.0)
    origin = (224.0, 108.0, 50.0, 24.0)
    boxes = (("Client", client, "n0"), ("Edge", edge, "n1"), ("Origin", origin, "n2"))

    _edge(c, client[0] + client[2] / 2, client[1], edge[0] - edge[2] / 2, edge[1], vis)
    _edge(c, edge[0] + edge[2] / 2, edge[1], origin[0] - origin[2] / 2, origin[1], vis)
    # return / revalidate lanes sit clear of the boxes
    c.line([(edge[0] - 18.0, 88.0), (client[0] + 18.0, 88.0)], color=T.HAIRLINE, width=1.0, alpha=vis)
    c.line([(edge[0] + 18.0, 128.0), (origin[0] - 18.0, 128.0)], color=T.HAIRLINE, width=1.0, alpha=vis)

    active = {"n0": 0.0, "n1": 0.0, "n2": 0.0}
    status = ""
    px = py = None

    if t < 0.46:
        p = seg(t, 0.06, 0.42)
        if p < 0.45:
            u = ease(p / 0.45)
            px = lerp(client[0] + 29.0, edge[0] - 29.0, u)
            py = 108.0
            active["n0"] = 1.0
            status = "request"
        elif p < 0.62:
            active["n1"] = 1.0
            status = "hit"
        else:
            u = ease((p - 0.62) / 0.38)
            px = lerp(edge[0] - 29.0, client[0] + 29.0, u)
            py = 88.0
            active["n0"] = 1.0
            active["n1"] = 1.0
            status = "hit"
    else:
        p = seg(t, 0.48, 0.94)
        if p < 0.22:
            u = ease(p / 0.22)
            px = lerp(client[0] + 29.0, edge[0] - 29.0, u)
            py = 108.0
            active["n0"] = 1.0
            status = "request"
        elif p < 0.42:
            u = ease((p - 0.22) / 0.20)
            px = lerp(edge[0] - 29.0, client[0] + 29.0, u)
            py = 88.0
            active["n1"] = 1.0
            status = "stale"
        elif p < 0.70:
            u = ease((p - 0.42) / 0.28)
            px = lerp(edge[0] + 29.0, origin[0] - 29.0, u)
            py = 128.0
            active["n1"] = 1.0
            active["n2"] = 1.0
            status = "revalidate"
        else:
            u = ease((p - 0.70) / 0.30)
            px = lerp(origin[0] - 29.0, edge[0] + 29.0, u)
            py = 128.0
            active["n1"] = 1.0
            active["n2"] = 0.4
            status = "refresh"

    for label, (cx, cy, w, h), name in boxes:
        node_box(c, cx, cy, label, w, h, active[name], name)
    if px is not None and py is not None:
        _packet(c, px, py, vis)
    if status:
        c.text(132.0, 58.0, status, size=T.LABEL_SIZE, color=T.LABEL, anchor="mm", name=f"status:{status}", alpha=vis)
    mark = "fresh" if t < 0.50 or t >= 0.82 else "stale"
    c.text(132.0, 148.0, mark, size=T.LABEL_SIZE - 0.5, color=T.FAINT_LABEL, anchor="mm", name=f"mark:{mark}", alpha=vis)
    draw_caption(c, sb)


def draw_circuit_breaker(c: Canvas, sb: Storyboard, t: float) -> None:
    """Closed -> Open -> Half-open state machine with a recovery probe."""
    vis = fade_ends(t, 0.04)
    states = [("Closed", 52.0), ("Open", 132.0), ("Half-open", 212.0)]
    cy = 78.0
    w, h = 58.0, 24.0

    if t < 0.34:
        current = 0
        phase = "passing"
    elif t < 0.62:
        current = 1
        phase = "tripped"
    elif t < 0.84:
        current = 2
        phase = "probe"
    else:
        current = 0
        phase = "closed"

    for i in range(2):
        _edge(c, states[i][1] + w / 2, cy, states[i + 1][1] - w / 2, cy, vis)
    c.line([(212.0, cy + h / 2 + 2.0), (212.0, 124.0), (52.0, 124.0), (52.0, cy + h / 2 + 2.0)],
           color=T.HAIRLINE, width=1.0, alpha=vis)

    for i, (label, cx) in enumerate(states):
        node_box(c, cx, cy, label, w, h, 1.0 if i == current else 0.0, name=f"st{i}")

    lane_y = 154.0
    c.line([(24.0, lane_y), (240.0, lane_y)], color=T.HAIRLINE, width=1.0, alpha=vis)
    c.text(24.0, 142.0, "calls", size=T.LABEL_SIZE - 0.5, color=T.FAINT_LABEL, anchor="lm", name="calls", alpha=vis)

    if current == 0:
        u = (t * 3.2) % 1.0
        _packet(c, lerp(28.0, 236.0, u), lane_y, vis)
        if 0.18 < t < 0.34:
            nfail = 1 if t < 0.24 else (2 if t < 0.30 else 3)
            for i in range(nfail):
                c.cross(150.0 + i * 12.0, 142.0, s=3.4, alpha=vis)
    elif current == 1:
        c.rrect((124.0, lane_y - 10.0, 140.0, lane_y + 10.0), fill=T.PALE, outline=T.DARK, width=1.0,
                radius=2.0, name="bar", track=True, alpha=vis)
        u = ease(seg(t, 0.36, 0.58))
        x = lerp(28.0, 116.0, min(1.0, u * 1.4)) if u < 0.7 else lerp(116.0, 70.0, (u - 0.7) / 0.3)
        _packet(c, x, lane_y, vis)
        c.cross(132.0, lane_y - 16.0, s=4.0, alpha=vis)
    else:
        u = ease(seg(t, 0.64, 0.82))
        _packet(c, lerp(28.0, 236.0, u), lane_y, vis)
        c.text(132.0, 142.0, "probe", size=T.LABEL_SIZE, color=T.LABEL, anchor="mm", name="probe", alpha=vis)

    c.text(132.0, 50.0, phase, size=T.LABEL_SIZE, color=T.LABEL, anchor="mm", name=f"phase:{phase}", alpha=vis)
    draw_caption(c, sb)


def draw_rag_pipeline(c: Canvas, sb: Storyboard, t: float) -> None:
    """Query -> Embed -> Vector search -> Rerank -> Context + LLM answer."""
    vis = fade_ends(t, 0.04)
    labels = ["Query", "Embed", "Search", "Rerank", "Answer"]
    n = len(labels)
    left, right = 12.0, T.BASE_W - 12.0
    gap = 10.0
    w = (right - left - gap * (n - 1)) / n
    h = 24.0
    cy = 92.0
    centers = [left + w / 2 + i * (w + gap) for i in range(n)]

    travel_end = 0.78
    hop = travel_end / (n - 1)
    pos = None
    active_until = -1.0
    if t < travel_end:
        k = min(n - 2, int(t / hop))
        local = (t - k * hop) / hop
        move = ease(seg(local, 0.22, 1.0))
        ax = centers[k] + w / 2
        bx = centers[k + 1] - w / 2
        pos = lerp(ax, bx, move)
        active_until = k + (1 if local >= 0.18 else 0)
    else:
        active_until = n - 1

    for i in range(n - 1):
        _edge(c, centers[i] + w / 2, cy, centers[i + 1] - w / 2, cy, vis)
    for i, label in enumerate(labels):
        node_box(c, centers[i], cy, label, w, h, 1.0 if i <= active_until else 0.0, name=f"rag{i}")
    if pos is not None:
        _packet(c, pos, cy, vis, size=6.5)

    ctx_a = ease(seg(t, 0.70, 0.82)) * vis
    if ctx_a > 0.02:
        c.rrect((86.0, 128.0, 178.0, 148.0), fill=T.BG, outline=T.DARK, width=1.0, radius=T.BOX_RADIUS,
                name="ctx", track=True, alpha=ctx_a)
        c.text(132.0, 138.3, "Context", size=T.LABEL_SIZE, weight=600, color=T.DARK, anchor="mm",
               name="label:Context", owner="ctx", alpha=ctx_a)
        c.line([(centers[3], cy + h / 2), (centers[3], 138.0), (178.0, 138.0)], color=T.HAIRLINE, width=1.0, alpha=ctx_a)
        _arrow_head(c, 178.0, 138.0, -1.0, 0.0, s=3.2, color=T.MID, alpha=ctx_a)
        c.line([(178.0, 138.0), (centers[4], 138.0), (centers[4], cy + h / 2)], color=T.HAIRLINE, width=1.0, alpha=ctx_a)
        _arrow_head(c, centers[4], cy + h / 2, 0.0, -1.0, s=3.2, color=T.MID, alpha=ctx_a)
    draw_caption(c, sb)


def draw_event_queue_worker(c: Canvas, sb: Storyboard, t: float) -> None:
    """Producer -> queue -> worker pool; a failed job retries, then dead-letters."""
    vis = fade_ends(t, 0.04)
    prod = (38.0, 72.0, 52.0, 24.0)
    queue = (112.0, 72.0, 48.0, 24.0)
    worker = (200.0, 72.0, 52.0, 24.0)
    dlq = (200.0, 156.0, 52.0, 24.0)

    _edge(c, prod[0] + prod[2] / 2, prod[1], queue[0] - queue[2] / 2, queue[1], vis)
    _edge(c, queue[0] + queue[2] / 2, queue[1], worker[0] - worker[2] / 2, worker[1], vis)
    # DLQ drop on the right of the worker slots
    c.line([(240.0, worker[1] + worker[3] / 2), (240.0, dlq[1]), (dlq[0] + dlq[2] / 2, dlq[1])],
           color=T.HAIRLINE, width=1.0, alpha=vis)
    _arrow_head(c, dlq[0] + dlq[2] / 2, dlq[1], -1.0, 0.0, s=3.2, color=T.MID, alpha=vis)

    slots = [(168.0, 108.0), (190.0, 108.0), (212.0, 108.0)]
    for i, (sx, sy) in enumerate(slots):
        c.rrect((sx - 9.0, sy - 7.0, sx + 9.0, sy + 7.0), fill=T.BG, outline=T.DARK, width=1.0,
                radius=2.0, name=f"slot{i}", track=True, alpha=vis)

    active = {"p": 0.0, "q": 0.0, "w": 0.0, "d": 0.0}
    px = py = None
    note = ""
    if t < 0.40:
        p = seg(t, 0.05, 0.38)
        active["p"] = 1.0
        if p < 0.35:
            px, py = lerp(prod[0] + 30.0, queue[0] - 28.0, ease(p / 0.35)), 72.0
            note = "enqueue"
        elif p < 0.55:
            active["q"] = 1.0
            note = "queued"
        elif p < 0.85:
            active["q"] = 1.0
            active["w"] = 1.0
            px = lerp(queue[0] + 28.0, worker[0] - 30.0, ease((p - 0.55) / 0.30))
            py = 72.0
            note = "deliver"
        else:
            active["w"] = 1.0
            note = "done"
            c.check(worker[0] + 32.0, 72.0, s=4.5, alpha=vis)
    else:
        p = seg(t, 0.42, 0.94)
        active["p"] = 1.0
        if p < 0.18:
            px, py = lerp(prod[0] + 30.0, queue[0] - 28.0, ease(p / 0.18)), 72.0
            note = "enqueue"
        elif p < 0.34:
            active["q"] = 1.0
            active["w"] = 1.0
            px = lerp(queue[0] + 28.0, worker[0] - 30.0, ease((p - 0.18) / 0.16))
            py = 72.0
            note = "fail"
        elif p < 0.52:
            active["q"] = 1.0
            active["w"] = 1.0
            px = lerp(worker[0] - 30.0, queue[0] + 28.0, ease((p - 0.34) / 0.18))
            py = 90.0
            note = "retry"
        elif p < 0.70:
            active["q"] = 1.0
            active["w"] = 1.0
            px = lerp(queue[0] + 28.0, worker[0] - 30.0, ease((p - 0.52) / 0.18))
            py = 72.0
            note = "retry"
        else:
            active["w"] = 1.0
            active["d"] = 1.0
            u = ease((p - 0.70) / 0.30)
            if u < 0.45:
                px, py = 240.0, lerp(worker[1] + 16.0, 132.0, u / 0.45)
            else:
                px, py = lerp(240.0, dlq[0] + dlq[2] / 2 + 8.0, (u - 0.45) / 0.55), dlq[1] - 16.0
            note = "dead-letter"

    node_box(c, prod[0], prod[1], "Producer", prod[2], prod[3], active["p"], "prod")
    node_box(c, queue[0], queue[1], "Queue", queue[2], queue[3], active["q"], "queue")
    node_box(c, worker[0], worker[1], "Workers", worker[2], worker[3], active["w"], "work")
    node_box(c, dlq[0], dlq[1], "DLQ", dlq[2], dlq[3], active["d"], "dlq")
    if active["w"] > 0.5:
        c.token(slots[0][0], slots[0][1], T.INK, size=8.0, alpha=vis)
    if px is not None and py is not None:
        _packet(c, px, py, vis)
    if note:
        c.text(112.0, 48.0, note, size=T.LABEL_SIZE, color=T.LABEL, anchor="mm", name=f"note:{note}", alpha=vis)
    draw_caption(c, sb)


def draw_rsi_loop(c: Canvas, sb: Storyboard, t: float) -> None:
    """Evolutionary coding loop: base, propose, score gate, keep or revert, next champion."""
    vis = fade_ends(t, 0.04)
    nodes = {
        "base": ("Base", 46.0, 72.0),
        "propose": ("Propose", 132.0, 72.0),
        "score": ("Score", 218.0, 72.0),
        "keep": ("Keep", 176.0, 142.0),
        "revert": ("Revert", 72.0, 142.0),
    }
    w, h = 52.0, 22.0

    _edge(c, 46.0 + w / 2, 72.0, 132.0 - w / 2, 72.0, vis)
    _edge(c, 132.0 + w / 2, 72.0, 218.0 - w / 2, 72.0, vis)
    _edge(c, 218.0, 72.0 + h / 2, 176.0, 142.0 - h / 2, vis)
    _edge(c, 200.0, 72.0 + h / 2, 90.0, 142.0 - h / 2, vis)
    _edge(c, 176.0 - w / 2, 142.0, 72.0 + w / 2, 142.0, vis)
    c.line([(72.0, 142.0 - h / 2), (46.0, 72.0 + h / 2)], color=T.HAIRLINE, width=1.0, alpha=vis)

    if t < 0.50:
        p = seg(t, 0.04, 0.48)
        keep = True
        path = [("base", "propose"), ("propose", "score"), ("score", "keep")]
    else:
        p = seg(t, 0.52, 0.96)
        keep = False
        path = [("base", "propose"), ("propose", "score"), ("score", "revert")]

    hop = 1.0 / len(path)
    k = min(len(path) - 1, int(p / hop)) if p < 0.999 else len(path) - 1
    local = 0.0 if p >= 0.999 else (p - k * hop) / hop
    src_id, dst_id = path[k]
    current = src_id if local < 0.35 else dst_id
    a = nodes[src_id]
    b = nodes[dst_id]
    # travel in the gap: start just outside source, end just outside dest
    ax, ay = a[1], a[2]
    bx, by = b[1], b[2]
    dx, dy = bx - ax, by - ay
    length = max(1.0, (dx * dx + dy * dy) ** 0.5)
    ux, uy = dx / length, dy / length
    start = (ax + ux * 30.0, ay + uy * 16.0)
    end = (bx - ux * 30.0, by - uy * 16.0)
    move = ease(seg(local, 0.20, 0.90))
    px = lerp(start[0], end[0], move)
    py = lerp(start[1], end[1], move)

    for nid, (label, cx, cy) in nodes.items():
        node_box(c, cx, cy, label, w, h, 1.0 if nid == current else 0.0, name=f"rsi:{nid}")
    if 0.04 < t < 0.96 and 0.20 <= local <= 0.90:
        _packet(c, px, py, vis, size=6.5)

    verdict = "keep" if keep else "revert"
    if (keep and t > 0.32) or ((not keep) and t > 0.80):
        c.text(132.0, 168.0, verdict, size=T.LABEL_SIZE, color=T.LABEL, anchor="mm",
               name=f"verdict:{verdict}", alpha=vis)
    champ = "champ 2" if t >= 0.48 else "champ 1"
    c.text(132.0, 48.0, champ, size=T.LABEL_SIZE, color=T.FAINT_LABEL, anchor="mm", name=champ, alpha=vis)
    draw_caption(c, sb)
