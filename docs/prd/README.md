# Kubo: the PRDs, phase by phase

Written on 30 November 2026, brought up to date on 22 December 2026. One PRD for
each phase of the foundation-first plan: what the phase must do for the student,
the numbers it must hit, and the checks that prove it, written before the code.
[PLAN.md](../PLAN.md) says what is left and in which order,
[ASSISTANT.md](../ASSISTANT.md) holds the technical design of the hands-free
assistant, [KUBO.md](../KUBO.md) and [DESIGN.md](../DESIGN.md) the look.

| Phase | PRD | The student gets | State |
|---|---|---|---|
| F0 | [Bedrock](F0-bedrock.md) | an app that does not crash or lag, and tests that prove it | done 1 December 2026 |
| F1 | [Voice and ears](F1-voice.md) | a voice that sounds like a person, and ears that understand Hinglish | built 16 December; parked until your recordings |
| F2 | [Talk from anywhere](F2-anywhere.md) | press a key in any app and talk; no window needed | built 17 December; waits for your try in real apps |
| F3 | [Conversation](F3-conversation.md) | talking to Kubo feels natural: short, warm, in your language | language, tone and small talk done early (22 December); the rest is left |
| F4 | [The agent brain](F4-agent.md) | Kubo plans and does multi-step work, checks it, and asks before risky steps | left |
| F5 | [Learning loop](F5-learning.md) | Kubo gets better from use; "Hey Kubo"; instant commands without the internet | the file sorter done early (22 December); the rest is left |
| F6 | [Hands](F6-hands.md) | Kubo works Chrome, PDFs, WhatsApp, apps and every kind of file | left |
| F7 | [Ship it](F7-ship.md) | any student installs it in minutes on an ordinary laptop | left |

## 1. The goal

> Press one key in any app, talk to Kubo in Hinglish or English, and it does
> the work: carefully, honestly and quickly, in a voice that sounds like a
> person. You never have to open the app.

What was asked for on 30 November 2026, and where each part lands:

| Asked for | What it becomes | Phase |
|---|---|---|
| "No lag, no crash, no UI/UX bug" | speed and crash limits every phase must pass, measured, with tests that run by themselves | F0, then all |
| "The voice should be real, not AI-generated types" | neural voices chosen by your ears; dates, names and course codes read the way a person says them | F1 |
| "App kholne ki zaroorat na ho": press a key and talk | Kubo in the background, a hotkey, and a floating orb with the pixel Kubo | F2 |
| "The conversation should be real" | short, warm replies in your language, follow-ups, memory, and a question when Kubo is unsure | F3 |
| "Handle each work thoughtfully, like Claude Cowork" | an agent that plans, acts, looks at what happened, checks its work and asks before risky steps | F4 |
| "Train the model", "ML and neural network foundation" | the neural networks that run on the laptop, and a loop that learns from your own use | F1, F5 |
| "Used by so many people" | an installer, a first run that sets everything up, and ordinary laptops as the target | F7 |

## 2. About training a model like Claude or Gemini

The honest answer first. Claude and Gemini are trained on thousands of
specialised chips for months, at a cost of hundreds of millions of dollars.
No laptop or student budget can train one, and a small model trained here would
be far worse at understanding than the ones Kubo can already use.

So Kubo does what good assistants do: a frontier model is the brain (Gemini's
free tier today, Claude as an option, see F4), and around it sit smaller neural
networks that run on the laptop and make Kubo fast, private and yours. Some of
them we choose and tune; two of them we train.

| Neural network | Its job | Runs | Trained by us | Phase |
|---|---|---|---|---|
| Whisper (faster-whisper) | your speech to text | laptop | no: chosen by size, given your vocabulary | F1 |
| Silero VAD | knows when you stopped talking | laptop | no | F1 |
| Kokoro, Piper or an online voice | Kubo's voice | laptop or online | no: chosen by your ears, pronunciations tuned | F1 |
| A frontier model (Gemini, Claude) | understands, plans and decides | online | no: steered by instructions, examples and tests | F3, F4 |
| Kubo's sorter (not a neural network: it weighs words, codes, names and folders) | puts every file in its folder, and says why | laptop | **yes**, on your syllabus, your folders and your corrections | built, 22 December 2026 |
| Kubo's command model | everyday commands in Hinglish, instantly, offline | laptop | **yes**, on your real commands | F5 |
| "Hey Kubo" | hears its name | laptop | **yes**, on synthetic speech and your recordings | F5 |
| Embeddings | search your notes by meaning | laptop | no | PLAN.md phase 06 |

