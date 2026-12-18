"""F0.7, F0.8, F0.11: the event log, feedback on replies, Stop and the turn's time limit."""

import json
from datetime import UTC, datetime, timedelta

import httpx
from sqlmodel import select

from contextos import events, llm
from contextos.agent import trace
from contextos.models import ChatMessage, Event
from tests.test_classify import FakeLLM
from tests.test_llm import gemini_reply, make_gemini


def send(client, text, **extra):
    return client.post("/api/chat", json={"text": text, **extra})


def test_every_turn_is_in_the_event_log_with_its_stages(client, session):
    reply = send(client, "what time is it", source="voice").json()["reply"]
    event = session.exec(select(Event)).one()
    assert (event.text, event.source, event.route, event.intent, event.outcome) == (
        "what time is it", "voice", "rules", "time", "ok")
    assert event.reply_id == reply["id"]
    assert event.total_ms > 0
    assert [s["stage"] for s in event.stages] == ["rules"]
    assert event.stages[0]["intent"] == "time" and event.stages[0]["ms"] >= 0


def test_an_action_is_a_timed_stage_with_its_result(client, session):
    send(client, "what's due this week")
    event = session.exec(select(Event)).one()
    assert event.intent == "list_tasks"
    act = next(s for s in event.stages if s["stage"] == "act")
    assert act["tool"] == "list_tasks" and act["ok"] is True and "ms" in act


def test_a_request_kubo_cannot_help_with_is_unclear(client, session):
    send(client, "blorp the snorkel")
    assert session.exec(select(Event)).one().outcome == "unclear"


def test_the_ai_stage_records_provider_model_and_each_attempt(client, session):
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(503, json={})  # main model busy: skipped at once
        return gemini_reply(json.dumps({"reply": "A deadlock is a cycle of waiting.",
                                        "action": "none"}))

    provider, _ = make_gemini(handler)
    llm.set_llm(provider)
    reply = send(client, "explain deadlocks to me").json()["reply"]
    assert reply["text"] == "A deadlock is a cycle of waiting."
    event = session.exec(select(Event)).one()
    assert event.route == "ai" and event.ai_requests == 2 and event.intent == "answer"
    ai = next(s for s in event.stages if s["stage"] == "ai")
    assert ai["provider"] == "gemini" and ai["action"] == "none"
    assert [(a["model"], a["ok"]) for a in ai["attempts"]] == [
        ("main-model", False), ("backup-model", True)]
    assert ai["attempts"][0]["error"] == "busy"


def test_no_internet_is_said_plainly(client, session):
    def offline(request):
        raise httpx.ConnectError("no route to host")

    provider, _ = make_gemini(offline)
    llm.set_llm(provider)
    text = send(client, "explain deadlocks to me").json()["reply"]["text"]
    assert "can't reach the internet" in text
    event = session.exec(select(Event)).one()
    assert event.outcome == "failed"
    assert next(s for s in event.stages if s["stage"] == "ai")["error"] == "offline"


def test_a_turn_out_of_time_starts_no_ai_request(client, session, settings):
    settings.chat_turn_seconds = 0.0
    calls = []
    provider, _ = make_gemini(lambda r: calls.append(1) or gemini_reply("{}"))
    llm.set_llm(provider)
    text = send(client, "explain deadlocks to me").json()["reply"]["text"]
    assert "taking too long" in text
    assert calls == []
    assert session.exec(select(Event)).one().outcome == "failed"


def test_stop_ends_the_turn_and_keeps_nothing_but_the_event(client, session):
    class StopsWhileThinking(FakeLLM):
        def complete_json(self, prompt, schema, *, system=""):
            trace.cancel("turn-1")  # the student presses Stop while the AI thinks
            return super().complete_json(prompt, schema, system=system)

    llm.set_llm(StopsWhileThinking({"reply": "Opening YouTube", "action": "open",
                                    "target": "youtube"}))
    r = send(client, "put on something to watch", turn_id="turn-1")
    assert r.status_code == 409 and r.json()["detail"] == "Stopped."
    assert session.exec(select(ChatMessage)).all() == []  # nothing said, nothing opened
    event = session.exec(select(Event)).one()
    assert event.outcome == "stopped" and event.reply_id is None
    assert not trace.is_cancelled("turn-1")  # forgotten once the turn ended


