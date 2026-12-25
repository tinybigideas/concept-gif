import json
import subprocess
import sys
from pathlib import Path

import pytest
from gifinfo import gif_delays

from concept_gif.planner import choose_template, clean_title, plan, plan_offline
from concept_gif.schema import SpecError, load_spec

ROOT = Path(__file__).resolve().parent.parent


def run_cli(*args, cwd=None):
    return subprocess.run([sys.executable, "-m", "concept_gif", *args], cwd=cwd or ROOT,
                          capture_output=True, text=True, timeout=120)


# -- offline planner ---------------------------------------------------------

@pytest.mark.parametrize("text,title", [
    ("How a Meta-Lobe works:", "Meta-Lobe"),
    ("safety gate:", "Safety gate"),
    ("Explain RAG pipeline.", "RAG pipeline"),
    ("what is flash attention?", "Flash attention"),
    ("how transformers work", "Transformers"),
    ("How does a safety gate work? It checks changes, allows safe tweaks.", "Safety gate"),
    ("the water cycle: evaporation -> condensation -> rain", "Water cycle"),
    ("KV cache vs no cache", "KV cache vs no cache"),
    ("RAG pipeline: question -> retrieve -> rerank -> answer", "RAG pipeline"),
    ("HOW DNS WORKS", "DNS"),
])
def test_titles_are_cleaned(text, title):
    assert plan_offline(text).title == title


def test_clean_title_strips_trailing_punctuation():
    assert clean_title("Gradient descent...") == "Gradient descent"
    assert clean_title("  backprop;  ") == "Backprop"
    assert clean_title("") == "Concept"


@pytest.mark.parametrize("text,template", [
    ("KV cache vs no cache", "compare"),
    ("Meta-Lobe loop: inner loop -> ledger -> meta-lobe -> safety gate", "loop"),
    ("a safety gate blocks bad input and lets good input through", "gate"),
    ("question -> retrieve -> answer", "flow"),
])
def test_template_choice(text, template):
    assert plan_offline(text).template == template


def test_forced_template():
    assert plan_offline("a -> b -> c", template="loop").template == "loop"


def test_arrow_steps():
    sb = plan_offline("RAG pipeline: question -> retrieve -> rerank -> answer")
    assert sb.steps == ["Question", "Retrieve", "Rerank", "Answer"]


def test_bullet_steps():
    sb = plan_offline("TCP handshake:\n- SYN\n- SYN-ACK\n- ACK")
    assert sb.title == "TCP handshake"
    assert sb.steps == ["SYN", "SYN-ACK", "ACK"]


def test_bare_topic_gets_neutral_stages():
    sb = plan_offline("Photosynthesis")
    assert sb.steps == ["Input", "Process", "Output"]


def test_question_then_details():
    sb = plan_offline("What is the TCP handshake? SYN, SYN-ACK, ACK")
    assert sb.title == "TCP handshake"
    assert sb.steps == ["SYN", "SYN-ACK", "ACK"]


def test_gate_plan_has_pass_and_fail():
    sb = plan_offline("How does a safety gate work? It checks changes, allows safe tweaks, rejects edits to tests.")
    assert sb.template == "gate"
    assert any(i.passes for i in sb.items) and any(not i.passes for i in sb.items)


def test_empty_input_rejected():
    with pytest.raises(SpecError):
        plan_offline("   ")


def test_unknown_template_rejected():
    with pytest.raises(SpecError):
        plan_offline("a -> b", template="spiral")


def test_plan_without_model_is_offline():
    sb, used = plan("a -> b -> c")
    assert used == "offline" and sb.template == "flow"


def test_plan_falls_back_when_model_unreachable():
    sb, used = plan("a -> b -> c", model="x", base_url="http://127.0.0.1:9/v1")
    assert used.startswith("offline")


def test_choose_template_default_flow():
    assert choose_template("something", 2) == "flow"


# -- CLI ---------------------------------------------------------------------

def test_cli_version():
    r = run_cli("--version")
    assert r.returncode == 0 and "concept-gif" in r.stdout


@pytest.mark.parametrize("spec", ["rag-pipeline", "meta-lobe-rsi", "kv-cache-compare", "safety-gate"])
def test_cli_render_examples(tmp_path, spec):
    out = tmp_path / f"{spec}.gif"
    r = run_cli("render", str(ROOT / "examples" / f"{spec}.json"), "-o", str(out))
    assert r.returncode == 0, r.stderr
    assert out.exists()
    _, _, delays, loop = gif_delays(out)
    assert sum(delays) == 6000 and loop == 0


def test_cli_validate_ok():
    r = run_cli("validate", str(ROOT / "examples" / "safety-gate.json"))
    assert r.returncode == 0 and r.stdout.startswith("ok: gate")


def test_cli_validate_invalid(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"title": "x", "template": "flow", "steps": ["only one"]}))
    r = run_cli("validate", str(bad))
    assert r.returncode == 2 and "invalid storyboard" in r.stderr


def test_cli_missing_file(tmp_path):
    r = run_cli("validate", str(tmp_path / "nope.json"))
    assert r.returncode == 2 and "not found" in r.stderr


def test_cli_layout_error_exit_code(tmp_path):
    spec = tmp_path / "wide.json"
    spec.write_text(json.dumps({"title": "Loop", "template": "loop",
                                "steps": ["Abcdefghijklmno0", "Abcdefghijklmno1", "Abcdefghijklmno2"]}))
    r = run_cli("render", str(spec), "-o", str(tmp_path / "x.gif"))
    assert r.returncode == 3 and "layout error" in r.stderr


def test_cli_plan_outputs_json():
    r = run_cli("plan", "question -> retrieve -> answer")
    assert r.returncode == 0
    data = json.loads(r.stdout)
    assert data["template"] == "flow" and data["steps"] == ["Question", "Retrieve", "Answer"]


def test_cli_explain_offline_end_to_end(tmp_path):
    out = tmp_path / "test-explain.gif"
    saved = tmp_path / "spec.json"
    r = run_cli("explain", "Meta-Lobe loop: inner loop -> ledger -> meta-lobe -> safety gate",
                "-o", str(out), "--save-spec", str(saved))
    assert r.returncode == 0, r.stderr
    assert "planner: offline" in r.stderr
    assert load_spec(saved).template == "loop"
    w, h, delays, loop = gif_delays(out)
    assert (w, h) == (792, 594) and sum(delays) == 6000 and loop == 0


def test_cli_explain_stdin(tmp_path):
    out = tmp_path / "stdin.gif"
    r = subprocess.run([sys.executable, "-m", "concept_gif", "explain", "-", "-o", str(out)], cwd=ROOT,
                       input="a -> b -> c", capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    assert out.exists()


@pytest.mark.parametrize("prompt,expected", [
    ("how continuous batching fills GPU slots", "batch"),
    ("explain mixture of experts routing", "experts"),
    ("how speculative decoding works", "speculate"),
    ("quantization from 16-bit to 4-bit", "compress"),
    ("sliding window attention", "window"),
    ("how prompt caching reuses a prefix", "cache"),
    ("model routing from small model to big model", "route"),
])
def test_offline_planner_routes_new_templates(prompt, expected):
    sb = plan_offline(prompt)
    assert sb.template == expected
