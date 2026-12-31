"""Declarative graph specs: nodes, directed edges, packets, captions, footer."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .schema import (
    MAX_CAPTION_CHARS,
    MAX_CAPTION_WORDS,
    MAX_TITLE_CHARS,
    MAX_TITLE_WORDS,
    SpecError,
    _check_text,
    _label,
)

GRAPH_FIELDS = {
    "title",
    "template",
    "nodes",
    "edges",
    "steps",
    "caption",
    "footer",
    "fps",
    "duration",
    "width",
    "height",
    "scale",
}
NODE_FIELDS = {"id", "label", "x", "y", "w", "h"}
EDGE_FIELDS = {"from", "to", "label"}
STEP_FIELDS = {"highlight", "packet", "caption"}
PACKET_FIELDS = {"from", "to"}

MIN_NODES = 2
MAX_NODES = 8
MIN_FPS = 8
MAX_FPS = 30
MIN_DURATION = 2.0
MAX_DURATION = 12.0
MIN_WIDTH = 132
MAX_WIDTH = 1056
MIN_HEIGHT = 99
MAX_HEIGHT = 792


def is_graph_data(data: Any) -> bool:
    if not isinstance(data, dict):
        return False
    if data.get("template") == "graph":
        return True
    return "nodes" in data and "template" not in data


@dataclass
class GraphNode:
    id: str
    label: str
    x: float | None = None
    y: float | None = None
    w: float = 48.0
    h: float = 24.0


@dataclass
class GraphEdge:
    src: str
    dst: str
    label: str = ""


@dataclass
class GraphPacket:
    src: str
    dst: str


@dataclass
class GraphStep:
    highlight: list[str] = field(default_factory=list)
    packet: GraphPacket | None = None
    caption: str = ""


@dataclass
class GraphSpec:
    title: str
    template: str = "graph"
    nodes: list[GraphNode] = field(default_factory=list)
    edges: list[GraphEdge] = field(default_factory=list)
    steps: list[GraphStep] = field(default_factory=list)
    caption: str = ""
    footer: str = ""
    fps: int = 20
    duration: float = 6.0
    width: int = 792
    height: int = 594
    scale: int = 3

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "title": self.title,
            "template": "graph",
            "nodes": [_node_dict(n) for n in self.nodes],
            "edges": [_edge_dict(e) for e in self.edges],
        }
        if self.steps:
            d["steps"] = [_step_dict(s) for s in self.steps]
        if self.caption:
            d["caption"] = self.caption
        if self.footer:
            d["footer"] = self.footer
        d["fps"] = self.fps
        d["duration"] = self.duration
        d["width"] = self.width
        d["height"] = self.height
        return d


def _node_dict(n: GraphNode) -> dict[str, Any]:
    d: dict[str, Any] = {"id": n.id, "label": n.label}
    if n.x is not None:
        d["x"] = n.x
    if n.y is not None:
        d["y"] = n.y
    if n.w != 48.0:
        d["w"] = n.w
    if n.h != 24.0:
        d["h"] = n.h
    return d


def _edge_dict(e: GraphEdge) -> dict[str, Any]:
    d: dict[str, Any] = {"from": e.src, "to": e.dst}
    if e.label:
        d["label"] = e.label
    return d


def _step_dict(s: GraphStep) -> dict[str, Any]:
    d: dict[str, Any] = {}
    if s.highlight:
        d["highlight"] = list(s.highlight)
    if s.packet:
        d["packet"] = {"from": s.packet.src, "to": s.packet.dst}
    if s.caption:
        d["caption"] = s.caption
    return d


def _unknown(data: dict[str, Any], allowed: set[str], prefix: str, errors: list[str]) -> None:
    for k in sorted(set(map(str, data)) - allowed):
        errors.append(f"unknown field '{prefix}{k}'")


def _as_float(value: Any, name: str, errors: list[str]) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        errors.append(f"{name} must be a number")
        return None
    return float(value)


def _as_int(value: Any, name: str, lo: int, hi: int, default: int, errors: list[str]) -> int:
    if value is None:
        return default
    if not isinstance(value, int) or isinstance(value, bool) or not (lo <= value <= hi):
        errors.append(f"{name} must be an integer between {lo} and {hi}")
        return default
    return value


def validate_graph(data: Any) -> GraphSpec:
    """Validate a parsed graph spec and return a GraphSpec, or raise SpecError."""
    errors: list[str] = []
    if not isinstance(data, dict):
        raise SpecError(["graph spec must be a JSON/YAML object"])
    _unknown(data, GRAPH_FIELDS, "", errors)

    title = _check_text(data.get("title"), "title", MAX_TITLE_WORDS, MAX_TITLE_CHARS, errors)
    template = data.get("template", "graph")
    if template not in (None, "graph"):
        errors.append("graph template must be 'graph'")

    caption = _check_text(data.get("caption"), "caption", MAX_CAPTION_WORDS, MAX_CAPTION_CHARS, errors, required=False)
    footer = _check_text(data.get("footer"), "footer", MAX_CAPTION_WORDS, MAX_CAPTION_CHARS, errors, required=False)

    fps = data.get("fps", 20)
    if not isinstance(fps, int) or isinstance(fps, bool) or not (MIN_FPS <= fps <= MAX_FPS):
        errors.append(f"fps must be an integer between {MIN_FPS} and {MAX_FPS}")
        fps = 20

    duration = data.get("duration", 6.0)
    if not isinstance(duration, (int, float)) or isinstance(duration, bool) or not (
        MIN_DURATION <= float(duration) <= MAX_DURATION
    ):
        errors.append("duration must be a number between 2 and 12 seconds")
        duration = 6.0
    duration = float(duration)

    scale = _as_int(data.get("scale"), "scale", 1, 4, 3, errors)
    width = data.get("width")
    height = data.get("height")
    if width is None and height is None:
        width_i, height_i = 264 * scale, 198 * scale
    else:
        if width is None:
            errors.append("width is required when height is set")
            width = 264 * scale
        if height is None:
            errors.append("height is required when width is set")
            height = 198 * scale
        width_i = _as_int(width, "width", MIN_WIDTH, MAX_WIDTH, 264 * scale, errors)
        height_i = _as_int(height, "height", MIN_HEIGHT, MAX_HEIGHT, 198 * scale, errors)
        if width_i * 198 != height_i * 264:
            errors.append("width and height must keep the 4:3 canvas (for example 792x594)")

    raw_nodes = data.get("nodes")
    if not isinstance(raw_nodes, list):
        errors.append("graph needs a 'nodes' list")
        raw_nodes = []
    if not (MIN_NODES <= len(raw_nodes) <= MAX_NODES):
        errors.append(f"graph needs {MIN_NODES}-{MAX_NODES} nodes")

    nodes: list[GraphNode] = []
    ids: set[str] = set()
    for i, raw in enumerate(raw_nodes):
        if not isinstance(raw, dict):
            errors.append(f"nodes[{i}] must be an object with id and label")
            continue
        _unknown(raw, NODE_FIELDS, f"nodes[{i}].", errors)
        nid = raw.get("id")
        if not isinstance(nid, str) or not nid.strip():
            errors.append(f"nodes[{i}].id is required")
            nid = f"n{i}"
        nid = nid.strip()
        if nid in ids:
            errors.append(f"nodes[{i}].id '{nid}' is duplicated")
        ids.add(nid)
        label = _label(raw.get("label", nid), f"nodes[{i}].label", errors)
        x = _as_float(raw.get("x"), f"nodes[{i}].x", errors)
        y = _as_float(raw.get("y"), f"nodes[{i}].y", errors)
        w = _as_float(raw.get("w"), f"nodes[{i}].w", errors)
        h = _as_float(raw.get("h"), f"nodes[{i}].h", errors)
        nodes.append(GraphNode(nid, label, x, y, 48.0 if w is None else w, 24.0 if h is None else h))

    raw_edges = data.get("edges", [])
    if raw_edges is None:
        raw_edges = []
    if not isinstance(raw_edges, list):
        errors.append("edges must be a list")
        raw_edges = []
    edges: list[GraphEdge] = []
    for i, raw in enumerate(raw_edges):
        if not isinstance(raw, dict):
            errors.append(f"edges[{i}] must be an object with from and to")
            continue
        _unknown(raw, EDGE_FIELDS, f"edges[{i}].", errors)
        src = raw.get("from")
        dst = raw.get("to")
        if not isinstance(src, str) or src not in ids:
            errors.append(f"edges[{i}].from must name an existing node")
            src = src if isinstance(src, str) else ""
        if not isinstance(dst, str) or dst not in ids:
            errors.append(f"edges[{i}].to must name an existing node")
            dst = dst if isinstance(dst, str) else ""
        if src and dst and src == dst:
            errors.append(f"edges[{i}] cannot loop a node to itself")
        label = ""
        if raw.get("label"):
            label = _label(raw.get("label"), f"edges[{i}].label", errors)
        edges.append(GraphEdge(str(src), str(dst), label))

    raw_steps = data.get("steps")
    steps: list[GraphStep] = []
    if raw_steps is None:
        steps = _default_steps(edges)
    elif not isinstance(raw_steps, list) or not raw_steps:
        errors.append("steps must be a non-empty list when provided")
    else:
        for i, raw in enumerate(raw_steps):
            if not isinstance(raw, dict):
                errors.append(f"steps[{i}] must be an object")
                continue
            _unknown(raw, STEP_FIELDS, f"steps[{i}].", errors)
            highlight: list[str] = []
            raw_h = raw.get("highlight", [])
            if raw_h is None:
                raw_h = []
            if not isinstance(raw_h, list):
                errors.append(f"steps[{i}].highlight must be a list of node ids")
            else:
                for j, hid in enumerate(raw_h):
                    if not isinstance(hid, str) or hid not in ids:
                        errors.append(f"steps[{i}].highlight[{j}] must name an existing node")
                    else:
                        highlight.append(hid)
            packet = None
            raw_p = raw.get("packet")
            if raw_p is not None:
                if not isinstance(raw_p, dict):
                    errors.append(f"steps[{i}].packet must be an object with from and to")
                else:
                    _unknown(raw_p, PACKET_FIELDS, f"steps[{i}].packet.", errors)
                    psrc, pdst = raw_p.get("from"), raw_p.get("to")
                    if not isinstance(psrc, str) or psrc not in ids:
                        errors.append(f"steps[{i}].packet.from must name an existing node")
                    if not isinstance(pdst, str) or pdst not in ids:
                        errors.append(f"steps[{i}].packet.to must name an existing node")
                    if isinstance(psrc, str) and isinstance(pdst, str):
                        packet = GraphPacket(psrc, pdst)
            step_caption = _check_text(
                raw.get("caption"),
                f"steps[{i}].caption",
                MAX_CAPTION_WORDS,
                MAX_CAPTION_CHARS,
                errors,
                required=False,
            )
            steps.append(GraphStep(highlight, packet, step_caption))

    if errors:
        raise SpecError(errors)
    spec = GraphSpec(
        title=title,
        nodes=nodes,
        edges=edges,
        steps=steps,
        caption=caption,
        footer=footer,
        fps=int(fps),
        duration=duration,
        width=width_i,
        height=height_i,
        scale=scale,
    )
    layout_nodes(spec)
    return spec


def _default_steps(edges: list[GraphEdge]) -> list[GraphStep]:
    if not edges:
        return [GraphStep()]
    steps: list[GraphStep] = []
    for e in edges:
        steps.append(GraphStep(highlight=[e.src], packet=GraphPacket(e.src, e.dst)))
    steps.append(GraphStep(highlight=[edges[-1].dst]))
    return steps


def layout_nodes(spec: GraphSpec) -> None:
    """Fill missing node coordinates with a simple left-to-right layout."""
    missing = [n for n in spec.nodes if n.x is None or n.y is None]
    if not missing:
        return
    n = len(spec.nodes)
    cols = n if n <= 4 else (n + 1) // 2
    rows = 1 if n <= 4 else 2
    left, right = 28.0, 236.0
    top, bot = 78.0, 138.0
    for i, node in enumerate(spec.nodes):
        if node.x is not None and node.y is not None:
            continue
        col = i % cols
        row = 0 if rows == 1 else i // cols
        if cols == 1:
            x = 132.0
        else:
            x = left + (right - left) * (col / (cols - 1))
        if rows == 1:
            y = 108.0
        else:
            y = top if row == 0 else bot
        if node.x is None:
            node.x = x
        if node.y is None:
            node.y = y
