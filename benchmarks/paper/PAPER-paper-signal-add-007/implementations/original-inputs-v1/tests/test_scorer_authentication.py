"""Generated scorer identity controls; no evaluation arrays or model calls."""
import copy
import hashlib
import json
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
for name in ("source", "predictions"):
    spec = importlib.util.spec_from_file_location(name, HERE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
spec = importlib.util.spec_from_file_location("icnet_grade_identity_controls", HERE / "grade.py")
grade = importlib.util.module_from_spec(spec)
spec.loader.exec_module(grade)

GOOD = b'import copy\ndef score_panel(manifest, root):\n    return {"marker": "original", "cases": copy.deepcopy(manifest["stub_cases"])}\n'
OTHER = b'def score_panel(manifest, root):\n    return {"marker": "replaced"}\n'


class ScorerAuthenticationTests(unittest.TestCase):
    def setup_source(self, root):
        adapter = root / "original-inputs-v1" / "grade.py"
        scorer = root / "source-equations-v1" / "scorer.py"
        scorer.parent.mkdir()
        scorer.write_bytes(GOOD)
        return adapter, scorer

    @staticmethod
    def captured_manifest():
        # Full identity support, but no neural arrays or numerical claims: the
        # fake scorer isolates source-byte authentication from the math kernel.
        animals, capture = {}, {}
        for animal in range(3, 10):
            count = 500 if animal == 9 else 496
            ids = [f"animal_{animal}:original_column_{c}" for c in range(512)]
            animals[str(animal)] = {"unit_ids": ids, "eligible_mask": [c < count for c in range(512)]}
            capture[str(animal)] = {
                "source_array": {"path": f"animal_{animal}_cf.npy", "sha256": "1" * 64},
                "units": [{"column_zero_based": c, "unit_id": ids[c], "characteristic_frequency_hz": 1000.0 + c}
                          for c in range(count)]}
        rows = [{"animal": animal, "sound": sound,
                 "by_unit": [{"column_zero_based": row["column_zero_based"], "unit_id": row["unit_id"]}
                             for row in capture[str(animal)]["units"]]}
                for sound in grade.SOUNDS for animal in range(3, 10)]
        digest = hashlib.sha256(json.dumps(capture, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
        return {"animals": animals, "stub_cases": rows,
                "captured_characteristic_frequencies": {"animals": capture, "sha256": digest}}

    def test_consumes_exact_authenticated_code_after_path_replacement(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); adapter, scorer = self.setup_source(root)
            original_spec = importlib.util.spec_from_file_location
            def replace_after_authentication(name, path, *args, **kwargs):
                scorer.write_bytes(OTHER)
                return original_spec(name, path, *args, **kwargs)
            with mock.patch.object(grade, "__file__", str(adapter)), \
                 mock.patch.object(grade, "SCORER_SHA256", hashlib.sha256(GOOD).hexdigest()), \
                 mock.patch.object(grade.importlib.util, "spec_from_file_location", side_effect=replace_after_authentication):
                result = grade.grade(self.captured_manifest(), root)
            self.assertEqual(result["marker"], "original")
            self.assertEqual(result["retained_scorer_sha256"], hashlib.sha256(GOOD).hexdigest())

    def test_unchanged_scorer_preserves_result_and_identity(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); adapter, scorer = self.setup_source(root)
            manifest = self.captured_manifest()
            expected_cases = copy.deepcopy(manifest["stub_cases"])
            for case in expected_cases:
                for row in case["by_unit"]:
                    row["characteristic_frequency_hz"] = 1000.0 + row["column_zero_based"]
            with mock.patch.object(grade, "__file__", str(adapter)), \
                 mock.patch.object(grade, "SCORER_SHA256", hashlib.sha256(GOOD).hexdigest()):
                result = grade.grade(manifest, root)
            self.assertEqual(result, {"marker": "original", "cases": expected_cases,
                                      "input_adapter_schema": "icnet-original-inputs/v1",
                                      "retained_scorer_sha256": hashlib.sha256(GOOD).hexdigest(),
                                      "characteristic_frequency_sources": {
                                          a: row["source_array"] for a, row in manifest["captured_characteristic_frequencies"]["animals"].items()},
                                      "characteristic_frequency_scope":
                                          "untrimmed_source_eligible_units; Fig4e_3406_unit_trim_and_associations_not_evaluated"})

    def test_wrong_source_hash_is_rejected_before_execution(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); adapter, scorer = self.setup_source(root)
            scorer.write_bytes(b'raise AssertionError("must not execute")\n')
            with mock.patch.object(grade, "__file__", str(adapter)), \
                 mock.patch.object(grade, "SCORER_SHA256", hashlib.sha256(GOOD).hexdigest()):
                with self.assertRaisesRegex(grade.InputError, "scorer changed"):
                    grade.grade({}, root)


if __name__ == "__main__":
    unittest.main()
