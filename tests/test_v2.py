"""CLI workflow, graph specs, and empirical rendering of the v2 systems templates."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from gifinfo import gif_delays
from PIL import Image, ImageSequence

from concept_gif.catalog import TEMPLATE_INFO, default_spec
from concept_gif.graph import validate_graph
from concept_gif.renderer import render_frames, render_gif
from concept_gif.schema import TEMPLATES, SpecError, load_spec, validate

ROOT = Path(__file__).resolve().parent.parent
SYSTEMS = (
    "edge-cache-swr",
    "circuit-breaker",
    "rag-pipeline",
    "event-queue-worker",
    "rsi-loop",
)
SYSTEM_SPECS = {
    "edge-cache-swr": {"title": "Edge cache SWR", "template": "edge-cache-swr", "caption": "stale hit, then revalidate"},
    "circuit-breaker": {"title": "Circuit breaker", "template": "circuit-breaker", "caption": "trip open, probe, then close"},
    "rag-pipeline": {"title": "RAG retrieval", "template": "rag-pipeline", "caption": "embed, search, rerank, answer"},
    "event-queue-worker": {
        "title": "Event queue worker",
        "template": "event-queue-worker",
        "caption": "retry twice, then dead-letter",
    },
    "rsi-loop": {"title": "RSI coding loop", "template": "rsi-loop", "caption": "keep a diff only if it scores"},
}


def run_cli(*args, cwd=None):
    return subprocess.run(
        [sys.executable, "-m", "concept_gif", *args],
        cwd=cwd or ROOT,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )


def _min_grey(frame: Image.Image) -> int:
    for value, count in enumerate(frame.histogram()):
        if count:
            return value
    return 255


def _gif_stats(path: Path) -> tuple[int, int, int, int]:
    raw = path.read_bytes()
    assert raw[:6] in (b"GIF87a", b"GIF89a")
    im = Image.open(path)
    frames = [f.convert("L") for f in ImageSequence.Iterator(im)]
    ink = sum(1 for fr in frames if _min_grey(fr) < 250)
    return im.size[0], im.size[1], len(frames), ink


def test_templates_lists_every_builtin():
    r = run_cli("templates")
    assert r.returncode == 0, r.stderr
    for name in list(TEMPLATES) + ["graph"]:
        assert name in r.stdout
        assert TEMPLATE_INFO[name][:12] in r.stdout


@pytest.mark.parametrize("template", ["flow", "edge-cache-swr", "graph"])
def test_init_writes_json(tmp_path, template):
    out = tmp_path / f"{template}.json"
    r = run_cli("init", template, "-o", str(out))
    assert r.returncode == 0, r.stderr
    data = json.loads(out.read_text())
    assert data["template"] == template
    load_spec(out)


def test_init_writes_yaml(tmp_path):
    pytest.importorskip("yaml")
    out = tmp_path / "circuit-breaker.yml"
    r = run_cli("init", "circuit-breaker", "-o", str(out))
    assert r.returncode == 0, r.stderr
    sb = load_spec(out)
    assert sb.template == "circuit-breaker"


def test_init_unknown_template():
    r = run_cli("init", "not-a-template", "-o", "/tmp/nope.json")
    assert r.returncode != 0


def test_render_graph_json(tmp_path):
    spec = tmp_path / "g.json"
    spec.write_text(json.dumps(default_spec("graph")))
    out = tmp_path / "g.gif"
    r = run_cli("render", str(spec), "-o", str(out), "--scale", "1")
    assert r.returncode == 0, r.stderr
    w, h, n, ink = _gif_stats(out)
    assert (w, h) == (792, 594)
    assert n > 1 and ink > 1


def test_render_graph_yaml(tmp_path):
    pytest.importorskip("yaml")
    spec = tmp_path / "g.yml"
    init = run_cli("init", "graph", "-o", str(spec))
    assert init.returncode == 0, init.stderr
    out = tmp_path / "g.gif"
    r = run_cli("render", str(spec), "-o", str(out))
    assert r.returncode == 0, r.stderr
    w, h, delays, loop = gif_delays(out)
    assert (w, h) == (792, 594) and len(delays) > 1 and loop == 0


def test_graph_schema_errors():
    with pytest.raises(SpecError) as e:
        validate_graph({"title": "x", "nodes": [{"id": "a", "label": "A"}]})
    assert any("2-8 nodes" in err or "nodes" in err for err in e.value.errors)

    with pytest.raises(SpecError) as e:
        validate_graph({
            "title": "Path",
            "nodes": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}],
            "edges": [{"from": "a", "to": "missing"}],
        })
    assert any("existing node" in err for err in e.value.errors)

    with pytest.raises(SpecError) as e:
        validate_graph({
            "title": "Path",
            "nodes": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}],
            "width": 800,
            "height": 500,
        })
    assert any("4:3" in err for err in e.value.errors)

    bad = {
        "title": "Path",
        "template": "graph",
        "nodes": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}],
        "colour": "red",
    }
    with pytest.raises(SpecError) as e:
        validate_graph(bad)
    assert any("unknown field" in err for err in e.value.errors)


def test_cli_validate_graph_error(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"title": "x", "template": "graph", "nodes": []}))
    r = run_cli("validate", str(bad))
    assert r.returncode == 2 and "invalid storyboard" in r.stderr


@pytest.mark.parametrize("template", SYSTEMS)
def test_systems_templates_validate_and_roundtrip(template):
    sb = validate(SYSTEM_SPECS[template])
    assert sb.template == template
    assert validate(sb.to_dict()).template == template


@pytest.mark.parametrize("template", SYSTEMS)
def test_systems_templates_render_empirically(tmp_path, template):
    sb = validate(SYSTEM_SPECS[template])
    frames, problems = render_frames(sb)
    assert problems == []
    assert len(frames) > 1
    out = tmp_path / f"{template}.gif"
    render_gif(sb, out, scale=1)
    raw = out.read_bytes()
    assert raw[:6] in (b"GIF87a", b"GIF89a")
    w, h, n, ink = _gif_stats(out)
    assert (w, h) == (264, 198)
    assert n > 1
    assert ink > 1
    # at least one frame is not a blank white canvas
    im = Image.open(out)
    mid = im.convert("L")
    assert _min_grey(mid) < 250
    assert max(i for i, count in enumerate(mid.histogram()) if count) == 255


def test_existing_storyboard_render_still_works(tmp_path):
    out = tmp_path / "flow.gif"
    r = run_cli("render", str(ROOT / "examples" / "rag-pipeline.json"), "-o", str(out), "--scale", "1")
    assert r.returncode == 0, r.stderr
    w, h, n, ink = _gif_stats(out)
    assert (w, h) == (264, 198) and n > 1 and ink > 1
