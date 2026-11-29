# SMC CPU inference environment

This separately named profile constructs the dependencies for the unchanged SMC-RNN inference and NLB scoring import paths. It selects **CPython 3.10.22, Linux amd64 and pandas 1.3.4**, retaining the other original inference release versions. The Linux CPU Torch artifact is explicitly `2.3.1+cpu`, distinct from the historical Mac inventory's `2.3.1` distribution. The pandas selection resolves the declared `nlb-tools==0.0.3` requirement for `pandas<=1.3.4`; it does not rewrite the historical Python 3.11/pandas 1.5.3 inventory or qualify the separate Python 3.9 preparation route.

`runtime.lock.json` fixes the complete 32-package scientific wheel graph, ten roots, all full-wheel and embedded-metadata hashes, the original author source commit, a pip 24.3.1 bootstrap and the immutable official Python container. The target is:

```text
public.ecr.aws/docker/library/python@sha256:db6ee5170ebce0f4d165af242e8e77addc08bd9ffc37e8b1815752cf027aa4f8
```

The target metadata identifies Python 3.10.22 on Debian Bookworm. Whole-image acquisition, actual interpreter/glibc inventory and imports are verified by execution; metadata alone does not establish them.

## Qualification

The `SMC CPU runtime prerequisites` workflow acquires only locked software on its disposable hosted runner. It then creates two containers using the exact image: one builds ANTLR, and one verifies and installs the complete runtime. Both have an inspected `none` network namespace, a read-only root, explicit read-only input mounts, no added capabilities, an unprivileged user and bounded memory, CPU, processes and working space. No checkpoints, observations, targets, predictions or private local files are supplied.

The runtime container explicitly enables `exec` on its bounded `/work` tmpfs because its fresh virtual environment contains native shared libraries. Docker's default `noexec` option would prevent those libraries from being mapped even after a successful install. Admission checks require the explicit runtime option; the builder keeps its original tmpfs policy. This changes no network, root filesystem, user, resource or cleanup boundary, and successful hosted imports are still required before runtime prerequisites can pass.

The source-wheel builder must reproduce the existing 144,591-byte ANTLR wheel with SHA256 `29502b806f612f7921d029d31144a2ac1a67cd9013829bcf7b1b46707a965fb9` on the new target. Its original ARM/Python 3.11.18 build evidence is preserved. The workflow fails if the new build differs; it cannot substitute another wheel.

The verifier checks every complete wheel, every RECORD payload, embedded metadata, wheel tags, exact root pins, all active dependency constraints and extras. It rejects missing and unreachable packages, modified artifacts, unsupported archive layouts and conflicting requirements. Target markers come from the admitted interpreter. Installation uses a new virtual environment, hash mode, binary artifacts and dependency resolution with network access disabled. `pip check` and bounded imports cover all declared distributions and the pinned `vi_rnn.saving` and `evaluation.eval_nlb` paths. Neither model construction nor prediction is called.

Each successful run records artifact and environment evidence in `RESULT.json`. A PASS establishes **environment prerequisites only**. Scientific qualification, complete scientific-runner compatibility, checkpoint compatibility, preparation qualification, source score calibration and paper improvement remain separate and false in this report. The workflow does not execute `author_predict.py` or override its protocol/runtime guards. Inspect the workflow artifact for the exact repository revision; source files and generated controls are not a successful runtime qualification.

The inspected inference wrappers record package versions rather than enforcing the historical inventory, so that inventory is not itself a version veto. The unchanged checkpoint preflight, resource characterization and complete inference/scoring route still require separate execution on this target. Existing scientific protocol resource limits also remain binding: its 60 GiB scientific-stage free-space floor is not superseded by either software-construction policy below.

The complete reproducible command, executed by CI, is:

```sh
python -I -S -B qualify_runtime.py host \
  --disk-policy github-hosted-software-v1 \
  --builder /absolute/path/to/dependency-builders/antlr4-runtime-4.9.3 \
  --stage /absolute/path/to/new-external-stage
```

The workflow explicitly selects `github-hosted-software-v1`, which reserves 5 GiB. It requires Linux plus `GITHUB_ACTIONS=true`, `RUNNER_ENVIRONMENT=github-hosted`, `RUNNER_OS=Linux` and `RUNNER_ARCH=X64`. These checks validate the declared execution context and provide no security authorization. Omitting the flag selects `local-software-v1` and retains the manual/local 20 GiB reserve, including when hosted-runner variables are present. No larger or paid runner is selected and no preinstalled tools are deleted.

The stage must be new and external to public Git. Acquisition has no automatic retries or alternate sources. Failed attempts retain logs and a failure report. SIGTERM and SIGHUP unwind through owned-child termination/reaping and container lease cleanup; those requests are deferred during the bounded launch and cleanup operations, and prior signal handlers are restored. SIGKILL and host loss cannot execute this cleanup. Downloaded wheels and the immutable image remain on the disposable runner until job teardown.

## Resources and retained evidence

The exact full payload quote is **344,016,188 bytes**: 294,665,591 bytes across 44 software artifact requests, plus 49,350,597 bytes of image layers. Registry authentication, manifests and transport headers are additional small protocol traffic. The quote counts packaging once across its build and bootstrap roles. The ANTLR wheel is constructed locally; copying its container-owned output into the runner's wheelhouse adds 144,591 bytes of hosted writes without a second download.

The acquired image is admitted only if its reported expansion is at most 512 MiB. Complete scientific wheel decoding is capped at 1.5 GiB. The runtime container has a 2 GiB working tmpfs, 3 GiB memory with no additional swap, two CPUs and 128 processes. The build container uses a 64 MiB tmpfs and 256 MiB memory. Installation and imports have a 240-second container deadline; acquisition, image pull and the build have separate recorded deadlines. The hosted job has a 20-minute outer limit.

Before acquisition, both software policies require **947,995,964 bytes in addition to their selected reserve**: the artifact payload, full image expansion allowance, compressed image layers and a 64 MiB allowance for reports, build output and temporary controls. The selected reserve is checked again after acquisition. This means 6,316,705,084 free bytes before acquisition and 5,368,709,120 afterward on the explicitly selected hosted route; the manual/default route still uses a 20 GiB reserve. The hosted policy accommodates the [documented 14 GB standard-runner SSD](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) while retaining measured free-space gates. It does not assume additional undocumented capacity. Docker image expansion is checked after pull; the container working-space limits are enforced during execution.

CI uploads compact reports and logs only, including failures. Downloaded wheels, source payloads, virtual environments and image layers are excluded from artifacts and public Git. Offline generated controls test acquisition rejection, actual-container admission fields, dependency/extras closure, archive integrity and exact builder targets; they do not measure scientific performance.
