"""Install the locked generic closure in an owned, offline installer container.

This entry point is destructive ONLY after its fixed container guard succeeds.
The pure wheel/fixture verification helpers do not confer that capability.
No author source, neural inputs, checkpoints or scientific run are involved.
"""
from __future__ import annotations

import argparse
import base64
import configparser
import csv
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import stat
import struct
import subprocess
import sys
import sysconfig
import time
import zipfile

PREFIX = '/usr/local'
SITE = PREFIX + '/lib/python3.10/site-packages'
BIN = PREFIX + '/bin'
PYTHON = BIN + '/python'
CONTROL = Path('/work/control')
LOCK_SHA = 'c9180af9cd78802472fc784d2fca749f68973afc2380b3b7ee30f927014eae8b'
REQUIREMENTS_SHA = '9effcb84da5a7816000810231ef418a53e50241cc39b67426899c7a9dbdac595'
VERIFIER_SHA = 'bb5e0966e18651f1c182921f390226c5e8e337edb0e68f2ea64a365d6b3cb932'
BASE_ID = 'sha256:fbff8a8ef46816a3d6872b3f98c4548892422e6686c0b38703575149dfa0b38a'
PACKAGING_SHA = '09abb1bccd265c01f4a3aa3f7a7db064b36514d2cba19a2f694fe6150451a759'
SYMPY_SHA = '9b2cbc7f1a640289430e13d2a56f02f867a1da0190f2f99d8968c2f74da0e515'
MAN_MEMBER = 'sympy-1.12.1.data/data/share/man/man1/isympy.1'
MAN_PATH = PREFIX + '/share/man/man1/isympy.1'
MAN_RECORD = '../../../share/man/man1/isympy.1'
MAX_WHEEL = 512 * 1024**2
MAX_DECODED = 1536 * 1024**2
MAX_FILES = 100000
MAX_REPORT = 8 * 1024**2
MAX_INSTALLED = 2 * 1024**3
SHA = re.compile(r'[0-9a-f]{64}\Z')
NAME = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*\Z')
ENTRY = re.compile(r'([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*):([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)(?:\s*\[[A-Za-z0-9_, .-]+\])?\Z')
_GUARD_TOKEN = None


def need(condition, message):
    if not condition:
        raise ValueError(message)


def _json(data):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            need(key not in result, 'duplicate JSON key')
            result[key] = value
        return result
    return json.loads(data, object_pairs_hook=unique)


