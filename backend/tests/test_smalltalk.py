"""Small talk: what counts as it, and answers that sound like a person."""

import re
from datetime import datetime, timedelta

import pytest

from contextos import llm
from contextos.agent import smalltalk
from contextos.agent.intents import SMALL_TALK, parse, small_talk
from contextos.models import ChatMessage, Task, TaskStatus, utcnow
from contextos.voice.normalise import normalise
from tests.test_classify import FakeLLM

AFTERNOON = datetime(2026, 12, 22, 14, 10)


def talked(session, *rows: tuple[str, str], ago: timedelta = timedelta(hours=1)):
    for role, text in rows:
        session.add(ChatMessage(role=role, text=text, created_at=utcnow() - ago))
    session.commit()


def answer(session, text: str, now: datetime = AFTERNOON) -> str:
    kind = small_talk(text)
    assert kind is not None, f"{text!r} is not small talk"
    return smalltalk.answer(session, kind, text, now).text


# -- what counts ---------------------------------------------------------------------


@pytest.mark.parametrize("kind, texts", [
    ("greet", ["hi", "Hello", "hiii", "heyy kubo", "Hello. Hi!", "hey there", "hi there!",
               "hello ji", "hi bhai", "yo", "namaste", "नमस्ते", "Good morning Kubo!",
               "good evening", "Hi Kuba", "hey Cuba", "Pawar. Hello."]),
    ("how_are_you", ["how are you", "hey kubo, how are you doing today?", "how's it going",
                     "kaise ho", "kya haal hai", "aur bhai kya haal chaal", "kya chal raha hai",
                     "kaise ho yaar", "कैसे हो"]),
    ("whats_up", ["what's up", "wassup", "sup", "what are you doing", "kya kar rahe ho"]),
    ("thanks", ["thanks", "thank you so much", "ok, thanks!", "thanks yaar", "shukriya",
                "thanks for the help"]),
    ("bye", ["bye", "bye bye", "see you later", "phir milte hain", "chalo bye"]),
    ("good_night", ["good night", "gn", "I'm going to sleep"]),
    ("you_there", ["are you there", "can you hear me?", "hello can you hear me", "sun rahe ho",
                   "mic check", "testing testing"]),
    ("praise", ["good job", "you're the best", "love you kubo", "you are so cute"]),
    ("who", ["who are you", "what's your name", "tum kaun ho", "tumhara naam kya hai"]),
    ("help", ["help", "what can you do", "tum kya kar sakte ho"]),
])
def test_small_talk_is_recognised(kind, texts):
    assert {t: getattr(parse(t), "name", None) for t in texts} == dict.fromkeys(texts, kind)


@pytest.mark.parametrize("text", [
    "hello world program in c", "thanks for the notes, open them", "what is a deadlock",
    "help me with recursion", "how is the weather", "tell me about black holes", "cuba capital",
    "what's up with my assignments", "say hi to rahul", "bye bye miss american pie",
    "test my knowledge on OS", "how are you going to sort my files", "I love you so play my song",
    "what can you do about my deadlines",
])
def test_a_message_that_says_more_is_not_small_talk(text):
    assert small_talk(text) is None


def test_a_hello_in_front_of_a_command_does_not_hide_it():
    assert parse("hello, open Spotify").args == {"target": "Spotify"}
    # It used to be saved as a task called "Good morning, what's due today".
    morning = parse("good morning, what's due today")
    assert (morning.name, morning.args) == ("list_tasks", {"when": "today"})


# -- the answers -----------------------------------------------------------------------


def test_small_talk_never_spends_ai_quota(client):
    fake = FakeLLM({"reply": "x", "action": "none"})
    llm.set_llm(fake)
    for text in ("hi", "how are you", "thanks", "bye"):
        assert client.post("/api/chat", json={"text": text}).status_code == 200
    assert fake.prompts == []


def test_the_first_hello_is_an_introduction(session):
    assert answer(session, "hi").startswith("Hi! I'm Kubo")


def test_a_later_hello_is_short_and_not_the_introduction(session):
    talked(session, ("user", "play lofi"), ("kubo", "Here's “lofi” on YouTube."))
    said = answer(session, "hi")
    assert "I'm Kubo" not in said and len(said) < 60


@pytest.mark.parametrize("text, before, wants", [
    ("hi", "open spotify", "en"),
    ("hi", "aaj kya due hai", "hinglish"),  # "hi" is in both: carry on in theirs
    ("thanks", "मुझे नींद आ रही है", "hi"),
    ("kaise ho", "open spotify", "hinglish"),
    ("thanks", "ok", "en"),
])
def test_the_answer_is_in_the_language_used(session, text, before, wants):
    talked(session, ("user", before), ("kubo", "Okay."))
    kind = small_talk(text)
    lines = [*smalltalk.LINES[kind][wants]]
    if kind == "greet":
        lines += smalltalk.LINES["greet_afternoon"][wants]
    assert answer(session, text) in lines


