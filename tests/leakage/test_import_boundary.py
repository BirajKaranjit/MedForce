"""Architectural leakage defence (ADR-009): the checker cannot import hidden-data packages,
neither directly nor transitively, and cannot import dynamically. The scanner itself is
tested against mutant sources so the test can fail."""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

from m3v.checker.pipeline import check_directory, run_checker

SRC = Path(__file__).resolve().parents[2] / "src"
CHECKER_ALLOWED = ("m3v.observed", "m3v.checker", "m3v.config", "m3v.llm")
OBSERVED_ALLOWED = ("m3v.observed",)
HIDDEN_PACKAGES = {"sim", "views", "faults", "evaluator", "domain", "cli"}
DYNAMIC_NAMES = {"__import__", "eval", "exec", "import_module"}


def _is_first_party(name: str) -> bool:
    return name == "m3v" or name.startswith("m3v.")


def direct_violations(source: str, allowed: tuple[str, ...]) -> list[str]:
    """Imports outside ``allowed``, relative imports, and dynamic-import constructs."""
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                found.append("relative import")
                continue
            names = [node.module or ""]
        elif isinstance(node, ast.Call):
            func = node.func
            called = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
            if called in DYNAMIC_NAMES:
                found.append(f"dynamic import construct: {called}")
            continue
        else:
            continue
        for name in names:
            if name == "importlib":
                found.append("imports importlib")
            if _is_first_party(name) and not any(name == p or name.startswith(p + ".") for p in allowed):
                found.append(f"forbidden import {name}")
    return found


def _module_file(name: str, src: Path) -> Path | None:
    base = src.joinpath(*name.split("."))
    if (base / "__init__.py").is_file():
        return base / "__init__.py"
    if base.with_suffix(".py").is_file():
        return base.with_suffix(".py")
    return None


def _imported_modules(path: Path, src: Path) -> set[str]:
    out: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            out.update(a.name for a in node.names if _is_first_party(a.name))
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            if _is_first_party(node.module):
                out.add(node.module)
                for alias in node.names:
                    if _module_file(f"{node.module}.{alias.name}", src):
                        out.add(f"{node.module}.{alias.name}")
    return out


def reachable_modules(start: set[str], src: Path) -> set[str]:
    """First-party modules reachable from ``start``, including parent packages' __init__."""
    seen: set[str] = set()
    stack = list(start)
    while stack:
        name = stack.pop()
        if name in seen:
            continue
        seen.add(name)
        parts = name.split(".")
        stack.extend(".".join(parts[:i]) for i in range(1, len(parts)))
        file = _module_file(name, src)
        if file is not None:
            stack.extend(_imported_modules(file, src))
    return seen


def hidden_modules(modules: set[str]) -> list[str]:
    return sorted(m for m in modules if m.startswith("m3v.") and m.split(".")[1] in HIDDEN_PACKAGES)


def _package_modules(package: str) -> set[str]:
    root = SRC / package.replace(".", "/")
    return {".".join(p.relative_to(SRC).with_suffix("").parts).removesuffix(".__init__") for p in root.rglob("*.py")}


# --- real code ---------------------------------------------------------------------------


def test_checker_sources_import_only_allowed_packages() -> None:
    for path in sorted((SRC / "m3v" / "checker").rglob("*.py")):
        assert direct_violations(path.read_text("utf-8"), CHECKER_ALLOWED) == [], path


def test_observed_sources_import_only_observed() -> None:
    for path in sorted((SRC / "m3v" / "observed").rglob("*.py")):
        assert direct_violations(path.read_text("utf-8"), OBSERVED_ALLOWED) == [], path


def test_nothing_hidden_is_transitively_reachable_from_checker_or_observed() -> None:
    for package in ("m3v.checker", "m3v.observed"):
        reached = reachable_modules(_package_modules(package), SRC)
        assert hidden_modules(reached) == [], (package, hidden_modules(reached))


def test_checker_entry_points_take_only_observations() -> None:
    allowed = {
        "bundle",
        "images",
        "model",
        "thresholds",
        "observed_dir",
    }  # observations and checker config only
    assert set(inspect.signature(run_checker).parameters) <= allowed
    assert set(inspect.signature(check_directory).parameters) <= allowed
    assert "bundle" in inspect.signature(run_checker).parameters


# --- the scanner can fail (mutants) --------------------------------------------------------


def test_scanner_flags_direct_hidden_imports() -> None:
    assert direct_violations("from m3v.faults.manifest import FaultManifest", CHECKER_ALLOWED)
    assert direct_violations("import m3v.domain.state", CHECKER_ALLOWED)
    assert direct_violations("import m3v", CHECKER_ALLOWED)
    assert not direct_violations("from m3v.observed.schema import ObservedBundle", CHECKER_ALLOWED)
    assert not direct_violations("import json\nimport pydantic", CHECKER_ALLOWED)


def test_scanner_flags_dynamic_and_relative_imports() -> None:
    assert direct_violations("importlib.import_module('m3v.sim')", CHECKER_ALLOWED)
    assert direct_violations("__import__('m3v.sim')", CHECKER_ALLOWED)
    assert direct_violations("exec('import m3v.sim')", CHECKER_ALLOWED)
    assert direct_violations("from . import x", CHECKER_ALLOWED)
    assert direct_violations("import importlib", CHECKER_ALLOWED)


def test_transitive_scan_finds_a_hidden_module_behind_a_helper(tmp_path: Path) -> None:
    pkg = tmp_path / "m3v"
    (pkg / "checker").mkdir(parents=True)
    (pkg / "sim").mkdir()
    for init in (pkg / "__init__.py", pkg / "checker" / "__init__.py", pkg / "sim" / "__init__.py"):
        init.write_text("")
    (pkg / "checker" / "x.py").write_text("from m3v import helper\n")
    (pkg / "helper.py").write_text("import m3v.sim.truth\n")
    (pkg / "sim" / "truth.py").write_text("SECRET = 1\n")
    reached = reachable_modules({"m3v.checker.x"}, tmp_path)
    assert hidden_modules(reached) == ["m3v.sim", "m3v.sim.truth"]
