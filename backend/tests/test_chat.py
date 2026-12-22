"""Kubo's chat: rules, actions, the LLM fallback, and history."""

import re
from datetime import date, datetime, timedelta

import pytest
from sqlmodel import select

from contextos import llm
from contextos.agent import actions, apps, tools
from contextos.agent.intents import RULES, SMALL_TALK, parse
from contextos.models import DocStatus, DocType, Document, Subject, Task, TaskStatus
from contextos.tasks.deadlines import parse_when
from contextos.tasks.service import due_from_date, long_date
from tests.test_classify import FakeLLM


@pytest.fixture
def opened(monkeypatch):
    """Record what Kubo would launch or open instead of really doing it."""
    log: list[tuple[str, str]] = []
    monkeypatch.setattr(actions, "_spawn", lambda argv: log.append(("spawn", " ".join(argv))))
    monkeypatch.setattr(actions, "_open_with_system", lambda t: log.append(("open", t)))
    return log


@pytest.fixture
def installed(monkeypatch):
    """Pretend exactly these apps are installed."""
    apps: set[str] = set()

    def fake(app):
        return f"/usr/bin/{app.key}" if app.key in apps else None

    monkeypatch.setattr(actions, "installed_command", fake)
    monkeypatch.setattr(tools, "installed_command", fake)
    return apps


def say(client, text: str) -> dict:
    r = client.post("/api/chat", json={"text": text})
    assert r.status_code == 200, r.text
    return r.json()["reply"]


# -- understanding ------------------------------------------------------------------


@pytest.mark.parametrize("text, name, args", [
    ("Hey Kubo, can you open Spotify for me please?", "open", {"target": "Spotify"}),
    ("Open Google Chrome", "open", {"target": "Google Chrome"}),
    ("play lofi on youtube", "play", {"q": "lofi", "where": "youtube"}),
    ("play arijit singh on spotify", "play", {"q": "arijit singh", "where": "spotify"}),
    ("search black holes on wikipedia", "search", {"q": "black holes", "where": "wikipedia"}),
    ("search wikipedia for alan turing", "search", {"where": "wikipedia", "q": "alan turing"}),
    ("search games on Google in Google Chrome", "search", {"q": "games", "where": "google"}),
    ("google how to make tea", "search", {"q": "how to make tea"}),  # Google is the default
    ("play something nice in spotigfy", "play", {"q": "something nice", "where": "spotify"}),
    ("play songs in hindi", "play", {"q": "songs in hindi"}),
    ("search black holes on wikipeda", "search", {"q": "black holes", "where": "wikipedia"}),
    ("search hotels in goa", "search", {"q": "hotels in goa"}),
    ("listen to arijit singh on spotify", "play", {"q": "arijit singh", "where": "spotify"}),
    ("what's due this week?", "list_tasks", {"when": "this week"}),
    ("my assignments", "list_tasks", {}),
    ("I finished the DBMS assignment", "complete_task", {"q": "DBMS assignment"}),
    ("mark OS lab record as done", "complete_task", {"q": "OS lab record"}),
    ("add DBMS mini project due friday", "add_task", {"q": "DBMS mini project due friday"}),
    ("remind me to pay the exam fee on monday", "add_task", {"q": "pay the exam fee on monday"}),
    ("organise my files", "organize", {}),
    ("find my DBMS notes", "find_files", {"q": "DBMS notes"}),
    ("what time is it", "time", {}),
])
def test_rules_understand_everyday_commands(text, name, args):
    intent = parse(text)
    assert intent is not None and (intent.name, intent.args) == (name, args)


