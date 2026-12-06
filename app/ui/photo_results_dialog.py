from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
)

from app.db import Database, Student, User
from app.services.result_photo_ocr import (
    MatchedResultRow,
    analyze_result_photo,
    ocr_available,
)


class PhotoResultsReviewDialog(QDialog):
    """Опциональный разбор фото результатов стрельбы взвода."""

    def __init__(
        self,
        db: Database,
        user: User,
        students: list[Student],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.user = user
        self.students = students
        self.accepted_rows: list[MatchedResultRow] = []
        self._photo_path: str = ""
        self._current_rows: list[MatchedResultRow] = []

        self.setWindowTitle("Анализ фото результатов")
        self.setMinimumSize(920, 640)

        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(
                "Опционально: вставьте фото таблицы результатов (ник / попадания / время). "
                "Совпадения подставятся сами; сомнительные ники нужно подтвердить или пропустить."
            )
        )

        top = QHBoxLayout()
        pick_btn = QPushButton("Выбрать фото…")
        pick_btn.clicked.connect(self._pick_photo)
        analyze_btn = QPushButton("Распознать")
        analyze_btn.clicked.connect(self._analyze)
        top.addWidget(pick_btn)
        top.addWidget(analyze_btn)
        top.addStretch(1)
        self.status = QLabel("")
        self.status.setObjectName("Subtitle")
        top.addWidget(self.status)
        layout.addLayout(top)

        mid = QHBoxLayout()
        left = QVBoxLayout()
        self.preview = QLabel("Превью фото")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(280, 220)
        self.preview.setStyleSheet(
            "background:#f7f9fc;border:1px solid #d5dde8;border-radius:6px;"
        )
        left.addWidget(self.preview)
        left.addWidget(QLabel("Распознанный текст (можно поправить вручную)"))
        self.raw_text = QTextEdit()
        self.raw_text.setPlaceholderText(
            "Если OCR недоступен или ошибся — вставьте/исправьте текст сюда "
            "и снова нажмите «Распознать»."
        )
        left.addWidget(self.raw_text, 1)
        mid.addLayout(left, 2)

        right = QVBoxLayout()
        right.addWidget(QLabel("Сопоставление с учениками"))
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["Ник с фото", "Ученик", "Попадания", "Время", "Уверенность", "Действие"]
        )
        right.addWidget(self.table, 1)
        mid.addLayout(right, 3)
        layout.addLayout(mid, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(
            "Применить к таблице взвода"
        )
        buttons.accepted.connect(self._apply)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        ok, info = ocr_available()
        if ok:
            self.status.setText("OCR готов")
        else:
            self.status.setText("OCR недоступен — можно вставить текст вручную")
            self.status.setToolTip(info)

    def _pick_photo(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Фото результатов",
            "",
            "Изображения (*.png *.jpg *.jpeg *.webp *.bmp);;Все файлы (*)",
        )
        if not path:
            return
        self._photo_path = path
        pix = QPixmap(path)
        if not pix.isNull():
            self.preview.setPixmap(
                pix.scaled(
                    320,
                    240,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        self.status.setText(Path(path).name)
        self._analyze()

    def _analyze(self) -> None:
        manual = self.raw_text.toPlainText().strip()
        if not self._photo_path and not manual:
            QMessageBox.information(
                self,
                "Фото",
                "Выберите фото или вставьте текст результатов.",
            )
            return

        if manual:
            result = analyze_result_photo(
                self._photo_path or ".", self.students, raw_text=manual
            )
        else:
            result = analyze_result_photo(self._photo_path, self.students)

        if result.error and not result.raw_text:
            QMessageBox.warning(
                self,
                "Распознавание",
                f"Не удалось распознать фото.\n{result.error}\n\n"
                "Можно вставить текст вручную в поле слева и нажать «Распознать».",
            )
            return

        if result.raw_text and not manual:
            self.raw_text.setPlainText(result.raw_text)

        if result.error and result.raw_text:
            self.status.setText(f"Частично: {result.error}")
        elif not result.rows:
            self.status.setText("Текст есть, но строки результатов не найдены")
            QMessageBox.information(
                self,
                "Распознавание",
                "Текст получен, но не удалось выделить ники/попадания/время.\n"
                "Поправьте текст слева (по одной строке на ученика) и нажмите «Распознать».",
            )
        else:
            matched = sum(1 for r in result.rows if r.status == "matched")
            review = sum(1 for r in result.rows if r.status == "review")
            unknown = sum(1 for r in result.rows if r.status == "unknown")
            self.status.setText(
                f"Найдено: {len(result.rows)} · авто: {matched} · "
                f"проверить: {review} · неизвестно: {unknown}"
                + (f" · {result.engine}" if result.engine else "")
            )

        self._fill_table(result.rows)

    def _fill_table(self, rows: list[MatchedResultRow]) -> None:
        self._current_rows = rows
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            nick = QTableWidgetItem(row.parsed.raw_name)
            nick.setFlags(nick.flags() & ~Qt.ItemFlag.ItemIsEditable)
            nick.setData(Qt.ItemDataRole.UserRole, row)
            self.table.setItem(r, 0, nick)

            combo = QComboBox()
            combo.addItem("— пропустить —", None)
            selected = 0
            for i, st in enumerate(self.students, start=1):
                combo.addItem(st.full_name, st.id)
                if row.student_id is not None and st.id == row.student_id:
                    selected = i
            combo.setCurrentIndex(selected)
            self.table.setCellWidget(r, 1, combo)

            hits = QTableWidgetItem(
                f"{row.parsed.hits:g}" if row.parsed.hits is not None else ""
            )
            self.table.setItem(r, 2, hits)

            time_item = QTableWidgetItem(row.parsed.time_text or "")
            self.table.setItem(r, 3, time_item)

            conf = QTableWidgetItem(f"{row.confidence:.0%}" if row.confidence else "—")
            conf.setFlags(conf.flags() & ~Qt.ItemFlag.ItemIsEditable)
            if row.status == "matched":
                conf.setText(conf.text() + " · авто")
            elif row.status == "review":
                conf.setText(conf.text() + " · проверить")
            else:
                conf.setText((conf.text() if row.confidence else "—") + " · нет совпадения")
            self.table.setItem(r, 4, conf)

            action = QTableWidgetItem(
                "подтвердить / сменить ученика или пропустить"
            )
            action.setFlags(action.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(r, 5, action)

        self.table.resizeColumnsToContents()
        self.table.setColumnWidth(0, 160)
        self.table.setColumnWidth(1, 220)

    def _apply(self) -> None:
        if self.table.rowCount() == 0:
            QMessageBox.information(
                self,
                "Анализ фото",
                "Нет строк для применения. Можно закрыть и заполнить вручную.",
            )
            self.reject()
            return

        applied: list[MatchedResultRow] = []
        used: set[int] = set()
        for r in range(self.table.rowCount()):
            nick_item = self.table.item(r, 0)
            if not nick_item:
                continue
            base: MatchedResultRow = nick_item.data(Qt.ItemDataRole.UserRole)
            combo = self.table.cellWidget(r, 1)
            student_id = combo.currentData() if isinstance(combo, QComboBox) else None
            if student_id is None:
                continue
            if student_id in used:
                QMessageBox.warning(
                    self,
                    "Сопоставление",
                    f"Ученик выбран дважды: {combo.currentText()}. "
                    "Оставьте одного, остальных пропустите.",
                )
                return
            used.add(int(student_id))

            hits_item = self.table.item(r, 2)
            time_item = self.table.item(r, 3)
            hits = None
            if hits_item and hits_item.text().strip():
                try:
                    hits = float(hits_item.text().strip().replace(",", "."))
                except ValueError:
                    hits = base.parsed.hits
            time_text = time_item.text().strip() if time_item else base.parsed.time_text
            parsed = base.parsed
            parsed.hits = hits
            parsed.score = hits if hits is not None else parsed.score
            parsed.time_text = time_text
            student_name = combo.currentText() if isinstance(combo, QComboBox) else ""
            applied.append(
                MatchedResultRow(
                    parsed=parsed,
                    student_id=int(student_id),
                    student_name=student_name,
                    confidence=base.confidence,
                    status="matched",
                )
            )

        self.accepted_rows = applied
        if not applied:
            answer = QMessageBox.question(
                self,
                "Анализ фото",
                "Все строки пропущены. Закрыть без заполнения таблицы?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            self.reject()
            return
        self.accept()
