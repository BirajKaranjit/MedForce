"""Markdown report from an evaluation result (``summary_<rendering>.json`` structure)."""

from __future__ import annotations

import collections
from typing import Any


def _r(d: dict[str, Any]) -> str:
    return f"{d['k']}/{d['n']} = {d['rate']:.2f} (95% CI {d['lo95']:.2f}-{d['hi95']:.2f})" if d["n"] else "n/a (no cases)"


def render_report(result: dict[str, Any], title: str, notes: list[str] | None = None) -> str:
    P, spread = result["pooled"], result["seed_spread"]
    lines = [
        f"# {title}",
        "",
        f"Rendering: **{result['rendering']}** · patients: {P['n_patients']} · visits: {P['n_visits']} · letter sentences: {P['n_sentences']} (all accounted for: coverage {P['sentence_coverage']:.0%})",
        "",
    ]
    for n in notes or []:
        lines.append(f"> {n}")
    lines += [
        "",
        "## Fault detection (pooled, Wilson 95% intervals)",
        "",
        "| Fault type | Detected |",
        "|---|---|",
    ]
    for k, v in P["detection_by_type"].items():
        lines.append(f"| {k} | {_r(v)} |")
    lines.append(f"| **all faults** | {_r(P['detection_all'])} |")
    lines += ["", "Lab-shift variants:", ""]
    for k, v in P["detection_lab_variants"].items():
        lines.append(f"- {k}: {_r(v)}")
    lines.append(
        f"- lab shifts that are identifiable by design (CRP unit slips only count while CRP is clearly above the reporting limit): {_r(P['detection_lab_shift_identifiable'])}"
    )
    lines += [
        "",
        "Letter number errors by kind: " + "; ".join(f"{k} {v['k']}/{v['n']}" for k, v in P["detection_letter_by_kind"].items()),
    ]
    lp = P["letter_plants"]
    lines += [
        "",
        f"Planted letter errors located in the text: {lp['located']}/{lp['planted']}. Sentence marked contradicted: {_r(lp['sentence_contradicted'])}. By error size: "
        + "; ".join(f"{k} {v['k']}/{v['n']}" for k, v in lp["by_magnitude"].items())
        + ".",
    ]
    fa = P["false_alarms"]
    lines += [
        "",
        "## False alarms (headline)",
        "",
        f"- on all clean cells: {_r(fa)}",
        f"- on cells inside genuine-change windows (G1-G3): {_r(P['false_alarms_on_genuine_change_cells'])}",
        f"- cell precision (flags that fall on a real fault): {_r(P['cell_precision'])}",
        "",
        "| Cell tag | False alarms / clean cells |",
        "|---|---|",
    ]
    for k, v in P["false_alarms_by_tag"].items():
        lines.append(f"| {k} | {v['k']}/{v['n']} |")
    lc = P["lag_cells"]
    lines += [
        "",
        f"Genuine lag: of {lc['strong_lag_cells']} image cells where the image truly lags (|A - lagged A| >= 0.2) and no fault is present, the checker said *lagging* for {lc['labelled_lagging']}, *ok* for {lc['labelled_ok']}, other {lc['labelled_other']}, fault {lc['labelled_fault']}. On {lc['weak_lag_cells']} cells with no real lag it said *lagging* {lc['weak_labelled_lagging']} times.",
    ]
    if "state" in P:
        st = P["state"]
        lines += [
            "",
            "## State estimation",
            "",
            f"- RMSE of activity A: {st['a_rmse']:.3f}; fibrosis F: {st['f_rmse']:.3f} (index units on [0, 1], {st['n_visits']} visits)",
            f"- 95% interval coverage: A {_r(st['a_coverage95'])}; F {_r(st['f_coverage95'])}",
            f"- mean 95% interval width: A {st['a_mean_width95']:.2f}; F {st['f_mean_width95']:.2f}",
        ]
    lines += ["", "## Letter audit", ""]
    fc = P["false_contradictions"]
    lines.append(f"- sentences with a claim marked contradicted although they contain no planted error: {fc['k']}/{fc['n']}")
    if "sentence_status_accuracy" in P:
        sa = P["sentence_status_accuracy"]
        lines += [
            f"- status agrees with what the template meant: {_r(sa['overall'])}",
            f"- non-claims kept as unverifiable: {_r(sa['non_claims_kept_unverifiable'])}",
            f"- copied-forward stale sentences recognised as temporally stale: {_r(sa['stale_recall'])}",
        ]
    lines += [
        "",
        "## Abstention and verdicts",
        "",
        f"- visits with `insufficient_evidence`: {_r(P['abstention_rate'])}",
        "- verdict counts: " + ", ".join(f"{k} {v}" for k, v in sorted(P["verdict_counts"].items())),
    ]
    lines += [
        "",
        "## Spread across seeds (mean ± SD over seeds)",
        "",
        "| Metric | Mean | SD | Seeds |",
        "|---|---|---|---|",
    ]
    for k, v in spread.items():
        lines.append(f"| {k} | {v['mean']:.3f} | {v['sd']:.3f} | {v['n_seeds']} |")
    cls = collections.Counter(f["class"] for f in result.get("failures", []))
    lines += [
        "",
        "## Failure taxonomy (all failures, automatically classified)",
        "",
        "| Class | Count | Next step |",
        "|---|---|---|",
    ]
    step = {f["class"]: f["next_step"] for f in result.get("failures", [])}
    for cname, count in cls.most_common():
        lines.append(f"| {cname} | {count} | {step[cname]} |")
    if not cls:
        lines.append("| (none) | 0 | |")
    return "\n".join(lines) + "\n"
