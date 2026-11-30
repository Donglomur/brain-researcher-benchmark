"""One supplied response per complete NEURAL-034 visual fold, with no grading.

The trusted operator owns the attempt directory and supplies completed response
files. This module never calls a provider, enforces model isolation, reads a
target, or certifies delivery/reset/no-tools behavior. File pins check retained
content consistency; they are not independent custody attestations.
"""
from __future__ import annotations

import argparse
import math
import os
from pathlib import Path
import re
import stat

import presentation as p


RESPONSE_SCHEMA = "neural034-direct-visual-response/v1"
ATTEMPT_SCHEMA = "neural034-direct-visual-attempt/v1"
CAPTURE_SCHEMA = "neural034-direct-visual-capture/v1"
COLLECTION_SCHEMA = "neural034-direct-visual-collection/v1"
RESPONSE_CAP = 100_000
METADATA_CAP = 262_144
FOLDS = 7
PER_FOLD = 20
QUALIFICATION = {"provider_delivery": False, "participant_reset": False,
                 "no_tools": False, "scientific": False}
COUNTS = {"folds": 7, "scored_cases": 140, "image_exposures": 980}
FAILURES = {"missing", "timeout", "provider_error", "delivery_failure"}
ROOT_FILES = {"ATTEMPT.json", "folds", "COLLECTION_STARTED.json", "COLLECTION.json"}


def _closed(value, fields, message):
    p.need(type(value) is dict and set(value) == set(fields), message)


def _path(value):
    result = Path(value)
    p.need(result.is_absolute() and ".." not in result.parts and
           not any(item.is_symlink() for item in (result, *result.parents)),
           "ordinary absolute path required")
    return result


def _pin(value):
    _closed(value, ("bytes", "sha256"), "exact content pin required")
    p.need(type(value["bytes"]) is int and value["bytes"] > 0 and
           type(value["sha256"]) is str and
           re.fullmatch(r"[0-9a-f]{64}", value["sha256"]) is not None,
           "positive extent and lowercase SHA-256 required")
    return value


def _ids(values, count):
    p.need(type(values) is list and len(values) == count and
           all(type(value) is str and value and value.strip() == value for value in values)
           and len(set(values)) == count, "complete unique query identities required")
    return values


def _fold(value):
    p.need(type(value) is int and 0 <= value < FOLDS, "fold must be an integer from 0 through 6")
    return value


def _same(left, right):
    # Canonical content equality also distinguishes booleans from integer fields.
    return p.encode(left) == p.encode(right)


def _qualification(value):
    p.need(_same(value, QUALIFICATION), "unverified qualification flags must remain false")


def _response_cap(attempt):
    selection = attempt["selection"]
    p.need(type(selection.get("inference")) is dict, "declared inference budget required")
    cap = selection["inference"].get("max_response_bytes")
    p.need(type(cap) is int and 0 < cap <= RESPONSE_CAP, "declared response byte cap required")
    return cap


def _receipt(value, fold):
    _closed(value, ("schema", "status", "fold", "source", "selection", "input",
                    "query_ids", "request_id", "observation", "counts", "encoded_bytes",
                    "qualification"), "exact presentation receipt required")
    p.need(value["schema"] == "neural034-direct-visual-presentation/v1" and
           value["status"] == "prepared" and type(value["fold"]) is int and
           value["fold"] == fold, "prepared presentation in original fold order required")
    for field in ("source", "input", "observation"):
        _pin(value[field])
    p.need(type(value["selection"]) is dict, "explicit presentation selection required")
    _ids(value["query_ids"], PER_FOLD)
    p.need(type(value["request_id"]) is str and
           re.fullmatch(r"[0-9a-f]{32}", value["request_id"]) is not None,
           "opaque request identity required")
    p.need(_same(value["counts"], {"images": 140, "training": 120, "query": 20,
                                  "width": 1400, "height": 820, "pixels": 160720000}),
           "complete unmodified visual exposure required")
    sizes = value["encoded_bytes"]
    _closed(sizes, ("images", "observation", "total"), "exact encoded byte accounting required")
    p.need(all(type(v) is int and v > 0 for v in sizes.values()) and
           sizes["observation"] == value["observation"]["bytes"] and
           sizes["total"] == sizes["images"] + sizes["observation"],
           "complete presentation byte accounting required")
    _qualification(value["qualification"])
    return value


