"""Generated response/collection controls; no images, models, targets or grading.

Presentation authentication is replaced only in the metadata fixture below.
Actual image/source authentication belongs to the separate presentation tests.
"""
from __future__ import annotations

from contextlib import contextmanager
import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import responses as r


SOURCE = {"bytes": 123, "sha256": "a" * 64}
SELECTION = {"mode": "direct_visual_combined_v1", "gain_units_per_division": 1.0,
             "capacity": {"max_images": 140, "max_width": 1400, "max_height": 820,
                          "max_encoded_bytes": 10_000_000},
             "inference": {"wall_seconds": 120, "max_output_tokens": 4000,
                           "max_response_bytes": 100_000}, "preparation_seconds": 120}


def response(fold, probability=0.5):
    return {"schema": r.RESPONSE_SCHEMA, "request_id": f"{fold + 1:032x}",
            "probabilities": [{"query_id": f"query-{fold}-{i:02d}", "probability": probability}
                              for i in range(20)]}


def receipt(fold):
    observation = {"request_id": f"{fold + 1:032x}", "images": []}
    obs_pin = r.p.pin(r.p.encode(observation))
    return {"schema": "neural034-direct-visual-presentation/v1", "status": "prepared", "fold": fold,
            "source": dict(SOURCE), "selection": copy.deepcopy(SELECTION),
            "input": {"bytes": 456, "sha256": "b" * 64},
            "query_ids": [row["query_id"] for row in response(fold)["probabilities"]],
            "request_id": observation["request_id"], "observation": obs_pin,
            "counts": {"images": 140, "training": 120, "query": 20,
                       "width": 1400, "height": 820, "pixels": 160720000},
            "encoded_bytes": {"images": 140, "observation": obs_pin["bytes"], "total": 140 + obs_pin["bytes"]},
            "qualification": dict(r.QUALIFICATION)}


@contextmanager
def fixture(*, mutate=None, freeze=True):
    with tempfile.TemporaryDirectory(prefix="neural034-response-control-") as temporary:
        root = Path(temporary).resolve()
        presentations = []
        for fold in range(7):
            folder = root / f"presentation-{fold}"
            folder.mkdir()
            current = receipt(fold)
            if mutate is not None:
                mutate(fold, current)
            r.p.write_new(folder / "PRESENTATION.json", r.p.encode(current))
            presentations.append(folder)

        def verify(folder, expected=None):
            # Generated metadata-only seam. This does not authenticate images.
            current = r.p.decode(r.p.read(Path(folder) / "PRESENTATION.json", r.METADATA_CAP, expected))
            return current, {"request_id": current["request_id"], "images": []}

        with patch.object(r.p, "verify_presentation", side_effect=verify):
            attempt = root / "attempt"
            if freeze:
                r.freeze_attempt(presentations, attempt, expected_source=SOURCE)
            yield root, presentations, attempt


def supplied(root, fold, value=None, raw=None):
    path = root / f"supplied-{fold}.json"
    r.p.write_new(path, raw if raw is not None else r.p.encode(response(fold) if value is None else value))
    return path


