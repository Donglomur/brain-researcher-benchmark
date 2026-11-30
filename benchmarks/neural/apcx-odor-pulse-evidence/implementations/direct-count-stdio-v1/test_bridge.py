"""Generated direct-observation controls; no authentic input, fit or provider."""
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
SOURCE = Path(os.environ.get("APCX_IMPLEMENTATIONS_ROOT", str(HERE.parent)))
sys.path.insert(0, str(HERE))
import bridge
sys.path.insert(0, str(SOURCE / "deposited-label"))
sys.path.insert(0, str(SOURCE / "deposited-label-score-v2"))
import episode_boundary as boundary
import released_profile as profile
import task as assembler

TEMP_WRITTEN_BYTES = 0


def opaque(text):
    return hashlib.sha256(text.encode()).hexdigest()


def episode(condition="matched", index=0, *, units=1, queries=10, full_cal=30, full_dev=10):
    s = {"session_id": opaque(f"GENERATED_SESSION_{index}"),
         "channel_ids": [opaque(f"GENERATED_UNIT_{index}_{u}") for u in range(units)],
         "calibration": [], "development": [], "queries": []}
    for split, n in (("calibration", 16 if condition == "matched" else full_cal),
                     ("development", 8 if condition == "matched" else full_dev), ("queries", queries)):
        for i in range(n):
            row = {"case_id": opaque(f"GENERATED_CASE_{index}_{split}_{i}"),
                   "spikes": [[(i + u + b) % 4 for b in range(90)] for u in range(units)]}
            if split != "queries":
                row.update(count=i % 19, high=int(i % 19 >= 9))
            s[split].append(row)
        s[split].sort(key=lambda r: r["case_id"])
    return {"schema": "apcx-one-public-session-v1", "profile": boundary.PROFILE,
            "profile_contract_sha256": boundary.CONTRACT, "profile_document_sha256": boundary.DOCUMENT,
            "condition": condition, "participant_packet_sha256": opaque("GENERATED_PACKET_" + condition),
            "invented": True, "session": s,
            "documentation_utf8": boundary.canonical(profile.DOCUMENTATION).decode()}


def answer(e, count=-2.5):
    return {"schema": bridge.ANSWER_SCHEMA, "episode_sha256": boundary.digest(e),
            "records": [{"case_id": r["case_id"], "count": count}
                        for r in reversed(e["session"]["queries"])]}


def prepare(e, capacity=bridge.MAX_OBSERVATION_BYTES):
    return bridge.prepare(e, boundary.digest(e), capacity, boundary)


def write(path, body):
    global TEMP_WRITTEN_BYTES
    path.write_bytes(body)
    TEMP_WRITTEN_BYTES += len(body)


class NeverRead(io.BytesIO):
    def read(self, *args):
        raise AssertionError("input consumed before observation admission")


