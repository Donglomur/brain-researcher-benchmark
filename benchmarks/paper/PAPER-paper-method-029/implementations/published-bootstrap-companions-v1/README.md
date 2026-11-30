# Published Figure 2 bootstrap companions

This additive reporter derives all 72 source-bootstrap companions from the authenticated publisher pair table. It reuses the pinned publisher reader, continuous pair comparator and corrected evaluator kernel. The component covers 20 directed nonself subject pairs, six ROIs, two methods and both pattern/profile endpoints: 480 pair-axis values and 24 groups, each with a bootstrap mean and the source 2.5/97.5 percentiles.

Run with an existing compatible NumPy environment:

```sh
python bootstrap_companions.py --source-csv /path/to/43588_2025_826_MOESM4_ESM.csv --output /fresh/path/companions.json
```

Add `--replay /path/to/normalized-result.json` to compare a complete replay in the existing `published-reference-v1` normalized-result format. All 480 pair differences remain in `pair_comparison`; the 72 companion differences cannot hide cancelling pair errors. Missing or undefined support is rejected before bootstrap computation. The output path must be fresh. Input bytes and all three dependency bodies are captured and authenticated before dependency execution; the continuous module's top-level path loader alone is replaced with the captured reader. Its numerical and admission functions are unchanged.

`derive_companions()` also accepts generated in-memory controls, which never receive publisher authentication. The command records the authenticated input and dependency hashes, the installed NumPy version, the fixed source sampling recipe and the scientific limitations. `SOURCE_BINDINGS.json` records the frozen source identities. No source table or author plotting code is redistributed by this directory.

The source algorithm resets legacy NumPy `RandomState(42)` for each group, draws source then target with replacement in the original first-occurrence orders, rejects self-pairs after both draws, and accepts 20 pairs in each of 1,000 replicates. The author computes each replicate with pandas `Series.mean()`; the reused kernel uses NumPy `mean()`. Exact equality of the reductions and percentiles must be established separately against the authenticated, unchanged `aggregate_results` function in the selected NumPy/pandas/joblib runtime. A seed alone does not establish RNG or historical runtime parity. Any numerical mismatch blocks that parity claim; this component adds no tolerance to conceal one. The original function's `n_jobs=-1` must be constrained by an explicit sequential joblib backend when performing that separate validation.

The generated controls are runnable with:

```sh
python -m unittest discover -s tests -v
```

They cover complete support, an independent integer-index sampler, RNG and ordering substitutions, replacement and self-rejection, late-panel omission, invalid values and denominators, identity and cancelling pair changes, global RNG preservation and byte/provenance tampering. The separately retained authentic-source oracle proves selected-runtime arithmetic only; it does not replace these adversarial controls.

These outputs are descriptive source-reproduction summaries. Twenty directed dyads share five people, so these bars do not provide independent-subject uncertainty for improvement. Aggregate agreement cannot authenticate original fMRI, noise ceilings, masks, fitting, normalization or submitted computation. Native lineage, matched code-access arms and budgets, protected evaluation, meaningful effects, valid uncertainty, historical numeric targets and scientific qualification remain unresolved. No readiness flag, pass threshold, win scalar, scientific reproduction claim or improvement claim is introduced.
