# F5. Learning loop: Kubo gets better with use

| | |
|---|---|
| Status | proposed, 30 November 2026. The first part, a sorter that learns, was built early on 22 December 2026 (see "Built early") |
| Size | M to L (two to four weeks of part-time work), after a few weeks of real use |
| Needs | F2 and F4, and the data F0's event log has gathered |
| Takes over | ASSISTANT.md V3's "Hey Kubo" |
| Index | [All PRDs](README.md) |

## Summary

This is where Kubo gets trained. Every command, correction and thumbs up or down
becomes data on your laptop; every miss becomes a test; and two small neural
networks are trained to run on the laptop itself: a command model that handles
everyday Hinglish instantly and offline, and the "Hey Kubo" wake word. Kubo
learns your way of talking without sending your data away.

## Why

- Every everyday command that the rules miss goes to the online AI: slow (1 to
  3 s), spending a small daily quota, and impossible offline.
- Kubo cannot hear its name: calling it needs a key (F2).
- Mistakes are fixed by hand, one rule at a time; nothing collects them or makes
  sure they stay fixed.
- What is realistic, and what is not, is set out in the index (section 2): a
  model like Claude or Gemini cannot be trained here, but these small ones can.

## Built early, 22 December 2026: the sorter

The first thing Kubo learned is to put files where they belong. It is trained on
the laptop, from the student's own files, in seconds, with nothing sent away. How
it works is in [ARCHITECTURE.md section 8](../ARCHITECTURE.md#8-the-file-organiser).

- **What it learns from**: about 100 common courses that ship with Kubo; the
  student's syllabus (codes, names, semesters, words); the files already sorted;
  and every correction, which counts most.
- **How it is tested**: `learning.check` leaves out one file at a time and asks the
  others where it goes. The result is on the Organize page ("What Kubo has
  learned"). With words alone, no codes, names or folders, it got 34 of 37.
- **All clues together**: 81 of 81 study files right, against 6 of 84 for the rules
  before it, and one file for the AI instead of 74
  ([PLAN.md section 2](../PLAN.md#2-what-is-built) has the table and its limits).
- **What this phase takes from it**: learn on the laptop, show the reason, show
  the score, let a correction count at once, and keep the AI for what is left.
  F5.6's rule holds here too: `SORTER_VERSION` says which files an older sorter
  placed, so a better one looks at them again.

## Goals

1. Most everyday commands handled on the laptop in under 300 ms, with no AI
   request.
2. "Hey Kubo" works reliably for your voice, without false wake-ups.
3. Every miss you flag becomes a test that must keep passing.
4. Training is repeatable: the same data and settings give the same model, and
   a new model replaces the old one only if it scores better.
5. Your data stays yours: on the laptop, visible, deletable.

## Not in this phase

Training or fine-tuning a general chat model; using your data to train anyone
else's models; sending recordings anywhere without your explicit choice.

## Stories

- You say "lofi lagao" and Kubo plays it at once: the command model knew, so
  no AI request was spent.
- Kubo got one wrong. You tap thumbs down and type what you meant. Next week's
  training includes it, and a test now checks it.
- Settings → Learning shows: 1,240 commands kept, 61% handled by the command
  model, 12 open misses, the last training on 14 December with its scores, and
  buttons to retrain, roll back, or delete the data.
- "Hey Kubo" turned on after it passed its tests on your voice: the orb wakes
  when you say it, and not when a YouTube video says something similar.

## Requirements

**F5.1 (P0) The dataset.** Built from F0's event log, F0.8's feedback and the
voice lab's recordings: each example is the text (and audio where you
consented), the intent, its details (subject, app, query, date), and whether it
went right. Duplicates merged; your corrections win; everything stays on the
laptop; you choose what is included; export as JSONL.

**F5.2 (P0) Misses become tests.** One click turns a bad reply into a test case
(what you said, what should have happened). Your personal cases run on the
laptop. A public set without personal data (paraphrased and synthetic cases)
lives in the repository and runs in CI.

**F5.3 (P0) Kubo's command model.** A small neural network that reads a command
and returns the intent and its details, for the everyday commands the rules
know, in English, Hinglish and Hindi. Trained on: the rules' own patterns,
paraphrases written by the AI (thousands, generated once), and your real
commands. It runs between the rules and the AI: when it is confident, Kubo acts
at once; when not, the AI decides as today. Exported to ONNX, under 50 MB, under
30 ms per command on the CPU.

**F5.4 (P1) "Hey Kubo".** An openWakeWord model trained on synthetic speech
(many voices saying "Hey Kubo", mixed with noise) and your own recordings. It
runs on the laptop using under 5% of the CPU, and stays off by default until it
passes on your voice: at most one false wake in 8 hours of everyday sound, and
at least 9 of 10 real calls heard.

**F5.5 (P1) Better ears for you.** The recogniser's vocabulary hints (F1.4) are
built automatically from your subjects, contacts and apps. Fine-tuning Whisper
on your recordings is tried only if F1's measurements show a gap that hints
cannot close.

**F5.6 (P0) Repeatable training.** Training scripts in a new `ml/` folder, with
fixed seeds and pinned versions. Every model gets a card: the data it saw, the
date, its scores. A new model replaces the old one only if it scores better on
the test sets; the old one stays for rollback.

**F5.7 (P1) Where training runs.** The command model trains on the laptop's CPU
in minutes. The wake word and any Whisper fine-tuning need a graphics card, so
they run on a free cloud notebook (such as Google Colab), with synthetic data
plus only what you choose to upload.

**F5.8 (P2) Learn your habits.** Notice patterns ("lofi every night at 11",
"DBMS notes every Monday") and suggest a routine (F4.10). Never acts on a guess.

## Quality bar for this phase

| Measure | Target |
|---|---|
| Command model, right intent and details, on held-out real commands | at least 95% |
| Command model, per command on the CPU | under 30 ms |
| Everyday commands done without an AI request | at least half, up from today's rules-only share |
| End to end for a command-model command | under 300 ms after the text |
| "Hey Kubo" false wakes | at most 1 in 8 hours |
| "Hey Kubo" real calls heard | at least 90% |
| A new model that scores lower | never replaces the old one |

## How it will be built

- The command model: a small multilingual text encoder fine-tuned for intents
  and details (exact model chosen at the start of the phase by size, licence and
  speed), exported to ONNX and run with onnxruntime on the CPU.
- The wake word: openWakeWord's training notebook and its synthetic-speech
  method; the voices from F1 can say "Hey Kubo" in many ways.
- Data, cards and scores live in `DATA_DIR/ml`; scripts in `ml/` in the
  repository.

## Done when

- [ ] The dataset builds from the event log, with your corrections winning.
- [ ] The command model meets the quality bar and runs between the rules and the
      AI, with its share of commands shown in Settings.
- [ ] A miss flagged in the app becomes a test that runs.
- [ ] Retrain and roll back work from Settings.
- [ ] "Hey Kubo" passes its numbers on your voice before it can be turned on.

## Risks

| Risk | What we do |
|---|---|
| Too little real data at first | AI-written paraphrases and the rules' patterns start it; your data improves it |
| The model is confidently wrong | a confidence threshold, the AI as the fallback, level 3 still asks |
| Training data holds private text | it never leaves the laptop unless you upload it yourself; delete-all |
| A wake word that fires on TV | off until it passes the 8-hour test; push to talk stays the default |
| Licences of base models and datasets | checked before a model ships (F7) |

## Open questions

1. After how many weeks of use should the first training run?
2. May anonymised, paraphrased misses be shared in the public test set, so
   every student's Kubo gets the fix?
