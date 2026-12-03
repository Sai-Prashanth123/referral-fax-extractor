# Referral Fax Extractor + Eval Report

Pulls structured data out of messy faxed medical referrals with Claude, flags uncertain
fields for human review, and scores the result against an answer key.

All 24 faxes in `data/faxes/` are synthetic: every patient, provider and ID number is made up.

## What it does

- **Extracts** patient name, date of birth, referring provider, diagnosis, urgency
  (routine / urgent / stat) and insurance as JSON, using structured outputs.
- **Flags for review** any field whose confidence is below `high`, with the fax text
  the model used as evidence.
- **Scores** each field for precision and recall against `data/gold.json`.
- **Shows every failure**: wrong values, hallucinated values, missed fields, and correct
  values that went to review for nothing, each next to the source fax.
- **Compares configs** (prompt and/or model) on accuracy, cost and latency.

## How the scoring works

A field is **auto-filled** when the model returns a value with high confidence. Anything
else goes to a person.

| | meaning |
|---|---|
| Precision | Of the auto-filled values, how many were right. This is the safety number. |
| Recall | Of the values really in the fax, how many were auto-filled correctly. This is the "work saved" number. |
| Review caught | Wrong values that the review flag stopped before they reached a record. |

Gold values can list aliases (`"BCBS"` or `"Blue Cross Blue Shield"`). A gold value of
`null` means the fax doesn't contain that field (or it can't be read), so the right answer is
empty or flagged for review.

## The test faxes

Each fax is built around a known trap: OCR swaps (`Kev1n`, `11/O3/1972`), `LAST, FIRST`
names, fax date next to DOB, European and Spanish date order, a parent's name next to the
child's, "To: Dr. X" vs "From: Dr. Y", checkboxes overridden by a handwritten note, a
"ROUTINE" header with "see ASAP" in the body, an ICD code with no description, an illegible
DOB, and a nearly empty fax.

## Run it

Two ways to reach the model, set per config with `"backend"` in `configs.json`:

| backend | needs | notes |
|---|---|---|
| `claude-cli` (default here) | [Claude Code](https://claude.com/claude-code) installed and signed in | Runs `claude -p` with plugins, MCP, settings and tools switched off. Uses your Claude plan, no API key. Latency is the model time Claude Code reports; cost is its list-price estimate. |
| `api` | `ANTHROPIC_API_KEY` | Calls the Messages API directly with structured outputs. What you'd use in production. |

```bash
pip install -r requirements.txt
python -m fax_extractor.run                          # all configs in configs.json
python -m fax_extractor.run --configs opus-careful haiku-careful
python -m fax_extractor.run --backend api            # force the API for every config
```

Writes `results/<config>.json` and `results/report.html`.

No API key? `python -m fax_extractor.run --mock` runs the whole pipeline with a simulated
model (random perturbations of the answer key). The report is marked as simulated; its
numbers say nothing about any real model.

## Results (2026-12-03, 24 faxes × 6 fields, run through Claude Code)

| config | precision | recall | sent to review | wrong values auto-filled | est. cost / 24 faxes | model time / fax |
|---|---|---|---|---|---|---|
| opus-baseline | 89% | 86% | 17% | 13 | $0.48 | 4.1s |
| opus-careful | **100%** | 81% | 18% | **0** | $0.58 | 4.1s |
| haiku-careful | 99% | 80% | 19% | 1 | **$0.02** | **3.3s** |

Full report with every failure: [`results/report.html`](results/report.html) (download and open it in a browser).

What the failures show:

- **The baseline prompt's errors are almost all format, not reading.** It gave dates as `07/14/1958`
  instead of ISO and urgency as free text ("STAT - same-day visit requested"), with high
  confidence. A downstream system would reject or misfile those. Spelling out formats and an
  urgency enum removed every confidently wrong value.
- **The careful prompt is over-cautious.** It made no auto-fill errors, but sent 25 *correct*
  values to review, mostly on OCR-noisy faxes (all 6 fields on fax 11) and for normalizing
  names like "UHC" → "UnitedHealthcare". Recall is now limited by confidence calibration, not
  accuracy. That's the next thing to tune.
- **Haiku is about 35× cheaper and nearly as safe, but drops dates of birth.** It left 7 DOBs
  empty; 6 of those were flagged as low confidence, so review caught them. Its one slip was
  "Aetna" for "Aetna Better Health" (a different plan).
- **The traps held up:** no config confused the parent with the child, the recipient with
  the referring doctor, or the fax date with the DOB. None of them auto-filled the
  illegible DOB.

## Configs

`configs.json` defines what gets compared. Default: `baseline` vs `careful` prompt on Claude
Opus 5.5, plus the `careful` prompt on Claude Haiku 5.5. Prompts are in
`fax_extractor/extract.py`. Prices used for cost are in `PRICING` in the same file.

## Layout

```
data/make_dataset.py   faxes + answer key (regenerate with: python data/make_dataset.py)
fax_extractor/extract.py   prompts, JSON schema, API call, review flag
fax_extractor/score.py     field matching, precision/recall, failure reasons
fax_extractor/report.py    HTML report
fax_extractor/run.py       CLI
tests/                     scorer tests (pytest)
```
