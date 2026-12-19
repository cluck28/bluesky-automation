# Bluesky Project

A Flask web app for scheduling and analysing Bluesky posts, plus a
scheduler that publishes queued posts. Both run in Docker.

## Setup

1. Create your `.env` and add your Bluesky credentials:

   ```bash
   cp .env.dev .env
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
docker compose run --rm --no-deps --entrypoint python web -m pytest   # tests
```

## How the queue works

- The scheduler picks 3 slots a week, between 6:00 and 14:00, for this week and next.
- Posts with a caption fill the slots in queue order. Posts without one are held.
- Editing or reordering posts never moves a slot.
- Temporary failures are retried for about an hour. After that the Schedule page shows
  the post as failed, with a Retry button. A post is never published twice.

## Local development without Docker

```bash
python3 -m venv bluesky && . bluesky/bin/activate
pip install -r requirements.txt
ROOT_DIR=$PWD python src/app.py             # web app
ROOT_DIR=$PWD python src/run_scheduler.py   # publishes to Bluesky for real
```
