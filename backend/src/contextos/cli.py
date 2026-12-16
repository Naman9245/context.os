"""`contextos` command line."""

from __future__ import annotations

import argparse
import os


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="contextos")
    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="run the API (and the built frontend, if present)")
    serve.add_argument("--host")
    serve.add_argument("--port", type=int)
    serve.add_argument("--reload", action="store_true", help="auto-reload on code changes")

    sub.add_parser("init-db", help="create the database tables")

    args = parser.parse_args(argv)

    if args.command == "serve":
        from contextos import logs

        # Started without a console (pythonw, start on login) there is no stdout or
        # stderr, and Uvicorn would crash writing to them: send them to the log.
        logs.adopt_missing_streams()

        import uvicorn

        from contextos.config import get_settings

        settings = get_settings()
        # The server (and a --reload child, through the environment) must know the
        # port it really runs on: the Chrome extension only knows 8000.
        settings.host = args.host or settings.host
        settings.port = args.port or settings.port
        os.environ.update(HOST=settings.host, PORT=str(settings.port))
        # Log to the file from the first line. With --reload the server runs in a
        # child process that opens the file itself, so this one only prints.
        logs.setup(settings.data_dir, to_file=not args.reload)
        uvicorn.run(
            "contextos.main:app",
            host=settings.host,
            port=settings.port,
            reload=args.reload,
            # Our own logging (logs.py) instead of Uvicorn's, which needs a console.
            # Every request is timed by monitor.py, so Uvicorn's access log is off.
            log_config=None,
            access_log=False,
        )
    elif args.command == "init-db":
        from contextos.db import get_engine, init_db

        init_db()
        print(f"database ready: {get_engine().url}")


if __name__ == "__main__":
    main()
