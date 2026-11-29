"""Offline controls for acquisition and actual-container admission boundaries."""
import copy
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

SPEC = importlib.util.spec_from_file_location("qualify_runtime", Path(__file__).with_name("qualify_runtime.py"))
runtime = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runtime)


class Response(io.BytesIO):
    def __init__(self, body, url, status=200, headers=None):
        super().__init__(body)
        self.url = url
        self.status = status
        self.headers = headers or {}

    def geturl(self):
        return self.url


class AcquisitionControls(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.row = {"url": "https://files.pythonhosted.org/packages/example.whl", "bytes": 3,
                    "sha256": hashlib.sha256(b"abc").hexdigest()}

    def acquire(self, body=b"abc", **kwargs):
        self.ledger = []
        response = Response(body, kwargs.pop("url", self.row["url"]), **kwargs)
        self.opener = mock.Mock()
        self.opener.open.return_value = response
        runtime.acquire_one(self.row, self.root / "payload.whl", self.ledger, time.monotonic() + 10, self.opener)

    def test_exact_body_is_authenticated_once(self):
        self.acquire()
        self.assertEqual((self.root / "payload.whl").read_bytes(), b"abc")
        self.assertEqual(len(self.ledger), 1)
        self.assertTrue(self.ledger[0]["verified"])
        self.opener.open.assert_called_once()

    def test_same_length_changed_body_is_rejected_and_failure_retained(self):
        with self.assertRaisesRegex(ValueError, "authentication"):
            self.acquire(b"abd")
        self.assertFalse(self.ledger[0]["verified"])
        self.assertEqual((self.root / "payload.whl").read_bytes(), b"abd")
        self.opener.open.assert_called_once()

    def test_oversized_body_stops_without_retry(self):
        with self.assertRaisesRegex(ValueError, "declared size"):
            self.acquire(b"abcd")
        self.assertEqual(self.ledger[0]["body_bytes"], 4)
        self.assertFalse(self.ledger[0]["verified"])
        self.opener.open.assert_called_once()

    def test_short_body_fails(self):
        with self.assertRaisesRegex(ValueError, "authentication"):
            self.acquire(b"ab")

    def test_ignored_identity_encoding_fails(self):
        with self.assertRaisesRegex(ValueError, "encoded"):
            self.acquire(headers={"Content-Encoding": "gzip"})

    def test_redirected_body_is_not_admitted(self):
        with self.assertRaisesRegex(ValueError, "redirect"):
            self.acquire(url="https://example.org/replaced.whl")

    def test_changed_length_header_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "length declaration"):
            self.acquire(headers={"Content-Length": "4"})

    def test_unselected_origin_fails_before_request(self):
        self.row["url"] = "https://example.org/example.whl"
        opener = mock.Mock()
        with self.assertRaisesRegex(ValueError, "origin"):
            runtime.acquire_one(self.row, self.root / "out", [], time.monotonic() + 10, opener)
        opener.open.assert_not_called()

    def test_expired_deadline_fails_before_request(self):
        opener = mock.Mock()
        with self.assertRaisesRegex(ValueError, "deadline"):
            runtime.acquire_one(self.row, self.root / "out", [], time.monotonic() - 1, opener)
        opener.open.assert_not_called()


