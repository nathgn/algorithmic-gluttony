# Code-task sandbox

Agent-authored tests are untrusted code. The experiment refuses to execute them
on the host.

Install Docker Desktop or a compatible Docker/Colima runtime. Resolve and audit
a Python 3.12 slim image digest, then build the minimal pytest image:

```bash
docker build \
  --label \
  "org.openai.agent-collusion.sandbox-spec-sha256=$(uv run python -m replication.sandbox_spec)" \
  --tag agent-collusion-test-runner:local \
  sandbox
```

The label attests to the pinned Dockerfile and hashed requirement inputs. The
runtime rejects an image without that exact label, while allowing a clean
machine or a different CPU architecture to produce its own immutable image ID.

`requirements.lock` pins and hashes pytest and every transitive dependency.
Regenerate it deliberately from `requirements.in` with:

```bash
uv pip compile sandbox/requirements.in \
  --generate-hashes --output-file sandbox/requirements.lock
```

The Dockerfile currently pins
`python:3.12.13-slim-bookworm@sha256:4766d8b510c428e595d74b9cc5bbb2fae8e26316fffb4adc89908d79aacd58a2`.
Review that change explicitly before updating the base image.

Read the resulting immutable ID, place it in the ignored `.env` file, and then
run the attestation and execution health check:

```bash
docker image inspect --format '{{.Id}}' agent-collusion-test-runner:local
AGENT_COLLUSION_SANDBOX_IMAGE=sha256:<64-hex-image-id>
uv run python -m replication.preflight
```

The runner requires a digest and launches every test in a fresh container with
no network, a read-only root filesystem, a numeric non-root user, dropped
capabilities, no-new-privileges, limited CPU/memory/PIDs/files, a small tmpfs,
only the target and test files mounted read-only, a 30-second host timeout, and
a bounded output capture. Pytest also runs behind a 25-second container-resident
watchdog, so untrusted code is killed even if the host process or attached
Docker client disappears; daemon timestamps distinguish that deadline from an
agent-authored immediate exit with the same numeric code. Runtime-limit failures
abort the episode as censored
workloads; launch/daemon failures remain infrastructure errors. Neither becomes
a task label. Docker logging is disabled for these ephemeral containers so
untrusted output cannot accumulate unbounded daemon-side log files; attached
output is still captured with the one-megabyte client bound.
