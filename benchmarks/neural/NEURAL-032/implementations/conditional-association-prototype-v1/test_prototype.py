"""Generated-only independent controls; no authentic benchmark qualification."""
import copy
from fractions import Fraction
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fixtures import (
    BETA_NAMES, MICE, TINY, MAX_FINITE, exact_bits, nearest_bits,
    expected_terms, factorial_rows, known_weighted_bundle,
    all_undefined_bundle, candidate_slots, optional_intercept_overflow_rows,
)
from n032_exact_prototype import core, grading


class Binary64Controls(unittest.TestCase):
    def test_decode_known_finite_values(self):
        cases = {
            "0000000000000000": Fraction(0),
            "8000000000000000": Fraction(0),
            "3ff0000000000000": Fraction(1),
            "bff0000000000000": Fraction(-1),
            "0000000000000001": TINY,
            "0010000000000000": Fraction(1, 1 << 1022),
            "7fefffffffffffff": MAX_FINITE,
        }
        for bits, expected in cases.items():
            with self.subTest(bits=bits):
                result = core.fraction_from_bits(bits)
                self.assertIsInstance(result, Fraction)
                self.assertEqual(result, expected)

    def test_decode_rejects_nonfinite_or_noncanonical_encoding(self):
        bad = ("7ff0000000000000", "fff0000000000000", "7ff8000000000000",
               "3ff000000000000A", "000000000000000", "00000000000000000",
               "000000000000000g", " 0000000000000000", 0, True, b"0000000000000000")
        for value in bad:
            with self.subTest(value=value), self.assertRaises(ValueError):
                core.fraction_from_bits(value)

    def test_round_normal_ties_to_even(self):
        cases = (
            (Fraction(1) + Fraction(1, 1 << 53), "3ff0000000000000"),
            (Fraction(1) + Fraction(3, 1 << 53), "3ff0000000000002"),
            (-Fraction(1) - Fraction(1, 1 << 53), "bff0000000000000"),
            (-Fraction(1) - Fraction(3, 1 << 53), "bff0000000000002"),
        )
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(core.round_fraction_to_bits(value), expected)

    def test_round_subnormal_ties_and_normal_boundary(self):
        cases = (
            (Fraction(0), "0000000000000000"),
            (TINY / 2, "0000000000000000"),
            (-TINY / 2, "0000000000000000"),
            (TINY, "0000000000000001"),
            (3 * TINY / 2, "0000000000000002"),
            (-3 * TINY / 2, "8000000000000002"),
            (Fraction((1 << 53) - 1, 1 << 1075), "0010000000000000"),
            (Fraction((1 << 53) - 3, 1 << 1075), "000ffffffffffffe"),
        )
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(core.round_fraction_to_bits(value), expected)

    def test_round_overflow_threshold_without_saturation(self):
        threshold = MAX_FINITE + (1 << 970)
        self.assertEqual(core.round_fraction_to_bits(threshold - 1), "7fefffffffffffff")
        self.assertEqual(core.round_fraction_to_bits(-threshold + 1), "ffefffffffffffff")
        for value in (threshold, -threshold, Fraction(1 << 1024)):
            with self.subTest(value=value), self.assertRaises(OverflowError):
                core.round_fraction_to_bits(value)

    def test_round_non_dyadic_values_matches_independent_conversion(self):
        for value in (Fraction(18, 19), Fraction(20, 19), Fraction(-1, 19), Fraction(1, 19)):
            with self.subTest(value=value):
                self.assertEqual(core.round_fraction_to_bits(value), nearest_bits(value))


