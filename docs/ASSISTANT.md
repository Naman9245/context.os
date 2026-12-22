# Kubo, hands-free: the assistant plan

The plan for turning Kubo into a voice assistant that runs the laptop for you:
"WhatsApp kholo", "neeche scroll karo", "YouTube pe lofi chalao", "page 12 pe
jao", and it happens at once, in a clear voice. Everything that lands on the
laptop gets sorted into built-in folders. This is a plan only: nothing here is
built yet. Written 18 November 2026; the main roadmap is [PLAN.md](PLAN.md),
the current code [ARCHITECTURE.md](ARCHITECTURE.md), the look
[DESIGN.md](DESIGN.md).

Since 30 November 2026 the order and the requirements live in the phase PRDs
([prd/README.md](prd/README.md)): V0 became F1, V3 became F2 (its wake word
moved to F5), V7 became F4, V8 is an option in F3, and V1, V2, V4, V5, V6 and
V9 became the parts of F6.
This file stays the technical design those PRDs point to.

## 1. The experience

A normal evening with Kubo:

- You press the hotkey, or say "Hey Kubo". A small orb lights up on top of
  whatever you are doing.
- "YouTube pe lofi chalao": YouTube opens in Kubo's tab and plays.
- "Thoda neeche scroll karo", "aur neeche", "ruko": the page moves as you talk.
- "DBMS ke notes kholo, page 12 pe jao", "zoom karo", "ye page padh ke sunao":
  the notes open in Kubo's reader at page 12, and Kubo reads the page aloud.
- "WhatsApp pe Rahul ko bolo main 10 min late hu": WhatsApp opens Rahul's chat
  with the message typed, Kubo asks "Bhej doon?", and it goes only when you
  say "haan".
- A friend sends photos, a video and an assignment PDF. They land in
  Downloads, Kubo sorts them (photos by month, the video into Stories, the
  assignment into its subject) and says it once: "5 new files sorted. Undo?"

## 2. What is easy and what is hard

| Part | How hard | Why |
|---|---|---|
| Open apps and sites, search, play on YouTube or Spotify | done today | the chat already does it, by text or Chrome's mic |
| Scroll, go back, pause, click a link by name in Chrome | easy (days) | the Chrome extension can run code in the page |
| Hindi and Hinglish commands | easy to medium | new rules for Hindi verbs, both in Devanagari and in Latin letters |
| Reading and scrolling PDFs | medium | Chrome's PDF viewer cannot be controlled by an extension, so Kubo needs its own reader |
| Sorting photos, videos, stories and voice notes | medium | new file types and rules; the approve-and-undo flow already exists |
| Talking to Kubo from any app, with a crisp voice | medium to hard | needs a desktop app (hotkey, mic, overlay), not a browser tab; good voices on this CPU need testing |
| WhatsApp messages | medium, with care | official links are safe; unofficial WhatsApp tools break its terms and can get a number banned |
| Controlling any desktop app (scroll, click anywhere) | hard and fragile | every app is built differently; it works for a short list of apps, not "everything" |
| Understanding any screen (vision) | hard, slow, costs money | a screenshot goes to an AI model for every step |

The laptop matters: an Intel Core i5-10210U (4 cores, 2019), 16 GB of RAM, no
graphics card. Local voice models must be small, so the plan measures before
it chooses (phase V0).

## 3. How a voice assistant works

```mermaid
flowchart LR
  YOU["You: voice, hotkey or typing"] --> EARS
  subgraph EARS["Ears"]
    WAKE["Wake word or hotkey"] --> VAD["Voice activity detection"] --> STT["Speech to text"]
  end
  EARS --> BRAIN
  subgraph BRAIN["Brain"]
    RULES["Rules: instant commands"] -->|not understood| AI["AI with tools: everything else"]
  end
  EYES["Eyes: active window, page text, reader page"] --> BRAIN
  BRAIN --> HANDS
  subgraph HANDS["Hands"]
    CHROME["Chrome extension"]
    READER["Kubo's reader"]
    DESKTOP["Apps and windows"]
    WA["WhatsApp links"]
    FILES["File organiser"]
  end
  GUARD["Guard: levels, confirmations, log, undo"] -.-> HANDS
  HANDS --> MOUTH["Mouth: text to speech"]
  MOUTH --> YOU
```

