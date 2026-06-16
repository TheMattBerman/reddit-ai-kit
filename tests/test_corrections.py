import importlib.util
import pathlib

import pytest

# capture-correction.py has a hyphen in its name, so import it by path the same
# way tests/conftest.py loads scripts/run-kit.py.
_P = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "capture-correction.py"
_spec = importlib.util.spec_from_file_location("capture_correction", _P)
cc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cc)


def test_append_read_round_trip(tmp_path):
    corpus = tmp_path / "corr"
    rec = cc.append_correction(
        corpus,
        thread="https://reddit.com/r/x/comments/abc",
        machine_verdict="REVISE",
        operator_verdict="APPROVED",
        why="answer was genuinely useful, disclosure present",
    )
    assert rec["thread"] == "https://reddit.com/r/x/comments/abc"
    assert rec["machine_verdict"] == "REVISE"
    assert rec["operator_verdict"] == "APPROVED"
    assert rec["why"] == "answer was genuinely useful, disclosure present"
    assert "ts" in rec

    loaded = cc.load_corrections(corpus)
    assert len(loaded) == 1
    assert loaded[0] == rec


def test_newest_first_with_bounded_limit(tmp_path):
    corpus = tmp_path / "corr"
    # Inject explicit ts values across two days so ordering is deterministic.
    cc.append_correction(
        corpus, thread="t1", machine_verdict="PASS",
        operator_verdict="REJECTED", why="reads like a plug",
        ts="2026-06-09T10:00:00",
    )
    cc.append_correction(
        corpus, thread="t2", machine_verdict="REVISE",
        operator_verdict="APPROVED", why="useful answer",
        ts="2026-06-10T10:00:00",
    )
    cc.append_correction(
        corpus, thread="t3", machine_verdict="DO_NOT_POST",
        operator_verdict="REVISED", why="fixed the disclosure line",
        ts="2026-06-11T10:00:00",
    )

    all_recs = cc.load_corrections(corpus)
    assert [r["thread"] for r in all_recs] == ["t3", "t2", "t1"]

    bounded = cc.load_corrections(corpus, limit=2)
    assert [r["thread"] for r in bounded] == ["t3", "t2"]


def test_missing_dir_returns_empty(tmp_path):
    assert cc.load_corrections(tmp_path / "does-not-exist") == []


def test_corrupt_lines_skipped(tmp_path):
    corpus = tmp_path / "corr"
    corpus.mkdir()
    (corpus / "2026-06-11.jsonl").write_text(
        '{"thread": "good", "ts": "2026-06-11T10:00:00"}\n'
        "not json at all\n"
        "{ broken\n"
        '"a bare string"\n',
        encoding="utf-8",
    )
    loaded = cc.load_corrections(corpus)
    assert len(loaded) == 1
    assert loaded[0]["thread"] == "good"


def test_invalid_machine_verdict_raises(tmp_path):
    with pytest.raises(ValueError):
        cc.append_correction(
            tmp_path / "corr", thread="t", machine_verdict="MAYBE",
            operator_verdict="APPROVED", why="x",
        )


def test_invalid_operator_verdict_raises(tmp_path):
    with pytest.raises(ValueError):
        cc.append_correction(
            tmp_path / "corr", thread="t", machine_verdict="PASS",
            operator_verdict="MEH", why="x",
        )


def test_cli_invalid_verdict_exits_nonzero(tmp_path):
    rc = cc.main([
        "--thread", "t",
        "--machine-verdict", "BOGUS",
        "--operator-verdict", "APPROVED",
        "--why", "x",
        "--corpus", str(tmp_path / "corr"),
    ])
    assert rc == 2


def test_cli_corpus_override_and_normalization(tmp_path):
    corpus = tmp_path / "corr"
    # Space-form machine verdict and lowercase operator verdict should normalize.
    rc = cc.main([
        "--thread", "https://reddit.com/r/x/comments/abc",
        "--machine-verdict", "do not post",
        "--operator-verdict", "approved",
        "--why", "rules allowed it",
        "--corpus", str(corpus),
    ])
    assert rc == 0
    loaded = cc.load_corrections(corpus)
    assert len(loaded) == 1
    assert loaded[0]["machine_verdict"] == "DO_NOT_POST"
    assert loaded[0]["operator_verdict"] == "APPROVED"
