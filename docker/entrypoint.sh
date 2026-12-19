#!/bin/sh
# Ensure the data directories the app expects exist. They live on bind mounts.
set -e
mkdir -p /app/src/static/uploads /app/data
exec "$@"
