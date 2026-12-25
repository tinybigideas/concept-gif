"""Command-line interface: concept-gif render | explain | plan | validate | templates | init."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .catalog import TEMPLATE_INFO, default_spec, list_templates
from .planner import plan
from .renderer import LayoutError, render_gif
from .schema import TEMPLATES, SpecError, load_spec


def _render(sb: Any, out: str, scale: int) -> int:
    try:
        render_gif(sb, out, scale=scale)
    except LayoutError as e:
        print("layout error:", file=sys.stderr)
        for p in e.problems:
            print(f"  - {p}", file=sys.stderr)
        return 3
    print(f"wrote {out}")
    return 0


def _spec_errors(e: SpecError) -> int:
    print("invalid storyboard:", file=sys.stderr)
    for p in e.errors:
        print(f"  - {p}", file=sys.stderr)
    return 2


def _dump_spec(spec: dict[str, Any], path: Path) -> None:
    suffix = path.suffix.lower()
    if suffix in (".yaml", ".yml"):
        try:
            import yaml
        except ImportError as e:  # pragma: no cover
            raise SpecError(["YAML specs need PyYAML: pip install 'concept-gif[yaml]'"]) from e
        path.write_text(yaml.safe_dump(spec, sort_keys=False), encoding="utf-8")
        return
    path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="concept-gif", description="Turn a complex concept into a simple looping explainer GIF.")
    ap.add_argument("--version", action="version", version=f"concept-gif {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("render", help="render a storyboard or graph spec (JSON or YAML) to a GIF")
    r.add_argument("spec")
    r.add_argument("-o", "--output", default="out.gif")
    r.add_argument("--scale", type=int, default=3, choices=[1, 2, 3, 4], help="output scale over the 264x198 base")

    e = sub.add_parser("explain", help="turn a plain-English description into a GIF")
    e.add_argument("text", help="description, or '-' to read it from stdin")
    e.add_argument("-o", "--output", default="out.gif")
    e.add_argument("--model", help="model name for an OpenAI-compatible endpoint (omit for the offline planner)")
    e.add_argument("--base-url", help="API base URL, e.g. http://localhost:11434/v1 (or set CONCEPT_GIF_API_URL)")
    e.add_argument("--template", choices=list(TEMPLATES))
    e.add_argument("--save-spec", help="also write the storyboard JSON here")
    e.add_argument("--scale", type=int, default=3, choices=[1, 2, 3, 4])

    p = sub.add_parser("plan", help="print the storyboard JSON for a description without rendering")
    p.add_argument("text")
    p.add_argument("--model")
    p.add_argument("--base-url")
    p.add_argument("--template", choices=list(TEMPLATES))

    v = sub.add_parser("validate", help="check a storyboard or graph spec")
    v.add_argument("spec")

    sub.add_parser("templates", help="list built-in templates with short descriptions")

    init = sub.add_parser("init", help="scaffold an editable spec from a built-in template")
    init.add_argument("template", choices=sorted(TEMPLATE_INFO))
    init.add_argument("-o", "--output", default="spec.json", help="output .json, .yml or .yaml path")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "templates":
            width = max(len(name) for name, _ in list_templates())
            for name, desc in list_templates():
                print(f"{name:<{width}}  {desc}")
            return 0
        if args.cmd == "init":
            spec = default_spec(args.template)
            out = Path(args.output)
            _dump_spec(spec, out)
            print(f"wrote {out}")
            return 0
        if args.cmd == "render":
            return _render(load_spec(args.spec), args.output, args.scale)
        if args.cmd == "validate":
            sb = load_spec(args.spec)
            kind = "graph" if getattr(sb, "template", "") == "graph" else sb.template
            noun = "graph spec" if kind == "graph" else "storyboard"
            print(f"ok: {kind} {noun} '{sb.title}'")
            return 0
        text = sys.stdin.read() if args.text == "-" else args.text
        if Path(text).is_file() if len(text) < 255 else False:
            text = Path(text).read_text(encoding="utf-8")
        sb, used = plan(text, model=args.model, base_url=args.base_url, template=args.template)
        if args.cmd == "plan":
            print(json.dumps(sb.to_dict(), indent=2))
            return 0
        print(f"planner: {used}", file=sys.stderr)
        if args.save_spec:
            Path(args.save_spec).write_text(json.dumps(sb.to_dict(), indent=2) + "\n", encoding="utf-8")
        return _render(sb, args.output, args.scale)
    except SpecError as e:
        return _spec_errors(e)
    except FileNotFoundError as e:
        print(f"file not found: {e.filename}", file=sys.stderr)
        return 2
    except KeyError as e:
        print(str(e).strip("'"), file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
