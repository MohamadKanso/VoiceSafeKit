"""Compare the browser and Python detectors on the shipped transcript corpora.

Run `python benchmarks/parity.py` with Node.js 18+ installed. Add paths to
JSONL files containing "asr", "text" or "script" fields for additional examples.
"""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from benchmarks.sync_browser_rules import APP, render  # noqa: E402
from voicesafekit import analyze_transcript  # noqa: E402

# Evaluate the exact core shipped in the demo. No browser, network or npm install.
RUN = r"""
const fs = require('node:fs');
const app = fs.readFileSync('docs/app.js', 'utf8');
const core = app.slice(app.indexOf('// ---- VSK analysis core'), app.indexOf('// ---- end VSK'));
const analyze = new Function(core + '\nreturn analyzeTranscript;')();
const data = JSON.parse(fs.readFileSync(0, 'utf8'));
console.log(JSON.stringify(data.map(text => {
    const {decision, score, safeTranscript, findings} = analyze(text);
    return [decision, score, safeTranscript, findings.map(f =>
        [f.kind, text.slice(f.start, f.end), f.confidence, f.spoken])];
})));
"""


def examples() -> list[tuple[str, int, str]]:
    """Read literal transcript cases without importing pytest or running the tests."""
    rows = []
    for name in ("accuracy_080", "asr_mangled", "short_phone_numbers", "everyday_phrasing",
                 "asr_repair", "lost_cue", "call_repair", "spoken_replies"):
        path = ROOT / "tests" / f"test_{name}.py"
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            if node.func.attr != "parametrize" or not isinstance(node.args[1], ast.List):
                continue
            for row in node.args[1].elts:
                item = row.elts[0] if isinstance(row, ast.Tuple) else row
                if isinstance(item, ast.Constant) and isinstance(item.value, str):
                    rows.append((path.name, item.lineno, item.value))
    from benchmarks.stress_asr import cases

    rows.extend(("stress_asr.py", i, case.text) for i, case in enumerate(cases(), 1))
    return rows


def main() -> None:
    if render() not in APP.read_text(encoding="utf-8"):
        raise SystemExit("Browser rules are stale. Run python benchmarks/sync_browser_rules.py")
    paths = list(map(Path, sys.argv[1:])) or sorted((ROOT / "benchmarks/data").glob("*.jsonl"))
    rows = [] if sys.argv[1:] else examples()
    for path in paths:
        for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if line.strip():
                record = json.loads(line)
                fields = ("asr", "text", "script", "clean", "phone", "8k")
                transcripts = [key for key in fields if isinstance(record.get(key), str)]
                if not transcripts:
                    raise ValueError(f"Missing transcript in {path.name} line {line_no}")
                for key in transcripts:
                    rows.append((f"{path.name} ({key})", line_no, record[key]))
    output = subprocess.check_output(
        ["node", "-e", RUN],
        cwd=ROOT,
        input=json.dumps([row[2] for row in rows]),
        text=True,
        timeout=60,
    )
    mismatches = 0
    for (source, line, text), js in zip(rows, json.loads(output), strict=True):
        result = analyze_transcript(text)
        spans = [
            [f.kind, text[f.start : f.end], f.confidence, f.spoken] for f in result.findings
        ]
        if [result.decision, result.score, result.safe_transcript, spans] != js:
            mismatches += 1
            if mismatches <= 10:
                print(f"Mismatch in {source} line {line}")
    print(f"Python and JavaScript agree on {len(rows) - mismatches}/{len(rows)} transcripts")
    if mismatches or not rows:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