class DirectControls(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.e = episode()
        self.path = self.root / "episode.json"
        write(self.path, bridge.canonical(self.e))

    def run_main(self, raw=None, *, e=None, pin=None, capacity=bridge.MAX_OBSERVATION_BYTES,
                 source=SOURCE, incoming=None, outgoing=None):
        e = self.e if e is None else e
        if e is not self.e:
            write(self.path, bridge.canonical(e))
        raw = bridge.canonical(answer(e)) if raw is None else raw
        out = io.BytesIO() if outgoing is None else outgoing
        err = io.BytesIO()
        code = bridge.main(
            ["--episode", str(self.path), "--episode-sha256", boundary.digest(e) if pin is None else pin,
             "--max-observation-bytes", str(capacity), "--source-root", str(source)],
            incoming=io.BytesIO(raw) if incoming is None else incoming, outgoing=out, errors=err)
        return code, out.getvalue(), err.getvalue()

    def test_main_emits_one_whole_observation_and_original_response(self):
        code, out, err = self.run_main()
        self.assertEqual((code, err), (0, b""))
        observation, final = map(json.loads, out.splitlines())
        self.assertEqual(observation["episode"], self.e)
        self.assertEqual(observation["condition_support"],
                         {"condition": "matched", "calibration_trials": 16,
                          "development_trials": 8, "query_trials": 10})
        response = final["response"]
        self.assertEqual(set(response), {"schema", "profile", "condition", "session_id",
                                        "participant_packet_sha256", "episode_sha256", "records"})
        self.assertEqual(response["schema"], "apcx-candidate-session-result-v1")
        self.assertEqual(response["episode_sha256"], boundary.digest(self.e))
        self.assertEqual(response["participant_packet_sha256"], self.e["participant_packet_sha256"])
        boundary.validate_candidate_records(self.e, response["records"])
        self.assertEqual([r["case_id"] for r in response["records"]],
                         [r["case_id"] for r in self.e["session"]["queries"]])
        self.assertTrue(all(r["count"] == -2.5 for r in response["records"]))
        self.assertEqual(final["response_sha256"], hashlib.sha256(bridge.canonical(response)).hexdigest())
        for key in ("scientific_qualification", "process_isolation_verified", "token_capacity_verified"):
            self.assertIs(final[key], False)

    def test_every_unit_bin_and_max_int32_is_preserved_without_first500_fill(self):
        e = episode(units=19)
        e["session"]["queries"][-1]["spikes"][-1][-1] = 2**31 - 1
        frozen, body = prepare(e)
        observation = json.loads(body)
        self.assertEqual(observation["episode"], e)
        self.assertEqual(observation["episode"]["session"]["queries"][-1]["spikes"][-1][-1], 2147483647)
        self.assertEqual(observation["observed_half_open_interval_ms"], [500, 5000])
        self.assertEqual(observation["bins_per_unit"], 90)
        self.assertEqual(observation["bin_width_ms"], 50)
        self.assertEqual(observation["first_500_ms"], "unobserved_not_zero")
        self.assertEqual(frozen, e)

    def test_both_conditions_keep_identical_queries_and_explicit_different_support(self):
        a, b = episode(), episode("full_calibration")
        oa, ob = (json.loads(prepare(e)[1]) for e in (a, b))
        self.assertEqual(oa["episode"]["session"]["queries"], ob["episode"]["session"]["queries"])
        self.assertEqual(oa["episode"]["session"]["channel_ids"], ob["episode"]["session"]["channel_ids"])
        self.assertEqual((oa["condition_support"]["calibration_trials"],
                          ob["condition_support"]["calibration_trials"]), (16, 30))
        self.assertEqual((oa["condition_support"]["development_trials"],
                          ob["condition_support"]["development_trials"]), (8, 10))
        self.assertEqual(ob["condition_support"]["condition"], "full_calibration")

    def test_capacity_exact_boundary_and_no_partial_output_below(self):
        _, body = prepare(self.e)
        code, out, err = self.run_main(capacity=len(body))
        self.assertEqual((code, err), (0, b""))
        self.assertEqual(out.splitlines(keepends=True)[0], body)
        code, out, err = self.run_main(capacity=len(body) - 1, incoming=NeverRead())
        self.assertEqual((code, out), (2, b""))
        self.assertEqual(json.loads(err)["code"], "operator_input_refused")

    def test_invalid_capacity_refused_before_input_or_output(self):
        for capacity in (0, -1, bridge.MAX_OBSERVATION_BYTES + 1):
            with self.subTest(capacity=capacity):
                code, out, err = self.run_main(capacity=capacity, incoming=NeverRead())
                self.assertEqual((code, out), (2, b""))
                self.assertEqual(json.loads(err)["code"], "operator_input_refused")
        with self.assertRaises(ValueError):
            prepare(self.e, True)

    def test_target_metadata_and_wrong_document_refused_before_channel(self):
        changes = [
            lambda e: e["session"]["queries"][0].update(count=8),
            lambda e: e["session"].update(animal="hidden identity"),
            lambda e: e.update(owner_path="/private/OWNER"),
            lambda e: e.update(documentation_utf8=e["documentation_utf8"] + "extra instructions"),
            lambda e: e["session"]["queries"][0]["spikes"][0].pop(),
        ]
        for change in changes:
            e = copy.deepcopy(self.e)
            change(e)
            with self.subTest(change=change):
                code, out, err = self.run_main(e=e, incoming=NeverRead())
                self.assertEqual((code, out), (2, b""))
                self.assertEqual(json.loads(err)["code"], "operator_input_refused")

    def test_source_and_episode_pin_refusal_never_executes_untrusted_source(self):
        folder = self.root / "deposited-label"
        folder.mkdir()
        write(folder / "episode_boundary.py", b"raise AssertionError('must not execute')\n")
        for source, pin in ((self.root, boundary.digest(self.e)), (SOURCE, "0" * 64)):
            with self.subTest(source=source):
                code, out, err = self.run_main(source=source, pin=pin, incoming=NeverRead())
                self.assertEqual((code, out), (2, b""))
                self.assertEqual(json.loads(err)["code"], "operator_input_refused")

    def test_missing_duplicate_extra_and_support_case_answers_cannot_finish(self):
        valid = answer(self.e)
        mutations = []
        missing = copy.deepcopy(valid); missing["records"].pop(); mutations.append(missing)
        duplicate = copy.deepcopy(valid); duplicate["records"][0] = duplicate["records"][1]; mutations.append(duplicate)
        extra = copy.deepcopy(valid); extra["records"].append({"case_id": opaque("extra"), "count": 2}); mutations.append(extra)
        support = copy.deepcopy(valid); support["records"][0]["case_id"] = self.e["session"]["calibration"][0]["case_id"]; mutations.append(support)
        for a in mutations:
            with self.subTest(a=a):
                code, out, err = self.run_main(bridge.canonical(a))
                self.assertEqual(code, 2)
                self.assertEqual(len(out.splitlines()), 1)
                self.assertEqual(json.loads(err)["code"], "answer_refused")

    def test_cross_session_and_cross_condition_answers_refused(self):
        for other in (episode(index=1), episode("full_calibration")):
            with self.subTest(condition=other["condition"]):
                code, out, err = self.run_main(bridge.canonical(answer(other)))
                self.assertEqual(code, 2)
                self.assertEqual(len(out.splitlines()), 1)
                self.assertEqual(json.loads(err)["code"], "answer_refused")

    def test_nonfinite_boolean_string_and_extreme_integer_counts_refused(self):
        for value in (True, False, "7", None, float("inf"), float("nan"), 10**400):
            a = answer(self.e); a["records"][0]["count"] = value
            raw = (json.dumps(a) + "\n").encode()
            with self.subTest(value=type(value).__name__):
                code, out, err = self.run_main(raw)
                self.assertEqual(code, 2)
                self.assertEqual(len(out.splitlines()), 1)
                self.assertEqual(json.loads(err)["code"], "answer_refused")

    def test_duplicate_keys_invalid_utf8_extra_fields_and_empty_answers_refused(self):
        good = bridge.canonical(answer(self.e))
        extra = answer(self.e); extra["tool_call"] = {"path": "/private/OWNER"}
        for raw in (b"", b"\xff", b'{"schema":"x","schema":"y"}', bridge.canonical(extra)):
            with self.subTest(raw=raw):
                code, out, err = self.run_main(raw)
                self.assertEqual(code, 2)
                self.assertEqual(len(out.splitlines()), 1)
                self.assertEqual(json.loads(err)["code"], "answer_refused")
                self.assertNotIn(b"/private/OWNER", err)
        self.assertEqual(self.run_main(good)[0], 0)

    def test_trailing_second_answer_is_not_a_retry_or_replacement(self):
        first, second = answer(self.e, -5), answer(self.e, 999)
        for raw in (bridge.canonical(first) + bridge.canonical(second),
                    b'{"invalid":true}\n' + bridge.canonical(second)):
            code, out, err = self.run_main(raw)
            self.assertEqual(code, 2)
            self.assertEqual(len(out.splitlines()), 1)
            self.assertEqual(json.loads(err)["code"], "answer_refused")

    def test_answer_byte_bound_includes_whitespace_without_truncation(self):
        good = bridge.canonical(answer(self.e))
        exact = good + b" " * (bridge.MAX_ANSWER_BYTES - len(good))
        self.assertEqual(self.run_main(exact)[0], 0)
        code, out, err = self.run_main(exact + b" ")
        self.assertEqual(code, 2)
        self.assertEqual(len(out.splitlines()), 1)
        self.assertEqual(json.loads(err)["code"], "answer_refused")

    def test_preparation_detaches_source_and_retains_complete_support_labels(self):
        frozen, body = prepare(self.e)
        before = copy.deepcopy(frozen)
        self.e["session"]["queries"][0]["spikes"][0][0] = 9999
        self.assertEqual(frozen, before)
        obs = json.loads(body)
        for split in ("calibration", "development"):
            self.assertEqual(obs["episode"]["session"][split], before["session"][split])
        self.assertTrue(all(set(r) == {"case_id", "spikes"} for r in obs["episode"]["session"]["queries"]))

    def test_nonordinary_or_oversized_episode_refused(self):
        alias = self.root / "alias.json"; alias.symlink_to(self.path)
        with self.assertRaises(ValueError):
            bridge.read_episode(alias)
        hard = self.root / "hard.json"; os.link(self.path, hard)
        with self.assertRaises(ValueError):
            bridge.read_episode(self.path)
        hard.unlink()
        # Oversize admission is exercised without creating a large file.
        oversized = SimpleNamespace(st_mode=0o100600, st_nlink=1,
                                    st_size=bridge.MAX_EPISODE_BYTES + 1)
        with mock.patch.object(bridge.os, "fstat", return_value=oversized):
            with self.assertRaises(ValueError):
                bridge.read_episode(self.path)

    def test_output_failure_never_consumes_an_answer_or_claims_success(self):
        class Broken(io.BytesIO):
            def write(self, body):
                raise BrokenPipeError("generated transport failure")
        code, out, err = self.run_main(incoming=NeverRead(), outgoing=Broken())
        self.assertEqual((code, out), (2, b""))
        self.assertEqual(json.loads(err)["code"], "transport_failed")

    def test_real_cli_complete_pipe_and_natural_exit(self):
        command = [sys.executable, "-I", "-S", "-B", str(HERE / "bridge.py"),
                   "--episode", str(self.path), "--episode-sha256", boundary.digest(self.e),
                   "--source-root", str(SOURCE), "--max-observation-bytes", str(bridge.MAX_OBSERVATION_BYTES)]
        result = subprocess.run(command, input=bridge.canonical(answer(self.e)), capture_output=True,
                                timeout=10, check=False)
        self.assertEqual((result.returncode, result.stderr), (0, b""))
        obs, final = map(json.loads, result.stdout.splitlines())
        self.assertEqual(obs["episode"], self.e)
        boundary.validate_candidate_records(self.e, final["response"]["records"])

    def test_all86_responses_reach_unchanged_assembler_without_owner_reads(self):
        packets, responses = {}, {}
        for condition in boundary.CONDITIONS:
            es = [episode(condition, i, units=9 if i < 39 else 8,
                          queries=52 if i < 6 else 51, full_cal=151 if i < 32 else 150, full_dev=50)
                  for i in range(43)]
            packets[condition] = {
                "schema": "apcx-deposited-label-participant-v1", "profile": boundary.PROFILE,
                "profile_contract_sha256": boundary.CONTRACT, "condition": condition,
                "documentation_utf8": es[0]["documentation_utf8"], "documentation_sha256": boundary.DOCUMENT,
                "sessions": sorted((e["session"] for e in es), key=lambda s: s["session_id"]), "invented": True}
            for e in boundary.from_public_packet(packets[condition]):
                frozen, prompt = prepare(e)
                self.assertEqual(json.loads(prompt)["episode"], e)
                response = bridge.finish(frozen, boundary.digest(e), bridge.canonical(answer(e)), boundary)["response"]
                responses[(condition, e["session"]["session_id"])] = response
        self.assertEqual(len(responses), 86)
        for condition, expected in (("matched", (688, 344)), ("full_calibration", (6482, 2150))):
            ss = packets[condition]["sessions"]
            self.assertEqual(sum(len(s["channel_ids"]) for s in ss), 383)
            self.assertEqual(tuple(sum(len(s[k]) for s in ss) for k in ("calibration", "development")), expected)
            self.assertEqual(sum(len(s["queries"]) for s in ss), 2199)
        root = self.root / "responses"; root.mkdir()
        for condition in boundary.CONDITIONS:
            (root / condition).mkdir()
        for condition, sid in responses:
            (root / condition / (sid + ".json")).touch()
        def read(path, budget, maximum):
            key = (Path(path).parent.name, Path(path).stem)
            self.assertIn(key, responses)  # No owner pathname can enter this reader.
            return copy.deepcopy(responses[key])
        with mock.patch.object(assembler, "read_json", side_effect=read):
            joined = assembler.complete_responses(root, packets, assembler.budget())
            self.assertEqual([len(joined[c]) for c in boundary.CONDITIONS], [43, 43])
            self.assertEqual([sum(len(r["records"]) for r in joined[c].values())
                              for c in boundary.CONDITIONS], [2199, 2199])
            # A missing final session must fail the same unchanged whole-set gate.
            final_path = sorted(root.glob("*/*.json"))[-1]
            final_path.unlink()
            with self.assertRaisesRegex(ValueError, "exact86"):
                assembler.complete_responses(root, packets, assembler.budget())


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(DirectControls)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    passed = result.testsRun == 18 and result.wasSuccessful() and not result.skipped
    print(json.dumps({"generated_only": True, "authentic_inputs_read": False, "model_calls": 0,
                      "temporary_written_bytes": TEMP_WRITTEN_BYTES,
                      "tests": result.testsRun, "passed": passed}, sort_keys=True))
    raise SystemExit(0 if passed else 1)
