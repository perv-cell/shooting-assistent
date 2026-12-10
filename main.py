#!/usr/bin/env python3
"""Точка входа: Помощник огневой кафедры (без логина / без ПДн на входе)."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from app.config import APP_NAME, ensure_dirs, get_or_create_device_id
from app.db import Database
from app.services.sync_client import SyncClient
from app.ui.entry_dialog import EntryDialog
from app.ui.main_window import MainWindow
from app.ui.styles import apply_theme


def main() -> int:
    ensure_dirs()
    get_or_create_device_id()

    db = Database()
    db.initialize()
    # фиксируем device_id в настройках БД
    if not db.get_setting("device_id"):
        db.set_setting("device_id", get_or_create_device_id())

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    apply_theme(app)

    owner = db.local_owner()
    if not SyncClient(db).online_enabled:
        EntryDialog(db).exec()
    window = MainWindow(db, owner)
    window.showMaximized()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
