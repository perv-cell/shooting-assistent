from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QFrame,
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
from app.db import Database, User


class LoginDialog(QDialog):
    def __init__(self, db: Database, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.user: User | None = None
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(520, 380)
        self.resize(560, 420)

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 28, 28, 24)
        root.setSpacing(14)
        root.addStretch(1)

        title = QLabel(APP_NAME)
        title.setObjectName("Title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle = QLabel("Офлайн-режим доступен сразу. Онлайн — после ключа от администратора.")
        subtitle.setObjectName("Subtitle")
        subtitle.setWordWrap(True)
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(title)
        root.addWidget(subtitle)

        card = QFrame()
        card.setObjectName("Card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 18, 20, 18)
        card_layout.setSpacing(12)

        self.stack = QStackedWidget()
        card_layout.addWidget(self.stack)
        self.stack.addWidget(self._build_login_page())
        self.stack.addWidget(self._build_register_page())
        root.addWidget(card)

        hint = QLabel("По умолчанию админ: login admin / пароль admin")
        hint.setObjectName("Subtitle")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(hint)
        root.addStretch(1)

    def _build_login_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        form = QFormLayout()
        form.setSpacing(10)
        self.login_edit = QLineEdit()
        self.login_edit.setPlaceholderText("Логин")
        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.setPlaceholderText("Пароль")
        form.addRow("Логин", self.login_edit)
        form.addRow("Пароль", self.password_edit)
        layout.addLayout(form)

        row = QHBoxLayout()
        row.setSpacing(8)
        enter = QPushButton("Войти")
        enter.clicked.connect(self._do_login)
        reg = QPushButton("Регистрация преподавателя")
        reg.setObjectName("Secondary")
        reg.clicked.connect(lambda: self.stack.setCurrentIndex(1))
        row.addWidget(reg)
        row.addWidget(enter)
        layout.addLayout(row)
        self.password_edit.returnPressed.connect(self._do_login)
        return page

    def _build_register_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        form = QFormLayout()
        form.setSpacing(10)
        self.reg_name = QLineEdit()
        self.reg_login = QLineEdit()
        self.reg_password = QLineEdit()
        self.reg_password.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("ФИО", self.reg_name)
        form.addRow("Логин", self.reg_login)
        form.addRow("Пароль", self.reg_password)
        layout.addLayout(form)

        row = QHBoxLayout()
        row.setSpacing(8)
        back = QPushButton("Назад")
        back.setObjectName("Secondary")
        back.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        create = QPushButton("Создать учётную запись")
        create.clicked.connect(self._do_register)
        row.addWidget(back)
        row.addWidget(create)
        layout.addLayout(row)
        return page

    def _do_login(self) -> None:
        user = self.db.authenticate(self.login_edit.text(), self.password_edit.text())
        if not user:
            QMessageBox.warning(self, "Вход", "Неверный логин или пароль.")
            return
        self.user = user
        self.accept()

    def _do_register(self) -> None:
        name = self.reg_name.text().strip()
        login = self.reg_login.text().strip()
        password = self.reg_password.text()
        if not name or not login or len(password) < 4:
            QMessageBox.warning(self, "Регистрация", "Заполните ФИО, логин и пароль (от 4 символов).")
            return
        try:
            user = self.db.register_teacher(login, password, name)
        except Exception as exc:
            QMessageBox.warning(self, "Регистрация", f"Не удалось создать аккаунт: {exc}")
            return
        QMessageBox.information(
            self,
            "Готово",
            "Аккаунт создан. Можно работать офлайн.\n"
            "Заявка на онлайн-ключ отправлена администратору.",
        )
        self.user = user
        self.accept()
