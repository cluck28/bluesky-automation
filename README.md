# Bluesky Project

A Flask web app for scheduling and analysing Bluesky posts, plus an hourly
scheduler that publishes due posts. Both run in Docker.

## Setup

1. Create your `.env` and add your Bluesky credentials:

   ```bash
   cp .env.dev .env
   ```

   `ROOT_DIR` is set by Docker, so you can leave it out of `.env`.

2. Create the data folders (so they're owned by you, not root):

   ```bash
   mkdir -p src/static/uploads src/static/schedule
   ```

## Running The App

```bash
docker compose up -d --build
```

This starts two services:

- **web**: the app served by gunicorn at http://localhost:5555 (set `PORT=xxxx` to change the host port)
- **scheduler**: runs `src/run_scheduler.py` at minute 15 of every hour (this replaces the old cron job)

Uploads and the schedule CSVs are stored on the host in `src/static/uploads` and
`src/static/schedule`, so they persist when containers are rebuilt.

Useful commands (also available as `make up`, `make down`, `make logs`, `make test`):

```bash
docker compose logs -f scheduler   # scheduler output
docker compose down                # stop everything
docker compose run --rm --no-deps --entrypoint python web -m pytest   # tests
```

## Local development without Docker

```bash
python3 -m venv bluesky && . bluesky/bin/activate
pip install -r requirements.txt
ROOT_DIR=$PWD python src/app.py
```
