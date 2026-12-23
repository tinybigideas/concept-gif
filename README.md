# concept-gif

Turn a complex concept into a **simple, looping, greyscale explainer GIF**.

Give it a short storyboard (JSON) or a plain-English description, and it draws a
minimal animated diagram: a bold title in the top-left corner, a few
rounded-square tokens, tiny one-to-three-word labels, and a 4:3 canvas on a
plain white background. A built-in layout check refuses any frame where text
would overlap, crowd or clip, so the output stays readable.

![RAG pipeline](examples/rag-pipeline.gif)
![Meta-Lobe RSI](examples/meta-lobe-rsi.gif)
![KV cache](examples/kv-cache-compare.gif)
![Safety gate](examples/safety-gate.gif)

## Why greyscale minimal diagrams work

- **One thing moves at a time.** Motion shows the order of events without arrows and paragraphs.
- **Greyscale removes decoration.** With no colour coding to decode, attention goes to position, order and change.
- **Few words.** Labels are capped at three words, so the picture carries the idea and the text that follows explains it.
- **Loops.** Every GIF loops forever, so a viewer can watch it two or three times before reading on.
- **Small and portable.** Fixed 64-grey palette, a few tens of KB, and it plays anywhere a GIF plays.

## Install

```bash
pip install -e .
concept-gif --version
```

Python 3.10+. The only runtime dependency is Pillow. YAML storyboards optionally need `pip install 'concept-gif[yaml]'`.

## Quickstart

```bash
# Render a storyboard file to a GIF
concept-gif render examples/rag-pipeline.json -o rag.gif

# Describe a concept in plain English (offline, deterministic, no API key)
concept-gif explain "RAG pipeline: question -> retrieve -> rerank -> answer" -o rag.gif

# See the storyboard the planner would use, without rendering
concept-gif plan "Meta-Lobe loop: inner loop -> ledger -> meta-lobe -> safety gate"

# Check a storyboard without rendering
concept-gif validate examples/safety-gate.json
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

| Template | Use for | Main fields |
| --- | --- | --- |
| `flow` | a left-to-right pipeline | `steps`: 2-5 labels |
| `loop` | a cycle or feedback loop | `steps`: 3-5 labels |
| `compare` | side-by-side lanes of tokens | `lanes`: 2-3 of `{label, count, tone}` |
| `gate` | items that pass or bounce off a check | `gate` label, `items`: 2-4 of `{label, passes}` |

## Storyboard schema

```json
{
  "title": "Safety gate",
  "template": "gate",
  "gate": "checks",
  "items": [
    {"label": "safe tweak", "passes": true},
    {"label": "edit tests", "passes": false}
  ],
  "caption": "only safe changes pass",
  "fps": 20,
  "duration": 6.0
}
```

Limits keep every GIF simple:

- `title`: required, at most 5 words and 32 characters.
- Labels (`steps`, lane labels, item labels, `gate`): at most 3 words and 18 characters.
- `caption`: optional, at most 7 words and 44 characters.
- `lanes[].count`: 1-10. `lanes[].tone`: `ink`, `dark`, `mid`, `light`, `pale` or `outline`.
- `fps`: 10-25 (default 20). `duration`: 3-12 seconds (default 6).
- Unknown fields are rejected, and every problem is reported at once.

Labels are also limited by width: if a label is too wide for its box, or would
collide with something else, rendering stops with a layout error instead of
drawing an unreadable frame.

## Planner: offline and LLM

Without `--model`, `explain` and `plan` use the offline planner. It reads arrows
(`a -> b -> c`), bullet or numbered lists, comma-separated steps and keywords
(`vs`, `loop`, `gate`, ...) to choose a template and labels. It cleans titles by
removing lead-ins such as "how does" or "explain", trailing punctuation and
"works", and applies sentence case while keeping acronyms such as RAG or KV.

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

render_gif(load_spec("examples/meta-lobe-rsi.json"), "loop.gif")
render_gif(plan_offline("water cycle: evaporation -> condensation -> rain -> collection"), "cycle.gif")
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

The suite covers schema validation, layout rejection, all four templates, the
offline planner, the CLI, and GIF checks (white background, greyscale palette,
infinite loop and total loop duration).

## Licence

Code is MIT licensed (see [LICENSE](LICENSE)). The bundled Geist font is
licensed under the SIL Open Font License 1.1 (see `concept_gif/fonts/OFL.txt`).
