"""Acquire locked software, then qualify imports in two network-isolated containers.

This program never acquires checkpoints, neural observations, targets or predictions.
Its PASS concerns construction, dependency consistency and import prerequisites only.
"""
import argparse
from contextlib import contextmanager
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import re
import shutil
import signal
import stat
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

LOCK_SHA256 = "c9180af9cd78802472fc784d2fca749f68973afc2380b3b7ee30f927014eae8b"
PACKAGING_SHA256 = "09abb1bccd265c01f4a3aa3f7a7db064b36514d2cba19a2f694fe6150451a759"
ROOTS = {"h5py==3.11.0", "hdmf==3.14.1", "nlb-tools==0.0.3", "numpy==1.26.3",
         "omegaconf==2.3.0", "pandas==1.3.4", "pynwb==2.8.0",
         "scikit-learn==1.5.0", "scipy==1.12.0", "torch==2.3.1+cpu"}
ORIGINS = {"files.pythonhosted.org", "download-r2.pytorch.org", "raw.githubusercontent.com"}
LOG_LIMIT = 1048576
IMAGE_EXPANSION_CAP = 536870912
HOSTED_OUTPUT_RESERVE = 67108864
LOCAL_DISK_POLICY = "local-software-v1"
HOSTED_DISK_POLICY = "github-hosted-software-v1"
LOCAL_DISK_RESERVE = 21474836480
HOSTED_DISK_RESERVE = 5368709120
HOSTED_CONTEXT = {"GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted",
                  "RUNNER_OS": "Linux", "RUNNER_ARCH": "X64"}
TERMINATION_SIGNALS = (signal.SIGTERM, signal.SIGHUP)
_ACTIVE_TERMINATION = None
CONTROL_RUNNER = r'''
import hashlib,importlib.util,pathlib,sys,unittest
tool=pathlib.Path(sys.argv[1])
assert tool.stat().st_size==65451
assert hashlib.sha256(tool.read_bytes()).hexdigest()=='09abb1bccd265c01f4a3aa3f7a7db064b36514d2cba19a2f694fe6150451a759'
sys.path.insert(0,str(tool))
suite=unittest.TestSuite()
for index,(filename,count) in enumerate(zip(sys.argv[2:],[35,6,4])):
    sys.path.insert(0,str(pathlib.Path(filename).resolve().parent))
    spec=importlib.util.spec_from_file_location('smc_controls_'+str(index),filename)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    selected=unittest.defaultTestLoader.loadTestsFromModule(module)
    assert selected.countTestCases()==count,(filename,selected.countTestCases())
    suite.addTests(selected)
assert suite.countTestCases()==45
result=unittest.TextTestRunner(verbosity=2).run(suite)
assert result.testsRun==45 and result.wasSuccessful() and not result.skipped and not result.expectedFailures
'''


def need(condition, message):
    if not condition:
        raise ValueError(message)


class TerminationRequested(BaseException):
    """A catchable termination request; existing finally paths perform cleanup."""
    def __init__(self, signum):
        self.signum = signum
        super().__init__("termination requested by " + signal.Signals(signum).name)


@contextmanager
def termination_handlers():
    global _ACTIVE_TERMINATION
    previous = {signum: signal.getsignal(signum) for signum in TERMINATION_SIGNALS}
    previous_scope = _ACTIVE_TERMINATION
    state = {"requested": None, "raised": False, "deferred": 0}
    def handle(signum, frame):
        if state["requested"] is None:
            state["requested"] = signum
        if not state["raised"] and not state["deferred"]:
            state["raised"] = True
            raise TerminationRequested(state["requested"])
    try:
        _ACTIVE_TERMINATION = state
        for signum in TERMINATION_SIGNALS:
            signal.signal(signum, handle)
        yield
    finally:
        for signum, handler in previous.items():
            signal.signal(signum, handler)
        _ACTIVE_TERMINATION = previous_scope


