"""Generated complete-support range controls; no data, decoder or model run."""
import importlib.util
import math
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("range_panel", HERE / "panel.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def support():
    return {"schema": "marble_figure5d_support_v1", "task_id": m.endpoint.TASK_ID,
            "panel": "Figure 5d", "animal": "rat1", "unit": "m",
            "source_sha256": "a" * 64,
            "training_row_ids": ["fit/" + str(i) for i in range(36)],
            "query_row_ids": ["query/" + str(i) for i in range(2000)]}


def summarize(predictions):
    s = support()
    return m.endpoint.error_summary(s, predictions,
            {"row_ids": s["query_row_ids"], "position_m": [0.0] * 2000})


class NumericalRangeControls(unittest.TestCase):
    def test_adjacent_represented_errors_have_exact_moments(self):
        epsilon = 2.0 ** -52
        values = [1.0] * 1000 + [1.0 + epsilon] * 1000
        for errors in (values, values[::-1], [1.0, 1.0 + epsilon] * 1000):
            with self.subTest(first=errors[0], second=errors[1]):
                result = summarize(errors)
                # Exact mean is 1 + 2**-53, a tie rounding to even 1.
                self.assertEqual(result["mean_absolute_error_m"], 1.0)
                self.assertEqual(result["absolute_error_sd_population_m"], epsilon / 2)
                self.assertTrue(math.isclose(
                    result["absolute_error_sd_sample_m"],
                    (epsilon / 2) * math.sqrt(2000 / 1999),
                    rel_tol=2e-15, abs_tol=0.0))

    def test_signed_panel_means_round_once(self):
        s = support()
        values = [1.0] * 1000 + [1.0 + 2.0 ** -52] * 1000
        predictions = {"marble": values, "cebra-time": [0.0] * 2000,
                       "cebra-behaviour": [2 * value for value in values]}
        result = m.summarize_panel(s, predictions,
                {"row_ids": s["query_row_ids"], "position_m": [0.0] * 2000})
        comparisons = result["paired_descriptive_comparisons"]
        self.assertEqual(comparisons["marble_minus_cebra-time"]
                         ["mean_absolute_error_difference_m"], 1.0)
        self.assertEqual(comparisons["marble_minus_cebra-behaviour"]
                         ["mean_absolute_error_difference_m"], -1.0)
        self.assertIsNone(result["scientific_improvement_awarded"])

    def test_subnormal_variance_uses_scaled_square_root(self):
        a = 3 * 2.0 ** -537
        result = summarize([0.0] * 1000 + [a] * 1000)
        # Variance is exactly 9 * 2**-1076, or 2.25 minimum subnormal units.
        self.assertEqual(result["mean_absolute_error_m"], a / 2)
        self.assertEqual(result["absolute_error_sd_population_m"], a / 2)
        self.assertTrue(math.isclose(result["absolute_error_sd_sample_m"],
                        (a / 2) * math.sqrt(2000 / 1999), rel_tol=2e-15, abs_tol=0.0))
        tiny = math.ulp(0.0)
        balanced = summarize([0.0] * 1000 + [tiny] * 1000)
        self.assertEqual(balanced["mean_absolute_error_m"], 0.0)
        self.assertEqual(balanced["absolute_error_sd_population_m"], 0.0)
        self.assertEqual(balanced["absolute_error_sd_sample_m"], tiny)
        sparse = summarize([0.0] * 1999 + [tiny])
        self.assertEqual(sparse["absolute_error_sd_population_m"], 0.0)
        self.assertEqual(sparse["absolute_error_sd_sample_m"], 0.0)

    def test_constants_cancellation_and_finite_refusals_remain(self):
        for value in (0.0, -0.0, 1.0, 1e308):
            with self.subTest(constant=value):
                result = summarize([value] * 2000)
                self.assertEqual(result["mean_absolute_error_m"], abs(value))
                self.assertEqual(result["absolute_error_sd_population_m"], 0.0)
                self.assertEqual(result["absolute_error_sd_sample_m"], 0.0)
                if value == 0:
                    self.assertEqual(math.copysign(1.0, result["mean_absolute_error_m"]), 1.0)
        self.assertEqual(m.endpoint.finite_mean([1e308] * 1000 + [-1e308] * 1000), 0.0)
        for value in (math.inf, -math.inf, math.nan):
            with self.subTest(nonfinite=value), self.assertRaises(ValueError):
                summarize([value] * 2000)
            with self.subTest(mean_nonfinite=value), self.assertRaises(ValueError):
                m.endpoint.finite_mean([value] * 2000)
        # Finite inputs whose absolute-error subtraction overflows still fail.
        import numpy as np
        s = support()
        with np.errstate(over="ignore"), self.assertRaisesRegex(ValueError, "absolute error overflow"):
            m.endpoint.error_summary(s, [1e308] * 2000,
                {"row_ids": s["query_row_ids"], "position_m": [-1e308] * 2000})

    def test_finite_mean_survives_total_overflow(self):
        result = summarize([1e308] * 2000)
        self.assertEqual(result["mean_absolute_error_m"], 1e308)
        self.assertEqual(result["absolute_error_sd_population_m"], 0.0)
        self.assertEqual(result["absolute_error_sd_sample_m"], 0.0)

    def test_varying_tiny_errors_do_not_become_zero_deviation(self):
        result = summarize([0.0] * 1000 + [2e-200] * 1000)
        self.assertEqual(result["mean_absolute_error_m"], 1e-200)
        self.assertAlmostEqual(result["absolute_error_sd_population_m"] / 1e-200, 1.0)
        self.assertAlmostEqual(result["absolute_error_sd_sample_m"] / 1e-200,
                               math.sqrt(2000 / 1999))

    def test_large_varying_errors_keep_finite_deviation_and_panel_mean(self):
        s = support()
        predictions = {"cebra-time": [0.0] * 2000,
                       "cebra-behaviour": [0.0] * 2000,
                       "marble": [0.0] * 1000 + [1e308] * 1000}
        result = m.summarize_panel(s, predictions,
                 {"row_ids": s["query_row_ids"], "position_m": [0.0] * 2000})
        score = result["method_scores"]["marble"]
        self.assertEqual(score["mean_absolute_error_m"], 5e307)
        self.assertEqual(score["absolute_error_sd_population_m"], 5e307)
        pair = result["paired_descriptive_comparisons"]["marble_minus_cebra-time"]
        self.assertEqual(pair["mean_absolute_error_difference_m"], 5e307)
        self.assertEqual(pair["paired_rows"], 2000)
        self.assertIsNone(result["scientific_improvement_awarded"])

    def test_normal_last_row_closed_form_is_unchanged(self):
        result = summarize([0.0] * 1999 + [2000.0])
        self.assertEqual(result, {"samples": 2000, "mean_absolute_error_m": 1.0,
            "absolute_error_sd_population_m": math.sqrt(1999),
            "absolute_error_sd_sample_m": math.sqrt(2000)})


if __name__ == "__main__":
    unittest.main(verbosity=2)
