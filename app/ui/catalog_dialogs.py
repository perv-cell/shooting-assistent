from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from app.db import Database, User
from app.services.media_service import store_target_photo


class WeaponsDialog(QDialog):
    def __init__(self, db: Database, user: User, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.user = user
        self.setWindowTitle("Оружие")
        self.setMinimumSize(420, 360)
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel("Справочник оружия. Добавьте образцы, чтобы выбирать их в стрельбах.")
        )
        self.list = QListWidget()
        layout.addWidget(self.list, 1)
        row = QHBoxLayout()
        add_btn = QPushButton("Добавить")
        add_btn.clicked.connect(self._add)
        del_btn = QPushButton("Удалить")
        del_btn.setObjectName("Danger")
        del_btn.clicked.connect(self._delete)
        row.addWidget(add_btn)
        row.addWidget(del_btn)
        row.addStretch(1)
        layout.addLayout(row)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        close.accepted.connect(self.accept)
        layout.addWidget(close)
        self.reload()

    def reload(self) -> None:
        self.list.clear()
        for w in self.db.list_weapons():
            item = QListWidgetItem(w.name)
            item.setData(Qt.ItemDataRole.UserRole, w.id)
            if w.description:
                item.setToolTip(w.description)
            self.list.addItem(item)

    def _add(self) -> None:
        name, ok = QInputDialog.getText(self, "Оружие", "Название оружия:")
        if not ok or not name.strip():
            return
        try:
            self.db.add_weapon(name.strip(), self.user.id)
        except Exception as exc:
            QMessageBox.warning(self, "Оружие", f"Не удалось добавить: {exc}")
            return
        self.reload()

    def _delete(self) -> None:
        item = self.list.currentItem()
        if not item:
            return
        if (
            QMessageBox.question(self, "Оружие", f"Удалить «{item.text()}»?")
            != QMessageBox.StandardButton.Yes
        ):
            return
        self.db.delete_weapon(item.data(Qt.ItemDataRole.UserRole))
        self.reload()


class SessionTypesDialog(QDialog):
    def __init__(self, db: Database, user: User, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.user = user
        self.setWindowTitle("Виды занятий")
        self.setMinimumSize(420, 360)
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(
                "Виды занятий добавляет преподаватель: обычное занятие, зачёт, "
                "занятие с проверкой и свои варианты."
            )
        )
        self.list = QListWidget()
        layout.addWidget(self.list, 1)
        row = QHBoxLayout()
        add_btn = QPushButton("Добавить")
        add_btn.clicked.connect(self._add)
        del_btn = QPushButton("Удалить")
        del_btn.setObjectName("Danger")
        del_btn.clicked.connect(self._delete)
        row.addWidget(add_btn)
        row.addWidget(del_btn)
        row.addStretch(1)
        layout.addLayout(row)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        close.accepted.connect(self.accept)
        layout.addWidget(close)
        self.reload()

    def reload(self) -> None:
        self.list.clear()
        for t in self.db.list_session_types():
            label = t.name
            if t.description:
                label += f" — {t.description}"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, t.id)
            self.list.addItem(item)

    def _add(self) -> None:
        name, ok = QInputDialog.getText(
            self, "Вид занятия", "Название (например: Зачёт):"
        )
        if not ok or not name.strip():
            return
        desc, ok2 = QInputDialog.getText(self, "Вид занятия", "Описание (необязательно):")
        if not ok2:
            desc = ""
        try:
            self.db.add_session_type(name.strip(), self.user.id, desc.strip())
        except Exception as exc:
            QMessageBox.warning(self, "Вид занятия", f"Не удалось добавить: {exc}")
            return
        self.reload()

    def _delete(self) -> None:
        item = self.list.currentItem()
        if not item:
            return
        if (
            QMessageBox.question(self, "Вид занятия", "Удалить выбранный вид?")
            != QMessageBox.StandardButton.Yes
        ):
            return
        self.db.delete_session_type(item.data(Qt.ItemDataRole.UserRole))
        self.reload()