@contextmanager
def defer_termination():
    """Defer unwinding, without changing the signal mask inherited by children."""
    state = _ACTIVE_TERMINATION
    if state is None:
        yield
        return
    state["deferred"] += 1
    try:
        yield
    finally:
        state["deferred"] -= 1
        if state["requested"] is not None and not state["raised"] and not state["deferred"]:
            state["raised"] = True
            raise TerminationRequested(state["requested"])


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        need(key not in result, "duplicate JSON key: " + key)
        result[key] = value
    return result


def json_bytes(raw):
    return json.loads(raw, object_pairs_hook=unique_object)


def bounded(path, limit):
    info = path.lstat()
    need(stat.S_ISREG(info.st_mode) and info.st_size <= limit, "bounded regular file required")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    need(len(raw) == info.st_size, "input changed while reading")
    return raw


def exact_file(path, item):
    info = path.lstat()
    need(stat.S_ISREG(info.st_mode) and info.st_size == item["bytes"], "artifact size/type mismatch: " + path.name)
    digest = hashlib.sha256()
    count = 0
    with path.open("rb") as stream:
        while chunk := stream.read(1048576):
            count += len(chunk)
            need(count <= item["bytes"], "artifact grew")
            digest.update(chunk)
    need(count == item["bytes"] and digest.hexdigest() == item["sha256"], "artifact SHA256 mismatch: " + path.name)


def safe_relative(value):
    need(isinstance(value, str) and value and "\\" not in value and not value.startswith("/"), "unsafe relative path")
    need(all(part not in ("", ".", "..") for part in value.split("/")), "unsafe relative path")
    return Path(*value.split("/"))


def load_lock(component):
    raw = bounded(component / "runtime.lock.json", 131072)
    need(sha(raw) == LOCK_SHA256, "frozen runtime lock mismatch")
    lock = json_bytes(raw)
    need(lock["schema"] == "smc-cpu-wheelhouse-v1" and set(lock["roots"]) == ROOTS
         and len(lock["roots"]) == 10 and len(lock["wheels"]) == 32, "complete selected scientific closure required")
    need(lock["target"]["python_version"] == "3.10.22"
         and lock["target"]["architecture"] == "amd64", "selected target only")
    return lock


def write_json(path, value):
    raw = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    need(len(raw) <= 1048576, "report ceiling")
    with path.open("xb") as stream:
        stream.write(raw)


def requirements(rows):
    return "".join(row["name"] + "==" + row["version"] + " --hash=sha256:" + row["sha256"] + "\n"
                   for row in sorted(rows, key=lambda row: row["name"]))


def verification_lock(lock, rows, fields):
    return {"schema": "smc-cpu-wheelhouse-v1", "roots": lock["roots"],
            "wheels": [{key: row[key] for key in fields} for row in rows]}


def disk_reservation_bytes(lock):
    return (lock["limits"]["artifact_body_bytes"] + IMAGE_EXPANSION_CAP
            + lock["target"]["layer_bytes"] + HOSTED_OUTPUT_RESERVE)


def select_disk_policy(name, environment=None, host_platform=None):
    """Validate declared runner context; these values are not authorization."""
    need(name in (LOCAL_DISK_POLICY, HOSTED_DISK_POLICY), "unknown disk policy")
    selected = {"name": name, "scope": "software prerequisites only",
                "minimum_free_bytes": LOCAL_DISK_RESERVE, "context": {},
                "context_validation_is_security_authorization": False,
                "scientific_protocol_unchanged": True}
    if name == HOSTED_DISK_POLICY:
        environment = os.environ if environment is None else environment
        host_platform = sys.platform if host_platform is None else host_platform
        need(host_platform == "linux" and all(environment.get(key) == value for key, value in HOSTED_CONTEXT.items()),
             "explicit hosted software policy requires the Linux GitHub-hosted X64 runner context")
        selected["minimum_free_bytes"] = HOSTED_DISK_RESERVE
        selected["context"] = {key: environment[key] for key in HOSTED_CONTEXT}
        selected["context"]["sys_platform"] = host_platform
    return selected