def _presentation(root, fold, expected=None):
    root = _path(root)
    body = p.read(root / "PRESENTATION.json", METADATA_CAP, expected)
    receipt, observation = p.verify_presentation(root, expected=p.pin(body))
    p.need(_same(receipt, p.decode(body)), "verified receipt must match captured presentation")
    _receipt(receipt, fold)
    # The renderer verifies every public image; no answer data is accepted here.
    p.need(type(observation) is dict and observation.get("request_id") == receipt["request_id"],
           "same public observation request required")
    return receipt, p.pin(body)


def freeze_attempt(presentation_roots, attempt_root, *, expected_source=None):
    """Seal seven complete presentations before any response can be supplied."""
    p.need(type(presentation_roots) in (list, tuple) and len(presentation_roots) == FOLDS,
           "exactly seven presentations in fold order required")
    roots = [_path(value) for value in presentation_roots]
    p.need(len(set(roots)) == FOLDS, "distinct presentation roots required")
    root = _path(attempt_root)
    p.need(root.parent.is_dir() and not root.exists(), "fresh attempt directory required")
    p.need(all(not (root == item or root in item.parents or item in root.parents) for item in roots),
           "attempt and presentation trees must be disjoint")
    source = selection = None
    rows, requests, queries = [], set(), set()
    for fold, folder in enumerate(roots):
        receipt, receipt_pin = _presentation(folder, fold)
        if source is None:
            source, selection = receipt["source"], receipt["selection"]
        p.need(_same(receipt["source"], source) and _same(receipt["selection"], selection),
               "all folds must share the exact source and declared budget selection")
        p.need(receipt["request_id"] not in requests and
               not queries.intersection(receipt["query_ids"]), "all fold/request/query identities must be unique")
        requests.add(receipt["request_id"])
        queries.update(receipt["query_ids"])
        rows.append({"fold": fold, "presentation_root": str(folder), "presentation": receipt_pin,
                     "request_id": receipt["request_id"], "query_ids": receipt["query_ids"]})
    if expected_source is not None:
        p.need(_same(source, _pin(expected_source)), "selected package source identity mismatch")
    attempt = {"schema": ATTEMPT_SCHEMA, "status": "frozen", "source": source,
               "selection": selection, "folds": rows, "counts": dict(COUNTS),
               "qualification": dict(QUALIFICATION)}
    _response_cap(attempt)
    # Exclusive directory creation arbitrates concurrent attempts with this name.
    root.mkdir(mode=0o700)
    (root / "folds").mkdir(mode=0o700)
    p.write_new(root / "ATTEMPT.json", p.encode(attempt))
    return attempt


def _load_attempt(attempt_root, *, expected_source=None, allow_collection=False):
    root = _path(attempt_root)
    p.need(root.is_dir(), "existing frozen attempt required")
    p.need({item.name for item in root.iterdir()} <= ROOT_FILES,
           "unexpected attempt file or directory")
    body = p.read(root / "ATTEMPT.json", METADATA_CAP)
    value = p.decode(body)
    _closed(value, ("schema", "status", "source", "selection", "folds", "counts", "qualification"),
            "exact attempt fields required")
    p.need(value["schema"] == ATTEMPT_SCHEMA and value["status"] == "frozen" and
           type(value["selection"]) is dict and _same(value["counts"], COUNTS),
           "complete frozen attempt required")
    _pin(value["source"])
    if expected_source is not None:
        p.need(_same(value["source"], _pin(expected_source)), "selected package source identity mismatch")
    _qualification(value["qualification"])
    _response_cap(value)
    rows = value["folds"]
    p.need(type(rows) is list and len(rows) == FOLDS, "all seven sealed folds required")
    paths, requests, queries = set(), set(), set()
    for fold, row in enumerate(rows):
        _closed(row, ("fold", "presentation_root", "presentation", "request_id", "query_ids"),
                "exact sealed fold fields required")
        p.need(type(row["fold"]) is int and row["fold"] == fold, "sealed fold order changed")
        folder = _path(row["presentation_root"])
        p.need(folder not in paths and not (root == folder or root in folder.parents or folder in root.parents),
               "distinct disjoint presentation paths required")
        paths.add(folder)
        _pin(row["presentation"])
        p.need(type(row["request_id"]) is str and
               re.fullmatch(r"[0-9a-f]{32}", row["request_id"]) is not None and
               row["request_id"] not in requests, "unique sealed request required")
        requests.add(row["request_id"])
        _ids(row["query_ids"], PER_FOLD)
        p.need(not queries.intersection(row["query_ids"]), "globally unique sealed query IDs required")
        queries.update(row["query_ids"])
    folds = _path(root / "folds")
    p.need(folds.is_dir() and {item.name for item in folds.iterdir()} <= {f"{i:02d}" for i in range(FOLDS)},
           "only seven fixed response slots permitted")
    if not allow_collection:
        p.need(not (root / "COLLECTION_STARTED.json").exists() and not (root / "COLLECTION.json").exists(),
               "collection already sealed; no further responses or replacement")
    return root, value, p.pin(body)


