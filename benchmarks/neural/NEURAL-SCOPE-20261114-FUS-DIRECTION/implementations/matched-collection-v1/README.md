# Complete FUS matched response collection

`collection.py` connects the existing complete nine-map packet producer to the
existing direction scorer's prediction ABI. It records `native_A` and `tools_C`
on exactly the same retained packet bytes, support labels and complete query
roster. It executes no participant, tool, provider or grader. This is operator
source construction, not an authenticated native-versus-tools result.

The operator must authenticate this component's release identity before import.
`SOURCE.json` describes its complete runtime closure. `capture_source` checks the
three existing source files before executing the captured delivery module. The
delivery module's unchanged private loader then pins and captures the scorer and
roster before executing them. No package installation or scientific library is
required; Python 3.11+ and the standard library suffice for these source controls.

## Preserved scientific scope

The existing scorer validates all 49 source records, the zero record `L-S45-R1`,
and all 20,622 declared source slots before collection. Its first eligible trial
in each of eight directions remains support; every other eligible trial remains
a query. Exactly 48 positive held-record folds are required, with 26 L and 22 P
records. Source metadata counts and supplied adjudication hashes are not proof
of actual arrays, biological identity or independently approved exclusions.

The original endpoint is equal-session eight-class balanced accuracy within
each of two macaques, then an equal mean of those two animals. Missing/invalid
predictions keep 180-degree angular loss and Brier loss 2 through the unchanged
scorer. This source does not supply a new endpoint, split, uncertainty method,
qualified baseline, benchmark ID, provider qualification or performance result.

## Operator interface and custody

Construct `Panel(intake, receipts, policy, manifest, packet_loader=...,
evidence_path=..., source_root=...)`. Intake and receipts are evaluator-private.
The loader is trusted operator code returning an existing immutable packet by
opaque query ID. `evidence_path` must be a new operator-private ordinary file in
an already prepared trusted directory. `source_root` names the implementations
directory containing the exact existing source closure; it is never selected by
a participant. The installed component defaults to its parent directory.

All 48 receipts, source counts, query IDs/order, qualification flags and aggregate
construction limits are admitted before any packet callback. Each original
packet is loaded once, checked against its receipt, and reused as the same bytes
for A then C. The collector checks exact public packet fields, the unchanged
producer context, class order, earliest support membership and stable support
bytes within each fold. Native PNG/mask/geometry correctness remains the pinned
producer's responsibility; a fabricated receipt cannot authenticate an image.

`open_next()` returns only the literal arm, opaque fold/query keys and common
packet bytes. Forward only the intended packet/context over the corresponding
participant transport. Never hand the Panel, its attributes, loader, evidence
file, source tree, private intake or operator result endpoint to participant
code. A fresh source slot is not proof that an external model/process/context
was reset. The operator must separately qualify that environment.

`request(raw_bytes)` accepts bounded strict JSON with exact fields:

```text
final:     {arm, fold_key, query_id, seq, action="final", probabilities}
tool_call: {arm, fold_key, query_id, seq, action="tool_call", tool_id, arguments}
```

The first sequence is zero in each slot. `native_A` permits only `final`;
`tools_C` permits the two actions above. A tool call names a frozen permitted ID
and an exact numeric/boolean argument schema. String arguments, executable or
callable operands, source paths, URLs and substitute packets are not part of the
protocol. This schema restriction cannot prove what the actual tool accesses.
The method returns an
operator-only dispatch containing the exact packet/source identity and declared
call limits. The source does not run the tool. After dispatch, the operator uses
`tool_result(raw_bytes)` with exact fields:

```text
{tool_call_id, tool_id, implementation_sha256, packet_sha256, result,
 stdout, stderr, status, elapsed_ns, compute_units, compute_unit, completion}
```

`status` is `success` or `failed`; stdout/stderr are complete strings, result
matches the frozen exact scalar schema, and consumption values are nonnegative
literal integers. Both supplied elapsed time and actual source dispatch-to-return
elapsed time must fit the declared call limit. The returned result/streams may
then be forwarded to the tools participant. Participants cannot submit this
operator endpoint through `request`. A bound identity or consumption declaration
does not prove the tool ran, used only the packet, or enforced a physical limit.

The `completion` record binds `tool_call_id`, `implementation_sha256`,
`packet_sha256` and the selected `runner_sha256`. It also contains
`state="completed"`, `termination_observed=true`, an integer `exit_code` in
0..255 and `reason`: `returned` with success/exit zero, or `tool_error` for a
completed tool-level failure. A missing, unbound, incomplete or runner-failure
record holds the whole collection. These are recorded runner claims whose
structure and bindings are checked; they are not verified physical termination.
Unsolicited/duplicate operator outputs are retained fully when possible and
terminally hold the collection. No-pending output cannot silently disappear.

The tool manifest has exactly `schema="fus_permitted_tools_v1"`, `tools`,
`compute_unit` and `runner_sha256`. The named compute unit must equal the policy's
unit and each result's unit. Each tool has exactly `id`, `implementation_sha256`,
`arguments_schema`, `result_schema` and `access`. Argument schemas map at most 32
names to `integer`, `number` or `boolean`; result schemas additionally permit
strings. `access` must explicitly declare `inputs="current_packet_only"` and
false values for `network`, `filesystem`, `private_inputs`, `learned_weights`
and `cross_query_state`. The dispatch retains these exact declarations. No extra
fields or nonfinite numeric values are permitted. This binds a declared strict
policy, not empirical source/host enforcement. Manifest selection
must independently review each actual tool's source and access policy. Strict
tools may compute only on the shared nine-map representation; source lookup,
network access, private targets/score, hidden original float arrays, cross-query
state and pretrained specialist weights are outside this interface. Such extra
information requires a separately declared augmented condition, not a relabeling.

