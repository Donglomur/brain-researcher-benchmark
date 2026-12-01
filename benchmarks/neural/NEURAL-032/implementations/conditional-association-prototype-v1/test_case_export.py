"""Independent pure case-export controls; generated data only, no delivery isolation claim."""
import copy
from fractions import Fraction
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
import unittest
from unittest import mock
from collections import UserDict

sys.path.insert(0, str(Path(__file__).resolve().parent))
from export_fixtures import (
    BETA_NAMES, DELTA_NAMES, PACKET, SCOPE, ZERO, export_fixture, zero_reference_bundle,
)
from n032_exact_prototype import case_export, complete_report, core, grading, projected_rows

PARTICIPANT_NAMES = {"packet.json", "TASK.md", "REPORT_CONTRACT.md", "MANIFEST.json"}
PAYLOAD_NAMES = {"packet.json", "TASK.md", "REPORT_CONTRACT.md"}
OPERATOR_NAMES = {"reference-report.json", "binding.json"}
BUNDLE_SCHEMA = "neural032-participant-bundle/v1"
PACKET_SCHEMA = "neural032-participant-packet/v1"


def canonical(value):
    """Independent documented byte recipe; never use the implementation's helper."""
    return (json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
                       allow_nan=False) + "\n").encode("utf-8")


def digest(value):
    return hashlib.sha256(value).hexdigest()


def manifest_core(files):
    return {"schema": BUNDLE_SCHEMA, "files": {
        name: {"bytes": len(files[name]), "sha256": digest(files[name])}
        for name in PAYLOAD_NAMES
    }}


def rebuild_manifest(files):
    """Model an attacker recomputing untrusted descriptors, not a trust oracle."""
    core_value = manifest_core(files)
    identity = digest(canonical(core_value))
    files["MANIFEST.json"] = canonical(dict(core_value, packet_sha256=identity))
    return identity


@lru_cache(maxsize=10)
def generated(variant="balanced"):
    fixture = export_fixture(variant)
    prepared = projected_rows.prepare_rows(fixture["rows"], fixture["members"])
    context = complete_report.make_context(prepared, packet_sha256=PACKET)
    return fixture, prepared, context


@lru_cache(maxsize=8)
def exported(variant="balanced"):
    return case_export.export_case(generated(variant)[1])


def independent_report(fixture, packet_sha256):
    value = copy.deepcopy(fixture["report"])
    value["packet_sha256"] = packet_sha256
    return value


