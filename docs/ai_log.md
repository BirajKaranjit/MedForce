# AI log

I used Claude as a design, coding and test-drafting collaborator. I used web search separately for source discovery. I did not accept factual claims or implementation suggestions without checking. Any AI-recalled fact remained an `ENGINEERING_ASSUMPTION` until I found a source and graded it in the ledger.

## How I directed the AI

I started by giving Claude the assignment and asking it to propose a disease, architecture and implementation plan. I set the boundaries: one hidden state must generate all three views, the checker must not see truth or fault labels, genuine change must be distinguishable from fault, and held-out data must remain untouched until freeze. I then divided the work into explicit architectures, ledger entries, tests and review steps. Claude generated drafts, but I selected the disease, chose the evidence rules, reviewed the code and decided what was ready to keep.

## Two places where I caught important AI errors

**Dataset arithmetic was wrong.** Claude's initial held-out plan multiplied ten seeds by twelve patients while also assuming visits roughly every three to four months over three to four years. Re-deriving the visit count showed those statements were inconsistent. I reduced the held-out size to ten patients per seed and fixed the mean gap at 120 days, then represented the actual expected letter count explicitly.

**The Part 4 protocol leaked hidden state.** Claude's clean-room protocol initially allowed latent trajectories in the independent author's bundle. I identified that this violated the requirement that another letter author should see only public visit contexts, not generator or disease truth. I removed trajectories and all other implementation identifiers from the bundle and enforced this with an allow-list test.

## Other engineering corrections

- I found that an initial lab-shift test used the full predictive standard deviation, hiding a 4 g/L albumin shift; dev detection was only 2/41. I replaced it with an empirical within-patient residual rule floored against the predictive uncertainty, increasing dev and held-out detection to 17/41 and 30/60.
- I initially saw the low CRP unit-slip detection as a bug, but traced it to the reporting limit: a remission result is censored as `<1`, so the shift is not observable. I changed the report to show identifiable and non-identifiable strata instead of hiding or “fixing” this physical limit.
- Claude proposed 2.5-SD lag significance; it never fired on the dev lag cases. I changed the rule to an effect-size and prediction-nearness rule, then measured false lagging verdicts on non-lag cells.
- I caught template-letter copy-forward statuses and qualitative-clinician judgements that Claude's initial expectations classified too aggressively. I changed the rules to recognize dated copies and to make only contradicted lab or imaging claims a letter fault.
- I found shell, ledger-identifier and test-expectation drafting errors through actual command output, grep and hand-tracing. I corrected each and kept it reproducible in tests.

## Checks that caught implementation mistakes

I used mutation and boundary tests to make leakage hard to accidentally defeat: importing the fault package from the checker, reading sibling truth files and changing hidden values while preserving observed output must fail or change. These checks passed after the implementation was corrected.

## What the log does and does not mean

AI helped me draft code and explanations, but I selected the decisions, ran the tests, reviewed failures and wrote the final qualifications. The log is evidence of engineering direction and error correction, not a claim that every AI suggestion was initially correct.
