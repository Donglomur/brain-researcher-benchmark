"""Generated controls only; no paper data, target cache or scientific model."""
import contextlib
import hashlib
import importlib.util
import io
import json
import math
import sys
from decimal import Decimal, localcontext
from pathlib import Path
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("source_panel", ROOT / "scorer.py")
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


def folds(n=10):
    ids = list(range(101, 101+n))
    result = []
    for model in range(1, 51):
        test = [t for i, t in enumerate(ids, 1) if i % 10 == model % 10]
        result.append({"model": model, "test_trials": test, "train_trials": [t for t in ids if t not in test]})
    return ids, result


def fixture():
    common = dict(schema=s.SCHEMA, task_id=s.TASK, source_revision=s.REVISION,
                  joint_names=s.JOINTS, angle_units="degrees", time_ms=s.TIME_MS)
    ref = dict(common, role="operator_author_reference", sessions=[])
    cand = dict(common, role="candidate_predictions", sessions=[])
    ids, base_models = folds()
    for (mouse, date), area in s.SESSIONS.items():
        trials = [{"trial_number": t, "joint_angles": [[float(k+j) for j in range(24)] for k in range(51)]} for t in ids]
        rm, cm = [], []
        for record in base_models:
            # Author = constant prediction => zero VE. Candidate = half-scaled
            # target plus offset => VE 0.75, independent of offset.
            rm.append(dict(record, author_prediction=[[0.0]*24 for _ in range(51)], author_ve=[0.0]*24))
            cm.append(dict(model=record["model"], test_trials=record["test_trials"],
                           joint_angles=[[0.5*(k+j)+100.0 for j in range(24)] for k in range(51)]))
        ref["sessions"].append(dict(mouse=mouse, session=date, area=area, trials=trials, models=rm))
        cand["sessions"].append(dict(mouse=mouse, session=date, area=area, models=cm))
    return ref, cand


class SourcePanelTests(unittest.TestCase):
    def test_complete_ten_session_source_endpoint(self):
        ref, cand = fixture()
        result = s.evaluate(ref, cand)
        self.assertEqual(len(result["sessions"]), 10)
        self.assertEqual(len(result["paired_mouse_effects"]), 5)
        for session in result["sessions"]:
            self.assertEqual(session["author_summary"]["proximal_median_ve"], 0.0)
            self.assertEqual(session["candidate_summary"]["distal_median_ve"], 0.75)
            self.assertEqual(session["candidate_minus_author_summary"]["proximal_median_ve"], 0.75)
        self.assertIsNone(result["paper_win"])
        self.assertFalse(result["source_author_run_qualified"])

    def test_ve_retains_source_constant_bias_invariance(self):
        actual = [[float(k)]*24 for k in range(5)]
        biased = [[float(k+100)]*24 for k in range(5)]
        self.assertEqual(s.source_ve(actual, biased), [1.0]*24)
        # SSE/SST R2 would be -4999, so this distinguishes the source metric.

    def test_median_reduction_not_mean_or_flattened_median(self):
        panel = []
        for fit in range(50):
            # 4/7 joints have majority-zero folds; 3/7 have all-one folds.
            # Each joint median then proximal median is zero. Pooled median
            # and median of per-fit medians are both one.
            panel.append([0.0 if (fit+12*j) % 50 < 26 else 1.0 for j in range(4)] + [1.0]*3 + [0.4]*17)
        result = s.source_summary(panel)
        self.assertEqual(result["proximal_median_ve"], 0.0)
        self.assertEqual(result["distal_median_ve"], 0.4)

    def test_finite_panel_median_overflow_rejected(self):
        panel = [[-1e308] * 24 for _ in range(50)]
        with self.assertRaisesRegex(s.PanelError, "nonfinite joint median VE"):
            s.source_summary(panel)

    def test_finite_negative_summary_preserved(self):
        result = s.source_summary([[-3.0] * 24 for _ in range(50)])
        self.assertEqual(result["joint_median_ve"], [-3.0] * 24)
        self.assertEqual(result["proximal_median_ve"], -3.0)
        self.assertEqual(result["distal_median_ve"], -3.0)

    def test_source_modulo_not_just_balanced_sizes(self):
        ids, models = folds(11)
        s.validate_models(models, ids)
        # Swap fold 1 (two trials) and fold 10 (one trial); both balanced and
        # complete, but inconsistent with source modulo model identities.
        for field in ("train_trials", "test_trials"):
            models[0][field], models[9][field] = models[9][field], models[0][field]
        with self.assertRaisesRegex(s.PanelError, "modulo"):
            s.validate_models(models, ids)

    def test_recorded_trial_order_and_partition_coverage(self):
        ids, models = folds(20)
        models[0]["test_trials"].reverse()
        with self.assertRaisesRegex(s.PanelError, "ordering"):
            s.validate_models(models, ids)
        ids, models = folds(20)
        models[1]["test_trials"] = models[0]["test_trials"]
        models[1]["train_trials"] = models[0]["train_trials"]
        with self.assertRaisesRegex(s.PanelError, "once"):
            s.validate_models(models, ids)

    def test_author_parity_rejects_fabricated_saved_scores(self):
        ref, cand = fixture()
        ref["sessions"][0]["models"][0]["author_ve"][0] = 0.01
        with self.assertRaisesRegex(s.PanelError, "saved source VE parity"):
            s.evaluate(ref, cand)

    def test_candidate_identity_and_original_cfa24_area(self):
        ref, cand = fixture()
        cand["sessions"][0]["models"][0]["test_trials"] = [999]
        with self.assertRaisesRegex(s.PanelError, "heldout identity"):
            s.evaluate(ref, cand)
        # cfa24 has reverse date/area ordering compared with other mice.
        self.assertEqual(s.SESSIONS[("cfa24", "220727")], "M1")
        self.assertEqual(s.SESSIONS[("cfa24", "220724")], "S1")
        cand["sessions"].pop()
        with self.assertRaisesRegex(s.PanelError, "ten original"):
            s.evaluate(ref, cand)

    def test_nonfinite_duplicate_keys_constant_joint(self):
        for value in ('{"x":1,"x":2}', '{"x":NaN}'):
            with self.assertRaises(s.PanelError):
                s.read_json_bytes(value)
        with self.assertRaisesRegex(s.PanelError, "constant"):
            s.source_ve([[1.0]*24]*3, [[0.0]*24]*3)
        with self.assertRaises(s.PanelError):
            s.matrix([[True]*24]*51, 51, "invalid")

    def test_preserve_negative_ve(self):
        actual = [[float(k)]*24 for k in range(5)]
        self.assertEqual(s.source_ve(actual, [[-float(k)]*24 for k in range(5)]), [-3.0]*24)


