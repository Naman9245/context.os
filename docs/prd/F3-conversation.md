# F3. Conversation that feels human

| | |
|---|---|
| Status | proposed, 30 November 2026. Kubo's language, character and small talk were built early, on 22 December 2026 (see "Built early") |
| Size | M (about a week of part-time work) |
| Needs | F1; can run alongside F2 |
| Takes over | ASSISTANT.md section 4.6 (answering in Hinglish), V7's memory, V8 (live mode) as an option |
| Index | [All PRDs](README.md) |

## Summary

Talking to Kubo should feel like talking to a friend who is good with
computers: short, warm and specific, in the language you used, remembering what
you said, asking when it is unsure, and never sounding like a template or a
chatbot.

## Why

Checked against the code on 30 November 2026:

- **Rules replies are fixed English sentences**, the same words every time, even
  when you spoke Hinglish.
- **The screen and the voice get the same text**, so Kubo reads out cards and
  lists that are meant to be looked at.
- **You wait for the whole answer.** AI replies arrive in one piece, after the
  model has finished.
- **Kubo forgets.** It sees the last 10 messages and your open tasks, and knows
  nothing else about you except your subjects; your name lives only in the
  browser, for Home's greeting.
- **Nobody measures quality.** There is no test set for how good the replies
  are, so a change to a prompt can make Kubo worse without anyone noticing.

## Built early, 22 December 2026

"Hi" got the same stiff English sentence every time, and the answers sounded like
a manual. That could not wait for the whole phase. What exists now:

| Requirement | State |
|---|---|
| F3.1 Kubo's character | written down in the AI's instructions (`agent/chat.py`): short, plain, warm, never "As an AI", no lists unless asked. Left: the same guide in KUBO.md |
| F3.2 Your language | done: English, Hinglish and Hindi, for rules and the AI alike (`smalltalk.language`, `Tools.say`). Left: a setting that fixes one |
| F3.9 Variety | done for small talk: no line comes twice in a row. Left: the commands' replies |
| F3.10 Small talk | done as rules, so it is instant and works without AI (`agent/smalltalk.py`): hello for every part of the day, how are you, thanks, praise, who are you, bye and good night. Hello after a break brings the most urgent deadline. How you feel ("thak gaya yaar") goes to the AI, which is told to be kind, not to push, and what to say when it sounds serious. Left: the same without AI |

Everything else below is still to do. Streaming, the short spoken line, memory
and the test set matter most.

## Goals

1. Replies sound like a helpful person: brief, warm and specific.
2. Kubo answers in the language and script you used.
3. The spoken answer is short; the screen holds the details.
4. The first words arrive fast.
5. Follow-ups, corrections and clarifying questions work naturally.
6. Kubo remembers what you tell it, and you can see and change what it remembers.
7. Reply quality is measured with a test set, not judged by feel.

## Not in this phase

Multi-step work (F4), new actions (F6), training models (F5).

## Stories

- "Kubo, kal kya due hai?" Kubo says: "Kal sirf DBMS assignment hai, raat
  11:59 tak." The screen shows the task card.
- "Aur?" — "Bas wahi. Parso OS ka lab record hai."
- "DBMS wala kholo." Two things match, so Kubo asks: "Notes ya assignment?"
  You say "notes", and they open.
- "Mera naam Naman hai, main 4th sem mein hoon." Kubo says "Hi Naman!", and
  both facts appear under Settings → Memory, where you can edit or delete them.
- "Thak gaya yaar." — "Lamba din tha. 10 minute ka break? Timer lagaun?"
- The ears were unsure: "'DBMS notes' bola?"

## Requirements