def _read_file(path, limit, retain=False):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        need(stat.S_ISREG(before.st_mode) and 0 <= before.st_size <= limit,
             'bounded ordinary file required')
        digest = hashlib.sha256(); chunks = []; total = 0
        while chunk := os.read(fd, min(65536, limit - total + 1)):
            total += len(chunk); need(total <= limit, 'file expanded during read')
            digest.update(chunk)
            if retain: chunks.append(chunk)
        after = os.fstat(fd)
        fields = lambda st: (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
        need(fields(before) == fields(after) and total == before.st_size, 'file changed during read')
        return {'bytes':total,'sha256':digest.hexdigest(),'mode':stat.S_IMODE(before.st_mode)}, b''.join(chunks)
    finally:
        os.close(fd)


def _regular(path, limit):
    return _read_file(path, limit, True)[1]


def _fingerprint(path, limit=MAX_INSTALLED):
    return _read_file(path, limit)[0]


def safe_member(name):
    """Return a normalized relative ZIP path, or refuse before filesystem use."""
    need(isinstance(name, str) and 0 < len(name) <= 4096 and all(32 <= ord(c) != 127 for c in name)
         and '\\' not in name and ':' not in name,
         'unsafe wheel member')
    need(not name.startswith('/') and not name.endswith('/'), 'file member must be relative and nonempty')
    need(all(p not in ('', '.', '..') for p in name.split('/')), 'unsafe path component')
    return name


def _safe_site_name(name):
    # Nested fixtures from exact pinned wheels are legitimate package contents;
    # only locations executed by Python startup are blocked here.
    parts = name.split('/')
    first = parts[0]
    hook = (len(parts) == 1 and first.endswith('.pth')) or first.split('.',1)[0] in ('sitecustomize','usercustomize')
    hook = hook or (first == '__pycache__' and len(parts)>1 and parts[1].split('.',1)[0] in ('sitecustomize','usercustomize'))
    need(not hook, 'unreviewed Python startup hook')


def _preflight(stream):
    size = os.fstat(stream.fileno()).st_size
    need(0 < size <= MAX_WHEEL, 'wheel byte bound')
    stream.seek(max(0, size - 65557)); tail = stream.read(65558)
    offset = tail.rfind(b'PK\x05\x06')
    need(offset >= 0 and len(tail) - offset >= 22, 'missing ZIP end record')
    _, disk, cd_disk, n_disk, count, cd_size, cd_offset, comment = struct.unpack('<4s4H2LH', tail[offset:offset+22])
    need(disk == cd_disk == 0 and n_disk == count and 0 < count < 50001,
         'unsupported ZIP disk/entry count')
    need(cd_size != 0xffffffff and cd_offset != 0xffffffff and count != 0xffff,
         'ZIP64 is not supported')
    need(cd_size <= 32*1024**2 and offset+22+comment == len(tail)
         and cd_offset+cd_size == max(0, size-65557)+offset, 'invalid ZIP directory bounds')
    stream.seek(0)
    return count


def _member_digest(archive, info, algorithm='sha256', retain=False):
    need(0 <= info.file_size <= MAX_DECODED, 'decoded member bound')
    total = 0; h = hashlib.new(algorithm); content = []
    with archive.open(info) as stream:
        while chunk := stream.read(65536):
            total += len(chunk)
            need(total <= info.file_size, 'expanded member bound')
            h.update(chunk)
            if retain:
                need(total <= 16*1024**2, 'retained member bound')
                content.append(chunk)
    need(total == info.file_size, 'member size mismatch')
    return total, h.digest(), b''.join(content) if retain else None


def _record_rows(data, members, record_name):
    rows = {}
    try:
        for row in csv.reader(io.StringIO(data.decode('utf-8'), newline=''), strict=True):
            need(len(row) == 3 and len(rows) < 50000, 'malformed wheel RECORD')
            name, hashed, size = row
            need(name in members and name not in rows, 'unowned or repeated RECORD member')
            if name == record_name:
                need(hashed == size == '', 'RECORD self hash must be empty')
                rows[name] = None
            else:
                match = re.fullmatch(r'(sha256|sha384|sha512)=([A-Za-z0-9_-]+)', hashed)
                need(match is not None and size.isascii() and size.isdigit() and str(int(size)) == size,
                     'invalid RECORD hash/size')
                algorithm, encoded = match.groups()
                decoded = base64.b64decode(encoded + '=' * (-len(encoded) % 4), altchars=b'-_', validate=True)
                need(len(decoded) == hashlib.new(algorithm).digest_size and
                     base64.urlsafe_b64encode(decoded).rstrip(b'=').decode() == encoded, 'noncanonical RECORD hash')
                rows[name] = (algorithm, decoded, int(size))
    except (csv.Error, UnicodeError) as error:
        raise ValueError('malformed wheel RECORD') from error
    need(set(rows) == set(members), 'RECORD does not exactly cover wheel files')
    return rows


def _destination(member, dist_info, distribution):
    parts = safe_member(member).split('/')
    if parts[0].endswith('.data'):
        need(parts[0] == dist_info[:-10]+'.data' and len(parts) >= 3, 'foreign wheel data directory')
        scheme, relative = parts[1], '/'.join(parts[2:])
        if scheme == 'data':
            need(distribution['name'] == 'sympy' and distribution['version'] == '1.12.1'
                 and distribution['sha256'] == SYMPY_SHA and member == MAN_MEMBER,
                 'unreviewed wheel data destination')
            return MAN_PATH, False
        need(scheme in ('purelib', 'platlib', 'scripts'), 'unreviewed wheel relocation scheme')
        if scheme == 'scripts':
            need('/' not in relative and re.fullmatch(r'[A-Za-z0-9_.-]+', relative) is not None
                 and not relative.startswith('python'), 'unsafe script destination')
            return BIN+'/'+relative, True
        _safe_site_name(relative)
        return SITE+'/'+relative, False
    _safe_site_name(member)
    return SITE+'/'+member, False


def _console_body(module, function):
    return (f'#!{PYTHON}\n# -*- coding: utf-8 -*-\nimport re\nimport sys\n'
            f'from {module} import {function.split(".")[0]}\n'
            "if __name__ == '__main__':\n"
            "    sys.argv[0] = re.sub(r'(-script\\.pyw|\\.exe)?$', '', sys.argv[0])\n"
            f'    sys.exit({function}())\n').encode('utf-8')


def _expected(path, content, mode, row, member, kind):
    return {'path': path, 'bytes': len(content), 'sha256': hashlib.sha256(content).hexdigest(), 'mode': mode,
            'origin': {'distribution': row['name'], 'wheel_sha256': row['sha256'], 'member': member, 'kind': kind}}


def record_mapping(wheel_path, distribution):
    """Authenticate one wheel and derive its closed install plan, without writing.

    distribution is the locked row (at least name/version/bytes/sha256). Return:
    {name,version,wheel_sha256,dist_info,files,record_path,decoded_bytes}.
    files is an absolute-path map of expected report file rows. The RECORD row
    has bytes/sha256=None until its exact semantic roster has been verified.
    No other row can defer its expected bytes or digest.
    """
    row = distribution
    need(isinstance(row, dict) and NAME.fullmatch(row.get('name', '')) is not None
         and isinstance(row.get('version'), str) and SHA.fullmatch(row.get('sha256', '')) is not None
         and type(row.get('bytes')) is int and 0 < row['bytes'] <= MAX_WHEEL, 'invalid distribution row')
    got = _fingerprint(wheel_path, MAX_WHEEL)
    need(got['bytes'] == row['bytes'] and got['sha256'] == row['sha256'], 'wheel lock mismatch')
    files = {}; decoded = 0
    with Path(wheel_path).open('rb') as stream:
        count = _preflight(stream)
        with zipfile.ZipFile(stream) as archive:
            infos = archive.infolist(); need(len(infos) == count, 'ZIP directory changed')
            names = set(); members = {}; roots = set()
            for info in infos:
                name = info.filename
                safe_member(name.rstrip('/') if info.is_dir() else name)
                need(info.orig_filename == name and name not in names and not (info.flag_bits & 1)
                     and info.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED), 'unsupported ZIP member')
                kind = stat.S_IFMT(info.external_attr >> 16)
                need(kind in ((0, stat.S_IFDIR) if info.is_dir() else (0, stat.S_IFREG)), 'nonregular ZIP member')
                need(not info.is_dir() or info.file_size == 0, 'directory payload')
                names.add(name); decoded += info.file_size; need(decoded <= MAX_DECODED, 'decoded wheel bound')
                if name.split('/')[0].endswith('.dist-info'):
                    roots.add(name.split('/')[0])
                if not info.is_dir():
                    members[name] = info
            need(len(roots) == 1, 'single dist-info required')
            dist_info = next(iter(roots))
            dist_name, dist_version = dist_info[:-10].rsplit('-', 1)
            need(re.sub(r'[-_.]+', '-', dist_name).lower() == row['name']
                 and dist_version == row['version'].replace('-', '_'), 'dist-info differs from lock')
            for name in names:
                parts = name.rstrip('/').split('/')
                need(not any('/'.join(parts[:i]) in members for i in range(1,len(parts))), 'file/parent collision')
            record_name = dist_info+'/RECORD'
            need(all(dist_info+'/'+n in members for n in ('RECORD','WHEEL','METADATA')), 'missing wheel metadata')
            records = _record_rows(_member_digest(archive, members[record_name], retain=True)[2], members, record_name)
            scripts = None
            for member, info in members.items():
                path, relocated = _destination(member, dist_info, row)
                need(path not in files, 'wheel destination collision')
                need(PurePosixPath(member).name not in ('INSTALLER','REQUESTED','direct_url.json')
                     or not member.startswith(dist_info+'/'), 'wheel claims generated installer metadata')
                if member == record_name:
                    files[path] = {'path':path,'bytes':None,'sha256':None,'mode':0o644,
                        'origin':{'distribution':row['name'],'wheel_sha256':row['sha256'],'member':None,'kind':'installed-record'}}
                    continue
                algorithm, expected_digest, expected_size = records[member]
                keep = relocated or member == dist_info+'/entry_points.txt'
                size, digest, content = _member_digest(archive, info, algorithm, keep)
                need(size == expected_size and digest == expected_digest, 'wheel RECORD payload differs')
                if algorithm == 'sha256': sha = digest.hex()
                else: sha = _member_digest(archive, info)[1].hex()
                mode = 0o755 if (info.external_attr >> 16) & 0o111 else 0o644
                if path == MAN_PATH: need(mode == 0o644, 'manual page must be non-executable0644')
                origin_kind = 'relocated-script' if relocated else 'wheel-record'
                if relocated and content.startswith((b'#!python\n', b'#!python\r\n', b'#!pythonw\n', b'#!pythonw\r\n')):
                    content = ('#!'+PYTHON+'\n').encode()+content.split(b'\n',1)[1]
                    size = len(content); sha = hashlib.sha256(content).hexdigest(); mode = 0o755
                    origin_kind = 'relocated-script'
                if relocated: need(mode == 0o755, 'non-executable relocated script is unsupported')
                files[path] = {'path':path,'bytes':size,'sha256':sha,'mode':mode,
                    'origin':{'distribution':row['name'],'wheel_sha256':row['sha256'],'member':member,'kind':origin_kind}}
                if member == dist_info+'/entry_points.txt': scripts = content
            if scripts is not None:
                parser = configparser.ConfigParser(interpolation=None, strict=True); parser.optionxform = str
                parser.read_string(scripts.decode('utf-8'))
                entries = {}
                for section in ('console_scripts','gui_scripts'):
                    if not parser.has_section(section): continue
                    for name, spec in parser.items(section):
                        need(re.fullmatch(r'[A-Za-z0-9_.-]+',name) is not None and not name.startswith('python'), 'unsafe entrypoint')
                        match = ENTRY.fullmatch(spec.strip()); need(match is not None, 'unsupported entrypoint syntax')
                        need(name not in entries, 'duplicate generated entrypoint'); entries[name] = match.groups()
                # pip's fixed installer generates these variants for its own pip entry.
                if row['name'] == 'pip':
                    need('pip' in entries, 'pip entrypoint missing')
                    pip_entry = entries['pip']; entries.pop('pip3',None); entries.pop('pip3.10',None)
                    entries.update({'pip':pip_entry,'pip3':pip_entry,'pip3.10':pip_entry})
                for name, (module, function) in entries.items():
                    path = BIN+'/'+name; need(path not in files, 'entrypoint/file collision')
                    files[path] = _expected(path,_console_body(module,function),0o755,row,dist_info+'/entry_points.txt','generated-entrypoint')
            for filename, content in (('INSTALLER',b'pip\n'),('REQUESTED',b'')):
                path = SITE+'/'+dist_info+'/'+filename
                need(path not in files, 'generated metadata collision')
                files[path] = _expected(path,content,0o644,row,None,'installer-metadata')
    return {'name':row['name'],'version':row['version'],'wheel_sha256':row['sha256'],'dist_info':dist_info,
            'files':files,'record_path':SITE+'/'+dist_info+'/RECORD','decoded_bytes':decoded}


