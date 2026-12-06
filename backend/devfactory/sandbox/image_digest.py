"""Resolve a Docker Hub image tag to its manifest-list digest without needing a Docker daemon.

Uses the public registry API (anonymous pull token). Only the image name is sent.
"""

from __future__ import annotations

import json
import urllib.request

ACCEPT = ", ".join([
    "application/vnd.oci.image.index.v1+json",
    "application/vnd.docker.distribution.manifest.list.v2+json",
    "application/vnd.docker.distribution.manifest.v2+json",
])


def resolve_digest(image: str, timeout: float = 20.0) -> str | None:
    """'python:3.12-slim-bookworm' -> 'python:3.12-slim-bookworm@sha256:...' (None on failure)."""
    if "@sha256:" in image:
        return image
    name, _, tag = image.partition(":")
    tag = tag or "latest"
    repo = name if "/" in name else f"library/{name}"
    try:
        tok_url = f"https://auth.docker.io/token?service=registry.docker.io&scope=repository:{repo}:pull"
        with urllib.request.urlopen(tok_url, timeout=timeout) as r:
            token = json.loads(r.read())["token"]
        req = urllib.request.Request(
            f"https://registry-1.docker.io/v2/{repo}/manifests/{tag}",
            method="HEAD",
            headers={"Authorization": f"Bearer {token}", "Accept": ACCEPT, "User-Agent": "devfactory"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as r:
            digest = r.headers.get("Docker-Content-Digest")
    except (OSError, ValueError, KeyError):
        return None
    return f"{name}:{tag}@{digest}" if digest and digest.startswith("sha256:") else None
