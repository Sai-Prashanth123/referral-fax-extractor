"""LLM extraction of referral fields, with per-field confidence and a human-review flag."""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

try:
    import anthropic
except ImportError:  # only needed for the "api" backend
    anthropic = None

FIELDS = ["patient_name", "dob", "referring_provider", "diagnosis", "urgency", "insurance"]

# USD per 1M tokens (input, output). Update if pricing changes.
PRICING = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}

PROMPTS = {
    # Deliberately minimal: what a first draft usually looks like.
    "baseline": """Extract these fields from the referral fax below: patient_name, dob,
referring_provider, diagnosis, urgency, insurance. Give each a confidence (high/medium/low).

<fax>
{fax}
</fax>""",
    # Spells out the traps the eval exposed.
    "careful": """You extract structured data from faxed medical referrals. The faxes are
OCR'd and messy: expect character swaps (0/O, 1/l), checkboxes, cover sheets, letters,
and non-English text. A wrong value that looks confident is worse than an empty one,
because empty or low-confidence fields go to a human reviewer.

Rules per field:
- patient_name: the patient, never a parent/guardian. Output "First Last" even if the fax
  writes "LAST, FIRST". Fix obvious OCR swaps (Kev1n -> Kevin).
- dob: ISO YYYY-MM-DD. Do not confuse it with the fax/sent date. Respect stated formats
  (dd.mm.yyyy, dia/mes/ano). Two-digit years are 19xx for adults. If any digit is
  illegible or ambiguous, leave value empty.
- referring_provider: the person who SENT the referral (From / Ref by / signature), not the
  recipient (To / Dear Dr. X). Name only, no titles or credentials. If only a clinic is
  named, leave empty.
- diagnosis: the main condition in plain words, short (e.g. "atrial fibrillation"). If only
  an ICD-10 code is given, give the condition name if you know it. Leave empty if the fax
  only points to attachments.
- urgency: exactly one of routine, urgent, stat. stat = same day / emergency; urgent =
  expedite, ASAP, within ~1-2 weeks, or marked urgent; routine = explicitly routine or next
  available. Notes or free text override a pre-printed header or checkbox. If nothing
  indicates urgency, leave empty.
- insurance: payer name only (e.g. "Aetna", "Medicare", "Self-pay"), no plan IDs.

Confidence: "high" only if the value is stated clearly and needs no guessing. Use "medium"
or "low" if you corrected OCR heavily, resolved a conflict, or inferred. For an empty value,
use "high" if the fax clearly lacks the field.
In evidence, quote the exact fax text you used (or "" if none).

<fax>
{fax}
</fax>""",
    # "careful" + calibrated confidence. Tuned on the 24 tuning faxes, judged on the held-out set.
    "calibrated": """You extract structured data from faxed medical referrals. The faxes are
OCR'd and messy: expect character swaps (0/O, 1/l), checkboxes, cover sheets, letters,
and non-English text. Every field you mark "high" is filed automatically; anything else goes
to a human reviewer. So a confident wrong value is costly, and so is sending a value you
are sure of to a human for nothing.

Rules per field:
- patient_name: the patient, never a parent/guardian. Output "First Last" even if the fax
  writes "LAST, FIRST". Fix OCR swaps (Kev1n -> Kevin).
- dob: ISO YYYY-MM-DD. Do not confuse it with the fax/sent date. Respect a stated format
  (dd.mm.yyyy, dia/mes/ano); with no stated format, slashed dates are US MM/DD/YYYY.
  Two-digit years are 19xx for adults. Letters inside a number are OCR swaps, not damage:
  O -> 0, l or I -> 1. Leave value empty only if a digit is actually missing or unreadable
  ("?", smudged, [illegible]).
- referring_provider: the person who SENT the referral (From / Ref by / signature), not the
  recipient (To / Dear Dr. X). Name only, no titles or credentials. If only a clinic is
  named, leave empty.
- diagnosis: the main condition in plain words, short (e.g. "atrial fibrillation"). If only
  an ICD-10 code is given, give the condition name if you know it. "r/o X" or "rule out X"
  means X has NOT been diagnosed: give the finding being worked up (e.g. "pigmented lesion,
  r/o melanoma" -> "pigmented lesion"), never X itself. Leave empty if the fax only points
  to attachments.
- urgency: exactly one of routine, urgent, stat. stat = same day / emergency; urgent =
  expedite, ASAP, within ~1-2 weeks, or marked urgent; routine = explicitly routine or next
  available. Notes or free text override a pre-printed header or checkbox. If nothing
  indicates urgency, leave empty.
- insurance: payer name only, no plan IDs. Expand abbreviations (UHC -> UnitedHealthcare,
  BCBS -> Blue Cross Blue Shield) but keep a named product that is its own plan
  (e.g. "Aetna Better Health", "Blue Shield of California"). If the fax says self-pay or
  no insurance, output "Self-pay"; if insurance is simply not mentioned, leave it empty.

Confidence is about whether your final value is correct, not about how messy the fax is.
- high: you would bet the value is right. This includes values you reformatted or
  normalized (dates to ISO, LAST, FIRST reordered, abbreviations expanded), OCR swaps with
  only one sensible reading, a condition the fax names as suspected, and conflicts
  the fax itself resolves (a note overriding a checkbox). For an empty value, high means the
  fax clearly lacks the field.
- medium: a careful human could reasonably pick a different value (two people who could
  each be the sender, a date whose day/month order is genuinely unclear, contradictory
  statements the fax does not resolve).
- low: you are guessing, or part of the value is unreadable.
Do not lower confidence just because the fax is noisy or the value needed cleanup.
In evidence, quote the exact fax text you used (or "" if none).

<fax>
{fax}
</fax>""",
}

