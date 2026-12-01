"""Metadata-only controls for the maintained host reference-domain adaptation.

These call the real HostRuntime methods. Scientific module loading and metric
computation are stubbed; no arrays, author source, targets or models are opened.
"""
from contextlib import contextmanager
import importlib.util
from pathlib import Path
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location(
    'cbramod_reference_domain_host', ROOT / 'science' / 'central_operator.py')
HOST = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(HOST)

VALID = {
    'balanced_accuracy': (None, 0.0, 1.0),
    'average_precision': (None, 0.0, 1.0),
    'trapezoidal_pr_auc': (None, 0.0, 1.0),
    'auroc': (None, 0.0, 1.0),
    'weighted_f1': (None, 0.0, 1.0),
    'cohen_kappa': (None, -1.0, -0.5, 0.0, 1.0),
    'pearson': (None, -1.0, -0.5, 0.0, 1.0),
    'r2': (None, -1e308, -10.0, 0.0, 1.0),
    'rmse': (None, 0.0, 1.0, 1e308),
}
INVALID = {
    'balanced_accuracy': (-1.0, -5e-324, 1.0000000000000002, 1.01),
    'average_precision': (-0.01, -5e-324, 1.0000000000000002, 1.01),
    'trapezoidal_pr_auc': (-0.01, -5e-324, 1.0000000000000002, 1.01),
    'auroc': (-0.01, -5e-324, 1.0000000000000002, 1.01),
    'weighted_f1': (-0.01, -5e-324, 1.0000000000000002, 1.01),
    'cohen_kappa': (-1.01, -1.0000000000000002, 1.0000000000000002, 1.01),
    'pearson': (-1.01, -1.0000000000000002, 1.0000000000000002, 1.01),
    'r2': (1.0000000000000002, 1.01),
    'rmse': (-1.0, -5e-324),
}


class ReferenceMetricDomains(unittest.TestCase):
    def harness(self, metrics, purpose, *, reject_candidate=False):
        events = []
        host = HOST.HostRuntime(ROOT / 'unused-prepared-source')
        gold = {'reference_metrics': metrics}
        plan = {'query': {'purpose': purpose}, 'reference_metrics': metrics}

        @contextmanager
        def modules():
            yield {'runtime/source/benchmark/public/PANEL.json': b'{}'}

        def references(value, panel, selected_purpose):
            events.append('reference_schema')
            self.assertIs(value, metrics)
            self.assertEqual(selected_purpose, purpose)
            # The unchanged scientific scorer owns roster/schema/finiteness.
            # Return one metadata row so the real host applies its domain guard.
            return [{'id': 'fixture__method__0', 'metrics': value}]

        def grade(candidate, query, panel, artifact_root, load_private):
            events.append('candidate_validation')
            if reject_candidate:
                raise ValueError('candidate refused before private access')
            result = load_private()
            events.append('comparison')
            return result

        def publish(value, *args):
            events.append('publish')
            self.assertIs(value, plan)
            return value

        scorer = types.SimpleNamespace(references=references, grade=grade)
        publisher = types.SimpleNamespace(publish=publish)

        def imported(name):
            if name == 'benchmark.private.score':
                return scorer
            if name == 'benchmark.private.prepare':
                return publisher
            self.fail('unexpected scientific import: ' + name)

        def private():
            events.append('private')
            return gold

        return types.SimpleNamespace(
            host=host, events=events, gold=gold, plan=plan, modules=modules,
            imported=imported, private=private,
            condition=('current_source_reproduction' if purpose == 'reproduction'
                       else 'matched_support_re_evaluation'))

    def grade(self, h):
        with patch.object(h.host, 'modules', h.modules), patch.object(
                HOST.importlib, 'import_module', side_effect=h.imported):
            return h.host.grade_artifacts(
                {}, h.plan['query'], ROOT / 'unused-artifacts',
                h.private, h.condition)

    def publish(self, h):
        with patch.object(h.host, 'modules', h.modules), patch.object(
                HOST.importlib, 'import_module', side_effect=h.imported):
            return h.host.publish_targets(
                h.plan, '0' * 64, ROOT, ROOT / 'unused-output', 1, h.condition)

    def test_grade_accepts_boundaries_none_and_valid_negative_values(self):
        for purpose in ('reproduction', 'improvement'):
            for metric, values in VALID.items():
                for value in values:
                    with self.subTest(purpose=purpose, metric=metric, value=value):
                        metrics = {metric: value}
                        h = self.harness(metrics, purpose)
                        result = self.grade(h)
                        self.assertIs(result['result'], h.gold)
                        self.assertIs(result['result']['reference_metrics'], metrics)
                        self.assertEqual(metrics, {metric: value})
                        self.assertEqual(h.events, [
                            'candidate_validation', 'private', 'reference_schema', 'comparison'])
                        self.assertTrue(result['reference_metric_domains_validated'])
                        self.assertFalse(result['reference_comparability_verified'])
                        self.assertFalse(result['historical_superiority_claim'])

    def test_grade_rejects_impossible_domains_before_comparison(self):
        for purpose in ('reproduction', 'improvement'):
            for metric, values in INVALID.items():
                for value in values:
                    with self.subTest(purpose=purpose, metric=metric, value=value):
                        h = self.harness({metric: value}, purpose)
                        with self.assertRaisesRegex(
                                ValueError, 'reference metric domain: fixture__method__0 ' + metric):
                            self.grade(h)
                        self.assertEqual(h.events, [
                            'candidate_validation', 'private', 'reference_schema'])

    def test_grade_keeps_private_loader_lazy(self):
        for purpose in ('reproduction', 'improvement'):
            with self.subTest(purpose=purpose):
                h = self.harness({'balanced_accuracy': -1.0}, purpose,
                                 reject_candidate=True)
                with self.assertRaisesRegex(ValueError, 'candidate refused'):
                    self.grade(h)
                self.assertEqual(h.events, ['candidate_validation'])

    def test_publish_rejects_impossible_domains_before_publisher(self):
        for purpose in ('reproduction', 'improvement'):
            for metric, values in INVALID.items():
                for value in values:
                    with self.subTest(purpose=purpose, metric=metric, value=value):
                        h = self.harness({metric: value}, purpose)
                        with self.assertRaisesRegex(ValueError, 'reference metric domain:'):
                            self.publish(h)
                        self.assertEqual(h.events, ['reference_schema'])

    def test_publish_accepts_boundaries_none_and_valid_negative_values(self):
        for purpose in ('reproduction', 'improvement'):
            for metric, values in VALID.items():
                for value in values:
                    with self.subTest(purpose=purpose, metric=metric, value=value):
                        metrics = {metric: value}
                        h = self.harness(metrics, purpose)
                        result = self.publish(h)
                        self.assertIs(result['result'], h.plan)
                        self.assertIs(h.plan['reference_metrics'], metrics)
                        self.assertEqual(metrics, {metric: value})
                        self.assertEqual(h.events, ['reference_schema', 'publish'])
                        self.assertTrue(result['reference_metric_domains_validated'])
                        self.assertFalse(result['reference_comparability_verified'])
                        self.assertFalse(result['historical_superiority_claim'])


if __name__ == '__main__':
    unittest.main()
