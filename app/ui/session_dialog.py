from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
)

from app.db import Database, User
from app.services.grading import grade_from_hits
from app.ui.catalog_dialogs import (
    DistancesDialog,
    ExercisesDialog,
    GradingCriteriaDialog,
    NormTimesDialog,
    SessionTypesDialog,
    TargetsDialog,
    WeaponsDialog,
)


class SessionDialog(QDialog):
    def __init__(
        self,
        db: Optional[Database] = None,
        user: Optional[User] = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.user = user
        self.setWindowTitle("Добавить стрельбу")
        self.setMinimumWidth(540)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("dd.MM.yyyy")
        self.date_edit.setDate(QDate.currentDate())

        self.session_type = QComboBox()
        self.session_type_hint = QLabel("")
        self.session_type_hint.setObjectName("Subtitle")
        self.session_type_hint.setWordWrap(True)
        type_row = QHBoxLayout()
        type_row.addWidget(self.session_type, 1)
        self.add_type_btn = QPushButton("Добавить вид…")
        self.add_type_btn.setObjectName("Secondary")
        self.add_type_btn.clicked.connect(self._manage_types)
        type_row.addWidget(self.add_type_btn)

        self.score = QDoubleSpinBox()
        self.score.setRange(0, 1000)
        self.score.setDecimals(1)
        self.score.setValue(0)

        self.norm = QDoubleSpinBox()
        self.norm.setRange(0, 1000)
        self.norm.setDecimals(1)
        self.norm.setSpecialValueText("—")
        self.norm.setValue(0)

        self.hits = QDoubleSpinBox()
        self.hits.setRange(-1, 1000)
        self.hits.setDecimals(1)
        self.hits.setSpecialValueText("—")
        self.hits.setValue(-1)
        self.hits.valueChanged.connect(self._maybe_apply_grade)

        self.shots = QSpinBox()
        self.shots.setRange(-1, 1000)
        self.shots.setSpecialValueText("—")
        self.shots.setValue(-1)

        self.criterion = QComboBox()
        self.criterion.currentIndexChanged.connect(self._on_criterion_changed)
        crit_row = QHBoxLayout()
        crit_row.addWidget(self.criterion, 1)
        self.add_crit_btn = QPushButton("Критерии…")
        self.add_crit_btn.setObjectName("Secondary")
        self.add_crit_btn.clicked.connect(self._manage_criteria)
        crit_row.addWidget(self.add_crit_btn)

        self.norm_time = QComboBox()
        norm_time_row = QHBoxLayout()
        norm_time_row.addWidget(self.norm_time, 1)
        self.add_norm_time_btn = QPushButton("Добавить норматив…")
        self.add_norm_time_btn.setObjectName("Secondary")
        self.add_norm_time_btn.clicked.connect(self._manage_norm_times)
        norm_time_row.addWidget(self.add_norm_time_btn)
        self.norm_time_hint = QLabel("")
        self.norm_time_hint.setObjectName("Subtitle")
        self.norm_time_hint.setWordWrap(True)

        self.session_time = QLineEdit()
        self.session_time.setPlaceholderText("Фактическое время ученика: 1:25 или 85 сек")

        self.exercise = QComboBox()
        exercise_row = QHBoxLayout()
        exercise_row.addWidget(self.exercise, 1)
        self.add_exercise_btn = QPushButton("Добавить упражнение…")
        self.add_exercise_btn.setObjectName("Secondary")
        self.add_exercise_btn.clicked.connect(self._manage_exercises)
        exercise_row.addWidget(self.add_exercise_btn)
        self.exercise_hint = QLabel("")
        self.exercise_hint.setObjectName("Subtitle")
        self.exercise_hint.setWordWrap(True)

        self.weapon = QComboBox()
        weapon_row = QHBoxLayout()
        weapon_row.addWidget(self.weapon, 1)
        self.add_weapon_btn = QPushButton("Добавить оружие…")
        self.add_weapon_btn.setObjectName("Secondary")
        self.add_weapon_btn.clicked.connect(self._manage_weapons)
        weapon_row.addWidget(self.add_weapon_btn)
        self.weapon_hint = QLabel("")
        self.weapon_hint.setObjectName("Subtitle")
        self.weapon_hint.setWordWrap(True)

        self.target = QComboBox()
        self.target.currentIndexChanged.connect(self._update_target_preview)
        target_row = QHBoxLayout()
        target_row.addWidget(self.target, 1)
        self.add_target_btn = QPushButton("Добавить мишень…")
        self.add_target_btn.setObjectName("Secondary")
        self.add_target_btn.clicked.connect(self._manage_targets)
        target_row.addWidget(self.add_target_btn)
        self.target_hint = QLabel("")
        self.target_hint.setObjectName("Subtitle")
        self.target_hint.setWordWrap(True)
        self.target_preview = QLabel("Превью мишени")
        self.target_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.target_preview.setMinimumHeight(100)
        self.target_preview.setMaximumHeight(140)
        self.target_preview.setStyleSheet(
            "background:#f7f9fc;border:1px solid #d5dde8;border-radius:6px;"
        )

        self.distance = QComboBox()
        distance_row = QHBoxLayout()
        distance_row.addWidget(self.distance, 1)
        self.add_distance_btn = QPushButton("Добавить дистанцию…")
        self.add_distance_btn.setObjectName("Secondary")
        self.add_distance_btn.clicked.connect(self._manage_distances)
        distance_row.addWidget(self.add_distance_btn)
        self.distance_hint = QLabel("")
        self.distance_hint.setObjectName("Subtitle")
        self.distance_hint.setWordWrap(True)

        self.conditions = QLineEdit()
        self.conditions.setPlaceholderText("День / ночь / погода…")

        self.grade = QComboBox()
        self.grade.addItems(
            ["—", "отлично", "хорошо", "удовлетворительно", "неудовлетворительно"]
        )

        self.passed = QComboBox()
        self.passed.addItem("— не указано —", None)
        self.passed.addItem("Сдал", 1)
        self.passed.addItem("Не сдал", 0)

        self.note = QTextEdit()
        self.note.setPlaceholderText("Краткий комментарий к занятию")
        self.note.setMaximumHeight(80)

        form.addRow("Дата", self.date_edit)
        form.addRow("Вид занятия", type_row)
        form.addRow("", self.session_type_hint)
        form.addRow("Результат / очки *", self.score)
        form.addRow("Норматив", self.norm)
        form.addRow("Критерий оценки", crit_row)
        form.addRow("Попадания (факт)", self.hits)
        form.addRow("Сколько надо / выстрелов", self.shots)
        form.addRow("Время норматива", norm_time_row)
        form.addRow("", self.norm_time_hint)
        form.addRow("Время ученика", self.session_time)
        form.addRow("Упражнение", exercise_row)
        form.addRow("", self.exercise_hint)
        form.addRow("Оружие", weapon_row)
        form.addRow("", self.weapon_hint)
        form.addRow("Мишень", target_row)
        form.addRow("", self.target_hint)
        form.addRow("", self.target_preview)
        form.addRow("Дистанция", distance_row)
        form.addRow("", self.distance_hint)
        form.addRow("Условия", self.conditions)
        form.addRow("Оценка", self.grade)
        form.addRow("Сдал / не сдал", self.passed)
        form.addRow("Примечание", self.note)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._reload_catalogs()

    def _reload_catalogs(self) -> None:
        current_type = self.session_type.currentData()
        current_weapon = self.weapon.currentData()
        current_exercise = self.exercise.currentData()
        current_target = self.target.currentData()
        current_distance = self.distance.currentData()
        current_norm_time = self.norm_time.currentData()
        current_crit = self.criterion.currentData()

        self.session_type.blockSignals(True)
        self.session_type.clear()
        self.session_type.addItem("— не указан —", "")
        types = self.db.list_session_types() if self.db else []
        for t in types:
            self.session_type.addItem(t.name, t.name)
        if current_type:
            idx = self.session_type.findData(current_type)
            if idx >= 0:
                self.session_type.setCurrentIndex(idx)
        self.session_type.blockSignals(False)
        self.session_type_hint.setText(
            "" if types else "Видов занятий ещё нет — нажмите «Добавить вид…»."
        )

        self.exercise.blockSignals(True)
        self.exercise.clear()
        self.exercise.addItem("— не выбрано —", "")
        exercises = self.db.list_exercises() if self.db else []
        for e in exercises:
            self.exercise.addItem(e.name, e.name)
        if current_exercise:
            idx = self.exercise.findData(current_exercise)
            if idx >= 0:
                self.exercise.setCurrentIndex(idx)
        self.exercise.blockSignals(False)
        self.exercise_hint.setText(
            ""
            if exercises
            else "Упражнений ещё нет — нажмите «Добавить упражнение…»."
        )

        self.weapon.blockSignals(True)
        self.weapon.clear()
        self.weapon.addItem("— не выбрано —", None)
        weapons = self.db.list_weapons() if self.db else []
        for w in weapons:
            self.weapon.addItem(w.name, w.name)
        if current_weapon:
            idx = self.weapon.findData(current_weapon)
            if idx >= 0:
                self.weapon.setCurrentIndex(idx)
        self.weapon.blockSignals(False)
        self.weapon_hint.setText(
            ""
            if weapons
            else "Оружие ещё не добавлено — нажмите «Добавить оружие…»."
        )

        self.target.blockSignals(True)
        self.target.clear()
        self.target.addItem("— не выбрана —", "")
        targets = self.db.list_targets() if self.db else []
        for t in targets:
            mark = " 📷" if t.photo_path else ""
            self.target.addItem(f"{t.name}{mark}", t.name)
        if current_target:
            idx = self.target.findData(current_target)
            if idx >= 0:
                self.target.setCurrentIndex(idx)
        self.target.blockSignals(False)
        self.target_hint.setText(
            ""
            if targets
            else "Мишеней ещё нет — нажмите «Добавить мишень…» (можно с фото)."
        )
        self._update_target_preview()

        self.distance.blockSignals(True)
        self.distance.clear()
        self.distance.addItem("— не выбрана —", None)
        distances = self.db.list_distances() if self.db else []
        for d in distances:
            self.distance.addItem(d.name, d.name)
        if current_distance:
            idx = self.distance.findData(current_distance)
            if idx >= 0:
                self.distance.setCurrentIndex(idx)
        self.distance.blockSignals(False)
        self.distance_hint.setText(
            ""
            if distances
            else "Дистанций ещё нет — нажмите «Добавить дистанцию…»."
        )

        self.norm_time.blockSignals(True)
        self.norm_time.clear()
        self.norm_time.addItem("— не выбран —", "")
        norm_times = self.db.list_norm_times() if self.db else []
        for n in norm_times:
            self.norm_time.addItem(n.name, n.name)
        if current_norm_time:
            idx = self.norm_time.findData(current_norm_time)
            if idx >= 0:
                self.norm_time.setCurrentIndex(idx)
        self.norm_time.blockSignals(False)
        self.norm_time_hint.setText(
            ""
            if norm_times
            else "Нормативов времени ещё нет — нажмите «Добавить норматив…»."
        )

        self.criterion.blockSignals(True)
        self.criterion.clear()
        self.criterion.addItem("— без автооценки —", None)
        criteria = self.db.list_grading_criteria() if self.db else []
        for c in criteria:
            self.criterion.addItem(f"{c.name} (надо {c.shots_required})", c.id)
        if current_crit is not None:
            idx = self.criterion.findData(current_crit)
            if idx >= 0:
                self.criterion.setCurrentIndex(idx)
        self.criterion.blockSignals(False)
        self._on_criterion_changed()

        has_db = self.db is not None and self.user is not None
        for btn in (
            self.add_type_btn,
            self.add_weapon_btn,
            self.add_crit_btn,
            self.add_exercise_btn,
            self.add_target_btn,
            self.add_distance_btn,
            self.add_norm_time_btn,
        ):
            btn.setEnabled(has_db)

    def _update_target_preview(self) -> None:
        self.target_preview.clear()
        self.target_preview.setText("Превью мишени")
        name = self.target.currentData() or ""
        if not name or not self.db:
            return
        target = self.db.get_target_by_name(name)
        if not target or not target.photo_path:
            return
        path = Path(target.photo_path)
        if not path.exists():
            self.target_preview.setText("Фото мишени не найдено")
            return
        pix = QPixmap(str(path))
        if pix.isNull():
            return
        self.target_preview.setPixmap(
            pix.scaled(
                280,
                120,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def _manage_weapons(self) -> None:
        if not self.db or not self.user:
            return
        WeaponsDialog(self.db, self.user, self).exec()
        self._reload_catalogs()

    def _manage_types(self) -> None:
        if not self.db or not self.user:
            return
        SessionTypesDialog(self.db, self.user, self).exec()
        self._reload_catalogs()

    def _manage_criteria(self) -> None:
        if not self.db or not self.user:
            return
        GradingCriteriaDialog(self.db, self.user, self).exec()
        self._reload_catalogs()

    def _manage_exercises(self) -> None:
        if not self.db or not self.user:
            return
        ExercisesDialog(self.db, self.user, self).exec()
        self._reload_catalogs()

    def _manage_targets(self) -> None:
        if not self.db or not self.user:
            return
        TargetsDialog(self.db, self.user, self).exec()
        self._reload_catalogs()

    def _manage_distances(self) -> None:
        if not self.db or not self.user:
            return
        DistancesDialog(self.db, self.user, self).exec()
        self._reload_catalogs()

    def _manage_norm_times(self) -> None:
        if not self.db or not self.user:
            return
        NormTimesDialog(self.db, self.user, self).exec()
        self._reload_catalogs()

    def _selected_criterion(self):
        if not self.db:
            return None
        cid = self.criterion.currentData()
        if cid is None:
            return None
        for c in self.db.list_grading_criteria():
            if c.id == cid:
                return c
        return None

    def _on_criterion_changed(self) -> None:
        crit = self._selected_criterion()
        if crit and self.shots.value() < 0:
            self.shots.setValue(int(crit.shots_required))
        self._maybe_apply_grade()

    def _maybe_apply_grade(self) -> None:
        crit = self._selected_criterion()
        hits = float(self.hits.value()) if self.hits.value() >= 0 else None
        grade = grade_from_hits(hits, crit)
        if not grade:
            return
        idx = self.grade.findText(grade)
        if idx >= 0:
            self.grade.setCurrentIndex(idx)
        if grade == "неудовлетворительно":
            self.passed.setCurrentIndex(self.passed.findData(0))
        elif grade in {"отлично", "хорошо", "удовлетворительно"}:
            self.passed.setCurrentIndex(self.passed.findData(1))

    def accept(self) -> None:
        if self.db and not self.db.list_exercises() and not self.exercise.currentData():
            answer = QMessageBox.question(
                self,
                "Упражнение",
                "Справочник упражнений пуст. Добавить упражнение сейчас?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if answer == QMessageBox.StandardButton.Yes:
                self._manage_exercises()
                return
        if self.db and not self.db.list_targets() and not self.target.currentData():
            answer = QMessageBox.question(
                self,
                "Мишень",
                "Справочник мишеней пуст. Добавить мишень (с фото) сейчас?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if answer == QMessageBox.StandardButton.Yes:
                self._manage_targets()
                return
        if self.db and not self.db.list_distances() and self.distance.currentData() is None:
            answer = QMessageBox.question(
                self,
                "Дистанция",
                "Справочник дистанций пуст. Добавить дистанцию сейчас?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if answer == QMessageBox.StandardButton.Yes:
                self._manage_distances()
                return
        if self.db and not self.db.list_norm_times() and not self.norm_time.currentData():
            answer = QMessageBox.question(
                self,
                "Время норматива",
                "Справочник нормативов времени пуст. Добавить норматив сейчас?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if answer == QMessageBox.StandardButton.Yes:
                self._manage_norm_times()
                return
        weapons = self.db.list_weapons() if self.db else []
        if not weapons and self.weapon.currentData() is None:
            answer = QMessageBox.question(
                self,
                "Оружие",
                "Справочник оружия пуст. Добавить оружие сейчас?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if answer == QMessageBox.StandardButton.Yes:
                self._manage_weapons()
                return
        super().accept()

    def payload(self) -> dict:
        qd = self.date_edit.date()
        session_date = date(qd.year(), qd.month(), qd.day()).isoformat()
        grade = self.grade.currentText()
        return {
            "session_date": session_date,
            "score": float(self.score.value()),
            "norm_score": float(self.norm.value()) if self.norm.value() > 0 else None,
            "hits": float(self.hits.value()) if self.hits.value() >= 0 else None,
            "shots_count": int(self.shots.value()) if self.shots.value() >= 0 else None,
            "session_time": self.session_time.text().strip(),
            "norm_time": self.norm_time.currentData() or "",
            "exercise": self.exercise.currentData() or "",
            "weapon": self.weapon.currentData(),
            "target": self.target.currentData() or "",
            "distance": self.distance.currentData(),
            "conditions": self.conditions.text().strip(),
            "grade": "" if grade == "—" else grade,
            "passed": self.passed.currentData(),
            "note": self.note.toPlainText().strip(),
            "session_type": self.session_type.currentData() or "",
        }
