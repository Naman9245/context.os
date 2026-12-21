"""Model downloads with consent (F1.10): resumable, checked, removable.

A download starts only from the API, after the student agreed to the name, size,
source and licence shown in the app. Each runs in its own thread. A file goes to
`<name>.part` first and resumes where it stopped (an HTTP Range request); only a
file whose size and hash match the catalogue is moved into place. A model is
ready when every file is, and its `ready.json` says so. Everything lives in
DATA_DIR/models/<model id>, and Settings can remove it again.
"""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from contextos.voice.catalog import MODELS, ModelFile, ModelInfo

log = logging.getLogger("contextos.voice")

READY = "ready.json"
SPARE_BYTES = 100 * 1024 * 1024  # keep this much disk free after a download


class DownloadError(Exception):
    """A download that cannot go on: the message is said to the student as is."""


class _Cancelled(Exception):
    pass


@dataclass
class _Job:
    model_id: str
    total: int
    done: int = 0
    state: str = "downloading"  # downloading | failed | cancelled
    error: str | None = None
    cancel: threading.Event = field(default_factory=threading.Event)
    thread: threading.Thread | None = None


def file_ok(path: Path, f: ModelFile) -> bool:
    """The file has the catalogue's size and hash."""
    if not path.is_file() or path.stat().st_size != f.size:
        return False
    if f.sha256:
        h, want = hashlib.sha256(), f.sha256
    elif f.md5:
        h, want = hashlib.md5(usedforsecurity=False), f.md5
    elif f.git_sha1:
        h, want = hashlib.sha1(b"blob %d\0" % f.size, usedforsecurity=False), f.git_sha1
    else:
        return True
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest() == want


def _client():
    import httpx

    return httpx.Client(follow_redirects=True, headers={"User-Agent": "ContextOS"},
                        timeout=httpx.Timeout(30.0, read=60.0))