@pytest.mark.parametrize("text, name, args", [
    # F2's own phrases ("Done when" and the stories in docs/prd/F2-anywhere.md)
    ("YouTube pe lofi chalao", "play", {"q": "lofi", "where": "youtube"}),
    ("aaj kya due hai", "list_tasks", {"when": "today"}),
    ("calculator kholo", "open", {"target": "calculator"}),
    ("Kal kya due hai?", "list_tasks", {"when": "tomorrow"}),
    ("DBMS notes kholo", "open", {"target": "DBMS notes"}),
    # the same commands, said another way
    ("Kubo, WhatsApp khol do", "open", {"target": "WhatsApp"}),
    ("YouTube kholo", "open", {"target": "YouTube"}),  # not a search for "kholo"
    ("Spotify chalao", "open", {"target": "Spotify"}),  # an app, not a song
    ("VS Code open karo", "open", {"target": "VS Code"}),
    ("Spotify pe lofi beats lagao", "play", {"q": "lofi beats", "where": "spotify"}),
    ("lofi YouTube pe chala do", "play", {"q": "lofi", "where": "youtube"}),
    ("Arijit Singh ke gaane chalao", "play", {"q": "Arijit Singh ke gaane"}),
    ("is hafte kya due hai", "list_tasks", {"when": "this week"}),
    ("kal tak kya submit karna hai", "list_tasks", {"when": "tomorrow"}),
    ("aaj koi assignment due hai kya", "list_tasks", {"when": "today"}),
    ("kya due hai aaj", "list_tasks", {"when": "today"}),
    ("kya pending hai", "list_tasks", {}),
    ("calculator kholo na", "open", {"target": "calculator"}),
    ("aaj kya due hai yaar", "list_tasks", {"when": "today"}),
    ("play Mera Yaar", "play", {"q": "Mera Yaar"}),
    # as the laptop's ears write them
    ("Calculator, kholo.", "open", {"target": "Calculator"}),
    ("WhatsApp, kholo,", "open", {"target": "WhatsApp"}),
    ("YouTube, Pay, Lofi, chalao.", "play", {"q": "Lofi", "where": "youtube"}),
    ("YouTube pay lofi chalao.", "play", {"q": "lofi", "where": "youtube"}),
    ("YouTube lofi chalao", "play", {"q": "lofi", "where": "youtube"}),
    ("Spotify pe lofi beats lagau.", "play", {"q": "lofi beats", "where": "spotify"}),
    ("Is hafti kya submit kar na hai?", "list_tasks", {"when": "this week"}),
    ("Ishafte kya submit kar na hai?", "list_tasks", {"when": "this week"}),
    ("agle hafte kya due hai", "list_tasks", {"when": "next week"}),
    ("Kail koi assignment due hai kya?", "list_tasks", {"when": "tomorrow"}),
    ("GAL kya due hai?", "list_tasks", {"when": "tomorrow"}),
    ("Kishok Kumar ki gani bhajav.", "play", {"q": "Kishok Kumar ki gani"}),
    ("Calculator koulao.", "open", {"target": "Calculator"}),
    ("Kalkya submit karna hai.", "list_tasks", {"when": "tomorrow"}),
    ("What's due next week ha?", "list_tasks", {"when": "next week"}),
    ("What's due to day?", "list_tasks", {"when": "today"}),
    ("What do I have to this week?", "list_tasks", {"when": "this week"}),
])
def test_rules_understand_f2s_hinglish_commands(text, name, args):
    intent = parse(text)
    assert intent is not None and (intent.name, intent.args) == (name, args)


@pytest.mark.parametrize("text, when", [
    ("which assignment is due tomorrow?", "tomorrow"),
    ("what assignments are due this week?", "this week"),
    ("how many assignments are due this week?", "this week"),
    ("are there any assignments due this week?", "this week"),
    ("do I have any assignment due tomorrow?", "tomorrow"),
    ("what do I have to submit today?", "today"),
    ("tell me what is due tomorrow", "tomorrow"),
    ("show me assignments due this week", "this week"),
    ("is there anything pending", None),
])
def test_a_question_about_deadlines_is_answered_by_the_rules(text, when):
    intent = parse(text)
    assert intent is not None and (intent.name, intent.args.get("when")) == ("list_tasks", when)


@pytest.mark.parametrize("text", [
    "when is my DBMS assignment due exactly?", "is the DBMS assignment due tomorrow?",
    "DBMS assignment due friday?", "will the OS record be due friday?",
    "BCS403 ka assignment kab due hai", "parso kya due hai", "DBMS assignment kal due hai",
    "10 minute ka timer lagao",
])
def test_what_the_rules_cannot_answer_goes_to_the_llm_and_is_never_a_task(text):
    assert parse(text) is None


@pytest.mark.parametrize("text", [
    "DBMS assignment due friday", "I have a DBMS assignment due tomorrow",
    "lab record is due monday", "do the OS homework due friday",
    "IS lab record due monday",  # Information Security, not "is ...?"
    "can you remind me to pay the fees due friday?",
])
def test_telling_kubo_a_deadline_still_adds_a_task(text):
    assert parse(text).name == "add_task"


