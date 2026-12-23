import json
from pathlib import Path

import pytest
from PIL import Image, ImageSequence

from concept_gif import theme as T
from concept_gif.renderer import Canvas, LayoutError, Tracked, check_layout, render_frames, render_gif
from concept_gif.schema import validate
from gifinfo import gif_delays

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
SPECS = {
    "flow": {"title": "RAG pipeline", "template": "flow", "steps": ["Question", "Retrieve", "Rerank", "Answer"]},
    "loop": {"title": "Meta-Lobe RSI", "template": "loop", "steps": ["Inner loop", "Ledger", "Meta-Lobe", "Safety gate"]},
    "compare": {"title": "KV cache", "template": "compare",
                "lanes": [{"label": "without", "count": 6, "tone": "light"}, {"label": "with", "count": 9}]},
    "gate": {"title": "Safety gate", "template": "gate", "gate": "checks",
             "items": [{"label": "safe tweak", "passes": True}, {"label": "edit tests", "passes": False},
                       {"label": "lower limit", "passes": True}]},
    "batch": {"title": "Continuous batching", "template": "batch", "slots": 4, "lengths": [8, 14, 10, 6]},
    "experts": {"title": "Mixture of experts", "template": "experts", "experts": 8, "active": 2},
    "speculate": {"title": "Speculative decoding", "template": "speculate", "draft": "small", "verify": "big", "tokens": 5, "accepted": 3},
    "compress": {"title": "Quantization", "template": "compress", "before": "16-bit", "after": "4-bit", "ratio": 4},
    "window": {"title": "Sliding window", "template": "window", "tokens": 9, "window": 5},
    "cache": {"title": "Prompt caching", "template": "cache", "prefix": 6, "suffix": 2, "runs": ["1st ask", "2nd ask", "3rd ask"]},
    "route": {"title": "Model routing", "template": "route", "easy_label": "easy", "hard_label": "hard", "small_label": "small", "big_label": "big"},
}


def decoded_frames(path):
    im = Image.open(path)
    return im, [f.convert("RGB") for f in ImageSequence.Iterator(im)]


# -- templates ---------------------------------------------------------------

@pytest.mark.parametrize("template", sorted(SPECS))
def test_every_template_renders_cleanly(template):
    frames, problems = render_frames(validate(SPECS[template]))
    assert problems == []
    assert len(frames) == 120
    assert frames[0].size == (792, 594)


@pytest.mark.parametrize("n", [3, 4, 5])
def test_loop_node_counts(n):
    sb = validate({"title": "Loop", "template": "loop", "steps": [f"Step {i}" for i in range(n)]})
    assert render_frames(sb)[1] == []


@pytest.mark.parametrize("n", [2, 3, 4])
def test_gate_all_pass_and_fail_mixes(n):
    for mask in range(2 ** n):
        items = [{"label": f"item {i}", "passes": bool(mask >> i & 1)} for i in range(n)]
        sb = validate({"title": "Gate", "template": "gate", "gate": "checks", "items": items})
        assert render_frames(sb)[1] == []


@pytest.mark.parametrize("scale,size", [(1, (264, 198)), (2, (528, 396)), (4, (1056, 792))])
def test_scales_keep_4_3(tmp_path, scale, size):
    out = tmp_path / "s.gif"
    render_gif(validate(SPECS["flow"]), out, scale=scale)
    assert Image.open(out).size == size
    assert size[0] * 3 == size[1] * 4


def test_all_bundled_examples_render(tmp_path):
    from concept_gif.schema import load_spec
    for spec in sorted(EXAMPLES.glob("*.json")):
        render_gif(load_spec(spec), tmp_path / (spec.stem + ".gif"))


# -- layout checks -----------------------------------------------------------

def test_overlapping_text_rejected():
    tracked = [Tracked("text", (10, 10, 50, 20), "a"), Tracked("text", (40, 10, 80, 20), "b")]
    assert any("overlaps or crowds" in p for p in check_layout(tracked))


def test_text_over_foreign_shape_rejected():
    tracked = [Tracked("text", (10, 10, 50, 20), "label"), Tracked("shape", (30, 5, 70, 25), "box")]
    assert any("overlaps shape" in p for p in check_layout(tracked))


def test_label_outside_its_box_rejected():
    tracked = [Tracked("shape", (10, 10, 40, 30), "box"), Tracked("text", (12, 12, 60, 20), "label", owner="box")]
    assert any("does not fit inside" in p for p in check_layout(tracked))


def test_clipped_text_rejected():
    assert any("clipped" in p for p in check_layout([Tracked("text", (250, 10, 270, 20), "edge")]))


def test_clean_layout_passes():
    tracked = [Tracked("shape", (10, 10, 60, 30), "box"), Tracked("text", (20, 15, 50, 25), "label", owner="box"),
               Tracked("text", (80, 15, 120, 25), "other")]
    assert check_layout(tracked) == []


def test_overcrowded_loop_labels_fail_render():
    wide = "Abcdefghijklmno"
    sb = validate({"title": "Loop", "template": "loop", "steps": [wide + "0", wide + "1", wide + "2"]})
    with pytest.raises(LayoutError) as e:
        render_frames(sb)
    assert any("does not fit" in p for p in e.value.problems)


def test_overwide_compare_label_fails_render():
    sb = validate({"title": "Compare", "template": "compare",
                   "lanes": [{"label": "Abcdefghijklmnopqr", "count": 3}, {"label": "with", "count": 4}]})
    with pytest.raises(LayoutError):
        render_frames(sb)


def test_loop_token_is_tracked_and_never_touches_labels():
    """The moving loop token registers a box, so the layout check would catch any overlap."""
    sb = validate(SPECS["loop"])
    seen = 0
    original = Canvas.token

    def spy(self, cx, cy, *a, **k):
        nonlocal seen
        seen += 1
        return original(self, cx, cy, *a, **k)

    Canvas.token = spy
    try:
        frames, problems = render_frames(sb)
    finally:
        Canvas.token = original
    assert problems == []
    assert seen > 10  # the token is drawn on the arcs between nodes


@pytest.mark.parametrize("n", [3, 4, 5])
def test_loop_token_stays_outside_nodes_pixel_check(n):
    """Every loop arc point where the moving token travels stays strictly outside all node boxes."""
    import math
    from concept_gif.renderer import loop_arcs
    cx, cy, rx, ry, nw, nh, clearance = 132.0, 112.0, 84.0, 50.0, 54.0, 22.0, 6.0
    angles = [-math.pi / 2 + 2 * math.pi * i / n for i in range(n)]
    pts = [(cx + rx * math.cos(a), cy + ry * math.sin(a)) for a in angles]
    arcs = loop_arcs(cx, cy, rx, ry, angles, pts, nw, nh, clearance)
    assert len(arcs) == n
    for (a0, a1) in arcs:
        assert a1 > a0
        for step in range(21):
            a = a0 + (a1 - a0) * (step / 20.0)
            tx, ty = cx + rx * math.cos(a), cy + ry * math.sin(a)
            for (nx, ny) in pts:
                inside = (abs(tx - nx) < nw / 2.0) and (abs(ty - ny) < nh / 2.0)
                assert not inside, f"token point ({tx:.1f}, {ty:.1f}) entered node ({nx:.1f}, {ny:.1f})"