def require_disk_space(free_bytes, policy, allowance_bytes, phase):
    need(type(free_bytes) is int and free_bytes >= 0 and type(allowance_bytes) is int and allowance_bytes >= 0,
         "exact nonnegative disk byte counts required")
    need(phase in ("before_acquisition", "after_acquisition"), "unknown disk gate")
    threshold = policy["minimum_free_bytes"] + (allowance_bytes if phase == "before_acquisition" else 0)
    need(free_bytes >= threshold, policy["name"] + " " + phase + " requires " + str(threshold)
         + " free bytes; observed " + str(free_bytes))
    return {"phase": phase, "observed_free_bytes": free_bytes, "required_free_bytes": threshold,
            "minimum_free_bytes": policy["minimum_free_bytes"]}


def artifact_rows(lock):
    """Every repeated artifact must have the same complete identity; download once."""
    chosen = {}
    for row in lock["wheels"] + lock["bootstrap"] + lock["builder"]["tools"] + [lock["builder"]["source"]]:
        if "url" not in row:
            need(row.get("name") == "antlr4-python3-runtime", "unacquired artifact lacks URL")
            continue
        name = row["filename"]
        need(safe_relative(name).name == name, "artifact filename must be flat")
        identity = {key: row[key] for key in ("filename", "url", "bytes", "sha256")}
        need(isinstance(identity["bytes"], int) and not isinstance(identity["bytes"], bool)
             and 0 < identity["bytes"] <= 268435456, "artifact bound")
        need(re.fullmatch(r"[0-9a-f]{64}", identity["sha256"]), "artifact digest")
        if name in chosen:
            need(chosen[name] == identity, "conflicting duplicate artifact")
        else:
            chosen[name] = identity
    return list(chosen.values())


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def acquire_one(row, destination, ledger, deadline, opener):
    parsed = urllib.parse.urlsplit(row["url"])
    need(parsed.scheme == "https" and parsed.netloc in ORIGINS and not parsed.query
         and not parsed.fragment and not parsed.username and not parsed.password, "unselected artifact origin")
    need(time.monotonic() < deadline, "acquisition deadline")
    record = {"url": row["url"], "expected_bytes": row["bytes"], "expected_sha256": row["sha256"],
              "body_bytes": 0, "verified": False}
    ledger.append(record)
    request = urllib.request.Request(row["url"], headers={"Accept-Encoding": "identity"})
    try:
        response = opener.open(request, timeout=min(15, max(0.01, deadline - time.monotonic())))
    except urllib.error.HTTPError as error:
        record["status"] = error.code
        error.close()
        raise ValueError("artifact HTTP failure; no retry: " + str(record["status"])) from None
    with response, destination.open("xb") as stream:
        record["status"] = response.status
        need(response.status == 200 and response.geturl() == row["url"], "artifact redirect/status rejected")
        need(response.headers.get("Content-Encoding", "identity").lower() == "identity", "encoded artifact rejected")
        declared = response.headers.get("Content-Length")
        need(declared is None or declared == str(row["bytes"]), "changed artifact length declaration")
        digest = hashlib.sha256()
        while True:
            need(time.monotonic() < deadline, "acquisition deadline")
            block = response.read(min(1048576, row["bytes"] - record["body_bytes"] + 1))
            if not block:
                break
            record["body_bytes"] += len(block)
            need(record["body_bytes"] <= row["bytes"], "artifact exceeded declared size")
            digest.update(block)
            stream.write(block)
        record["sha256"] = digest.hexdigest()
        need(record["body_bytes"] == row["bytes"] and record["sha256"] == row["sha256"], "artifact bytes failed authentication")
        record["verified"] = True