class GradingCriteriaDialog(QDialog):
    def __init__(self, db: Database, user: User, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.user = user
        self.setWindowTitle("Критерии оценивания")
        self.setMinimumSize(520, 420)
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(
                "Задайте пороги по попаданиям. Пример: надо 4, отлично от 4, "
                "хорошо от 3, удовл. от 2."
            )
        )
        self.list = QListWidget()
        layout.addWidget(self.list, 1)

        form = QFormLayout()
        self.name = QLineEdit()
        self.name.setPlaceholderText("Например: 4 из 4")
        self.shots = QSpinBox()
        self.shots.setRange(1, 1000)
        self.shots.setValue(4)
        self.excellent = QDoubleSpinBox()
        self.excellent.setRange(0, 1000)
        self.excellent.setDecimals(1)
        self.excellent.setValue(4)
        self.good = QDoubleSpinBox()
        self.good.setRange(0, 1000)
        self.good.setDecimals(1)
        self.good.setValue(3)
        self.satisfactory = QDoubleSpinBox()
        self.satisfactory.setRange(0, 1000)
        self.satisfactory.setDecimals(1)
        self.satisfactory.setValue(2)
        form.addRow("Название", self.name)
        form.addRow("Сколько надо (выстрелов)", self.shots)
        form.addRow("Отлично от", self.excellent)
        form.addRow("Хорошо от", self.good)
        form.addRow("Удовл. от", self.satisfactory)
        layout.addLayout(form)

        row = QHBoxLayout()
        add_btn = QPushButton("Добавить критерий")
        add_btn.clicked.connect(self._add)
        del_btn = QPushButton("Удалить")
        del_btn.setObjectName("Danger")
        del_btn.clicked.connect(self._delete)
        row.addWidget(add_btn)
        row.addWidget(del_btn)
        row.addStretch(1)
        layout.addLayout(row)

        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        close.accepted.connect(self.accept)
        layout.addWidget(close)
        self.reload()

    def reload(self) -> None:
        self.list.clear()
        for c in self.db.list_grading_criteria():
            text = (
                f"{c.name}: надо {c.shots_required}; "
                f"отл≥{c.excellent_min:g}, хор≥{c.good_min:g}, "
                f"уд≥{c.satisfactory_min:g}"
            )
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, c.id)
            self.list.addItem(item)

    def _add(self) -> None:
        if not self.name.text().strip():
            QMessageBox.warning(self, "Критерий", "Укажите название.")
            return
        try:
            self.db.add_grading_criterion(
                self.name.text().strip(),
                self.user.id,
                self.shots.value(),
                self.excellent.value(),
                self.good.value(),
                self.satisfactory.value(),
            )
        except Exception as exc:
            QMessageBox.warning(self, "Критерий", f"Не удалось добавить: {exc}")
            return
        self.name.clear()
        self.reload()

    def _delete(self) -> None:
        item = self.list.currentItem()
        if not item:
            return
        if (
            QMessageBox.question(self, "Критерий", "Удалить выбранный критерий?")
            != QMessageBox.StandardButton.Yes
        ):
            return
        self.db.delete_grading_criterion(item.data(Qt.ItemDataRole.UserRole))
        self.reload()


class ExercisesDialog(QDialog):
    def __init__(self, db: Database, user: User, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.user = user
        self.setWindowTitle("Упражнения")
        self.setMinimumSize(440, 380)
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(
                "Справочник упражнений. Преподаватель добавляет сам "
                "(например: УКС №1, стрельба из ПМ)."
            )
        )
        self.list = QListWidget()
        layout.addWidget(self.list, 1)
        row = QHBoxLayout()
        add_btn = QPushButton("Добавить")
        add_btn.clicked.connect(self._add)
        del_btn = QPushButton("Удалить")
        del_btn.setObjectName("Danger")
        del_btn.clicked.connect(self._delete)
        row.addWidget(add_btn)
        row.addWidget(del_btn)
        row.addStretch(1)
        layout.addLayout(row)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        close.accepted.connect(self.accept)
        layout.addWidget(close)
        self.reload()

    def reload(self) -> None:
        self.list.clear()
        for e in self.db.list_exercises():
            label = e.name
            if e.description:
                label += f" — {e.description}"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, e.id)
            self.list.addItem(item)

    def _add(self) -> None:
        name, ok = QInputDialog.getText(
            self, "Упражнение", "Название упражнения:"
        )
        if not ok or not name.strip():
            return
        desc, ok2 = QInputDialog.getText(
            self, "Упражнение", "Описание (необязательно):"
        )
        if not ok2:
            desc = ""
        try:
            self.db.add_exercise(name.strip(), self.user.id, desc.strip())
        except Exception as exc:
            QMessageBox.warning(self, "Упражнение", f"Не удалось добавить: {exc}")
            return
        self.reload()

    def _delete(self) -> None:
        item = self.list.currentItem()
        if not item:
            return
        if (
            QMessageBox.question(self, "Упражнение", "Удалить выбранное упражнение?")
            != QMessageBox.StandardButton.Yes
        ):
            return
        self.db.delete_exercise(item.data(Qt.ItemDataRole.UserRole))
        self.reload()


