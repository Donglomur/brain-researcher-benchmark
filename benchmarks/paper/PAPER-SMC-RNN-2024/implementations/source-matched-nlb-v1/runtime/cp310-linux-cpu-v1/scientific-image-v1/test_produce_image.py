"""Small adversarial source controls: no Docker, pip, real reset or science."""
import base64
import copy
import csv
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import stat
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parent

def load(name):
    spec = importlib.util.spec_from_file_location('smc_test_' + name, ROOT / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

producer = load('produce_image')
installer = load('install_generic')
probe = load('probe_generic')


def hashbytes(value):
    return hashlib.sha256(value).hexdigest()


def make_wheel(folder, extra=None, corrupt_record=False):
    entries = {'fixture/__init__.py': b'value = 1\n',
               'fixture/data/example.bin': b'legitimate generic package fixture\0\x01',
               'fixture-1.0.dist-info/METADATA': b'Metadata-Version: 2.1\nName: fixture\nVersion: 1.0\n',
               'fixture-1.0.dist-info/WHEEL': b'Wheel-Version: 1.0\nGenerator: source-control\nRoot-Is-Purelib: true\nTag: py3-none-any\n'}
    entries.update(extra or {})
    rows = []
    for name, payload in entries.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(payload).digest()).rstrip(b'=').decode()
        rows.append([name, 'sha256=' + ('A' * 43 if corrupt_record and name.endswith('__init__.py') else digest), str(len(payload))])
    record = 'fixture-1.0.dist-info/RECORD'
    out = io.StringIO(newline=''); writer = csv.writer(out); writer.writerows(rows + [[record, '', '']])
    entries[record] = out.getvalue().encode()
    path = folder / 'fixture-1.0-py3-none-any.whl'
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, payload in entries.items():
            info = zipfile.ZipInfo(name); info.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(info, payload)
    raw = path.read_bytes()
    return path, {'name': 'fixture', 'version': '1.0', 'bytes': len(raw), 'sha256': hashbytes(raw)}, entries


def fixture_report(folder):
    content = b'generic wheel fixture\0\x01'
    path = probe.SITE + '/fixture/data/example.bin'
    files = [{'path': path, 'bytes': len(content), 'sha256': hashbytes(content), 'mode': 0o644,
              'origin': {'distribution': 'package0', 'wheel_sha256': 'a' * 64,
                         'member': 'fixture/data/example.bin', 'kind': 'wheel-record'}}]
    interpreter = b'fake interpreter identity; never executable\n'
    report = {'schema': 'smc-image-install-result-v1', 'status': 'PASS', 'lease': 'c' * 32,
              'lock_sha256': probe.LOCK_SHA256, 'base_image_id': probe.BASE_IMAGE_ID,
              'prefix': probe.PREFIX, 'python': probe.VERSION,
              'distributions': {'package' + str(i): '1.0' for i in range(34)},
              'files': files, 'directories': probe.needed_directories(files),
              'removed_base_paths': [], 'base_interpreter': {'path': probe.PYTHON,
              'resolved': '/usr/local/bin/python3.10', 'bytes': len(interpreter), 'sha256': hashbytes(interpreter)},
              'pip_check': True, 'scientific_qualification': False}
    # The report's directory closure only includes bin if a declared script is
    # present. The retained base bin is still created independently for ABI.
    for directory in report['directories'] + ['/usr/local/bin']:
        target = folder / directory.lstrip('/'); target.mkdir(parents=True, exist_ok=True); target.chmod(0o755)
    payload = folder / path.lstrip('/'); payload.write_bytes(content); payload.chmod(0o644)
    real = folder / 'usr/local/bin/python3.10'; real.write_bytes(interpreter); real.chmod(0o755)
    (folder / 'usr/local/bin/python').symlink_to('python3.10')
    return report, content


