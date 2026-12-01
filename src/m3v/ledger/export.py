"""Human-readable ledger export (markdown) from ``ledger.yaml``."""

from __future__ import annotations

from m3v.ledger.models import Ledger


def render_ledger_markdown(ledger: Ledger) -> str:
    """Render every rule with provenance, parameters, assumptions and tests."""
    lines = [
        "# Rule and source ledger",
        "",
        "I use this ledger to separate verified evidence, engineering assumptions and implementation choices. Claude helped draft entries and parameters, but I required source verification, explicit uncertainty and tests for every rule used by the world or checker. The `SOURCED_RULE` tag is not a claim of clinical authority unless the source was actually read and tagged as verified.",
        "",
        "Generated from `ledger/ledger.yaml` by `m3v ledger-export`. Tags: **SOURCED_RULE** (verified source), "
        "**ENGINEERING_ASSUMPTION** (ours; any AI-recalled fact is an assumption until read), **IMPLEMENTATION_CHOICE**.",
        "",
        "| Rule | View | Tag | Source / verification |",
        "|---|---|---|---|",
    ]
    for e in ledger.entries:
        src = "none" if e.source is None else f"{e.source.citation[:90]} ({e.source.location}); {e.verification.status.value}"
        if e.source is None and e.candidate_sources:
            src = "candidate, NOT verified: " + e.candidate_sources[0].citation[:80]
        lines.append(f"| {e.rule_id} | {e.view} | {e.tag.value} | {src} |")
    for e in ledger.entries:
        lines += ["", f"## {e.rule_id}: {e.variable}", "", f"- view: {e.view}; tag: {e.tag.value}", f"- rule: `{e.equation}`"]
        if e.source:
            lines += [
                f"- source: {e.source.citation}",
                f"  - location: {e.source.location}; type: {e.source.source_type}",
                f"  - supports: {e.source.supports}",
                f"  - verification: {e.verification.status.value} on {e.verification.verified_on} ({e.verification.method})",
            ]
        for c in e.candidate_sources:
            lines.append(f"- candidate source (unverified): {c.citation} — {c.location}")
        lines += [f"- assumption: {a}" for a in e.assumptions]
        lines.append(f"- uncertainty: {e.uncertainty}")
        if e.parameters:
            lines += ["", "| Parameter | Value | Unit | Rationale |", "|---|---|---|---|"]
            lines += [f"| {p.name} | {p.value} | {p.unit or ''} | {p.rationale} |" for p in e.parameters]
        lines += ["", "Tests: " + (", ".join(f"`{t}`" for t in e.tests) or "none")]
    return "\n".join(lines) + "\n"
