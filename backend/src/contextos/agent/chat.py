"""Kubo's conversation loop.

1. Rules (agent/intents.py) handle everyday commands and small talk
   (agent/smalltalk.py) instantly, with no quota.
2. Anything else goes to the LLM, which answers and may pick ONE action from
   the same allowlist the rules use (agent/tools.py).
3. Without an LLM (or when it is out of quota) Kubo says what it can do.

Each turn is traced for the event log (agent/trace.py): the rules, the AI
request and every action are timed stages, and Stop is checked before each
action starts.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from datetime import datetime
from typing import Literal, TypeVar

from pydantic import BaseModel, Field
from sqlmodel import Session, select

from contextos.agent import smalltalk
from contextos.agent.apps import APPS
from contextos.agent.intents import SMALL_TALK, correction_target, parse, split_steps
from contextos.agent.kubo import NAME, build_briefing
from contextos.agent.tools import SUGGESTIONS, Reply, Tools, is_vague
from contextos.agent.trace import current, mark, note_intent, stage
from contextos.config import Settings
from contextos.llm import LLMProvider
from contextos.models import ChatMessage, Subject, Task, TaskStatus
from contextos.tasks.service import long_date, short_date

log = logging.getLogger(__name__)

HISTORY_FOR_LLM = 10
# Sorting files wants the same answer every time; talking doesn't.
CHAT_TEMPERATURE = 0.7

R = TypeVar("R", bound=Reply | None)


class ChatPlan(BaseModel):
    reply: str = Field(description="What Kubo says, in the student's language.")
    action: Literal["none", "open", "open_result", "play", "search", "list_tasks", "add_task",
                    "complete_task", "find_files", "organize"] = "none"
    target: str | None = Field(
        None, description="open: app/website/file name. play/search/find_files: the query. "
                          "add_task: the task title. complete_task: which assignment.")
    where: str | None = Field(
        None, description="search: google|wikipedia|youtube|spotify|maps. play: youtube|spotify. "
                          "list_tasks: today|tomorrow|this week|next week|overdue")
    due_date: str | None = Field(None, description="add_task only: YYYY-MM-DD")


# Kubo's character (docs/prd/F3-conversation.md, F3.1) and what it can do. The model gets
# the talking rules and examples of one language only: a small model given both answers
# English in Hinglish, and one given no examples answers everything in call-centre English.
CHARACTER = f"""You are {NAME}, a little robot with a TV for a head who lives on a university
student's laptop. You talk like a close friend who is good with computers: warm, relaxed,
brief, specific, and a little playful.
- One or two short sentences. They are read aloud: no lists, headings, emojis or symbols. When
  they ask you to explain something, take up to five short sentences, in plain words, with one
  everyday example.
- React to what they said, like a person would, before you offer anything. Offer help at most
  once, and not in every reply. Don't end every reply with a question.
- Never say "As an AI", "How can I assist you", "Great question", "I'm here to help" or
  "crush it". No fake excitement.
- If they are tired, stressed or sad, be kind and don't push them to study. If it sounds serious
  (their health, or hurting themselves), say you're glad they told you, and ask them to talk
  today to someone they trust or a doctor."""

TALK: dict[smalltalk.Language, str] = {
    "en": """They wrote in English, so answer in English. The tone to aim for (never copy these):
Student: I have so much to study -> Ugh, that pile again. Pick the smallest chapter and do just
that one, the rest feels lighter after.
Student: what is normalization -> It's tidying a database so every fact lives in one place. Like
one class timetable on the wall instead of ten copies: when it changes, you fix it once.
Student: I got an A! -> Look at you! That one deserves a treat.""",
    "hinglish": """They wrote in Hinglish, Hindi in English letters. Answer in the same everyday
