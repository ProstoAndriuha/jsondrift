import json
import io

import pytest
from pathlib import Path

from jsondrift._cli import main


def _write(tmp_path: Path, name: str, data: object) -> str:
    p = tmp_path / name
    p.write_text(json.dumps(data), encoding="utf-8")
    return str(p)


def test_cli_diff_clean_and_breaking(tmp_path: Path, capsys) -> None:
    base = _write(tmp_path, "base.json", {"id": 1, "name": "a"})
    ok = _write(tmp_path, "ok.json", {"id": 2, "name": "b"})
    bad = _write(tmp_path, "bad.json", {"id": "2"})

    assert main(["diff", base, ok]) == 0
    assert "No schema drift detected." in capsys.readouterr().out

    assert main(["diff", base, bad]) == 1
    out = capsys.readouterr().out
    assert "breaking" in out


def test_cli_fail_on_modes_and_ignore(tmp_path: Path, capsys) -> None:
    base = _write(tmp_path, "base.json", {"id": 1, "debug": 1})
    cand = _write(tmp_path, "cand.json", {"id": 1, "debug": "x", "extra": True})

    assert main(["diff", base, cand, "--ignore", "$.debug", "--fail-on", "breaking"]) == 0
    assert main(["diff", base, cand, "--ignore", "$.debug", "--fail-on", "any"]) == 1
    assert main(["diff", base, cand, "--ignore", "$.debug", "--disallow-extra-fields", "--fail-on", "breaking"]) == 1
    capsys.readouterr()


def test_cli_infer_and_check(tmp_path: Path, capsys) -> None:
    s1 = _write(tmp_path, "s1.json", {"id": 1, "bio": None})
    s2 = _write(tmp_path, "s2.json", {"id": 2, "bio": "hi"})
    assert main(["infer", s1, s2, "--strict-numbers"]) == 0
    schema_text = capsys.readouterr().out
    schema_path = tmp_path / "schema.json"
    schema_path.write_text(schema_text, encoding="utf-8")

    cand_ok = _write(tmp_path, "cand_ok.json", {"id": 3, "bio": "ok"})
    assert main(["check", str(schema_path), cand_ok, "--strict-numbers", "--format", "json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["has_drift"] is False

    cand_bad = _write(tmp_path, "cand_bad.json", {"id": 3.5, "bio": "ok"})
    assert main(["check", str(schema_path), cand_bad, "--strict-numbers"]) == 1


def test_cli_missing_file_returns_2(capsys) -> None:
    assert main(["diff", "/nonexistent/a.json", "/nonexistent/b.json"]) == 2
    assert "jsondrift error:" in capsys.readouterr().err


STDIN_CASES = json.loads(
    (Path(__file__).resolve().parents[3] / "fixtures" / "cli_stdin.json").read_text(encoding="utf-8")
)


@pytest.mark.parametrize("case", STDIN_CASES, ids=lambda case: case["name"])
def test_cli_diff_stdin(case, tmp_path, monkeypatch, capsys):
    other = _write(tmp_path, "other.json", case["other"])
    monkeypatch.setattr("sys.stdin", io.StringIO(case["stdin"]))
    inputs = ["-", other] if case["side"] == "baseline" else [other, "-"]
    assert main(["diff", *inputs, "--format", "json"]) == case["exit_code"]
    captured = capsys.readouterr()
    if case["exit_code"] == 2:
        assert captured.out == ""
        assert "jsondrift error:" in captured.err
    else:
        assert captured.err == ""
        assert json.loads(captured.out)["has_breaking"] == (case["exit_code"] == 1)


def test_cli_ignore_items_wildcard(tmp_path: Path, capsys) -> None:
    base = _write(
        tmp_path,
        "base.json",
        {
            "items": [
                {"id": 1, "debug": {"ms": 10}},
                {"id": 2, "debug": {"ms": 20}},
            ]
        },
    )
    cand = _write(
        tmp_path,
        "cand.json",
        {
            "items": [
                {"id": 1, "debug": 999},
                {"id": 2, "debug": 999},
            ]
        },
    )

    assert main(["diff", base, cand, "--format", "json"]) == 1
    reported = json.loads(capsys.readouterr().out)
    assert reported["has_breaking"] is True
    assert [change["path"] for change in reported["changes"]] == ["$.items[*].debug"]

    assert (
        main(["diff", base, cand, "--ignore", "$.items[*].debug", "--format", "json"])
        == 0
    )
    ignored = json.loads(capsys.readouterr().out)
    assert ignored["has_drift"] is False
    assert ignored["has_breaking"] is False
    assert ignored["changes"] == []


def test_cli_ignore_recursive_timestamp(tmp_path: Path, capsys) -> None:
    base = _write(
        tmp_path,
        "base.json",
        {
            "a": {"b": {"timestamp": "2026-01-01"}},
            "timestamp": "2026-01-01",
            "keep": 1,
        },
    )
    cand = _write(
        tmp_path,
        "cand.json",
        {
            "a": {"b": {"timestamp": 1700000000}},
            "timestamp": 1700000000,
            "keep": 1,
        },
    )

    assert main(["diff", base, cand, "--format", "json"]) == 1
    reported = json.loads(capsys.readouterr().out)
    assert reported["has_breaking"] is True
    assert [change["path"] for change in reported["changes"]] == [
        "$.a.b.timestamp",
        "$.timestamp",
    ]

    assert main(["diff", base, cand, "--ignore", "$..timestamp", "--format", "json"]) == 0
    ignored = json.loads(capsys.readouterr().out)
    assert ignored["has_drift"] is False
    assert ignored["has_breaking"] is False
    assert ignored["changes"] == []


QUIET_CASES = json.loads(
    (Path(__file__).resolve().parents[3] / "fixtures" / "cli_quiet.json").read_text(encoding="utf-8")
)


@pytest.mark.parametrize("case", QUIET_CASES, ids=lambda case: case["name"])
def test_cli_quiet(case, tmp_path, capsys):
    base = _write(tmp_path, "base.json", {"id": 1})
    candidate = tmp_path / "candidate.json"
    candidate.write_text(case["candidate"], encoding="utf-8")
    command = case["command"]
    if command == "check":
        assert main(["infer", base]) == 0
        schema = _write(tmp_path, "schema.json", json.loads(capsys.readouterr().out))
        args = [schema, str(candidate)]
    elif command == "infer":
        args = [str(candidate)]
    else:
        args = [base, str(candidate)]

    normal_flags = [flag for flag in case["flags"] if flag not in {"-q", "--quiet"}]
    assert main([command, *args, *normal_flags]) == case["exit_code"]
    normal = capsys.readouterr()

    assert main([command, *args, *case["flags"]]) == case["exit_code"]
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == normal.err
    if case["exit_code"] == 2:
        assert "jsondrift error:" in captured.err
    else:
        assert normal.out
        assert captured.err == ""


def test_cli_detect_renames_opt_in(tmp_path: Path, capsys) -> None:
    base = _write(tmp_path, "base.json", {"price": 100.5})
    cand = _write(tmp_path, "cand.json", {"pricex": 101.0})

    assert main(["diff", base, cand, "--format", "json"]) == 1
    off_report = json.loads(capsys.readouterr().out)
    assert all("hint" not in c for c in off_report["changes"])

    assert main(["diff", base, cand, "--detect-renames", "--format", "json"]) == 1
    on_report = json.loads(capsys.readouterr().out)
    assert [c["kind"] for c in on_report["changes"]] == ["field_removed", "field_added"]
    assert all(c["hint"] == "possible rename: $.price -> $.pricex" for c in on_report["changes"])
