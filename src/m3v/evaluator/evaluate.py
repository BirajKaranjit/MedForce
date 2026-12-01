"""Evaluation: compare checker outputs with hidden truth after the checker has finished.

Unit of analysis and matching: ADR-004 (``matching.py``). Reported per fault type with Wilson
intervals, false alarms on genuine changes and benign quirks as a headline, state error and
interval coverage, sentence-level behaviour, abstention, and an automatically saved failure list.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from m3v.checker.invariants import assert_sentence_coverage
from m3v.checker.schemas import CheckerOutput
from m3v.evaluator.matching import Cell, fault_cells, score_flags
from m3v.evaluator.stats import mean_sd, wilson
from m3v.evaluator.truth import PatientTruth, cell_tags, load_truth
from m3v.observed.io import load_observed_dir
from m3v.observed.vocab import ViewName

_NUM = re.compile(r"\d+(?:\.\d+)?")


@dataclass
class PatientEval:
    patient_id: str
    seed: int
    rendering: str
    n_visits: int
    outcomes: list[dict[str, Any]] = field(default_factory=list)
    false_alarms: list[dict[str, Any]] = field(default_factory=list)
    clean_cells: int = 0
    clean_by_tag: dict[str, int] = field(default_factory=dict)
    flags: int = 0
    repeat_flags: int = 0
    state_rows: list[dict[str, float]] = field(default_factory=list)
    sentence_rows: list[dict[str, Any]] = field(default_factory=list)
    plants: list[dict[str, Any]] = field(default_factory=list)
    false_contradictions: int = 0
    claim_sentences: int = 0
    n_sentences: int = 0
    verdicts: dict[str, int] = field(default_factory=dict)
    g_cells: list[dict[str, str]] = field(default_factory=list)
    lag_cells: list[dict[str, Any]] = field(default_factory=list)


def _tokens(text: str) -> list[float]:
    return [float(x) for x in _NUM.findall(text)]


def evaluate_patient(pdir: Path, rendering: str, checker_name: str | None = None) -> PatientEval:
    """Evaluate one patient's checker output for one rendering."""
    t: PatientTruth = load_truth(pdir)
    out = CheckerOutput.model_validate_json(
        (pdir / "checker" / f"{checker_name or rendering}.json").read_text(encoding="utf-8")
    )
    bundle = load_observed_dir(pdir / f"observed_{rendering}")
    assert_sentence_coverage(bundle, out)
    order = [v.visit_id for v in bundle.visits]
    ev = PatientEval(t.patient_id, t.seed, rendering, len(order))
    flags: list[Cell] = []
    finding_status: dict[tuple[str, str], str] = {}
    for adj in out.adjudications:
        ev.verdicts[adj.verdict.value] = ev.verdicts.get(adj.verdict.value, 0) + 1
        for fi in adj.findings:
            finding_status[(adj.visit_id, fi.view.value)] = fi.status
            if fi.status == "fault":
                flags.append(Cell(adj.visit_id, fi.view))
    faults = list(t.manifest.faults)
    score = score_flags(flags, faults, order)
    ev.flags, ev.repeat_flags = score.n_flags, len(score.repeat_flags)
    existing = (
        {Cell(r.visit_id, ViewName.LABS) for r in bundle.labs}
        | {Cell(i.visit_id, ViewName.IMAGE) for i in bundle.images}
        | {Cell(d.visit_id, ViewName.LETTER) for d in bundle.letters}
    )
    covered: set[Cell] = set()
    for f in faults:
        covered |= fault_cells(f, order)
    tags = cell_tags(t)
    clean = existing - covered
    ev.clean_cells = len(clean)
    for c in clean:
        for tag in tags.get(c, frozenset({"none"})):
            ev.clean_by_tag[tag] = ev.clean_by_tag.get(tag, 0) + 1
    adj_by_visit = {a.visit_id: a for a in out.adjudications}
    for f in faults:
        win = [v for v in order[order.index(f.onset_visit_id) : order.index(f.onset_visit_id) + 2]]
        identifiable = True
        if f.parameters.get("variant") == "crp_unit_slip":
            # a x0.1 slip is only visible while CRP would have been clearly above the reporting limit
            identifiable = any(
                t.lab_truth[f"{vid}-crp"]["true_value"] >= 3.0 for vid in f.active_visit_ids if f"{vid}-crp" in t.lab_truth
            )
        ev.outcomes.append(
            {
                "identifiable": identifiable,
                "fault_id": f.fault_id,
                "type": f.fault_type.value,
                "view": f.view.value,
                "severity": f.severity,
                "detected": f.fault_id in score.detected,
                "params": dict(f.parameters),
                "patient": t.patient_id,
                "onset": f.onset_visit_id,
                "n_active": len(f.active_visit_ids),
                "window_verdicts": [finding_status.get((v, f.view.value), "none") for v in win],
            }
        )
    for c in score.false_alarm_cells:
        adj = adj_by_visit[c.visit_id]
        why = next((x.rationale for x in adj.findings if x.view is c.view and x.status == "fault"), "")
        ev.false_alarms.append(
            {
                "patient": t.patient_id,
                "visit": c.visit_id,
                "view": c.view.value,
                "tags": sorted(tags.get(c, frozenset())),
                "rationale": why,
            }
        )
    # state estimation
    for est in out.state:
        day = t.visit_days[est.visit_id]
        a_t, f_t = t.a[min(day, len(t.a) - 1)], t.f[min(day, len(t.f) - 1)]
        ev.state_rows.append(
            {
                "a_err": est.a_mean - a_t,
                "f_err": est.f_mean - f_t,
                "a_cov": float(est.a_lo95 - 1e-9 <= a_t <= est.a_hi95 + 1e-9),
                "f_cov": float(est.f_lo95 - 1e-9 <= f_t <= est.f_hi95 + 1e-9),
                "a_w": est.a_hi95 - est.a_lo95,
                "f_w": est.f_hi95 - est.f_lo95,
            }
        )
    # cells where views truly disagree because the image lags (true |A - m_img| large)
    import numpy as np

    from m3v.config.params import load_preset, preset_values
    from m3v.orchestrate import CONFIGS
    from m3v.sim.dynamics import lag_filter

    tau = preset_values(load_preset(CONFIGS / "patients" / "crohn_ileal_default.yaml"))["views.tau_img_days"]
    m_img = lag_filter(np.array(t.a), tau)
    for vid, day in t.mre_days.items():
        gap = abs(float(t.a[min(day, len(t.a) - 1)]) - float(m_img[min(day, len(m_img) - 1)]))
        ev.lag_cells.append(
            {
                "gap": gap,
                "status": finding_status.get((vid, "image"), "none"),
                "covered": Cell(vid, ViewName.IMAGE) in covered,
            }
        )
    # G cells
    for c, tg in tags.items():
        if c in existing and c.view in (ViewName.IMAGE, ViewName.LABS):
            for name in tg:
                if name.startswith("G"):
                    ev.g_cells.append(
                        {
                            "tag": name,
                            "view": c.view.value,
                            "status": finding_status.get((c.visit_id, c.view.value), "none"),
                        }
                    )
    # sentences
    by_letter: dict[str, list[Any]] = {}
    for a in out.sentence_audits:
        by_letter.setdefault(a.letter_id, []).append(a)
    ev.n_sentences = len(out.sentence_audits)
    ev.claim_sentences = sum(1 for a in out.sentence_audits if a.claims)
    for ctx, ct in zip(t.contexts, t.context_truth, strict=True):
        lid = ctx["context_id"]
        audits = by_letter.get(lid, [])
        planted_vals = [x["shown_value"] for x in ct["injected"]]
        for inj in ct["injected"]:
            shown = inj["shown_value"]
            cand = [a for a in audits if any(abs(tok - shown) < 1e-6 for tok in _tokens(a.text))]
            ev.plants.append(
                {
                    "patient": t.patient_id,
                    "letter": lid,
                    "kind": inj["kind"],
                    "found": bool(cand),
                    "detected": any(a.status.value == "contradicted" for a in cand),
                    "rel": abs(shown / max(inj["original_value"], 1e-9) - 1.0),
                    "flagged": Cell(
                        next(v.visit_id for v in bundle.letters if v.letter_id == lid),
                        ViewName.LETTER,
                    )
                    in set(flags),
                }
            )
        for a in audits:
            if a.status.value == "contradicted" and not any(
                abs(tok - pv) < 1e-6 for tok in _tokens(a.text) for pv in planted_vals
            ):
                ev.false_contradictions += 1
    if rendering == "T":
        for lid, truths in t.sentence_truth_t.items():
            audits = by_letter.get(lid, [])
            for tr in truths:
                hit = next((a for a in audits if a.char_start <= tr["start"] < a.char_end), None)
                if hit is not None:
                    ev.sentence_rows.append(
                        {
                            "kind": tr["kind"],
                            "expected": tr["expected"],
                            "pred": hit.status.value,
                            "letter": lid,
                            "sid": hit.sentence_id,
                        }
                    )
    return ev