**F3.1 (P0) Kubo's character, written down.** A short style guide (added to
KUBO.md), used in the AI's instructions and checked by tests: warm, brief and
specific, a little playful; your name now and then; never "As an AI", never
fake excitement, never a wall of text; says plainly when it cannot do
something; never claims an action that did not happen (today's rule).

**F3.2 (P0) Your language.** Kubo answers in the language and script you used:
English, Hinglish in Latin letters, or Hindi in Devanagari. A setting can fix
one. Every rules reply gets a Hinglish version.

**F3.3 (P0) Two shapes of every reply.** A spoken line of one or two short
sentences, and the screen version with the details, cards and lists. The voice
reads the spoken line only.

**F3.4 (P0) Streaming.** AI replies appear on screen as they are written, and the
voice starts with the first finished sentence.

**F3.5 (P0) Follow-ups and corrections.** "Aur?", "uska deadline kya hai?",
"nahi, Spotify pe", "wo wala nahi, dusra" are understood from the context of the
last turns. This extends `Reply.context` and `last_context()`, which already
make "open it" work.

**F3.6 (P0) Ask, don't guess.** When two things match or Kubo is unsure, it asks
one short question with the choices as buttons, and a spoken answer picks one.

**F3.7 (P0) Mishearing.** When the ears were unsure (F1's confidence), Kubo
checks what you said before acting, and always before an action that changes
something.

**F3.8 (P1) Memory.** What you tell Kubo about yourself and your likes ("mera
naam", "4th sem", "lofi ke liye ye playlist") is saved as short memories: shown
and editable in Settings → Memory, deleted by "bhool jao". Only the memories
relevant to a request are sent with it to the AI.

**F3.9 (P1) Variety.** Rules replies have a few phrasings each, so Kubo does not
say the same sentence every time. The choice is seeded, so tests stay
repeatable.

**F3.10 (P1) Small talk and feelings.** Brief, kind and never preachy, then back
to what you were doing. For anything serious, such as health or distress, Kubo
suggests talking to someone and how to find help; it never diagnoses.

**F3.11 (P0) The conversation test set.** About 150 conversations in English,
Hinglish and Hindi, each with what a great reply must do. Scored automatically
(rules for facts, language and length; an AI judge for how natural it sounds)
and by you on a sample. Run after every change to prompts or reply text; a
change may not lower the scores.

**F3.12 (P2) Live mode.** ASSISTANT.md V8: a real-time speech model for natural
back-and-forth, opt-in, online, with an "online" badge, falling back to the
normal pipeline.

## Quality bar for this phase

| Measure | Target |
|---|---|
| How natural, by the AI judge, on the test set | at least 4.3 of 5 on average |
| Replies in the language you used | at least 98% |
| Claims of actions that did not happen | none |
| Spoken line of 25 words or fewer | 90% of replies |
| First words of an AI reply | under 1.5 s (median) |
| Your blind comparison, new replies against today's | the new one preferred in at least 8 of 10 |

## How it will be built

- Kubo's character and instructions live in one place in `agent/`; a reply
  gains a `spoken` line beside its `text`.
- The chat endpoint streams (server-sent events or the existing WebSocket
  pattern); the frontend and the orb render the stream.
- Memories are a small table, with an API for Settings.
- The test set lives in `backend/evals/`. CI runs the rule-scored checks against
  the fake AI; the AI judge runs on demand, because it spends quota.

## Done when

- [ ] The quality bar's numbers are met on the test set.
- [ ] Replies stream in the app and the orb, and the voice reads only the
      spoken line.
- [ ] Hinglish in, Hinglish out, for rules and the AI alike.
- [ ] The stories above work by text and by voice.
- [ ] Memory can be seen, edited and deleted, and "bhool jao" works.

## Risks

| Risk | What we do |
|---|---|
| The free AI writes weak Hinglish | examples in its instructions; F5's data; rules replies written by hand |
| The AI judge is biased or costs quota | a small set, cached results, your spot checks |
| Streaming adds bugs to the chat | the end-to-end tests from F0 cover it; a non-streaming fallback |
| Kubo's character drifts as prompts change | the test set runs on every change |

## Open questions

1. Hindi verbs need a gender: "kar raha hoon" or "kar rahi hoon". Kubo's is not
   decided (KUBO.md section 12). Masculine, feminine, or phrasings that avoid it?
2. How chatty: short by default, with "aur batao" for more?
3. Should Kubo use your name, and how often?