def test_greeting_keeps_working_with_kubos_name():
    assert parse("hi kubo").name == "greet"
    assert parse("Hey Kubo, open spotify").args == {"target": "spotify"}
    # The old name still works: people say it out of habit.
    assert parse("hi khushi").name == "greet"
    assert parse("hey khushi, open spotify").args == {"target": "spotify"}
    assert parse("open spotify khushi").args == {"target": "spotify"}


@pytest.mark.parametrize("text", ["what is a deadlock", "explain paging to me",
                                  "I'm stressed about exams"])
def test_open_ended_questions_are_left_for_the_llm(text):
    assert parse(text) is None


@pytest.mark.parametrize("text, days, rest", [
    ("DBMS assignment due Friday", 1, "DBMS assignment"),       # 2026-10-15 is a Thursday
    ("submit OS lab record by tomorrow", 1, "submit OS lab record"),
    ("physics report in 3 days", 3, "physics report"),
    ("fee payment this sunday", 3, "fee payment"),
    ("CN project due 25 oct", 10, "CN project"),
    ("read chapter 4", None, "read chapter 4"),
])
def test_parse_when(text, days, rest):
    today = date(2026, 10, 15)
    due, left = parse_when(text, today)
    assert left == rest
    assert due == (today + timedelta(days=days) if days is not None else None)


# -- apps, websites, search -----------------------------------------------------------


def test_open_installed_app(client, opened, installed):
    installed.add("spotify")
    reply = say(client, "open spotify")
    assert reply["text"] == "Opening Spotify!"
    assert opened == [("spawn", "/usr/bin/spotify")]


def test_missing_app_falls_back_to_the_web(client, opened, installed):
    reply = say(client, "open discord")
    assert reply["text"] == "Discord isn't on this laptop, so I opened it in your browser."
    assert opened == [("open", "https://discord.com/app")]
    # An app with no web version: Kubo says so, and opens nothing.
    assert say(client, "open cursor")["text"] == "Cursor isn't on this laptop."
    assert len(opened) == 1


def test_an_app_from_the_start_menu_is_opened(client, opened, installed, monkeypatch):
    """Discord and WhatsApp are on neither PATH nor in the registry: Kubo used to say they
    weren't installed."""
    monkeypatch.setattr(apps, "_start_menu", lambda: {"discord": r"C:\Start\Discord.lnk"})
    monkeypatch.setattr(apps, "_in_store", lambda app_id: app_id.startswith("5319275A.WhatsApp"))
    assert say(client, "open discord")["text"] == "Opening Discord!"
    assert say(client, "WhatsApp kholo")["text"] == "WhatsApp khul raha hai!"
    assert opened == [("open", r"C:\Start\Discord.lnk"),
                      ("open", r"shell:AppsFolder\5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App")]


@pytest.mark.parametrize("heard, name", [
    ("views code", "VS Code"), ("vbs code", "VS Code"), ("visual studios", "VS Code"),
    ("discard", "Discord"), ("what's app", "WhatsApp"), ("calculater", "Calculator"),
])
def test_an_app_name_heard_almost_right_still_opens(client, opened, installed, heard, name):
    installed.update(app.key for app in apps.APPS)
    assert say(client, f"open {heard}")["text"] == f"Opening {name}!"


def test_a_file_with_that_name_comes_before_a_misheard_app(client, session, settings, opened,
                                                           installed):
    installed.add("cursor")
    _doc(session, settings, "Cursors", None)
    assert say(client, "open cursors")["text"] == "Opening “Cursors”."


def test_open_website(client, opened):
    assert say(client, "open youtube")["text"] == "Opening Youtube."
    assert opened == [("open", "https://www.youtube.com")]


def test_play_on_youtube_and_spotify(client, opened, installed):
    say(client, "play lofi beats on youtube")
    installed.add("spotify")
    say(client, "play arijit singh on spotify")
    assert opened == [
        ("open", "https://www.youtube.com/results?search_query=lofi+beats"),
        ("open", "spotify:search:arijit%20singh"),
    ]


def test_search_engines(client, opened):
    say(client, "search black holes on wikipedia")
    say(client, "search games in google chrome")
    assert opened == [
        ("open", "https://en.wikipedia.org/wiki/Special:Search?search=black+holes"),
        ("open", "https://www.google.com/search?q=games"),
    ]


def test_only_web_links_can_be_opened(opened):
    for url in ("file:///etc/passwd", "javascript:alert(1)", "ssh://x"):
        with pytest.raises(actions.ActionNotAllowed):
            actions.open_url(url)
    assert opened == []