def test_stop_before_the_turn_arrives_still_stops_it(client, session):
    assert client.post("/api/chat/stop", json={"turn_id": "early"}).status_code == 204
    assert send(client, "what's due this week", turn_id="early").status_code == 409
    assert session.exec(select(ChatMessage)).all() == []


def test_feedback_is_saved_on_the_reply_and_its_event(client, session):
    reply = send(client, "what time is it").json()["reply"]
    r = client.post(f"/api/chat/{reply['id']}/feedback", json={"rating": "up"})
    assert r.status_code == 200 and r.json()["feedback"] == "up"
    assert session.exec(select(Event)).one().feedback == "up"
    # It shows again after a reload.
    history = client.get("/api/chat").json()
    assert history[-1]["feedback"] == "up"

    r = client.post(f"/api/chat/{reply['id']}/feedback",
                    json={"correction": "  I wanted the date too  "}).json()
    assert (r["feedback"], r["correction"]) == ("down", "I wanted the date too")
    session.expire_all()
    event = session.exec(select(Event)).one()
    assert (event.feedback, event.correction) == ("down", "I wanted the date too")

    r = client.post(f"/api/chat/{reply['id']}/feedback", json={"rating": None}).json()
    assert r["feedback"] is None and r["correction"] is None


def test_feedback_only_on_kubos_replies(client):
    user = send(client, "what time is it").json()["user"]
    assert client.post(f"/api/chat/{user['id']}/feedback",
                       json={"rating": "up"}).status_code == 404
    assert client.post("/api/chat/999/feedback", json={"rating": "up"}).status_code == 404


def test_settings_lists_exports_and_deletes_the_event_log(client):
    for text in ("what time is it", "hello", "thanks"):
        send(client, text)
    page = client.get("/api/events?limit=2").json()
    assert page["total"] == 3 and page["keep_days"] == 90 and page["max_rows"] == 50_000
    assert [e["text"] for e in page["items"]] == ["thanks", "hello"]  # newest first
    older = client.get(f"/api/events?before_id={page['items'][-1]['id']}").json()["items"]
    assert [e["text"] for e in older] == ["what time is it"]

    r = client.get("/api/events/export")
    assert "attachment" in r.headers["content-disposition"]
    exported = r.json()
    assert [e["text"] for e in exported] == ["what time is it", "hello", "thanks"]

    assert client.delete("/api/events").status_code == 204
    assert client.get("/api/events").json()["total"] == 0
    assert client.get("/api/events/export").json() == []


def test_the_event_log_can_be_turned_off(client, session, settings):
    settings.event_log_enabled = False
    send(client, "what time is it")
    assert session.exec(select(Event)).all() == []


def test_old_and_surplus_events_are_trimmed(session):
    now = datetime.now(UTC)
    for days_ago in (100, 95, 10, 5, 1, 0):
        session.add(Event(text=f"{days_ago} days ago", at=now - timedelta(days=days_ago)))
    session.commit()
    assert events.prune(session, days=90, max_rows=3, now=now) == 3
    assert [e.text for e in session.exec(select(Event).order_by(Event.id))] == [
        "5 days ago", "1 days ago", "0 days ago"]


def test_the_saved_event_can_still_be_read_after_a_trim(engine, monkeypatch):
    """The chat and the orb read the saved event's id; the trim (every 200th event)
    commits again, which left it unreadable and failed that turn."""
    monkeypatch.setattr(events, "PRUNE_EVERY", 1)
    for n in range(3):
        event = events.record(trace.Turn(), text=f"turn {n}", source="orb")
        assert event is not None and event.id == n + 1 and event.text == f"turn {n}"


def test_history_pages_back(client):
    for text in ("hello", "thanks", "what time is it"):
        send(client, text)
    latest = client.get("/api/chat?limit=2").json()
    assert [m["role"] for m in latest] == ["user", "kubo"]
    assert latest[0]["text"] == "what time is it"
    earlier = client.get(f"/api/chat?limit=10&before_id={latest[0]['id']}").json()
    assert [m["text"] for m in earlier if m["role"] == "user"] == ["hello", "thanks"]
