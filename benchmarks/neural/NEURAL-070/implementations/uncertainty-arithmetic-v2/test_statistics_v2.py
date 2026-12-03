"""Generated controls only: no recording, private target, model or native run."""
import importlib
import json
import math
from pathlib import Path
import sys
import unittest
from fractions import Fraction
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "registered-runtime" / "programme"))
sys.path.insert(0, str(HERE))
s = importlib.import_module("statistics_v2")


def generated_arrays(prediction=None):
    target = np.repeat(np.array([[-0.5], [0.5]]), 2, axis=1)
    prediction = target if prediction is None else np.full_like(target, prediction)
    targets = {(p, r): target for p in s.PARTICIPANTS for r in s.ROIS}
    candidates = {(p, r, s.PRIMARY): prediction for p in s.PARTICIPANTS for r in s.ROIS}
    references = {(p, r, m): target for p in s.PARTICIPANTS for r in s.ROIS for m in s.REFERENCE_MODELS}
    return targets, candidates, references


class Arithmetic(unittest.TestCase):
    def test_preserved_counterexample_uses_actual_coordinate_scores(self):
        targets, candidates, references = generated_arrays(5e153)
        key = (s.PARTICIPANTS[0], s.ROIS[0])
        scores = s.coordinate_scores(targets[key], candidates[key + (s.PRIMARY,)])
        self.assertEqual(scores["status"], "defined")
        self.assertTrue(np.isfinite(scores["r2"]).all())
        with np.errstate(over="ignore"):
            self.assertFalse(math.isfinite(float(scores["r2"].mean())))
        # Independent SSE/SST: 2*(5e153)^2 / (2*0.5^2) ~= 1e308.
        self.assertAlmostEqual(s._mean(scores["r2"]) / -1e308, 1.0)
        draw = s._score_draw(targets, candidates, references, list(range(10)), [0, 1])
        self.assertEqual(draw["status"], "defined")
        self.assertEqual(len(draw["values"]), 3)
        for family in s.FAMILIES:
            self.assertEqual(set(draw["values"][family]), set(s.ROIS))
            for value in draw["values"][family].values():
                self.assertAlmostEqual(value / -1e308, 1.0)
        json.dumps(draw, allow_nan=False)

    def test_ten_person_mean_does_not_overflow(self):
        self.assertFalse(math.isfinite(sum([-1e308] * 10) / 10))
        self.assertEqual(s._mean([-1e308] * 10), -1e308)

    def test_paired_values_are_not_separately_rounded(self):
        a = [1.0, 1.0]
        b = [1.0, math.nextafter(1.0, 0.0)]
        self.assertEqual(s._mean(a) - s._mean(b), 0.0)
        self.assertEqual(s._paired_mean(a, b), 2 ** -54)

    def test_mean_and_quantile_underflow_refuse_nonzero_as_zero(self):
        tiny = math.ulp(0.0)
        with self.assertRaises(s.ArithmeticRangeError):
            s._mean([tiny, 0.0, 0.0])
        with self.assertRaises(s.ArithmeticRangeError):
            s._linear_quantile([0.0, tiny], Fraction(1, 4))
        self.assertEqual(s._mean([tiny] * 10), tiny)
        self.assertEqual(s._mean([-tiny, tiny]), 0.0)

    def test_signed_extreme_interpolation_and_ordinary_quantile(self):
        self.assertEqual(s._linear_quantile([-1e308, 1e308], Fraction(1, 2)), 0.0)
        self.assertEqual(s._linear_quantile([-1e308, 1e308], Fraction(1, 4)), -5e307)
        for q in (0, 0.25, 0.5, 0.75, 1):
            self.assertAlmostEqual(s._linear_quantile([7, -2, 3, 11, 0], q),
                                   float(np.quantile([7, -2, 3, 11, 0], q)))

    def test_constant_resample_and_bad_reference_block_draw(self):
        args = generated_arrays()
        result = s._score_draw(*args, list(range(10)), [0, 0])
        self.assertEqual(result["status"], "undefined_coordinate_score")
        args[2][s.PARTICIPANTS[9], s.ROIS[-1], s.REFERENCE_MODELS[1]] = np.full((2, 2), np.inf)
        result = s._score_draw(*args, list(range(10)), [0, 1])
        self.assertEqual(result["status"], "undefined_coordinate_score")

    def test_exact_ten_people_and_arithmetic_failure_propagation(self):
        args = generated_arrays()
        with self.assertRaises(ValueError):
            s._score_draw(*args, [0] * 9, [0, 1])
        with patch.object(s, "_mean", side_effect=s.ArithmeticRangeError("generated")):
            result = s._score_draw(*args, list(range(10)), [0, 1])
        self.assertEqual(result["status"], "undefined_arithmetic_range")

    def test_nonfinite_and_misaligned_support_refused(self):
        for value in (math.inf, -math.inf, math.nan):
            with self.assertRaises(s.ArithmeticRangeError):
                s._mean([value])
        with self.assertRaises(ValueError):
            s._paired_mean([1, 2], [1])


