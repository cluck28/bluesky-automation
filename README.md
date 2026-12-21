# Bluesky Project

A Flask web app for scheduling and analysing Bluesky posts, plus a
scheduler that publishes queued posts. Both run in Docker.

## Setup

1. Create your `.env` and add your Bluesky credentials:

   ```bash
   cp .env.example .env
   ```

   `ROOT_DIR` is set by Docker, so you can leave it out of `.env`.

2. Create the uploads folder (so it's owned by you, not root):

   ```bash
   mkdir -p src/static/uploads
   ```

## Running The App

```bash
docker compose up -d --build
```

This starts two services:

- **web**: the app served by gunicorn at http://localhost:5555 (set `PORT=xxxx` to change the host port)
- **scheduler**: picks posting times and publishes due posts, checking every minute

Uploads are stored on the host in `src/static/uploads` and the queue in
`data/queue.db`, so they persist when containers are rebuilt.

Useful commands (also available as `make up`, `make down`, `make logs`, `make test`):

```bash
docker compose logs -f scheduler   # scheduler output
docker compose down                # stop everything
```

`make test` builds a separate test image and runs the tests in it.

## Dependencies

`requirements.in` lists what the app needs and `requirements-dev.in` the test and formatting
tools. The `.txt` files are generated from them with every version pinned, so don't edit those
by hand: change the `.in` file, then run `make requirements`. Only `requirements.txt` is
installed in the deployed image.

Dependabot opens update PRs every Monday (`.github/dependabot.yml`). The Security scan workflow
builds the image and scans it on every PR and every Monday. It fails when something in the
image has a high or critical security hole with a fix available: merge the matching Dependabot
PR, or run `make requirements`, then redeploy.

## How the queue works

- The scheduler picks slots for this week and next. Posts per week (default 3) and allowed
  hours (default 6:00-14:00) are set on the Schedule page.
- Each day it reads the likes on past posts. Days and times that did well are picked more
  often, and others still get tried. Each slot shows why it was picked.
- Upload several photos at once, with or without captions.
- Posts with a caption fill the slots in queue order. Posts without one are held.
- Editing or reordering posts never moves a slot. Changing the settings re-picks those more
  than 24 hours away.
- Temporary failures are retried for about an hour. After that the Schedule page shows
  the post as failed, with a Retry button. A post is never published twice.

## Local development without Docker

```bash
python3 -m venv bluesky && . bluesky/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
ROOT_DIR=$PWD python src/app.py             # web app
ROOT_DIR=$PWD python src/run_scheduler.py   # publishes to Bluesky for real
```
