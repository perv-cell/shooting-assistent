from __future__ import annotations

import os

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from app.db import Database
from app.services.sync_client import (
    SyncClient,
    SyncError,
    friendly_network_error,
    normalize_server_url,
)
from app.ui.async_work import run_async
from app.ui.styles import refresh_widget_style


class OnlineServerDialog(QDialog):
    """Шаг 1: выбрать сервер и отправить заявку на ключ."""

    REQUESTED = 1
    HAS_KEY = 2

    def __init__(self, db: Database, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.client = SyncClient(db)
        self.result_mode: int | None = None
        self._busy = False
        self.setWindowTitle("Онлайн-режим — сервер")
        self.setMinimumWidth(480)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 16)
        root.setSpacing(12)

        title = QLabel("К какому серверу подключиться?")
        title.setObjectName("Title")
        root.addWidget(title)

        intro = QLabel(
            "Ключ выдаёт администратор в Telegram и передаёт вам лично.\n"
            "Укажите адрес сервера и нажмите «У меня уже есть ключ»."
        )
        intro.setObjectName("Subtitle")
        intro.setWordWrap(True)
        root.addWidget(intro)

        form = QFormLayout()
        form.setSpacing(10)
        self.server_edit = QLineEdit(self.client.server_url)
        self.server_edit.setPlaceholderText("https://ваш-домен")
        self.label_edit = QLineEdit(self.client.device_label)
        self.label_edit.setPlaceholderText("Например: кабинет 3 / ноутбук")
        saved_proxy = self.db.get_setting("http_proxy")
        env_proxy = (
            os.environ.get("HTTPS_PROXY")
            or os.environ.get("https_proxy")
            or os.environ.get("HTTP_PROXY")
            or os.environ.get("http_proxy")
            or ""
        )
        self.proxy_edit = QLineEdit(saved_proxy or env_proxy)
        self.proxy_edit.setPlaceholderText("http://127.0.0.1:10809 — если curl ходит через прокси")
        form.addRow("Адрес сервера", self.server_edit)
        form.addRow("Метка этого ПК", self.label_edit)
        form.addRow("Прокси (опционально)", self.proxy_edit)
        root.addLayout(form)
        hint = QLabel(
            "Публичный адрес через Caddy: https://домен без :8080.\n"
            "Если в терминале curl использует https_proxy — укажите тот же прокси здесь "
            "(из ярлыка GUI переменные окружения часто не подхватываются)."
        )
        hint.setObjectName("Subtitle")
        hint.setWordWrap(True)
        root.addWidget(hint)

        self.wait_label = QLabel("")
        self.wait_label.setObjectName("Subtitle")
        self.wait_label.setWordWrap(True)
        root.addWidget(self.wait_label)

        row = QHBoxLayout()
        self.cancel_btn = QPushButton("Отмена")
        self.cancel_btn.setObjectName("Ghost")
        self.cancel_btn.clicked.connect(self.reject)
        self.has_key_btn = QPushButton("Ввести ключ от администратора")
        self.has_key_btn.clicked.connect(self._has_key)
        self.has_key_btn.setDefault(True)
        row.addWidget(self.cancel_btn)
        row.addStretch(1)
        row.addWidget(self.has_key_btn)
        root.addLayout(row)

    def _save_meta(self) -> bool:
        raw = self.server_edit.text().strip()
        if not raw:
            QMessageBox.warning(self, "Сервер", "Укажите адрес сервера.")
            return False
        try:
            url = normalize_server_url(raw)
        except ValueError as exc:
            QMessageBox.warning(self, "Сервер", str(exc))
            return False
        self.server_edit.setText(url)
        self.db.set_setting("server_url", url)
        self.db.set_setting("device_label", self.label_edit.text().strip())
        self.db.set_setting("http_proxy", self.proxy_edit.text().strip())
        return True

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.has_key_btn.setEnabled(not busy)
        self.server_edit.setEnabled(not busy)
        self.label_edit.setEnabled(not busy)
        self.proxy_edit.setEnabled(not busy)
        self.wait_label.setText("Связь с сервером…" if busy else "")

    def _has_key(self) -> None:
        if self._busy:
            return
        if not self._save_meta():
            return
        self.result_mode = self.HAS_KEY
        self.accept()

    def _request(self) -> None:
        if self._busy:
            return
        if not self._save_meta():
            return
        self._set_busy(True)
        run_async(
            self,
            self.client.request_access,
            on_success=self._on_request_ok,
            on_error=self._on_request_err,
        )

    def _on_request_ok(self, data: dict) -> None:
        self._set_busy(False)
        self.db.set_setting("last_request_code", data.get("request_code", ""))
        self.result_mode = self.REQUESTED
        self.accept()

    def _on_request_err(self, exc: BaseException) -> None:
        self._set_busy(False)
        if isinstance(exc, SyncError):
            QMessageBox.warning(self, "Заявка", str(exc))
        else:
            QMessageBox.critical(
                self,
                "Сеть",
                friendly_network_error(exc, self.client.server_url),
            )


