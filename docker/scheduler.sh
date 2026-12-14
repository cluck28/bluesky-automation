#!/bin/sh
# Replaces the host cron job: run the scheduler at minute 15 of every hour.
set -e
while true; do
    m=$(date +%M); s=$(date +%S)
    wait=$(( ((15 - ${m#0} + 60) % 60) * 60 - ${s#0} ))
    [ "$wait" -le 0 ] && wait=$((wait + 3600))
    sleep "$wait"
    echo "Scheduler ran at $(date)"
    python /app/src/run_scheduler.py || echo "Scheduler run failed (exit $?)"
done
