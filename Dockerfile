FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14 AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    ROOT_DIR=/app \
    PYTHONPATH=/app/src

ARG UID=1000
ARG GID=1000
RUN groupadd -g ${GID} app && useradd -u ${UID} -g ${GID} -m app

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

# `make test` builds this stage. It is never deployed.
FROM base AS test
COPY requirements-dev.txt .
RUN pip install -r requirements-dev.txt
COPY --chown=app:app . .
USER app
CMD ["python", "-m", "pytest", "-p", "no:cacheprovider"]

# Last, so a plain `docker compose build` builds this one.
FROM base AS app

COPY --chown=app:app . .
RUN chmod +x docker/*.sh

USER app

EXPOSE 5555
ENTRYPOINT ["/app/docker/entrypoint.sh"]
CMD ["gunicorn", "--chdir", "src", "--bind", "0.0.0.0:5555", "--workers", "1", "--threads", "4", "app:app"]