def _confined(path, root):
    need(isinstance(path,str) and (path == MAN_PATH or path.startswith(SITE+'/') or
         path.startswith(BIN+'/') and '/' not in path[len(BIN)+1:] and not Path(path).name.startswith('python')),
         'installation path escapes admitted prefix')
    need(str(PurePosixPath(path)) == path and '..' not in path.split('/'), 'noncanonical installed path')
    root = Path(root); actual = root/path.lstrip('/')
    for parent in [actual, *actual.parents]:
        if parent == root: break
        need(not parent.is_symlink(), 'symlink in installed path')
    need(actual.lstat().st_nlink == 1, 'installed payload must not be hardlinked')
    return actual


def _installed_record(plan, root, observed):
    record_path = plan['record_path']; actual = _confined(record_path,root)
    data = _regular(actual,16*1024**2); rows = {}
    for row in csv.reader(io.StringIO(data.decode('utf-8'),newline=''),strict=True):
        need(len(row) == 3 and len(rows) < 50000, 'bad installed RECORD')
        relative, hashed, size = row
        # Only the exact three-level script relocation is admitted.
        if relative == MAN_RECORD:
            path = MAN_PATH
        elif relative.startswith('../../../bin/'):
            path = BIN+'/'+relative[len('../../../bin/'):]
        else:
            path = SITE+'/'+relative
        need(path in plan['files'] and path not in rows, 'unowned installed RECORD row')
        if path == record_path:
            need(hashed == size == '', 'installed RECORD self row')
        else:
            match = re.fullmatch(r'(sha256|sha384|sha512)=([A-Za-z0-9_-]+)',hashed)
            need(match is not None and size == str(observed[path]['bytes']), 'installed RECORD hash/size')
            algorithm, encoded = match.groups(); h = hashlib.new(algorithm)
            with _confined(path,root).open('rb') as stream:
                while chunk := stream.read(65536): h.update(chunk)
            need(base64.urlsafe_b64encode(h.digest()).rstrip(b'=').decode()==encoded,'installed RECORD digest')
        rows[path] = True
    need(set(rows) == set(plan['files']), 'installed RECORD roster incomplete')
    return _fingerprint(actual)


