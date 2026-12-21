# F2. Talk from anywhere

| | |
|---|---|
| Status | built 17 December 2026 (branch f2-anywhere): the desktop app, the orb and the talk pipeline. Waiting: the laptop voice and ears downloaded for the orb, and your try in real apps |
| Size | L (several weeks of part-time work) |
| Needs | F1 |
| Takes over | ASSISTANT.md V3 (without the wake word, which moves to F5), PLAN.md 04b item 1 (start on login), PLAN.md 09's tray icon |
| Index | [All PRDs](README.md) |

## Summary

Kubo lives in the background. In any app, hold one key, talk, and let go: Kubo
listens, does it and answers aloud, while a small orb with the pixel Kubo shows
what it is doing. You never open the app or a browser tab to use it.

## Why

- Kubo exists only inside a browser tab: close the tab and Kubo is gone.
- The mic button works only in Chrome, only while the app is open and in
  front.
- There is no global key, nothing that starts with Windows, and nothing that can
  show Kubo on top of another app.

## Goals

1. Kubo is one key away in every app, from the moment the laptop starts.
2. You always know what Kubo is doing: listening, thinking, speaking, done,
   failed, or waiting for you.
3. Talking interrupts Kubo at once, like talking to a person.
4. The orb and the app are one conversation.
5. It never gets in the way: no stolen focus, no typing into your app, no noise
   when you are presenting.

## Not in this phase

"Hey Kubo" (F5), multi-step work (F4), controlling other apps beyond today's
actions (F6).

## Stories

- In VS Code you hold Right Ctrl. Within a fifth of a second the orb appears in
  the corner: the pixel Kubo listening, your words appearing as you speak.
  "YouTube pe lofi chalao." You let go. The orb shows Kubo thinking, then a tick;
  Kubo says "Chal raha hai" and the orb fades.
- Kubo is reading out your deadlines; you hold the key and say "bas, ruko".
  Kubo stops mid-word and listens.
- "Kal kya due hai?" The orb shows a small card with the two tasks and an Open
  button, while Kubo says the short version.
- The laptop restarts. Kubo is in the tray, ready, and nothing was opened by
  hand.
- In a lecture, you cannot talk: a second key opens a one-line box in the middle
  of the screen, and you type "DBMS notes kholo".
- Tray → "Mic off": the orb shows a crossed-out mic until you turn it back on.

## Requirements

**F2.1 (P0) Always running.** A background runtime that starts with Windows
(per user, no admin rights), with a tray icon: Open Kubo, Mic on or off, Pause,
Settings, Quit. A supervisor restarts the backend within 2 s if it dies. Only
one copy ever runs.

**F2.2 (P0) Push to talk from any app.** Hold the key to talk and let go to send;
or, as a setting, tap once and Kubo stops at silence. The default is Right Ctrl,
changeable in Settings, with a warning if another app already uses the chosen
key. Kubo never takes the focus from your app and never types into it.

**F2.3 (P0) The orb.** A small window that stays on top, near the bottom right
by default, draggable, and remembered where you left it. The pixel Kubo shows
each state: listening (with your words live), thinking, speaking, done, failed,
and needs you. Clicking it opens the chat window, Esc cancels, and it fades a
moment after the work is done. It never covers the taskbar, follows reduced
motion, and can be read by a screen reader.

**F2.4 (P0) The listening pipeline.** In the backend: the mic, then F1's end of
speech detection and ears, then the chat brain (rules first, then the AI), the
actions, and F1's voice. Your words stream to the orb over a WebSocket while you
speak.

**F2.5 (P0) Barge-in.** Pressing the key or starting to talk stops Kubo's voice
within 150 ms, and the new turn begins.

**F2.6 (P0) One conversation.** The orb and the app share the chat history and
its context, so "open it" after a spoken search works in the app too, and the
other way round.

