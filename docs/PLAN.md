# ContextOS plan

What ContextOS is for, what is built, and **what is left**: every next phase with
its design, its tests and what "done" means. How the current code works is in
[ARCHITECTURE.md](ARCHITECTURE.md). Status as of 22 December 2026.

In a hurry? What is left, in order, is [section 3](#3-what-is-left-in-order).

## 1. Why ContextOS exists: what makes student life hard

| What is hard | What it looks like | How ContextOS eases it | Status |
|---|---|---|---|
| Files everywhere | hundreds of PDFs in Downloads named `Module3_final(2).pdf`, `CamScanner 10-14-2026.pdf`, WhatsApp images; the night before an exam the notes cannot be found | reads every file and gives it a folder of its own, `Semester / Subject / Type`, with a sorter that learns from the student's syllabus, folders and corrections; approval and undo | done (02, and the sorter of 22 December) |
| Deadlines hidden inside files | "last date of submission" on page one of an assignment sheet or a notice | finds dates next to deadline words, suggests them, and asks when an assignment has none | done (03) |
| No single list of what is due | deadlines spread over notices, sheets, chats and memory | one Assignments page, soonest first, and Kubo's briefing | done (03); more sources in 08 |
| Getting started | a big assignment feels too big to begin | a to-do list of small steps written from the sheet's own questions | done (03) |
| Remembering too late | the deadline comes back to mind the night before | reminders 5 and 3 days before, with progress on the steps | done (03) |
| Switching between apps | opening YouTube, Spotify, Classroom and notes one by one | ask Kubo by text or voice, from any app: "open my OS notes", "YouTube pe lofi chalao" | done (05, 05b, F2) |
| Finding one answer in the notes | scrolling through ten PDFs for one definition | search inside every file, with the page; questions answered from the notes | **next**: phase 06 |
| Doing everything by hand | scrolling, opening WhatsApp, finding page 12 of a PDF, sorting what friends send | talk to the laptop in Hinglish: Kubo scrolls, reads, drafts messages, and sorts photos and videos too | opening, playing and searching are done; the rest is F6 |
| Not knowing where the time went | busy all week, little done | study timer, weekly chart, an honest summary | phase 04 |
| Exam preparation | which topics matter, which questions repeat, how much is left | exam countdown, past-paper analysis, a revision plan | phase 07 |
| It has to run without fuss | starting a server by hand every day | the desktop app starts with Windows and restarts its server by itself; one-click install | done on Windows (F2); the installer is F7 |
| Money and privacy | paid AI subscriptions; uploading every file to a cloud | runs on the laptop; free-tier AI is optional and only gets short pieces; sorting and commands work without it | done (core rule) |
| Old, low-power laptops | no GPU, patchy internet | CPU only; every feature works without AI | done (core rule) |

## 2. What is built

| Phase | What it gave | State |
|---|---|---|
| 00 Scaffold | FastAPI, SQLite tables, `contextos serve`, React shell | done |
| 01 AI layer | Gemini and Groq over HTTP, JSON mode, rate limits, cache, several models tried in turn | done; made quicker and more patient on 22 December |
| 02 File organiser | scan, read (PDF, OCR, Word, PowerPoint), plan, move, undo, folder watcher | done |
| 02b The sorter | Kubo's own sorter, trained on the laptop from the student's folders, syllabus and corrections; choosing folders in the app; the plan by semester and subject with a reason for every file; private-looking files left alone; Windows' own reader for scans ([ARCHITECTURE.md section 8](ARCHITECTURE.md#8-the-file-organiser)) | done 22 December 2026 |
| 03 Assignments and reminders | tasks from files, Kubo's questions, to-do steps, reminders, briefing | done |
| 05 Kubo chat and local actions | rules-first commands, AI fallback, allowlisted actions, Chrome extension; since 22 December small talk, answers in the student's language, and finding any installed app | done |
| 05b Voice | spoken replies, Chrome mic | done |
| Kubo v2 look | the Robot UI with a sidebar, a chat-first Home and the pixel Kubo ([KUBO.md](KUBO.md)) | done; the 3D Kubo is planned |
| F0 Bedrock | error ids and error cards, the log file, request timing, the event log and feedback, Stop, safe migrations and backups, paged Files, Diagnostics, CI, end-to-end tests ([F0](prd/F0-bedrock.md)) | done 1 December 2026; CI green on Windows and Linux |
| F1 Voice and ears | the voice lab, laptop and online voices and ears behind one voice service, downloads with consent, the speech normaliser ([F1](prd/F1-voice.md)) | built 16 December 2026; the ears wait for your recordings. Parked, see section 3 |
| F2 Talk from anywhere | the desktop app: tray, hold Space to talk in any app, the orb, quick type, a server that restarts itself ([F2](prd/F2-anywhere.md)) | built 17 December 2026; waits for your try in real apps |

**How well the sorter does.** Measured on 22 December 2026 on one student's real
study folders, read from scratch, without AI. The right answers were written down
first, by reading every file.

| 81 files, nearly half of them photos or scans | Old rules | The sorter |
|---|---|---|
| Right semester, subject and type | 6 (of 84, with three exact copies) | 81 |
| Would have needed the AI | 74 (of 84) | 1 |
| Sure of itself, and wrong | not measured | 0 |
| The same files loose in Downloads, without their folders' names: sure | not measured | 47, of which 1 slightly wrong; the others are marked for a check or left alone |

Kubo was tuned while looking at these files, so expect a little less on others.
On 32 made-up files from other courses (mechanical, civil, electronics, medicine,
law, commerce) it named 26 as expected; the other 6 got a more exact name.

**Checked** on 22 December 2026 on Windows: 785 backend tests (one skips without
Tesseract), 83 frontend tests, 13 extension tests, 32 for the desktop app, and 19
end-to-end tests in each of four looks (light and dark, laptop and phone), all
green; lint clean; 95% of requests under 100 ms with 10,000 files.

## 3. What is left, in order

### First, by you

Three things only you can check. Each takes a few minutes.

| What | How |
|---|---|
| Sort your real folders | start Kubo again, then Organize: tick your study folders, look through the plan, press Move. Undo puts everything back |
| Hold Space in your own apps | in Chrome, VS Code, File Explorer, a PDF and a full-screen video, say "YouTube pe lofi chalao", "aaj kya due hai" and "calculator kholo" (the last open check of [F2](prd/F2-anywhere.md)) |
| Choose Kubo's voice, and record your commands | Settings, voice lab: listen to the voices, then read the 40 commands aloud. Kubo picks its ears from them (the last open checks of [F1](prd/F1-voice.md)) |

### Then, phase by phase

| Order | Phase | You get | Size | Needs |
|---|---|---|---|---|
| 1 | [06 Search and ask your notes](#6-phase-06-search-and-ask-your-notes) | "find normalisation in my DBMS notes", and answers from your own PDFs, with the page | M-L | the sorter (built) |
| 2 | [F3 Conversation](prd/F3-conversation.md) | a Kubo that remembers you, follows up, and says short things aloud (its language, tone and small talk are done) | M | |
| 3 | [F4 The agent brain](prd/F4-agent.md) | give Kubo a goal: it plans, does the steps, checks them, and asks before risky ones | L | F3 |
| 4 | [F6 Hands](prd/F6-hands.md), parts A and B | "neeche scroll karo", "page 12 pe jao, ye page padh ke sunao": Chrome, and a PDF reader of Kubo's own | M + M | part A can start any time |
| 5 | [04 Weekly progress](#4-phase-04-weekly-progress) | a study timer and an honest look at the week | M | |
| 6 | [07 Exam mode](#7-phase-07-exam-mode) | which questions repeat, and a plan for the days left | L | 04, 06 |
| 7 | [F5 Learning loop](prd/F5-learning.md) | "Hey Kubo", and everyday commands understood without the internet | M-L | a few weeks of real use |
| 8 | [08 More inboxes](#8-phase-08-more-inboxes), and the rest of F6 | deadlines from WhatsApp, Classroom and Gmail; photos and videos sorted; WhatsApp drafts | M + L | F4 for the hands |
| 9 | [F7 Ship it](prd/F7-ship.md) | one installer, for any student | M-L | F2; best after F4 |

S is a day or two, M about a week, L several weeks of part-time work. These are
estimates, not promises.

```mermaid
flowchart LR
  B["Built: sorter, assignments,<br/>chat, voice, desktop app"] --> P06["06 Ask your notes"]
  B --> F3["F3 Conversation"]
  B --> P04["04 Weekly progress"]
  B --> P08["08 More inboxes"]
  P06 --> P07["07 Exam mode"]
  P04 --> P07
  F3 --> F4["F4 Agent brain"]
  F4 --> F6["F6 Hands"]
  F4 --> F5["F5 Learning loop"]
  F4 --> F7["F7 Ship it"]
```

**Why notes come first.** The order changed on 22 December 2026. You asked for a
Kubo that knows your documents. The sorter knows where each file belongs; phase
06 is the part that knows what is written in them. It used to wait for the whole
foundation, but it needs none of F3 to F7. Training a chat model on the documents
instead would not do it: a few dozen PDFs are far too few to teach a model facts,
and it could not say which page an answer came from. Looking the answer up can.

### Small things left

| Where | What is left |
|---|---|
| Sorter | **Fix a file after it has moved.** Today that needs an undo of the whole batch |
| Sorter | **A shelf for personal papers.** Bills, certificates, résumés and IDs are left where they are; they could get a private folder of their own, if you want one |
| Sorter | **More kinds of files**: `.doc`, `.ppt`, `.xlsx`, `.txt` and `.zip` are not read yet |
| Sorter | **Handwriting** can't be read on the laptop. Such pages are sorted by their name, their folder and the files around them |
| Sorter | **Other languages**: the words Kubo knows are English. Notes in Hindi or Kannada are sorted by code, name and folder |
| Sorter | **More students' files.** It was tuned on one student's folders; other colleges' papers will show what is missing |
| Voice (parked) | a card in Settings that sets up the laptop's voices in one click (the server's side is ready: `POST /voice/setup`) |
| Voice (parked) | the ears, chosen from your recordings; a quicker or better Hindi voice than Kokoro's |
| Looks | the 3D Kubo ([KUBO.md](KUBO.md)) |

The hands-free assistant (Hinglish voice commands, control of Chrome and PDFs,
photos and videos, WhatsApp) is designed in [ASSISTANT.md](ASSISTANT.md); its
parts are now in F1 to F6.

## 4. Phase 04: weekly progress

**Goal.** Show the student where the week went and nudge them gently, without
spending AI quota unless they ask.

**What the student can do**

- Press Start when sitting down to study DBMS, and Stop when done.
- "Start a 25 minute timer for OS": it ends by itself.
- "I studied CN for an hour and a half yesterday": log a forgotten session.
- See the week: minutes per day by subject, assignments finished, files
  organised, the streak.
- "How was my week?": a short summary. "Ask Kubo" for a fuller one from the
  AI.

### Data

`StudySession` already exists (`subject_id`, `started_at`, `ended_at`,
`minutes`). Phase 04 adds, all nullable or with defaults as the migration rule
requires:

| New field | Type | Meaning |
|---|---|---|
| `planned_minutes` | `int \| None` | a countdown that ends by itself |
| `source` | `str = "timer"` | `timer`, `manual` or `chat` |
| `capped` | `bool = False` | closed at the safety limit, so the page asks the student to check it |
| `note` | `str \| None` | what was studied, optional |

When a session ends, an `ActivityEvent(kind=session, ref_id=session.id)` is
written, and it is deleted with the session, the same way finished tasks work.
New setting: `STUDY_SESSION_MAX_HOURS`, default 4.

### Rules (`progress/timer.py`)

1. At most one session runs at a time. Starting a new one stops the running one
   first, so switching subject is one tap.
2. Minutes come from the server's timestamps, never from the browser's counter,
   so a closed tab or a sleeping laptop cannot corrupt them.
3. A countdown ends at `started_at + planned_minutes` even if nobody presses
   Stop: it is closed the next time anything reads the timer. No scheduler is
   needed.
4. A session without a countdown that stays open longer than
   `STUDY_SESSION_MAX_HOURS` is closed at that limit and marked `capped`.
5. Sessions shorter than one minute are discarded as accidental taps.
6. A logged session is 1 to 720 minutes, on a day within the last 14 days, never
   in the future.

### Weekly numbers (`progress/stats.py`, pure functions)

- A week runs from Monday 00:00 to the next Monday 00:00, local time.
- Stored times are UTC instants, so each one is converted to local time before
  it is put on a day. The time zone is a parameter (the laptop's by default), so
  tests can pass fixed offsets such as `timezone(timedelta(hours=5, minutes=30))`
  and do not depend on the `tzdata` package, which Python's `zoneinfo` needs on
  Windows.
- A session that crosses midnight is split between the two days. One that
  crosses the start or end of the week only counts its part inside the week.
- Output: for each of the 7 days, minutes per subject; totals per subject;
  assignments finished (from `task_done` events); files organised (the sum of
  `files_organized` counts); the streak; last week's total for comparison.
- Streak: consecutive days with any study, counting back from today. Today only
  breaks the streak once it is over, so a morning without study yet does not
  reset it.

### Summary (`progress/summary.py`)

- **Rules summary, always available**: total time and the change from last week
  ("6 h 10 min, 1 h 20 min more than last week"), the top subject, a subject
  with a deadline in the next 7 days and under an hour of study this week ("the
  DBMS assignment is due Friday and DBMS got 20 minutes this week"),
  assignments finished, files organised, the streak.
- **AI summary, only when the student presses the button**: the AI sees the
  numbers, subject names and assignment titles, never document text. It
  returns a headline, up to 3 things that went well, up to 3 to watch, and one
  next step. Any failure falls back to the rules summary with a short note. An
  identical week costs nothing twice (the AI cache).
- The wording encourages and never shames, in the rules and in the prompt.
- Kubo's briefing gets one rules line, such as "You've studied 3 h 20 min this
  week".

### API (`api/progress.py`, under `/api/progress`)

| Method and path | Does |
|---|---|
| `GET /timer` | the running session, or null (a finished countdown is closed first) |
| `POST /timer/start` | `{subject_id?, planned_minutes?}`; stops a running session first |
| `POST /timer/stop` | closes the running session and returns it |
| `POST /sessions` | logs a session `{subject_id?, minutes, day?}` |
| `PATCH /sessions/{id}` | fixes the minutes, subject or note (for capped sessions) |
| `DELETE /sessions/{id}` | removes a session and its activity event |
| `GET /week?start=YYYY-MM-DD` | the week's numbers and the rules summary (this week by default) |
| `POST /summary?start=YYYY-MM-DD` | the AI summary, falling back to the rules summary |

### Kubo

Rules first, every pattern case-insensitive (the existing test checks it):
"start studying DBMS", "start a 25 minute timer for OS", "stop the timer",
"I'm done studying", "I studied DBMS for 2 hours yesterday", "how much did I
study this week?", "how was my week?". The same actions join the AI's
allowlist (`ChatPlan.action`) as `start_timer`, `stop_timer` and `week_stats`.

### Pages

- Everything follows [DESIGN.md](DESIGN.md): the chart sits on Kubo's screen
  with capsule bars like the placeholder's preview, each subject in its own
  colour.
- `/progress` replaces the placeholder:
  - a timer card: subject picker in subject colours, 25 and 50 minute presets
    or no limit, Start and Stop, and the elapsed time worked out from
    `started_at`, so it survives a reload;
  - this week as a stacked bar chart (Recharts, already installed): minutes per
    day, one colour per subject, with previous and next week buttons;
  - the numbers: study time against last week, assignments finished, files
    organised, the streak;
  - the summary card with an "Ask Kubo" button;
  - the week's sessions, with edit and delete.
- While a session runs, a small timer pill shows in the sidebar (the top bar on
  phones).
- The Dashboard gets a "This week" card linking to `/progress`.
- When a countdown ends and the page is open, Kubo says so (voice if on). The
  server closes the session either way.

### Tests

All must pass on Windows and Linux.

- `tests/test_progress.py`:
  - timer: minutes from timestamps (with an injected clock); starting while one
    runs stops it; a countdown closes itself at its planned end; the cap sets
    `capped`; sessions under a minute are dropped; there is never more than one
    running session;
  - numbers: split at midnight; clipped at the week's edges; correct days with
    `+05:30` and `-05:00` offsets; an empty week; the streak with and without
    study today; finished assignments and organised files counted, an un-ticked
    task not counted;
  - summary: the rules wording for each case; the AI path with the fake LLM;
    an AI exception falls back to rules with a note; the prompt the fake LLM
    receives contains no document text;
  - API: every endpoint through the `client` fixture, including 404 and 422
    cases.
- `tests/test_chat.py`: each new command, the case-insensitive test, the
  briefing line.
- vitest for the pure helpers in a new `frontend/src/lib/progress.ts`:
  formatting minutes (95 becomes "1 h 35 min") and moving to the previous and
  next week, on top of `startOfWeek` in `lib/labels.ts` (already tested).
- By hand: start a 1-minute countdown, reload the page halfway (the timer
  carries on), restart the server halfway (still running), let it finish
  (closed at 1 minute), see the chart update; with `LLM_PROVIDER=none` the
  summary still works; with a key the "Ask Kubo" button works.

**Done when** all of the above passes, `/progress` no longer says "coming
soon", CLAUDE.md's phase table says 04 is done, ARCHITECTURE.md lists the new
fields and routes, and no new runtime dependency was added.

## 5. Phase 04b: always on, everywhere (done)

Folded into the foundation, and built in December 2026.

| Planned | What came of it |
|---|---|
| Start with the laptop | the desktop app starts with Windows and restarts the server if it stops ([F2](prd/F2-anywhere.md)). On Linux the app builds in CI, but nobody has tried it on a real desktop yet |
| Find `.env` wherever the server starts | done (F0): `backend/.env`, with one in the current folder on top |
| Reading scans on Windows | done, better than planned: Windows' own text reader, so Tesseract is no longer needed there |
| Watch subfolders | done (F0), down to `SCAN_MAX_DEPTH` levels, never inside the library |
| The extension's port | Settings warns when `PORT` is not 8000 |
| CI on Windows and Linux | done (F0): `.github/workflows/ci.yml` |
| Logs without a console | done (F0): `DATA_DIR/logs/contextos.log` |

## 6. Phase 06: search and ask your notes

**Next.** The sorter already gives this phase three things it was going to need:
a reader for every kind of file, scans on Windows included (`ingest/extract.py`),
the student's courses from the syllabus (the `Course` table), and each file's
subject and type, so a search can stay inside one subject.

**Goal.** Find an answer inside your own files in seconds, with the file and
the page.

**Step 1: search, no AI.**

- Index the full text of every organised document, page by page: PDF pages,
  Word paragraphs, slides. OCR only pages without text, with the laptop's own
  reader (Windows' or Tesseract), and only up to a page limit per file, to keep
  the CPU free.
- Store it in an SQLite FTS5 table (`doc_id`, `page`, `text`), ranked with
  `bm25()` and shown with `snippet()`. FTS5 works in the SQLite of the Python on
  the Windows PC (SQLite 3.45.3, checked 30 October 2026); check for it at
  startup on every system and fall back to a plain `LIKE` search when it is
  missing.
- Re-index only documents whose `sha256` changed; remove rows for files that
  are gone; index on a background thread after each scan or move, like the
  scan job.
- `GET /api/search?q=&subject=&type=` returns the file, page and snippet.
  Opening a result serves the PDF from the library through the API, so
  Chrome's viewer can jump to `#page=N`. A file opened through the operating
  system cannot be told a page.
- Kubo: "find normalisation in my DBMS notes" shows results as file cards
  with page numbers; "open it" opens the first one at its page.
- Nothing leaves the laptop.

**Step 2: ask your notes, AI and opt-in.**

- Split pages into passages of about 1,000 characters that overlap a little,
  and turn each into an embedding vector.
- Embeddings run locally by default with a small English model on the CPU
  (for example through `fastembed`), so notes stay private; Gemini's embedding
  API is an option for those who choose it. Vectors live in SQLite and are
  compared with NumPy: a student's library is thousands of passages, not
  millions.
- The best few passages go to the AI with "answer only from these, cite the file
  and page, say so when they do not answer it". Without the AI, Kubo shows the
  passages themselves.
- **A privacy decision**: this sends whole passages of notes to the AI, far more
  than `LLM_SNIPPET_CHARS`. It needs its own off-by-default setting, explained
  in Settings, and ARCHITECTURE.md's privacy table must say so.
- New dependencies go in a new `notes` extra, imported lazily.

**Step 3: syllabus map.**

- The sorter already reads each course's code, name, semester and commonest words
  from a syllabus (`ingest/syllabus.py`). Read its modules and topics too
  ("Module 1", "Unit I", the numbered topic lines), with the AI optional to tidy
  the result.
- Link notes and question papers to topics through the search index.
- For each subject, show module, topics and coverage: notes found, past
  questions, study time from phase 04.

**Tests.** Incremental indexing, ranking and snippets on fixture files, removed
files leave the index, search works with `LLM_PROVIDER=none`; retrieval with
fake embeddings; answers cite real pages and refuse when nothing matches; no AI
call while the opt-in is off; syllabus parsing on several real layouts.

## 7. Phase 07: exam mode

Needs phases 04 and 06.

- **Exam dates**: added by hand, by chat ("my DBMS exam is on 12 December"), or
  found in notices and timetables as suggestions, the way deadlines are. A
  countdown appears in the briefing.
- **Past papers**: the sorter already finds them and tells a solved copy from a
  blank one. Split question papers into questions ("Q.1", "1 a)", "(10
  Marks)"), group similar questions across years by TF-IDF similarity on the
  CPU, and rank each module's questions by how often they come up.
- **Revision plan**: from the days left, the syllabus map and the study already
  done, a plan for each day; a missed day rolls forward; Kubo reminds the
  student of today's topics.
- **Flashcards and quick quizzes** from the notes: written by the AI when the
  student opts in, or made by rules from definition lines ("X is ..."), and
  scheduled with spaced repetition (SM-2).

**Tests.** Question splitting and grouping on real paper layouts, the planner's
schedule for edge cases (exam tomorrow, no syllabus, everything studied), SM-2
intervals, AI and rules versions of the cards.

## 8. Phase 08: more inboxes

Deadlines do not only arrive as files in Downloads.

- **WhatsApp**: there is no API for personal accounts, so import an exported
  chat (`.txt` from WhatsApp's "Export chat") and pick out lines with deadline
  words. Images saved from WhatsApp into a watched folder are already read with
  OCR.
- **Google Classroom**: coursework and due dates, read-only, through the
  Classroom API with OAuth (an installed-app flow with a loopback redirect,
  tokens kept on the laptop). It needs a Google Cloud project, and a college's
  Google Workspace admin may block it.
- **Gmail**: read-only search for college mail with deadline words, through the
  same OAuth.
- **Calendar**: export assignments as an `.ics` file to import into Google
  Calendar or a phone. Google Calendar cannot subscribe to a localhost address,
  so it is a file, not a feed.
- Everything imported is a suggestion, like deadlines found in files.

**Tests.** Recorded fixtures for every source; no network in tests; OAuth
tokens never logged.

## 9. Phase 09: packaging

Now [F7](prd/F7-ship.md), which builds on these details.

**Goal.** A student installs ContextOS without Python or Node.

- **Build** with PyInstaller as a one-folder app containing the backend and
  `frontend/dist`. `frontend.FRONTEND_DIST` must find the bundled UI
  (`sys._MEIPASS` in a frozen app), and `.env` moves into `DATA_DIR`. If the
  desktop app from the assistant track's V3 exists, the installer ships it,
  with this build as the backend it starts.
- **Installers**: Inno Setup on Windows (the app and a Start menu entry; Windows
  reads scans by itself, so no Tesseract); an AppImage or `.deb` on Linux.
- **First run**: a setup page for folders (the chooser on Organize already suggests
  them), subjects and an optional AI key. The tray icon is part of the desktop app.
- **Updates**: check GitHub releases when asked; never install by itself.

**Tests.** CI builds on Windows and Linux and smoke-tests the frozen app:
`/api/health` answers and `/` returns `index.html`.

## 10. Ideas backlog

| Idea | Eases | Size | Notes |
|---|---|---|---|
| Attendance tracker per subject | surprise shortfalls against the college's minimum | S-M | warn below the minimum; "can I skip tomorrow?" |
| Timetable from a photo or PDF | "what's my next class?" | M | OCR plus rules; feeds the attendance tracker |
| SGPA and CGPA calculator | working out grades | S | credits can come from syllabus documents |
| Offline AI through Ollama | no internet, no quota, full privacy | M | a third provider: only `_request` to write; slow on a CPU, so for chat and to-do lists, not bulk sorting |
| A folder tree of your own | some want `Subject / Type`, or no semesters | S-M | a pattern in Settings, shown on a few of their files before it counts |
| Copy instead of move | some want the old folders left as they are | S | takes twice the disk space; the same approval and undo |
| Focus mode | distraction while studying | S-M | the extension blocks chosen sites while a timer runs (Chrome's `declarativeNetRequest`) |
| Real autoplay | "play" opens search results today | M | Spotify Web API (playback control needs Premium) or the YouTube Data API |
| Duplicates helper | duplicate copies clutter Downloads | S | move reported duplicates into a Duplicates folder, with undo; never delete |
| Lab record tracker | which experiments are done | S-M | from the lab manual's experiment list |
| Sunday evening digest | planning the week | S | one notification, built by rules |
| Kannada and other languages | comfort | M | Kubo answers in English, Hinglish and Hindi today |
| Phone companion | notices photographed on a phone | L | the API is localhost-only by design, so this needs pairing and a token first |
| Tidy names without moving | some want the names, not the folders | S | a rename-only plan, same approval and undo |
| Group project checklist | shared work | M | export and import, to stay local-first |

## 11. How every change is checked

Every change, however small, meets all of these before it is committed.

1. **A short design first**: what, why, data, API, UI and failure cases, in the
   commit message or in this file.
2. **Tests with the code**: unit tests for logic, API tests through the
   `client` fixture, and a regression test for every bug fixed.
3. **Every suite passes, on Windows and on Linux** (CI runs both on every push).
   From the repo root:

   ```bash
   (cd backend && .venv/bin/python -m pytest -q && .venv/bin/ruff check src tests scripts)
   (cd frontend && npm test && npm run lint && npm run build && npm run e2e)
   node --test browser-extension/*.test.mjs
   (cd desktop/src-tauri && cargo test && cargo clippy --all-targets -- -D warnings)
   ```

   On Windows the venv's programs are in `.venv/Scripts/` instead of
   `.venv/bin/` (the same lines work in Git Bash).
4. **Works without AI**: with `LLM_PROVIDER=none`, and when the AI raises any
   exception (test it with the fake LLM).
5. **Nothing new leaves the laptop** unless the phase says so and the student
   opted in; the privacy table in ARCHITECTURE.md is updated.
6. **The safety rules hold**: no deletes, nothing moves without approval,
   allowlisted actions only, nothing real launched in tests.
7. **Honest**: what Kubo says matches what happened.
8. **Portable paths**: `pathlib` for files, `as_posix()` for anything the UI
   shows or splits, Windows' reserved names respected, no hard-coded `/`.
9. **Additive schema changes only**: new columns nullable or with a default.
10. **Tried by hand on the demo files**, which never touch the real ones:

    ```bash
    cd backend
    .venv/bin/python scripts/e2e_server.py 8765
    ```

    In PowerShell, from `backend`:

    ```powershell
    .venv\Scripts\python scripts\e2e_server.py 8765
    ```

    Then, at <http://127.0.0.1:8765>: add the suggested folder, check the plan,
    approve and undo on Organize;
    answer a question and write a to-do list on Assignments; send a test
    notification from Settings; in the chat try "what's due this week?",
    "open calculator" and "search black holes on wikipedia"; in Chrome, try
    the mic.
11. **Docs updated**: CLAUDE.md for rules and decisions, ARCHITECTURE.md for
    structure, this file for status.
12. **The look holds**: new screens follow [DESIGN.md](DESIGN.md) and are
    checked in light and dark mode, at 375px wide, and with the keyboard.

## 12. Risks

| Risk | What would happen | What we do |
|---|---|---|
| Free AI tiers change: models retire, quotas shrink | AI features fail | rules first; model chains in settings; Groq as a second provider; offline AI as an idea |
| The sorter was tuned on one student's files | it does worse on another college's | it says how sure it is, shows the reason, learns from every correction, and moves nothing without approval |
| OCR misreads phone photos | wrong titles or dates | confidence is shown; found dates are only suggestions |
| The browser's mic works in Chrome only and sends audio to Google | privacy, one browser | Settings says so; the laptop's own ears (F1) work everywhere and send nothing |
| "Ask your notes" sends note text | privacy | off by default, local embeddings by default |
| Linux and Windows drift apart | "works on my machine" bugs | CI on both; tests use fakes, not the real OS |
| Installers get large (PyMuPDF, models) | slow downloads | a one-folder build; optional parts |
| Colleges block Classroom access | that importer is useless there | WhatsApp export and `.ics`, which need no permission |
| Weekly numbers make students feel guilty | they stop using it | encouraging wording; streaks can be hidden |

## 13. Decisions for you

1. **The order in section 3**: notes search (06) before conversation (F3)?
   *Recommended: yes. "Kubo should know my documents" is that phase.*
2. For "ask your notes": local embeddings (private, a one-time model download)
   or Gemini (no download, sends passages)? *Recommended: local.*
3. A private folder for bills, certificates and IDs, or leave them where they are,
   as now?
4. Does the week start on Monday (planned) or Sunday? (04)
5. Is 4 hours the right cap for a forgotten timer? (04)
6. The first new inbox in phase 08: WhatsApp export, Google Classroom or Gmail?
7. The first installer: Windows or Linux? *Recommended: Windows, where the
   desktop app is tested.* (F7)

Decided: the foundation came first (30 November 2026); Kubo's look came before
phase 04; the talk key is Space, held for 2 seconds, and the desktop app uses
Tauri 2 (17 December). The PRDs, [KUBO.md](KUBO.md) (section 12) and
[ASSISTANT.md](ASSISTANT.md) (section 11) list their own open questions.
