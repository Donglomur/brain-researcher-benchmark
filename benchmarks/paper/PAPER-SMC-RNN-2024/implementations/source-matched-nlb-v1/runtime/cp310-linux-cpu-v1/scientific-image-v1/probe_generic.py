#!/usr/bin/env python3
"""Read-only generic package probe for the fixed SMC scientific image.

This is an image-construction check, not a scientific result.  The live entry
point requires the owned, isolated Linux container ABI.  The two public
validation helpers only inspect metadata and filesystem fixtures; they never
install packages, mutate the prefix, or invoke scientific modules.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import sysconfig


LOCK_SHA256 = "c9180af9cd78802472fc784d2fca749f68973afc2380b3b7ee30f927014eae8b"
BASE_IMAGE_ID = "sha256:fbff8a8ef46816a3d6872b3f98c4548892422e6686c0b38703575149dfa0b38a"
PREFIX = "/usr/local"
SITE = PREFIX + "/lib/python3.10/site-packages"
PYTHON = PREFIX + "/bin/python"
VERSION = "3.10.22"
SYMPY_MANUAL = PREFIX + "/share/man/man1/isympy.1"
SYMPY_MANUAL_MEMBER = "sympy-1.12.1.data/data/share/man/man1/isympy.1"
SYMPY_MANUAL_WHEEL = "9b2cbc7f1a640289430e13d2a56f02f867a1da0190f2f99d8968c2f74da0e515"
SYMPY_MANUAL_PARENTS = frozenset({PREFIX + "/share", PREFIX + "/share/man",
                                  PREFIX + "/share/man/man1"})
CONTROL = Path("/work/control")
OUTPUT = Path("/work/output/PROBE.json")
MAX_REPORT = 8 * 1024 * 1024
MAX_REQUEST = 64 * 1024
MAX_LOCK = 128 * 1024
MAX_FILES = 100000
MAX_PREFIX_BYTES = 2 * 1024**3
HEX = re.compile(r"[0-9a-f]{64}\Z")
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
IMAGE = re.compile(r"sha256:[0-9a-f]{64}\Z")
LEASE = re.compile(r"[0-9a-f]{32}\Z")
AUTHOR_IMPORTS = frozenset({"vi_rnn.saving", "evaluation.eval_nlb"})
KINDS = frozenset({"wheel-record", "relocated-script", "generated-entrypoint",
                   "installer-metadata", "installed-record"})
PARENTS = frozenset({"/usr", PREFIX, PREFIX + "/lib",
                     PREFIX + "/lib/python3.10", PREFIX + "/bin", SITE})
REPORT_FIELDS = frozenset({"schema", "status", "lease", "lock_sha256",
    "base_image_id", "prefix", "python", "distributions", "files",
    "directories", "removed_base_paths", "base_interpreter", "pip_check",
    "scientific_qualification"})
SOURCE_FIELDS = frozenset({"bytes", "sha256"})
FILE_FIELDS = frozenset({"path", "bytes", "sha256", "mode", "origin"})
ORIGIN_FIELDS = frozenset({"distribution", "wheel_sha256", "member", "kind"})


def require(condition, message):
    if not condition:
        raise ValueError(message)


def closed(value, fields, label):
    require(type(value) is dict and set(value) == set(fields),
            label + " has unknown or missing fields")


def integer(value, minimum=0, maximum=MAX_PREFIX_BYTES):
    return type(value) is int and minimum <= value <= maximum


def digest(value):
    return type(value) is str and HEX.fullmatch(value) is not None


def normalized_name(value):
    return re.sub(r"[-_.]+", "-", value).lower()


def absolute(value):
    require(type(value) is str and len(value) <= 4096 and value.startswith("/"),
            "path is not bounded absolute POSIX")
    require("\\" not in value and "\x00" not in value and
            all(ord(c) >= 32 and ord(c) != 127 for c in value),
            "path contains control or non-POSIX separator")
    p = PurePosixPath(value)
    require(str(p) == value and not any(s in (".", "..") for s in p.parts),
            "path is not normalized")
    return value


def wheel_member(value):
    require(type(value) is str and 0 < len(value) <= 4096 and
            not value.startswith("/") and "\\" not in value and
            all(ord(c) >= 32 and ord(c) != 127 for c in value),
            "wheel member is not bounded relative POSIX")
    p = PurePosixPath(value)
    require(str(p) == value and not any(s in (".", "..") for s in p.parts),
            "wheel member is not normalized")


def startup_path(path):
    """Only import-startup locations; generic nested package fixtures are fine."""
    if not path.startswith(SITE + "/"):
        return False
    rel = path[len(SITE) + 1:]
    parts = rel.split("/")
    first = parts[0]
    if len(parts) == 1 and first.endswith(".pth"):
        return True
    if first.split(".", 1)[0] in {"sitecustomize", "usercustomize"}:
        return True
    return (first == "__pycache__" and len(parts) > 1 and
            parts[1].split(".", 1)[0] in {"sitecustomize", "usercustomize"})


def admitted_file(path):
    absolute(path)
    if path == SYMPY_MANUAL:
        # Exact provenance, version and mode are checked by validate_report.
        # This is not a general allowance for /usr/local/share contents.
        return
    if path.startswith(SITE + "/"):
        require(not startup_path(path), "startup hook is not admitted")
        return
    require(path.startswith(PREFIX + "/bin/") and
            "/" not in path[len(PREFIX + "/bin/"):] and
            not PurePosixPath(path).name.startswith("python"),
            "file is outside site-packages or is an interpreter overwrite")


def needed_directories(files):
    needed = set()
    for row in files:
        parent = PurePosixPath(row["path"]).parent
        while str(parent) != "/":
            needed.add(str(parent))
            parent = parent.parent
    return sorted(needed)


def validate_report(report):
    """Validate a closed install report without importing or reading packages.

    Exact frozen distribution versions and wheel identities are bound by
    validate_lock_bindings after the independently pinned lock is read.
    """
    closed(report, REPORT_FIELDS, "install report")
    require(report["schema"] == "smc-image-install-result-v1" and
            report["status"] == "PASS", "install report is not complete PASS")
    require(type(report["lease"]) is str and LEASE.fullmatch(report["lease"]),
            "invalid lease")
    require(report["lock_sha256"] == LOCK_SHA256 and
            report["base_image_id"] == BASE_IMAGE_ID and
            report["prefix"] == PREFIX and report["python"] == VERSION,
            "install report does not identify frozen runtime")
    require(report["pip_check"] is True and
            report["scientific_qualification"] is False,
            "report claims scientific qualification or lacks pip check")
    distributions = report["distributions"]
    require(type(distributions) is dict and len(distributions) == 34,
            "report must contain 32 scientific and two bootstrap distributions")
    for name, version in distributions.items():
        require(type(name) is str and NAME.fullmatch(name) is not None and
                type(version) is str and 0 < len(version) <= 128 and
                all(ord(c) >= 33 and ord(c) < 127 for c in version),
                "invalid distribution identity")
    files = report["files"]
    require(type(files) is list and 0 < len(files) <= MAX_FILES,
            "invalid installed-file count")
    paths = []
    total = 0
    for row in files:
        closed(row, FILE_FIELDS, "installed file")
        admitted_file(row["path"])
        require(integer(row["bytes"]) and digest(row["sha256"]) and
                type(row["mode"]) is int and row["mode"] in (0o644, 0o755),
                "invalid installed-file size, digest, or mode")
        total += row["bytes"]
        require(total <= MAX_PREFIX_BYTES, "installed payload exceeds bound")
        origin = row["origin"]
        closed(origin, ORIGIN_FIELDS, "file origin")
        require(origin["distribution"] in distributions and
                digest(origin["wheel_sha256"]) and origin["kind"] in KINDS,
                "invalid file provenance")
        if origin["kind"] in {"installer-metadata", "installed-record"}:
            require(origin["member"] is None, "generated metadata has wheel member")
        else:
            wheel_member(origin["member"])
        if row["path"] == SYMPY_MANUAL:
            require(distributions.get("sympy") == "1.12.1" and
                    row["mode"] == 0o644 and origin == {
                        "distribution": "sympy", "wheel_sha256": SYMPY_MANUAL_WHEEL,
                        "member": SYMPY_MANUAL_MEMBER, "kind": "wheel-record"},
                    "manual page is not the frozen SymPy data exception")
        elif origin["member"] == SYMPY_MANUAL_MEMBER:
            require(False, "frozen SymPy manual member has incorrect destination")
        if row["path"].startswith(PREFIX + "/bin/"):
            require(origin["kind"] in {"relocated-script", "generated-entrypoint"}
                    and row["mode"] == 0o755,
                    "bin file lacks declared executable-script origin")
        paths.append(row["path"])
    require(paths == sorted(set(paths)), "installed files are not sorted unique")
    require(type(report["directories"]) is list and
            report["directories"] == needed_directories(files),
            "directory roster is not exact file-parent closure")
    for path in report["directories"]:
        absolute(path)
        require(path in PARENTS or path.startswith(SITE + "/") or
                (SYMPY_MANUAL in paths and path in SYMPY_MANUAL_PARENTS),
                "directory outside installed prefix")
    removed = report["removed_base_paths"]
    require(type(removed) is list and len(removed) <= MAX_FILES and
            all(type(p) is str for p in removed) and removed == sorted(set(removed)),
            "removed paths are not bounded sorted unique")
    for path in removed:
        absolute(path)
        require(path.startswith(SITE + "/") or
                path in {PREFIX + "/bin/pip", PREFIX + "/bin/pip3",
                         PREFIX + "/bin/pip3.10"}, "unconfined removed path")
    interpreter = report["base_interpreter"]
    closed(interpreter, {"path", "resolved", "bytes", "sha256"}, "base interpreter")
    require(interpreter["path"] == PYTHON and
            interpreter["resolved"] == PREFIX + "/bin/python3.10" and
            integer(interpreter["bytes"], 1) and digest(interpreter["sha256"]),
            "base interpreter identity is not fixed ABI")
    return report


def at(root, path):
    return root.joinpath(*PurePosixPath(absolute(path)).parts[1:])


def regular_digest(path, maximum, expected_size=None):
    """O_NOFOLLOW plus descriptor identity checks; never follow a file symlink."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1,
                "payload must be an ordinary non-hardlinked file")
        require(0 <= before.st_size <= maximum and
                (expected_size is None or before.st_size == expected_size),
                "file size differs or exceeds bound")
        h = hashlib.sha256()
        count = 0
        while True:
            chunk = os.read(fd, min(1024 * 1024, maximum - count + 1))
            if not chunk:
                break
            count += len(chunk)
            require(count <= maximum, "file grew past bound")
            h.update(chunk)
        after = os.fstat(fd)
        require((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns,
                 before.st_ctime_ns) ==
                (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns,
                 after.st_ctime_ns) and count == before.st_size,
                "file changed during read")
        return count, h.hexdigest(), stat.S_IMODE(before.st_mode)
    finally:
        os.close(fd)


