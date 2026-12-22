# Kubo

**A little robot for your laptop that sorts your college files, remembers your
deadlines and does what you ask, in English or Hinglish.**

Every student knows the folder: four hundred PDFs called `Module3_final(2).pdf` and
`scan0007.pdf`, with a submission date buried somewhere inside. Kubo reads them, works
out what each one is, and gives it a folder of its own. It runs on your own laptop, and
nothing moves until you say so.

(The project is called ContextOS. Kubo is the robot who lives in it.)

![The plan on the Organize page: each file with its folder and the reason](docs/images/organize.webp)

## What Kubo does

**Sorts your files, by itself**

- Looks in Downloads and in the study folders you tick (it finds those by their names). It
  opens no file anywhere else.
- Reads PDFs, Word, PowerPoint, scans and photos, and gives each file its place:
  `Semester / Subject / Type`, for example `Sem 5 / Theory of Computation / Question Papers`.
- Has a sorter of its own that learns from your syllabus, your folders and your
  corrections. It says why each file goes where it goes. No graphics card, no cloud.
- Leaves bills, résumés, certificates and IDs where they are.
- Shows you the plan first. You tick, change or skip; every move can be undone, and
  nothing is ever deleted.

**Keeps track of what is due**

- Finds deadlines inside assignment sheets and notices, and asks you when there is none.
- Writes a to-do list for a sheet from its own questions.
- Reminds you 5 and 3 days before (you can change that).

**Talks, and does things**

- "Open Spotify", "YouTube pe lofi chalao", "aaj kya due hai", "open my OS notes",
  "search black holes on Wikipedia", "I finished the DBMS assignment": done at once,
  without the internet AI.
- Says hello like a friend, in the language you used: English, Hinglish or Hindi.
- Answers study questions with Gemini or Groq, if you add a free key.
- Reads its replies aloud, in a voice you choose by ear.

**Works from any app**

- The desktop app sits in the tray. Hold **Space** for two seconds in any app, talk, let
  go: a small orb listens, does it, and answers. A shorter press still types a space.
- **Ctrl + Alt + K** opens a one-line box, for when you are in a lecture.

**Looks after your data**

- Everything lives on your laptop, in one database file that is copied every day.
- If a part fails, the rest keeps working, and you get an error id instead of a blank page.

| Home | Chat |
|---|---|
| ![Home: a message box with Kubo sitting on it, and what is coming up](docs/images/home.webp) | ![Chat: Kubo answers in Hinglish and lists what is due](docs/images/chat.webp) |

## How a file finds its folder

![Found, read, clues weighed, decided, approved by you, moved to its own folder](docs/images/sorting.svg)

How well does it do? On one student's real semester folders (81 files, nearly half of them
photos or scans), Kubo's own sorter gave all 81 the right semester, subject and type, and
wanted the AI's help for one. The rules it replaced got 6 right. Two honest notes: Kubo was
tuned while looking at those files, so expect a little less on yours; and folders help a
lot. With the same files loose in Downloads and no folder names, it was sure of 47 and
right about 46 of those; the rest it marked for you to check or left alone.

## Start

You need Python 3.11 or newer, and Node 22 for the pages. Kubo is built on Windows 11 and
tested on Windows and Ubuntu on every push.

**Windows** (PowerShell)

```powershell
git clone https://github.com/Naman9245/context.os.git
cd context.os\frontend; npm install; npm run build
cd ..\backend; python -m venv .venv
.venv\Scripts\pip install -e ".[llm,ingest,reminders]"
.venv\Scripts\contextos serve
```

**Linux**

```bash
git clone https://github.com/Naman9245/context.os.git
cd context.os/frontend && npm install && npm run build
cd ../backend && python3 -m venv .venv
.venv/bin/pip install -e ".[llm,ingest]"
sudo apt install tesseract-ocr      # reads scans; Windows has a reader of its own
.venv/bin/contextos serve
```

Open <http://127.0.0.1:8000>, then:

1. Go to **Organize**. Kubo shows the study folders it found: tick yours and press Add.
2. Look through the plan. **Tick the sure ones**, fix a wrong one with Edit (Kubo learns
   from it), and press **Move to library**.
3. Changed your mind? **Undo** is on the same page.

Just curious? Try it on made-up files first, in a folder of their own:

```powershell
.venv\Scripts\python scripts\e2e_server.py 8765
```

That is the whole app on demo files at <http://127.0.0.1:8765>. It never touches your real
folders. (On Linux: `.venv/bin/python scripts/e2e_server.py 8765`.)

