# Current MotorMINT source inspection

Use the explicit
[current inspection binding](../../../integrity/current-closures/numeric-motormint/CURRENT_INSPECTION.json)
to inspect the repaired source for this [existing task](../task.json).
The [historical package guide](../implementations/paper-method-011/full-motormint-v1/README.md),
`SOURCE_MANIFEST.json`, `RUNTIME_MANIFEST.json` and `RUNTIME_BINDINGS.json`
retain their original contents. The separate current binding names the five
reviewed replacements: `run.py`, `central_sources.py`, the numerical scorer,
the phase-column recipe validator and the case-scoped uncertainty reporter.
It does not rewrite the historical source record.

Run from the repository root with Python 3.11 or later and the standard library,
on a POSIX host supporting `O_NOFOLLOW`, `O_DIRECTORY` and nonblocking file opens:

```sh
python3 -I -S -B \
  benchmarks/paper/PAPER-paper-method-011/implementations/paper-method-011/full-motormint-v1/run.py \
  --source-bytes 1923 \
  --source-sha256 95a5fc6537018b06b9f5924b9dbe88f0de6466e6976308a0000b13dc18c85e43 \
  --current-source-binding "$PWD/benchmarks/integrity/current-closures/numeric-motormint/CURRENT_INSPECTION.json" \
  inspect
```

With this option, `--source-bytes` and `--source-sha256` authenticate the current
inspection-binding file, which in turn identifies the historical manifest and
the exact replacements. The values above belong to this reviewed revision.
Do not silently refresh them from a changed file. The explicit binding path must
be absolute and pass the command's ordinary-file and non-following path checks.

Inspection captures all 62 selected public source files, verifies the 39 runtime
bodies within that set, and checks the declared nine datasets, 17 analysis modules
and 17 scientific gates. Its report distinguishes historical manifest identities
from the current numerical-scorer, phase-recipe and uncertainty-report replacements. These counts
describe source scope, not verified datasets or completed analyses.

The recipe repair requires circular metrics on the original phase dimensions
and linear metrics on non-phase dimensions. It does not authenticate native phase
units, branch cuts, interpolation or source-data parity. The exact predecessor
validator is retained in the [phase-repair history](../implementations/behavior-recipe-v1/historical/bindings.before-phase-repair.py).

The uncertainty reporter joins every requirement to its own case, target, kind
and policy commitment. Two cases may reuse a local label such as `paired_gain`;
a complete result in one case cannot satisfy a missing or unscorable result in
the other. Duplicate requirement or assessment labels within a case fail instead
of selecting the last value. Existing local-label summary fields remain, with
`required_uncertainty_requirements` and `incomplete_uncertainty_requirements`
adding the corresponding case and target identities. Reported uncertainty rows
also identify their case. These checks establish report consistency, not a
successful bootstrap or a scientifically qualified improvement.

This binding is **inspection only**. The command rejects its use with `prepare`,
`run` or other execution commands before opening a protected review. Historical
run-route preflight is explicitly reported as not selected for this binding;
successful inspection does not qualify that route. Inspection does not open
deferred dependency bodies, original neural data, protected references or model
files, and does not run the scientific pipeline or native methods.

The supplied deployment remains disabled. The report retains
`scientific_execution: false`, `qualified: false` and `execution_authority: false`.
Original inputs, references, author-code rights, native isolation, runtime and
resource evidence still require the qualifications described in the
[deployment contract](../implementations/paper-method-011/full-motormint-v1/DEPLOYMENT_CONTRACT.md).
The source repair and inspection interface add no benchmark, empirical result or
execution authority.