# -- assignments ------------------------------------------------------------------------


def _add(session, title, days, subject=None):
    t = Task(title=title, status=TaskStatus.todo, subject_id=subject,
             due_at=due_from_date(date.today() + timedelta(days=days)))
    session.add(t)
    session.commit()
    return t


def test_whats_due_this_week(client, session):
    _add(session, "DBMS Assignment 2", 3)
    _add(session, "DAA Assignment II", 20)
    reply = say(client, "what's due this week?")
    assert reply["text"] == "You have 1 thing due this week:"
    assert [t["title"] for t in reply["tasks"]] == ["DBMS Assignment 2"]


@pytest.mark.parametrize("text, says", [
    ("aaj kya due hai", "Aaj 1 cheez due hai:"),
    ("which assignments are due today?", "You have 1 thing due today:"),
])
def test_asking_what_is_due_shows_it_and_adds_nothing(client, session, text, says):
    """A question used to be saved as a new task called "Aaj kya due hai"."""
    _add(session, "DBMS Assignment 2", 0)
    _add(session, "DAA Assignment II", 20)
    reply = say(client, text)
    assert reply["text"] == says
    assert [t["title"] for t in reply["tasks"]] == ["DBMS Assignment 2"]
    assert len(session.exec(select(Task)).all()) == 2


@pytest.mark.parametrize("days, text, says", [
    (3, "what's due this week?",
     "You have 1 thing due this week. 1 more needs your answer on the Assignments page."),
    (3, "is hafte kya due hai?",
     "Is hafte 1 cheez due hai. Aur 1 ke baare mein Assignments page pe batana hai."),
    (20, "what's due this week?",
     "Nothing due this week. Nice! But 1 date still needs your answer on the Assignments page."),
    (20, "is hafte kya due hai?",
     "Is hafte kuch due nahi hai. Badhiya! Bas 1 date ke baare mein Assignments page pe "
     "batana hai."),
])
def test_dates_waiting_for_an_answer_are_a_sentence_of_their_own(client, session, days, text, says):
    """It used to run on from the colon: "Is hafte 1 cheez due hai: Aur 1 ke baare mein ..."."""
    _add(session, "DBMS Assignment 2", days)
    session.add(Task(title="OS Assignment 3", status=TaskStatus.suggested))
    session.commit()
    assert say(client, text)["text"] == says


def test_a_question_without_the_llm_is_not_saved_as_a_task(client, session):
    reply = say(client, "BCS403 ka assignment kab due hai")
    assert reply["text"].startswith("Sorry, yeh samajh nahi aaya")
    assert session.exec(select(Task)).all() == []


def test_nothing_due(client):
    assert say(client, "what's due today")["text"] == "Nothing due today. Nice!"


def test_add_task_by_chat(client, session):
    session.add(Subject(name="Database Management Systems", aliases=["DBMS"]))
    session.commit()
    reply = say(client, "add DBMS mini project due tomorrow")
    task = reply["tasks"][0]
    assert task["title"] == "DBMS mini project"
    assert task["subject"] == "Database Management Systems"
    assert task["due_at"][:10] == (date.today() + timedelta(days=1)).isoformat()
    assert "I'll remind you 5 and 3 days before" in reply["text"]
    from contextos.tasks.service import long_date

    assert f"due {long_date(date.today() + timedelta(days=1))}." in reply["text"]


def test_finish_assignment_by_chat(client, session):
    dbms = Subject(name="Database Management Systems", aliases=["DBMS"])
    session.add(dbms)
    session.commit()
    t = _add(session, "Assignment 2", 3, subject=dbms.id)
    reply = say(client, "I finished the DBMS assignment")
    assert reply["text"] == "Nice work! I've marked “Assignment 2” as finished."
    session.refresh(t)
    assert t.status == TaskStatus.done


def test_ambiguous_finish_asks_which(client, session):
    _add(session, "DBMS Assignment 1", 3)
    _add(session, "DBMS Assignment 2", 5)
    reply = say(client, "finished the dbms assignment")
    assert reply["text"] == "Which one did you finish?"
    assert len(reply["tasks"]) == 2


# -- files ------------------------------------------------------------------------------


