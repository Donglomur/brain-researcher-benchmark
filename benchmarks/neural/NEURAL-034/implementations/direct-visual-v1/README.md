# NEURAL-034 complete direct visual source

This operator component constructs a fixed visual observation and captures one supplied final response for the existing combined calcium-and-behavior context task. It reuses the original pinned fold loader, raster renderer, case identities, and common grader output schema. It adds no participant API, model call, scorer, learned prediction, or scientific qualification. Actual seven-fold delivery has not been qualified.

## Scientific support and limits

A scored case is one 30-second held-mouse window. A fold is one held mouse and **one fresh participant context**. Its full panel contains 120 labeled training-window images from the other six mice and 20 unlabeled query-window images from the held mouse. Thus seven folds require 140 images per fold, 980 image exposures, and exactly **140 scored cases/probabilities**. The 840 training exposures repeat training windows across folds; they are not additional independent test cases.

The target is experimental context: original `cxta` is A/0 and `cxtb` is B/1. It is not freezing behavior, memory strength, or a causal mechanism. Every image displays the same permitted observations as the existing task: all 300 samples of 12 selected author-processed astrocytic calcium traces and 300 aligned binary behavior observations, sampled at 10 Hz at centers 0.05 through 29.95 seconds. The original conversion already processed/interpolated released traces. This component adds no filtering, resampling, normalization, or fitted transformation. Rendering preserves these observations as fixed raster views, with inevitable loss of numerical precision.

The aligned behavior proxy is an observed covariate loaded from a separately released context/session behavior file; it is not computed from the context target. The converter obtains the target separately from its protocol context labels. Its event provenance and freezing polarity remain unresolved (the notebook and helper disagree), as do context/day ordering and whole-session preprocessing. Behavior alone may predict context. This is therefore the original combined signal-and-behavior task, with no claim of neural-only understanding or causal memory. These historically exposed seven-mouse observations do not establish novel held-source generalization.

Direct visual access and numerical/program access can use the same original windows, labels, held-mouse splits, and outcome metric. They differ in representation and computational access; their difference would not identify a tools-only causal effect. No software test is native-understanding evidence.

## Public projection and capacity

`presentation.py` authenticates the externally selected `SOURCE.json`, its five companion files, and the existing dependency closure before accepting an original fold packet through the existing viewer loader. The complete packet pin, six-array shapes, balanced training labels, original ordered query IDs, and finite observations remain enforced by that loader. No protected-target or reference path is accepted by this component.

Before participant projection, the operator must freeze one selection shared by all seven folds. It specifies one gain for every cell/window/fold, an image-count/dimension/encoded-byte capacity, preparation time, and declared inference wall time, output-token limit, and response-byte cap. The latter inference declarations are recorded, not enforced or attested by a provider here. The capacity declaration is a caller limit; it does not establish any current model's image, token, context, or resolution support.

The first rendering pass measures all 140 images privately. Each is exactly 1400 by 820 RGB pixels. The receipt gives image count, dimensions, total pixels, PNG encoded bytes, observation-manifest bytes, and their sum. These are raw PNG plus UTF-8 manifest bytes, not provider transport/base64/token overhead. If any image clips at the frozen gain, or the complete panel exceeds any declared capacity, a retained `PRESENTATION_FAILED.json` or `CAPACITY_FAILED.json` includes all 20 query IDs, all measured images, and the failed dimensions. No participant projection is released. No resizing, truncation, case dropping, or gain adaptation is permitted within the frozen attempt. A different predeclared condition is a new attempt, not a repaired result.

Only a complete successful measurement permits the second rendering pass. Every emitted PNG must match its first-pass bytes/hash; a deadline, changed image, or other error leaves an unusable failure artifact. A successful operator directory has exactly `PRESENTATION.json` and `public/`. Only `public/` is participant-visible: `OBSERVATION.json` plus all 140 PNGs. Give the participant both the manifest instructions and the actual full image panel; sending only paths/JSON is not image delivery.

Public filenames are generic `images/training-000.png` through `training-119.png` and `images/query-000.png` through `query-019.png`. Training rows contain only their permitted labels, generic index/file and image integrity fields; query rows contain their original opaque IDs, with no target. Source paths, packet hashes, fold/animal/session IDs, training source IDs, and private keys stay outside the projection. Original ordering is by HMAC-derived opaque window IDs, not target, animal, or acquisition time. The original secret ID key/source map must remain unavailable. Generated controls verify filename/metadata noninterference under renamed private identity and directory changes; they cannot prove that authentic signals themselves contain no identity or context cues.

Fresh independent participant state for **each** fold is essential: other folds' training windows contain the current fold's answers. Never expose another fold's panel, operator receipts, the all-fold attempt, source/data filesystem, or prior answers to that participant. This code checks projection contents but cannot enforce/reset a participant, prevent tools, prove image receipt, or supply isolation. Every qualification flag remains false.

## First supplied response and collection

`responses.py freeze` first verifies every image and receipt for all seven complete presentations, requires one shared source/selection, distinct request IDs, and all 140 unique query IDs, then creates a private operator attempt. No responses are accepted before this freeze. Responses contain exactly:

