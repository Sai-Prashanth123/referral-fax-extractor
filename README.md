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

## Results (2026-12-03, run through Claude Code)

Two fax sets: **24 tuning faxes** (prompts were changed by looking at these) and **12 held-out
faxes** (`data/heldout/`, written before any tuning and never used to change a prompt). The
held-out numbers are the ones to trust.

### Held-out faxes (12 × 6 fields)

| config | precision | recall | sent to review | correct values sent to review | est. cost | model time / fax |
|---|---|---|---|---|---|---|
| opus-careful | 100% | 86% | 15% | 11 | $0.29 | 4.2s |
| **opus-calibrated** | **100%** | **100%** | 1% | 1 | $0.32 | 3.6s |
| haiku-careful | 100% | 77% | 24% | 13 | $0.009 | 3.4s |
| **haiku-calibrated** | **100%** | **100%** | 1% | 1 | **$0.010** | **3.2s** |

### Tuning faxes (24 × 6 fields)

| config | precision | recall | sent to review | wrong values auto-filled | est. cost | model time / fax |
|---|---|---|---|---|---|---|
| opus-baseline | 89% | 86% | 17% | 13 | $0.48 | 4.1s |
| opus-careful | 100% | 81% | 18% | 0 | $0.58 | 4.1s |
| **opus-calibrated** | **100%** | **97%** | 3% | **0** | $0.65 | 3.9s |
| haiku-careful | 99% | 80% | 19% | 1 | $0.017 | 3.3s |
| haiku-calibrated | 99% | 96% | 5% | 1 | $0.020 | 3.3s |

Full reports with every failure: [`results/report.html`](results/report.html) and
[`results/heldout/report.html`](results/heldout/report.html) (download and open in a browser).
This is one run per config on a small set, so treat differences of a point or two as noise.

### What changed, and why

1. **baseline → careful: fix formats.** The baseline prompt's errors were almost all format:
   dates as `07/14/1958`, urgency as free text, with high confidence. Spelling out ISO dates and
   a routine / urgent / stat enum removed every confidently wrong value.
2. **careful → calibrated: fix confidence.** The careful prompt was right but timid. It sent
   25 correct values to review on the tuning set, mostly where it had cleaned something up
   (OCR swaps, "UHC" → "UnitedHealthcare", reordering "LAST, FIRST"). Its "leave the DOB empty
   if any digit is ambiguous" rule also made Haiku drop dates like `l0/3l/1969`. The calibrated
   prompt says confidence is about whether the *final value* is right, not how messy the fax
   is. It defines what medium and low are for, treats letters inside numbers as OCR swaps, and
   reads unlabeled slashed dates as US MM/DD/YYYY.
3. **One regression, caught and fixed.** The first calibrated draft told the model a condition
   marked "suspected or r/o" could be high confidence. Both models then auto-filled
   "suspected melanoma" for a fax that said "pigmented lesion, r/o melanoma". "Rule out" means
   it's *not* diagnosed. The prompt now says so explicitly.

### What still fails

- **Insurance product names** (tuning set): both models are unsure whether "Humana Gold Plus" or
  "Cigna Open Access" should be shortened to the payer, so they send it to review. That's
  harmless, but it's the main source of remaining review load.
- **Haiku dropped laterality once:** "knee osteoarthritis" for ICD M17.11 (right knee), with
  high confidence. That's its only auto-filled error.
- **Grader fix:** "new onset seizures" was first scored wrong against "seizure". The scorer now
  treats plurals as the same word (covered by a test).

## Configs

`configs.json` defines what gets compared: the `baseline`, `careful` and `calibrated` prompts
on Claude Opus 5.5, and `careful` and `calibrated` on Claude Haiku 5.5. Run the held-out set with
`--dataset heldout`; `--reuse` skips configs whose saved results match (and re-scores them). Prompts are in
`fax_extractor/extract.py`. Prices used for cost are in `PRICING` in the same file.

## Layout

```
data/make_dataset.py   24 tuning faxes + answer key
data/make_heldout.py   12 held-out faxes + answer key
fax_extractor/extract.py   prompts, JSON schema, API call, review flag
fax_extractor/score.py     field matching, precision/recall, failure reasons
fax_extractor/report.py    HTML report
fax_extractor/run.py       CLI
tests/                     scorer tests (pytest)
```
