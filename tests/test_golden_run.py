"""Golden-run regression: lock the kit's deterministic outputs.

Runs scripts/run-kit.py end to end on the committed fixtures in evals/golden and
asserts that each input thread's risk_label and its draft's QA verdict match the
recorded snapshot in evals/golden/expected.json. A change to scoring or QA that
shifts a label or a verdict fails here. Grow the set by adding fixture cases when
a bug is fixed (see evals/golden/README.md).
"""
import csv
import json
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
RUN_KIT = REPO / "scripts" / "run-kit.py"
GOLDEN = REPO / "evals" / "golden"

_THREAD_RE = re.compile(r"^Thread:\s*(.+?)\s*$", re.MULTILINE)
_VERDICT_RE = re.compile(r"^Verdict:\s*(.+?)\s*$", re.MULTILINE)


def _run(workspace, config, *cmd):
    subprocess.run(
        [sys.executable, str(RUN_KIT), "--workspace", str(workspace),
         "--config", str(config), *cmd],
        check=True,
        capture_output=True,
        text=True,
    )


def test_golden_run_matches_snapshot(tmp_path):
    expected = json.loads((GOLDEN / "expected.json").read_text(encoding="utf-8"))

    workspace = tmp_path / "run"
    config = workspace / "config.json"

    # init scaffolds the workspace; then drop in the golden config + threads and
    # run the full pipeline, exactly like an operator would.
    _run(workspace, config, "init")
    config.write_text((GOLDEN / "config.json").read_text(encoding="utf-8"), encoding="utf-8")
    (workspace / "inputs" / "threads.csv").write_text(
        (GOLDEN / "inputs" / "threads.csv").read_text(encoding="utf-8"), encoding="utf-8"
    )
    _run(workspace, config, "run")

    # Actual per-thread risk_label from scored output.
    actual_risk = {}
    with (workspace / "outputs" / "scored-threads.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            actual_risk[row["thread_url"]] = row["risk_label"]

    # Actual per-draft verdict, keyed by the thread URL parsed from each draft.
    actual_verdict = {}
    for draft in sorted((workspace / "drafts").glob("*.md")):
        if draft.name == "INDEX.md":
            continue
        text = draft.read_text(encoding="utf-8")
        tm = _THREAD_RE.search(text)
        vm = _VERDICT_RE.search(text)
        if tm and vm:
            actual_verdict[tm.group(1).strip()] = vm.group(1).strip()

    for case in expected["threads"]:
        url = case["thread_url"]
        assert actual_risk.get(url) == case["risk_label"], (
            f"risk_label drift for {url}: "
            f"expected {case['risk_label']!r}, got {actual_risk.get(url)!r}"
        )
        assert actual_verdict.get(url) == case["draft_verdict"], (
            f"draft verdict drift for {url}: "
            f"expected {case['draft_verdict']!r}, got {actual_verdict.get(url)!r}"
        )