class VENumericalTests(unittest.TestCase):
    @staticmethod
    def decimal_ve(target, prediction):
        # Explicit means and centered Decimal variances are independent of
        # the production integer-moment formula. Precision covers the chosen
        # binary64 exponents, squared subnormals and near-zero VE cases.
        with localcontext() as context:
            context.prec = 2500
            y = [Decimal.from_float(float(value)) for value in target]
            residual = [a - Decimal.from_float(float(b))
                        for a, b in zip(y, prediction)]
            ym = sum(y) / len(y)
            rm = sum(residual) / len(residual)
            denominator = sum((value - ym) ** 2 for value in y)
            numerator = sum((value - rm) ** 2 for value in residual)
            return float((denominator - numerator) / denominator)

    def test_matches_independent_centered_decimal_variances(self):
        ordinary = [float(k) for k in range(51)]
        small = math.ldexp(1.0, -537)
        symmetric = [-small] * 25 + [0.0] + [small] * 25
        tiny = math.ulp(0.0)
        largest = sys.float_info.max
        adjacent = [largest, math.nextafter(largest, 0.0)]
        cases = [
            ("ordinary", ordinary, [0.5 * k + 100.0 for k in ordinary]),
            ("constant_zero", ordinary, [0.0] * 51),
            ("constant_large", ordinary, [float(2**60)] * 51),
            ("constant_bias", ordinary, [float(2**50 + k) for k in range(51)]),
            ("negative", ordinary, [-k for k in ordinary]),
            ("large_offset_with_variation",
             [float(512 * k) for k in range(51)],
             [float(2**60 + 256 * k) for k in range(51)]),
            ("squared_underflow", symmetric, [value / 2 for value in symmetric]),
            ("subnormal_identity", [-tiny, 0.0, tiny], [-tiny, 0.0, tiny]),
            ("large_mean_constant", adjacent, [0.0, 0.0]),
            ("large_mean_inverse", adjacent, [-value for value in adjacent]),
            ("opposite_extremes", [-largest, largest], [largest, -largest]),
            ("large_finite_negative", [-1.0, 1.0],
             [-math.ldexp(1.0, 500), math.ldexp(1.0, 500)]),
        ]
        for name, target, prediction in cases:
            with self.subTest(name=name):
                expected = self.decimal_ve(target, prediction)
                actual = s.source_ve([[value] * 24 for value in target],
                                     [[value] * 24 for value in prediction])
                for value in actual:
                    self.assertAlmostEqual(
                        value, expected, delta=1e-12 * max(1.0, abs(expected)))

    def test_representable_near_zero_ve_keeps_value_and_sign(self):
        target = [float(k) for k in range(51)]
        tiny = math.ulp(0.0)
        for sign in (-1, 1):
            with self.subTest(sign=sign):
                prediction = [sign * tiny * k for k in range(51)]
                expected = self.decimal_ve(target, prediction)
                self.assertEqual(expected, sign * 2 * tiny)
                self.assertEqual(
                    s.source_ve([[value] * 24 for value in target],
                                [[value] * 24 for value in prediction]),
                    [expected] * 24)

    def test_constant_targets_remain_undefined_at_every_scale(self):
        for value in (0.0, 1.0, math.ulp(0.0), sys.float_info.max):
            with self.subTest(value=value):
                with self.assertRaisesRegex(s.PanelError, "constant target"):
                    s.source_ve([[value] * 24 for _ in range(3)],
                                [[prediction] * 24 for prediction in (-1.0, 0.0, 1.0)])

    def test_unrepresentable_negative_ve_is_refused(self):
        tiny = math.ulp(0.0)
        with self.assertRaisesRegex(s.PanelError, "nonfinite VE"):
            s.source_ve([[-tiny] * 24, [tiny] * 24],
                        [[-1.0] * 24, [1.0] * 24])

    def test_constant_candidate_cannot_gain_on_complete_source_panel(self):
        ref, cand = fixture()
        for session in ref["sessions"]:
            for trial in session["trials"]:
                trial["joint_angles"] = [[float(k)] * 24 for k in range(51)]
        for session in cand["sessions"]:
            for model in session["models"]:
                model["joint_angles"] = [[float(2**60)] * 24 for _ in range(51)]
        result = s.evaluate(ref, cand)
        self.assertEqual(len(result["sessions"]), 10)
        self.assertEqual(len(result["paired_mouse_effects"]), 5)
        zero_panel = [[0.0] * 24 for _ in range(50)]
        for session in result["sessions"]:
            self.assertEqual(session["author_ve"], zero_panel)
            self.assertEqual(session["candidate_ve"], zero_panel)
            self.assertEqual(session["candidate_minus_author_ve"], zero_panel)
            self.assertEqual(session["candidate_minus_author_summary"],
                             {"proximal_median_ve": 0.0, "distal_median_ve": 0.0})
        for field in ("scientifically_qualified", "source_author_run_qualified",
                      "published_numeric_baseline_recovered"):
            self.assertFalse(result[field])
        self.assertIsNone(result["paper_win"])


