"""Watch the download folders and trigger a scan when a new file lands.

Browsers write a download under a temporary name (.crdownload, .part) and
rename it when it finishes, and some write the final name and keep
appending. Either way a burst of events arrives, so we wait for a few
quiet seconds before scanning.

Subfolders are watched too, down to SCAN_MAX_DEPTH levels like the scan
itself, but never the library: it can sit inside Downloads, and the files the
organiser moves there must not set off another scan.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Iterable
from pathlib import Path

from contextos.ingest.scanner import is_candidate

log = logging.getLogger(__name__)


def restart_watcher(app, settings) -> None:
    """Watch the folders in the settings, in place of what was watched before."""
    old = getattr(app.state, "watcher", None)
    app.state.watcher = None
    if old is not None:
        old.stop()
    if not settings.watch_enabled:
        return
    from contextos.ingest.jobs import scan_job

    try:
        watcher = FolderWatcher(settings.watch_dirs, scan_job.request,
                                max_depth=settings.scan_max_depth,
                                exclude=[settings.library_root])
        if watcher.start():
            app.state.watcher = watcher
    except ImportError:
        log.warning("watchdog not installed - folder watching is off "
                    '(pip install -e ".[ingest]")')


class FolderWatcher:
    def __init__(self, folders: list[Path], on_change: Callable[[], object],
                 debounce_seconds: float = 3.0, *, max_depth: int = 0,
                 exclude: Iterable[Path] = ()):
        self.folders = [f.resolve() for f in folders if f.is_dir()]
        self.on_change = on_change
        self.debounce_seconds = debounce_seconds
        self.max_depth = max(0, max_depth)
        self.exclude = [e.resolve() for e in exclude]
        self._timer: threading.Timer | None = None
        self._lock = threading.Lock()
        self._observer = None

    def wanted(self, path: Path) -> bool:
        """A file the scan would pick up: within max_depth of a watched folder,
        and not inside the library."""
        path = path.resolve()
        if any(path.is_relative_to(e) for e in self.exclude):
            return False
        for folder in self.folders:
            if path.is_relative_to(folder):
                return len(path.parent.parts) - len(folder.parts) <= self.max_depth
        return False

    def _poke(self, path: str) -> None:
        if not is_candidate(Path(path)) or not self.wanted(Path(path)):
            return
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
            self._timer = threading.Timer(self.debounce_seconds, self.on_change)
            self._timer.daemon = True
            self._timer.start()

    def start(self) -> bool:
        if not self.folders:
            return False
        from watchdog.events import FileSystemEventHandler
        from watchdog.observers import Observer

        watcher = self

        class Handler(FileSystemEventHandler):
            def on_created(self, event):
                if not event.is_directory:
                    watcher._poke(event.src_path)

            def on_modified(self, event):
                if not event.is_directory:
                    watcher._poke(event.src_path)

            def on_moved(self, event):
                if not event.is_directory:
                    watcher._poke(event.dest_path)

        observer = Observer()
        for folder in self.folders:
            observer.schedule(Handler(), str(folder), recursive=self.max_depth > 0)
        observer.daemon = True
        observer.start()
        self._observer = observer
        log.info("watching %d folder(s), %d level(s) deep", len(self.folders), self.max_depth)
        return True

    @property
    def running(self) -> bool:
        return self._observer is not None

    def stop(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
        if self._observer is not None:
            self._observer.stop()
            self._observer.join(timeout=5)
            self._observer = None
