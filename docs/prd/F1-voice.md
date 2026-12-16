# F1. Voice and ears

| | |
|---|---|
| Status | proposed, 30 November 2026 |
| Size | M (about a week of part-time work, plus your recordings) |
| Needs | F0 |
| Takes over | ASSISTANT.md V0 (voice bake-off), and the speech parts of V3 |
| Index | [All PRDs](README.md) |

## Summary

Kubo gets a voice that sounds like a person and ears that understand your
Hinglish. Both are chosen by measuring the candidates on this laptop, with your
own voice and your own ears, and both sit behind one voice service that the
app, the desktop orb (F2) and every later phase use.

## Why

- **The voice is whatever the browser has.** Kubo speaks through the browser's
  `speechSynthesis`, so the voice changes from browser to browser, many of them
  sound robotic, and the app's embedded preview pane has none at all.
- **The ears need Chrome and Google.** Listening uses Chrome's recogniser: it
  works in Google Chrome only, sends the audio to Google, and stops when the tab
  closes. F2's "talk from any app" cannot be built on it.
- **Nobody has measured Hinglish.** How well each engine hears "DBMS ke notes
  kholo" or "BCS403 ka assignment kab due hai" on this laptop's mic is unknown.
- **Kubo reads like a machine.** Dates, course codes and file names are spoken
  as written: "Sat, Dec 5, 2026", "BCS403", "Module3_final(2).pdf".

## Goals

1. A voice you rate at least 4 out of 5 for sounding natural, in English and in
   Hinglish.
2. Ears that understand at least 90% of your real commands, subject names
   included.
3. Fast: the first sound of an answer within 500 ms of its text; a short command
   turned into text within 1 s of your last word.
4. Private when you want it: a complete voice and ears that run on the laptop,
   offline.
5. One voice service for everything that speaks or listens.

## Not in this phase

The hotkey and the orb (F2), "Hey Kubo" (F5), and what Kubo says (F3; this
phase changes how it sounds, not the words).

## Stories

- You open **Settings → Voice lab** in Chrome and record 40 of your everyday
  commands, typing under each what you meant. The recordings stay on the laptop.
- You press "Compare voices": six voices say the same five lines, among them
  "Haan, ho gaya! DBMS ke notes khol diye." and "Your DBMS assignment is due on
  Saturday, the 5th of December." You rate each from 1 to 5.
- The lab shows a table for each engine: words right, commands understood, time
  to text, time to first sound, CPU, and your ratings. You pick the defaults it
  suggests, or others.
- From then on every reply in the app is spoken in the chosen voice. With the
  internet off, Kubo still hears and speaks with the laptop's own engines.

## Requirements

**F1.1 (P0) The voice lab.** A page in Settings to record commands with the
laptop's mic, label them, play them back, hear every candidate voice say the
same lines, rate each from 1 to 5, and see the measurements. "Delete all
recordings" removes every clip.

**F1.2 (P0) Your test set.** About 40 commands in Hinglish and English: short and
long, quiet room and noisy room, with subject names, course codes and app names.
Each has the words you said and what you meant. It stays in `DATA_DIR`, never
in the repository and never online.

**F1.3 (P0) Ears behind one interface.** Speech-to-text engines that all take
audio and return text with timings and a confidence:
- faster-whisper on the CPU (tiny, base and small, 8-bit), on the laptop;
- Chrome's recogniser (today's), in Chrome;
- one online engine, for comparison: Sarvam's Saaras (built for Indian
  languages) or a hosted Whisper (Groq offers one, and the app already supports
  Groq keys). Availability and terms are checked when the phase starts.

**F1.4 (P0) Your vocabulary.** The recogniser is given your subjects, codes,
aliases and Kubo's command words as hints, and names it gets nearly right are
matched afterwards with the same typo tolerance the chat already uses for
service names (`intents.fuzzy_service`).

**F1.5 (P0) Knowing when you stopped.** Silero VAD on the laptop notices the end
of speech 300 to 500 ms after you stop, and is tuned on your noisy recordings
so a fan or a hostel corridor does not keep it listening.

**F1.6 (P0) A mouth behind one interface.** Text-to-speech engines that all take
text and stream audio: the browser's voices (today's); Kokoro (English and
Hindi voices) and Piper on the laptop; and one or two online voices that sound
natural in Indian English and Hinglish (Sarvam's Bulbul, Gemini's speech
generation), with terms and free limits checked when the phase starts.

Also in the bake-off, at the student's suggestion (1 December 2026): Resemble
AI's **Chatterbox** (MIT). It is expressive (an "exaggeration" control that
could follow Kubo's moods; `[laugh]` and `[chuckle]` tags in its Turbo and Nano
models) and its Multilingual V3 speaks Hindi, with a Hindi-only finetune too.
Against it, from its README: it has been retired and unmaintained since August
2026; it is tested on Python 3.11 with pinned PyTorch, so it would run as its
own process, not inside the backend; Hindi needs the 500M multilingual model,
likely slower than real time on this laptop's four cores (Nano, 110M, is the
CPU model but English only: "3x realtime on 8 CPU cores"); it takes one
language per sentence, so Hinglish may sound off; and its voice comes from a
~10-second reference clip, which must be a voice we have the right to use. It
is measured like the others: by ear, and by time to first sound on this laptop.