def _rate(k: int, n: int) -> dict[str, float | int]:
    lo, hi = wilson(k, n)
    return {"k": k, "n": n, "rate": (k / n) if n else math.nan, "lo95": lo, "hi95": hi}


def aggregate(evs: list[PatientEval]) -> dict[str, Any]:
    """Pool patients into the headline metrics."""
    res: dict[str, Any] = {
        "n_patients": len(evs),
        "n_visits": sum(e.n_visits for e in evs),
        "n_sentences": sum(e.n_sentences for e in evs),
    }
    outs = [o for e in evs for o in e.outcomes]
    by_type: dict[str, dict[str, Any]] = {}
    for typ in sorted({o["type"] for o in outs}):
        sel = [o for o in outs if o["type"] == typ]
        by_type[typ] = _rate(sum(o["detected"] for o in sel), len(sel))
    res["detection_by_type"] = by_type
    lab = [o for o in outs if o["type"] == "lab_shift"]
    res["detection_lab_variants"] = {
        v: _rate(
            sum(o["detected"] for o in lab if o["params"].get("variant") == v),
            sum(1 for o in lab if o["params"].get("variant") == v),
        )
        for v in sorted({o["params"].get("variant") for o in lab})
    }
    lt = [o for o in outs if o["type"] == "letter_number_error"]
    res["detection_letter_by_kind"] = {
        k: _rate(
            sum(o["detected"] for o in lt if o["params"].get("kind") == k),
            sum(1 for o in lt if o["params"].get("kind") == k),
        )
        for k in sorted({o["params"].get("kind") for o in lt})
    }
    ident = [o for o in lab if o.get("identifiable", True)]
    res["detection_lab_shift_identifiable"] = _rate(sum(o["detected"] for o in ident), len(ident))
    res["detection_all"] = _rate(sum(o["detected"] for o in outs), len(outs))
    fas = [f for e in evs for f in e.false_alarms]
    clean = sum(e.clean_cells for e in evs)
    res["false_alarms"] = {
        **_rate(len(fas), clean),
        "by_view": {
            v: _rate(sum(1 for f in fas if f["view"] == v), sum(1 for e in evs for _ in [0]) * 0 + clean)
            for v in ("labs", "image", "letter")
        },
    }
    tag_clean: dict[str, int] = {}
    for e in evs:
        for k, v in e.clean_by_tag.items():
            tag_clean[k] = tag_clean.get(k, 0) + v
    tag_fa: dict[str, int] = {}
    for f in fas:
        for tg in f["tags"] or ["none"]:
            tag_fa[tg] = tag_fa.get(tg, 0) + 1
    res["false_alarms_by_tag"] = {tg: _rate(tag_fa.get(tg, 0), n) for tg, n in sorted(tag_clean.items())}
    genuine_clean = sum(n for tg, n in tag_clean.items() if tg.startswith("G"))
    genuine_fa = sum(1 for f in fas if any(t.startswith("G") for t in f["tags"]))
    res["false_alarms_on_genuine_change_cells"] = _rate(genuine_fa, genuine_clean)
    flags = sum(e.flags for e in evs)
    res["cell_precision"] = _rate(flags - len(fas), flags)
    rows = [r for e in evs for r in e.state_rows]
    if rows:
        res["state"] = {
            "a_rmse": math.sqrt(sum(r["a_err"] ** 2 for r in rows) / len(rows)),
            "f_rmse": math.sqrt(sum(r["f_err"] ** 2 for r in rows) / len(rows)),
            "a_coverage95": _rate(int(sum(r["a_cov"] for r in rows)), len(rows)),
            "f_coverage95": _rate(int(sum(r["f_cov"] for r in rows)), len(rows)),
            "a_mean_width95": sum(r["a_w"] for r in rows) / len(rows),
            "f_mean_width95": sum(r["f_w"] for r in rows) / len(rows),
            "n_visits": len(rows),
        }
    plants = [p for e in evs for p in e.plants]
    res["letter_plants"] = {
        "planted": len(plants),
        "located": sum(p["found"] for p in plants),
        "sentence_contradicted": _rate(sum(p["detected"] for p in plants if p["found"]), sum(1 for p in plants if p["found"])),
        "by_magnitude": {
            name: _rate(
                sum(p["detected"] for p in plants if p["found"] and lo <= p["rel"] < hi),
                sum(1 for p in plants if p["found"] and lo <= p["rel"] < hi),
            )
            for name, lo, hi in (("<30%", 0, 0.3), ("30-100%", 0.3, 1.0), (">=100%", 1.0, 1e9))
        },
    }
    res["false_contradictions"] = _rate(sum(e.false_contradictions for e in evs), sum(e.claim_sentences for e in evs))
    srows = [r for e in evs for r in e.sentence_rows]
    if srows:
        scored = [r for r in srows if r["expected"] is not None]
        kinds: dict[str, dict[str, Any]] = {}
        for kd in sorted({r["kind"] for r in scored}):
            sel = [r for r in scored if r["kind"] == kd]
            kinds[kd] = _rate(sum(r["pred"] == r["expected"] for r in sel), len(sel))
        res["sentence_status_accuracy"] = {
            "overall": _rate(sum(r["pred"] == r["expected"] for r in scored), len(scored)),
            "by_kind": kinds,
            "non_claims_kept_unverifiable": _rate(
                sum(r["pred"] == "unverifiable_or_non_claim" for r in scored if r["expected"] == "unverifiable_or_non_claim"),
                sum(1 for r in scored if r["expected"] == "unverifiable_or_non_claim"),
            ),
            "stale_recall": _rate(
                sum(r["pred"] == "temporally_stale" for r in scored if r["expected"] == "temporally_stale"),
                sum(1 for r in scored if r["expected"] == "temporally_stale"),
            ),
        }
    verd: dict[str, int] = {}
    for e in evs:
        for k, v in e.verdicts.items():
            verd[k] = verd.get(k, 0) + v
    res["verdict_counts"] = verd
    res["abstention_rate"] = _rate(verd.get("insufficient_evidence", 0), sum(verd.values()))
    g: dict[str, dict[str, int]] = {}
    for e in evs:
        for c in e.g_cells:
            g.setdefault(c["tag"], {}).setdefault(c["status"], 0)
            g[c["tag"]][c["status"]] += 1
    res["genuine_change_cell_findings"] = g
    lag = [c for e in evs for c in e.lag_cells if not c["covered"]]
    strong = [c for c in lag if c["gap"] >= 0.2]
    res["lag_cells"] = {
        "strong_lag_cells": len(strong),
        "labelled_lagging": sum(c["status"] == "lagging" for c in strong),
        "labelled_ok": sum(c["status"] == "ok" for c in strong),
        "labelled_other": sum(c["status"] not in ("lagging", "ok") for c in strong),
        "labelled_fault": sum(c["status"] == "fault" for c in strong),
        "weak_lag_cells": len([c for c in lag if c["gap"] < 0.1]),
        "weak_labelled_lagging": sum(c["status"] == "lagging" for c in lag if c["gap"] < 0.1),
    }
    res["sentence_coverage"] = 1.0  # asserted per patient by assert_sentence_coverage
    return res


