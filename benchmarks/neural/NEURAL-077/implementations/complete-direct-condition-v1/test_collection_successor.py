"""Generated stdlib controls; no neural data or native NumPy serialization."""
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest import mock


HERE = Path(__file__).resolve().parent


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


successor = load(HERE / "collection_successor.py", "collection_successor_test")
response = load(HERE.parent / "direct-response/portable/response_contract.py",
                "collection_successor_response_test")


def generated_members(predecessor):
    ids = [f"{case}-{i:024x}" for case in predecessor.CASES for i in range(200)]
    manifest = {"development_ids": ids, "query_count": 400,
                "demonstration_count": 4, "natural_class_prior_supplied": False}
    return {
        "manifest.json": predecessor.encoded(manifest),
        "queries.jsonl": b"".join(predecessor.encoded({"trial_id": i,
            "channels": [[0], [1]]}) for i in ids),
        "demonstrations.json": b'[{"generated":true}]\n',
        "prompt.txt": (predecessor.NO_TOOLS
            + "\n{{demonstrations_json}}\n{{query_json}}\n").encode(),
        "response_schema.json": b"{}\n",
    }


def envelopes(contexts):
    return [{"ordinal": row["ordinal"], "trial_id": row["trial_id"],
             "context_sha256": row["context_sha256"], "status": "ok", "error": None,
             "response": json.dumps({"trial_id": row["trial_id"],
                "target_probability": 0.25 if row["ordinal"] % 2 else 0.75})}
            for row in contexts]


def ledger(rows, newline=b"\n", width=None):
    bodies = [json.dumps(row, separators=(",", ":")).encode() for row in rows]
    if width is not None:
        if not all(len(body) <= width for body in bodies):
            raise AssertionError("Generated envelope already exceeds requested width")
        bodies = [body.ljust(width, b" ") for body in bodies]
    return newline.join(bodies) + newline


