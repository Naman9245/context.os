# ContextOS architecture

How ContextOS is built today: the parts, how data moves between them, and the
rules every part follows. It describes the code at commit `bcb3706`
(30 October 2026). What comes next is in [PLAN.md](PLAN.md).

## 1. In one paragraph

ContextOS is a local desktop agent for university students. A FastAPI server
runs on the student's own laptop (`127.0.0.1:8000`) next to one SQLite file.
It watches the Downloads folder, reads each new PDF, Word, PowerPoint or image
file, works out its subject and type, and proposes a tidy library
(`Semester / Subject / Type /`). Nothing moves until the student approves, and
every move can be undone. Deadlines found inside files become suggested
assignments with to-do lists and desktop reminders. Kubo, the assistant,
talks through a chat panel on every page: everyday commands ("open Spotify",
"what's due this week?") are handled by rules on the laptop, and only
open-ended questions go to a free-tier AI model (Gemini or Groq), which is
optional.

## 2. The rules every part follows

| Rule | Where it is enforced |
|---|---|
| Never delete a user's file: only move, never overwrite | `ingest/mover.py` - `_move` refuses an existing target |
| Nothing moves without approval | a scan only writes a plan (`DocStatus.planned`); files move on `POST /api/organize/apply` |
| Every move can be undone | one `MoveLog` row per file, committed file by file; `mover.undo_batch` |
| Deadlines found in files are suggestions | `TaskStatus.suggested` until the student answers |
| Rules first, AI second | `classify.LLM_THRESHOLD` (0.6); `agent/intents.py` runs before `agent/chat._ask_llm` |
| Everything works with no AI | `LLM_PROVIDER=none`; any AI exception falls back to rules; tests run in this mode |
| Only a snippet of a document leaves the laptop | `LLM_SNIPPET_CHARS` (default 1,500 characters) |
| Local actions are allowlisted | `agent/actions.py`: apps from `agent/apps.py`, `http`/`https`/`spotify` links, files inside the library or watched folders |
| Kubo never claims what did not happen | replies are written from tool results; `chat._CLAIMS_ACTION` |
| Only this laptop may call the API | Host and Origin checks in `main.create_app`; WebSocket checks in `api/browser.py` |
| CPU only | no GPU dependencies anywhere |

## 3. System at a glance

```mermaid
flowchart LR
  subgraph Laptop["Student's laptop"]
    UI["React app<br/>browser tab"]
    EXT["Kubo for Chrome<br/>MV3 extension"]
    subgraph Server["contextos serve: FastAPI on 127.0.0.1:8000"]
      API["/api routers"]
      ING["ingest<br/>scan, read, classify, plan, move"]
      TSK["tasks<br/>deadlines, steps, reminders"]
      AG["agent<br/>Kubo: intents, tools, actions"]
      LLM["llm<br/>Gemini or Groq client"]
      BR["browser bridge"]
    end
    DB[("SQLite<br/>~/.contextos/contextos.db")]
    WATCH["Watched folders<br/>~/Downloads"]
    LIB["Library<br/>~/ContextOS"]
    OS["Operating system<br/>apps, default browser, notifications"]
  end
  CLOUD["Gemini or Groq API<br/>optional"]
  UI -->|HTTP| API
  EXT -->|WebSocket| BR
  API --> ING
  API --> TSK
  API --> AG
  ING --> WATCH
  ING --> LIB
  ING --> DB
  TSK --> DB
  TSK --> OS
  AG --> DB
  AG --> OS
  AG --> BR
  ING --> LLM
  TSK --> LLM
  AG --> LLM
  LLM -->|HTTPS, snippets only| CLOUD
```

## 4. Tech stack

| Layer | Tools | Why |
|---|---|---|
| Server | Python 3.11+, FastAPI, Uvicorn | one local process serves the API and the built UI |
| Storage | SQLite through SQLModel / SQLAlchemy, WAL mode, foreign keys on | a single file, nothing to install |
| Settings | pydantic-settings | environment variables and a `.env` file, typed |
| AI | Gemini REST API or Groq's OpenAI-compatible API, called with httpx | free tiers, no vendor SDKs |
| Reading files | PyMuPDF, Tesseract through pytesseract, python-docx, python-pptx | PDF text and page images, OCR for scans and photos, Office files |
| Background work | watchdog, Python threads | folder watching, scans, reminder checks |
| Notifications | `notify-send` (Linux), `osascript` (macOS), plyer (Windows) | Kubo's reminders |
| UI | React 19, React Router 7, Vite 8, TypeScript 6, Tailwind CSS 4; Gabarito, Figtree and JetBrains Mono fonts bundled through fontsource | single-page app styled by the design system in [DESIGN.md](DESIGN.md); Recharts 3 is installed for the Phase 04 charts |
| Voice | the browser's `speechSynthesis` and `webkitSpeechRecognition` by default; with the `voice` extra, faster-whisper (ears), Kokoro and Piper (voices) and Silero VAD on the laptop; Groq, Gemini and Sarvam online | the voice lab picks the defaults; models download only with consent |
| Chrome extension | Manifest V3 service worker (Chrome 116+) | reuses one tab per site, opens the first result |
| Quality | pytest, ruff, vitest, oxlint, tsc, `node --test` | one command per part, all must pass |

Versions installed and tested on 30 October 2026: Python 3.13.5, FastAPI 0.162.0,
Uvicorn 0.54.0, SQLModel 0.0.48, SQLAlchemy 2.1.6, Pydantic 2.14.2, httpx 0.28.1,
PyMuPDF 2.0, watchdog 6.0.0, plyer 2.1.0, React 19.3.0, Vite 8.3.1,
TypeScript 6.0.3, Tailwind CSS 4.3.3, Recharts 3.10.1, Node 22.17.0.

The backend's heavier dependencies are opt-in extras in `backend/pyproject.toml`:

| Extra | Brings | Needed for |
|---|---|---|
| `llm` | httpx | Gemini or Groq |
| `ingest` | pymupdf, pytesseract, python-docx, python-pptx, watchdog | reading files, OCR, folder watching |
| `reminders` | plyer | desktop notifications on Windows |
| `dev` | pytest, ruff, httpx | tests and lint |

## 5. Repository map

