# One service: FastAPI serves the search API and the built frontend.

FROM node:26-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
# Pillow kerns the link preview's line only through Raqm, which needs FriBidi (see preview.py).
RUN apt-get update && apt-get install -y --no-install-recommends libfribidi0 && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.12.21 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy HF_HOME=/app/hf PATH=/app/backend/.venv/bin:$PATH
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-group pipeline --no-cache
# The query model and the index's vectors, about 1 GB, come before the code and
# the rest of the data, in layers that rest only on the files that say which to
# download, so that a commit that changes neither downloads neither again. An
# ARG or COPY above them that differs by commit would undo that.
# The model is baked in so that startup never touches the Hub.
COPY backend/pipeline/query_model.py pipeline/
RUN python -c "from huggingface_hub import snapshot_download; from pipeline.query_model import QUERY_MODEL, QUERY_MODEL_REVISION; snapshot_download(QUERY_MODEL, revision=QUERY_MODEL_REVISION)"
ENV HF_HUB_OFFLINE=1
# Railway checks out LFS files as pointers; fetch what this one stands for.
COPY backend/fetch_lfs.py ./
COPY data/index/vectors.npy /app/lfs/
RUN python fetch_lfs.py /app/lfs/vectors.npy
COPY data/ /app/data/
RUN ln -sf /app/lfs/vectors.npy /app/data/index/vectors.npy
COPY backend/ ./
# torch otherwise starts a thread per host core, far more than the service's CPU limit.
ENV OMP_NUM_THREADS=4
COPY --from=frontend /app/frontend/dist /app/frontend/dist
# The browse pages and the link preview draw the wordmark the app draws, and
# the preview's line is set in the site's font.
COPY frontend/src/wordmark.json /app/frontend/src/wordmark.json
COPY --from=frontend /app/frontend/node_modules/@fontsource-variable/instrument-sans/files/instrument-sans-latin-wght-normal.woff2 /app/frontend/node_modules/@fontsource-variable/instrument-sans/files/
# Embedding a query takes blocks of 4 MB for working memory. Left to itself,
# malloc comes to cut them from each thread's heap and never gives the space
# back. These give a block of 1 MB or more its own mapping, returned to the
# system when it is freed, and let a heap keep 2 MB free at its end.
ENV MALLOC_MMAP_THRESHOLD_=1048576 MALLOC_TRIM_THRESHOLD_=2097152
CMD uvicorn app:app --host 0.0.0.0 --port ${PORT:-8000}