class CollectionSuccessorTests(unittest.TestCase):
    def setUp(self):
        self.predecessor = successor.load_predecessor()
        self.members = generated_members(self.predecessor)
        self.contexts = list(self.predecessor.context_rows(
            self.members, self.predecessor.CONDITIONS[0]))
        self.rows = envelopes(self.contexts)
        self.probabilities = [0.25 if i % 2 else 0.75 for i in range(400)]

    def assert_maximum_ledger(self, newline):
        raw = ledger(self.rows[::-1], newline, width=16384)
        self.assertEqual(len(raw), 400 * (16384 + len(newline)))
        self.assertEqual(self.predecessor.response_values(raw, self.contexts, response),
                         self.probabilities)

    def test_maximum_envelopes_with_lf(self):
        self.assert_maximum_ledger(b"\n")

    def test_maximum_envelopes_with_crlf(self):
        self.assert_maximum_ledger(b"\r\n")

    def test_oversized_envelope_rejected_below_aggregate_limit(self):
        bodies = ledger(self.rows).splitlines()
        bodies[0] = bodies[0].ljust(16385, b" ")
        raw = b"\n".join(bodies) + b"\n"
        self.assertLess(len(raw), 400 * 16384)
        with self.assertRaisesRegex(ValueError, "Bounded attempt envelope"):
            self.predecessor.response_values(raw, self.contexts, response)

    def test_oversized_inner_response_still_rejected(self):
        self.rows[0]["response"] = self.rows[0]["response"].ljust(4097, " ")
        raw = ledger(self.rows)
        self.assertLess(max(map(len, raw.splitlines())), 16384)
        with self.assertRaisesRegex(ValueError, "Bounded UTF-8 response"):
            self.predecessor.response_values(raw, self.contexts, response)

    def test_399_and_401_attempts_rejected(self):
        for rows in (self.rows[:-1], self.rows + [self.rows[0]]):
            with self.subTest(count=len(rows)), self.assertRaisesRegex(
                    ValueError, "Exactly400 attempts"):
                self.predecessor.response_values(ledger(rows), self.contexts, response)

    def test_duplicate_attempt_rejected(self):
        self.rows[-1] = self.rows[0]
        with self.assertRaisesRegex(ValueError, "Unknown/duplicate attempt ordinal"):
            self.predecessor.response_values(ledger(self.rows), self.contexts, response)

    def assert_refused_before_execution(self, root):
        with mock.patch.object(successor, "HERE", root), mock.patch(
                "builtins.exec", side_effect=AssertionError("Unverified source executed")) as execute:
            with self.assertRaises((ValueError, OSError)):
                successor.load_predecessor()
            execute.assert_not_called()

    def test_tampered_predecessor_refused_before_execution(self):
        original = (HERE / "delivery.py").read_bytes()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "delivery.py").write_bytes(original[:-1] + b" ")
            self.assert_refused_before_execution(root)

    def test_missing_predecessor_refused_before_execution(self):
        with tempfile.TemporaryDirectory() as temporary:
            self.assert_refused_before_execution(Path(temporary))

    def test_linked_predecessor_refused_before_execution(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "delivery.py").symlink_to(HERE / "delivery.py")
            self.assert_refused_before_execution(root)

    def test_each_load_gets_fresh_module_state(self):
        self.predecessor.MAX_RESPONSES = 0
        self.predecessor.audit_marker = object()
        following = successor.load_predecessor()
        self.assertIsNot(following, self.predecessor)
        self.assertEqual(following.MAX_RESPONSES, 400 * (16384 + 2))
        self.assertFalse(hasattr(following, "audit_marker"))

    def test_only_aggregate_constant_changes_from_frozen_predecessor(self):
        original = load(HERE / "delivery.py", "collection_successor_original_test")
        self.assertEqual(original.MAX_RESPONSES, 400 * 16384)
        self.assertEqual(self.predecessor.MAX_RESPONSES, 400 * (16384 + 2))
        before = {name: value for name, value in vars(original).items()
                  if not name.startswith("__") and name != "MAX_RESPONSES"}
        after = {name: value for name, value in vars(self.predecessor).items()
                 if not name.startswith("__") and name != "MAX_RESPONSES"}
        self.assertEqual(set(before), set(after))
        for name, value in before.items():
            with self.subTest(name=name):
                if isinstance(value, types.FunctionType):
                    self.assertEqual(value.__code__, after[name].__code__)
                    self.assertEqual(value.__defaults__, after[name].__defaults__)
                    self.assertEqual(value.__kwdefaults__, after[name].__kwdefaults__)
                else:
                    self.assertEqual(value, after[name])
        self.assertEqual(self.predecessor.__file__, str(HERE / "delivery.py"))

    def test_cli_does_not_offer_build(self):
        with mock.patch.object(successor, "load_predecessor") as loader:
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as result:
                successor.main(["build"])
            self.assertEqual(result.exception.code, 2)
            loader.assert_not_called()

    def test_current_descriptor_authenticates_successor_and_frozen_sources(self):
        repository = HERE.parents[4]
        descriptor = repository / ("benchmarks/integrity/current-closures/"
            "neural077-envelope-framing/CURRENT_SOURCE.json")
        current = json.loads(descriptor.read_text())
        self.assertEqual(current["schema"], "neural077_standalone_collection_successor_v1")
        self.assertIs(current["scientific_qualification"], False)
        self.assertIs(current["frozen_transports_migrated"], False)
        predecessor = current["predecessor"]
        self.assertEqual(predecessor, {
            "path": (HERE / "delivery.py").relative_to(repository).as_posix(),
            "bytes": 16152,
            "sha256": "382dd03d79c7b8c94eba799dd171c0fbfede294eeb9d01a790539c6901bcdc99",
        })
        self.assertTrue(current["members"])
        self.assertTrue(current["historical"])
        pins = {predecessor["path"]: {key: predecessor[key] for key in ("bytes", "sha256")}}
        for category in ("members", "historical"):
            for relative, pin in current[category].items():
                self.assertFalse(Path(relative).is_absolute())
                self.assertNotIn("..", Path(relative).parts)
                if relative in pins:
                    self.assertEqual(pins[relative], pin)
                pins[relative] = pin
        for relative, pin in pins.items():
            with self.subTest(path=relative):
                body = (repository / relative).read_bytes()
                self.assertEqual(len(body), pin["bytes"])
                self.assertEqual(hashlib.sha256(body).hexdigest(), pin["sha256"])

    def test_collect_admits_maximum_crlf_ledger_with_stub_serialization(self):
        """Exercise actual file cap, packet pins, context join and capture path."""
        predecessor = self.predecessor
        pins = {name: (len(body), hashlib.sha256(body).hexdigest())
                for name, body in self.members.items()}
        arrays = {}
        numpy = types.ModuleType("numpy")
        numpy.float64 = object()
        numpy.asarray = lambda values, dtype=None: list(values)

        def save(destination, **values):
            arrays.update(values)
            destination.write(b"GENERATED_STUB_NOT_NPZ")

        numpy.savez = save
        validator = mock.Mock()
        modules = {"exporter": types.SimpleNamespace(PINS=pins), "response": response,
                   "validator": types.SimpleNamespace(validate=validator)}
        raw = ledger(self.rows[::-1], b"\r\n", width=16384)
        self.assertGreater(len(raw), 400 * 16384)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            delivery = root / "delivery"
            (delivery / "public").mkdir(parents=True)
            for name, body in self.members.items():
                (delivery / "public" / name).write_bytes(body)
            responses = root / "responses.jsonl"
            responses.write_bytes(raw)
            output = root / "accepted"
            with mock.patch.object(successor, "load_predecessor", return_value=predecessor), \
                    mock.patch.object(predecessor, "dependencies", return_value=modules), \
                    mock.patch.dict(sys.modules, {"numpy": numpy}):
                result = successor.collect(delivery, predecessor.CONDITIONS[0], responses, output)
            ids = [row["trial_id"] for row in self.contexts]
            self.assertEqual(arrays["trial_ids"], ids)
            self.assertEqual(arrays["target_probability"], self.probabilities)
            self.assertEqual((output / "attempts.jsonl").read_bytes(), raw)
            self.assertEqual((output / "submission.npz").read_bytes(), b"GENERATED_STUB_NOT_NPZ")
            self.assertEqual(result["status"], "complete_unscored_submission")
            self.assertEqual(result["responses"], 400)
            self.assertEqual(result["private_target_reads"], 0)
            self.assertIs(result["scoring_performed"], False)
            self.assertEqual(json.loads((output / "COMPLETE.json").read_text()), result)
            self.assertFalse((output / "FAILED.json").exists())
            validator.assert_called_once_with(output / "submission.npz",
                {case: [identifier for identifier in ids if identifier.startswith(case + "-")]
                 for case in predecessor.CASES})


if __name__ == "__main__":
    unittest.main()
