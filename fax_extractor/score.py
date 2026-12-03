"""Field matching and precision/recall scoring.

Definitions, per field:
  accepted  = the model returned a value AND did not flag it for review
              (this is what would flow into the EHR without a human looking)
  TP        = accepted and matches gold
  FP        = accepted but gold is empty, or value is wrong
  FN        = gold has a value, but it was not accepted correctly
              (missed, wrong, or parked in review)
  precision = TP / (TP + FP)   -> "when it auto-fills, is it right?"
  recall    = TP / (TP + FN)   -> "how much of the real data gets auto-filled?"
Review is scored separately: how many wrong values it caught, and how many correct
values it sent to a human for nothing.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .extract import FIELDS

_TITLES = {"dr", "md", "do", "np", "pa", "pac", "c", "med", "mr", "mrs", "ms", "rn"}
_STOP = {"with", "w", "and", "of", "the", "left", "new", "onset", "suspected", "r", "o",
         "uncontrolled", "acute", "primary", "seropositive", "plan", "ppo", "hmo", "pos",
         "ii", "choice", "plus", "gold", "open", "access", "global", "part", "b", "for", "life",
         "advantage"}


def _tokens(s: str) -> set[str]:
    s = s.lower().replace("'s", "").replace("-", " ")
    return {t for t in re.findall(r"[a-z0-9.]+", s) if t.strip(".")} - {""}


def _singular(t: str) -> str:
    return t[:-1] if len(t) > 3 and t.endswith("s") and not t.endswith("ss") else t


def _clean(tokens: set[str], drop: set[str]) -> set[str]:
    return {_singular(t.strip(".")) for t in tokens if t.strip(".") not in drop}


def matches(field: str, pred: str | None, gold) -> bool:
    if pred is None or gold is None:
        return False
    golds = gold if isinstance(gold, list) else [gold]
    for g in golds:
        if field in ("dob", "urgency"):
            if pred.strip().lower() == g.lower():
                return True
            continue
        drop = _TITLES if field in ("referring_provider", "patient_name") else _STOP
        g_t, p_t = _clean(_tokens(g), drop), _clean(_tokens(pred), drop)
        if g_t and g_t <= p_t:  # every meaningful gold word appears in the prediction
            return True
    return False


def first_gold(gold):
    return gold[0] if isinstance(gold, list) else gold


@dataclass
class FieldOutcome:
    fax_id: str
    field: str
    gold: object
    pred: str | None
    confidence: str
    evidence: str
    needs_review: bool
    correct: bool       # raw value correct (ignoring review flag)
    outcome: str        # TP / FP / FN / TN


def classify(fax_id: str, field: str, gold, item: dict | None) -> FieldOutcome:
    item = item or {"value": None, "confidence": "low", "evidence": "", "needs_review": True}
    pred = item["value"]
    correct = matches(field, pred, gold) if gold is not None else pred is None
    accepted = pred is not None and not item["needs_review"]
    if accepted:
        outcome = "TP" if (gold is not None and correct) else "FP"
    else:
        outcome = "FN" if gold is not None else "TN"
    return FieldOutcome(fax_id, field, gold, pred, item["confidence"], item["evidence"],
                        item["needs_review"], correct, outcome)


def failure_reason(o: FieldOutcome) -> str | None:
    if o.outcome == "FP":
        return "Hallucinated: auto-filled a value the fax doesn't contain" if o.gold is None \
            else "Wrong value auto-filled (slipped past review)"
    if o.outcome == "FN":
        if o.needs_review and o.correct:
            return "Correct, but sent to review (lost recall)"
        if o.needs_review:
            return "Wrong, but caught by review"
        return "Missed: left empty though the fax has it"
    if o.outcome == "TN" and o.pred is not None:
        return "Value guessed for a missing field, caught by review"
    return None


def summarize(outcomes: list[FieldOutcome]) -> dict:
    per_field = {}
    for f in FIELDS + ["ALL"]:
        rows = [o for o in outcomes if f == "ALL" or o.field == f]
        tp = sum(o.outcome == "TP" for o in rows)
        fp = sum(o.outcome == "FP" for o in rows)
        fn = sum(o.outcome == "FN" for o in rows)
        flagged = [o for o in rows if o.needs_review]
        wrong = [o for o in rows if not o.correct]
        per_field[f] = {
            "tp": tp, "fp": fp, "fn": fn,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "raw_accuracy": sum(o.correct for o in rows) / len(rows) if rows else None,
            "review_rate": len(flagged) / len(rows) if rows else None,
            "review_caught": sum(1 for o in wrong if o.needs_review),
            "wrong_total": len(wrong),
            "review_wasted": sum(1 for o in flagged if o.correct),
        }
    return per_field
