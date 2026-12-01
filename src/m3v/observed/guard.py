"""Leakage guard for observed-data directories (ADR-009).

The checker must never receive hidden state, fault labels, seeds or generator metadata. This
module enforces three independent layers on an observed directory:

1. Allow-list layout: only ``bundle.json`` and ``images/*.png`` may exist.
2. Forbidden-token scan of every JSON key and every file name; PNG metadata chunks are banned.
3. Optional canary scan: strings planted in hidden data by tests must not appear in any byte.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

BUNDLE_FILENAME = "bundle.json"
IMAGES_DIRNAME = "images"

FORBIDDEN_TOKENS: frozenset[str] = frozenset(
    {
        "latent",
        "hidden",
        "truth",
        "groundtruth",
        "fault",
        "faults",
        "injected",
        "injection",
        "seed",
        "severity",
        "manifest",
        "oracle",
        "genuine",
    }
)

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_PNG_METADATA_CHUNKS = {b"tEXt", b"zTXt", b"iTXt", b"eXIf"}
_SPLIT = re.compile(r"[^A-Za-z0-9]+")
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


class LeakageError(RuntimeError):
    """Raised when an observed directory contains anything beyond permitted observations."""


@dataclass(frozen=True)
class Violation:
    """One leakage finding. ``kind`` is a short machine-readable category."""

    kind: str
    where: str
    detail: str


def name_tokens(name: str) -> set[str]:
    """Lower-case word tokens of an identifier (snake, kebab, camel) plus its compact form."""
    out: set[str] = set()
    for part in _SPLIT.split(name):
        for sub in _CAMEL.split(part):
            if sub:
                out.add(sub.lower())
    compact = re.sub(r"[^a-z0-9]", "", name.lower())
    if compact:
        out.add(compact)
    return out


def _forbidden_in(name: str) -> set[str]:
    return name_tokens(name) & FORBIDDEN_TOKENS


def _walk_keys(obj: Any, path: str) -> Iterator[tuple[str, str]]:
    if isinstance(obj, dict):
        for key, value in obj.items():
            here = f"{path}.{key}"
            yield here, str(key)
            yield from _walk_keys(value, here)
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            yield from _walk_keys(item, f"{path}[{i}]")


def scan_json_keys(obj: Any, root: str = "$") -> list[Violation]:
    """Flag any JSON object key whose tokens include a forbidden token."""
    return [
        Violation("forbidden_key", where, f"key {key!r} contains {sorted(_forbidden_in(key))}")
        for where, key in _walk_keys(obj, root)
        if _forbidden_in(key)
    ]


def _png_metadata_chunks(data: bytes) -> list[bytes]:
    if not data.startswith(_PNG_SIGNATURE):
        return []
    found: list[bytes] = []
    pos = len(_PNG_SIGNATURE)
    while pos + 8 <= len(data):
        length = int.from_bytes(data[pos : pos + 4], "big")
        ctype = data[pos + 4 : pos + 8]
        if ctype in _PNG_METADATA_CHUNKS:
            found.append(ctype)
        pos += 12 + length
    return found


def scan_layout(root: Path) -> list[Violation]:
    """Allow-list layout check, forbidden tokens in names, and PNG metadata chunks."""
    violations: list[Violation] = []
    if not root.is_dir():
        return [Violation("missing_dir", str(root), "observed directory does not exist")]
    for entry in sorted(root.rglob("*")):
        rel = entry.relative_to(root)
        parts = rel.parts
        bad = _forbidden_in(entry.name) | {t for p in parts for t in _forbidden_in(p)}
        if bad:
            violations.append(Violation("forbidden_name", str(rel), f"contains {sorted(bad)}"))
        if entry.is_dir():
            if parts != (IMAGES_DIRNAME,):
                violations.append(Violation("unexpected_dir", str(rel), "only images/ is allowed"))
            continue
        if parts == (BUNDLE_FILENAME,):
            continue
        if len(parts) == 2 and parts[0] == IMAGES_DIRNAME and entry.suffix == ".png":
            for chunk in _png_metadata_chunks(entry.read_bytes()):
                violations.append(Violation("png_metadata", str(rel), f"metadata chunk {chunk.decode()} present"))
            continue
        violations.append(Violation("unexpected_file", str(rel), "not in the observed allow-list"))
    return violations


def scan_canaries(root: Path, canaries: Iterable[str]) -> list[Violation]:
    """Flag any file whose bytes contain a canary string planted in hidden data."""
    needles = [(c, c.encode("utf-8")) for c in canaries]
    violations: list[Violation] = []
    if not needles:
        return violations
    for entry in sorted(root.rglob("*")):
        if entry.is_file():
            blob = entry.read_bytes()
            for text, raw in needles:
                if raw in blob:
                    violations.append(Violation("canary", str(entry.relative_to(root)), f"found {text!r}"))
    return violations


def scan_observed_dir(root: Path, canaries: Iterable[str] = ()) -> list[Violation]:
    """Run every guard layer and return all findings (empty list means clean)."""
    violations = scan_layout(root)
    bundle = root / BUNDLE_FILENAME
    if bundle.is_file():
        try:
            parsed = json.loads(bundle.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            violations.append(Violation("bad_json", BUNDLE_FILENAME, str(exc)))
        else:
            violations.extend(scan_json_keys(parsed))
    elif root.is_dir():
        violations.append(Violation("missing_bundle", BUNDLE_FILENAME, "bundle.json not found"))
    violations.extend(scan_canaries(root, canaries))
    return violations


def assert_clean_observed_dir(root: Path, canaries: Iterable[str] = ()) -> None:
    """Raise :class:`LeakageError` listing every violation if the directory is not clean."""
    violations = scan_observed_dir(root, canaries)
    if violations:
        lines = "\n".join(f"  [{v.kind}] {v.where}: {v.detail}" for v in violations)
        raise LeakageError(f"observed directory {root} failed the leakage guard:\n{lines}")