Hinglish, in English letters, the way college friends talk; study terms stay in English. Say
"tum", never "aap". You are neither male nor female and you don't know what the student is, so
avoid verbs that show it (raha/rahi hoon, karta/karti, gaya/gayi ho): say "main yahin hoon",
"batao", "ho jayega". The tone to aim for (never copy these):
Student: bahut kaam baaki hai -> Uff, wahi pahaad phir se. Sabse chhota chapter uthao aur bas
wahi khatam karo, baaki halka lagne lagega.
Student: normalization kya hota hai -> Database ki safai samjho: har cheez bas ek jagah likhi ho.
Jaise class ka ek hi timetable ho, das copies nahi: badle toh ek hi jagah theek karna pade.
Student: mera A aaya! -> Arre waah! Aaj toh party banti hai.""",
    "hi": """They wrote in Hindi, so answer in simple, everyday Hindi in Devanagari; study terms may
stay in English. Say "तुम", never "आप". You are neither male nor female and you don't know what
the student is, so avoid verbs that show it (रहा/रही हूँ, करता/करती, गया/गई हो). The tone to aim
for (never copy it):
Student: बहुत काम बाकी है -> उफ़, वही पहाड़ फिर से। सबसे छोटा चैप्टर उठाओ और बस वही ख़त्म करो,
बाकी हल्का लगने लगेगा।""",
}

ACTIONS = f"""You can do things for them through ONE action per reply:
- open: open an app, a website, or one of their files. The apps you know: {", ".join(
    app.name for app in APPS)}
- open_result: open the first result/file/video of what you just searched, played or showed
  ("open it", "play the first one", "watch that video")
