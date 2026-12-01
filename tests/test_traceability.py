from __future__ import annotations

from pathlib import Path

from m3v.cli.main import trace_problems

ROOT = Path(__file__).resolve().parents[1]


def test_traceability_matrix_is_complete_and_implemented_rows_exist() -> None:
    assert trace_problems(ROOT) == []


def test_trace_check_catches_missing_files(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "traceability.csv").write_text(
        "id,requirement,decision,module,test,status\n"
        "X1,req,dec,src/nope.py,tests/nope.py,implemented\n"
        "X2,req,dec,m,t,wrong\n"
        "X3,,dec,m,t,planned\n"
    )
    problems = trace_problems(tmp_path)
    assert len(problems) == 4  # two missing paths, bad status, empty cell
