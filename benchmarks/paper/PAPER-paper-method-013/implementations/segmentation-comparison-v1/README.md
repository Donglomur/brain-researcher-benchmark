# Paired original-panel segmentation comparison

This operator component compares two complete assembled segmentation outputs against the same authenticated original DeepCaImX manual ROI panel. It retains all ten videos, every method's TP/FP/FN and precision/recall/F1, and every candidate-minus-baseline F1 difference. The primary paired diagnostic is the equal mean of all ten video differences. Pooled ROI-count F1 cannot replace that endpoint.

The existing source-panel scorer measures one segmentation method. The existing initial evaluator compares multiple methods with traces and runtime receipts. This component supplies the missing paired segmentation-only route through the original MAT source-authentication boundary. No trace array or invented runtime is needed for this comparison.

```sh
python compare.py --source-root /operator/author-source \
  --reference /operator/reference/reference.json \
  --baseline /operator/baseline/prediction.json \
  --candidate /operator/candidate/prediction.json \
  --output /operator/fresh-comparison.json
```

Inputs use the existing `deepcaimx-roi-reference/v1` and `deepcaimx-segmentation-predictions/v1` manifests described in `../source-panel-v1/SOURCE_PANEL.md`. Baseline and candidate require distinct method IDs; identical implementation identities are permitted for identity controls. Both manifests must name the exact captured reference-manifest digest and the same original policy, video IDs, depths, frame labels, spatial coordinates and complete 488×488 fields. A supplied baseline is a designated comparison role. Its label, implementation string and score do not authenticate native author execution.

All three source dependencies are captured and byte-authenticated before execution. Only the four top-level filesystem-import statements in the pinned source-panel module are replaced with its already captured evaluator. Numerical and validation function bodies remain unchanged; the ROI-source descriptor is captured once rather than reopened by that module's convenience loader. See `SOURCE_BINDINGS.json` for exact identities.

Reference and prediction manifests are captured once. For each video, the original MAT is authenticated and decoded once, the cached target snapshot is checked against that original, and both methods are scored against the identical target. Only one video's target and one prediction are retained at a time. The unchanged strict IoU >0.5 rule, first-declared-prediction tie behavior and refusal of ambiguous shared matches remain. Empty prediction stacks are valid zero detections; missing videos are errors. Late failures cannot publish a partial-panel success. The output path must be fresh, and serialization completes before it is created.

The report records input/source digests and actual NumPy/SciPy versions. Manifest and complete-report JSON each have a 1 MiB bound. Existing array helpers capture complete NPY/MAT payloads; this command is not a hard memory, time or file-size sandbox. The operator must admit the actual array extents, generated output and external runtime before authentic use. Generated tests use a much smaller explicitly budgeted fixture design; that does not qualify native resource use.

`compare(..., dependencies=...)` is an internal generated-control seam and labels reference authentication as unestablished for injected dependencies. The ordinary command uses the fixed captured dependency closure. Tests patch source identities only for explicitly invented MAT/NPY fixtures, then exercise real parser and metric functions:

```sh
python -m unittest discover -s tests -p 'test_comparison.py' -v
```

The published F1 0.847 and SD 0.037 remain reported literature values, separate from both supplied-method results. There is no paper-win decision, confidence interval, effect threshold or readiness promotion. Eight donors support ten videos; video SD is descriptive and cannot substitute for donor-aware uncertainty. Movie/crop/frame mapping, native checkpoint/assembly equivalence, baseline competence, public-target exposure, protected execution and matched access/budgets remain unresolved. Trace accuracy and runtime remain separate required endpoints for broader denoise/detect/demix claims. No authentic arrays or trained models are distributed by this component.
