# F6. Hands: Kubo works the whole laptop

| | |
|---|---|
| Status | proposed, 30 November 2026. Parts A and B come first (PLAN.md section 3) |
| Size | L in total: six parts of S to L each |
| Needs | F4 (every hand is a set of its tools); part A can start right after F2 |
| Takes over | ASSISTANT.md V1, V2, V4, V5, V6 and V9 |
| Index | [All PRDs](README.md) |

## Summary

F4 gives Kubo a brain that can use tools; this phase gives it more hands. Each
part adds tools for one area of the laptop: Chrome, PDFs, every kind of file,
WhatsApp, other apps, and, as a last resort, the screen itself. Each part
follows ASSISTANT.md's design, plugs into F4's registry and guard, and works by
voice in English and Hinglish.

## Why

Today Kubo can open apps, sites and files, search, play, manage tasks and sort
documents. It cannot scroll a page, read or move through a PDF, sort photos and
videos, message anyone, or touch an app once it is open. "Do everything" needs
these hands, and each needs care, because each one acts on something real.

## Rules for every hand

**H.1 (P0) Tools, not tricks.** Each hand is a set of F4 tools, each with an input
schema, a level, a check of its result and, where possible, an undo.

**H.2 (P0) The highest rung.** Each hand uses the highest rung of ASSISTANT.md's
control ladder (section 4.3) that can do the job: links and keys, then the page
itself, then the accessibility tree, then synthetic input, and vision last.

**H.3 (P0) Voice and text, two languages.** Every command works typed and spoken,
in English and Hinglish (the verbs in ASSISTANT.md section 4.6).

**H.4 (P0) Honest.** When a hand cannot do something (the page is not open, the
app is not supported), Kubo says so. It never pretends.

**H.5 (P0) Fakes in tests.** Every OS, browser and app call goes through a
pretend version in tests, as the tests already do for systemd and the registry.
Never real input, real apps or real messages.

**H.6 (P0) Private.** Page text, screens and messages stay on the laptop unless
the student turned on something that sends them (vision, part F).

## The parts, in order

### A. Chrome control (ASSISTANT.md V1, size M)

- Hinglish and Hindi rules: kholo, chalao, jao, neeche, upar, ruko, dhundo,
  padho, bhejo, with amounts (thoda, aur, bahut, sabse neeche). F2 already has
  kholo, chalao and "kya due hai" in Latin letters, for apps, sites, files,
  music and deadlines (`agent/intents.py`).
- The extension learns: scroll (up, down, top, bottom, by amount), back,
  forward, reload, switch to or close a tab by site, click a link or button by
  its visible text (and ask when several match), find text, YouTube's play,
  pause, next and speed, and read the selection or the page's main text aloud.
- Settings explains why acting on any website needs Chrome's "all sites"
  permission. The WebSocket stays locked to the extension's ID.
- **Done when** "YouTube pe lofi chalao", "neeche scroll karo", "wapas jao" and
  "pause karo" work by voice from F2's key, each within 300 ms of the text.

### B. Kubo's reader (ASSISTANT.md V2, size M)

- A PDF reader inside the app, built on PDF.js, because Chrome's PDF viewer
  cannot be driven by an extension. Files, search and the chat open documents
  there by default.
- Scroll, next and previous page, page N, zoom, find a word, read aloud from
  here, stop; it remembers the last page of each file.
- Files are served from the library and watched folders only.
- **Done when** "DBMS ke notes kholo, page 12 pe jao, ye page padh ke sunao"
  works by voice on real lecture PDFs.

### C. Everything organised (ASSISTANT.md V4, size M to L)

- New kinds beyond documents: photos, screenshots, videos, short vertical
  "stories", voice notes, with the folders in ASSISTANT.md section 5.
- Study photos (a photographed blackboard or notice) go through OCR into their
  subject.
- Optional image tags on the laptop; auto-sort only for the categories you
  allow; more watched folders (WhatsApp's, the phone's synced camera folder).
- The approve-and-undo flow is unchanged: nothing moves without approval
  (except categories you chose to auto-sort), nothing is ever deleted.
- **Done when** a mixed folder of photos, videos, WhatsApp files and PDFs is
  planned correctly, approved, and undone, with fixture files for every kind.

### D. WhatsApp, safely (ASSISTANT.md V5, size M)

- "WhatsApp kholo" opens the installed app; "Rahul ka chat kholo"; "Rahul ko
  bolo main 10 min late hu" opens the chat with the message typed.
- Sending is level 3: Kubo reads the draft back, asks "Bhej doon?", and sends
  only after a clear "haan"; silence for 15 seconds means no.
- Contacts are a short list you fill in Settings, kept on the laptop.
- Never: unofficial WhatsApp libraries, bulk or scheduled sending. Message text
  is data, never orders.
- **Done when** the confirmation gate is tested (no send without a yes, silence
  means no) and the flow works on WhatsApp Desktop.

### E. Desktop control (ASSISTANT.md V6, size L)

- Kubo knows which window and app are in front.
- "Chrome pe jao", minimise, media keys, volume and mute, scrolling and keys in
  the window in front, File Explorer basics, and typing what you dictate into
  any app.
- Closing an app asks first if it may hold unsaved work.
- Windows through Win32, UI Automation and SendInput; Linux through X11 tools
  and AT-SPI, with Wayland's limits documented.
- **Done when** each command has a pretend-OS test and works on the reference
  laptop in Chrome, VS Code, File Explorer and a media player.

### F. Vision, as a last resort (ASSISTANT.md V9, optional, size L)

- For screens nothing else can drive: a screenshot goes to a computer-use
  model, which says where to click.
- Off by default, with an "online" badge; slow (seconds per step); every click
  confirmed until you choose otherwise for a given app.
- **Done when** it can finish a scripted task in one unsupported app, with
  every click confirmed and logged.

## Quality bar for this phase

| Measure | Target |
|---|---|
| A rules command on a hand (scroll, pause, next page) | done under 300 ms after the text |
| The right element clicked by its text, on a set of test pages | at least 95%; asks when unsure |
| Level 3 actions (sending) without your yes | none |
| Real input, apps or messages in tests | none |

## Risks

| Risk | What we do |
|---|---|
| Websites and apps change their layout | the highest rung of the ladder; a short list of supported apps; tests with saved pages |
| Chrome's "all sites" permission worries students | Settings explains it; the extension does nothing on its own |
| WhatsApp's terms | the official app and links only |
| Wayland blocks synthetic input | documented; the parts that cannot work there say so |
| Vision is slow and costs money | last resort, off by default, every click confirmed |

## Open questions

ASSISTANT.md section 11 still applies:

1. WhatsApp: drafts only (you press Send), or Kubo presses Send after your
   "haan"?
2. Which categories may Kubo sort without asking (for example Screenshots and
   Photos)?
3. Are the folder names in ASSISTANT.md section 5 right?