def validate_installed(plan, root):
    """Read-only validate one wheel plan against a fixture/real root.

    Returns the final sorted report file rows, including a validated and now
    hashed rewritten RECORD. Whole-site coverage is enforced by assemble().
    """
    observed = {}
    for path, expected in plan['files'].items():
        actual = _confined(path,root); got = _fingerprint(actual)
        need(got['mode'] == expected['mode'], 'unexpected installed mode: '+path)
        if path != plan['record_path']:
            need(got['bytes'] == expected['bytes'] and got['sha256'] == expected['sha256'],
                 'installed payload differs from authenticated wheel/recipe: '+path)
        observed[path] = got
    observed[plan['record_path']] = _installed_record(plan,root,observed)
    return [dict(plan['files'][path],**observed[path]) for path in sorted(observed)]


def validate_data_destinations(plans, root):
    """Read-only admission for the one frozen generic data relocation.

    Return the sorted admitted destination list. A preexisting destination,
    symlink/non-directory parent or parent mode other than0755 refuses before
    prefix reset. Missing parents may be created later by pip. The supplied
    ordinary absolute root permits tiny filesystem fixtures without installation.
    """
    root = Path(root)
    need(root.is_absolute() and root.is_dir() and not root.is_symlink() and root.resolve() == root,
         'data-admission root must be absolute ordinary directory')
    admitted = []
    for plan in plans:
        for path, row in plan['files'].items():
            if path.startswith(SITE+'/') or path.startswith(BIN+'/'):
                continue
            need(path == MAN_PATH and plan['name'] == 'sympy' and plan['version'] == '1.12.1'
                 and plan['wheel_sha256'] == SYMPY_SHA and row['mode'] == 0o644
                 and row['origin'] == {'distribution':'sympy','wheel_sha256':SYMPY_SHA,
                                      'member':MAN_MEMBER,'kind':'wheel-record'},
                 'unreviewed installed data path')
            need(path not in admitted, 'duplicate data destination')
            destination = root/path.lstrip('/')
            # Walk from root outward: never inspect through an admitted symlink.
            relative_parts = PurePosixPath(path).parts[1:-1]
            parent = root
            for part in relative_parts:
                parent = parent/part
                if os.path.lexists(parent):
                    info = parent.lstat()
                    need(stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o755,
                         'data parent must be ordinary nonsymlink0755 directory')
            need(not os.path.lexists(destination), 'data destination already exists; replacement forbidden')
            admitted.append(path)
    return sorted(admitted)


