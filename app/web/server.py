from __future__ import annotations

import threading
from pathlib import Path
from typing import Optional

from fastapi import FastAPI
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.config import ensure_dirs, get_or_create_device_id
from app.db import Database
from app.web import WEB_HOST, WEB_PORT
from app.web.api import router as api_router

_db: Optional[Database] = None
_server_thread: Optional[threading.Thread] = None
_uvicorn_server = None


def get_database() -> Database:
    global _db
    if _db is None:
        ensure_dirs()
        get_or_create_device_id()
        _db = Database()
        _db.initialize()
        if not _db.get_setting("device_id"):
            _db.set_setting("device_id", get_or_create_device_id())
    return _db


def set_database(db: Database) -> None:
    global _db
    _db = db


def resolve_site_root() -> Path:
    """Каталог многостраничного сайта рядом с репо или внутри app/web/static."""
    here = Path(__file__).resolve().parent
    candidates = [
        here.parents[2].parent / "shooting-assistent-site",  # ~/shooting-assistent-site
        Path.home() / "shooting-assistent-site",
        here / "static",
    ]
    for path in candidates:
        try:
            resolved = path.resolve()
        except OSError:
            continue
        if (resolved / "index.html").exists():
            return resolved
    raise FileNotFoundError(
        "Не найден shooting-assistent-site (ожидается index.html). "
        "Создайте сайт рядом с репозиторием или положите файлы в app/web/static."
    )


def create_app(db: Optional[Database] = None) -> FastAPI:
    if db is not None:
        set_database(db)
    else:
        get_database()

    app = FastAPI(title="Помощник огневой кафедры — Web", docs_url="/api/docs")
    app.include_router(api_router)

    site = resolve_site_root()
    assets = site / "assets"
    pages = site / "pages"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets)), name="assets")
    if pages.is_dir():
        app.mount("/pages", StaticFiles(directory=str(pages), html=True), name="pages")

    @app.get("/")
    def index():
        return FileResponse(site / "index.html")

    @app.get("/app")
    def app_home():
        dash = pages / "dashboard.html"
        if dash.exists():
            return RedirectResponse("/pages/dashboard.html")
        return RedirectResponse("/")

    return app


def run_server(
    host: str = WEB_HOST,
    port: int = WEB_PORT,
    db: Optional[Database] = None,
    open_browser: bool = False,
) -> None:
    import uvicorn

    app = create_app(db)
    if open_browser:
        import webbrowser

        webbrowser.open(f"http://{host}:{port}/pages/dashboard.html")
    uvicorn.run(app, host=host, port=port, log_level="info")


def start_background(
    db: Database,
    host: str = WEB_HOST,
    port: int = WEB_PORT,
) -> str:
    """Запуск uvicorn в фоне (из десктоп-клиента). Возвращает URL."""
    global _server_thread, _uvicorn_server
    import uvicorn

    if _server_thread and _server_thread.is_alive():
        return f"http://{host}:{port}/pages/dashboard.html"

    set_database(db)
    app = create_app(db)
    config = uvicorn.Config(app, host=host, port=port, log_level="warning")
    _uvicorn_server = uvicorn.Server(config)

    def _run() -> None:
        _uvicorn_server.run()

    _server_thread = threading.Thread(target=_run, name="web-ui", daemon=True)
    _server_thread.start()
    return f"http://{host}:{port}/pages/dashboard.html"
