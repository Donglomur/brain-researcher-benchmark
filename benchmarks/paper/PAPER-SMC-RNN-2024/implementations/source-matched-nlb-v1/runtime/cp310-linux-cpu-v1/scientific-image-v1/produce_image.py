"""Produce an offline generic scientific image from one admitted prerequisite stage.

No scientific benchmark is run here. This is a deliberately closed Docker-save
format implementation; unsupported daemons/formats fail rather than weaken proof.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import selectors
import shutil
import signal
import stat
import subprocess
import sys
import tarfile
import time
import uuid

LOCK_SHA = 'c9180af9cd78802472fc784d2fca749f68973afc2380b3b7ee30f927014eae8b'
BASE_ID = 'sha256:fbff8a8ef46816a3d6872b3f98c4548892422e6686c0b38703575149dfa0b38a'
PINS = {'runtime.lock.json': LOCK_SHA,
        'requirements.lock': '9effcb84da5a7816000810231ef418a53e50241cc39b67426899c7a9dbdac595',
        'wheelhouse.py': 'bb5e0966e18651f1c182921f390226c5e8e337edb0e68f2ea64a365d6b3cb932'}
SITE = '/usr/local/lib/python3.10/site-packages'
PYTHON = '/usr/local/bin/python'
LABEL = 'org.brain-researcher.smc-image-lease'
GIB = 1024 ** 3
LIMITS = {'context': 1024 ** 2, 'log': 1024 ** 2, 'evidence': 16 * 1024 ** 2,
          'install_report': 8 * 1024 ** 2, 'probe_report': 1024 ** 2,
          'installed': 2 * GIB, 'layer': 2 * GIB, 'save': 3 * GIB,
          'image': 5 * GIB // 2, 'base': GIB // 2, 'members': 100000,
          'work_seconds': 900, 'cleanup_seconds': 120, 'reservation': 8 * GIB}
FIXED_ENV = {'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONNOUSERSITE': '1',
             'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1',
             'MKL_NUM_THREADS': '1', 'NUMEXPR_NUM_THREADS': '1',
             'VECLIB_MAXIMUM_THREADS': '1', 'BLIS_NUM_THREADS': '1',
             'HOME': '/tmp', 'TMPDIR': '/tmp'}


def need(value, message):
    if not value:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unique(pairs):
    result = {}
    for key, value in pairs:
        need(key not in result, 'duplicate JSON key')
        result[key] = value
    return result


def loads(raw):
    return json.loads(raw, object_pairs_hook=unique)


def bounded(path, cap):
    need(not path.is_symlink() and stat.S_ISREG(path.stat().st_mode), 'regular input required')
    need(path.stat().st_size <= cap, 'input size limit')
    with path.open('rb') as f:
        data = f.read(cap + 1)
    need(len(data) <= cap, 'input grew beyond limit')
    return data


def fingerprint(path, cap):
    need(not path.is_symlink() and stat.S_ISREG(path.stat().st_mode), 'regular input required')
    size = path.stat().st_size
    need(0 <= size <= cap, 'file size limit')
    digest = hashlib.sha256()
    count = 0
    with path.open('rb') as f:
        for block in iter(lambda: f.read(65536), b''):
            count += len(block)
            need(count <= cap, 'file grew beyond limit')
            digest.update(block)
    need(count == size, 'file changed size')
    return {'bytes': count, 'sha256': digest.hexdigest()}


def write_json(path, value, cap=LIMITS['evidence']):
    data = (json.dumps(value, sort_keys=True, indent=2) + '\n').encode()
    need(len(data) <= cap, 'JSON output limit')
    with path.open('xb') as f:
        f.write(data)
    return {'bytes': len(data), 'sha256': sha(data)}


def path_name(name):
    need(isinstance(name, str) and name and not name.startswith('/') and '\\' not in name,
         'unsafe archive path')
    p = PurePosixPath(name)
    need(str(p) == name.rstrip('/') and '..' not in p.parts and '.' not in p.parts,
         'noncanonical archive path')
    return str(p)


def missing_object(raw, kind, reference):
    """A closed missing-object response, never a substring in a daemon error.

    These are the two supported CLI error prefixes. A different backend format
    is an explicit refusal, not evidence of absence. The optional empty inspect
    JSON may occur before or after the one error line.
    """
    need(kind in ('image', 'container') and isinstance(reference, str)
         and reference and all(32 <= ord(c) < 127 for c in reference),
         'invalid missing-object request identity')
    try:
        lines = raw.decode('utf-8', errors='strict').strip().splitlines()
    except UnicodeError:
        return False
    messages = {'Error: No such ' + kind + ': ' + reference,
                'Error response from daemon: No such ' + kind + ': ' + reference}
    return (len(lines) == 1 and lines[0] in messages or
            len(lines) == 2 and ((lines[0] == '[]' and lines[1] in messages)
                                or (lines[1] == '[]' and lines[0] in messages)))


def disk_policy(name, environ):
    if name == 'github-hosted-software-v1':
        need(all(environ.get(k) == v for k, v in {
            'GITHUB_ACTIONS': 'true', 'RUNNER_ENVIRONMENT': 'github-hosted',
            'RUNNER_OS': 'Linux', 'RUNNER_ARCH': 'X64'}.items()), 'hosted policy context mismatch')
        return 5 * GIB
    need(name == 'local-software-v1', 'unknown disk policy')
    return 20 * GIB


class Runner:
    """Bounded CLI I/O and time; cannot cancel a Docker daemon commit."""
    def __init__(self, output, deadline, reserve):
        self.output, self.deadline, self.reserve = output, deadline, reserve
        self.serial = 0
        self.bytes = 0
        self.records = []

    def check(self):
        need(time.monotonic() < self.deadline, 'work/cleanup deadline')
        need(shutil.disk_usage(self.output).free >= self.reserve, 'monitored free disk reserve')

    def run(self, args, seconds=30, allow_failure=False):
        self.check()
        self.serial += 1
        end = min(self.deadline, time.monotonic() + seconds)
        capture = bytearray()
        process = subprocess.Popen(['docker', *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   start_new_session=True, env=os.environ.copy())
        outcome = 'unknown'
        try:
            with selectors.DefaultSelector() as selected:
                selected.register(process.stdout, selectors.EVENT_READ)
                while selected.get_map():
                    self.check()
                    if time.monotonic() >= end:
                        raise TimeoutError('Docker CLI deadline; daemon outcome may remain unknown')
                    for key, _ in selected.select(min(0.2, max(0, end - time.monotonic()))):
                        block = os.read(key.fd, 65536)
                        if not block:
                            selected.unregister(key.fileobj)
                        else:
                            capture.extend(block)
                            need(len(capture) <= LIMITS['log'], 'Docker CLI output limit')
                code = process.wait(timeout=max(0.01, end - time.monotonic()))
                outcome = 'completed'
                if code and not allow_failure:
                    raise RuntimeError('Docker CLI failed: ' + capture[-2048:].decode(errors='replace'))
                return code, bytes(capture)
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=5)
            process.stdout.close()
            self.bytes += len(capture)
            need(self.bytes <= LIMITS['evidence'], 'aggregate CLI evidence limit')
            log = self.output / ('cli-%03d.log' % self.serial)
            with log.open('xb') as f:
                f.write(capture)
            self.records.append({'argv': args, 'outcome': outcome, 'exit_code': process.returncode,
                                 'log': log.name, 'bytes': len(capture), 'sha256': sha(capture)})

    def inspect(self, kind, name, absent_ok=False):
        code, raw = self.run([kind, 'inspect', name], allow_failure=absent_ok)
        if code:
            # Arbitrary daemon errors are never treated as absence.
            need(absent_ok and missing_object(raw, kind, name),
                 'inspection failed without exact requested-object absence')
            return None
        values = loads(raw)
        need(isinstance(values, list) and len(values) == 1, 'one inspected object required')
        return values[0]


def environment(image):
    result = {}
    for item in image['Config'].get('Env') or []:
        key, value = item.split('=', 1)
        need(key not in result, 'duplicate base environment key')
        result[key] = value
    result.update(FIXED_ENV)
    return result


def admit_base(image):
    need(image['Id'] == BASE_ID and image['Os'] == 'linux' and image['Architecture'] == 'amd64',
         'immutable base identity/platform mismatch')
    need(0 < image['Size'] <= LIMITS['base'], 'base expanded size limit')
    need(not image['Config'].get('Volumes') and not image['Config'].get('OnBuild'), 'base config hooks')
    health = image['Config'].get('Healthcheck')
    need(not health or health.get('Test') == ['NONE'], 'base healthcheck forbidden')
    layers = image['RootFS']['Layers']
    need(len(layers) == 4 and all(re.fullmatch(r'sha256:[0-9a-f]{64}', x) for x in layers),
         'four authenticated base diffIDs required')
    return layers


def authenticate_stage(stage, expected_sha, component):
    need(re.fullmatch(r'[0-9a-f]{64}', expected_sha), 'prerequisite digest required')
    raw = bounded(stage / 'RESULT.json', LIMITS['probe_report'])
    need(sha(raw) == expected_sha, 'prerequisite report digest mismatch')
    report = loads(raw)
    need(report.get('schema') == 'smc_cpu_runtime_qualification_v1' and report.get('status') == 'PASS'
         and report.get('lock_sha256') == LOCK_SHA
         and report.get('environment_prerequisites_qualified') is True
         and report.get('scientific_qualification') is False
         and report.get('model_execution') is False, 'accepted prerequisite PASS required')
    need(report.get('image', {}).get('id') == BASE_ID, 'prerequisite base mismatch')
    files = {}
    for name, expected in PINS.items():
        value = bounded(component / name, LIMITS['context'])
        need(sha(value) == expected, 'pinned dependency mismatch: ' + name)
        files[name] = value
    lock = loads(files['runtime.lock.json'])
    need(len(lock['wheels']) == 32 and len(lock['bootstrap']) == 2, 'exact 32+2 closure')
    inventories = {}
    for key in ('wheelhouse', 'bootstrap'):
        folder = stage / key
        need(folder.is_dir() and not folder.is_symlink(), 'real individual wheel directory required')
        rows = lock['wheels' if key == 'wheelhouse' else 'bootstrap']
        need({p.name for p in folder.iterdir()} == {r['filename'] for r in rows}, 'exact wheel roster')
        inventories[key] = []
        for row in rows:
            need(path_name(row['filename']) == row['filename'] and '/' not in row['filename'], 'wheel basename')
            actual = fingerprint(folder / row['filename'], 512 * 1024 ** 2)
            need(actual == {k: row[k] for k in ('bytes', 'sha256')}, 'wheel identity mismatch')
            inventories[key].append({'filename': row['filename'], **actual})
    return files, lock, inventories


def create_args(name, image_id, lease, mode, mounts, request_sha, env):
    need(mode in ('install', 'probe', 'holder'), 'unknown container mode')
    uid = '0:0' if mode == 'install' else '65534:65534'
    args = ['container', 'create', '--pull=never', '--platform', 'linux/amd64', '--name', name,
            '--label', LABEL + '=' + lease, '--label', 'org.brain-researcher.lock=' + LOCK_SHA,
            '--network', 'none', '--user', uid, '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
            '--memory', str(4 * GIB), '--memory-swap', str(4 * GIB), '--cpus', '2', '--pids-limit', '128',
            '--workdir', '/', '--no-healthcheck', '--entrypoint', PYTHON,
            '--tmpfs', '/work:rw,nosuid,nodev,size=' + str(2 * GIB if mode == 'install' else GIB // 2)]
    if mode != 'install':
        args += ['--read-only']
    for key, value in sorted(env.items()):
        args += ['--env', key + '=' + value]
    for source, destination, readonly in mounts:
        need(',' not in str(source), 'comma in bind source')
        args += ['--mount', 'type=bind,src=' + str(source) + ',dst=' + destination
                 + (',readonly' if readonly else '') + ',bind-propagation=rprivate']
    if mode == 'holder':
        command = ['-I', '-B', '-c', 'import os,sys; assert os.getuid()==65534; assert sys.prefix=="/usr/local"; print("holder-startup-PASS")']
    else:
        command = ['-I', '-S', '-B', '/work/control/' + ('install_generic.py' if mode == 'install' else 'probe_generic.py'),
                   '--request', '/work/control/REQUEST.json', '--request-sha256', request_sha]
    return args + [image_id] + command, command


def inspect_container(value, image_id, lease, mode, mounts, command, env):
    c, h = value['Config'], value['HostConfig']
    need(c.get('Labels', {}).get(LABEL) == lease and value['Image'] == image_id
         and c['Image'] == image_id, 'container ownership/image mismatch')
    need(c['Entrypoint'] == [PYTHON] and c['Cmd'] == command and c['WorkingDir'] == '/', 'container command ABI')
    need(c['User'] == ('0:0' if mode == 'install' else '65534:65534'), 'container user mismatch')
    need(dict(x.split('=', 1) for x in c['Env']) == env and len(c['Env']) == len(env), 'container environment mismatch')
    need(h['NetworkMode'] == 'none' and not h['Privileged'] and not h['AutoRemove']
         and h['ReadonlyRootfs'] == (mode != 'install') and h['Memory'] == 4 * GIB
         and h['MemorySwap'] == 4 * GIB and h['NanoCpus'] == 2000000000 and h['PidsLimit'] == 128,
         'container isolation/resources mismatch')
    need(h.get('CapDrop') == ['ALL'] and not h.get('CapAdd') and not h.get('Devices')
         and not h.get('DeviceRequests'), 'container capabilities/device mismatch')
    need(h.get('SecurityOpt') in (['no-new-privileges'], ['no-new-privileges=true']), 'container security options')
    need(not c.get('Volumes'), 'image volumes forbidden')
    need(set(h.get('Tmpfs', {})) == {'/work'} and 'size=' + str(2 * GIB if mode == 'install' else GIB // 2) in h['Tmpfs']['/work'], 'tmpfs mismatch')
    actual = {(x['Source'], x['Destination'], not x['RW']) for x in value['Mounts'] if x['Type'] == 'bind'}
    need(actual == {(str(s), d, r) for s, d, r in mounts}, 'bind roster mismatch')
    need(all(x['Type'] == 'bind' or (x['Type'] == 'tmpfs' and x['Destination'] == '/work') for x in value['Mounts']), 'extra mount forbidden')
    need(all(x.get('Propagation') == 'rprivate' for x in value['Mounts'] if x['Type'] == 'bind'), 'bind propagation')


class DigestReader:
    def __init__(self, stream, cap):
        self.stream, self.cap, self.count = stream, cap, 0
        self.digest = hashlib.sha256()
    def read(self, size=-1):
        if size < 0:
            size = 65536
        block = self.stream.read(min(size, 65536))
        self.count += len(block)
        need(self.count <= self.cap, 'stream byte ceiling')
        self.digest.update(block)
        return block
    def drain(self):
        while self.read(65536):
            pass
    def hexdigest(self):
        return self.digest.hexdigest()


def zero_tail(archive, reader):
    """Check both prefetched and unread bytes after tar's first zero block.

    CPython's stream adapter can read ahead past the end marker. Merely draining
    the underlying descriptor misses opaque payload in that buffer. A different
    adapter shape is unsupported until independently reviewed.
    """
    buffer = getattr(archive.fileobj, 'buf', None)
    need(type(buffer) is bytes, 'unsupported tar streaming buffer implementation')
    need(not any(buffer), 'nonzero prefetched tar trailer')
    count = len(buffer)
    while True:
        block = reader.read(65536)
        if not block:
            break
        need(not any(block), 'nonzero unread tar trailer')
        count += len(block)
    need(count >= 512 and reader.count % 512 == 0,
         'incomplete or unaligned tar end padding')


def layer_inventory(stream, files, directories, removed):
    """Authenticate tar member payloads without extracting them or keeping them."""
    seen, accepted, errors = set(), set(), []
    logical_bytes = 0
    def invalid(reason):
        if len(errors) < 8:
            errors.append(reason)
    reader = DigestReader(stream, LIMITS['layer'])
    with tarfile.open(fileobj=reader, mode='r|') as archive:
        for member in archive:
            need(len(seen) < LIMITS['members'], 'layer member ceiling')
            name = path_name(member.name)
            need(name not in seen, 'duplicate layer member')
            seen.add(name)
            absolute = '/' + name
            # Refuse sparse representations before extractfile can synthesize
            # logical bytes without consuming the bounded raw stream.
            need(member.type != tarfile.GNUTYPE_SPARSE and not member.sparse,
                 'sparse layer members are unsupported')
            need(all(k in ('path', 'mtime', 'atime', 'ctime') for k in member.pax_headers),
                 'unsupported layer PAX attributes')
            need(0 <= member.size <= LIMITS['layer'], 'layer member logical-size ceiling')
            logical_bytes += member.size
            need(logical_bytes <= LIMITS['layer'], 'layer total logical-size ceiling')
            if member.isdir():
                if absolute not in directories | {'/work'}:
                    invalid('extra directory: ' + absolute)
                continue
            basename = PurePosixPath(name).name
            if basename.startswith('.wh.'):
                parent = str(PurePosixPath(absolute).parent)
                if basename == '.wh..wh..opq':
                    good = parent == SITE and bool(removed)
                else:
                    good = str(PurePosixPath(parent) / basename[4:]) in removed
                if not member.isfile() or member.size or not good:
                    invalid('unadmitted whiteout')
                continue
            if not member.isfile():
                invalid('link/device/nonordinary added member')
                continue
            body = archive.extractfile(member)
            digest = hashlib.sha256()
            count = 0
            for block in iter(lambda: body.read(65536), b''):
                count += len(block); digest.update(block)
            row = files.get(absolute)
            if row is None or row['bytes'] != count or row['sha256'] != digest.hexdigest() or row['mode'] != member.mode:
                invalid('unmapped or changed file: ' + absolute)
            elif member.uid != 0 or member.gid != 0:
                invalid('installed file owner mismatch')
            else:
                accepted.add(absolute)
        zero_tail(archive, reader)
    return {'sha256': reader.hexdigest(), 'bytes': reader.count, 'members': len(seen),
            'accepted': accepted, 'errors': errors}


def verify_save(stream, image_id, base_diffids, install):
    """Support only the legacy single-image Docker save tar; refuse OCI variants."""
    files = {r['path']: r for r in install['files']}
    directories, removed = set(install['directories']), set(install['removed_base_paths'])
    reader = DigestReader(stream, LIMITS['save'])
    metadata, layers, names = {}, {}, set()
    with tarfile.open(fileobj=reader, mode='r|') as archive:
        for item in archive:
            name = path_name(item.name)
            need(name not in names and len(names) < 64, 'save archive roster ceiling/duplicate')
            names.add(name)
            if item.isdir():
                need(re.fullmatch(r'[0-9a-f]{64}', name), 'unsupported save directory')
                continue
            need(item.type in (tarfile.REGTYPE, tarfile.AREGTYPE) and not item.sparse
                 and not item.pax_headers, 'unsupported save entry type/PAX/sparse')
            source = archive.extractfile(item)
            if re.fullmatch(r'[0-9a-f]{64}/layer.tar', name):
                need(len(layers) < 5 and item.size <= LIMITS['layer'], 'save layer count/size')
                layers[name] = layer_inventory(source, files, directories, removed)
            else:
                need(item.size <= 512 * 1024 and sum(len(x) for x in metadata.values()) + item.size <= LIMITS['context'], 'save metadata ceiling')
                metadata[name] = source.read(item.size + 1)
                need(len(metadata[name]) == item.size, 'truncated save metadata')
        zero_tail(archive, reader)
    need('manifest.json' in metadata, 'unsupported save format: legacy manifest.json required')
    manifest = loads(metadata['manifest.json'])
    need(isinstance(manifest, list) and len(manifest) == 1, 'single saved image required')
    entry = manifest[0]
    need(set(entry) == {'Config', 'RepoTags', 'Layers'}, 'unsupported save manifest fields')
    config_name = image_id.removeprefix('sha256:') + '.json'
    need(entry['Config'] == config_name and config_name in metadata and sha(metadata[config_name]) == image_id[7:], 'saved image config identity')
    config = loads(metadata[config_name])
    diffids = config['rootfs']['diff_ids']
    need(config['rootfs']['type'] == 'layers' and diffids[:4] == base_diffids and len(diffids) == 5,
         'saved base uncompressed diffID prefix')
    need(len(entry['Layers']) == 5 and set(entry['Layers']) == set(layers), 'exact saved layer roster')
    for name, diffid in zip(entry['Layers'], diffids):
        need('sha256:' + layers[name]['sha256'] == diffid, 'saved uncompressed layer digest')
    added = layers[entry['Layers'][-1]]
    need(not added['errors'] and added['accepted'] == set(files), 'added layer provenance: ' + repr(added['errors']))
    allowed = {'manifest.json', config_name, 'repositories'}
    for name in entry['Layers']:
        folder = str(PurePosixPath(name).parent)
        allowed.update((folder, name, folder + '/VERSION', folder + '/json'))
    need(names <= allowed, 'unadmitted save metadata member')
    return {'format': 'docker-legacy-single-image', 'stream_bytes': reader.count,
            'stream_sha256': reader.hexdigest(), 'added_layer_bytes': added['bytes'],
            'added_layer_members': added['members'], 'added_diffid': diffids[-1], 'files': len(files)}


class PipeStream:
    """A deadline-aware streaming stdout reader with separately bounded stderr."""
    def __init__(self, process, runner, deadline):
        self.process, self.runner, self.deadline = process, runner, deadline
        self.errors = bytearray()
        self.eof = False
    def read(self, amount):
        with selectors.DefaultSelector() as selected:
            selected.register(self.process.stdout, selectors.EVENT_READ, 'out')
            if not self.eof:
                selected.register(self.process.stderr, selectors.EVENT_READ, 'err')
            while True:
                self.runner.check()
                need(time.monotonic() < self.deadline, 'save stream deadline')
                for key, _ in selected.select(0.2):
                    block = os.read(key.fd, min(amount, 65536) if key.data == 'out' else 65536)
                    if key.data == 'out':
                        return block
                    if not block:
                        self.eof = True; selected.unregister(key.fileobj)
                    else:
                        self.errors.extend(block)
                        need(len(self.errors) <= LIMITS['log'], 'save stderr ceiling')


def save_proof(runner, image_id, base_diffids, install):
    runner.check()
    process = subprocess.Popen(['docker', 'image', 'save', image_id], stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, start_new_session=True)
    stream = PipeStream(process, runner, min(runner.deadline, time.monotonic() + 180))
    try:
        result = verify_save(stream, image_id, base_diffids, install)
        need(process.wait(timeout=5) == 0, 'image save process failed')
        return result
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL); process.wait(timeout=5)
        process.stdout.close(); process.stderr.close()
        with (runner.output / 'save-stderr.log').open('xb') as f:
            f.write(stream.errors)


def owned_cleanup(runner, names, lease, tag, image_id, keep, commit_unknown):
    result = {'containers_removed': [], 'image_retained': False, 'unresolved': []}
    for name in reversed(names):
        try:
            obj = runner.inspect('container', name, True)
            if obj is None:
                continue
            need(obj['Config'].get('Labels', {}).get(LABEL) == lease, 'foreign container ownership')
            cid = obj['Id']
            if obj['State']['Running']:
                runner.run(['container', 'kill', cid])
            runner.run(['container', 'rm', cid])
            need(runner.inspect('container', cid, True) is None, 'container deletion unproved')
            result['containers_removed'].append(cid)
        except BaseException as error:
            result['unresolved'].append('container ' + name + ': ' + str(error)[:512])
    try:
        obj = runner.inspect('image', tag, True)
        if obj is not None:
            need(obj['Config'].get('Labels', {}).get(LABEL) == lease and obj['Id'] != BASE_ID, 'foreign output image')
            need(image_id is None or obj['Id'] == image_id, 'output tag changed identity')
            image_id = obj['Id']
            if keep and not commit_unknown and not result['unresolved']:
                result['image_retained'] = True
            else:
                # Non-force deletion refuses shared/consumed images. Do not remove
                # any extra tag even if it points to our image.
                need(set(obj.get('RepoTags') or []) <= {tag} and not obj.get('RepoDigests'), 'image has external references')
                runner.run(['image', 'rm', tag])
                need(runner.inspect('image', tag, True) is None and runner.inspect('image', image_id, True) is None,
                     'image deletion unproved')
        elif image_id is not None:
            need(runner.inspect('image', image_id, True) is None, 'untagged residual image')
    except BaseException as error:
        result['unresolved'].append('image: ' + str(error)[:512])
    if commit_unknown:
        # A CLI timeout/reap never cancels the daemon. Even an absent tag now
        # cannot rule out a future image appearing after this bounded cleanup.
        result['unresolved'].append('commit daemon completion unknown; late owned tag may appear: ' + tag)
    result['all_ephemeral_clean'] = not result['unresolved']
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage', type=Path, required=True)
    parser.add_argument('--prerequisite-sha256', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--disk-policy', choices=('local-software-v1', 'github-hosted-software-v1'), default='local-software-v1')
    parser.add_argument('--discard-image', action='store_true')
    args = parser.parse_args(argv)
    need(sys.platform == 'linux' and not Path('/.dockerenv').exists(), 'producer requires an explicitly admitted Linux host')
    source = Path(__file__).resolve().parent
    stage, output = args.stage.resolve(strict=True), args.output.absolute()
    need(not args.stage.is_symlink() and not output.exists() and output.parent.is_dir()
         and output.parent.resolve() == output.parent, 'new external ordinary output required')
    need(stage not in output.parents and source not in output.parents, 'output must be external to inputs/source')
    reserve = disk_policy(args.disk_policy, os.environ)
    need(shutil.disk_usage(output.parent).free >= reserve + LIMITS['reservation'], 'fresh disk admission: reserve plus 8 GiB')
    files, lock, inventory = authenticate_stage(stage, args.prerequisite_sha256, source.parent)
    for name in ('install_generic.py', 'probe_generic.py'):
        files[name] = bounded(source / name, LIMITS['context'])
    need(sum(map(len, files.values())) <= LIMITS['context'], 'control context ceiling')
    output.mkdir(mode=0o700)
    lease = uuid.uuid4().hex
    tag = 'smc-scientific-owned:' + lease
    intent = {'schema': 'smc-image-intent-v1', 'lease': lease, 'tag': tag, 'base_image_id': BASE_ID,
              'lock_sha256': LOCK_SHA, 'prerequisite_sha256': args.prerequisite_sha256,
              'discard_image': args.discard_image, 'scientific_qualification': False}
    write_json(output / 'INTENT.json', intent)
    runner = Runner(output, time.monotonic() + LIMITS['work_seconds'], reserve)
    report = {**intent, 'schema': 'smc-scientific-image-producer-v1', 'status': 'FAIL',
              'limits': LIMITS, 'disk_policy': args.disk_policy, 'disk_admission_free': shutil.disk_usage(output).free,
              'source_files': {n: {'bytes': len(b), 'sha256': sha(b)} for n, b in files.items()},
              'wheel_inventory': inventory, 'scientific_runner_qualified': False,
              'model_execution': False, 'bit_reproducibility_claimed': False,
              'whole_daemon_quota_claimed': False}
    names, image_id, commit_unknown, admitted = [], None, False, False
    uncertain_creates = set()
    old_handlers = {}
    def terminate(signum, frame):
        raise InterruptedError('termination signal ' + str(signum))
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        old_handlers[sig] = signal.signal(sig, terminate)
    contexts = []
    try:
        base = runner.inspect('image', BASE_ID)
        diffids = admit_base(base)
        env = environment(base)
        need(runner.inspect('image', tag, True) is None, 'owned output tag already exists')
        def container(mode, selected_image, request, selected_files, seconds):
            control = output / (mode + '-control'); control.mkdir(mode=0o755); contexts.append(control)
            out = output / (mode + '-output'); out.mkdir(mode=0o777); out.chmod(0o777)
            for name, body in selected_files.items():
                with (control / name).open('xb') as f:
                    f.write(body)
                (control / name).chmod(0o444)
            request_pin = write_json(control / 'REQUEST.json', request, LIMITS['context'])
            (control / 'REQUEST.json').chmod(0o444)
            mounts = [(control, '/work/control', True), (out, '/work/output', False)]
            if mode == 'install':
                mounts += [(stage / 'wheelhouse', '/work/wheelhouse', True), (stage / 'bootstrap', '/work/bootstrap', True)]
            name = 'smc-image-' + lease + '-' + mode
            names.append(name)  # intent precedes even an ambiguous create
            create, command = create_args(name, selected_image, lease, mode, mounts, request_pin['sha256'], env)
            uncertain_creates.add(name)
            runner.run(create)
            uncertain_creates.remove(name)
            obj = runner.inspect('container', name)
            inspect_container(obj, selected_image, lease, mode, mounts, command, env)
            runner.run(['container', 'start', '--attach', obj['Id']], seconds)
            stopped = runner.inspect('container', obj['Id'])
            need(stopped['State']['Status'] == 'exited' and not stopped['State']['Running']
                 and stopped['State']['ExitCode'] == 0 and not stopped['State']['OOMKilled'], 'successful stopped container required')
            inspect_container(stopped, selected_image, lease, mode, mounts, command, env)
            return stopped, out
        install_names = ('install_generic.py', 'wheelhouse.py', 'runtime.lock.json', 'requirements.lock')
        request = {'schema': 'smc-image-install-request-v1', 'lease': lease, 'lock_sha256': LOCK_SHA,
                   'base_image_id': BASE_ID, 'source_files': {n: report['source_files'][n] for n in install_names}}
        stopped, out = container('install', BASE_ID, request, {n: files[n] for n in install_names}, 300)
        install_raw = bounded(out / 'INSTALL.json', LIMITS['install_report'])
        install = loads(install_raw)
        # Reuse the read-only report validator; importing this local module is
        # generic harness code, not any author/scientific project.
        import importlib.util
        spec = importlib.util.spec_from_file_location('smc_generic_probe_schema', source / 'probe_generic.py')
        validator = importlib.util.module_from_spec(spec); spec.loader.exec_module(validator)
        validator.validate_report(install)
        validator.validate_lock_bindings(install, lock)
        need(install['lease'] == lease and install['base_image_id'] == BASE_ID and install['lock_sha256'] == LOCK_SHA,
             'installation report binding')
        need(sum(r['bytes'] for r in install['files']) <= LIMITS['installed'], 'installed logical byte ceiling')
        report['install_report'] = {'bytes': len(install_raw), 'sha256': sha(install_raw)}
        # A durable intent remains even if the client disappears during commit.
        write_json(output / 'COMMIT_INTENT.json', {'container_id': stopped['Id'], 'tag': tag, 'lease': lease})
        commit_unknown = True
        _, raw = runner.run(['container', 'commit', '--pause=true', '--change', 'USER 65534:65534',
                             '--change', 'WORKDIR /', '--change', 'ENTRYPOINT []', '--change', 'CMD ["python3"]',
                             stopped['Id'], tag], 120)
        candidate = raw.decode().strip()
        need(re.fullmatch(r'sha256:[0-9a-f]{64}', candidate), 'commit exact immutable image ID required')
        image = runner.inspect('image', tag)
        need(image['Id'] == candidate and image['Config'].get('Labels', {}).get(LABEL) == lease, 'committed image ownership')
        image_id = candidate
        commit_unknown = False
        need(image['Os'] == 'linux' and image['Architecture'] == 'amd64' and image['Size'] <= LIMITS['image'], 'produced image platform/size')
        need(image['RootFS']['Layers'][:4] == diffids and len(image['RootFS']['Layers']) == 5, 'one added layer required')
        c = image['Config']
        need(not c.get('Volumes') and not c.get('OnBuild') and c.get('Healthcheck', {}).get('Test', ['NONE']) == ['NONE'], 'produced image hooks forbidden')
        need(c['User'] == '65534:65534' and c['WorkingDir'] == '/' and not c.get('Entrypoint') and c['Cmd'] == ['python3'], 'produced image defaults')
        need(dict(x.split('=', 1) for x in c['Env']) == env and len(c['Env']) == len(env), 'produced image environment')
        report['image'] = {'id': image_id, 'tag': tag, 'size': image['Size'], 'diffids': image['RootFS']['Layers'], 'config': c}
        report['layer_proof'] = save_proof(runner, image_id, diffids, install)
        selected_files = {'probe_generic.py': files['probe_generic.py'], 'runtime.lock.json': files['runtime.lock.json'], 'INSTALL.json': install_raw}
        request = {'schema': 'smc-image-probe-request-v1', 'lease': lease, 'lock_sha256': LOCK_SHA, 'image_id': image_id,
                   'install_report': report['install_report'], 'source_files': {n: report['source_files'][n] for n in ('probe_generic.py', 'runtime.lock.json')}}
        _, probe_out = container('probe', image_id, request, selected_files, 120)
        probe_raw = bounded(probe_out / 'PROBE.json', LIMITS['probe_report']); probe = loads(probe_raw)
        need(probe.get('status') == 'PASS' and probe.get('image_id') == image_id and probe.get('lease') == lease
             and probe.get('install_report_sha256') == sha(install_raw) and probe.get('scientific_qualification') is False,
             'generic probe report binding')
        report['generic_probe'] = probe
        container('holder', image_id, {}, {}, 30)
        report['holder_startup'] = 'PASS (stdlib/startup only; no holder/cgroup execution)'
        admitted = True
    except BaseException as error:
        report['error'] = {'type': type(error).__name__, 'message': str(error)[:2048]}
    finally:
        # Catchable second signals cannot abort bounded cleanup. SIGKILL/host loss
        # remains explicitly outside an all-clean guarantee.
        for sig in old_handlers:
            signal.signal(sig, signal.SIG_IGN)
        runner.deadline = time.monotonic() + LIMITS['cleanup_seconds']
        runner.reserve = 0  # cleanup remains possible during disk pressure
        report['cleanup'] = owned_cleanup(runner, names, lease, tag, image_id,
                                          admitted and not args.discard_image, commit_unknown)
        for name in sorted(uncertain_creates):
            report['cleanup']['unresolved'].append('create daemon completion unknown; late container may appear: ' + name)
        for control in contexts:
            try:
                shutil.rmtree(control)
            except OSError as error:
                report['cleanup']['unresolved'].append('context cleanup: ' + str(error)[:512])
        report['cleanup']['all_ephemeral_clean'] = not report['cleanup']['unresolved']
        retained_bytes = 0
        for folder, dirs, entries in os.walk(output, followlinks=False):
            for filename in entries:
                retained_bytes += (Path(folder) / filename).lstat().st_size
        report['retained_evidence_bytes_before_result'] = retained_bytes
        if retained_bytes > LIMITS['evidence'] - 1024 ** 2:
            report['error'] = {'type': 'EvidenceLimit', 'message': 'retained evidence plus result reservation exceeds 16 MiB'}
            admitted = False
        report['commands'] = runner.records
        report['status'] = 'PASS' if admitted and report['cleanup']['all_ephemeral_clean'] else 'FAIL'
        write_json(output / 'RESULT.json', report)
        for sig, handler in old_handlers.items():
            signal.signal(sig, handler)
    print(json.dumps({'status': report['status'], 'image_id': image_id, 'report': str(output / 'RESULT.json'),
                      'scientific_qualification': False}))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
