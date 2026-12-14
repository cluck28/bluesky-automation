# Mobile UI update — design

Date: 2026-12-13
Size: small change (front-end only; touches every page's template and CSS)
Mockup: `docs/superpowers/mockups/2026-12-13-mobile-ui.html` (approved; open in a browser, tabs switch screens)

## Intent

The app is used mostly from a phone browser, where it feels like a shrunk desktop site.
Typical phone sessions: upload one or a few photos and add captions, or scroll the
gallery and analytics. Goal: make each page feel natural on a phone without
reorganizing the app.

## Goals

- Navigation reachable with a thumb: a fixed bottom tab bar on phones.
- Each page laid out for a narrow screen, matching the approved mockup.
- Touch-safe interactions on Schedule (scrolling never drags a card; captions easy to edit).

## Non-goals

- No change to the upload flow (still one file per upload, captions added on Schedule).
- No new routes, no backend/data changes, no new pages.
- No CSS framework change; stays on Bootstrap 5.

## Anti-goals

- Desktop must not regress: wide screens keep the current top navbar.
- Must not break existing JS behavior (reorder → `/update_order`, caption → `/update_text`,
  period selector → `?period=`, engagement "Load" → `/engagement/likes-data`).

## Approaches considered

- **A. Per-page responsive fixes only.** Least change, but navigation still means
  hamburger → link on every page switch.
- **B. A + bottom tab bar on phones.** *(Chosen.)* Fixes the main source of friction (jumping
  between Upload / Gallery / Stats) with template + CSS only.
- **C. Mobile-first framework (Ionic, Framework7).** Most native feel, but rewrites every
  template; beyond a tweak. Rejected.

## Design (as approved in the mockup)

**Shell (`base.html`)**
- Below Bootstrap's `lg` breakpoint: hide the top navbar; show a sticky page-title bar at the top
  and a fixed bottom tab bar (Upload, Schedule, Gallery, Stats, Engage) with icons and labels,
  active tab highlighted from the current endpoint. Respect `env(safe-area-inset-bottom)` and pad
  the body so content isn't hidden behind the bar.
- At `lg` and up: current top navbar unchanged, no tab bar.
- Each template supplies its page title (block or variable) for the title bar.
- Remove the duplicate Font Awesome include.

**Upload** — Large tap-friendly file picker area and a full-width Upload button. Same form, same POST.

**Schedule**
- Queue-rule input + "Add" full width, 16px font (prevents iOS zoom-on-focus).
- Cards stack: photo on top (4:3), position badge ("Next up", "#2"…), caption, date and status chips.
- Reorder via a grip icon only (`handle` set to the grip, not the whole card).
- Captions are no longer `contenteditable`; a pencil button opens an edit sheet with a textarea
  and Save, which posts to the existing `/update_text` and re-renders the list as today.

**Gallery** — Upcoming posts: 2-column square grid with day label. Bluesky timeline:
3-column tight square grid with like count overlay. Videos keep controls.

**Analytics (Stats)** — Profile stats as a 2×2 grid; top posts as a horizontal swipe row;
period dropdown replaced by pill buttons that set `?period=` (same GET); each chart in a card
with a fixed height on phones and its explanation collapsed under "What is this?".

**Engagement** — Same period pills and chart cards; full-width Load button; top audience as rows.

## Left to the builder

- Exact breakpoint values within the "phone vs. `lg`" rule, spacing, and colours (follow the mockup).
- Whether the edit sheet is a Bootstrap modal or offcanvas (bottom); either is fine.
- How the home page (`/`) looks on phone; it can stay as-is.
- Chart.js options needed to honour the fixed chart height (`maintainAspectRatio: false`).

## Verification

Check each page at ~390px width and at desktop width: tab bar/navbar swap, reorder via grip,
caption edit saves, period pills switch data, engagement load still works.
