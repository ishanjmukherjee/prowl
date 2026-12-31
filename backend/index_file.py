"""The search index's vectors, kept on Cloudflare R2 and not in git.

git tracks data/index/vectors.sha256, one line of the SHA-256 and the size in
bytes of the vectors.npy that belongs with the commit. The file itself is at
https://files.prowl.nu/index/<sha256>.npy, which needs no sign-in;
pipeline.upload_index puts it there. ensure() makes data/index/vectors.npy that
file, downloading it if what is there is missing or another version, as after a
clone or a change of branch. Search calls it as it starts, and the Docker build
runs this module, which needs only the standard library, before it copies the
code, so that a commit with the same index downloads nothing.

Usage: python index_file.py
"""

import hashlib
import os
import sys
import tempfile
import urllib.request
from pathlib import Path

INDEX_DIR = Path(__file__).resolve().parent.parent / "data" / "index"
VECTORS = INDEX_DIR / "vectors.npy"
POINTER = INDEX_DIR / "vectors.sha256"
PREFIX = "index/"
PUBLIC = "https://files.prowl.nu/"
CHUNK = 1 << 20


def key(sha256: str) -> str:
    """The object's name in the R2 bucket."""
    return f"{PREFIX}{sha256}.npy"


def digest(path: Path) -> tuple[str, int]:
    """A file's SHA-256 and size."""
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest(), path.stat().st_size


def wanted() -> tuple[str, int]:
    """The SHA-256 and size of the vectors this commit goes with."""
    sha256, size = POINTER.read_text().split()
    return sha256, int(size)


def write_pointer() -> str:
    """Point git at the vectors.npy that is there now."""
    sha256, size = digest(VECTORS)
    POINTER.write_text(f"{sha256} {size}\n")
    return sha256


def ensure() -> Path:
    """data/index/vectors.npy, once it is the version this commit goes with."""
    sha256, size = wanted()
    if VECTORS.exists() and VECTORS.stat().st_size == size and digest(VECTORS)[0] == sha256:
        return VECTORS
    url = PUBLIC + key(sha256)
    print(f"downloading the search index, {size / 1e6:.0f} MB, from {url}", file=sys.stderr, flush=True)
    # Cloudflare can refuse urllib's own User-Agent.
    request = urllib.request.Request(url, headers={"User-Agent": "prowl-index"})
    fd, part = tempfile.mkstemp(dir=INDEX_DIR, prefix="vectors.", suffix=".part")
    try:
        with os.fdopen(fd, "wb") as f, urllib.request.urlopen(request, timeout=60) as response:
            while chunk := response.read(CHUNK):
                f.write(chunk)
        if digest(Path(part)) != (sha256, size):
            raise SystemExit(f"what {url} served is not the index {POINTER.name} names")
        os.chmod(part, 0o644)
        os.replace(part, VECTORS)
    finally:
        Path(part).unlink(missing_ok=True)
    return VECTORS


if __name__ == "__main__":
    ensure()
