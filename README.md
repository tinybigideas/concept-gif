# concept-gif

Turn a complex concept into a **simple, looping, greyscale explainer GIF**.

![Speculative decoding](examples/speculative-decoding.gif)

Give it a short storyboard (JSON) or a plain-English description, and it draws a
minimal animated diagram: a bold title in the top-left corner, crisp greyscale
geometry, tiny one-to-three-word labels, and a 4:3 canvas on a plain white
background. A built-in layout check refuses any frame where text would overlap,
crowd or clip, so the output stays readable.

## Gallery: 11 distinct templates, zero lookalikes

All eleven examples ship in [`examples/`](examples/) as JSON storyboards next to their GIFs — each using its own visual mechanism.

<table>
  <tr>
    <td align="center"><img src="examples/mixture-of-experts.gif" width="360" alt="Mixture of experts"><br><b>Mixture of experts</b><br><code>experts</code></td>
    <td align="center"><img src="examples/speculative-decoding.gif" width="360" alt="Speculative decoding"><br><b>Speculative decoding</b><br><code>speculate</code></td>
  </tr>
  <tr>
    <td align="center"><img src="examples/sliding-window.gif" width="360" alt="Sliding window"><br><b>Sliding window</b><br><code>window</code></td>
    <td align="center"><img src="examples/quantisation.gif" width="360" alt="Quantization"><br><b>Quantization</b><br><code>compress</code></td>
  </tr>
  <tr>
    <td align="center"><img src="examples/continuous-batching.gif" width="360" alt="Continuous batching"><br><b>Continuous batching</b><br><code>batch</code></td>
    <td align="center"><img src="examples/prompt-caching.gif" width="360" alt="Prompt caching"><br><b>Prompt caching</b><br><code>cache</code></td>
  </tr>
  <tr>
    <td align="center"><img src="examples/model-routing.gif" width="360" alt="Model routing"><br><b>Model routing</b><br><code>route</code></td>
    <td align="center"><img src="examples/kv-cache-compare.gif" width="360" alt="KV cache"><br><b>KV cache</b><br><code>compare</code></td>
  </tr>
  <tr>
    <td align="center"><img src="examples/meta-lobe-rsi.gif" width="360" alt="Meta-Lobe RSI"><br><b>Meta-Lobe RSI</b><br><code>loop</code></td>
    <td align="center"><img src="examples/safety-gate.gif" width="360" alt="Safety gate"><br><b>Safety gate</b><br><code>gate</code></td>
  </tr>
  <tr>
    <td align="center" colspan="2"><img src="examples/rag-pipeline.gif" width="360" alt="RAG pipeline"><br><b>RAG pipeline</b><br><code>flow</code></td>
  </tr>
</table>

## Why greyscale minimal diagrams work

- **One thing moves at a time.** Motion shows the order of events without arrows and paragraphs.
- **Greyscale removes decoration.** With no colour coding to decode, attention goes to position, order and change.
- **Few words.** Labels are capped at three words, so the picture carries the idea and the text that follows explains it.
- **Loops.** Every GIF loops forever, so a viewer can watch it two or three times before reading on.
- **Small and portable.** Fixed 64-grey palette, a few tens to a few hundreds of KB, and it plays anywhere a GIF plays.

## Install

```bash
pip install .
# or, for development:
pip install -e '.[dev]'
concept-gif --version
```

Python 3.10+. The only runtime dependency is Pillow. YAML storyboards optionally need `pip install 'concept-gif[yaml]'`.

## Quickstart

```bash
# Render a storyboard file to a GIF
concept-gif render examples/speculative-decoding.json -o speculative.gif

# Describe a concept in plain English (offline, deterministic, no API key)
concept-gif explain "how mixture of experts works" -o moe.gif
concept-gif explain "RAG pipeline: question -> retrieve -> rerank -> answer" -o rag.gif

# See the storyboard the planner would use, without rendering
concept-gif plan "how sliding window attention works"

# Check a storyboard without rendering
concept-gif validate examples/quantisation.json
```

Other options:

```bash
concept-gif explain "photosynthesis" --template loop -o p.gif   # force a template
concept-gif explain - -o p.gif < notes.txt                       # read the description from stdin
concept-gif explain "kv cache vs no cache" --save-spec kv.json   # keep the storyboard
concept-gif render spec.json -o big.gif --scale 4                # 1056x792 (default scale 3 = 792x594)
```

