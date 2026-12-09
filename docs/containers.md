# Incremental local containerization

M1 introduced one backend development image for extraction, chunking and tests.
M2 adds the approved local PostgreSQL/pgvector service under the `retrieval` profile;
see the [retrieval guide](retrieval.md) for setup and tests. The frontend container
is deferred to M5. No Kubernetes components or unrelated services are introduced.

## Prerequisites

- Docker Desktop running with Linux containers, or Docker Engine on Linux.
- Docker Compose 2.30 or newer (`env_file` raw format support).
- Run commands below from the repository root.
- `data/raw`, `data/processed` and `data/reports` must exist. Compose deliberately fails if a
  bind-mount source directory is missing instead of silently creating it.
- Keep the original PDF and its source manifest together in `data/raw`.

For a fresh checkout without data directories:

```powershell
New-Item -ItemType Directory -Force data/raw, data/processed, data/reports
```

Place the official PDF and verified source manifest in `data/raw` before ingestion.
See [extraction provenance and validation](extraction.md) for the expected files.

## Build, extract and test

```powershell
docker compose config --quiet
docker compose build backend
docker compose run --rm backend python -m scripts.extract_document
docker compose run --rm backend python -m scripts.chunk_document
docker compose run --rm backend python -m pytest -q -p no:cacheprovider
```

Verify the data mounts and the image separately:

```powershell
docker compose run --rm backend python -m scripts.verify_container mounts
docker run --rm nyayaai-backend:dev python -m scripts.verify_container image
```

For a harmless runtime environment injection check:

```powershell
docker compose run --rm -e NYAYAAI_CONTAINER_CHECK=runtime-only-check backend python -m scripts.verify_container mounts --expect-marker
```

The probes fail if the container runs as root. The raw probe requires the
filesystem to reject writes as read-only; an ordinary file permission error is
not considered a pass. The processed probe writes, reads, and removes a temporary
file without changing the extracted dataset.

The default command also runs ingestion:

```powershell
docker compose run --rm backend
```

An explicit output path can preserve the previously reviewed local output:

```powershell
docker compose run --rm backend python -m scripts.extract_document --output data/processed/consumer_protection_2019.container.pages.jsonl
```

These are temporary task containers: `--rm` removes the container after it exits,
while processed files stay in the mounted host folder. No server or open port is
needed for this phase. Rebuild after dependency or Dockerfile changes. Source
changes in `backend` and `scripts` are visible immediately through read-only
development bind mounts. Dependencies live in `/opt/venv` so host mounts cannot
hide them.

## Data and credentials

`backend/Dockerfile` uses the repository root as its build context. The root
`.dockerignore` allows dependency metadata, Python backend/scripts source and an
explicit list of reviewed public Consumer evidence. It excludes local/private
files. The `development` target used by Compose copies no data or `.env` files;
its data directories stay empty until mounted. The final `production` target
copies only the named public evidence files and starts the API.

Compose supplies these mounts at runtime:

| Host directory | Container directory | Access |
| --- | --- | --- |
| `backend` | `/app/backend` | Read-only; local code edits remain visible |
| `scripts` | `/app/scripts` | Read-only; local code edits remain visible |
| `data/raw` | `/app/data/raw` | Read-only, including the provenance manifest |
| `data/processed` | `/app/data/processed` | Read/write; output persists on the host |
| `data/reports` | `/app/data/reports` | Read/write; public evaluation and review reports |

Phase A needs no secrets. When needed later, put values in the ignored local
`.env` file: Compose injects them as runtime environment variables, including
literal dollar signs with `format: raw`. This is separate from Compose's default
use of `.env` for configuration interpolation. Do not put secrets in build
arguments, Dockerfile `ENV`, source code, or committed Compose values. The optional
env file lets tests run without creating `.env`.

For an existing shell environment variable, explicitly forward its name:

```powershell
docker compose run --rm -e VARIABLE_NAME backend python -m scripts.extract_document
```

Do not print environment values when checking injection. Avoid sharing the full
output of `docker compose config` or container inspection because runtime settings
can contain secrets; `docker compose config --quiet` validates without printing them.

## Permissions and trade-offs

The image runs as UID/GID 10001, not root. On native Linux, the host's processed
directory must be writable by that UID or a suitable group. Alternatively run with
your host identity (Bash):

```bash
docker compose run --rm --user "$(id -u):$(id -g)" backend python -m scripts.extract_document
```

Windows Docker Desktop handles bind-mount access differently; the actual write
probe is the reliable check. Do not make raw data writable to fix processed-folder
permissions. Pytest's cache is disabled in the documented command because the
source mount is read-only; test fixtures use temporary container storage.

The image includes pytest to keep M1 testing simple. Release image slimming and
deployment configuration belong to later milestones. Python is pinned to the 3.12
minor line, uv to 0.13.8, and packages to `uv.lock`; base image tags can receive
updates, so the full operating-system image is not pinned by digest.

