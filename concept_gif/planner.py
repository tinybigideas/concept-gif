"""Turn a plain-English description into a validated storyboard.

Two planners:

* offline (default): deterministic rules over arrows, numbered steps, bullets
  and keywords. No network, no API key.
* LLM: any OpenAI-compatible chat endpoint (hosted or local Ollama), asked for
  a storyboard as JSON, then checked by the same strict validator. If the
  reply is invalid the offline planner is used instead.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any

from .schema import LIMITS, MAX_LABEL_CHARS, MAX_LABEL_WORDS, TEMPLATES, SpecError, Storyboard, validate

ARROW_RE = re.compile(r"\s*(?:->|=>|→|➔|⟶|-->)\s*")
BULLET_RE = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")
STOP = {
    "a", "an", "the", "of", "to", "and", "then", "is", "are", "it", "its", "in", "on", "for", "with",
    "that", "this", "by", "be", "as", "at", "from", "into", "or", "each", "every", "which", "so",
}

COMPARE_WORDS = (" vs ", " vs. ", "versus", "before and after", "before/after", "compared", "without and with", "instead of")
GATE_WORDS = ("gate", "filter", "reject", "block", "bounces", "pass only", "passes only", "validator", "screen out", "allow only")
LOOP_WORDS = ("loop", "cycle", "feedback", "repeat", "iterat", "again and again", "round and round")
BATCH_WORDS = ("continuous batch", "batching", "slot lane", "slot lanes", "gpu slots")
EXPERTS_WORDS = ("mixture of experts", " moe ", "sparse experts", "expert routing", "active experts")
SPECULATE_WORDS = ("speculative", "draft and verify", "draft model", "verifier")
COMPRESS_WORDS = ("quantis", "quantiz", "16-bit", "4-bit", "fp16", "int4", "int8")
WINDOW_WORDS = ("sliding window", "looks back", "local attention", "ring buffer")
CACHE_WORDS = ("prompt cach", "prefix cach", "cached prefix", "reuse prefix")
ROUTE_WORDS = ("model routing", "route easy", "small model", "escalat")

SYSTEM_PROMPT = """You write storyboards for tiny, minimal, greyscale explainer GIFs.
Return ONLY a JSON object, no prose.

Templates:
- flow: a left-to-right pipeline. {"title", "template": "flow", "steps": [2-5 short labels]}
- loop: a cycle with feedback. {"title", "template": "loop", "steps": [3-5 short labels]}
- compare: side-by-side lanes. {"title", "template": "compare", "lanes": [2-3 of {"label", "count": 1-10, "tone": ink|mid|light|outline}]}
- gate: items pass or bounce off a check. {"title", "template": "gate", "gate": "label", "items": [2-4 of {"label", "passes": true|false}]}
- batch: continuous batching lanes. {"title", "template": "batch", "slots": 2-5}
- experts: mixture-of-experts fan-out. {"title", "template": "experts", "experts": 4-8, "active": 1-3}
- speculate: draft burst + parallel verify comb. {"title", "template": "speculate", "draft": "small", "verify": "big", "tokens": 3-6, "accepted": 1-5}
- compress: weight/precision shrinking + memory bar. {"title", "template": "compress", "before": "16-bit", "after": "4-bit", "ratio": 2-4}
- window: sliding window attention with look-back arcs. {"title", "template": "window", "tokens": 7-11, "window": 3-5}
- cache: shared cached prefix + cascading run bars. {"title", "template": "cache", "prefix": 3-8, "suffix": 1-3, "runs": ["1st ask", "2nd ask", "3rd ask"]}
- route: diamond router splitting easy vs hard to small vs big model. {"title", "template": "route", "easy_label": "easy", "hard_label": "hard", "small_label": "small", "big_label": "big"}

