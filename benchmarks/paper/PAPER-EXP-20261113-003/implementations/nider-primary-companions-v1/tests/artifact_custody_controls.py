"""Generated artifact-custody regressions; no R or authentic scientific inputs."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("_companion_generated_fixtures", HERE / "generated_controls.py")
fixtures = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixtures)
replay, contract, base = fixtures.replay, fixtures.contract, fixtures.base


class ArtifactCustodyControls(unittest.TestCase):
    def assert_validation_rejects_replacement(self, name, replacement):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixtures.generated_bundle(root)
            original = contract.artifact_identity
            replaced = []
            def identify(path):
                observed = original(path)
                if path == root / name:
                    path.write_bytes(replacement(path.read_bytes()))
                    replaced.append(name)
                return observed
            with patch.object(contract, 'artifact_identity', side_effect=identify):
                with self.assertRaisesRegex(ValueError, 'artifact_changed_during_validation'):
                    contract.check_bundle(root, 'A', 1_000_000, base)
            self.assertEqual(replaced, [name])

    def test_reject_changed_json_after_inventory(self):
        def alter(raw):
            obj = json.loads(raw)
            obj['vectors']['TE']['values'][0]['value'] = .125
            return base.json_bytes(obj)
        self.assert_validation_rejects_replacement('dl/quest_self.json', alter)

    def test_reject_changed_png_after_inventory(self):
        name = next(iter(contract.FIGURES.values()))
        self.assert_validation_rejects_replacement(name, lambda raw: fixtures.generated_png(2, 1))

    def pipeline(self, mutate):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'out'
            args = fixtures.GeneratedCompanionControls().arguments(output)
            check = contract.check_bundle
            def checked(root, arm, limit, current_base):
                result = check(root, arm, limit, current_base)
                if mutate:
                    path = root / 'dl/quest_self.rds'
                    raw = path.read_bytes()
                    replacement = raw.replace(b'GENERATED', b'ALTEREDXX', 1)
                    self.assertNotEqual(raw, replacement)
                    self.assertEqual(len(raw), len(replacement))
                    path.write_bytes(replacement)
                return result
            def launch(command, *, cwd, env, **kwargs):
                fixtures.generated_bundle(cwd / 'out')
                return subprocess.CompletedProcess(command, 0, b'generated stdout', b'')
            with patch.object(contract, 'load_predecessor', return_value=base), \
                 patch.object(base, 'public_contract', return_value=fixtures.public), \
                 patch.object(base, 'read_pinned', return_value=b'GENERATED SOURCE'), \
                 patch.object(contract, 'source_manifest', return_value=fixtures.generated_manifest()), \
                 patch.object(contract, 'check_bundle', side_effect=checked), \
                 patch.object(replay.subprocess, 'run', side_effect=launch) as invoked:
                if mutate:
                    with self.assertRaisesRegex(ValueError, 'artifact_changed_during_copy'):
                        replay.run(args)
                    self.assertFalse((output / 'MANIFEST.json').exists())
                    record = json.loads((output / 'PROVENANCE.json').read_text())
                    self.assertFalse(record['artifact_bundle_complete'])
                else:
                    manifest = replay.run(args)
                    self.assertEqual(len(manifest['artifacts']), 26)
                    for name, identity in manifest['artifacts'].items():
                        raw = (output / name).read_bytes()
                        self.assertEqual(len(raw), identity['bytes'])
                        self.assertEqual(contract.digest(raw), identity['sha256'])
                    self.assertFalse(manifest['complete_primary_success'])
                invoked.assert_called_once()

    def test_failure_retention_records_observed_bytes_and_stops_at_EOF(self):
        # A second read after EOF fails this control immediately on the old loop.
        # This makes the regression deterministic without a real hung process.
        class EOFOnce:
            def __init__(self, stream):
                self.stream, self.at_eof = stream, False

            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.stream.close()

            def read(self, size):
                if self.at_eof:
                    raise AssertionError('retention retried EOF')
                raw = self.stream.read(size)
                self.at_eof = not raw
                return raw

        original_payload = b'ORIGINAL'
        cases = [('shortened', b'XY', 8), ('empty', b'', 8),
                 ('unchanged', original_payload, 12),
                 ('budget_prefix', original_payload, 4),
                 ('same_size_replacement', b'REPLACED', 12)]
        for label, replacement, limit in cases:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / 'out'
                args = fixtures.GeneratedCompanionControls().arguments(output)
                args.artifact_byte_limit = limit
                original_identity, original_open = contract.artifact_identity, Path.open
                native, changed = [None], [False]

                def launch(command, *, cwd, env, **kwargs):
                    native[0] = cwd / 'out/runtime.json'
                    native[0].write_bytes(original_payload)
                    (cwd / 'out/z-tail.bin').write_bytes(b'TAIL')
                    return subprocess.CompletedProcess(command, 1, b'', b'')

                def identify(path):
                    observed = original_identity(path)
                    if path == native[0]:
                        path.write_bytes(replacement)
                        changed[0] = True
                    return observed

                def guarded_open(path, *args, **kwargs):
                    stream = original_open(path, *args, **kwargs)
                    if changed[0] and path == native[0] and args == ('rb',):
                        return EOFOnce(stream)
                    return stream

                with patch.object(contract, 'load_predecessor', return_value=base), \
                     patch.object(base, 'public_contract', return_value=fixtures.public), \
                     patch.object(base, 'read_pinned', return_value=b'GENERATED SOURCE'), \
                     patch.object(contract, 'source_manifest', return_value=fixtures.generated_manifest()), \
                     patch.object(contract, 'artifact_identity', side_effect=identify), \
                     patch.object(Path, 'open', guarded_open), \
                     patch.object(replay.subprocess, 'run', side_effect=launch) as invoked:
                    with self.assertRaisesRegex(RuntimeError, 'native process failed'):
                        replay.run(args)
                    invoked.assert_called_once()
                self.assertTrue(changed[0])
                self.assertFalse((output / 'MANIFEST.json').exists())
                record = json.loads((output / 'PROVENANCE.json').read_text())
                self.assertEqual(record['status'], 'native_process_failed')
                self.assertFalse(record['artifact_bundle_complete'])
                self.assertFalse(record['complete_primary_success'])
                self.assertFalse(record['scientific_agreement_assessed'])
                item = record['rejected_native_files']['runtime.json']
                requested = min(len(original_payload), limit)
                expected = replacement[:requested]
                self.assertEqual(item['bytes'], len(original_payload))
                self.assertEqual(item['sha256'], contract.digest(original_payload))
                self.assertEqual(item['retained_bytes'], len(expected))
                self.assertEqual(item['retained_sha256'], contract.digest(expected))
                self.assertEqual(item['retention_short_read'], len(expected) < requested)
                self.assertEqual(item['truncated'], len(expected) < len(original_payload))
                self.assertEqual((output / item['retained_path']).read_bytes(), expected)
                tail = record['rejected_native_files']['z-tail.bin']
                tail_expected = b'TAIL'[:max(0, limit - len(expected))]
                self.assertEqual(tail['retained_bytes'], len(tail_expected))
                if tail_expected:
                    self.assertEqual((output / tail['retained_path']).read_bytes(), tail_expected)
                    self.assertEqual(tail['retained_sha256'], contract.digest(tail_expected))
                else:
                    self.assertIsNone(tail['retained_path'])
                    self.assertIsNone(tail['retained_sha256'])
                self.assertEqual(record['retained_native_payload_bytes'], len(expected) + len(tail_expected))
                self.assertLessEqual(record['retained_native_payload_bytes'], limit)

    def test_no_complete_manifest_for_changed_copy(self):
        self.pipeline(True)

    def test_unchanged_complete_publication_keeps_exact_pins(self):
        self.pipeline(False)


if __name__ == '__main__':
    unittest.main()