References: [uv Docker integration](https://docs.astral.sh/uv/guides/integration/docker/),
[Docker build context](https://docs.docker.com/build/concepts/context/), and
[Compose service configuration](https://docs.docker.com/reference/compose-file/services/).

## Validation evidence

Executed locally with Docker Desktop's Linux engine:

- Compose configuration validation and image build: passed.
- Runtime: Python 3.12.16, PyMuPDF 1.27.2.2, pytest 9.0.2; non-root execution
  confirmed by the image and mount probes.
- Container tests: **22 passed in 8.38 seconds**.
- Container ingestion: **40 pages**, all `text_extracted`, zero automated warnings.
  Output: `data/processed/consumer_protection_2019.container.pages.jsonl`.
- Raw write probe: rejected with `EROFS` (read-only filesystem).
- Processed write/read probe: passed; temporary probe files were removed.
- Runtime environment injection: passed using both CLI `-e` and an isolated
  Compose env-file override containing a harmless marker. The real `.env` was
  not modified and no credential values were printed.
- Image-only probe without host mounts: empty raw/processed directories, no
  `.env`, PDF, JSONL, PEM or key files beneath `/app`, no runtime marker baked into
  the environment. Dockerfile inspection confirms there is no earlier data/secret
  copy layer or credential build argument.
- Raw PDF checksum remains unchanged:
  `0ae7f82ab5b77d50087cd4cd2dd2dbc12755c0bdb31371fdefd042b020d50756`.
- All 40 container page records are logically identical to the Windows extraction.
  Whole-file checksums differ only because Windows wrote CRLF JSONL record
  separators and Linux wrote LF. Normalizing those separators makes the file bytes
  identical; extracted text and metadata fields do not differ.

The mount behavior was tested on Windows Docker Desktop. Native Linux ownership
may need the host-identity override described above. Dependency versions are
locked, but OS base image tags remain mutable. Image probes check the resulting
application filesystem; continued exclusion relies on retaining the explicit
copy rules and restricted build context when adding files later.

Phase A containerization was accepted for progression. Phase B rebuilt this image
and passed all 55 extraction/chunking tests; its section/chunk outputs match local
outputs byte for byte for the same input pages. See the [chunking guide](chunking.md)
for current Phase B results. The earlier 22-test result above records the Phase A
validation, not the current suite size. Phase B human review remains pending;
container verification does not establish legal correctness of the extracted text.

## Production backend on Render

Use the existing service with repository root left blank, Docker runtime,
Dockerfile path `backend/Dockerfile`, build context `.`, and Docker Command left
blank. The final Docker target is now production; Compose explicitly selects
`development` so local extraction/tests keep their existing behavior. A manual
development build needs `--target development`.

The production image installs locked runtime dependencies without pytest and runs
as the non-root app user. Release `everyday-2026-12-09` bundles 52 eligible snapshots
and 471 chunks across six life sections. A separate build stage filters the public
evidence allowlist, excluding the quarantined Registration snapshot and unusable
downloads. It builds without runtime credentials or a local volume mount.
`scripts.verify_production` verifies the exact file set, every file hash and all
loaded corpus identities/counts. A failed source hash or
missing artifact fails the image build rather than failing on the first chat.

The default command is `python -m scripts.start_api`. It starts Uvicorn on
`0.0.0.0:$PORT` (default 10000), with one worker, access logging disabled and
proxy-header trust disabled. `DATABASE_URL`, `OPENAI_API_KEY` and the matching `API_PROXY_SECRET`
must be configured. When `API_ALLOWED_HOSTS` is unset or empty, the Render-provided
`RENDER_EXTERNAL_HOSTNAME` supplies the external hostname. An explicit hostname
list can override it for custom domains. Wildcards and URL prefixes are rejected;
localhost is retained for local health probes. Do not copy the local-only host
list from `.env.example` into the Render service.

Set the Render health check path to `/api/health`. This proves only that the
process is alive: its response deliberately says `readiness_checked: false`.
`/api/coverage` must load all 52 enabled snapshots; working answers additionally
require the Neon corpus tables and embeddings to be transferred and verified.
The image does not migrate databases, index documents or call OpenAI at startup.
`API_PROXY_SECRET` protects the question endpoint from direct quota bypass.

The Docker stage sets `API_CORPUS_RELEASE=everyday-2026-12-09`; it requires the
matching bundled `data/release.json`. Unknown releases and mismatched identities
fail closed. Leave this variable empty for Consumer-only behavior. Keep
`API_ENABLE_LOCAL_CORPUS=0` on hosted runtimes; its local-only restriction remains.
The tenancy model remains nonbinding and state/UT applicability is qualified.

The original Consumer page artifact and expanded question input keep exact bytes
in Git (`-text` attributes) because their approved checksums include their original
line endings. This repairs checkout normalization without changing legal text,
section IDs, corpus IDs or existing embeddings. Motor JSONL remains LF as before.

Web snapshot release preflight: run `python -m scripts.verify_git_web_snapshots`
against HEAD (or `--staged` before committing). Adding a `-text` attribute does
not repair already-normalized Git blobs: restore the approved original bytes,
then stage them with the attribute active. Do not silently repin the manifest
or weaken checksums. Build the production image from a clean `git archive` export
before pushing; working-tree-only Docker success cannot verify committed bytes.
