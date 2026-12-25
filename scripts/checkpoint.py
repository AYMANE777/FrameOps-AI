"""Update development notes after a verified milestone. Run from any directory."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]


def clean(value):
    if value and (len(value) > 500 or "\n" in value or re.search(
            r"(?i)(api[_ -]?key|password|bearer |bot\d+:|token\s*=|-----BEGIN)", value)):
        raise ValueError("Use a short, secret-free summary")
    return value


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--summary", required=True)
    parser.add_argument("--complete", help="Exact task text to mark complete")
    parser.add_argument("--decision")
    parser.add_argument("--lesson")
    parser.add_argument("--error")
    args = parser.parse_args()
    for value in vars(args).values():
        clean(value)
    stamp = datetime.now(timezone.utc).isoformat(timespec="minutes")
    state = ROOT / "PROJECT_STATE.md"
    old = state.read_text(encoding="utf-8")
    archive = ROOT / "history"
    archive.mkdir(exist_ok=True)
    marker = "## Current checkpoint"
    previous = old.partition(marker)[2].strip() if marker in old else old.strip()
    if previous:
        with (archive / state.name).open("a", encoding="utf-8") as f:
            f.write("\n" + previous + "\n")
    tmp = state.with_suffix(".tmp")
    tmp.write_text(f"# Project state\n\n{marker}\n\n- {stamp} - {args.summary}\n", encoding="utf-8")
    tmp.replace(state)
    if args.complete:
        path = ROOT / "TASKS.md"
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        for i, line in enumerate(lines):
            if line.rstrip() == "- [ ] " + args.complete:
                with (archive / path.name).open("a", encoding="utf-8") as f:
                    f.write(f"- [x] {args.complete}\n")
                del lines[i]
                path.write_text("".join(lines), encoding="utf-8")
                break
    for filename, value in [("DECISIONS.md", args.decision), ("LESSONS_LEARNED.md", args.lesson),
                            ("KNOWN_ERRORS.md", args.error)]:
        if value:
            with (ROOT / filename).open("a", encoding="utf-8") as f:
                f.write(f"\n- {stamp} — {value}\n")


if __name__ == "__main__":
    main()