def verify_files(report, root):
    """Read-only complete file verification, relocatable for tiny fixtures.

    The actual image is mounted read-only by the producer. Fixture root must
    likewise be a real directory; parents, site contents and payloads may not
    be symlinks. Only the preserved Python interpreter alias may be a symlink.
    """
    validate_report(report)
    root = Path(root)
    require(root.is_absolute() and not root.is_symlink() and root.is_dir(),
            "verification root must be an absolute ordinary directory")
    require(root.resolve() == root, "verification root traverses symlinks")
    for path in report["directories"]:
        info = at(root, path).lstat()
        require(stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o755,
                "directory is not an ordinary readable 0755 directory: " + path)
    expected_files = {r["path"] for r in report["files"]}
    expected_dirs = {p for p in report["directories"] if p.startswith(SITE + "/")}
    seen_files, seen_dirs = set(), set()
    stack = [at(root, SITE)]
    while stack:
        directory = stack.pop()
        with os.scandir(directory) as entries:
            for entry in entries:
                relative = "/" + str(Path(entry.path).relative_to(root))
                info = entry.stat(follow_symlinks=False)
                require(len(seen_files) + len(seen_dirs) < 2 * MAX_FILES,
                        "filesystem roster exceeds bound")
                if stat.S_ISDIR(info.st_mode):
                    require(relative in expected_dirs and
                            stat.S_IMODE(info.st_mode) == 0o755,
                            "unlisted or unsafe installed directory: " + relative)
                    seen_dirs.add(relative)
                    stack.append(Path(entry.path))
                else:
                    require(stat.S_ISREG(info.st_mode) and relative in expected_files,
                            "unlisted or special installed file: " + relative)
                    seen_files.add(relative)
    require(seen_dirs == expected_dirs and
            seen_files == {p for p in expected_files if p.startswith(SITE + "/")},
            "installed tree does not match complete report")
    for row in report["files"]:
        size, sha, mode = regular_digest(at(root, row["path"]),
                                         row["bytes"], row["bytes"])
        require((size, sha, mode) == (row["bytes"], row["sha256"], row["mode"]),
                "installed content changed: " + row["path"])
    for path in report["removed_base_paths"]:
        if path not in expected_files and path not in report["directories"]:
            require(not os.path.lexists(at(root, path)),
                    "unreplaced base path remains: " + path)
    interpreter = report["base_interpreter"]
    alias = at(root, PYTHON)
    expected = at(root, interpreter["resolved"])
    require(alias.resolve(strict=True) == expected and
            stat.S_ISREG(expected.lstat().st_mode), "base interpreter alias changed")
    size, sha, mode = regular_digest(expected, interpreter["bytes"], interpreter["bytes"])
    require(size == interpreter["bytes"] and sha == interpreter["sha256"] and
            mode == 0o755, "base interpreter bytes or permissions changed")
    return len(report["files"])