def tar_bytes(entries):
    result = io.BytesIO()
    with tarfile.open(fileobj=result, mode='w', format=tarfile.USTAR_FORMAT) as archive:
        for name, payload, kind, mode in entries:
            info = tarfile.TarInfo(name); info.mode = mode; info.uid = info.gid = 0
            info.type = kind
            if kind == tarfile.REGTYPE:
                info.size = len(payload); archive.addfile(info, io.BytesIO(payload))
            else:
                if kind == tarfile.SYMTYPE: info.linkname = '/author/payload'
                archive.addfile(info)
    return result.getvalue()


def saved_fixture(report, payload, extra=None, wrong_prefix=False, added_tail=b''):
    base_layers = [tar_bytes([('base' + str(i), bytes([i]), tarfile.REGTYPE, 0o644)]) for i in range(4)]
    entries = [(p.lstrip('/'), b'', tarfile.DIRTYPE, 0o755) for p in report['directories']]
    entries += [(report['files'][0]['path'].lstrip('/'), payload, tarfile.REGTYPE, 0o644)]
    entries += extra or []
    layers = base_layers + [tar_bytes(entries) + added_tail]
    diffids = ['sha256:' + hashbytes(x) for x in layers]
    base = diffids[:4]
    if wrong_prefix: diffids[0] = 'sha256:' + 'f' * 64
    config = json.dumps({'rootfs': {'type': 'layers', 'diff_ids': diffids}}).encode()
    image_id = 'sha256:' + hashbytes(config)
    names = [('%064x' % (i + 1)) + '/layer.tar' for i in range(5)]
    manifest = json.dumps([{'Config': image_id[7:] + '.json', 'RepoTags': ['fixture:owned'], 'Layers': names}]).encode()
    outer = [(n, b, tarfile.REGTYPE, 0o644) for n, b in zip(names, layers)]
    # Manifest/config deliberately come after all streamed layers.
    outer += [('manifest.json', manifest, tarfile.REGTYPE, 0o644), (image_id[7:] + '.json', config, tarfile.REGTYPE, 0o644)]
    return tar_bytes(outer), image_id, base


