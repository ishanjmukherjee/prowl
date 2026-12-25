"""Replace Git LFS pointer files with their content, for builds without LFS.

Railway's GitHub deploys check out LFS-tracked files as pointers. For each
path given that is a pointer, downloads the object it names from the
repository's LFS server, which needs no sign-in as the repo is public, and
checks it against the pointer's sha256 and size. The pointer alone says what
to download, not the commit being built, so a Docker layer that runs this is
reused until the pointer changes. Files that are already real content are
left alone, so local builds download nothing.

Usage: python fetch_lfs.py PATH ...
"""

import hashlib
import json
import sys
import urllib.request
from pathlib import Path

# https://github.com/git-lfs/git-lfs/blob/main/docs/api/batch.md
BATCH = "https://github.com/ishanjmukherjee/prowl.git/info/lfs/objects/batch"
JSON = "application/vnd.git-lfs+json"
POINTER_HEAD = b"version https://git-lfs.github.com/spec/v1\n"


def fetch(file: Path) -> None:
    with file.open("rb") as f:
        head = f.read(len(POINTER_HEAD))
    if head != POINTER_HEAD:
        print(f"{file}: not a pointer, keeping")
        return
    fields = dict(line.split(" ", 1) for line in file.read_text().splitlines())
    oid, size = fields["oid"].removeprefix("sha256:"), int(fields["size"])
    print(f"{file}: downloading {size} bytes, sha256 {oid}", flush=True)
    wanted = {"operation": "download", "transfers": ["basic"], "objects": [{"oid": oid, "size": size}]}
    request = urllib.request.Request(BATCH, json.dumps(wanted).encode(), {"Accept": JSON, "Content-Type": JSON})
    with urllib.request.urlopen(request, timeout=60) as response:
        found = json.load(response)["objects"][0]
    if "error" in found:
        sys.exit(f"{file}: the LFS server refused it: {found['error']}")
    download = found["actions"]["download"]
    with urllib.request.urlopen(urllib.request.Request(download["href"], headers=download.get("header", {})), timeout=300) as response:
        data = response.read()
    if len(data) != size or hashlib.sha256(data).hexdigest() != oid:
        sys.exit(f"{file}: downloaded content does not match its LFS pointer")
    file.write_bytes(data)


if __name__ == "__main__":
    for path in sys.argv[1:]:
        fetch(Path(path))
