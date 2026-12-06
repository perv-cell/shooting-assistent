from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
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
from app.services.excel_import import (
    FIELD_LABELS,
    REQUIRED_FIELDS,
    ImportPreview,
    apply_mapping,
    guess_mapping,
    load_workbook_preview,
)


class ImportWizardDialog(QDialog):
    def __init__(self, db: Database, user: User, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.user = user
        self.preview: Optional[ImportPreview] = None
        self.imported_count = 0

        self.setWindowTitle("Импорт статистики (адаптивный)")
        self.setMinimumSize(780, 560)

        root = QVBoxLayout(self)
        root.addWidget(QLabel(
            "Выберите файл Excel/CSV и укажите, какая колонка чему соответствует.\n"
            "Профиль сопоставления можно сохранить — следующий похожий файл подставится сам."
        ))

        file_row = QHBoxLayout()
        self.path_edit = QLineEdit()
        self.path_edit.setReadOnly(True)
        browse = QPushButton("Обзор…")
        browse.setObjectName("Secondary")
        browse.clicked.connect(self._browse)
        file_row.addWidget(self.path_edit, 1)
        file_row.addWidget(browse)
        root.addLayout(file_row)

        sheet_row = QHBoxLayout()
        sheet_row.addWidget(QLabel("Лист:"))
        self.sheet_combo = QComboBox()
        self.sheet_combo.currentTextChanged.connect(self._reload_sheet)
        sheet_row.addWidget(self.sheet_combo, 1)
        root.addLayout(sheet_row)

        profile_row = QHBoxLayout()
        profile_row.addWidget(QLabel("Профиль:"))
        self.profile_combo = QComboBox()
        self._reload_profiles()
        apply_profile = QPushButton("Применить профиль")
        apply_profile.setObjectName("Secondary")
        apply_profile.clicked.connect(self._apply_selected_profile)
        profile_row.addWidget(self.profile_combo, 1)
        profile_row.addWidget(apply_profile)
        root.addLayout(profile_row)

        self.map_form = QFormLayout()
        self.field_combos: dict[str, QComboBox] = {}
        for key, label in FIELD_LABELS.items():
            combo = QComboBox()
            combo.addItem("— не использовать —", None)
            self.field_combos[key] = combo
            self.map_form.addRow(label, combo)
        root.addLayout(self.map_form)

        root.addWidget(QLabel("Превью данных:"))
        self.table = QTableWidget(0, 0)
        root.addWidget(self.table, 1)

        save_row = QHBoxLayout()
        self.profile_name = QLineEdit()
        self.profile_name.setPlaceholderText("Имя профиля, например: Взвод А — ведомость")
        save_btn = QPushButton("Сохранить профиль")
        save_btn.setObjectName("Secondary")
        save_btn.clicked.connect(self._save_profile)
        save_row.addWidget(self.profile_name, 1)
        save_row.addWidget(save_btn)
        root.addLayout(save_row)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Импортировать")
        buttons.accepted.connect(self._import)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _reload_profiles(self) -> None:
        self.profile_combo.clear()
        self.profile_combo.addItem("— без профиля —", None)
        for p in self.db.list_import_profiles(self.user.id):
            self.profile_combo.addItem(p["name"], p)

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Файл статистики",
            "",
            "Таблицы (*.xlsx *.xlsm *.xls *.csv *.tsv);;Все файлы (*)",
        )
        if not path:
            return
        self.path_edit.setText(path)
        try:
            preview = load_workbook_preview(path)
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка чтения", str(exc))
            return
        self.preview = preview
        self.sheet_combo.blockSignals(True)
        self.sheet_combo.clear()
        self.sheet_combo.addItems(preview.sheet_names)
        self.sheet_combo.blockSignals(False)
        self._populate_from_preview(preview)

    def _reload_sheet(self, sheet: str) -> None:
        if not self.path_edit.text() or not sheet:
            return
        try:
            preview = load_workbook_preview(self.path_edit.text(), sheet=sheet)
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка чтения", str(exc))
            return
        self.preview = preview
        self._populate_from_preview(preview)

    def _populate_from_preview(self, preview: ImportPreview) -> None:
        for combo in self.field_combos.values():
            combo.blockSignals(True)
            combo.clear()
            combo.addItem("— не использовать —", None)
            for col in preview.columns:
                combo.addItem(col, col)
            combo.blockSignals(False)

        guessed = guess_mapping(preview.columns)
        for field, col in guessed.items():
            combo = self.field_combos[field]
            if col:
                idx = combo.findData(col)
                if idx >= 0:
                    combo.setCurrentIndex(idx)

        self.table.clear()
        self.table.setColumnCount(len(preview.columns))
        self.table.setHorizontalHeaderLabels(preview.columns)
        self.table.setRowCount(len(preview.sample_rows))
        for r, row in enumerate(preview.sample_rows):
            for c, col in enumerate(preview.columns):
                self.table.setItem(r, c, QTableWidgetItem(str(row.get(col, ""))))
        self.table.resizeColumnsToContents()

    def _current_mapping(self) -> dict[str, Optional[str]]:
        return {k: c.currentData() for k, c in self.field_combos.items()}

    def _apply_selected_profile(self) -> None:
        data = self.profile_combo.currentData()
        if not data or not self.preview:
            return
        mapping = data["mapping"]
        for field, col in mapping.items():
            combo = self.field_combos.get(field)
            if not combo:
                continue
            idx = combo.findData(col) if col else 0
            combo.setCurrentIndex(max(0, idx))

    def _save_profile(self) -> None:
        name = self.profile_name.text().strip()
        if not name:
            QMessageBox.warning(self, "Профиль", "Укажите имя профиля.")
            return
        self.db.save_import_profile(name, self._current_mapping(), self.user.id)
        self._reload_profiles()
        QMessageBox.information(self, "Профиль", "Профиль сохранён.")

    def _import(self) -> None:
        if not self.preview:
            QMessageBox.warning(self, "Импорт", "Сначала выберите файл.")
            return
        mapping = self._current_mapping()
        try:
            rows, errors = apply_mapping(self.preview.dataframe, mapping)
        except ValueError as exc:
            QMessageBox.warning(self, "Сопоставление", str(exc))
            return
        if not rows:
            QMessageBox.warning(self, "Импорт", "Нет строк для импорта.")
            return

        # Группы по имени
        groups = {g.name.lower(): g for g in self.db.list_groups_for_user(self.user)}
        count = 0
        for row in rows:
            group_id = None
            gname = row.get("group_name")
            if gname:
                existing = groups.get(gname.lower())
                if existing:
                    group_id = existing.id
                else:
                    created = self.db.create_group(gname, "Создано при импорте", self.user.id)
                    groups[gname.lower()] = created
                    group_id = created.id

            student = self.db.find_student_by_name(row["student_name"], group_id)
            if not student:
                # поиск без группы
                student = self.db.find_student_by_name(row["student_name"])
            if not student:
                student = self.db.create_student(
                    row["student_name"],
                    row.get("personal_number") or "",
                    group_id,
                    self.user.id,
                    rank=row.get("rank") or "",
                    course=row.get("course") or "",
                    specialty=row.get("specialty") or "",
                )
            elif any(row.get(k) for k in ("rank", "course", "specialty", "personal_number")):
                self.db.update_student(
                    student.id,
                    full_name=student.full_name,
                    personal_number=row.get("personal_number") or student.personal_number,
                    group_id=student.group_id or group_id,
                    rank=row.get("rank") or student.rank,
                    course=row.get("course") or student.course,
                    specialty=row.get("specialty") or student.specialty,
                    phone=student.phone,
                    notes=student.notes,
                )
            self.db.add_session(
                student_id=student.id,
                session_date=row["date"],
                score=row["score"],
                created_by=self.user.id,
                distance=row.get("distance"),
                weapon=row.get("weapon"),
                shots_count=row.get("shots_count"),
                note=row.get("note") or "",
                raw_meta=row.get("raw") or {},
                exercise=row.get("exercise") or "",
                grade=row.get("grade") or "",
                hits=row.get("hits"),
                norm_score=row.get("norm_score"),
                passed=row.get("passed"),
                conditions=row.get("conditions") or "",
            )
            count += 1

        self.imported_count = count
        msg = f"Импортировано записей: {count}."
        if errors:
            msg += f"\nПропущено строк: {len(errors)}."
            if len(errors) <= 8:
                msg += "\n" + "\n".join(errors)
        QMessageBox.information(self, "Импорт завершён", msg)
        self.accept()
