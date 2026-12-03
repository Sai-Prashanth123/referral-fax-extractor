# Referral Fax Extractor

Turns messy, faxed medical referrals into clean structured data using an LLM, and measures
how well it does it.

For each fax it pulls out six fields: **patient name, date of birth, referring provider,
diagnosis, urgency, and insurance**. If the model isn't sure about a field, that field is
marked **"needs human review"** instead of being filled in automatically.

An evaluation suite scores every field against an answer key, shows each failure next to
the original fax, and compares prompts and models on accuracy, cost, and speed.

> All faxes in this repo are synthetic. Every patient, provider, and ID number is made up.

---

## Results at a glance

Measured on **12 held-out faxes**, which were written before any prompt tuning and never
used to change a prompt:

| Setup | Precision | Recall | Sent to human review | Cost per fax |
|---|---|---|---|---|
| Claude Opus 5.5, first prompt | 100% | 86% | 15% | $0.024 |
| **Claude Opus 5.5, tuned prompt** | **100%** | **100%** | 1% | $0.027 |
| Claude Haiku 5.5, first prompt | 100% | 77% | 24% | $0.0007 |
| **Claude Haiku 5.5, tuned prompt** | **100%** | **100%** | 1% | **$0.0008** |

- **Precision:** of the values filled in automatically, how many were correct. This is the safety number.
- **Recall:** of the values actually in the fax, how many were filled in correctly. This is the "work saved" number.

With the tuned prompt, the small, cheap model matches the large one on this set, at about
1/30 of the cost. It's a small sample (one run each, 72 fields), so these numbers show the
approach works, not that it never fails.

---

## How it works

```
fax text  ──►  LLM (structured JSON output)  ──►  value + confidence + quoted evidence per field
                                                         │
                                  high confidence ◄──────┴──────► medium / low
                                  filled in automatically         sent to a person
```

1. **Extract:** the model returns all six fields as JSON that must match a fixed schema. Each
   field includes a confidence level and the exact fax text it came from.
2. **Route:** fields with high confidence are accepted; anything else goes to human review.
3. **Score:** each field is compared with the answer key, allowing for spelling variants
   ("UHC" and "UnitedHealthcare" both count).
4. **Report:** a single HTML page with the comparison table, per-field precision and recall,
   and every failed example alongside its fax.

## What makes the faxes hard

Each test fax is built around a real-world trap:

- OCR errors such as `Kev1n` and `11/O3/1972`
- names written `LAST, FIRST`
- the fax's sent date printed next to the date of birth
- European (`23.11.1983`) and Spanish day/month order
- a parent's name next to the child patient's
- "To: Dr. X" (recipient) vs "From: Dr. Y" (referring doctor)
- a printed "Routine" checkbox overridden by a handwritten "URGENT"
- a "ROUTINE" header with "please see ASAP" in the body
- a diagnosis given only as an ICD-10 code
- an unreadable date of birth, and a nearly empty fax

---

## How the prompt was improved

Three prompts were tested in turn. Each change came from reading the failures on 24 tuning
faxes; the final prompt was then checked on the 12 held-out faxes.

| Step | Problem found | Fix |
|---|---|---|
| **1. Baseline** | Values were read correctly but in the wrong format (`07/14/1958`, "STAT - same-day visit"), and filled in with high confidence. | Spell out exact formats: ISO dates, urgency must be routine / urgent / stat. |
| **2. Careful** | No wrong values, but too cautious: 25 correct values were sent to review because the model had cleaned them up (fixed OCR, expanded "UHC"). Haiku also dropped dates with OCR errors in them. | Make confidence mean "is the final value right?", not "was the fax messy?". Treat letters inside numbers as OCR errors. |
| **3. Calibrated** | The first draft let "r/o melanoma" become the diagnosis. "Rule out" means it has *not* been diagnosed. | State explicitly that "r/o X" is never the diagnosis. |

Remaining weak spots: insurance product names (e.g. "Humana Gold Plus") still go to review
sometimes, and Haiku once dropped "right" from "right knee osteoarthritis".

Full numbers for all five setups on both fax sets are in [`results/`](results/).
Open [`results/heldout/report.html`](results/heldout/report.html) in a browser to see every
failed example.

---

## Running it

Requirements: Python 3.10+, and **either** [Claude Code](https://claude.com/claude-code)
installed and signed in, **or** an Anthropic API key.

```bash
pip install -r requirements.txt

python -m fax_extractor.run                       # 24 tuning faxes, all setups
python -m fax_extractor.run --dataset heldout     # 12 held-out faxes
python -m fax_extractor.run --configs haiku-calibrated
python -m fax_extractor.run --mock                # no model at all: tests the pipeline
```

The report is written to `results/report.html`.

**Choosing how to reach the model** (the `backend` setting in `configs.json`):

- `claude-cli`: runs through the local Claude Code app. No API key needed.
- `api`: calls the Anthropic API directly with `ANTHROPIC_API_KEY`. This is what you'd use in
  production. Add `--backend api` to switch every setup.

Other options: `--reuse` skips setups that already have saved results (and re-scores them),
and `--limit N` runs only the first N faxes.

---

## Project layout

```
configs.json                setups to compare (model, prompt, backend)
data/
  faxes/, gold.json         24 tuning faxes + answer key
  heldout/, gold_heldout.json  12 held-out faxes + answer key
  make_dataset.py, make_heldout.py  scripts that generate the faxes
fax_extractor/
  extract.py                prompts, JSON schema, model calls, review flag
  score.py                  answer matching, precision/recall, failure reasons
  report.py                 HTML report
  run.py                    command-line entry point
results/                    saved results and HTML reports
tests/                      scorer tests (run with: pytest)
```