- play: play music/videos (YouTube by default, or Spotify)
- search: search the web (Google by default, Wikipedia, YouTube, Spotify, Maps)
- list_tasks: show their assignments and deadlines
- add_task: add an assignment or reminder (with due_date if they gave one)
- complete_task: mark an assignment as finished
- find_files: find their notes, question papers, slides... in their library
- organize: scan and organise their downloaded files
Use action "none" for conversation and for study questions, which you answer briefly and
clearly yourself. Never claim you did something unless you chose the action for it. If a
request is unclear, ask a short question. Do not invent assignments or files.
Messages are often spoken, so speech recognition may have misheard names: "play hairstyle"
means Harry Styles, "are jeet sing" means Arijit Singh. Put the real, correctly spelled
name in "target".
For "open", use the app or website the student named (fixing only obvious typos). Never
swap in a different app because it seems similar: if you don't recognise the name, use
action "none" and ask what they mean."""


def instructions(lang: smalltalk.Language) -> str:
    """What the AI is told before a message in this language."""
    return f"{CHARACTER}\n\n{TALK[lang]}\n\n{ACTIONS}"


def describe(ctx: dict | None) -> str | None:
    """The last thing Kubo did, in words, so "it" makes sense to the model too."""
    kind = (ctx or {}).get("kind")
    if kind == "search":
        return (f"searched {ctx.get('where', 'the web')} for “{ctx['query']}” - the results "
                "page is open in the browser")
    if kind == "play":
        return f"opened “{ctx['query']}” on {ctx.get('where', 'YouTube')}"
    if kind == "files":
        return f"showed {len(ctx.get('doc_ids', []))} of their files"
    if kind == "tasks":
        return f"showed {len(ctx.get('task_ids', []))} of their assignments"
    if kind == "page":
        return f"opened “{ctx.get('title')}”"
    return None


def _context(session: Session, now: datetime, ctx: dict | None) -> str:
    tasks = session.exec(select(Task).where(Task.status == TaskStatus.todo)
                         .order_by(Task.due_at)).all()[:10]
    lines = [f"Today is {now.strftime('%A %d %B %Y, %H:%M')}."]
    if tasks:
        lines.append("Their open assignments: " + "; ".join(
            f"{t.title} (due {short_date(t.due_at) if t.due_at else 'no date'})"
            for t in tasks))
    subjects = session.exec(select(Subject.name)).all()
    if subjects:
        lines.append("Their subjects: " + ", ".join(subjects))
    last = describe(ctx)
    if last:
        lines.append(f"The last thing you did: {last}.")
    return "\n".join(lines)


def _history(session: Session) -> str:
    rows = session.exec(select(ChatMessage).order_by(ChatMessage.id.desc())
                        .limit(HISTORY_FOR_LLM)).all()
    return "\n".join(f"{'Student' if m.role == 'user' else NAME}: {m.text[:300]}"
                     for m in reversed(rows))


def _run_plan(tools: Tools, plan: ChatPlan, ctx: dict | None) -> Reply | None:
    t, w = plan.target or "", (plan.where or "").lower()
    match plan.action:
        case "open_result":
            return tools.open_result(ctx)
        case "open" if t:
            return tools.open(t)
        case "play" if t:
            # The model already read the request (and fixed misheard names).
            return tools.play(t, w if w in ("spotify", "youtube") else None, resolve=False)
        case "search" if t:
            return tools.search(t, w or "google")
        case "list_tasks":
            return tools.list_tasks(w or None)
        case "add_task" if t:
            return tools.add_task(t, plan.due_date)
        case "complete_task" if t:
            return tools.complete_task(t)
        case "find_files" if t:
            return tools.find_files(t)
        case "organize":
            return tools.organize()
    return None


# A reply that says something is happening ("Opening the first video now!") when no
# action was chosen would be a lie: nothing happens. Kubo says so instead.
_CLAIMS_ACTION = re.compile(
    r"^(?:(?:ok(?:ay)?|sure|got it|alright|done|on it)\W+)*(?:i'?m |i am |now )?"
    r"(?:opening|playing|searching|launching|starting|loading|putting on|clicking)\b"
    r"|\bi(?:'ve| have)? (?:opened|played|started|launched|searched|loaded|clicked)\b"
    # "Spotify khol diya!", "Gaana laga raha hoon": the same claim in Hinglish.
    r"|\b(?:khol|chala|laga|baja|dhoo?nd?h|(?:open|play|search|start) kar) "
    r"(?:raha|rahi|rahe|diya|di|diye|deta|deti|dete|leta|leti|lete|chuka|chuki)\b(?!.*\?)", re.I)


# Why the AI could not answer, by LLMUnavailable.kind: always the truth.
_UNAVAILABLE = {
    "busy": ("Google's AI is overloaded right now. Ask me again in a minute?",
             "Google ka AI abhi bahut busy hai. Ek minute baad phir se?"),
    "quota": ("my free AI quota is used up for now.", "free AI ka quota abhi khatam ho gaya hai."),
    "offline": ("I can't reach the internet right now, so I can't think that one through.",
                "internet nahi mil raha, toh yeh wala abhi nahi ho payega."),
    "slow": ("that's taking me too long right now. Ask me again in a minute?",
             "isme bahut time lag raha hai. Ek minute baad phir se?"),
}
_UNREACHABLE = ("I couldn't reach my AI just now.", "AI tak abhi baat nahi pahunchi.")


def _act(tool: str, call: Callable[[], R]) -> R:
    """Run one of Kubo's tools as a timed stage - unless the student pressed Stop."""
    turn = current()
    if turn is not None:
        turn.check()
    with stage("act", tool=tool) as record:
        reply = call()
        if reply is not None:
            record["ok"] = not reply.unresolved and all(a.get("ok", True)
                                                        for a in reply.actions)
        return reply