The sorter shows what "trained by us" can do. A small model that learns from one
student's own files beats a big one that has never seen them: on one student's
81 study files it is right about every one, takes seconds, costs nothing, and
sends nothing away ([PLAN.md section 2](../PLAN.md#2-what-is-built)). What it
cannot do is answer questions from inside the files. That is not a matter of
training but of looking things up: PLAN.md's phase 06, next in line.

And Kubo learns from use: from F0 on, every command and its outcome is kept on
the laptop; F5 turns every miss into a test and every correction into training
data.

## 3. The quality bar

Every phase must hold all of these, on top of PLAN.md's section 11 ("How every
change is checked"). No one can promise software with zero bugs; this bar
makes bugs rare, caught before they ship, and harmless when they happen.

| Area | The bar |
|---|---|
| Speed | the targets in ASSISTANT.md section 4.7: hotkey to listening under 200 ms; end of speech noticed in 300 to 500 ms; a short command turned into text in under 1 s; a rules command done in under 300 ms; an AI command's first action in 1 to 3 s; the first sound of an answer within 500 ms of its text. In the app: a page opens in under 100 ms, and typing never stutters. |
| Crashes | no error reaches the student as a white screen, a stack trace or silence: each ends in a friendly message, a log line and an error id. The background runtime restarts itself within 2 s. An 8-hour soak test passes with no crash and memory growth under 50 MB. |
| UI | every screen checked in light and dark mode at 375 px and 1440 px, with the keyboard; end-to-end tests for every main flow; no sideways scrolling; contrast at AA. |
| Honesty | Kubo never says it did something it did not do, and says what it skipped. |
| Privacy | nothing leaves the laptop unless the student turned it on; audio is never kept without consent; content from files, pages and messages is data, never orders. |
| Ordinary laptops | runs well on 8 GB of RAM, a 4-core CPU and no graphics card. The reference laptop: Intel Core i5-10210U, 16 GB, no graphics card. |
| Tests | every suite green on Windows and Linux in CI before a merge; tests never use the real mic, real apps or real messages. |
| Works without AI | with no AI key, every feature that can work on rules and local models does. |

"Used by so many people" changes what has to scale. Kubo is local-first: each
student's laptop runs its own copy, and there is no shared server. What must
hold up is the variety (old laptops, Windows and Linux, slow or no internet),
the size of one student's data (10,000 files, years of chat), and the small free
AI quotas. A shared cloud service, if one is ever wanted, needs its own PRD.

## 4. Order

```mermaid
flowchart LR
  F0["F0 Bedrock ✓"] --> F1["F1 Voice and ears ✓"]
  F1 --> F2["F2 Talk from anywhere ✓"]
  F0 --> S["The sorter ✓"]
  S --> P06["06 Ask your notes"]
  F1 --> F3["F3 Conversation"]
  F3 --> F4["F4 Agent brain"]
  F2 --> F5["F5 Learning loop"]
  F4 --> F5
  F4 --> F6["F6 Hands"]
  F2 --> F7["F7 Ship it"]
```

F0, F1, F2 and the sorter are built. The order of what is left, with PLAN.md's
feature phases in it, is in [PLAN.md section 3](../PLAN.md#3-what-is-left-in-order):
06 search and ask your notes, F3, F4, the first two parts of F6, 04 weekly
progress, 07 exam mode, F5, 08 more inboxes with the rest of F6, and F7.

Until 22 December 2026 the feature phases waited for the whole foundation. Search
over the notes moved to the front because it is the main thing asked for ("Kubo
should know my documents") and needs nothing that F3 to F7 build. PLAN.md section
13 asks you to confirm it. Each feature phase gets a PRD here when it starts.

## 5. Where today's plans went

Nothing planned before is dropped; it is regrouped.

| Was | Now |
|---|---|
| PLAN.md 04b items 2 to 7 (CI, logs, `.env`, OCR on Windows, recursive watch, clean-up) | F0 |
| PLAN.md 04b item 1 (start on login) | F2 |
| PLAN.md 09 packaging | F7 |
| ASSISTANT.md V0 voice bake-off | F1 |
| ASSISTANT.md V3 always-available Kubo | F2 (the wake word moves to F5) |
| ASSISTANT.md V7 smarter brain | F4 |
| ASSISTANT.md V8 live mode | F3, as an option |
| ASSISTANT.md V1, V2, V4, V5, V6 and V9 | F6, in that order of parts |
| PLAN.md 06 | first of what is left (22 December 2026) |
| PLAN.md 04, 07, 08 | after F4 |

## 6. Decisions for you

Each PRD lists its own open questions. These are the ones that shape several
phases; each has a recommendation.

1. **Kubo's brain** (F3, F4): Gemini's free tier by default, with Claude
   through Anthropic's API as an option for whoever adds a key (paid per use)?
   *Recommended: yes, both, Gemini by default.*
2. **The voice** (F1): the best-sounding online voice by default, or a private
   voice on the laptop by default? *Recommended: decide by ear in F1, with the
   other as a setting.*
3. **The key** (F2): plain Space cannot call Kubo from every app, because it
   types spaces. Hold Right Ctrl and talk (like a walkie-talkie), or another
   key? *Decided 17 December 2026: hold Space for 2 seconds, changeable in
   Settings. A shorter press still types its space, and Space with another key
   or a click goes straight through, so typing and shortcuts are unchanged.*
4. **The desktop shell** (F2): Tauri 2 (small, uses Windows' own browser engine,
   needs the Rust toolchain to build) or a Python-only shell? *Decided 17
   December 2026: Tauri 2.*
5. **Your recordings** (F1, F5): may Kubo record about 40 of your commands,
   kept on this laptop, to test and later train on? *Needed for F1's
   measurements.*
6. **Weekly progress** (PLAN.md 04): *recommended: after F4, so it is built on the
   agent and voice.* The whole order is question 1 in PLAN.md section 13.
7. ASSISTANT.md section 11 (WhatsApp sending, auto-sort categories, folder
   names) still applies to F6.
8. **The agent's engine** (F4): our own loop, PydanticAI, LangGraph, or
   LangGraph with PydanticAI running each step? *Decided 1 December 2026: F4
   starts with a trial of all four on the same tasks (F4.0), and the simplest
   that passes every measure wins. Pydantic itself is already used throughout.*

## 7. How each PRD is written

Every PRD has the same parts, so they can be compared and checked:

1. **Summary**: the phase in a paragraph.
2. **Why**: what is wrong or missing today, checked against the code.
3. **Goals** and **not in this phase**.
4. **Stories**: what the student does and sees.
5. **Requirements**, numbered (F0.1, F0.2, ...) with a priority: **P0** must
   ship in the phase, **P1** should, and may move to a later phase if it
   threatens the date, **P2** is nice to have.
6. **Quality bar**: this phase's numbers, on top of section 3.
7. **How it will be built**: a short sketch and links to the design.
8. **Done when**: checks that pass or fail, nothing to argue about.
9. **Risks** and **open questions**.

A phase is done when every P0 requirement passes its check, the quality bar
holds, and PLAN.md's section 11 checklist is met.

## 8. Words used

| Word | Meaning |
|---|---|
| PRD | product requirements document: what to build and how we will know it is right |
| STT, TTS | speech to text (Kubo's ears), text to speech (Kubo's voice) |
| VAD | voice activity detection: knowing when someone starts and stops talking |
| Wake word | a phrase ("Hey Kubo") that a small model on the laptop listens for |
| Agent | an AI that works through a task in steps, using tools and looking at results |
| Eval | a fixed set of test cases with scores, run after every change to catch regressions |
| ONNX | a file format for neural networks that runs fast on an ordinary CPU |
| Soak test | running for hours to catch slow leaks and rare crashes |
| p95 | the time 95 out of 100 requests beat |