def _mounts():
    result = {}
    with open('/proc/self/mountinfo','rb') as stream:
        body = stream.read(1024**2+1)
    need(len(body)<=1024**2,'mountinfo byte bound')
    for line in body.decode().splitlines():
        left, right = line.split(' - ',1); fields = left.split(); extra = right.split()
        need(len(fields)>=6 and len(extra)>=3,'invalid mountinfo')
        target = re.sub(r'\\([0-7]{3})',lambda m:chr(int(m[1],8)),fields[4])
        if target.startswith('/work'):
            need(target not in result,'overmounted control input')
            result[target] = {'filesystem':extra[0],'options':fields[5].split(','),'root':fields[3]}
    return result


def assert_runtime_guard(request, request_sha):
    """Return the private capability only in the exact admitted container ABI."""
    global _GUARD_TOKEN
    need(sys.platform == 'linux' and platform.machine() == 'x86_64'
         and platform.python_implementation() == 'CPython' and platform.python_version() == '3.10.22'
         and os.getuid() == os.geteuid() == os.getgid() == os.getegid() == 0 and os.getpid() == 1, 'installer is container-only, never run on host')
    need(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode,
         'installer requires -I -S -B')
    need(sys.executable == PYTHON and sys.prefix == sys.base_prefix == PREFIX
         and sysconfig.get_path('purelib') == sysconfig.get_path('platlib') == SITE
         and sysconfig.get_path('scripts') == BIN,'fixed prefix/interpreter required')
    need(stat.S_ISREG(Path('/.dockerenv').lstat().st_mode),'Docker marker required')
    need(not os.path.lexists('/author'),'author source path is forbidden')
    need(isinstance(request,dict) and set(request)=={'schema','lease','lock_sha256','base_image_id','source_files'}
         and request['schema']=='smc-image-install-request-v1' and request['lock_sha256']==LOCK_SHA
         and request['base_image_id']==BASE_ID and re.fullmatch(r'[0-9a-f]{32}',request['lease']) is not None,
         'request identity mismatch')
    raw = _regular(CONTROL/'REQUEST.json',65536)
    need(SHA.fullmatch(request_sha) is not None and hashlib.sha256(raw).hexdigest()==request_sha
         and _json(raw)==request,'request not bound to fixed control file')
    source = request['source_files']
    need(isinstance(source,dict) and set(source)=={'install_generic.py','wheelhouse.py','runtime.lock.json','requirements.lock'},'source roster')
    for name,row in source.items():
        need(isinstance(row,dict) and set(row)=={'bytes','sha256'} and type(row['bytes']) is int
             and 0<row['bytes']<=1024**2 and SHA.fullmatch(row['sha256']) is not None,'source pin fields')
        got=_fingerprint(CONTROL/name,1024**2)
        need(got['bytes']==row['bytes'] and got['sha256']==row['sha256'],'source pin mismatch')
    need(source['runtime.lock.json']['sha256']==LOCK_SHA and source['requirements.lock']['sha256']==REQUIREMENTS_SHA
         and source['wheelhouse.py']['sha256']==VERIFIER_SHA and Path(__file__)==CONTROL/'install_generic.py', 'fixed source identity')
    mounts=_mounts()
    need(set(mounts)=={'/work','/work/control','/work/wheelhouse','/work/bootstrap','/work/output'},'exact work mount roster')
    need(mounts['/work']['filesystem']=='tmpfs' and 'rw' in mounts['/work']['options'],'bounded tmpfs scratch required')
    for name in ('control','wheelhouse','bootstrap'):
        need('ro' in mounts['/work/'+name]['options'],'input mount must be read-only')
    need('rw' in mounts['/work/output']['options'],'output mount must be writable')
    for path in ('/work',str(CONTROL),'/work/wheelhouse','/work/bootstrap','/work/output',SITE,BIN):
        need(Path(path).is_dir() and not Path(path).is_symlink(),'ordinary fixed directory required')
    need(not any(Path('/work/output').iterdir()),'fresh report output required')
    _GUARD_TOKEN=object()
    return _GUARD_TOKEN


