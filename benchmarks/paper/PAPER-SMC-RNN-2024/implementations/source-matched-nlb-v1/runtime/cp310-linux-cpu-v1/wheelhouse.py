"""Authenticate a complete offline wheel graph without importing its packages.

The caller authenticates the lock and packaging 24.2 before importing this module,
and binds the supplied marker environment and supported tags to its admitted
interpreter. This verifier establishes artifact/metadata consistency, not native
ABI compatibility, successful installation, importability, or scientific results.
Top-level orchestration fields are intentionally left to the caller.
"""

from __future__ import annotations

import base64
import csv
from email import policy
from email.parser import BytesParser
import hashlib
import io
import os
from pathlib import Path
import re
import stat
import struct
import zipfile

import packaging
from packaging.requirements import InvalidRequirement, Requirement
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.tags import parse_tag
from packaging.utils import canonicalize_name, parse_wheel_filename
from packaging.version import InvalidVersion, Version


MAX_WHEELS = 64
MAX_WHEEL_BYTES = 512 * 1024 * 1024
MAX_DECODED_BYTES = 1536 * 1024 * 1024
MAX_ENTRIES_PER_WHEEL = 50_000
MAX_METADATA_BYTES = 1024 * 1024
MAX_RECORD_BYTES = 16 * 1024 * 1024
MAX_CENTRAL_DIRECTORY_BYTES = 32 * 1024 * 1024
CHUNK_BYTES = 64 * 1024
ENVIRONMENT_FIELDS = frozenset({
    "implementation_name", "implementation_version", "os_name",
    "platform_machine", "platform_python_implementation", "platform_release",
    "platform_system", "platform_version", "python_full_version",
    "python_version", "sys_platform",
})
WHEEL_FIELDS = frozenset({
    "name", "version", "filename", "bytes", "sha256", "metadata_sha256",
    "requires_dist", "requires_python", "provides_extra",
})
NAME_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?\Z")
SHA_RE = re.compile(r"[0-9a-f]{64}\Z")
RECORD_HASH_RE = re.compile(r"(sha256|sha384|sha512)=([A-Za-z0-9_-]+)\Z")


class VerificationError(ValueError):
    """The selected wheel graph cannot be authenticated as declared."""


def _require(condition, message):
    if not condition:
        raise VerificationError(message)


def _strings(value, label, maximum=10_000):
    _require(isinstance(value, list) and len(value) <= maximum, label + ": expected bounded list")
    _require(all(isinstance(x, str) and x and "\x00" not in x for x in value),
             label + ": expected nonempty strings")
    return value


def _name(value, label):
    _require(isinstance(value, str) and NAME_RE.fullmatch(value) is not None,
             label + ": invalid distribution/extra name")
    return canonicalize_name(value)


def _environment(environment):
    _require(isinstance(environment, dict) and set(environment) == ENVIRONMENT_FIELDS,
             "marker environment must provide exactly all eleven explicit fields")
    _require(all(isinstance(v, str) and v and "\x00" not in v for v in environment.values()),
             "marker environment values must be nonempty strings")
    _require(re.fullmatch(r"[0-9]+\.[0-9]+", environment["python_version"]) is not None,
             "invalid short Python version")
    try:
        full = Version(environment["python_full_version"])
        implementation = Version(environment["implementation_version"])
    except InvalidVersion as exc:
        raise VerificationError("invalid explicit interpreter version") from exc
    _require(len(full.release) >= 3 and ".".join(map(str, full.release[:2])) == environment["python_version"],
             "inconsistent full/short Python version")
    if environment["implementation_name"] == "cpython":
        _require(environment["platform_python_implementation"] == "CPython" and implementation == full,
                 "inconsistent CPython identity")
    return dict(environment)


def _supported(tags):
    try:
        iterator = iter(tags)
    except TypeError as exc:
        raise VerificationError("supported tags must be an iterable") from exc
    result = set()
    for index, value in enumerate(iterator):
        _require(index < 10_000, "supported tag limit exceeded")
        try:
            expanded = parse_tag(str(value))
        except (TypeError, ValueError) as exc:
            raise VerificationError("invalid supported tag") from exc
        _require(len(expanded) == 1, "supported tags must be individual expanded tags")
        result.update(expanded)
    _require(result, "supported tags must not be empty")
    return result


