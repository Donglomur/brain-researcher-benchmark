# N095 count-view policy for the injected provider Bridge

This component lets the existing base image/action `Bridge` understand the
original N095 count-view transport. It supplies the task's action schema and
validates instructions, observations, acknowledgments and terminal frames. It
adds no HTTP client, SDK, credentials, model call, launcher, renderer, scorer or
new benchmark registration.

The operator explicitly supplies `Policy` as the trusted `policy_factory` to
`NEURAL-007/implementations/viewer-provider-v1/provider.py`. The default N007/N077
policy path is unchanged. Participant JSON has no factory or module-selection
field. The new profile uses the **base Bridge's single visible final action**;
the separately implemented current-turn reasoning route is not qualified for
N095 by this component or by forwarding a constructor keyword.

## Original participant boundary

The original `participant-transport-v1/transport.py` owns the `!II` length
prefix, JSON/PNG framing, transport limits and projections. The new policy
imports those authenticated definitions, including the original viewer
definitions. It never constructs `viewer.Sources` or `viewer.Packet`, reads
arrays or target operands, or executes candidate analysis code. NumPy is an
existing import-time dependency of the unchanged viewer; it is not used by the
new policy to analyze signals.

The original instructions offer all 748 training and 258 query cases, all 40
held-in unit IDs, the ordered query IDs and declared transport limits. Both
cue-only and neural observations retain their **exact original PNG bytes**.
The neural PNG contains the four-by-forty processed uint32 count table. The
cue-only PNG retains its original cue rendering. Neither image is replaced
with a text summary, reconstructed data array, resized image or crop.

Only the original scalar metadata travels beside the image: case ID,
condition, context, nominal interval and elapsed clock, plus view/split/index.
Training alone includes `tp_ms` and its original fold. Query target/fold fields,
raw count arrays, Go time, response-dependent masks, private grading reports
and opposite-view history are rejected rather than forwarded.

| Action | Original behavior |
| --- | --- |
| `{"op":"show_train","index":0}` | View one offered training case, index 0–747. |
| `{"op":"show_query","index":0}` | View one query, index 0–257; browsing and revisits remain available. |
| `{"op":"answer","case_id":"dmfc-…","prediction_ms":850.0}` | Submit the next viewed query's first immutable answer in original order. |
| `{"op":"finish"}` | Finish only after all 258 accepted answers. |

Visiting every training case is optional. A finite negative prediction remains
valid. The policy checks the exact source projection, population sizes, allowed
types, image commitment, full representation and stable revisited observation.
It advances `accepted` only after the original exact acknowledgment; a proposed
answer alone does not advance state. The original `count-viewer-v1.Session`,
journal/replay and collector remain authoritative. This policy cannot issue a
scientific completion certificate or replace those admission steps.

## Reused provider behavior and capacity

The shared Bridge still owns response parsing, full visible history, image
delivery, provider byte/token/turn bounds and durable request/response receipt
callbacks. It retains the complete within-view sequence without truncation,
summaries or rolling-memory substitution. Existing sender, token-bound and
receipt failures end the Bridge without retry or an emitted replacement action.
Exact request/response retention before action emission remains the production
callback contract; the compact fake test sink below does not satisfy it.

The constructor refuses a provider budget offering fewer than 1,006 images or
1,265 turns before callbacks. These values cover one unique pass over 748
training and 258 query images, 258 answers and finish. They are **not** a maximum
when revisits occur, a requirement to visit all training cases, or a measured
provider feasibility result. Original transport action/image/output/time limits
are separately validated. The unchanged Bridge checks each actual complete
history/request, token bound and cumulative byte allowance before dispatch.
Full-history retransmission can be expensive, and observed capacity remains
unqualified. The existing 1,500-image service bound, request bound and any
separately used Sender's smaller ceiling are not lifted or relabeled here.

The trusted caller must use fresh Bridge/Policy objects and distinct original
episodes for the two views. Matched model, instructions, tool policy and declared
budgets require operator custody. Single-use local objects and an API request
with tools disabled do not prove remote context reset, absence of hidden tools
or native neural understanding. There is no trusted network launcher or new
provider-admission record in this component.

## Source bindings and existing admissions

`SOURCE_BINDINGS.json` authenticates exactly six local bodies: the changed
shared `provider.py`, its unchanged legacy `policy.py`, original N095 transport
and its binding, and original count viewer plus its source manifest. The
captured original transport binding is checked against the captured viewer and
source manifest before execution. An AST check permits replacement only of the
original `v=load_viewer()` startup assignment: the captured original viewer is
injected there, and all transport/viewer function bodies stay unchanged. This
avoids executing a self-consistent on-disk substitution after source capture;
it does not claim protection against a hostile host. Packet/render/scoring
source modules are not imported by this policy's construction path.

The shared hook changes its source identity. The current N007 integration,
reasoning, finite-workflow and epoch consumers must be rebound in dependency
order without changing their behavior. The legacy policy and N077 Sender stay
unchanged. Historical freezes remain historical evidence. Maintained ownership,
CI enrollment and final publication checks are separate publisher work.

The original N095 `cross-access-pairing-v1` admission requires the original
transport source and complete original custody schema. A future provider
launcher cannot present synthetic or new provider receipts as that transport's
receipts. Any real integration needs an explicit, separately authenticated
provider-custody admission before unchanged protected loaders. This source
component does not bypass the closed, ungraded programme or existing paired
comparison barriers.

## Generated controls and scientific limits

Run the source controls with an existing Python 3.11 environment containing
NumPy, from the complete source layout:

```sh
TMPDIR=/path/to/owned-test-scratch python -I -B benchmarks/neural/NEURAL-095/implementations/provider-policy-v1/test_provider_policy.py
```

The explicitly supplied scratch directory must already exist, belong to the
caller and permit no group/world writes. The source-mutation control creates
and cleans only its own temporary child there and checks cumulative fixture
writes stay within 1 MiB.

The full generated test drives the unchanged original `Session` through all
258 query answers in each of two fresh view contexts using an injected fake
sender. It exercises optional training, revisits, ordered first answers and
negative predictions. Blank generated 1400×820 RGB PNGs test framing and exact
image preservation; they are not authentic scientific renderings. Other
controls cover typed projections, query leakage, wrong identities, malformed
frames, stale/missing source pins, invalid provider outputs, callback failures,
capacity refusal and invalid trusted factories.

The fake sender/sink retain streaming hashes, counters and bounded summaries,
not quadratic request transcripts. The test reports cumulative bytes processed
in memory separately from retained evidence. Production receipt custody is
unchanged. These controls make no paid calls and establish neither original
data admission nor provider or scientific qualification.

The scientific unit stays one exposed animal/session, Haydn20161211. The
original 748/258 split, 154 excluded split-none rows, five training folds, 40
units and strictly pre-Set half-open bins `[-200,-150,-100,-50,0)` ms are
unchanged. The original primary endpoint remains MAE of released `tp_ms` over
all 258 cases, alongside original RMSE, eight-context macro MAE, condition and
context reports, five references and paired arithmetic. This component adds
no population inference, SOTA result, paper improvement, native-understanding
finding or causal tools-only comparison. Every existing scientific hold stays
in force.
