FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DATA_DIR=/data \
    PORT=8080

WORKDIR /app

# The deploy entry point. Railway builds this file with the repository root as
# the build context, so the engine and the demo service come from the same tree
# that carries them in git.
COPY demo/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY pyproject.toml README.md ./
COPY blackbox ./blackbox
RUN pip install --no-cache-dir .

COPY demo/app.py ./
COPY demo/build_commit.txt ./
RUN mkdir -p /data/jobs

EXPOSE 8080

CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT:-8080}"]
