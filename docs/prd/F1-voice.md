# F1. Voice and ears

| | |
|---|---|
| Status | built 16 December 2026: the lab, the engines and the voice service. The voice is chosen by ear (Piper Alba, Kokoro Alpha for Hinglish); the ears wait for your recordings. Parked on 22 December 2026, see the end of the findings |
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

## How it is built

- The engine options and their trade-offs are in ASSISTANT.md sections 4.2
  (where speech is processed), 4.6 (Hinglish) and 4.7 (speed).
- `backend/src/contextos/voice/`: `normalise.py` (F1.7), `tts.py` and `stt.py`
  (each engine a small class behind one interface, imported lazily), `vad.py`
  (F1.5), `hints.py` (F1.4), `catalog.py` and `downloads.py` (F1.10),
  `service.py` (F1.9), `prefs.py` and `lab.py` (F1.1, F1.2). The `voice` extra
  in `pyproject.toml` holds the engines. `fake.py` holds a test voice and test
  ears for the tests and the end-to-end server.
- `api/voice.py`: `/api/voice` (what there is and what is chosen),
  `/voice/prefs`, `/voice/speak` (16-bit PCM at 24 kHz, streamed sentence by
  sentence), `/voice/say-text` (the normalised words, for the browser's own
  voice), `/voice/transcribe` (one WAV), the WebSocket `/voice/listen` (the
  mic as it comes; the server notices where each utterance ends), the models
  (download needs `{"agree": true}`) and the lab (clips, ratings, the bake-off
  run, the Markdown report).
- The app records with an AudioWorklet at 16 kHz and sends WAV, not
  `MediaRecorder`: MediaRecorder gives compressed WebM, which the server could
  only read with ffmpeg. Chrome's recogniser runs during each recording, so its
  text and its time from your last word are measured on the same clips.
- The bake-off runs in the backend, not a script: the lab's Run button, with
  progress and Stop. Model loading is not timed (each engine warms up first).
  CPU is the backend's processor time over wall time, over all cores.
- "Commands understood" counts a clip when its words are at least 80% right
  (against what you said, or what you meant, for ears that translate), every
  name from your vocabulary in it was heard, and the chat's rules find the same
  command in it as in what you said.

## Done when

- [ ] The results table is in ASSISTANT.md (completing V0), with every engine's
      numbers and your ratings.
- [ ] The default ears and voice are chosen from it and recorded in CLAUDE.md.
- [ ] Every reply in the app is spoken in the chosen voice and meets the
      first-sound target.
- [ ] At least 90% of your test commands are understood by the default ears.
- [ ] With the internet off, Kubo still hears and speaks.
- [x] The normaliser has unit tests for dates, times, codes, file names and
      Hinglish (`tests/test_voice_normalise.py`, 98 tests).
- [ ] Every model's licence allows how it is used. Each model shows its licence
      before it downloads (`voice/catalog.py`). Piper's Hindi voice pratham is
      not offered; priyamvada (CC BY-NC-SA 4.0) is offered for personal use and
      must not be shipped. Still to do: the installer (F7) follows the GPL for
      Piper and espeak-ng, or leaves them out.

## Findings, 16 December 2026

Checked when the phase started, as F1.3 and F1.6 ask:

| Engine | Version, licence | Notes |
|---|---|---|
| faster-whisper | 1.2.1, MIT | Whisper weights MIT. Ships Silero VAD v6 as ONNX, which `vad.py` uses, so the VAD needs no extra download. |
| Piper (piper-tts) | 1.9.2, GPL-3.0-or-later | Imported as `piper_tts` (`piper` is the old name). Fine to install and use; an installer that bundles it must follow the GPL. Voices: alba and cori CC BY 4.0, rohan the IndicTTS licence, priyamvada and pratham CC BY-NC-SA 4.0 (personal use only). |
| Kokoro (kokoro-onnx) | 0.6.1, MIT; weights Apache-2.0 | Needs phonemizer and espeak-ng (GPL-3.0) and Python below 3.14. Hindi voices hf_alpha, hf_beta, hm_omega, hm_psi. |
| Groq speech-to-text | whisper-large-v3-turbo | Bills at least 10 s of audio per request. Limits shown in Groq's docs: 10 requests a minute, 100 a day, 1,800 audio seconds an hour, 7,200 a day; these may not be the free plan's, so check the account's limits page. The prompt takes up to 224 tokens. |
| Gemini speech generation | gemini-3.8-flash-tts (and -lite) | Through the Interactions API. The free tier exists, and Google may use what it is sent to improve its products: Settings says so. |
| Sarvam | Bulbul v3 (voices), Saaras v4 (ears) | Rs 100 of free credit. Bulbul wants Hindi words in Devanagari, which the normaliser writes. Saaras has a code-mixed mode and takes up to 50 key terms. |
| Chatterbox | MIT, retired August 2026 | Not built yet: it needs its own Python 3.11 process with PyTorch (see F1.6). Added to the lab if the others sound weak in Hinglish. |