def test_one_hindi_word_in_an_english_sentence_is_still_english():
    assert smalltalk.language("what does namaste mean") == "en"
    assert smalltalk.language("hello ji") == "hinglish"


def test_kubo_does_not_repeat_itself(session):
    said: list[str] = []
    talked(session, ("user", "open spotify"), ("kubo", "Opening Spotify!"))
    for _ in range(4):
        said.append(answer(session, "how are you"))
        talked(session, ("user", "how are you"), ("kubo", said[-1]), ago=timedelta(0))
    assert len(set(said)) == 4


def test_a_second_hello_right_away_means_are_you_there(session):
    talked(session, ("user", "hi"), ("kubo", "Hey! What's up?"), ago=timedelta(minutes=1))
    assert answer(session, "hello") in smalltalk.LINES["greet_again"]["en"]


@pytest.mark.parametrize("hour, text, wants", [
    (9, "good morning", "ood morning|Morning"), (14, "good morning", "Good morning! What's up"),
    (20, "good evening", "How was your day|Good evening"),
    (14, "gm", "."),
])
def test_a_wish_gets_the_same_wish_back(session, hour, text, wants):
    talked(session, ("user", "open spotify"), ("kubo", "Opening Spotify!"))
    assert re.search(wants, answer(session, text, AFTERNOON.replace(hour=hour)))


def _due(session, title: str, days: int):
    session.add(Task(title=title, status=TaskStatus.todo,
                     due_at=AFTERNOON.replace(hour=23, minute=59) + timedelta(days=days)))
    session.commit()


def test_after_a_break_hello_brings_up_the_most_urgent_deadline(session):
    _due(session, "OS lab record", 1)
    _due(session, "CN project", 5)
    talked(session, ("user", "open spotify"), ("kubo", "Opening Spotify!"), ago=timedelta(hours=8))
    reply = smalltalk.answer(session, "greet", "hi", AFTERNOON)
    assert reply.text.endswith("By the way, OS lab record is due tomorrow.")
    assert "CN project" not in reply.text and reply.task_ids == []  # no card: it is read aloud
    assert len(reply.context["task_ids"]) == 1  # "mark it done" knows which


def test_deadlines_are_not_brought_up_in_every_hello(session):
    _due(session, "OS lab record", 1)
    talked(session, ("user", "open spotify"), ("kubo", "Opening Spotify!"), ago=timedelta(hours=1))
    assert "OS lab record" not in answer(session, "hi")


# -- the lines themselves ---------------------------------------------------------------


def test_every_kind_has_lines_in_every_language():
    kinds = {kind for kind, _ in SMALL_TALK} - {"briefing"}  # what's new: agent/kubo.py
    assert kinds <= set(smalltalk.LINES)
    for kind, by_language in smalltalk.LINES.items():
        assert set(by_language) == {"en", "hinglish", "hi"}, kind
        assert all(line.strip() for lines in by_language.values() for line in lines)


def test_hindi_lines_never_give_kubo_or_the_student_a_gender():
    """docs/KUBO.md: Kubo's pronouns are not decided, and the student's are not known."""
    shows = re.compile(r"\b(?:kar|bol|dekh|sun|so|ja|aa)? ?(?:raha|rahi) (?:hoon|hu|ho)\b|"
                       r"\b\w+t[ai] (?:hoon|hu|ho)\b|\b(?:gaya|gayi) (?:hoon|ho)\b|"
                       r"रहा हूँ|रही हूँ|ता हूँ|ती हूँ|रहे हो|रही हो", re.I)
    for kind, by_language in smalltalk.LINES.items():
        for line in [*by_language["hinglish"], *by_language["hi"]]:
            assert not shows.search(line), (kind, line)


def test_a_hindi_voice_can_read_every_hinglish_line():
    """Only names and English words may be left in English letters."""
    english = {"good", "morning", "afternoon", "evening", "night", "bye", "hey", "hello", "plan",
               "laptop", "apps", "files", "deadlines", "robot", "websites", "web", "search",
               "assignments", "try", "wait", "anytime", "thank", "you", "due", "date"}
    for kind, by_language in smalltalk.LINES.items():
        for line in by_language["hinglish"]:
            left = {w.lower() for w in re.findall(r"[A-Za-z]+", normalise(line, hindi=True))}
            assert left <= english, (kind, line, left - english)
