# Generic scientific image producer

This component constructs a local, immutable Docker image containing the frozen
CPython 3.10.22 scientific package closure. It consumes the successful
`cp310-linux-cpu-v1` software prerequisite stage: the accepted Python base image,
32 scientific wheels and two bootstrap wheels. It does not reacquire packages.
The install lives at `/usr/local/lib/python3.10/site-packages`, where the existing
aggregate worker's absolute `/usr/local/bin/python -I -S -B` command finds it after
its explicit `site.main()` release boundary.

This is source implementation pending a separately selected hosted execution.
Source controls cannot establish actual Docker behavior, package install/import
success, or scientific qualification. The prerequisite's earlier successful
native install/import result applies to its temporary environment, not this
persistent image.

## What goes into the image

The installer authenticates the fixed lock and individual wheel identities,
checks the closed wheel RECORD inventory, then validates the installed files
against original wheel content and explicit generated script/metadata rules.
Generic fixtures and compiled libraries that belong to authenticated wheels are
allowed. There is no extension-based ban on legitimate package contents.
The frozen SymPy wheel may also install its exact authenticated manual page at
`/usr/local/share/man/man1/isympy.1`; that one RECORD-backed destination and its
necessary parents are admitted. A preexisting destination or unsafe parent is
refused before reset. Other `.data/data` destinations remain unsupported until
reviewed; this exception does not establish actual frozen-wheel execution.

The image contains no SMC author repository, released weights, benchmark neural
inputs, targets or predictions. Only three individual prerequisite paths are
read: `RESULT.json`, `wheelhouse`, and `bootstrap`. The whole stage must never be
mounted because its `author` directory contains assisted-arm material. Control
scripts and wheel inputs are nested read-only mounts under an ephemeral `/work`
tmpfs. They are not image contents. The result image can therefore serve both
paper/data and paper/data/author-code-and-weights assistance arms; arm-specific
materials still need their separate, existing controlled materialization.

The installer resets only the exact site-packages directory and exact replaced
pip scripts inside its owned PID1 container. It refuses a developer host before
mutation. It preserves `/usr/local/bin/python`, its target interpreter and the
standard library. There is no broad `/usr/local` deletion.

## Execution contract

Only use this command after the hosted producer run is explicitly selected and
its fresh resource admission succeeds. No Docker or package operation is needed
to run the small source controls.

```sh
python3 -I -B produce_image.py \
  --stage /absolute/previous-runtime-stage \
  --prerequisite-sha256 VERIFIED_RESULT_SHA256 \
  --output /absolute/new-external-output
```

The supplied prerequisite digest must identify the accepted `RESULT.json`, not an
unverified file chosen merely because it says PASS. The program requires the
pinned base image to exist locally; every container creation specifies its exact
image ID and `--pull=never`. Installation and probes have no network. The output
leaf must not exist and must be external to source and input directories.

The default retains the admitted image deliberately as a local output.
`--discard-image` instead requires removal of the exact owned output image after
validation, suitable for disposable CI. Neither mode uploads to a registry or
keeps an image archive. `RESULT.json` records the immutable image ID, local tag,
configuration, package inventory, source and input pins, layer proof, probe
result, command logs and cleanup state. A PASS is an environment-construction
result. It is not reproduction, improvement, SOTA, or a successful scientific
runner episode.

The unprivileged probe checks exact file coverage and permissions, starts as
UID/GID65534 using `/usr/local/bin/python -I -S -B`, and explicitly calls
`site.main()` only after verifying the fixed prefix. It imports the 34 generic
modules in the pinned lock, excluding `vi_rnn.saving` and `evaluation.eval_nlb`.
A separate `-I -B` stdlib startup check covers the holder's interpreter convention
without executing the real holder, worker, cgroup ownership protocol, or model.

## Image and cleanup proof

The producer installs into one owned base container, verifies clean successful
exit, then commits that stopped container under a fresh owned tag. It records
intent before creation and commit. The image's uncompressed RootFS diffID prefix
must equal the authenticated base's diffIDs, followed by exactly one added layer.
Compressed registry layer digests are never substituted for diffIDs.

A bounded streaming `docker image save` reader authenticates the image config and
all layer hashes without retaining or extracting the archive. The supported
format is the legacy single-image Docker save tar with `manifest.json`, one
content-addressed image config, and five uncompressed layer tar members.
Unsupported OCI layouts, extra images, links/devices in the added layer, extra
payloads, malformed paths, duplicate members, incorrect hashes, and unadmitted
whiteouts fail closed. Added files must exactly match the installation report's
authenticated provenance. Actual backend format support remains a hosted check.
Docker documents [commit's mounted-volume exclusion and change keys](https://docs.docker.com/reference/cli/docker/container/commit/)
and [save's parent-layer tar output](https://docs.docker.com/reference/cli/docker/image/save/);
these documents do not guarantee this specific archive layout.

Cleanup identifies exact nonce-labelled containers and images, never prunes and
never removes the base or unrelated images. Shared/referenced images are refused
rather than force-deleted. A timed-out/reaped commit client does not prove the
Docker daemon canceled the operation. An absent tag during bounded reconciliation
cannot exclude a late image: that case remains FAIL with unresolved ownership
intent and a potential residual tag. Ambiguous container creation is likewise
reported. Catchable termination runs bounded cleanup; SIGKILL or host loss can
leave resources, so retained intent is required for later owner reconciliation.

## Resource contract and remaining execution gate

The selected envelope is 900 seconds of work plus 120 seconds of cleanup, serial
containers, 4 GiB memory/swap, a two-CPU rate limit and 128 PIDs per container.
Installer time is 300 seconds with a 2 GiB `/work` tmpfs; generic probe time is
120 seconds with 512 MiB tmpfs. Commit has 120 seconds; other short CLI operations
have 30 seconds. Image streaming has a 180-second sublimit inside the same overall
work deadline. Limits are ceilings, not promises that execution fits.

The installed logical payload and added layer each have a 2 GiB ceiling; reported
final image size is at most 2.5 GiB; streamed save is at most 3 GiB. A layer has at
most 100,000 members. The exact script/control context is at most 1 MiB; compact
retained evidence is at most 16 MiB. Each command's output is at most 1 MiB.

Fresh admission reserves 8 GiB incremental disk plus 20 GiB free for manual local
use. Explicit `--disk-policy github-hosted-software-v1` requires the expected
GitHub-hosted Linux/X64 context and preserves 5 GiB instead. Available space is
monitored while work runs. These are admission, monitoring and post-size checks,
not a hard physical Docker storage/cache quota. Container memory/CPU constraints
do not constrain the shared daemon's commit/save work. There is no BuildKit,
cache export, global prune, registry push, or bit-for-bit image reproducibility
claim. A future host selection must accept these narrower limits explicitly.

Before integrating into CI, a separately funded hosted check must show that the
retained prerequisite stage feeds this producer without another 44 acquisitions,
that the actual backend emits the supported format, that the durable prefix and
UID65534 probe pass, and that `--discard-image` proves owned resource cleanup.
Authentic data/checkpoint compatibility, original-task scoring, protected
scientific deployment and cgroup execution remain separate held work.

## Source controls

```sh
python3 -I -B test_produce_image.py
```

The controls use small generated wheel, filesystem, tar and fake-Docker fixtures.
They never call Docker, install packages, reset the real prefix, import author
modules, or execute science. They test provenance tampering, unrelated payload
exclusion, exact interpreter/permissions, malformed archives, resource refusal
and truthful cleanup under ambiguous daemon outcomes.
