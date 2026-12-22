"""F0 bedrock: friendly errors with ids, the log file, request timing, Diagnostics,
starting without a console, and the 04b odds and ends."""

import logging
import logging.handlers
import re
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from contextos import errors, llm, logs, monitor
from contextos.config import BACKEND_DIR, ENV_FILES, Settings
from contextos.ingest import ocr
from contextos.ingest.watcher import FolderWatcher
from contextos.main import create_app
from tests.makefiles import make_pdf


def log_text(settings) -> str:
    logs.close()  # flush
    return logs.log_path(settings.data_dir).read_text(encoding="utf-8")


@pytest.fixture
def app_with_test_routes(engine):
    app = create_app()

    def boom() -> None:
        raise ZeroDivisionError("the tests asked for it")

    def note() -> dict:
        logging.getLogger("contextos.test").info("inside the endpoint")
        return {"ok": True}

    # POST, so the frontend's catch-all GET route does not get there first.
    app.add_api_route("/api/test/boom", boom, methods=["POST"])
    app.add_api_route("/api/test/note", note, methods=["POST"])
    return app


def test_an_unexpected_error_is_friendly_and_its_trace_is_logged_under_the_id(
        app_with_test_routes, settings):
    with TestClient(app_with_test_routes, base_url="http://127.0.0.1:8000",
                    raise_server_exceptions=False) as client:
        r = client.post("/api/test/boom")
        assert r.status_code == 500
        body = r.json()
        assert re.fullmatch(r"[0-9a-f]{6}", body["error_id"])
        assert body["detail"] == (f"Something went wrong (error {body['error_id']}). "
                                  "Kubo kept a note.")
        assert "Traceback" not in r.text and "ZeroDivision" not in r.text
        # Diagnostics lists it, with the same id.
        listed = client.get("/api/diagnostics").json()["errors"]
        assert listed[0]["error_id"] == body["error_id"]
        assert listed[0]["kind"] == "ZeroDivisionError"
        assert listed[0]["where"] == "POST /api/test/boom"

    text = log_text(settings)
    line = next(ln for ln in text.splitlines() if f"err={body['error_id']}" in ln)
    assert "unexpected error on POST /api/test/boom" in line
    after = text[text.index(line):]
    assert "Traceback" in after and "ZeroDivisionError: the tests asked for it" in after


def test_expected_errors_keep_their_own_messages(client):
    r = client.post("/api/files/9999/open")
    assert r.status_code == 404
    assert r.json() == {"detail": "document not found"}


def test_every_request_has_an_id_that_its_log_lines_carry(app_with_test_routes, settings):
    with TestClient(app_with_test_routes, base_url="http://127.0.0.1:8000") as client:
        r = client.post("/api/test/note")
        rid = r.headers["x-request-id"]
    assert re.fullmatch(r"[0-9a-f]{6}", rid)
    line = next(ln for ln in log_text(settings).splitlines() if "inside the endpoint" in ln)
    assert f"req={rid}" in line and "err=-" in line


def test_requests_are_timed_by_route_pattern_and_slow_ones_logged(client, settings,
                                                                    monkeypatch):
    monitor.timings.clear()
    monkeypatch.setattr(monitor, "SLOW_MS", 0.0)
    client.patch("/api/tasks/12345", json={"title": "x"})
    timing = monitor.timings.all()[-1]
    assert (timing.method, timing.route, timing.status) == ("PATCH", "/api/tasks/{task_id}", 404)
    assert timing.ms >= 0
    assert "slow request: PATCH /api/tasks/{task_id}" in log_text(settings)


def test_percentiles():
    assert monitor.percentile([], 95) is None
    values = list(range(1, 101))
    assert monitor.percentile(values, 50) == 50
    assert monitor.percentile(values, 95) == 95
    assert monitor.percentile([7.0], 95) == 7.0


def test_the_log_rotates_at_two_megabytes_keeping_five_files(settings):
    path = logs.setup(settings.data_dir, console=False)
    handler = next(h for h in logging.getLogger().handlers
                   if isinstance(h, logging.handlers.RotatingFileHandler))
    assert (handler.maxBytes, handler.backupCount) == (2 * 1024 * 1024, 4)
    assert path == settings.data_dir / "logs" / "contextos.log"
    logs.close()


def test_redact_removes_keys_and_the_home_folder(settings):
    settings.gemini_api_key = "AIzaSyD-this-is-my-secret-key-1234567890"
    home = str(Path.home())
    text = (f"HTTP 400 for key={settings.gemini_api_key} at {home}\\notes.pdf, "
            "token: gsk_abcdefghijklmnopqrstuvwxyz")
    clean = errors.redact(text)
    assert settings.gemini_api_key not in clean and "gsk_" not in clean
    assert home not in clean and "~" in clean
    assert len(errors.redact("x" * 1000)) == 300


def test_errors_from_the_app_are_logged_and_listed(client, settings):
    r = client.post("/api/errors", json={"error_id": "a1b2c3", "where": "/files",
                                         "kind": "TypeError", "message": "x is undefined",
                                         "stack": "at Files (Files.tsx:10)"})
    assert r.status_code == 204
    assert client.post("/api/errors", json={"error_id": "not-an-id", "where": "/"}
                       ).status_code == 422
    listed = client.get("/api/diagnostics").json()["errors"]
    assert listed[0]["error_id"] == "a1b2c3" and listed[0]["source"] == "app"
    assert "err=a1b2c3" in log_text(settings)


