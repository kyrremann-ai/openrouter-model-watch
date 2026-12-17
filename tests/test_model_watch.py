import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import model_watch as mw  # noqa: E402


def model(mid, prompt, completion, ctx=8000):
    return {
        "id": mid,
        "name": mid,
        "context_length": ctx,
        "pricing": {"prompt": prompt, "completion": completion},
    }


OLD = [
    model("a/one", "0.000001", "0.000002"),
    model("a/two", "0.000003", "0.000015"),
    model("a/gone", "0.000001", "0.000001"),
]
NEW = [
    model("a/one", "0.000001", "0.000002"),
    model("a/two", "0.000002", "0.00001", ctx=16000),
    model("a/fresh", "0.0000005", "0.000001"),
]


def test_per_million():
    assert mw.per_million("0.000003") == 3.0
    assert mw.per_million(None) is None
    assert mw.per_million("n/a") is None


def test_diff_detects_changes():
    d = mw.diff(mw.normalise(OLD), mw.normalise(NEW))
    assert d["added"] == ["a/fresh"]
    assert d["removed"] == ["a/gone"]
    assert [c[0] for c in d["price_changes"]] == ["a/two"]
    assert d["context_changes"] == [("a/two", 8000, 16000)]


def test_cost_delta_is_computed():
    report = mw.render_report(
        mw.normalise(OLD), mw.normalise(NEW), "2026-01-01",
        in_tokens=10_000_000, out_tokens=2_000_000,
    )
    # before: 10*3 + 2*15 = 60 ; after: 10*2 + 2*10 = 40 ; delta -20
    assert "-20.00 USD" in report


def test_cli_first_run_then_diff(tmp_path, capsys):
    old_file, new_file = tmp_path / "old.json", tmp_path / "new.json"
    old_file.write_text(json.dumps({"data": OLD}))
    new_file.write_text(json.dumps({"data": NEW}))
    snaps = tmp_path / "snaps"
    snaps.mkdir()
    # seed an older snapshot by hand so "today" differs from it
    (snaps / "2000-01-01.json").write_text(json.dumps(mw.normalise(OLD)))
    rc = mw.main(["--input", str(new_file), "--snapshots", str(snaps),
                  "--reports", str(tmp_path / "rep")])
    assert rc == 0
    out = capsys.readouterr().out
    assert "a/fresh" in out and "a/gone" in out and "a/two" in out
