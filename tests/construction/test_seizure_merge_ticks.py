"""Generated controls for strict seizure-event merging on the admitted 10 Hz grid."""
from __future__ import annotations

import copy
import importlib.util
from pathlib import Path
import unittest


PACKAGE = (Path(__file__).resolve().parents[2]
           / "benchmarks/neural/NEURAL-009/implementations/seizure-events-v1")
SPEC = importlib.util.spec_from_file_location("neural009_merge_test_core", PACKAGE / "core.py")
core = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(core)


class StrictTickMergeControls(unittest.TestCase):
    def test_default_exact_gap_preserves_two_false_alarms(self):
        result = core.evaluate_record([], [[380, 382], [1282, 1284]],
                                      2000, core.recommended_policy())
        self.assertEqual(result["processed_predicted_events"], 2)
        self.assertEqual(result["false_positives"], 2)
        self.assertEqual(result["event_metrics"]["false_alarms_per_24_observed_hours"], 864)
        self.assertEqual(result["sample_false_positive_ticks"], 4)

    def test_both_sides_straddle_strict_gap_across_decimal_origins(self):
        # Hand-selected 899/900/901-tick gaps have one/two/two processed events.
        # Changing the absolute origin must not change those decisions.
        for shift in range(10):
            for gap, expected in [(899, 1), (900, 2), (901, 2)]:
                intervals = [[380 + shift, 382 + shift],
                             [382 + shift + gap, 384 + shift + gap]]
                original = copy.deepcopy(intervals)
                with self.subTest(shift=shift, gap=gap):
                    result = core.evaluate_record(intervals, intervals, 2000,
                                                  core.recommended_policy())
                    self.assertEqual(result["processed_reference_events"], expected)
                    self.assertEqual(result["processed_predicted_events"], expected)
                    self.assertEqual(result["true_positives"], expected)
                    self.assertEqual(result["false_positives"], 0)
                    self.assertEqual(result["raw_reference_events"], 2)
                    self.assertEqual(result["sample_true_positive_ticks"], 4)
                    self.assertEqual(len(result["raw_event_alarm_diagnostics"]["events"]), 2)
                    self.assertEqual(intervals, original)

    def test_decimal_low_level_gap_retains_exact_boundary(self):
        policy = core.recommended_policy()
        policy["merge_gap_seconds"] = 0.1
        for start, expected in [(2, 1), (3, 2), (4, 2)]:
            with self.subTest(start=start):
                result = core.evaluate_record([], [[0, 2], [start, start + 2]], 10, policy)
                self.assertEqual(result["false_positives"], expected)
                self.assertEqual(result["sample_false_positive_ticks"], 4)

    def test_zero_gap_keeps_touching_events_separate(self):
        policy = core.recommended_policy()
        policy["merge_gap_seconds"] = 0
        result = core.evaluate_record([], [[0, 2], [2, 4]], 10, policy)
        self.assertEqual(result["processed_predicted_events"], 2)
        self.assertEqual(result["sample_predicted_positive_ticks"], 4)

    def test_chain_merge_stops_at_exact_gap(self):
        result = core.evaluate_record([], [[380, 382], [1281, 1283], [2183, 2185]],
                                      3000, core.recommended_policy())
        self.assertEqual(result["raw_predicted_events"], 3)
        self.assertEqual(result["processed_predicted_events"], 2)
        self.assertEqual(result["false_positives"], 2)
        self.assertEqual(result["sample_false_positive_ticks"], 6)


if __name__ == "__main__":
    unittest.main()
