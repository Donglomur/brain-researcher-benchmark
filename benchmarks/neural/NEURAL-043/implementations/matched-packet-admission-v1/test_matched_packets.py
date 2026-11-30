"""Generated-only controls for NEURAL-043 matched packet admission."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import tempfile
import unittest

import matched_packets as subject


DEPENDENCIES = Path(os.environ["N043_ORIGINAL_SOURCE_ROOT"])
KEY = b"generated-control-key-only-00000000"


class MatchedPacketTests(unittest.TestCase):
    scratch_reads = 0
    scratch_writes = 0
    source_loader_reads = 0

    @classmethod
    def setUpClass(cls):
        cls.sources = subject.load_original_sources(DEPENDENCIES)
        cls.source_loader_reads += cls.sources.captured_read_bytes

    def construction(self, classes=16, mice=2, track="held_block"):
        # Invented software-control blocks cover every class. These are not
        # measurements or a claim about actual repeated-target block contents.
        labels = ["direction-%02d" % i for i in range(classes)]
        rows = []
        for mouse in range(mice):
            for block in range(4):
                for label, direction in enumerate(labels):
                    rows.append({"mouse": "PRIVATE_MOUSE_%s" % mouse,
                                 "session": "PRIVATE_SESSION_%s" % mouse,
                                 "trial_id": "PRIVATE_TRIAL_%s_%s_%s" % (mouse, block, label),
                                 "block": "block-%s" % block,
                                 "layout": "PRIVATE_GRID_%s" % classes,
                                 "classes": list(labels), "features": [["PRIVATE_PLANE", "PRIVATE_ROI_A"], ["PRIVATE_PLANE", "PRIVATE_ROI_B"]],
                                 "x": [float(label + block / 10), float(mouse - label / 10)],
                                 "y": direction, "time": float(block * 100 + label),
                                 "previous_direction": labels[(label - 1) % classes],
                                 "previous_reward": label % 2, "history_speed": float(label) / 10})
        return {"rows": rows, "folds": list(self.sources.splits.prediction_folds(rows, track)), "track": track}

    def build(self, construction=None):
        return subject.construct_matched_packets(self.construction() if construction is None else construction,
                                                 KEY, sources=self.sources)

    def invalid_bundle(self, mutate):
        bundle, _ = self.build()
        expected = copy.deepcopy(bundle["manifest"])
        mutate(bundle)
        with self.assertRaises(subject.AdmissionError):
            subject.validate_matched_packets(bundle, expected_manifest=expected)

    def test_original_matrix_parity_16_and_25(self):
        for count in (16, 25):
            construction = self.construction(classes=count)
            bundle, private = self.build(construction)
            self.assertEqual(len(private), len(construction["folds"]))
            for family in subject.FAMILIES:
                for index, fold in enumerate(construction["folds"]):
                    original, truth = self.sources.packets.prediction_packet(construction["rows"], fold, family, KEY)
                    self.assertEqual(bundle["packets"][family][index], original)
                    self.assertEqual(private[index], truth)
                    classes = original["classes"]
                    expected = self.sources.prediction.design(construction["rows"], fold["train"], family, classes).tolist()
                    self.assertEqual(original["training_features"], expected)
            self.assertEqual(bundle["manifest"]["source_pins"], subject._source_manifest())

    def test_consistent_source_reordering(self):
        construction = self.construction()
        construction["rows"].reverse()
        construction["folds"] = list(self.sources.splits.prediction_folds(construction["rows"], construction["track"]))
        bundle, private = self.build(construction)
        for i, fold in enumerate(construction["folds"]):
            expected = [self.sources.packets._opaque(KEY, list(subject._identity(construction["rows"][j]))) for j in fold["train"]]
            self.assertEqual(bundle["manifest"]["cases"][i]["training_ids"], expected)
            self.assertEqual(private[i]["ids"], bundle["manifest"]["cases"][i]["query_ids"])

    def test_complete_fold_roster_required(self):
        for change in (lambda folds: folds.pop(), lambda folds: folds.append(copy.deepcopy(folds[0])), lambda folds: folds.reverse()):
            construction = self.construction()
            change(construction["folds"])
            with self.assertRaisesRegex(subject.AdmissionError, "complete original fold roster"):
                self.build(construction)

    def test_duplicate_training_source_identity(self):
        construction = self.construction()
        original, duplicate = construction["rows"][0], construction["rows"][1]
        for key in ("mouse", "session", "trial_id"):
            duplicate[key] = original[key]
        with self.assertRaisesRegex(subject.AdmissionError, "duplicate source trial identity"):
            self.build(construction)

    def test_source_identity_overlap_distinct_indices(self):
        construction = self.construction()
        fold = construction["folds"][0]
        train, query = construction["rows"][fold["train"][0]], construction["rows"][fold["test"][0]]
        self.assertNotEqual(fold["train"][0], fold["test"][0])
        for key in ("mouse", "session", "trial_id"):
            train[key] = query[key]
        with self.assertRaisesRegex(subject.AdmissionError, "duplicate source trial identity"):
            self.build(construction)

    def test_training_family_order_drift(self):
        def mutate(bundle):
            packet = bundle["packets"]["neural"][0]
            packet["training_features"].reverse()
            packet["training_labels"].reverse()
        self.invalid_bundle(mutate)

    def test_query_family_order_drift(self):
        def mutate(bundle):
            packet = bundle["packets"]["neural"][0]
            packet["query_features"].reverse()
            packet["ids"].reverse()
        self.invalid_bundle(mutate)

    def test_training_target_drift(self):
        self.invalid_bundle(lambda bundle: bundle["packets"]["neural_history_time"][0]["training_labels"].__setitem__(0, "direction-01"))

    def test_feature_axis_drift(self):
        construction = self.construction()
        construction["rows"][0]["features"].reverse()
        with self.assertRaisesRegex(subject.AdmissionError, "feature axis"):
            self.build(construction)
        self.invalid_bundle(lambda bundle: bundle["manifest"]["cases"][0].__setitem__("feature_axis_commitment", "0" * 64))

    def test_declared_grid_drift(self):
        construction = self.construction()
        construction["rows"][0]["layout"] = "different-grid-same-16-class-width"
        with self.assertRaises(subject.AdmissionError):
            self.build(construction)
        self.invalid_bundle(lambda bundle: bundle["manifest"]["cases"][0].__setitem__("declared_grid_commitment", "0" * 64))
        bundle, _ = self.build()
        self.assertTrue(bundle["manifest"]["declared_grid_only"])
        self.assertFalse(bundle["manifest"]["authentic_source_verified"])

    def test_class_order_drift(self):
        construction = self.construction()
        construction["rows"][0]["classes"].reverse()
        with self.assertRaisesRegex(subject.AdmissionError, "class identity/order"):
            self.build(construction)
        self.invalid_bundle(lambda bundle: bundle["packets"]["neural"][0]["classes"].reverse())

    def test_source_pin_drift(self):
        with tempfile.TemporaryDirectory(dir=os.environ["N043_CONTROL_SCRATCH"]) as folder:
            root = Path(folder)
            for name, (size, _) in subject.SOURCE_PINS.items():
                raw = (DEPENDENCIES / name).read_bytes()
                type(self).scratch_reads += len(raw)
                if name == "direction_scorer.py":
                    raw = raw[:-1] + (b" " if raw[-1:] != b" " else b"\n")
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
                type(self).scratch_writes += len(raw)
            type(self).source_loader_reads += sum(n for n, _ in subject.SOURCE_PINS.values())
            with self.assertRaisesRegex(subject.AdmissionError, "original source pin mismatch"):
                subject.load_original_sources(root)
        bundle, _ = self.build()
        expected = copy.deepcopy(bundle["manifest"])
        expected["source_pins"]["alm/packets.py"]["sha256"] = "0" * 64
        bundle["manifest"] = copy.deepcopy(expected)
        with self.assertRaisesRegex(subject.AdmissionError, "source pin drift"):
            subject.validate_matched_packets(bundle, expected_manifest=expected)

    def test_packet_numeric_drift(self):
        self.invalid_bundle(lambda bundle: bundle["packets"]["neural"][0]["training_features"][0].__setitem__(0, 999.0))
        self.invalid_bundle(lambda bundle: bundle["packets"]["history_time"][0]["query_features"][0].__setitem__(0, float("nan")))

    def test_missing_family_or_case(self):
        self.invalid_bundle(lambda bundle: bundle["packets"].pop("neural"))
        self.invalid_bundle(lambda bundle: bundle["packets"]["neural"].pop())

    def test_shared_non_estimable_disposition(self):
        construction = self.construction()
        # Keep the complete class vocabulary, but remove one class from every
        # training group. All original folds must remain shared dispositions.
        construction["rows"] = [r for r in construction["rows"] if r["y"] != "direction-15"]
        construction["folds"] = list(self.sources.splits.prediction_folds(construction["rows"], construction["track"]))
        bundle, private = self.build(construction)
        self.assertEqual(private, [])
        self.assertTrue(all(not bundle["packets"][family] for family in subject.FAMILIES))
        self.assertEqual(len(bundle["manifest"]["fold_dispositions"]), len(construction["folds"]))
        self.assertTrue(all(row["status"] == "not_estimable" and row["families"] == list(subject.FAMILIES)
                            for row in bundle["manifest"]["fold_dispositions"]))
        self.assertFalse(subject.validate_matched_packets(bundle, expected_manifest=bundle["manifest"])["scientific_qualification"])

    def test_private_canaries_absent(self):
        bundle, private = self.build()
        expected = copy.deepcopy(bundle["manifest"])
        raw = json.dumps(bundle)
        for marker in ("PRIVATE_MOUSE", "PRIVATE_SESSION", "PRIVATE_TRIAL", "PRIVATE_GRID", "PRIVATE_PLANE", "PRIVATE_ROI"):
            self.assertNotIn(marker, raw)
        self.assertNotIn('"source_ids"', raw)
        self.assertNotIn('"units"', raw)
        self.assertNotIn('"labels"', raw)
        self.assertIn("PRIVATE_MOUSE", json.dumps(private))
        case = expected["cases"][0]
        queries = set(case["query_ids"])
        # Genuine cross-validation label reuse is why the aggregate must never
        # be participant-visible, even when all source names are opaque.
        other_training = {trial for receipt in expected["cases"][1:] for trial in receipt["training_ids"]}
        self.assertTrue(queries & other_training)
        projection = subject.participant_case(bundle, case["case_id"], "history_time",
                                               expected_manifest=expected, max_output_bytes=1000000)
        self.assertEqual(projection["packet"], bundle["packets"]["history_time"][0])
        self.assertFalse(queries & set(projection["admission"]["training_ids"]))
        self.assertEqual(projection["admission"]["query_ids"], case["query_ids"])
        self.assertEqual(projection["feature_kind"], "history_time")
        self.assertNotIn("packets", projection)
        self.assertNotIn("cases", projection["admission"])
        self.assertNotIn("fold_dispositions", projection["admission"])
        self.assertNotIn("public_packets", projection["admission"])
        self.assertNotIn("neural_history_time", json.dumps(projection))
        self.assertEqual(subject._encoded(projection["packet"]), subject._encoded(bundle["packets"]["history_time"][0]))
        size = len(subject._encoded(projection))
        self.assertEqual(subject.participant_case(bundle, case["case_id"], "history_time",
                         expected_manifest=expected, max_output_bytes=size), projection)
        with self.assertRaisesRegex(subject.AdmissionError, "output byte cap"):
            subject.participant_case(bundle, case["case_id"], "history_time",
                                     expected_manifest=expected, max_output_bytes=size - 1)
        for bad_case, family in (("unissued-case", "history_time"), (case["case_id"], "all_families")):
            with self.assertRaises(subject.AdmissionError):
                subject.participant_case(bundle, bad_case, family, expected_manifest=expected, max_output_bytes=1000000)
        pristine = copy.deepcopy(bundle)
        projection["packet"]["training_labels"][0] = "changed-by-actor"
        projection["packet"]["training_features"][0][0] = 123456.0
        projection["admission"]["training_ids"][0] = "changed-by-actor"
        self.assertEqual(bundle, pristine)
        self.assertEqual(expected, pristine["manifest"])
        again = subject.participant_case(bundle, case["case_id"], "history_time",
                                         expected_manifest=expected, max_output_bytes=1000000)
        self.assertNotEqual(again["packet"]["training_labels"][0], "changed-by-actor")
        # Held query labels affect neither this case's permitted packet nor its
        # receipt, although other folds legitimately use those rows for training.
        construction = self.construction(track="held_mouse")
        original, _ = self.build(construction)
        held = construction["folds"][0]["test"]
        for index in held:
            row = construction["rows"][index]
            row["y"] = row["classes"][(row["classes"].index(row["y"]) + 1) % 16]
        changed, _ = self.build(construction)
        for family in subject.FAMILIES:
            case_id = original["manifest"]["cases"][0]["case_id"]
            before = subject.participant_case(original, case_id, family,
                expected_manifest=original["manifest"], max_output_bytes=1000000)
            after = subject.participant_case(changed, case_id, family,
                expected_manifest=changed["manifest"], max_output_bytes=1000000)
            self.assertEqual(before, after)

    def test_unchanged_scorer_outputs(self):
        construction = self.construction(track="held_mouse")
        bundle, private = self.build(construction)
        direct = {family: [] for family in subject.FAMILIES}
        submissions = {family: [] for family in subject.FAMILIES}
        for family in subject.FAMILIES:
            for index, fold in enumerate(construction["folds"]):
                original, _ = self.sources.packets.prediction_packet(construction["rows"], fold, family, KEY)
                direct[family].append(original)
                # Constant valid simplex is a scoring control, not performance.
                probability = [[1 / len(original["classes"])] * len(original["classes"]) for _ in original["ids"]]
                submissions[family].append({"case_id": original["case_id"], "classes": original["classes"],
                                            "ids": original["ids"], "probabilities": probability})
        expected_ids = [row["case_id"] for row in bundle["manifest"]["cases"]]
        kwargs = {"expected_case_ids": expected_ids, "access_mode": "frozen_program"}
        expected = self.sources.scorer.score_matched_features(submissions, direct, private, **kwargs)
        actual = self.sources.scorer.score_matched_features(submissions, bundle["packets"], private, **kwargs)
        self.assertEqual(actual, expected)
        self.assertFalse(bundle["manifest"]["programme_activated"])
        self.assertEqual(len(self.sources.contracts.GATES), 22)
        self.assertTrue(all(v is False for v in self.sources.contracts.readiness()["gates"].values()))

    def test_private_key_validation(self):
        for key in (None, "a" * 32, b"short"):
            with self.assertRaisesRegex(subject.AdmissionError, "private identifier key missing"):
                subject.construct_matched_packets(self.construction(), key, sources=self.sources)

    def test_closed_public_bundle(self):
        self.invalid_bundle(lambda bundle: bundle.__setitem__("private_targets", []))
        self.invalid_bundle(lambda bundle: bundle["packets"]["neural"][0].__setitem__("query_labels", []))
        self.invalid_bundle(lambda bundle: bundle["manifest"].__setitem__("scientific_qualification", True))

    def test_failed_construction_preserves_inputs(self):
        construction = self.construction()
        construction["rows"][0]["x"] = [float("inf"), 0.0]
        before = copy.deepcopy(construction)
        with self.assertRaises((subject.AdmissionError, self.sources.contracts.Refusal)):
            self.build(construction)
        self.assertEqual(construction, before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
