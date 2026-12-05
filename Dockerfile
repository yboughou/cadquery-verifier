# Image for running untrusted CadQuery scripts.
# Everything that makes it SAFE is in the `docker run` flags (run_sandboxed.sh);
# this file only decides what goes INSIDE the image.

# Match the Python version in .python-version.
FROM python:3.13-slim

# Copy the uv binary from its official image. Pin the tag to the version you
# use locally (`uv --version`) so lock files behave the same in both places.
COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /usr/local/bin/uv

# OpenCASCADE links against a few graphics/system libraries even though we
# never render anything. Without these, `import cadquery` fails.
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libxrender1 \
 && rm -rf /var/lib/apt/lists/*

# - UV_COMPILE_BYTECODE: compile .pyc files now, at build time, because the
#   container's filesystem will be read-only at run time.
# - UV_LINK_MODE=copy: avoids warnings about hard links inside the build.
# - PYTHONDONTWRITEBYTECODE: never try to write .pyc at run time.
# - PYTHONUNBUFFERED: results stream back through stdout immediately.
# - HOME=/tmp: the only writable place, in case a library wants a cache.
# - PATH: use the project's virtual environment by default.
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp \
    PATH="/app/.venv/bin:$PATH"

# A normal, unprivileged user. Scripts never run as root.
RUN useradd --no-create-home --uid 10001 verifier

WORKDIR /app

# Install dependencies first, in their own layer, so changing your code
# doesn't reinstall CadQuery on every build.
#   --frozen               install exactly what uv.lock says; fail if it's stale
#   --no-dev               leave out pytest, hypothesis, ipykernel
#   --no-install-project   dependencies only; our code is copied in next
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

# Only the verifier code goes in. No tests, no data, and above all no
# secrets (.env files, tokens, SSH keys): see .dockerignore.
COPY verifier/ ./verifier/

USER verifier

# For now: run one script from stdin. In step 3 this becomes the worker pool.
ENTRYPOINT ["python", "-m", "verifier.run_one"]