def run_logged(command, path, timeout, cwd=None, accepted_exit_codes=(0,)):
    """Bound and reap this exact subprocess group; preserve its output on failure."""
    started = time.monotonic()
    with path.open("xb") as stream:
        child = None
        try:
            with defer_termination():
                child = subprocess.Popen(command, stdout=stream, stderr=subprocess.STDOUT, cwd=cwd,
                                         start_new_session=True)
            while child.poll() is None:
                need(time.monotonic() - started < timeout, "owned subprocess deadline")
                need(path.stat().st_size <= LOG_LIMIT, "owned subprocess output ceiling")
                time.sleep(0.05)
        except BaseException:
            if child is not None:
                with defer_termination():
                    try:
                        os.killpg(child.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    child.wait(timeout=5)
            raise
    need(path.stat().st_size <= LOG_LIMIT, "owned subprocess output ceiling")
    receipt = {"exit_code": child.returncode, "wall_seconds": time.monotonic() - started,
               "log": path.name, "log_bytes": path.stat().st_size, "log_sha256": sha(bounded(path, LOG_LIMIT))}
    need(child.returncode in accepted_exit_codes, "owned subprocess failed; see " + path.name)
    return receipt


def docker_json(arguments, log, timeout=30):
    run_logged(["docker"] + arguments, log, timeout)
    return json_bytes(bounded(log, LOG_LIMIT))


def check_container(config, image_id, memory, work_bytes, *, native_imports=False):
    host = config["HostConfig"]
    need(config["Image"] == image_id and config["Config"]["User"] == "65534:65534", "container image/user mismatch")
    need(host["NetworkMode"] == "none" and host["ReadonlyRootfs"] is True, "container isolation mismatch")
    need(host["Memory"] == memory and host["MemorySwap"] == memory and host["PidsLimit"] == 128, "container resource mismatch")
    need(host["NanoCpus"] == 2000000000, "container CPU mismatch")
    need("ALL" in host["CapDrop"] and "no-new-privileges" in host["SecurityOpt"], "container privilege mismatch")
    work_options = "rw," + ("exec," if native_imports else "") + "nosuid,nodev,size=" + str(work_bytes) + ",mode=1777"
    need(host["Tmpfs"].get("/work") == work_options, "container work bound mismatch")
    need(set(host.get("Tmpfs", {})) == {"/work"}, "unexpected temporary mount")


def inspect_for_cleanup(reference, log):
    receipt = run_logged(["docker", "inspect", reference], log, 30, accepted_exit_codes=(0, 1))
    body = bounded(log, LOG_LIMIT).decode()
    if receipt["exit_code"] == 1:
        lines = [line.strip() for line in body.splitlines() if line.strip() and line.strip() != "[]"]
        missing = ["Error: No such object: " + reference, "Error: No such container: " + reference,
                   "Error response from daemon: No such container: " + reference]
        need(len(lines) == 1 and lines[0] in missing, "container cleanup state ambiguous; inspect log retained")
        return None
    items = json_bytes(body)
    need(isinstance(items, list) and len(items) == 1, "container cleanup inspection shape")
    return items[0]


def cleanup_owned_container(name, lease, stage, phase):
    observed = inspect_for_cleanup(name, stage / (phase + "-cleanup-inspect.log"))
    if observed is None:
        return {"owned_container_absent_verified": True, "state": "absent_before_cleanup"}
    need(observed["Name"] == "/" + name
         and observed["Config"].get("Labels", {}).get("org.neurobench.smc.lease") == lease,
         "container lease mismatch; no removal attempted")
    container_id = observed["Id"]
    need(re.fullmatch(r"[0-9a-f]{64}", container_id), "container ID required for cleanup")
    run_logged(["docker", "rm", "--force", container_id], stage / (phase + "-cleanup.log"), 30)
    need(inspect_for_cleanup(container_id, stage / (phase + "-cleanup-confirm.log")) is None,
         "owned container remains after cleanup")
    return {"owned_container_absent_verified": True, "state": "removed_verified_lease", "id": container_id}


def isolated_container(lock, stage, component, builder, phase, output, extra_mounts, command, timeout):
    lease = uuid.uuid4().hex
    name = "neuro-smc-" + phase + "-" + lease
    memory = 268435456 if phase == "build" else lock["limits"]["container_memory_bytes"]
    work_bytes = 67108864 if phase == "build" else lock["limits"]["work_tmpfs_bytes"]
    # Docker prepends noexec; native shared objects need an explicit runtime override.
    native_imports = phase == "runtime"
    work_options = "rw," + ("exec," if native_imports else "") + "nosuid,nodev,size=" + str(work_bytes) + ",mode=1777"
    image_id = "sha256:" + lock["target"]["config_sha256"]
    output.mkdir(); output.chmod(0o777)
    create = ["docker", "create", "--name", name, "--label", "org.neurobench.smc.lease=" + lease,
              "--platform", "linux/amd64", "--network", "none",
              "--read-only", "--user", "65534:65534", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
              "--cpus", "2", "--memory", str(memory), "--memory-swap", str(memory), "--pids-limit", "128",
              "--tmpfs", "/work:" + work_options,
              "--env", "OPENBLAS_NUM_THREADS=1", "--env", "OMP_NUM_THREADS=1", "--env", "MKL_NUM_THREADS=1",
              "--mount", "type=bind,src=" + str(component) + ",dst=/harness,readonly",
              "--mount", "type=bind,src=" + str(builder) + ",dst=/builder,readonly",
              "--mount", "type=bind,src=" + str(output) + ",dst=/output",
              "--workdir", "/work", "--entrypoint", "/usr/local/bin/python3"]
    for source, destination in extra_mounts:
        create += ["--mount", "type=bind,src=" + str(source) + ",dst=" + destination + ",readonly"]
    create += [lock["target"]["image"]] + command
    write_json(stage / (phase + "-intent.json"), {"name": name, "lease": lease, "image": lock["target"]["image"]})
    receipt = {}
    try:
        run_logged(create, stage / (phase + "-create.log"), 30)
        config = docker_json(["inspect", name], stage / (phase + "-config.json"))[0]
        check_container(config, image_id, memory, work_bytes, native_imports=native_imports)
        expected = {"/harness": (str(component), False), "/builder": (str(builder), False),
                    "/output": (str(output), True)}
        expected.update({target: (str(source), False) for source, target in extra_mounts})
        observed = {m["Destination"]: (m["Source"], m["RW"]) for m in config["Mounts"] if m["Type"] == "bind"}
        need(observed == expected, "unexpected container bind mount")
        receipt = run_logged(["docker", "start", "--attach", name], stage / (phase + "-execution.log"), timeout)
        final = docker_json(["inspect", name], stage / (phase + "-terminal.json"))[0]
        need(final["State"]["Running"] is False and final["State"]["ExitCode"] == 0, "container failed")
        receipt["container_network"] = "none"
        return receipt
    finally:
        # The daemon may create the container even if its client times out.
        # Always inspect this exact lease, and never remove a mismatched object.
        with defer_termination():
            receipt["cleanup"] = cleanup_owned_container(name, lease, stage, phase)


def host(component, builder, stage, disk_policy=LOCAL_DISK_POLICY):
    lock = load_lock(component)
    need(lock["limits"]["minimum_free_disk_bytes"] == LOCAL_DISK_RESERVE, "unchanged manual disk policy required")
    policy = select_disk_policy(disk_policy)
    need(not stage.exists(), "new external stage required")
    disk_reservation = disk_reservation_bytes(lock)
    before_disk = require_disk_space(shutil.disk_usage(stage.parent).free, policy, disk_reservation, "before_acquisition")
    stage.mkdir(); artifacts = stage / "artifacts"; artifacts.mkdir()
    report = {"schema": "smc_cpu_runtime_qualification_v1", "status": "FAIL", "lock_sha256": LOCK_SHA256,
              "requests": [], "prospective_disk_reservation_bytes": disk_reservation,
              "disk_policy": policy, "disk_before": before_disk,
              "scientific_qualification": False, "scientific_runner_qualified": False, "model_execution": False,
              "checkpoint_compatibility_qualified": False, "preparation_runtime_qualified": False}
    started = time.monotonic()
    try:
        rows = artifact_rows(lock)
        author_rows = [r for r in lock["author_sources"] if r["bytes"]]
        need(len(rows) + len(author_rows) == lock["limits"]["artifact_requests"], "exact acquisition count")
        need(sum(r["bytes"] for r in rows + author_rows) == lock["limits"]["artifact_body_bytes"], "exact acquisition byte quote")
        deadline = time.monotonic() + lock["limits"]["acquisition_seconds"]
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        def acquisition_alarm(signum, frame):
            raise TimeoutError("cumulative acquisition deadline")
        old_handler = signal.signal(signal.SIGALRM, acquisition_alarm)
        signal.setitimer(signal.ITIMER_REAL, lock["limits"]["acquisition_seconds"])
        try:
            for row in rows:
                acquire_one(row, artifacts / row["filename"], report["requests"], deadline, opener)
            author = stage / "author"; author.mkdir()
            for row in lock["author_sources"]:
                destination = author / safe_relative(row["path"]); destination.parent.mkdir(parents=True, exist_ok=True)
                if row["bytes"]:
                    acquire_one(row, destination, report["requests"], deadline, opener)
                else:
                    need(row["sha256"] == sha(b""), "empty source identity")
                    with destination.open("xb"):
                        pass
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, old_handler)
        packaging_path = artifacts / "packaging-24.2-py3-none-any.whl"
        report["offline_controls"] = run_logged([sys.executable, "-I", "-S", "-B", "-c", CONTROL_RUNNER,
            str(packaging_path), str(component / "test_wheelhouse.py"), str(builder / "test_build_antlr_target.py"),
            str(builder / "test_build_antlr.py")], stage / "offline-controls.log", 30)
        report["image_pull"] = run_logged(["docker", "pull", "--platform", "linux/amd64", lock["target"]["image"]],
                                           stage / "image-pull.log", lock["limits"]["pull_seconds"])
        image = docker_json(["image", "inspect", lock["target"]["image"]], stage / "image-inventory.json")[0]
        need(image["Id"] == "sha256:" + lock["target"]["config_sha256"] and image["Architecture"] == "amd64"
             and image["Os"] == "linux", "actual image identity mismatch")
        need(image["Size"] <= IMAGE_EXPANSION_CAP, "expanded image ceiling")
        report["disk_after"] = require_disk_space(shutil.disk_usage(stage).free, policy, disk_reservation, "after_acquisition")
        report["image"] = {"reference": lock["target"]["image"], "id": image["Id"], "expanded_bytes": image["Size"]}
        build_inputs = stage / "build-inputs"; build_inputs.mkdir()
        for row in lock["builder"]["tools"] + [lock["builder"]["source"]]:
            os.link(artifacts / row["filename"], build_inputs / row["filename"])
        tool_lock = bounded(builder / "TOOL_LOCK.json", 65536)
        need(sha(tool_lock) == lock["builder"]["tool_lock_sha256"], "builder lock mismatch")
        (build_inputs / "TOOL_LOCK.json").write_bytes(tool_lock)
        build_output = stage / "build-output"
        report["build"] = isolated_container(lock, stage, component, builder, "build", build_output,
            [(build_inputs, "/inputs")], ["-I", "-S", "-B", "/builder/build_antlr.py", "--inputs", "/inputs", "--output", "/output"],
            lock["limits"]["build_seconds"])
        build_result = json_bytes(bounded(build_output / "RESULT.json", 65536))
        need(build_result["status"] == "PASS" and build_result["wheel_sha256"] == lock["builder"]["expected_wheel_sha256"],
             "new target did not reproduce accepted ANTLR wheel bytes")
        wheelhouse = stage / "wheelhouse"; wheelhouse.mkdir()
        for row in lock["wheels"]:
            source = (build_output / "first" / row["filename"]) if row["name"] == "antlr4-python3-runtime" else artifacts / row["filename"]
            exact_file(source, row)
            destination = wheelhouse / row["filename"]
            if row["name"] == "antlr4-python3-runtime":
                # The container-created wheel belongs to UID65534. A runner user
                # cannot hard-link it on Linux with protected_hardlinks enabled.
                with source.open("rb") as incoming, destination.open("xb") as outgoing:
                    shutil.copyfileobj(incoming, outgoing, 65536)
                exact_file(destination, row)
            else:
                os.link(source, destination)
        bootstrap = stage / "bootstrap"; bootstrap.mkdir()
        for row in lock["bootstrap"]:
            os.link(artifacts / row["filename"], bootstrap / row["filename"])
        runtime_output = stage / "runtime-output"
        report["runtime"] = isolated_container(lock, stage, component, builder, "runtime", runtime_output,
            [(wheelhouse, "/wheelhouse"), (bootstrap, "/bootstrap"), (author, "/author")],
            ["-I", "-S", "-B", "/harness/qualify_runtime.py", "inside"], lock["limits"]["runtime_seconds"])
        result = json_bytes(bounded(runtime_output / "RESULT.json", 1048576))
        need(result["status"] == "PASS" and result["scientific_qualification"] is False, "runtime prerequisite result incomplete")
        report.update(status="PASS", environment_prerequisites_qualified=True, target_imports=result)
    except BaseException as error:
        report["error"] = {"type": type(error).__name__, "message": str(error)[:2048]}
    report["wall_seconds"] = time.monotonic() - started
    write_json(stage / "RESULT.json", report)
    print(json.dumps({"status": report["status"], "scientific_qualification": False, "report": str(stage / "RESULT.json")}))
    return 0 if report["status"] == "PASS" else 1


