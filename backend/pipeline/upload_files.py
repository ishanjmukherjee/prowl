"""Upload the files Prowl hosts to Cloudflare R2, where https://files.prowl.nu/ serves them.

Every file under data/pdfs/ goes to the R2 bucket BUCKET under its path there,
so data/pdfs/nurj-2016-why-tolstoy-was-wrong.pdf is served at
https://files.prowl.nu/nurj-2016-why-tolstoy-was-wrong.pdf. Expo's posters are
not in git: pipeline.expo_pdfs copies them from data/raw, and has to have run before
--delete, which would otherwise delete those objects. MMSS theses are not
public, so a file under data/pdfs/mmss/, where they once were, stops the run
(PRIVATE). The bucket is public only
through its custom domain, files.prowl.nu (prowl.nu's DNS is on Cloudflare).
Both were set up once with Cloudflare's API, using a token that could also
read the prowl.nu zone and edit its DNS:

    POST /accounts/<account>/r2/buckets {"name": "prowl-files"}
    POST /accounts/<account>/r2/buckets/prowl-files/domains/custom
         {"domain": "files.prowl.nu", "zoneId": "<prowl.nu zone id>", "enabled": true}

A run lists the bucket and uploads the files that are missing from it or whose
MD5 differs from the object's ETag (R2's ETag of a single-part upload is its
MD5), so it uploads only what changed. Objects with no file are listed, and
deleted with --delete, but for the search index's versions, under index/, which
are pipeline.upload_index's. Cloudflare's edge keeps a file for a day
(CACHE_CONTROL), so every file it replaces or deletes is purged from the
prowl.nu zone's cache, which takes the token's cache purge permission too.

It talks to R2's S3-compatible API with CLOUDFLARE_ACCOUNT_ID from the
environment (the repository's .env) and the API token in ~/.cloudflare_token
(TOKEN_FILE), or in CLOUDFLARE_API_TOKEN if that is set: a token with Workers
R2 Storage edit permission, and cache purge on the prowl.nu zone. As R2's
documentation describes, a token's S3 access key ID is the token's ID and its
secret access key the SHA-256 of the token.

Usage: uv run --env-file ../.env python -m pipeline.upload_files [--delete] [--dry-run]
"""

import argparse
import hashlib
import mimetypes
import os
import re
import unicodedata
from pathlib import Path

import boto3
import httpx
from boto3.s3.transfer import TransferConfig

import index_file
from pipeline.common import DATA_DIR, fold

BUCKET = "prowl-files"
ROOT = DATA_DIR / "pdfs"
PUBLIC = "https://files.prowl.nu/"
CACHE_CONTROL = "public, max-age=86400"
PRIVATE = "mmss/"
LFS_POINTER = b"version https://git-lfs"
# Upload in one part, whatever the size, so every object's ETag is its MD5.
SINGLE_PART = TransferConfig(multipart_threshold=5 * 1024**3)
TOKEN_FILE = Path.home() / ".cloudflare_token"
SMALL_WORDS = {"a", "an", "and", "at", "by", "for", "from", "in", "of", "on", "or", "the", "to", "with", "de", "la", "les"}


def file_name(source: str, year: int, title: str) -> str:
    """What a work's file is called, for whoever reads its address: its source
    ("nurj" or "expo"), its year and the start of its title, up to a colon and
    in about 60 letters, as in nurj-2016-why-tolstoy-was-wrong. It doesn't end
    on a small word."""
    title = unicodedata.normalize("NFKD", fold(title.split(": ")[0])).lower()
    title = "".join(c for c in title if c != "'" and not unicodedata.combining(c))
    words = []
    for word in re.findall(r"[a-z0-9]+", title):
        if len("-".join([*words, word])) > 60:
            while words[-1] in SMALL_WORDS:
                words.pop()
            break
        words.append(word)
    return "-".join([source, str(year), *words])


