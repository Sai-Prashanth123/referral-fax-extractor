"""Run one or more extraction configs over the fax set, score them, and write the report.

    python -m fax_extractor.run                       # all configs in configs.json
    python -m fax_extractor.run --configs opus-careful haiku-careful
    python -m fax_extractor.run --mock                # no API key: simulated model, tests the pipeline
"""
from __future__ import annotations

import argparse
import json
import random
import statistics
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

from .extract import FIELDS, Extraction, extract, extract_via_claude_cli
from .report import write_report
from .score import classify, summarize

ROOT = Path(__file__).resolve().parent.parent


DATASETS = {
    "tune": ("faxes", "gold.json"),        # the 24 faxes prompts are tuned against
    "heldout": ("heldout", "gold_heldout.json"),  # 12 faxes never looked at while tuning
}


def load_dataset(name: str = "tune"):
    folder, gold_file = DATASETS[name]
    gold = json.loads((ROOT / "data" / gold_file).read_text(encoding="utf-8"))
    faxes = {fid: (ROOT / "data" / folder / f"{fid}.txt").read_text(encoding="utf-8") for fid in gold}
    return faxes, gold


def mock_extract(fax_id: str, gold: dict, seed: str, error_rate: float) -> Extraction:
    """Stand-in for the model when no API key is set. Perturbs the gold answers at random so
    every report section has something in it. Its numbers mean nothing about any real model."""
    rng = random.Random(f"{seed}:{fax_id}")
    fields = {}
    for f in FIELDS:
        g = gold[f][0] if isinstance(gold[f], list) else gold[f]
        value, conf = g, "high"
        roll = rng.random()
        if roll < error_rate:
            value = (g or "guessed value") + " (garbled)" if rng.random() < 0.7 else None
            conf = rng.choice(["high", "medium", "low"])
        elif roll < error_rate * 1.6:
            conf = "medium"
        fields[f] = {"value": value, "confidence": conf, "evidence": "[mock]",
                     "needs_review": conf != "high"}
    return Extraction(fax_id, fields, 900, 250, rng.uniform(0.8, 3.0), 0.0)


def run_config(name: str, cfg: dict, faxes: dict, gold: dict, mock: bool, workers: int) -> dict:
    if mock:
        results = [mock_extract(fid, gold[fid], name, cfg.get("mock_error_rate", 0.15)) for fid in faxes]
    else:
        kw = dict(model=cfg["model"], prompt=cfg["prompt"], effort=cfg.get("effort", "low"),
                  review_threshold=cfg.get("review_threshold", "high"))
        if cfg.get("backend", "api") == "claude-cli":
            def one(fid):
                return extract_via_claude_cli(fid, faxes[fid], **kw)
        else:
            import anthropic
            client = anthropic.Anthropic()

            def one(fid):
                return extract(client, fid, faxes[fid], **kw)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(one, faxes))

    outcomes = []
    for r in results:
        for f in FIELDS:
            outcomes.append(classify(r.fax_id, f, gold[r.fax_id][f], r.fields.get(f)))

    ok = [r for r in results if not r.error]
    latencies = sorted(r.latency_s for r in ok) or [0.0]
    return {
        "name": name,
        "config": cfg,
        "mock": mock,
        "metrics": summarize(outcomes),
        "cost_usd": sum(r.cost_usd for r in results),
        "input_tokens": sum(r.input_tokens for r in results),
        "output_tokens": sum(r.output_tokens for r in results),
        "latency_mean_s": statistics.mean(latencies),
        "latency_p90_s": latencies[min(len(latencies) - 1, int(0.9 * len(latencies)))],
        "errors": [{"fax_id": r.fax_id, "error": r.error} for r in results if r.error],
        "outcomes": [asdict(o) for o in outcomes],
        "extractions": [asdict(r) for r in results],
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--configs", nargs="*", help="config names from configs.json (default: all)")
    ap.add_argument("--mock", action="store_true", help="simulated model, no API calls")
    ap.add_argument("--dataset", choices=["tune", "heldout"], default="tune")
    ap.add_argument("--limit", type=int, help="only the first N faxes")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--reuse", action="store_true",
                    help="reuse results/<config>.json when it exists for the same config and faxes")
    ap.add_argument("--backend", choices=["api", "claude-cli"], help="override every config's backend")
    ap.add_argument("--out", default=str(ROOT / "results"))
    args = ap.parse_args()

    all_cfgs = json.loads((ROOT / "configs.json").read_text(encoding="utf-8"))
    names = args.configs or list(all_cfgs)
    if args.backend:
        for n in names:
            all_cfgs[n]["backend"] = args.backend
    faxes, gold = load_dataset(args.dataset)
    if args.limit:
        faxes = dict(list(faxes.items())[: args.limit])
        gold = {k: gold[k] for k in faxes}

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    runs = []
    for name in names:
        prev = out / f"{name}.json"
        if args.reuse and prev.exists():
            old = json.loads(prev.read_text(encoding="utf-8"))
            if old["config"] == all_cfgs[name] and old["mock"] == args.mock and                     sorted(e["fax_id"] for e in old["extractions"]) == sorted(faxes):
                print(f"reusing {prev} (re-scored)")
                outcomes = [classify(e["fax_id"], f, gold[e["fax_id"]][f], e["fields"].get(f))
                            for e in old["extractions"] for f in FIELDS]
                old["metrics"] = summarize(outcomes)
                old["outcomes"] = [asdict(o) for o in outcomes]
                prev.write_text(json.dumps(old, indent=2, default=str), encoding="utf-8")
                runs.append(old)
                continue
        print(f"running {name} on {len(faxes)} faxes{' (MOCK)' if args.mock else ''}...", flush=True)
        run = run_config(name, all_cfgs[name], faxes, gold, args.mock, args.workers)
        (out / f"{name}.json").write_text(json.dumps(run, indent=2, default=str), encoding="utf-8")
        m = run["metrics"]["ALL"]
        p = f"{m['precision']:.0%}" if m["precision"] is not None else "-"
        r = f"{m['recall']:.0%}" if m["recall"] is not None else "-"
        print(f"  precision {p}  recall {r}  review {m['review_rate']:.0%}  "
              f"cost ${run['cost_usd']:.4f}  mean latency {run['latency_mean_s']:.1f}s  "
              f"errors {len(run['errors'])}", flush=True)
        runs.append(run)

    report = write_report(runs, faxes, out / "report.html")
    print(f"report: {report}")


if __name__ == "__main__":
    main()
