"""Generated complete-panel controls; no authentic targets or model execution.

STATIC EXECUTION ADMISSION (before running this suite):
* One shared (1,488,488) bool NPY: 238272 bytes including the v1 header.
* One shared (2,488,488) bool NPY: 476416 bytes; empty stack: 128 bytes.
* Nine reference videos use one ROI, the final video uses two. Only baseline
  video 0 and candidate video 9 have detections; all other predictions are empty.
* One real paired pass and two unchanged single-method passes consume exactly
  9296576 NPY bytes: 3*(9*238272+476416) + 2*(238272+9*128)
  + 2*(476416+9*128). No convert_panel or ten-cache export is called.
* Templates are serialized once in memory and written once (714816 bytes).
  One path-mutation NPY costs <=238400 more cumulative bytes; compressed MAT
  bodies plus mutation copies are capped at65536 cumulative bytes. Total
  MAT/NPY writes <=1018752 bytes per attempt, <=2037504 for two attempts.
* Additional disk mask reads are limited to one 238272-byte capture test. Other
  negative and paired-identity checks reuse those captured generated arrays via
  explicitly marked I/O-only injection. Numerical metric functions are NEVER
  replaced. All MAT captures, including failure controls, are capped at1MiB.
  Thus array/MAT reads stay below12MiB per attempt (<18MiB target).
* All other temporary writes (JSON, dependency copies, report controls) share
  a 524288-byte enforced allowance. Unchanged manifests are reused. One success
  report reserves32768 bytes before execution. The phase quote's conservative
  array/MAT allowance1304640 plus524288 gives1828928 per attempt,3657856 for two.
  No subprocess children are launched. Numerical workspace conservatively16MiB
  (below64MiB); only one video target is decoded/scored at a time in real passes.

Generated ROI-pin substitution is an explicit test boundary, never a claim that
invented bytes authenticate against the original author source pins.
"""
from __future__ import annotations

from contextlib import contextmanager, redirect_stderr
import copy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import numpy as np
from scipy.io import savemat

HERE = Path(__file__).resolve().parent
IMPLEMENTATIONS = HERE.parents[1]
SPEC = importlib.util.spec_from_file_location("deepcaimx_comparison_under_test", HERE.parent / "compare.py")
C = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(C)

DEPENDENCY_PATHS = ("source-panel-v1/source_panel.py", "source-panel-v1/roi_sources.json",
                    "initial-evaluator-v1/evaluator.py")
NPY_MAIN_READ_BYTES = 9296576
NPY_TEMPLATE_BYTES = 714816
ARRAY_WRITE_BOUND_PER_ATTEMPT = 1018752
ARRAY_READ_BOUND_PER_ATTEMPT = 12 * 1024 * 1024
SMALL_WRITE_BOUND = 524288
SMALL_WRITE_BYTES = 0
ARRAY_WRITE_BYTES = 0
ARRAY_READ_BYTES = 0


def charge_small(size):
    global SMALL_WRITE_BYTES
    if SMALL_WRITE_BYTES + size > SMALL_WRITE_BOUND:
        raise AssertionError("prospective small-fixture write allowance exhausted")
    SMALL_WRITE_BYTES += size


def write_small(path, body):
    charge_small(len(body))
    path.write_bytes(body)


def write_array(path, body):
    global ARRAY_WRITE_BYTES
    if ARRAY_WRITE_BYTES + len(body) > 1304640:
        raise AssertionError("prospective cumulative MAT/NPY write allowance exhausted")
    ARRAY_WRITE_BYTES += len(body)
    path.write_bytes(body)


def charge_array_read(body):
    global ARRAY_READ_BYTES
    ARRAY_READ_BYTES += len(body)
    if ARRAY_READ_BYTES > ARRAY_READ_BOUND_PER_ATTEMPT:
        raise AssertionError("array/MAT fixture reads exceeded static execution admission")