PIP_BOOTSTRAP = "import runpy,sys;sys.path.insert(0,sys.argv.pop(1));sys.argv[0]='pip';runpy.run_module('pip',run_name='__main__')"
IMPORT_PROBE = r'''
import hashlib,importlib,importlib.metadata,json,pathlib,platform,sys
lock=json.loads(pathlib.Path('/harness/runtime.lock.json').read_bytes())
assert sys.flags.isolated and sys.dont_write_bytecode and sys.prefix!='/usr/local'
sys.path.insert(0,'/author')
observed={}
for row in lock['wheels']+lock['bootstrap']:
    actual=importlib.metadata.version(row['name'])
    assert actual==row['version'],(row['name'],actual)
    observed[row['name']]=actual
modules={}
for name in lock['imports']:
    module=importlib.import_module(name)
    filename=getattr(module,'__file__',None)
    assert filename is not None,name
    location=pathlib.Path(filename).resolve()
    assert location.is_relative_to(pathlib.Path(sys.prefix)) or location.is_relative_to(pathlib.Path('/author')),name
    modules[name]=str(location)
result={'versions':observed,'modules':modules,'python':platform.python_version(),'libc':platform.libc_ver(),
        'scientific_qualification':False,'scientific_runner_qualified':False,'neural_data_or_checkpoint_supplied':False}
with pathlib.Path('/output/import-inventory.json').open('x') as stream:
    json.dump(result,stream,sort_keys=True)
print(json.dumps({'imports_passed':True,'scientific_qualification':False},sort_keys=True))
'''