def _doc(session, settings, title, subject_id, doc_type=DocType.notes):
    path = settings.library_root / f"{title}.pdf"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"%PDF-1.4")
    d = Document(sha256=title, original_path=str(path), current_path=str(path),
                 filename=path.name, title=title, subject_id=subject_id, doc_type=doc_type,
                 status=DocStatus.organized)
    session.add(d)
    session.commit()
    return d


def test_find_and_open_files(client, session, settings, opened):
    dbms = Subject(name="Database Management Systems", aliases=["DBMS"])
    session.add(dbms)
    session.commit()
    _doc(session, settings, "Module 3", dbms.id)
    _doc(session, settings, "Module 4", dbms.id)
    _doc(session, settings, "DBMS 2024", dbms.id, DocType.question_paper)

    reply = say(client, "find my DBMS notes")
    assert sorted(f["title"] for f in reply["files"]) == ["Module 3", "Module 4"]

    reply = say(client, "open my dbms question paper")
    assert reply["text"] == "Opening “DBMS 2024”."
    assert opened[0][1].endswith("DBMS 2024.pdf")

    reply = say(client, "mera DBMS ka question paper kholo")
    assert reply["text"] == "“DBMS 2024” khul rahi hai."
    assert opened[1][1].endswith("DBMS 2024.pdf")


def test_organise_starts_a_scan(client, monkeypatch):
    from contextos.ingest import jobs

    monkeypatch.setattr(jobs.scan_job, "request", lambda **kw: True)
    assert say(client, "organise my files")["text"].startswith("On it!")


# -- conversation & the LLM -----------------------------------------------------------------


def test_whats_new_gives_the_briefing(client, session):
    _add(session, "DBMS Assignment 2", 1)
    assert "DBMS Assignment 2" in say(client, "what's new")["text"]


def test_the_time_and_the_date_are_answered_apart(client):
    assert re.fullmatch(r"It's \d{1,2}:\d\d [AP]M\.", say(client, "what time is it")["text"])
    assert re.fullmatch(r"Abhi \d{1,2}:\d\d [AP]M ho rahe hain\.",
                        say(client, "kitne baje hain")["text"])
    today = long_date(datetime.now())
    assert say(client, "what's the date today")["text"] == f"It's {today}."
    assert say(client, "aaj kya date hai")["text"] == f"Aaj {today} hai."


def test_unknown_request_without_llm_offers_suggestions(client):
    reply = say(client, "what is a deadlock")
    assert "not sure" in reply["text"] and reply["suggestions"]


def test_llm_answers_study_questions(client):
    llm.set_llm(FakeLLM({"reply": "A deadlock is when processes wait on each other forever.",
                         "action": "none"}))
    reply = say(client, "what is a deadlock")
    assert reply["text"].startswith("A deadlock is") and reply["by"] == "fake"


def test_llm_can_choose_an_action_and_kubo_reports_the_real_result(client, opened):
    llm.set_llm(FakeLLM({"reply": "Done! I played it.", "action": "play",
                         "target": "rain sounds", "where": "youtube"}))
    reply = say(client, "I can't focus, put something calming on")
    assert reply["text"] == "Here's “rain sounds” on YouTube. Pick one to start it."
    assert opened == [("open", "https://www.youtube.com/results?search_query=rain+sounds")]


def test_vague_follow_up_goes_to_the_llm_with_history(client, opened):
    fake = FakeLLM({"reply": "Searching!", "action": "search", "target": "black holes",
                    "where": "wikipedia"})
    llm.set_llm(fake)
    fake.reply = {"reply": "Black holes are regions of spacetime...", "action": "none"}
    say(client, "tell me about black holes")
    fake.reply = {"reply": "Searching!", "action": "search", "target": "black holes",
                  "where": "wikipedia"}
    say(client, "search me this on wikipedia")
    assert "Student: tell me about black holes" in fake.prompts[-1]
    assert opened == [("open", "https://en.wikipedia.org/wiki/Special:Search?search=black+holes")]


@pytest.mark.parametrize("kind, says", [
    ("busy", "Google's AI is overloaded right now"),
    ("quota", "my free AI quota is used up"),
])
def test_llm_trouble_says_what_really_happened(client, kind, says):
    from contextos.llm import LLMUnavailable

    llm.set_llm(FakeLLM(LLMUnavailable("no model could answer", kind=kind)))
    reply = say(client, "what is a deadlock")
    assert says in reply["text"] and reply["suggestions"]


def test_rules_never_spend_llm_quota(client, opened):
    fake = FakeLLM({"reply": "x", "action": "none"})
    llm.set_llm(fake)
    say(client, "open youtube")
    say(client, "what's due this week")
    assert fake.prompts == []