Rules: title at most 5 words; every label at most 3 words and 18 characters;
optional "caption" at most 7 words. Keep labels plain and concrete."""


def short_label(text: str, max_words: int = MAX_LABEL_WORDS, max_chars: int = MAX_LABEL_CHARS) -> str:
    """Compress a phrase into a short label deterministically."""
    text = re.sub(r"[`*_#>\[\]()]", " ", text)
    text = text.strip(" .,:;-\t")
    words = [w for w in re.split(r"\s+", text) if w]
    kept = [w for w in words if w.lower().strip(",.") not in STOP] or words
    out: list[str] = []
    for w in kept:
        cand = out + [w.strip(",.")]
        if len(cand) > max_words or len(" ".join(cand)) > max_chars:
            break
        out = cand
    if not out and words:
        out = [words[0][:max_chars]]
    label = " ".join(out)
    return label[:1].upper() + label[1:] if label else label


def _split_items(text: str) -> list[str]:
    lines = [l for l in text.splitlines() if l.strip()]
    bullets = [BULLET_RE.sub("", l).strip() for l in lines if BULLET_RE.match(l)]
    if len(bullets) >= 2:
        return bullets
    body = " ".join(l.strip().lstrip("#").strip() for l in lines)
    if ARROW_RE.search(body):
        parts = ARROW_RE.split(body)
        # drop a leading "Title:" prefix on the first part
        if ":" in parts[0]:
            parts[0] = parts[0].split(":", 1)[1]
        return [p for p in parts if p.strip()]
    # sentences
    sents = [s for s in re.split(r"(?<=[.!?;])\s+", body) if s.strip()]
    if len(sents) >= 2 and sents[0].rstrip().endswith("?"):
        sents = sents[1:]  # a leading question is the topic, not a step
        body = " ".join(sents)
        if ARROW_RE.search(body):
            return [x for x in ARROW_RE.split(body) if x.strip()]
        if len(sents) == 1:
            return [x for x in re.split(r",\s+|\s+then\s+", body) if x.strip()]
    if len(sents) >= 3:
        return sents[1:] if len(sents) > 3 else sents
    parts = [p for p in re.split(r",\s+|\s+then\s+", body) if p.strip()]
    return parts


LEAD_RE = re.compile(
    r"(?i)^(?:please\s+)?(?:explain|describe|show(?:\s+me)?|tell\s+me(?:\s+about)?|how\s+(?:does|do|did)|"
    r"what(?:'s|\s+is|\s+are)|can\s+you\s+explain|how)\s+"
)
ARTICLE_RE = re.compile(r"(?i)^(?:a|an|the)\s+")
TRAIL_RE = re.compile(r"(?i)\s+(?:works?|working)$")
TOPIC_WORDS = {"how", "what", "why", "explain", "describe", "show", "works", "work", "working", "does", "do", "is", "are", "process"}
SMALL_WORDS = {"a", "an", "the", "of", "vs", "vs.", "and", "or", "to", "in", "on", "for", "with"}
PUNCT = " .,:;!?-\t'\""


def clean_title(cand: str) -> str:
    """Tidy a candidate title: drop lead-ins, trailing punctuation and fix capitalisation."""
    cand = re.sub(r"[`*_#]", "", cand)
    cand = " ".join(cand.split())
    cand = LEAD_RE.sub("", cand)
    stripped = ARTICLE_RE.sub("", cand)
    if stripped != cand and len(stripped.split()) >= 1:
        cand = stripped  # "a safety gate" -> "safety gate"
    cand = cand.strip(PUNCT)
    cand = TRAIL_RE.sub("", cand).strip(" .,:;!?-")
    words = cand.split()
    # too long for a title: cut at the first clause break, else keep the first words
    if len(words) > 5 or len(cand) > 32:
        head = re.split(r"[:,;]", cand)[0].strip()
        if head and len(head.split()) <= 5 and len(head) <= 32:
            cand = head
        else:
            kept: list[str] = []
            for w in cand.split():
                if len(kept) >= 5 or len(" ".join(kept + [w])) > 32:
                    break
                kept.append(w)
            while len(kept) > 1 and kept[-1].lower() in SMALL_WORDS:
                kept.pop()
            cand = " ".join(kept)
    cand = cand.strip(" .,:;!?-")
    if not cand:
        return "Concept"
    # sentence case: capitalise the first letter, keep acronyms and inner capitals
    # (RAG, KV, Meta-Lobe, SYN-ACK) as written.
    if cand.isupper() and len(cand) > 4 and " " in cand:
        cand = cand.lower()  # a shouted sentence, not an acronym
    return cand[:1].upper() + cand[1:]


def _title_from(text: str, items: list[str]) -> str:
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    first = lines[0] if lines else "Concept"
    cand = ""
    if first.startswith("#") or (len(lines) > 1 and not BULLET_RE.match(first) and not ARROW_RE.search(first)):
        cand = first.lstrip("#").strip()
    elif ":" in first and (ARROW_RE.search(text) or len(first.split(":", 1)[1].split()) > 0):
        head, tail = first.split(":", 1)
        if tail.strip() or ARROW_RE.search(text):
            cand = head
    if not cand:
        m = re.match(r"^(.+?)\s*\?", first)
        cand = m.group(1) if m else first
        if ARROW_RE.search(cand) and "," not in cand:
            cand = ARROW_RE.split(cand)[0]
        if "," in cand and len(cand.split()) > 5:
            cand = cand.split(",", 1)[0]
    return clean_title(cand)


def _dedupe(labels: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for l in labels:
        if l in seen:
            seen[l] += 1
            suffix = f" {seen[l]}"
            l2 = (l[: MAX_LABEL_CHARS - len(suffix)]).strip() + suffix
            out.append(l2)
        else:
            seen[l] = 1
            out.append(l)
    return out


def choose_template(text: str, n_items: int) -> str:
    low = " " + text.lower() + " "
    if any(w in low for w in SPECULATE_WORDS):
        return "speculate"
    if any(w in low for w in EXPERTS_WORDS):
        return "experts"
    if any(w in low for w in BATCH_WORDS):
        return "batch"
    if any(w in low for w in COMPRESS_WORDS):
        return "compress"
    if any(w in low for w in WINDOW_WORDS):
        return "window"
    if any(w in low for w in CACHE_WORDS):
        return "cache"
    if any(w in low for w in ROUTE_WORDS):
        return "route"
    if any(w in low for w in COMPARE_WORDS):
        return "compare"
    if any(w in low for w in LOOP_WORDS) and n_items >= 3:
        return "loop"
    if any(w in low for w in GATE_WORDS):
        return "gate"
    return "flow"


def plan_offline(text: str, template: str | None = None) -> Storyboard:
    """Deterministic, offline storyboard planner."""
    if not text or not text.strip():
        raise SpecError(["nothing to explain: empty input"])
    items = _split_items(text)
    title = _title_from(text, items)
    labels = _dedupe([short_label(i) for i in items if short_label(i)])
    if len(labels) <= 2 and all(w in TOPIC_WORDS or w in title.lower().split() for l in labels for w in l.lower().split()):
        labels = []  # a bare topic or question ("how X works") is not a sequence of steps
    tpl = template or choose_template(text, len(labels))
    if tpl not in TEMPLATES:
        raise SpecError([f"unknown template '{tpl}'"])

    if tpl == "compare":
        # "A vs B" -> two lanes; otherwise first items become lanes
        m = re.split(r"(?i)\s+(?:vs\.?|versus)\s+", " ".join(text.split()))
        if len(m) >= 2:
            a = short_label(re.split(r"[:\n]", m[0])[-1])
            b = short_label(re.split(r"[,.;]", m[1])[0])
            lanes = [{"label": a or "before", "count": 4, "tone": "light"},
                     {"label": b or "after", "count": 8, "tone": "ink"}]
        else:
            pick = labels[:3] if len(labels) >= 2 else ["before", "after"]
            lanes = [{"label": l, "count": 3 + 3 * i, "tone": "light" if i == 0 else "ink"} for i, l in enumerate(pick)]
        data: dict[str, Any] = {"title": title, "template": "compare", "lanes": _fix_lane_labels(lanes)}
    elif tpl == "gate":
        pick = labels[:4]
        while len(pick) < 2:
            pick.append(["allowed", "blocked"][len(pick)])
        pick = _dedupe(pick)
        gate_name = "gate"
        gm = re.search(r"(?i)\b([\w-]+)\s+(?:gate|filter|validator|check)\b", text)
        if gm and gm.group(1).lower() not in STOP:
            gate_name = short_label(gm.group(1) + " check")
        its = [{"label": l, "passes": not bool(re.search(r"(?i)reject|block|bad|fail|unsafe|invalid|spam|wrong", src))}
               for l, src in zip(pick, items[: len(pick)] + [""] * len(pick))]
        if all(i["passes"] for i in its):
            its[-1]["passes"] = False
        if not any(i["passes"] for i in its):
            its[0]["passes"] = True
        data = {"title": title, "template": "gate", "gate": gate_name, "items": its}
    elif tpl in ("batch", "experts", "speculate", "compress", "window", "cache", "route",
                "attention", "diffusion", "lora", "rlhf", "backprop", "bpe",
                "edge-cache-swr", "circuit-breaker", "rag-pipeline", "event-queue-worker", "rsi-loop"):
        data = {"title": title, "template": tpl}
    else:
        lo, hi = LIMITS[tpl]
        pick = labels[:hi]
        if not pick:
            pick = ["Input", "Process", "Output"][:hi] if tpl == "flow" else ["Start", "Process", "Review"]
        fallback = ["Start", "Process", "Result", "Review", "Done"]
        while len(pick) < lo:
            pick.append(fallback[len(pick)])
        pick = _dedupe(pick)
        data = {"title": title, "template": tpl, "steps": pick}
    return validate(data)


def _fix_lane_labels(lanes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    labels = _dedupe([l["label"] for l in lanes])
    for l, lab in zip(lanes, labels):
        l["label"] = lab
    return lanes


def _extract_json(s: str) -> Any:
    s = s.strip()
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s)
    start, end = s.find("{"), s.rfind("}")
    if start < 0 or end < 0:
        raise ValueError("no JSON object in model reply")
    return json.loads(s[start : end + 1])


def plan_llm(text: str, model: str, base_url: str | None = None, api_key: str | None = None,
             timeout: float = 120.0) -> Storyboard:
    """Ask an OpenAI-compatible chat endpoint for a storyboard and validate it."""
    base = (base_url or os.environ.get("CONCEPT_GIF_API_URL") or "https://api.openai.com/v1").rstrip("/")
    key = api_key or os.environ.get("CONCEPT_GIF_API_KEY") or os.environ.get("OPENAI_API_KEY") or ""
    body = {
        "model": model,
        "temperature": 0,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
    }
    req = urllib.request.Request(base + "/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {})})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode())
    content = payload["choices"][0]["message"]["content"]
    return validate(_extract_json(content))


def plan(text: str, model: str | None = None, base_url: str | None = None, template: str | None = None) -> tuple[Storyboard, str]:
    """Plan a storyboard. Returns (storyboard, planner_used)."""
    if model:
        try:
            sb = plan_llm(text, model, base_url)
            if template and sb.template != template:
                raise SpecError(["model chose a different template"])
            return sb, "llm"
        except (urllib.error.URLError, ValueError, KeyError, TimeoutError, OSError):
            return plan_offline(text, template), "offline (model unavailable or invalid)"
    return plan_offline(text, template), "offline"