def api_token() -> str:
    """CLOUDFLARE_API_TOKEN if it is set, otherwise the token in TOKEN_FILE."""
    if token := os.environ.get("CLOUDFLARE_API_TOKEN"):
        return token
    try:
        return TOKEN_FILE.read_text().strip()
    except FileNotFoundError:
        raise SystemExit(f"no Cloudflare API token: set CLOUDFLARE_API_TOKEN or put one in {TOKEN_FILE}")


def token_id(token: str, account: str) -> str:
    """The API token's ID: a user token verifies at /user/tokens/verify, an
    account-owned one at /accounts/<id>/tokens/verify."""
    for path in ("/user/tokens/verify", f"/accounts/{account}/tokens/verify"):
        r = httpx.get("https://api.cloudflare.com/client/v4" + path, headers={"Authorization": f"Bearer {token}"}, timeout=30)
        if r.status_code == 200 and r.json().get("success"):
            return r.json()["result"]["id"]
    raise SystemExit("the Cloudflare API token did not verify as a user or account token")


def purge(keys: list[str]) -> None:
    """Purge these objects' URLs from the edge cache, 30 to a request (the
    most Cloudflare takes)."""
    headers = {"Authorization": f"Bearer {api_token()}"}
    api = "https://api.cloudflare.com/client/v4"
    zone = httpx.get(f"{api}/zones", params={"name": "prowl.nu"}, headers=headers, timeout=30).json()["result"][0]["id"]
    for i in range(0, len(keys), 30):
        r = httpx.post(f"{api}/zones/{zone}/purge_cache", json={"files": [PUBLIC + k for k in keys[i : i + 30]]}, headers=headers, timeout=30)
        if not r.json().get("success"):
            raise SystemExit(f"cache purge failed: {r.text}")


def client():
    account, token = os.environ["CLOUDFLARE_ACCOUNT_ID"], api_token()
    return boto3.client(
        "s3",
        endpoint_url=f"https://{account}.r2.cloudflarestorage.com",
        aws_access_key_id=token_id(token, account),
        aws_secret_access_key=hashlib.sha256(token.encode()).hexdigest(),
        region_name="auto",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--delete", action="store_true", help="delete objects that have no file")
    parser.add_argument("--dry-run", action="store_true", help="only say what would change")
    args = parser.parse_args()
    s3 = client()
    remote = {}
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET):
        remote |= {o["Key"]: o["ETag"].strip('"') for o in page.get("Contents", []) if not o["Key"].startswith(index_file.PREFIX)}
    files = sorted(p for p in ROOT.rglob("*") if p.is_file())
    if any(p.relative_to(ROOT).as_posix().startswith(PRIVATE) for p in files):
        raise SystemExit(f"{ROOT / PRIVATE} holds MMSS theses, which are not to be public; delete it")
    upload = []
    for path in files:
        data = path.read_bytes()
        if data.startswith(LFS_POINTER):
            raise SystemExit(f"{path} is a Git LFS pointer; fetch them first: git lfs pull -I 'data/pdfs/**' -X ''")
        key = path.relative_to(ROOT).as_posix()
        if remote.get(key) != hashlib.md5(data).hexdigest():
            upload.append((key, path))
    stale = sorted(set(remote) - {p.relative_to(ROOT).as_posix() for p in files})
    print(f"{len(files)} files, {len(remote)} objects: {len(upload)} to upload, {len(stale)} with no file")
    if args.dry_run:
        for key, _ in upload:
            print("upload", key)
        for key in stale:
            print("no file", key)
        return
    for key, path in upload:
        s3.upload_file(str(path), BUCKET, key, ExtraArgs={"ContentType": mimetypes.guess_type(key)[0] or "application/octet-stream", "CacheControl": CACHE_CONTROL}, Config=SINGLE_PART)
    for key in stale:
        if args.delete:
            s3.delete_object(Bucket=BUCKET, Key=key)
        print(("deleted " if args.delete else "no file ") + key)
    replaced = [key for key, _ in upload if key in remote] + (stale if args.delete else [])
    if replaced:
        purge(replaced)
        print(f"purged {len(replaced)} from the edge cache")
    if upload:
        print(f"uploaded {len(upload)}; for example {PUBLIC}{upload[0][0]}")


if __name__ == "__main__":
    main()
