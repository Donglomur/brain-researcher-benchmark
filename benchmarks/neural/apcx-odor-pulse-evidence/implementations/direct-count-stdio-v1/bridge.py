"""One complete numeric observation, one final answer; trusted-host transport.

This operator process opens no owner data and runs no model or candidate code.
The host must enforce fresh state, context capacity, deadlines and no tools.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import types

BOUNDARY_BYTES = 5486
BOUNDARY_SHA256 = "212ffcc52f6a4a76f4e5a052bef107b6369871a79cf9988b2e590215be1eeb74"
MAX_EPISODE_BYTES = 2 * 1024**2
MAX_OBSERVATION_BYTES = MAX_EPISODE_BYTES + 16384
MAX_ANSWER_BYTES = 65536
ANSWER_SCHEMA = "apcx-direct-count-answer-v1"


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def decode(body):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    def constant(value):
        raise ValueError("nonfinite JSON constant")

    return json.loads(body.decode("utf-8"), object_pairs_hook=pairs, parse_constant=constant)


def need(value, reason):
    if not value:
        raise ValueError(reason)


def load_boundary(source_root):
    path = Path(source_root) / "deposited-label" / "episode_boundary.py"
    with path.open("rb") as stream:
        body = stream.read(BOUNDARY_BYTES + 1)
    need(len(body) == BOUNDARY_BYTES and hashlib.sha256(body).hexdigest() == BOUNDARY_SHA256,
         "pinned APCx episode boundary")
    module = types.ModuleType("apcx_direct_pinned_boundary")
    module.__file__ = str(path)
    exec(compile(body, str(path), "exec"), module.__dict__)
    return module


def read_episode(path):
    path = Path(path).expanduser().absolute()
    need(".." not in path.parts and not any(p.is_symlink() for p in (path, *path.parents)),
         "ordinary episode path")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        a = os.fstat(stream.fileno())
        need(stat.S_ISREG(a.st_mode) and a.st_nlink == 1 and a.st_size <= MAX_EPISODE_BYTES,
             "bounded ordinary episode file")
        body = stream.read(MAX_EPISODE_BYTES + 1)
        z = os.fstat(stream.fileno())
    fields = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")
    need(len(body) == a.st_size and all(getattr(a, k) == getattr(z, k) for k in fields),
         "stable complete episode file")
    return decode(body)


def prepare(episode, expected_sha256, max_observation_bytes, boundary):
    """Return detached complete input and exact outgoing bytes, or refuse."""
    need(type(max_observation_bytes) is int and
         0 < max_observation_bytes <= MAX_OBSERVATION_BYTES, "explicit observation byte limit")
    payload = canonical(episode)
    need(len(payload) <= MAX_EPISODE_BYTES, "complete episode byte limit")
    need(type(expected_sha256) is str and hashlib.sha256(payload).hexdigest() == expected_sha256,
         "externally pinned canonical episode")
    frozen = decode(payload)
    boundary.validate_episode(frozen)
    session = frozen["session"]
    observation = {
        "schema": "apcx-direct-count-observation-v1",
        "episode_sha256": expected_sha256,
        "target": "deposited_Total_pulse_label",
        "observed_half_open_interval_ms": [500, 5000],
        "bin_width_ms": 50,
        "bins_per_unit": 90,
        "first_500_ms": "unobserved_not_zero",
        "condition_support": {
            "condition": frozen["condition"],
            "calibration_trials": len(session["calibration"]),
            "development_trials": len(session["development"]),
            "query_trials": len(session["queries"]),
        },
        "episode": frozen,
        "answer_schema": ANSWER_SCHEMA,
        "answer_fields": ["schema", "episode_sha256", "records"],
        "record_fields": ["case_id", "count"],
        "instructions": (
            "Predict the deposited Total_pulse label for every query exactly once. "
            "Use only this complete session and its permitted calibration/development evidence. "
            "Return one JSON object with the answer schema and episode hash above, and records "
            "containing one finite numeric count per query. Do not round or clip your predictions. "
            "The deposited label is not independently verified physical odor delivery."
        ),
    }
    body = canonical(observation)
    need(len(body) <= max_observation_bytes, "whole observation exceeds declared byte capacity")
    return frozen, body


def finish(episode, expected_sha256, body, boundary):
    """One complete submitted object; no repair, feedback loop or partial success."""
    need(type(body) is bytes and 0 < len(body) <= MAX_ANSWER_BYTES, "bounded complete answer")
    answer = decode(body)
    need(type(answer) is dict and set(answer) == {"schema", "episode_sha256", "records"},
         "closed direct answer")
    need(answer["schema"] == ANSWER_SCHEMA and answer["episode_sha256"] == expected_sha256,
         "answer belongs to this exact episode")
    boundary.validate_candidate_records(episode, answer["records"])
    records = sorted(answer["records"], key=lambda row: row["case_id"])
    response = {
        "schema": "apcx-candidate-session-result-v1",
        "profile": episode["profile"],
        "condition": episode["condition"],
        "session_id": episode["session"]["session_id"],
        "participant_packet_sha256": episode["participant_packet_sha256"],
        "episode_sha256": expected_sha256,
        "records": records,
    }
    return {
        "schema": "apcx-direct-count-finish-v1",
        "response": response,
        "response_sha256": hashlib.sha256(canonical(response)).hexdigest(),
        "scientific_qualification": False,
        "process_isolation_verified": False,
        "token_capacity_verified": False,
    }


def send(output, body):
    need(type(body) is bytes, "serialized complete output")
    if output.write(body) != len(body):
        raise OSError("short output write")
    output.flush()


def error(errors, code):
    try:
        send(errors, canonical({"schema": "apcx-direct-count-error-v1", "code": code}))
    except OSError:
        pass


def main(argv=None, *, incoming=None, outgoing=None, errors=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--episode", required=True)
    parser.add_argument("--episode-sha256", required=True,
                        help="trusted canonical episode hash from authenticated preparation")
    parser.add_argument("--max-observation-bytes", required=True, type=int,
                        help="complete UTF-8 message ceiling including final newline; not a token limit")
    parser.add_argument("--source-root", type=Path, default=Path(__file__).resolve().parent.parent,
                        help="operator-only implementations directory; boundary pin remains mandatory")
    args = parser.parse_args(argv)
    incoming = sys.stdin.buffer if incoming is None else incoming
    outgoing = sys.stdout.buffer if outgoing is None else outgoing
    errors = sys.stderr.buffer if errors is None else errors
    try:
        boundary = load_boundary(args.source_root)
        episode, observation = prepare(read_episode(args.episode), args.episode_sha256,
                                       args.max_observation_bytes, boundary)
    except (OSError, ValueError, TypeError, OverflowError, RecursionError):
        error(errors, "operator_input_refused")
        return 2
    try:
        # No participant input is consumed before the whole observation is admitted.
        send(outgoing, observation)
        # One EOF-terminated JSON object. A second object is trailing data, not a retry.
        answer = incoming.read(MAX_ANSWER_BYTES + 1)
        reply = finish(episode, args.episode_sha256, answer, boundary)
        send(outgoing, canonical(reply))
        return 0
    except (ValueError, TypeError, OverflowError, RecursionError):
        error(errors, "answer_refused")
        return 2
    except OSError:
        error(errors, "transport_failed")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