| Part | Job | Technique | ContextOS today |
|---|---|---|---|
| Wake | know you are talking to Kubo | a global hotkey; a wake word ("Hey Kubo") detected on the laptop with openWakeWord | a mic button in the chat |
| Listen | notice when you stop talking, turn speech into text | Silero VAD for start and end of speech; speech-to-text streamed while you talk | Chrome's own recogniser (Chrome only; audio goes to Google) |
| Understand | turn words into actions | rules first (instant, offline); the AI with a fixed list of tools for the rest | rules in `agent/intents.py`, in English and, since F2, the commonest Hinglish commands (open, play, what's due); the AI picks at most one action (`agent/chat.py`) |
| Act | do it | the control ladder in section 4.3 | apps, sites and files through `agent/actions.py`; one Kubo tab per site through the extension |
| See | know what is in front of you | the active window and app, Chrome's tab and page text, the reader's page | the last thing Kubo did (`Reply.context`) |
| Speak | answer in a clear voice | text-to-speech, sentence by sentence, stops when you talk | the browser's `speechSynthesis` |
| Show | let you see and correct | the orb, a live transcript, confirmation cards, an activity log | the chat panel |
| Guard | keep it safe | action levels, confirmations, an allowlist, a log, undo | allowlisted actions, no shell, approve-and-undo for files |

## 4. Key decisions

### 4.1 A desktop app, not only a browser tab

A browser tab cannot listen while it is closed, cannot draw over other apps,
and cannot take a global hotkey. Kubo needs a small desktop app:

- **Tauri 2** (recommended): small, uses the Edge engine that Windows already
  has (WebView2), runs the existing React interface, has a tray icon built in,
  and has plugins for global shortcuts and starting with Windows. The Python
  backend runs next to it.
- **Electron**: simpler for JavaScript-only work, but much bigger, because it
  ships its own Chromium.
- **pywebview**: stays in Python, but has fewer of the desktop features needed
  here.

This shell is also what phase 09 packages into an installer.

### 4.2 Where speech is processed

| Step | On the laptop (private, offline, free) | Online (clearer or faster, needs internet) |
|---|---|---|
| Wake word | openWakeWord: always on the laptop | never online |
| End of speech | Silero VAD | never online |
| Speech to text | faster-whisper, small models on the CPU | Chrome's recogniser (today); Sarvam's Saaras (built for Indian languages and Indian English) |
| Text to speech | Kokoro (has Hindi and English voices); Piper (very fast; Hindi voices rohan and pratham) | Sarvam's Bulbul (Indian voices, code-mixed speech); Microsoft Edge's online "Natural" voices, which web pages can use |
| All in one | none | a real-time model that hears, speaks and calls tools (today: Gemini Live API's native-audio models) |

**Recommendation: hybrid.** The wake word and end-of-speech detection always
run on the laptop, so nothing leaves before you call Kubo. Speech-to-text and
the voice are chosen by measuring them on this laptop with your own voice
(phase V0). A crisp Hinglish voice will probably come from an online service,
with a local voice as the offline fallback, and a setting to pick "on this
laptop" or "best quality".

### 4.3 The control ladder

Kubo always uses the highest rung that can do the job:

1. **Apps, links and keys**: launching apps, `wa.me` and `whatsapp:` links,
   media keys, and ContextOS's own pages. Exact and instant.
2. **The page itself**: the Chrome extension reads and changes the web page
   (scroll, click a link by its text, find text). Exact for websites.
3. **The accessibility tree**: Windows UI Automation (through pywinauto or the
   `uiautomation` package) names the buttons and lists of desktop apps; AT-SPI
   does the same on Linux.
4. **Synthetic input**: scroll and key presses sent to the window in front
   (SendInput on Windows, xdotool on X11; on Wayland only ydotool with access
   to `/dev/uinput`).
5. **Vision**: a screenshot goes to a computer-use model, which says where to
   click. Slow, costs money, and every click is confirmed at first.

### 4.4 PDFs: Kubo gets its own reader

Chrome's PDF viewer does not let extensions run code inside it, and desktop
PDF apps are hard to drive. So documents open in a reader inside ContextOS,
built on PDF.js. There Kubo controls everything: scrolling, pages, zoom,
search, reading aloud. Phase 06's search can jump straight to a page in it.

### 4.5 WhatsApp, safely

WhatsApp Desktop is installed on this laptop (2.2642.101.0) and its
`whatsapp:` link handler is registered.

- To open a chat with the message already typed: `https://wa.me/<number>?text=…`
  (WhatsApp's documented click-to-chat link; nothing is sent until someone
  presses Send), or `whatsapp://send?phone=…&text=…`, which community reports
  say opens the Windows app. Test it in V0.
- Kubo reads the draft back, asks "Bhej doon?", and presses Send in that
  chat (through UI Automation) only after a clear "haan".
- Never: unofficial WhatsApp libraries (such as whatsapp-web.js or Baileys),
  bulk sending or scheduled sending. They break WhatsApp's terms and can get
  the number banned.
- Message text is data, not orders: Kubo never does what a message tells
  it to do.

```mermaid
sequenceDiagram
  participant Y as You
  participant K as Kubo
  participant W as WhatsApp Desktop
  Y->>K: WhatsApp pe Rahul ko bolo main 10 min late hu
  K->>K: Rahul's number from your contacts list
  K->>W: open the chat with the message typed
  K-->>Y: Bhej doon? Main 10 min late hu
  alt you say haan
    Y->>K: haan
    K->>W: press Send in that chat
    K-->>Y: Bhej diya
  else you say nahi, or nothing for 15 seconds
    K-->>Y: Theek hai, nahi bheja
  end
```

### 4.6 Hinglish is a first-class language

- Rules understand Hindi verbs in Devanagari and in Latin letters, mixed with
  English: kholo / खोलो (open), chalao / चलाओ (play), jao / जाओ (go to),
  neeche / नीचे (down), upar / ऊपर (up), ruko / रुको (stop), dhundo / ढूंढो
  and "search karo" (find), padho / पढ़ो (read), bhejo / भेजो (send).
- Amounts: "thoda" (a little), "aur" (more), "bahut" (a lot), "sabse neeche"
  (to the bottom).
- Kubo can answer in Hinglish ("Haan, kar diya!"), as a setting.
- Speech-to-text runs in a mode that keeps code-mixed speech; V0 checks which
  engine handles your Hinglish best.

### 4.7 Speed targets

"Smooth" means numbers. These are targets to measure, not promises:

| Moment | Target |
|---|---|
| Hotkey or wake word, until the orb listens | under 200 ms |
| You stop talking, until Kubo notices | about 300 to 500 ms |
| A short command, turned into text | under 1 s |
| A rules command, done (scroll, open) | under 300 ms after the text |
| An AI command, first action | 1 to 3 s |
| Text, until the first sound of the answer | under 500 ms |

## 5. Everything organised

New built-in folders sit next to today's semester folders, so nothing already
organised moves:

```text
ContextOS/
├── Sem 5/<Subject>/<Type>/   study files, as today (assignments, notes, papers...)
├── Photos/<Year>/<Month>/
├── Screenshots/<Year>/<Month>/
├── Videos/<Year>/
├── Stories/                  short vertical videos and photos (WhatsApp status, Instagram stories)
├── Voice notes/<Year>/
├── Music/
├── Installers/
├── Archives/
└── Other/
```

How Kubo decides, rules first as today:

| Kind | Signals |
|---|---|
| Photo | camera make and model and the date taken, read from the photo's EXIF data |
| Screenshot | no camera data, a screen-sized image, names like "Screenshot" |
| Sent through WhatsApp | names like `IMG-20261112-WA0007.jpg`, `VID-…-WA…`, `AUD-…`, `PTT-…` |
| Story | a short vertical video (9:16, a minute or less), measured with FFmpeg's ffprobe |
| Voice note | short `.opus`, `.ogg` or `.m4a` audio, or WhatsApp's `PTT-` names |
| Study photo | a photo of notes, a whiteboard or a notice: OCR reads it, Kubo's sorter picks the subject, found deadlines become suggestions. Built on 22 December 2026 for the folders the student chose; a photo with no sign of studies, in itself or in its folder's name, is left alone |
| Installer, archive | `.exe` and `.msi`; `.zip`, `.rar` and `.7z` |

- An optional small image model (CLIP, run on the CPU without internet) can
  tag photos ("notes on paper", "whiteboard", "selfie", "food", "meme").
- **Auto-sort per category**, opt-in: Screenshots and Photos, for example, can
  be sorted without asking, with a daily summary and one-tap undo. Study files
  still ask unless Kubo is very sure. The rules stay: never delete, every
  move can be undone.
- **Where files come from**: Downloads (WhatsApp Desktop and Web downloads,
  browsers, Windows' Nearby sharing, Quick Share) is already watched. Add WhatsApp's and Telegram's
  save folders and the phone's synced camera folder (for example OneDrive's
  Camera Roll). A WhatsApp photo only reaches the laptop once it is downloaded
  or saved.

## 6. The interface

Built with the design system in [DESIGN.md](DESIGN.md):

- **The orb**: a small pill that floats on top of every app: Kubo's black
  screen with the mint glow, and the pixel Kubo in it. It
  shows Kubo's state: waiting, listening (a moving waveform), thinking,
  speaking, doing ("Scrolling YouTube…"), or needing you ("Bhej doon?").
- **A live transcript** under the orb, so you see what Kubo heard.
- **Confirmation cards** for anything risky, showing exactly what will be sent
  or moved; answer by voice ("haan", "nahi") or with a click.
- **An activity log**: what Kubo did today, with undo where possible.
- **Push-to-talk** on a hotkey you choose, "Hey Kubo" once it is reliable,
  a mute switch, and soft sounds when Kubo starts and stops listening.
- **Interrupt any time**: talking while Kubo speaks stops it.
- **A command bar** (Ctrl+K) for typing when you cannot talk.
- The full window stays today's app: Home and Chat, Dashboard, Organize, Files,
  Assignments.

## 7. Safety and privacy

| Level | Examples | Rule |
|---|---|---|
| 1. Just do it | open, search, scroll, play, pause, read aloud, change page | instant |
| 2. Do it, show it, allow undo | sort files, add an assignment or reminder | shown in the log with undo |
| 3. Ask first, every time | send a message, post, delete, submit a form, buy or pay, close an app with unsaved work | a confirmation card and a clear "haan" |

- **The microphone**: the wake word is detected on the laptop and nothing is
  sent before it (or the hotkey). Listening is always visible, mute is one
  key, and recordings are not kept unless you turn that on.
- **Content is data**: web pages, PDFs and messages can contain instructions.
  Kubo never follows them; only you give commands.
- **Allowlisted tools only**: the AI picks from a fixed list of actions, never
  a shell, and every action is logged.
- **Passwords and payments**: Kubo never types them.

## 8. Step by step

Sizes as in [PLAN.md](PLAN.md): S is a day or two, M about a week, L several
weeks of part-time work. V0 to V7 come to roughly four to six months of
part-time work. That is an estimate, not a promise. Every phase also meets
PLAN.md's checklist (section 11).

```mermaid
flowchart LR
  V0["V0 Voice bake-off"] --> V1["V1 Hinglish and Chrome control"]
  V1 --> V2["V2 Kubo's reader"]
  V1 --> V3["V3 Always-available Kubo"]
  V3 --> V5["V5 WhatsApp, safely"]
  V3 --> V6["V6 Desktop control"]
  V1 --> V7["V7 Smarter brain"]
  V4["V4 Everything organised"]
  V7 --> V8["V8 Live mode"]
  V6 --> V9["V9 Vision fallback"]
```

### V0. Voice bake-off (S to M)

- Record about 40 of your real commands, in Hinglish and English, with this
  laptop's mic. They stay on the laptop and are deleted afterwards.
- **Speech to text**: Chrome's recogniser (hi-IN and en-IN), faster-whisper
  base and small on the CPU, and one online Indian-language service (Sarvam's
  Saaras).
  Measure words right, commands understood, and seconds from your last word to
  the text.
- **Voices**: today's browser voices; Edge's Natural voices, and whether
  WebView2 (Tauri's engine) offers them too; Kokoro; Piper; and one online
  Indian voice (Sarvam's Bulbul). Measure time to first sound, CPU use, and
  your own 1-to-5 rating of how natural it sounds, Hinglish included.
- Test `whatsapp://send?phone=…&text=…` on this laptop.
- **Done when** the results table is in this file and the defaults are chosen
  from it.

**Results** (F1's voice lab, Settings → Voice lab; "Copy as Markdown" there
writes this table): not yet run. The lab and every engine are built (16
December 2026); the table needs your recordings and ratings on this laptop.
Edge's Natural voices are measured in the lab as "This browser's voice" when
the lab is opened in Edge.

### V1. Hinglish and Chrome control (M)

- **Rules**: the Hindi verbs and amounts from section 4.6, plus "ruko" and
  "stop" to cancel.
- **The extension learns**: scroll (up, down, top, bottom, by amount), back and
  forward, reload, switch to or close a tab by site, click a link or button by
  its visible text (and ask when several match), find text on the page,
  YouTube's play, pause, next and speed, and read the selection or the page's
  main text aloud.
- **Host permissions**: acting on any website needs permission for all sites.
  Chrome will warn that the extension can "read and change all your data on all
  websites", so Settings explains why. The WebSocket stays locked to this
  extension's ID.
- Until V6 adds window awareness, "scroll" means Chrome's current tab.
- **Tests**: the Hindi and English command tables (pytest), the extension's
  pure helpers (`node --test`), the bridge against a pretend extension.
- **Done when** "YouTube pe lofi chalao", "neeche scroll karo", "wapas jao" and
  "pause karo" work by voice with today's mic button.

### V2. Kubo's reader (M)

- A reader page in the app, built on PDF.js. Files, search results and the
  chat open documents there by default; the system app stays an option.
- Commands: scroll, next and previous page, page N, zoom in, out and to fit,
  find a word, read aloud from here, stop. It remembers your last page in each
  file.
- Later: "explain this page" (AI, opt-in), and phase 06's search jumps to the
  page.
- Files are served from the library and watched folders only.
- **Tests**: the reader's command handling as pure functions (vitest), the
  file-serving limits (pytest), and a check by hand on real PDFs.

### V3. Always-available Kubo (L)

- **The desktop shell** (Tauri 2): tray icon, push-to-talk hotkey, the orb,
  start with Windows. This covers phase 04b's start-on-login.
- **The listening pipeline**, in the backend: the mic (through `sounddevice`),
  Silero VAD, the speech-to-text chosen in V0, with the words streamed to the
  orb over a WebSocket.
- **Speaking**: the voice chosen in V0, sentence by sentence, stopping the
  moment you talk.
- **"Hey Kubo"**: a custom openWakeWord model trained on synthetic speech,
  off by default until it is reliable for your voice.
- **Tests**: the pipeline on recorded audio (never a live mic in tests), false
  wake-ups counted over an hour of everyday sound, latency logged at every
  stage.
- **Done when** in any app, hotkey and speech get things done within the
  section 4.7 targets.

### V4. Everything organised (M to L)

- The new kinds, rules and folders from section 5; the scanner learns their
  file types (today it reads `.pdf`, `.docx`, `.pptx`, `.jpg`, `.jpeg` and
  `.png` only).
- Study photos go through OCR into subject folders.
- The optional CLIP tags, auto-sort per category, and the extra watched
  folders.
- **Tests**: fixture files for every kind (photos with and without camera data,
  short vertical and long wide videos, WhatsApp names); approve-and-undo
  unchanged.

### V5. WhatsApp, safely (M)

- "WhatsApp kholo" opens the installed app. Today "open WhatsApp" opens
  WhatsApp Web instead, because the app list (`agent/apps.py`) has no command
  for the desktop app, and `actions.open_url` only allows `http`, `https` and
  `spotify` links. V5 allows `whatsapp:` links, which open WhatsApp Desktop.
- "Rahul ka chat kholo", and "Rahul ko bolo …" with the confirmation from
  section 4.5.
- **Contacts**: a short list you fill in Settings (name and number), kept on
  the laptop.
- To test: whether WhatsApp Desktop's accessibility tree shows unread counts
  or the last message, so Kubo can answer "kitne unread hain?".
- **Tests**: link building and encoding, the confirmation gate (no send without
  a yes; silence means no), contact matching.

### V6. Desktop control (L)

- Kubo knows which window and app are in front.
- "Chrome pe jao", minimise, media keys (play, pause, next), volume and mute,
  scrolling and keys in the window in front, File Explorer basics, and typing
  what you dictate into any app.
- Closing an app asks first if it may have unsaved work.
- **Windows**: Win32, UI Automation and SendInput. **Linux**: X11 through
  xdotool and AT-SPI; on Wayland, some of this will not work.
- **Tests**: a pretend version of every OS call, as the tests already do for
  systemd and the registry; never real input in tests.

### V7. Smarter brain (M to L)

- **Several steps**: the AI sees each result (page text, window list) before it
  picks the next step, with a step limit, and the guard checks every step.
- **Routines**: "study mode" opens today's notes in the reader, plays lofi and
  starts the phase 04 timer.
- **Memory**: preferences you can edit in Settings ("my lofi playlist",
  contacts).
- The activity log with undo.
- **Tests**: scripted runs of a pretend AI through multi-step tasks; level 3
  actions blocked without a confirmation.

### V8. Live mode (optional, M)

- A real-time model that hears, speaks and calls tools, for natural
  back-and-forth. Today that is Gemini Live API's native-audio models.
- Opt-in, with an "online" badge; it falls back to the local pipeline.
- Live model names change and old ones are retired, so the model name lives in
  Settings and is checked against Google's current list when this phase starts.
- While it is on, your voice goes to Google.

### V9. Vision fallback (optional, L)

- For screens nothing else can drive: a screenshot goes to a computer-use model
  (Gemini's Computer Use tool; its docs describe browser, mobile and desktop
  environments for the newer models).
- Off by default, slow (seconds per step), and every click is confirmed.

### Where it fits the main roadmap

Superseded on 30 November 2026 by the order in the phase PRDs
([prd/README.md](prd/README.md), section 4); kept for the record.

| Order | Phase |
|---|---|
| 1 | V0 Voice bake-off |
| 2 | V1 Hinglish and Chrome control |
| 3 | V2 Kubo's reader |
| 4 | 04 Weekly progress (as planned in PLAN.md) |
| 5 | V3 Always-available Kubo (includes 04b's start-on-login) |
| 6 | V4 Everything organised |
| 7 | V5 WhatsApp, safely |
| 8 | V7 Smarter brain |
| 9 | V6 Desktop control |
| 10 | 06 Search and ask your notes (answers open in the reader) |
| later | V8 and V9 (optional), 07 Exam mode, 08 More inboxes, 09 Packaging (an installer for the V3 shell) |

## 9. More ideas

- **Routines**: "study mode", "focus 25" (a 25-minute timer with lofi), a
  morning briefing spoken when the laptop starts.
- **"What's on my screen?"** and "explain this", through vision, opt-in.
- **Read anything aloud**: select text in any app, press a key, and Kubo
  reads it.
- **Dictation**: "type this" into any app.
- **The clipboard**: "summarise what I copied", "save this link to DBMS".
- **Voice notes to text**: WhatsApp voice notes saved to the laptop,
  transcribed on the laptop.
- **Kubo's personality setting**: English or Hinglish, voice, speed, short or
  chatty answers.
- **A privacy page**: what Kubo heard and did today, with a delete button.

## 10. Risks

| Risk | What would happen | What we do |
|---|---|---|
| Local voices are slow or robotic on this CPU | it does not feel smooth | measure first (V0); online voice with a local fallback |
| Hinglish is misheard | wrong actions | test with your recordings; rules that cancel ("ruko"); confirm risky actions |
| Desktop apps change their layout | an automation breaks | use the highest rung of the ladder; a short list of supported apps; tests with fakes |
| WhatsApp's terms | a banned number | official app and links only; no bulk, no unofficial libraries |
| An always-on mic | privacy, battery | wake word on the laptop; hotkey first; visible listening; mute |
| Online services change or retire models | features stop | model names in settings; local fallbacks |
| Prompt injection from pages and messages | Kubo does what a stranger wrote | content is data; level 3 always asks you |
| Licences | some models are not free for commercial use | check each model before shipping; for example, the dataset behind Piper's Hindi voice pratham is CC BY-NC-SA 4.0 |

## 11. Decisions for you

1. **Voice**: private and offline by default, or the best-sounding online voice
   by default (with the other as an option)?
2. **Calling Kubo**: decided 30 November 2026: a key first (F2); "Hey Kubo"
   only once it passes F5's tests on your voice.
3. **Order**: decided 30 November 2026: start now, as the foundation in the
   phase PRDs, before phase 04.
4. **WhatsApp**: drafts only (you press Send), or Kubo presses Send after your
   "haan"?
5. **Auto-sort**: which categories may Kubo sort without asking (for example
   Screenshots and Photos)?
6. **Folders**: are the names in section 5 right? "Stories" is assumed to mean
   short vertical videos and photos like WhatsApp status or Instagram stories.

## Sources

Checked on 18 November 2026. Model names and services change, so check them
again when a phase starts.

- Kokoro: [Kokoro guide](https://soniqo.audio/guides/kokoro), [running Kokoro on a CPU](https://www.developersdigest.tech/blog/kokoro-local-tts-cpu-friendly)
- Piper's Hindi voices: [rohan](https://huggingface.co/pronoobie/piper-voices-hindi), [pratham and its licence](https://huggingface.co/dhammagift/pali-tts)
- Sarvam: [models](https://docs.sarvam.ai/api/getting-started/models), [text to speech](https://www.sarvam.ai/text-to-speech), [Bulbul v3](https://sarvam.ai/blogs/bulbul-v3), [Bulbul V4 Flash](https://www.analyticsinsight.net/artificial-intelligence/sarvam-ai-bulbul-v4-flash-real-time-voice-model-for-indian-languages)
- Gemini Live API: [tool use](https://ai.google.dev/gemini-api/docs/live-tools), [native-audio model on Vertex AI](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/models/gemini/2-5-flash-live-api), [audio model update](https://blog.google/products/gemini/gemini-audio-model-updates)
- Gemini Computer Use: [docs](https://ai.google.dev/gemini-api/docs/computer-use), [announcement](https://blog.google/technology/google-deepmind/gemini-computer-use-model/)
- WhatsApp links: [click-to-chat](https://setsmart.io/blog/whatsapp-click-to-chat), [opening the Windows app from a link (community answer)](https://kaweah.freedombox.rocks/kiwix/stackoverflow.com_en_all_2023-11/questions/63583084/open-whatsapp-windows-app-directly-from-python-program-using-url)
- This laptop (checked directly): Intel Core i5-10210U, 4 cores, 16 GB RAM,
  Intel UHD Graphics; WhatsApp Desktop 2.2642.101.0 with the `whatsapp:` link
  handler registered.
