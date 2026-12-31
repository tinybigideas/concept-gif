# concept-gif

Turn a complex concept into a **simple, looping, greyscale explainer GIF**.
Plain English or a tiny JSON storyboard in, minimal animated diagram out — offline, with one dependency.

![Speculative decoding: a small model drafts tokens fast, a big model checks them in parallel](examples/speculative-decoding.gif)

Every GIF uses the same quiet style: a bold title in the top-left corner, crisp greyscale
geometry, tiny one-to-three-word labels, and a 4:3 white canvas. A built-in layout check
refuses any frame where text would overlap, crowd or clip, so the output stays readable.

**Contents:** [Install](#install) · [Quickstart](#quickstart--3-ways-to-make-a-gif) · [Declarative specs](#declarative-specs-templates-init-render) · [All 11 templates](#all-11-templates) · [Popular AI & CS concept examples](#popular-ai--cs-concept-examples) · [Engineering & systems templates](#engineering--systems-templates) · [Storyboard schema](#storyboard-schema) · [CLI reference](#cli-reference) · [Python API](#python-api) · [Why greyscale](#why-greyscale-minimal-diagrams-work) · [Tests](#running-tests) · [Licence](#licence)

## Install

```bash
git clone https://github.com/tinybigideas/concept-gif.git
cd concept-gif
pip install .
```

For development (adds pytest and PyYAML):

```bash
pip install -e '.[dev]'
concept-gif --version
```

**Zero bloat:** Python 3.10+ and a single runtime dependency, [Pillow](https://python-pillow.org/).
YAML storyboards optionally need `pip install 'concept-gif[yaml]'`. No API key is needed unless you choose to use a model.

## Quickstart — 3 ways to make a GIF

### 1. From plain English, offline

No model, no API key, deterministic. The offline planner reads keywords and arrows and picks a template and labels for you.

```bash
concept-gif explain "how model routing works" -o model-routing.gif
```

![Model routing: easy requests go to a small model, hard ones to a big model](examples/model-routing.gif)

Want to see the storyboard it chose? Use `plan`, or keep it with `--save-spec`:

```bash
concept-gif plan "how model routing works"
concept-gif explain "how model routing works" --save-spec model-routing.json -o model-routing.gif
```

Force a template when the wording is ambiguous:

```bash
concept-gif explain "Meta-Lobe RSI: inner loop -> ledger -> meta-lobe -> safety gate" --template loop -o loop.gif
```

### 2. From a short JSON or YAML storyboard

For full control, write the storyboard yourself and render it. This is the whole of [`examples/rag-pipeline.json`](examples/rag-pipeline.json):

```json
{
  "title": "RAG pipeline",
  "template": "flow",
  "steps": ["Question", "Retrieve", "Rerank", "Answer"],
  "caption": "look it up, then answer"
}
```

```bash
concept-gif render examples/rag-pipeline.json -o rag-pipeline.gif
```

![RAG pipeline: Question, Retrieve, Rerank, Answer](examples/rag-pipeline.gif)

The same storyboard in YAML (needs the `yaml` extra):

```yaml
title: RAG pipeline
template: flow
steps: [Question, Retrieve, Rerank, Answer]
caption: look it up, then answer
```

```bash
concept-gif render rag-pipeline.yaml -o rag-pipeline.gif
concept-gif validate examples/rag-pipeline.json     # check without rendering
```

### 3. Using a local Ollama or OpenAI-compatible model

For richer plans from loose descriptions, point `explain` or `plan` at any OpenAI-compatible chat endpoint. The model's JSON reply goes through the same strict validator; if the endpoint is unavailable or the reply is invalid, the offline planner is used instead.

```bash
# Local Ollama
concept-gif explain "Meta-Lobe RSI: an inner loop writes to a ledger, a meta-lobe proposes changes, and a safety gate advises only" \
  --model llama3.2 --base-url http://localhost:11434/v1 \
  --save-spec meta-lobe-rsi.json -o meta-lobe-rsi.gif

# Hosted API
export CONCEPT_GIF_API_KEY=...   # or OPENAI_API_KEY
concept-gif explain "how a self-improving agent loop is kept safe" --model gpt-4o-mini -o loop.gif
```

A model (or your own hand-written storyboard) can produce [`examples/meta-lobe-rsi.json`](examples/meta-lobe-rsi.json), which renders as:

```bash
concept-gif render examples/meta-lobe-rsi.json -o meta-lobe-rsi.gif
```

![Meta-Lobe RSI: Inner loop, Ledger, Meta-Lobe and Safety gate around a cycle](examples/meta-lobe-rsi.gif)

> Tip: `--save-spec` keeps the storyboard a model produced, so you can tweak a label and re-render without calling the model again.

## Declarative specs: templates, init, render

v2 adds a small authoring loop on top of the existing storyboard commands. JSON always works; YAML needs `pip install 'concept-gif[yaml]'`.

```bash
concept-gif templates
concept-gif init edge-cache-swr -o spec.yml
concept-gif render spec.yml -o out.gif
```

`templates` lists every built-in template with a one-line description. `init` writes an editable spec. `render` accepts the original storyboard format **and** a freeform graph spec with nodes, directed edges, packet/highlight steps, captions, an optional footer, and configurable FPS / 4:3 dimensions.

A graph spec looks like [`examples/request-path.json`](examples/request-path.json):

```json
{
  "title": "Request path",
  "template": "graph",
  "nodes": [
    {"id": "client", "label": "Client", "x": 40, "y": 104},
    {"id": "edge", "label": "Edge", "x": 132, "y": 104},
    {"id": "origin", "label": "Origin", "x": 224, "y": 104}
  ],
  "edges": [
    {"from": "client", "to": "edge"},
    {"from": "edge", "to": "origin"}
  ],
  "steps": [
    {"highlight": ["client"], "caption": "request leaves"},
    {"packet": {"from": "client", "to": "edge"}, "highlight": ["edge"]},
    {"packet": {"from": "edge", "to": "origin"}, "highlight": ["origin"]}
  ],
  "caption": "nodes, arrows, packets",
  "footer": "edit labels, then render",
  "fps": 20,
  "width": 792,
  "height": 594
}
```

```bash
concept-gif render examples/request-path.json -o request-path.gif
```

![Request path: a packet moves from Client to Edge to Origin](examples/request-path.gif)

Existing commands stay the same: `explain`, `plan`, `validate`, and `render` of the original storyboard JSON/YAML files.

## All 11 templates

Each template draws a different visual mechanism, so different ideas don't end up looking the same.
Every example below ships in [`examples/`](examples/) as a `.json` storyboard next to its `.gif`.
Copy a storyboard, change the labels, and render it.

| Template | Use it for | Example |
| --- | --- | --- |
| [`batch`](#batch--continuous-batching) | parallel slots that refill as work finishes | Continuous batching |
| [`experts`](#experts--mixture-of-experts) | fan-out where only a few of many parts activate | Mixture of experts |
| [`speculate`](#speculate--speculative-decoding) | a fast guesser checked by a slower verifier | Speculative decoding |
| [`compress`](#compress--quantization) | something shrinking, with a before/after cost | Quantization |
| [`window`](#window--sliding-window) | attention or lookup limited to recent items | Sliding window |
| [`cache`](#cache--prompt-caching) | reusing a shared prefix across runs | Prompt caching |
| [`route`](#route--model-routing) | splitting work between a cheap and an expensive path | Model routing |
| [`compare`](#compare--kv-cache) | two or three lanes side by side | KV cache |
| [`gate`](#gate--safety-gate) | items passing or bouncing off a check | Safety gate |
| [`loop`](#loop--meta-lobe-rsi) | a cycle with feedback | Meta-Lobe RSI |
| [`flow`](#flow--rag-pipeline) | a left-to-right sequence of steps | RAG pipeline |

### `batch` — Continuous batching

**When to use:** parallel workers or slots where finished work is replaced straight away, instead of waiting for a whole batch.

![Continuous batching: finished slots refill immediately](examples/continuous-batching.gif)

```json
{
  "title": "Continuous batching",
  "template": "batch",
  "slots": 4,
  "lengths": [8, 14, 10, 6],
  "caption": "finished slots refill immediately"
}
```

`slots`: 2-5 lanes. `lengths`: relative length of each slot's first job.

```bash
concept-gif render examples/continuous-batching.json -o continuous-batching.gif
```

### `experts` — Mixture of experts

**When to use:** a router sends each input to only a few of many specialists, so most capacity stays idle.

![Mixture of experts: only 2 of 8 experts fire](examples/mixture-of-experts.gif)

```json
{
  "title": "Mixture of experts",
  "template": "experts",
  "experts": 8,
  "active": 2,
  "caption": "only 2 of 8 experts fire"
}
```

`experts`: 4-8. `active`: 1-3.

```bash
concept-gif render examples/mixture-of-experts.json -o mixture-of-experts.gif
```

### `speculate` — Speculative decoding

**When to use:** a cheap, fast draft is checked in one pass by a slower, more accurate verifier; some guesses are kept, the rest thrown away. This is the hero GIF at the [top of this page](#concept-gif).

![Speculative decoding: small drafts fast, big checks in parallel](examples/speculative-decoding.gif)

```json
{
  "title": "Speculative decoding",
  "template": "speculate",
  "draft": "small",
  "verify": "big",
  "tokens": 5,
  "accepted": 3,
  "caption": "small drafts fast, big checks in parallel"
}
```

`draft` / `verify`: labels for the two models. `tokens`: drafted tokens. `accepted`: how many pass.

```bash
concept-gif render examples/speculative-decoding.json -o speculative-decoding.gif
```

### `compress` — Quantization

**When to use:** precision or size is reduced, and you want to show the saving (here, memory).

![Quantization: fewer bits per weight, 4x less memory](examples/quantisation.gif)

```json
{
  "title": "Quantization",
  "template": "compress",
  "before": "16-bit",
  "after": "4-bit",
  "ratio": 4,
  "bar_label": "memory",
  "caption": "fewer bits per weight, 4x less memory"
}
```

`before` / `after`: labels on the two grids. `ratio`: how much the bar shrinks. `bar_label`: what the bar measures.

```bash
concept-gif render examples/quantisation.json -o quantisation.gif
```

### `window` — Sliding window

**When to use:** each step only looks back over a fixed number of recent items, and the window moves along.

![Sliding window: only looks back 4 tokens](examples/sliding-window.gif)

```json
{
  "title": "Sliding window",
  "template": "window",
  "tokens": 9,
  "window": 5,
  "caption": "only looks back 4 tokens"
}
```

`tokens`: 7-11. `window`: 3-5.

```bash
concept-gif render examples/sliding-window.json -o sliding-window.gif
```

### `cache` — Prompt caching

**When to use:** repeated requests share a prefix that is computed once and reused, so only the tail is new work.

![Prompt caching: reuse shared prefix, compute only the tail](examples/prompt-caching.gif)

```json
{
  "title": "Prompt caching",
  "template": "cache",
  "prefix": 6,
  "suffix": 2,
  "prefix_label": "cached",
  "runs": ["1st ask", "2nd ask", "3rd ask"],
  "caption": "reuse shared prefix, compute only the tail"
}
```

`prefix` / `suffix`: token counts. `runs`: labels for each repeated request.

```bash
concept-gif render examples/prompt-caching.json -o prompt-caching.gif
```

### `route` — Model routing

**When to use:** a decision point sends easy work down a cheap path and hard work down an expensive one.

![Model routing: small model first, big only when hard](examples/model-routing.gif)

```json
{
  "title": "Model routing",
  "template": "route",
  "easy_label": "easy",
  "hard_label": "hard",
  "small_label": "small",
  "big_label": "big",
  "caption": "small model first, big only when hard"
}
```

`easy_label` / `hard_label`: the two kinds of request. `small_label` / `big_label`: the two destinations.

```bash
concept-gif render examples/model-routing.json -o model-routing.gif
```

### `compare` — KV cache

**When to use:** two or three versions of the same process side by side, so the difference in progress is obvious.

![KV cache: with and without, side by side](examples/kv-cache-compare.gif)

```json
{
  "title": "KV cache",
  "template": "compare",
  "lanes": [
    {"label": "without", "count": 6, "tone": "light"},
    {"label": "with", "count": 9, "tone": "light"}
  ]
}
```

`lanes`: 2-3 lanes, each with a `label`, a token `count` and a `tone`.

```bash
concept-gif render examples/kv-cache-compare.json -o kv-cache-compare.gif
```

### `gate` — Safety gate

**When to use:** candidates are checked one by one; some pass through, others bounce off.

![Safety gate: safe changes pass, a change to the tests is rejected](examples/safety-gate.gif)

```json
{
  "title": "Safety gate",
  "template": "gate",
  "gate": "checks",
  "items": [
    {"label": "safe tweak", "passes": true},
    {"label": "edit tests", "passes": false},
    {"label": "lower limit", "passes": true}
  ]
}
```

`gate`: label on the barrier. `items`: 2-4 items, each with a `label` and `passes` (true/false).

```bash
concept-gif render examples/safety-gate.json -o safety-gate.gif
```

### `loop` — Meta-Lobe RSI

**When to use:** a repeating cycle where the output feeds back into the next round.

![Meta-Lobe RSI: advise only, never change tests](examples/meta-lobe-rsi.gif)

```json
{
  "title": "Meta-Lobe RSI",
  "template": "loop",
  "steps": ["Inner loop", "Ledger", "Meta-Lobe", "Safety gate"],
  "caption": "advise only, never change tests"
}
```

`steps`: 3-5 labels around the cycle.

```bash
concept-gif render examples/meta-lobe-rsi.json -o meta-lobe-rsi.gif
```

### `flow` — RAG pipeline

**When to use:** a straightforward sequence of steps from input to output.

![RAG pipeline: look it up, then answer](examples/rag-pipeline.gif)

```json
{
  "title": "RAG pipeline",
  "template": "flow",
  "steps": ["Question", "Retrieve", "Rerank", "Answer"],
  "caption": "look it up, then answer"
}
```

`steps`: 2-5 labels, left to right.

```bash
concept-gif render examples/rag-pipeline.json -o rag-pipeline.gif
```

## Popular AI & CS concept examples

Six more templates, each drawn for one widely shared idea. Every example ships in [`examples/`](examples/)
as a `.json` storyboard next to its `.gif`. These templates need only a `title` (plus an optional `caption`).

| Template | What it shows | Example |
| --- | --- | --- |
| [`attention`](#attention--self-attention-q-k-v) | a query scoring keys, then mixing values by those weights | Self-attention Q K V |
| [`diffusion`](#diffusion--diffusion-denoising) | noise removed step by step until a clean image appears | Diffusion denoising |
| [`lora`](#lora--lora-fine-tuning) | frozen base weights plus a tiny trainable low-rank pair | LoRA fine-tuning |
| [`rlhf`](#rlhf--rlhf-reward-loop) | candidate answers scored by a reward model, policy updated | RLHF reward loop |
| [`backprop`](#backprop--backpropagation) | forward activations, then gradients flowing back to update weights | Backpropagation |
| [`bpe`](#bpe--bpe-tokenisation) | frequent character pairs merging into subword tokens | BPE tokenisation |

### `attention` — Self-attention Q K V

**When to use:** each token looks at every other token, gives the relevant ones more weight, and blends their values.

```json
{
  "title": "Self-attention Q K V",
  "template": "attention",
  "caption": "query weighs keys, mixes values"
}
```

```bash
concept-gif render examples/self-attention.json -o self-attention.gif
```

![Self-attention: the query "it" scores every key, attending most to "cat", then mixes the values by those weights into the output](examples/self-attention.gif)

### `diffusion` — Diffusion denoising

**When to use:** a generative model starts from pure noise and removes it step by step to reveal a clean result.

```json
{
  "title": "Diffusion denoising",
  "template": "diffusion",
  "caption": "noise removed step by step"
}
```

```bash
concept-gif render examples/diffusion-denoising.json -o diffusion-denoising.gif
```

![Diffusion denoising: a noisy grid is cleaned step by step into a clear image](examples/diffusion-denoising.gif)

### `lora` — LoRA fine-tuning

**When to use:** a large pretrained weight matrix stays frozen while only a small low-rank pair `A x B` is trained and added to it.

```json
{
  "title": "LoRA fine-tuning",
  "template": "lora",
  "caption": "freeze W, train tiny A x B"
}
```

```bash
concept-gif render examples/lora-finetuning.json -o lora-finetuning.gif
```

![LoRA fine-tuning: frozen weights W beside a thin trainable matrix A and a wide trainable matrix B, whose product A x B is merged into W + A x B](examples/lora-finetuning.gif)

### `rlhf` — RLHF reward loop

**When to use:** a model proposes several answers, a reward model scores them, and the best one teaches the policy, again and again.

```json
{
  "title": "RLHF reward loop",
  "template": "rlhf",
  "caption": "score answers, update the policy"
}
```

```bash
concept-gif render examples/rlhf-loop.json -o rlhf-loop.gif
```

![RLHF reward loop: a prompt produces three candidate answers, the reward model scores them, the best answer updates the policy, and the loop repeats](examples/rlhf-loop.gif)

### `backprop` — Backpropagation

**When to use:** activations flow forward through a network, a loss is measured, and gradients flow backward to update the weights.

```json
{
  "title": "Backpropagation",
  "template": "backprop",
  "caption": "forward pass, then gradients flow back"
}
```

```bash
concept-gif render examples/backpropagation.json -o backpropagation.gif
```

![Backpropagation: activations flow left to right to the loss, then gradients flow right to left and the weights are updated](examples/backpropagation.gif)

### `bpe` — BPE tokenisation

**When to use:** text is split into characters and the most frequent neighbouring pairs are merged until compact subword tokens remain.

```json
{
  "title": "BPE tokenisation",
  "template": "bpe",
  "caption": "frequent pairs merge into subwords"
}
```

```bash
concept-gif render examples/bpe-tokenisation.json -o bpe-tokenisation.gif
```

![BPE tokenisation: the characters l o w e s t merge pair by pair into low and est, then into the single token lowest](examples/bpe-tokenisation.gif)

## Engineering & systems templates

Five templates for common backend and research loops. Each one needs only a `title` (plus an optional `caption`) and keeps the same greyscale 4:3 style.

| Template | What it shows | Example |
| --- | --- | --- |
| [`edge-cache-swr`](#edge-cache-swr--cdn-stale-while-revalidate) | cache hit, then stale serve plus async revalidate | Edge cache SWR |
| [`circuit-breaker`](#circuit-breaker--closed-open-half-open) | closed, open, half-open, recovery probe | Circuit breaker |
| [`rag-pipeline`](#rag-pipeline--embed-search-rerank-answer) | query, embed, vector search, rerank, context, answer | RAG retrieval |
| [`event-queue-worker`](#event-queue-worker--retry-and-dead-letter) | producer, queue, workers, retry, dead-letter | Event queue worker |
| [`rsi-loop`](#rsi-loop--propose-score-keep-or-revert) | propose a diff, score it, keep or revert | RSI coding loop |

### `edge-cache-swr` — CDN stale-while-revalidate

**When to use:** an edge node answers from cache; a stale hit is served immediately while the origin revalidates in the background.

![Edge cache SWR: stale hit, then revalidate](examples/edge-cache-swr.gif)

```json
{
  "title": "Edge cache SWR",
  "template": "edge-cache-swr",
  "caption": "stale hit, then revalidate"
}
```

```bash
concept-gif render examples/edge-cache-swr.json -o edge-cache-swr.gif
```

### `circuit-breaker` — Closed, Open, Half-open

**When to use:** calls pass while the breaker is closed, trip open after a failure threshold, then a probe decides whether to close again.

![Circuit breaker: trip open, probe, then close](examples/circuit-breaker.gif)

```json
{
  "title": "Circuit breaker",
  "template": "circuit-breaker",
  "caption": "trip open, probe, then close"
}
```

```bash
concept-gif render examples/circuit-breaker.json -o circuit-breaker.gif
```

### `rag-pipeline` — Embed, search, rerank, answer

**When to use:** a query is embedded, nearest neighbours are retrieved, results are reranked, and the LLM answers from that context. The older [`examples/rag-pipeline.json`](examples/rag-pipeline.json) still renders with the `flow` template.

![RAG retrieval: embed, search, rerank, answer](examples/rag-retrieval.gif)

```json
{
  "title": "RAG retrieval",
  "template": "rag-pipeline",
  "caption": "embed, search, rerank, answer"
}
```

```bash
concept-gif render examples/rag-retrieval.json -o rag-retrieval.gif
```

### `event-queue-worker` — Retry and dead-letter

**When to use:** a producer enqueues work, a worker pool consumes it, a failed job retries, and a poison message lands on the dead-letter queue.

![Event queue worker: retry twice, then dead-letter](examples/event-queue-worker.gif)

```json
{
  "title": "Event queue worker",
  "template": "event-queue-worker",
  "caption": "retry twice, then dead-letter"
}
```

```bash
concept-gif render examples/event-queue-worker.json -o event-queue-worker.gif
```

### `rsi-loop` — Propose, score, keep or revert

**When to use:** a coding loop proposes a diff against the current champion, a score gate keeps or reverts it, and the next round starts from the winner.

![RSI coding loop: keep a diff only if it scores](examples/rsi-loop.gif)

```json
{
  "title": "RSI coding loop",
  "template": "rsi-loop",
  "caption": "keep a diff only if it scores"
}
```

```bash
concept-gif render examples/rsi-loop.json -o rsi-loop.gif
```

## Storyboard schema

Common fields for every template:

- `title`: required, at most 5 words and 32 characters.
- `template`: required, one of the 22 storyboard template names above, or `graph` for a freeform node-and-edge spec.
- `caption`: optional, at most 7 words and 44 characters.
- `fps`: 10-25 (default 20). `duration`: 2-12 seconds (default 6).
- Labels: at most 3 words and 18 characters.
- Unknown fields are rejected, and every problem is reported at once.

Labels are also limited by width: if a label is too wide for its box, or would collide
with something else, rendering stops with a layout error instead of drawing an unreadable frame.

## CLI reference

```text
concept-gif [-h] [--version] {render,explain,plan,validate,templates,init} ...
```

| Command | What it does | Example |
| --- | --- | --- |
| `render SPEC -o OUT.gif [--scale {1,2,3,4}]` | Render a JSON or YAML storyboard or graph spec to a GIF | `concept-gif render examples/sliding-window.json -o window.gif` |
| `explain TEXT -o OUT.gif [options]` | Turn a plain-English description into a GIF | `concept-gif explain "how prompt caching works" -o cache.gif` |
| `plan TEXT [options]` | Print the storyboard JSON for a description, without rendering | `concept-gif plan "how mixture of experts works"` |
| `validate SPEC` | Check a storyboard or graph spec and report every problem | `concept-gif validate examples/quantisation.json` |
| `templates` | List built-in templates with short descriptions | `concept-gif templates` |
| `init TEMPLATE -o SPEC` | Scaffold an editable JSON or YAML spec from a template | `concept-gif init circuit-breaker -o spec.yml` |

Options for `explain` and `plan`:

| Option | Meaning |
| --- | --- |
| `--template NAME` | Force one of the 22 storyboard templates |
| `--model NAME` | Use an OpenAI-compatible chat model (omit for the offline planner) |
| `--base-url URL` | API base URL, e.g. `http://localhost:11434/v1` (or set `CONCEPT_GIF_API_URL`) |
| `--save-spec FILE` | (`explain` only) also write the storyboard JSON |
| `--scale {1,2,3,4}` | (`explain` and `render`) output scale over the 264x198 base; default 3 = 792x594, 4 = 1056x792 |

More `explain` tricks:

```bash
concept-gif explain - -o p.gif < notes.txt              # read the description from stdin
concept-gif explain "kv cache vs no cache" -o kv.gif    # "vs" picks the compare template
```

Exit codes: `0` ok, `2` invalid storyboard or missing file, `3` layout check failed.

## Python API

```python
from concept_gif import plan_offline, render_gif, load_spec

render_gif(load_spec("examples/mixture-of-experts.json"), "moe.gif")
render_gif(plan_offline("how sliding window attention works"), "window.gif")
```

`load_spec` and `validate` raise `SpecError`; `render_gif` raises `LayoutError` if a frame fails the layout check.

## How it works

1. **Validate** the storyboard against the schema limits.
2. **Draw** each frame on a supersampled canvas in the 264x198 design grid, then downscale for clean anti-aliasing.
3. **Check** every frame: no text overlap, no label outside its box, nothing clipped.
4. **Encode** a looping GIF with a fixed grey palette. Identical consecutive frames are merged, and their delays are added together, so the total loop length always equals `duration`.

## Why greyscale minimal diagrams work

- **One thing moves at a time.** Motion shows the order of events without arrows and paragraphs.
- **Greyscale removes decoration.** With no colour coding to decode, attention goes to position, order and change.
- **Few words.** Labels are capped at three words, so the picture carries the idea and the text that follows explains it.
- **Loops.** Every GIF loops forever, so a viewer can watch it two or three times before reading on.
- **Small and portable.** Fixed 64-grey palette, a few tens to a few hundreds of KB, and it plays anywhere a GIF plays.

## Running tests

```bash
pip install -e '.[dev]'
pytest
ruff check .
mypy concept_gif tests
```

The suite covers schema validation, layout rejection, all storyboard templates, the
offline planner, the CLI (`templates`, `init`, `render` with JSON and YAML), graph
spec errors, and GIF checks (magic bytes, multi-frame animation, non-blank pixels,
expected dimensions, white background, greyscale palette, infinite loop and total
loop duration).

## Licence

Code is MIT licensed (see [LICENSE](LICENSE)). The bundled Geist font is
licensed under the SIL Open Font License 1.1 (see `concept_gif/fonts/OFL.txt`).

## AI Agent / Grok Bot Skill

Want your AI assistant (Grok Bot, Cursor, or any `SKILL.md`-compatible agent) to automatically show a clean looping GIF *before* explaining complex technical concepts? Drop [`skills/concept-gif/SKILL.md`](skills/concept-gif/SKILL.md) straight into your agent's skills library.

## Beyond AI: Economics, Politics & Other Concepts

`concept-gif` isn't limited to machine learning — any mechanism that moves over time can be turned into a 5-second visual loop.

### Cantillon Effect (`flow`)

How newly created money reaches asset holders first and wage earners last, widening the gap before prices settle.

![Cantillon Effect](examples/cantillon-effect.gif)

```bash
concept-gif render examples/cantillon-effect.json -o examples/cantillon-effect.gif
```

### Overton Window (Political Discourse Shift)

How a fixed stance on the political spectrum can be relabelled over time as the window of mainstream discourse shifts (in either direction depending on the era and issue — a concept coined by Joseph Overton at the Mackinac Center for Public Policy).

![Overton Window](examples/overton-window.gif)