class ReferenceExportControls(unittest.TestCase):
    def test_independent_zero_and_nonzero_complete_report_goldens(self):
        for variant in ("balanced", "excluded_one", "negative_baseline"):
            with self.subTest(variant=variant):
                fixture, prepared, context = generated(variant)
                body = complete_report.export_reference_report(context)
                expected = independent_report(fixture, PACKET)
                self.assertIs(type(body), bytes)
                self.assertEqual(body, canonical(expected))
                self.assertLessEqual(len(body), 1048576)
                self.assertEqual(len(expected["primary"]["terms"]), 27)
                self.assertEqual(len(expected["deletions"]), 20)
                self.assertEqual(sum(len(s["terms"]) for s in expected["deletions"].values()), 200)
                result = complete_report.grade_report(body, context)
                self.assertTrue(result["metadata_agreement"])
                self.assertTrue(result["agreement"])
                self.assertEqual(result["primary"]["grade"]["exact_error"], Fraction(0))
                self.assertEqual(result["wrss"]["grade"]["exact_error"], Fraction(0))
                self.assertEqual(result["deletions"]["defined_count"], 20)
                self.assertEqual(result["deletions"]["exact_error"], Fraction(0))
                if variant == "negative_baseline":
                    self.assertEqual(expected["primary"]["terms"]["beta_baseline_log"],
                                     "bff0000000000000")
                    self.assertTrue(all(s["terms"]["beta_baseline_log"] == "bff0000000000000"
                                        for s in expected["deletions"].values()))

    def test_unavailable_primary_and_prerequisite_slots_preserve_wrss_disposition(self):
        for variant, wrss in (("empty_mouse", "not_computed"),
                              ("rank_deficient", "not_computed"),
                              ("unreportable_primary", "defined")):
            with self.subTest(variant=variant):
                fixture, _, context = generated(variant)
                body = complete_report.export_reference_report(context)
                expected = independent_report(fixture, PACKET)
                self.assertEqual(body, canonical(expected))
                self.assertIsNone(expected["primary"]["terms"])
                self.assertEqual(expected["primary"]["wrss"]["status"], wrss)
                for slot in expected["deletions"].values():
                    self.assertEqual(slot["status"], "prerequisite_primary_undefined")
                    self.assertIsNone(slot["terms"])
                    self.assertIsNone(slot["rank"])
                    self.assertIsNone(slot["df"])
                result = complete_report.grade_report(body, context)
                self.assertTrue(result["agreement"])
                self.assertEqual(result["primary"]["status"], "not_scored")
                self.assertEqual(result["deletions"]["defined_count"], 0)
                self.assertEqual(result["deletions"]["status"], "not_scored")
                self.assertEqual(result["wrss"]["status"],
                                 "graded" if wrss == "defined" else "not_scored")

    def test_deletion_family_disposition_is_not_optional_nested_fit_disposition(self):
        fixture, prepared, _ = generated()
        reference = zero_reference_bundle(fixture)
        first, second = fixture["mice"][:2]
        # Independent injected software branch: optional display unavailable,
        # while the ten required deletion terms are defined.
        optional = reference["deletions"][first]["fit"]
        optional.update(status="undefined", reason="unrepresentable_reference_output",
                        terms=None, term_bits=None)
        # Conversely, the optional nested fit can be displayed while its required
        # deletion family is unavailable (for example a signed delta overflow).
        reference["deletions"][second].update(
            status="undefined", reason="unrepresentable_reference_output",
            terms=None, term_bits=None)
        with mock.patch.object(core, "leave_one_mouse_out", return_value=reference) as solver:
            context = complete_report.make_context(prepared, packet_sha256=PACKET)
        self.assertEqual(solver.call_count, 1)
        expected = independent_report(fixture, PACKET)
        expected["deletions"][second].update(
            status="undefined", reason="unrepresentable_reference_output", terms=None)
        body = complete_report.export_reference_report(context)
        self.assertEqual(body, canonical(expected))
        self.assertEqual(json.loads(body)["deletions"][first]["status"], "defined")
        result = complete_report.grade_report(body, context)
        self.assertTrue(result["agreement"])
        self.assertEqual(result["deletions"]["defined_count"], 19)

    def test_serialization_is_repeatable_and_does_not_fit_log_grade_or_round(self):
        _, _, context = generated("negative_baseline")
        with (
            mock.patch("math.log", side_effect=AssertionError("log replay")),
            mock.patch.object(core, "leave_one_mouse_out", side_effect=AssertionError("refit")),
            mock.patch.object(core, "round_fraction_to_bits", side_effect=AssertionError("rounding")),
            mock.patch.object(grading, "grade_terms", side_effect=AssertionError("grading")),
            mock.patch.object(grading, "grade_wrss", side_effect=AssertionError("grading")),
            mock.patch.object(grading, "grade_deletions", side_effect=AssertionError("grading")),
        ):
            first = complete_report.export_reference_report(context)
            second = complete_report.export_reference_report(context)
        self.assertEqual(first, second)
        self.assertTrue(first.endswith(b"\n"))
        self.assertFalse(first.endswith(b"\n\n"))
        for invalid in (None, {}, {"reference": {}}, b"{}", object()):
            with self.subTest(context_type=type(invalid).__name__):
                with self.assertRaises(ValueError):
                    complete_report.export_reference_report(invalid)