Run preparation, capture/failure, and collection serially in one trusted operator workflow. The files are consistency records, not a concurrent controller or multiwriter transaction store; capture and collection must not overlap.

```json
{"schema":"neural034-direct-visual-response/v1","request_id":"<manifest request_id>","probabilities":[{"query_id":"<first query ID>","probability":0.5}]}
```

The example is schematic: exactly 20 entries in the manifest's query order are required. Probabilities must be finite nonboolean numbers in [0,1]; additional keys, duplicate JSON keys, foreign/repeated/missing/reordered IDs, or an incorrect request are invalid.

`capture` reserves the fold slot before opening the first supplied response and retains its bytes before validating it. Empty/invalid responses consume the slot. An oversized response retains an explicit bounded prefix of `max_response_bytes + 1` bytes plus its observed full file size and incomplete flag; it never becomes a truncated valid answer. An unreadable first source also consumes the slot. No replacement or second response is accepted. An interrupted reserved slot remains `capture_incomplete`. The operator can instead record an explicit missing, timeout, provider-error, or delivery-failure disposition; these are unattested operator reports.

`collect` closes the attempt permanently, reauthenticates the presentations and captured bytes, and records all seven fold dispositions with the fixed 140-case denominator, including absent/failed folds. It emits the unchanged common grader schema `{"schema_version":1,"probabilities":[{"fold":0,"query_id":"...","probability":0.5},...]}` only for seven valid complete responses. It never calls the grader or reads targets. Invalid/absent attempts get no submission. A content-authentication error seals the attempt with `COLLECTION_STARTED.json` and emits no submission; the operator must retain that failure rather than repair/reopen it. Content pins establish consistency, not external custody or proof that this was the first provider-produced response.

## Operator invocation

Install these six files together at `benchmarks/neural/NEURAL-034/implementations/direct-visual-v1/`. Select the SHA-256 of `SOURCE.json` externally before use. Every CLI requires it. For a private source checkout, pass the separately selected repository root; in the final repository location that root is inferred.

```sh
python3 presentation.py --source-sha256 "$selected_source_sha256" --repository-root "$selected_repo" --packet "$original_fold_packet" --fold 0 --selection "$frozen_selection" --output "$fresh_presentation"
python3 responses.py --source-sha256 "$selected_source_sha256" --repository-root "$selected_repo" freeze --presentation "$fold0" --presentation "$fold1" --presentation "$fold2" --presentation "$fold3" --presentation "$fold4" --presentation "$fold5" --presentation "$fold6" --attempt "$fresh_attempt"
python3 responses.py --source-sha256 "$selected_source_sha256" --repository-root "$selected_repo" capture --attempt "$attempt" --fold 0 --response "$first_supplied_response"
python3 responses.py --source-sha256 "$selected_source_sha256" --repository-root "$selected_repo" failure --attempt "$attempt" --fold 1 --outcome timeout
python3 responses.py --source-sha256 "$selected_source_sha256" --repository-root "$selected_repo" collect --attempt "$attempt" --output "$fresh_external_submission"
```

Selection example (illustrative declarations, not current-model capability):

```json
{"mode":"direct_visual_combined_v1","gain_units_per_division":1.0,"capacity":{"max_images":140,"max_width":1400,"max_height":820,"max_encoded_bytes":67108864},"inference":{"wall_seconds":900,"max_output_tokens":4096,"max_response_bytes":100000},"preparation_seconds":120}
```

A gain of 1 is only an example and may clip authentic observations. It was not selected on these data. The operator must predeclare an adequate complete-panel display condition, freeze the same choice across folds before responses, and retain every failed attempt. Model-specific delivery, sandboxing, budget enforcement, and image capacity require separate explicit qualification.

## Generated controls and provenance

`test_presentation.py` checks full-panel capacity, clipping, projection metadata/identity separation, exact dimensions, changed/missing/extra images, two-pass stability, and a complete seven-fold interface into the collector. Most controls use clearly generated blank images to test protocol boundaries; one invokes the unchanged original renderer on two generated observations only. `test_responses.py` checks complete support, shared budgets, first-response retention, malformed/oversized/unreadable outcomes, absent/timeout denominators, tampering, and interrupted captures. Its metadata-only fixtures explicitly mock image authentication; the separate integrated control uses the real presentation verifier. None uses authentic observations, labels, provider calls, grading, or native inference.

Original conversion provenance: `authoring/glial-context-v1/convert.py`, 4,708 bytes, SHA-256 `e1a6eaaee79370dbe91c32f7a9c75de78e33e623cd9934fce8b83763f80faa3e`; `authoring/glial-context-v1/PROTOCOL.json`, 5,629 bytes, SHA-256 `ee0418fafc8cd093d1a883e51c8ce93a6c405fef3334a0a56a4583362dc280dd`. These are legacy provenance references, not newly fabricated data or extra participant inputs. Existing runtime dependency pins and the immutable accepted source base are in `SOURCE.json`. Original fold packets and protected answers remain externally held; this package contains no data bodies.
