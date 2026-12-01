"""Write representative successes and failures from a checked run (deterministic: the FIRST match
in sorted patient order, never hand-picked). Usage: python scripts/make_examples.py RUN_DIR OUT.md"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from m3v.checker.schemas import CheckerOutput
from m3v.faults.manifest import FaultManifest
from m3v.observed.io import load_observed_dir


def main(run: Path, out: Path) -> None:
    pats = sorted(p for p in (run / "patients").iterdir() if p.is_dir())
    picks: dict[str, tuple[Path, str]] = {}
    for p in pats:
        man = FaultManifest.model_validate_json((p / "faults" / "manifest.json").read_text())
        co = CheckerOutput.model_validate_json((p / "checker" / "T.json").read_text())
        flagged = {(a.visit_id, f.view.value) for a in co.adjudications for f in a.findings if f.status == "fault"}
        for f in man.faults:
            hit = any((v, f.view.value) in flagged for v in f.active_visit_ids[:2])
            var = f.parameters.get("variant") or f.parameters.get("kind")
            key = f"{'caught' if hit else 'MISSED'}: {f.fault_type.value} ({var})"
            picks.setdefault(key, (p, f.fault_id))
        for a in co.adjudications:
            if a.verdict.value == "lagging_change":
                picks.setdefault("genuine change, lagging view (no fault raised)", (p, a.visit_id))
        for f in flagged:
            if not any(f[0] in fl.active_visit_ids[:2] and f[1] == fl.view.value for fl in man.faults) and not any(f[0] in fl.active_visit_ids and f[1] == fl.view.value for fl in man.faults):
                picks.setdefault("FALSE ALARM", (p, f"{f[0]}|{f[1]}"))
    lines = ["# Representative cases (first match in sorted patient order; not cherry-picked)", ""]
    for key in sorted(picks):
        p, ref = picks[key]
        man = FaultManifest.model_validate_json((p / "faults" / "manifest.json").read_text())
        co = CheckerOutput.model_validate_json((p / "checker" / "T.json").read_text())
        bundle = load_observed_dir(p / "observed_T")
        lines += [f"## {key}", f"patient `{p.name}`, reference `{ref}`", ""]
        fault = next((f for f in man.faults if f.fault_id == ref), None)
        vid = fault.onset_visit_id if fault else ref.split("|")[0]
        if "genuine" in key:
            vid = ref
        idx = [v.visit_id for v in bundle.visits].index(vid)
        if fault:
            lines += [f"Injected (truth, evaluator only): `{fault.fault_type.value}` {dict(fault.parameters)}, severity {fault.severity:.2f}, onset visit {fault.onset_visit_id[-3:]}", ""]
        lines += ["| visit | date | CRP | albumin (lab) | MRE | estimated A | verdict |", "|---|---|---|---|---|---|---|"]
        labs = {(r.visit_id, r.analyte.value): r for r in bundle.labs}
        imgs = {i.visit_id for i in bundle.images}
        for k in range(max(0, idx - 2), min(len(bundle.visits), idx + 3)):
            v, adj, st = bundle.visits[k], co.adjudications[k], co.state[k]
            crp, alb = labs.get((v.visit_id, "crp")), labs.get((v.visit_id, "albumin"))
            lines.append(f"| {v.visit_id[-3:]} | {v.visit_date} | {'' if crp is None else f'{crp.qualifier}{crp.value} {crp.unit}'.replace('=', '')} | {'' if alb is None else f'{alb.value} {alb.unit} ({alb.lab_id})'} | {'yes' if v.visit_id in imgs else ''} | {st.a_mean:.2f} [{st.a_lo95:.2f}-{st.a_hi95:.2f}] | {adj.verdict.value}{' (' + adj.suspected_view.value + ')' if adj.suspected_view else ''} |")
        adj = co.adjudications[idx]
        lines += ["", f"Checker at visit {vid[-3:]}: **{adj.verdict.value}** (confidence {adj.confidence}). {adj.rationale}", ""]
        bad = [a for a in co.sentence_audits if a.status.value == "contradicted" and a.letter_id.endswith(vid[-3:])]
        for a in bad[:2]:
            lines.append(f"- contradicted sentence: “{a.text}” — {a.rationale}")
        lines.append("")
    out.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
