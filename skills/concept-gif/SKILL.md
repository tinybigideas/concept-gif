---
name: Concept GIF
description: Use when explaining a complex technical, AI, or systems concept visually — generates a clean, minimal greyscale looping GIF first using concept-gif before the text explanation.
---

# Concept GIF — Visual-First Technical Explainer

Use this skill whenever explaining a complex technical, AI, or systems concept so the reader sees how the mechanism moves in ~5 seconds *before* reading prose.

## Steps

1. **Distil the single mechanism**
   - Identify the one core dynamic that makes the concept click (e.g. attention weighting, denoising, LoRA adapter merge, draft-and-verify, iterative feedback loop).
   - Keep labels ultra-short (1–3 words) on a clean white background with greyscale minimal visual hierarchy.

2. **Pick the matching `concept-gif` template**
   - `attention` — self-attention / token-to-token Q·K·V weighting
   - `diffusion` — reverse denoising from noise to structured output
   - `lora` — frozen base weights + trainable low-rank adapter merge
   - `rlhf` — policy -> candidates -> reward scoring -> policy update
   - `backprop` — forward pass, loss, and backward gradient updates
   - `bpe` — iterative byte-pair / subword token merging
   - `batch` — continuous/parallel batching and slot packing
   - `experts` — sparse routing / Mixture of Experts
   - `speculate` — draft-and-verify / speculative execution
   - `compress` — quantisation / precision or size reduction
   - `window` — sliding window / bounded attention or buffer
   - `cache` — prefix / prompt caching reuse
   - `route` — conditional model or request routing
   - `compare` — side-by-side before/after comparison
   - `loop` — iterative feedback / optimisation cycle
   - `gate` — guardrails, filters, or accept/reject gates
   - `flow` — multi-stage pipeline
   - `edge-cache-swr` — CDN / edge cache with stale-while-revalidate
   - `circuit-breaker` — closed / open / half-open breaker
   - `rag-pipeline` — embed, vector search, rerank, LLM answer
   - `event-queue-worker` — queue, workers, retry, dead-letter
   - `rsi-loop` — propose, score, keep or revert
   - `graph` — custom nodes, directed edges, packets

3. **Render the looping GIF**
   - Install if needed: `pip install git+https://github.com/tinybigideas/concept-gif.git`
   - Generate from plain English:
     `concept-gif explain "<concept description>" -o /tmp/<slug>.gif`
   - Or scaffold, edit and render a spec:
     `concept-gif templates`
     `concept-gif init <template> -o /tmp/<slug>.json`
     `concept-gif validate /tmp/<slug>.json && concept-gif render /tmp/<slug>.json -o /tmp/<slug>.gif`

4. **Deliver visual first, text second**
   - Show the looping GIF first so the reader grasps the motion immediately.
   - Follow with 2–3 short sentences explaining what the loop demonstrates.
