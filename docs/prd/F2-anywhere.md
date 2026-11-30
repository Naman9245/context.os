# F2. Talk from anywhere

| | |
|---|---|
| Status | proposed, 30 November 2026 |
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
- [ ] Barge-in, sleep and resume, mic unplugging and no internet each have a
      test or a scripted check, and pass.
- [ ] The soak test and the 500-turn test pass.
- [ ] The recorded-audio tests run in CI.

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
