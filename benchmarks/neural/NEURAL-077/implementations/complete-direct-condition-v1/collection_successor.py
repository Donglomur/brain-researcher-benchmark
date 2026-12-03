"""Standalone collection with JSONL framing space; the pinned predecessor remains intact.

This entrypoint changes only the predecessor's aggregate response-file limit.
Frozen transports continue to select their original delivery implementation.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import types


HERE = Path(__file__).resolve().parent
PREDECESSOR_BYTES = 16152
PREDECESSOR_SHA256 = "382dd03d79c7b8c94eba799dd171c0fbfede294eeb9d01a790539c6901bcdc99"
PREDECESSOR_LIMIT = 400 * 16384
FRAMED_LIMIT = 400 * (16384 + 2)
CONDITIONS = ("legacy_waveform_no_tools", "matched_waveform_programme")


def load_predecessor():
    """Authenticate before execution; each call owns a fresh module namespace."""
    path = HERE / "delivery.py"
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
                or before.st_size != PREDECESSOR_BYTES):
            raise ValueError("Exact ordinary predecessor source required")
        body = stream.read(PREDECESSOR_BYTES + 1)
        fields = lambda value: (value.st_dev, value.st_ino, value.st_size,
                                value.st_mtime_ns, value.st_ctime_ns, value.st_nlink)
        if fields(before) != fields(os.fstat(stream.fileno())) or fields(before) != fields(path.lstat()):
            raise ValueError("Predecessor source changed during capture")
    if len(body) != PREDECESSOR_BYTES or hashlib.sha256(body).hexdigest() != PREDECESSOR_SHA256:
        raise ValueError("Predecessor source pin mismatch")
    predecessor = types.ModuleType("neural077_collection_predecessor")
    predecessor.__file__ = str(path)
    exec(compile(body, str(path), "exec"), predecessor.__dict__)
    if type(predecessor.MAX_RESPONSES) is not int or predecessor.MAX_RESPONSES != PREDECESSOR_LIMIT:
        raise ValueError("Exact predecessor response limit required")
    predecessor.MAX_RESPONSES = FRAMED_LIMIT
    return predecessor


def collect(delivery, condition, responses, output):
    return load_predecessor().collect(delivery, condition, responses, output)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    selected = sub.add_parser("collect")
    selected.add_argument("--delivery", type=Path, required=True)
    selected.add_argument("--condition", choices=CONDITIONS, required=True)
    selected.add_argument("--responses", type=Path, required=True)
    selected.add_argument("--output", type=Path, required=True)
    args = vars(parser.parse_args(argv))
    args.pop("command")
    try:
        result = collect(**args)
    except (ValueError, OSError, KeyError, TypeError, UnicodeError) as error:
        print("Collection refused: " + str(error), file=sys.stderr)
        return 2
    print(json.dumps(result, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