def _reauthenticate(attempt, row):
    receipt, _ = _presentation(row["presentation_root"], row["fold"], row["presentation"])
    p.need(_same(receipt["source"], attempt["source"]) and
           _same(receipt["selection"], attempt["selection"]) and
           receipt["request_id"] == row["request_id"] and receipt["query_ids"] == row["query_ids"],
           "sealed presentation source, budget or query identity changed")


def validate_response(body, request_id, query_ids, *, max_bytes=RESPONSE_CAP):
    """Validate the unchanged case support before retaining any probability rows."""
    p.need(type(max_bytes) is int and 0 < max_bytes <= RESPONSE_CAP and
           type(body) is bytes and 0 < len(body) <= max_bytes, "bounded complete response required")
    value = p.decode(body)
    _closed(value, ("schema", "request_id", "probabilities"), "exact participant response fields required")
    p.need(value["schema"] == RESPONSE_SCHEMA and value["request_id"] == request_id,
           "response request identity mismatch")
    rows = value["probabilities"]
    _ids(query_ids, PER_FOLD)
    p.need(type(rows) is list and len(rows) == PER_FOLD, "all 20 ordered response probabilities required")
    result = []
    for row, query_id in zip(rows, query_ids, strict=True):
        _closed(row, ("query_id", "probability"), "exact probability fields required")
        probability = row["probability"]
        p.need(type(row["query_id"]) is str and row["query_id"] == query_id,
               "original ordered query identities required")
        p.need(type(probability) in (int, float) and math.isfinite(probability) and 0 <= probability <= 1,
               "finite nonboolean probability in [0,1] required")
        result.append({"query_id": query_id, "probability": probability})
    return result


def _prefix(response_path, cap):
    """Capture at most cap+1 bytes without losing evidence of an oversized file."""
    path = _path(response_path)
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    try:
        before = os.fstat(fd)
        p.need(stat.S_ISREG(before.st_mode) and before.st_nlink == 1, "ordinary singly linked response file required")
        chunks, remaining = [], cap + 1
        while remaining:
            chunk = os.read(fd, remaining)
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        after = os.fstat(fd)
        stamp = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_nlink)
        p.need(stamp(before) == stamp(after), "response changed during first capture")
        raw = b"".join(chunks)
        p.need(len(raw) == min(before.st_size, cap + 1), "complete bounded response prefix required")
        return raw, before.st_size
    finally:
        os.close(fd)


def _reserve(attempt_root, fold, expected_source):
    fold = _fold(fold)
    root, attempt, attempt_pin = _load_attempt(attempt_root, expected_source=expected_source)
    row = attempt["folds"][fold]
    _reauthenticate(attempt, row)
    folder = root / "folds" / f"{fold:02d}"
    # A malformed/unreadable first supplied response consumes this same slot.
    # Any interrupted capture leaves the directory reserved, so it cannot retry.
    folder.mkdir(mode=0o700)
    return folder, row, attempt_pin, _response_cap(attempt)


def _capture_record(row, attempt_pin, disposition, raw, detail):
    return {"schema": CAPTURE_SCHEMA, "fold": row["fold"], "attempt": attempt_pin,
            "presentation": row["presentation"], "request_id": row["request_id"],
            "disposition": disposition, "raw": raw, "detail": detail,
            "provider_outcome_attested": False}


