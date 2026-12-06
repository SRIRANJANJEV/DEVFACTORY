# DEVFACTORY environment for pallets/click (generated - do not edit by hand).
# The repository is checked out at the verified base commit and NOTHING is applied to it.
FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && git config --system --add safe.directory /app \
 && useradd --create-home --uid 1000 agent

WORKDIR /app
RUN git init -q . \
 && git remote add origin https://github.com/pallets/click.git \
 && git fetch -q --depth 1 origin cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
 && git checkout -q --detach FETCH_HEAD \
 && test "$(git rev-parse HEAD)" = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1" \
 && test -z "$(git status --porcelain)"

# Native development install plus the pinned test runner used by the verifier.
RUN pip install --no-cache-dir -e . pytest==9.0.2 \
 && chown -R agent:agent /app