Exit codes: `0` ok, `2` invalid storyboard or missing file, `3` layout check failed.

## Templates

| Template | Visual mechanism | Main fields | Example |
| --- | --- | --- | --- |
| `batch` | parallel slot lanes refilling immediately | `slots` (2-5), `lengths` | Continuous batching |
| `experts` | fan-out to N expert bars, only top-k active | `experts` (4-8), `active` (1-3) | Mixture of experts |
| `speculate` | small draft burst + big parallel verify comb | `draft`, `verify`, `tokens`, `accepted` | Speculative decoding |
| `compress` | high-precision grid shrinking + memory bar | `before`, `after`, `ratio`, `bar_label` | Quantization |
| `window` | sliding frame + curved look-back arcs | `tokens` (7-11), `window` (3-5) | Sliding window |
| `cache` | shared cached prefix bracket + latency bars | `prefix`, `suffix`, `prefix_label`, `runs` | Prompt caching |
| `route` | diamond router splitting easy vs hard | `easy_label`, `hard_label`, `small_label`, `big_label` | Model routing |
| `compare` | side-by-side token lanes | `lanes`: 2-3 of `{label, count, tone}` | KV cache |
| `loop` | cyclic orbit with feedback | `steps`: 3-5 labels | Meta-Lobe RSI |
| `gate` | items passing or bouncing off a check | `gate` label, `items`: 2-4 of `{label, passes}` | Safety gate |
| `flow` | left-to-right pipeline | `steps`: 2-5 labels | RAG pipeline |

## Storyboard schema

```json
{
  "title": "Speculative decoding",
  "template": "speculate",
  "draft": "small",
  "verify": "big",
  "tokens": 5,
  "accepted": 3,
  "caption": "small drafts fast, big checks in parallel",
  "fps": 20,
  "duration": 6.0
}
```

Limits keep every GIF simple:

- `title`: required, at most 5 words and 32 characters.
- Labels: at most 3 words and 18 characters.
- `caption`: optional, at most 7 words and 44 characters.
- `fps`: 10-25 (default 20). `duration`: 2-12 seconds (default 6).
- Unknown fields are rejected, and every problem is reported at once.

Labels are also limited by width: if a label is too wide for its box, or would
collide with something else, rendering stops with a layout error instead of
drawing an unreadable frame.

## Planner: offline and LLM

Without `--model`, `explain` and `plan` use the offline planner. It reads arrows
(`a -> b -> c`), bullet or numbered lists, comma-separated steps and keywords
(`mixture of experts`, `speculative`, `sliding window`, `quantization`,
`continuous batching`, `prompt caching`, `model routing`, `vs`, `loop`,
`gate`, ...) to choose a template and labels.

For richer plans, point it at any OpenAI-compatible chat endpoint:

```bash
# Hosted API
export CONCEPT_GIF_API_KEY=...   # or OPENAI_API_KEY
concept-gif explain "how speculative decoding works" --model gpt-4o-mini -o spec.gif

# Local Ollama
concept-gif explain "how speculative decoding works" --model llama3.2 \
  --base-url http://localhost:11434/v1 -o spec.gif
```

The model's JSON reply goes through the same strict validator. If the endpoint
is unavailable or the reply is invalid, the offline planner is used instead.

## Python API

```python
from concept_gif import plan_offline, render_gif, load_spec

render_gif(load_spec("examples/mixture-of-experts.json"), "moe.gif")
render_gif(plan_offline("how sliding window attention works"), "window.gif")
```

## How it works

1. **Validate** the storyboard against the schema limits.
2. **Draw** each frame on a supersampled canvas in the 264x198 design grid, then downscale for clean anti-aliasing.
3. **Check** every frame: no text overlap, no label outside its box, nothing clipped.
4. **Encode** a looping GIF with a fixed grey palette. Identical consecutive frames are merged, and their delays are added together, so the total loop length always equals `duration`.

## Tests

```bash
pip install -e '.[dev]'
pytest
```

The suite covers schema validation, layout rejection, all eleven templates, the
offline planner, the CLI, and GIF checks (white background, greyscale palette,
infinite loop and total loop duration).

## Licence

Code is MIT licensed (see [LICENSE](LICENSE)). The bundled Geist font is
licensed under the SIL Open Font License 1.1 (see `concept_gif/fonts/OFL.txt`).
