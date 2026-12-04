# Raw finite sleep programme caller

This package supplies the cache-free raw caller missing from the published
feature programme recovery. It restores the actual finite registration adapter,
two-person producer lifecycle, raw input helpers and separate label grader from
the locally accepted NEURAL-007 route. The original relative source layout is
retained inside this component so the actual imports and individual file mounts
resolve together.

This is a current source integration. Its generated controls do not transfer the
historical native acceptance to these relocated bytes. The existing
[`registered-programme-v1`](../registered-programme-v1/README.md) feature and
model-output condition remains separate. The whole-night programme's
78-person/153-night scope, typed viewer and direct-observation conditions are
also separate; this package does not complete or replace them.

## Participant contract

One committed UTF-8 Python programme, at most 200,000 bytes, is invoked twice:

```text
python -I /program/program.py --input /input --out /output
```

Each fresh invocation receives all six training people and only its active query
person. The training roster is `train-001` through `train-006`, with
2,630 / 2,740 / 2,690 / 2,740 / 2,740 / 2,750 complete epochs, totaling 16,290.
Queries are `development-001` (2,780 epochs) and `development-002` (2,670 epochs).
All 5,450 query epochs are required. These are already exposed development people;
there is no blind-test or population-performance claim.

The 31 public file mounts per invocation are:

- For each training person: `/training/raw/<id>/manifest.json`, `signals.npy`,
  `clock.npz`, and `/training/labels/<id>_labels.npz` (24 files).
- `/input/raw/manifest.json`, `signals.npy`, `clock.npz`, and `/input/case.json`
  for the active query only (four files).
- `/public/tools/packet_io.py`, `schema_features.py`, and `fixed_rf.py` (three
  optional source helpers). Isolated Python requires loading these explicit paths.

Signals are C-order little-endian float64 volts, shaped `(3, epochs * 3000)`, at
100 Hz: EEG Fpz-Cz, EEG Pz-Oz, horizontal EOG. Clocks contain every 30-second epoch
start plus elapsed-hour and wall-clock sine/cosine values. Unknown/movement
training labels remain `-1` with `score_mask == (stage >= 0)`; they do not crop the
recording. No engineered feature archives, fitted models, YASA caches, other
query person, query labels or private scoring masks reach the candidate.

Whole-night future context within the active person is allowed. Any supervised
fitting or tuning must use training people only. Fresh process, scratch and output
state prevent candidate state from carrying between people; no hostile host
operator protection is claimed.

Write one ordinary stored/uncompressed `predictions.npz`, at most 400,000 bytes,
with exactly `class_order = ['W', 'N1', 'N2', 'N3', 'R']`,
`<case_id>__epoch_id` in canonical chronological order and
`<case_id>__probabilities` shaped `(epochs, 5)`. Probabilities must be float32 or
float64, finite, in `[0, 1]`, and sum to one within absolute `1e-6` in float64
arithmetic. Missing/extra arrays, compressed/object arrays, wrong identities,
missing epochs and malformed probabilities are rejected without repair.

Both producers and their holder/output resources must be removed and both
outputs committed before trusted grading. The unchanged numerical grader validates
both complete submissions and saved YASA/RF comparators before one private target
loader. It reports equal-person fixed-five-class macro-F1, per-person metrics and
signed comparator differences. Ties choose the first fixed class; an absent and
unpredicted class contributes zero F1. Query unknown/movement labels are masked
only during grading. Saved comparators are descriptive grader-only references,
not fresh inference or candidate inputs.

## Source identity and external prerequisites

[`PROVENANCE.json`](PROVENANCE.json) records all 61 original registration members,
the accepted finite scope, exact recovered identities and omitted working-history
members. Original raw and registration freeze bodies remain under `historical/`.
The current runtime and registration `FREEZE.json` files bind the new source
closure; they do not overwrite the old record. `SOURCE.json` inventories this
published package.

The scientific adapter, packet readers, reference method, case descriptors,
candidate mounts, probability schema, score and lifecycle remain unchanged.
The transport and scorer now require an explicit reviewed local Docker endpoint
instead of a personal socket literal. The outer caller validates `docker_host`
before importing transport; current nested source pins follow that change.
The registration adapter binds the exact current raw caller and freeze.
The operator report's scope describes this raw condition; the original scope
text is retained in provenance with its original asset metadata identity.

No raw arrays, training/private labels, saved predictions or historical run/log
bodies are bundled. [`EXTERNAL_PREREQUISITES.json`](EXTERNAL_PREREQUISITES.json)
names the exact training/development export receipts and independent completion
reviews required by the original profile. An operator must provision authentic
inputs and those exact evidence bodies at their component-relative paths.
Missing evidence is a refusal, not permission to synthesize a receipt or silently
use a different source. No download or preparation mechanism runs automatically.

## Operator entry

The actual adapter is
[`authoring/neural007-cachefree-source-20261105/finite-registration-source-v1/adapter.py`](authoring/neural007-cachefree-source-20261105/finite-registration-source-v1/adapter.py).
The example describes the interface and grants no execution authority:

```sh
python3 "$COMPONENT/authoring/neural007-cachefree-source-20261105/finite-registration-source-v1/adapter.py" \
  --program "$COMPONENT/OPERATOR_PROGRAM.py" \
  --review "$COMPONENT/OPERATOR_REVIEW.json" \
  --output "$COMPONENT/artifacts-build/FRESH_ATTEMPT" \
  --other-reserve-bytes "$CURRENT_OTHER_RESERVATIONS"
```

The review must bind the current registration/raw freezes, the programme, the
actual plan, fresh output, explicit local `unix://` Docker endpoint and latest
closed shared sleep-family cost. Historical lower bounds are not new budgets.
The fixed Docker executable, immutable participant image, no-network policy,
source checks, original deadline and full failed-attempt charges remain.
Each candidate gets 480 seconds, 2 GiB, 2 CPUs and two numeric threads. The
concurrent holder has 128 MiB and 0.25 CPU. Scratch is 64 MiB, output tmpfs 8 MiB;
the separate grader has 60 seconds and 2 GiB. The whole attempt is 1,200 seconds,
including 60 seconds reserved for cleanup; durable artifact reservation is
16 MiB. The original 15 GB free-space floor and separately bound capacity
amendment remain. These checks do not replace current resource admission.

The adapter calls the real raw dispatcher in the same process, preserving the
original clock and observed preflight directory identity. A failure can create a
charged preflight receipt; retain it and ownership evidence. There is no automatic
retry. Native runtime/isolation/cleanup qualification of this current package and
fresh resource admission are still required before a new scientific run.

## Generated controls

With Python 3.11+ and an already installed NumPy:

```sh
python3 -I -B tests/test_raw_finite.py -v
```

Run from this directory. Controls exercise the actual raw grader with invented
complete 5,450-row submissions, exact class/identity validation, private-loader
ordering, malformed and wrong submissions, comparator failure, source closure,
raw mount isolation and producer failure ordering. Small NPY headers verify raw
geometry without creating whole-night arrays. Mocked lifecycle controls do not
establish container isolation. No authentic signal/label input, reference fit,
model call, container launch or scientific performance measurement occurs.
