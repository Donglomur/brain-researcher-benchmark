"""Generated range controls for dynamic R2 and retained prior Pearson diagnostics."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("range_metrics", Path(__file__).with_name("metrics.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class DynamicRangeControls(unittest.TestCase):
    def test_tiny_varying_truth_is_not_misclassified_as_constant(self):
        for scale in (1e-200, float.fromhex("0x0.0000000000001p-1022")):
            with self.subTest(scale=scale):
                perfect = m.score_case("wheel-speed", [0.0, scale], [0.0, scale])
                wrong = m.score_case("wheel-speed", [0.0, scale], [0.0, 0.0])
                self.assertEqual(perfect["metrics"]["r2_flattened"]["value"], 1.0)
                self.assertEqual(wrong["metrics"]["r2_flattened"]["value"], -1.0)
                self.assertEqual(perfect["undefined_output_indices"], [])

    def test_finite_large_r2_and_uniform_mean_survive_squared_overflow(self):
        score = m.score_case("wheel-speed", [[-1.0, -1.0], [1.0, 1.0]],
                            [[1e154, 1e154], [1e154, 1e154]])
        self.assertEqual(score["metrics"]["r2_flattened"]["value"], -1e308)
        self.assertEqual(score["metrics"]["r2_uniform_output_strict"]["value"], -1e308)
        self.assertEqual(score["reduction_difference"], 0.0)

    def test_complete_session_animal_means_do_not_overflow_their_sum(self):
        score = m.score_case("wheel-speed", [-1.0, 1.0], [1e154, 1e154])
        cases = [dict(case_id=str(i), session="s" + str(i), animal="a" + str(i),
                      target="wheel-speed", region="CA1", condition="generated")
                 for i in range(3)]
        result = m.summarize_group(cases, {str(i): score for i in range(3)}, "r2_flattened")
        self.assertTrue(result["complete_support"])
        self.assertEqual(result["equal_session_diagnostic"], -1e308)
        self.assertEqual(result["equal_animal_diagnostic"], -1e308)

    def test_constant_and_unrepresentable_scores_remain_undefined(self):
        constant = m.score_case("wheel-speed", [1.0, 1.0], [0.0, 0.0])
        self.assertEqual(constant["metrics"]["r2_flattened"]["undefined_reason"], "constant_truth")
        huge = m.score_case("wheel-speed", [-1e-200, 1e-200], [1e308, 1e308])
        self.assertEqual(huge["metrics"]["r2_flattened"]["undefined_reason"], "nonfinite_arithmetic")

    def test_ordinary_distinct_reductions_are_preserved(self):
        score = m.score_case("wheel-speed", [[0, 100], [2, 102]], [[1, 101], [1, 101]])
        self.assertEqual(score["metrics"]["r2_flattened"]["value"], 1 - 4 / 10004)
        self.assertEqual(score["metrics"]["r2_uniform_output_strict"]["value"], 0)
        self.assertIsNone(score["original_panel_reduction"])


class PriorRangeControls(unittest.TestCase):
    def test_adjacent_prior_probabilities_retain_perfect_correlation(self):
        # These are exact adjacent binary64 probabilities, with gap 2**-54.
        truth = [float.fromhex("0x1.fffffffffffffp-2"), 0.5]
        for prediction, expected in (([0, 1], 1.0), ([1, 0], -1.0)):
            with self.subTest(prediction=prediction):
                metric = m.score_case("prior", truth, prediction)["metrics"]["pearson"]
                self.assertAlmostEqual(metric["value"], expected, places=15)
                self.assertIsNone(metric["undefined_reason"])

    def test_translation_preserves_nontrivial_four_trial_correlation(self):
        low = float.fromhex("0x1.fffffffffffffp-2")
        # Centered contrasts are proportional to [-3, 1, 1, 1] and
        # [-1, 3, -1, -1]: dot product 4, squared norms 12, hence r=1/3.
        for truth in ([low, 0.5, 0.5, 0.5], [-1, 0, 0, 0]):
            with self.subTest(truth=truth):
                metric = m.score_case("prior", truth, [0, 1, 0, 0])["metrics"]["pearson"]
                self.assertAlmostEqual(metric["value"], 1 / 3, places=15)
                self.assertIsNone(metric["undefined_reason"])

    def test_finite_tiny_and_extreme_spans_remain_defined(self):
        tiny = float.fromhex("0x0.0000000000001p-1022")
        largest = float.fromhex("0x1.fffffffffffffp+1023")
        previous = float.fromhex("0x1.ffffffffffffep+1023")
        for truth in ([0.0, tiny], [-largest, largest], [previous, largest]):
            with self.subTest(truth=truth):
                metric = m.score_case("prior", truth, [0, 1])["metrics"]["pearson"]
                self.assertAlmostEqual(metric["value"], 1.0, places=15)
                self.assertIsNone(metric["undefined_reason"])

    def test_constant_and_single_trial_policies_are_preserved(self):
        tiny = float.fromhex("0x0.0000000000001p-1022")
        for truth, prediction in (([0.5, 0.5], [0, 1]),
                                  ([0, 1], [0.5, 0.5]),
                                  ([tiny, tiny], [0, 1])):
            with self.subTest(truth=truth, prediction=prediction):
                metric = m.score_case("prior", truth, prediction)["metrics"]["pearson"]
                self.assertIsNone(metric["value"])
                self.assertEqual(metric["undefined_reason"], "constant_truth_or_prediction")
        metric = m.score_case("prior", [0.5], [0.25])["metrics"]["pearson"]
        self.assertIsNone(metric["value"])
        self.assertEqual(metric["undefined_reason"], "fewer_than_two_trials")

    def test_corrected_prior_reaches_complete_group_diagnostics(self):
        truth = [float.fromhex("0x1.fffffffffffffp-2"), 0.5]
        score = m.score_case("prior", truth, [0, 1])
        cases = [dict(case_id="prior-case", session="s", animal="a",
                      target="prior", region="CA1", condition="generated")]
        report = m.summarize_group(cases, {"prior-case": score}, "pearson")
        self.assertTrue(report["complete_support"])
        self.assertEqual(report["complete_sessions"], 1)
        self.assertAlmostEqual(report["rows"][0]["value"], 1.0, places=15)
        self.assertAlmostEqual(report["equal_session_diagnostic"], 1.0, places=15)
        self.assertAlmostEqual(report["equal_animal_diagnostic"], 1.0, places=15)
        self.assertIsNone(report["original_panel_aggregation"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