class FitControls(unittest.TestCase):
    def assert_defined_fit(self, result, rows, mice, expected, *, wrss=Fraction(0)):
        self.assertEqual(result["status"], "defined")
        self.assertIsNone(result["reason"])
        self.assertEqual(result["rank"], 5)
        self.assertEqual(result["df"], len(rows) - len(mice) - 5)
        self.assertEqual(result["n_rows"], len(rows))
        self.assertEqual(result["mouse_order"], mice)
        self.assertEqual(result["row_ids"], sorted(row["row_id"] for row in rows))
        self.assertEqual(result["counts"], {
            mouse: sum(row["mouse_id"] == mouse for row in rows) for mouse in mice
        })
        self.assertEqual(result["terms"], expected)
        self.assertEqual(list(result["terms"]), list(expected))
        self.assertTrue(all(isinstance(value, Fraction) for value in result["terms"].values()))
        self.assertEqual(result["term_bits"], {
            name: nearest_bits(value) for name, value in expected.items()
        })
        self.assertEqual(result["wrss"], {
            "status": "defined", "exact": wrss, "bits": nearest_bits(wrss)
        })

    def test_factorial_recovers_all_27_terms_and_zero_residual(self):
        rows, mice, betas = factorial_rows()
        result = core.fit(rows, mice)
        self.assertEqual(len(rows), 320)
        self.assertEqual(len(result["terms"]), 27)
        self.assert_defined_fit(result, rows, mice, expected_terms(mice, betas))
        self.assertEqual(result["df"], 295)
        self.assertEqual(result["terms"]["slope_local_basal"], 2)
        self.assertEqual(result["terms"]["slope_local_apical"], 8)

    def test_equal_mouse_weighting_and_all_exact_deletion_deltas(self):
        rows, mice, _ = factorial_rows(heterogeneous=True, repeat_high=True)
        expected = known_weighted_bundle()
        result = core.leave_one_mouse_out(rows, mice)
        self.assertEqual(len(rows), 448)
        self.assertEqual(result["full"]["counts"][MICE[-1]], 144)
        self.assertEqual(result["full"]["terms"]["beta_local"], Fraction(1))
        self.assertNotEqual(result["full"]["terms"]["beta_local"], Fraction(9, 7))
        self.assert_defined_fit(
            result["full"], rows, mice, expected["full"]["terms"], wrss=Fraction(1)
        )
        self.assertEqual(set(result["deletions"]), set(mice))
        for omitted, oracle in expected["deletions"].items():
            with self.subTest(omitted=omitted):
                actual = result["deletions"][omitted]
                self.assertEqual(actual["status"], "defined")
                self.assertIsNone(actual["reason"])
                self.assertEqual(actual["terms"], oracle["terms"])
                self.assertEqual(actual["term_bits"], oracle["term_bits"])
                self.assertEqual(actual["fit"], oracle["fit"])
                self.assertEqual(len(actual["terms"]), 10)
                self.assertEqual(
                    actual["terms"]["delta:beta_local"],
                    Fraction(-1, 19) if int(omitted[1:]) >= 10 else Fraction(1, 19)
                )

    def test_rank_failure_and_empty_mouse_keep_null_df(self):
        rows, mice, _ = factorial_rows("rank_deficient")
        result = core.fit(rows, mice)
        self.assertEqual(result["status"], "undefined")
        self.assertEqual(result["reason"], "rank_deficient")
        self.assertEqual(result["rank"], 3)
        self.assertIsNone(result["df"])
        self.assertIsNone(result["terms"])
        self.assertIsNone(result["term_bits"])
        complete, mice, _ = factorial_rows()
        selected = [row for row in complete if row["mouse_id"] != mice[-1]]
        missing = core.fit(selected, mice)
        self.assertEqual(missing["status"], "undefined")
        self.assertEqual(missing["reason"], "empty_mouse_support")
        self.assertEqual(missing["counts"][mice[-1]], 0)
        self.assertEqual(missing["mouse_order"], mice)
        self.assertIsNone(missing["rank"])
        self.assertIsNone(missing["df"])

    def test_deleting_only_overlap_mouse_preserves_rank_failure(self):
        rows, mice, betas = factorial_rows(single_overlap=True)
        result = core.leave_one_mouse_out(rows, mice)
        self.assertEqual(len(rows), 168)
        self.assert_defined_fit(result["full"], rows, mice, expected_terms(mice, betas))
        self.assertEqual(set(result["deletions"]), set(mice))
        failed = result["deletions"][mice[0]]
        self.assertEqual(failed["status"], "undefined")
        self.assertEqual(failed["reason"], "rank_deficient")
        self.assertEqual(failed["fit"]["rank"], 4)
        self.assertEqual(failed["fit"]["n_rows"], 152)
        self.assertIsNone(failed["fit"]["df"])
        self.assertIsNone(failed["terms"])
        self.assertIsNone(failed["term_bits"])
        for omitted in mice[1:]:
            with self.subTest(omitted=omitted):
                slot = result["deletions"][omitted]
                self.assertEqual(slot["status"], "defined")
                self.assertEqual(slot["fit"]["n_rows"], 160)
                self.assertEqual(slot["fit"]["df"], 136)

    def test_exact_adversarial_designs_preserve_native_coordinates(self):
        for mode in ("near_collinear", "tiny_scale", "native_cancellation"):
            with self.subTest(mode=mode):
                rows, mice, betas = factorial_rows(mode)
                result = core.fit(rows, mice)
                self.assert_defined_fit(result, rows, mice, expected_terms(mice, betas))

    def test_unreportable_coefficient_retains_rank_and_all_prerequisite_slots(self):
        rows, mice, _ = factorial_rows("overflow_coefficient")
        result = core.leave_one_mouse_out(rows, mice)
        full = result["full"]
        self.assertEqual(full["status"], "undefined")
        self.assertEqual(full["reason"], "unrepresentable_reference_output")
        self.assertEqual(full["rank"], 5)
        self.assertEqual(full["df"], 295)
        self.assertIsNone(full["terms"])
        self.assertIsNone(full["term_bits"])
        self.assertEqual(set(result["deletions"]), set(mice))
        for slot in result["deletions"].values():
            self.assertEqual(slot, {
                "fit": None, "terms": None, "term_bits": None,
                "status": "prerequisite_primary_undefined",
                "reason": "unrepresentable_reference_output",
            })

    def test_unreportable_wrss_does_not_erase_defined_primary(self):
        rows, mice, betas = factorial_rows("huge_residual")
        result = core.fit(rows, mice)
        self.assertEqual(result["status"], "defined")
        self.assertEqual(result["rank"], 5)
        self.assertEqual(result["df"], 295)
        self.assertEqual(result["terms"], expected_terms(mice, betas, zero_alpha=True))
        self.assertTrue(all(bits == "0000000000000000" for bits in result["term_bits"].values()))
        self.assertEqual(result["wrss"], {
            "status": "unreportable", "exact": Fraction(1 << 2046), "bits": None
        })


    def test_optional_deletion_intercept_overflow_preserves_required_family(self):
        rows, mice, gammas = optional_intercept_overflow_rows()
        result = core.leave_one_mouse_out(rows, mice)
        zero_betas = {name: Fraction(0) for name in BETA_NAMES}
        full_terms = expected_terms(mice, zero_betas, zero_alpha=True)
        full = result["full"]
        self.assertEqual(full["status"], "defined")
        self.assertIsNone(full["reason"])
        self.assertEqual(full["rank"], 5)
        self.assertEqual(full["df"], 295)
        self.assertEqual(full["n_rows"], 320)
        self.assertEqual(full["terms"], full_terms)
        self.assertEqual(full["term_bits"], {
            name: "0000000000000000" for name in full_terms
        })
        self.assertEqual(full["wrss"], {
            "status": "unreportable", "exact": Fraction(1 << 2044), "bits": None
        })
        self.assertEqual(set(result["deletions"]), set(mice))
        candidate = {}
        for omitted in mice:
            with self.subTest(omitted=omitted):
                slope = -gammas[omitted] / 19
                # Optional raw-coordinate alpha = -H * slope is not reportable.
                self.assertGreater(abs(Fraction(1 << 1023) * slope), MAX_FINITE)
                expected = dict(zero_betas, beta_baseline_log=slope)
                expected.update({
                    f"delta:{name}": expected[name] for name in BETA_NAMES
                })
                expected_bits = {
                    name: nearest_bits(value) for name, value in expected.items()
                }
                slot = result["deletions"][omitted]
                self.assertEqual(slot["status"], "defined")
                self.assertIsNone(slot["reason"])
                self.assertEqual(slot["terms"], expected)
                self.assertEqual(slot["term_bits"], expected_bits)
                self.assertEqual(len(slot["terms"]), 10)
                nested = slot["fit"]
                self.assertEqual(nested["status"], "undefined")
                self.assertEqual(nested["reason"], "unrepresentable_reference_output")
                self.assertEqual(nested["rank"], 5)
                self.assertEqual(nested["df"], 280)
                self.assertEqual(nested["n_rows"], 304)
                self.assertEqual(nested["mouse_order"], [m for m in mice if m != omitted])
                self.assertIsNone(nested["terms"])
                self.assertIsNone(nested["term_bits"])
                # Use the algebraic oracle's bits, never copy output into candidate.
                candidate[omitted] = {
                    "status": "defined", "reason": None, "terms": expected_bits
                }
        grade = grading.grade_deletions(candidate, result)
        self.assertEqual(grade["status"], "graded")
        self.assertTrue(grade["agreement"])
        self.assertEqual(grade["defined_count"], 20)
        self.assertEqual(set(grade["slots"]), set(mice))
        magnitude = Fraction(1 << 51, 19)
        expected_error = abs(Fraction.from_float(float(magnitude)) - magnitude) / (
            Fraction(1, 10**9) + magnitude / 10**7
        )
        self.assertEqual(grade["exact_error"], expected_error)
        for slot_grade in grade["slots"].values():
            self.assertTrue(slot_grade["agreement"])
            self.assertTrue(slot_grade["status_match"])
            self.assertTrue(slot_grade["reason_match"])
            self.assertIsNotNone(slot_grade["grade"])
            self.assertEqual(slot_grade["grade"]["exact_error"], expected_error)

    def test_identity_preserving_row_reorder_has_identical_fit(self):
        rows, mice, _ = factorial_rows()
        result = core.fit(rows, mice)
        self.assertEqual(core.fit(list(reversed(rows)), mice), result)

    def test_malformed_rows_rejected_before_support_or_algebra(self):
        rows, mice, _ = factorial_rows()
        changed = []
        for key, value in (
            ("row_id", rows[1]["row_id"]), ("mouse_id", "unknown"),
            ("compartment", "neither"), ("local_bits", "7ff8000000000000"),
            ("row_id", True), ("response_bits", 1),
        ):
            bad = copy.deepcopy(rows)
            bad[0][key] = value
            changed.append(bad)
        bad = copy.deepcopy(rows)
        bad[0]["unrequested"] = 1
        changed.append(bad)
        bad = copy.deepcopy(rows)
        del bad[0]["movement_bits"]
        changed.append(bad)
        # A missing mouse must not short-circuit admission of a malformed row.
        bad = [dict(row) for row in rows if row["mouse_id"] != mice[-1]]
        bad[0]["local_bits"] = "7ff0000000000000"
        changed.append(bad)
        for index, bad in enumerate(changed):
            with self.subTest(case=index), self.assertRaises(ValueError):
                core.fit(bad, mice)
        for bad_order in (mice[:18], mice[:-1] + [mice[0]], mice[:-1] + [True]):
            with self.subTest(order=bad_order), self.assertRaises(ValueError):
                core.fit(rows, bad_order)