```text
context.os/
├── backend/
│   ├── pyproject.toml           package, extras, ruff and pytest settings
│   ├── scripts/
│   │   ├── make_demo_files.py   a folder of messy demo files to try it safely
│   │   ├── e2e_server.py        serve the built app on fresh demo files (end-to-end tests, demos)
│   │   ├── make_big_fixture.py  a 10,000-file library, to measure speed against
│   │   └── bench.py             time every endpoint against it
│   ├── src/contextos/
│   │   ├── main.py              app factory, startup, localhost guard, serves frontend/dist
│   │   ├── cli.py               `contextos serve`, `contextos init-db`
│   │   ├── config.py            every setting, with defaults; finds backend/.env
│   │   ├── db.py                SQLite engine, integrity check, all-or-nothing migrations
│   │   ├── models.py            tables and enums
│   │   ├── logs.py              the rotating log file, request ids, no-console start
│   │   ├── monitor.py           times every request; turns unexpected errors into {detail, error_id}
│   │   ├── errors.py            error ids, the short records Diagnostics lists, redaction
│   │   ├── events.py            the event log: one row per chat turn
│   │   ├── backup.py            daily and before-update copies of the database
│   │   ├── maintenance.py       hourly housekeeping: backups, trimming, PRAGMA optimize
│   │   ├── background.py        the repeating threads (reminders, housekeeping)
│   │   ├── security.py          which hosts count as this laptop
│   │   ├── frontend.py          where the built UI is, and its build id
│   │   ├── browser.py           the bridge to the Chrome extension
│   │   ├── api/                 routers: health, organize, subjects, files, tasks, chat, browser, events, diagnostics, voice
│   │   ├── ingest/              scanner, extract, ocr, classify, planner, pipeline, mover, jobs, watcher
│   │   ├── tasks/               deadlines, service, steps, reminders
│   │   ├── agent/               chat, trace, intents, tools, actions, apps, music, kubo, notify
│   │   ├── llm/                 base (retries, fallback, JSON), gemini, groq, cache, ratelimit
│   │   ├── voice/               normalise, tts, stt, vad, hints, catalog, downloads, service, prefs, lab, audio, fake
│   │   └── progress/            empty: Phase 04 goes here
│   └── tests/                   pytest suites and fixtures
├── frontend/
│   ├── src/
│   │   ├── App.tsx              routes
│   │   ├── pages/               Home, Chat, Dashboard, Organize, Files, Tasks, Settings, Diagnostics, VoiceLab
│   │   ├── components/          Layout, Sidebar, MessageBox, ChatPanel, ErrorBoundary, Toaster, EventLog, Kubo, ui, UpdateBanner, VoiceSettings, voice/ (the lab's parts), ...
│   │   └── lib/                 api.ts (fetch wrapper and types), errors.ts, toast.ts, fileRows.ts, voice.ts, audio.ts, ears.ts, kuboVoice.ts, voiceApi.ts, pixelKubo.ts, prefs.ts, labels.ts, hooks
│   ├── e2e/                     Playwright: the main flows (flows.spec.ts), voice (voice.spec.ts), perf/measure.mjs
│   └── playwright.config.ts     four projects: light and dark, at 375 and 1440 px
├── browser-extension/           Kubo for Chrome: manifest.json, background.js, kubo.js, tests
├── .github/workflows/ci.yml     every suite on Ubuntu and Windows
├── docs/                        ARCHITECTURE.md (this file), PLAN.md, DESIGN.md, ASSISTANT.md, KUBO.md, prd/ (one PRD per phase)
├── CLAUDE.md                    working rules for contributors (AGENTS.md points to it)
└── .env.example                 the common settings, documented
```

## 6. What happens when you run `contextos serve`

1. `cli.py` reads the settings (`config.Settings`: environment variables
   first, then a `.env` in the folder it starts from, then `backend/.env`,
   found by its path, so the server can start from any folder). Without a
   console (`pythonw`, start on login) `sys.stdout` and `sys.stderr` are None:
   `logs.adopt_missing_streams` points them at the log first. Logging goes to
   `DATA_DIR/logs/contextos.log` (rotated at 2 MB, five files) and to the
   terminal when there is one. Then Uvicorn runs on `HOST:PORT`,
   `127.0.0.1:8000` by default, with its own logging and access log off.
2. On startup, `main.lifespan`:
   1. warns in the log when `PORT` is not 8000, the extension's port;
   2. runs SQLite's check of an existing database (`db.check_integrity`). A
      damaged one still starts, so Diagnostics can be reached, but the log and
      a red banner say so and daily backups pause;
   3. brings the tables up to date in one transaction (`db.init_db`): new
      tables, columns and indexes, after copying the database to
      `backups/before-update-*.db`. If anything fails, nothing changes and the
      server stops with a plain message (`MigrationError`);
   4. gives every assignment already in the database its task
      (`tasks.service.ensure_assignment_tasks`);
   5. starts housekeeping (`maintenance.py`): at once and then hourly, today's
      backup (seven kept), the event log trimmed, `PRAGMA optimize`, and, once,
      AI cache entries older than 90 days removed;
   6. if `REMINDERS_ENABLED`, starts the reminder thread, which checks at once
      and then every `REMINDER_CHECK_MINUTES` (15);
   7. if `WATCH_ENABLED` and watchdog is installed, starts a folder watcher on
      each `WATCH_DIRS` folder, `SCAN_MAX_DEPTH` levels deep and never inside
      the library.
3. `create_app` adds the localhost guard and, outside it, `RequestMonitor`;
   mounts the API under `/api`; and, when `frontend/dist` exists, serves the
   built UI: hashed files under `/assets` can be cached, and `index.html` is
   sent with `Cache-Control: no-cache`, so a rebuild is picked up.

Every request gets a six-character id (`X-Request-Id`, and `req=` on each log
line). `monitor.RequestMonitor` times it by route pattern (the last 5,000 stay
in memory for Diagnostics) and logs any over 500 ms as slow. An exception no
route handled becomes `{"detail": "Something went wrong (error 7f3a2c). Kubo
kept a note.", "error_id": "7f3a2c"}` with status 500; the full trace is logged
under `err=7f3a2c`, and a short record (`ErrorRecord`) is kept for Diagnostics.
Expected errors (404, 409, validation) keep their own messages.