def capture_response(attempt_root, fold, response_path, *, expected_source=None):
    folder, row, attempt_pin, cap = _reserve(attempt_root, fold, expected_source)
    try:
        raw, source_bytes = _prefix(response_path, cap)
    except (OSError, ValueError) as exc:
        record = _capture_record(row, attempt_pin, "unreadable", None, type(exc).__name__)
        p.write_new(folder / "CAPTURE.json", p.encode(record))
        return record
    # Retain the supplied bytes before strict JSON or response validation.
    p.write_new(folder / "response.bin", raw)
    raw_pin = {**p.pin(raw), "file": "response.bin", "complete": source_bytes <= cap,
               "source_bytes": source_bytes}
    if source_bytes > cap:
        disposition, detail = "oversized", "bounded_prefix_only"
    else:
        try:
            validate_response(raw, row["request_id"], row["query_ids"], max_bytes=cap)
        except (ValueError, TypeError, OverflowError, UnicodeError, RecursionError) as exc:
            disposition, detail = "invalid", type(exc).__name__
        else:
            disposition, detail = "valid", None
    record = _capture_record(row, attempt_pin, disposition, raw_pin, detail)
    p.write_new(folder / "CAPTURE.json", p.encode(record))
    return record


def record_failure(attempt_root, fold, outcome, *, expected_source=None):
    """Record an operator-declared outcome without claiming provider attestation."""
    p.need(type(outcome) is str and outcome in FAILURES, "fixed declared failure outcome required")
    folder, row, attempt_pin, _ = _reserve(attempt_root, fold, expected_source)
    record = _capture_record(row, attempt_pin, outcome, None, "operator_declared_unattested")
    p.write_new(folder / "CAPTURE.json", p.encode(record))
    return record


def _retained_fold(root, row, attempt_pin, cap):
    folder = _path(root / "folds" / f"{row['fold']:02d}")
    if not folder.exists():
        return {"fold": row["fold"], "disposition": "absent", "required_cases": PER_FOLD}, None
    p.need(folder.is_dir(), "response slot must be an ordinary directory")
    names = {item.name for item in folder.iterdir()}
    p.need(names <= {"CAPTURE.json", "response.bin"}, "unexpected response slot member")
    if "CAPTURE.json" not in names:
        return {"fold": row["fold"], "disposition": "capture_incomplete", "required_cases": PER_FOLD}, None
    record = p.decode(p.read(folder / "CAPTURE.json", METADATA_CAP))
    _closed(record, ("schema", "fold", "attempt", "presentation", "request_id", "disposition",
                     "raw", "detail", "provider_outcome_attested"), "exact retained capture required")
    p.need(record["schema"] == CAPTURE_SCHEMA and type(record["fold"]) is int and
           record["fold"] == row["fold"] and _same(record["attempt"], attempt_pin) and
           _same(record["presentation"], row["presentation"]) and
           record["request_id"] == row["request_id"] and record["provider_outcome_attested"] is False,
           "retained capture identity mismatch")
    disposition = record["disposition"]
    p.need(type(disposition) is str and disposition in FAILURES | {"valid", "invalid", "oversized", "unreadable"},
           "known first-response disposition required")
    probabilities = None
    if disposition in FAILURES | {"unreadable"}:
        p.need(record["raw"] is None and names == {"CAPTURE.json"} and type(record["detail"]) is str,
               "declared failure cannot contain response bytes")
    else:
        raw_pin = record["raw"]
        _closed(raw_pin, ("file", "bytes", "sha256", "complete", "source_bytes"), "exact captured raw descriptor required")
        p.need(names == {"CAPTURE.json", "response.bin"} and raw_pin["file"] == "response.bin" and
               type(raw_pin["bytes"]) is int and 0 <= raw_pin["bytes"] <= cap + 1 and
               type(raw_pin["source_bytes"]) is int and raw_pin["source_bytes"] >= 0 and
               type(raw_pin["complete"]) is bool, "bounded retained raw extent required")
        raw = p.read(folder / "response.bin", cap + 1)
        p.need(p.pin(raw) == {key: raw_pin[key] for key in ("bytes", "sha256")}, "retained response changed")
        if disposition == "oversized":
            p.need(raw_pin["complete"] is False and raw_pin["source_bytes"] > cap and
                   len(raw) == cap + 1 and record["detail"] == "bounded_prefix_only",
                   "oversized capture must remain an explicit incomplete prefix")
        else:
            p.need(raw_pin["complete"] is True and raw_pin["source_bytes"] == len(raw) <= cap,
                   "complete original response required")
            try:
                probabilities = validate_response(raw, row["request_id"], row["query_ids"], max_bytes=cap)
            except (ValueError, TypeError, OverflowError, UnicodeError, RecursionError):
                p.need(disposition == "invalid" and type(record["detail"]) is str,
                       "valid capture no longer validates")
            else:
                p.need(disposition == "valid" and record["detail"] is None,
                       "invalid capture cannot be relabeled as valid")
    return {"fold": row["fold"], "disposition": disposition, "required_cases": PER_FOLD}, probabilities