def test_diagnostics_report_has_no_keys(client, settings):
    settings.llm_provider = "none"
    settings.gemini_api_key = "AIzaSyD-this-is-my-secret-key-1234567890"
    errors.keep("abcdef", source="server", where="GET /api/x", kind="LLMError",
                message=f"HTTP 400 with {settings.gemini_api_key}")
    info = client.get("/api/diagnostics").json()
    assert info["version"] and info["database"]["ok"] is True
    assert "abcdef" in info["report"]
    assert settings.gemini_api_key not in info["report"]
    assert settings.gemini_api_key not in str(info)
    assert info["requests"]["count"] >= 1


def test_checking_the_ai_when_it_is_off(client):
    r = client.post("/api/diagnostics/check-ai").json()
    assert r["ok"] is False and "off" in r["message"]


def test_a_missing_ai_key_leaves_everything_working_and_says_why(client, settings, monkeypatch):
    """LLM_PROVIDER=gemini with no key used to fail every chat message, every scan and
    Diagnostics."""
    settings.llm_provider, settings.gemini_api_key = "gemini", ""
    monkeypatch.setattr(llm, "_built", False)  # so the AI is built from the settings

    def ask(text: str) -> str:
        r = client.post("/api/chat", json={"text": text})
        assert r.status_code == 200, r.text
        return r.json()["reply"]["text"]

    assert "Added" in ask("Maths assignment due Friday")
    assert "Settings" in ask("explain deadlock")
    task = client.get("/api/tasks").json()[0]
    assert client.post(f"/api/tasks/{task['id']}/steps/generate").status_code == 200

    make_pdf(settings.watch_dirs[0] / "DBMS Assignment 2.pdf", "DBMS Assignment 2: normalisation")
    scan = client.post("/api/organize/scan?wait=true").json()
    assert scan["error"] is None and scan["pending"] == 1

    health = client.get("/api/health").json()
    assert (health["llm_provider"], health["llm_model"]) == ("none", None)
    assert "GEMINI_API_KEY" in health["llm_problem"]
    info = client.get("/api/diagnostics").json()
    assert info["ai"]["provider"] == "none" and "GEMINI_API_KEY" in info["report"]
    check = client.post("/api/diagnostics/check-ai").json()
    assert check["ok"] is False and "GEMINI_API_KEY" in check["message"]


def test_health_says_how_to_install_ocr_and_which_port(client, settings):
    h = client.get("/api/health").json()
    assert h["system"] in ("windows", "linux", "mac")
    assert h["ocr_install"] == ocr.install_hint()
    assert h["port"] == settings.port and h["extension_port"] == 8000
    assert h["db_ok"] is True


def test_a_port_other_than_8000_is_warned_about(engine, settings):
    settings.port = 8123
    with TestClient(create_app(), base_url="http://127.0.0.1:8123"):
        pass
    assert "only connects to port 8000" in log_text(settings)


# -- starting without a console (pythonw) ----------------------------------------------


def test_without_a_console_stdout_and_stderr_go_to_the_log(settings, monkeypatch):
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    assert logs.adopt_missing_streams() is True
    assert sys.stdout.isatty() is False  # what Uvicorn's formatter asks
    logs.setup(settings.data_dir)
    print("hello from print")
    sys.stderr.write("a warning\nsplit over")
    sys.stderr.write(" two writes\n")
    text = log_text(settings)
    assert "stdout: hello from print" in text
    assert "stderr: a warning" in text and "stderr: split over two writes" in text
    assert logs.adopt_missing_streams() is False  # already done


# -- 04b odds and ends ----------------------------------------------------------------------


def test_env_files_backend_first_then_the_current_folder(tmp_path):
    assert ENV_FILES[0] == BACKEND_DIR / ".env" and ENV_FILES[0].is_absolute()
    assert ENV_FILES[1] == Path(".env")
    first, second = tmp_path / "a.env", tmp_path / "b.env"
    first.write_text("PORT=8001\nSCAN_MAX_DEPTH=5\n")
    second.write_text("PORT=8002\n")
    s = Settings(_env_file=(first, second))
    assert (s.port, s.scan_max_depth) == (8002, 5)  # later files win


def test_tesseract_is_found_in_program_files_on_windows(tmp_path, monkeypatch):
    exe = tmp_path / "Programs" / "Tesseract-OCR" / "tesseract.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    monkeypatch.setattr(ocr.shutil, "which", lambda name: None)
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "Programs"))
    monkeypatch.delenv("ProgramFiles(x86)", raising=False)
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    assert ocr.tesseract_cmd("", windows=True) == str(exe)
    assert ocr.tesseract_cmd("", windows=False) is None
    # TESSERACT_CMD wins, and a wrong one says "not available" rather than guessing.
    assert ocr.tesseract_cmd(str(exe), windows=False) == str(exe)
    assert ocr.tesseract_cmd(str(tmp_path / "nope.exe"), windows=True) is None


def test_install_hint_per_system():
    assert ocr.install_hint("Windows") == "winget install UB-Mannheim.TesseractOCR"
    assert ocr.install_hint("Linux") == "sudo apt install tesseract-ocr"
    assert ocr.install_hint("Darwin") == "brew install tesseract"


def test_watcher_reacts_within_the_depth_and_never_inside_the_library(tmp_path):
    downloads = tmp_path / "Downloads"
    library = downloads / "ContextOS"
    library.mkdir(parents=True)
    w = FolderWatcher([downloads], lambda: None, max_depth=2, exclude=[library])
    assert w.wanted(downloads / "notes.pdf")
    assert w.wanted(downloads / "a" / "b" / "notes.pdf")
    assert not w.wanted(downloads / "a" / "b" / "c" / "notes.pdf")
    assert not w.wanted(library / "Sem 4" / "notes.pdf")
    assert not w.wanted(tmp_path / "elsewhere.pdf")
    flat = FolderWatcher([downloads], lambda: None, max_depth=0)
    assert flat.wanted(downloads / "notes.pdf") and not flat.wanted(downloads / "a" / "x.pdf")