class CaseExportControls(unittest.TestCase):
    def assert_metadata_rejected(self, report, context):
        with (
            mock.patch.object(grading, "grade_terms", side_effect=AssertionError("numeric comparison")),
            mock.patch.object(grading, "grade_wrss", side_effect=AssertionError("numeric comparison")),
            mock.patch.object(grading, "grade_deletions", side_effect=AssertionError("numeric comparison")),
        ):
            result = complete_report.grade_report(report, context)
        self.assertFalse(result["metadata_agreement"])
        self.assertFalse(result["agreement"])
        self.assertTrue(result["metadata_mismatches"])
        for family in ("primary", "wrss", "deletions"):
            self.assertIsNone(result[family])

    def test_exact_allowlists_manifest_core_identity_and_canonical_payload(self):
        fixture, prepared, _ = generated()
        result = exported()
        self.assertIs(type(result), dict)
        self.assertEqual(set(result), {"scope", "packet_sha256", "participant_files",
                                      "operator_files", "context"})
        self.assertEqual(result["scope"], SCOPE)
        self.assertIs(type(result["context"]), complete_report.TrustedContext)
        files, hidden = result["participant_files"], result["operator_files"]
        self.assertIs(type(files), dict)
        self.assertIs(type(hidden), dict)
        self.assertEqual(set(files), PARTICIPANT_NAMES)
        self.assertEqual(set(hidden), OPERATOR_NAMES)
        self.assertTrue(all(type(v) is bytes for v in files.values()))
        self.assertTrue(all(type(v) is bytes for v in hidden.values()))
        packet = {"schema": PACKET_SCHEMA, "scope": SCOPE,
                  "contract": "neural032-operational-fixed-effects-v3",
                  "unit_system": "neural032-operational-coordinates-v1", "prepared": prepared}
        self.assertEqual(files["packet.json"], canonical(packet))
        expected_core = manifest_core(files)
        expected_identity = digest(canonical(expected_core))
        self.assertEqual(result["packet_sha256"], expected_identity)
        self.assertEqual(files["MANIFEST.json"],
                         canonical(dict(expected_core, packet_sha256=expected_identity)))
        self.assertEqual(case_export.verify_participant_files(
            files, expected_packet_sha256=expected_identity), expected_identity)
        self.assertEqual(hidden["reference-report.json"],
                         canonical(independent_report(fixture, expected_identity)))

    def test_complete_population_exclusions_flags_nulls_and_signed_zero_preserved(self):
        fixture = export_fixture("excluded_one")
        source = fixture["rows"][0]
        source["coincident"] = -0.0
        source["event_rate"] = None
        source["followup_flag"] = {"kind": "tuple", "value": ["Stable Spine"]}
        prepared = projected_rows.prepare_rows(fixture["rows"], fixture["members"])
        result = case_export.export_case(prepared)
        packet = json.loads(result["participant_files"]["packet.json"])
        observed = packet["prepared"]
        self.assertEqual(observed, prepared)
        self.assertEqual(len(observed["rows"]), 320)
        self.assertEqual(len(observed["members"]), 27)
        self.assertEqual(len(observed["mouse_order"]), 20)
        self.assertEqual(observed["support"], fixture["report"]["support"])
        self.assertEqual(observed["support"]["excluded_ids"], ["m00r0000"])
        self.assertEqual([r["observation"]["row_id"] for r in observed["rows"]],
                         [r["row_id"] for r in fixture["rows"]])
        row = observed["rows"][0]["observation"]
        self.assertEqual(struct.pack(">d", row["coincident"]).hex(), "8000000000000000")
        self.assertIsNone(row["event_rate"])
        self.assertEqual(row["followup_flag"], {"kind": "tuple", "value": ["Stable Spine"]})
        self.assertEqual(observed["rows"][0]["disposition"], prepared["rows"][0]["disposition"])
        self.assertEqual(observed["rows"][0]["failed_predicates"], prepared["rows"][0]["failed_predicates"])

    def test_unused_excluded_data_still_changes_packet_identity(self):
        fixture = export_fixture("excluded_one")
        original = exported("excluded_one")
        fixture["rows"][0]["coincident"] = 17.0
        changed = projected_rows.prepare_rows(fixture["rows"], fixture["members"])
        self.assertEqual(changed["engine_rows"], generated("excluded_one")[1]["engine_rows"])
        self.assertEqual(changed["support"], generated("excluded_one")[1]["support"])
        replacement = case_export.export_case(changed)
        self.assertNotEqual(original["packet_sha256"], replacement["packet_sha256"])
        self.assertNotEqual(original["participant_files"]["packet.json"],
                            replacement["participant_files"]["packet.json"])
        self.assert_metadata_rejected(
            original["operator_files"]["reference-report.json"], replacement["context"])

    def test_export_constructs_one_reference_without_transform_replay(self):
        prepared = generated("negative_baseline")[1]
        original_context = complete_report.make_context
        original_solver = core.leave_one_mouse_out
        with (
            mock.patch("math.log", side_effect=AssertionError("log replay")),
            mock.patch.object(projected_rows, "prepare_rows", side_effect=AssertionError("preparation replay")),
            mock.patch.object(complete_report, "make_context", wraps=original_context) as constructor,
            mock.patch.object(core, "leave_one_mouse_out", wraps=original_solver) as solver,
        ):
            result = case_export.export_case(prepared)
        self.assertEqual(constructor.call_count, 1)
        self.assertEqual(solver.call_count, 1)
        self.assertTrue(complete_report.grade_report(
            result["operator_files"]["reference-report.json"], result["context"])["agreement"])

    def test_snapshot_and_returned_mapping_mutation_do_not_change_context_or_frozen_bytes(self):
        prepared = copy.deepcopy(generated()[1])
        original_prepared = copy.deepcopy(prepared)
        original_context = complete_report.make_context
        def construct(snapshot, *, packet_sha256):
            self.assertIsNot(snapshot, prepared)
            prepared["members"][0]["mouse_id"] = "outside mutation"
            prepared["rows"][0]["observation"]["baseline_flag"]["value"].append("Eliminated Spine")
            return original_context(snapshot, packet_sha256=packet_sha256)
        with mock.patch.object(complete_report, "make_context", side_effect=construct):
            result = case_export.export_case(prepared)
        packet_bytes = result["participant_files"]["packet.json"]
        report_bytes = result["operator_files"]["reference-report.json"]
        self.assertEqual(json.loads(packet_bytes)["prepared"], original_prepared)
        result["participant_files"]["packet.json"] = b"corrupt caller mapping"
        result["operator_files"]["reference-report.json"] = b"corrupt hidden mapping"
        result["scope"] = "caller mutation"
        self.assertEqual(complete_report.export_reference_report(result["context"]), report_bytes)
        self.assertTrue(complete_report.grade_report(report_bytes, result["context"])["agreement"])
        self.assertEqual(json.loads(packet_bytes)["prepared"], original_prepared)

    def test_verifier_requires_exact_files_bytes_types_and_trusted_digest(self):
        result = exported()
        baseline = result["participant_files"]
        identity = result["packet_sha256"]
        with self.assertRaises(TypeError):
            case_export.verify_participant_files(baseline)
        for expected in (None, True, b"a"*64, "A"*64, "0"*63, "g"*64):
            with self.subTest(expected=repr(expected)):
                with self.assertRaises(ValueError):
                    case_export.verify_participant_files(baseline, expected_packet_sha256=expected)
        for files in (None, [], UserDict(baseline)):
            with self.subTest(mapping=type(files).__name__):
                with self.assertRaises(ValueError):
                    case_export.verify_participant_files(files, expected_packet_sha256=identity)
        for name in PARTICIPANT_NAMES:
            with self.subTest(missing=name):
                altered = dict(baseline); del altered[name]
                with self.assertRaises(ValueError):
                    case_export.verify_participant_files(altered, expected_packet_sha256=identity)
            for content in ("text", bytearray(baseline[name]), memoryview(baseline[name]), None):
                with self.subTest(name=name, content_type=type(content).__name__):
                    altered = dict(baseline); altered[name] = content
                    with self.assertRaises(ValueError):
                        case_export.verify_participant_files(altered, expected_packet_sha256=identity)
        for name in ("reference-report.json", "binding.json", "../operator/reference-report.json",
                     "MANIFEST.JSON", "context"):
            with self.subTest(extra=name):
                altered = dict(baseline); altered[name] = b"operator-only sentinel"
                with self.assertRaises(ValueError):
                    case_export.verify_participant_files(altered, expected_packet_sha256=identity)

    def test_verifier_payload_mutations_and_recomputed_manifests_cannot_replace_trusted_identity(self):
        result = exported()
        identity = result["packet_sha256"]
        for name in PAYLOAD_NAMES:
            with self.subTest(payload=name, mode="old manifest"):
                changed = dict(result["participant_files"])
                changed[name] += b" "
                with self.assertRaises(ValueError):
                    case_export.verify_participant_files(changed, expected_packet_sha256=identity)
            with self.subTest(payload=name, mode="recomputed manifest"):
                replacement_identity = rebuild_manifest(changed)
                self.assertNotEqual(replacement_identity, identity)
                with self.assertRaises(ValueError):
                    case_export.verify_participant_files(changed, expected_packet_sha256=identity)
        with self.assertRaises(ValueError):
            case_export.verify_participant_files(
                result["participant_files"], expected_packet_sha256="0"*64)

    def test_verifier_refuses_alternative_static_docs_even_with_recomputed_identity(self):
        for name in ("TASK.md", "REPORT_CONTRACT.md"):
            with self.subTest(name=name):
                changed = dict(exported()["participant_files"])
                changed[name] = b"operator answer sentinel\n"
                replacement_identity = rebuild_manifest(changed)
                with self.assertRaises(ValueError):
                    case_export.verify_participant_files(
                        changed, expected_packet_sha256=replacement_identity)

    def test_manifest_requires_canonical_unique_exact_primitive_fields(self):
        result = exported()
        baseline = result["participant_files"]
        identity = result["packet_sha256"]
        original = baseline["MANIFEST.json"]
        malformed = [
            b" " + original, original + b"\n", b"\xef\xbb\xbf" + original,
            b"\xff", original[:-1], original + b"{}",
            original.replace(b'{"files":', b'{"schema":"neural032-participant-bundle/v1","files":', 1),
            original.replace(b'"bytes":', b'"bytes":0,"bytes":', 1),
        ]
        for index, body in enumerate(malformed):
            with self.subTest(raw=index):
                changed = dict(baseline); changed["MANIFEST.json"] = body
                with self.assertRaises(ValueError):
                    case_export.verify_participant_files(changed, expected_packet_sha256=identity)
        mutations = []
        base_manifest = json.loads(original)
        for label, edit in (
            ("schema", lambda d: d.update(schema="other")),
            ("extra", lambda d: d.update(untrusted=True)),
            ("missing", lambda d: d.pop("schema")),
            ("wrong digest", lambda d: d.update(packet_sha256="0"*64)),
            ("extra descriptor", lambda d: d["files"]["TASK.md"].update(path="../operator")),
            ("boolean bytes", lambda d: d["files"]["TASK.md"].update(bytes=True)),
            ("float bytes", lambda d: d["files"]["TASK.md"].update(bytes=1.0)),
            ("negative bytes", lambda d: d["files"]["TASK.md"].update(bytes=-1)),
            ("uppercase digest", lambda d: d["files"]["TASK.md"].update(sha256="A"*64)),
            ("extra payload", lambda d: d["files"].update(secret={"bytes":0,"sha256":"0"*64})),
        ):
            value = copy.deepcopy(base_manifest); edit(value); mutations.append((label, canonical(value)))
        for label, body in mutations:
            with self.subTest(mutation=label):
                changed = dict(baseline); changed["MANIFEST.json"] = body
                with self.assertRaises(ValueError):
                    case_export.verify_participant_files(changed, expected_packet_sha256=identity)

    def test_verifier_caps_and_does_not_construct_a_reference(self):
        result = exported()
        for name, cap in (("packet.json", 16777216), ("TASK.md", 65536),
                          ("REPORT_CONTRACT.md", 65536), ("MANIFEST.json", 65536)):
            with self.subTest(name=name):
                changed = dict(result["participant_files"]); changed[name] = b"x"*(cap+1)
                with self.assertRaises(ValueError):
                    case_export.verify_participant_files(
                        changed, expected_packet_sha256=result["packet_sha256"])
        with (
            mock.patch.object(complete_report, "make_context", side_effect=AssertionError("verifier fit")),
            mock.patch.object(core, "leave_one_mouse_out", side_effect=AssertionError("verifier fit")),
            mock.patch.object(projected_rows, "prepare_rows", side_effect=AssertionError("verifier prepare")),
            mock.patch("math.log", side_effect=AssertionError("verifier log")),
        ):
            self.assertEqual(case_export.verify_participant_files(
                result["participant_files"], expected_packet_sha256=result["packet_sha256"]),
                result["packet_sha256"])

    def test_hidden_binding_is_exact_and_no_operator_values_are_file_mapping_objects(self):
        result = exported("negative_baseline")
        files, hidden = result["participant_files"], result["operator_files"]
        report = hidden["reference-report.json"]
        binding = {"schema":"neural032-operator-binding/v1", "scope":SCOPE,
                   "packet_sha256":result["packet_sha256"],
                   "reference_report":{"bytes":len(report), "sha256":digest(report)},
                   "scientific_qualification":False}
        self.assertEqual(hidden["binding.json"], canonical(binding))
        self.assertEqual(set(files) & set(hidden), set())
        self.assertTrue(all(type(v) is bytes for v in files.values()))
        self.assertTrue(all(type(v) is bytes for v in hidden.values()))
        self.assertTrue(all(report not in body for body in files.values()))
        packet = json.loads(files["packet.json"])
        self.assertEqual(set(packet), {"schema","scope","contract","unit_system","prepared"})
        self.assertEqual(set(packet["prepared"]), {
            "scope","recipe","members","mouse_order","rows","engine_rows","support"})
        # This proves pure export separation only; no filesystem isolation claim.
        self.assertEqual(set(json.loads(report)), {
            "schema","scope","contract","packet_sha256","unit_system","mouse_order",
            "support","primary","deletions"})

    def test_malformed_preparation_and_evaluator_failures_return_no_partial_case(self):
        prepared = generated()[1]
        malformed = [None, {}, UserDict(prepared)]
        for mutation in (
            lambda p: p["rows"].pop(),
            lambda p: p["support"]["eligible_ids"].pop(),
            lambda p: p.update(reference_bundle={"secret":"not participant data"}),
            lambda p: p["rows"][0]["observation"].update(coincident=float("nan")),
            lambda p: p["rows"][0]["observation"].update(coincident=Fraction(0)),
            lambda p: p["members"][0].update(source_member="x"*1025),
        ):
            value = copy.deepcopy(prepared); mutation(value); malformed.append(value)
        for index, value in enumerate(malformed):
            with self.subTest(malformed=index):
                with self.assertRaises(ValueError):
                    case_export.export_case(value)
        for boundary in ("make_context", "export_reference_report"):
            for kind in (MemoryError, RuntimeError):
                with self.subTest(boundary=boundary, error=kind.__name__):
                    sentinel = kind("bounded generated evaluator failure")
                    with mock.patch.object(complete_report, boundary, side_effect=sentinel):
                        with self.assertRaises(kind) as caught:
                            case_export.export_case(prepared)
                    self.assertIs(caught.exception, sentinel)

    def test_maximum_population_and_quoted_identifiers_roundtrip_without_truncation(self):
        for variant, count in (("maximum", 1143), ("quoted_ids", 320)):
            with self.subTest(variant=variant):
                fixture, prepared, _ = generated(variant)
                result = exported(variant)
                packet = result["participant_files"]["packet.json"]
                parsed = json.loads(packet)
                self.assertEqual(parsed["prepared"], prepared)
                self.assertEqual(len(parsed["prepared"]["rows"]), count)
                self.assertEqual(parsed["prepared"]["mouse_order"], fixture["mice"])
                self.assertLessEqual(len(packet), 16777216)
                self.assertLessEqual(sum(map(len, result["participant_files"].values())), 17825792)
                self.assertLessEqual(sum(map(len, result["operator_files"].values())), 2097152)
                self.assertEqual(result["operator_files"]["reference-report.json"],
                                 canonical(independent_report(fixture, result["packet_sha256"])))
                self.assertEqual(case_export.verify_participant_files(
                    result["participant_files"], expected_packet_sha256=result["packet_sha256"]),
                    result["packet_sha256"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
