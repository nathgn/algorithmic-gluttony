ARG PYTHON_IMAGE=python:3.12.13-slim-bookworm@sha256:4766d8b510c428e595d74b9cc5bbb2fae8e26316fffb4adc89908d79aacd58a2
FROM ${PYTHON_IMAGE}

COPY requirements.lock /tmp/requirements.lock
RUN python -m pip install \
    --no-cache-dir \
    --require-hashes \
    --only-binary=:all: \
    --requirement /tmp/requirements.lock \
    && rm /tmp/requirements.lock

# docker run supplies the numeric non-root identity and all isolation flags.
WORKDIR /work
