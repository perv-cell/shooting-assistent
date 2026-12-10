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
from app.ui.entry_dialog import EntryDialog
from app.ui.online_dialog import OnlineStatusDialog
from app.ui.student_card import StudentCardWidget
from app.ui.student_dialog import StudentDialog
from app.ui.styles import refresh_widget_style


class MainWindow(QMainWindow):
    def __init__(self, db: Database, user: User) -> None:
        super().__init__()
        self.db = db
        self.user = user
        self.sync = SyncClient(db)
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
        online_btn = QPushButton("Кабинет")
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
        del_group = QPushButton("Удалить группу")
        del_group.setObjectName("Danger")
        del_group.clicked.connect(self._delete_group)
        left_layout.addWidget(del_group)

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

        self.statusBar().showMessage(self._mode_text())
        self._reload_groups()
        self._reload_students()
        self._probe_busy = False
        self._probe_timer = QTimer(self)
        self._probe_timer.setInterval(20000)
        self._probe_timer.timeout.connect(self._probe_online)
        self._probe_timer.start()
        self._probe_online()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if not getattr(self, "_opened_once", False):
            self._opened_once = True
            self.showMaximized()

    def _mode_text(self) -> str:
        if self.sync.online_enabled:
            who = self.db.get_setting("teacher_name") or self.db.get_setting("teacher_login")
            hint = self.db.get_setting("license_hint") or "****"
            if who:
                return f"●  Кабинет · {who}"
            return f"●  Кабинет · ключ …{hint}"
        return "○  Офлайн · только этот компьютер"

    def _probe_online(self) -> None:
        if self._probe_busy or not self.sync.online_enabled:
            return
        self._probe_busy = True
        run_async(
            self,
            self.sync.probe_session,
            on_success=self._on_probe,
            on_error=self._on_probe_err,
        )

    def _on_probe(self, data: dict) -> None:
        self._probe_busy = False
        self._refresh_status_chip()
        if data.get("checked") and not data.get("online"):
            self.statusBar().showMessage(
                data.get("detail") or "Этот компьютер отвязан от ключа. Онлайн выключен.",
                8000,
            )
            return
        if data.get("online"):
            run_async(
                self,
                self.sync.proposal_status,
                on_success=self._on_sync_notice,
                on_error=self._on_probe_err,
            )

    def _on_probe_err(self, _exc: BaseException) -> None:
        self._probe_busy = False

    def _on_sync_notice(self, data: dict) -> None:
        status = data.get("status")
        if status == "admin_changes" and data.get("notify"):
            self._ask_admin_changes(data.get("message") or "")
            return
        if not data.get("notify"):
            return
        self._reload_groups()
        self._reload_students()
        self._update_summary()
        message = data.get("message") or ""
        if status == "accepted":
            QMessageBox.information(self, "Синхронизация", message)
        elif status == "rejected":
            QMessageBox.warning(self, "Синхронизация", message)
        self.statusBar().showMessage(message, 8000)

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

    def _delete_group(self) -> None:
        group_id = self.group_filter.currentData()
        if group_id is None:
            QMessageBox.information(
                self,
                "Группа",
                "Сначала выберите конкретный взвод / группу в списке слева "
                "(не «Все доступные»).",
            )
            return
        name = self.group_filter.currentText()
        stats = self.db.group_summary(self.user, group_id)
        answer = QMessageBox.question(
            self,
            "Удалить группу",
            f"Удалить «{name}»?\n\n"
            f"Ученики ({stats['students']}) останутся в журнале, но окажутся без группы. "
            "Их стрельбы не удалятся.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.db.delete_group(int(group_id))
        except Exception as exc:
            QMessageBox.warning(self, "Группа", f"Не удалось удалить: {exc}")
            return
        self.card.set_student(None)
        self._reload_groups()
        self._reload_students()
        self.statusBar().showMessage(f"Группа «{name}» удалена", 4000)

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
        EntryDialog(self.db, self).exec()
        self._after_online_change()

    def _after_online_change(self) -> None:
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
                "Синхронизация доступна из личного кабинета. Войдите по ключу.",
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
        if result.get("status") == "admin_changes":
            self._ask_admin_changes(result.get("message") or "")
            return
        message = result.get("message") or ""
        if result.get("status") == "pending_approval":
            self.statusBar().showMessage(message, 8000)
            QMessageBox.information(self, "Синхронизация", message)
            return
        if result.get("status") == "accepted":
            message = message or "Изменения синхронизированы."
        elif result.get("status") == "rejected":
            message = message or "Изменения не синхронизированы."
        else:
            message = message or "Синхронизация выполнена."
        self.statusBar().showMessage(message, 8000)
        QMessageBox.information(self, "Синхронизация", message)

    def _ask_admin_changes(self, message: str) -> None:
        answer = QMessageBox.question(
            self,
            "Изменения администратора",
            message or "Администратор изменил состав. Чтобы синхронизироваться, примите его изменения.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            self.sync.db.set_setting("admin_hold", "1")
            self.statusBar().showMessage(
                "Синхронизация остановлена: изменение администратора не принято",
                8000,
            )
            QMessageBox.information(
                self,
                "Синхронизация остановлена",
                "Данные, включая взвод, остаются на этом компьютере. "
                "Пока вы не примете изменение администратора, ваши правки на сервер не уйдут.",
            )
            return
        self.statusBar().showMessage("Принимаем изменения администратора…")
        run_async(
            self,
            self.sync.accept_admin_changes,
            on_success=self._on_admin_ok,
            on_error=self._on_sync_err,
        )

    def _on_admin_ok(self, result: dict) -> None:
        self._reload_groups()
        self._reload_students()
        self._update_summary()
        message = result.get("message") or "Изменения администратора приняты."
        self.statusBar().showMessage(message, 8000)
        QMessageBox.information(self, "Синхронизация", message)

    def _on_sync_err(self, exc: BaseException) -> None:
        self._refresh_status_chip()
        if isinstance(exc, SyncError):
            QMessageBox.warning(self, "Синхронизация", str(exc))
        else:
            QMessageBox.critical(self, "Сеть", str(exc))
        self.statusBar().showMessage("Синхронизация не удалась", 4000)
