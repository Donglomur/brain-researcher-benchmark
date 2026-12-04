# Selected Churchland producer and submission comparison

The current source interface selects `bridge.py` → `producer.py` →
`../source-endpoints-v2/endpoints.py`. Both dependencies are checked against their
exact SHA256 and executed from the authenticated byte capture. The registry's
`runtime_manifest` selects this package's `manifest.json`; it retains the old
full200/400 runtime as separate historical source. Generic run, score and program
execution remain disabled. These are trusted operator source interfaces.

The predecessor producer and bridge still bind endpoints v1. That version can
leave Fortran-order reconstruction masks untrimmed because reshape edits touch a
temporary copy. It can also overflow reductions of finite, representable R²
scores. This successor selects the existing v2 correction throughout the source
producer, packet scorer and numerical CLI. It retains the original first/last-zero
trim rule, disconnected-hole behavior, zero-cut behavior, XY pooling, original
folds, repeat and trial weights, and population SD. The condition-average packet
and producer summaries use the same stable equal-weight reducer; descriptive
SEM uses the unchanged fold width and population/sample SD relation. It does not clip scores or
drop trials. Unrepresentable R² and empty held-out support still refuse.

All original producer, bridge, endpoint and runtime files are unchanged. The
manifest records their exact predecessor identities. Source preparation/packet
pins identify the successor: an old preparation receipt must not be relabeled to
pass its source check. No historical observation or receipt was regenerated here.

## Operator entries

Use `producer.py` for the same explicit original-array preparation and Python
producer APIs documented in [the predecessor](../source-producer-v1/README.md).
Use this directory's `bridge.py` for the same complete frozen packet comparison
arguments documented in [the predecessor bridge](../submission-bridge-v1/README.md).
Both follow the repaired endpoint binding. The bridge also dispatches the exact
existing endpoint commands through that same binding:

```sh
python3 -I -B benchmarks/paper/PAPER-paper-method-add-002/implementations/source-interface-v2/bridge.py score-reconstruction \
  --input /operator/reconstruction.npz --cut-bins 2 --summary /operator/reconstruction.json
python3 -I -B benchmarks/paper/PAPER-paper-method-add-002/implementations/source-interface-v2/bridge.py score-fig2 \
  --input /operator/predictions.npz --recipe source_code_ridge1 \
  --summary /operator/summary.json --private-details /operator/details.npz
```

These inputs include operator-owned targets and masks. They are not participant
views, and the numerical commands are not a sandbox or complete scientific
admission. The original complete packet comparator retains its exact validation,
private target recomputation, explicit source roster and unknown scientific
decisions. The producer still requires independently supplied decompositions;
this integration does not fit models automatically or supply missing references.

## Generated checks and remaining limits

```sh
python3 -I -B benchmarks/paper/PAPER-paper-method-add-002/implementations/source-interface-v2/test_selected_entry.py -v
```

The controls call the maintained `neurobench.cli.runtime_manifests` resolver,
execute its actual registry-selected manifest/bridge, authenticate
its closure, check producer and CLI mask-layout equivalence, source trimming and
empty/nonbinary refusals, finite summaries and true overflow, full original
straight/curved fold coverage, full 20 × 2-half × 12-condition summaries,
tampered indices/source refusal and predecessor
receipt rejection. They use invented arrays and perform no fitting. Scientific
data, weights, references and participant runs are not included.

The maintained resolver selects this source interface, but the central generic
`run`/`score` admission check still refuses it. An operator explicitly invokes the
selected entrypoints above after separate resource/data admission. The optional
`decoder-audit-v1` sidecar and all frozen predecessor commands still select their
historical v1 dependencies; this successor does not claim to migrate that sidecar
or reinterpret its evidence. Current source consumers must use the selected
manifest, not invoke an old package path.

The original Churchland component/reconstruction/decoding family stays intact.
Native component/gauge interpretation, original rank/mask/seed and comparator
references, paper/code OLS/ridge/window differences, independent complete fit
verification and protected paired execution remain unresolved. Neither this
source selection nor generated controls establish reproduction, improvement,
SOTA, a smaller replacement benchmark or scientific readiness.
