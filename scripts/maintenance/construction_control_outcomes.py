"""Fail closed on the five native Actions construction-control step outcomes.

This validates execution outcomes; it does not assert scientific qualification.
The native Actions runner retains each control's original command and log stream.
"""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import re
import sys

CONTROL_IDS = (
    "helsinki-complete-support-controls",
    "vestibular-condition-controls",
    "laser-condition-packet-controls",
    "isttc-empirical-estimation-controls",
    "rep012-dependency-controls",
)
CONTROL_STEPS = tuple(f"control_{i}" for i in range(1, 6))
PREREQUISITES = ("checkout", "setup")
EXPECTED_PYTHON = (3, 11, 18)
MAX_INPUT_BYTES = 65536


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def parse_steps(raw):
    if len(raw.encode("utf-8")) > MAX_INPUT_BYTES:
        raise ValueError("step context exceeds byte limit")
    def reject_constant(value):
        raise ValueError(f"non-finite JSON constant: {value}")
    def finite_float(value):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("overflowing JSON number")
        return number
    value = json.loads(raw, object_pairs_hook=_unique_object,
                       parse_constant=reject_constant, parse_float=finite_float)
    if not isinstance(value, dict):
        raise ValueError("step context must be an object")
    return value


def evaluate(raw, *, source_sha, run_id, run_attempt, runtime):
    """Require every prerequisite and every original control to succeed."""
    errors = []
    try:
        steps = parse_steps(raw)
    except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
        errors.append(str(exc))
        steps = {}
    if not isinstance(source_sha, str) or not re.fullmatch(r"[0-9a-f]{40}", source_sha):
        errors.append("source SHA must be 40 lowercase hexadecimal characters")
    for label, value in (("run_id", run_id), ("run_attempt", run_attempt)):
        if not isinstance(value, str) or not re.fullmatch(r"[1-9][0-9]*", value):
            errors.append(f"{label} must be a positive decimal identifier")
    if tuple(runtime) != EXPECTED_PYTHON:
        errors.append("Python 3.11.18 is required")
    unknown = sorted(
        key for key in steps
        if key.startswith("control_") and key not in CONTROL_STEPS
    )
    if unknown:
        errors.append(f"unexpected control steps: {unknown}")

    def outcome(step_id, logical_id):
        entry = steps.get(step_id)
        if not isinstance(entry, dict):
            errors.append(f"{step_id}: missing or malformed step record")
            entry = {}
        raw_outcome = entry.get("outcome")
        conclusion = entry.get("conclusion")
        # Keep malformed values out of the bounded, serializable receipt.
        if not isinstance(raw_outcome, str):
            errors.append(f"{step_id}: outcome must be a string; got {type(raw_outcome).__name__}")
            raw_outcome = None
        if not isinstance(conclusion, str):
            errors.append(f"{step_id}: conclusion must be a string; got {type(conclusion).__name__}")
            conclusion = None
        # In Actions a continued failure can have conclusion=success.
        # Raw outcome must independently be success.
        accepted = raw_outcome == "success" and conclusion == "success"
        if not accepted:
            errors.append(f"{step_id}: raw outcome and conclusion must both be success")
        return {
            "step_id": step_id,
            "logical_id": logical_id,
            "outcome": raw_outcome,
            "conclusion": conclusion,
            "accepted": accepted,
        }

    prerequisites = [outcome(name, name) for name in PREREQUISITES]
    controls = [
        outcome(step_id, logical_id)
        for step_id, logical_id in zip(CONTROL_STEPS, CONTROL_IDS)
    ]
    return {
        "schema": "construction-control-outcomes/v1",
        "source_sha": source_sha,
        "run_id": run_id,
        "run_attempt": run_attempt,
        "python_version": list(runtime),
        "prerequisites": prerequisites,
        "controls": controls,
        "expected_controls": len(CONTROL_IDS),
        "all_controls_succeeded": not errors,
        "errors": errors,
        "scientific_qualification": False,
        "evidence_scope": "native Actions step outcomes; complete streams remain in the matching job logs",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args(argv)
    receipt = evaluate(
        os.environ.get("CONSTRUCTION_STEP_OUTCOMES", ""),
        source_sha=os.environ.get("GITHUB_SHA", ""),
        run_id=os.environ.get("GITHUB_RUN_ID", ""),
        run_attempt=os.environ.get("GITHUB_RUN_ATTEMPT", ""),
        runtime=sys.version_info[:3],
    )
    args.receipt.parent.mkdir(parents=True, exist_ok=True)
    # Repeated collection must not replace a prior receipt silently.
    with args.receipt.open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")
    print(json.dumps({
        "all_controls_succeeded": receipt["all_controls_succeeded"],
        "receipt": str(args.receipt),
        "errors": receipt["errors"],
    }, sort_keys=True))
    return 0 if receipt["all_controls_succeeded"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