class WheelControls(unittest.TestCase):
    def test_pinned_fixture_allowed_and_installed_record_verified(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve(); wheel, row, entries = make_wheel(root)
            plan = installer.record_mapping(wheel, row)
            for path, item in plan['files'].items():
                target = root / path.lstrip('/'); target.parent.mkdir(parents=True, exist_ok=True)
                origin = item['origin']
                if origin['kind'] == 'wheel-record': body = entries[origin['member']]
                elif origin['kind'] == 'installer-metadata': body = b'pip\n' if path.endswith('/INSTALLER') else b''
                else: continue
                target.write_bytes(body); target.chmod(item['mode'])
            rows = []
            for path, item in plan['files'].items():
                relative = path[len(installer.SITE) + 1:]
                if path == plan['record_path']: rows.append([relative, '', ''])
                else:
                    body = (root / path.lstrip('/')).read_bytes()
                    encoded = base64.urlsafe_b64encode(hashlib.sha256(body).digest()).rstrip(b'=').decode()
                    rows.append([relative, 'sha256=' + encoded, str(len(body))])
            out = io.StringIO(newline=''); csv.writer(out).writerows(rows)
            record = root / plan['record_path'].lstrip('/'); record.write_text(out.getvalue()); record.chmod(0o644)
            observed = installer.validate_installed(plan, root)
            self.assertEqual(len(observed), len(plan['files']))
            # A self-consistent changed RECORD cannot bless modified wheel bytes.
            modified = root / 'usr/local/lib/python3.10/site-packages/fixture/data/example.bin'
            modified.write_bytes(b'author weights sneaked into a generic fixture')
            with self.assertRaises(ValueError): installer.validate_installed(plan, root)

    def test_authenticated_zip_with_forged_record_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            wheel, row, _ = make_wheel(Path(tmp), corrupt_record=True)
            with self.assertRaises(ValueError): installer.record_mapping(wheel, row)

    def test_escape_and_startup_hook_refused(self):
        for name in ('../author.py', '/author.py', 'x//payload', 'x/../payload', 'x\\payload'):
            with self.subTest(name=name), self.assertRaises(ValueError): installer.safe_member(name)
        with tempfile.TemporaryDirectory() as tmp:
            wheel, row, _ = make_wheel(Path(tmp), {'autorun.pth': b'import secret\n'})
            with self.assertRaises(ValueError): installer.record_mapping(wheel, row)

    def test_locked_wheel_identity_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            wheel, row, _ = make_wheel(Path(tmp)); row['sha256'] = '0' * 64
            with self.assertRaises(ValueError): installer.record_mapping(wheel, row)

    def test_host_has_no_reset_capability(self):
        with self.assertRaises(ValueError): installer.assert_runtime_guard({}, '0' * 64)
        # This refusal checks the capability before touching the real prefix.
        with self.assertRaises(ValueError): installer._reset_site(None)
        with self.assertRaises(ValueError): probe.runtime_guard()


class FilesystemControls(unittest.TestCase):
    def test_exact_fixture_and_payload_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve(); report, _ = fixture_report(root)
            self.assertEqual(probe.verify_files(report, root), 1)
            (root / report['files'][0]['path'].lstrip('/')).write_bytes(b'changed')
            with self.assertRaises(ValueError): probe.verify_files(report, root)

    def test_extra_author_payload_and_empty_directory_refused(self):
        for kind in ('file', 'directory'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp).resolve(); report, _ = fixture_report(root)
                extra = root / (probe.SITE.lstrip('/') + '/unlisted')
                if kind == 'file': extra.write_bytes(b'released weights')
                else: extra.mkdir()
                with self.assertRaises(ValueError): probe.verify_files(report, root)

    def test_payload_symlink_hardlink_and_permissions_refused(self):
        for mutation in ('symlink', 'hardlink', 'permissions'):
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp).resolve(); report, content = fixture_report(root)
                target = root / report['files'][0]['path'].lstrip('/')
                if mutation == 'permissions': target.chmod(0o666)
                else:
                    other = root / 'other'; other.write_bytes(content); target.unlink()
                    if mutation == 'symlink': target.symlink_to(other)
                    else: os.link(other, target)
                with self.assertRaises(ValueError): probe.verify_files(report, root)

    def test_preserved_interpreter_bytes_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve(); report, _ = fixture_report(root)
            (root / 'usr/local/bin/python3.10').write_bytes(b'replaced interpreter')
            with self.assertRaises(ValueError): probe.verify_files(report, root)

    def test_closed_report_and_claims(self):
        with tempfile.TemporaryDirectory() as tmp:
            report, _ = fixture_report(Path(tmp).resolve())
            for key, value in [('scientific_qualification', True), ('pip_check', False), ('unexpected', 1)]:
                changed = copy.deepcopy(report); changed[key] = value
                with self.subTest(key=key), self.assertRaises(ValueError): probe.validate_report(changed)
            changed = copy.deepcopy(report); changed['files'][0]['path'] = '/usr/local/bin/python'
            with self.assertRaises(ValueError): probe.validate_report(changed)


MAN_PATH = '/usr/local/share/man/man1/isympy.1'
MAN_MEMBER = 'sympy-1.12.1.data/data/share/man/man1/isympy.1'
SYMPY_SHA = '9b2cbc7f1a640289430e13d2a56f02f867a1da0190f2f99d8968c2f74da0e515'


def manual_plan():
    body = b'.TH ISYMPY 1\n'
    row = {'path': MAN_PATH, 'bytes': len(body), 'sha256': hashbytes(body), 'mode': 0o644,
           'origin': {'distribution': 'sympy', 'wheel_sha256': SYMPY_SHA,
                      'member': MAN_MEMBER, 'kind': 'wheel-record'}}
    return {'name': 'sympy', 'version': '1.12.1', 'wheel_sha256': SYMPY_SHA,
            'files': {MAN_PATH: row}}, body