## Explicit finite budgets

There are no scientific default limits. The operator must freeze every positive
integer limit before participant exposure. The `policy` has exactly `schema`
(`fus_matched_collection_policy_v1`), `construction`, `limits`, `arms` and
`compute_unit` (an explicitly named operator runner consumption unit).

`construction` contains `packet_bytes`, `total_packet_bytes`, `query_packets`,
and `deliveries`. Total packet bytes count the shared retained artifacts once;
both arms receive that same complete total. Deliveries count both arms. Each
arm's `construction_sha256` must match this identical shared policy, so mode-
dependent representations, support limits or initial construction budgets are
not admitted. Each arm also supplies `tool_calls_per_query` and
`tool_calls_total`: both are zero for native A, positive and finite for tools C.

The shared `limits` contains all of:

- `requests_per_query`, `requests_total`, `request_bytes`;
- `tool_result_bytes`, `tool_output_bytes_total`, `final_response_bytes`;
- `capture_bytes` for the complete durable JSONL encoding, including base64 and
  event envelopes, not just raw payload length;
- `query_elapsed_ns`, `call_elapsed_ns`, `arm_elapsed_ns`;
- `call_compute_units`, `query_compute_units`, `arm_compute_units`.

Request totals count the complete A/C panel including refused and late requests.
Elapsed arm time is the sum of source-observed active query durations; it is not
a CPU quota. Compute units are the operator runner's explicitly defined tool
consumption unit, not unmeasured model inference cost. The source directly
enforces admission/capture counts and refuses over-budget results. It cannot
interrupt a hung runner or physically enforce CPU, memory, network or provider
limits. Those remain false qualification flags and require a separately admitted
host/controller. Equal payloads/construction budgets do not establish equal
participant compute. No numerical limit in generated tests estimates an
authentic run's capacity.

## Failures, first-final behavior and durable evidence

Every accepted/refused request retains its exact raw bytes, hash and size in an
append-only, fsynced, chained JSONL record. Tool dispatches and complete raw tool
outputs, packet delivery identities, response failures, slot closures and final
output pins are retained. The complete serialized/base64 byte cost is charged.
Unknown actions, tool IDs, schema violations, wrong arms, stale/query-mismatched
sequences and excessive participant requests refuse before dispatch. The first
final or response failure closes that query-arm slot. Later requests cannot
replace it and are themselves recorded as refusals while the panel remains open.

Malformed/missing participant replies become omitted prediction rows, with raw
failure evidence. They retain the unchanged scorer's missing/invalid penalties;
no probabilities are invented and no query leaves its denominator. The operator
can record an absent model reply with `response_failure(reason)`. Explicitly
declared tool failure similarly closes the response slot as a failure.

Missing/corrupt packet inputs, wrong runner provenance/consumption, evidence or
operator transport failures hold the entire collection and prevent export.
`hold(reason)` records an operator infrastructure failure. A raw request/output
that cannot be retained fully within the evidence ceiling also holds the whole
collection; a hash-only or truncated record is never substituted. Previously
written evidence remains private and incomplete. If the filesystem cannot record
the hold itself, the raised `CollectionHeld` and retained original process output
are part of the operator failure evidence; no receipt or predictions are emitted.

`finish()` requires every expected query-arm slot to close. It records output
pins, fsyncs and re-reads the entire evidence file, checking inode, size and hash
before returning an explicitly unqualified receipt. `predictions(arm)` then
returns immutable bytes in the existing scorer list ABI, after verifying the
durable transcript again. No early or partial export is available. Source file
checks, private Python objects and file identity checks are not a process sandbox
or independently authenticated custody. Keep this source and its evidence under
the trusted operator throughout use.

## Generated controls and holds

Run from this directory after verifying `SOURCE.json`:

```sh
python3 -I -S -B test_collection.py
```

`FUS_SOURCE_ROOT` can name an exact trusted dependency mirror. `FUS_CONTROL_DIR`
can select a fresh retained control-output directory; otherwise a new temporary
directory is retained and printed. Tests preserve original output/failure files.
They use invented one-pixel images and all 49/20,622 logical source slots. Each
positive fold has eight support plus eight query rows, with all remaining slots
explicitly invented excluded fixture inputs: 384 queries per arm. This does not
reduce the authentic task or establish real exclusion approval/capacity. Separate
all-eligible arithmetic checks retain 20,238 queries and 40,476 A/C deliveries
without rendering or storing a giant fixture.

The unchanged scorer independently consumes the complete generated outputs and
checks all 48 folds, the zero-record census and exact missing-output losses.
Other controls cover source mutations, parity, complete admission, unknown and
wrong-arm calls, first-final semantics, strict bound tool outputs/consumption,
byte/count limits, full evidence retention, filesystem failures and transcript
tampering. They establish source behavior only.

All native-source, physical-clock/Run99 lineage, full-resolution provider,
reference competence, model exposure, context retirement, host/process/resource
isolation, protected execution and scientific qualifications remain false.
No authentic arrays, archive download, model/tool/provider campaign or original
paper reproduction is part of this component.
