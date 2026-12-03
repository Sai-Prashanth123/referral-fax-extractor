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

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...            # PowerShell: $env:ANTHROPIC_API_KEY="..."
python -m fax_extractor.run              # all configs in configs.json
python -m fax_extractor.run --configs opus-careful haiku-careful
```

Writes `results/<config>.json` and `results/report.html`.

No API key? `python -m fax_extractor.run --mock` runs the whole pipeline with a simulated
model (random perturbations of the answer key). The report is marked as simulated; its
numbers say nothing about any real model.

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