def _interpreter():
    path=Path(PYTHON); resolved=path.resolve(strict=True)
    need(resolved.parent==Path(BIN) and resolved.name=='python3.10','unexpected base interpreter target')
    got=_fingerprint(resolved,128*1024**2)
    return {'path':PYTHON,'resolved':str(resolved),'bytes':got['bytes'],'sha256':got['sha256']}


def _reset_site(token):
    need(token is not None and token is _GUARD_TOKEN,'missing private container reset capability')
    removed=[]
    old_scripts=[]
    for name in ('pip','pip3','pip3.10'):
        path=Path(BIN)/name
        if path.exists() or path.is_symlink():
            need(path.is_file() and not path.is_symlink(),'unexpected old pip script')
            old_scripts.append(path)
    # Enumerate before deleting: every deletion is explicit evidence, not a wildcard.
    for current,dirs,files in os.walk(SITE,topdown=True,followlinks=False):
        for name in dirs+files:
            path=Path(current)/name
            need(not path.is_symlink() and (path.is_dir() or path.is_file()),'unexpected old prefix special file')
            removed.append(str(path)); need(len(removed)<=MAX_FILES,'old prefix roster bound')
    for child in Path(SITE).iterdir():
        if child.is_dir(): shutil.rmtree(child)
        else: child.unlink()
    for path in old_scripts:
        path.unlink(); removed.append(str(path))
    return sorted(removed)