### First run on this laptop, 16 December 2026

The `voice` extra installed, and Whisper base and Kokoro small downloaded
through the lab. They ran on this laptop: 8 logical cores, no GPU, ONNX Runtime
1.31.1, CTranslate2 4.9.3. The speech came from Kokoro, not from a student. So
these are the engines' speeds, not the bake-off: that still needs your
recordings and your ears.

| What | Measured | Target |
|---|---|---|
| Kokoro small: work per second of speech | 5.4 to 8.2 s, with 4 cores busy | well under 1 s |
| Kokoro small: reply text to first sound | 8.8 to 24 s (it makes one sentence at a time) | under 500 ms |
| Whisper base: one 2 to 4 s command | 0.97 to 1.18 s, median 1.08 s | under 1 s from the last word, with the VAD's wait |
| Silero: end of speech noticed | 416 ms after the last word (400 ms of silence asked for) | |
| Through the app: `/voice/speak` with Kokoro small, one short command | 14 to 27 s to first sound, median 19 s | under 500 ms |
| Through the app: `/voice/transcribe` with Whisper base and the full vocabulary prompt | 1.2 to 2.6 s, median 1.4 s; 5 of 6 commands word-perfect ("as done" heard as "is done") | |
| Through the app: `/voice/listen`, sent like a mic, 100 ms at a time | the text 1.1 to 1.8 s after the last word, median 1.4 s; the same words | under 1 s |
| Memory with both loaded | 555 MB | under 1.5 GB |
| Loading | Kokoro 2.3 s, Whisper 1.0 s | |

- **Kokoro small is far too slow here.** ONNX Runtime's profile puts 94% of
  its time in `ConvInteger`, the int8 layers that make the file small, and
  ONNX Runtime runs those slowly on this CPU. The full-size model has no such
  layers, so it is the one to measure next (354 MB). The catalogue no longer
  calls the small model the faster one, and Kubo already uses the full one when
  both are downloaded.