def test_history_and_clear(client, opened):
    say(client, "open youtube")
    history = client.get("/api/chat").json()
    assert [(m["role"], m["text"]) for m in history] == [
        ("user", "open youtube"), ("kubo", "Opening Youtube.")]
    assert history[1]["actions"][0]["label"] == "Opened Youtube"
    assert client.delete("/api/chat").status_code == 204
    assert client.get("/api/chat").json() == []


def test_task_cards_show_current_state(client, session):
    t = _add(session, "OS Lab", 2)
    say(client, "my assignments")
    t.status = TaskStatus.done
    session.add(t)
    session.commit()
    assert client.get("/api/chat").json()[-1]["tasks"][0]["status"] == "done"


def test_empty_message_is_rejected(client):
    assert client.post("/api/chat", json={"text": "   "}).status_code == 422


def test_chat_saves_both_messages(client, session):
    from contextos.models import ChatMessage

    say(client, "thanks")
    assert [m.role for m in session.exec(select(ChatMessage))] == ["user", "kubo"]


def test_every_rule_ignores_case():
    assert [name for name, p in [*SMALL_TALK, *RULES] if not p.flags & re.I] == []


# -- music: the right app, typos, moods and corrections --------------------------------


def test_music_goes_to_spotify_when_it_is_installed(client, opened, installed):
    installed.add("spotify")
    say(client, "play lofi")
    assert opened == [("open", "spotify:search:lofi")]


def test_music_goes_to_youtube_without_spotify(client, opened, installed):
    say(client, "play lofi")
    assert opened == [("open", "https://www.youtube.com/results?search_query=lofi")]


def test_videos_go_to_youtube_even_with_spotify(client, opened, installed):
    installed.add("spotify")
    say(client, "play dijkstra algorithm lecture")
    assert opened[0][1].startswith("https://www.youtube.com/results?search_query=dijkstra")


def test_typo_in_the_app_name_still_means_spotify(client, opened, installed):
    installed.add("spotify")
    reply = say(client, "play something nice in spotigfy")
    assert opened == [("open", "spotify:search:chill%20vibes")]
    assert reply["text"].startswith("Opening “chill vibes” in Spotify")


@pytest.mark.parametrize("said, query", [
    ("something nice", "chill vibes"), ("some music", "chill vibes"),
    ("music for studying", "deep focus"), ("something happy", "happy hits"),
    ("lofi", "lofi"), ("arijit singh", "arijit singh"),
])
def test_moods_become_real_searches(said, query):
    from contextos.agent.music import music_query

    assert music_query(said) == query


def test_correction_repeats_the_last_request_on_the_right_app(client, opened, installed):
    installed.add("spotify")
    say(client, "play lofi beats on youtube")
    reply = say(client, "not on youtube i want start in spotify")
    assert opened[-1] == ("open", "spotify:search:lofi%20beats")
    assert reply["text"].startswith("Opening “lofi beats” in Spotify")


def test_search_correction(client, opened):
    say(client, "search black holes")
    say(client, "no, on wikipedia")
    assert opened[-1] == ("open",
                          "https://en.wikipedia.org/wiki/Special:Search?search=black+holes")


def test_open_spotify_is_not_a_correction(client, opened, installed):
    installed.add("spotify")
    say(client, "play lofi on youtube")
    say(client, "open spotify")
    assert opened[-1] == ("spawn", "/usr/bin/spotify")  # just opens the app


def test_correction_with_nothing_to_correct_is_not_guessed(client, opened):
    fake = FakeLLM({"reply": "What should I put on?", "action": "none"})
    llm.set_llm(fake)
    reply = say(client, "on spotify instead")
    assert opened == [] and reply["text"] == "What should I put on?"


# -- misheard names ("Harry Styles" heard as "hairstyle") ------------------------------


def test_misheard_artist_is_understood(client, opened, installed):
    installed.add("spotify")
    llm.set_llm(FakeLLM({"query": "Harry Styles"}))
    reply = say(client, "can you like play hairstyle in spotify")
    assert opened == [("open", "spotify:search:Harry%20Styles")]
    assert reply["text"].startswith("Opening “Harry Styles” in Spotify (I heard “hairstyle”)")


