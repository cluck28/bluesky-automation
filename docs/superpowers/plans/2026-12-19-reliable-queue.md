# Reliable queue: build plan (PR 1 of 3)

**Goal:** every ready post goes out once, in its slot, or the Schedule page says why not.
**Spec:** `docs/superpowers/specs/2026-12-19-hands-off-scheduling-design.md`

## Decisions

- Times are whole epoch seconds in UTC; only display and slot picking use local time.
- Only the scheduler picks slots. The web app reads them.
- A claim saves the Bluesky post ID, counts the attempt and sets the next retry time before
  anything is sent. A crash is therefore handled by the normal retry, which checks for that ID first.
- The ID is kept for the life of the post, so Retry after a failure is also safe.
- If login is down so long that a post's slot is over 3 hours old, the post returns to the queue.
- Failed logins are retried every 10 minutes, to stay within Bluesky's login limits.
- A slot that comes due with nothing ready is closed, so a later upload isn't posted at once.

## Tasks

- [x] **Store** (`store.py`, `test_store.py`): states, ordering, captions, claims.
- [x] **Planner** (`planner.py`, `test_planner.py`): spacing within and across weeks, allowed hours,
      clock changes, stable slots, matching posts to slots.
- [x] **Publisher** (`publisher.py`, `test_publisher.py`): no duplicates, crash recovery, retries,
      permanent failures, login failures, downtime, hashtags.
- [x] **Web** (`app.py`, templates, `test_schedule.py`, `test_upload_gallery.py`): upload checks,
      Schedule and Gallery, caption limit, Retry, Remove.
- [x] **Running it** (`run_scheduler.py`, Docker files, CI, README): loop, `data/` mount, tests in CI.

## Review focus

1. A crash between sending and saving must not repost.
2. Two due posts in one run must not bring the first one back.
3. The user edits or removes a post while it's being sent: refuse, with a clear message.
4. A file that isn't really a photo: refused at upload.
5. The web app opens before the scheduler has picked any slots: the page still works.