class TargetsDialog(QDialog):
    def __init__(self, db: Database, user: User, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.user = user
        self.setWindowTitle("Мишени")
        self.setMinimumSize(560, 460)
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(
                "Справочник мишеней. Можно добавить название и фото образца мишени."
            )
        )

        split = QHBoxLayout()
        self.list = QListWidget()
        self.list.currentItemChanged.connect(self._on_selected)
        split.addWidget(self.list, 2)

        right = QVBoxLayout()
        self.preview = QLabel("Превью мишени")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(220, 220)
        self.preview.setStyleSheet(
            "background:#f7f9fc;border:1px solid #d5dde8;border-radius:6px;"
        )
        right.addWidget(self.preview, 1)
        self.photo_btn = QPushButton("Фото к выбранной…")
        self.photo_btn.setObjectName("Secondary")
        self.photo_btn.clicked.connect(self._attach_photo)
        self.open_btn = QPushButton("Открыть фото")
        self.open_btn.setObjectName("Secondary")
        self.open_btn.clicked.connect(self._open_photo)
        right.addWidget(self.photo_btn)
        right.addWidget(self.open_btn)
        split.addLayout(right, 2)
        layout.addLayout(split, 1)

        row = QHBoxLayout()
        add_btn = QPushButton("Добавить мишень")
        add_btn.clicked.connect(self._add)
        del_btn = QPushButton("Удалить")
        del_btn.setObjectName("Danger")
        del_btn.clicked.connect(self._delete)
        row.addWidget(add_btn)
        row.addWidget(del_btn)
        row.addStretch(1)
        layout.addLayout(row)

        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        close.accepted.connect(self.accept)
        layout.addWidget(close)
        self.reload()

    def reload(self) -> None:
        current_id = None
        cur = self.list.currentItem()
        if cur:
            current_id = cur.data(Qt.ItemDataRole.UserRole)
        self.list.clear()
        for t in self.db.list_targets():
            mark = " 📷" if t.photo_path else ""
            item = QListWidgetItem(f"{t.name}{mark}")
            item.setData(Qt.ItemDataRole.UserRole, t.id)
            if t.description:
                item.setToolTip(t.description)
            self.list.addItem(item)
            if current_id is not None and t.id == current_id:
                self.list.setCurrentItem(item)
        if self.list.count() and self.list.currentItem() is None:
            self.list.setCurrentRow(0)
        self._on_selected(self.list.currentItem(), None)

    def _selected_target(self):
        item = self.list.currentItem()
        if not item:
            return None
        tid = item.data(Qt.ItemDataRole.UserRole)
        for t in self.db.list_targets():
            if t.id == tid:
                return t
        return None

    def _on_selected(self, current: QListWidgetItem | None, _prev) -> None:
        self.preview.clear()
        self.preview.setText("Превью мишени")
        target = self._selected_target() if current else None
        if not target or not target.photo_path:
            return
        path = Path(target.photo_path)
        if not path.exists():
            self.preview.setText("Файл фото не найден")
            return
        pix = QPixmap(str(path))
        if pix.isNull():
            self.preview.setText("Не удалось открыть фото")
            return
        self.preview.setPixmap(
            pix.scaled(
                240,
                240,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def _add(self) -> None:
        name, ok = QInputDialog.getText(self, "Мишень", "Название мишени:")
        if not ok or not name.strip():
            return
        desc, ok2 = QInputDialog.getText(self, "Мишень", "Описание (необязательно):")
        if not ok2:
            desc = ""
        photo_path = ""
        answer = QMessageBox.question(
            self,
            "Мишень",
            "Прикрепить фото мишени сейчас?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if answer == QMessageBox.StandardButton.Yes:
            path, _ = QFileDialog.getOpenFileName(
                self,
                "Фото мишени",
                "",
                "Изображения (*.png *.jpg *.jpeg *.webp *.bmp);;Все файлы (*)",
            )
            if path:
                try:
                    stored, _ = store_target_photo(path)
                    photo_path = str(stored)
                except Exception as exc:
                    QMessageBox.warning(self, "Мишень", f"Не удалось скопировать фото:\n{exc}")
        try:
            created = self.db.add_target(
                name.strip(), self.user.id, desc.strip(), photo_path
            )
        except Exception as exc:
            QMessageBox.warning(self, "Мишень", f"Не удалось добавить: {exc}")
            return
        self.reload()
        for i in range(self.list.count()):
            item = self.list.item(i)
            if item.data(Qt.ItemDataRole.UserRole) == created.id:
                self.list.setCurrentItem(item)
                break

    def _attach_photo(self) -> None:
        target = self._selected_target()
        if not target:
            QMessageBox.information(self, "Мишень", "Сначала выберите мишень.")
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Фото мишени",
            "",
            "Изображения (*.png *.jpg *.jpeg *.webp *.bmp);;Все файлы (*)",
        )
        if not path:
            return
        try:
            stored, _ = store_target_photo(path)
            self.db.update_target_photo(target.id, str(stored))
        except Exception as exc:
            QMessageBox.warning(self, "Мишень", f"Не удалось сохранить фото:\n{exc}")
            return
        self.reload()

    def _open_photo(self) -> None:
        target = self._selected_target()
        if not target or not target.photo_path:
            QMessageBox.information(self, "Мишень", "У выбранной мишени нет фото.")
            return
        if not Path(target.photo_path).exists():
            QMessageBox.warning(self, "Мишень", "Файл фото не найден на диске.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(target.photo_path))

    def _delete(self) -> None:
        item = self.list.currentItem()
        if not item:
            return
        if (
            QMessageBox.question(self, "Мишень", "Удалить выбранную мишень?")
            != QMessageBox.StandardButton.Yes
        ):
            return
        self.db.delete_target(item.data(Qt.ItemDataRole.UserRole))
        self.reload()


class DistancesDialog(QDialog):
    def __init__(self, db: Database, user: User, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.user = user
        self.setWindowTitle("Дистанции")
        self.setMinimumSize(420, 360)
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(
                "Справочник дистанций. Преподаватель добавляет сам "
                "(например: 25 м, 100 м, 200 м)."
            )
        )
        self.list = QListWidget()
        layout.addWidget(self.list, 1)
        row = QHBoxLayout()
        add_btn = QPushButton("Добавить")
        add_btn.clicked.connect(self._add)
        del_btn = QPushButton("Удалить")
        del_btn.setObjectName("Danger")
        del_btn.clicked.connect(self._delete)
        row.addWidget(add_btn)
        row.addWidget(del_btn)
        row.addStretch(1)
        layout.addLayout(row)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        close.accepted.connect(self.accept)
        layout.addWidget(close)
        self.reload()

    def reload(self) -> None:
        self.list.clear()
        for d in self.db.list_distances():
            label = d.name
            if d.description:
                label += f" — {d.description}"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, d.id)
            self.list.addItem(item)

    def _add(self) -> None:
        name, ok = QInputDialog.getText(
            self, "Дистанция", "Дистанция (например: 100 м):"
        )
        if not ok or not name.strip():
            return
        desc, ok2 = QInputDialog.getText(
            self, "Дистанция", "Описание (необязательно):"
        )
        if not ok2:
            desc = ""
        try:
            self.db.add_distance(name.strip(), self.user.id, desc.strip())
        except Exception as exc:
            QMessageBox.warning(self, "Дистанция", f"Не удалось добавить: {exc}")
            return
        self.reload()

    def _delete(self) -> None:
        item = self.list.currentItem()
        if not item:
            return
        if (
            QMessageBox.question(self, "Дистанция", "Удалить выбранную дистанцию?")
            != QMessageBox.StandardButton.Yes
        ):
            return
        self.db.delete_distance(item.data(Qt.ItemDataRole.UserRole))
        self.reload()


class NormTimesDialog(QDialog):
    def __init__(self, db: Database, user: User, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.user = user
        self.setWindowTitle("Время норматива")
        self.setMinimumSize(440, 360)
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(
                "Справочник нормативного времени. Преподаватель добавляет сам "
                "(например: 1:30, 2:00, 90 сек)."
            )
        )
        self.list = QListWidget()
        layout.addWidget(self.list, 1)
        row = QHBoxLayout()
        add_btn = QPushButton("Добавить")
        add_btn.clicked.connect(self._add)
        del_btn = QPushButton("Удалить")
        del_btn.setObjectName("Danger")
        del_btn.clicked.connect(self._delete)
        row.addWidget(add_btn)
        row.addWidget(del_btn)
        row.addStretch(1)
        layout.addLayout(row)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        close.accepted.connect(self.accept)
        layout.addWidget(close)
        self.reload()

    def reload(self) -> None:
        self.list.clear()
        for n in self.db.list_norm_times():
            label = n.name
            if n.description:
                label += f" — {n.description}"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, n.id)
            self.list.addItem(item)

    def _add(self) -> None:
        name, ok = QInputDialog.getText(
            self, "Время норматива", "Норматив времени (например: 1:30):"
        )
        if not ok or not name.strip():
            return
        desc, ok2 = QInputDialog.getText(
            self, "Время норматива", "Описание (необязательно):"
        )
        if not ok2:
            desc = ""
        try:
            self.db.add_norm_time(name.strip(), self.user.id, desc.strip())
        except Exception as exc:
            QMessageBox.warning(self, "Время норматива", f"Не удалось добавить: {exc}")
            return
        self.reload()

    def _delete(self) -> None:
        item = self.list.currentItem()
        if not item:
            return
        if (
            QMessageBox.question(
                self, "Время норматива", "Удалить выбранный норматив времени?"
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        self.db.delete_norm_time(item.data(Qt.ItemDataRole.UserRole))
        self.reload()
