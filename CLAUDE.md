# ContextOS

A local AI assistant for university students (any university, any course).
Students collect hundreds of PDFs - notes, slides, assignments, question
papers, lab manuals, notices - scattered across Downloads with names like
`Module3_final(2).pdf`, with deadlines buried inside them. ContextOS scans
those folders, organises every file into `Semester/Subject/Type/`, pulls out
deadlines, tracks the student's week, and runs a chat assistant that can
open things on the laptop (Chrome search, YouTube/Spotify, files).

It is a **local desktop agent**: the FastAPI backend runs on the student's
own machine, which is what lets it move files and open the browser.

The assistant is called **Kubo**, a TV-headed robot (renamed from Khushi on
30 Nov 2026, see [docs/KUBO.md](docs/KUBO.md)). Use that name in the chat UI,
greetings and notifications. Kubo's pronouns are not decided: write "Kubo" or
"it". Chat rows saved with role "khushi" are relabelled "kubo" at startup
(`db._rename_assistant`), and "hey Khushi" still parses. Simple commands
("open Spotify") must work without the LLM; the free-tier quota is saved for
real understanding work.

`AGENTS.md` is a symlink to this file. Edit this one.

Full plan: [docs/PLAN.md](docs/PLAN.md). How the code fits together:
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Keep both in step with the code.
The hands-free assistant (voice control, desktop app, media sorting, WhatsApp)
is planned in [docs/ASSISTANT.md](docs/ASSISTANT.md). The robot theme built
around Kubo (v2, built) is in [docs/KUBO.md](docs/KUBO.md). What comes next, one
PRD per phase with requirements and done-when checks, is in
[docs/prd/README.md](docs/prd/README.md): F0 to F7, foundation first. Where the
PRDs and the older plans disagree about order, the PRDs win.

## Where things stand

