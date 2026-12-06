from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.db import Database, User


class AdminWindow(QDialog):
    """Отдельное окно админа в том же приложении (локальный MVP под будущий сервер)."""

    def __init__(self, db: Database, admin: User, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.admin = admin
        self.setWindowTitle("Администрирование")
        self.setMinimumSize(900, 620)
        self.resize(980, 680)

        root = QVBoxLayout(self)
        root.addWidget(QLabel("Подтверждение преподавателей, ключи онлайн-доступа, состав групп."))

        tabs = QTabWidget()
        root.addWidget(tabs, 1)

        tabs.addTab(self._requests_tab(), "Заявки на онлайн")
        tabs.addTab(self._users_tab(), "Пользователи")
        tabs.addTab(self._groups_tab(), "Группы / взводы")

    def _requests_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.requests_list = QListWidget()
        layout.addWidget(self.requests_list, 1)
        row = QHBoxLayout()
        refresh = QPushButton("Обновить")
        refresh.setObjectName("Secondary")
        refresh.clicked.connect(self._reload_requests)
        approve = QPushButton("Подтвердить и выдать ключ")
        approve.clicked.connect(self._approve)
        reject = QPushButton("Отклонить")
        reject.setObjectName("Danger")
        reject.clicked.connect(self._reject)
        row.addWidget(refresh)
        row.addStretch(1)
        row.addWidget(reject)
        row.addWidget(approve)
        layout.addLayout(row)
        self._reload_requests()
        return page

    def _users_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.users_list = QListWidget()
        layout.addWidget(self.users_list, 1)
        refresh = QPushButton("Обновить список")
        refresh.setObjectName("Secondary")
        refresh.clicked.connect(self._reload_users)
        layout.addWidget(refresh)
        self._reload_users()
        return page

    def _groups_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        form = QFormLayout()
        self.group_combo = QComboBox()
        self.teacher_combo = QComboBox()
        form.addRow("Группа (взвод)", self.group_combo)
        form.addRow("Преподаватель", self.teacher_combo)
        layout.addLayout(form)
        assign = QPushButton("Назначить преподавателя в группу")
        assign.clicked.connect(self._assign_teacher)
        layout.addWidget(assign)
        self.group_members = QListWidget()
        layout.addWidget(QLabel("Преподаватели выбранной группы:"))
        layout.addWidget(self.group_members, 1)
        self.group_combo.currentIndexChanged.connect(self._reload_group_members)
        refresh = QPushButton("Обновить")
        refresh.setObjectName("Secondary")
        refresh.clicked.connect(self._reload_group_forms)
        layout.addWidget(refresh)
        self._reload_group_forms()
        return page

    def _reload_requests(self) -> None:
        self.requests_list.clear()
        for req in self.db.list_pending_requests():
            item = QListWidgetItem(
                f"{req['full_name']} ({req['login']}) · {req['created_at'][:16]}"
            )
            item.setData(Qt.ItemDataRole.UserRole, req["id"])
            self.requests_list.addItem(item)

    def _approve(self) -> None:
        item = self.requests_list.currentItem()
        if not item:
            return
        key = self.db.approve_request(item.data(Qt.ItemDataRole.UserRole), self.admin.id)
        QMessageBox.information(
            self,
            "Ключ выдан",
            f"Преподаватель подтверждён.\nКлюч онлайн-доступа:\n\n{key}\n\n"
            "Передайте ключ преподавателю. В офлайне он работает и без ключа.",
        )
        self._reload_requests()
        self._reload_users()

    def _reject(self) -> None:
        item = self.requests_list.currentItem()
        if not item:
            return
        self.db.reject_request(item.data(Qt.ItemDataRole.UserRole), self.admin.id)
        self._reload_requests()

    def _reload_users(self) -> None:
        self.users_list.clear()
        for u in self.db.list_users():
            online = "online✓" if u.online_enabled else "offline"
            key = u.access_key or "—"
            self.users_list.addItem(
                f"[{u.role}] {u.full_name} ({u.login}) · {online} · ключ: {key}"
            )

    def _reload_group_forms(self) -> None:
        self.group_combo.clear()
        for g in self.db.list_groups_for_user(self.admin):
            self.group_combo.addItem(g.name, g.id)
        self.teacher_combo.clear()
        for t in self.db.list_teachers():
            self.teacher_combo.addItem(f"{t.full_name} ({t.login})", t.id)
        self._reload_group_members()

    def _reload_group_members(self) -> None:
        self.group_members.clear()
        gid = self.group_combo.currentData()
        if gid is None:
            return
        teachers = {t.id: t for t in self.db.list_teachers()}
        # админы тоже могут быть в group_teachers
        users = {u.id: u for u in self.db.list_users()}
        for tid in self.db.group_teacher_ids(gid):
            u = users.get(tid) or teachers.get(tid)
            if u:
                self.group_members.addItem(f"{u.full_name} ({u.login})")

    def _assign_teacher(self) -> None:
        gid = self.group_combo.currentData()
        tid = self.teacher_combo.currentData()
        if gid is None or tid is None:
            QMessageBox.warning(self, "Группы", "Создайте группу и преподавателя.")
            return
        self.db.assign_teacher_to_group(gid, tid)
        QMessageBox.information(
            self,
            "Готово",
            "Преподаватель назначен. Оба преподавателя группы видят её учеников.",
        )
        self._reload_group_members()
