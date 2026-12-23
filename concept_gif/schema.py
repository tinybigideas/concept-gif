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

TEMPLATES = ("flow", "compare", "gate", "loop")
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

ALLOWED_FIELDS = {"title", "template", "steps", "stages", "lanes", "items", "gate", "caption", "fps", "duration"}


class SpecError(ValueError):
    """Raised when a storyboard is invalid. ``errors`` lists every problem."""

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
    caption: str = ""
    fps: int = 20
    duration: float = 6.0

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"title": self.title, "template": self.template}
        if self.template in ("flow", "loop"):
            d["steps"] = list(self.steps)
        if self.template == "compare":
            d["lanes"] = [{"label": l.label, "count": l.count, "tone": l.tone} for l in self.lanes]
        if self.template == "gate":
            d["gate"] = self.gate
            d["items"] = [{"label": i.label, "passes": i.passes} for i in self.items]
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
    if isinstance(fps, bool) or not isinstance(fps, int) or not 10 <= fps <= 25:
        errors.append("fps must be an integer between 10 and 25")
        fps = 20
    duration = data.get("duration", 6.0)
    if isinstance(duration, bool) or not isinstance(duration, (int, float)) or not 3 <= duration <= 12:
        errors.append("duration must be a number of seconds between 3 and 12")
        duration = 6.0

    sb = Storyboard(title=title, template=str(template), caption=caption, fps=fps, duration=float(duration))

    if template in ("flow", "loop"):
        raw = data.get("steps", data.get("stages"))
        if not isinstance(raw, list):
            errors.append(f"{template} needs a 'steps' list")
            raw = []
        for i, s in enumerate(raw):
            sb.steps.append(_label(s.get("label") if isinstance(s, dict) else s, f"steps[{i}]", errors))
        _check_count(len(raw), str(template), errors, "steps")
        if len(set(sb.steps)) != len(sb.steps):
            errors.append("steps must be unique")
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
            if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 10:
                errors.append(f"lanes[{i}].count must be an integer from 1 to 10")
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

    if errors:
        raise SpecError(errors)
    return sb


def parse_spec_text(text: str, fmt: str = "json") -> Storyboard:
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
    return validate(data)


def load_spec(path: str | Path) -> Storyboard:
    p = Path(path)
    fmt = "yaml" if p.suffix.lower() in (".yaml", ".yml") else "json"
    return parse_spec_text(p.read_text(encoding="utf-8"), fmt)
