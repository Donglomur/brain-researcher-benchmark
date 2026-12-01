"""Independent complete-report boundary controls; generated fixtures only."""
import copy
from fractions import Fraction
from functools import lru_cache
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from report_fixtures import (
    SCOPE, PACKET, ZERO, ONE, BETA_NAMES, DELTA_NAMES,
    make_fixture, zero_terms, encode, fully_escaped_json,
)
from n032_exact_prototype import complete_report, core, grading, projected_rows


@lru_cache(maxsize=8)
def case(variant="balanced"):
    fixture = make_fixture(variant)
    prepared = projected_rows.prepare_rows(fixture["rows"], fixture["members"])
    context = complete_report.make_context(prepared, packet_sha256=PACKET)
    return fixture, prepared, context


class CompleteReportControls(unittest.TestCase):
    def setUp(self):
        self.fixture, self.prepared, self.context = case()
        self.candidate = copy.deepcopy(self.fixture["report"])
        self.mouse = self.fixture["mice"][0]

    def grade(self, candidate=None, context=None):
        return complete_report.grade_report(
            encode(self.candidate if candidate is None else candidate),
            self.context if context is None else context,
        )

    def assert_zero_complete(self, result, mice):
        self.assertEqual(set(result), {
            "scope", "metadata_agreement", "metadata_mismatches",
            "agreement", "primary", "wrss", "deletions",
        })
        self.assertEqual(result["scope"], SCOPE)
        self.assertTrue(result["metadata_agreement"])
        self.assertEqual(result["metadata_mismatches"], [])
        self.assertTrue(result["agreement"])
        for family in ("primary", "wrss"):
            self.assertEqual(set(result[family]), {"status", "agreement", "grade"})
            self.assertEqual(result[family]["status"], "graded")
            self.assertTrue(result[family]["agreement"])
            self.assertEqual(result[family]["grade"]["exact_error"], Fraction(0))
            self.assertIsInstance(result[family]["grade"]["exact_error"], Fraction)
        self.assertEqual(len(result["primary"]["grade"]["discrepancies"]), 27)
        self.assertTrue(all(value == 0 for value in result["primary"]["grade"]["discrepancies"].values()))
        deletion = result["deletions"]
        self.assertEqual(deletion["status"], "graded")
        self.assertTrue(deletion["agreement"])
        self.assertEqual(deletion["defined_count"], 20)
        self.assertEqual(deletion["exact_error"], Fraction(0))
        self.assertEqual(set(deletion["slots"]), set(mice))
        for slot in deletion["slots"].values():
            self.assertTrue(slot["agreement"])
            self.assertEqual(len(slot["grade"]["discrepancies"]), 10)
            self.assertEqual(slot["grade"]["exact_error"], Fraction(0))

    def assert_metadata_failure(self, candidate):
        with (
            mock.patch.object(grading, "grade_terms", side_effect=AssertionError("numeric comparison")),
            mock.patch.object(grading, "grade_wrss", side_effect=AssertionError("numeric comparison")),
            mock.patch.object(grading, "grade_deletions", side_effect=AssertionError("numeric comparison")),
        ):
            result = self.grade(candidate)
        self.assertEqual(result["scope"], SCOPE)
        self.assertFalse(result["metadata_agreement"])
        self.assertFalse(result["agreement"])
        self.assertTrue(result["metadata_mismatches"])
        self.assertTrue(all(type(path) is str for path in result["metadata_mismatches"]))
        self.assertIsNone(result["primary"])
        self.assertIsNone(result["wrss"])
        self.assertIsNone(result["deletions"])
        return result

    def test_exact_complete_report_and_excluded_row_support(self):
        for variant, eligible, df in (("balanced", 320, 295), ("excluded_one", 319, 294)):
            with self.subTest(variant=variant):
                fixture, _, context = case(variant)
                expected = fixture["report"]
                self.assertEqual(len(fixture["members"]), 27)
                self.assertEqual(len(fixture["rows"]), 320)
                self.assertEqual(len(expected["primary"]["terms"]), 27)
                self.assertEqual(expected["primary"]["n_rows"], eligible)
                self.assertEqual(expected["primary"]["df"], df)
                self.assertEqual(sum(len(slot["terms"]) for slot in expected["deletions"].values()), 200)
                self.assert_zero_complete(self.grade(expected, context), fixture["mice"])

    def test_context_owns_independent_snapshot_of_mutable_prepared(self):
        prepared = copy.deepcopy(self.prepared)
        context = complete_report.make_context(prepared, packet_sha256=PACKET)
        prepared["members"][0]["mouse_id"] = "mutated"
        prepared["rows"][0]["observation"]["baseline_flag"]["value"].append("Eliminated Spine")
        prepared["rows"][0]["transforms"]["response_bits"] = ONE
        prepared["engine_rows"][0]["response_bits"] = ONE
        prepared["support"]["eligible_ids"].clear()
        prepared["support"]["by_mouse"][self.mouse]["eligible"] = 0
        prepared["mouse_order"].reverse()
        first = self.grade(context=context)
        self.assert_zero_complete(first, self.fixture["mice"])
        first["primary"]["grade"]["discrepancies"].clear()
        first["deletions"]["slots"].clear()
        self.assert_zero_complete(self.grade(context=context), self.fixture["mice"])

    def test_context_rejects_corrupted_structural_joins_before_fit(self):
        changed = []
        for path, value in (
            (("scope",), "wrong"),
            (("recipe",), "wrong"),
            (("members", 0, "member_index0"), True),
            (("members", 0, "n_rows"), 7),
            (("rows", 0, "observation", "source_row0"), 1),
            (("rows", 0, "observation", "row_id"), "m00r9999"),
            (("engine_rows", 0, "row_id"), "m26r9999"),
            (("engine_rows", 0, "compartment"), "apical"),
            (("engine_rows", 0, "baseline_log_bits"), ONE),
            (("engine_rows", 0, "movement_bits"), ZERO),
            (("engine_rows", 0, "local_bits"), ZERO),
            (("engine_rows", 0, "response_bits"), ONE),
            (("support", "total_rows"), 319),
            (("support", "by_mouse", self.mouse, "eligible"), True),
        ):
            value_copy = copy.deepcopy(self.prepared)
            target = value_copy
            for part in path[:-1]:
                target = target[part]
            target[path[-1]] = value
            changed.append(value_copy)
        bad = copy.deepcopy(self.prepared)
        bad["engine_rows"].pop()
        changed.append(bad)
        bad = copy.deepcopy(self.prepared)
        bad["support"]["overlap_mice"].pop()
        changed.append(bad)
        bad = copy.deepcopy(self.prepared)
        bad["support"]["eligible_ids"].reverse()
        changed.append(bad)
        bad = copy.deepcopy(self.prepared)
        bad["mouse_order"].reverse()
        changed.append(bad)
        bad = copy.deepcopy(self.prepared)
        bad["extra"] = None
        changed.append(bad)
        for index, prepared in enumerate(changed):
            with self.subTest(case=index):
                with mock.patch.object(core, "leave_one_mouse_out", side_effect=AssertionError("fit before admission")):
                    with self.assertRaises(ValueError):
                        complete_report.make_context(prepared, packet_sha256=PACKET)

    def test_context_requires_twenty_mice_and_canonical_packet_digest(self):
        fixture = make_fixture(n_mice=19)
        prepared = projected_rows.prepare_rows(fixture["rows"], fixture["members"])
        with self.assertRaises(ValueError):
            complete_report.make_context(prepared, packet_sha256=PACKET)
        for digest in (None, True, b"a" * 64, "a" * 63, "A" * 64, "g" * 64):
            with self.subTest(digest=digest), self.assertRaises(ValueError):
                complete_report.make_context(self.prepared, packet_sha256=digest)

    def test_frozen_context_and_grading_do_not_replay_logs_or_refit(self):
        with mock.patch("math.log", side_effect=AssertionError("log replay")):
            context = complete_report.make_context(self.prepared, packet_sha256=PACKET)
            with mock.patch.object(core, "leave_one_mouse_out", side_effect=AssertionError("grade refit")):
                self.assert_zero_complete(self.grade(context=context), self.fixture["mice"])

    def test_evaluator_resource_and_unexpected_errors_propagate(self):
        for exception in (MemoryError("bounded sentinel"), RuntimeError("bounded sentinel")):
            with self.subTest(stage="context", exception=type(exception).__name__):
                with mock.patch.object(core, "leave_one_mouse_out", side_effect=exception):
                    with self.assertRaises(type(exception)) as caught:
                        complete_report.make_context(self.prepared, packet_sha256=PACKET)
                    self.assertIs(caught.exception, exception)
            with self.subTest(stage="grading", exception=type(exception).__name__):
                with mock.patch.object(grading, "grade_terms", side_effect=exception):
                    with self.assertRaises(type(exception)) as caught:
                        self.grade()
                    self.assertIs(caught.exception, exception)

    def test_context_argument_cannot_be_replaced_by_participant_object(self):
        for context in (None, {}, self.prepared, object()):
            with self.subTest(context_type=type(context).__name__), self.assertRaises(ValueError):
                complete_report.grade_report(encode(self.candidate), context)

    def test_bytes_only_and_exact_one_mib_boundary(self):
        valid = encode(self.candidate)
        for value in (None, valid.decode(), bytearray(valid), memoryview(valid), 1, True, b""):
            with self.subTest(value_type=type(value).__name__), self.assertRaises(ValueError):
                complete_report.grade_report(value, self.context)
        padded = valid + b" " * (1048576 - len(valid))
        self.assertEqual(len(padded), 1048576)
        self.assert_zero_complete(complete_report.grade_report(padded, self.context), self.fixture["mice"])
        with self.assertRaises(ValueError):
            complete_report.grade_report(padded + b" ", self.context)

    def test_strict_utf8_document_framing_escapes_and_surrogates(self):
        valid = encode(self.candidate)
        for payload in (b"\xff", b"\xef\xbb\xbf" + valid, valid + b"{}", b'{"x":"\\x00"}',
                        b'{"x":"unterminated}', b'{"x":"\x00"}'):
            with self.subTest(payload_prefix=payload[:20]), self.assertRaises(ValueError):
                complete_report.grade_report(payload, self.context)
        candidate = copy.deepcopy(self.candidate)
        candidate["mouse_order"][0] = "\ud800"
        with self.assertRaises(ValueError):
            self.grade(candidate)

    def test_duplicate_keys_rejected_at_root_support_and_deletion_depth(self):
        valid = encode(self.candidate)
        payloads = [
            valid.replace(b'"schema":', b'"schema":"neural032-complete-report/v1","schema":', 1),
            valid.replace(b'"total_rows":320', b'"total_rows":320,"total_rows":320', 1),
            valid.replace(b'"status":"defined"', b'"status":"defined","status":"defined"', 1),
        ]
        marker = b'"deletions":{'
        start = valid.index(marker) + len(marker)
        prefix, suffix = valid[:start], valid[start:]
        payloads.append(prefix + suffix.replace(b'"status":"defined"', b'"status":"defined","status":"defined"', 1))
        for index, payload in enumerate(payloads):
            with self.subTest(depth=index), self.assertRaises(ValueError):
                complete_report.grade_report(payload, self.context)

    def test_integer_token_domain_rejects_floats_negative_and_large_tokens(self):
        valid = encode(self.candidate)
        for token in (b"1.0", b"1e0", b"NaN", b"Infinity", b"-Infinity", b"-1", b"-0",
                      b"1144", b"999999", b"9" * 4096, b"01"):
            payload = valid.replace(b'"total_rows":320', b'"total_rows":' + token, 1)
            with self.subTest(token=token[:12]), self.assertRaises(ValueError):
                complete_report.grade_report(payload, self.context)

    def test_exact_primitive_types_are_checked_before_equality(self):
        cases = [
            (("primary", "rank"), True), (("primary", "df"), True),
            (("primary", "n_rows"), True), (("support", "total_rows"), True),
            (("support", "by_mouse", self.mouse, "eligible"), False),
            (("mouse_order",), {}), (("support", "eligible_ids"), {}),
            (("primary", "terms", BETA_NAMES[0]), 0),
            (("schema",), True), (("packet_sha256",), None),
            (("deletions", self.mouse, "n_rows"), True),
        ]
        for path, value in cases:
            candidate = copy.deepcopy(self.candidate)
            target = candidate
            for part in path[:-1]:
                target = target[part]
            target[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.grade(candidate)

    def test_exact_field_sets_and_complete_numerical_term_sets(self):
        changes = []
        for path, key, value in (
            ((), "authenticated", True),
            (("support",), "alternate_support", []),
            (("primary",), "reference", {}),
            (("deletions", self.mouse), "retained_ids", []),
            (("primary", "terms"), "invented_coefficient", ZERO),
            (("deletions", self.mouse, "terms"), "delta:invented", ZERO),
        ):
            candidate = copy.deepcopy(self.candidate)
            target = candidate
            for part in path:
                target = target[part]
            target[key] = value
            changes.append(candidate)
        for path, key in (
            ((), "contract"), (("support",), "excluded_ids"), (("primary",), "df"),
            (("primary", "terms"), BETA_NAMES[0]),
            (("deletions", self.mouse, "terms"), DELTA_NAMES[0]),
            (("primary", "wrss"), "bits"),
        ):
            candidate = copy.deepcopy(self.candidate)
            target = candidate
            for part in path:
                target = target[part]
            del target[key]
            changes.append(candidate)
        for index, candidate in enumerate(changes):
            with self.subTest(case=index), self.assertRaises(ValueError):
                self.grade(candidate)

    def test_status_reason_and_null_conditional_schema(self):
        cases = [
            ("primary", {"reason": "rank_deficient"}),
            ("primary", {"status": "unknown"}),
            ("primary", {"terms": None}),
            ("primary", {"status": "undefined", "reason": None, "terms": None}),
            ("primary", {"status": "undefined", "reason": "invented", "terms": None}),
            ("primary", {"status": "undefined", "reason": "rank_deficient"}),
            ("deletion", {"reason": "rank_deficient"}),
            ("deletion", {"status": "prerequisite_primary_undefined", "reason": None, "terms": None}),
            ("deletion", {"status": "undefined", "reason": "rank_deficient"}),
            ("wrss", {"status": "unreportable", "bits": ZERO}),
            ("wrss", {"status": "defined", "bits": None}),
            ("wrss", {"status": "invented", "bits": None}),
        ]
        for family, replacement in cases:
            candidate = copy.deepcopy(self.candidate)
            target = candidate["primary"] if family == "primary" else (
                candidate["deletions"][self.mouse] if family == "deletion" else candidate["primary"]["wrss"]
            )
            target.update(replacement)
            with self.subTest(family=family, replacement=replacement), self.assertRaises(ValueError):
                self.grade(candidate)

    def test_canonical_finite_bit_strings_and_nonnegative_wrss(self):
        invalid = ("8000000000000000", "7ff0000000000000", "fff0000000000000",
                   "7ff8000000000000", "3FF0000000000000", "000000000000000",
                   "00000000000000000", "000000000000000g")
        for bits in invalid:
            for family in ("primary", "deletion", "wrss"):
                candidate = copy.deepcopy(self.candidate)
                if family == "primary":
                    candidate["primary"]["terms"][BETA_NAMES[0]] = bits
                elif family == "deletion":
                    candidate["deletions"][self.mouse]["terms"][DELTA_NAMES[0]] = bits
                else:
                    candidate["primary"]["wrss"]["bits"] = bits
                with self.subTest(family=family, bits=bits), self.assertRaises(ValueError):
                    self.grade(candidate)
        candidate = copy.deepcopy(self.candidate)
        candidate["primary"]["wrss"]["bits"] = "bff0000000000000"
        with self.assertRaises(ValueError):
            self.grade(candidate)
        candidate = copy.deepcopy(self.candidate)
        candidate["primary"]["terms"][BETA_NAMES[0]] = "bff0000000000000"
        result = self.grade(candidate)
        self.assertFalse(result["agreement"])
        self.assertEqual(result["primary"]["status"], "graded")

    def test_lexical_depth_limit_respects_escaped_quoted_id_characters(self):
        for depth in (13, 2048):
            with self.subTest(depth=depth), self.assertRaises(ValueError):
                complete_report.grade_report(b"[" * depth + b"0" + b"]" * depth, self.context)
        fixture, _, context = case("quoted_ids")
        self.assert_zero_complete(self.grade(fixture["report"], context), fixture["mice"])

    def test_full_schema_validation_precedes_metadata_short_circuit(self):
        candidate = copy.deepcopy(self.candidate)
        candidate["packet_sha256"] = "b" * 64
        candidate["deletions"][self.fixture["mice"][-1]]["terms"][DELTA_NAMES[-1]] = "7ff8000000000000"
        with self.assertRaises(ValueError):
            self.grade(candidate)

    def test_wrong_fixed_identifiers_are_unscored_metadata_mismatches(self):
        for field in ("schema", "scope", "contract", "unit_system", "packet_sha256"):
            candidate = copy.deepcopy(self.candidate)
            supplied = "b" * 64 if field == "packet_sha256" else "wrong_identity_not_to_echo"
            candidate[field] = supplied
            with self.subTest(field=field):
                result = self.assert_metadata_failure(candidate)
                self.assertNotIn(supplied, " ".join(result["metadata_mismatches"]))

    def test_wrong_support_order_counts_and_fit_metadata_block_all_grading(self):
        changes = []
        for path, value in (
            (("support", "total_rows"), 319),
            (("support", "by_mouse", self.mouse, "eligible"), 15),
            (("support", "by_mouse", self.mouse, "basal"), 7),
            (("primary", "n_rows"), 319), (("primary", "rank"), 4), (("primary", "df"), 294),
            (("deletions", self.mouse, "n_rows"), 303),
            (("deletions", self.mouse, "rank"), 4), (("deletions", self.mouse, "df"), 279),
        ):
            candidate = copy.deepcopy(self.candidate)
            target = candidate
            for part in path[:-1]:
                target = target[part]
            target[path[-1]] = value
            changes.append(candidate)
        for path in (("mouse_order",), ("support", "eligible_ids"), ("support", "overlap_mice")):
            candidate = copy.deepcopy(self.candidate)
            target = candidate
            for part in path[:-1]:
                target = target[part]
            target[path[-1]].reverse()
            changes.append(candidate)
        for index, candidate in enumerate(changes):
            with self.subTest(case=index):
                self.assert_metadata_failure(candidate)

    def test_every_omitted_mouse_slot_is_required_and_unknown_slots_rejected(self):
        missing = copy.deepcopy(self.candidate)
        del missing["deletions"][self.mouse]
        extra = copy.deepcopy(self.candidate)
        extra["deletions"]["unrequested_mouse"] = copy.deepcopy(extra["deletions"][self.mouse])
        for candidate in (missing, extra):
            with self.assertRaises(ValueError):
                self.grade(candidate)
        fixture, _, context = case("empty_mouse")
        candidate = copy.deepcopy(fixture["report"])
        del candidate["deletions"][fixture["mice"][-1]]
        with self.assertRaises(ValueError):
            self.grade(candidate, context)

    def test_wrong_primary_coefficient_retains_exact_numerical_error(self):
        self.candidate["primary"]["terms"][BETA_NAMES[0]] = ONE
        result = self.grade()
        self.assertTrue(result["metadata_agreement"])
        self.assertFalse(result["agreement"])
        self.assertEqual(result["primary"]["status"], "graded")
        self.assertFalse(result["primary"]["agreement"])
        self.assertEqual(result["primary"]["grade"]["exact_error"], Fraction(10**9))
        self.assertIsInstance(result["primary"]["grade"]["exact_error"], Fraction)
        self.assertTrue(result["wrss"]["agreement"])
        self.assertTrue(result["deletions"]["agreement"])

    def test_one_wrong_deletion_delta_cannot_be_dropped_from_aggregate(self):
        self.candidate["deletions"][self.mouse]["terms"][DELTA_NAMES[0]] = ONE
        result = self.grade()
        self.assertFalse(result["agreement"])
        self.assertTrue(result["primary"]["agreement"])
        self.assertTrue(result["wrss"]["agreement"])
        deletion = result["deletions"]
        self.assertEqual(deletion["status"], "graded")
        self.assertFalse(deletion["agreement"])
        self.assertEqual(deletion["exact_error"], Fraction(10**9))
        self.assertEqual(deletion["defined_count"], 20)
        self.assertEqual(set(deletion["slots"]), set(self.fixture["mice"]))
        self.assertFalse(deletion["slots"][self.mouse]["agreement"])

    def test_wrong_wrss_and_false_unavailable_claims(self):
        for replacement, status in (
            ({"status": "defined", "bits": ONE}, "graded"),
            ({"status": "unreportable", "bits": None}, "graded"),
            ({"status": "not_computed", "bits": None}, "not_scored"),
        ):
            candidate = copy.deepcopy(self.candidate)
            candidate["primary"]["wrss"] = replacement
            with self.subTest(wrss=replacement):
                result = self.grade(candidate)
                self.assertFalse(result["agreement"])
                self.assertFalse(result["wrss"]["agreement"])
                self.assertEqual(result["wrss"]["status"], status)
                self.assertTrue(result["primary"]["agreement"])
                self.assertTrue(result["deletions"]["agreement"])

    def test_false_primary_or_deletion_unavailability_is_not_a_numeric_win(self):
        candidate = copy.deepcopy(self.candidate)
        candidate["primary"].update({
            "status": "undefined", "reason": "unrepresentable_reference_output", "terms": None
        })
        result = self.grade(candidate)
        self.assertFalse(result["agreement"])
        self.assertEqual(result["primary"]["status"], "not_scored")
        self.assertIsNone(result["primary"]["grade"])
        candidate = copy.deepcopy(self.candidate)
        candidate["deletions"][self.mouse].update({
            "status": "undefined", "reason": "unrepresentable_reference_output", "terms": None
        })
        result = self.grade(candidate)
        self.assertFalse(result["agreement"])
        self.assertEqual(result["deletions"]["status"], "not_scored")
        self.assertEqual(result["deletions"]["defined_count"], 20)
        self.assertIsNone(result["deletions"]["exact_error"])
        self.assertEqual(set(result["deletions"]["slots"]), set(self.fixture["mice"]))

    def test_support_and_rank_undefined_reports_keep_all_slots_without_numeric_success(self):
        for variant in ("empty_mouse", "rank_deficient"):
            with self.subTest(variant=variant):
                fixture, _, context = case(variant)
                result = self.grade(fixture["report"], context)
                self.assertTrue(result["metadata_agreement"])
                self.assertTrue(result["agreement"])  # Availability agreement only.
                for family in ("primary", "wrss"):
                    self.assertEqual(result[family]["status"], "not_scored")
                    self.assertIsNone(result[family]["grade"])
                self.assertEqual(result["deletions"]["status"], "not_scored")
                self.assertEqual(result["deletions"]["defined_count"], 0)
                self.assertIsNone(result["deletions"]["exact_error"])
                self.assertEqual(set(result["deletions"]["slots"]), set(fixture["mice"]))
        fixture, _, context = case("empty_mouse")
        omitted = fixture["mice"][-1]
        self.assertEqual(fixture["report"]["primary"]["n_rows"], 304)
        self.assertEqual(fixture["report"]["deletions"][omitted]["n_rows"], 304)
        self.assertEqual(fixture["report"]["deletions"][fixture["mice"][0]]["n_rows"], 288)
        candidate = copy.deepcopy(fixture["report"])
        candidate["primary"]["reason"] = "rank_deficient"
        result = self.grade(candidate, context)
        self.assertFalse(result["agreement"])
        self.assertEqual(result["primary"]["status"], "not_scored")

    def test_computed_claims_cannot_match_undefined_primary_or_uncomputed_wrss(self):
        fixture, _, context = case("rank_deficient")
        candidate = copy.deepcopy(fixture["report"])
        candidate["primary"].update({
            "status": "defined", "reason": None, "terms": zero_terms(fixture["mice"])
        })
        result = self.grade(candidate, context)
        self.assertTrue(result["metadata_agreement"])
        self.assertFalse(result["agreement"])
        self.assertEqual(result["primary"]["status"], "not_scored")
        self.assertIsNone(result["primary"]["grade"])
        candidate = copy.deepcopy(fixture["report"])
        candidate["primary"]["wrss"] = {"status": "defined", "bits": ZERO}
        result = self.grade(candidate, context)
        self.assertFalse(result["agreement"])
        self.assertEqual(result["wrss"]["status"], "not_scored")
        self.assertIsNone(result["wrss"]["grade"])

    def test_unreportable_primary_preserves_separately_computed_zero_wrss(self):
        fixture, _, context = case("unreportable_primary")
        expected = fixture["report"]
        self.assertEqual(expected["primary"]["rank"], 5)
        self.assertEqual(expected["primary"]["df"], 295)
        result = self.grade(expected, context)
        self.assertTrue(result["agreement"])  # Agreement includes primary unavailability.
        self.assertEqual(result["primary"]["status"], "not_scored")
        self.assertIsNone(result["primary"]["grade"])
        self.assertEqual(result["wrss"]["status"], "graded")
        self.assertEqual(result["wrss"]["grade"]["exact_error"], Fraction(0))
        self.assertEqual(result["deletions"]["status"], "not_scored")
        self.assertEqual(result["deletions"]["defined_count"], 0)
        self.assertEqual(set(result["deletions"]["slots"]), set(fixture["mice"]))
        candidate = copy.deepcopy(expected)
        candidate["primary"]["wrss"] = {"status": "not_computed", "bits": None}
        result = self.grade(candidate, context)
        self.assertFalse(result["agreement"])
        self.assertFalse(result["wrss"]["agreement"])

    def test_maximum_population_and_escaped_unicode_schema_fit_byte_bound(self):
        fixture, _, context = case("maximum")
        self.assertEqual(len(fixture["members"]), 27)
        self.assertEqual(len(fixture["rows"]), 1143)
        self.assertEqual(fixture["report"]["primary"]["df"], 1118)
        self.assertTrue(all(len(mouse) == 256 for mouse in fixture["mice"]))
        payload = fully_escaped_json(fixture["report"]).encode("ascii")
        self.assertGreater(len(payload), 250000)
        self.assertLessEqual(len(payload), 515493)
        self.assertLess(len(payload), 1048576)
        result = complete_report.grade_report(payload, context)
        self.assert_zero_complete(result, fixture["mice"])


if __name__ == "__main__":
    unittest.main()
