"""Scripted live-readout scenarios: build one patient with forced events, check it, print the story."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import yaml

from m3v.checker.pipeline import check_directory
from m3v.config.params import load_preset, preset_values
from m3v.generate.export import write_patient
from m3v.generate.fault_profile import ForcedFault, load_profile
from m3v.generate.patient import generate_patient
from m3v.observed.io import load_observed_dir
from m3v.observed.vocab import Analyte
from m3v.orchestrate import CONFIGS


def load_scenarios() -> dict[str, dict[str, Any]]:
    raw = yaml.safe_load((CONFIGS / "demos.yaml").read_text(encoding="utf-8"))
    return dict(raw["scenarios"])


def build_patient(spec: dict[str, Any], seed: int, workdir: Path, overrides: dict[str, float] | None = None) -> Path:
    """Generate the scenario patient under ``workdir`` and return its directory."""
    v = preset_values(load_preset(CONFIGS / "patients" / "crohn_ileal_default.yaml"))
    v.update(overrides or {})
    prof = load_profile(CONFIGS / "faults" / f"{spec['profile']}.yaml")
    prof = prof.model_copy(
        update={
            "forced": tuple(ForcedFault.model_validate(f) for f in spec.get("forced", [])),
            "forced_flare_days": tuple(spec.get("forced_flare_days", [])),
        }
    )
    gp = generate_patient(v, prof, seed, int(spec["index"]), "Pdemo000")
    if workdir.exists():
        shutil.rmtree(workdir)
    return write_patient(gp, workdir, "demo", seed, int(spec["index"]))


def run_scenario(name: str, workdir: Path, seed: int | None = None, overrides: dict[str, float] | None = None) -> dict[str, Any]:
    """Run one scenario end to end; returns the story rows and the set of flagged views."""
    spec = load_scenarios()[name]
    pdir = build_patient(spec, spec["seed"] if seed is None else seed, workdir, overrides)
    obs = pdir / "observed_T"
    bundle, out = load_observed_dir(obs), check_directory(obs)
    labs = {(r.visit_id, r.analyte): r for r in bundle.labs}
    imgs = {i.visit_id: i for i in bundle.images}
    rows, flagged = [], set()
    for visit, adj, st in zip(bundle.visits, out.adjudications, out.state, strict=True):
        crp, alb = (
            labs.get((visit.visit_id, Analyte.CRP)),
            labs.get((visit.visit_id, Analyte.ALBUMIN)),
        )
        fl = [f for f in adj.findings if f.status == "fault"]
        flagged |= {f.view.value for f in fl}
        rows.append(
            {
                "visit": visit.visit_id[-3:],
                "date": visit.visit_date.isoformat(),
                "crp": None if crp is None else f"{crp.value}{crp.qualifier if crp.qualifier != '=' else ''} {crp.unit}",
                "albumin": None if alb is None else f"{alb.value} {alb.unit} ({alb.lab_id})",
                "mre": "yes" if visit.visit_id in imgs else "",
                "A_est": f"{st.a_mean:.2f} [{st.a_lo95:.2f}-{st.a_hi95:.2f}]",
                "verdict": adj.verdict.value,
                "suspect": adj.suspected_view.value if adj.suspected_view else "",
                "why": adj.rationale[:90],
            }
        )
    bad_sentences = [(a.sentence_id, a.text, a.rationale) for a in out.sentence_audits if a.status.value == "contradicted"]
    return {
        "scenario": name,
        "description": spec["description"],
        "rows": rows,
        "flagged_views": sorted(flagged),
        "contradicted_sentences": bad_sentences,
        "expected": sorted(spec["expect"]["flagged_views"]),
        "ok": sorted(flagged) == sorted(spec["expect"]["flagged_views"]),
    }


def format_story(res: dict[str, Any]) -> str:
    lines = [
        f"== {res['scenario']}: {res['description']}",
        f"{'visit':5} {'date':10} {'CRP':12} {'albumin (lab)':20} MRE {'estimated A [95%]':20} {'verdict':22} suspect",
    ]
    for r in res["rows"]:
        lines.append(
            f"{r['visit']:5} {r['date']:10} {str(r['crp']):12} {str(r['albumin']):20} {r['mre']:3} {r['A_est']:20} {r['verdict']:22} {r['suspect']}"
        )
    for sid, text, why in res["contradicted_sentences"]:
        lines.append(f"  contradicted sentence {sid}: {text!r} -> {why}")
    lines.append(
        f"flagged views: {res['flagged_views'] or 'none'}  (expected {res['expected'] or 'none'}) -> {'as expected' if res['ok'] else 'DIFFERENT FROM EXPECTED'}"
    )
    return "\n".join(lines)