def per_seed(evs: list[PatientEval]) -> dict[int, dict[str, Any]]:
    seeds = sorted({e.seed for e in evs})
    return {s: aggregate([e for e in evs if e.seed == s]) for s in seeds}


def seed_spread(by_seed: dict[int, dict[str, Any]]) -> dict[str, dict[str, float | int]]:
    """Mean, SD and n across seeds for the headline rates."""

    def pick(path: list[str]) -> list[float]:
        vals = []
        for r in by_seed.values():
            cur: Any = r
            for p in path:
                cur = cur.get(p) if isinstance(cur, dict) else None
                if cur is None:
                    break
            if isinstance(cur, dict) and "rate" in cur:
                vals.append(cur["rate"])
        return vals

    paths = {
        "detection_all": ["detection_all"],
        "false_alarm_rate_clean_cells": ["false_alarms"],
        "false_alarm_rate_genuine_change_cells": ["false_alarms_on_genuine_change_cells"],
        "cell_precision": ["cell_precision"],
        "letter_error_sentence_contradicted": ["letter_plants", "sentence_contradicted"],
        "abstention_rate": ["abstention_rate"],
        "a_coverage95": ["state", "a_coverage95"],
        "f_coverage95": ["state", "f_coverage95"],
    }
    for typ in ("letter_number_error", "lab_shift", "image_artefact", "image_wrong_region"):
        paths[f"detection_{typ}"] = ["detection_by_type", typ]
    out: dict[str, dict[str, float | int]] = {}
    for name, path in paths.items():
        m, sd, n = mean_sd(pick(path))
        out[name] = {"mean": m, "sd": sd, "n_seeds": n}
    return out