class GenericDataControls(unittest.TestCase):
    def test_only_frozen_sympy_manpage_relocation(self):
        row = {'name': 'sympy', 'version': '1.12.1', 'sha256': SYMPY_SHA}
        self.assertEqual(installer._destination(MAN_MEMBER, 'sympy-1.12.1.dist-info', row), (MAN_PATH, False))
        for key, wrong in [('name', 'foreign'), ('version', '1.12.2'), ('sha256', '0' * 64)]:
            changed = dict(row); changed[key] = wrong
            with self.subTest(key=key), self.assertRaises(ValueError):
                installer._destination(MAN_MEMBER, 'sympy-1.12.1.dist-info', changed)
        for member in ('sympy-1.12.1.data/data/share/man/man1/foreign.1',
                       'sympy-1.12.1.data/data/bin/python',
                       'sympy-1.12.1.data/data/../author/weights'):
            with self.subTest(member=member), self.assertRaises(ValueError):
                installer._destination(member, 'sympy-1.12.1.dist-info', row)

    def test_preexisting_data_and_unsafe_parent_refused_before_reset(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve(); plan, body = manual_plan()
            self.assertEqual(installer.validate_data_destinations([plan], root), [MAN_PATH])
            destination = root / MAN_PATH.lstrip('/'); destination.parent.mkdir(parents=True)
            destination.write_bytes(body)
            with self.assertRaises(ValueError): installer.validate_data_destinations([plan], root)
            destination.unlink(); destination.parent.chmod(0o777)
            with self.assertRaises(ValueError): installer.validate_data_destinations([plan], root)
            destination.parent.chmod(0o755)
            parent = destination.parent.parent; alternative = parent.with_name('man-real')
            parent.rename(alternative); parent.symlink_to(alternative.name)
            with self.assertRaises(ValueError): installer.validate_data_destinations([plan], root)

    def test_installed_manual_record_exact_relocation_and_escape_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve(); plan, body = manual_plan()
            record_path = installer.SITE + '/sympy-1.12.1.dist-info/RECORD'
            plan['record_path'] = record_path
            plan['files'][record_path] = {'path': record_path, 'bytes': None, 'sha256': None, 'mode': 0o644,
                'origin': {'distribution': 'sympy', 'wheel_sha256': SYMPY_SHA, 'member': None, 'kind': 'installed-record'}}
            destination = root / MAN_PATH.lstrip('/'); destination.parent.mkdir(parents=True); destination.write_bytes(body); destination.chmod(0o644)
            record = root / record_path.lstrip('/'); record.parent.mkdir(parents=True)
            encoded = base64.urlsafe_b64encode(hashlib.sha256(body).digest()).rstrip(b'=').decode()
            def write_record(path):
                out = io.StringIO(newline=''); csv.writer(out).writerows([[path, 'sha256=' + encoded, str(len(body))], ['sympy-1.12.1.dist-info/RECORD', '', '']])
                record.write_text(out.getvalue()); record.chmod(0o644)
            write_record('../../../share/man/man1/isympy.1')
            self.assertEqual(len(installer.validate_installed(plan, root)), 2)
            write_record('../../../share/man/man1/foreign.1')
            with self.assertRaises(ValueError): installer.validate_installed(plan, root)

    def test_probe_manual_origin_inventory_and_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve(); report, _ = fixture_report(root); plan, body = manual_plan()
            report['distributions'].pop('package33'); report['distributions']['sympy'] = '1.12.1'
            report['files'].append(plan['files'][MAN_PATH]); report['files'].sort(key=lambda r: r['path'])
            report['directories'] = probe.needed_directories(report['files'])
            for directory in report['directories']:
                p = root / directory.lstrip('/'); p.mkdir(parents=True, exist_ok=True); p.chmod(0o755)
            destination = root / MAN_PATH.lstrip('/'); destination.write_bytes(body); destination.chmod(0o644)
            self.assertEqual(probe.verify_files(report, root), 2)
            manual_index = next(i for i,r in enumerate(report['files']) if r['path'] == MAN_PATH)
            for key, wrong in [('wheel_sha256', '0' * 64), ('member', 'foreign.data/data/share/man/man1/isympy.1'), ('distribution', 'package0'), ('kind', 'installer-metadata')]:
                changed = copy.deepcopy(report); changed['files'][manual_index]['origin'][key] = wrong
                with self.subTest(key=key), self.assertRaises(ValueError): probe.validate_report(changed)
            destination.write_bytes(b'changed generic manual')
            with self.assertRaises(ValueError): probe.verify_files(report, root)


class LayerControls(unittest.TestCase):
    def test_streamed_save_hashes_and_exact_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            report, body = fixture_report(Path(tmp).resolve()); saved, image, base = saved_fixture(report, body)
            result = producer.verify_save(io.BytesIO(saved), image, base, report)
            self.assertEqual(result['files'], 1)
            self.assertEqual(result['stream_bytes'], len(saved))

    def test_extra_payload_link_and_whiteout_refused(self):
        for extra in [('author/weights.bin', b'secret', tarfile.REGTYPE, 0o644),
                      ('usr/local/lib/python3.10/site-packages/link', b'', tarfile.SYMTYPE, 0o777),
                      ('usr/local/bin/.wh.python', b'', tarfile.REGTYPE, 0o644)]:
            with self.subTest(extra=extra[0]), tempfile.TemporaryDirectory() as tmp:
                report, body = fixture_report(Path(tmp).resolve()); saved, image, base = saved_fixture(report, body, [extra])
                with self.assertRaises(ValueError): producer.verify_save(io.BytesIO(saved), image, base, report)

    def test_digest_prefix_and_file_tamper_refused(self):
        for change in ('prefix', 'file'):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as tmp:
                report, body = fixture_report(Path(tmp).resolve())
                saved, image, base = saved_fixture(report, b'wrong' if change == 'file' else body, wrong_prefix=change == 'prefix')
                with self.assertRaises(ValueError): producer.verify_save(io.BytesIO(saved), image, base, report)

    def test_archive_traversal_duplicate_and_unsupported_format(self):
        for entries in [ [('../escape', b'x', tarfile.REGTYPE, 0o644)],
                         [('manifest.json', b'[]', tarfile.REGTYPE, 0o644)] * 2,
                         [('oci-layout', b'{}', tarfile.REGTYPE, 0o644)] ]:
            with self.subTest(entries=entries), tempfile.TemporaryDirectory() as tmp:
                report, _ = fixture_report(Path(tmp).resolve())
                with self.assertRaises(ValueError): producer.verify_save(io.BytesIO(tar_bytes(entries)), 'sha256:' + '0' * 64, [], report)

    def test_sparse_header_refused_before_payload_expansion(self):
        with tempfile.TemporaryDirectory() as tmp:
            report, _ = fixture_report(Path(tmp).resolve())
            sparse = tarfile.TarInfo('sparse-payload')
            sparse.type = tarfile.GNUTYPE_SPARSE
            sparse.size = 0
            body = sparse.tobuf(format=tarfile.GNU_FORMAT) + b'\0' * 1024
            with self.assertRaisesRegex(ValueError, 'sparse'):
                producer.layer_inventory(io.BytesIO(body), {}, set(), set())

    def test_unreviewed_pax_refused_before_payload(self):
        out = io.BytesIO()
        with tarfile.open(fileobj=out, mode='w', format=tarfile.PAX_FORMAT) as archive:
            item = tarfile.TarInfo('payload'); item.size = 1
            item.pax_headers = {'SCHILY.xattr.user.unreviewed': 'value'}
            archive.addfile(item, io.BytesIO(b'x'))
        with self.assertRaisesRegex(ValueError, 'PAX'):
            producer.layer_inventory(io.BytesIO(out.getvalue()), {}, set(), set())

    def test_inner_and_outer_opaque_trailers_refused(self):
        # Short tails fit tarfile's prefetch; long zero padding places payload
        # beyond it. Both must fail even under a recomputed legitimate diffID.
        for tail in (b'author-weights', b'\0' * 32768 + b'author-weights'):
            with self.subTest(tail_bytes=len(tail)), tempfile.TemporaryDirectory() as tmp:
                report, body = fixture_report(Path(tmp).resolve())
                saved, image, base = saved_fixture(report, body, added_tail=tail)
                with self.assertRaisesRegex(ValueError, 'trailer'):
                    producer.verify_save(io.BytesIO(saved), image, base, report)
                saved, image, base = saved_fixture(report, body)
                with self.assertRaisesRegex(ValueError, 'trailer'):
                    producer.verify_save(io.BytesIO(saved + tail), image, base, report)

    def test_tar_end_padding_requires_two_blocks_and_alignment(self):
        header = tarfile.TarInfo('payload'); header.size = 1
        ordinary = header.tobuf() + b'x' + b'\0' * 511
        for stream in (ordinary + b'\0' * 512, ordinary + b'\0' * 1025):
            with self.subTest(size=len(stream)), self.assertRaisesRegex(ValueError, 'padding'):
                producer.layer_inventory(io.BytesIO(stream), {}, set(), set())

    def test_sparse_outer_layer_refused_before_extractfile(self):
        with tempfile.TemporaryDirectory() as tmp:
            report, _ = fixture_report(Path(tmp).resolve())
            item = tarfile.TarInfo('0' * 64 + '/layer.tar')
            item.type = tarfile.GNUTYPE_SPARSE; item.size = 0
            sparse = item.tobuf(format=tarfile.GNU_FORMAT) + b'\0' * 1024
            with self.assertRaisesRegex(ValueError, 'save entry type'):
                producer.verify_save(io.BytesIO(sparse), 'sha256:' + '0' * 64, [], report)

    def test_stream_and_member_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            report, body = fixture_report(Path(tmp).resolve()); saved, image, base = saved_fixture(report, body)
            with patch.dict(producer.LIMITS, {'save': 1000}):
                with self.assertRaises(ValueError): producer.verify_save(io.BytesIO(saved), image, base, report)
            with patch.dict(producer.LIMITS, {'members': 2}):
                with self.assertRaises(ValueError): producer.verify_save(io.BytesIO(saved), image, base, report)


class FakeDocker:
    def __init__(self, container=None, image=None):
        self.container, self.image, self.calls = container, image, []
    def inspect(self, kind, name, absent_ok=False):
        self.calls.append(('inspect', kind, name)); return self.container if kind == 'container' else self.image
    def run(self, args, **kwargs):
        self.calls.append(tuple(args))
        if args[:2] == ['container', 'rm']: self.container = None
        if args[:2] == ['image', 'rm']: self.image = None
        return 0, b''


class LifecycleControls(unittest.TestCase):
    def test_no_pull_network_and_actual_worker_abi(self):
        args, command = producer.create_args('owned', producer.BASE_ID, 'a' * 32, 'probe', [], 'b' * 64, {})
        self.assertIn('--pull=never', args)
        self.assertEqual(args[args.index('--network') + 1], 'none')
        self.assertEqual(args[args.index('--entrypoint') + 1], '/usr/local/bin/python')
        self.assertEqual(command[:3], ['-I', '-S', '-B'])
        self.assertEqual(args[args.index('--user') + 1], '65534:65534')
        self.assertIn('--read-only', args)

    def test_exact_missing_object_raw_response(self):
        for raw in (b'Error: No such image: owned:tag\n',
                    b'[]\nError response from daemon: No such image: owned:tag\n',
                    b'Error: No such image: owned:tag\n[]\n'):
            self.assertTrue(producer.missing_object(raw, 'image', 'owned:tag'))
        for raw in (b'Error: No such image: other:tag\n',
                    b'Error: No such container: owned:tag\n',
                    b'Error: No such image: owned:tag\nError: connection refused\n',
                    b'daemon said No such image: owned:tag but inspection failed\n',
                    b'[]\n', b'Error: No such image: owned:tag extra\n', b'\xff'):
            with self.subTest(raw=raw):
                self.assertFalse(producer.missing_object(raw, 'image', 'owned:tag'))
        self.assertTrue(producer.missing_object(b'Error: No such container: owned-cid\n', 'container', 'owned-cid'))

    def test_inspect_does_not_turn_mixed_errors_into_cleanup_proof(self):
        with tempfile.TemporaryDirectory() as tmp:
            runner = producer.Runner(Path(tmp).resolve(), 0, 0)
            with patch.object(runner, 'run', return_value=(1, b'Error: No such image: other:tag\n')):
                with self.assertRaises(ValueError): runner.inspect('image', 'owned:tag', True)
            with patch.object(runner, 'run', return_value=(1, b'[]\nError: No such image: owned:tag\n')):
                self.assertIsNone(runner.inspect('image', 'owned:tag', True))

    def test_owned_cleanup_preserves_unknown_commit(self):
        runner = FakeDocker()
        result = producer.owned_cleanup(runner, [], 'a' * 32, 'owned:tag', None, False, True)
        self.assertFalse(result['all_ephemeral_clean'])
        self.assertTrue(any('late owned tag' in x for x in result['unresolved']))
        self.assertFalse(any('rm' in call for call in runner.calls))

    def test_foreign_container_or_shared_image_never_removed(self):
        foreign = {'Id': 'foreign', 'Config': {'Labels': {producer.LABEL: 'someone-else'}}, 'State': {'Running': False}}
        shared = {'Id': 'sha256:' + '1' * 64, 'Config': {'Labels': {producer.LABEL: 'a' * 32}}, 'RepoTags': ['owned:tag', 'other:tag'], 'RepoDigests': []}
        runner = FakeDocker(foreign, shared)
        result = producer.owned_cleanup(runner, ['name'], 'a' * 32, 'owned:tag', shared['Id'], False, False)
        self.assertEqual(len(result['unresolved']), 2)
        self.assertFalse(any('rm' in call for call in runner.calls))

    def test_exact_owned_resources_removed_or_deliberately_retained(self):
        for keep in (False, True):
            container = {'Id': 'owned-cid', 'Config': {'Labels': {producer.LABEL: 'a' * 32}}, 'State': {'Running': False}}
            image = {'Id': 'sha256:' + '1' * 64, 'Config': {'Labels': {producer.LABEL: 'a' * 32}}, 'RepoTags': ['owned:tag'], 'RepoDigests': []}
            runner = FakeDocker(container, image)
            result = producer.owned_cleanup(runner, ['name'], 'a' * 32, 'owned:tag', image['Id'], keep, False)
            self.assertTrue(result['all_ephemeral_clean'])
            self.assertEqual(result['image_retained'], keep)
            self.assertIn(('container', 'rm', 'owned-cid'), runner.calls)
            self.assertEqual(('image', 'rm', 'owned:tag') in runner.calls, not keep)

    def test_hosted_reserve_cannot_be_selected_without_hosted_context(self):
        with self.assertRaises(ValueError): producer.disk_policy('github-hosted-software-v1', {})
        self.assertEqual(producer.disk_policy('local-software-v1', {}), 20 * 1024**3)
        self.assertEqual(producer.disk_policy('github-hosted-software-v1', {'GITHUB_ACTIONS': 'true', 'RUNNER_ENVIRONMENT': 'github-hosted', 'RUNNER_OS': 'Linux', 'RUNNER_ARCH': 'X64'}), 5 * 1024**3)


if __name__ == '__main__':
    unittest.main(verbosity=2)
