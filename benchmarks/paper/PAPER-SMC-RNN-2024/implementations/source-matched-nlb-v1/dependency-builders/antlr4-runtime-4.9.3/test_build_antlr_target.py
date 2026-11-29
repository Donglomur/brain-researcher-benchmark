"""Generated builder-admission controls; never execute the backend or ANTLR."""
import copy
import email
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('antlr_target_controls', Path(__file__).with_name('build_antlr.py'))
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
namespace = {}
exec(builder.TOOL_CONSTRAINTS, namespace)
validate_tools = namespace['validate_tool_requirements']


def environment():
    return {'implementation_name': 'cpython', 'implementation_version': '3.10.22',
            'os_name': 'posix', 'platform_machine': 'x86_64',
            'platform_python_implementation': 'CPython', 'platform_release': 'generated-test-kernel',
            'platform_system': 'Linux', 'platform_version': 'generated-test-build',
            'python_full_version': '3.10.22', 'python_version': '3.10',
            'sys_platform': 'linux', 'extra': ''}


def metadata(name, version, requires=(), python='>=3.9'):
    text = 'Metadata-Version: 2.1\nName: ' + name + '\nVersion: ' + version + '\n'
    text += 'Requires-Python: ' + python + '\n'
    text += ''.join('Requires-Dist: ' + requirement + '\n' for requirement in requires)
    return email.message_from_string(text)


class BuilderTargetControls(unittest.TestCase):
    def test_all_and_only_selected_targets(self):
        for version, system, machine in [('3.11.18', 'linux', 'arm64'), ('3.11.18', 'linux', 'aarch64'),
                                         ('3.10.22', 'linux', 'x86_64')]:
            builder.validate_builder_target(version, system, machine)
        for target in [('3.11.17', 'linux', 'arm64'), ('3.11.18', 'linux', 'x86_64'),
                       ('3.10.21', 'linux', 'x86_64'), ('3.10.22', 'linux', 'arm64'),
                       ('3.10.22', 'darwin', 'x86_64'), ('3.10.22', 'win32', 'AMD64')]:
            with self.subTest(target=target), self.assertRaises(ValueError):
                builder.validate_builder_target(*target)

    def test_accepted_length_with_changed_wheel_payload_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'size/SHA256'):
            builder.validate_output_identity(bytes(144591))

    def test_actual_target_markers_and_all_active_constraints(self):
        versions = {'setuptools': '75.8.0', 'wheel': '0.45.1', 'packaging': '24.2'}
        data = {name: metadata(name, version) for name, version in versions.items()}
        data['wheel'] = metadata('wheel', '0.45.1', ['packaging>=24; python_version >= "3.10"',
                                                  'unselected-tool; platform_system == "Windows"',
                                                  'unselected-test; extra == "test"'])
        result = validate_tools(data, environment(), versions)
        self.assertEqual(result['wheel']['active_requires_dist'], ['packaging>=24; python_version >= "3.10"'])
        self.assertEqual(result['wheel']['inactive_requires_dist_count'], 2)
        changed = copy.deepcopy(data)
        changed['wheel']['Requires-Dist'] = 'packaging<24'
        with self.assertRaisesRegex(ValueError, 'dependency conflicts'):
            validate_tools(changed, environment(), versions)

    def test_missing_dependency_and_incompatible_python_are_rejected(self):
        versions = {'wheel': '0.45.1'}
        with self.assertRaisesRegex(ValueError, 'dependency conflicts'):
            validate_tools({'wheel': metadata('wheel', '0.45.1', ['packaging>=24'])}, environment(), versions)
        with self.assertRaisesRegex(ValueError, 'Python constraint conflicts'):
            validate_tools({'wheel': metadata('wheel', '0.45.1', python='>=3.11')}, environment(), versions)

    def test_missing_target_field_cannot_fall_back_to_host(self):
        target = environment(); del target['python_full_version']
        with self.assertRaisesRegex(ValueError, 'complete explicit'):
            validate_tools({'wheel': metadata('wheel', '0.45.1')}, target, {'wheel': '0.45.1'})

    def test_identity_urls_and_unselected_active_extras_are_rejected(self):
        versions = {'wheel': '0.45.1', 'packaging': '24.2'}
        base = {'wheel': metadata('wheel', '0.45.1'), 'packaging': metadata('packaging', '24.2')}
        for requirements in [['packaging @ https://example.invalid/package.whl'], ['packaging[tests]>=24']]:
            changed = dict(base); changed['wheel'] = metadata('wheel', '0.45.1', requirements)
            with self.subTest(requirements=requirements), self.assertRaises(ValueError):
                validate_tools(changed, environment(), versions)
        changed = dict(base); changed['wheel'] = metadata('wheel', '0.45.2')
        with self.assertRaisesRegex(ValueError, 'identity mismatch'):
            validate_tools(changed, environment(), versions)


if __name__ == '__main__':
    unittest.main()