def _rows(lock):
    _require(isinstance(lock, dict) and lock.get("schema") == "smc-cpu-wheelhouse-v1",
             "unknown wheelhouse schema")
    wheels = lock.get("wheels")
    _require(isinstance(wheels, list) and 0 < len(wheels) <= MAX_WHEELS,
             "wheel count must be between one and sixty-four")
    rows, filenames = {}, set()
    for row in wheels:
        _require(isinstance(row, dict) and set(row) == WHEEL_FIELDS, "invalid wheel manifest fields")
        name = _name(row["name"], "wheel name")
        _require(name == row["name"] and name not in rows, "noncanonical or duplicate wheel name")
        _require(isinstance(row["version"], str), "wheel version must be a string")
        try:
            version = Version(row["version"])
        except InvalidVersion as exc:
            raise VerificationError("invalid wheel version") from exc
        filename = row["filename"]
        _require(isinstance(filename, str) and filename.endswith(".whl")
                 and filename.isascii() and not any(c in filename for c in "/\\:\x00")
                 and filename not in filenames, "unsafe or duplicate wheel filename")
        try:
            file_name, file_version, _, file_tags = parse_wheel_filename(filename)
        except (ValueError, TypeError) as exc:
            raise VerificationError("invalid wheel filename") from exc
        _require(file_name == name and file_version == version, "filename distribution/version mismatch")
        _require(type(row["bytes"]) is int and 0 < row["bytes"] <= MAX_WHEEL_BYTES,
                 "invalid wheel byte count")
        for field in ("sha256", "metadata_sha256"):
            _require(isinstance(row[field], str) and SHA_RE.fullmatch(row[field]) is not None,
                     "invalid " + field)
        _strings(row["requires_dist"], "Requires-Dist")
        _strings(row["provides_extra"], "Provides-Extra")
        _require(row["requires_python"] is None or isinstance(row["requires_python"], str),
                 "invalid Requires-Python")
        rows[name] = (row, version, file_tags)
        filenames.add(filename)
    return rows


def _headers(data, label):
    message = BytesParser(policy=policy.default).parsebytes(data)
    _require(not message.defects, label + ": malformed metadata headers")
    return message


def _one(message, key, label, optional=False):
    values = message.get_all(key, [])
    _require(len(values) <= 1 if optional else len(values) == 1,
             label + ": missing or duplicate " + key)
    return str(values[0]) if values else None


def _archive_name(info):
    name = info.filename
    _require(name and "\x00" not in name and "\\" not in name and ":" not in name,
             "unsafe ZIP member name")
    parts = name[:-1].split("/") if name.endswith("/") else name.split("/")
    _require(parts and all(part not in ("", ".", "..") for part in parts),
             "absolute, empty or traversal ZIP component")
    _require(info.orig_filename == info.filename, "truncated ZIP member name")
    _require(not (info.flag_bits & 1), "encrypted ZIP member")
    _require(info.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
             "unsupported ZIP compression")
    kind = stat.S_IFMT(info.external_attr >> 16)
    allowed = (0, stat.S_IFDIR) if info.is_dir() else (0, stat.S_IFREG)
    _require(kind in allowed, "nonregular ZIP member")
    if info.is_dir():
        _require(info.file_size == 0, "directory ZIP member has payload")


def _read_member(archive, info, bound, algorithm=None, retain=False):
    _require(0 <= info.file_size <= bound, "ZIP member decoded-size limit exceeded")
    digest = hashlib.new(algorithm) if algorithm else None
    chunks = [] if retain else None
    total = 0
    with archive.open(info) as stream:
        while True:
            chunk = stream.read(min(CHUNK_BYTES, bound - total + 1))
            if not chunk:
                break
            total += len(chunk)
            _require(total <= bound and total <= info.file_size, "ZIP member expanded beyond its bound")
            if digest is not None:
                digest.update(chunk)
            if retain:
                chunks.append(chunk)
    _require(total == info.file_size, "ZIP member size mismatch")
    return total, digest.digest() if digest else None, b"".join(chunks) if retain else None