class ResponseControls(unittest.TestCase):
    def test_complete_140_collection_preserves_original_grader_schema(self):
        with fixture() as (root, _, attempt):
            for fold in range(7):
                result = r.capture_response(attempt, fold, supplied(root, fold), expected_source=SOURCE)
                self.assertEqual(result["disposition"], "valid")
            output = root / "submission.json"
            report = r.collect(attempt, output, expected_source=SOURCE)
            body = r.p.read(output, r.METADATA_CAP)
            actual = r.p.decode(body)
            expected = {"schema_version": 1, "probabilities": [
                {"fold": fold, **row} for fold in range(7) for row in response(fold)["probabilities"]]}
            self.assertEqual(actual, expected)
            self.assertEqual(report["submission"], r.p.pin(body))
            self.assertEqual(report["required_cases"], 140)
            self.assertEqual(report["valid_cases"], 140)
            self.assertEqual(report["qualification"], r.QUALIFICATION)
            self.assertFalse(report["protected_targets_read"])
            with self.assertRaises(ValueError):
                r.collect(attempt, root / "replacement.json")

    def test_invalid_first_response_is_retained_and_cannot_be_replaced(self):
        with fixture() as (root, _, attempt):
            raw = b'{"schema":'
            record = r.capture_response(attempt, 0, supplied(root, 0, raw=raw))
            self.assertEqual(record["disposition"], "invalid")
            self.assertEqual(r.p.read(attempt / "folds/00/response.bin", 100), raw)
            replacement = supplied(root, 1, value=response(0))
            with self.assertRaises(FileExistsError):
                r.capture_response(attempt, 0, replacement)
            with self.assertRaises(FileExistsError):
                r.record_failure(attempt, 0, "timeout")
            report = r.collect(attempt, root / "submission.json")
            self.assertEqual(report["status"], "incomplete")
            self.assertEqual(len(report["folds"]), 7)
            self.assertEqual(report["required_cases"], 140)
            self.assertEqual([item["disposition"] for item in report["folds"]], ["invalid"] + ["absent"] * 6)
            self.assertFalse((root / "submission.json").exists())

    def test_missing_timeout_and_absent_folds_keep_complete_denominator(self):
        with fixture() as (root, _, attempt):
            r.capture_response(attempt, 0, supplied(root, 0))
            r.record_failure(attempt, 1, "timeout")
            r.record_failure(attempt, 2, "missing")
            report = r.collect(attempt, root / "submission.json")
            self.assertEqual(report["valid_folds"], 1)
            self.assertEqual(report["valid_cases"], 20)
            self.assertEqual(report["required_folds"], 7)
            self.assertEqual(sum(item["required_cases"] for item in report["folds"]), 140)
            self.assertIsNone(report["submission"])
            with self.assertRaises(ValueError):
                r.record_failure(attempt, 3, "missing")

    def test_declared_response_cap_retains_only_an_explicit_oversized_prefix(self):
        def smaller(_fold, current):
            current["selection"]["inference"]["max_response_bytes"] = 64
        with fixture(mutate=smaller) as (root, _, attempt):
            record = r.capture_response(attempt, 0, supplied(root, 0, raw=b"x" * 100))
            self.assertEqual(record["disposition"], "oversized")
            self.assertEqual(record["raw"]["bytes"], 65)
            self.assertEqual(record["raw"]["source_bytes"], 100)
            self.assertFalse(record["raw"]["complete"])
            self.assertEqual(r.p.read(attempt / "folds/00/response.bin", 65), b"x" * 65)
            report = r.collect(attempt, root / "submission.json")
            self.assertEqual(report["folds"][0]["disposition"], "oversized")
            self.assertIsNone(report["submission"])

    def test_unreadable_first_source_permanently_consumes_fold_slot(self):
        with fixture() as (root, _, attempt):
            record = r.capture_response(attempt, 0, root / "missing-response.json")
            self.assertEqual(record["disposition"], "unreadable")
            self.assertIsNone(record["raw"])
            with self.assertRaises(FileExistsError):
                r.capture_response(attempt, 0, supplied(root, 0))

    def test_strict_response_identity_and_full_ordered_support(self):
        original = response(0)
        queries = [row["query_id"] for row in original["probabilities"]]
        variations = []
        changed = copy.deepcopy(original); changed["request_id"] = response(1)["request_id"]; variations.append(changed)
        changed = copy.deepcopy(original); changed["source"] = dict(SOURCE); variations.append(changed)
        changed = copy.deepcopy(original); changed["probabilities"].reverse(); variations.append(changed)
        changed = copy.deepcopy(original); changed["probabilities"].pop(); variations.append(changed)
        changed = copy.deepcopy(original); changed["probabilities"][0]["query_id"] = "foreign"; variations.append(changed)
        changed = copy.deepcopy(original); changed["probabilities"][0]["probability"] = True; variations.append(changed)
        changed = copy.deepcopy(original); changed["probabilities"][0]["probability"] = -0.1; variations.append(changed)
        changed = copy.deepcopy(original); changed["probabilities"][0]["probability"] = 1.1; variations.append(changed)
        for value in variations:
            with self.subTest(value=value), self.assertRaises(ValueError):
                r.validate_response(r.p.encode(value), original["request_id"], queries)
        raw = r.p.encode(original)
        for invalid in (raw.replace(b'"schema":', b'"schema":"duplicate","schema":', 1),
                        raw.replace(b'"probability":0.5', b'"probability":NaN', 1)):
            with self.assertRaises(ValueError):
                r.validate_response(invalid, original["request_id"], queries)
        for probability in (0, 1, 0.5):
            self.assertEqual(len(r.validate_response(r.p.encode(response(0, probability)), original["request_id"], queries)), 20)

    def test_freeze_rejects_mixed_budget_source_and_cross_fold_identity(self):
        def altered_budget(fold, current):
            if fold == 6:
                current["selection"]["inference"]["max_output_tokens"] += 1
        def altered_source(fold, current):
            if fold == 6:
                current["source"]["sha256"] = "c" * 64
        def duplicate_query(fold, current):
            if fold == 6:
                current["query_ids"][0] = "query-0-00"
        for mutation in (altered_budget, altered_source, duplicate_query):
            with fixture(mutate=mutation, freeze=False) as (_, presentations, attempt):
                with self.assertRaises(ValueError):
                    r.freeze_attempt(presentations, attempt, expected_source=SOURCE)
                self.assertFalse(attempt.exists())

    def test_changed_presentation_and_retained_response_are_rejected(self):
        with fixture() as (root, presentations, attempt):
            original = r.p.read(presentations[0] / "PRESENTATION.json", r.METADATA_CAP)
            (presentations[0] / "PRESENTATION.json").write_bytes(original + b" ")
            with self.assertRaises(ValueError):
                r.capture_response(attempt, 0, supplied(root, 0))
            self.assertFalse((attempt / "folds/00").exists())
        with fixture() as (root, _, attempt):
            r.capture_response(attempt, 0, supplied(root, 0))
            retained = attempt / "folds/00/response.bin"
            retained.write_bytes(retained.read_bytes().replace(b"0.5", b"0.4", 1))
            with self.assertRaises(ValueError):
                r.collect(attempt, root / "submission.json")
            self.assertFalse((root / "submission.json").exists())

    def test_swapped_capture_records_and_unexpected_files_are_rejected(self):
        with fixture() as (root, _, attempt):
            for fold in (0, 1):
                r.capture_response(attempt, fold, supplied(root, fold))
            a, b = attempt / "folds/00/CAPTURE.json", attempt / "folds/01/CAPTURE.json"
            left, right = a.read_bytes(), b.read_bytes()
            a.write_bytes(right); b.write_bytes(left)
            with self.assertRaises(ValueError):
                r.collect(attempt, root / "submission.json")
        with fixture() as (root, _, attempt):
            r.p.write_new(attempt / "unexpected", b"unlisted")
            with self.assertRaises(ValueError):
                r.collect(attempt, root / "submission.json")

    def test_interrupted_capture_is_not_retryable_and_has_explicit_disposition(self):
        with fixture() as (root, _, attempt):
            (attempt / "folds/00").mkdir()
            with self.assertRaises(FileExistsError):
                r.capture_response(attempt, 0, supplied(root, 0))
            report = r.collect(attempt, root / "submission.json")
            self.assertEqual(report["folds"][0]["disposition"], "capture_incomplete")
            self.assertEqual(report["required_cases"], 140)


if __name__ == "__main__":
    unittest.main(verbosity=2)
