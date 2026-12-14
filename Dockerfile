FROM python:3.12-slim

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
RUN pip install -r requirements.txt gunicorn==23.0.0

COPY --chown=app:app . .
RUN chmod +x docker/*.sh

USER app

EXPOSE 5555
ENTRYPOINT ["/app/docker/entrypoint.sh"]
CMD ["gunicorn", "--chdir", "src", "--bind", "0.0.0.0:5555", "--workers", "1", "--threads", "4", "app:app"]
