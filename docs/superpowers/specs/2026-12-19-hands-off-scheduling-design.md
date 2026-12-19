# Hands-off scheduling: design and build plan

Date: 2026-12-19
Status: waiting for approval
Size: a project, built as three PRs

## Intent

Creating the content is the enjoyable part; posting it is the struggle. Upload media once,
and the app posts it at the times of the week most likely to get likes, with nothing else to do.

## Goals

1. **Reliable queue.** Every ready post goes out once, at the time shown, or you are told why not.
2. **Timing that learns.** You set posts per week and allowed hours. The app picks the slots.
3. **Less effort.** Upload a batch with captions in one go, and only hear from the app when it needs you.

## Non-goals

- Posting video. The publisher can't send MP4s today, so uploads will refuse them, with a clear
  message, until that is built. GIFs are refused too: they would be posted as a still image.
- Choosing which post goes out when. The app picks times; the order is yours.
- Alt text, multi-image posts, AI captions, other networks.

## Anti-goals

- Posting anything twice, or a burst of late posts after downtime.
- Times that move because a caption was edited or the queue was reordered.
- Presenting a guess about timing as a fact.

## What the history says

208 of the account's own media posts, October 2024 to December 2026, each compared with its neighbours:

| Factor | Finding |
|---|---|
| Hour | No detectable effect |
| Weekend | About 10% more likes; weak evidence |
| Video | About 25-30% more likes than photos; the clearest signal, though it could be the content |

So the scheduler must cope with weak evidence: lean gently, keep testing, and avoid chasing noise.

## Approaches

1. **Fixed weekly slots you choose.** Predictable, but never learns.
2. **Slots that learn. Chosen.** Favours slots that do well and sometimes tries others. Learns slowly.
3. **Always the best past hour.** Would lock onto noise.

## How it behaves

### Slots and posts are separate

The app picks the slots for this week and next week in advance. Ready posts fill them in queue order.

- Reordering changes which post gets which slot. Slot times don't change.
- A new upload takes the next empty slot. Removing a post moves later posts up one slot.
- Posts beyond next week show "Week of 4 Jan" until that week's slots are picked.
- An empty slot passes without a post.

```
Schedule                                3 a week · 6:00-14:00  [Change]
-----------------------------------------------------------------------
[photo]  Mon 21 Dec, 8:40    "Caption..."            [edit] [remove]
         Testing this time: few posts here so far
[photo]  Wed 23 Dec, 7:15    "Caption..."            [edit] [remove]
         Does well: Wednesdays, 6:00-8:00
  - -    Sat 26 Dec, 9:50    Nothing ready for this slot

Needs a caption (1)
[photo]  Add a caption to put this in the queue
```

### Post states

| State | Meaning |
|---|---|
| Needs caption | Held, and never blocks other posts |
| Queued | Has a caption, waiting for its slot |
| Publishing | Being sent or retried; can't be edited |
| Posted | Done, with its Bluesky address saved |
| Failed | Gave up; shows the reason, with Retry and Remove |

### Publishing

- The scheduler checks every minute, and logs in to Bluesky only when a post is due.
- **No duplicates:** Bluesky lets the sender choose a post's ID. The app saves the ID before
  sending. Before any retry, or after a crash, it asks Bluesky whether that ID already exists.
- **Temporary problems** (network, rate limit, Bluesky outage): retry after 5, 15 and 45 minutes,
  then mark the post failed.
- **Permanent problems** (missing or unreadable image): mark it failed straight away.
- **Login failure:** the post stays queued, because the post isn't at fault. You get an alert.
- **Downtime:** a slot more than 3 hours late is skipped, and its post takes the next slot.
- Captions over Bluesky's 300-character limit are rejected when saved, not when posted.

### Choosing slots

A slot is a day plus a two-hour block. The default window, 6:00-14:00, covers today's 6-12 range
and gives 28 possible slots. The exact minute is random within the block, picked once.

1. Once a day, refresh likes from Bluesky. If that fails, use the last saved copy.
2. Ignore posts under 7 days old, whose likes are still arriving.
3. Score each post by its likes relative to the 15 or so posts around it, so follower growth
   doesn't look like a timing effect. Adjust for photo or video.
4. Estimate an effect for each weekday and each block. These start at zero and need evidence to
   move, so a couple of lucky posts can't dominate.