**F1.7 (P0) Speaking like a person.** A text normaliser runs before every voice:

| Written | Spoken |
|---|---|
| Sat, Dec 5, 2026 | Saturday, the 5th of December |
| due in 5 days, 23:59 | due in five days, by the end of the day |
| BCS403, DBMS | B C S four zero three, D B M S |
| Module3_final(2).pdf | Module 3 final |
| 2/3 done | two of three done |
| Haan, ho gaya! (Hinglish in Latin letters) | said as Hindi, by a voice that can: transliterated to Devanagari for a Hindi voice, or sent as is to a voice that handles code-mixing |

Plus a pronunciation list you can edit (for example "Kubo" and your
professors' names).

**F1.8 (P0) Streaming and stopping.** Kubo starts speaking the first sentence
while the rest is still being prepared, and stops within 150 ms when you press
stop (F2 adds stopping when you talk).

**F1.9 (P0) One voice service.** In the backend: `/api/voice/speak` streams the
audio, `/api/voice/transcribe` takes a clip and returns text. Models load once
and stay warm. The web app uses it whenever the chosen voice is not the
browser's own; F2's desktop runtime uses the same code.

**F1.10 (P0) Downloads with consent.** A model downloads only after Kubo shows
its name, size and source and you agree. Downloads resume after a drop, are
checked against a hash, live in `DATA_DIR/models`, and can be removed in
Settings.

**F1.11 (P1) Voice settings.** "On this laptop" or "Best quality (online)"; the
voice, speed and language; "Test voice" and "Test mic". Replaces today's
browser-only voice settings, keeping them when the browser voice is chosen.

**F1.12 (P1) Fits the laptop.** At first use Kubo measures the laptop and picks
the largest models that still meet the speed targets (for example Whisper base
instead of small on a slow CPU).

**F1.13 (P2) Tone.** A brighter "Ho gaya!" after success and a calmer voice for
problems, where the chosen engine supports it.

## Quality bar for this phase

| Measure | Target, on the reference laptop |
|---|---|
| Your rating of the default voice, English and Hinglish | at least 4 of 5 |
| Commands understood (right intent) on your test set | at least 90% |
| Last word to final text, 3-second command | under 1 s (median) |
| Reply text to first sound, laptop voice | under 500 ms |
| Stop to silence | under 150 ms |
| Memory for the loaded voice and ears | under 1.5 GB |
| The app while Kubo speaks | no stutter: no browser task over 100 ms |

## How it will be built

- The engine options and their trade-offs are in ASSISTANT.md sections 4.2
  (where speech is processed), 4.6 (Hinglish) and 4.7 (speed).
- A `contextos/voice/` package: `stt.py`, `tts.py`, `vad.py` and `normalise.py`,
  each engine a small class behind one interface, imported lazily. A new
  `voice` extra in `pyproject.toml` holds the heavy dependencies, as the rules
  require.
- The lab records in Chrome (`MediaRecorder`) and uploads clips to the backend.
  A bake-off script runs every engine on the test set and writes the results
  table.

## Done when

- [ ] The results table is in ASSISTANT.md (completing V0), with every engine's
      numbers and your ratings.
- [ ] The default ears and voice are chosen from it and recorded in CLAUDE.md.
- [ ] Every reply in the app is spoken in the chosen voice and meets the
      first-sound target.
- [ ] At least 90% of your test commands are understood by the default ears.
- [ ] With the internet off, Kubo still hears and speaks.
- [ ] The normaliser has unit tests for dates, times, codes, file names and
      Hinglish.
- [ ] Every model's licence allows how it is used. For example, the dataset
      behind Piper's Hindi voice pratham is CC BY-NC-SA 4.0, so it is not
      shipped.

## Risks

| Risk | What we do |
|---|---|
| Hindi and Hinglish voices on the laptop sound weak | an online voice for Hinglish, with the laptop's voice as the offline fallback |
| Whisper small is too slow on this CPU | Whisper base with your vocabulary and fuzzy matching; an online engine as an option |
| Noisy rooms | VAD tuned on your noisy recordings; push-to-talk in F2 limits the problem |
| Online services change models or prices | names and keys in Settings; the laptop's engines always work |
| Big downloads on slow internet | only on consent, resumable, the smallest model that meets the targets |

## Open questions

1. May an online voice be the default when it sounds clearly better, with the
   laptop's voice as the fallback?
2. Which online service is worth a key, given cost and free limits?
3. Kubo's voice: keep Khushi's female Indian-English voice, or give Kubo a new
   one (KUBO.md section 12)?
