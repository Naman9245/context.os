"""Small talk: hello, how are you, thanks, bye.

A friend answers these at once, in the language they were said in, and not in the
same words every time. So they are rules, not the AI: instant, and they work with
the AI off. `intents.SMALL_TALK` recognises them; this file has the answers.

The lines are read aloud, so each is one or two short sentences. Kubo's gender is not
decided (docs/KUBO.md) and the student's is not known, and Hindi verbs show it: the
Hindi lines use only words that don't ("batao", "main yahin hoon", never "kar raha
hoon").
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Literal

from sqlmodel import Session, select

from contextos.agent.tools import SUGGESTIONS, Reply
from contextos.models import ChatMessage, Task, TaskStatus, utcnow
from contextos.tasks.service import days_left
from contextos.voice.normalise import is_hinglish

Language = Literal["en", "hinglish", "hi"]

# Another hello this soon means "are you there?", not a new conversation.
AGAIN = timedelta(minutes=10)
# After a break this long, hello comes with the most urgent deadline, if there is one.
NEW_VISIT = timedelta(hours=3)

LINES: dict[str, dict[Language, list[str]]] = {
    "first": {
        "en": ["Hi! I'm Kubo, and I live on your laptop. I can open things, play music, find "
               "your files and keep an eye on your deadlines. What shall we start with?"],
        "hinglish": ["Hello! Main Kubo hoon, tumhare laptop ka chhota robot. Apps kholna, gaane, "
                     "files, deadlines, sab ho jayega. Batao, kahan se shuru karein?"],
        "hi": ["नमस्ते! मैं कूबो हूँ, तुम्हारे लैपटॉप का छोटा रोबोट। बताओ, कहाँ से शुरू करें?"],
    },
    "greet": {
        "en": ["Hey! What's up?", "Hi there! What do you need?", "Hey, good to see you! What are "
               "we doing today?", "Hello! How's it going?", "Hi! What can I do for you?"],
        "hinglish": ["Hey! Kya haal hai?", "Hello! Batao, kya karna hai?",
                     "Arre, hello! Aaj ka kya plan hai?", "Haan, bolo! Kya chahiye?"],
        "hi": ["नमस्ते! बताओ, क्या करना है?", "हैलो! आज का क्या प्लान है?", "हाँ, बोलो! क्या चाहिए?"],
    },
    "greet_morning": {
        "en": ["Good morning! What's the plan for today?", "Morning! Ready when you are.",
               "Good morning! Where shall we start?"],
        "hinglish": ["Good morning! Aaj ka kya plan hai?", "Good morning! Batao, kahan se shuru "
                     "karein?"],
        "hi": ["सुप्रभात! आज का क्या प्लान है?"],
    },
    "greet_afternoon": {
        "en": ["Hey! How's your day going?", "Good afternoon! What are we up to?"],
        "hinglish": ["Hello! Din kaisa ja raha hai?", "Good afternoon! Batao, kya karna hai?"],
        "hi": ["नमस्ते! दिन कैसा जा रहा है?"],
    },
    "greet_evening": {
        "en": ["Hey! How was your day?", "Good evening! What are we up to?"],
        "hinglish": ["Hey! Din kaisa raha?", "Good evening! Batao, kya karna hai?"],
        "hi": ["नमस्ते! दिन कैसा रहा?"],
    },
    "greet_late": {
        "en": ["Hey, you're up late! What do you need?", "Still up? Okay, what are we working on?"],
        "hinglish": ["Arre, itni raat ko? Batao, kya karna hai?", "Hello! Neend nahi aa rahi kya?"],
        "hi": ["अरे, इतनी रात को? बताओ, क्या करना है?"],
    },
    "greet_again": {
        "en": ["I'm here! What do you need?", "Hi again! What's up?", "Yep, still here. Go ahead!"],
        "hinglish": ["Haan, bolo! Main yahin hoon.", "Haan haan, sun liya! Batao, kya karna hai?",
                     "Main yahin hoon! Kya chahiye?"],
        "hi": ["हाँ, मैं यहीं हूँ! बोलो, क्या करना है?", "हाँ हाँ, सुन लिया! बताओ।"],
    },
    "how_are_you": {
        "en": ["I'm good, thanks for asking! How about you?", "Doing great! How's your day going?",
               "Pretty good! And you?", "All good here. How are you doing?"],
        "hinglish": ["Ekdum badhiya! Tum batao?", "Main badhiya hoon! Tumhara kya haal hai?",
                     "Sab mast! Tumhara din kaisa ja raha hai?"],
        "hi": ["मैं बढ़िया हूँ! तुम बताओ?", "एकदम मस्त! तुम्हारा क्या हाल है?"],
    },
    "whats_up": {
        "en": ["Not much! What's up with you?", "Just hanging out on your laptop. What about you?",
               "All quiet here. What are we doing?"],
        "hinglish": ["Kuch khaas nahi! Tum batao?", "Bas, tumhara hi wait tha. Batao, kya "
                     "karna hai?"],
        "hi": ["कुछ ख़ास नहीं! तुम बताओ?"],
    },
    "thanks": {
        "en": ["Anytime!", "You're welcome!", "No problem!", "Happy to help!", "Of course!"],
        "hinglish": ["Arre, koi baat nahi!", "Anytime, yaar!", "Arre, isme kya hai!"],
        "hi": ["कोई बात नहीं!", "अरे, इसमें क्या है!"],
    },
    "bye": {
        "en": ["Bye! Talk soon.", "See you! I'll be right here.", "Bye! Take care.",
               "Catch you later!"],
        "hinglish": ["Bye! Phir milte hain.", "Theek hai, phir milte hain!",
                     "Bye! Apna khayal rakhna."],
        "hi": ["बाय! फिर मिलते हैं।", "ठीक है, अपना ख़याल रखना!"],
    },
    "good_night": {
        "en": ["Good night! Sleep well.", "Night! Get some rest.", "Good night! See you tomorrow."],
        "hinglish": ["Good night! Aaram se so jao.", "Good night! Kal milte hain."],
        "hi": ["शुभ रात्रि! कल मिलते हैं।"],
    },
    "you_there": {
        "en": ["Yep, I'm here! What do you need?", "I'm here! Go ahead.", "Loud and clear! What's "
               "up?"],
        "hinglish": ["Haan, main yahin hoon! Bolo.", "Haan, sun liya! Batao, kya karna hai?"],
        "hi": ["हाँ, मैं यहीं हूँ! बोलो।"],
    },
    "praise": {
        "en": ["Aww, thank you!", "Thanks! That made my day.", "You're pretty great yourself!"],
        "hinglish": ["Arre, thank you!", "Thank you, yaar! Tum bhi kam nahi ho."],
        "hi": ["अरे, शुक्रिया!"],
    },
    "who": {
        "en": ["I'm Kubo, the little robot on your laptop! Files, deadlines, music, questions: "
               "just ask.", "I'm Kubo! I live on your laptop and help you with college stuff."],
        "hinglish": ["Main Kubo hoon, tumhare laptop ka chhota robot! Files, assignments, gaane, "
                     "jo bhi chahiye, bas bolo."],
        "hi": ["मैं कूबो हूँ, तुम्हारे लैपटॉप का छोटा रोबोट! कुछ भी चाहिए, तो बस बोलो।"],
    },
    "help": {
        "en": ["I can open apps and websites, play music, search the web, find and sort your "
               "files, keep track of your assignments, and answer study questions. Want to try one "
               "of these?"],
        "hinglish": ["Apps aur websites kholna, gaane, web search, tumhari files, assignments aur "
                     "padhai ke sawal: sab ho jayega! Inme se kuch try karo?"],
        "hi": ["ऐप और वेबसाइट खोलना, गाने, वेब सर्च, तुम्हारी फ़ाइलें, असाइनमेंट और पढ़ाई के सवाल, सब हो "
               "जाएगा। इनमें से कुछ आज़माओ?"],
    },
}

_DUE: dict[Language, dict[str, str]] = {
    "en": {"late": "By the way, {t} is overdue.", "today": "By the way, {t} is due today.",
           "tomorrow": "By the way, {t} is due tomorrow."},
    "hinglish": {"late": "Waise, {t} ki date nikal gayi hai.", "today": "Waise, {t} aaj due hai.",
                 "tomorrow": "Waise, {t} kal due hai."},
    "hi": {"late": "वैसे, {t} की तारीख निकल गई है।", "today": "वैसे, {t} आज due है।",
           "tomorrow": "वैसे, {t} कल due है।"},
}

# After "good morning" in the afternoon: no plans for a morning that is over.
_WHAT: dict[Language, str] = {"en": "What's up?", "hinglish": "Batao, kya karna hai?",
                              "hi": "बताओ, क्या करना है?"}

_DEVANAGARI = re.compile(r"[ऀ-ॿ]")
_WORDS = re.compile(r"[a-z']+")
_HELLO = re.compile(r"h+i+|he+y+|hell+o+")
# Said in every language: they don't tell which one to answer in.
_ANY_LANGUAGE = {
    "hi", "hello", "hey", "helo", "hlo", "yo", "hola", "gm", "gn", "ok", "okay", "bye", "goodbye",
    "good", "morning", "afternoon", "evening", "night", "thanks", "thank", "thx", "ty", "you", "u",
    "there", "again", "bro", "sir", "please", "kubo", "khushi", "yes", "no", "yeah", "yep", "nope",
    "sure", "so", "much", "a", "lot", "very", "cool", "great", "nice", "done", "next",
}


def language(text: str, earlier: Sequence[str] = ()) -> Language:
    """The language to answer in: the one this was said in. "Hi", "ok" and "thanks" belong
    to every language, so for those it is the one the student used last (`earlier`: their
    messages, newest first)."""
    for said in (text, *earlier):
        if _DEVANAGARI.search(said):
            return "hi"
        if is_hinglish(said):
            return "hinglish"
        if any(w not in _ANY_LANGUAGE and not _HELLO.fullmatch(w)
               for w in _WORDS.findall(said.lower())):
            return "en"
    return "en"


def said_before(session: Session) -> list[str]:
    """The student's last few messages, newest first (this one isn't saved yet)."""
    return list(session.exec(select(ChatMessage.text).where(ChatMessage.role == "user")
                             .order_by(ChatMessage.id.desc()).limit(6)))


def _part_of_day(now: datetime) -> str:
    return ("late" if now.hour < 5 else "morning" if now.hour < 12
            else "afternoon" if now.hour < 17 else "evening")


def _pick(lines: list[str], just_said: list[str], seed: int) -> str:
    """One of the lines, not one Kubo has just said. The same chat always gets the same
    one, so tests are repeatable."""
    fresh = [line for line in lines if not any(said.startswith(line) for said in just_said)]
    choices = fresh or lines
    return choices[seed % len(choices)]


def _urgent(session: Session, now: datetime) -> tuple[Task, str] | None:
    """The one deadline worth bringing up with a hello: today's, then tomorrow's, then one
    missed in the last week."""
    tasks = session.exec(select(Task).where(
        Task.status == TaskStatus.todo, Task.due_at != None)).all()  # noqa: E711
    left = sorted(((days_left(t, now.date()), t) for t in tasks), key=lambda x: x[0])
    for days, when in ((0, "today"), (1, "tomorrow")):
        task = next((t for d, t in left if d == days), None)
        if task is not None:
            return task, when
    missed = [t for d, t in left if -7 <= d < 0]
    return (missed[-1], "late") if missed else None


def _age(message: ChatMessage) -> timedelta:
    at = message.created_at
    return utcnow() - (at if at.tzinfo else at.replace(tzinfo=UTC))


def answer(session: Session, kind: str, text: str, now: datetime) -> Reply:
    """Kubo's answer to small talk of this kind (an intent from `intents.SMALL_TALK`)."""
    recent = list(session.exec(select(ChatMessage).order_by(ChatMessage.id.desc()).limit(12)))
    lang = language(text, [m.text for m in recent if m.role == "user"])
    just_said = [m.text for m in recent if m.role == "kubo"][:4]
    seed = (recent[0].id or 0) // 2 if recent else 0  # each exchange adds two messages

    def line(kind: str) -> str:
        return _pick(LINES[kind][lang], just_said, seed)

    if kind != "greet":
        return Reply(line(kind), suggestions=SUGGESTIONS if kind == "help" else [])
    if not recent:
        return Reply(line("first"), suggestions=SUGGESTIONS[:3])

    away = _age(recent[0])
    part = _part_of_day(now)
    wished = re.search(r"\b(morning|afternoon|evening)\b", text, re.I)
    if wished:  # "good morning" at two in the afternoon still gets a good morning back
        said_part = wished[1].lower()
        hello = line(f"greet_{part}") if said_part == part else f"Good {said_part}! {_WHAT[lang]}"
    elif away < AGAIN:
        return Reply(line("greet_again"))
    else:
        # The hour's own lines and the everyday ones take turns.
        hello = _pick([*LINES[f"greet_{part}"][lang], *LINES["greet"][lang]], just_said, seed)
    urgent = _urgent(session, now) if away > NEW_VISIT else None
    if urgent is None:
        return Reply(hello, suggestions=SUGGESTIONS[:3])
    task, when = urgent
    # No card: the voice reads cards out too, and would say the title twice.
    return Reply(f"{hello} {_DUE[lang][when].format(t=task.title)}",
                 context={"kind": "tasks", "task_ids": [task.id]})
