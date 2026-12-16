# F0. Bedrock: never crash, never lag

| | |
|---|---|
| Status | built 1 December 2026 (branch `f0-bedrock`); CI is written and runs on the first push |
| Size | S to M (one to two weeks of part-time work) |
| Needs | nothing |
| Takes over | PLAN.md phase 04b, items 2 to 7 |
| Index | [All PRDs](README.md) |

## Summary

Before Kubo gets ears, a voice and an agent, what exists today becomes hard to
break and easy to measure. Every error ends in a friendly message and a log line
instead of a white screen. Every request and every chat turn is timed. The tests
run by themselves on Windows and Linux. And Kubo starts keeping a private record
of what it was asked and what happened: the data every later phase learns from.

## Why

Checked against the code on 30 November 2026:

- **One bad page takes everything down.** When a component throws while
  rendering, React removes the whole app from the screen unless an error
  boundary catches it, and the app has none.
- **Server errors are bare.** An unexpected exception reaches the student as
  "Internal Server Error", with nothing to report.
- **Logs vanish.** They go to the terminal only, so a server started without one
  (start-on-login, F2) keeps none.
- **Nothing runs the tests by themselves.** 334 tests exist (283 backend, 38
  frontend, 13 extension), but no CI: a change can break Linux while everything
  passes on Windows.
- **Nobody measures speed.** There is no record of how long a request or a chat
  turn took.
- **Big libraries will slow down.** The Files page loads every document at once.
- **Kubo cannot learn yet.** Chat history keeps who answered (rules or which AI
  model) and whether each action worked, but not how long each step took, what
  was misheard, or whether the answer was what the student wanted.

## Goals

1. No white screens, no stack traces, no silent failures.
2. Every failure is logged on the laptop, with an error id the student can copy.
3. Speed is measured everywhere and visible on a Diagnostics page.
4. Every push is tested on Windows and Linux; the main flows have end-to-end
   tests in the browser.
5. A big library (10,000 files) stays fast.
6. A private event log records every command and how it went.

## Not in this phase

New features, voice, the desktop app, anything sent off the laptop.

## Stories

- A card on the Dashboard hits a bug. The card shows "This part didn't load.
  Try again", with "Copy details"; the rest of the page works.
- The server hits an unexpected error. The student sees "Something went wrong
  (error 7f3a2c). Kubo kept a note." and the log holds the full trace under that
  id.
- A student with four years of downloads opens Files: 10,000 documents, and it
  still scrolls smoothly and searches as they type.
- Settings → Diagnostics shows the version, whether the AI is reachable, the ten
  slowest recent requests and the last errors, with "Copy report" (no file
  contents, no keys).
- Every push to GitHub runs every suite on Windows and Linux; a red check blocks
  the merge.

## Requirements

**F0.1 (P0) No white screens.** An error boundary around every page and around
each independent card group (Home's cards, the Dashboard's bands, Kubo's
corner panel). It shows a friendly message, "Try again" (re-mounts the part)
and "Copy details" (the error id and message, no personal data).

**F0.2 (P0) Friendly server errors.** One exception handler for the whole API:
every unexpected error returns JSON `{detail, error_id}` with a short, plain
message, and logs the full trace with the same id. Expected errors (404, 409,
validation) keep their messages. The frontend shows the message and the id,
never a trace.

**F0.3 (P0) Logs on the laptop.** `DATA_DIR/logs/contextos.log`, rotated (5
files of 2 MB), with time, level, request id and error id. Works when started
without a console: under `pythonw`, `sys.stdout` is `None`, so stdout and stderr
point at the log before Uvicorn starts (from 04b). File contents, chat text and
API keys are never logged.

**F0.4 (P0) Timing everywhere.** A middleware records method, route, status and
milliseconds for every request; anything over 500 ms is logged as slow. A chat
turn records each stage: rules, AI request (with provider, model and retries),
each action, total.

**F0.5 (P0) CI.** A GitHub Actions workflow runs every suite on Ubuntu and
Windows for every push and pull request: pytest, ruff, vitest, the frontend
build, oxlint and the extension tests (04b item 6).

**F0.6 (P0) End-to-end tests.** Playwright drives the built app against the
demo files with the AI off: Home → ask → the reply on Chat; Organize: scan,
approve, undo; Assignments: answer a question; Files: filter by subject;
Settings: add a subject. Each runs in light and dark mode at 375 px and
1440 px, and fails on any console error, any sideways scrolling, or an error
boundary showing.

**F0.7 (P0) The event log.** A table of events on the laptop: time, source
(typed, voice, orb), input text, route (rules, command model, AI), the intent
and actions chosen, each result, the timings from F0.4, the AI requests spent,
and feedback (F0.8). Kept 90 days by default, capped at 50,000 rows. Settings
shows it, exports it (JSON) and deletes it all. It never leaves the laptop.

**F0.8 (P1) Feedback on replies.** Thumbs up or down on each of Kubo's replies,
and "That's not what I meant", which asks for the right answer in one line.
Saved to the event log; F5 trains on it.

**F0.9 (P0) Big libraries.** A script builds a large fixture: 10,000 documents
in 40 subjects, 1,000 tasks and 5,000 chat messages. `/api/files` gets paging
and server-side search; the Files list renders only what is on screen; Chat
loads the latest 200 messages and more on scroll.

**F0.10 (P0) Safe data.** At start: SQLite's integrity check and a busy
timeout (WAL is already on). A daily backup of the database, keeping 7. A
failed migration stops with a clear message and leaves the old database as it
was.