_FIELD_SCHEMA = {
    "type": "object",
    "properties": {
        "value": {"type": "string", "description": "Extracted value, or empty string if absent/unreadable"},
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
        "evidence": {"type": "string"},
    },
    "required": ["value", "confidence", "evidence"],
    "additionalProperties": False,
}

SCHEMA = {
    "type": "object",
    "properties": {f: _FIELD_SCHEMA for f in FIELDS},
    "required": FIELDS,
    "additionalProperties": False,
}


@dataclass
class Extraction:
    fax_id: str
    fields: dict  # field -> {"value", "confidence", "evidence", "needs_review"}
    input_tokens: int = 0
    output_tokens: int = 0
    latency_s: float = 0.0
    cost_usd: float = 0.0
    error: str | None = None
    extra: dict = field(default_factory=dict)


def needs_review(confidence: str, value: str, review_threshold: str) -> bool:
    """A field goes to a human when the model isn't confident enough in a non-empty value,
    or isn't sure that an empty field is truly missing."""
    order = {"low": 0, "medium": 1, "high": 2}
    return order[confidence] < order[review_threshold]


def extract(client: anthropic.Anthropic, fax_id: str, fax_text: str, *, model: str,
            prompt: str, effort: str = "low", review_threshold: str = "high") -> Extraction:
    start = time.perf_counter()
    try:
        response = client.messages.create(
            model=model,
            max_tokens=16000,
            output_config={"effort": effort, "format": {"type": "json_schema", "schema": SCHEMA}},
            messages=[{"role": "user", "content": PROMPTS[prompt].format(fax=fax_text)}],
        )
    except anthropic.APIError as e:
        return Extraction(fax_id, {}, latency_s=time.perf_counter() - start, error=f"{type(e).__name__}: {e}")
    latency = time.perf_counter() - start

    usage = response.usage
    in_price, out_price = PRICING.get(model, (0.0, 0.0))
    cost = (usage.input_tokens * in_price + usage.output_tokens * out_price) / 1_000_000

    if response.stop_reason != "end_turn":
        return Extraction(fax_id, {}, usage.input_tokens, usage.output_tokens, latency, cost,
                          error=f"stop_reason={response.stop_reason}")

    text = next(b.text for b in response.content if b.type == "text")
    fields = _to_fields(json.loads(text), review_threshold)
    return Extraction(fax_id, fields, usage.input_tokens, usage.output_tokens, latency, cost)


def extract_via_claude_cli(fax_id: str, fax_text: str, *, model: str, prompt: str,
                           effort: str = "low", review_threshold: str = "high",
                           timeout_s: int = 300) -> Extraction:
    """Same extraction, but through the local Claude Code CLI (`claude -p`), which uses the
    signed-in Claude subscription instead of an API key. Plugins, MCP servers, settings and
    tools are switched off so the model sees only our prompt. Latency is the model/API time
    Claude Code reports, not process start-up; cost is Claude Code's list-price estimate."""
    cmd = [
        _claude_exe(), "-p", "--output-format", "json", "--model", model, "--effort", effort,
        "--no-session-persistence", "--tools", "", "--strict-mcp-config", "--setting-sources", "",
        "--disable-slash-commands",
        "--system-prompt", "You extract structured data from documents. Reply only with the requested JSON.",
        "--json-schema", json.dumps(SCHEMA),
    ]
    start = time.perf_counter()
    try:
        proc = subprocess.run(cmd, input=PROMPTS[prompt].format(fax=fax_text), capture_output=True,
                              text=True, encoding="utf-8", timeout=timeout_s, cwd=tempfile.gettempdir())
    except (subprocess.TimeoutExpired, FileNotFoundError) as e:
        return Extraction(fax_id, {}, latency_s=time.perf_counter() - start, error=f"{type(e).__name__}: {e}")
    wall = time.perf_counter() - start
    try:
        out = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return Extraction(fax_id, {}, latency_s=wall, error=f"exit {proc.returncode}: {(proc.stderr or proc.stdout)[:300]}")

    u = out.get("usage") or {}
    in_tok = u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0)
    ext = Extraction(fax_id, {}, in_tok, u.get("output_tokens", 0),
                     out.get("duration_api_ms", wall * 1000) / 1000, out.get("total_cost_usd", 0.0),
                     extra={"wall_s": wall})
    if out.get("is_error") or not out.get("structured_output"):
        ext.error = f"{out.get('subtype')}: {str(out.get('result'))[:300]}"
        return ext
    ext.fields = _to_fields(out["structured_output"], review_threshold)
    return ext


def _claude_exe() -> str:
    """On Windows, npm installs `claude` as a .cmd shim, which subprocess can't run directly
    and which would mangle the JSON-schema argument via cmd.exe. Use the real binary."""
    found = shutil.which("claude") or "claude"
    if found.lower().endswith(".cmd"):
        exe = Path(found).parent / "node_modules" / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe"
        if exe.exists():
            return str(exe)
    return found


def _to_fields(raw: dict, review_threshold: str) -> dict:
    fields = {}
    for f in FIELDS:
        item = raw[f]
        value = item["value"].strip()
        fields[f] = {
            "value": value or None,
            "confidence": item["confidence"],
            "evidence": item["evidence"],
            "needs_review": needs_review(item["confidence"], value, review_threshold),
        }
    return fields
