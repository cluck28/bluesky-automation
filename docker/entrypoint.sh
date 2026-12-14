#!/bin/sh
# Ensure the data directories and CSV files the app expects exist.
# They live on bind mounts, so existing data is never overwritten.
set -e
STATIC=/app/src/static
mkdir -p "$STATIC/uploads" "$STATIC/schedule"
for f in schedule.csv rules.csv; do
    [ -s "$STATIC/schedule/$f" ] || echo "path,text,date,status" > "$STATIC/schedule/$f"
done
exec "$@"
