"""Exercise the browser and benchmark fixtures in source-checkout test runs."""

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(
    not (ROOT / "benchmarks/data/field-audio-prompts.jsonl").exists(),
    reason="Requires the complete source checkout",
)


def run(*args):
    return subprocess.check_output(args, cwd=ROOT, timeout=90, text=True, encoding="utf-8")


def test_previously_measured_coverage():
    report = run(sys.executable, "benchmarks/strict_everyday.py")
    assert int(re.search(r"Fully masked sentences: (\d+)/108", report)[1]) >= 105
    assert "False alarms: 0/30" in report
    thresholds = (("single", 55, 0), ("session", 59, 2), ("prompted", 76, 101))
    for mode, required, max_alarms in thresholds:
        report = run(sys.executable, "benchmarks/field_audio.py", "score", "--mode", mode)
        pair = re.search(r"both channels \| all \| (\d+)/84 .*?\| (\d+)/(\d+) ", report)
        assert pair and int(pair[1]) >= required and int(pair[2]) <= max_alarms, report
        assert int(pair[3]) == (252 if mode == "prompted" else 36)


def test_concurrent_session_and_timing_smoke():
    assert "100 sessions" in run(sys.executable, "benchmarks/stress.py", "--quick")


def test_browser_audio_and_rule_parity():
    node = shutil.which("node")
    if not node or int(run(node, "-p", "process.versions.node.split('.')[0]")) < 18:
        pytest.skip("Browser parity uses Node.js 18 or later")
    run(node, "--test", "tests/browser_audio.mjs")
    run(sys.executable, "benchmarks/parity.py")