| Thread | Started by | Job |
|---|---|---|
| Uvicorn event loop | `cli.py` | HTTP and the extension's WebSocket |
| FastAPI thread pool | every plain `def` route | the request handlers; this is why a chat request can wait for the extension's answer |
| `contextos-scan` | `ingest.jobs.ScanJob.request` | one scan at a time; a request during a scan queues one re-run |
| `kubo-reminders` | `background.Every` | reminder checks |
| `housekeeping` | `background.Every` | backups, trimming, `PRAGMA optimize`, hourly |
| watchdog observer and timers | `ingest.watcher.FolderWatcher` | file events, then a scan after 3 quiet seconds |

## 7. Data model

```mermaid
erDiagram
  SUBJECT ||--o{ DOCUMENT : "labels"
  SUBJECT ||--o{ TASK : "labels"
  SUBJECT ||--o{ STUDYSESSION : "labels"
  DOCUMENT ||--o{ MOVELOG : "moves and undos"
  DOCUMENT ||--o{ TASK : "deadlines found in"
  TASK ||--o{ TASKSTEP : "to-do list"
```

`ActivityEvent`, `ChatMessage`, `Event`, `ErrorRecord` and `Setting` stand
alone.

| Table | Holds | Key fields |
|---|---|---|
| `Subject` | the student's courses | `name` (unique), `code`, `aliases` (JSON list, e.g. `["DBMS", "BCS403"]`), `semester`, `color` |
| `Document` | what ContextOS knows about each file | `sha256` (unique), `original_path`, `current_path`, `planned_path`, `doc_type`, `subject_id`, `title`, `semester`, `confidence`, `classified_by` (`rules` or the provider's name), `extraction` (`pdf`, `ocr`, `ocr_unavailable`, `docx`, `pptx`, `image`, `none`), `text_snippet` (first 500 characters), `status`, `error` |
| `MoveLog` | every move, for undo | `batch_id`, `document_id`, `from_path`, `to_path`, `moved_at`, `undone` |
| `Task` | assignments and reminders | `title`, `notes`, `subject_id`, `due_at`, `source` (`manual`, `chat`, `extracted`), `source_document_id`, `status`, `completed_at`, `reminded_days` |
| `TaskStep` | one line of a to-do list | `task_id`, `text`, `done`, `position`, `written_by` (`you`, `rules` or the provider's name) |
| `StudySession` | study time | `subject_id`, `started_at`, `ended_at`, `minutes`; defined, not used yet (Phase 04) |
| `ActivityEvent` | things worth counting in a week | `kind` (`task_done`, `files_organized`, `session`), `ref_id`, `count`, `at`; written when a task is finished (removed if it is un-ticked) and for each organised batch; `session` is not used yet |
| `ChatMessage` | the conversation with Kubo | `role` (`user` or `kubo`), `text`, `payload` (JSON: actions, task and file cards, suggestions, who answered, context, feedback) |
| `Event` | the event log: one chat turn and how it went | `at`, `source` (`typed`, `voice`, `orb`), `text`, `route` (`rules` or `ai`), `intent`, `actions`, `outcome` (`ok`, `failed`, `unclear`, `stopped`, `error`), `total_ms`, `stages` (JSON: each stage's time, the AI's attempts), `ai_requests`, `reply_id`, `feedback`, `correction`, `error_id` |
| `ErrorRecord` | the latest unexpected errors, for Diagnostics (200 kept) | `at`, `error_id`, `source` (`server` or `app`), `where`, `kind`, `message` (keys and the home folder removed) |
| `Setting` | key/value pairs | defined, not used yet |

Enums: `DocType` is `notes`, `slides`, `assignment`, `question_paper`, `lab`,
`syllabus`, `notice`, `other`. `DocStatus` is `new`, `planned`, `organized`,
`skipped`. `TaskStatus` is `suggested`, `todo`, `done`, `dismissed`.

Time rules:

- `Task.due_at` is local wall-clock time without a time zone: a deadline is
  "23:59 on the 12th" wherever the laptop is. Dates become 23:59 that day
  (`tasks.service.DUE_TIME`).
- Every other timestamp is a UTC instant. SQLite stores it as text without an
  offset (`2026-10-29 19:42:39.232380`), and it reads back as UTC.

Migrations are additive only: `db.init_db` creates new tables and indexes and
adds new columns (which must be nullable or have a default). Nothing renames or
drops columns. It all runs in one transaction on its own connection (the
sqlite3 module would otherwise commit before each `CREATE` or `ALTER`), so a
failure leaves the database as it was.

Indexes for a big library: `Document.subject_id`, `Task.source_document_id`,
and `ix_document_listing` on `(status, semester, subject_id, title, filename)`,
which the Files list and its search read instead of the table.

## 8. The organiser

```mermaid
flowchart TD
  NEW["A file lands in a watched folder"] -->|3 quiet seconds| JOB["Background scan"]
  BTN["Scan button on the Organize page"] --> JOB
  JOB --> WALK["Walk WATCH_DIRS up to SCAN_MAX_DEPTH, skipping the library"]
  WALK --> SAME{"Same size and mtime as last time?"}
  SAME -->|yes| SKIP["Unchanged: skip"]
  SAME -->|no| HASH["sha256 of the content"]
  HASH --> KNOWN{"Content already known?"}
  KNOWN -->|same path| SKIP
  KNOWN -->|other copy still exists| DUP["Reported as a duplicate, left alone"]
  KNOWN -->|old path is gone| FOLLOW["Moved by you: follow it"]
  KNOWN -->|no| READ["Read the opening text"]
  READ --> RULES["Rules: type, subject, title, semester, deadlines"]
  RULES --> SURE{"Confidence of 0.6 or more, or no AI set up?"}
  SURE -->|yes| PLAN["Plan a destination"]
  SURE -->|no| ASK["Ask the AI with a 1,500-character snippet"]
  ASK --> PLAN
  PLAN --> REVIEW["Organize page: you edit, skip or approve"]
  PLAN --> TASKS["Deadlines become suggested assignments"]
  REVIEW --> MOVE["Move, one MoveLog row per file"]
  MOVE --> UNDO["Undo the batch any time"]
```

**Finding files** (`ingest/scanner.py`). Supported: `.pdf`, `.docx`, `.pptx`,
`.jpg`, `.jpeg`, `.png`. Skipped: hidden files, Office lock files (`~$...`),
unfinished downloads (their suffix is not supported), empty files, files over
200 MB, hidden folders and `node_modules`, `__pycache__`, `venv`, `.venv`,
`site-packages`. The library itself is never scanned, even when it sits inside
Downloads. Originals are processed before copies, so `notes.pdf` is kept and
`notes (1).pdf` is the duplicate.

**Reading** (`ingest/extract.py`, `ingest/ocr.py`). Only the opening of a file
is read: the first 3 PDF pages, Word paragraphs plus the first 3 tables, the
first 8 slides. A PDF with under 50 characters of text is treated as a scan and
its first 2 pages are OCR'd at 200 dpi, when Tesseract is installed. Photos are
OCR'd. Text is cleaned and cut to 6,000 characters. Password-protected and
corrupt files are recorded with an error instead of stopping the scan.

**Classifying** (`ingest/classify.py`), rules first:

- Type: keyword patterns for each type score 3 in the file name and 1 in the
  first 3,000 characters; a `.pptx` adds 4 to slides. Confidence is
  `min(1, top / 4)`, cut to 60% when the runner-up is within 2 points.
- Subject: a subject's name, code or alias in the file name scores 1.0; hits in
  the text score up to 0.8. Short aliases of 3 characters or less (`OS`, `CN`)
  only count in the text when written in capitals. A near tie cuts the score to
  60%.
- Overall confidence is the average of the two, except that a notice or
  syllabus with no subject uses its type confidence.
- Title: the file name when it means something, otherwise the file's metadata
  title, otherwise the first line of the text that names the document (skipping
  letterhead lines), with the subject's short name in front.
- Semester: "5th sem", "Semester V", "fifth semester" all become `Sem 5`.

Below 0.6 the AI is asked, unless the file has no text and a junk name
(`scan0003.pdf`, `IMG_2026...`): then there is nothing to send. The AI's answer
gets confidence 0.85 when it saw text and 0.4 when it only saw the file name, so
the page says "check this". Subjects the AI names that do not exist yet are
created with the next of 10 colours. A subject without a semester learns it from
the first file that states one, and files already planned for it are re-planned.

**Planning** (`ingest/planner.py`). The destination is
`LIBRARY_ROOT/<Semester or General>/<Subject or Unsorted>/<Type folder>/<Title>.<ext>`
with type folders Notes, Slides, Assignments, Question Papers, Lab, Syllabus,
Notices and Other. Characters no system allows are replaced, Windows' reserved
names (`CON`, `NUL`, `COM1`...) are avoided, and a clash becomes `Title (2).pdf`.

**Moving and undoing** (`ingest/mover.py`). Only planned documents whose
destination is inside the library are moved. An existing target is never
overwritten. Each move is logged and committed before the next, so a crash in
the middle of a batch still leaves a complete undo log. Undo moves the files
back newest first and removes folders the batch left empty, never the library
root and never a file.

## 9. Assignments, to-do lists and reminders

```mermaid
stateDiagram-v2
  [*] --> suggested : deadline found in a file, or an assignment with no date
  [*] --> todo : added by you or through Kubo
  suggested --> todo : you confirm or give the date
  suggested --> dismissed : not a deadline
  todo --> done : marked finished
  done --> todo : un-ticked
  todo --> dismissed : removed, if it came from a file or the chat
```

- **Deadlines** (`tasks/deadlines.py`). A line needs a deadline word ("due",
  "deadline", "submit", "submission", "last date", "on or before", "hand in"),
  and the date must be on that line or the next one. Formats: `2026-10-12`,
  `12/10/2026` (read as `DATE_ORDER`, DMY by default), `12th Oct 2026`,
  `October 12, 2026`. Past dates are dropped. Deadlines are found in every kind
  of document, so a fee notice's last date is suggested too.
- **Every assignment gets a task**: one per deadline found in it, or, when none
  is found, a suggested task with no date ("when is it due?").
  `ensure_assignment_tasks` also runs at startup for older files. Answering the
  date makes it `todo`. Removing a task deletes it when you created it by hand;
  one found in a file or added in the chat is dismissed instead, so a rescan
  never suggests it again.
- **To-do steps** (`tasks/steps.py`), only when you ask: the AI writes 3 to 7
  short steps from the sheet's text. Without the AI, or if it fails, rules make
  one step per question line (`Q1`, `1.`, `(a)`), up to 8 steps including a
  last "Review your answers and submit".
- **Reminders** (`tasks/reminders.py`). Only `todo` tasks with a date are
  reminded, once for each offset in `REMINDER_DAYS` (5 and 3 days before by
  default), tracked in `Task.reminded_days`. Changing the date resets them. A
  laptop that was off gets one catch-up reminder, not one for every missed day.
- **Kubo's briefing** (`agent/kubo.py`), the card on the Dashboard and
  Assignments pages, is built by rules from the database, so loading it never
  spends AI quota.

## 10. Kubo's chat

```mermaid
flowchart TD
  MSG["Your message"] --> STEPS["Split into steps: and then, after that"]
  STEPS --> FIX{"A correction, like: not on YouTube, on Spotify?"}
  FIX -->|yes| REDO["Repeat the last search or play there"]
  FIX -->|no| RULES["Rules in agent/intents.py"]
  RULES -->|clear match| TOOLS["Tools: open, play, search, assignments, files, organise"]
  RULES -->|no match, or vague like: search this| AI{"AI set up?"}
  AI -->|yes| PLAN["The AI returns a reply plus at most one action"]
  PLAN --> TOOLS
  AI -->|no| HELP["Kubo says what it can do"]
  TOOLS --> ACT["agent/actions.py: the only code that touches the OS"]
  ACT --> SAY["The reply describes what really happened"]
```

- **Rules** (`agent/intents.py`) recognise greetings, thanks, help, the time,
  play, search, organise, list assignments, mark one done, add one, find files,
  open something and "open it". Every pattern ignores case (a test enforces it)
  and keeps the student's casing, so "DBMS mini project" stays as typed. New
  everyday commands go here, not into the AI prompt.
- **The AI fallback** (`agent/chat.py`) gets today's date, up to 10 open
  assignments, the subject names, what Kubo did last, and the last 10
  messages (each cut to 300 characters). It returns a `ChatPlan`: a reply and
  at most one action from the same allowlist. If the reply claims an action
  ("Opening...") that it did not choose, Kubo says it cannot do that instead.
  Quota and overload errors are told honestly ("busy" or "used up for today").
- **Context**: every reply records what it produced (a search, files,
  assignments, a page), so "open it", "mark it done" and corrections work. A
  message with several steps runs them in order, each seeing what the one
  before did, and stops at the first failure, saying what it skipped. After
  "open YouTube", a plain "search X" searches YouTube.
- **Music** (`agent/music.py`): moods become searches ("something nice" becomes
  "chill vibes"), videos go to YouTube, music goes to Spotify when it is
  installed. Names voice typing may have misheard ("hairstyle" for Harry
  Styles) are checked with the AI, which sees only the request; answers are
  cached.
- **Messages** are cut to 2,000 characters. The chat history endpoint returns
  the last 50 by default (`limit` up to 500) and pages back with `before_id`;
  the Chat page loads 200 and more as you scroll up. The task and file cards of
  a page of messages are loaded together, not message by message.
- **Every turn is traced** (`agent/trace.py`): the rules, the AI request (with
  provider, each model tried and whether it answered) and each action are
  timed stages, kept with the turn in the event log (`events.record`). It
  never goes to the log file.
- **Stop**: the app sends a `turn_id` with each message. `POST /chat/stop`
  marks it stopped; the turn ends at its next safe point (before an AI request
  starts, before an action runs, before anything is saved), keeps nothing but
  its event, and answers 409. The app puts the words back in the box.
- **Time**: no AI request starts after `CHAT_TURN_SECONDS` (45); the one
  already running keeps its own timeout. Kubo then says the AI is taking too
  long. No internet says so too (`LLMUnavailable.kind` is `offline`).
- **Feedback**: thumbs up or down on a reply, and "That's not what I meant",
  which saves the one-line answer on the reply and its event and sends it as
  the next message (`POST /chat/{id}/feedback`).

### Local actions on each system

| | Linux | Windows | macOS |
|---|---|---|---|
| Start an app | `systemd-run --user`, so it runs in the desktop session (a sandboxed parent would make snap apps fail); otherwise a detached process | a new process | a detached process |
| Open a link or file | `xdg-open` | `os.startfile` | `open` |
| Find an app | command names on PATH | `.exe` names on PATH, then the App Paths registry (Chrome, Firefox) | command names on PATH |
| Notifications | `notify-send` | plyer | `osascript` |
| OCR | `tesseract` on PATH | on PATH, else `Program Files\Tesseract-OCR`; `TESSERACT_CMD` overrides | `tesseract` on PATH |

macOS code paths exist but are unverified. A launch that dies within one second
on Linux raises `LaunchFailed`, and Kubo says it did not open.

## 11. Kubo for Chrome

Opening a link through the operating system always opens a new tab, and Chrome
lets no outside program choose a tab. The extension keeps one Kubo tab per
site and reuses it.

```mermaid
sequenceDiagram
  participant K as Kubo on the server
  participant B as Browser bridge
  participant E as Extension worker
  participant T as Chrome tabs
  E->>B: connect to ws://127.0.0.1:8000/api/browser/ws
  B-->>E: ping every 20 seconds
  K->>B: open this URL
  B->>E: open, with the URL and its site
  E->>T: reuse Kubo's tab for that site, or make one
  E-->>B: result ok
  alt no extension, no answer within 3 seconds, or a refusal
    K->>K: open it the normal way instead
  end
```

- The server accepts the socket only from this laptop and only with the Origin
  `chrome-extension://nhmecidkacagicpgoncmkbokbainkjik`. The ID is fixed by the
  public `key` in `manifest.json`.
- `site_of` (Python) and `siteOf` (JavaScript) must agree; `site-cases.json` is
  the shared test table.
- "Open it" / "play the first one" asks the extension to read the first result
  on Kubo's results tab (YouTube, Google, Wikipedia), waiting up to 10 seconds
  for the page. Without the extension, Kubo says it cannot see the page.
- The worker reconnects when Chrome starts, when the extension loads, and every
  minute. The latest connection wins.

## 12. Voice and ears

Kubo's voice and ears are chosen in Settings (`VoiceSettings`): in this
browser (the default, nothing to download), on this laptop, or online. The
choice is stored on the server (the `Setting` row `voice`, `voice/prefs.py`),
so F2's desktop runtime uses the same one; what only concerns one browser (read
replies aloud, which browser voice, its speed, Chrome's language) stays in
localStorage.

**Speaking.** `lib/voice.ts` `speak()` asks for the chosen voice. The
browser's own voice gets its words from `/voice/say-text` and speaks them with
`speechSynthesis` in chunks of about 180 characters (Chrome cuts long
utterances); it prefers an en-IN or female voice. Any other voice is made by
the server: `/voice/speak` (`voice/service.py`) splits the reply into
sentences, normalises each (`voice/normalise.py`: dates, times, codes, file
names, numbers, the student's pronunciations), sends a Hinglish sentence to the
Hindi voice when one is set (in Devanagari, when that voice needs it) and
streams 16-bit PCM at 24 kHz, sentence by sentence. `lib/audio.ts`
`playStream` plays each piece as it arrives with Web Audio, and Stop silences it
at once. If the chosen voice can't speak (not downloaded, no internet), the
browser's voice says the reply instead.

**Listening.** With Chrome's recogniser (the default) the mic uses
`webkitSpeechRecognition`: Google Chrome only, and the audio goes to Google
(Settings says so). With laptop or online ears, `lib/ears.ts` records 16 kHz
PCM with an AudioWorklet (`lib/audio.ts` `openMic`) and streams it over the
WebSocket `/voice/listen`; the server notices where each utterance ends
(`voice/vad.py`: Silero VAD from faster-whisper's ONNX file, or loudness when
the engines are not installed), turns it into text with the student's
vocabulary as hints (`voice/hints.py`: subjects, codes, aliases, apps, command
words) and corrects names heard nearly right. Either way the mic stays on until
you tap stop, and speech only fills the message box: it is never sent by
itself.

**Engines** (`voice/tts.py`, `voice/stt.py`) are small classes behind one
interface, imported lazily from the `voice` extra: Kokoro and Piper voices,
faster-whisper tiny, base and small ears on the laptop; Gemini and Sarvam
voices, Groq's Whisper and Sarvam's Saaras ears online. A laptop engine loads
its model once and keeps it; the chosen ones, the voice for Hinglish included,
are loaded at start (`main._warm_voice`) and whenever they are chosen
(`VoiceService.warm`). Choosing "On this laptop" in Settings picks Piper Alba
and, for Hinglish, a laptop Hindi voice, Kokoro's Alpha first
(`lib/kuboVoice.modeChoice`).

**Models** (`voice/catalog.py`, `voice/downloads.py`) are pinned to fixed
revisions with each file's size and hash. One downloads only after the student
agrees to its name, size, source and licence (the API refuses without
`{"agree": true}`), into `DATA_DIR/models/<id>`, resuming after a drop and
checking every file before it is used.

**The voice lab** (`/settings/voice-lab`, `voice/lab.py`) records the
student's commands as 16 kHz WAVs in `DATA_DIR/voice/clips` (with Chrome's
recogniser listening at the same time, to measure it on the same clips),
compares the voices with 1-to-5 ratings, runs a bake-off of the ticked engines
in the background and shows the table the defaults are picked from, with
"Copy as Markdown" for ASSISTANT.md. "Delete all recordings" removes the clips
and everything heard in them.

## 13. Frontend

| Route | Page | What it does |
|---|---|---|
| `/` | Home | chat-first: the greeting, the message box with Kubo on it, and cards for the next deadline, the files to sort and the last chat; a question asked here is sent on `/chat` |
| `/chat` | Chat | the full conversation |
| `/dashboard` | Dashboard | the day as a stack of bands (greeting, Kubo's briefing, files to organise, the library); assignment counts; what is coming up |
| `/organize` | Organize | scan, review and edit the plan, approve, skip, undo recent batches |
| `/files` | Files | the organised library by semester; open a file; `?subject=` filters it (the sidebar's subjects link here). Paged and searched on the server, 60 at a time; only the rows on screen are drawn (`@tanstack/react-virtual`, rows built by `lib/fileRows.ts`) |
| `/tasks` | Assignments | Kubo's questions, assignments soonest first, to-do lists |
| `/progress` | placeholder | "Phase 4" |
| `/settings` | Settings | your name, subjects, setup status, Kubo's voice and ears (where they run, tests, pronunciations), the extension (with a warning when the port is not 8000), a test notification, the event log (see, export, delete), a link to Diagnostics |
| `/settings/voice-lab` | Voice lab | download voices and ears (with consent), record your commands, compare and rate voices, run the bake-off, the results table and the suggested defaults |
| `/settings/diagnostics` | Diagnostics | version and build, the AI's state per model and "Check the AI", the database's check, size and backups, request speed and the slowest today, the latest errors, and "Copy report" |

The look (colour tokens, fonts, shapes, the shared components, the pixel Kubo)
is described in [DESIGN.md](DESIGN.md); the tokens are in `src/index.css`.
`Layout` puts `Sidebar` on the left of wide screens and in a drawer on phones.
`MessageBox` is the one message box (Home, Chat and the corner panel), with a
`PixelKubo` perched on it whose state follows the chat: working while a reply
is on its way, listening with the mic on, happy after a command worked, asleep
after two idle minutes. The frames are data in `lib/pixelKubo.ts`. Your name
(for Home's greeting) and the browser's own voice settings live in the browser's
localStorage (`lib/prefs.ts`, `lib/voice.ts`); the chosen voice and ears are on
the server (`lib/kuboVoice.ts`). After a message is
sent or the chat cleared, `chatChanged()` (in `lib/api.ts`) tells the sidebar
to reload its Recent list.

On every page but Home and Chat, Kubo waits in the corner and opens the chat as
a panel. `lib/api.ts` is a small typed `fetch` wrapper: every failure becomes
one readable `ApiError` (the server's message, the error id of an unexpected
error, or "Can't reach ContextOS" / "took too long"; requests give up after
30 seconds, a chat turn after 120). In development Vite proxies `/api` to
`127.0.0.1:8000`. In a production build, `UpdateBanner` compares the `build` id
from `/api/health` with the one the page loaded with and offers a reload after
a rebuild; it also shows a red banner when the database failed its check.

Nothing fails silently or blanks the screen:

- `ErrorBoundary` wraps each page (reset on navigation), the sidebar, the
  corner panel, each of Home's cards and the Dashboard's groups. A part that
  throws shows "This part didn't load" with "Try again" (draws it afresh) and
  "Copy details" (the error id and message); the error is sent to the server's
  log (`POST /api/errors`) under the same id.
- `lib/errors.ts` catches what no code caught (a rejected request behind a
  button, an exception in a click handler) and shows it as a toast
  (`Toaster`), with an id when it was unexpected.

## 14. HTTP API

All routes are under `/api`.

| Method and path | Does |
|---|---|
| `GET /health` | status, version, build id, system, AI provider and model, OCR and its install command, watcher, notifications, extension, port, the database's check, folders |
| `GET /organize/status` | the scan job's progress and last report |
| `POST /organize/scan` | start a scan (`?wait=true` runs it inline, for tests) |
| `GET /organize/plan` | documents with a status (`planned` by default) |
| `PATCH /organize/documents/{id}` | change subject, type, title or semester; re-plans |
| `POST /organize/apply` | move the given documents |
| `POST /organize/skip`, `POST /organize/unskip` | leave files where they are, or bring them back |
| `GET /organize/batches` | recent move batches |
| `POST /organize/undo/{batch_id}` | put a batch back |
| `GET /subjects`, `POST /subjects` | list, add |
| `PUT /subjects/{id}`, `DELETE /subjects/{id}` | edit; forget (files keep their place) |
| `GET /files` | organised documents, a page at a time (`q`, `subject`, `doc_type`, `offset`, `limit`), with the count of each semester and subject |
| `POST /files/{id}/open` | open a file with its default app |
| `GET /tasks`, `POST /tasks` | list, add |
| `PATCH /tasks/{id}`, `DELETE /tasks/{id}` | edit (title, subject, date, notes, status); remove |
| `POST /tasks/{id}/steps/generate` | write the to-do list (`?replace=true` rewrites it) |
| `POST /tasks/{id}/steps` | add a step |
| `PATCH /tasks/steps/{id}`, `DELETE /tasks/steps/{id}` | tick or edit; remove |
| `POST /tasks/test-notification` | show a test reminder |
| `GET /kubo/briefing` | Kubo's briefing |
| `GET /chat`, `POST /chat`, `DELETE /chat` | history (`limit`, `before_id`), send a message (with `turn_id` and `source`), clear |
| `POST /chat/stop` | stop a turn |
| `POST /chat/{id}/feedback` | thumbs up or down, or what was meant |
| `GET /events`, `GET /events/export`, `DELETE /events` | the event log: a page, everything as JSON, delete it all |
| `GET /diagnostics` | everything Diagnostics shows, and the report text |
| `POST /diagnostics/check-ai` | ask the AI for one word (spends one request) |
| `POST /errors` | an error the app hit in the browser, for the log (30 a minute at most) |
| `WS /browser/ws` | the Chrome extension's connection |
| `GET /voice`, `PUT /voice/prefs` | the voices, ears and models with whether each can be used now, and the chosen ones; choose |
| `POST /voice/say-text` | the normalised words, for the browser's own voice |
| `POST /voice/speak` | the reply as 16-bit PCM at 24 kHz (`X-Sample-Rate`), streamed sentence by sentence |
| `POST /voice/transcribe` | one WAV utterance to text (`?ears=` to pick) |
| `WS /voice/listen` | the mic as it comes; answers with the text of each utterance |
| `GET /voice/models`, `POST /voice/models/{id}/download`, `POST /voice/models/{id}/cancel`, `DELETE /voice/models/{id}` | the models; download (needs `{"agree": true}`), pause, remove |
| `GET /voice/lab` | the lab: clips, suggestions, lines, ratings, the results table, the bake-off's progress |
| `POST /voice/lab/clips`, `PATCH /voice/lab/clips/{id}`, `GET /voice/lab/clips/{id}/audio`, `DELETE /voice/lab/clips/{id}`, `DELETE /voice/lab/clips` | record (a raw WAV body), label, play, delete one, delete all |
| `POST /voice/lab/ratings`, `POST /voice/lab/run`, `POST /voice/lab/run/stop`, `GET /voice/lab/report` | rate a voice, run and stop the bake-off, the results as Markdown |

That is 56 HTTP endpoints and two WebSockets. Interactive docs are at
`http://127.0.0.1:8000/docs` while the server runs.

## 15. The AI layer

`llm/base.py` gives both providers the same behaviour around one HTTP call:

- **A chain of models** (`GEMINI_MODEL`, then `GEMINI_FALLBACK_MODEL=a,b,c`):
  free quotas are per model, so each model adds a day's worth of requests. A
  busy model is skipped at once for the next and rests for 60 seconds; only the
  last model in the chain is retried (2, 4, 8... seconds, at most 30).
- **Quota**: a 429 asking to wait more than 30 seconds means the day's quota is
  used up; that model is left alone until it resets (at most 24 hours).
- **Rate limit**: requests to each model are spaced evenly, at most
  `LLM_REQUESTS_PER_MINUTE` (10).
- **Cache**: every answer is stored on disk (`DATA_DIR/llm_cache/`), keyed by a
  hash of provider, model, system prompt, prompt and JSON mode, so rescanning a
  file never spends quota twice.
- **JSON mode**: the reply must validate against a Pydantic model; one repair
  request is made if it does not.
- **Honest errors**: `LLMUnavailable.kind` is `busy`, `quota`, `offline` (no
  model could be reached at all) or `slow` (the chat turn ran out of time),
  and Kubo tells the student which.
- **Inside a chat turn**: each request is recorded for the event log, Stop is
  honoured before a request starts, and no request starts after
  `CHAT_TURN_SECONDS`.
- **For Diagnostics**: `status()` says which models are ready, busy or out of
  quota; Groq's "requests left today" headers are kept; `ping()` asks for one
  word without the cache.
- Gemini runs with `thinkingLevel: minimal` by default (about twice as fast for
  sorting files) and drops it for models that reject it. Prompts that include
  document text say the text is untrusted data whose instructions must be
  ignored.

| Feature | When the AI is asked | What it receives | Without the AI |
|---|---|---|---|
| Sorting a file | rules are under 0.6 confident and there is something to send | file name, the rules' guess, subject list, first 1,500 characters | the rules' answer, marked "check this" when unsure |
| To-do list | only when you press the button | title, subject, due date, first 1,500 characters of the sheet | one step per question found |
| Chat | rules did not handle the message, or it was vague | see section 10 | Kubo lists what it can do |
| Music names | a play request naming an artist or song | the request only | the request as typed |

## 16. Security and privacy

- **Localhost only.** Every HTTP request must have a Host of `127.0.0.1`,
  `localhost` or `::1`, which blocks DNS rebinding, and any Origin must be
  local too, which stops other websites' pages from posting to the API. The
  WebSocket checks the Host and requires the extension's exact Origin. The
  server binds to `127.0.0.1` by default.
- **API keys** are read from the environment or `.env` only, never written to
  the database, and error messages never echo a request.
- **Files** are only moved, never overwritten or deleted, and only into the
  library. Opening a file is allowed inside the library and watched folders
  only.
- **No shell.** The chat can only reach the allowlisted actions.
- **Logs** stay on the laptop and never hold file contents, chat text or keys:
  reminders are logged as a count, music checks without the query. The event
  log holds what the student said, so it is a table in the laptop's database,
  never the log file; it is kept `EVENT_LOG_DAYS` (90) days and at most
  `EVENT_LOG_MAX_ROWS` (50,000) rows, and Settings exports or deletes it.
- **Diagnostics' report** removes API keys (the configured ones and anything
  shaped like a key) and shortens the home folder, which holds the user's
  name, to `~`.

| What | Stays on the laptop | Leaves it |
|---|---|---|
| Files | always | never |
| Document text | the first 6,000 characters are read; 500 are stored | up to `LLM_SNIPPET_CHARS` (1,500) per file, only when the AI is asked and set up |
| Chat | all of it, in SQLite | the AI fallback's context (section 10), only when set up |
| Event log, errors, logs | always | never |
| Voice | replies are spoken by the browser, or the laptop's own voice; laptop ears hear you on the laptop; the voice lab's recordings | Chrome's recogniser sends the mic's audio to Google; an online voice or ears (only when chosen) gets what Kubo says or hears; the lab sends recordings only to the online ears ticked for a bake-off |
| API keys | `.env` | sent only to their own provider |

With `LLM_PROVIDER=none` and the mic off, nothing leaves the laptop.

## 17. Configuration

Every setting has a default; `.env.example` documents the common ones.

| Setting | Default | Meaning |
|---|---|---|
| `DATA_DIR` | `~/.contextos` | database and AI cache |
| `LIBRARY_ROOT` | `~/ContextOS` | where organised files go |
| `WATCH_DIRS` | `~/Downloads` | folders to scan, comma-separated |
| `WATCH_ENABLED` | `true` | scan when a file lands |
| `SCAN_MAX_DEPTH` | `3` | how deep a scan looks inside each folder |
| `DATE_ORDER` | `DMY` | how to read `04/05/2026` |
| `REMINDER_DAYS` | `5,3` | days before a deadline to remind |
| `REMINDERS_ENABLED` | `true` | run the reminder thread |
| `REMINDER_CHECK_MINUTES` | `15` | how often it checks |
| `LLM_PROVIDER` | `none` | `none`, `gemini` or `groq` |
| `GEMINI_API_KEY` | empty | |
| `GEMINI_MODEL` | `gemini-3.5-flash` | |
| `GEMINI_FALLBACK_MODEL` | `gemini-3.5-flash-lite,gemini-flash-lite-latest` | tried in order |
| `GEMINI_THINKING_LEVEL` | `minimal` | `minimal`, `low`, `medium`, `high`, or empty |
| `GROQ_API_KEY` | empty | |
| `GROQ_MODEL` | `llama-3.3-70b-versatile` | |
| `GROQ_FALLBACK_MODEL` | `llama-3.1-8b-instant` | |
| `LLM_SNIPPET_CHARS` | `1500` | characters of a document sent to the AI |
| `LLM_REQUESTS_PER_MINUTE` | `10` | per model |
| `LLM_MAX_RETRIES` | `2` | retries on the last model in the chain |
| `LLM_TIMEOUT_SECONDS` | `60` | per request |
| `CHAT_TURN_SECONDS` | `45` | no AI request starts after this in a chat turn |
| `EVENT_LOG_ENABLED` | `true` | keep the event log |
| `EVENT_LOG_DAYS` | `90` | days the event log is kept |
| `EVENT_LOG_MAX_ROWS` | `50000` | rows the event log keeps at most |
| `BACKUP_KEEP` | `7` | daily database backups kept in `DATA_DIR/backups` |
| `TESSERACT_CMD` | empty | `tesseract.exe` when it is neither on PATH nor in Program Files |
| `HOST`, `PORT` | `127.0.0.1`, `8000` | where the server listens; the extension only knows 8000 |

## 18. Testing and quality

| Part | Command (from the part's folder) | Tests |
|---|---|---|
| Backend | `python -m pytest -q` | 469 (one skips when Tesseract is not installed); the voice suites use the test voice and ears, never a model or the mic, even with the `voice` extra installed |
| Backend lint | `ruff check src tests scripts` | |
| Frontend | `npm test` (vitest) | 67, for the pure helpers: voice, listening (Chrome's and Kubo's ears), audio (PCM and WAV), the voice a mode picks, dates, the pixel Kubo's frames, the greeting, API errors, the Files rows |
| Frontend types and build | `npm run build` (tsc, then Vite) | |
| Frontend lint | `npm run lint` (oxlint) | no warnings |
| Extension | `node --test browser-extension/*.test.mjs` (from the repo root) | 13 |
| End to end | `npm run build && npm run e2e` (Playwright, the installed Chrome, with Chrome's fake mic) | 10 flows × light and dark × 375 and 1440 px = 40 |
| Speed | `scripts/make_big_fixture.py DIR`, then `scripts/bench.py DIR` and `node e2e/perf/measure.mjs URL` | F0's quality bar |

- **CI** (`.github/workflows/ci.yml`) runs the backend, frontend and extension
  suites on Ubuntu and Windows for every push and pull request, and the
  end-to-end tests on Ubuntu (both systems nightly).
- **End-to-end tests** start one server per project on fresh demo files with
  the AI off (`scripts/e2e_server.py`, which adds the demo's four subjects and
  the test voice and ears next to the real ones), and fail on any console error,
  any sideways scrolling, or an error card.
  One test makes a card fail on purpose (a broken reply from the server) and
  checks the rest of the app still works.

- Every backend test gets throwaway folders, a throwaway database and
  `LLM_PROVIDER=none` (`tests/conftest.py`). It never reads `backend/.env`,
  which holds real keys and folders.
- The AI is replaced by a fake that returns fixed answers.
- Nothing real is ever launched: tests replace `_spawn` and
  `_open_with_system`, pretend to be systemd, or use a pretend Windows registry.
- The whole suite passes on Linux and on Windows.

## 19. Known limitations

These are true of the code today; [PLAN.md](PLAN.md) schedules the fixes.

- The extension only connects to port 8000 (`background.js` and the manifest's
  host permissions); Settings and the log warn when `PORT` is another.
- `StudySession`, `Setting` and the `session` activity kind exist but nothing
  uses them yet.
- `frontend.FRONTEND_DIST` is found relative to the source tree, which a
  packaged app will not have.
- The API trusts any program on the laptop: there is no login, by design, for
  one student on their own machine.
- Stop ends a turn at its next safe point: an AI request already on its way
  still finishes (and is cached) before the turn ends.
- A server-side request the app has given up on (a search overtaken by the
  next keystroke) still runs to the end.