class Downloads:
    def __init__(self, root: Path, *, client_factory: Callable | None = None,
                 catalog: dict[str, ModelInfo] | None = None,
                 on_removed: Callable[[str], None] | None = None):
        self.root = root
        self.catalog = catalog if catalog is not None else MODELS
        self._client_factory = client_factory or _client
        self._jobs: dict[str, _Job] = {}
        self._lock = threading.Lock()
        self.on_removed = on_removed  # the voice service lets go of a removed model
        self.on_ready: Callable[[str], None] | None = None  # the set-up waits for its models

    # -- what is there ------------------------------------------------------------

    def info(self, model_id: str) -> ModelInfo:
        try:
            return self.catalog[model_id]
        except KeyError:
            raise DownloadError(f"There is no model called {model_id!r}.") from None

    def folder(self, model_id: str) -> Path:
        return self.root / self.info(model_id).id

    def ready(self, model_id: str) -> bool:
        if model_id not in self.catalog:
            return False
        info = self.catalog[model_id]
        folder = self.root / info.id
        return (folder / READY).is_file() and all(
            (folder / f.name).is_file() and (folder / f.name).stat().st_size == f.size
            for f in info.files)

    def path(self, model_id: str) -> Path | None:
        """The model's folder, if it is ready to use."""
        return self.folder(model_id) if self.ready(model_id) else None

    def _on_disk(self, info: ModelInfo) -> int:
        folder = self.root / info.id
        total = 0
        for f in info.files:
            for p in (folder / f.name, folder / f"{f.name}.part"):
                if p.is_file():
                    total += min(p.stat().st_size, f.size)
                    break
        return total

    def status(self, model_id: str) -> dict:
        info = self.info(model_id)
        with self._lock:
            job = self._jobs.get(info.id)
        if job is not None and job.state == "downloading":
            return {"state": "downloading", "done": job.done, "total": job.total, "error": None}
        if self.ready(info.id):
            return {"state": "ready", "done": info.size, "total": info.size, "error": None}
        done = self._on_disk(info)
        if job is not None:  # failed or cancelled: say so, with what is kept for a resume
            return {"state": job.state, "done": done, "total": info.size, "error": job.error}
        return {"state": "paused" if done else "absent", "done": done, "total": info.size,
                "error": None}

    # -- download, cancel, remove ---------------------------------------------------------

    def start(self, model_id: str) -> dict:
        info = self.info(model_id)
        with self._lock:
            job = self._jobs.get(info.id)
            running = job is not None and job.state == "downloading"
            if not running and not self.ready(info.id):
                job = _Job(info.id, total=info.size, done=self._on_disk(info))
                self._jobs[info.id] = job
                job.thread = threading.Thread(target=self._run, args=(job, info),
                                              name=f"download-{info.id}", daemon=True)
                job.thread.start()
        return self.status(info.id)  # outside the lock: it takes the lock itself

    def cancel(self, model_id: str) -> dict:
        with self._lock:
            job = self._jobs.get(self.info(model_id).id)
        if job is not None and job.state == "downloading":
            job.cancel.set()
            if job.thread is not None:
                job.thread.join(timeout=10)
        return self.status(model_id)

    def remove(self, model_id: str) -> None:
        """Delete a downloaded (or half-downloaded) model. Only ever inside
        DATA_DIR/models: these are Kubo's own files, never the student's."""
        info = self.info(model_id)
        self.cancel(info.id)
        folder = (self.root / info.id).resolve()
        if not folder.is_relative_to(self.root.resolve()):
            raise DownloadError("That folder is not one of Kubo's models.")
        if folder.exists():
            shutil.rmtree(folder)
        with self._lock:
            self._jobs.pop(info.id, None)
        if self.on_removed:
            self.on_removed(info.id)

    def wait(self, model_id: str, timeout: float = 30) -> dict:
        with self._lock:
            job = self._jobs.get(model_id)
        if job is not None and job.thread is not None:
            job.thread.join(timeout)
        return self.status(model_id)

    # -- the work --------------------------------------------------------------------------

    def _run(self, job: _Job, info: ModelInfo) -> None:
        if self._get(job, info) and self.on_ready:
            try:
                self.on_ready(info.id)
            except Exception:
                log.exception("the %s model arrived, but Kubo couldn't switch to it", info.id)

    def _get(self, job: _Job, info: ModelInfo) -> bool:
        """Download every file; whether the model is ready now."""
        folder = self.root / info.id
        try:
            folder.mkdir(parents=True, exist_ok=True)
            needed = info.size - job.done + SPARE_BYTES
            free = shutil.disk_usage(folder).free
            if free < needed:
                raise DownloadError(
                    f"Not enough free space: {info.title} needs {needed // 2**20} MB more, "
                    f"and the disk has {free // 2**20} MB.")
            with self._client_factory() as client:
                before = 0
                for f in info.files:
                    target = folder / f.name
                    if target.is_file() and target.stat().st_size == f.size:
                        before += f.size  # checked when it was saved
                        continue
                    self._fetch(client, job, f, target, before)
                    before += f.size
            (folder / READY).write_text(json.dumps({
                "id": info.id, "files": [f.name for f in info.files],
                "at": datetime.now(UTC).isoformat(timespec="seconds")}))
            log.info("downloaded the %s model (%d MB)", info.id, info.size // 2**20)
            with self._lock:
                self._jobs.pop(info.id, None)
            return True
        except _Cancelled:
            job.state = "cancelled"
            log.info("download of %s paused by the student", info.id)
        except DownloadError as e:
            job.state, job.error = "failed", str(e)
            log.warning("download of %s failed: %s", info.id, e)
        except Exception as e:  # noqa: BLE001 - a thread must report, never die silently
            job.state = "failed"
            job.error = "The download stopped. Press Download to try again; it resumes."
            log.warning("download of %s failed: %r", info.id, e)
        return False

    def _fetch(self, client, job: _Job, f: ModelFile, target: Path, before: int) -> None:
        import httpx

        part = target.with_name(f"{target.name}.part")
        have = part.stat().st_size if part.is_file() else 0
        if have > f.size:
            part.unlink()
            have = 0
        if have < f.size:
            headers = {"Range": f"bytes={have}-"} if have else {}
            try:
                with client.stream("GET", f.url, headers=headers) as r:
                    if r.status_code == 206:
                        mode = "ab"
                    elif r.status_code == 200:
                        mode, have = "wb", 0  # the server sent it all from the start
                    elif r.status_code == 416:
                        mode = ""  # we already have every byte
                    else:
                        raise DownloadError(
                            f"The download server answered {r.status_code}. Try again later.")
                    job.done = before + have
                    if mode:
                        with part.open(mode) as out:
                            for chunk in r.iter_bytes():  # as it arrives
                                if job.cancel.is_set():
                                    raise _Cancelled
                                out.write(chunk)
                                job.done += len(chunk)
            except httpx.TransportError as e:
                raise DownloadError("The download stopped: is the internet on? Press "
                                    "Download again and it carries on from where it was.") from e
        if not file_ok(part, f):
            part.unlink(missing_ok=True)
            raise DownloadError("A downloaded file was damaged (its check did not match), "
                                "so it was thrown away. Press Download to try again.")
        part.replace(target)
