# Learning scheduler: build plan (PR 2 of 3)

**Goal:** slots are picked from what past likes suggest, within your posts per week and allowed hours.
**Spec:** `docs/superpowers/specs/2026-12-19-hands-off-scheduling-design.md`

## Decisions

- Blocks are two hours, aligned to even hours, so allowed hours are even numbers.
- A week is planned once, tracked by `planned_through`, even if no slot fitted in it.
- Saving settings swaps slots in one transaction, so the scheduler can't plan the same week twice.
- Slots within 24 hours stay, and count towards that week's posts.
- A reason says a time "has done well" only when its lead over the average allowed slot is larger
  than its uncertainty. Otherwise it says the app is testing or trying a mix.

## Tasks

- [x] **Timing** (`timing.py`): model, random draws, reasons.
- [x] **History** (`history.py`, `store.py`): daily refresh that keeps the last copy on failure.
- [x] **Planner** (`planner.py`): Thompson sampling, settings, re-picking.
- [x] **Pages**: settings form, reasons, Stats hour and day charts in local time.

## Review focus

1. The database already deployed has no `reason` column.
2. Follower growth must not look like a timing effect.
3. No history at all, or Bluesky unreachable: planning still works.
4. Saving settings while posts are queued keeps the next 24 hours as shown.
