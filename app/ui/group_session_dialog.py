from __future__ import annotations

from datetime import date

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
)

from app.db import Database, Student, User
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
from app.ui.photo_results_dialog import PhotoResultsReviewDialog


class GroupSessionDialog(QDialog):
    """Одна стрельба для всего взвода: общие параметры + результаты по ученикам."""

    def __init__(self, db: Database, user: User, group_id: int, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.user = user
        self.group_id = group_id
        self.created_count = 0
        self.setWindowTitle("Стрельба для взвода")
        self.setMinimumSize(860, 620)

        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(
                "Общие параметры заполняются один раз. Для каждого ученика укажите "
                "попадания / очки / время — или опционально проанализируйте фото результатов."
            )
        )

        form = QFormLayout()
        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("dd.MM.yyyy")
        self.date_edit.setDate(QDate.currentDate())

        self.session_type = QComboBox()
        type_row = QHBoxLayout()
        type_row.addWidget(self.session_type, 1)
        add_type = QPushButton("Виды…")
        add_type.setObjectName("Secondary")
        add_type.clicked.connect(self._manage_types)
        type_row.addWidget(add_type)

        self.weapon = QComboBox()
        weapon_row = QHBoxLayout()
        weapon_row.addWidget(self.weapon, 1)
        add_weapon = QPushButton("Оружие…")
        add_weapon.setObjectName("Secondary")
        add_weapon.clicked.connect(self._manage_weapons)
        weapon_row.addWidget(add_weapon)
        self.weapon_hint = QLabel("")
        self.weapon_hint.setObjectName("Subtitle")
        self.weapon_hint.setWordWrap(True)

        self.criterion = QComboBox()
        crit_row = QHBoxLayout()
        crit_row.addWidget(self.criterion, 1)
        add_crit = QPushButton("Критерии…")
        add_crit.setObjectName("Secondary")
        add_crit.clicked.connect(self._manage_criteria)
        crit_row.addWidget(add_crit)

        self.shots = QSpinBox()
        self.shots.setRange(0, 1000)
        self.shots.setValue(4)

        self.exercise = QComboBox()
        exercise_row = QHBoxLayout()
        exercise_row.addWidget(self.exercise, 1)
        add_exercise = QPushButton("Упражнения…")
        add_exercise.setObjectName("Secondary")
        add_exercise.clicked.connect(self._manage_exercises)
        exercise_row.addWidget(add_exercise)
        self.exercise_hint = QLabel("")
        self.exercise_hint.setObjectName("Subtitle")
        self.exercise_hint.setWordWrap(True)

        self.target = QComboBox()
        target_row = QHBoxLayout()
        target_row.addWidget(self.target, 1)
        add_target = QPushButton("Мишени…")
        add_target.setObjectName("Secondary")
        add_target.clicked.connect(self._manage_targets)
        target_row.addWidget(add_target)
        self.target_hint = QLabel("")
        self.target_hint.setObjectName("Subtitle")
        self.target_hint.setWordWrap(True)

        self.distance = QComboBox()
        distance_row = QHBoxLayout()
        distance_row.addWidget(self.distance, 1)
        add_distance = QPushButton("Дистанции…")
        add_distance.setObjectName("Secondary")
        add_distance.clicked.connect(self._manage_distances)
        distance_row.addWidget(add_distance)
        self.distance_hint = QLabel("")
        self.distance_hint.setObjectName("Subtitle")
        self.distance_hint.setWordWrap(True)

        self.norm_time = QComboBox()
        norm_time_row = QHBoxLayout()
        norm_time_row.addWidget(self.norm_time, 1)
        add_norm_time = QPushButton("Норматив времени…")
        add_norm_time.setObjectName("Secondary")
        add_norm_time.clicked.connect(self._manage_norm_times)
        norm_time_row.addWidget(add_norm_time)
        self.norm_time_hint = QLabel("")
        self.norm_time_hint.setObjectName("Subtitle")
        self.norm_time_hint.setWordWrap(True)

        self.conditions = QLineEdit()
        self.note = QTextEdit()
        self.note.setMaximumHeight(60)
        self.note.setPlaceholderText("Общее примечание к занятию")

        form.addRow("Дата", self.date_edit)
        form.addRow("Вид занятия", type_row)
        form.addRow("Оружие", weapon_row)
        form.addRow("", self.weapon_hint)
        form.addRow("Упражнение", exercise_row)
        form.addRow("", self.exercise_hint)
        form.addRow("Мишень", target_row)
        form.addRow("", self.target_hint)
        form.addRow("Дистанция", distance_row)
        form.addRow("", self.distance_hint)
        form.addRow("Время норматива", norm_time_row)
        form.addRow("", self.norm_time_hint)
        form.addRow("Критерий оценки", crit_row)
        form.addRow("Сколько надо / выстрелов", self.shots)
        form.addRow("Условия", self.conditions)
        form.addRow("Примечание", self.note)
        layout.addLayout(form)

        results_head = QHBoxLayout()
        results_head.addWidget(QLabel("Результаты по ученикам"))
        results_head.addStretch(1)
        photo_btn = QPushButton("Проанализировать фото…")
        photo_btn.setObjectName("Secondary")
        photo_btn.clicked.connect(self._analyze_photo)
        results_head.addWidget(photo_btn)
        layout.addLayout(results_head)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["ФИО", "Попадания", "Очки", "Время ученика", "Включить"]
        )
        layout.addWidget(self.table, 1)

        fill_row = QHBoxLayout()
        fill_hits = QPushButton("Проставить всем попадания…")
        fill_hits.setObjectName("Secondary")
        fill_hits.clicked.connect(self._fill_hits)
        fill_score = QPushButton("Проставить всем очки…")
        fill_score.setObjectName("Secondary")
        fill_score.clicked.connect(self._fill_scores)
        fill_row.addWidget(fill_hits)
        fill_row.addWidget(fill_score)
        fill_row.addStretch(1)
        layout.addLayout(fill_row)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Создать для взвода")
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._reload_catalogs()
        self._load_students()

    def _reload_catalogs(self) -> None:
        cur_type = self.session_type.currentData()
        cur_weapon = self.weapon.currentData()
        cur_exercise = self.exercise.currentData()
        cur_target = self.target.currentData()
        cur_distance = self.distance.currentData()
        cur_norm_time = self.norm_time.currentData()
        cur_crit = self.criterion.currentData()

        self.session_type.clear()
        self.session_type.addItem("— не указан —", "")
        for t in self.db.list_session_types():
            self.session_type.addItem(t.name, t.name)
        if cur_type:
            idx = self.session_type.findData(cur_type)
            if idx >= 0:
                self.session_type.setCurrentIndex(idx)

        self.weapon.clear()
        self.weapon.addItem("— не выбрано —", None)
        weapons = self.db.list_weapons()
        for w in weapons:
            self.weapon.addItem(w.name, w.name)
        if cur_weapon:
            idx = self.weapon.findData(cur_weapon)
            if idx >= 0:
                self.weapon.setCurrentIndex(idx)
        self.weapon_hint.setText(
            ""
            if weapons
            else "Оружие не добавлено — нажмите «Оружие…», чтобы создать справочник."
        )

        self.exercise.clear()
        self.exercise.addItem("— не выбрано —", "")
        exercises = self.db.list_exercises()
        for e in exercises:
            self.exercise.addItem(e.name, e.name)
        if cur_exercise:
            idx = self.exercise.findData(cur_exercise)
            if idx >= 0:
                self.exercise.setCurrentIndex(idx)
        self.exercise_hint.setText(
            ""
            if exercises
            else "Упражнений нет — нажмите «Упражнения…»."
        )

        self.target.clear()
        self.target.addItem("— не выбрана —", "")
        targets = self.db.list_targets()
        for t in targets:
            mark = " 📷" if t.photo_path else ""
            self.target.addItem(f"{t.name}{mark}", t.name)
        if cur_target:
            idx = self.target.findData(cur_target)
            if idx >= 0:
                self.target.setCurrentIndex(idx)
        self.target_hint.setText(
            ""
            if targets
            else "Мишеней нет — нажмите «Мишени…» (можно с фото)."
        )

        self.distance.clear()
        self.distance.addItem("— не выбрана —", None)
        distances = self.db.list_distances()
        for d in distances:
            self.distance.addItem(d.name, d.name)
        if cur_distance:
            idx = self.distance.findData(cur_distance)
            if idx >= 0:
                self.distance.setCurrentIndex(idx)
        self.distance_hint.setText(
            ""
            if distances
            else "Дистанций нет — нажмите «Дистанции…»."
        )

        self.norm_time.clear()
        self.norm_time.addItem("— не выбран —", "")
        norm_times = self.db.list_norm_times()
        for n in norm_times:
            self.norm_time.addItem(n.name, n.name)
        if cur_norm_time:
            idx = self.norm_time.findData(cur_norm_time)
            if idx >= 0:
                self.norm_time.setCurrentIndex(idx)
        self.norm_time_hint.setText(
            ""
            if norm_times
            else "Нормативов времени нет — нажмите «Норматив времени…»."
        )

        self.criterion.clear()
        self.criterion.addItem("— без автооценки —", None)
        for c in self.db.list_grading_criteria():
            self.criterion.addItem(f"{c.name} (надо {c.shots_required})", c.id)
        if cur_crit is not None:
            idx = self.criterion.findData(cur_crit)
            if idx >= 0:
                self.criterion.setCurrentIndex(idx)
        crit = self._selected_criterion()
        if crit:
            self.shots.setValue(int(crit.shots_required))

    def _selected_criterion(self):
        cid = self.criterion.currentData()
        if cid is None:
            return None
        for c in self.db.list_grading_criteria():
            if c.id == cid:
                return c
        return None

    def _manage_weapons(self) -> None:
        WeaponsDialog(self.db, self.user, self).exec()
        self._reload_catalogs()

    def _manage_types(self) -> None:
        SessionTypesDialog(self.db, self.user, self).exec()
        self._reload_catalogs()

    def _manage_criteria(self) -> None:
        GradingCriteriaDialog(self.db, self.user, self).exec()
        self._reload_catalogs()

    def _manage_exercises(self) -> None:
        ExercisesDialog(self.db, self.user, self).exec()
        self._reload_catalogs()

    def _manage_targets(self) -> None:
        TargetsDialog(self.db, self.user, self).exec()
        self._reload_catalogs()

    def _manage_distances(self) -> None:
        DistancesDialog(self.db, self.user, self).exec()
        self._reload_catalogs()

    def _manage_norm_times(self) -> None:
        NormTimesDialog(self.db, self.user, self).exec()
        self._reload_catalogs()

    def _students(self) -> list[Student]:
        return self.db.list_students_for_user(self.user, self.group_id)

    def _load_students(self) -> None:
        students = self._students()
        self.table.setRowCount(len(students))
        for r, s in enumerate(students):
            name_item = QTableWidgetItem(s.full_name)
            name_item.setFlags(name_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            name_item.setData(Qt.ItemDataRole.UserRole, s.id)
            self.table.setItem(r, 0, name_item)

            hits = QDoubleSpinBox()
            hits.setRange(-1, 1000)
            hits.setDecimals(1)
            hits.setSpecialValueText("—")
            hits.setValue(-1)
            self.table.setCellWidget(r, 1, hits)

            score = QDoubleSpinBox()
            score.setRange(0, 1000)
            score.setDecimals(1)
            score.setValue(0)
            self.table.setCellWidget(r, 2, score)

            time_edit = QLineEdit()
            time_edit.setPlaceholderText("1:20")
            self.table.setCellWidget(r, 3, time_edit)

            include = QTableWidgetItem()
            include.setFlags(
                Qt.ItemFlag.ItemIsUserCheckable
                | Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
            )
            include.setCheckState(Qt.CheckState.Checked)
            self.table.setItem(r, 4, include)
        self.table.resizeColumnsToContents()
        self.table.setColumnWidth(0, 260)

    def _analyze_photo(self) -> None:
        students = self._students()
        if not students:
            QMessageBox.information(self, "Фото", "В группе нет учеников.")
            return
        dlg = PhotoResultsReviewDialog(self.db, self.user, students, self)
        if dlg.exec() != PhotoResultsReviewDialog.DialogCode.Accepted:
            return
        applied = 0
        for row in dlg.accepted_rows:
            if row.student_id is None:
                continue
            table_row = self._row_for_student(row.student_id)
            if table_row is None:
                continue
            hits_w = self.table.cellWidget(table_row, 1)
            score_w = self.table.cellWidget(table_row, 2)
            time_w = self.table.cellWidget(table_row, 3)
            include = self.table.item(table_row, 4)
            if isinstance(hits_w, QDoubleSpinBox) and row.parsed.hits is not None:
                hits_w.setValue(float(row.parsed.hits))
            if isinstance(score_w, QDoubleSpinBox):
                if row.parsed.score is not None:
                    score_w.setValue(float(row.parsed.score))
                elif row.parsed.hits is not None:
                    score_w.setValue(float(row.parsed.hits))
            if isinstance(time_w, QLineEdit) and row.parsed.time_text:
                time_w.setText(row.parsed.time_text)
            if include:
                include.setCheckState(Qt.CheckState.Checked)
            applied += 1
        QMessageBox.information(
            self,
            "Фото результатов",
            f"Подставлено из фото: {applied}.\n"
            "Пропущенные и нераспознанные строки заполните вручную.",
        )

    def _row_for_student(self, student_id: int) -> int | None:
        for r in range(self.table.rowCount()):
            item = self.table.item(r, 0)
            if item and item.data(Qt.ItemDataRole.UserRole) == student_id:
                return r
        return None

    def _fill_hits(self) -> None:
        value, ok = QInputDialog.getDouble(
            self, "Попадания", "Значение для всех отмеченных:", 0, 0, 1000, 1
        )
        if not ok:
            return
        for r in range(self.table.rowCount()):
            include = self.table.item(r, 4)
            if include and include.checkState() != Qt.CheckState.Checked:
                continue
            widget = self.table.cellWidget(r, 1)
            if isinstance(widget, QDoubleSpinBox):
                widget.setValue(value)

    def _fill_scores(self) -> None:
        value, ok = QInputDialog.getDouble(
            self, "Очки", "Значение для всех отмеченных:", 0, 0, 1000, 1
        )
        if not ok:
            return
        for r in range(self.table.rowCount()):
            include = self.table.item(r, 4)
            if include and include.checkState() != Qt.CheckState.Checked:
                continue
            widget = self.table.cellWidget(r, 2)
            if isinstance(widget, QDoubleSpinBox):
                widget.setValue(value)

    def _save(self) -> None:
        if self.table.rowCount() == 0:
            QMessageBox.warning(self, "Взвод", "В группе нет учеников.")
            return
        if not self.db.list_exercises():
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
        if not self.db.list_targets():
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
        if not self.db.list_distances():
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
        if not self.db.list_norm_times():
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
        weapons = self.db.list_weapons()
        if not weapons:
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

        qd = self.date_edit.date()
        session_date = date(qd.year(), qd.month(), qd.day()).isoformat()
        crit = self._selected_criterion()
        shots = int(self.shots.value()) if self.shots.value() > 0 else None
        common_note = self.note.toPlainText().strip()
        created = 0

        for r in range(self.table.rowCount()):
            include = self.table.item(r, 4)
            if not include or include.checkState() != Qt.CheckState.Checked:
                continue
            name_item = self.table.item(r, 0)
            if not name_item:
                continue
            student_id = name_item.data(Qt.ItemDataRole.UserRole)
            hits_w = self.table.cellWidget(r, 1)
            score_w = self.table.cellWidget(r, 2)
            time_w = self.table.cellWidget(r, 3)
            hits = (
                float(hits_w.value())
                if isinstance(hits_w, QDoubleSpinBox) and hits_w.value() >= 0
                else None
            )
            score = float(score_w.value()) if isinstance(score_w, QDoubleSpinBox) else 0.0
            session_time = time_w.text().strip() if isinstance(time_w, QLineEdit) else ""
            grade = grade_from_hits(hits, crit)
            passed = None
            if grade == "неудовлетворительно":
                passed = 0
            elif grade:
                passed = 1
            if score <= 0 and hits is not None:
                score = float(hits)

            self.db.add_session(
                student_id=student_id,
                session_date=session_date,
                score=score,
                created_by=self.user.id,
                weapon=self.weapon.currentData(),
                shots_count=shots,
                note=common_note,
                exercise=self.exercise.currentData() or "",
                grade=grade,
                hits=hits,
                passed=passed,
                conditions=self.conditions.text().strip(),
                distance=self.distance.currentData(),
                session_time=session_time,
                session_type=self.session_type.currentData() or "",
                target=self.target.currentData() or "",
                norm_time=self.norm_time.currentData() or "",
            )
            created += 1

        if created == 0:
            QMessageBox.warning(self, "Взвод", "Не выбран ни один ученик.")
            return
        self.created_count = created
        self.accept()
