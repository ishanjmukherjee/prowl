"""Upload data/index/vectors.npy to Cloudflare R2, where index_file finds it.

pipeline.embed runs this when it has written a new index, so it is only needed
by hand if that upload failed. It uploads the file data/index/vectors.sha256
names, under that name, so versions never overwrite one another and a branch or
an older commit keeps finding its own. A version already there is left alone.
Needs what pipeline.upload_files needs.

Usage: uv run --env-file ../.env python -m pipeline.upload_index
"""

from botocore.exceptions import ClientError

import index_file
from pipeline.upload_files import BUCKET, SINGLE_PART, client


def main() -> None:
    sha256, size = index_file.wanted()
    if index_file.digest(index_file.VECTORS) != (sha256, size):
        raise SystemExit(f"{index_file.VECTORS} is not the index {index_file.POINTER.name} names")
    s3, key = client(), index_file.key(sha256)
    try:
        there = s3.head_object(Bucket=BUCKET, Key=key)["ContentLength"] == size
    except ClientError as e:
        if e.response["Error"]["Code"] not in ("404", "NoSuchKey"):
            raise
        there = False
    if there:
        print(f"already at {index_file.PUBLIC}{key}")
        return
    s3.upload_file(
        str(index_file.VECTORS),
        BUCKET,
        key,
        ExtraArgs={"ContentType": "application/octet-stream", "CacheControl": "public, max-age=31536000, immutable"},
        Config=SINGLE_PART,
    )
    print(f"uploaded {size:,} bytes to {index_file.PUBLIC}{key}")


if __name__ == "__main__":
    main()
