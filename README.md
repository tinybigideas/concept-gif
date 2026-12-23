# concept-gif

Turn a complex concept into a **simple, looping, greyscale explainer GIF**.

![Tool-calling loop](examples/tool-calling-loop.gif)

Give it a short storyboard (JSON) or a plain-English description, and it draws a
minimal animated diagram: a bold title in the top-left corner, a few
rounded-square tokens, tiny one-to-three-word labels, and a 4:3 canvas on a
plain white background. A built-in layout check refuses any frame where text
would overlap, crowd or clip, so the output stays readable.

## Gallery: complex AI interactions, made simple

All ten examples ship in [`examples/`](examples/) as JSON storyboards next to their GIFs.

<table>
  <tr>
    <td align="center"><img src="examples/tool-calling-loop.gif" width="360" alt="Tool-calling loop"><br><b>Tool-calling loop</b><br><code>loop</code></td>
    <td align="center"><img src="examples/meta-lobe-rsi.gif" width="360" alt="Meta-Lobe RSI"><br><b>Meta-Lobe RSI</b><br><code>loop</code></td>
  </tr>
  <tr>
    <td align="center"><img src="examples/speculative-decoding.gif" width="360" alt="Speculative decoding"><br><b>Speculative decoding</b><br><code>flow</code></td>
    <td align="center"><img src="examples/multi-agent-handoff.gif" width="360" alt="Multi-agent handoff"><br><b>Multi-agent handoff</b><br><code>flow</code></td>
  </tr>
  <tr>
    <td align="center"><img src="examples/rag-pipeline.gif" width="360" alt="RAG pipeline"><br><b>RAG pipeline</b><br><code>flow</code></td>
    <td align="center"><img src="examples/context-compaction.gif" width="360" alt="Context compaction"><br><b>Context compaction</b><br><code>compare</code></td>
  </tr>
  <tr>
    <td align="center"><img src="examples/kv-cache-compare.gif" width="360" alt="KV cache"><br><b>KV cache</b><br><code>compare</code></td>
    <td align="center"><img src="examples/prompt-injection-gate.gif" width="360" alt="Prompt injection"><br><b>Prompt injection</b><br><code>gate</code></td>
  </tr>
  <tr>
    <td align="center"><img src="examples/eval-gate.gif" width="360" alt="Eval gate"><br><b>Eval gate</b><br><code>gate</code></td>
    <td align="center"><img src="examples/safety-gate.gif" width="360" alt="Safety gate"><br><b>Safety gate</b><br><code>gate</code></td>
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
concept-gif render examples/tool-calling-loop.json -o tool-loop.gif

# Describe a concept in plain English (offline, deterministic, no API key)
concept-gif explain "RAG pipeline: question -> retrieve -> rerank -> answer" -o rag.gif

# See the storyboard the planner would use, without rendering
concept-gif plan "Tool loop: think -> call tool -> read result -> update plan"

# Check a storyboard without rendering
concept-gif validate examples/eval-gate.json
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

| Template | Use for | Main fields | Examples |
| --- | --- | --- | --- |
| `flow` | a left-to-right pipeline | `steps`: 2-5 labels | RAG pipeline, speculative decoding, multi-agent handoff |
| `loop` | a cycle or feedback loop | `steps`: 3-5 labels | Meta-Lobe RSI, tool-calling loop |
| `compare` | side-by-side lanes of tokens | `lanes`: 2-3 of `{label, count, tone}` | KV cache, context compaction |
| `gate` | items that pass or bounce off a check | `gate` label, `items`: 2-4 of `{label, passes}` | safety gate, prompt injection, eval gate |

## Storyboard schema

```json
{
  "title": "Eval gate",
  "template": "gate",
  "gate": "tests + lint",
  "items": [
    {"label": "tested fix", "passes": true},
    {"label": "lucky guess", "passes": false}
  ],
  "caption": "prove every gate can fail",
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