- **Whisper base is just over the 1 s target.** Nearly all of its time is the
  encoder, which always reads 30 s of audio, so a 2 s command costs about as
  much as an 8 s one. Four threads beat eight (1.06 s against 1.17 s). With the
  VAD's 400 ms wait, the last word to text is about 1.4 s through the app. The
  full vocabulary prompt (444 characters with the demo's subjects) costs about
  0.1 s: 1.25 s against 1.16 s with no prompt, median, on the same six clips.
  Whisper tiny, or a shorter wait tuned on your recordings, are the ways under
  1 s.
- **"due" was heard as "do"** ("What's do this week?", "Do in five days")
  until "due" went into Whisper's prompt. Kubo's command words now come first
  in the prompt, before your subjects, so a long subject list can't push them
  out (`hints.vocabulary`, tested).

### Second run, 17 December 2026: Kokoro full and Piper Alba

The same laptop: an Intel Core i5-10210U (4 cores, 8 threads) with 15.8 GB of
RAM, on mains power. Kokoro full and Piper Alba came through the lab, and
Kokoro small was timed again on the lab's five lines, so the three voices were
compared on the same day. Kokoro said the two Hinglish lines with its Hindi
voice Alpha; Piper Alba read them as written.

| What | Piper Alba | Kokoro full | Kokoro small |
|---|---|---|---|
| Work per second of speech | 0.06 to 0.07 s | 0.59 to 0.77 s | 5.7 to 6.6 s |
| Reply text to first sound, the lab's five lines | 68 to 293 ms, median 153 ms | 0.8 to 2.7 s, median 1.9 s | 8.3 to 25 s, median 16 s |
| Through the app: `/voice/speak`, one short command, model loaded | 140 to 260 ms | 0.9 to 1.9 s | 14 to 27 s (16 December) |
| Loading the model | 2.6 s | 2.0 s | 2.3 s |
| RAM it adds | 129 MB | about 420 MB | |

Whisper base heard the six commands through the app, said once by each voice:

| What | Measured | Target |
|---|---|---|
| `/voice/transcribe` | 0.88 to 0.97 s; 5 of 6 word-perfect in each voice ("Remind me" heard as "Reminds we" in Piper's, "as done" as "is done" in Kokoro's) | |
| `/voice/listen`, sent like a mic | the text 0.98 to 1.2 s after the last word, median 1.1 s | under 1 s |

- **Piper Alba is the only laptop voice here that meets the 500 ms target**,
  on every line: it makes speech about fifteen times faster than it plays. It
  reads Hinglish as written, in a Scottish English voice; how that sounds is
  for your ears in the lab. Piper Rohan, the Hindi voice, is not downloaded
  yet.
- **Kokoro full is nine times faster than Kokoro small.** It has no
  `ConvInteger`: ONNX Runtime's profile of one sentence is 3.1 s in all, 54% of
  it plain `Conv` (Kokoro small's was 36 s, 94% `ConvInteger`). It makes speech
  faster than it plays, so once it starts there are no gaps between sentences.
  But the first sentence is made whole before anything plays: 0.8 s even for
  "Good morning!", 2.7 s for a long one. Four threads are still the best
  (2.65 s against 2.99 s with eight).
- **The laptop itself ran faster today.** Whisper alone, on yesterday's six
  clips, took 0.92 s against 1.25 s (median, full prompt), so the ears were
  faster too: 1.1 s from the last word to text through the app, against
  1.4 s. It was on mains power today; yesterday's power source wasn't
  recorded. Expect 1.1 to 1.4 s until your recordings say otherwise.
- **Memory**: Whisper base, Piper Alba and Kokoro full all loaded take 760 MB
  of RAM (809 MB for the whole app server), under the 1.5 GB target. Windows
  commits about 2 GB to it, 1.4 GB of that when Whisper base loads, but most
  of it is never in RAM.
- **A voice's first reply waits for its model**: 3.1 to 3.5 s through the app.
  The app loads the chosen voice and ears when it starts and when they are
  chosen (`VoiceService.warm`), so only a voice tried without choosing it
  waits.
- **Your verdict, the same day, by ear:** Piper Alba's English sounds the
  most realistic. Alba reading Hinglish as written sounds poor, and Kokoro's
  Hindi voice says it very well. So choosing "On this laptop" now picks Piper
  Alba for English and a laptop Hindi voice for Hinglish, Kokoro Alpha first
  (`modeChoice` in `lib/kuboVoice.ts`; before, it picked the first ready voice,
  Kokoro Heart). Nothing in that mode goes online. The app loads the Hinglish
  voice ahead of time too, but a reply that starts in Hinglish still waits for
  Kokoro to make it: 1 to 2 s here. Piper's own Hindi voices (Rohan, Priyamvada)
  were not tried.

### Third run, 20 December 2026: spoken commands in Hinglish

Trying F2's phrases aloud showed that Hinglish commands mostly failed. Kubo's
laptop voices said 45 commands: 28 in Hinglish (Kokoro's Alpha and Beta, at two
speeds) and 17 in English (Piper Alba and Kokoro's Emma), 146 recordings in all.
Each went through Whisper base, the chat's rules and the action, with the AI off
and opening things replaced by a list, for a student with 8 subjects. "Right"
means Kubo did exactly what was asked. No person's voice is in it: the numbers
compare before and after, they don't say how well Kubo hears you.

| Recordings done right | Before | Now |
|---|---|---|
| Hinglish | 14 of 112 | 79 of 112 |
| of these, phrases never looked at while fixing | 3 of 28 | 15 of 28 |
| English | 22 of 34 | 28 of 34 |
| Questions added as new tasks | 3 | 0 |
| With 25 subjects, 17 of them from an older semester | | Hinglish 70 of 112, English 24 of 34 |

Four of the recordings under "Now" come from three spellings added after the run
("kaulo", "kalkya", a closing "ha"), checked by replaying the texts the ears had
written. The 15 of 28 is from before that.

- **The hint to Whisper was the main cause.** It was a list of words, and after
  a list Whisper translated short Hinglish ("aaj kya due hai" became "Today,
  what's due") or wrote a command as a list ("DBMS, Knoz, kholo"). It now ends
  with four Hinglish commands to write like (`hints.EXAMPLES`), the best of five
  versions tried on the same recordings. It costs about 30 ms a command.
- **The order inside the hint matters.** With the commands first and the list
  last, Whisper wrote "Google Chrome, Google Chrome, ..." for a quiet room. The
  old list alone also made it write something, mostly that, for 14 of 60 made-up
  noises (coughs, claps, keys, fans, hums, breaths). With the commands last it
  wrote nothing for any of the 60. Silero VAD stops all 60 before they reach the
  ears anyway.
- **Long subject names pushed the apps out of the hint**, and "calculator kholo"
  was heard as "Kalki leitha kholo". The order is now: command words, the codes
  and aliases of the newest semester's 8 subjects, services and apps, older
  subjects, and full names last.
- **Kubo's Hinglish voice said "en" and "hi" around every English word.**
  espeak-ng marks where the language changes, "(en)...(hi)". Piper drops those
  marks; Kokoro read them out, in the lab's samples too. `KokoroEngine` now
  removes them. Both voices also said "VS Code" as "versus Code"; fixed.
- **What is left** is mostly Whisper base itself: singers' names ("Arijit Singh"
  as "Aaj jit sing"), "due Monday" run together, short words in Hinglish. Some of
  it is the test voices: Kokoro says "lofi" as "loh-fee", and "kholo" in a
  two-word command the English way. The target is 90% of your own commands (Done
  when), so your recordings in the lab decide: Whisper base, Whisper small, or
  online ears. Learning your voice is F5.5.

### 22 December 2026: more natural, then parked

You found Kubo's voice unnatural in both languages. What changed that day:

- **One voice for a whole reply.** A Hinglish answer with an English title in it
  used to switch voices in the middle. If a reply starts in Hinglish, or most of
  it is, the Hinglish voice now says all of it (`service._is_hinglish_reply`).
- **Hindi words with Hindi sounds.** A Hindi voice reads Latin letters as
  English. Every form of about 100 common verbs is now written in Devanagari for
  it, with many more everyday words, and a word spelt as only Hindi is ("jhanjhat")
  is written out letter by letter (`voice/hindi.py`, `normalise.py`).
- **No long gaps.** A slow voice (Kokoro) gets a long sentence in pieces cut at its
  commas, so a pause falls where a person would make one (`split_phrases`).
- **Things said lately are kept** in memory (30 MB, about ten minutes of speech), so
  a repeated sentence starts at once.
- **Its own name** is "Koobo", not "Cue-bow", in every voice.
- **One step to set it all up**: `POST /api/voice/setup` with `{"agree": true}`
  downloads Alba, Kokoro full and Whisper base, and switches to them when the last
  one arrives.

Parked the same day, at your wish: Kubo's main job comes first. What is left:

- [ ] a card in Settings for the one-step set-up (the server's side is ready);
- [ ] your recordings in the voice lab, to choose the ears;
- [ ] a quicker or better Hindi voice than Kokoro's, if one appears;
- [ ] tests of their own for `voice/hindi.py`.

## Risks

| Risk | What we do |
|---|---|
| Hindi and Hinglish voices on the laptop sound weak | an online voice for Hinglish, with the laptop's voice as the offline fallback |
| Kokoro starts 0.8 to 2.7 s after the text on this 4-core laptop | Piper Alba says the English (under 300 ms); only Hinglish sentences wait for Kokoro |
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