class OnlineKeyDialog(QDialog):
    """Шаг 2: ввести ключ из Telegram и войти в онлайн."""

    def __init__(self, db: Database, parent=None, *, approved: bool = False) -> None:
        super().__init__(parent)
        self.db = db
        self.client = SyncClient(db)
        self._busy = False
        self._poll_busy = False
        self.setWindowTitle("Онлайн-режим — ключ")
        self.setMinimumWidth(480)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 16)
        root.setSpacing(12)

        title = QLabel("Введите секретный ключ")
        title.setObjectName("Title")
        root.addWidget(title)

        if approved:
            intro_text = (
                "Администратор подтвердил заявку в Telegram.\n"
                "Скопируйте выданный ключ из сообщения бота и вставьте ниже."
            )
        else:
            intro_text = (
                "Вставьте секретный ключ.\n"
                "Если это новый ПК для этого ключа — тем же админам в Telegram "
                "придёт запрос разрешить устройство. Пока они не подтвердят, "
                "онлайн не включится."
            )
        intro = QLabel(intro_text)
        intro.setObjectName("Subtitle")
        intro.setWordWrap(True)
        root.addWidget(intro)

        form = QFormLayout()
        form.setSpacing(10)
        self.key_edit = QLineEdit()
        self.key_edit.setPlaceholderText("OK-XXXXXXXX-XXXXXXXX")
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Секретный ключ", self.key_edit)
        root.addLayout(form)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        self._refresh_waiting_status()

        row = QHBoxLayout()
        self.cancel_btn = QPushButton("Отмена")
        self.cancel_btn.setObjectName("Ghost")
        self.cancel_btn.clicked.connect(self.reject)
        show = QPushButton("Показать")
        show.setObjectName("Secondary")
        show.clicked.connect(self._toggle_key)
        self.enter_btn = QPushButton("Войти в онлайн")
        self.enter_btn.clicked.connect(self._activate)
        self.enter_btn.setDefault(True)
        row.addWidget(self.cancel_btn)
        row.addStretch(1)
        row.addWidget(show)
        row.addWidget(self.enter_btn)
        root.addLayout(row)

        self._key_visible = False
        self._timer = QTimer(self)
        self._timer.setInterval(5000)
        self._timer.timeout.connect(self._poll_device)
        if self.db.get_setting("pending_device_auth") == "1":
            self._timer.start()

        self.key_edit.returnPressed.connect(self._activate)

    def _refresh_waiting_status(self) -> None:
        if self.client.online_enabled:
            self.status.setText("Онлайн уже включён на этом ПК.")
            self.status.setObjectName("StatusBannerOnline")
        elif self.db.get_setting("pending_device_auth") == "1":
            self.status.setText(
                "Ключ принят. Ждём разрешения этого устройства администратором в Telegram."
            )
            self.status.setObjectName("StatusBannerOffline")
        else:
            self.status.setText(
                "После ввода ключа: либо сразу онлайн (этот ПК уже был разрешён), "
                "либо ожидание подтверждения админов в Telegram."
            )
            self.status.setObjectName("StatusBannerOffline")
        refresh_widget_style(self.status)

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.enter_btn.setEnabled(not busy)
        self.key_edit.setEnabled(not busy)
        self.enter_btn.setText("Проверка…" if busy else "Войти в онлайн")

    def _toggle_key(self) -> None:
        self._key_visible = not self._key_visible
        self.key_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if self._key_visible else QLineEdit.EchoMode.Password
        )

    def _activate(self) -> None:
        if self._busy:
            return
        key = self.key_edit.text().strip()
        if not key:
            QMessageBox.warning(self, "Ключ", "Введите секретный ключ из Telegram.")
            return
        self._set_busy(True)
        run_async(
            self,
            lambda: self.client.activate_key(key),
            on_success=self._on_activate_ok,
            on_error=self._on_activate_err,
        )

    def _on_activate_ok(self, data: dict) -> None:
        self._set_busy(False)
        if data.get("status") == "pending_device_auth":
            self._refresh_waiting_status()
            self._timer.start()
            QMessageBox.information(
                self,
                "Ждём подтверждения",
                "Ключ верный, но это новое устройство.\n"
                "Администратору в Telegram ушёл запрос: разрешить или запретить этот ПК.\n"
                "Окно можно не закрывать — статус обновится автоматически.",
            )
            return

        self.db.set_setting("pending_request_code", "")
        self._timer.stop()
        QMessageBox.information(
            self,
            "Готово",
            "Онлайн-режим включён.\n"
            f"Устройств на ключе: {data.get('devices_count')}/{data.get('max_devices')}",
        )
        self.accept()

    def _on_activate_err(self, exc: BaseException) -> None:
        self._set_busy(False)
        if isinstance(exc, SyncError):
            QMessageBox.warning(self, "Активация", str(exc))
        else:
            QMessageBox.critical(self, "Сеть", str(exc))

    def _poll_device(self) -> None:
        if self._busy or self._poll_busy:
            return
        if self.client.online_enabled:
            self._timer.stop()
            self.accept()
            return
        if self.db.get_setting("pending_device_auth") != "1":
            return
        self._poll_busy = True
        run_async(
            self,
            self.client.poll_device_auth,
            on_success=self._on_device_poll,
            on_error=self._on_device_poll_err,
        )

    def _on_device_poll(self, data: dict) -> None:
        self._poll_busy = False
        if data.get("status") == "active":
            self._timer.stop()
            QMessageBox.information(self, "Онлайн", "Устройство разрешено. Онлайн включён.")
            self.accept()
        elif data.get("status") == "rejected":
            self._timer.stop()
            self._refresh_waiting_status()
            QMessageBox.warning(self, "Онлайн", "Администратор запретил это устройство.")

    def _on_device_poll_err(self, _exc: BaseException) -> None:
        self._poll_busy = False

    def reject(self) -> None:
        self._timer.stop()
        super().reject()

    def accept(self) -> None:
        self._timer.stop()
        super().accept()