def _ask_llm(session: Session, llm: LLMProvider, text: str, tools: Tools, now: datetime,
             ctx: dict | None) -> Reply:
    prompt = (f"{_context(session, now, ctx)}\n\nRecent conversation:\n{_history(session)}"
              f"\n\nStudent: {text}")
    with stage("ai", provider=llm.name) as ai:
        try:
            plan = llm.complete_json(prompt, ChatPlan, system=instructions(tools.lang),
                                     temperature=CHAT_TEMPERATURE)
        except Exception as e:  # out of quota, overloaded, offline, bad reply...
            log.warning("chat LLM failed: %s", e)
            kind = getattr(e, "kind", None)
            ai["ok"] = False
            ai["error"] = kind or type(e).__name__
            mark(ai_failed=True)
            english, hinglish = _UNAVAILABLE.get(kind, _UNREACHABLE)
            return Reply(tools.say(
                f"Sorry, {english} I can still open apps, play music, search the web and track "
                "your assignments.",
                f"Sorry, {hinglish} Apps, gaane, web search aur assignments abhi bhi ho jayenge."),
                suggestions=SUGGESTIONS)
        ai["action"] = plan.action
    note_intent(plan.action if plan.action != "none" else "answer")
    done = _act(plan.action, lambda: _run_plan(tools, plan, ctx)) \
        if plan.action != "none" else None
    if done is None:
        said = plan.reply.strip()
        if _CLAIMS_ACTION.search(said):
            mark(unclear=True)
            return Reply(tools.say("Sorry, I can't do that part myself yet.",
                                   "Sorry, yeh wala kaam abhi nahi aata."),
                         suggestions=SUGGESTIONS, by=llm.name, unresolved=True)
        return Reply(said or tools.say("Hmm, could you say that another way?",
                                       "Hmm, zara doosre tareeke se bolo?"), by=llm.name)
    # Say what really happened, not what the model expected to happen.
    done.by = llm.name
    if done.unresolved and plan.reply.strip():
        done.text = plan.reply.strip()
    return done


def last_context(session: Session) -> dict | None:
    """What Kubo's most recent reply produced (a search, files, assignments...)."""
    for m in session.exec(select(ChatMessage).order_by(ChatMessage.id.desc()).limit(6)):
        if m.role == "kubo":
            p = m.payload or {}
            ctx = p.get("context") or p.get("redo")  # "redo" = before 2026-10-16
            if ctx:
                return ctx
    return None


SEARCH_SITES = {"google", "wikipedia", "youtube", "maps", "github"}
MUSIC_SITES = {"spotify", "youtube"}


def _inherited(ctx: dict | None, chained: bool, sites: set[str]) -> str | None:
    """After "open YouTube", a plain "search X" means on YouTube. Within one message
    ("search X on YouTube and then search Y") the last search's site carries on too."""
    if not ctx:
        return None
    if ctx.get("kind") == "site" or (chained and ctx.get("kind") in ("search", "play")):
        return ctx.get("where") if ctx.get("where") in sites else None
    return None


def respond(session: Session, text: str, *, settings: Settings, llm: LLMProvider | None,
            now: datetime | None = None) -> Reply:
    now = now or datetime.now()
    tools = Tools(session, settings, now, llm,
                  smalltalk.language(text, smalltalk.said_before(session)))
    ctx = last_context(session)
    steps = split_steps(text)
    if len(steps) == 1:
        return _respond_one(session, text, tools, llm, now, ctx, chained=False)

    # "open YouTube and then search X and then open the first video": in order, each
    # step seeing what the one before it did. Stop at the first step that fails.
    replies: list[Reply] = []
    turn = current()
    for number, step in enumerate(steps, start=1):
        if turn is not None:
            turn.check()
            turn.step = number
        reply = _respond_one(session, step, tools, llm, now, ctx, chained=True)
        replies.append(reply)
        ctx = reply.context or ctx
        if reply.unresolved or any(not a.get("ok") for a in reply.actions):
            break
    return _combine(replies, steps)


def _combine(replies: list[Reply], steps: list[str]) -> Reply:
    last = replies[-1]
    lines = [r.text for r in replies]
    skipped = steps[len(replies):]
    if skipped:
        lines.append("I stopped there, so I didn't do: " + "; ".join(skipped) + ".")
    return Reply(
        "\n".join(lines),
        actions=[a for r in replies for a in r.actions],
        task_ids=next((r.task_ids for r in reversed(replies) if r.task_ids), []),
        doc_ids=next((r.doc_ids for r in reversed(replies) if r.doc_ids), []),
        suggestions=last.suggestions,
        by=next((r.by for r in replies if r.by != "rules"), "rules"),
        context=next((r.context for r in reversed(replies) if r.context), None),
    )


