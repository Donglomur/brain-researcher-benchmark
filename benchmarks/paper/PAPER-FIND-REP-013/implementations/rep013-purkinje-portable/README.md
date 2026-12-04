# Purkinje paired-program source bundle

This self-contained source bundle serves existing task PAPER-FIND-REP-013. It preserves all ten released trees, 13 components, 21,116 branches, 12,603 author sections, 31 numerical fields, 16 integer/flag fields and 58 diagnostics. The primary score remains equal-cell branch-length RMSE in micrometres. The current scorer retains exact integer admission and corrected signed-bias arithmetic. It refuses a nonzero error whose MAE or RMSE rounds to zero, using `unsupported_derived_numerics`; exact-zero errors and representable subnormal aggregates remain valid. No historical result is regraded or promoted.

The numerical scorer is byte-identical to the corrected registered-runtime scorer. The paired executor, packet interface and artifact transport retain their public behavior with current pins for that scorer; other production dependencies are unchanged. The preserved relative layout allows the original PairExecutor API to work in this directory without the full repository. portable.py authenticates the entire source bundle before executing captured adapter bytes; it neither starts a controller nor reads scientific inputs.

Use CPython 3.11.6. Authenticate portable.py and SOURCE_MANIFEST.json against the independent release pins before running any package command. From this directory, the source-only command is:

```sh
python3 -I -S -B portable.py --manifest-sha256 REVIEWED_MANIFEST_SHA256
```

It constructs the existing API and reports A16/B18 and fixed scope. It does not grant execution, observe runtime availability, prepare data, or score a submission. [OPERATOR.md](OPERATOR.md) gives exact provisioning commands and the existing candidate-to-score API. [OPERATOR_PATHS.template.json](OPERATOR_PATHS.template.json) lists every required external provider and reference identity; null fields are unresolved inputs, not permissions.

The bundle contains software and immutable descriptors, never the article, official Rmd/excerpt, SWCs, empirical tables, private answers, models, runtime or operator authority. These remain separately provisioned. See [notices](components/purkinje-paired-execution/NOTICES.md) and [information exposure](components/purkinje-paired-access/ATTRIBUTION.md).

The image remains385454; current runtime/mount/whole-owner qualification is open. The external owner must own aggregate bounds and cleanup, and late grading requires separate trusted authority. Existing source tests do not prove those conditions. Donor mapping, H13 release discrepancy, historical radius conventions, and broader allometry, Sholl, spine and regional conclusions remain unresolved. Shared answer-bearing Sholl totals and the source-informed specification are disclosed. This is neither a blind paper-only task nor a demonstrated code-access benefit, improvement, full-paper result, or new benchmark.

Generated relocation/admission and numerical controls are supplied in test_portable.py. The numerical controls load the relocated executor, freeze invented complete five-product submissions, and score them against invented references through the public artifact API. They cover both signs of sparse underflow, exact matches, and uniform and sparse representable subnormal errors. They do not execute candidate code, Docker, models, scientific reconstruction or authentic private reference reads.