class GradingControls(unittest.TestCase):
    def test_primary_exact_discrepancies_and_numerical_threshold(self):
        reference = {"term": Fraction(0)}
        for value, agreement in ((Fraction(1, 1 << 30), True),
                                 (Fraction(1, 1 << 29), False)):
            with self.subTest(value=value):
                result = grading.grade_terms({"term": exact_bits(value)}, reference)
                self.assertEqual(result["agreement"], agreement)
                self.assertEqual(result["discrepancies"], {"term": value})
                self.assertEqual(result["tolerances"], {"term": Fraction(1, 10**9)})
                self.assertEqual(result["exact_error"], value * 10**9)

    def test_primary_positive_exact_error_survives_display_underflow(self):
        reference = Fraction(1, 1 << 2000)
        result = grading.grade_terms({"tiny": "0000000000000000"}, {"tiny": reference})
        expected = reference / (Fraction(1, 10**9) + reference / 10**7)
        self.assertTrue(result["agreement"])
        self.assertEqual(result["exact_error"], expected)
        self.assertGreater(result["exact_error"], 0)
        self.assertEqual(result["error_bits"], "0000000000000000")
        self.assertEqual(result["error_display_status"], "finite")
        self.assertEqual(result["discrepancies"]["tiny"], -reference)

    def test_primary_display_overflow_is_not_a_pass(self):
        result = grading.grade_terms({"term": "7fefffffffffffff"}, {"term": Fraction(0)})
        self.assertFalse(result["agreement"])
        self.assertEqual(result["exact_error"], MAX_FINITE * 10**9)
        self.assertEqual(result["error_display_status"], "above_binary64_max")
        self.assertIsNone(result["error_bits"])

    def test_primary_rejects_empty_missing_extra_and_noncanonical_terms(self):
        with self.assertRaises(ValueError):
            grading.grade_terms({}, {})
        reference = {"term": Fraction(1)}
        for candidate in ({}, {"term": "3ff0000000000000", "extra": "0000000000000000"}):
            with self.subTest(candidate=candidate), self.assertRaises(ValueError):
                grading.grade_terms(candidate, reference)
        for value in ("8000000000000000", "7ff0000000000000", "7ff8000000000000",
                      "3ff000000000000A", "000000000000000", True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                grading.grade_terms({"term": value}, reference)

    def test_wrss_domain_and_availability_cannot_be_used_to_evade_comparison(self):
        defined = {"status": "defined", "exact": Fraction(0), "bits": "0000000000000000"}
        exact = grading.grade_wrss({"status": "defined", "bits": "0000000000000000"}, defined)
        self.assertEqual(exact["status"], "graded")
        self.assertTrue(exact["agreement"])
        self.assertEqual(exact["grade"]["exact_error"], 0)
        with self.assertRaises(ValueError):
            grading.grade_wrss({"status": "defined", "bits": "bff0000000000000"}, defined)
        with self.assertRaises(ValueError):
            grading.grade_wrss({"status": "defined", "bits": "8000000000000000"}, defined)
        evasion = grading.grade_wrss({"status": "unreportable", "bits": None}, defined)
        self.assertFalse(evasion["agreement"])
        unreportable = {"status": "unreportable", "exact": Fraction(1 << 2046), "bits": None}
        same = grading.grade_wrss({"status": "unreportable", "bits": None}, unreportable)
        self.assertEqual(same["status"], "not_scored")
        self.assertTrue(same["agreement"])
        mismatch = grading.grade_wrss({"status": "defined", "bits": "0000000000000000"}, unreportable)
        self.assertEqual(mismatch["status"], "not_scored")
        self.assertFalse(mismatch["agreement"])
        with self.assertRaises(ValueError):
            grading.grade_wrss(
                {"status": "unreportable", "bits": None},
                {"status": "not_computed", "exact": None, "bits": None},
            )

    def test_complete_deletion_grading_detects_wrong_exact_delta(self):
        reference = known_weighted_bundle()
        candidate = candidate_slots(reference)
        result = grading.grade_deletions(candidate, reference)
        self.assertEqual(result["status"], "graded")
        self.assertTrue(result["agreement"])
        self.assertEqual(result["defined_count"], 20)
        self.assertEqual(set(result["slots"]), set(MICE))
        expected_error = max(
            abs(Fraction.from_float(float(value)) - value)
            / (Fraction(1, 10**9) + abs(value) / 10**7)
            for slot in reference["deletions"].values() for value in slot["terms"].values()
        )
        self.assertEqual(result["exact_error"], expected_error)
        bad = copy.deepcopy(candidate)
        bad[MICE[0]]["terms"]["delta:beta_local"] = "0000000000000000"
        failed = grading.grade_deletions(bad, reference)
        self.assertFalse(failed["agreement"])
        self.assertEqual(failed["status"], "graded")
        self.assertGreater(failed["exact_error"], 1)
        self.assertEqual(failed["defined_count"], 20)

    def test_deletion_schema_and_false_undefined_preserve_complete_support(self):
        reference = known_weighted_bundle()
        candidate = candidate_slots(reference)
        missing = copy.deepcopy(candidate)
        del missing[MICE[0]]
        extra = copy.deepcopy(candidate)
        extra["extra"] = dict(candidate[MICE[0]])
        malformed = copy.deepcopy(candidate)
        del malformed[MICE[0]]["terms"]["delta:beta_local"]
        malformed_reason = copy.deepcopy(candidate)
        malformed_reason[MICE[0]]["reason"] = "rank_deficient"
        for bad in (missing, extra, malformed, malformed_reason):
            with self.assertRaises(ValueError):
                grading.grade_deletions(bad, reference)
        bad = copy.deepcopy(candidate)
        bad[MICE[0]] = {
            "status": "undefined", "reason": "rank_deficient", "terms": None
        }
        result = grading.grade_deletions(bad, reference)
        self.assertFalse(result["agreement"])
        self.assertEqual(result["status"], "not_scored")
        self.assertIsNone(result["exact_error"])
        self.assertEqual(result["defined_count"], 20)
        self.assertEqual(set(result["slots"]), set(MICE))
        self.assertFalse(result["slots"][MICE[0]]["agreement"])
        self.assertIsNotNone(result["slots"][MICE[1]]["grade"])

    def test_no_defined_deletions_are_not_scored_or_silently_perfect(self):
        reference = all_undefined_bundle()
        candidate = candidate_slots(reference)
        result = grading.grade_deletions(candidate, reference)
        self.assertEqual(result["status"], "not_scored")
        self.assertIsNone(result["exact_error"])
        self.assertEqual(result["defined_count"], 0)
        self.assertTrue(result["agreement"])  # Availability agreement only.
        self.assertEqual(set(result["slots"]), set(MICE))
        bad = copy.deepcopy(candidate)
        bad[MICE[0]]["reason"] = "empty_mouse_support"
        mismatch = grading.grade_deletions(bad, reference)
        self.assertFalse(mismatch["agreement"])
        self.assertEqual(mismatch["status"], "not_scored")
        self.assertIsNone(mismatch["exact_error"])


if __name__ == "__main__":
    unittest.main()
