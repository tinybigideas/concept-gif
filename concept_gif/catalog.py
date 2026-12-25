"""Built-in template catalogue: names, short descriptions, and init scaffolds."""
from __future__ import annotations

from typing import Any

# Storyboard templates (existing + v2 systems) plus the freeform graph spec.
TEMPLATE_INFO: dict[str, str] = {
    "flow": "left-to-right sequence of steps",
    "compare": "two or three lanes side by side",
    "gate": "items passing or bouncing off a check",
    "loop": "a cycle with feedback",
    "batch": "parallel slots that refill as work finishes",
    "experts": "fan-out where only a few of many parts activate",
    "speculate": "a fast guesser checked by a slower verifier",
    "compress": "something shrinking, with a before/after cost",
    "window": "attention or lookup limited to recent items",
    "cache": "reusing a shared prefix across runs",
    "route": "splitting work between a cheap and an expensive path",
    "attention": "a query scoring keys, then mixing values",
    "diffusion": "noise removed step by step until a clean image appears",
    "lora": "frozen base weights plus a tiny trainable low-rank pair",
    "rlhf": "candidate answers scored, policy updated",
    "backprop": "forward activations, then gradients flowing back",
    "bpe": "frequent character pairs merging into subword tokens",
    "edge-cache-swr": "CDN edge cache: hit, or stale serve plus async revalidate",
    "circuit-breaker": "closed, open, half-open breaker with a recovery probe",
    "rag-pipeline": "query, embed, vector search, rerank, then LLM answer",
    "event-queue-worker": "producer, queue, worker pool, retry and dead-letter",
    "rsi-loop": "propose a diff, score it, keep or revert, next champion",
    "graph": "custom nodes, directed edges, packets, captions and footer",
}

DEFAULT_SPECS: dict[str, dict[str, Any]] = {
    "flow": {
        "title": "RAG pipeline",
        "template": "flow",
        "steps": ["Question", "Retrieve", "Rerank", "Answer"],
        "caption": "look it up, then answer",
    },
    "compare": {
        "title": "KV cache",
        "template": "compare",
        "lanes": [
            {"label": "without", "count": 6, "tone": "light"},
            {"label": "with", "count": 9, "tone": "ink"},
        ],
    },
    "gate": {
        "title": "Safety gate",
        "template": "gate",
        "gate": "checks",
        "items": [
            {"label": "safe tweak", "passes": True},
            {"label": "edit tests", "passes": False},
            {"label": "lower limit", "passes": True},
        ],
    },
    "loop": {
        "title": "Meta-Lobe RSI",
        "template": "loop",
        "steps": ["Inner loop", "Ledger", "Meta-Lobe", "Safety gate"],
        "caption": "advise only, never change tests",
    },
    "batch": {
        "title": "Continuous batching",
        "template": "batch",
        "slots": 4,
        "lengths": [8, 14, 10, 6],
        "caption": "finished slots refill immediately",
    },
    "experts": {
        "title": "Mixture of experts",
        "template": "experts",
        "experts": 8,
        "active": 2,
        "caption": "only 2 of 8 experts fire",
    },
    "speculate": {
        "title": "Speculative decoding",
        "template": "speculate",
        "draft": "small",
        "verify": "big",
        "tokens": 5,
        "accepted": 3,
        "caption": "small drafts fast, big checks in parallel",
    },
    "compress": {
        "title": "Quantization",
        "template": "compress",
        "before": "16-bit",
        "after": "4-bit",
        "ratio": 4,
        "bar_label": "memory",
        "caption": "fewer bits per weight, 4x less memory",
    },
    "window": {
        "title": "Sliding window",
        "template": "window",
        "tokens": 9,
        "window": 5,
        "caption": "only looks back 4 tokens",
    },
    "cache": {
        "title": "Prompt caching",
        "template": "cache",
        "prefix": 6,
        "suffix": 2,
        "prefix_label": "cached",
        "runs": ["1st ask", "2nd ask", "3rd ask"],
        "caption": "reuse shared prefix, compute only the tail",
    },
    "route": {
        "title": "Model routing",
        "template": "route",
        "easy_label": "easy",
        "hard_label": "hard",
        "small_label": "small",
        "big_label": "big",
        "caption": "small model first, big only when hard",
    },
    "attention": {
        "title": "Self-attention Q K V",
        "template": "attention",
        "caption": "query weighs keys, mixes values",
    },
    "diffusion": {
        "title": "Diffusion denoising",
        "template": "diffusion",
        "caption": "noise removed step by step",
    },
    "lora": {
        "title": "LoRA fine-tuning",
        "template": "lora",
        "caption": "freeze W, train tiny A x B",
    },
    "rlhf": {
        "title": "RLHF reward loop",
        "template": "rlhf",
        "caption": "score answers, update the policy",
    },
    "backprop": {
        "title": "Backpropagation",
        "template": "backprop",
        "caption": "forward pass, then gradients flow back",
    },
    "bpe": {
        "title": "BPE tokenisation",
        "template": "bpe",
        "caption": "frequent pairs merge into subwords",
    },
    "edge-cache-swr": {
        "title": "Edge cache SWR",
        "template": "edge-cache-swr",
        "caption": "stale hit, then revalidate",
    },
    "circuit-breaker": {
        "title": "Circuit breaker",
        "template": "circuit-breaker",
        "caption": "trip open, probe, then close",
    },
    "rag-pipeline": {
        "title": "RAG retrieval",
        "template": "rag-pipeline",
        "caption": "embed, search, rerank, answer",
    },
    "event-queue-worker": {
        "title": "Event queue worker",
        "template": "event-queue-worker",
        "caption": "retry twice, then dead-letter",
    },
    "rsi-loop": {
        "title": "RSI coding loop",
        "template": "rsi-loop",
        "caption": "keep a diff only if it scores",
    },
    "graph": {
        "title": "Request path",
        "template": "graph",
        "nodes": [
            {"id": "client", "label": "Client", "x": 40, "y": 104},
            {"id": "edge", "label": "Edge", "x": 132, "y": 104},
            {"id": "origin", "label": "Origin", "x": 224, "y": 104},
        ],
        "edges": [
            {"from": "client", "to": "edge"},
            {"from": "edge", "to": "origin"},
        ],
        "steps": [
            {"highlight": ["client"], "caption": "request leaves"},
            {"packet": {"from": "client", "to": "edge"}, "highlight": ["edge"]},
            {"packet": {"from": "edge", "to": "origin"}, "highlight": ["origin"]},
            {"highlight": ["origin"], "caption": "origin answers"},
        ],
        "caption": "nodes, arrows, packets",
        "footer": "edit labels, then render",
        "fps": 20,
        "duration": 6.0,
        "width": 792,
        "height": 594,
    },
}


def list_templates() -> list[tuple[str, str]]:
    """Return (name, description) pairs in catalogue order."""
    return list(TEMPLATE_INFO.items())


def default_spec(template: str) -> dict[str, Any]:
    if template not in DEFAULT_SPECS:
        known = ", ".join(DEFAULT_SPECS)
        raise KeyError(f"unknown template '{template}'; choose one of {known}")
    spec = dict(DEFAULT_SPECS[template])
    spec.setdefault("fps", 20)
    spec.setdefault("duration", 6.0)
    return spec