class CandidateCommitmentTests(unittest.TestCase):
    """CLI boundary controls; source numerical tests above remain independent."""

    def test_changed_candidate_rejected_before_parsing_or_evaluation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            reference, candidate, output = root / "r.json", root / "c.json", root / "out.json"
            reference.write_bytes(b"{}")
            committed = b'{"candidate":"committed"}'
            # A changed malformed body must be rejected by commitment, before
            # the parser or numerical evaluator sees the replacement.
            candidate.write_bytes(b"changed after commitment: not JSON")
            args = ["--reference", str(reference), "--reference-sha256", hashlib.sha256(b"{}").hexdigest(),
                    "--candidate", str(candidate), "--candidate-sha256", hashlib.sha256(committed).hexdigest(),
                    "--output", str(output)]
            with mock.patch.object(s, "read_json_bytes") as parser, mock.patch.object(s, "evaluate") as evaluator:
                with self.assertRaisesRegex(s.PanelError, "frozen candidate hash mismatch"):
                    s.main(args)
                parser.assert_not_called()
                evaluator.assert_not_called()
            self.assertFalse(output.exists())

    def test_summary_overflow_rejected_before_output_creation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            reference, candidate, output = root / "r.json", root / "c.json", root / "out.json"
            reference.write_bytes(b"{}")
            candidate.write_bytes(b"{}")
            committed = hashlib.sha256(b"{}").hexdigest()
            args = ["--reference", str(reference), "--reference-sha256", committed,
                    "--candidate", str(candidate), "--candidate-sha256", committed,
                    "--output", str(output)]
            panel = [[-1e308] * 24 for _ in range(50)]
            # Exercise the real reduction while isolating the CLI write boundary.
            with mock.patch.object(s, "evaluate", side_effect=lambda *_: s.source_summary(panel)):
                with self.assertRaisesRegex(s.PanelError, "nonfinite joint median VE"):
                    s.main(args)
            self.assertFalse(output.exists())

    def test_matched_commitment_is_carried_into_report(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            reference, candidate, output = root / "r.json", root / "c.json", root / "out.json"
            reference.write_bytes(b'{"reference":"generated"}')
            candidate.write_bytes(b'{"candidate":"generated"}')
            ref_sha = hashlib.sha256(reference.read_bytes()).hexdigest()
            candidate_sha = hashlib.sha256(candidate.read_bytes()).hexdigest()
            args = ["--reference", str(reference), "--reference-sha256", ref_sha,
                    "--candidate", str(candidate), "--candidate-sha256", candidate_sha,
                    "--output", str(output)]
            with mock.patch.object(s, "evaluate", return_value={"scientifically_qualified": False}) as evaluator:
                self.assertEqual(s.main(args), 0)
                evaluator.assert_called_once_with({"reference": "generated"}, {"candidate": "generated"})
            report = json.loads(output.read_text())
            self.assertEqual(report["reference_sha256"], ref_sha)
            self.assertEqual(report["candidate_sha256"], candidate_sha)
            self.assertFalse(report["scientifically_qualified"])

    def test_candidate_commitment_argument_is_required(self):
        # A caller cannot silently continue through the former unbound API.
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as exit_status:
                s.main(["--reference", "r.json", "--reference-sha256", "0" * 64,
                        "--candidate", "c.json", "--output", "out.json"])
        self.assertEqual(exit_status.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