class OnlineStatusDialog(QDialog):
    """Когда онлайн уже активен: статус и ручная синхронизация."""

    def __init__(self, db: Database, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.client = SyncClient(db)
        self._busy = False
        self.setWindowTitle("Онлайн-режим")
        self.setMinimumWidth(440)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 16)
        root.setSpacing(12)

        title = QLabel("Личный кабинет")
        title.setObjectName("Title")
        root.addWidget(title)

        hint = self.db.get_setting("license_hint") or "****"
        rev = self.db.get_setting("sync_revision", "0")
        status = QLabel(
            f"Ключ …{hint}\nРевизия: {rev}\n"
            "Другие компьютеры с этим ключом в том же кабинете.\n"
            f"Сервер: {self.client.server_url}"
        )
        status.setObjectName("StatusBannerOnline")
        status.setWordWrap(True)
        root.addWidget(status)
        refresh_widget_style(status)

        row = QHBoxLayout()
        close = QPushButton("Закрыть")
        close.setObjectName("Ghost")
        close.clicked.connect(self.accept)
        self.logout_btn = QPushButton("Выйти в офлайн")
        self.logout_btn.setObjectName("Danger")
        self.logout_btn.clicked.connect(self._logout)
        self.sync_btn = QPushButton("Синхронизировать сейчас")
        self.sync_btn.clicked.connect(self._sync)
        row.addWidget(close)
        row.addStretch(1)
        row.addWidget(self.logout_btn)
        row.addWidget(self.sync_btn)
        root.addLayout(row)

    def _logout(self) -> None:
        if self._busy:
            return
        answer = QMessageBox.question(
            self,
            "Выйти в офлайн",
            "Этот компьютер выйдет из личного кабинета.\n"
            "Локальные данные останутся. Другие компьютеры с этим ключом не отключатся.\n"
            "Ключ можно ввести снова. Отозвать его может администратор в Telegram.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._busy = True
        self.logout_btn.setEnabled(False)
        self.sync_btn.setEnabled(False)
        self.logout_btn.setText("Выход…")
        run_async(
            self,
            self.client.logout_online,
            on_success=self._on_logout_ok,
            on_error=self._on_logout_err,
        )

    def _on_logout_ok(self, _result: dict) -> None:
        self._busy = False
        QMessageBox.information(
            self,
            "Офлайн",
            "Этот компьютер снова в офлайне.\nЛичный кабинет на других ваших ПК не закрыт.",
        )
        self.accept()

    def _on_logout_err(self, exc: BaseException) -> None:
        # Сеть упала до ответа — всё равно гасим локальную сессию
        self.db.set_setting("session_token", "")
        self.db.set_setting("device_token", "")
        self.db.set_setting("online_enabled", "0")
        self.db.set_setting("pending_device_auth", "0")
        self._busy = False
        QMessageBox.warning(
            self,
            "Выход",
            f"Локально онлайн выключен.\nСервер: {exc}",
        )
        self.accept()

    def _sync(self) -> None:
        if self._busy:
            return
        self._busy = True
        self.sync_btn.setEnabled(False)
        self.sync_btn.setText("Синхронизация…")
        run_async(
            self,
            self.client.sync_now,
            on_success=self._on_sync_ok,
            on_error=self._on_sync_err,
        )

    def _on_sync_ok(self, result: dict) -> None:
        self._busy = False
        self.sync_btn.setEnabled(True)
        self.sync_btn.setText("Синхронизировать сейчас")
        if result.get("status") == "admin_changes":
            answer = QMessageBox.question(
                self,
                "Изменения администратора",
                result.get("message")
                or "Администратор изменил состав. Чтобы синхронизироваться, примите его изменения.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                self.client.db.set_setting("admin_hold", "1")
                QMessageBox.information(
                    self,
                    "Синхронизация остановлена",
                    "Данные, включая взвод, остаются на этом компьютере. "
                    "Пока вы не примете изменение администратора, ваши правки на сервер не уйдут.",
                )
                return
            self._busy = True
            self.sync_btn.setEnabled(False)
            run_async(
                self,
                self.client.accept_admin_changes,
                on_success=self._on_admin_ok,
                on_error=self._on_sync_err,
            )
            return
        message = result.get("message") or ""
        if result.get("status") == "pending_approval":
            message = message or "Изменения отправлены. Они синхронизируются после подтверждения администратора."
        elif result.get("status") == "accepted":
            message = message or "Изменения синхронизированы."
        elif result.get("status") == "rejected":
            message = message or "Изменения не синхронизированы."
        else:
            message = message or "Синхронизация выполнена."
        QMessageBox.information(self, "Синхронизация", message)

    def _on_admin_ok(self, result: dict) -> None:
        self._busy = False
        self.sync_btn.setEnabled(True)
        self.sync_btn.setText("Синхронизировать сейчас")
        QMessageBox.information(
            self,
            "Синхронизация",
            result.get("message") or "Изменения администратора приняты.",
        )

    def _on_sync_err(self, exc: BaseException) -> None:
        self._busy = False
        self.sync_btn.setEnabled(True)
        self.sync_btn.setText("Синхронизировать сейчас")
        if isinstance(exc, SyncError):
            QMessageBox.warning(self, "Синхронизация", str(exc))
        else:
            QMessageBox.critical(self, "Сеть", str(exc))


def show_request_sent_message(parent, request_code: str = "") -> None:
    code_line = f"\nКод заявки: {request_code}" if request_code else ""
    QMessageBox.information(
        parent,
        "Заявка отправлена",
        "Администратору в Telegram должно прийти подтверждение.\n"
        "После одобрения вам выдадут секретный ключ — "
        "откроется окно, куда его нужно ввести."
        f"{code_line}",
    )