def reject_duplicates(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def read_json(path, maximum, expected=None):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and 0 <= info.st_size <= maximum,
                "control file is not bounded ordinary file")
        chunks, count = [], 0
        while True:
            part = os.read(fd, min(1024 * 1024, maximum - count + 1))
            if not part:
                break
            count += len(part)
            require(count <= maximum, "control file exceeds bound")
            chunks.append(part)
        body = b"".join(chunks)
        require(len(body) == info.st_size, "control file changed size")
    finally:
        os.close(fd)
    if expected is not None:
        closed(expected, SOURCE_FIELDS, "control pin")
        require(integer(expected["bytes"], 0, maximum) and digest(expected["sha256"])
                and len(body) == expected["bytes"] and
                hashlib.sha256(body).hexdigest() == expected["sha256"],
                "control file pin mismatch")
    result = json.loads(body, object_pairs_hook=reject_duplicates,
                        parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite JSON")))
    return result, body


def validate_lock_bindings(report, lock):
    require(lock.get("schema") == "smc-cpu-wheelhouse-v1" and
            len(lock.get("wheels", [])) == 32 and len(lock.get("bootstrap", [])) == 2,
            "lock does not contain frozen 32+2 closure")
    wheels = {}
    for row in lock["wheels"] + lock["bootstrap"]:
        name = normalized_name(row["name"])
        require(name not in wheels, "lock repeats distribution")
        wheels[name] = row
    expected = {name: row["version"] for name, row in wheels.items()}
    require(report["distributions"] == expected, "report distributions differ from lock")
    for row in report["files"]:
        origin = row["origin"]
        require(origin["wheel_sha256"] == wheels[origin["distribution"]]["sha256"],
                "installed provenance does not bind frozen wheel")
    imports = [name for name in lock["imports"] if name not in AUTHOR_IMPORTS]
    require(len(imports) == 34 and len(set(imports)) == 34 and
            set(lock["imports"]) - set(imports) == AUTHOR_IMPORTS,
            "generic import roster differs from selected closure")
    return expected, imports


def runtime_guard():
    """No bypass: fail before package reads/imports on a developer host."""
    require(sys.platform == "linux" and sys.implementation.name == "cpython" and
            sys.version.split()[0] == VERSION and os.uname().machine == "x86_64",
            "probe requires frozen Linux CPython ABI")
    require(os.getuid() == 65534 and os.geteuid() == 65534 and
            os.getgid() == 65534 and os.getegid() == 65534 and os.getpid() == 1,
            "probe requires owned container PID1 and UID/GID65534")
    require(sys.executable == PYTHON and sys.prefix == PREFIX and
            sys.base_prefix == PREFIX and sys.exec_prefix == PREFIX and
            sysconfig.get_path("purelib") == SITE and
            sysconfig.get_path("platlib") == SITE,
            "probe interpreter prefix is not fixed ABI")
    require(sys.flags.isolated == 1 and sys.flags.no_site == 1 and
            sys.flags.dont_write_bytecode == 1 and sys.flags.ignore_environment == 1,
            "probe must run with -I -S -B")
    require(stat.S_ISREG(Path("/.dockerenv").lstat().st_mode),
            "probe requires owned Docker container marker")
    require(not os.path.lexists("/author"), "author source path is present")
    require(Path(__file__) == CONTROL / "probe_generic.py", "unexpected probe path")
    allowed = {PREFIX + "/lib/python310.zip", PREFIX + "/lib/python3.10",
               PREFIX + "/lib/python3.10/lib-dynload"}
    require(all(p in allowed for p in sys.path), "pre-site import path is not isolated")


def pre_site_check(imports):
    roots = {name.split(".", 1)[0] for name in imports} | {"vi_rnn", "evaluation"}
    require(not any(name.split(".", 1)[0] in roots for name in sys.modules),
            "scientific/author package imported before explicit site.main")
    require("sitecustomize" not in sys.modules and "usercustomize" not in sys.modules,
            "startup customization already imported")
    for module in tuple(sys.modules.values()):
        origin = getattr(module, "__file__", None)
        if type(origin) is str:
            require(not origin.startswith(SITE + "/") and
                    not origin.startswith("/author/"), "package imported before release boundary")


def run_import_probe(expected, imports):
    """Only called inside admitted read-only UID65534 container, after hashing."""
    pre_site_check(imports)
    import site
    site.main()
    require(site.ENABLE_USER_SITE is False and "sitecustomize" not in sys.modules
            and "usercustomize" not in sys.modules,
            "site startup enabled user packages or customizations")
    allowed = {PREFIX + "/lib/python310.zip", PREFIX + "/lib/python3.10",
               PREFIX + "/lib/python3.10/lib-dynload", SITE}
    require(SITE in sys.path and all(p in allowed for p in sys.path),
            "post-site path escaped fixed prefix")
    import importlib
    import importlib.metadata
    found = {}
    for distribution in importlib.metadata.distributions():
        name = normalized_name(distribution.metadata["Name"])
        require(name not in found, "duplicate installed distribution")
        origin = Path(distribution.locate_file("")).resolve()
        require(origin == Path(SITE), "distribution discovered outside fixed site")
        found[name] = distribution.version
    require(found == expected, "installed distribution inventory differs from lock")
    modules = {}
    for name in imports:
        module = importlib.import_module(name)
        origin = getattr(module, "__file__", None)
        require(type(origin) is str and origin.startswith(SITE + "/") and
                str(Path(origin).resolve()) == origin,
                "generic import origin is outside verified site: " + name)
        require(stat.S_ISREG(Path(origin).lstat().st_mode),
                "generic import origin is not ordinary file")
        modules[name] = origin
    require(not any(name == "vi_rnn" or name.startswith("vi_rnn.") or
                    name == "evaluation" or name.startswith("evaluation.")
                    for name in sys.modules), "author package imported")
    return found, modules


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", required=True)
    parser.add_argument("--request-sha256", required=True)
    args = parser.parse_args(argv)
    runtime_guard()
    require(args.request == str(CONTROL / "REQUEST.json") and
            digest(args.request_sha256), "unexpected request path or digest")
    request, request_body = read_json(args.request, MAX_REQUEST)
    require(hashlib.sha256(request_body).hexdigest() == args.request_sha256,
            "request hash differs")
    closed(request, {"schema", "lease", "lock_sha256", "image_id", "install_report",
                     "source_files"}, "probe request")
    require(request["schema"] == "smc-image-probe-request-v1" and
            type(request["lease"]) is str and LEASE.fullmatch(request["lease"]) and
            request["lock_sha256"] == LOCK_SHA256 and
            type(request["image_id"]) is str and IMAGE.fullmatch(request["image_id"]),
            "probe request identity differs")
    closed(request["source_files"], {"probe_generic.py", "runtime.lock.json"},
           "source files")
    source_pin = request["source_files"]["probe_generic.py"]
    closed(source_pin, SOURCE_FIELDS, "probe source pin")
    require(integer(source_pin["bytes"], 1, 1024 * 1024) and digest(source_pin["sha256"]),
            "invalid probe source pin")
    count, sha, _ = regular_digest(CONTROL / "probe_generic.py", 1024 * 1024,
                                    source_pin["bytes"])
    require(sha == source_pin["sha256"] and count == source_pin["bytes"],
            "probe source pin differs")
    lock, lock_body = read_json(CONTROL / "runtime.lock.json", MAX_LOCK,
                                request["source_files"]["runtime.lock.json"])
    require(hashlib.sha256(lock_body).hexdigest() == LOCK_SHA256, "unfrozen runtime lock")
    report, report_body = read_json(CONTROL / "INSTALL.json", MAX_REPORT,
                                    request["install_report"])
    validate_report(report)
    require(report["lease"] == request["lease"], "install and probe leases differ")
    expected, imports = validate_lock_bindings(report, lock)
    pre_site_check(imports)
    verified_files = verify_files(report, Path("/"))
    distributions, modules = run_import_probe(expected, imports)
    result = {"schema": "smc-image-generic-probe-v1", "status": "PASS",
        "lease": request["lease"], "image_id": request["image_id"],
        "install_report_sha256": hashlib.sha256(report_body).hexdigest(),
        "python": VERSION, "uid": os.getuid(), "prefix": PREFIX,
        "distributions": distributions, "modules": modules,
        "verified_files": verified_files, "scientific_qualification": False,
        "scientific_runner_qualified": False, "model_execution": False}
    body = (json.dumps(result, sort_keys=True, indent=2) + "\n").encode()
    require(len(body) <= 1024 * 1024, "probe result exceeds bound")
    require(not OUTPUT.parent.is_symlink() and OUTPUT.parent.is_dir(),
            "output directory is not ordinary")
    fd = os.open(OUTPUT, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(body)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        # A partial output is never a PASS: caller must require clean exit and
        # complete closed-schema JSON. It is retained as failure evidence.
        raise
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print("generic probe refused: " + str(exc), file=sys.stderr)
        raise SystemExit(1)
