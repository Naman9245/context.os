# context.os

**Your university life, organised.** ContextOS is a local AI assistant for
students who are drowning in PDFs, assignments and deadlines.

- **Organises your files.** It scans your Downloads and other folders, reads
  every PDF (including scanned ones), works out the subject and type, and
  moves it into a clean `Semester / Subject / Type /` library. You approve
  every move first, and any move can be undone.
- **Keeps track of your assignments.** Kubo, the assistant, finds due dates in
  assignment sheets and notices, asks you when one has none, writes a to-do
  checklist for each assignment, and reminds you 5 and 3 days before.
- **Tracks your week.** It includes a study timer, a weekly progress chart,
  and an AI summary of where your time went.
- **Talks to you.** Chat with Kubo from any page: "what's due this week?",
  "open Spotify", "play lofi on YouTube", "search black holes on Wikipedia",
  "I finished the DBMS assignment", "open my OS notes". Everyday commands work
  instantly without any AI; study questions go to Gemini. Kubo reads its
  replies aloud, and in Chrome you can talk to Kubo with the mic button.

It runs entirely on your machine. With `LLM_PROVIDER=none` nothing leaves it
at all. With a free Gemini or Groq key, only a short snippet of each
document is sent for classification.

## Quick start

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -e ".[dev,llm,ingest]"
cp ../.env.example .env        # optional: add a free Gemini or Groq key
.venv/bin/contextos serve --reload
```

On Windows (PowerShell) the same, with the venv's `Scripts` folder:

```powershell
cd backend
python -m venv .venv; .venv\Scripts\pip install -e ".[dev,llm,ingest]"
copy ..\.env.example .env
.venv\Scripts\contextos serve --reload
```

`backend/.env` is found wherever the server is started from. To read scanned
PDFs, also install Tesseract: `winget install UB-Mannheim.TesseractOCR` on
Windows (found in Program Files by itself), `sudo apt install tesseract-ocr` on
Linux, `brew install tesseract` on a Mac.

If something goes wrong, the app shows an error id ("Something went wrong (error
7f3a2c)"), and the full story is in `~/.contextos/logs/contextos.log` under that
id. Settings → Diagnostics shows the app's health and a report to copy (it holds
no file contents and no keys).

Want to try it without touching your real Downloads? Generate a folder of
messy demo files and point ContextOS at it:

```bash
.venv/bin/python scripts/make_demo_files.py ~/contextos-demo/Downloads
WATCH_DIRS=~/contextos-demo/Downloads LIBRARY_ROOT=~/contextos-demo/Library \
  .venv/bin/contextos serve
```

```bash
cd frontend
npm install && npm run dev     # open http://localhost:5173
```

## Stack

FastAPI · SQLite (SQLModel) · React + Vite + TypeScript · Tailwind · Recharts ·
PyMuPDF + Tesseract OCR · Gemini / Groq (free tier)

## Status

The file organiser, assignments with reminders, and Kubo's chat and voice work end
to end, in a Claude-style layout drawn in the colours of Kubo, the TV-headed
robot that replaced Khushi ([Kubo design](docs/KUBO.md)).

The foundation comes next, one PRD per phase in [docs/prd](docs/prd/README.md).
F0, the bedrock, is built: no white screens or bare errors, a log on the
laptop, every request and chat turn timed, a private event log that Kubo will
learn from, Stop for a slow answer, daily database backups, a Files page that
stays fast with ten thousand files, Diagnostics, and tests that drive the app
in Chrome on every push. F1, voice and ears, is built too: a voice lab in
Settings that measures voices and ears on your laptop with your own commands,
voices and ears that run on the laptop (after a download you agree to) or
online, and replies read the way a person says them. Then: Kubo one key
away in any app, natural conversation, an agent that does multi-step work
carefully, a learning loop, more hands, and an installer. The feature roadmap is
in the [plan](docs/PLAN.md), the hands-free design in the
[assistant plan](docs/ASSISTANT.md), and how it is built in the
[architecture](docs/ARCHITECTURE.md).