def _record(data, members, record_name):
    try:
        reader = csv.reader(io.StringIO(data.decode("utf-8"), newline=""), strict=True)
        result = {}
        for index, values in enumerate(reader):
            _require(index < MAX_ENTRIES_PER_WHEEL and len(values) == 3, "invalid RECORD row")
            name, hash_text, size_text = values
            _require(name in members and name not in result, "unknown or duplicate RECORD member")
            if name == record_name:
                _require(hash_text == "" and size_text == "", "RECORD self row must have empty hash and size")
                result[name] = None
                continue
            match = RECORD_HASH_RE.fullmatch(hash_text)
            _require(match is not None, "missing or weak RECORD hash")
            _require(size_text.isascii() and size_text.isdigit() and str(int(size_text)) == size_text,
                     "invalid RECORD size")
            algorithm, encoded = match.groups()
            decoded = base64.b64decode(encoded + "=" * (-len(encoded) % 4), altchars=b"-_", validate=True)
            _require(len(decoded) == hashlib.new(algorithm).digest_size
                     and base64.urlsafe_b64encode(decoded).rstrip(b"=").decode("ascii") == encoded,
                     "noncanonical RECORD digest")
            result[name] = (algorithm, decoded, int(size_text))
    except (UnicodeError, csv.Error, ValueError) as exc:
        if isinstance(exc, VerificationError):
            raise
        raise VerificationError("malformed RECORD") from exc
    _require(set(result) == set(members), "RECORD does not cover exactly every file")
    return result


def _zip_preflight(artifact):
    """Bound entry allocation before ZipFile reads its central directory.

    This profile admits ordinary single-disk ZIP wheels. ZIP64 directory records
    are unnecessary for its 512 MiB/50,000-entry bounds and are rejected explicitly.
    """
    size = os.fstat(artifact.fileno()).st_size
    tail_start = max(0, size - 65_557)
    artifact.seek(tail_start)
    tail = artifact.read(65_558)
    position = tail.rfind(b"PK\x05\x06")
    _require(position >= 0 and len(tail) - position >= 22, "missing bounded ZIP end record")
    _, disk, directory_disk, disk_entries, entries, directory_size, directory_offset, comment_size = (
        struct.unpack("<4s4H2LH", tail[position:position + 22])
    )
    _require(position + 22 + comment_size == len(tail), "invalid ZIP comment/end boundary")
    _require(disk == directory_disk == 0 and disk_entries == entries, "multidisk ZIP is not admitted")
    _require(entries != 0xFFFF and directory_size != 0xFFFFFFFF and directory_offset != 0xFFFFFFFF,
             "ZIP64 directory is not admitted by this bounded profile")
    _require(0 < entries <= MAX_ENTRIES_PER_WHEEL, "ZIP entry count exceeded before allocation")
    _require(0 < directory_size <= MAX_CENTRAL_DIRECTORY_BYTES,
             "ZIP central-directory allocation limit exceeded")
    _require(directory_offset + directory_size == tail_start + position,
             "ZIP central-directory boundary mismatch")
    artifact.seek(0)
    return entries


