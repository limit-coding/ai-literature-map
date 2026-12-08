"""Build the standalone literature atlas from a graph and its HTML template."""

import argparse
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
PLACEHOLDER = "__GRAPH_DATA_JSON__"


def render(graph_data: dict, template_html: str) -> str:
    """Embed a graph in an HTML script data block, preserving the JSON values."""
    if template_html.count(PLACEHOLDER) != 1:
        raise ValueError(f"Template must contain exactly one {PLACEHOLDER} marker")

    payload = json.dumps(graph_data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    # Escape closing tags and HTML tokenizer transitions such as <!-- and <script.
    payload = re.sub(r"<(/?)", lambda m: r"<\/" if m[1] else r"\u003c", payload)
    payload = payload.replace(PLACEHOLDER, r"\u005f" + PLACEHOLDER[1:])
    return template_html.replace(PLACEHOLDER, payload)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data/merged_graph.json")
    parser.add_argument("--template", type=Path, default=ROOT / "web/template.html")
    parser.add_argument("--output", type=Path, default=ROOT / "dist/ai_literature_map.html")
    args = parser.parse_args()
    with args.input.open(encoding="utf-8") as source:
        graph = json.load(source)
    html = render(graph, args.template.read_text(encoding="utf-8"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(html, encoding="utf-8")


if __name__ == "__main__":
    main()
