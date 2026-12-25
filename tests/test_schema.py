import json

import pytest

from concept_gif.schema import TEMPLATES, SpecError, load_spec, parse_spec_text, validate

FLOW = {"title": "RAG pipeline", "template": "flow", "steps": ["Question", "Retrieve", "Answer"]}
LOOP = {"title": "Meta-Lobe RSI", "template": "loop", "steps": ["Inner loop", "Ledger", "Meta-Lobe", "Safety gate"]}
COMPARE = {"title": "KV cache", "template": "compare",
           "lanes": [{"label": "without", "count": 6}, {"label": "with", "count": 9, "tone": "ink"}]}
GATE = {"title": "Safety gate", "template": "gate", "gate": "checks",
        "items": [{"label": "safe tweak", "passes": True}, {"label": "edit tests", "passes": False}]}


@pytest.mark.parametrize("spec,template", [(FLOW, "flow"), (LOOP, "loop"), (COMPARE, "compare"), (GATE, "gate")])
def test_valid_storyboards(spec, template):
    sb = validate(spec)
    assert sb.template == template
    assert sb.fps == 20 and sb.duration == 6.0
    assert validate(sb.to_dict()).to_dict() == sb.to_dict()


def errors_of(spec):
    with pytest.raises(SpecError) as e:
        validate(spec)
    return e.value.errors


def test_missing_title():
    assert any("title is required" in e for e in errors_of({"template": "flow", "steps": ["a", "b"]}))


def test_unknown_template():
    assert any("template must be one of" in e for e in errors_of({"title": "x", "template": "spiral"}))


def test_unknown_field():
    assert any("unknown field 'colour'" in e for e in errors_of({**FLOW, "colour": "red"}))


def test_title_too_long():
    errs = errors_of({**FLOW, "title": "one two three four five six"})
    assert any("words" in e for e in errs)


def test_label_too_many_words():
    errs = errors_of({**FLOW, "steps": ["one two three four", "b"]})
    assert any("steps[0]" in e and "words" in e for e in errs)


def test_label_too_many_chars():
    errs = errors_of({**FLOW, "steps": ["abcdefghijklmnopqrst", "b"]})
    assert any("characters" in e for e in errs)


@pytest.mark.parametrize("template,steps", [("flow", ["only"]), ("flow", list("abcdef")),
                                            ("loop", ["a", "b"]), ("loop", list("abcdef"))])
def test_step_count_limits(template, steps):
    errs = errors_of({"title": "t", "template": template, "steps": steps})
    assert any("at least" in e or "max" in e for e in errs)


def test_duplicate_steps():
    assert any("unique" in e for e in errors_of({**LOOP, "steps": ["a", "b", "a"]}))


def test_compare_bad_lane():
    errs = errors_of({"title": "t", "template": "compare",
                      "lanes": [{"label": "a", "count": 0}, {"label": "b", "count": 3, "tone": "red"}]})
    assert any("count" in e for e in errs)
    assert any("tone" in e for e in errs)


def test_gate_passes_must_be_bool():
    errs = errors_of({**GATE, "items": [{"label": "a", "passes": "yes"}, {"label": "b", "passes": False}]})
    assert any("passes" in e for e in errs)


@pytest.mark.parametrize("field,value", [("fps", 5), ("fps", 30), ("fps", 20.5), ("duration", 1), ("duration", 20)])
def test_timing_limits(field, value):
    assert any(field in e for e in errors_of({**FLOW, field: value}))


def test_not_an_object():
    with pytest.raises(SpecError):
        validate(["not", "a", "dict"])


def test_invalid_json():
    with pytest.raises(SpecError) as e:
        parse_spec_text("{nope")
    assert "invalid JSON" in str(e.value)


def test_load_examples():
    from pathlib import Path
    examples = Path(__file__).resolve().parent.parent / "examples"
    specs = sorted(examples.glob("*.json"))
    assert len(specs) >= 4
    templates = {load_spec(p).template for p in specs}
    assert set(TEMPLATES) <= templates
    assert "graph" in templates


def test_yaml_optional(tmp_path):
    pytest.importorskip("yaml")
    p = tmp_path / "s.yaml"
    p.write_text("title: Flow\ntemplate: flow\nsteps: [A, B]\n")
    assert load_spec(p).steps == ["A", "B"]


def test_roundtrip_json():
    sb = validate(GATE)
    assert parse_spec_text(json.dumps(sb.to_dict())).items[1].passes is False


@pytest.mark.parametrize("spec", [
    {"title": "Continuous batching", "template": "batch", "slots": 4, "lengths": [6, 10, 8, 5]},
    {"title": "Mixture of experts", "template": "experts", "experts": 8, "active": 2},
    {"title": "Speculative decoding", "template": "speculate", "draft": "small", "verify": "big", "tokens": 5, "accepted": 3},
    {"title": "Quantization", "template": "compress", "before": "16-bit", "after": "4-bit", "ratio": 4, "bar_label": "memory"},
    {"title": "Sliding window", "template": "window", "tokens": 9, "window": 5},
    {"title": "Prompt caching", "template": "cache", "prefix": 6, "suffix": 2, "runs": ["1st ask", "2nd ask", "3rd ask"]},
    {"title": "Model routing", "template": "route", "easy_label": "easy", "hard_label": "hard", "small_label": "small", "big_label": "big"},
])
def test_new_templates_validate_and_roundtrip(spec):
    sb = validate(spec)
    assert sb.template == spec["template"]
    assert validate(sb.to_dict()).to_dict() == sb.to_dict()


def test_new_template_invalid_bounds():
    assert any("active" in e for e in errors_of({"title": "MoE", "template": "experts", "experts": 4, "active": 4}))
    assert any("accepted" in e for e in errors_of({"title": "Spec", "template": "speculate", "tokens": 4, "accepted": 4}))
    assert any("window" in e for e in errors_of({"title": "Win", "template": "window", "tokens": 7, "window": 7}))
    assert any("runs" in e for e in errors_of({"title": "Cache", "template": "cache", "runs": ["only one"]}))
    assert any("lengths" in e for e in errors_of({"title": "Batch", "template": "batch", "slots": 4, "lengths": [5, 6]}))
