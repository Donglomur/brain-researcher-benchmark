"""Post-registration maintained-consumer selection, then grade-role controls."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[4]
sys.path.insert(0, str(ROOT / 'src'))
from neurobench.cli import runtime_manifests


class RegistrySelectionTests(unittest.TestCase):
    def test_maintained_consumer_selects_current_captured_role(self):
        path, manifest = runtime_manifests(ROOT)['NEURAL-042']
        self.assertEqual(path, HERE / 'manifest.json')
        self.assertFalse(manifest['admission']['runnable'])
        entry = manifest['entrypoints']['captured_role']
        self.assertEqual(ROOT / entry['argv'][3], HERE / 'launch.py')
        self.assertEqual(entry['sha256'], hashlib.sha256((HERE / 'launch.py').read_bytes()).hexdigest())
        current = json.loads((HERE / 'CURRENT_SOURCE.json').read_text())
        for name, expected in current['files'].items():
            raw = (HERE / name).read_bytes()
            self.assertEqual({'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}, expected, name)
        source = manifest['current_source']
        raw = (HERE / source['path']).read_bytes()
        self.assertEqual(source['bytes'], len(raw))
        self.assertEqual(source['sha256'], hashlib.sha256(raw).hexdigest())
        closure = json.loads(raw)
        self.assertIn('program/comparison.py', closure['files'])
        self.assertEqual(manifest['protected_grading_execution']['selected_module'], 'runtime/program/grade.py')
        self.assertEqual(manifest['protected_grading_execution']['comparison'], 'runtime/program/comparison.py')


def load_tests(loader, tests, pattern):
    spec = importlib.util.spec_from_file_location('neural042_selected_role_controls', HERE / 'tests/test_selected_entry.py')
    control = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(control)
    # The real subprocess positives execute the actual maintained selector's argv.
    _, selected = runtime_manifests(ROOT)['NEURAL-042']
    control.LAUNCH_ARGV = selected['entrypoints']['captured_role']['argv']
    tests.addTests(loader.loadTestsFromModule(control))
    return tests


if __name__ == '__main__':
    unittest.main()