| Phase | State |
|---|---|
| 00 Scaffold | done - FastAPI + SQLite tables + `contextos serve`, React shell with page placeholders |
| 01 LLM layer | done - Gemini + Groq over HTTP, JSON mode with one repair retry, rate limiter, disk cache, quota-aware fallback model |
| 02 File organiser | done - scan, extract (PyMuPDF / OCR / docx / pptx), rules-then-LLM classify, dry-run plan, move + undo, folder watcher; Organize, Files, Settings pages |
| 03 Assignments & reminders | done - every assignment gets a task; Kubo asks for missing deadlines and confirms found ones; to-do steps (LLM or rules from the sheet's questions); mark done; desktop reminders N days before (default 5 and 3); Kubo's briefing |
| 04 Weekly progress (study timer, chart, AI summary) | planned after the foundation - designed in docs/PLAN.md |
| 05 Kubo chat + local actions | done - rules-first intents (open apps/sites, play, search, what's due, add/finish tasks, find/open files, organise), LLM fallback picks one allowlisted action or answers study questions; chat history; Chat page, Home's message box, and Kubo's corner panel on the other pages |
| 05b Voice | done - Kubo reads replies (and their task/file cards) aloud via the browser's speechSynthesis; mic button uses Chrome's SpeechRecognition (en-IN default); voice, speed, language in Settings, stored per browser |
| Kubo v2 look | done - Khushi renamed Kubo; the Robot UI: sidebar and phone drawer, chat-first Home, pixel Kubo on the message box, Kubo's colours in light and dark (docs/DESIGN.md). The 3D Kubo is planned in docs/KUBO.md |
| F0 Bedrock | built 1 Dec 2026 on branch f0-bedrock - error ids and boundaries, the log file, request timing, the event log with feedback, Stop, safe migrations and daily backups, paged Files, Diagnostics, CI, Playwright; quality bar met on the 10,000-file fixture (docs/prd/F0-bedrock.md). CI runs on the first push |
| F1 Voice and ears | built 16 Dec 2026 on branch f0-bedrock - the voice lab, laptop and online voices and ears behind one voice service, downloads with consent, the speech normaliser. The laptop voice is chosen by ear (Piper Alba, Kokoro Alpha for Hinglish, 17 Dec); the ears wait for the student's recordings in the lab (docs/prd/F1-voice.md) |
| F2-F7 Foundation: talk from anywhere, conversation, agent brain, learning loop, hands, ship it | next, F2 first - one PRD per phase in docs/prd |
| 06-08 Notes search and RAG, exam mode, more inboxes | planned after the foundation - see docs/PLAN.md (04b is folded into F0 and F2, 09 into F7) |
| V0-V9 Hands-free assistant: Hinglish voice, Chrome and PDF control, desktop app, media sorting, WhatsApp | regrouped into F1 to F6 - design in docs/ASSISTANT.md |

## Commands

```bash
# backend (from backend/). On Windows the venv's programs are in .venv\Scripts
# (.venv\Scripts\python, .venv\Scripts\contextos) instead of .venv/bin.
python3 -m venv .venv && .venv/bin/pip install -e ".[dev,llm,ingest]"
.venv/bin/pip install -e ".[voice]"         # Kubo's laptop voices and ears (F1); models download in the voice lab
.venv/bin/contextos serve --reload          # API on :8000; log in DATA_DIR/logs/contextos.log
.venv/bin/python -m pytest -q && .venv/bin/ruff check src tests scripts
.venv/bin/python scripts/make_demo_files.py /tmp/demo/Downloads   # messy files to try it on
.venv/bin/python scripts/e2e_server.py 8765  # the built app on fresh demo files, AI off
.venv/bin/python scripts/make_big_fixture.py /tmp/big && .venv/bin/python scripts/bench.py /tmp/big

# frontend (from frontend/)
npm install
npm run dev                                  # :5173, proxies /api to :8000
npm run build                                # dist/ is then served by `contextos serve`
npm test                                     # vitest: pure helpers like lib/voice.ts
npm run build && npm run e2e                 # Playwright in the installed Chrome: 4 servers, 40 runs
node e2e/perf/measure.mjs http://127.0.0.1:8790   # Files speed on a server running the big fixture

# browser extension (from the repo root)
node --test browser-extension/*.test.mjs     # tab logic; Load unpacked to try it in Chrome
```

## Rules

- **Never delete a user's file.** The organiser only moves, and every move
  is written to `MoveLog` so a batch can be undone.
- **Nothing moves without approval.** Scans produce a dry-run plan; the user
  approves it in the Organize page.
- **Extracted deadlines are suggestions** (`TaskStatus.suggested`) until the
  user accepts them.
- **Privacy:** only `LLM_SNIPPET_CHARS` of a document goes to the LLM, never
  the whole file. `LLM_PROVIDER=none` must keep every feature working on
  heuristics alone - tests run in that mode with a fake provider.
- **Local actions are allowlisted** (open URL, open a file inside the
  library, launch Spotify). No arbitrary shell commands from the chat agent.
- Heavy dependencies live in pyproject extras per phase (`llm`, `ingest`,
  `reminders`); import them lazily inside the module that needs them.
- This machine has no NVIDIA GPU - keep everything CPU-friendly.

## Bedrock (F0)

- **Errors**: raise `HTTPException` for expected ones (404, 409); anything else
  reaches `monitor.RequestMonitor`, which answers `{detail, error_id}` and logs
  the trace under that id. Never catch and hide. In the app, show `String(e)`
  (an `ApiError` is already a readable sentence), wrap a new independent card
  or panel in `ErrorBoundary`, and leave uncaught failures to the toasts.
- **Logs** (`DATA_DIR/logs/contextos.log`) never hold file contents, chat text
  or keys. What the student said lives only in the event log (`events.py`), a
  local table they can export and delete.
- **Chat turns are traced**: a new tool call in `agent/chat.py` goes through
  `_act`, so it is timed, recorded and stops on Stop. LLM calls inside a turn
  are recorded by `llm/base.py` by themselves.
- **Migrations** stay additive and run in one transaction (`db.init_db`); a new
  index on a model is created on existing databases too.
- **Big libraries**: page any list that grows with the library, never query per
  row (batch with `IN` or `GROUP BY`), and check with
  `scripts/make_big_fixture.py` + `scripts/bench.py` (target: p95 under 200 ms).
- **Never point a script or a debug run at the real `~/.contextos`**: use
  `scripts/e2e_server.py`, or `Settings(_env_file=None, data_dir=<temp>)`.
  Starting the app runs migrations, backups and the folder watcher.

## How the organiser decides (Phase 02)

- **Rules first** (`ingest/classify.py`): keywords in the file name (weight 3)
  and first 3000 chars (weight 1) pick the type; subject names, codes and
  aliases pick the subject. Short aliases (`OS`, `CN`) only count in body text
  when written in caps. Below `LLM_THRESHOLD` (0.6) the LLM is asked.
- A file with no readable text *and* a junk name (`scan0003.pdf`) never goes
  to the LLM - there is nothing to send. A filename-only LLM guess is capped
  at 0.4 confidence so the UI says "check this".
- Subjects the LLM invents are created on the fly; a subject without a
  semester learns it from the first file that states one, and files already
  planned for it are re-planned (`pipeline._learn_semester`).
- Deadlines need a deadline word on the line ("due", "submit", "last date")
  and must be in the future. `Task.due_at` is local wall-clock time
  (`NaiveDatetime`); every other timestamp is UTC.

## How assignments work (Phase 03)

- Every `DocType.assignment` document gets at least one task
  (`tasks/service.ensure_assignment_task`, also backfilled on startup). Each
  found deadline -> `suggested` with a date ("is this right?"); none found ->
  `suggested` with no date ("when is it due?"). Answering either makes it
  `todo`. "Not a deadline" -> `dismissed`, so rescans never re-suggest it.
- Reminders only go to `todo` tasks, once per offset in `REMINDER_DAYS`
  (tracked in `Task.reminded_days`, reset when the date changes). A laptop
  that was off sends one catch-up, not every missed reminder.
- Kubo's briefing (`agent/kubo.py`) is pure rules - it loads with the
  Dashboard and Assignments pages, so it must never spend LLM quota. To-do
  lists use the LLM only when asked, and fall back to one step per question
  found in the sheet.
- Any exception from the LLM (not just `LLMError`) must fall back to rules.

## How Kubo's chat works (Phase 05)

- `agent/intents.py` rules run first: no quota, instant. Patterns keep the
  user's casing (titles like "DBMS mini project") and must all be `re.I` -
  a test enforces it. Add new everyday commands here, not to the LLM prompt.
- Anything unmatched, or a vague query ("search me *this*"), goes to the LLM
  with the last 10 messages and up to 10 open tasks. It returns `ChatPlan`
  (reply + at most one action) and `agent/tools.py` runs it. Kubo's text
  then describes what the tool *actually* did, not what the model said.
- On Linux every launch goes through `systemd-run --user` (the desktop
  session), not a child process. A shell started inside the Claude app has
  `NoNewPrivs: 1`; children inherit it and **snap apps (VS Code, Spotify) die
  with "snap-confine ... cannot continue"**. The session also gives apps a
  clean environment (no leaked `CHROME_DESKTOP`). A launch that fails within
  `SETTLE_SECONDS` raises `LaunchFailed`, and Kubo says so - never "Opened".
- On Windows, apps are found by their `.exe` names (never a Linux program's):
  on PATH, else in the App Paths registry (`apps._app_path`), which is where
  Chrome and Firefox register - they install outside PATH. Store apps (Windows
  Terminal) start through their alias on PATH, never from the locked
  WindowsApps folder.
- Only `agent/actions.py` touches the OS: `launch_app` (allowlist in
  `agent/apps.py`, web fallback when not installed), `open_url` (http/https/
  spotify only), `open_path` (library + watched folders only). Tests patch
  `_spawn`/`_open_with_system`; never launch real apps in tests or demos.
- "Play" opens YouTube results / Spotify search - true autoplay needs the
  Spotify Web API (Premium) or YouTube Data API key (post-v1).

## Kubo for Chrome (browser-extension/)

- Opening a link through the OS always makes a new Chrome tab, and Chrome lets
  no outside program pick a tab. The extension keeps one Kubo tab per site
  (`siteOf`/`site_of`, kept identical via `site-cases.json`) and reuses it
  while it is still on that site; tabs the user opened are never touched.
- It holds a WebSocket to `/api/browser/ws`. WebSockets skip the HTTP
  middleware, so that route checks Host and requires Origin
  `chrome-extension://<EXTENSION_ID>`; the ID is fixed by the public `key` in
  manifest.json (no private key is kept - unpacked extensions don't need one).
- `actions.open_url` tries `bridge.open()` first and falls back to the normal
  launcher on no extension / no answer within `OPEN_TIMEOUT` / a refusal.
- MV3 workers sleep: server pings every 20 s keep it awake; an alarm
  reconnects every minute.
- "open it" / "play the first one": `bridge.open_first(site)` asks the extension
  to read the first result on Kubo's results tab (`firstResult`, runs in the
  page; waits for the page to load) and open it. Without the extension Kubo
  says it can't see the page - it must never pretend.

## Context and steps (chat)

- Every `Reply.context` records what it produced (search/play {query, where},
  site, files, tasks, page). `last_context()` reads it back, so "open it",
  "mark it done" and corrections work - for rules and the LLM alike.
- `split_steps()` turns "open youtube and then search X and then open the first
  video" into steps, run in order with context passed along; a failed step
  stops the rest and the reply says what was skipped. After "open YouTube", a
  plain "search X" goes to YouTube (`_inherited`).
- `_CLAIMS_ACTION`: if the LLM's reply says "Opening/Playing..." without
  choosing an action, Kubo replies that it can't do it instead.

## Voice (Phase 05b)

- The default, "In this browser", needs no backend engine or download
  (`frontend/src/lib/voice.ts`). Speaking: `speechSynthesis`, chunked into
  ~180-char sentences (Chrome cuts long utterances), with the words from
  `/voice/say-text` (F1's normaliser). Listening: `webkitSpeechRecognition` -
  works in Google Chrome only and sends audio to Google; it is said so in
  Settings.
- The message box is a growing textarea (Enter sends, Shift+Enter = new
  line) that follows the newest words while dictating - a one-line input hid
  everything after the first sentence.
- The mic stays on until the user taps stop: `listen()` runs continuous
  recognition and, when Chrome ends a session by itself (silence, ~60 s),
  keeps the words heard (even unsettled ones) and restarts after
  `RESTART_DELAY_MS`. Speech only ever fills the message box - it is never
  sent automatically (the user asked for this explicitly).
- The browser's own voice prefs (read aloud, which voice, speed, Chrome's
  language) live in localStorage (per-browser convenience, safe to lose). The
  chosen voice and ears are on the server (F1, below).
- A running page keeps its old JS after a rebuild. `/api/health` reports a
  `build` id (hash of dist/index.html) and `UpdateBanner` offers a reload when
  it changes; index.html is served `no-cache`. When the user reports a bug you
  already fixed, check the server log for which `/assets/index-*.js` they ran.
- Kubo kept Khushi's voice (still open, docs/KUBO.md): `pickVoice` prefers en-IN, then female Google voices, and
  avoids known male voices. The user can pick any voice in Settings.
- The embedded browser pane has no voices and blocks the mic: verify voice
  logic by stubbing `speechSynthesis.speak`, not by listening.

## Voice and ears (F1)

- `backend/src/contextos/voice/` and `api/voice.py`; the design is in
  docs/ARCHITECTURE.md section 12. A voice other than the browser's is made by
  the server: `/voice/speak` streams 24 kHz PCM sentence by sentence and
  `lib/audio.ts` plays it (Stop is instant). If it can't speak, the browser's
  voice says the reply. Laptop or online ears listen over the WebSocket
  `/voice/listen` (`lib/ears.ts`; Host and Origin must be local).
- The choice lives on the server (`Setting` "voice", `voice/prefs.py`).
  `PUT /voice/prefs` replaces the whole object: send `{...prefs, ...patch}`.
- Choosing "On this laptop" (`modeChoice` in `lib/kuboVoice.ts`) picks Piper Alba
  first, the student's choice by ear (17 Dec 2026), and a laptop Hindi voice for
  Hinglish, Kokoro's Alpha first: Alba reads Hinglish poorly. Nothing in that
  mode goes online. `VoiceService.warm` loads the Hinglish voice too.
- **Models download only after consent**: the UI shows name, size, source and
  licence, and the API refuses without `{"agree": true}`. Each file is pinned to
  a revision and a hash in `voice/catalog.py`. Never download a model in tests
  or demos. faster-whisper stays `local_files_only=True`.
- Engines import lazily from the `voice` extra. Piper and espeak-ng (Kokoro's
  phonemizer) are GPL-3.0: fine to install, but an installer that bundles them
  must follow the GPL (F7). Piper's priyamvada is CC BY-NC-SA: personal use,
  never shipped; pratham is not offered.
- Recordings go up as raw WAV bodies; what the student typed goes in JSON -
  never their words in a URL. Clips live in `DATA_DIR/voice/clips`; "Delete all
  recordings" deletes them and everything heard in them. Online ears get a
  recording only when chosen, or ticked for a bake-off (the lab says so).
- Tests use `voice/fake.py` (a test voice and test ears) and
  `httpx.MockTransport` for downloads and the online engines; Silero needs real
  speech, so voice tests use the loudness VAD; tests leave the real engines out
  even when the `voice` extra is installed. The e2e server adds the test voice and
  ears next to the real ones (a model downloaded into its temporary folder works
  there), and Playwright runs Chrome with its fake mic
  (`--use-fake-device-for-media-stream`). Never the real mic.
- Chatterbox (F1.6) is not built: it needs its own Python 3.11 process.
- Measured on this laptop, an i5-10210U (docs/prd/F1-voice.md): Piper Alba starts
  speaking 70-300 ms after the text, the only laptop voice under the 500 ms
  target. Kokoro full keeps up with playback (0.6-0.8 s of work per second of
  speech) but its first word takes 0.8-2.7 s. Kokoro small is nine times slower
  than full (94% of its time in ONNX Runtime's slow `ConvInteger`), so Kubo
  prefers full when both are downloaded (`tts.KOKORO`). Whisper base takes
  0.9-1.25 s a command, whatever its length. Kubo's command words go first
  in Whisper's prompt (`hints.vocabulary`): without "due" it hears "do".

- Music requests go to Spotify when it is installed, videos (lecture,
  tutorial, trailer...) to YouTube. Moods become searches ("something nice" ->
  "chill vibes"). Service names are matched with typo tolerance
  (`intents.fuzzy_service`: "spotigfy" -> spotify). Corrections ("not on
  youtube, I want spotify") repeat the last play/search via `Reply.redo` - no LLM.

## Design

- The UI is v2, the Robot UI, and follows `docs/DESIGN.md`: the Claude app's
  layout (a sidebar, a drawer on phones, a chat-first Home with one big message
  box) in Kubo's colours only - screen black, shell grey, eye white and one mint
  glow. Gabarito, Figtree and JetBrains Mono are bundled through fontsource -
  never load fonts from Google. The tokens are in `frontend/src/index.css`,
  where Tailwind's stone scale is Kubo's greys and amber/emerald/red are re-tuned
  to the palette. The design brief and Figma file are in `docs/KUBO.md`.
- Use `Card` (`tone`: card, screen, glow, shell; `pad={false}`, never padding
  through `className`), `Button`, `Badge`, `Readout` and `ArrowCircle`. Fill with
  `glow` and put ink on it; small mint text is `text-accent`, never raw `glow`
  on a light surface. Check any new colour pair for 4.5:1.
- The pixel Kubo (`PixelKubo`, frames in `lib/pixelKubo.ts`) sits on the
  `MessageBox` and shows the chat's state (idle, working, listening, happy,
  sleepy). Only one Kubo moves at a time; replies use the still `KuboGlyph`.
- Check new screens in light and dark mode at 375px and 1440px. A grid holding
  truncated text needs `grid-cols-1` on phones, and long paths need `break-all`
  or `truncate` - a long watched-folder path widened two pages on phones.

## Gemini free tier, as observed 2026-10-15

- Use a **chain** of models (`GEMINI_FALLBACK_MODEL=a,b,c`): free quotas are per
  model and Google's models take turns returning 503. A busy model is skipped at
  once (only the last in the chain is retried); `LLMUnavailable.kind` tells the
  user "busy" vs "quota" honestly.

- `gemini-3.8-flash`: **20 requests/day** on the free tier. Its 429 carries
  `RetryInfo.retryDelay` of hours, which the provider turns into
  `ModelUnavailable` -> straight to the fallback, main skipped until reset.
- `gemini-2.5-flash` is 404 "no longer available to new users".
- `thinkingLevel: minimal` halves latency (~19s -> ~9s) on 3.5-flash.
- `pkill -f "contextos serve ..."` kills the calling shell too (its own
  command line matches) - use `pkill -f "[c]ontextos serve"`.
