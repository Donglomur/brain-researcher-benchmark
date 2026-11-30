# APCx one-shot numeric observation and answer

This operator-owned bridge supplies the missing **complete numeric observation**
channel for the deposited-label task. It sends one deterministic JSON message,
reads one EOF-terminated JSON answer, and emits the existing
`apcx-candidate-session-result-v1` response. It opens no owner packet, fits no
decoder, launches no participant, and contacts no model provider.

The [typed viewer](../typed-count-viewer-v1/README.md) and its
[stdio transport](../typed-count-stdio-v1/README.md) remain unchanged. This numeric
arm exposes exact counts together; the viewer exposes count images through typed
actions. They are different representations of the same permitted episode.
Sharing source evidence does not by itself establish matched model context,
compute, action budgets or an empirical direct-versus-tool comparison.

## Complete permitted observation

Input is exactly one already authenticated `apcx-one-public-session-v1` episode.
The unchanged, hash-pinned
[`episode_boundary.py`](../deposited-label/episode_boundary.py) validates the
profile, identical public documentation, opaque identities, support and query
schemas. The outgoing `episode` is a detached complete copy: every channel,
every trial in every supplied split, all 90 integer bins, and every permitted
calibration/development label are retained. There is no smoothing, feature
selection, subsampling, query-dependent scale, aggregation or zero padding.

The window remains **[0.5,5) seconds**, with 90 half-open 50-ms bins. The first
500 ms is unobserved. The target is the deposited `Total_pulse` label, **not
independently verified physical odor delivery**. Query labels, physical command
diagnostics, owner paths, animal/date identities and undeclared metadata are
rejected by the closed episode schema.

`condition_support` explicitly identifies `matched` (16 calibration / 8
development trials) or `full_calibration` (all supplied support for that
session). Query signals and channel identities stay unchanged. The two evidence
conditions must be reported separately; do not pass another condition or another
session into the participant's context.

The existing complete scope stays 43 sessions, 383 session-unit pairs, 10,831
released trials and 95,072 trial-unit rows, with the same 2,199 protected queries
per condition. All 900 physically unresolved trials, including 165 protected
queries, remain in their existing support. This adapter cannot filter them: their
owner-only disposition is neither read nor exposed. The paper's 42-session
discrepancy and all seven physical/QC/chronology/lineage holds remain.

## Trusted-host protocol

```sh
python3 -I -S -B bridge.py \
  --episode /operator/one-session.json \
  --episode-sha256 CANONICAL_EPISODE_SHA256 \
  --max-observation-bytes 1048576
```

The optional operator-only `--source-root` names the sibling implementations
directory. It cannot bypass the exact boundary source pin. The supplied episode
hash must originate in authenticated preparation, not from the participant.
The episode path, command line, source root, process object and other episode
files are operator resources, not participant tools.

1. Read the first stdout JSON line, schema
   `apcx-direct-count-observation-v1`. Its `episode` is the complete numeric
   context and its remaining fields explain the geometry and answer protocol.
2. Deliver that complete message to one fresh participant context. The host must
   enforce the selected no-tools policy and context/token capacity. This bridge
   does neither and has no provider integration.
3. Write exactly one JSON object to stdin and close stdin. For example:

   ```json
   {"schema":"apcx-direct-count-answer-v1","episode_sha256":"CANONICAL_EPISODE_SHA256","records":[{"case_id":"QUERY_ID","count":7.5}]}
   ```

   The actual list must contain **every** query exactly once. No markdown fence,
   second object, duplicate key, extra field, missing/unknown/replayed query,
   boolean, nonfinite or nonnumeric prediction is accepted. Finite negative
   predictions remain unchanged for the existing scorer's later lower clipping.
4. Natural exit 0 and the second stdout line,
   `apcx-direct-count-finish-v1`, provide the original seven-field `response`.
   Store only that response at `<condition>/<session_id>.json` for the
   [existing assembler](../deposited-label-score-v2/README.md).

A malformed or incomplete answer ends this attempt with status 2 and a generic
stderr error. It does not start a correction loop or accept a replacement. Two
JSON objects are trailing data, even if the second would be valid. The host must
preserve failed attempts and must not silently restart the same case until it
obtains a successful answer. All 86 responses are still required by the unchanged
assembler before either complete condition is scored. This process completes
one session, not a successful subset of the cohort.

The complete observation, including its terminating newline, must fit the
operator's explicit byte limit. Insufficient capacity is rejected before any
stdout message or participant input read; nothing is cropped to fit.
`--max-observation-bytes` must be positive and no larger than 2 MiB + 16 KiB.
This is **byte admission, not a token estimate or context-capacity certificate**.
The input episode is bounded at 2 MiB and the entire answer at 65,536 bytes.
The answer is read once up to that bound plus one byte. The host owns timeouts,
process cleanup, full transcript capture and storage/context isolation.
Broken pipes or short writes fail; a partial failed stream is never a valid
complete observation or final response.

## Source and generated verification

`SOURCE_BINDINGS.json` records the immutable source revision, runtime
dependency, inherited test import closure and three authored file identities.
Only Python's standard library is required by this bridge. No runtime install,
scientific data or model access is part of this component.

```sh
python3 -I -S -B test_bridge.py
```

A private staged checkout may set `APCX_IMPLEMENTATIONS_ROOT` to the sibling
implementations directory. The generated controls exercise the actual entrypoint,
a real interpreter/stdin/stdout exchange, every unit/bin including maximum int32
counts, exact byte boundaries, complete support, leakage rejection, one-answer
failure semantics and unchanged response bindings. The full assembler fixture
contains 43 sessions, 383 session-unit pairs and both complete 2,199-query sets,
with 688/344 matched and 6,482/2,150 full-support totals. Only the assembler's
file-to-JSON reader is replaced with generated in-memory responses; ordinary
filenames and its full path-set/envelope/coverage checks execute. This invented
fixture is not the authentic 95,072-row population and supplies no scientific
performance result.

Primary context is retained in the unchanged
[official-input specification](../deposited-label/ORIGINAL_INPUT.md): the
[Nature Communications study](https://www.nature.com/articles/s41467-026-72445-1)
and [Figshare version 1](https://doi.org/10.6084/m9.figshare.31792705.v1), canonical
file 62893717. The source and data are not reacquired here. Byte conservation and
generated controls do not establish physical delivery, native understanding,
an admitted host/provider, scientific readiness or a new benchmark.
