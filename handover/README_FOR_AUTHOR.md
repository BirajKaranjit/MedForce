# Clinic letters from structured visit contexts: author brief

You are asked to write a small, self-contained Python program (standard library only) that turns
structured clinic-visit contexts into realistic clinic letters for patients with ileal Crohn's disease.

## Clinical background (plain statements)
- Crohn's disease is a chronic inflammatory bowel disease; here it affects the terminal ileum.
- Typical letter content: reason for visit, symptoms, current treatment, blood results (CRP in mg/L,
  albumin in g/L, haemoglobin in g/L, platelets in 10^9/L; some laboratories use mg/dL or g/dL),
  an MRE (MR enterography) summary (terminal ileal wall thickness in mm, active inflammation or not,
  oedema, stricture, pre-stenotic dilatation), the clinician's opinion, plans and counselling.
- Real letters copy earlier findings forward, round numbers, vary date formats and abbreviations,
  express opinions with hedging, and sometimes mention that results are awaited.

## Contract
- Input: a JSON Lines file; each line is one object matching `render_context.schema.json`.
- Output: a JSON Lines file; each line `{"context_id": ..., "text": ...}` matching `letters_out.schema.json`,
  one line per input line, in the same order.
- Command line: `python renderer.py --contexts contexts.jsonl --out letters.jsonl`
- Every number in `labs[*].value` and `imaging.wall_mm` and `carried[*]` MUST appear in the letter exactly
  as given (you choose wording, order, abbreviations, date style and units wording; you must keep the number,
  its unit, and its date correct). Never invent results that are not in the context.
- `carried` items are earlier findings. If `present_as` is `dated`, mention the finding with its original date;
  if `undated`, mention it without its date, as a clinician copying forward might.
- Express `opinion` as a hedged opinion if `opinion_hedged` is true, otherwise as a plain statement.
- Mention `plans` and `counselling` items in your own words. Mention pending/missing results if flagged.
- Be deterministic: the same input must give the same output (use no global random state; seed any
  randomness from `context_id`).
- Write several different clinician styles (use `style` as a hint only), vary sentence structure, and make
  the letters read like real clinic letters, not like forms.

