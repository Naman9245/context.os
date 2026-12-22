# ContextOS architecture

How ContextOS is built today: the parts, how data moves between them, and the
rules every part follows. It describes the code of 22 December 2026. What comes
next is in [PLAN.md](PLAN.md).

![The parts of Kubo: three ways in, the server and its parts, the disk, Windows or Linux, and what is online](images/architecture.svg)

## 1. In one paragraph

ContextOS is a local desktop agent for university students. A FastAPI server
runs on the student's own laptop (`127.0.0.1:8000`) next to one SQLite file.
It looks in the folders the student picks, reads each new PDF, Word, PowerPoint
or image file, works out its subject and type with a sorter that learns from the
student's own files, and proposes a tidy library (`Semester / Subject / Type /`).
Nothing moves until the student approves, and every move can be undone. Deadlines
found inside files become suggested assignments with to-do lists and desktop
reminders. Kubo, the assistant, talks in the app and, through the desktop app,
over any other program: small talk and everyday commands ("open Spotify", "aaj
kya due hai") are handled by rules on the laptop, and only open-ended questions go
to a free-tier AI model (Gemini or Groq), which is optional.

## 2. The rules every part follows

| Rule | Where it is enforced |
|---|---|
| Never delete a user's file: only move, never overwrite | `ingest/mover.py` - `_move` refuses an existing target |
| Nothing moves without approval | a scan only writes a plan (`DocStatus.planned`); files move on `POST /api/organize/apply` |
| Every move can be undone | one `MoveLog` row per file, committed file by file; `mover.undo_batch` |
| Deadlines found in files are suggestions | `TaskStatus.suggested` until the student answers |
| Kubo's own sorter and rules first, AI second | `classify.LLM_THRESHOLD` (0.6): the AI is asked only about a file the sorter can't place, once per file, and never when the student switched that off; `agent/intents.py` runs before `agent/chat._ask_llm` |
| Private papers are left alone | `kinds.looks_private` (bills, bank and medical papers, IDs, certificates, résumés): not planned, not kept, never sent to the AI |
| Every place has a reason | `Document.reason`, shown under each file in the plan |
| Everything works with no AI | `LLM_PROVIDER=none`; an empty key or an unknown provider means the same, and `Settings.llm_problem` says why in Settings, Diagnostics and the chat; any AI exception falls back to rules; tests run in this mode |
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
    APP["Kubo desktop app<br/>Tauri 2: tray, talk key, orb"]
    subgraph Server["contextos serve: FastAPI on 127.0.0.1:8000"]
      API["/api routers"]
      ING["ingest<br/>scan, read, sort, plan, move"]
      TSK["tasks<br/>deadlines, steps, reminders"]
      AG["agent<br/>Kubo: intents, tools, actions"]
      LLM["llm<br/>Gemini or Groq client"]
      BR["browser bridge"]
      TALK["talk<br/>the orb's turns"]
    end
    DB[("SQLite<br/>~/.contextos/contextos.db")]
    WATCH["Your folders<br/>chosen in the app"]
    LIB["Library<br/>~/ContextOS"]
    OS["Operating system<br/>apps, default browser, notifications"]
  end
  CLOUD["Gemini or Groq API<br/>optional"]
  UI -->|HTTP| API
  EXT -->|WebSocket| BR
  APP -->|WebSockets: key, mic audio| TALK
  APP -.->|starts, restarts| Server
  TALK --> AG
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
| Reading files | PyMuPDF, python-docx, python-pptx; for scans and photos, Tesseract through pytesseract when it is installed, else Windows' own text reader | PDF text and page images, Office files, OCR with nothing to install on Windows |
| Sorting files | plain Python: TF-IDF word weights and a nearest-centroid match, plus codes, names and folders (`ingest/sorter.py`) | learns from a few dozen files in milliseconds, explains itself, needs no GPU, no library and no model file |
| Background work | watchdog, Python threads | folder watching, scans, reminder checks |
| Notifications | `notify-send` (Linux), `osascript` (macOS), plyer (Windows) | Kubo's reminders |
| UI | React 19, React Router 7, Vite 8, TypeScript 6, Tailwind CSS 4; Gabarito, Figtree and JetBrains Mono fonts bundled through fontsource | single-page app styled by the design system in [DESIGN.md](DESIGN.md); Recharts 3 is installed for the Phase 04 charts |
| Voice | the browser's `speechSynthesis` and `webkitSpeechRecognition` by default; with the `voice` extra, faster-whisper (ears), Kokoro and Piper (voices) and Silero VAD on the laptop; Groq, Gemini and Sarvam online | the voice lab picks the defaults; models download only with consent |
| Chrome extension | Manifest V3 service worker (Chrome 116+) | reuses one tab per site, opens the first result |
| Desktop app | Tauri 2 in Rust: WebView2 on Windows, WebKitGTK on Linux; the `windows` crate for the keyboard hook | the tray, the talk key in every app and the orb on top, in a few MB on top of the browser engine Windows already has |
| Quality | pytest, ruff, vitest, oxlint, tsc, `node --test` | one command per part, all must pass |

Versions installed and tested on 22 December 2026: Python 3.13.5, FastAPI 0.162.0,
Uvicorn 0.54.0, SQLModel 0.0.48, SQLAlchemy 2.1.6, Pydantic 2.14.2, httpx 0.28.1,
PyMuPDF 2.0, watchdog 6.0.0, plyer 2.1.0, faster-whisper 1.2.1, React 19.3.0, Vite
8.3.1, TypeScript 6.0.3, Tailwind CSS 4.3.3, Playwright 1.65.1, Node 22.17.0. The
desktop app was built on 17 December 2026 with Rust 1.100.1, Tauri 2.13.1 and
WebView2 159.

The backend's heavier dependencies are opt-in extras in `backend/pyproject.toml`:

| Extra | Brings | Needed for |
|---|---|---|
| `llm` | httpx | Gemini or Groq |
| `ingest` | pymupdf, pytesseract, python-docx, python-pptx, watchdog | reading files, OCR, folder watching |
| `reminders` | plyer | desktop notifications on Windows |
| `voice` | faster-whisper, piper-tts, kokoro-onnx, onnxruntime, numpy | voices and ears on the laptop (models download later, with consent) |
| `dev` | pytest, ruff, httpx, psutil | tests, lint, and the soak test's measurements |

## 5. Repository map

```text
context.os/
├── backend/
│   ├── pyproject.toml           package, extras, ruff and pytest settings
│   ├── scripts/
│   │   ├── make_demo_files.py   a folder of messy demo files to try it safely
│   │   ├── e2e_server.py        serve the built app on fresh demo files (end-to-end tests, demos)
│   │   ├── make_big_fixture.py  a 10,000-file library, to measure speed against
│   │   ├── bench.py             time every endpoint against it
│   │   ├── talk_turns.py        hundreds of orb turns through a running server, from recorded audio
│   │   └── soak.py              hours of turns, with memory and CPU written down (F2)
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
│   │   ├── live.py              tells open pages that the chat or the voice changed
│   │   ├── api/                 routers: health, organize, folders, subjects, files, tasks, chat, browser, events, diagnostics, voice, talk, live
│   │   ├── ingest/              finding and reading: folders, scanner, watcher, extract, ocr, winocr
│   │   │                        the sorter: words, courses, syllabus, names, kinds, sorter, learning, classify
│   │   │                        planning and moving: jobs, pipeline, planner, mover
│   │   ├── tasks/               deadlines, service, steps, reminders
│   │   ├── agent/               chat, exchange, trace, intents, smalltalk, tools, actions, apps, music, kubo, notify
│   │   ├── llm/                 base (retries, fallback, JSON), gemini, groq, cache, ratelimit
│   │   ├── voice/               normalise, hindi, tts, stt, vad, hints, catalog, downloads, setup, service, prefs, lab, audio, fake
│   │   ├── talk/                the orb's turns (F2): turns, prefs, privacy, harness
│   │   └── progress/            empty: Phase 04 goes here
│   └── tests/                   pytest suites and fixtures
├── frontend/
│   ├── src/
│   │   ├── App.tsx              routes
│   │   ├── pages/               Home, Chat, Dashboard, Organize, Files, Tasks, Settings, Diagnostics, VoiceLab, Orb, Quick
│   │   ├── components/          Layout, Sidebar, MessageBox, ChatPanel, ErrorBoundary, Toaster, EventLog, Kubo, ui, UpdateBanner, VoiceSettings, TalkSettings, organize/ (the plan's parts), voice/ (the lab's parts), ...
│   │   └── lib/                 api.ts (fetch wrapper and types), errors.ts, toast.ts, fileRows.ts, plan.ts, voice.ts, audio.ts, ears.ts, kuboVoice.ts, voiceApi.ts, pixelKubo.ts, prefs.ts, labels.ts, orb.ts, live.ts, shell.ts, hooks
│   ├── e2e/                     Playwright: the main flows (flows.spec.ts), sorting (organize.spec.ts), voice (voice.spec.ts), the orb (orb.spec.ts), perf/measure.mjs
│   └── playwright.config.ts     four projects: light and dark, at 375 and 1440 px
├── browser-extension/           Kubo for Chrome: manifest.json, background.js, kubo.js, tests
├── desktop/                     Kubo's desktop app (F2)
│   ├── src-tauri/               Rust: lib (tray, windows), server (supervisor), link, keys, win, other, orb, store
│   ├── starting/                the "Kubo is starting" page shown until the server answers
│   └── scripts/make_icons.mjs   draws the icons from the pixel Kubo
├── .github/workflows/ci.yml     every suite on Ubuntu and Windows, the desktop app's too
├── docs/                        ARCHITECTURE.md (this file), PLAN.md, DESIGN.md, ASSISTANT.md, KUBO.md, prd/ (one PRD per phase), images/ (the drawings and screenshots)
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
   4. looks in the folders chosen in the app, if any, instead of `WATCH_DIRS`
      (`folders.use_saved`), and gives every assignment already in the database
      its task (`tasks.service.ensure_assignment_tasks`);
   5. starts housekeeping (`maintenance.py`): at once and then hourly, today's
      backup (seven kept), the event log trimmed, `PRAGMA optimize`, and, once,
      AI cache entries older than 90 days removed;
   6. if `REMINDERS_ENABLED`, starts the reminder thread, which checks at once
      and then every `REMINDER_CHECK_MINUTES` (15);
   7. if `WATCH_ENABLED` and watchdog is installed, starts a watcher on each of
      those folders, `SCAN_MAX_DEPTH` levels deep and never inside the library
      (`watcher.restart_watcher`, called again when the student changes the
      folders);
   8. loads the chosen voice and ears in the background, if they run on the
      laptop.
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
  DOCUMENT ||--o| DOCWORDS : "its words, to learn from"
  DOCUMENT ||--o{ COURSE : "a syllabus lists"
  TASK ||--o{ TASKSTEP : "to-do list"
```

`ActivityEvent`, `ChatMessage`, `Event`, `ErrorRecord` and `Setting` stand
alone.

| Table | Holds | Key fields |
|---|---|---|
| `Subject` | the student's courses | `name` (unique), `code`, `aliases` (JSON list, e.g. `["DBMS", "BCS403"]`), `semester`, `color` |
| `Document` | what ContextOS knows about each file | `sha256` (unique), `original_path`, `current_path`, `planned_path`, `doc_type`, `subject_id`, `title`, `semester`, `confidence`, `classified_by` (`rules` for Kubo's own sorter, `you`, or the provider's name), `extraction` (`pdf`, `ocr`, `ocr_unavailable`, `docx`, `pptx`, `image`, `none`), `text_snippet` (first 500 characters), `status`, `error`; for the sorter: `reason` (why it goes there, or stays), `solved` (an answered copy), `wanted` (you brought it back after Kubo left it), `sorter` (which version of the sorter last looked at it) |
| `DocWords` | what Kubo learns from one file | `document_id`, `words` (its 120 commonest telling words and their counts), `direct` (the file says its subject itself), `kept` (its first 3,000 characters, only while it waits in the plan) |
| `Course` | a course read in the student's syllabus | `code`, `name`, `semester`, `words`, `document_id`; it becomes a `Subject` when a file belongs to it |
| `MoveLog` | every move, for undo | `batch_id`, `document_id`, `from_path`, `to_path`, `moved_at`, `undone` |
| `Task` | assignments and reminders | `title`, `notes`, `subject_id`, `due_at`, `source` (`manual`, `chat`, `extracted`), `source_document_id`, `status`, `completed_at`, `reminded_days` |
| `TaskStep` | one line of a to-do list | `task_id`, `text`, `done`, `position`, `written_by` (`you`, `rules` or the provider's name) |
| `StudySession` | study time | `subject_id`, `started_at`, `ended_at`, `minutes`; defined, not used yet (Phase 04) |
| `ActivityEvent` | things worth counting in a week | `kind` (`task_done`, `files_organized`, `session`), `ref_id`, `count`, `at`; written when a task is finished (removed if it is un-ticked) and for each organised batch; `session` is not used yet |
| `ChatMessage` | the conversation with Kubo | `role` (`user` or `kubo`), `text`, `payload` (JSON: actions, task and file cards, suggestions, who answered, context, feedback) |
| `Event` | the event log: one chat turn and how it went | `at`, `source` (`typed`, `voice`, `orb`), `text`, `route` (`rules` or `ai`), `intent`, `actions`, `outcome` (`ok`, `failed`, `unclear`, `stopped`, `error`), `total_ms`, `stages` (JSON: each stage's time, the AI's attempts), `ai_requests`, `reply_id`, `feedback`, `correction`, `error_id` |
| `ErrorRecord` | the latest unexpected errors, for Diagnostics (200 kept) | `at`, `error_id`, `source` (`server` or `app`), `where`, `kind`, `message` (keys and the home folder removed) |
| `Setting` | key/value pairs | `voice` (the chosen voice and ears), `talk` (the talk key and how Kubo answers), `folders` (where Kubo looks), `sorter` (what it has learned, for the card on Organize), `ask_ai` (may the AI see files Kubo can't place) |

Enums: `DocType` is `notes`, `slides`, `assignment`, `question_paper`, `lab`,
`project`, `syllabus`, `notice`, `research`, `other`. `DocStatus` is `new`, `planned`, `organized`,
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

## 8. The file organiser

![Found, read, clues weighed, decided, approved by you, moved to its own folder; and what teaches Kubo](images/sorting.svg)

A scan runs in the background (`ingest/jobs.py`), started by a new file in one of
the folders (after 3 quiet seconds), by "Scan now", by new folders, or by asking
Kubo to organise. It writes a plan and touches no file.

```mermaid
flowchart TD
  WALK["Walk the chosen folders, skipping the library"] --> KNOWN{"Seen before?"}
  KNOWN -->|"same size and time, or same content"| SKIP["Skip, follow a file you moved, or report a duplicate"]
  KNOWN -->|new| READ["Read the opening text; a syllabus is read first, and whole"]
  READ --> R1{"Round 1: does it say its subject and semester itself?"}
  R1 -->|"yes: a code, its name, its folder"| LEARN["Decided, and its words teach Kubo"]
  R1 -->|no| R2["Round 2: words, the files around it, another version of it"]
  LEARN --> R2
  R2 -->|"up to 3 passes: each one settled can settle another"| R2
  R2 --> SURE{"0.6 sure or more?"}
  SURE -->|yes| PLAN["In the plan, with the reason"]
  SURE -->|"no, and the AI may be asked"| R3["Round 3: the AI, once per file"]
  SURE -->|"no AI"| CHECK["In the plan, marked: check this"]
  SURE -->|"private, or nothing says college work"| LEFT["Left where it is"]
  R3 --> PLAN
  PLAN --> REVIEW["Organize page: tick, edit, leave or approve"]
  CHECK --> REVIEW
  REVIEW -->|"an edit teaches Kubo"| R2
  REVIEW --> MOVE["Move, one MoveLog row per file; undo any time"]
```

**Choosing folders** (`ingest/folders.py`, `api/folders.py`). The student picks up
to 40 folders in the app; they are kept in the database and replace `WATCH_DIRS`.
Kubo suggests folders whose names look like studies ("sem 4", "dbms lab",
"question papers"), two levels deep in Documents, Desktop, OneDrive and Downloads,
and says how many files each holds. A whole drive, the home folder, a system folder
or the library is refused. Files of a folder taken off the list leave the plan and
nothing else happens to them.

**Finding files** (`ingest/scanner.py`). Supported: `.pdf`, `.docx`, `.pptx`,
`.jpg`, `.jpeg`, `.png`. Skipped: hidden files, Office lock files (`~$...`),
unfinished downloads (their suffix is not supported), empty files, files over
200 MB, hidden folders and `node_modules`, `__pycache__`, `venv`, `.venv`,
`site-packages`, and the pictures inside a program's folder (moving them would
break it). The library itself is never scanned, even when it sits inside
Downloads. Originals are processed before copies, so `notes.pdf` is kept and
`notes (1).pdf` is the duplicate.

**Reading** (`ingest/extract.py`, `ocr.py`, `winocr.py`). Only the opening of a
file is read: the first 3 PDF pages, Word paragraphs plus the first 3 tables, the
first 8 slides, cut to 6,000 characters. A syllabus is read whole, up to 250
pages, for its courses. A PDF with under 50 characters of text, or only a scanner
app's mark, is a scan: its first 2 pages are read as pictures at 200 dpi, as
photos are. Tesseract does it when installed; on Windows, Windows' own reader does
otherwise (`Windows.Media.Ocr`, through one hidden PowerShell that gets the
pictures over a pipe, never a file, and closes after a minute without work). What
comes out of handwriting is mostly noise, so text that doesn't read like language
is dropped (`legible`). Password-protected and corrupt files are recorded with an
error instead of stopping the scan.

**The sorter** decides three things about a file, each with a reason.

*Its subject* (`ingest/sorter.py`). `Knowledge` is built afresh for every scan
from what Kubo knows: 98 common courses that ship with it (`courses.py`), the
courses of the student's syllabus (`syllabus.py`), their subjects, and the words of
their own files. It weighs these clues:

| Clue | How strong |
|---|---|
| A course code ("BCS403") | 0.97 in the file's name; in its text 0.95 near the top and 0.8 further down, shared out when several courses' codes are there |
| The subject's name in the file's name | 0.9; a short name (`CN`) 0.8 in capitals, 0.65 otherwise |
| The subject's name as a title at the top of the text | 0.85; a short name 0.7 |
| Another version of a file it knows ("notes (1)", "notes final") | 0.75 |
| Its words: a TF-IDF match with what each subject's files are about | up to 0.75 |
| The other files in its folder, when 7 in 10 are about one subject | 0.65 to 0.8 |
| The folder's own name | 0.7 |
| The subject mentioned somewhere in the text | 0.35 to 0.6 |

Clues of different kinds add up as `1 - (1 - a)(1 - b)...`, and a close second
subject lowers the result. Short names of 3 letters or fewer (`OS`, `CN`) count in
a text only in capitals. In a project report the text counts for less: it is about
what the project does (a hostel, a library), not the course. The student's own
names win over the syllabus, and the syllabus over the built-in list.

*Its kind* (`ingest/kinds.py`). Signs in the name score 3 ("module 3" scores 2),
clear signs in the text 2 and 0.75 for each more, weak ones 0.5, a folder called
"question papers" 1.5; a `.pptx` adds 4 to slides. How sure is
`top / (top + 1.5)`, cut to 65% when the second kind is within 1 point.

*Whether to leave it alone* (`kinds.looks_private`): bills, receipts and tickets;
bank and money papers; identity papers; medical papers; certificates and official
letters; résumés. A college's own fee notice is a notice, not a bill. In a folder
that isn't about studies, a file with no sign of college work is left alone too.
The student can bring any of them back.

The answer's confidence is 0.6 of the subject's and 0.4 of the kind's. From 0.6 on
it is "sure". The title is the file's name when it means something, otherwise its
metadata title, the biggest line of its first page or the first line that names
the document, with the subject's short name in front. "5th sem", "Semester V" and
"fifth semester" all become `Sem 5`; a course known from the syllabus brings its
semester with it.

**Learning** (`ingest/learning.py`). Kubo learns from files that say their subject
themselves, from those the student approved, and from corrections, which win. It
keeps the 120 commonest telling words of each file, never the file, and uses the 60
newest files of each subject. Of a private-looking file it keeps only the name, and
that it was left alone. A correction is applied at once to the other files waiting
in the plan (`pipeline.look_again`, up to 60 files, well under a second), without
the AI. After each scan `check` tests the sorter on the student's own files, by
words alone, leaving each file out in turn; the Organize page shows the result.
When `SORTER_VERSION` goes up, files still waiting in the plan are looked at again.

**The AI, last** (`classify.ask_ai`). It is asked only when a provider is set up,
the student hasn't switched it off (Organize, "Ask Gemini about a file Kubo can't
place itself"), the sorter is under 0.6, the file doesn't look private and there is
something to read or a name that says something. It gets the file's name, the
sorter's guess, up to 60 of the student's subjects and courses, and the first 1,500
characters. Its answer counts 0.85 when it saw text and 0.4 when it saw only the
name, so the page says "check this". One file's answer can settle its neighbours.
A subject the AI or a syllabus names is created with the next of 10 colours when a
file belongs to it.

**Planning** (`ingest/planner.py`). The destination is
`LIBRARY_ROOT/<Semester or General>/<Subject or Unsorted>/<Type folder>/<Title>.<ext>`
with type folders Notes, Slides, Assignments, Question Papers, Lab, Projects,
Syllabus, Notices, Research Papers and Other. A notice, a syllabus or a paper about
no single subject goes straight under its semester. Characters no system allows are
replaced, Windows' reserved names (`CON`, `NUL`, `COM1`...) are avoided, and a clash
becomes `Title (2).pdf`.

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
  never suggests it again. Kubo doesn't ask about an answered copy, a file it left
  alone, or a sheet older than 45 days (`tasks.service.wants_a_date`).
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
  RULES -->|"hi, thanks, how are you"| SMALL["Small talk: a line in your language, not the last one again"]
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
  everyday commands go here, not into the AI prompt. The commonest Hinglish
  commands are rules too: "calculator kholo", "YouTube pe lofi chalao", "aaj kya
  due hai" (F6 adds the other verbs). "DBMS record due friday" adds a task, but a
  question ("which record is due friday?", "record kab due hai") never does.
- **Small talk** (`agent/smalltalk.py`) is rules too, so hello is instant and works
  without AI: hello by the time of day, how are you, thanks, praise, who are you,
  bye, good night. A line never comes twice in a row, a second hello within 10
  minutes gets a short one, and the first after 3 hours brings the most urgent
  deadline.
- **The language** of an answer is the student's (`smalltalk.language`): English,
  Hinglish or Hindi, for rules (`Tools.say` has every reply twice) and the AI alike.
- **The AI fallback** (`agent/chat.py`) is told Kubo's character (short, warm, plain,
  never "As an AI") and how to talk in the student's language, with examples in that
  one only. It gets today's date, up to 10 open
  assignments, the subject names, what Kubo did last, and the last 10
  messages (each cut to 300 characters). It returns a `ChatPlan`: a reply and
  at most one action from the same allowlist. If the reply claims an action
  ("Opening...", "khol raha hoon") that it did not choose, Kubo says it cannot do
  that instead. Quota and overload errors are told honestly ("busy" or "used up for
  today").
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
- **Time**: a turn asks the AI for `CHAT_TURN_SECONDS` (45) at most in all. A model
  with a backup gets 8 seconds to answer, then the next one is asked. When the time
  is up Kubo says the AI is taking too long. No internet says so too (`LLMUnavailable.kind` is `offline`).
- **Feedback**: thumbs up or down on a reply, and "That's not what I meant",
  which saves the one-line answer on the reply and its event and sends it as
  the next message (`POST /chat/{id}/feedback`).

### Local actions on each system

| | Linux | Windows | macOS |
|---|---|---|---|
| Start an app | `systemd-run --user`, so it runs in the desktop session (a sandboxed parent would make snap apps fail); otherwise a detached process | a new process | a detached process |
| Open a link or file | `xdg-open` | `os.startfile` | `open` |
| Find an app | command names on PATH | `.exe` names on PATH, the App Paths registry (Chrome, Firefox), its Start menu shortcut (Discord, Telegram), then its Microsoft Store entry (WhatsApp); else its website | command names on PATH |
| Notifications | `notify-send` | plyer | `osascript` |
| OCR | `tesseract` on PATH | Tesseract on PATH, in `Program Files\Tesseract-OCR` or at `TESSERACT_CMD`; otherwise Windows' own reader | `tesseract` on PATH |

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
names, numbers, the student's pronunciations), sends a Hinglish reply to the
Hindi voice when one is set (in Devanagari, when that voice needs it:
`voice/hindi.py` writes out the verbs) and streams 16-bit PCM at 24 kHz, sentence
by sentence. One voice says a whole reply, even with an English title in it. A
slow voice gets long sentences in pieces, cut at their commas, and what was said
lately is kept in memory (30 MB). `lib/audio.ts` `playStream` plays each piece as
it arrives with Web Audio, and Stop silences it at once. If the chosen voice can't speak (not downloaded, no internet), the
browser's voice says the reply instead.

**Listening.** With Chrome's recogniser (the default) the mic uses
`webkitSpeechRecognition`: Google Chrome only, and the audio goes to Google
(Settings says so). With laptop or online ears, `lib/ears.ts` records 16 kHz
PCM with an AudioWorklet (`lib/audio.ts` `openMic`: one audio context and its
worklet nodes serve every recording, since WebView2 never frees a context that
has had one) and streams it over the WebSocket `/voice/listen`; the server
notices where each utterance ends
(`voice/vad.py`: Silero VAD from faster-whisper's ONNX file, or loudness when
the engines are not installed), turns it into text with the student's
vocabulary as hints (`voice/hints.py`: command words, subjects, codes, aliases
and apps, then a few Hinglish commands to write like) and corrects names heard
nearly right. Either way the mic stays on until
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
checking every file before it is used. `voice/setup.py` gets the recommended set
after one yes (Piper Alba, Kokoro for Hinglish, Whisper base) and switches to it
when the last file arrives; its card in Settings is still to come.

**The voice lab** (`/settings/voice-lab`, `voice/lab.py`) records the
student's commands as 16 kHz WAVs in `DATA_DIR/voice/clips` (with Chrome's
recogniser listening at the same time, to measure it on the same clips),
compares the voices with 1-to-5 ratings, runs a bake-off of the ticked engines
in the background and shows the table the defaults are picked from, with
"Copy as Markdown" for ASSISTANT.md. "Delete all recordings" removes the clips
and everything heard in them.

## 13. Talk from anywhere (F2)

Kubo's desktop app (`desktop/`, Tauri 2) runs from login, in the tray. In any
app, hold the talk key, talk and let go: a small orb with the pixel Kubo shows
each state, on top of everything, without taking the focus, while the server
hears, does and answers aloud. The default key is Space held for 2 seconds (the
student's choice, 17 December 2026); a shorter press still types a space.

```mermaid
sequenceDiagram
  participant K as Space, in any app
  participant A as Desktop app (Rust)
  participant T as TurnManager (server)
  participant O as Orb page (WebView2)
  K->>A: held 0.5 s
  A->>T: key arming
  T-->>A: state: show the orb (a ring fills)
  K->>A: held 1.7 s
  A->>T: key prepare
  T->>O: mic open
  K->>A: held 2 s
  A->>T: key start
  T->>O: state listening
  O->>T: 16 kHz PCM in 20 ms pieces
  K->>A: let go
  A->>T: key end
  Note over T: the ears, then the chat: rules first, then the AI, then the action
  T->>O: speak: the reply
  O->>T: voice start, voice end
  T-->>A: state idle: hide the orb
```

**The parts.**

| Part | Where | Does |
|---|---|---|
| The app | `desktop/src-tauri/src/lib.rs` | the tray (Open Kubo, Microphone on, Pause Kubo, Settings, Start with Windows, Quit Kubo), one copy only, start with Windows (per user, no admin rights; switched on at the first start of a release build), the three windows, the server's link |
| The supervisor | `server.rs` | uses a server already on port 8000, else starts `backend/.venv`'s `pythonw -m contextos.cli serve` with no console window; checks `/api/health`; starts it again at once when it dies, then waits 1, 2, 5, 10, 30 s between tries; stops the server it started on Quit |
| The link | `link.rs` | the WebSocket `/api/talk/shell`, reconnecting (250 ms to 5 s) |
| The key | `keys.rs` | a pure state machine: which presses are Kubo's and which belong to the app (unit tested) |
| Windows | `win.rs` | the low-level keyboard hook on its own thread (a mouse hook only while a press is pending), replaying held keys with `SendInput`, the quick-type hotkey, the check that another app hasn't taken the key, the full-screen check, sleep, resume, lock and unlock, showing the orb without activating it, the mic permission |
| Linux | `other.rs` | Ctrl+Alt+Space through Tauri's global-shortcut plugin (press and release) |
| The orb's place | `orb.rs`, `store.rs` | bottom right of the work area, so never over the taskbar; where the student left it (`shell.json` in the app's config folder), kept on screen |
| The orb | `/orb`: `pages/Orb.tsx`, `lib/orb.ts` | the WebSocket `/api/talk/orb`: opens the mic when told and streams it, shows the state with `PixelKubo`, the words as they come, the reply and one compact card; plays Kubo's voice; clicking opens the chat, Esc cancels. Idle, it is hidden and its animations pause |
| Quick type | `/quick`: `pages/Quick.tsx` | Ctrl+Alt+K by default: a one-line box in the middle of the screen; Enter sends (`POST /api/talk/type`), Esc closes; the answer shows in the orb |
| The turns | `backend/src/contextos/talk/turns.py` | `TurnManager`, the one copy of what the orb shows: idle, arming, listening, thinking, speaking, done, failed or needs you |
| Settings | `talk/prefs.py`, `components/TalkSettings.tsx` | the key and its hold, hold or tap, talking over Kubo, speak every answer or short ones, the chime, the quick-type key; stored on the server (the `Setting` "talk") and sent to the app when they change |
| One conversation | `agent/exchange.py`, `live.py` | the chat page and the orb run each exchange through the same code, so they share the history and `Reply.context`; the WebSocket `/api/live` tells open pages the chat or the voice changed |

**Why the mic and the voice live in the orb's page.** The browser engine
gives echo cancellation and noise suppression (so talking over Kubo hears the
student, not Kubo's own voice), follows Windows' default microphone when a
headset connects, and runs the same audio code as the app (`lib/audio.ts`).
In Python the server would need PortAudio, and in Rust the app its own capture
and echo cancellation. WebView2 grants the mic to one origin only, the server's
`http://127.0.0.1:8000`.

**The key.** The hook takes Space when it goes down and decides later:

- let go within 2 s: the space is typed then, as the key comes up;
- another key while Space is down (fast typing, a shortcut): Space goes
  through first, then that key, in order;
- a mouse click while Space is down: both go through at once, so Figma's
  hold-Space-to-pan works;
- Space with Ctrl, Alt, Shift or Win: left alone;
- after 0.5 s the orb shows a filling ring ("Keep holding"); at 1.7 s the mic
  opens early (prepare), at 2 s Kubo listens (start); letting go sends.

In a full-screen game or video, or while presenting
(`SHQueryUserNotificationState`), Space is left to that app; another talk key
still works there. Paused, or with no server, the key is left alone. While Kubo
listens, thinks or speaks, a 300 ms hold of the key interrupts it and starts a
new turn, and Esc stops it. Another key can be chosen in Settings: Right Ctrl,
Right Alt, Right Shift, Caps Lock, Scroll Lock, Pause, Insert or F1 to F24, with
its own hold; modifier keys are only watched, never held back. Settings warns
when another app has registered the key or the quick-type shortcut.

**Trust.** The mic opens only when the server says so (prepare and start),
stays open only while the key is held or a turn is live, and closes when the
turn ends; the orb shows a mic dot whenever it is open, and "Microphone on" off
in the tray shows a crossed-out mic and refuses to open it. Windows' microphone
privacy switches are read at start and before each turn (`talk/privacy.py`);
when one blocks desktop apps, the orb explains the fix with a button for
Windows' microphone settings (`ms-settings:privacy-microphone`, the only
address outside the app that the desktop app opens). No audio is kept. The event
log holds the turn's words and stages; the log file never holds the words.

**Real life.** Sleep forgets a held key and ends the turn; resume and unlock
put the hooks back. A microphone unplugged mid-turn ends the turn with a
reason, and the next turn uses Windows' default device. Without internet, rules
commands still work and the AI says honestly that it is offline. If the server
stops mid-turn, the orb says "Kubo's server stopped. It's starting again: try in
a moment."; the supervisor starts it again, and the app and the orb reconnect
(373 ms after it answered again, measured).

**Speaking and interrupting.** Every answer is said in full (the student's
choice; "short ones" in Settings shows a long answer instead), and its cards
still show in the orb. Talking over Kubo (three 32 ms frames of sure speech,
after its first 400 ms, while its own echo settles) or holding the key stops
its voice, and the new turn begins. Each orb turn's event in the event log
carries its stages: `key` (the hold reached, until "listening" is on screen),
`phrase`, `release`, `listen`, `ears`, the chat's own (`rules`, `act`, `ai`),
`voice` and `barge_in`.

**Building the app.** A one-time setup on Windows: Rust through rustup (the
MSVC toolchain) and Visual Studio 2022 Build Tools with "Desktop development
with C++" (MSVC and the Windows SDK); WebView2 comes with Windows 11. On Linux:
`libwebkit2gtk-4.1-dev`, `libayatana-appindicator3-dev`, `librsvg2-dev`,
`libxdo-dev` and `libssl-dev`. Then, from `desktop/src-tauri`, `cargo build`
(a debug build, never set to start with Windows) or `cargo build --release`
(`target/release/kubo.exe`). The app shows the server's pages, so the frontend
must be built and the backend's `.venv` must exist. The icons are drawn from
the pixel Kubo by `node desktop/scripts/make_icons.mjs`. Three variables are
for development: `KUBO_ATTACH=1` uses a running server and never starts one,
`KUBO_BACKEND` points at another backend folder, and `KUBO_TEST_MEDIA=1` gives
the windows a fake microphone and no sound (`scripts/soak.py --shell`).

**Linux.** On X11 the talk shortcut is Ctrl+Alt+Space: Kubo listens while it
is held, with no 2 s wait, since a shortcut types nothing (the shortcut library
reports press and release, but cannot hold back a single key the way the
Windows hook does). Quick type works as on Windows. Wayland
keeps keys from other apps: the shortcut reaches Kubo only while an X11 app is
in front, and native Wayland apps never pass it on. There, the tray, the app
and its mic button still work. The Linux code is built and linted in CI but has
not been tried on a Linux desktop yet.

## 14. Frontend

| Route | Page | What it does |
|---|---|---|
| `/` | Home | chat-first: the greeting, the message box with Kubo on it, and cards for the next deadline, the files to sort and the last chat; a question asked here is sent on `/chat` |
| `/chat` | Chat | the full conversation |
| `/dashboard` | Dashboard | the day as a stack of bands (greeting, Kubo's briefing, files to organise, the library); assignment counts; what is coming up |
| `/organize` | Organize | choose the folders (with Kubo's suggestions), scan, the plan by semester and subject with the reason under each file, tick the sure ones, edit, leave, move, undo recent batches; the files left where they are, with "Bring back"; what Kubo has learned, and whether it may ask the AI. The parts are in `components/organize/`, the grouping in `lib/plan.ts` |
| `/files` | Files | the organised library by semester; open a file; `?subject=` filters it (the sidebar's subjects link here). Paged and searched on the server, 60 at a time; only the rows on screen are drawn (`@tanstack/react-virtual`, rows built by `lib/fileRows.ts`) |
| `/tasks` | Assignments | Kubo's questions, assignments soonest first, to-do lists |
| `/progress` | placeholder | "Phase 4" |
| `/settings` | Settings | your name, the folders Kubo looks in, subjects, setup status, Kubo's voice and ears (where they run, tests, pronunciations), talking from anywhere (the key and its hold, hold or tap, speaking, the quick-type key, the desktop app's state, Windows' mic access), the extension (with a warning when the port is not 8000), a test notification, the event log (see, export, delete), a link to Diagnostics |
| `/settings/voice-lab` | Voice lab | download voices and ears (with consent), record your commands, compare and rate voices, run the bake-off, the results table and the suggested defaults |
| `/orb` | the orb | drawn in the desktop app's always-on-top window, outside the sidebar layout (section 13) |
| `/quick` | quick type | the desktop app's one-line command box |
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

## 15. HTTP API

All routes are under `/api`.

| Method and path | Does |
|---|---|
| `GET /health` | status, version, build id, system, the AI in use and its model or why it is off, OCR and its install command, watcher, notifications, extension, port, the database's check, folders |
| `GET /organize/status` | the scan job's progress and last report |
| `POST /organize/scan` | start a scan (`?wait=true` runs it inline, for tests) |
| `GET /organize/plan` | the plan; with `?status=skipped`, the files left where they are |
| `PATCH /organize/documents/{id}` | say what a file is (subject, type, title, semester): re-plans it, and looks at the ones like it again (`also`: how many changed) |
| `GET /organize/sorter`, `PUT /organize/sorter` | what Kubo has learned and how well it does; may the AI see files it can't place |
| `POST /organize/apply` | move the given documents |
| `POST /organize/skip`, `POST /organize/unskip` | leave files where they are, or bring them back |
| `GET /organize/batches` | recent move batches |
| `POST /organize/undo/{batch_id}` | put a batch back |
| `GET /folders`, `PUT /folders` | the folders Kubo looks in; choose them (starts a scan) |
| `GET /folders/suggestions` | folders that look like studies, with their number of files |
| `GET /folders/inside` | the folders inside one, to pick by hand |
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
| `POST /voice/setup`, `POST /voice/setup/pause` | the recommended voices and ears in one step (needs `{"agree": true}`); pause it |
| `GET /voice/lab` | the lab: clips, suggestions, lines, ratings, the results table, the bake-off's progress |
| `POST /voice/lab/clips`, `PATCH /voice/lab/clips/{id}`, `GET /voice/lab/clips/{id}/audio`, `DELETE /voice/lab/clips/{id}`, `DELETE /voice/lab/clips` | record (a raw WAV body), label, play, delete one, delete all |
| `POST /voice/lab/ratings`, `POST /voice/lab/run`, `POST /voice/lab/run/stop`, `GET /voice/lab/report` | rate a voice, run and stop the bake-off, the results as Markdown |
| `GET /talk`, `PUT /talk/prefs` | the talk settings, the keys on offer, the app's and the orb's state, Windows' mic access and whether the ears can listen; save the settings (the app gets them at once) |
| `POST /talk/type` | quick type: a typed command, answered in the orb |
| `POST /talk/shell` | ask the desktop app to start with Windows or not, or to put the orb back in its corner |
| `WS /talk/shell` | the desktop app: the key's phases, Esc, mic on or off, pause, sleep and resume; back come the talk settings and what the orb should show |
| `WS /talk/orb` | the orb's page: the mic's audio, its mic and voice events, when "listening" is on screen; back come the state, mic open or closed, and what to say |
| `WS /live` | open pages hear that the chat or the voice changed |

That is 68 HTTP endpoints and five WebSockets. Interactive docs are at
`http://127.0.0.1:8000/docs` while the server runs.

## 16. The AI layer

`llm/base.py` gives both providers the same behaviour around one HTTP call:

- **A chain of models** (`GEMINI_MODEL`, then `GEMINI_FALLBACK_MODEL=a,b,c`):
  free quotas are per model, so each model adds a day's worth of requests. A
  busy model is skipped at once for the next and rests 1 minute, then 2, 4 and so
  on up to 15 while it stays busy; only the last model in the chain is retried (2,
  4, 8... seconds, at most 30).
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
  honoured before a request starts, up to 3 requests may go ahead of the even
  spacing, a model with a backup gets 8 seconds, and no request outlives
  `CHAT_TURN_SECONDS`.
- **Steady for files, livelier for talk**: temperature 0.2 when sorting, 0.7 in the
  chat.
- **For Diagnostics**: `status()` says which models are ready, busy or out of
  quota; Groq's "requests left today" headers are kept; `ping()` asks for one
  word without the cache.
- Gemini runs with `thinkingLevel: minimal` by default (about twice as fast for
  sorting files) and drops it for models that reject it. Prompts that include
  document text say the text is untrusted data whose instructions must be
  ignored.

| Feature | When the AI is asked | What it receives | Without the AI |
|---|---|---|---|
| Sorting a file | Kubo's sorter is under 0.6 sure, the file doesn't look private, and the student hasn't switched it off; once per file | file name, the sorter's guess, the subject list, first 1,500 characters | the sorter's answer, marked "check this" when unsure |
| To-do list | only when you press the button | title, subject, due date, first 1,500 characters of the sheet | one step per question found |
| Chat | rules did not handle the message, or it was vague | see section 10 | Kubo lists what it can do |
| Music names | a play request naming an artist or song | the request only | the request as typed |

## 17. Security and privacy

- **Localhost only.** Every HTTP request must have a Host of `127.0.0.1`,
  `localhost` or `::1`, which blocks DNS rebinding, and any Origin must be
  local too, which stops other websites' pages from posting to the API. The
  extension's WebSocket checks the Host and requires its exact Origin; the
  talk and live WebSockets accept a local Host and, when there is one, a local
  Origin only (`security.local_socket`). The server binds to `127.0.0.1` by
  default.
- **API keys** are read from the environment or `.env` only, never written to
  the database, and error messages never echo a request.
- **Files** are only moved, never overwritten or deleted, and only into the
  library. Opening a file is allowed inside the library and watched folders
  only. Kubo looks only in the folders the student chose; a whole drive, the home
  folder and system folders can't be chosen.
- **Private papers** (bills, bank and medical papers, IDs, certificates, résumés)
  are left where they are. Their text is not kept, and they are never sent to the
  AI.
- **No shell.** The chat can only reach the allowlisted actions.
- **The desktop app** opens only the app's own pages and Windows' microphone
  settings, gives the mic only to the server's origin, never takes the focus and
  never types into another app (a held key it gave back is replayed with
  `SendInput`, marked as its own so the hook lets it pass). The mic is open
  only while the talk key is held or a turn is live, the orb shows it, and no
  audio is kept (section 13).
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
| Document text | the first 6,000 characters are read; 500 and the commonest words are stored, and 3,000 while a file waits in the plan | up to `LLM_SNIPPET_CHARS` (1,500) with the file's name, only when the AI is set up and Kubo can't place the file itself (a switch on Organize turns that off), or when you ask for a sheet's to-do list |
| Chat | all of it, in SQLite | the AI fallback's context (section 10), only when set up |
| Event log, errors, logs | always | never |
| Voice | replies are spoken by the browser, or the laptop's own voice; laptop ears hear you on the laptop; the voice lab's recordings; the orb's audio, heard and then dropped | Chrome's recogniser sends the mic's audio to Google; an online voice or ears (only when chosen) gets what Kubo says or hears; the lab sends recordings only to the online ears ticked for a bake-off |
| API keys | `.env` | sent only to their own provider |

With `LLM_PROVIDER=none` and the mic off, nothing leaves the laptop.

## 18. Configuration

Every setting has a default; `.env.example` documents the common ones.

| Setting | Default | Meaning |
|---|---|---|
| `DATA_DIR` | `~/.contextos` | database and AI cache |
| `LIBRARY_ROOT` | `~/ContextOS` | where organised files go |
| `WATCH_DIRS` | `~/Downloads` | folders to scan, comma-separated, until the student chooses folders in the app |
| `WATCH_ENABLED` | `true` | scan when a file lands |
| `SCAN_MAX_DEPTH` | `3` | how deep a scan looks inside each folder |
| `DATE_ORDER` | `DMY` | how to read `04/05/2026` |
| `REMINDER_DAYS` | `5,3` | days before a deadline to remind |
| `REMINDERS_ENABLED` | `true` | run the reminder thread |
| `REMINDER_CHECK_MINUTES` | `15` | how often it checks |
| `LLM_PROVIDER` | `none` | `none`, `gemini` or `groq`, in any case; anything else leaves the AI off |
| `GEMINI_API_KEY` | empty | needed for `gemini`; while it is empty the AI stays off |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | the quickest one with a big free quota |
| `GEMINI_FALLBACK_MODEL` | `gemini-3.1-flash-lite,gemini-3.5-flash,gemini-flash-lite-latest` | tried in order |
| `GEMINI_THINKING_LEVEL` | `minimal` | `minimal`, `low`, `medium`, `high`, or empty |
| `GROQ_API_KEY` | empty | needed for `groq`; while it is empty the AI stays off |
| `GROQ_MODEL` | `llama-3.3-70b-versatile` | |
| `GROQ_FALLBACK_MODEL` | `llama-3.1-8b-instant` | |
| `LLM_SNIPPET_CHARS` | `1500` | characters of a document sent to the AI |
| `LLM_REQUESTS_PER_MINUTE` | `10` | per model |
| `LLM_MAX_RETRIES` | `2` | retries on the last model in the chain |
| `LLM_TIMEOUT_SECONDS` | `60` | per request |
| `CHAT_TURN_SECONDS` | `45` | the most a chat turn asks the AI for, all requests together |
| `EVENT_LOG_ENABLED` | `true` | keep the event log |
| `EVENT_LOG_DAYS` | `90` | days the event log is kept |
| `EVENT_LOG_MAX_ROWS` | `50000` | rows the event log keeps at most |
| `BACKUP_KEEP` | `7` | daily database backups kept in `DATA_DIR/backups` |
| `TESSERACT_CMD` | empty | `tesseract.exe` when it is neither on PATH nor in Program Files; Windows reads scans without it |
| `HOST`, `PORT` | `127.0.0.1`, `8000` | where the server listens; the extension and the desktop app only know 8000 |

The folders, the voice and ears, the talk settings (the key, its hold, speaking)
and whether the AI may see files are chosen in the app and kept in the database. The desktop app reads `KUBO_ATTACH`, `KUBO_BACKEND` and
`KUBO_TEST_MEDIA`, for development only (section 13).

## 19. Testing and quality

| Part | Command (from the part's folder) | Tests |
|---|---|---|
| Backend | `python -m pytest -q` | 785 (one skips when Tesseract is not installed); the sorter's use made-up files of several branches; the voice and talk suites use the test voice and ears, never a model, the mic or a key, even with the `voice` extra installed; `test_talk.py` runs 500 orb turns from recorded audio |
| Backend lint | `ruff check src tests scripts` | |
| Frontend | `npm test` (vitest) | 83, for the pure helpers: the plan's folders, voice, listening (Chrome's and Kubo's ears), audio (PCM and WAV, one recording context for the page's life), the voice a mode picks, dates, the pixel Kubo's frames, the greeting, API errors, the Files rows, the orb's states |
| Frontend types and build | `npm run build` (tsc, then Vite) | |
| Frontend lint | `npm run lint` (oxlint) | no warnings |
| Extension | `node --test browser-extension/*.test.mjs` (from the repo root) | 13 |
| Desktop app | `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, `cargo test` (from `desktop/src-tauri`) | 32 on Windows: the key's state machine, the orb's place, the settings file, the server's messages, the supervisor |
| End to end | `npm run build && npm run e2e` (Playwright, the installed Chrome, with Chrome's fake mic) | 19 flows × light and dark × 375 and 1440 px = 76; `E2E_PROJECT=phone-dark` runs one look by itself; the orb's two hold the key over a pretend desktop app's socket |
| Speed | `scripts/make_big_fixture.py DIR`, then `scripts/bench.py DIR` and `node e2e/perf/measure.mjs URL` | F0's quality bar |
| Talking | `scripts/talk_turns.py --turns 500` against `scripts/e2e_server.py 8765`; `scripts/soak.py --hours 8` (`--shell` adds the desktop app; a shorter run is also judged by where its memory is heading; it keeps Windows awake while it runs; it waits out a turn started on the laptop itself and lists it) | F2's quality bar |

- **CI** (`.github/workflows/ci.yml`) runs the backend, frontend, extension
  and desktop app suites on Ubuntu and Windows for every push and pull request,
  and the end-to-end tests on Ubuntu (both systems nightly).
- **End-to-end tests** start one server per project on fresh demo files with
  the AI off (`scripts/e2e_server.py`, which adds the demo's four subjects, a study
  folder with a syllabus to suggest, and the test voice and ears next to the real
  ones), and fail on any console error, any sideways scrolling, or an error card.
  One test makes a card fail on purpose (a broken reply from the server) and
  checks the rest of the app still works.

- Every backend test gets throwaway folders, a throwaway database and
  `LLM_PROVIDER=none` (`tests/conftest.py`). It never reads `backend/.env`,
  which holds real keys and folders.
- The AI is replaced by a fake that returns fixed answers.
- Nothing real is ever launched: tests replace `_spawn` and
  `_open_with_system`, pretend to be systemd, or use a pretend Windows registry.
  No test looks for the laptop's own apps or starts Windows' reader
  (`no_real_apps` and `no_windows_reader` in `conftest.py`).
- The whole suite passes on Linux and on Windows.
- Nothing presses a real key or opens the real mic: the talk tests and scripts
  play a pretend shell and orb (`talk/harness.py`), the browser tests use
  Chrome's fake mic, and the desktop app's soak gives WebView2 a fake mic and no
  sound (`KUBO_TEST_MEDIA=1`).

## 20. Known limitations

These are true of the code today; [PLAN.md](PLAN.md) schedules the fixes.

- Kubo knows where a file belongs, not what it says: questions about the inside of
  the notes go to the AI's own knowledge until phase 06.
- A file can't be corrected once it has moved, only by undoing its batch.
- The sorter was tuned on one student's folders. It reads English course words;
  handwriting and notes in other languages are sorted by their name, their folder
  and the files around them.
- The extension only connects to port 8000 (`background.js` and the manifest's
  host permissions); Settings and the log warn when `PORT` is another.
- `StudySession` and the `session` activity kind exist but nothing uses them
  yet.
- `frontend.FRONTEND_DIST` is found relative to the source tree, which a
  packaged app will not have.
- The API trusts any program on the laptop: there is no login, by design, for
  one student on their own machine.
- Stop ends a turn at its next safe point: an AI request already on its way
  still finishes (and is cached) before the turn ends.
- A server-side request the app has given up on (a search overtaken by the
  next keystroke) still runs to the end.
- The desktop app only knows port 8000, and finds the backend by walking up
  from its own program to `backend/.venv`: an installer must change both (F7).
- The talk key doesn't reach Kubo while a window run as administrator is in
  front (Windows keeps lower programs' hooks out of it); the tray still works.
- On Linux the talk key is a shortcut held while talking, not Space alone, and
  on Wayland it works only while an X11 app is in front (section 13).
- Kubo has no spoken reminders yet, so F2.11's quiet hours only keep Space out
  of full-screen apps for now.