@contextmanager
def meter_array_reads():
    original = Path.read_bytes

    def captured(path):
        body = original(path)
        if path.suffix in (".npy", ".mat"):
            charge_array_read(body)
        return body

    with mock.patch.object(Path, "read_bytes", captured):
        yield


def encoded(value):
    return (json.dumps(value, sort_keys=True, allow_nan=False) + "\n").encode()


def digest(body):
    return hashlib.sha256(body).hexdigest()


def npy_body(value):
    stream = io.BytesIO()
    np.save(stream, value, allow_pickle=False)
    return stream.getvalue()


class ComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        cls.source_root = cls.root / "generated-source"
        cls.source_root.mkdir()
        cls.real_dependencies = C.load_dependencies()
        cls.panel = cls.real_dependencies["panel"]
        cls.legacy = cls.real_dependencies["legacy"]
        cls.recordings = list(cls.panel.RECORDINGS)
        cls.one = np.zeros((1, 488, 488), dtype=bool)
        cls.one[0, 7:10, 19:23] = True
        cls.two = np.zeros((2, 488, 488), dtype=bool)
        cls.two[0] = cls.one[0]
        cls.two[1, 430:434, 451:456] = True
        cls.empty = np.empty((0, 488, 488), dtype=bool)
        cls.arrays = {"one.npy": cls.one, "two.npy": cls.two, "empty.npy": cls.empty}
        cls.bodies = {name: npy_body(value) for name, value in cls.arrays.items()}
        cls.npz_sizes = {name: len(body) for name, body in cls.bodies.items()}
        if cls.npz_sizes != {"one.npy": 238272, "two.npy": 476416, "empty.npy": 128}:
            raise AssertionError("NPY geometry/header changed; revise prospective resource admission")
        for name, body in cls.bodies.items():
            write_array(cls.root / name, body)
        cls.mat_writes = 0
        cls.mat_bodies, cls.source_identities, cls.generated_pins = {}, {}, {}
        refs, baseline_rows, candidate_rows = [], [], []
        for index, (rid, depth) in enumerate(cls.panel.RECORDINGS.items()):
            name = "two.npy" if index == 9 else "one.npy"
            masks = cls.arrays[name]
            buffer = io.BytesIO()
            savemat(buffer, {"seg": np.moveaxis(masks.astype(np.uint8), 0, 2)}, do_compression=True)
            body = buffer.getvalue()
            if len(body) > 4096:
                raise AssertionError("compressed generated MAT exceeded prospective fixture allowance")
            path = cls.source_root / (rid + ".mat")
            write_array(path, body)
            cls.mat_writes += len(body)
            pin = {"path": path.name, "bytes": len(body),
                   "git_blob_sha1": cls.panel.git_blob_sha1(body), "sha256": digest(body)}
            cls.generated_pins[rid] = pin
            cls.mat_bodies[rid] = body
            identity = {"source_path": pin["path"], "source_bytes": pin["bytes"],
                        "source_git_blob_sha1": pin["git_blob_sha1"], "source_sha256": pin["sha256"]}
            cls.source_identities[rid] = identity
            refs.append({"recording_id": rid, "depth_um": depth, "mask_file": name,
                         "mask_sha256": digest(cls.bodies[name]), "roi_count": len(masks), **identity})
            for rows, selected in ((baseline_rows, "one.npy" if index == 0 else "empty.npy"),
                                   (candidate_rows, "two.npy" if index == 9 else "empty.npy")):
                rows.append({"recording_id": rid, "depth_um": depth, "mask_file": selected,
                             "mask_sha256": digest(cls.bodies[selected])})
        cls.reference = {**cls.panel._common(cls.panel.REFERENCE_SCHEMA),
                         "author_revision": cls.panel.AUTHOR_REVISION, "conversion": cls.panel.CONVERSION,
                         "frame_index_semantics": "author_filename_labels_not_verified_movie_indices",
                         "movie_identity_verified": False, "recordings": refs}
        cls.reference_path = cls.root / "reference.json"
        cls.reference_bytes = encoded(cls.reference)
        write_small(cls.reference_path, cls.reference_bytes)
        common = {**cls.panel._common(cls.panel.PREDICTION_SCHEMA), "policy_id": cls.panel.POLICY_ID,
                  "implementation_identity": "generated segmentation masks; no model or movie",
                  "reference_manifest_sha256": digest(cls.reference_bytes)}
        cls.baseline = {**common, "method_id": "operator-baseline", "recordings": baseline_rows}
        cls.candidate = {**common, "method_id": "generated-candidate", "recordings": candidate_rows}
        cls.baseline_path, cls.candidate_path = cls.root / "baseline.json", cls.root / "candidate.json"
        write_small(cls.baseline_path, encoded(cls.baseline))
        write_small(cls.candidate_path, encoded(cls.candidate))
        cls.dependencies = dict(cls.real_dependencies)
        cls.dependencies["roi_pins"] = {"author_revision": cls.panel.AUTHOR_REVISION,
                                         "recordings": cls.generated_pins}
        # One full real paired path: all file capture, MAT parsing, NPY loading
        # and metric kernels run. The spy changes no computation or data.
        with meter_array_reads(), mock.patch.object(cls.panel, "decode_mat", wraps=cls.panel.decode_mat) as decoder:
            cls.report = C.compare(cls.reference_path, cls.baseline_path, cls.candidate_path,
                                   cls.source_root, dependencies=cls.dependencies)
            cls.paired_decode_count = decoder.call_count
        # The two original single-method function bodies are unchanged.
        with meter_array_reads(), mock.patch.object(cls.panel, "source_pins", return_value=cls.generated_pins):
            cls.single_baseline = cls.panel.score_panel(cls.reference_path, cls.baseline_path, cls.source_root)
            cls.single_candidate = cls.panel.score_panel(cls.reference_path, cls.candidate_path, cls.source_root)
        cls.snapshot = {name: value.copy() for name, value in cls.arrays.items()}
        for value in cls.arrays.values():
            value.setflags(write=False)

    def manifests(self, reference=None, baseline=None, candidate=None):
        # Reuse unchanged small manifests as well as large array templates.
        if reference is None:
            reference_path, reference_body = self.reference_path, self.reference_bytes
        else:
            reference_path, reference_body = self.root / "case-reference.json", encoded(reference)
            write_small(reference_path, reference_body)
        paths = [reference_path]
        for role, selected in (("baseline", baseline), ("candidate", candidate)):
            if selected is None and reference is None:
                paths.append(getattr(self, role + "_path"))
                continue
            value = copy.deepcopy(getattr(self, role) if selected is None else selected)
            if value.get("reference_manifest_sha256") == digest(self.reference_bytes):
                value["reference_manifest_sha256"] = digest(reference_body)
            path = self.root / ("case-" + role + ".json")
            write_small(path, encoded(value))
            paths.append(path)
        return tuple(paths)

    @contextmanager
    def cached_io(self, masks=None, source=None):
        """I/O-only injection after the three real passes; metric code is untouched."""
        masks = self.arrays if masks is None else masks

        def captured_masks(row, _manifest):
            name = row["mask_file"]
            if name not in masks:
                raise ValueError("unknown generated template")
            return masks[name]

        def captured_source(_root, rid, _pins):
            if source is not None:
                return source(_root, rid, _pins)
            return self.mat_bodies[rid], dict(self.source_identities[rid])

        with mock.patch.object(self.panel, "_load_masks", side_effect=captured_masks), \
                mock.patch.object(self.panel, "authenticated_source", side_effect=captured_source):
            yield

    def cached_compare(self, reference=None, baseline=None, candidate=None, masks=None):
        paths = self.manifests(reference, baseline, candidate)
        with self.cached_io(masks=masks):
            return C.compare(*paths, self.source_root, dependencies=self.dependencies)

    def assert_manifest_refused_before_targets(self, reference=None, baseline=None, candidate=None):
        paths = self.manifests(reference, baseline, candidate)
        with mock.patch.object(self.panel, "authenticated_source",
                               side_effect=AssertionError("target read before complete manifest admission")):
            with self.assertRaises(ValueError):
                C.compare(*paths, self.source_root, dependencies=self.dependencies)

    def test_real_pair_is_identical_to_both_unchanged_single_method_scores(self):
        self.assertEqual(self.paired_decode_count, 10)
        for role, single in (("baseline", self.single_baseline), ("candidate", self.single_candidate)):
            self.assertEqual(self.report["methods"][role]["recordings"], single["recordings"])
            self.assertEqual(self.report["methods"][role]["summary"], single["summary"])
            self.assertEqual(self.report["methods"][role]["method_id"], single["method_id"])
        self.assertEqual([r["recording_id"] for r in self.report["paired_recordings"]], self.recordings)
        self.assertEqual(self.report["summary"]["video_count"], 10)

    def test_opposite_changes_survive_macro_cancellation_and_differ_from_roi_pooling(self):
        paired = self.report["paired_recordings"]
        self.assertEqual([r["f1_delta"] for r in paired], [-1.0] + [0.0] * 8 + [1.0])
        self.assertEqual(self.report["summary"]["macro_video_f1_delta"], 0.0)
        baseline = self.report["methods"]["baseline"]["summary"]
        candidate = self.report["methods"]["candidate"]["summary"]
        self.assertEqual(baseline["f1"]["macro_video_mean"], 0.1)
        self.assertEqual(candidate["f1"]["macro_video_mean"], 0.1)
        self.assertAlmostEqual(baseline["pooled_roi_counts_diagnostic"]["f1"], 2 / 12)
        self.assertAlmostEqual(candidate["pooled_roi_counts_diagnostic"]["f1"], 4 / 13)
        self.assertNotEqual(candidate["pooled_roi_counts_diagnostic"]["f1"] -
                            baseline["pooled_roi_counts_diagnostic"]["f1"],
                            self.report["summary"]["macro_video_f1_delta"])

    def test_empty_detections_keep_all_failed_videos_and_original_denominators(self):
        for role in ("baseline", "candidate"):
            rows = self.report["methods"][role]["recordings"]
            self.assertEqual(len(rows), 10)
            self.assertEqual(sum(row["reference_roi_count"] for row in rows), 11)
            self.assertEqual(sum(row["predicted_roi_count"] == 0 for row in rows), 9)
            for row in rows:
                if row["predicted_roi_count"] == 0:
                    self.assertEqual(row["f1"], 0)
                    self.assertEqual(row["false_negative"], row["reference_roi_count"])

    def test_identity_swap_and_shuffled_manifests_preserve_key_pairing(self):
        candidate = copy.deepcopy(self.baseline)
        candidate["method_id"] = "same-implementation-other-role"
        identity = self.cached_compare(candidate=candidate)
        self.assertEqual([r["f1_delta"] for r in identity["paired_recordings"]], [0.0] * 10)
        swapped = self.cached_compare(baseline=self.candidate, candidate=self.baseline)
        self.assertEqual([r["f1_delta"] for r in swapped["paired_recordings"]],
                         [-r["f1_delta"] for r in self.report["paired_recordings"]])
        baseline, candidate = copy.deepcopy(self.baseline), copy.deepcopy(self.candidate)
        baseline["recordings"].reverse()
        candidate["recordings"] = candidate["recordings"][3:] + candidate["recordings"][:3]
        shuffled = self.cached_compare(baseline=baseline, candidate=candidate)
        self.assertEqual(shuffled["paired_recordings"], self.report["paired_recordings"])

    def test_mask_inputs_and_common_reference_are_not_mutated(self):
        for name, expected in self.snapshot.items():
            np.testing.assert_array_equal(self.arrays[name], expected)
        self.assertEqual(self.baseline["reference_manifest_sha256"], self.candidate["reference_manifest_sha256"])
        self.assertEqual(self.report["methods"]["baseline"]["recordings"][-1]["reference_roi_count"], 2)
        self.assertEqual(self.report["methods"]["candidate"]["recordings"][-1]["reference_roi_count"], 2)

    def test_segmentation_requires_no_fake_traces_or_runtime(self):
        for manifest in (self.reference, self.baseline, self.candidate):
            self.assertNotIn("traces", manifest)
            self.assertNotIn("runtime", manifest)
            for row in manifest["recordings"]:
                self.assertFalse(any("trace" in name or "runtime" in name for name in row))
        for role in ("baseline", "candidate"):
            for row in self.report["methods"][role]["recordings"]:
                self.assertFalse(any("trace" in name or "runtime" in name for name in row))

    def test_author_label_and_successful_arithmetic_cannot_promote_scientific_status(self):
        baseline = copy.deepcopy(self.baseline)
        baseline["method_id"] = "author-original-published-native-perfect"
        candidate = copy.deepcopy(baseline)
        candidate["method_id"] = "candidate-with-identical-output"
        report = self.cached_compare(baseline=baseline, candidate=candidate)
        for result in (self.report, report):
            self.assertEqual(result["decision"], "not_made")
            self.assertEqual(result["baseline_provenance"], "operator_designated_not_verified_author_execution")
            self.assertEqual(result["scientific_improvement"], "not_evaluated")
            self.assertEqual(result["scientific_reproduction"], "not_established")
            for forbidden in ("p_value", "confidence_interval", "paper_win", "donor_weighted_f1"):
                self.assertNotIn(forbidden, result["summary"])
        self.assertNotEqual(report["methods"]["baseline"]["summary"]["f1"]["macro_video_mean"], 0.847)

    def test_strict_half_threshold_and_above_half_use_real_metric(self):
        reference = np.array([[[1, 0]]], dtype=bool)
        exact_half = np.array([[[1, 1]]], dtype=bool)
        self.assertEqual(self.panel.score_masks(reference, exact_half)["f1"], 0.0)
        three = np.array([[[1, 1, 1, 0]]], dtype=bool)
        four = np.array([[[1, 1, 1, 1]]], dtype=bool)
        self.assertEqual(self.panel.score_masks(three, four)["f1"], 1.0)
        self.assertEqual(self.legacy.match_iou([[0.75, 0.75]])[0][1], 0)

    def test_ambiguous_shared_detection_remains_fail_closed(self):
        reference = np.ones((2, 2, 2), dtype=bool)
        prediction = np.ones((1, 2, 2), dtype=bool)
        with self.assertRaisesRegex(ValueError, "ambiguous prediction"):
            self.panel.score_masks(reference, prediction)

    def test_complete_roster_and_late_depth_are_required_before_targets(self):
        for role in ("reference", "baseline", "candidate"):
            for mode in ("missing", "duplicate", "extra", "late_depth"):
                value = copy.deepcopy(getattr(self, role))
                rows = value["recordings"]
                if mode == "missing":
                    rows.pop()
                elif mode == "duplicate":
                    rows[-1] = copy.deepcopy(rows[0])
                elif mode == "extra":
                    rows.append({**rows[-1], "recording_id": "unknown-video"})
                else:
                    rows[-1]["depth_um"] += 1
                with self.subTest(role=role, mode=mode):
                    self.assert_manifest_refused_before_targets(**{role: value})

    def test_frame_shape_coordinate_policy_and_reference_changes_are_refused(self):
        for field, value in (("frame_labels_inclusive", [18500, 23499]),
                             ("image_shape", [487, 488]), ("coordinate_system", "x_y"),
                             ("policy_id", "another-policy"),
                             ("reference_manifest_sha256", "0" * 64)):
            candidate = copy.deepcopy(self.candidate)
            candidate[field] = value
            with self.subTest(field=field):
                self.assert_manifest_refused_before_targets(candidate=candidate)
        reference = copy.deepcopy(self.reference)
        reference["author_revision"] = "0" * 40
        self.assert_manifest_refused_before_targets(reference=reference)

    def test_method_identity_and_mask_submission_cannot_be_replaced_by_summaries(self):
        for field, value in (("method_id", ""), ("implementation_identity", "  "),
                             ("method_id", self.baseline["method_id"])):
            candidate = copy.deepcopy(self.candidate)
            candidate[field] = value
            with self.subTest(field=field, value=value):
                self.assert_manifest_refused_before_targets(candidate=candidate)
        candidate = copy.deepcopy(self.candidate)
        candidate.pop("recordings")
        candidate["summary"] = {"f1": 1.0}
        self.assert_manifest_refused_before_targets(candidate=candidate)

    def test_late_empty_reference_or_invalid_prediction_cannot_drop_a_video(self):
        invalid = self.two.astype(np.float64)
        invalid[1, 0, 0] = np.nan
        masks = {**self.arrays, "bad.npy": invalid}
        candidate = copy.deepcopy(self.candidate)
        candidate["recordings"][-1]["mask_file"] = "bad.npy"
        paths = self.manifests(candidate=candidate)
        with self.cached_io(masks=masks), self.assertRaises(ValueError):
            C.compare(*paths, self.source_root, dependencies=self.dependencies)
        reference = copy.deepcopy(self.reference)
        reference["recordings"][-1]["roi_count"] = 1
        paths = self.manifests(reference=reference)
        with self.cached_io(), self.assertRaises(ValueError):
            C.compare(*paths, self.source_root, dependencies=self.dependencies)

    def test_self_declared_changed_cache_hash_cannot_replace_original_target(self):
        reference = copy.deepcopy(self.reference)
        reference["recordings"][-1].update(mask_file="one.npy", mask_sha256=digest(self.bodies["one.npy"]), roi_count=1)
        paths = self.manifests(reference=reference)
        with self.cached_io(), self.assertRaisesRegex(ValueError, "source|converted|cache"):
            C.compare(*paths, self.source_root, dependencies=self.dependencies)

    def test_actual_prediction_loader_rejects_hash_mismatch_for_either_role(self):
        for manifest in (self.baseline, self.candidate):
            row = copy.deepcopy(manifest["recordings"][0])
            row["mask_sha256"] = "0" * 64
            # One captured generated byte buffer replaces disk I/O only.
            body = self.bodies[row["mask_file"]]
            with mock.patch.object(Path, "read_bytes", return_value=body), self.assertRaisesRegex(ValueError, "SHA256"):
                self.panel._load_masks(row, self.baseline_path)

    def test_npy_parser_rejects_wrong_geometry_nonbinary_nonfinite_and_empty_roi(self):
        invalid = (np.ones((1, 487, 488), dtype=bool),
                   np.full((1, 488, 488), 2, dtype=np.uint8),
                   np.full((1, 488, 488), np.nan, dtype=np.float64),
                   np.zeros((1, 488, 488), dtype=bool))
        for array in invalid:
            body = npy_body(array)
            row = {"mask_file": "one.npy", "mask_sha256": digest(body)}
            with self.subTest(shape=array.shape, dtype=str(array.dtype)), \
                    mock.patch.object(Path, "read_bytes", return_value=body), self.assertRaises(ValueError):
                self.panel._load_masks(row, self.reference_path)

    def test_mask_path_replacement_after_capture_does_not_change_scored_snapshot(self):
        path = self.root / "one-capture-mutation.npy"
        write_array(path, self.bodies["one.npy"])
        row = {"mask_file": path.name, "mask_sha256": digest(self.bodies["one.npy"])}
        original_read = Path.read_bytes
        captures = []

        def replace_after_read(selected):
            body = original_read(selected)
            if selected == path:
                captures.append(len(body))
                charge_array_read(body)
                write_array(path, self.bodies["empty.npy"])
            return body

        with mock.patch.object(Path, "read_bytes", replace_after_read):
            masks = self.panel._load_masks(row, self.reference_path)
        self.assertEqual(captures, [238272])
        np.testing.assert_array_equal(masks, self.one)
        self.assertEqual(path.stat().st_size, 128)

    def test_source_mat_tamper_is_rejected_before_decode(self):
        rid = self.recordings[-1]
        path = self.source_root / "tampered-small.mat"
        body = self.mat_bodies[rid]
        write_array(path, b"X" + body[1:])
        pins = copy.deepcopy(self.generated_pins)
        pins[rid]["path"] = path.name
        with meter_array_reads(), mock.patch.object(self.panel, "decode_mat", side_effect=AssertionError("tampered MAT decoded")):
            with self.assertRaisesRegex(ValueError, "blob|SHA256"):
                self.panel.authenticated_source(self.source_root, rid, pins)

    def test_fresh_output_and_cli_rejection_do_not_run_a_child_or_replace_report(self):
        output = self.root / "existing-report.json"
        marker = b"retained report\n"
        write_small(output, marker)
        with self.assertRaises((ValueError, OSError)):
            C.run_comparison(self.reference_path, self.baseline_path, self.candidate_path,
                             self.source_root, output_path=output)
        self.assertEqual(output.read_bytes(), marker)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            C.main(["--reference", str(self.reference_path), "--baseline", str(self.baseline_path),
                    "--candidate", str(self.candidate_path), "--source-root", str(self.source_root),
                    "--output", str(output)])
        self.assertEqual(caught.exception.code, 2)
        self.assertEqual(output.read_bytes(), marker)


    def test_manifest_replacement_after_capture_cannot_change_pairing(self):
        paths = self.manifests(copy.deepcopy(self.reference), copy.deepcopy(self.baseline),
                               copy.deepcopy(self.candidate))
        original_pins = {role: C._pin(encoded(value)) for role, value in
                         (("reference", self.reference), ("baseline", self.baseline), ("candidate", self.candidate))}
        replaced = []

        def after_all_snapshots(_root, rid, _pins):
            if not replaced:
                for path in paths:
                    write_small(path, b'{"changed_after_capture":true}\n')
                replaced.append(True)
            return self.mat_bodies[rid], dict(self.source_identities[rid])

        with self.cached_io(source=after_all_snapshots), mock.patch.object(C, "_snapshot", wraps=C._snapshot) as snapshot:
            report = C.compare(*paths, self.source_root, dependencies=self.dependencies)
        self.assertEqual(snapshot.call_count, 3)
        self.assertEqual(report["input_pins"], original_pins)
        self.assertEqual(report["paired_recordings"], self.report["paired_recordings"])

    def test_strict_manifest_json_refuses_duplicate_and_nonfinite_before_target_read(self):
        bad = (b'{"x":1,"x":2}', b'{"nested":{"x":1,"x":2}}', b'{"x":NaN}',
               b'{"x":Infinity}', b'{"x":1e999}', b'[]')
        path = self.root / "strict-invalid.json"
        for body in bad:
            with self.subTest(body=body):
                write_small(path, body)
                with mock.patch.object(self.panel, "authenticated_source",
                                       side_effect=AssertionError("target read for malformed manifest")):
                    with self.assertRaises(ValueError):
                        C.compare(self.reference_path, self.baseline_path, path, self.source_root,
                                  dependencies=self.dependencies)

    def test_late_source_failure_never_writes_partial_output(self):
        output = self.root / "late-source-failure.json"
        last = self.recordings[-1]

        def late_failure(_root, rid, _pins):
            if rid == last:
                raise ValueError("generated final source mismatch")
            return self.mat_bodies[rid], dict(self.source_identities[rid])

        with self.cached_io(source=late_failure), mock.patch.object(C, "load_dependencies", return_value=self.dependencies):
            with self.assertRaises(ValueError):
                C.run_comparison(self.reference_path, self.baseline_path, self.candidate_path,
                                 self.source_root, output_path=output)
        self.assertFalse(output.exists())

    def test_complete_serialization_precedes_fresh_output_and_respects_byte_bound(self):
        output = self.root / "complete-generated-report.json"
        # Reserve the complete possible small output BEFORE this I/O control.
        charge_small(32768)
        with self.cached_io(), mock.patch.object(C, "load_dependencies", return_value=self.dependencies), \
                mock.patch.object(C, "MAX_REPORT_BYTES", 32768):
            result = C.run_comparison(self.reference_path, self.baseline_path, self.candidate_path,
                                      self.source_root, output_path=output)
        self.assertEqual(json.loads(output.read_bytes()), result)
        self.assertEqual(len(result["paired_recordings"]), 10)
        refused = self.root / "oversized-report.json"
        with mock.patch.object(C, "load_dependencies", return_value=self.dependencies), \
                mock.patch.object(C, "_compare", return_value=copy.deepcopy(self.report)), \
                mock.patch.object(C, "MAX_REPORT_BYTES", 1):
            with self.assertRaises(ValueError):
                C.run_comparison(self.reference_path, self.baseline_path, self.candidate_path,
                                 self.source_root, output_path=refused)
        self.assertFalse(refused.exists())
        nonfinite = self.root / "nonfinite-report.json"
        with mock.patch.object(C, "load_dependencies", return_value=self.dependencies), \
                mock.patch.object(C, "_compare", return_value={"generated_io_only": float("nan")}):
            with self.assertRaises(ValueError):
                C.run_comparison(self.reference_path, self.baseline_path, self.candidate_path,
                                 self.source_root, output_path=nonfinite)
        self.assertFalse(nonfinite.exists())

    def test_source_injection_and_eight_donor_dependence_remain_explicit(self):
        self.assertEqual(self.report["reference_authentication"], "not_established_for_injected_dependencies")
        self.assertIsNone(self.report["uncertainty"]["interval"])
        self.assertIsNone(self.report["uncertainty"]["test"])
        self.assertIn("donor", self.report["uncertainty"]["status"])
        self.assertTrue(any("Eight donors" in item for item in self.report["remaining_limits"]))
        self.assertEqual(self.report["published_f1"]["mean"], 0.847)
        self.assertEqual(self.report["published_f1"]["role"], "reported_literature_value_not_a_native_rerun")

    def test_fixture_resource_admission_is_explicit_and_within_selected_caps(self):
        self.assertEqual(sum(self.npz_sizes.values()), NPY_TEMPLATE_BYTES)
        self.assertEqual(NPY_MAIN_READ_BYTES,
                         3 * (9 * 238272 + 476416) + 2 * (238272 + 9 * 128) + 2 * (476416 + 9 * 128))
        self.assertLessEqual(self.mat_writes, 40960)
        self.assertLessEqual(ARRAY_WRITE_BYTES, 1304640)
        self.assertLessEqual(ARRAY_READ_BYTES, ARRAY_READ_BOUND_PER_ATTEMPT)
        self.assertLessEqual(SMALL_WRITE_BYTES, SMALL_WRITE_BOUND)


class DependencyTests(unittest.TestCase):
    def test_each_dependency_pin_refuses_tamper(self):
        for selected in DEPENDENCY_PATHS:
            with self.subTest(selected=selected), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                for relative in DEPENDENCY_PATHS:
                    path = root / relative
                    path.parent.mkdir(parents=True, exist_ok=True)
                    body = (IMPLEMENTATIONS / relative).read_bytes()
                    write_small(path, body + b"\n# modified\n" if relative == selected else body)
                with mock.patch.object(C, "_module", side_effect=AssertionError(
                        "dependency executed before all closure pins authenticated")):
                    with self.assertRaises(ValueError):
                        C.load_dependencies(implementation_root=root)

    def test_missing_dependency_is_not_a_partial_admission(self):
        with tempfile.TemporaryDirectory() as temporary, self.assertRaises((ValueError, OSError)):
            C.load_dependencies(implementation_root=Path(temporary))


if __name__ == "__main__":
    unittest.main()
