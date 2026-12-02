"""Generated controls for strict seizure-event merging and splitting on the 10 Hz grid."""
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


class StrictTickSplitControls(unittest.TestCase):
    def test_exact_duration_preserves_event_and_raw_sample_results(self):
        references, predictions = [[2200, 5100]], [[2122, 5122]]
        original = copy.deepcopy((references, predictions))
        policy = core.recommended_policy()
        result = core.evaluate_record(references, predictions, 6000, policy)
        self.assertEqual((result["processed_reference_events"],
                          result["processed_predicted_events"],
                          result["true_positives"], result["false_positives"]),
                         (1, 1, 1, 0))
        self.assertEqual(result["event_metrics"]["f1"], 1)
        self.assertEqual((result["raw_reference_events"], result["raw_predicted_events"]), (1, 1))
        self.assertEqual((result["sample_reference_positive_ticks"],
                          result["sample_true_positive_ticks"],
                          result["sample_false_positive_ticks"],
                          result["sample_predicted_positive_ticks"]), (2900, 2900, 100, 3000))
        self.assertEqual(result["raw_event_alarm_diagnostics"]["events"], [{
            "reference_event_index": 0, "reference_duration_ticks": 2900,
            "onset_alarm_state": "continuing_alarm", "first_new_alarm_offset_ticks": None,
            "positive_overlap_ticks": 2900, "no_raw_event_overlap": False}])
        self.assertEqual((references, predictions), original)
        self.assertEqual(policy, core.recommended_policy())
        self.assertEqual(policy["maximum_event_seconds"], 300)

    def test_hypothesis_split_counts_at_exact_tick_boundaries(self):
        # Independent ceiling-count oracle, including exact long multiples.
        cases = [(2999, 1), (3000, 1), (3001, 2), (5999, 2),
                 (6000, 2), (6001, 3), (9000, 3), (9001, 4)]
        for start in (0, 1, 2122, 2123, 10002):
            for length, expected in cases:
                with self.subTest(start=start, length=length):
                    result = core.evaluate_record([], [[start, start + length]],
                        start + length + 1, core.recommended_policy())
                    self.assertEqual(result["processed_predicted_events"], expected)
                    self.assertEqual(result["false_positives"], expected)
                    self.assertEqual(result["raw_predicted_events"], 1)
                    self.assertEqual(result["sample_false_positive_ticks"], length)

    def test_reference_splits_retain_touching_chunks_and_partial_remainder(self):
        chunks = {
            2999: [[2122, 5121]],
            3000: [[2122, 5122]],
            3001: [[2122, 5122], [5122, 5123]],
            5999: [[2122, 5122], [5122, 8121]],
            6000: [[2122, 5122], [5122, 8122]],
            6001: [[2122, 5122], [5122, 8122], [8122, 8123]],
            9000: [[2122, 5122], [5122, 8122], [8122, 11122]],
            9001: [[2122, 5122], [5122, 8122], [8122, 11122], [11122, 11123]],
        }
        for length, expected in chunks.items():
            intervals = [[2122, 2122 + length]]
            original = copy.deepcopy(intervals)
            with self.subTest(length=length):
                self.assertEqual(core._split_event_intervals_ticks(intervals, 3000), expected)
                result = core.evaluate_record(intervals, intervals, 2123 + length,
                                              core.recommended_policy())
                self.assertEqual((result["processed_reference_events"], result["true_positives"]),
                                 (len(expected), len(expected)))
                self.assertEqual(result["false_positives"], 0)
                self.assertEqual(result["event_metrics"]["f1"], 1)
                self.assertEqual(result["sample_true_positive_ticks"], length)
                self.assertEqual(intervals, original)

    def test_exact_merge_then_split_preserves_raw_gaps(self):
        # The 899-tick gap merges; 900 and 901 do not. The merged span then
        # straddles 3000 ticks, although each original event is shorter.
        for gap, end, expected in [(899, 5121, 1), (899, 5122, 1),
                                   (899, 5123, 2), (900, 5123, 2),
                                   (901, 5123, 2)]:
            intervals = [[2122, 3122], [3122 + gap, end]]
            original = copy.deepcopy(intervals)
            positive_ticks = 1000 + end - (3122 + gap)
            with self.subTest(gap=gap, end=end):
                result = core.evaluate_record(intervals, intervals, 6000,
                                              core.recommended_policy())
                self.assertEqual((result["processed_reference_events"],
                                  result["processed_predicted_events"], result["true_positives"]),
                                 (expected, expected, expected))
                self.assertEqual(result["false_positives"], 0)
                self.assertEqual((result["raw_reference_events"], result["raw_predicted_events"]), (2, 2))
                self.assertEqual(result["sample_true_positive_ticks"], positive_ticks)
                self.assertEqual(result["sample_false_positive_ticks"], 0)
                self.assertEqual(len(result["raw_event_alarm_diagnostics"]["events"]), 2)
                self.assertEqual(intervals, original)

    def test_low_level_decimal_maximum_uses_exact_ticks(self):
        policy = core.recommended_policy()
        policy.update(maximum_event_seconds=0.1, merge_gap_seconds=0,
                      tolerance_start_seconds=0, tolerance_end_seconds=0)
        for start in (0, 2122):
            with self.subTest(start=start):
                intervals = [[start, start + 3]]
                result = core.evaluate_record(intervals, intervals, start + 4, policy)
                self.assertEqual((result["processed_reference_events"],
                                  result["processed_predicted_events"],
                                  result["true_positives"], result["false_positives"]), (3, 3, 3, 0))
                self.assertEqual(result["sample_true_positive_ticks"], 3)


if __name__ == "__main__":
    unittest.main()