class CoordinateCentering(unittest.TestCase):
    def test_single_outlier_large_offset_and_row_permutations(self):
        # n-1 zeros and one unit outlier have SSE=1, SST=(n-1)/n.
        # Hence the independent exact R2 oracle is -1/(n-1).
        for rows in (4, 1102):
            residual = np.zeros((rows, 2), dtype=np.float64)
            residual[-1] = 1.0
            offset = np.array([2.0 ** 52, -(2.0 ** 52)])
            prediction = np.broadcast_to(offset, residual.shape).copy()
            expected = float(Fraction(-1, rows - 1))
            unshifted = s.coordinate_scores(residual, np.zeros_like(residual))
            self.assertEqual(unshifted["status"], "defined")
            for shift in (0, 1, rows // 2):
                with self.subTest(rows=rows, shift=shift):
                    target = np.roll(prediction + residual, shift, axis=0)
                    result = s.coordinate_scores(target, prediction)
                    self.assertEqual(result["status"], "defined")
                    np.testing.assert_allclose(result["r2"], expected,
                                               rtol=1e-11, atol=2e-15)
                    np.testing.assert_allclose(result["r2"], unshifted["r2"],
                                               rtol=1e-11, atol=2e-15)

    def test_perfect_tiny_symmetric_targets_all_six_row_permutations(self):
        # Let s=2**-540, r=2**53-2, q=r*s. The original mean is exactly
        # zero, SSE=0 and SST=2*q*q, a normal value near 2**-973, so R2=1.
        # Anchor centering can round its mean to (r-1)*s, creating a false
        # middle residual s whose square 2**-1080 underflows in binary64.
        q = math.ldexp(float(2 ** 53 - 2), -540)
        exact_sst = 2 * Fraction(q) ** 2
        self.assertGreater(float(exact_sst), np.finfo(np.float64).tiny)
        target = np.array([[-q], [0.0], [q]], dtype=np.float64)
        permutations = ((0, 1, 2), (0, 2, 1), (1, 0, 2),
                        (1, 2, 0), (2, 0, 1), (2, 1, 0))
        for order in permutations:
            with self.subTest(order=order):
                permuted = target[list(order)]
                result = s.coordinate_scores(permuted, permuted.copy())
                self.assertEqual(result["status"], "defined")
                np.testing.assert_array_equal(result["r2"], np.array([1.0]))

    def test_mixed_coordinates_keep_corrected_denominator_during_recovery(self):
        # First column has SSE=1, SST=2/3 and R2=-1/2; the second has
        # normal exact SST=2*q*q and perfect-prediction R2=1.
        a = 2.0 ** 52
        q = math.ldexp(float(2 ** 53 - 2), -540)
        target = np.array([[a, -q], [a, 0.0], [a + 1.0, q]])
        prediction = target.copy()
        prediction[:, 0] = a
        for order in ((0, 1), (1, 0)):
            with self.subTest(column_order=order):
                result = s.coordinate_scores(target[:, list(order)],
                                             prediction[:, list(order)])
                self.assertEqual(result["status"], "defined")
                np.testing.assert_allclose(result["r2"], np.array([-0.5, 1.0])[list(order)],
                                           rtol=1e-14, atol=2e-15)

    def test_corrected_r2_overflow_cannot_fall_back_to_finite_legacy_score(self):
        a = 2.0 ** 52
        d = math.ldexp(4095.0, 500)
        # D**2 is finite, but division by the correct SST=1101/1102
        # overflows. Check the inequalities using exact supplied input values.
        exact_sse = (Fraction(d) - Fraction(2 ** 52 + 1)) ** 2
        exact_sst = Fraction(1101, 1102)
        largest = Fraction(float(np.finfo(np.float64).max))
        self.assertLess(exact_sse, largest)
        self.assertGreater(exact_sse / exact_sst, largest)
        target = np.full((1102, 1), a)
        target[-1, 0] = a + 1.0
        prediction = np.full_like(target, a)
        prediction[-1, 0] = d
        result = s.coordinate_scores(target, prediction)
        self.assertEqual(result["status"], "undefined_arithmetic_range")
        self.assertIsNone(result["r2"])

    def test_ordinary_raw_r2_is_translation_invariant(self):
        # Mean=7/2, SST=35, SSE=6, independently giving R2=29/35.
        target = np.array([[0.0], [2.0], [4.0], [8.0]])
        prediction = np.array([[1.0], [2.0], [3.0], [6.0]])
        for offset in (0.0, 2.0 ** 52, -(2.0 ** 52)):
            with self.subTest(offset=offset):
                result = s.coordinate_scores(target + offset, prediction + offset)
                self.assertEqual(result["status"], "defined")
                np.testing.assert_allclose(result["r2"], float(Fraction(29, 35)),
                                           rtol=1e-14, atol=0.0)

    def test_full_video_score_reaches_all_cells_and_uncertainty_families(self):
        metrics = importlib.import_module("n070.metrics")
        target = np.full((1102, 1), 2.0 ** 52)
        target[-1, 0] += 1.0
        prediction = np.full_like(target, 2.0 ** 52)
        expected = float(Fraction(-1, 1101))
        improvement = float(Fraction(-1102, 1101))
        scored = metrics.cell(target, {m: prediction for m in metrics.MODELS},
                              {m: target for m in s.REFERENCE_MODELS})
        self.assertEqual(scored["status"], "defined")
        self.assertAlmostEqual(scored["primary"], expected, delta=2e-14)
        cells = {(p, r): scored for p in s.PARTICIPANTS for r in s.ROIS}
        report = metrics.complete_report(cells)
        self.assertEqual(report["aggregate_status"], "defined")
        self.assertEqual(report["cell_count"], 460)
        self.assertAlmostEqual(report["aggregate"], expected, delta=2e-14)
        for value in report["paired_improvement_aggregates"].values():
            self.assertAlmostEqual(value, improvement, delta=2e-14)
        targets = dict.fromkeys(cells, target)
        candidates = {(p, r, s.PRIMARY): prediction for p, r in cells}
        references = {(p, r, m): target for p, r in cells for m in s.REFERENCE_MODELS}
        draw = s._score_draw(targets, candidates, references,
                             list(range(10)), list(range(1102)))
        self.assertEqual(draw["status"], "defined")
        self.assertEqual(set(draw["values"]), set(s.FAMILIES))
        for family, values in draw["values"].items():
            self.assertEqual(set(values), set(s.ROIS))
            oracle = expected if family == "primary_dynamic_R2" else improvement
            for value in values.values():
                self.assertAlmostEqual(value, oracle, delta=2e-14)
        json.dumps(report, allow_nan=False)
        json.dumps(draw, allow_nan=False)
        # One constant coordinate must still make the full aggregate unavailable.
        bad = metrics.cell(prediction, {m: prediction for m in metrics.MODELS},
                           {m: prediction for m in s.REFERENCE_MODELS})
        cells[s.PARTICIPANTS[0], s.ROIS[0]] = bad
        refused = metrics.complete_report(cells)
        self.assertEqual(refused["aggregate_status"], "unavailable_full_denominator")
        self.assertIsNone(refused["aggregate"])

    def test_existing_coordinate_refusal_policies_survive(self):
        cases = [
            (np.array([[1.0], [1.0]]), "undefined_constant_target_coordinate"),
            (np.array([[0.0, 1.0], [1.0, 1.0]]), "undefined_constant_target_coordinate"),
            (np.array([[0.0], [np.inf]]), "undefined_nonfinite"),
            (np.array([[0.0], [np.nan]]), "undefined_nonfinite"),
            (np.array([[-1e308], [1e308]]), "undefined_arithmetic_range"),
            (np.array([[0.0], [1e-200]]), "undefined_arithmetic_range"),
            (np.array([[2 ** 53 + 1], [2 ** 53 + 2]], dtype=np.uint64),
             "undefined_arithmetic_range"),
        ]
        for target, status in cases:
            with self.subTest(status=status, target=target):
                result = s.coordinate_scores(target, np.zeros_like(target))
                self.assertEqual(result["status"], status)
                self.assertIsNone(result["r2"])


class Orchestration(unittest.TestCase):
    """Stub per-draw computation to test the actual 20000-draw dispatcher cheaply."""

    def test_floor_is_not_weakened_for_generated_tests(self):
        for draws in (1, 19999, True):
            with self.assertRaises(ValueError):
                s.crossed_bootstrap({}, {}, {}, ["a"], {"a": "g"}, draws, 2)

    def test_full_requested_count_and_no_replacement_of_failed_draws(self):
        calls = []
        valid = {"status": "defined", "values": {f: dict.fromkeys(s.ROIS, 1.0) for f in s.FAMILIES}}

        def score(*args):
            people, indices = args[-2:]
            self.assertEqual(len(people), 10)
            # Source-equivalent adjacent videos are resampled together.
            self.assertEqual(indices.count(0), indices.count(1))
            calls.append((people.tolist(), indices))
            return {"status": "undefined_coordinate_score", "values": None} if len(calls) == 7 else valid

        with patch.object(s, "_score_draw", side_effect=score), patch.object(s, "_linear_quantile") as quantile:
            result = s.crossed_bootstrap({}, {}, {}, ["a", "b", "c"],
                                         {"a": "g", "b": "g", "c": "h"}, 20000, 81)
        self.assertEqual(len(calls), 20000)
        self.assertEqual(result["undefined_draws"], 1)
        self.assertIsNone(result["intervals"])
        quantile.assert_not_called()
        # Independently replay the first RNG calls, including order and extents.
        rng = np.random.default_rng(81)
        expected_people = rng.integers(0, 10, size=10).tolist()
        expected_groups = rng.integers(0, 2, size=2)
        self.assertEqual(calls[0], (expected_people, [i for g in expected_groups for i in ((0, 1) if g == 0 else (2,))]))

    def test_full_families_exact_bonferroni_tails_and_interval_failure(self):
        valid = {"status": "defined", "values": {f: dict.fromkeys(s.ROIS, -1e308) for f in s.FAMILIES}}
        probabilities = []

        def quantile(values, probability):
            self.assertEqual(len(values), 20000)
            probabilities.append(probability)
            return -1e308

        with patch.object(s, "_score_draw", return_value=valid), patch.object(s, "_linear_quantile", side_effect=quantile):
            result = s.crossed_bootstrap({}, {}, {}, ["a"], {"a": "g"}, 20000, 2)
        self.assertEqual(result["status"], "descriptive_uncalibrated")
        self.assertEqual(set(result["intervals"]), set(s.FAMILIES))
        self.assertEqual(len(probabilities), 3 * 46 * 2)
        self.assertEqual(set(probabilities), {Fraction(1, 1840), Fraction(1839, 1840)})
        self.assertFalse(result["refitting"])
        json.dumps(result, allow_nan=False)
        with patch.object(s, "_score_draw", return_value=valid), patch.object(s, "_linear_quantile", side_effect=s.ArithmeticRangeError("generated")):
            result = s.crossed_bootstrap({}, {}, {}, ["a"], {"a": "g"}, 20000, 2)
        self.assertEqual(result["status"], "unavailable_interval_arithmetic_range")
        self.assertIsNone(result["intervals"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