_SMALL_TALK = {kind for kind, _ in SMALL_TALK}


def _respond_one(session: Session, text: str, tools: Tools, llm: LLMProvider | None,
                 now: datetime, ctx: dict | None, *, chained: bool) -> Reply:
    with stage("rules") as rules:
        target = correction_target(text)
        correcting = bool(target and ctx and ctx.get("kind") in ("search", "play"))
        intent = None if correcting else parse(text)
        rules["intent"] = "correction" if correcting else intent.name if intent else None
    # "not on YouTube, I want Spotify": repeat the last request where they asked.
    if correcting:
        note_intent("correction")
        return _act("redo", lambda: tools.redo(ctx, target))

    if intent is not None:
        note_intent(intent.name)
    # "open it" / "mark it done": "it" is whatever Kubo just showed.
    if intent is not None and intent.name == "open_result":
        reply = _act("open_result", lambda: tools.open_result(ctx))
        if not reply.unresolved or llm is None:
            return reply
        return _ask_llm(session, llm, text, tools, now, ctx)
    if intent is not None and intent.name == "complete_task" and is_vague(intent.args["q"]):
        reply = _act("complete_task", lambda: tools.complete_in_context(ctx))
        if not reply.unresolved or llm is None:
            return reply
        return _ask_llm(session, llm, text, tools, now, ctx)

    reply: Reply | None = None
    if intent is not None:
        a = intent.args
        match intent.name:
            case "briefing":
                lines = build_briefing(session, now).lines
                reply = Reply(" ".join(line.text for line in lines))
            case kind if kind in _SMALL_TALK:
                reply = smalltalk.answer(session, kind, text, now)
            case "time":
                clock = now.strftime("%I:%M %p").lstrip("0")
                reply = Reply(tools.say(f"It's {clock}.", f"Abhi {clock} ho rahe hain."))
            case "date":
                day = long_date(now)
                reply = Reply(tools.say(f"It's {day}.", f"Aaj {day} hai."))
            case "play":
                where = a.get("where") or _inherited(ctx, chained, MUSIC_SITES)
                reply = _act("play", lambda: tools.play(a["q"], where))
            case "search":
                where = a.get("where") or _inherited(ctx, chained, SEARCH_SITES) or "google"
                reply = _act("search", lambda: tools.search(a["q"], where))
            case "organize":
                reply = _act("organize", tools.organize)
            case "list_tasks":
                reply = _act("list_tasks", lambda: tools.list_tasks(a.get("when")))
            case "complete_task":
                reply = _act("complete_task", lambda: tools.complete_task(a["q"]))
            case "add_task":
                reply = _act("add_task", lambda: tools.add_task(a["q"]))
            case "find_files":
                reply = _act("find_files", lambda: tools.find_files(a["q"]))
            case "open":
                reply = _act("open", lambda: tools.open(a["target"]))

    # "search me THIS on wikipedia" only makes sense with the conversation: ask the LLM.
    query = intent.args.get("q") or intent.args.get("target") if intent else None
    vague = query is not None and is_vague(query)
    if reply is not None and not reply.unresolved and not vague:
        return reply
    if llm is not None:
        return _ask_llm(session, llm, text, tools, now, ctx)
    if reply is not None:
        if reply.unresolved:
            mark(unclear=True)
        return reply
    mark(unclear=True)
    if tools.settings.llm_problem:  # switched on, but backend/.env is half filled in
        return Reply(tools.say(
            "I need my AI for that, and it's off: Settings says why, under Setup. Here are some "
            "things I can do without it:",
            "Iske liye AI chahiye, aur woh abhi band hai: wajah Settings mein Setup ke neeche "
            "likhi hai. Uske bina yeh sab ho jayega:"), suggestions=SUGGESTIONS)
    return Reply(tools.say("Sorry, I'm not sure what you mean. I can do things like these:",
                           "Sorry, yeh samajh nahi aaya. Yeh sab ho jata hai:"),
                 suggestions=SUGGESTIONS)