def failure_records(evs: list[PatientEval]) -> list[dict[str, Any]]:
    """Automatically classified failures (false negatives and false alarms) with a next step."""
    rec: list[dict[str, Any]] = []
    next_step = {
        "lab_shift_below_detectability": "add a paired-method check or a longer post-change baseline; report minimum detectable shift",
        "letter_error_small_magnitude": "tighten the numeric tolerance only with an assay-CV model; otherwise abstain",
        "letter_extraction_error": "extend the extractor for the unparsed format or use the optional local-model extractor",
        "image_artefact_undetected": "add a detector for this artefact type or a plausibility check against labs",
        "false_alarm_lag_vs_fault": "model a longer observation delay or widen the image predictive after a recent change",
        "false_alarm_different_dimension": "use an independent stricture read before calling the wall inconsistent",
        "false_alarm_benign_quirk": "treat this quirk explicitly (units, missingness, copy-forward) before testing",
        "false_alarm_other": "inspect the example",
    }
    for e in evs:
        for o in e.outcomes:
            if o["detected"]:
                continue
            if o["type"] == "lab_shift":
                cls = "lab_shift_below_detectability"
            elif o["type"] == "letter_number_error":
                p = next(
                    (p for p in e.plants if p["patient"] == o["patient"] and abs(p["rel"]) >= 0),
                    None,
                )
                cls = "letter_extraction_error" if p is not None and not p["found"] else "letter_error_small_magnitude"
            else:
                cls = "image_artefact_undetected"
            rec.append(
                {
                    "class": cls,
                    "rendering": e.rendering,
                    "next_step": next_step[cls],
                    **{
                        k: o[k]
                        for k in (
                            "patient",
                            "onset",
                            "type",
                            "severity",
                            "params",
                            "window_verdicts",
                        )
                    },
                }
            )
        for f in e.false_alarms:
            tg = f["tags"]
            if any(t.startswith(("G1", "G2")) for t in tg):
                cls = "false_alarm_lag_vs_fault"
            elif any(t.startswith("G3") for t in tg):
                cls = "false_alarm_different_dimension"
            elif any(t.startswith("B_") for t in tg):
                cls = "false_alarm_benign_quirk"
            else:
                cls = "false_alarm_other"
            rec.append(
                {
                    "class": cls,
                    "rendering": e.rendering,
                    "next_step": next_step[cls],
                    "patient": f["patient"],
                    "visit": f["visit"],
                    "view": f["view"],
                    "tags": tg,
                    "rationale": f["rationale"],
                }
            )
    return rec
