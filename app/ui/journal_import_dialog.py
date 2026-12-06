from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from app.db import Database, User
from app.services.journal_commit import commit_journal_import
from app.services.journal_import import JournalParseResult, parse_journal_workbook


class JournalImportDialog(QDialog):
    def __init__(self, db: Database, user: User, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.user = user
        self.parsed: JournalParseResult | None = None
        self.imported_sessions = 0
        self.imported_students = 0

        self.setWindowTitle("Импорт журнала взвода")
        self.setMinimumSize(900, 620)

        root = QVBoxLayout(self)
        root.addWidget(
            QLabel(
                "Загрузите xlsx-журнал кафедры (листы семестра с занятиями в ширину).\n"
                "Программа сама найдёт даты, преподавателей, упражнения и оценки курсантов."
            )
        )

        file_row = QHBoxLayout()
        self.path_edit = QLineEdit()
        self.path_edit.setReadOnly(True)
        browse = QPushButton("Обзор…")
        browse.setObjectName("Secondary")
        browse.clicked.connect(self._browse)
        file_row.addWidget(self.path_edit, 1)
        file_row.addWidget(browse)
        root.addLayout(file_row)

        form = QFormLayout()
        self.group_edit = QLineEdit()
        self.group_edit.setPlaceholderText("Например: 931")
        self.skip_dupes = QCheckBox("Пропускать уже импортированные занятия")
        self.skip_dupes.setChecked(True)
        self.include_roster = QCheckBox("Добавить состав с листа «Лист1», даже без оценок")
        self.include_roster.setChecked(True)
        form.addRow("Группа / взвод", self.group_edit)
        form.addRow("", self.skip_dupes)
        form.addRow("", self.include_roster)
        root.addLayout(form)

        self.summary = QLabel("Файл не выбран")
        self.summary.setObjectName("Subtitle")
        self.summary.setWordWrap(True)
        root.addWidget(self.summary)

        root.addWidget(QLabel("Найденные занятия (превью)"))
        self.lessons_table = QTableWidget(0, 6)
        self.lessons_table.setHorizontalHeaderLabels(
            ["Лист", "Дата", "Время", "Преподаватели", "Пункт / упражнение", "Описание"]
        )
        self.lessons_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.lessons_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        root.addWidget(self.lessons_table, 1)

        root.addWidget(QLabel("Курсанты и результаты (превью)"))
        self.results_table = QTableWidget(0, 7)
        self.results_table.setHorizontalHeaderLabels(
            ["ФИО", "Дата", "Лист", "Оценка", "В журнал", "Расход", "Преподаватели"]
        )
        self.results_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.results_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        root.addWidget(self.results_table, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Импортировать")
        buttons.accepted.connect(self._import)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Журнал взвода",
            "",
            "Excel (*.xlsx *.xlsm *.xls);;Все файлы (*)",
        )
        if not path:
            return
        self.path_edit.setText(path)
        try:
            parsed = parse_journal_workbook(path)
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка чтения", str(exc))
            return
        self.parsed = parsed
        if not self.group_edit.text().strip():
            self.group_edit.setText(parsed.platoon_hint)
        self._fill_preview(parsed)

    def _fill_preview(self, parsed: JournalParseResult) -> None:
        warn = ""
        if parsed.warnings:
            warn = "\nПредупреждения: " + "; ".join(parsed.warnings[:5])
            if len(parsed.warnings) > 5:
                warn += f" … (+{len(parsed.warnings) - 5})"

        self.summary.setText(
            f"Листов в файле: {len(parsed.sheets)} · Занятий: {len(parsed.lessons)} · "
            f"Результатов: {len(parsed.results)} · Курсантов: {len(parsed.student_names)} · "
            f"Состав (Лист1): {len(parsed.roster)}"
            f"{warn}"
        )

        self.lessons_table.setRowCount(len(parsed.lessons))
        for r, lesson in enumerate(parsed.lessons):
            vals = [
                lesson.sheet,
                lesson.date or "—",
                lesson.time or "—",
                lesson.teachers or "—",
                lesson.exercise_code or "—",
                (lesson.description or "—")[:80],
            ]
            for c, val in enumerate(vals):
                self.lessons_table.setItem(r, c, QTableWidgetItem(str(val)))
        self.lessons_table.resizeColumnsToContents()

        preview_rows = parsed.results[:200]
        self.results_table.setRowCount(len(preview_rows))
        for r, item in enumerate(preview_rows):
            vals = [
                item.student_name,
                item.lesson_date,
                item.sheet,
                item.score if item.score is not None else "—",
                item.journal_grade if item.journal_grade is not None else "—",
                item.ammo if item.ammo is not None else "—",
                item.teachers or "—",
            ]
            for c, val in enumerate(vals):
                self.results_table.setItem(r, c, QTableWidgetItem(str(val)))
        self.results_table.resizeColumnsToContents()

    def _import(self) -> None:
        if not self.parsed:
            QMessageBox.warning(self, "Импорт", "Сначала выберите файл журнала.")
            return
        if not self.parsed.results and not (
            self.include_roster.isChecked() and self.parsed.roster
        ):
            QMessageBox.warning(self, "Импорт", "В файле нет данных для импорта.")
            return

        group_name = self.group_edit.text().strip() or self.parsed.platoon_hint
        try:
            stats = commit_journal_import(
                self.db,
                self.user,
                self.parsed,
                group_name=group_name,
                skip_duplicates=self.skip_dupes.isChecked(),
                include_roster_only=self.include_roster.isChecked(),
            )
        except Exception as exc:
            QMessageBox.critical(self, "Импорт", f"Не удалось записать данные: {exc}")
            return

        self.imported_sessions = stats.sessions_created
        self.imported_students = stats.students_created
        QMessageBox.information(
            self,
            "Импорт завершён",
            (
                f"Группа: {stats.group_name}\n"
                f"Новых курсантов: {stats.students_created}\n"
                f"Уже были: {stats.students_existing}\n"
                f"Занятий записано: {stats.sessions_created}\n"
                f"Пропущено дубликатов: {stats.sessions_skipped}"
            ),
        )
        self.accept()