def _requirements(rows):
    return ''.join(r['name']+'=='+r['version']+' --hash=sha256:'+r['sha256']+'\n' for r in sorted(rows,key=lambda r:r['name']))


def _verify_closure(lock):
    packaging=next(r for r in lock['bootstrap'] if r['name']=='packaging')
    need(packaging['sha256']==PACKAGING_SHA,'packaging bootstrap pin')
    package_path=Path('/work/bootstrap')/safe_member(packaging['filename'])
    got=_fingerprint(package_path,MAX_WHEEL)
    need(got['bytes']==packaging['bytes'] and got['sha256']==PACKAGING_SHA,'packaging bootstrap bytes')
    need(not any(n=='packaging' or n.startswith('packaging.') for n in sys.modules),'ambient packaging forbidden')
    sys.path.insert(0,str(package_path))
    from packaging.markers import default_environment
    from packaging.tags import sys_tags
    spec=importlib.util.spec_from_file_location('smc_image_wheel_verifier',CONTROL/'wheelhouse.py')
    verifier=importlib.util.module_from_spec(spec); spec.loader.exec_module(verifier)
    environment=default_environment(); tags=list(sys_tags())
    for key,folder in (('wheels','wheelhouse'),('bootstrap','bootstrap')):
        rows=lock[key]
        prepared={'schema':lock['schema'],'roots':lock['roots'] if key=='wheels' else [r['name']+'=='+r['version'] for r in rows],
                  'wheels':[{k:r[k] for k in verifier.WHEEL_FIELDS} for r in rows]}
        verifier.verify_wheelhouse(prepared,Path('/work')/folder,environment,tags)
    need(len(lock['wheels'])==32 and len(lock['bootstrap'])==2,'frozen closure count')
    need(len({r['name'] for r in lock['wheels']+lock['bootstrap']})==34,'closure overlap')
    need(_regular(CONTROL/'requirements.lock',65536).decode()==_requirements(lock['wheels']),'requirements/lock mismatch')


def _run_pip(arguments, deadline):
    remaining=deadline-time.monotonic(); need(remaining>0,'installer time budget exhausted')
    env={'PATH':BIN+':/usr/bin:/bin','HOME':'/work/tmp/home','TMPDIR':'/work/tmp',
         'LANG':'C.UTF-8','PYTHONDONTWRITEBYTECODE':'1','PYTHONNOUSERSITE':'1',
         'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1','NUMEXPR_NUM_THREADS':'1'}
    result=subprocess.run(arguments,stdin=subprocess.DEVNULL,env=env,timeout=remaining,check=False)
    need(result.returncode==0,'offline pip operation failed')


