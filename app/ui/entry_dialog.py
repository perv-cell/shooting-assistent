"""Вход в два слоя: офлайн или личный кабинет преподавателя по ключу."""

from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.config import APP_NAME
from app.db import Database
from app.services.sync_client import (
    SyncClient,
    SyncError,
    friendly_network_error,
    normalize_server_url,
)
from app.ui.async_work import run_async


class EntryDialog(QDialog):
    """Слой 1 — выбор режима. Слой 2 — ключ личного кабинета."""

    def __init__(self, db: Database, parent=None, *, start: str = "choice") -> None:
        super().__init__(parent)
        self.db = db
        self.client = SyncClient(db)
        self._busy = False
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(520, 420)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 22, 18)
        root.setSpacing(12)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._choice_page())
        self.stack.addWidget(self._login_page())
        root.addWidget(self.stack)
        if start in {"key", "login"}:
            self.stack.setCurrentIndex(1)

    def _choice_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(14)

        title = QLabel("Как открыть помощник")
        title.setObjectName("Title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        hint = QLabel(
            "Личный кабинет открывается логином и секретным ключом.\n"
            "Один преподаватель — несколько компьютеров и свои взводы.\n"
            "Офлайн — только этот компьютер, без сервера."
        )
        hint.setObjectName("Subtitle")
        hint.setWordWrap(True)
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(hint)

        by_login = QPushButton("Войти в кабинет")
        by_login.clicked.connect(lambda: self.stack.setCurrentIndex(1))
        by_login.setDefault(True)
        layout.addWidget(by_login)

        offline = QPushButton("Работать офлайн")
        offline.setObjectName("Secondary")
        offline.clicked.connect(self.accept)
        layout.addWidget(offline)
        layout.addStretch(1)
        return page

    def _login_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(10)

        title = QLabel("Логин и ключ")
        title.setObjectName("Title")
        layout.addWidget(title)

        intro = QLabel(
            "Нужны оба значения из карточки администратора: логин и секретный ключ.\n"
            "Та же пара открывает кабинет на других ваших компьютерах."
        )
        intro.setObjectName("Subtitle")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        form = QFormLayout()
        form.setSpacing(8)
        self.login_edit = QLineEdit(self.db.get_setting("teacher_login"))
        self.login_edit.setPlaceholderText("например t3")
        self.pass_edit = QLineEdit()
        self.pass_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.pass_edit.setPlaceholderText("OK-…")
        self.login_label = QLineEdit(self.client.device_label)
        self.login_label.setPlaceholderText("Кабинет, домашний ПК, ноутбук")
        form.addRow("Логин", self.login_edit)
        form.addRow("Секретный ключ", self.pass_edit)
        form.addRow("Название этого компьютера", self.login_label)
        layout.addLayout(form)

        show_key = QPushButton("Показать ключ")
        show_key.setObjectName("Ghost")
        show_key.clicked.connect(lambda: self._toggle_login_key(show_key))
        layout.addWidget(show_key, alignment=Qt.AlignmentFlag.AlignLeft)

        self.login_advanced = QWidget()
        login_box = QVBoxLayout(self.login_advanced)
        login_box.setContentsMargins(0, 0, 0, 0)
        login_hint = QLabel(
            "Адрес уже сохранён, обычно его не меняют.\n"
            "Новый адрес нужен, только если администратор его дал.\n"
            "Прокси заполняйте, только если интернет на этом компьютере идёт через прокси. Иначе оставьте пустым."
        )
        login_hint.setObjectName("Subtitle")
        login_hint.setWordWrap(True)
        login_box.addWidget(login_hint)
        adv = QFormLayout()
        login_box.addLayout(adv)
        self.login_server = QLineEdit(self.client.server_url)
        saved_proxy = self.db.get_setting("http_proxy")
        env_proxy = (
            os.environ.get("HTTPS_PROXY")
            or os.environ.get("https_proxy")
            or os.environ.get("HTTP_PROXY")
            or os.environ.get("http_proxy")
            or ""
        )
        self.login_proxy = QLineEdit(saved_proxy or env_proxy)
        self.login_proxy.setPlaceholderText("пусто, если прокси нет")
        adv.addRow("Адрес сервера", self.login_server)
        adv.addRow("Прокси", self.login_proxy)
        self.login_advanced.setVisible(False)
        toggle = QPushButton("Изменить адрес сервера")
        toggle.setObjectName("Ghost")
        toggle.clicked.connect(
            lambda: self.login_advanced.setVisible(not self.login_advanced.isVisible())
        )
        layout.addWidget(toggle, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.login_advanced)

        self.login_status = QLabel("")
        self.login_status.setObjectName("Subtitle")
        self.login_status.setWordWrap(True)
        layout.addWidget(self.login_status)

        row = QHBoxLayout()
        back = QPushButton("Назад")
        back.setObjectName("Secondary")
        back.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        self.login_btn = QPushButton("Войти в кабинет")
        self.login_btn.clicked.connect(self._login)
        self.login_btn.setDefault(True)
        row.addWidget(back)
        row.addStretch(1)
        row.addWidget(self.login_btn)
        layout.addLayout(row)
        self.pass_edit.returnPressed.connect(self._login)
        return page

    def _login(self) -> None:
        if self._busy:
            return
        login = self.login_edit.text().strip()
        access_key = self.pass_edit.text().strip()
        if not login or len(access_key) < 8:
            QMessageBox.warning(self, "Вход", "Введите логин и секретный ключ.")
            return
        raw = self.login_server.text().strip()
        if not raw:
            QMessageBox.warning(self, "Сервер", "Укажите адрес сервера.")
            self.login_advanced.setVisible(True)
            return
        try:
            url = normalize_server_url(raw)
        except ValueError as exc:
            QMessageBox.warning(self, "Сервер", str(exc))
            self.login_advanced.setVisible(True)
            return
        self.db.set_setting("server_url", url)
        self.db.set_setting("device_label", self.login_label.text().strip())
        self.db.set_setting("http_proxy", self.login_proxy.text().strip())
        self._busy = True
        self.login_btn.setEnabled(False)
        self.login_btn.setText("Вход…")
        self.login_status.setText("Открываем кабинет…")
        run_async(
            self,
            lambda: self.client.login(login, access_key),
            on_success=self._on_login_ok,
            on_error=self._on_login_err,
        )

    def _on_login_ok(self, data: dict) -> None:
        self._busy = False
        self.login_btn.setEnabled(True)
        self.login_btn.setText("Войти в кабинет")
        who = data.get("teacher_name") or data.get("teacher_login") or "преподаватель"
        QMessageBox.information(
            self,
            "Кабинет",
            f"Вы вошли как {who}.\n"
            f"Компьютеров на ключе: {data.get('devices_count')}/{data.get('max_devices')}.",
        )
        self.accept()

    def _on_login_err(self, exc: BaseException) -> None:
        self._busy = False
        self.login_btn.setEnabled(True)
        self.login_btn.setText("Войти в кабинет")
        self.login_status.setText("")
        if isinstance(exc, SyncError):
            QMessageBox.warning(self, "Вход", str(exc))
        else:
            QMessageBox.critical(
                self,
                "Сеть",
                friendly_network_error(exc, self.client.server_url),
            )

    def _toggle_login_key(self, button: QPushButton) -> None:
        hidden = self.pass_edit.echoMode() == QLineEdit.EchoMode.Password
        self.pass_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if hidden else QLineEdit.EchoMode.Password
        )
        button.setText("Скрыть ключ" if hidden else "Показать ключ")
