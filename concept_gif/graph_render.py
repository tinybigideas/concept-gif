"""Render a declarative graph spec as a looping greyscale explainer GIF."""
from __future__ import annotations

import math

from . import theme as T
from .graph import GraphNode, GraphSpec
from .renderer import Canvas, _arrow_head, draw_title, ease, fade_ends, lerp, node_box, seg


def _node_map(spec: GraphSpec) -> dict[str, GraphNode]:
    return {n.id: n for n in spec.nodes}


def _border_point(src: GraphNode, dst: GraphNode) -> tuple[float, float, float, float]:
    sx, sy = float(src.x or 0.0), float(src.y or 0.0)
    dx, dy = float(dst.x or 0.0), float(dst.y or 0.0)
    vx, vy = dx - sx, dy - sy
    length = math.hypot(vx, vy) or 1.0
    ux, uy = vx / length, vy / length
    # leave from the box edge along the centre-to-centre line
    def exit_pt(node: GraphNode, sign: float) -> tuple[float, float]:
        hw, hh = node.w / 2.0, node.h / 2.0
        tx = hw / abs(ux) if abs(ux) > 1e-6 else 1e9
        ty = hh / abs(uy) if abs(uy) > 1e-6 else 1e9
        t = min(tx, ty) + 1.5
        return float(node.x or 0.0) + sign * ux * t, float(node.y or 0.0) + sign * uy * t

    x0, y0 = exit_pt(src, 1.0)
    x1, y1 = exit_pt(dst, -1.0)
    return x0, y0, x1, y1


def draw_footer(c: Canvas, spec: GraphSpec, alpha: float = 1.0) -> None:
    if spec.footer:
        y = 186.0
        c.text(T.BASE_W / 2, y, spec.footer, size=T.LABEL_SIZE - 0.5, weight=T.LABEL_WEIGHT,
               color=T.FAINT_LABEL, anchor="mm", alpha=alpha, name="footer")


def draw_graph(c: Canvas, spec: GraphSpec, t: float) -> None:
    vis = fade_ends(t, 0.04)
    nodes = _node_map(spec)
    steps = spec.steps or []
    n_steps = max(1, len(steps))
    idx = min(n_steps - 1, int(t * n_steps))
    local = (t * n_steps) - idx
    step = steps[idx] if steps else None
    highlight = set(step.highlight) if step else set()

    for edge in spec.edges:
        src, dst = nodes.get(edge.src), nodes.get(edge.dst)
        if not src or not dst:
            continue
        x0, y0, x1, y1 = _border_point(src, dst)
        c.line([(x0, y0), (x1, y1)], color=T.HAIRLINE, width=1.0, alpha=vis)
        _arrow_head(c, x1, y1, x1 - x0, y1 - y0, s=3.2, color=T.MID, alpha=vis)
        if edge.label:
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2 - 8.0
            c.text(mx, my, edge.label, size=T.LABEL_SIZE - 0.5, color=T.FAINT_LABEL, anchor="mm",
                   name=f"edge:{edge.src}:{edge.dst}", alpha=vis)

    for node in spec.nodes:
        active = 1.0 if node.id in highlight else 0.0
        node_box(c, float(node.x or 0.0), float(node.y or 0.0), node.label, node.w, node.h, active, name=f"g:{node.id}")

    if step and step.packet:
        src, dst = nodes.get(step.packet.src), nodes.get(step.packet.dst)
        if src and dst:
            x0, y0, x1, y1 = _border_point(src, dst)
            u = ease(seg(local, 0.12, 0.88))
            c.token(lerp(x0, x1, u), lerp(y0, y1, u), T.INK, size=7.0, alpha=vis)

    caption = step.caption if step and step.caption else spec.caption
    if caption:
        y = 168.0 if spec.footer else 186.0
        c.text(T.BASE_W / 2, y, caption, size=T.LABEL_SIZE, weight=T.LABEL_WEIGHT,
               color=T.FAINT_LABEL, anchor="mm", alpha=vis, name="caption")
    draw_footer(c, spec, alpha=vis)


def draw_graph_frame(c: Canvas, spec: GraphSpec, t: float) -> None:
    draw_title(c, spec)  # type: ignore[arg-type]
    draw_graph(c, spec, t)
