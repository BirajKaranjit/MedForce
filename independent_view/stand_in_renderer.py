"""HARNESS TEST ONLY: a stand-in letters renderer to exercise the Part 4 ingestion pipeline.

This file was written by the same author as the generator, after seeing it. It is NOT the
independent view and its results must never be reported as Part 4 evidence. The real renderer
must come from an isolated author who received only the handover bundle (see docs/part4_protocol.md).

Usage: python stand_in_renderer.py --contexts contexts.jsonl --out letters.jsonl
"""

from __future__ import annotations

import argparse
import json
from datetime import date

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
NAMES = {"crp": "CRP", "albumin": "Albumin", "hemoglobin": "Hb", "platelets": "Platelets"}
UNITS = {"mg/L": "mg/L", "g/L": "g/L", "mg/dL": "mg/dL", "g/dL": "g/dL", "10^9/L": "x10^9/L"}


def d(s: str) -> str:
    y, m, dd = (int(x) for x in s.split("-"))
    return f"{dd} {MONTHS[m - 1]} {y}" if date(y, m, dd) else s


def lab(f: dict) -> str:
    q = {"<": "<", ">": ">", "=": ""}[f["qualifier"]]
    return f"{NAMES[f['analyte']]} {q}{f['value']:.{f['decimals']}f} {UNITS[f['unit']]} ({d(f['collected_on'])})"


def render(c: dict) -> str:
    out = [f"{c['title']} {c['surname']} - clinic note {d(c['visit_date'])}", f"- Symptoms: {c['symptoms']}.", f"- Treatment: {c['treatment']} ({c['treatment_event']})."]
    if c["labs"]:
        out.append("- Bloods: " + "; ".join(lab(f) for f in c["labs"]) + ".")
    if c["labs_pending"]:
        out.append("- Some bloods pending.")
    if c["imaging"]:
        i = c["imaging"]
        out.append(f"- MRE {d(i['acquired_on'])}: wall {i['wall_mm']:.0f} mm, {'active inflammation' if i['active'] else 'no active inflammation'}.")
    if c["imaging_pending"]:
        out.append("- MRE report awaited.")
    for cf in c["carried"]:
        if cf["kind"] == "lab" and cf["lab"]:
            f = cf["lab"]
            q = {"<": "<", ">": ">", "=": ""}[f["qualifier"]]
            when = f" ({d(cf['original_date'])})" if cf["present_as"] == "dated" else ""
            out.append(f"- Earlier: {NAMES[f['analyte']]} {q}{f['value']:.{f['decimals']}f} {UNITS[f['unit']]}{when}.")
    out.append(f"- Impression: {c['opinion'].replace('_', ' ')}{' (probable)' if c['opinion_hedged'] else ''}.")
    out.append("- Plan: " + ", ".join(p.replace("_", " ") for p in c["plans"]) + ".")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--contexts", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    with open(a.contexts, encoding="utf-8") as fin, open(a.out, "w", encoding="utf-8") as fout:
        for line in fin:
            if line.strip():
                c = json.loads(line)
                fout.write(json.dumps({"context_id": c["context_id"], "text": render(c)}) + "\n")


if __name__ == "__main__":
    main()