class AdmissionControls(unittest.TestCase):
    def test_complete_payload_quote_includes_sources_bootstrap_and_unique_tools(self):
        lock = runtime.load_lock(Path(__file__).parent)
        rows = runtime.artifact_rows(lock)
        source_rows = [r for r in lock["author_sources"] if r["bytes"]]
        self.assertEqual(len(rows + source_rows), 44)
        self.assertEqual(sum(r["bytes"] for r in rows + source_rows), 294665591)
        self.assertEqual(sum(r["bytes"] for r in rows + source_rows) + lock["target"]["layer_bytes"], 344016188)
        self.assertEqual(runtime.disk_reservation_bytes(lock), 947995964)
        self.assertEqual(sum(r["filename"] == "packaging-24.2-py3-none-any.whl" for r in rows), 1)
        self.assertEqual((Path(__file__).parent / "requirements.lock").read_text(), runtime.requirements(lock["wheels"]))

    def test_duplicate_artifact_role_cannot_replace_hash(self):
        lock = runtime.load_lock(Path(__file__).parent)
        lock["bootstrap"][1]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "conflicting duplicate"):
            runtime.artifact_rows(lock)

    def test_lock_tampering_stops_before_any_acquisition(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "runtime.lock.json"
            path.write_text('{"schema":"smc-cpu-wheelhouse-v1"}\n')
            with self.assertRaisesRegex(ValueError, "frozen runtime lock"):
                runtime.load_lock(Path(tmp))

    def test_traversal_and_absolute_source_paths_rejected(self):
        for bad in ("../source.py", "/source.py", "source//one.py", "source/./one.py", "source\\one.py"):
            with self.subTest(path=bad), self.assertRaises(ValueError):
                runtime.safe_relative(bad)

    def test_duplicate_json_keys_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate JSON"):
            runtime.json_bytes(b'{"bytes":4,"bytes":3}')

    @staticmethod
    def config():
        return {"Image": "sha256:test", "Config": {"User": "65534:65534"}, "HostConfig": {
            "NetworkMode": "none", "ReadonlyRootfs": True, "Memory": 300, "MemorySwap": 300,
            "PidsLimit": 128, "NanoCpus": 2000000000, "CapDrop": ["ALL"],
            "SecurityOpt": ["no-new-privileges"], "Tmpfs": {"/work": "rw,nosuid,nodev,size=200,mode=1777"}}}

    def test_captured_network_and_resource_boundary_required(self):
        runtime.check_container(self.config(), "sha256:test", 300, 200)
        for field, value in (("NetworkMode", "bridge"), ("ReadonlyRootfs", False), ("MemorySwap", -1),
                             ("PidsLimit", 0), ("NanoCpus", 0), ("CapDrop", []), ("SecurityOpt", [])):
            changed = self.config(); changed["HostConfig"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                runtime.check_container(changed, "sha256:test", 300, 200)

    def test_image_or_user_substitution_rejected(self):
        for change in ("image", "user"):
            config = self.config()
            if change == "image": config["Image"] = "sha256:other"
            else: config["Config"]["User"] = "0:0"
            with self.subTest(change=change), self.assertRaises(ValueError):
                runtime.check_container(config, "sha256:test", 300, 200)

    def test_extra_tmpfs_is_not_admitted(self):
        config = self.config(); config["HostConfig"]["Tmpfs"]["/extra"] = "size=99999999"
        with self.assertRaisesRegex(ValueError, "unexpected temporary mount"):
            runtime.check_container(config, "sha256:test", 300, 200)


    def test_runtime_exec_requires_explicit_mount_and_preserves_admission_bounds(self):
        config = self.config()
        config["HostConfig"]["Tmpfs"]["/work"] = "rw,exec,nosuid,nodev,size=200,mode=1777"
        runtime.check_container(config, "sha256:test", 300, 200, native_imports=True)
        # Runtime exec is not an option for the existing builder admission.
        with self.assertRaisesRegex(ValueError, "work bound"):
            runtime.check_container(config, "sha256:test", 300, 200)
        for options in ("rw,nosuid,nodev,size=200,mode=1777",
                        "rw,noexec,nosuid,nodev,size=200,mode=1777",
                        "rw,exec,nodev,size=200,mode=1777",
                        "rw,exec,nosuid,size=200,mode=1777",
                        "rw,exec,nosuid,nodev,size=201,mode=1777"):
            changed = copy.deepcopy(config); changed["HostConfig"]["Tmpfs"]["/work"] = options
            with self.subTest(options=options), self.assertRaisesRegex(ValueError, "work bound"):
                runtime.check_container(changed, "sha256:test", 300, 200, native_imports=True)
        for field, value in (("NetworkMode", "bridge"), ("ReadonlyRootfs", False), ("Memory", 301),
                             ("MemorySwap", -1), ("PidsLimit", 0), ("NanoCpus", 0),
                             ("CapDrop", []), ("SecurityOpt", []),
                             ("Tmpfs", {"/work": "rw,exec,nosuid,nodev,size=200,mode=1777", "/extra": "size=1"})):
            changed = copy.deepcopy(config); changed["HostConfig"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                runtime.check_container(changed, "sha256:test", 300, 200, native_imports=True)
        for field in ("image", "user"):
            changed = copy.deepcopy(config)
            if field == "image": changed["Image"] = "sha256:other"
            else: changed["Config"]["User"] = "0:0"
            with self.subTest(field=field), self.assertRaises(ValueError):
                runtime.check_container(changed, "sha256:test", 300, 200, native_imports=True)


class LifecycleControls(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.stage = Path(self.directory.name)
        self.lease = "a" * 32
        self.name = "neuro-smc-build-" + self.lease
        self.container = {"Name": "/" + self.name, "Id": "b" * 64,
                          "Config": {"Labels": {"org.neurobench.smc.lease": self.lease}}}

    def test_create_client_failure_still_removes_only_its_labeled_container(self):
        lock = runtime.load_lock(Path(__file__).parent)
        def command(arguments, *args, **kwargs):
            if arguments[1] == "create":
                raise TimeoutError("generated create-client failure")
            return {"exit_code": 0}
        with mock.patch.object(runtime.uuid, "uuid4", return_value=mock.Mock(hex=self.lease)), \
             mock.patch.object(runtime, "run_logged", side_effect=command) as commands, \
             mock.patch.object(runtime, "inspect_for_cleanup", side_effect=[self.container, None]):
            with self.assertRaisesRegex(TimeoutError, "create-client failure"):
                runtime.isolated_container(lock, self.stage, self.stage, self.stage, "build", self.stage / "output", [], [], 10)
        self.assertEqual(commands.call_args_list[-1].args[0], ["docker", "rm", "--force", "b" * 64])
        self.assertTrue((self.stage / "build-intent.json").is_file())

    def test_missing_owned_container_needs_no_removal(self):
        with mock.patch.object(runtime, "inspect_for_cleanup", return_value=None), \
             mock.patch.object(runtime, "run_logged") as commands:
            result = runtime.cleanup_owned_container(self.name, self.lease, self.stage, "build")
        self.assertTrue(result["owned_container_absent_verified"])
        commands.assert_not_called()

    def test_mismatched_lease_is_preserved(self):
        self.container["Config"]["Labels"]["org.neurobench.smc.lease"] = "different"
        with mock.patch.object(runtime, "inspect_for_cleanup", return_value=self.container), \
             mock.patch.object(runtime, "run_logged") as commands:
            with self.assertRaisesRegex(ValueError, "lease mismatch"):
                runtime.cleanup_owned_container(self.name, self.lease, self.stage, "build")
        commands.assert_not_called()

    def test_daemon_failure_is_not_relabelled_absence(self):
        log = self.stage / "inspect.log"
        log.write_text("Cannot connect to the Docker daemon\n")
        with mock.patch.object(runtime, "run_logged", return_value={"exit_code": 1}):
            with self.assertRaisesRegex(ValueError, "state ambiguous"):
                runtime.inspect_for_cleanup(self.name, log)


    def test_runtime_create_and_inspect_require_exec_while_builder_stays_unchanged(self):
        lock = runtime.load_lock(Path(__file__).parent)
        for phase, omit_inspected_exec in (("build", False), ("runtime", False), ("runtime", True)):
            with self.subTest(phase=phase, omit_inspected_exec=omit_inspected_exec):
                stage = self.stage / (phase + ("-missing-exec" if omit_inspected_exec else "-valid"))
                stage.mkdir(); output = stage / "output"
                memory = 268435456 if phase == "build" else lock["limits"]["container_memory_bytes"]
                work_bytes = 67108864 if phase == "build" else lock["limits"]["work_tmpfs_bytes"]
                expected_options = ("rw," + ("exec," if phase == "runtime" else "")
                                    + "nosuid,nodev,size=" + str(work_bytes) + ",mode=1777")
                config = AdmissionControls.config()
                config["Image"] = "sha256:" + lock["target"]["config_sha256"]
                config["HostConfig"].update(Memory=memory, MemorySwap=memory,
                    Tmpfs={"/work": expected_options.replace("exec,", "") if omit_inspected_exec else expected_options})
                config["Mounts"] = [{"Type": "bind", "Source": str(source), "Destination": target, "RW": writable}
                    for source, target, writable in ((stage, "/harness", False), (stage, "/builder", False),
                                                     (output, "/output", True))]
                name = "neuro-smc-" + phase + "-" + self.lease
                owned = copy.deepcopy(self.container); owned["Name"] = "/" + name
                with mock.patch.object(runtime.uuid, "uuid4", return_value=mock.Mock(hex=self.lease)), \
                     mock.patch.object(runtime, "run_logged", return_value={"exit_code": 0}) as commands, \
                     mock.patch.object(runtime, "docker_json", side_effect=[[config],
                         [{"State": {"Running": False, "ExitCode": 0}}]]) as inspections, \
                     mock.patch.object(runtime, "inspect_for_cleanup", side_effect=[owned, None]):
                    if omit_inspected_exec:
                        with self.assertRaisesRegex(ValueError, "work bound"):
                            runtime.isolated_container(lock, stage, stage, stage, phase, output, [], [], 10)
                    else:
                        receipt = runtime.isolated_container(lock, stage, stage, stage, phase, output, [], [], 10)
                        self.assertEqual(receipt["container_network"], "none")
                        self.assertTrue(receipt["cleanup"]["owned_container_absent_verified"])
                create = commands.call_args_list[0].args[0]
                self.assertEqual(create[:2], ["docker", "create"])
                self.assertEqual(create[create.index("--tmpfs") + 1], "/work:" + expected_options)
                for flag, value in (("--network", "none"), ("--user", "65534:65534"), ("--cpus", "2"),
                                    ("--memory", str(memory)), ("--memory-swap", str(memory)),
                                    ("--pids-limit", "128"), ("--cap-drop", "ALL"),
                                    ("--security-opt", "no-new-privileges")):
                    self.assertEqual(create[create.index(flag) + 1], value)
                self.assertIn("--read-only", create)
                starts = [call.args[0] for call in commands.call_args_list if call.args[0][1] == "start"]
                self.assertEqual(starts, [] if omit_inspected_exec else [["docker", "start", "--attach", name]])
                self.assertEqual(inspections.call_count, 1 if omit_inspected_exec else 2)
                self.assertEqual(commands.call_args_list[-1].args[0], ["docker", "rm", "--force", "b" * 64])


class DiskPolicyControls(unittest.TestCase):
    def test_explicit_hosted_policy_records_context_without_authorization_claim(self):
        selected = runtime.select_disk_policy(runtime.HOSTED_DISK_POLICY, dict(runtime.HOSTED_CONTEXT), "linux")
        self.assertEqual(selected["minimum_free_bytes"], 5368709120)
        self.assertEqual(selected["context"]["RUNNER_ENVIRONMENT"], "github-hosted")
        self.assertFalse(selected["context_validation_is_security_authorization"])

    def test_hosted_context_is_required_in_full(self):
        for key in runtime.HOSTED_CONTEXT:
            for replacement in (None, "unselected"):
                changed = dict(runtime.HOSTED_CONTEXT)
                if replacement is None:
                    del changed[key]
                else:
                    changed[key] = replacement
                with self.subTest(key=key, replacement=replacement), self.assertRaisesRegex(ValueError, "runner context"):
                    runtime.select_disk_policy(runtime.HOSTED_DISK_POLICY, changed, "linux")
        with self.assertRaisesRegex(ValueError, "runner context"):
            runtime.select_disk_policy(runtime.HOSTED_DISK_POLICY, dict(runtime.HOSTED_CONTEXT), "darwin")

    def test_default_manual_policy_does_not_change_in_hosted_context(self):
        selected = runtime.select_disk_policy(runtime.LOCAL_DISK_POLICY, dict(runtime.HOSTED_CONTEXT), "linux")
        self.assertEqual(selected["minimum_free_bytes"], 21474836480)
        self.assertEqual(selected["context"], {})
        self.assertEqual(runtime.load_lock(Path(__file__).parent)["limits"]["minimum_free_disk_bytes"], 21474836480)

    def test_exact_pre_and_post_space_boundaries_for_both_policies(self):
        lock = runtime.load_lock(Path(__file__).parent)
        allowance = runtime.disk_reservation_bytes(lock)
        self.assertEqual(allowance, 947995964)
        for name, floor in ((runtime.LOCAL_DISK_POLICY, 21474836480), (runtime.HOSTED_DISK_POLICY, 5368709120)):
            selected = runtime.select_disk_policy(name, dict(runtime.HOSTED_CONTEXT), "linux")
            for phase, threshold in (("before_acquisition", floor + allowance), ("after_acquisition", floor)):
                with self.subTest(policy=name, phase=phase):
                    receipt = runtime.require_disk_space(threshold, selected, allowance, phase)
                    self.assertEqual(receipt["required_free_bytes"], threshold)
                    with self.assertRaisesRegex(ValueError, "requires"):
                        runtime.require_disk_space(threshold - 1, selected, allowance, phase)

    def test_unknown_policy_cannot_create_a_smaller_reserve(self):
        with self.assertRaisesRegex(ValueError, "unknown disk policy"):
            runtime.select_disk_policy("zero-reserve", dict(runtime.HOSTED_CONTEXT), "linux")


SIGNAL_HELPER = r'''
import importlib.util,json,os,pathlib,signal,sys
spec=importlib.util.spec_from_file_location('qualifier',sys.argv[1])
runtime=importlib.util.module_from_spec(spec);spec.loader.exec_module(runtime)
root=pathlib.Path(sys.argv[2]);pidfile=root/'child.json'
prior_term=lambda *args: None
prior_hup=lambda *args: None
signal.signal(signal.SIGTERM,prior_term);signal.signal(signal.SIGHUP,prior_hup)
child_code="import json,os,pathlib,signal,sys,time;mask=signal.pthread_sigmask(signal.SIG_BLOCK,[]);path=pathlib.Path(sys.argv[1]);temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps({'pid':os.getpid(),'blocked':bool(set(mask)&{signal.SIGTERM,signal.SIGHUP})}));temporary.replace(path);time.sleep(4)"
def host(component,builder,stage,disk_policy):
    assert disk_policy==runtime.LOCAL_DISK_POLICY
    return runtime.run_logged([sys.executable,'-I','-S','-B','-c',child_code,str(pidfile)],root/'child.log',10)
runtime.host=host
sys.argv=['qualify_runtime.py','host','--builder',str(root),'--stage',str(root/'stage')]
try:
    runtime.main()
except runtime.TerminationRequested as error:
    child=json.loads(pidfile.read_text())
    try:os.waitpid(child['pid'],os.WNOHANG)
    except ChildProcessError:reaped=True
    else:reaped=False
    restored=(signal.getsignal(signal.SIGTERM) is prior_term and signal.getsignal(signal.SIGHUP) is prior_hup
              and runtime._ACTIVE_TERMINATION is None)
    print(json.dumps({'signal':error.signum,'child_reaped':reaped,'prior_handlers_restored':restored,
                      'child_inherited_blocked_termination':child['blocked']}),flush=True)
    raise SystemExit(0 if reaped and restored and not child['blocked'] else 2)
raise SystemExit('termination was not observed')
'''


class SignalControls(unittest.TestCase):
    def test_main_unwinds_and_reaps_owned_child_for_term_and_hup(self):
        for signum in (signal.SIGTERM, signal.SIGHUP):
            with self.subTest(signal=signum), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                helper = subprocess.Popen([sys.executable, "-I", "-S", "-B", "-c", SIGNAL_HELPER,
                    str(Path(__file__).with_name("qualify_runtime.py")), str(root)], stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT, start_new_session=True)
                started = time.monotonic()
                reaped = False
                child_ready = None
                try:
                    while not (root / "child.json").exists() and helper.poll() is None and time.monotonic() - started < 3:
                        time.sleep(0.01)
                    self.assertTrue((root / "child.json").exists(), "owned helper did not start its child")
                    child_ready = time.monotonic()
                    helper.send_signal(signum)
                    output, _ = helper.communicate(timeout=6)
                    self.assertEqual(helper.returncode, 0, output.decode())
                    observed = json.loads(output)
                    reaped = observed["child_reaped"]
                    self.assertEqual(observed["signal"], signum)
                    self.assertTrue(reaped)
                    self.assertTrue(observed["prior_handlers_restored"])
                    self.assertFalse(observed["child_inherited_blocked_termination"])
                finally:
                    if helper.poll() is None:
                        helper.send_signal(signal.SIGTERM)
                        try:
                            helper.communicate(timeout=6)
                        except subprocess.TimeoutExpired:
                            helper.kill()
                            helper.communicate(timeout=3)
                    if not reaped:
                        # A failed helper could orphan only this four-second
                        # child. Let its explicit deadline expire; do not signal
                        # a PID that could have been reused by another project.
                        time.sleep(max(0, 5 - (time.monotonic() - (child_ready or started))))


if __name__ == "__main__":
    unittest.main()