**F0.11 (P0) Never stuck.** Every AI request has a timeout (it does) and the
chat can cancel one in flight; the UI shows "still working" after 3 s.
Sleep and resume, no internet, and the AI quota running out each end in a clear
message, never a spinner that never stops.

**F0.12 (P1) Diagnostics page.** Settings → Diagnostics: version and build, AI
provider and whether it answers, quota left when the provider says so, the last
50 errors, the slowest requests of the day, and "Copy report".

**F0.13 (P1) The rest of 04b.** `.env` found wherever the server starts;
Tesseract found in `%ProgramFiles%` on Windows (and a `TESSERACT_CMD` setting);
the Organize hint shows the right install command per system; recursive
watching up to `SCAN_MAX_DEPTH`, never inside the library; a warning when
`PORT` is not 8000; the two old oxlint warnings fixed; AI cache entries older
than 90 days trimmed at start; APScheduler dropped from the `reminders` extra.

## Quality bar for this phase

| Measure | Target, on the reference laptop |
|---|---|
| API p95 without AI, with the big fixture | under 200 ms |
| Files: open with 10,000 documents | under 1 s |
| Files: search as you type | results within 150 ms |
| Long tasks in the browser while scrolling or typing | none over 100 ms |
| Backend memory, idle | under 300 MB |
| Console errors in the end-to-end suite | zero |

## How it will be built

- Frontend: an `ErrorBoundary` component in `components/`, used by `Layout`
  for each page and by Home and the Dashboard for their parts; `lib/api.ts`
  turns `{detail, error_id}` into one readable error.
- Backend: an exception handler and a timing middleware in `main.py`; logging
  set up once in a new `logs.py`; an `Event` table in `models.py` (additive
  only); `api/events.py` for list, export and delete.
- CI in `.github/workflows/ci.yml`; Playwright in `frontend/e2e/`, starting the
  server against the demo files the way `make_demo_files.py` already allows.

## Done when

- [x] A test that makes a page throw shows its error card while the sidebar and
      other pages still work (`e2e/flows.spec.ts`, "a part that fails").
- [x] A test that makes a route raise gets `{detail, error_id}`, and the log
      holds the trace under that id (`tests/test_bedrock.py`).
- [ ] CI runs every suite on Windows and Linux and is green
      (`.github/workflows/ci.yml` is written; it first runs on GitHub with the
      first push of this branch).
- [x] The end-to-end suite passes in both modes at both widths with no console
      errors (32 of 32, 1 December 2026).
- [x] The big fixture meets every number in the quality bar (measured below).
- [x] Every chat turn appears in the event log with its stage timings, and
      "Delete all" empties it (`tests/test_events.py`, and end to end).
- [x] A server started with `pythonw` writes its log and serves the app
      (checked by hand on Windows; `tests/test_bedrock.py` covers the missing
      stdout and stderr).

## Measured, 1 December 2026

On the reference laptop (i5-10210U, 16 GB, no GPU, Windows 11), with Chrome and
other apps open, against `scripts/make_big_fixture.py` (10,000 documents in 40
subjects, 1,000 assignments, 5,000 chat messages):

| Measure | Target | Measured |
|---|---|---|
| API p95 without AI, big fixture | under 200 ms | 110 to 170 ms over every endpoint (`scripts/bench.py`); the slowest, `/api/tasks` with 950 assignments, p95 139 ms |
| Files: open with 10,000 documents | under 1 s | median 290 to 494 ms |
| Files: search as you type | within 150 ms | median 79 to 81 ms after the last key |
| Long tasks while scrolling or typing | none over 100 ms | none (none even over 50 ms) |
| Backend memory, idle | under 300 MB | 121 MB |
| Console errors in the end-to-end suite | zero | zero |

The browser numbers come from `node e2e/perf/measure.mjs`. Getting there took:
one query for every subject's file count (it was one per subject: 620 ms),
indexes on `Document.subject_id` and `Task.source_document_id` and a covering
index for the Files list, sorting the Files list in Python from one narrow
query (a deep page cost 470 ms), loading the chat's cards for a whole page at
once, building the assignment list from plain rows, and asking for search
results at every keystroke instead of after a pause.

## Decided while building

- **Open question 1:** the event log keeps 90 days by default;
  `EVENT_LOG_DAYS` changes it and `EVENT_LOG_ENABLED=false` turns it off. A
  choice in Settings can come with F5, which uses the log.
- **Open question 2:** the newest reply always shows thumbs up and down; older
  ones show them on hover, or always once rated. "That's not what I meant"
  saves the one-line answer and also sends it, so Kubo tries again at once.
- **Stop** ends a turn at its next safe point; an AI request already on its way
  finishes first (and is cached), but nothing is said, opened or saved.
- The Files list moved from "every file at once" to pages of 60 with server
  search: `/api/files` now returns `{items, total, offset, limit, groups}`.

## Risks

| Risk | What we do |
|---|---|
| End-to-end tests are flaky | fixed demo data, waits on elements instead of timers, no AI, test ids on key controls |
| Windows CI is slow | cache pip and npm; run the browser tests on one system per push and both nightly |
| The event log grows or holds private text | the cap, the 90 days, delete-all, and it never leaves the laptop |
| Paging changes the Files page's behaviour | the end-to-end Files test covers filter and search before and after |

## Open questions

1. Keep the event log 90 days, or let the student choose (30, 90, forever)?
2. Thumbs up and down on every reply, or only when hovering over it?