def _wheel(artifact, row, version, file_tags, supported_tags, remaining_decoded):
    expected_entries = _zip_preflight(artifact)
    with zipfile.ZipFile(artifact) as archive:
        entries = archive.infolist()
        _require(len(entries) == expected_entries, "ZIP directory entry count mismatch")
        names, members, roots = set(), {}, set()
        total = 0
        for info in entries:
            _archive_name(info)
            _require(info.filename not in names, "duplicate ZIP entry")
            names.add(info.filename)
            total += info.file_size
            _require(total <= remaining_decoded, "aggregate wheel decoded-size limit exceeded")
            top = info.filename.split("/", 1)[0]
            if top.endswith(".dist-info"):
                roots.add(top)
            if not info.is_dir():
                members[info.filename] = info
        for name in names:
            parts = name.rstrip("/").split("/")
            _require(not any("/".join(parts[:index]) in members for index in range(1, len(parts))),
                     "ZIP file collides with a directory ancestor")
        _require(len(roots) == 1, "wheel must have exactly one top-level dist-info directory")
        dist_info = next(iter(roots))
        try:
            directory_name, directory_version = dist_info[:-10].rsplit("-", 1)
            directory_version = Version(directory_version)
        except (ValueError, InvalidVersion) as exc:
            raise VerificationError("invalid dist-info identity") from exc
        _require(_name(directory_name, "dist-info name") == row["name"] and directory_version == version,
                 "dist-info identity mismatch")
        metadata_name, wheel_name, record_name = (dist_info + "/" + s for s in ("METADATA", "WHEEL", "RECORD"))
        _require(all(name in members for name in (metadata_name, wheel_name, record_name)),
                 "missing METADATA, WHEEL or RECORD")
        _, _, record_data = _read_member(archive, members[record_name], MAX_RECORD_BYTES, retain=True)
        records = _record(record_data, members, record_name)
        retained = {}
        for name, info in members.items():
            if name == record_name:
                continue
            algorithm, expected_digest, expected_size = records[name]
            _require(expected_size == info.file_size, "RECORD size differs from ZIP member")
            keep = name in (metadata_name, wheel_name)
            bound = MAX_METADATA_BYTES if keep else remaining_decoded
            size, actual_digest, content = _read_member(archive, info, bound, algorithm, keep)
            _require(size == expected_size and actual_digest == expected_digest, "RECORD payload mismatch")
            if keep:
                retained[name] = content
        metadata_data = retained[metadata_name]
        _require(hashlib.sha256(metadata_data).hexdigest() == row["metadata_sha256"],
                 "embedded METADATA differs from locked sidecar/range bytes")
        metadata = _headers(metadata_data, "METADATA")
        _require(_name(_one(metadata, "Name", "METADATA"), "METADATA name") == row["name"]
                 and _one(metadata, "Version", "METADATA") == row["version"],
                 "METADATA identity differs from lock")
        _require(_one(metadata, "Requires-Python", "METADATA", optional=True) == row["requires_python"],
                 "Requires-Python differs from lock")
        _require([str(x) for x in metadata.get_all("Requires-Dist", [])] == row["requires_dist"],
                 "Requires-Dist differs from lock")
        _require([str(x) for x in metadata.get_all("Provides-Extra", [])] == row["provides_extra"],
                 "Provides-Extra differs from lock")
        wheel = _headers(retained[wheel_name], "WHEEL")
        _require(_one(wheel, "Wheel-Version", "WHEEL") == "1.0", "unsupported Wheel-Version")
        pure = _one(wheel, "Root-Is-Purelib", "WHEEL")
        _require(pure in ("true", "false"), "invalid Root-Is-Purelib")
        raw_tags = [str(x) for x in wheel.get_all("Tag", [])]
        _require(raw_tags and len(raw_tags) == len(set(raw_tags)), "missing or duplicate WHEEL tags")
        try:
            tags = set().union(*(parse_tag(tag) for tag in raw_tags))
        except (ValueError, TypeError) as exc:
            raise VerificationError("invalid WHEEL tag") from exc
        _require(tags == set(file_tags), "filename and embedded WHEEL tags differ")
        _require(bool(tags & supported_tags), "wheel has no admitted target tag")
        if pure == "true":
            _require(all(t.abi == "none" and t.platform == "any" for t in tags),
                     "purelib wheel has native tags")
        return len(entries), total


def _requirement(text):
    try:
        requirement = Requirement(text)
    except InvalidRequirement as exc:
        raise VerificationError("invalid dependency requirement") from exc
    _require(requirement.url is None, "direct URL dependencies are not admitted")
    return requirement


