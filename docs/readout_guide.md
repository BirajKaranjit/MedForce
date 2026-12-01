# Readout guide (5–10 minutes), live commands, and known failure cases

Everything runs offline in seconds; no API key, model or network is needed. Setup once: `pip install -r requirements.lock && pip install -e .` (or `docker build -t m3v . && docker run --rm m3v`, which runs the demo; the Dockerfile has not been built on the machine used to write it).

## Walkthrough (about 8 minutes)

1. **The idea (1 min).** One hidden state (inflammation A, fibrosis F, drug exposure E) generates three views through written rules with a ledger: `ledger/LEDGER.md`. Faults are injected *after* generation and kept in an evaluator-only manifest.
2. **Scripted scenarios (3 min).** `m3v demo --scenario all` prints one table per scenario. Expected last line of each:
   - `clean`: flagged views: none, as expected.
   - `wrong-letter`: flagged views: letter; the contradicted sentence is printed with the rule's reason.
   - `lab-shift`: flagged views: labs, from the change of laboratory onward; albumin moves, CRP and image do not.
   - `flare-lag`: flagged views: none; one visit shows verdict `lagging_change` (CRP up, image not yet), with the estimated activity interval widening.
3. **Leakage defence (1 min).** `pytest tests/leakage -q`: closed schema, import boundary, byte-identical output when hidden data changes, and a canary that fails if a stylistic leak is planted.
4. **Results (2 min).** `results/held_out/report_T.md` (held-out, frozen checker). Lead with false alarms, then detection per fault type, then the failures table.
5. **Where it breaks (1 min).** See "Known failure cases" below.

## Live changes (each is one flag or one config edit)

| Interviewer asks | Command |
|---|---|
| Add a new fault | `m3v simulate --split smoke --out runs/x --limit 3 --fault-profile stress` or `--force letter_number_error:4` / `lab_change:4:hb_calibration` / `image_artefact:2` |
| Change the patient | `m3v demo --scenario lab-shift --seed 7010` (other seeds behave differently; that is the point) |
| Change a view rule | `m3v demo --scenario flare-lag --set views.tau_img_days=150` (image lags longer) or `--set views.albumin_bcg_bias_mean_g_per_l=8` |
| Make lab shifts harder or easier | edit `configs/faults/*.yaml` weights, or `--force lab_change:4:crp_unit_slip` |
| Rerun a whole cohort | `m3v simulate --split dev --out runs/dev && m3v check-run --run-dir runs/dev && m3v evaluate --run-dir runs/dev` (about 20 s) |
| Prove a result is reproducible | `m3v simulate --split held_out --out runs/h && m3v digests --run-dir runs/h --compare results/held_out/digests_T.json` |

Held-out evaluation refuses to run unless thresholds, checker model and checker code still match `configs/frozen.json`; if you change the checker live, evaluate on dev and say so.

## Known failure cases (say these before they are found)

- **Haemoglobin calibration shifts of 4–10 g/L are not detectable** (0/16): the marker's own noise is larger. This is a limit of the evidence, not a tuning problem.
- **CRP unit slips are invisible in remission** (CRP below ~3 mg/L stays "<1"): 5/13 caught; 30/53 lab shifts overall if only identifiable ones count.
- **One false-alarm event**: a benign laboratory change followed by a CRP residual step near the reporting limit kept that patient's labs flagged for seven visits.
- **Subtle image artefacts** (dropout severity ≤0.07) and **small proportional letter errors** (<30%) are sometimes missed.
- **F (fibrosis) is barely identifiable**: its intervals are wide and mostly prior.
- **Optimistic strata**: template-written letters make extraction easy; model-written (H) and independent (I) letters are not yet evaluated.
- **Small samples**: wrong region n=14, artefacts 42, lab shifts 60, letter errors 64.
