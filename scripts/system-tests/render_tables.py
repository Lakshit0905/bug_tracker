"""Render system-test result JSON into Markdown procedure tables.

Usage:
  python3 scripts/system-tests/render_tables.py RESULTS.json [--heading-level 3]
      Prints the procedure tables for one results file.

  python3 scripts/system-tests/render_tables.py --assemble DOC.md
      Replaces each line of the form  <!-- @include results/NAME.json -->
      in DOC.md with the rendered tables for docs/system-test/results/NAME.json.
      Paths are resolved relative to the document's folder.

Each procedure becomes a heading, a one-line metadata summary and a table with
columns: Step | Test step description | Expected result | Actual result | Result.
"""

import argparse
import json
import re
import sys
from pathlib import Path

INCLUDE = re.compile(r"^<!-- @include (\S+) -->\s*$")


def cell(text: object) -> str:
    """Make a value safe for a Markdown table cell on one line."""
    s = str(text if text is not None else "")
    s = s.replace("\r", " ").replace("\n", " ").replace("|", "\\|")
    return re.sub(r"\s+", " ", s).strip()


def render(path: Path, level: int) -> str:
    data = json.loads(path.read_text(encoding="utf-8"))
    hashes = "#" * level
    out = []
    for p in data["procedures"]:
        steps = p["steps"]
        passed = sum(1 for s in steps if s.get("passed") is True)
        out.append(f"{hashes} {p['id']} — {p['title']}")
        out.append("")
        out.append(
            f"Requirement: {p['requirement']}. Result: **{p['status']}** "
            f"({passed}/{len(steps)} steps passed, {p['seconds']:.2f} s)."
        )
        out.append("")
        out.append("| Step | Test step description | Expected result | Actual result | Result |")
        out.append("|---|---|---|---|---|")
        for s in steps:
            verdict = "Pass" if s.get("passed") is True else ("Fail" if s.get("passed") is False else "Not run")
            out.append(
                f"| {s['n']} | {cell(s['action'])} | {cell(s['expected'])} | {cell(s['actual'])} | {verdict} |"
            )
        out.append("")
    return "\n".join(out)


def assemble(doc: Path, level: int) -> None:
    base = doc.parent
    lines = doc.read_text(encoding="utf-8").splitlines()
    result = []
    for line in lines:
        m = INCLUDE.match(line)
        if m:
            result.append(render(base / m.group(1), level).rstrip())
        else:
            result.append(line)
    doc.write_text("\n".join(result) + "\n", encoding="utf-8")
    print(f"assembled {doc}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("results", nargs="?", type=Path, help="results JSON to render")
    ap.add_argument("--assemble", type=Path, help="document whose @include markers to fill")
    ap.add_argument("--heading-level", type=int, default=3)
    args = ap.parse_args()
    if args.assemble:
        assemble(args.assemble, args.heading_level)
        return 0
    if not args.results:
        ap.error("give a results file or --assemble DOC")
    print(render(args.results, args.heading_level))
    return 0


if __name__ == "__main__":
    sys.exit(main())