def _assemble(plans):
    expected={}; files=[]; decoded=0
    for plan in plans:
        decoded+=plan['decoded_bytes']; need(decoded<=MAX_DECODED,'combined decoded closure bound')
        for path in plan['files']:
            need(path not in expected,'cross-distribution installed collision')
            expected[path]=True
        files.extend(validate_installed(plan,Path('/')))
    need(len(files)<=MAX_FILES and sum(f['bytes'] for f in files)<=MAX_INSTALLED,'installed inventory bound')
    directories=set()
    for f in files:
        for parent in PurePosixPath(f['path']).parents:
            if str(parent)=='/': break
            directories.add(str(parent))
    seen_files=set(); seen_dirs={SITE}
    for current,dirs,names in os.walk(SITE,topdown=True,followlinks=False):
        for name in dirs:
            path=Path(current)/name
            need(not path.is_symlink() and stat.S_IMODE(path.stat().st_mode)==0o755,'directory permissions/type')
            seen_dirs.add(str(path))
        for name in names:
            path=Path(current)/name; need(not path.is_symlink(),'unexpected installed symlink')
            seen_files.add(str(path))
        need(len(seen_files)+len(seen_dirs)<=2*MAX_FILES,'installed tree entry bound')
    need(seen_files=={p for p in expected if p.startswith(SITE+'/')},'unowned or missing installed site file')
    need(seen_dirs=={p for p in directories if p==SITE or p.startswith(SITE+'/')},'unowned or missing site directory')
    return sorted(files,key=lambda f:f['path']),sorted(directories)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--request',required=True); parser.add_argument('--request-sha256',required=True)
    args=parser.parse_args(argv)
    need(args.request==str(CONTROL/'REQUEST.json'),'request path must be fixed')
    # Reading the request is safe; the first side effect comes after this guard.
    request=_json(_regular(args.request,65536))
    token=assert_runtime_guard(request,args.request_sha256)
    deadline=time.monotonic()+270
    lock=_json(_regular(CONTROL/'runtime.lock.json',65536))
    _verify_closure(lock)
    plans=[]; decoded=0; paths=set()
    for key,folder in (('bootstrap','bootstrap'),('wheels','wheelhouse')):
        for row in lock[key]:
            plan=record_mapping(Path('/work')/folder/safe_member(row['filename']),row)
            decoded+=plan['decoded_bytes']; need(decoded<=MAX_DECODED,'combined decoded closure bound')
            need(not paths.intersection(plan['files']),'cross-distribution destination collision')
            paths.update(plan['files']); plans.append(plan)
    validate_data_destinations(plans,Path('/'))
    before=_interpreter(); os.umask(0o022)
    removed=_reset_site(token)
    Path('/work/tmp/home').mkdir(parents=True,mode=0o755)
    bootstrap=Path('/work/bootstrap.requirements'); bootstrap.write_text(_requirements(lock['bootstrap']))
    pip_wheel=str(Path('/work/bootstrap')/next(r['filename'] for r in lock['bootstrap'] if r['name']=='pip'))
    bootstrap_code="import runpy,sys;sys.path.insert(0,sys.argv.pop(1));sys.argv[0]='pip';runpy.run_module('pip',run_name='__main__')"
    options=['--isolated','install','--no-index','--only-binary=:all:','--require-hashes','--no-cache-dir','--no-compile',
             '--disable-pip-version-check','--root-user-action=ignore']
    _run_pip([PYTHON,'-I','-S','-B','-c',bootstrap_code,pip_wheel]+options+
             ['--ignore-installed','--find-links','/work/bootstrap','-r',str(bootstrap)],deadline)
    _run_pip([PYTHON,'-I','-B','-m','pip']+options+['--find-links','/work/wheelhouse','-r',str(CONTROL/'requirements.lock')],deadline)
    _run_pip([PYTHON,'-I','-B','-m','pip','--isolated','check'],deadline)
    need(before==_interpreter(),'base interpreter changed')
    files,directories=_assemble(plans)
    report={'schema':'smc-image-install-result-v1','status':'PASS','lease':request['lease'],'lock_sha256':LOCK_SHA,
            'base_image_id':BASE_ID,'prefix':PREFIX,'python':platform.python_version(),
            'distributions':{r['name']:r['version'] for r in lock['wheels']+lock['bootstrap']},
            'files':files,'directories':directories,'removed_base_paths':removed,'base_interpreter':before,
            'pip_check':True,'scientific_qualification':False}
    data=(json.dumps(report,sort_keys=True,separators=(',',':'))+'\n').encode()
    need(len(data)<=MAX_REPORT,'INSTALL report bound')
    with Path('/work/output/INSTALL.json').open('xb') as stream: stream.write(data)
    print(json.dumps({'status':'PASS','files':len(files),'scientific_qualification':False},sort_keys=True))
    return 0


if __name__=='__main__':
    try:
        raise SystemExit(main())
    except (ValueError,OSError,subprocess.SubprocessError) as error:
        print(json.dumps({'status':'FAIL','error':str(error)[:2048],'scientific_qualification':False}),file=sys.stderr)
        raise SystemExit(1)
