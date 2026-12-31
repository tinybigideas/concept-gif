"""Declarative storyboard schema with strict, deterministic validation.

A storyboard is a small JSON (or YAML) document::

    {
      "title": "Meta-Lobe RSI",
      "template": "loop",
      "steps": ["Inner loop", "Ledger", "Meta-Lobe", "Safety gate"],
      "caption": "advise only, never edit tests"
    }

Limits keep every GIF genuinely simple: few words, few nodes.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

TEMPLATES = (
    "flow",
    "compare",
    "gate",
    "loop",
    "batch",
    "experts",
    "speculate",
    "compress",
    "window",
    "cache",
    "route",
    "attention",
    "diffusion",
    "lora",
    "rlhf",
    "backprop",
    "bpe",
    "edge-cache-swr",
    "circuit-breaker",
    "rag-pipeline",
    "event-queue-worker",
    "rsi-loop",
)
TONES = ("ink", "dark", "mid", "light", "pale", "outline")

MAX_TITLE_WORDS = 5
MAX_TITLE_CHARS = 32
MAX_LABEL_WORDS = 3
MAX_LABEL_CHARS = 18
MAX_CAPTION_WORDS = 7
MAX_CAPTION_CHARS = 44

# (minimum, maximum) number of nodes per template.
LIMITS = {
    "flow": (2, 5),
    "loop": (3, 5),
    "compare": (2, 3),
    "gate": (2, 4),
}

ALLOWED_FIELDS = {
    "title",
    "template",
    "steps",
    "stages",
    "lanes",
    "items",
    "gate",
    "caption",
    "fps",
    "duration",
    "slots",
    "lengths",
    "experts",
    "active",
    "draft",
    "verify",
    "tokens",
    "accepted",
    "before",
    "after",
    "ratio",
    "bar_label",
    "window",
    "prefix",
    "suffix",
    "prefix_label",
    "runs",
    "easy_label",
    "hard_label",
    "small_label",
    "big_label",
}


class SpecError(ValueError):
    """Raised when a storyboard is invalid. errors lists every problem."""

    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


@dataclass
class Lane:
    label: str
    count: int
    tone: str = "mid"


@dataclass
class Item:
    label: str
    passes: bool


@dataclass
class Storyboard:
    title: str
    template: str
    steps: list[str] = field(default_factory=list)
    lanes: list[Lane] = field(default_factory=list)
    items: list[Item] = field(default_factory=list)
    gate: str = "gate"
    slots: int = 4
    lengths: list[int] = field(default_factory=list)
    experts: int = 8
    active: int = 2
    draft: str = "small"
    verify: str = "big"
    tokens: int = 5
    accepted: int = 3
    window: int = 5
    before: str = "16-bit"
    after: str = "4-bit"
    ratio: int = 4
    bar_label: str = "memory"
    prefix: int = 6
    suffix: int = 2
    prefix_label: str = "cached"
    runs: list[str] = field(default_factory=list)
    easy_label: str = "easy"
    hard_label: str = "hard"
    small_label: str = "small"
    big_label: str = "big"
    caption: str = ""
    fps: int = 20
    duration: float = 6.0

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"title": self.title, "template": self.template}
        if self.template in ("flow", "loop"):
            d["steps"] = list(self.steps)
        elif self.template == "compare":
            d["lanes"] = [{"label": l.label, "count": l.count, "tone": l.tone} for l in self.lanes]
        elif self.template == "gate":
            d["gate"] = self.gate
            d["items"] = [{"label": i.label, "passes": i.passes} for i in self.items]
        elif self.template == "batch":
            d["slots"] = self.slots
            if self.lengths:
                d["lengths"] = list(self.lengths)
        elif self.template == "experts":
            d["experts"] = self.experts
            d["active"] = self.active
        elif self.template == "speculate":
            d["draft"] = self.draft
            d["verify"] = self.verify
            d["tokens"] = self.tokens
            d["accepted"] = self.accepted
        elif self.template == "compress":
            d["before"] = self.before
            d["after"] = self.after
            d["ratio"] = self.ratio
            d["bar_label"] = self.bar_label
        elif self.template == "window":
            d["tokens"] = self.tokens
            d["window"] = self.window
        elif self.template == "cache":
            d["prefix"] = self.prefix
            d["suffix"] = self.suffix
            d["prefix_label"] = self.prefix_label
            d["runs"] = list(self.runs)
        elif self.template == "route":
            d["easy_label"] = self.easy_label
            d["hard_label"] = self.hard_label
            d["small_label"] = self.small_label
            d["big_label"] = self.big_label
        if self.caption:
            d["caption"] = self.caption
        d["fps"] = self.fps
        d["duration"] = self.duration
        return d


def _check_text(value: Any, name: str, max_words: int, max_chars: int, errors: list[str], required: bool = True) -> str:
    if value is None or value == "":
        if required:
            errors.append(f"{name} is required")
        return ""
    if not isinstance(value, str):
        errors.append(f"{name} must be a string")
        return ""
    s = " ".join(value.split())
    n = len(s.split())
    if n > max_words:
        errors.append(f"{name} '{s}' has {n} words (max {max_words})")
    if len(s) > max_chars:
        errors.append(f"{name} '{s}' has {len(s)} characters (max {max_chars})")
    return s


def _label(value: Any, name: str, errors: list[str]) -> str:
    return _check_text(value, name, MAX_LABEL_WORDS, MAX_LABEL_CHARS, errors)


def _check_int(value: Any, name: str, lo: int, hi: int, default: int, errors: list[str]) -> int:
    if value is None:
        return default
    if not isinstance(value, int) or isinstance(value, bool) or not (lo <= value <= hi):
        errors.append(f"{name} must be an integer between {lo} and {hi}")
        return default
    return value


def _check_count(n: int, template: str, errors: list[str], what: str) -> None:
    lo, hi = LIMITS[template]
    if n < lo:
        errors.append(f"{template} needs at least {lo} {what}")
    if n > hi:
        errors.append(f"{template} has {n} {what} (max {hi}); keep it simple")


def validate(data: Any) -> Storyboard:
    """Validate a parsed storyboard dict and return a Storyboard, or raise SpecError."""
    errors: list[str] = []
    if not isinstance(data, dict):
        raise SpecError(["storyboard must be a JSON/YAML object"])
    for k in sorted(set(map(str, data)) - ALLOWED_FIELDS):
        errors.append(f"unknown field '{k}'")

    title = _check_text(data.get("title"), "title", MAX_TITLE_WORDS, MAX_TITLE_CHARS, errors)
    template = data.get("template")
    if template not in TEMPLATES:
        errors.append(f"template must be one of {', '.join(TEMPLATES)}")
        raise SpecError(errors)

    caption = _check_text(data.get("caption"), "caption", MAX_CAPTION_WORDS, MAX_CAPTION_CHARS, errors, required=False)

    fps = data.get("fps", 20)
    if not isinstance(fps, int) or isinstance(fps, bool) or not (10 <= fps <= 25):
        errors.append("fps must be an integer between 10 and 25")
        fps = 20

    duration = data.get("duration", 6.0)
    if not isinstance(duration, (int, float)) or isinstance(duration, bool) or not (2.0 <= float(duration) <= 12.0):
        errors.append("duration must be a number between 2 and 12 seconds")
        duration = 6.0
    duration = float(duration)

    sb = Storyboard(title=title, template=template, caption=caption, fps=fps, duration=duration)

    if template in ("flow", "loop"):
        raw = data.get("steps", data.get("stages"))
        if not isinstance(raw, list):
            errors.append(f"{template} needs a 'steps' list")
            raw = []
        steps = [_label(x, f"steps[{i}]", errors) for i, x in enumerate(raw)]
        _check_count(len(steps), template, errors, "steps")
        if len(set(s.lower() for s in steps)) != len(steps):
            errors.append("step labels must be unique")
        sb.steps = steps
    elif template == "compare":
        raw = data.get("lanes")
        if not isinstance(raw, list):
            errors.append("compare needs a 'lanes' list")
            raw = []
        for i, l in enumerate(raw):
            if not isinstance(l, dict):
                errors.append(f"lanes[{i}] must be an object with label and count")
                continue
            label = _label(l.get("label"), f"lanes[{i}].label", errors)
            count = l.get("count")
            if not isinstance(count, int) or isinstance(count, bool) or not (1 <= count <= 10):
                errors.append(f"lanes[{i}].count must be an integer between 1 and 10")
                count = 1
            tone = l.get("tone", "mid")
            if tone not in TONES:
                errors.append(f"lanes[{i}].tone must be one of {', '.join(TONES)}")
                tone = "mid"
            sb.lanes.append(Lane(label, count, str(tone)))
        _check_count(len(raw), "compare", errors, "lanes")
    elif template == "gate":
        sb.gate = _label(data.get("gate", "gate"), "gate", errors)
        raw = data.get("items")
        if not isinstance(raw, list):
            errors.append("gate needs an 'items' list")
            raw = []
        for i, it in enumerate(raw):
            if not isinstance(it, dict):
                errors.append(f"items[{i}] must be an object with label and passes")
                continue
            label = _label(it.get("label"), f"items[{i}].label", errors)
            passes = it.get("passes")
            if not isinstance(passes, bool):
                errors.append(f"items[{i}].passes must be true or false")
                passes = False
            sb.items.append(Item(label, passes))
        _check_count(len(raw), "gate", errors, "items")
    elif template == "batch":
        sb.slots = _check_int(data.get("slots"), "slots", 2, 5, 4, errors)
        raw_lengths = data.get("lengths")
        if raw_lengths is not None:
            if not isinstance(raw_lengths, list) or len(raw_lengths) != sb.slots:
                errors.append(f"lengths must be a list of {sb.slots} integers")
            else:
                lens: list[int] = []
                for i, v in enumerate(raw_lengths):
                    lens.append(_check_int(v, f"lengths[{i}]", 3, 18, 8, errors))
                sb.lengths = lens
    elif template == "experts":
        sb.experts = _check_int(data.get("experts"), "experts", 4, 8, 8, errors)
        sb.active = _check_int(data.get("active"), "active", 1, 3, 2, errors)
        if sb.active >= sb.experts:
            errors.append("active must be less than experts")
    elif template == "speculate":
        sb.draft = _label(data.get("draft", "small"), "draft", errors)
        sb.verify = _label(data.get("verify", "big"), "verify", errors)
        sb.tokens = _check_int(data.get("tokens"), "tokens", 3, 6, 5, errors)
        default_acc = max(1, sb.tokens - 1)
        sb.accepted = _check_int(data.get("accepted"), "accepted", 1, sb.tokens - 1, min(3, default_acc), errors)
    elif template == "compress":
        sb.before = _label(data.get("before", "16-bit"), "before", errors)
        sb.after = _label(data.get("after", "4-bit"), "after", errors)
        sb.ratio = _check_int(data.get("ratio"), "ratio", 2, 4, 4, errors)
        sb.bar_label = _label(data.get("bar_label", "memory"), "bar_label", errors)
    elif template == "window":
        sb.tokens = _check_int(data.get("tokens"), "tokens", 7, 11, 9, errors)
        sb.window = _check_int(data.get("window"), "window", 3, 5, 5, errors)
        if sb.window >= sb.tokens:
            errors.append("window must be smaller than tokens")
    elif template == "cache":
        sb.prefix = _check_int(data.get("prefix"), "prefix", 3, 8, 6, errors)
        sb.suffix = _check_int(data.get("suffix"), "suffix", 1, 3, 2, errors)
        sb.prefix_label = _label(data.get("prefix_label", "cached"), "prefix_label", errors)
        raw_runs = data.get("runs", ["1st ask", "2nd ask", "3rd ask"])
        if not isinstance(raw_runs, list) or not (2 <= len(raw_runs) <= 3):
            errors.append("runs must be a list of 2 or 3 short labels")
            sb.runs = ["1st ask", "2nd ask", "3rd ask"]
        else:
            sb.runs = [_label(r, f"runs[{i}]", errors) for i, r in enumerate(raw_runs)]
    elif template == "route":
        sb.easy_label = _label(data.get("easy_label", "easy"), "easy_label", errors)
        sb.hard_label = _label(data.get("hard_label", "hard"), "hard_label", errors)
        sb.small_label = _label(data.get("small_label", "small"), "small_label", errors)
        sb.big_label = _label(data.get("big_label", "big"), "big_label", errors)

    if errors:
        raise SpecError(errors)
    return sb


def parse_spec_data(data: Any) -> Storyboard | Any:
    """Validate a parsed object as a storyboard or a declarative graph spec."""
    from .graph import is_graph_data, validate_graph

    if is_graph_data(data):
        return validate_graph(data)
    return validate(data)


def parse_spec_text(text: str, fmt: str = "json") -> Storyboard | Any:
    if fmt == "yaml":
        try:
            import yaml
        except ImportError as e:  # pragma: no cover
            raise SpecError(["YAML specs need PyYAML: pip install 'concept-gif[yaml]'"]) from e
        data = yaml.safe_load(text)
    else:
        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            raise SpecError([f"invalid JSON: {e}"]) from e
    return parse_spec_data(data)


def load_spec(path: str | Path) -> Storyboard | Any:
    p = Path(path)
    fmt = "yaml" if p.suffix.lower() in (".yaml", ".yml") else "json"
    return parse_spec_text(p.read_text(encoding="utf-8"), fmt)
