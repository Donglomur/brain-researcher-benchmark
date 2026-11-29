"""Generated wheel fixtures; no scientific payload, install, or network access."""

import base64
import copy
import csv
import hashlib
import io
from pathlib import Path
import stat
import struct
import tempfile
import unittest
from unittest.mock import patch
import warnings
import zipfile

import wheelhouse


ENVIRONMENT = {
    "implementation_name": "cpython", "implementation_version": "3.10.22",
    "os_name": "posix", "platform_machine": "x86_64",
    "platform_python_implementation": "CPython", "platform_release": "fixture-release",
    "platform_system": "Linux", "platform_version": "fixture-version",
    "python_full_version": "3.10.22", "python_version": "3.10", "sys_platform": "linux",
}
TAGS = {"py3-none-any", "cp310-cp310-manylinux_2_17_x86_64"}


class WheelhouseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = Path(__file__).resolve().parents[1] / "test-work"
        cls.work.mkdir(exist_ok=True)

    @classmethod
    def tearDownClass(cls):
        cls.work.rmdir()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="wheelhouse-", dir=self.work)
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)

    def build(self, name="alpha", version="1.0", requirements=(), extras=(),
              python=">=3.10", tag="py3-none-any", internal_tag=None,
              payloads=None, record_transform=None, metadata_extra=b""):
        dist = name.replace("-", "_") + "-" + version + ".dist-info"
        filename = name.replace("-", "_") + "-" + version + "-" + tag + ".whl"
        metadata = ("Metadata-Version: 2.1\nName: " + name + "\nVersion: " + version + "\n"
                    + ("Requires-Python: " + python + "\n" if python else "")
                    + "".join("Requires-Dist: " + r + "\n" for r in requirements)
                    + "".join("Provides-Extra: " + x + "\n" for x in extras)).encode()
        metadata += metadata_extra + b"\n"
        embedded_tag = internal_tag or tag
        pure = "true" if embedded_tag.endswith("-none-any") else "false"
        wheel = ("Wheel-Version: 1.0\nRoot-Is-Purelib: " + pure + "\nTag: " + embedded_tag + "\n\n").encode()
        entries = [(name.replace("-", "_") + "/__init__.py", b"# generated fixture only\n")]
        entries += [(dist + "/METADATA", metadata), (dist + "/WHEEL", wheel)]
        entries += list(payloads or [])
        rows = []
        for key, value in entries:
            member = key.filename if isinstance(key, zipfile.ZipInfo) else key
            if member.endswith("/"):
                continue
            digest = base64.urlsafe_b64encode(hashlib.sha256(value).digest()).rstrip(b"=").decode()
            rows.append([member, "sha256=" + digest, str(len(value))])
        rows.append([dist + "/RECORD", "", ""])
        if record_transform:
            rows = record_transform(rows)
        output = io.StringIO(newline="")
        csv.writer(output, lineterminator="\n").writerows(rows)
        entries.append((dist + "/RECORD", output.getvalue().encode()))
        target = self.path / filename
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                for key, value in entries:
                    archive.writestr(key, value)
        body = target.read_bytes()
        return {
            "name": name, "version": version, "filename": filename, "bytes": len(body),
            "sha256": hashlib.sha256(body).hexdigest(),
            "metadata_sha256": hashlib.sha256(metadata).hexdigest(),
            "requires_dist": list(requirements), "requires_python": python,
            "provides_extra": list(extras),
        }

    @staticmethod
    def lock(*rows, roots=None):
        return {"schema": "smc-cpu-wheelhouse-v1", "roots": roots or ["alpha==1.0"], "wheels": list(rows)}

    def verify(self, lock, environment=None, tags=None):
        return wheelhouse.verify_wheelhouse(lock, self.path,
                                           ENVIRONMENT if environment is None else environment,
                                           TAGS if tags is None else tags)

    def reject(self, lock, message, **kwargs):
        with self.assertRaisesRegex(wheelhouse.VerificationError, message):
            self.verify(lock, **kwargs)

    def test_valid_graph_is_artifact_only_even_with_orchestration_fields(self):
        alpha = self.build(requirements=["beta>=2", "absent; python_version < '3.9'"])
        beta = self.build("beta", "2.0")
        lock = self.lock(alpha, beta)
        lock["qualification"] = {"runtime_qualified": True}
        result = self.verify(lock)
        self.assertEqual(result["verified_wheels"], 2)
        self.assertEqual(result["active_requirements"], 1)
        self.assertEqual(result["inactive_requirements"], 1)
        self.assertFalse(result["runtime_qualified"])
        self.assertFalse(result["scientific_qualification"])

    def test_requires_python_checks_full_admitted_patch(self):
        self.reject(self.lock(self.build(python=">=3.10.23")), "Requires-Python excludes")

    def test_missing_target_field_never_falls_back_to_host(self):
        environment = dict(ENVIRONMENT)
        del environment["python_full_version"]
        self.reject(self.lock(self.build()), "exactly all eleven", environment=environment)

    def test_full_and_short_python_versions_must_agree(self):
        environment = {**ENVIRONMENT, "python_full_version": "3.11.0"}
        self.reject(self.lock(self.build()), "inconsistent full/short", environment=environment)

    def test_wrong_target_wheel_tag_is_rejected(self):
        self.reject(self.lock(self.build(tag="cp311-cp311-manylinux_2_17_x86_64")), "no admitted target tag")

    def test_filename_and_embedded_tags_must_agree(self):
        self.reject(self.lock(self.build(internal_tag="cp310-cp310-manylinux_2_17_x86_64")), "tags differ")

    def test_whole_wheel_hash_checked_before_archive_claims(self):
        row = self.build()
        row["sha256"] = "0" * 64
        self.reject(self.lock(row), "whole-wheel SHA256 mismatch")

    def test_sidecar_digest_does_not_substitute_for_embedded_metadata(self):
        row = self.build()
        row["metadata_sha256"] = "0" * 64
        self.reject(self.lock(row), "embedded METADATA differs")

    def test_requirement_ledger_cannot_hide_an_embedded_dependency(self):
        row = self.build(requirements=["beta>=2"])
        row["requires_dist"] = []
        self.reject(self.lock(row), "Requires-Dist differs")

    def test_record_catches_payload_tampering_even_with_new_whole_hash(self):
        def corrupt(rows):
            rows[0][1] = "sha256=" + "A" * 43
            return rows
        self.reject(self.lock(self.build(record_transform=corrupt)), "RECORD payload mismatch")

    def test_record_must_cover_every_payload(self):
        self.reject(self.lock(self.build(record_transform=lambda rows: rows[1:])), "cover exactly every file")

    def test_record_rejects_duplicate_rows(self):
        self.reject(self.lock(self.build(record_transform=lambda rows: rows + [rows[0]])), "duplicate RECORD")

    def test_record_rejects_weak_hash(self):
        def weak(rows):
            rows[0][1] = "md5=AAAA"
            return rows
        self.reject(self.lock(self.build(record_transform=weak)), "weak RECORD hash")

    def test_archive_path_cannot_escape_wheel(self):
        self.reject(self.lock(self.build(payloads=[("../escape.py", b"not executed")])), "traversal")

    def test_duplicate_archive_members_rejected(self):
        self.reject(self.lock(self.build(payloads=[("alpha/__init__.py", b"second")])), "duplicate ZIP")

    def test_archive_file_cannot_be_another_members_directory(self):
        self.reject(self.lock(self.build(payloads=[("alpha", b"blocked directory")])), "directory ancestor")

    def test_entry_allocation_is_bounded_before_zipfile_construction(self):
        row = self.build()
        path = self.path / row["filename"]
        body = bytearray(path.read_bytes())
        end = body.rfind(b"PK\x05\x06")
        struct.pack_into("<HH", body, end + 8, 50_001, 50_001)
        path.write_bytes(body)
        row["sha256"] = hashlib.sha256(body).hexdigest()
        with patch.object(wheelhouse.zipfile, "ZipFile", side_effect=AssertionError("must not allocate")):
            self.reject(self.lock(row), "entry count exceeded before allocation")

    def test_archive_symlink_rejected(self):
        entry = zipfile.ZipInfo("alpha/link")
        entry.create_system = 3
        entry.external_attr = (stat.S_IFLNK | 0o777) << 16
        self.reject(self.lock(self.build(payloads=[(entry, b"../outside")])), "nonregular ZIP")

    def test_filesystem_symlink_rejected(self):
        row = self.build()
        path = self.path / row["filename"]
        renamed = path.with_suffix(".original")
        path.rename(renamed)
        path.symlink_to(renamed.name)
        self.reject(self.lock(row), "cannot be verified")

    def test_fifo_is_rejected_without_blocking_open(self):
        import os
        row = self.build()
        path = self.path / row["filename"]
        path.unlink()
        os.mkfifo(path)
        self.reject(self.lock(row), "regular file")

    def test_vendored_dist_info_does_not_count_as_top_level_identity(self):
        row = self.build(payloads=[("alpha/vendor/example-9.0.dist-info/METADATA", b"Name: example\nVersion: 9.0\n")])
        self.assertEqual(self.verify(self.lock(row))["verified_wheels"], 1)

    def test_second_top_level_dist_info_rejected(self):
        row = self.build(payloads=[("example-9.0.dist-info/METADATA", b"Name: example\nVersion: 9.0\n")])
        self.reject(self.lock(row), "exactly one top-level")

    def test_aggregate_expansion_and_entry_limits_enforced(self):
        lock = self.lock(self.build())
        with patch.object(wheelhouse, "MAX_DECODED_BYTES", 4):
            self.reject(lock, "decoded-size limit")
        with patch.object(wheelhouse, "MAX_ENTRIES_PER_WHEEL", 2):
            self.reject(lock, "ZIP entry count")

    def test_missing_active_dependency_rejected(self):
        self.reject(self.lock(self.build(requirements=["beta>=2"])), "dependency missing.*beta")

    def test_nlb_style_pandas_constraint_cannot_be_overridden(self):
        alpha = self.build(requirements=["pandas<=1.3.4,>=1.0.0"])
        pandas = self.build("pandas", "1.5.3")
        self.reject(self.lock(alpha, pandas), "version conflict.*pandas")

    def test_unreachable_wheel_rejected(self):
        self.reject(self.lock(self.build(), self.build("unneeded", "2.0")), "unreachable")

    def test_extras_propagate_until_fixed_point(self):
        alpha = self.build(requirements=["beta[speed]>=2"])
        beta = self.build("beta", "2.0", requirements=["gamma==3.0; extra == 'speed'"], extras=["speed"])
        gamma = self.build("gamma", "3.0")
        result = self.verify(self.lock(alpha, beta, gamma))
        self.assertEqual(result["active_requirements"], 2)
        self.assertEqual(result["reachable_packages"], 3)

    def test_extra_is_parent_specific(self):
        alpha = self.build(requirements=["beta>=2"], extras=["speed"])
        beta = self.build("beta", "2.0", requirements=["missing; extra == 'speed'"], extras=["speed"])
        result = self.verify(self.lock(alpha, beta, roots=["alpha[speed]==1.0"]))
        self.assertEqual(result["inactive_requirements"], 1)

    def test_undeclared_extra_rejected(self):
        alpha = self.build(requirements=["beta[unknown]>=2"])
        self.reject(self.lock(alpha, self.build("beta", "2.0")), "undeclared extras")

    def test_direct_url_requirement_rejected_even_if_inactive(self):
        row = self.build(requirements=["beta @ https://example.invalid/beta.whl ; python_version < '3.9'"])
        self.reject(self.lock(row), "direct URL")

    def test_root_cannot_be_unpinned_or_duplicated(self):
        row = self.build()
        self.reject(self.lock(row, roots=["alpha>=1.0"]), "exact == pins")
        self.reject(self.lock(row, roots=["alpha==1.0", "alpha==1.0"]), "duplicate root")

    def test_root_does_not_silently_substitute_a_local_build(self):
        self.reject(self.lock(self.build(version="1.0+local")), "root version mismatch")

    def test_duplicate_manifest_identity_rejected(self):
        row = self.build()
        self.reject(self.lock(row, copy.deepcopy(row)), "duplicate wheel name")

    def test_duplicate_metadata_identity_header_rejected(self):
        row = self.build(metadata_extra=b"Name: other\n")
        self.reject(self.lock(row), "duplicate Name")

    def test_unpinned_packaging_version_rejected(self):
        with patch.object(wheelhouse.packaging, "__version__", "25.0"):
            self.reject(self.lock(self.build()), "packaging 24.2")


if __name__ == "__main__":
    unittest.main(verbosity=2)