5. To pick a week, draw each effect at random from its plausible range and take the best spread of
   days. Well-proven slots win often; uncertain ones still get a turn. (Thompson sampling.)

Days are spaced by posts per week: at least 2 days apart for 3 a week, including across weeks.
All times are local (America/Toronto) and follow daylight saving.

**Simulated** with made-up data: 208 past posts, then 3 a week for a year.

| If one block truly gets | Share of posts it receives, first 2 months | End of the year |
|---|---|---|
| No advantage | 29% | 26% (an even split is 25%) |
| 15% more likes | 58% | 80% |
| 40% more likes | 92% | 100% |

The simulation is simpler than real life, so read it as "it behaves sensibly", not as a forecast.

### Settings

Posts per week (1-7, default 3) and allowed hours (default 6:00-14:00) replace Queue Rules. Saving
re-picks empty and filled slots more than 24 hours away; nearer ones stay put. A wider window lets
it test more times but takes longer to learn.

### Uploading

Pick several photos, caption each beside its thumbnail, then upload. Files go up one at a time with
progress, so one failure doesn't lose the rest. Captions can be left for later.

### Alerts

Sent through [ntfy](https://ntfy.sh), a free phone notification app, when:

- a post fails for good, or Bluesky login stops working
- the queue can't fill the next 7 days of slots (once, until it's refilled)

Alerts never include captions or images. The topic address lives in `.env`; without it, alerts are
off and the same problems still show on the Schedule page. If the whole server is down, no alert
can be sent.

## Technical design

| Part | Responsibility |
|---|---|
| `src/scheduler/store.py` | SQLite access: posts, slots, settings, saved likes, alerts already sent |
| `src/scheduler/planner.py` | Picks slots and matches them to posts |
| `src/scheduler/timing.py` | Scores slots from past likes; no database or network access |
| `src/scheduler/publisher.py` | Prepares the image, sends it, classifies errors |
| `src/scheduler/alerts.py` | Sends ntfy messages |
| `src/run_scheduler.py` | The once-a-minute loop; replaces `docker/scheduler.sh` |

- The database is `data/queue.db`, on a new mount shared by both containers. It must not go under
  `src/static`, which the web app serves to anyone who can reach it.
- Claiming a post and its slot is one transaction, so the web app and scheduler can't conflict.
- Times are stored in UTC. Uploaded files get unique names, so a repeated filename is safe.
- `scheduler.py`, `scheduler_utils.py`, the CSV files and `/add_rule` are removed.
- **No CSV import:** the queue was empty on 2026-12-19. Check again at deployment, and re-add
  anything queued since.

## Build plan

Each PR works by itself. Deploy after merging, with a go-ahead each time.

### PR 1: Reliable queue

- Add the store, planner, publisher and loop. Slots use 3 a week, 6:00-14:00, and random picks for now.
- Update Schedule and Gallery for slots, states, Retry and Remove. Remove the Queue Rules box.
- Refuse MP4 and GIF uploads.
- Run the tests in GitHub Actions, which only checks formatting today.
- On deployment, update the Services UI description, which says "hourly scheduler".

**Done when** tests show: two due posts each go out once; a crash after sending doesn't repost; a
missing caption blocks nothing; editing and reordering never move a slot; downtime causes no burst.

### PR 2: Learning scheduler

- Add the daily likes refresh, slot scoring, settings, and the reason shown with each slot.
- Show the Stats page's hour and day charts in local time. They use UTC today, so they would
  disagree with the scheduler.

**Done when** tests show: a planted effect is favoured; pure noise isn't; spacing and allowed hours
always hold, including across weeks and clock changes; planning works with Bluesky unreachable.

### PR 3: Batch upload and alerts

- Add multi-photo upload with captions, and the ntfy alerts.

**Done when** a mixed batch uploads correctly at phone width, each alert fires once per problem, and
a test alert reaches the phone.

## Choices to check

These are my calls; change any of them.

1. **3 posts a week.** You can change it in the app after PR 2.
2. **6:00-14:00.** Later hours are never tried unless you widen this.
3. **Posts without captions are held**, not posted bare.
4. **ntfy.sh for alerts**, the hosted service, with a long random topic name. Anyone who learns the
   name can read the alerts. Self-hosting avoids that but adds a service to run.