def test_correct_names_get_no_i_heard_note(client, opened, installed):
    installed.add("spotify")
    llm.set_llm(FakeLLM({"query": "Arijit Singh"}))
    reply = say(client, "play arijit singh")
    assert opened == [("open", "spotify:search:Arijit%20Singh")]
    assert "I heard" not in reply["text"]


def test_genres_and_moods_never_spend_ai_quota(client, opened, installed):
    installed.add("spotify")
    fake = FakeLLM({"query": "should not be used"})
    llm.set_llm(fake)
    for said in ("play lofi", "play something nice", "play hindi songs", "play rain sounds"):
        say(client, said)
    assert fake.prompts == []


def test_ai_trouble_plays_what_was_said(client, opened, installed):
    from contextos.llm import LLMUnavailable

    installed.add("spotify")
    llm.set_llm(FakeLLM(LLMUnavailable("busy", kind="busy")))
    reply = say(client, "play hairstyle on spotify")
    assert opened == [("open", "spotify:search:hairstyle")]
    assert "I heard" not in reply["text"]


def test_a_rambling_ai_answer_is_ignored():
    from contextos.agent.music import resolve_name

    rambling = FakeLLM({"query": "I think you might mean the British singer Harry Styles, "
                                 "who rose to fame with One Direction and later went solo"})
    assert resolve_name("hairstyle", rambling) == "hairstyle"


def test_a_correction_does_not_check_the_name_again(client, opened, installed):
    installed.add("spotify")
    fake = FakeLLM({"query": "Harry Styles"})
    llm.set_llm(fake)
    say(client, "play hairstyle on youtube")
    calls = len(fake.prompts)
    say(client, "not on youtube, on spotify")
    assert opened[-1] == ("open", "spotify:search:Harry%20Styles")
    assert len(fake.prompts) == calls  # no second lookup


@pytest.mark.parametrize("query, generic", [
    ("lofi", True), ("hindi songs", True), ("chill vibes", True), ("90s bollywood", True),
    ("hairstyle", False), ("arijit singh", False), ("watermelon sugar", False),
])
def test_is_generic(query, generic):
    from contextos.agent.music import is_generic

    assert is_generic(query) is generic


# -- "it", steps and context: doing what was asked, start to finish ---------------------


@pytest.fixture
def extension(monkeypatch):
    """Pretend Kubo for Chrome is installed; records which sites "open it" was asked for."""
    from contextos import browser

    asked: list[str] = []

    def open_first(site):
        asked.append(site)
        return {"ok": True, "title": "PODCAST OF THE DECADE | CARRYMINATI",
                "url": "https://www.youtube.com/watch?v=abc"}

    monkeypatch.setattr(browser.bridge, "open_first", open_first)
    return asked


def test_the_three_step_request_from_the_screenshot(client, opened, extension):
    reply = say(client, "first open youtube and then search carryminati pacify and then "
                        "open the first video you see in that")
    assert opened == [
        ("open", "https://www.youtube.com"),
        ("open", "https://www.youtube.com/results?search_query=carryminati+pacify"),
    ]
    assert extension == ["youtube.com"]
    assert reply["text"].splitlines() == [
        "Opening Youtube.",
        "Searching YouTube for “carryminati pacify”.",
        "Opening “PODCAST OF THE DECADE | CARRYMINATI”.",
    ]
    assert [a["ok"] for a in reply["actions"]] == [True, True, True]


def test_without_the_extension_kubo_says_what_it_cannot_do(client, opened):
    reply = say(client, "search carryminati on youtube and then open the first video")
    assert len(opened) == 1  # the search happened
    assert "I can't see the results page myself" in reply["text"]
    assert "Kubo for Chrome" in reply["text"]


def test_after_opening_youtube_a_plain_search_happens_there(client, opened):
    say(client, "open youtube")
    say(client, "search carryminati")
    assert opened[-1] == ("open", "https://www.youtube.com/results?search_query=carryminati")


def test_a_separate_search_after_music_still_goes_to_google(client, opened):
    say(client, "play lofi on youtube")
    say(client, "search black holes")
    assert opened[-1] == ("open", "https://www.google.com/search?q=black+holes")


def test_open_the_first_after_a_search(client, opened, extension):
    say(client, "search carryminati on youtube")
    reply = say(client, "open the first")
    assert reply["text"] == "Opening “PODCAST OF THE DECADE | CARRYMINATI”."
    assert extension == ["youtube.com"]


