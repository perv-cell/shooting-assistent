"""Запуск: python -m app.web [--port 8765] [--open]."""

from __future__ import annotations

import argparse

from app.web import WEB_HOST, WEB_PORT
from app.web.server import run_server


def main() -> None:
    parser = argparse.ArgumentParser(description="Веб-версия помощника огневой кафедры")
    parser.add_argument("--host", default=WEB_HOST)
    parser.add_argument("--port", type=int, default=WEB_PORT)
    parser.add_argument("--open", action="store_true", help="Открыть браузер")
    args = parser.parse_args()
    run_server(host=args.host, port=args.port, open_browser=args.open)


if __name__ == "__main__":
    main()