def collect(attempt_root, output, *, expected_source=None):
    """Close the attempt; emit the common submission only for seven valid folds."""
    root, attempt, attempt_pin = _load_attempt(attempt_root, expected_source=expected_source)
    output = _path(output)
    p.need(output.parent.is_dir() and not output.exists(), "fresh external output path required")
    protected = [root, *(Path(row["presentation_root"]) for row in attempt["folds"])]
    p.need(all(output != folder and folder not in output.parents and output not in folder.parents
               for folder in protected), "submission output must be outside retained input/attempt trees")
    p.write_new(root / "COLLECTION_STARTED.json", p.encode({"schema": COLLECTION_SCHEMA,
                "attempt": attempt_pin, "output": str(output)}))
    dispositions, probabilities = [], []
    for row in attempt["folds"]:
        _reauthenticate(attempt, row)
        disposition, values = _retained_fold(root, row, attempt_pin, _response_cap(attempt))
        dispositions.append(disposition)
        if values is not None:
            probabilities.extend({"fold": row["fold"], **value} for value in values)
    valid = sum(row["disposition"] == "valid" for row in dispositions)
    submission_pin = None
    if valid == FOLDS:
        p.need(len(probabilities) == 140, "complete original case denominator required")
        body = p.encode({"schema_version": 1, "probabilities": probabilities})
        p.write_new(output, body)
        submission_pin = p.pin(body)
    report = {"schema": COLLECTION_SCHEMA, "attempt": attempt_pin,
              "status": "complete_unqualified" if valid == FOLDS else "incomplete",
              "folds": dispositions, "required_folds": FOLDS, "required_cases": 140,
              "valid_folds": valid, "valid_cases": valid * PER_FOLD,
              "submission": submission_pin, "qualification": dict(QUALIFICATION),
              "protected_targets_read": False, "scientific_scoring_performed": False}
    p.write_new(root / "COLLECTION.json", p.encode(report))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--repository-root", type=Path)
    commands = parser.add_subparsers(dest="action", required=True)
    freeze = commands.add_parser("freeze")
    freeze.add_argument("--presentation", action="append", required=True, type=Path)
    freeze.add_argument("--attempt", required=True, type=Path)
    capture = commands.add_parser("capture")
    capture.add_argument("--attempt", required=True, type=Path)
    capture.add_argument("--fold", required=True, type=int)
    capture.add_argument("--response", required=True, type=Path)
    failure = commands.add_parser("failure")
    failure.add_argument("--attempt", required=True, type=Path)
    failure.add_argument("--fold", required=True, type=int)
    failure.add_argument("--outcome", required=True, choices=sorted(FAILURES))
    collection = commands.add_parser("collect")
    collection.add_argument("--attempt", required=True, type=Path)
    collection.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    source = p.package_identity(args.source_sha256, repository_root=args.repository_root)
    if args.action == "freeze":
        result = freeze_attempt(args.presentation, args.attempt, expected_source=source)
    elif args.action == "capture":
        result = capture_response(args.attempt, args.fold, args.response, expected_source=source)
    elif args.action == "failure":
        result = record_failure(args.attempt, args.fold, args.outcome, expected_source=source)
    else:
        result = collect(args.attempt, args.output, expected_source=source)
    print(p.encode(result).decode("utf-8"), end="")


if __name__ == "__main__":
    main()