def inside():
    component = Path("/harness"); lock = load_lock(component); output = Path("/output")
    report = {"schema": "smc_cpu_import_prerequisites_v1", "status": "FAIL", "scientific_qualification": False,
              "scientific_runner_qualified": False}
    try:
        need(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode, "isolated driver required")
        need(platform.python_version() == "3.10.22" and sys.platform == "linux" and platform.machine() == "x86_64",
             "exact Linux amd64 CPython3.10.22 target required")
        need(Path("/work").is_dir() and not any(Path("/work").iterdir()), "fresh bounded work mount required")
        packaging_row = next(r for r in lock["bootstrap"] if r["name"] == "packaging")
        packaging_path = Path("/bootstrap") / packaging_row["filename"]
        exact_file(packaging_path, packaging_row); need(packaging_row["sha256"] == PACKAGING_SHA256, "pinned packaging only")
        need(not any(k == "packaging" or k.startswith("packaging.") for k in sys.modules), "ambient packaging forbidden")
        sys.path.insert(0, str(packaging_path))
        from packaging.markers import default_environment
        from packaging.tags import sys_tags
        spec = importlib.util.spec_from_file_location("smc_wheelhouse", component / "wheelhouse.py")
        verifier = importlib.util.module_from_spec(spec); spec.loader.exec_module(verifier)
        environment = default_environment()
        tags = list(sys_tags())
        scientific_lock = verification_lock(lock, lock["wheels"], verifier.WHEEL_FIELDS)
        report["wheelhouse"] = verifier.verify_wheelhouse(scientific_lock, Path("/wheelhouse"), environment, tags)
        bootstrap_lock = {"schema": lock["schema"], "roots": [r["name"] + "==" + r["version"] for r in lock["bootstrap"]],
                          "wheels": [{key: row[key] for key in verifier.WHEEL_FIELDS} for row in lock["bootstrap"]]}
        report["bootstrap"] = verifier.verify_wheelhouse(bootstrap_lock, Path("/bootstrap"), environment, tags)
        for row in lock["author_sources"]:
            exact_file(Path("/author") / safe_relative(row["path"]), row)
        expected_requirements = requirements(lock["wheels"])
        need(bounded(component / "requirements.lock", 65536).decode() == expected_requirements, "requirements/lock mismatch")
        venv = Path("/work/venv")
        report["create_venv"] = run_logged([sys.executable, "-I", "-B", "-m", "venv", "--without-pip", str(venv)], output / "venv.log", 20)
        python = str(venv / "bin/python")
        bootstrap_requirements = Path("/work/bootstrap.requirements")
        bootstrap_requirements.write_text(requirements(lock["bootstrap"]))
        pip_wheel = str(Path("/bootstrap") / next(r["filename"] for r in lock["bootstrap"] if r["name"] == "pip"))
        options = ["--isolated", "install", "--no-index", "--only-binary=:all:", "--require-hashes", "--no-cache-dir",
                   "--no-compile", "--disable-pip-version-check"]
        report["bootstrap_install"] = run_logged([python, "-I", "-B", "-c", PIP_BOOTSTRAP, pip_wheel] + options + ["--ignore-installed"]
            + ["--find-links", "/bootstrap", "-r", str(bootstrap_requirements)], output / "bootstrap.log", 30)
        report["scientific_install"] = run_logged([python, "-I", "-B", "-m", "pip"] + options
            + ["--find-links", "/wheelhouse", "-r", "/harness/requirements.lock"], output / "install.log", 100)
        report["pip_check"] = run_logged([python, "-I", "-B", "-m", "pip", "--isolated", "check"], output / "pip-check.log", 20)
        report["imports"] = run_logged([python, "-I", "-B", "-c", IMPORT_PROBE], output / "imports.log", 60)
        report["import_inventory"] = json_bytes(bounded(output / "import-inventory.json", LOG_LIMIT))
        os_release_path = Path("/etc/os-release").resolve(strict=True)
        need(os_release_path in (Path("/etc/os-release"), Path("/usr/lib/os-release")), "unexpected image OS metadata path")
        report.update(status="PASS", marker_environment=environment, python=platform.python_version(),
                      libc=platform.libc_ver(), os_release=bounded(os_release_path, 16384).decode(),
                      installed=True, imports_passed=True, resolver_consistent=True)
    except BaseException as error:
        report["error"] = {"type": type(error).__name__, "message": str(error)[:2048]}
    write_json(output / "RESULT.json", report)
    return 0 if report["status"] == "PASS" else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    command = sub.add_parser("host")
    command.add_argument("--stage", type=Path, required=True)
    command.add_argument("--builder", type=Path, required=True)
    command.add_argument("--disk-policy", choices=(LOCAL_DISK_POLICY, HOSTED_DISK_POLICY), default=LOCAL_DISK_POLICY,
                         help="Manual default retains 20 GiB; explicit GitHub-hosted software policy retains 5 GiB.")
    sub.add_parser("inside")
    args = parser.parse_args()
    with termination_handlers():
        if args.command == "inside":
            return inside()
        return host(Path(__file__).resolve().parent, args.builder.resolve(), args.stage.resolve(), args.disk_policy)


if __name__ == "__main__":
    raise SystemExit(main())
