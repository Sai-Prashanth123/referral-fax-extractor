"""Scorer sanity checks: perfect answers score 100%, known traps are scored as failures."""
import json
from pathlib import Path

from fax_extractor.extract import FIELDS
from fax_extractor.score import classify, matches, summarize

GOLD = json.loads((Path(__file__).parent.parent / "data" / "gold.json").read_text())


def _item(value, conf="high"):
    return {"value": value, "confidence": conf, "evidence": "", "needs_review": conf != "high"}


def test_perfect_predictions_score_100():
    outcomes = []
    for fid, g in GOLD.items():
        for f in FIELDS:
            v = g[f][0] if isinstance(g[f], list) else g[f]
            outcomes.append(classify(fid, f, g[f], _item(v)))
    m = summarize(outcomes)["ALL"]
    assert m["precision"] == 1.0 and m["recall"] == 1.0 and m["fp"] == 0


def test_matching_rules():
    assert matches("referring_provider", "Dr. Alan Brooks, MD", "Alan Brooks")
    assert not matches("referring_provider", "Dr. Klein", "Susan Patel")
    assert matches("patient_name", "Wei Chen", "Wei Chen")
    assert matches("insurance", "Aetna Choice POS II", "Aetna")
    assert matches("insurance", "UHC", ["UnitedHealthcare", "UHC"])
    assert matches("diagnosis", "Type 2 diabetes mellitus with neuropathy", "type 2 diabetes")
    assert not matches("dob", "1990-10-02", "1990-02-10")
    assert matches("urgency", "Urgent", "urgent")
    assert matches("diagnosis", "new onset seizures", "seizure")
    assert matches("diagnosis", "kidney stones", "kidney stones")
    assert not matches("diagnosis", "suspected melanoma", "pigmented lesion")


def test_outcomes():
    # hallucinated value for a field the fax lacks, auto-filled -> FP
    assert classify("x", "dob", None, _item("1962-01-14")).outcome == "FP"
    # same guess but flagged -> not counted against precision
    assert classify("x", "dob", None, _item("1962-01-14", "low")).outcome == "TN"
    # correct value parked in review -> FN (recall cost)
    assert classify("x", "urgency", "urgent", _item("urgent", "medium")).outcome == "FN"
    # wrong value auto-filled -> FP
    assert classify("x", "referring_provider", "Jennifer Ross", _item("Steven Hall")).outcome == "FP"