def _closure(lock, rows, environment):
    roots = _strings(lock.get("roots"), "roots", MAX_WHEELS)
    _require(roots, "at least one root is required")
    requirements, extras, selected, root_names = {}, {}, {}, set()
    for name, (row, _, _) in rows.items():
        requirements[name] = [_requirement(text) for text in row["requires_dist"]]
        values = [_name(extra, "extra") for extra in row["provides_extra"]]
        _require(len(values) == len(set(values)), "duplicate canonical Provides-Extra")
        extras[name] = set(values)
        try:
            python_spec = SpecifierSet(row["requires_python"] or "")
            compatible = python_spec.contains(environment["python_full_version"], prereleases=True)
        except (InvalidSpecifier, InvalidVersion) as exc:
            raise VerificationError("invalid Requires-Python specifier") from exc
        _require(compatible, "Requires-Python excludes admitted interpreter")
    for text in roots:
        requirement = _requirement(text)
        name = canonicalize_name(requirement.name)
        specifiers = list(requirement.specifier)
        _require(requirement.marker is None and len(specifiers) == 1
                 and specifiers[0].operator == "==" and "*" not in specifiers[0].version,
                 "roots must be unmarked exact == pins")
        _require(name in rows and name not in root_names, "missing or duplicate root")
        _require(Version(specifiers[0].version) == rows[name][1], "root version mismatch")
        requested = {canonicalize_name(x) for x in requirement.extras}
        _require(requested <= extras[name], "root requests undeclared extras")
        selected[name] = requested | {""}
        root_names.add(name)
    active = set()
    changed = True
    while changed:
        changed = False
        for parent, contexts in list(selected.items()):
            for index, requirement in enumerate(requirements[parent]):
                try:
                    enabled = requirement.marker is None or any(
                        requirement.marker.evaluate(environment={**environment, "extra": extra})
                        for extra in sorted(contexts)
                    )
                except (ValueError, KeyError) as exc:
                    raise VerificationError("dependency marker cannot be evaluated") from exc
                if not enabled:
                    continue
                active.add((parent, index))
                child = canonicalize_name(requirement.name)
                _require(child in rows, "active dependency missing from wheelhouse: " + child)
                _require(requirement.specifier.contains(rows[child][1], prereleases=True),
                         "active dependency version conflict: " + child)
                requested = {canonicalize_name(x) for x in requirement.extras}
                _require(requested <= extras[child], "dependency requests undeclared extras")
                previous = selected.get(child, set())
                updated = previous | requested | {""}
                if updated != previous:
                    selected[child] = updated
                    changed = True
    _require(set(selected) == set(rows), "wheelhouse includes packages unreachable from its roots")
    return len(active), sum(map(len, requirements.values())) - len(active)


def verify_wheelhouse(lock_dict, wheelhouse_path, marker_environment, supported_tags):
    """Return artifact/metadata counts, failing before any package installation.

    Paths are trusted stable operator inputs. Files are opened without following
    final-component symlinks where supported and read through the same descriptor
    for hashing and ZIP validation; this is not hostile-filesystem containment.
    """
    _require(packaging.__version__ == "24.2", "packaging 24.2 is required")
    environment = _environment(marker_environment)
    tags = _supported(supported_tags)
    rows = _rows(lock_dict)
    directory = Path(wheelhouse_path)
    try:
        _require(stat.S_ISDIR(directory.lstat().st_mode), "wheelhouse must be an ordinary directory")
    except OSError as exc:
        raise VerificationError("wheelhouse directory unavailable") from exc
    decoded = compressed = members = 0
    identities = set()
    for row, version, file_tags in rows.values():
        try:
            fd = os.open(directory / row["filename"], os.O_RDONLY
                         | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
            with os.fdopen(fd, "rb") as artifact:
                before = os.fstat(artifact.fileno())
                _require(stat.S_ISREG(before.st_mode) and before.st_size == row["bytes"],
                         "wheel must be a regular file with the exact locked size")
                identity = (before.st_dev, before.st_ino)
                _require(identity not in identities, "two wheel rows alias the same file")
                identities.add(identity)
                digest, count = hashlib.sha256(), 0
                while True:
                    chunk = artifact.read(min(CHUNK_BYTES, row["bytes"] - count + 1))
                    if not chunk:
                        break
                    count += len(chunk)
                    _require(count <= row["bytes"], "wheel grew beyond its locked size")
                    digest.update(chunk)
                _require(count == row["bytes"] and digest.hexdigest() == row["sha256"],
                         "whole-wheel SHA256 mismatch")
                artifact.seek(0)
                entries, expanded = _wheel(artifact, row, version, file_tags, tags,
                                           MAX_DECODED_BYTES - decoded)
                after = os.fstat(artifact.fileno())
                _require((before.st_size, before.st_mtime_ns, before.st_ctime_ns)
                         == (after.st_size, after.st_mtime_ns, after.st_ctime_ns),
                         "wheel changed during verification")
                compressed += count
                decoded += expanded
                members += entries
        except (OSError, zipfile.BadZipFile, RuntimeError, EOFError) as exc:
            raise VerificationError("wheel artifact cannot be verified: " + row["filename"]) from exc
    active, inactive = _closure(lock_dict, rows, environment)
    return {
        "schema": "smc-verified-wheelhouse-v1",
        "verified_wheels": len(rows),
        "compressed_bytes": compressed,
        "decoded_bytes": decoded,
        "zip_members": members,
        "active_requirements": active,
        "inactive_requirements": inactive,
        "reachable_packages": len(rows),
        "runtime_qualified": False,
        "scientific_qualification": False,
    }
