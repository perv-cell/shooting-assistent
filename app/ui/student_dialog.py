from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QMessageBox,
    QTextEdit,
    QVBoxLayout,
)

from app.db import Database, Student, User


class StudentDialog(QDialog):
    def __init__(
        self,
        db: Database,
        user: User,
        student: Optional[Student] = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.user = user
        self.student = student
        self.setWindowTitle("Редактировать ученика" if student else "Новый ученик")
        self.setMinimumWidth(480)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.name = QLineEdit(student.full_name if student else "")
        self.number = QLineEdit(student.personal_number if student else "")
        self.rank = QLineEdit(student.rank if student else "")
        self.course = QLineEdit(student.course if student else "")
        self.specialty = QLineEdit(student.specialty if student else "")
        self.phone = QLineEdit(student.phone if student else "")
        self.notes = QTextEdit(student.notes if student else "")
        self.notes.setMaximumHeight(80)

        self.group = QComboBox()
        self.group.addItem("Без группы", None)
        selected_group = student.group_id if student else None
        for g in self.db.list_groups_for_user(self.user):
            self.group.addItem(g.name, g.id)
        if selected_group is not None:
            idx = self.group.findData(selected_group)
            if idx >= 0:
                self.group.setCurrentIndex(idx)

        form.addRow("ФИО *", self.name)
        form.addRow("Личный номер", self.number)
        form.addRow("Звание", self.rank)
        form.addRow("Курс / год", self.course)
        form.addRow("Специальность / оружие", self.specialty)
        form.addRow("Телефон", self.phone)
        form.addRow("Группа / взвод", self.group)
        form.addRow("Заметки", self.notes)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _save(self) -> None:
        if not self.name.text().strip():
            QMessageBox.warning(self, "Ученик", "Укажите ФИО.")
            return
        data = dict(
            full_name=self.name.text().strip(),
            personal_number=self.number.text().strip(),
            group_id=self.group.currentData(),
            rank=self.rank.text().strip(),
            course=self.course.text().strip(),
            specialty=self.specialty.text().strip(),
            phone=self.phone.text().strip(),
            notes=self.notes.toPlainText().strip(),
        )
        if self.student:
            self.db.update_student(self.student.id, **data)
        else:
            self.db.create_student(creator_id=self.user.id, **data)
        self.accept()