### Extras, all optional

| To get | Do this |
|---|---|
| Answers to study questions, and help with files Kubo can't place | Get a free key from [Google AI Studio](https://aistudio.google.com/apikey), write the two lines below in a new file, `backend/.env`, and start Kubo again. Settings says whether it works. |
| Voices and ears that run on the laptop | In `backend`: `.venv\Scripts\pip install -e ".[voice]"`, then Settings, voice lab. Models download only after you agree to each. |
| Kubo in any app (hold Space) | Build the desktop app once: [what to install, and how](docs/ARCHITECTURE.md#13-talk-from-anywhere-f2). |
| One Chrome tab per site, and "open the first one" | In `chrome://extensions`, turn on Developer mode, press Load unpacked and pick `browser-extension`. |

```ini
LLM_PROVIDER=gemini
GEMINI_API_KEY=paste your key here
```

Keep that file to yourself: it is never committed. The other settings are described in
[section 18 of the architecture](docs/ARCHITECTURE.md#18-configuration).

## How it is built

![The parts of Kubo: ways in, the server and its parts, the disk, and what is online](docs/images/architecture.svg)

| Part | Made with |
|---|---|
| Server | Python, FastAPI, SQLite (SQLModel) |
| Reading files | PyMuPDF, python-docx, python-pptx, Windows' own text reader or Tesseract |
| Sorter | Kubo's own: weighted word matching plus codes, names and folders, in plain Python |
| Pages | React 19, TypeScript, Tailwind CSS 4, Vite |
| Desktop app | Tauri 2 (Rust) |
| Voice | the browser's own; or Piper, Kokoro and faster-whisper on the laptop |
| AI, optional | Gemini or Groq, free tier, a few models tried in turn |
| Tests | pytest, vitest, Playwright, cargo test, on Windows and Linux |

```text
backend/            the server: ingest (sorter), tasks, agent (chat), voice, talk, llm
frontend/           the pages
desktop/            the tray app, the talk key and the orb
browser-extension/  Kubo for Chrome
docs/               how it works, the plan, the design
```

## What leaves your laptop

| | Stays | Leaves, and only if you turn it on |
|---|---|---|
| Your files | always | never a whole file. The name and at most 1,500 characters go to Gemini or Groq, of a file Kubo can't place or a sheet you ask a to-do list for. A file that looks private is never sent for sorting. You can switch that off on the Organize page |
| Chat | the history, in the database | an open question, with the last few messages, your subjects' names and what is due |
| Voice | replies, and laptop ears | the mic button in Chrome uses Google's speech service, until you choose the laptop's ears; online voices, if you pick one |

With no AI key and the mic off, nothing leaves the laptop except the websites you ask Kubo
to open.

## What is done, and what is left

| Done | Left, in this order |
|---|---|
| Sorting files, with a sorter that learns | **Ask your notes**: find an answer inside your own PDFs, with the page |
| Assignments, to-do lists, reminders | **Conversation**: remembers, follows up, sounds natural |
| Chat, small talk, everyday commands | **The agent**: plans several steps, checks its work, asks before risky ones |
| Voices and ears, on the laptop or online | **Hands**: works Chrome and PDFs for you, WhatsApp later |
| The desktop app, the talk key and the orb | **Your week and exams**: study timer, revision plan, past papers |
| Backups, error ids, diagnostics, tests | **"Hey Kubo"**, and an installer for everyone |

The whole plan, with what each step must do to count as done: [docs/PLAN.md](docs/PLAN.md).

## For developers

```bash
cd backend && .venv/bin/python -m pytest -q && .venv/bin/ruff check src tests scripts
cd frontend && npm test && npm run build && npm run e2e
node --test browser-extension/*.test.mjs
cd desktop/src-tauri && cargo test
```

| Read | For |
|---|---|
| [Architecture](docs/ARCHITECTURE.md) | how every part works, the API, the settings |
| [Plan](docs/PLAN.md) and [the phases](docs/prd/README.md) | what is left, and what "done" means |
| [Design](docs/DESIGN.md) and [Kubo](docs/KUBO.md) | the look, the colours and the robot |
| [Assistant](docs/ASSISTANT.md) | the design of the hands-free assistant |
| [CLAUDE.md](CLAUDE.md) | the working rules, for people and AI helpers |

Something went wrong? The app shows an id like `7f3a2c`; the full story is under that id in
`~/.contextos/logs/contextos.log`. Settings → Diagnostics makes a report you can copy, with
no file contents and no keys in it.
