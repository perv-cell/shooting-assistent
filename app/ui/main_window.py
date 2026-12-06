from __future__ import annotations

import webbrowser

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from app.config import APP_NAME
from app.db import Database, User
from app.services.sync_client import SyncClient, SyncError
from app.ui.catalog_dialogs import (
    DistancesDialog,
    ExercisesDialog,
    GradingCriteriaDialog,
    NormTimesDialog,
    SessionTypesDialog,
    TargetsDialog,
    WeaponsDialog,
)
from app.ui.group_chart_dialog import GroupChartDialog
from app.ui.group_session_dialog import GroupSessionDialog
from app.ui.import_wizard import ImportWizardDialog
from app.ui.journal_import_dialog import JournalImportDialog
from app.ui.async_work import run_async
from app.ui.online_dialog import (
    OnlineKeyDialog,
    OnlineServerDialog,
    OnlineStatusDialog,
    show_request_sent_message,
)
from app.ui.student_card import StudentCardWidget
from app.ui.student_dialog import StudentDialog
from app.ui.styles import refresh_widget_style


class MainWindow(QMainWindow):
    def __init__(self, db: Database, user: User) -> None:
        super().__init__()
        self.db = db
        self.user = user
        self.sync = SyncClient(db)
        self._key_dialog_open = False
        self._online_poll_busy = False
        self._online_poll = QTimer(self)
        self._online_poll.setInterval(5000)
        self._online_poll.timeout.connect(self._poll_online_activation)
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(1200, 800)

        screen = QGuiApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            self.resize(int(geo.width() * 0.92), int(geo.height() * 0.9))
            frame = self.frameGeometry()
            frame.moveCenter(geo.center())
            self.move(frame.topLeft())
        else:
            self.resize(1400, 900)

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(14, 12, 14, 10)
        root.setSpacing(12)

        top = QHBoxLayout()
        top.setSpacing(8)
        self.status_chip = QLabel(self._mode_text())
        self.status_chip.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self.status_chip)
        top.addStretch(1)

        journal_btn = QPushButton("Импорт журнала")
        journal_btn.clicked.connect(self._import_journal)
        import_btn = QPushButton("Импорт Excel/CSV")
        import_btn.setObjectName("Secondary")
        import_btn.clicked.connect(self._import)
        add_group = QPushButton("Новая группа")
        add_group.setObjectName("Secondary")
        add_group.clicked.connect(self._add_group)
        add_student = QPushButton("Новый ученик")
        add_student.setObjectName("Secondary")
        add_student.clicked.connect(self._add_student)
        del_student = QPushButton("Удалить ученика")
        del_student.setObjectName("Danger")
        del_student.clicked.connect(self._delete_student)
        group_session_btn = QPushButton("Стрельба для взвода")
        group_session_btn.clicked.connect(self._group_session)
        group_chart_btn = QPushButton("Графики взвода")
        group_chart_btn.setObjectName("Secondary")
        group_chart_btn.clicked.connect(self._group_charts)
        catalogs_btn = QPushButton("Справочники")
        catalogs_btn.setObjectName("Secondary")
        catalogs_btn.clicked.connect(self._catalogs_menu)
        online_btn = QPushButton("Онлайн")
        online_btn.setObjectName("Secondary")
        online_btn.clicked.connect(self._online)
        sync_btn = QPushButton("Синхронизация")
        sync_btn.clicked.connect(self._sync)
        web_btn = QPushButton("Веб-версия")
        web_btn.setObjectName("Secondary")
        web_btn.clicked.connect(self._open_web)
        top.addWidget(journal_btn)
        top.addWidget(import_btn)
        top.addWidget(add_group)
        top.addWidget(add_student)
        top.addWidget(del_student)
        top.addWidget(group_session_btn)
        top.addWidget(group_chart_btn)
        top.addWidget(catalogs_btn)
        top.addWidget(online_btn)
        top.addWidget(sync_btn)
        top.addWidget(web_btn)
        root.addLayout(top)
        self._refresh_status_chip()

        splitter = QSplitter()
        root.addWidget(splitter, 1)

        left = QFrame()
        left.setObjectName("Card")
        left.setMinimumWidth(300)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(14, 14, 14, 14)
        left_layout.setSpacing(8)

        group_label = QLabel("Группа / взвод")
        group_label.setObjectName("FieldLabel")
        left_layout.addWidget(group_label)
        self.group_filter = QComboBox()
        self.group_filter.currentIndexChanged.connect(self._on_filters_changed)
        left_layout.addWidget(self.group_filter)

        self.summary = QLabel("")
        self.summary.setObjectName("StatsBanner")
        self.summary.setWordWrap(True)
        left_layout.addWidget(self.summary)

        search_label = QLabel("Поиск")
        search_label.setObjectName("FieldLabel")
        left_layout.addWidget(search_label)
        self.search = QLineEdit()
        self.search.setPlaceholderText("ФИО, личный номер, звание…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._on_filters_changed)
        left_layout.addWidget(self.search)

        students_label = QLabel("Ученики")
        students_label.setObjectName("FieldLabel")
        left_layout.addWidget(students_label)
        self.students_list = QListWidget()
        self.students_list.currentItemChanged.connect(self._on_student_selected)
        left_layout.addWidget(self.students_list, 1)
        splitter.addWidget(left)

        right = QFrame()
        right.setObjectName("Card")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(14, 14, 14, 14)
        right_layout.setSpacing(8)
        self.card = StudentCardWidget(db, user)
        self.card.student_changed.connect(self._refresh_lists_keep_selection)
        right_layout.addWidget(self.card)
        splitter.addWidget(right)
        splitter.setSizes([340, 1100])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)

        self.statusBar().showMessage(
            "Локальный режим без входа. Онлайн — по секретному ключу после подтверждения в Telegram."
        )
        self._reload_groups()
        self._reload_students()
        if (
            not self.sync.online_enabled
            and self.db.get_setting("pending_request_code")
            and self.db.get_setting("pending_device_auth") != "1"
        ):
            self._online_poll.start()
            self.statusBar().showMessage("Ожидаем подтверждения заявки в Telegram…")

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if not getattr(self, "_opened_once", False):
            self._opened_once = True
            self.showMaximized()

    def _mode_text(self) -> str:
        if self.sync.online_enabled:
            hint = self.db.get_setting("license_hint") or "****"
            return f"●  ONLINE · ключ …{hint}"
        return "○  OFFLINE · локальные данные этого ПК"

    def _refresh_status_chip(self) -> None:
        self.status_chip.setText(self._mode_text())
        self.status_chip.setObjectName(
            "StatusChipOnline" if self.sync.online_enabled else "StatusChipOffline"
        )
        refresh_widget_style(self.status_chip)

    def _on_filters_changed(self) -> None:
        self._reload_students()
        self._update_summary()

    def _reload_groups(self) -> None:
        current = self.group_filter.currentData()
        self.group_filter.blockSignals(True)
        self.group_filter.clear()
        self.group_filter.addItem("Все доступные", None)
        for g in self.db.list_groups_for_user(self.user):
            self.group_filter.addItem(g.name, g.id)
        if current is not None:
            idx = self.group_filter.findData(current)
            if idx >= 0:
                self.group_filter.setCurrentIndex(idx)
        self.group_filter.blockSignals(False)
        self._update_summary()

    def _update_summary(self) -> None:
        stats = self.db.group_summary(self.user, self.group_filter.currentData())
        avg = f"{stats['avg_score']:.1f}" if stats["avg_score"] is not None else "—"
        self.summary.setText(
            f"Учеников: {stats['students']} · Стрельб: {stats['sessions']}\n"
            f"Средний результат: {avg}\n"
            f"Сдал: {stats['passed']} · Не сдал: {stats['failed']}"
        )

    def _reload_students(self) -> None:
        current_id = None
        cur = self.students_list.currentItem()
        if cur:
            current_id = cur.data(Qt.ItemDataRole.UserRole)

        self.students_list.clear()
        group_id = self.group_filter.currentData()
        for s in self.db.list_students_for_user(self.user, group_id, self.search.text()):
            label = s.full_name
            extras = []
            if s.rank:
                extras.append(s.rank)
            if s.group_name:
                extras.append(s.group_name)
            if extras:
                label += "  ·  " + " / ".join(extras)
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, s.id)
            self.students_list.addItem(item)

        if current_id is not None:
            for i in range(self.students_list.count()):
                item = self.students_list.item(i)
                if item.data(Qt.ItemDataRole.UserRole) == current_id:
                    self.students_list.setCurrentItem(item)
                    break

    def _refresh_lists_keep_selection(self) -> None:
        self._reload_students()
        self._update_summary()

    def _on_student_selected(self, current: QListWidgetItem | None, _prev) -> None:
        if not current:
            self.card.set_student(None)
            return
        student = self.db.get_student(current.data(Qt.ItemDataRole.UserRole))
        self.card.set_student(student)

    def _add_group(self) -> None:
        name, ok = QInputDialog.getText(self, "Новая группа", "Название взвода / группы:")
        if not ok or not name.strip():
            return
        try:
            self.db.create_group(name.strip(), "", self.user.id)
        except Exception as exc:
            QMessageBox.warning(self, "Группа", f"Не удалось создать: {exc}")
            return
        self._reload_groups()
        self.statusBar().showMessage(f"Группа «{name.strip()}» создана", 4000)

    def _selected_group_id(self) -> int | None:
        group_id = self.group_filter.currentData()
        if group_id is None:
            QMessageBox.information(
                self,
                "Группа",
                "Сначала выберите конкретный взвод / группу в фильтре слева "
                "(не «Все доступные»).",
            )
            return None
        return int(group_id)

    def _group_session(self) -> None:
        group_id = self._selected_group_id()
        if group_id is None:
            return
        dlg = GroupSessionDialog(self.db, self.user, group_id, self)
        if dlg.exec() != GroupSessionDialog.DialogCode.Accepted:
            return
        self._reload_students()
        self._update_summary()
        current = self.students_list.currentItem()
        if current:
            student = self.db.get_student(current.data(Qt.ItemDataRole.UserRole))
            self.card.set_student(student)
        self.statusBar().showMessage(
            f"Создано стрельб для взвода: {dlg.created_count}", 5000
        )

    def _group_charts(self) -> None:
        group_id = self._selected_group_id()
        if group_id is None:
            return
        name = self.group_filter.currentText()
        GroupChartDialog(self.db, group_id, name, self).exec()

    def _catalogs_menu(self) -> None:
        choice, ok = QInputDialog.getItem(
            self,
            "Справочники",
            "Что настроить:",
            [
                "Оружие",
                "Упражнения",
                "Мишени",
                "Дистанции",
                "Время норматива",
                "Виды занятий",
                "Критерии оценивания",
            ],
            0,
            False,
        )
        if not ok:
            return
        if choice == "Оружие":
            WeaponsDialog(self.db, self.user, self).exec()
        elif choice == "Упражнения":
            ExercisesDialog(self.db, self.user, self).exec()
        elif choice == "Мишени":
            TargetsDialog(self.db, self.user, self).exec()
        elif choice == "Дистанции":
            DistancesDialog(self.db, self.user, self).exec()
        elif choice == "Время норматива":
            NormTimesDialog(self.db, self.user, self).exec()
        elif choice == "Виды занятий":
            SessionTypesDialog(self.db, self.user, self).exec()
        else:
            GradingCriteriaDialog(self.db, self.user, self).exec()

    def _add_student(self) -> None:
        dlg = StudentDialog(self.db, self.user, parent=self)
        if dlg.exec() == StudentDialog.DialogCode.Accepted:
            self._reload_students()
            self._update_summary()

    def _import(self) -> None:
        dlg = ImportWizardDialog(self.db, self.user, self)
        if dlg.exec() == ImportWizardDialog.DialogCode.Accepted:
            self._reload_groups()
            self._reload_students()
            self._update_summary()
            self.statusBar().showMessage(f"Импортировано записей: {dlg.imported_count}", 5000)

    def _import_journal(self) -> None:
        dlg = JournalImportDialog(self.db, self.user, self)
        if dlg.exec() == JournalImportDialog.DialogCode.Accepted:
            self._reload_groups()
            self._reload_students()
            self._update_summary()
            self.statusBar().showMessage(
                f"Журнал: +{dlg.imported_students} курсантов, "
                f"+{dlg.imported_sessions} занятий",
                6000,
            )

    def _delete_student(self) -> None:
        item = self.students_list.currentItem()
        if not item:
            QMessageBox.information(self, "Удаление", "Сначала выберите ученика в списке.")
            return
        student_id = item.data(Qt.ItemDataRole.UserRole)
        student = self.db.get_student(student_id)
        if not student:
            return
        answer = QMessageBox.question(
            self,
            "Удалить ученика",
            f"Удалить «{student.full_name}» и все его стрельбы/замечания?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.db.delete_student(student_id)
        self.card.set_student(None)
        self._reload_students()
        self._update_summary()
        self.statusBar().showMessage(f"Удалён: {student.full_name}", 4000)

    def _online(self) -> None:
        if self.sync.online_enabled:
            OnlineStatusDialog(self.db, self).exec()
            self._after_online_change()
            return

        if self.db.get_setting("pending_device_auth") == "1":
            self._open_key_dialog(approved=False)
            return

        pending = self.db.get_setting("pending_request_code")
        if pending:
            show_request_sent_message(self, pending)
            self._online_poll.start()
            self.statusBar().showMessage("Ожидаем подтверждения заявки в Telegram…")
            self._poll_online_activation()
            return

        dlg = OnlineServerDialog(self.db, self)
        if dlg.exec() != OnlineServerDialog.DialogCode.Accepted:
            return

        if dlg.result_mode == OnlineServerDialog.HAS_KEY:
            self._open_key_dialog(approved=False)
            return

        code = self.db.get_setting("pending_request_code") or self.db.get_setting(
            "last_request_code", ""
        )
        show_request_sent_message(self, code)
        self._online_poll.start()
        self.statusBar().showMessage("Ожидаем подтверждения заявки в Telegram…")

    def _open_key_dialog(self, *, approved: bool) -> None:
        if self._key_dialog_open:
            return
        self._key_dialog_open = True
        try:
            OnlineKeyDialog(self.db, self, approved=approved).exec()
        finally:
            self._key_dialog_open = False
        self._after_online_change()

    def _poll_online_activation(self) -> None:
        if self.sync.online_enabled or self._key_dialog_open or self._online_poll_busy:
            if self.sync.online_enabled or self._key_dialog_open:
                self._online_poll.stop()
            return
        if not self.db.get_setting("pending_request_code"):
            self._online_poll.stop()
            return
        self._online_poll_busy = True
        run_async(
            self,
            self.sync.poll_request_status,
            on_success=self._on_online_poll_ok,
            on_error=self._on_online_poll_err,
        )

    def _on_online_poll_ok(self, data: dict) -> None:
        self._online_poll_busy = False
        status = data.get("status")
        if status == "approved":
            self._online_poll.stop()
            self.statusBar().showMessage("Заявка одобрена — введите ключ из Telegram", 8000)
            self._open_key_dialog(approved=True)
        elif status == "rejected":
            self._online_poll.stop()
            self.db.set_setting("pending_request_code", "")
            QMessageBox.warning(
                self,
                "Заявка отклонена",
                "Администратор отклонил заявку на онлайн-доступ.",
            )

    def _on_online_poll_err(self, _exc: BaseException) -> None:
        self._online_poll_busy = False

    def _after_online_change(self) -> None:
        if self.sync.online_enabled:
            self._online_poll.stop()
        self._refresh_status_chip()
        self._reload_groups()
        self._reload_students()
        self._update_summary()

    def _open_web(self) -> None:
        try:
            from app.web.server import start_background

            url = start_background(self.db)
        except Exception as exc:
            QMessageBox.critical(
                self,
                "Веб-версия",
                f"Не удалось запустить локальный веб-сервер.\n\n{exc}\n\n"
                "Проверьте: pip install fastapi uvicorn\n"
                "и наличие каталога ~/shooting-assistent-site",
            )
            return
        webbrowser.open(url)
        self.statusBar().showMessage(f"Веб-версия: {url}", 8000)

    def _sync(self) -> None:
        if not self.sync.online_enabled:
            QMessageBox.information(
                self,
                "Синхронизация",
                "Сначала включите онлайн-режим кнопкой «Онлайн».",
            )
            self._online()
            return
        self.statusBar().showMessage("Синхронизация…")
        run_async(
            self,
            self.sync.sync_now,
            on_success=self._on_sync_ok,
            on_error=self._on_sync_err,
        )

    def _on_sync_ok(self, result: dict) -> None:
        self._reload_groups()
        self._reload_students()
        self._update_summary()
        self._refresh_status_chip()
        self.statusBar().showMessage(
            f"Синхронизация: {result.get('status')} · ревизия {result.get('revision')}",
            6000,
        )
        QMessageBox.information(
            self,
            "Синхронизация",
            f"Готово.\nСтатус: {result.get('status')}\nРевизия: {result.get('revision')}\n"
            "Уведомление отправлено администратору в Telegram.",
        )

    def _on_sync_err(self, exc: BaseException) -> None:
        if isinstance(exc, SyncError):
            QMessageBox.warning(self, "Синхронизация", str(exc))
        else:
            QMessageBox.critical(self, "Сеть", str(exc))
        self.statusBar().showMessage("Синхронизация не удалась", 4000)