**F2.7 (P0) Small answers in the orb.** A reply's task or file cards show as one
compact card in the orb, with Open. A long answer is spoken briefly ("Maine chat
mein daal diya") and opens in the chat window when clicked.

**F2.8 (P0) Trust.** The mic is open only while the key is held or a turn is
listening, and the orb always shows it. "Mic off" in the tray. No audio is kept,
except in the voice lab with your consent. At start, Kubo checks Windows'
microphone privacy setting and explains the fix if desktop apps are blocked.

**F2.9 (P0) Survives real life.** Sleep and resume; the mic unplugged and plugged
back; a Bluetooth headset connecting; no internet (rules commands still work);
the backend restarting mid-turn (the orb says so, and the next turn works).

**F2.10 (P1) Quick type.** A second key opens a one-line command box in the
middle of the screen; Enter sends, Esc closes.

**F2.11 (P1) Quiet when it should be.** No spoken reminders during Windows' Do
not disturb, while presenting, or in a full-screen game or video. The key still
works.

**F2.12 (P1) Linux.** The same on X11. On Wayland, global keys go through the
desktop's own shortcut settings; this is documented, not hidden.

**F2.13 (P0) The shell, decided.** Tauri 2 (recommended in ASSISTANT.md section
4.1) runs the existing React interface for the orb and the app window, with the
Python backend as a sidecar; or a Python-only shell. Either way it must give: a
tray icon, a global key with press and release, a transparent window on top,
start on login, and a single instance.

## Quality bar for this phase

| Measure | Target, on the reference laptop |
|---|---|
| Key down to the orb listening | under 200 ms |
| Every stage in ASSISTANT.md section 4.7 | met, measured and logged per turn (F0's event log) |
| Talking to Kubo's voice stopping | under 150 ms |
| Idle CPU | under 1% |
| Idle memory, voice and ears warm | under 2 GB |
| 8-hour soak test | no crash, memory growth under 50 MB |
| 500 turns in a row from recorded audio | no failure |

## How it will be built

- The design is ASSISTANT.md section 4.1 (the desktop app) and phase V3; the
  orb reuses `PixelKubo` and the v2 look ([DESIGN.md](../DESIGN.md)).
- Holding a single key such as Right Ctrl needs a low-level keyboard hook
  (`SetWindowsHookEx` on Windows); a key combination can use the shell's
  standard global-shortcut API. The choice follows decision 3 in the index.
- A test harness feeds recorded audio through the whole pipeline. Tests never
  open the real mic or press real keys.

## Done when

- [ ] In Chrome, VS Code, File Explorer, a PDF viewer and a full-screen video,
      holding the key and saying "YouTube pe lofi chalao", "aaj kya due hai" and
      "calculator kholo" works, within the speed targets.
- [ ] After a restart, Kubo is ready without opening anything.
- [x] Barge-in, sleep and resume, mic unplugging and no internet each have a
      test or a scripted check, and pass (`backend/tests/test_talk.py`).
- [x] The soak test and the 500-turn test pass. The 500 turns pass, and on 18
      December the app and the server ran 8 hours awake together: memory stayed
      flat and every turn Kubo handled worked. The soak counted one failed turn,
      at 02:37: you held Space on the laptop, and Kubo was busy with your turn
      when the soak's came (the soak row below). The soak now waits such turns out.
- [x] The recorded-audio tests run in CI: `test_talk.py`, 500 turns included,
      with the backend, and `e2e/orb.spec.ts` with Chrome's fake mic.

## Measured on this laptop

On the i5-10210U, 17 December 2026, with the test voice and ears (no models)
unless the row says otherwise. `scripts/talk_turns.py` and `scripts/soak.py`
make these numbers; the end-to-end test checks the first one on a real page.

| Measure | Target | Measured |
|---|---|---|
| Key held long enough, until the orb listens | under 200 ms | 3 ms median, 9 ms p95, 11 ms worst over the server's socket (500 turns); `e2e/orb.spec.ts` asserts under 200 ms with the orb's page in Chrome |
| Every stage logged per turn | all | `key`, `phrase`, `release`, `listen`, `ears`, the chat's (`rules`, `act`, `ai`), `voice`, `barge_in` |
| Talking over Kubo, until its voice stops | under 150 ms | 99 ms median, 113 ms p95, 115 ms worst (100 answers talked over) |
| Key let go, until the answer is ready | | 253 ms median, 313 ms p95 (200 ms of it is the tail kept for the last syllable) |
| Idle CPU | under 1% | 0.38% of the laptop for the app and its WebView2, 0.06% for the server; 0.48% for both together with the laptop voice and ears warm |
| Idle memory, voice and ears warm | under 2 GB | 1.41 GB of RAM for both running together, with Piper Alba, Kokoro full and Whisper base warm: the server 879 MB, the app 528 MB (about 40 MB of it Kubo's own program, the rest WebView2). Windows counts 2.26 GB committed, most of it memory the server's engines reserve without using |
| The server stopping | the orb says so, the next turn works | the app and the orb were back 373 ms after the server answered again |
| With the laptop voice and ears | | 20 of 20 turns from a spoken "Open Spotify" (made by Piper Alba): the answer ready 1.16 s median after letting go, 1.34 s worst (Whisper base hears it in about 1 s); talking over Kubo 114 ms median, 120 ms worst |
| 500 turns from recorded audio | no failure | 500 of 500, every fifth talked over (the first run failed 2 in 500: the bug below) |
| 8-hour soak | no crash, memory growth under 50 MB | the server: 8 hours on the clock (04:03 to 12:03 on 17 December), but the laptop slept for 102 minutes of them, four times between 09:03 and 11:02, so about 6 h 20 min of turns: 764, every fifth talked over, none failed, 396 to 398 MB, rising 0.3 MB an hour, and no failed turn after waking. Not yet a full 8 hours awake: `soak.py` now keeps Windows awake while it runs. The app, through its own orb with a fake mic and no sound, after the fix below: 180 turns in an hour (one every 20 s), none failed, 206 to 208 MB, rising 4 MB an hour (33 MB in 8 hours at that rate; 64 MB an hour before the fix). The app and the server together, 18 December, 02:31 to 10:31, awake throughout (samples never more than 96 s apart): 960 turns, one every 30 s, through the app's own orb with a fake mic and no sound. The server went from 397 to 400 MB (rising 0.4 MB an hour), the app from 205 to 217 MB (rising 1.8 MB an hour, 15 MB in 8 hours at that rate). CPU was 0.10% of the laptop for the server and 0.45% for the app; the app's share rose to between 0.74 and 0.99% in the last 17 minutes, on battery after the charger went off at 10:12. The soak said FAILED for one turn, and the fault wasn't Kubo's. At 02:37:03 you held Space on the laptop for about 2.7 s, so the app started a turn of its own. The soak's turn came 0.65 s later, found Kubo busy and gave up after 10 s. The server logged 960 turns, all of them fine, yours included. `soak.py` now waits such turns out and lists them |

## Decided while building

- **Open question 1, the key:** hold Space for 2 seconds (your answer, 17
  December 2026), changeable in Settings; this replaces F2.2's Right Ctrl and
  decision 3 in the index. A shorter press still types its space, when the key
  comes up. Space with another key, or with a click, goes straight through in
  order, so fast typing, shortcuts and Figma's hold-Space-to-pan keep working,
  and Space with Ctrl, Alt, Shift or Win is never touched. In a full-screen game
  or video, or while presenting, Space belongs to that app; another talk key
  works there too.
- **Open question 2, speaking:** every answer is spoken in full, with its cards
  still in the orb (your answer). "Short ones only" is a setting.
- **Open question 3, the orb:** bottom right, above the taskbar, draggable and
  remembered where you leave it (your answer).
- **F2.13, the shell:** Tauri 2 (your answer); the one-time Rust and C++ build
  tools setup is in [ARCHITECTURE.md](../ARCHITECTURE.md) section 13. The
  backend is not bundled as a sidecar: the app starts the existing `contextos
  serve` from the backend's `.venv`, restarts it when it dies, or uses one that
  is already running.
- **The mic and the voice live in the orb's page** (WebView2), not in Python or
  Rust: the browser engine cancels Kubo's own echo (so talking over it works),
  follows Windows' default microphone when a headset connects, and runs the
  app's own audio code.
- **Talking over Kubo** counts after three 32 ms frames of sure speech, once its
  voice has played 400 ms (its echo settling); holding the key for 300 ms
  interrupts it too, and Esc stops it.
- **Quick type** opens with Ctrl+Alt+K by default.
- **F2.11, quiet:** Kubo has no spoken reminders yet: reminders are desktop
  notifications, which Windows' Do not disturb already holds back. The app
  knows when the laptop is full-screen or presenting and keeps Space out of the
  way there; spoken reminders, when they come, must check the same.
- **F2.12, Linux:** Ctrl+Alt+Space on X11, held while talking. Wayland's limits
  are written down in ARCHITECTURE.md section 13. CI builds and lints the Linux
  code; it has not been tried on a Linux desktop.
- **Found by the 500 turns:** the event log trims itself at every 200th event,
  and that left the saved event unreadable, so one orb turn in 200 failed.
  `events.record` now keeps the event readable, with a test.
- **Found by the app's soak:** the orb grew by 0.35 MB a turn (64 MB an hour at
  a turn every 20 s). Each turn's recording made its own audio context, and
  WebView2 never frees a context that has had an AudioWorklet node, even after
  closing it. Recording now keeps one context for the page's life and reuses its
  nodes; only the mic's source node is new each time (`lib/audio.ts`, with
  tests). The orb's page then grew 1 to 4 MB per 100 turns instead of 32 to 36.
  The soak's verdict also judges a short run by where its memory is heading, so a
  steady climb no longer passes an hour-long run.
- **Found by the app's 8-hour soak:** the soak's pretend shell started each turn
  without looking at what Kubo was doing. The app's own key stays live during a
  soak, and Kubo ignores a new key press while it is busy with a turn, so a turn
  started on the laptop made the soak's next turn fail. The soak now waits for
  Kubo to be idle before each turn, and lists the turns it didn't start without
  counting them.
- **Found by trying the "Done when" phrases (20 December 2026):** none of the
  three worked by voice. The chat's rules knew no Hinglish, so without the AI
  they were not understood, and a question with "due" in it was saved as a new
  task ("which assignment is due tomorrow?" became one called "Which
  assignment"), in English too, since before F2. The rules now know these
  commands in Hinglish (open, play, what's due; the other verbs are F6), and a
  question never adds a task. The laptop's ears needed a better hint, and Kubo's
  Hinglish voice had a fault of its own: both are in
  [F1's third run](F1-voice.md#third-run-20-december-2026-spoken-commands-in-hinglish).
  Said by Kubo's own laptop voices and heard by Whisper base, "aaj kya due hai"
  and "calculator kholo" now work 4 times of 4 and "YouTube pe lofi chalao" 2 of
  4 (Kokoro says "lofi" as "loh-fee"). The first line of "Done when" stays open
  until you have tried it yourself.

## Risks

| Risk | What we do |
|---|---|
| Keys pressed while an administrator window is in front may not reach Kubo (Windows' integrity levels) | test it; say so in Settings; the tray and quick type still work |
| Antivirus software distrusts keyboard hooks | prefer the standard shortcut API where it is enough; signed builds in F7 |
| Building Tauri needs the Rust toolchain and Microsoft's C++ build tools | a one-time setup, documented; CI builds the shell |
| The orb distracts | small, fades when done, position remembered, can be hidden |
| Laptops without Right Ctrl (some new ones have a Copilot key instead) | the key is a setting; first run asks you to press the key you want |

## Open questions

1. Hold Right Ctrl, or another key? Plain Space cannot work in every app,
   because it types spaces.
2. Should Kubo speak every answer from the orb, or only short ones and show the
   rest?
3. Where should the orb sit by default: bottom right, or top centre?