def test_open_it_opens_the_file_just_found(client, session, settings, opened):
    dbms = Subject(name="Database Management Systems", aliases=["DBMS"])
    session.add(dbms)
    session.commit()
    _doc(session, settings, "Module 3", dbms.id)
    _doc(session, settings, "Module 4", dbms.id)
    say(client, "find my DBMS notes")
    reply = say(client, "open it")
    assert reply["text"] == "Opening “Module 3”."
    assert opened[-1][1].endswith("Module 3.pdf")


def test_mark_it_done_after_seeing_one_assignment(client, session):
    t = _add(session, "OS Lab", 2)
    say(client, "what's due this week")
    reply = say(client, "mark it as done")
    assert reply["text"] == "Nice work! I've marked “OS Lab” as finished."
    session.refresh(t)
    assert t.status == TaskStatus.done


def test_play_the_first_one_in_spotify_is_honest(client, opened, installed):
    installed.add("spotify")
    say(client, "play lofi")
    reply = say(client, "play the first one")
    assert reply["text"].startswith("Pick a song in Spotify's results")


def test_the_ai_can_choose_open_result_too(client, opened, extension):
    say(client, "search carryminati on youtube")
    llm.set_llm(FakeLLM({"reply": "On it!", "action": "open_result"}))
    reply = say(client, "go ahead and put that podcast on")
    assert reply["text"] == "Opening “PODCAST OF THE DECADE | CARRYMINATI”."


@pytest.mark.parametrize("claim", [
    "Got it! Opening the first video for you right now.",
    "Sure, playing it now!",
    "I've opened it for you.",
    # The same claims in Hinglish.
    "Spotify khol diya!", "Theek hai, gaana chala raha hoon.", "Bas, abhi search kar deti hoon.",
])
def test_kubo_never_claims_an_action_it_did_not_take(client, claim):
    llm.set_llm(FakeLLM({"reply": claim, "action": "none"}))
    reply = say(client, "do the thing with the video")
    assert reply["text"] == "Sorry, I can't do that part myself yet."


def test_honest_questions_are_not_mistaken_for_claims(client):
    llm.set_llm(FakeLLM({"reply": "Which video should I open?", "action": "none"}))
    assert say(client, "open the other one")["text"] == "Which video should I open?"
    # A question about doing it, and advice, are not claims either.
    for honest in ("Kaunsa video khol doon?", "Spotify khol diya kya?",
                   "Sabse chhota chapter uthao, ho jayega."):
        llm.set_llm(FakeLLM({"reply": honest, "action": "none"}))
        assert say(client, "woh doosra wala")["text"] == honest


@pytest.mark.parametrize("text, wants, not_wants", [
    ("what is a deadlock", "answer in English", "Devanagari"),
    ("deadlock kya hota hai", "They wrote in Hinglish", "answer in English"),
    ("डेडलॉक क्या होता है", "Devanagari", "They wrote in Hinglish"),
])
def test_the_ai_is_told_to_answer_in_the_language_used(client, text, wants, not_wants):
    """One language's rules and examples at a time: a small model given both answers
    English in Hinglish."""
    fake = FakeLLM({"reply": "Two programs, each waiting for the other.", "action": "none"})
    llm.set_llm(fake)
    say(client, text)
    assert wants in fake.systems[0] and not_wants not in fake.systems[0]
    assert "neither male nor female" in fake.systems[0] or wants == "answer in English"


def test_the_ai_keeps_the_language_of_the_conversation(client):
    fake = FakeLLM({"reply": "Theek hai.", "action": "none"})
    llm.set_llm(fake)
    say(client, "yaar deadlock samajh nahi aaya")
    say(client, "ok next")  # belongs to no language: carry on in Hinglish
    assert "They wrote in Hinglish" in fake.systems[-1]


def test_ai_trouble_is_explained_in_hinglish_too(client):
    llm.set_llm(FakeLLM(llm.LLMUnavailable("no model could answer", kind="busy")))
    reply = say(client, "yaar deadlock samajh nahi aaya")
    assert reply["text"].startswith("Sorry, Google ka AI abhi bahut busy hai")


def test_a_failed_step_stops_the_rest(client, monkeypatch, opened):
    def broken(app):
        raise actions.LaunchFailed("it crashed")

    monkeypatch.setattr(actions, "launch_app", broken)
    reply = say(client, "open discord and then search memes")
    assert opened == []  # the search never ran
    assert reply["text"].endswith("I stopped there, so I didn't do: search memes.")
