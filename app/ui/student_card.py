from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.db import Database, MediaItem, Student, User
from app.services.grading import grade_to_rank, parse_time_seconds
from app.services.media_service import VoiceRecorder, store_photo
from app.ui.chart_view import InteractiveChart, apply_date_axis, parse_chart_dates
from app.ui.session_dialog import SessionDialog


class StudentCardWidget(QWidget):
    student_changed = Signal()

    def __init__(self, db: Database, user: User, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.user = user
        self.student: Student | None = None
        self.recorder = VoiceRecorder()
        self._pending_audio: Path | None = None
        self._pending_photos: list[tuple[Path, str]] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        head_row = QHBoxLayout()
        head_row.setSpacing(8)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        self.header = QLabel("Выберите ученика")
        self.header.setObjectName("Title")
        self.meta = QLabel("")
        self.meta.setObjectName("Subtitle")
        self.meta.setWordWrap(True)
        titles.addWidget(self.header)
        titles.addWidget(self.meta)
        head_row.addLayout(titles, 1)

        self.edit_btn = QPushButton("Редактировать")
        self.edit_btn.setObjectName("Secondary")
        self.edit_btn.clicked.connect(self._edit_student)
        self.add_session_btn = QPushButton("Добавить стрельбу")
        self.add_session_btn.clicked.connect(self._add_session)
        head_row.addWidget(self.edit_btn)
        head_row.addWidget(self.add_session_btn)
        root.addLayout(head_row)

        self.stats = QLabel("")
        self.stats.setObjectName("StatsBanner")
        self.stats.setWordWrap(True)
        root.addWidget(self.stats)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("ModeTabs")
        self.tabs.setDocumentMode(True)
        self.tabs.addTab(self._build_chart_tab(), "График")
        self.tabs.addTab(self._build_sessions_tab(), "Стрельбы")
        self.tabs.addTab(self._build_remarks_tab(), "Замечания")
        self.tabs.addTab(self._build_photos_tab(), "Фото")
        self.tabs.addTab(self._build_audio_tab(), "Аудио")
        self.tabs.currentChanged.connect(self._on_tab_changed)
        root.addWidget(self.tabs, 1)

        self._set_actions_enabled(False)

    def _build_chart_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 10, 8, 8)
        layout.setSpacing(8)

        metric_row = QHBoxLayout()
        metric_row.setSpacing(8)
        chart_label = QLabel("Показатель")
        chart_label.setObjectName("FieldLabel")
        metric_row.addWidget(chart_label)
        self.chart_metric = QComboBox()
        self.chart_metric.addItem("Результат (очки)", "score")
        self.chart_metric.addItem("Попадания: надо / факт", "hits")
        self.chart_metric.addItem("Оценки", "grades")
        self.chart_metric.addItem("Время: норматив / факт", "time")
        self.chart_metric.currentIndexChanged.connect(self._draw_chart)
        metric_row.addWidget(self.chart_metric, 1)
        layout.addLayout(metric_row)

        self.chart = InteractiveChart(figsize=(9, 5.2))
        self.figure = self.chart.figure
        self.canvas = self.chart.canvas
        self.chart.setMinimumHeight(360)
        layout.addWidget(self.chart, 1)

        self.trend_label = QLabel("")
        self.trend_label.setObjectName("Subtitle")
        layout.addWidget(self.trend_label)
        return page

    def _build_sessions_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 10, 8, 8)
        layout.setSpacing(8)

        history_label = QLabel("История стрельб")
        history_label.setObjectName("FieldLabel")
        layout.addWidget(history_label)

        self.sessions_table = QTableWidget(0, 14)
        self.sessions_table.setHorizontalHeaderLabels(
            [
                "Дата",
                "Вид",
                "Очки",
                "Попал",
                "Надо",
                "Норматив вр.",
                "Время уч.",
                "Упражнение",
                "Мишень",
                "Оружие",
                "Оценка",
                "Зачёт",
                "Семестр",
                "Примечание",
            ]
        )
        self.sessions_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.sessions_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.sessions_table.setAlternatingRowColors(True)
        self.sessions_table.setShowGrid(False)
        self.sessions_table.verticalHeader().setVisible(False)
        layout.addWidget(self.sessions_table, 1)

        del_row = QHBoxLayout()
        del_btn = QPushButton("Удалить выбранную стрельбу")
        del_btn.setObjectName("Danger")
        del_btn.clicked.connect(self._delete_session)
        del_row.addStretch(1)
        del_row.addWidget(del_btn)
        layout.addLayout(del_row)
        return page

    def _build_remarks_tab(self) -> QWidget:
        page = QWidget()
        outer = QHBoxLayout(page)
        outer.setContentsMargins(8, 10, 8, 8)
        outer.setSpacing(10)

        left = QVBoxLayout()
        left.setSpacing(8)
        remarks_label = QLabel("Замечания / ошибки")
        remarks_label.setObjectName("FieldLabel")
        left.addWidget(remarks_label)
        self.remarks_list = QListWidget()
        self.remarks_list.currentItemChanged.connect(self._on_remark_selected)
        left.addWidget(self.remarks_list, 1)

        self.remark_text = QTextEdit()
        self.remark_text.setPlaceholderText(
            "Текст замечания (можно дополнить голосом на вкладке Аудио или фото на вкладке Фото)…"
        )
        self.remark_text.setMaximumHeight(100)
        left.addWidget(self.remark_text)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.rec_btn = QPushButton("🎙 Запись голоса")
        self.rec_btn.setObjectName("Secondary")
        self.rec_btn.clicked.connect(self._toggle_record)
        photo_btn = QPushButton("📷 Фото")
        photo_btn.setObjectName("Secondary")
        photo_btn.clicked.connect(self._add_photo)
        save_btn = QPushButton("Сохранить замечание")
        save_btn.clicked.connect(self._save_remark)
        btn_row.addWidget(self.rec_btn)
        btn_row.addWidget(photo_btn)
        btn_row.addWidget(save_btn)
        left.addLayout(btn_row)

        self.pending_label = QLabel("")
        self.pending_label.setObjectName("Subtitle")
        left.addWidget(self.pending_label)

        right = QVBoxLayout()
        right.setSpacing(8)
        media_label = QLabel("Вложения выбранного замечания")
        media_label.setObjectName("FieldLabel")
        right.addWidget(media_label)
        self.media_list = QListWidget()
        self.media_list.itemDoubleClicked.connect(self._open_media)
        right.addWidget(self.media_list, 1)
        self.preview = QLabel("Превью фото")
        self.preview.setObjectName("Preview")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(180)
        right.addWidget(self.preview, 1)

        left_w = QWidget()
        left_w.setLayout(left)
        right_w = QWidget()
        right_w.setLayout(right)
        outer.addWidget(left_w, 3)
        outer.addWidget(right_w, 2)
        return page

    def _build_photos_tab(self) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(8, 10, 8, 8)
        layout.setSpacing(10)

        left = QVBoxLayout()
        left.setSpacing(8)
        title = QLabel("Фото ученика")
        title.setObjectName("FieldLabel")
        left.addWidget(title)
        self.photos_list = QListWidget()
        self.photos_list.currentItemChanged.connect(self._on_photo_selected)
        self.photos_list.itemDoubleClicked.connect(self._open_media)
        left.addWidget(self.photos_list, 1)

        photo_row = QHBoxLayout()
        add_photo = QPushButton("Добавить фото")
        add_photo.clicked.connect(self._add_photo)
        open_photo = QPushButton("Открыть")
        open_photo.setObjectName("Secondary")
        open_photo.clicked.connect(self._open_selected_photo)
        photo_row.addWidget(add_photo)
        photo_row.addWidget(open_photo)
        left.addLayout(photo_row)

        self.photos_empty = QLabel("Пока нет фотографий для этого ученика.")
        self.photos_empty.setObjectName("Subtitle")
        self.photos_empty.setWordWrap(True)
        left.addWidget(self.photos_empty)

        right = QVBoxLayout()
        right.setSpacing(8)
        preview_label = QLabel("Превью")
        preview_label.setObjectName("FieldLabel")
        right.addWidget(preview_label)
        self.photo_preview = QLabel("Выберите фото слева")
        self.photo_preview.setObjectName("Preview")
        self.photo_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.photo_preview.setMinimumSize(420, 320)
        right.addWidget(self.photo_preview, 1)

        left_w = QWidget()
        left_w.setLayout(left)
        left_w.setMinimumWidth(260)
        right_w = QWidget()
        right_w.setLayout(right)
        layout.addWidget(left_w, 2)
        layout.addWidget(right_w, 5)
        return page

    def _build_audio_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 10, 8, 8)
        layout.setSpacing(8)

        title = QLabel("Голосовые записи")
        title.setObjectName("FieldLabel")
        layout.addWidget(title)

        self.audio_list = QListWidget()
        self.audio_list.itemDoubleClicked.connect(self._open_media)
        layout.addWidget(self.audio_list, 1)

        row = QHBoxLayout()
        self.audio_rec_btn = QPushButton("🎙 Запись голоса")
        self.audio_rec_btn.setObjectName("Secondary")
        self.audio_rec_btn.clicked.connect(self._toggle_record)
        open_audio = QPushButton("Открыть / воспроизвести")
        open_audio.setObjectName("Secondary")
        open_audio.clicked.connect(self._open_selected_audio)
        save_audio = QPushButton("Сохранить запись как замечание")
        save_audio.clicked.connect(self._save_pending_audio_remark)
        row.addWidget(self.audio_rec_btn)
        row.addWidget(open_audio)
        row.addWidget(save_audio)
        layout.addLayout(row)

        self.audio_hint = QLabel(
            "Двойной клик по записи открывает её в системном плеере. "
            "Новую запись можно сразу сохранить как замечание."
        )
        self.audio_hint.setObjectName("Subtitle")
        self.audio_hint.setWordWrap(True)
        layout.addWidget(self.audio_hint)
        return page

    def _set_actions_enabled(self, enabled: bool) -> None:
        self.edit_btn.setEnabled(enabled)
        self.add_session_btn.setEnabled(enabled)
        self.tabs.setEnabled(True)

    def _on_tab_changed(self, index: int) -> None:
        if index == 0 and self.student:
            self._draw_chart()
        elif index == 3:
            self._reload_photos()
        elif index == 4:
            self._reload_audio()

    def set_student(self, student: Student | None) -> None:
        self.student = student
        self._pending_audio = None
        self._pending_photos = []
        self._update_pending_label()
        if not student:
            self.header.setText("Выберите ученика")
            self.meta.setText("")
            self.stats.setText("")
            self.chart.clear()
            self.chart.draw()
            self.remarks_list.clear()
            self.media_list.clear()
            self.photos_list.clear()
            self.audio_list.clear()
            self.sessions_table.setRowCount(0)
            self.trend_label.setText("")
            self.preview.clear()
            self.preview.setText("Превью фото")
            self.photo_preview.clear()
            self.photo_preview.setText("Выберите фото слева")
            self.photos_empty.setText("Пока нет фотографий для этого ученика.")
            self._set_actions_enabled(False)
            return

        self._set_actions_enabled(True)
        group = student.group_name or "без группы"
        parts = [
            f"Группа: {group}",
            f"Л/н: {student.personal_number or '—'}",
        ]
        if student.rank:
            parts.append(f"Звание: {student.rank}")
        if student.course:
            parts.append(f"Курс: {student.course}")
        if student.specialty:
            parts.append(f"Спец.: {student.specialty}")
        if student.phone:
            parts.append(f"Тел.: {student.phone}")
        self.header.setText(student.full_name)
        self.meta.setText(" · ".join(parts))
        if student.notes:
            self.meta.setText(self.meta.text() + f"\nЗаметки: {student.notes}")
        self._draw_chart()
        self._reload_sessions()
        self._reload_remarks()
        self._reload_photos()
        self._reload_audio()

    def _style_axes(self, ax) -> None:
        ax.set_facecolor("#f7fafc")
        for spine in ax.spines.values():
            spine.set_color("#d5dee8")
        ax.tick_params(colors="#5a738a", labelsize=8)
        ax.xaxis.label.set_color("#5a738a")
        ax.yaxis.label.set_color("#5a738a")
        ax.title.set_color("#2a4a6a")

    def _draw_chart(self) -> None:
        self.figure.clear()
        self.figure.patch.set_facecolor("#ffffff")
        ax = self.figure.add_subplot(111)
        self._style_axes(ax)
        sessions = self.db.list_sessions(self.student.id) if self.student else []
        if not sessions:
            ax.text(
                0.5,
                0.5,
                "Нет данных стрельб",
                ha="center",
                va="center",
                color="#7a8fa3",
                fontsize=11,
            )
            ax.set_axis_off()
            self.trend_label.setText("")
            self.stats.setText("Стрельб: 0")
            self.chart.draw()
            return

        metric = self.chart_metric.currentData()
        dates = parse_chart_dates([s.session_date for s in sessions])
        scores = [s.score for s in sessions]
        drew = False
        primary = "#3d6f9c"
        accent = "#c45c5c"
        success = "#3d8f68"
        warm = "#9a7348"

        if metric == "score":
            ax.plot(
                dates,
                scores,
                marker="o",
                markersize=5,
                linewidth=2.2,
                color=primary,
                label="Результат",
            )
            norms = [s.norm_score for s in sessions if s.norm_score is not None]
            if norms:
                ax.axhline(
                    y=sum(norms) / len(norms),
                    color=accent,
                    linestyle="--",
                    linewidth=1.2,
                    label="Средний норматив",
                )
            ax.fill_between(dates, scores, alpha=0.14, color=primary)
            ax.set_ylabel("Результат")
            self._set_trend(scores, "результата")
            drew = True
        elif metric == "hits":
            hit_dates = []
            hit_vals = []
            need_vals = []
            for s in sessions:
                if s.hits is None and s.shots_count is None:
                    continue
                hit_dates.append(s.session_date)
                hit_vals.append(s.hits if s.hits is not None else float("nan"))
                need_vals.append(
                    float(s.shots_count) if s.shots_count is not None else float("nan")
                )
            if not hit_dates:
                ax.text(
                    0.5,
                    0.5,
                    "Нет данных по попаданиям",
                    ha="center",
                    va="center",
                    color="#7a8fa3",
                )
                ax.set_axis_off()
                self.trend_label.setText("Укажите попадания и «сколько надо» в стрельбах.")
            else:
                hit_dates = parse_chart_dates(hit_dates)
                ax.plot(
                    hit_dates,
                    need_vals,
                    marker="s",
                    markersize=4,
                    linestyle="--",
                    color=accent,
                    label="Надо",
                )
                ax.plot(
                    hit_dates,
                    hit_vals,
                    marker="o",
                    markersize=5,
                    linewidth=2,
                    color=primary,
                    label="Попал",
                )
                ax.set_ylabel("Попадания")
                usable = [v for v in hit_vals if v == v]
                self._set_trend(usable, "попаданий")
                drew = True
        elif metric == "grades":
            g_dates = []
            g_vals = []
            for s in sessions:
                rank = grade_to_rank(s.grade)
                if rank is None and s.journal_grade is not None:
                    rank = float(s.journal_grade)
                if rank is None:
                    continue
                g_dates.append(s.session_date)
                g_vals.append(rank)
            if not g_dates:
                ax.text(
                    0.5,
                    0.5,
                    "Нет оценок",
                    ha="center",
                    va="center",
                    color="#7a8fa3",
                )
                ax.set_axis_off()
                self.trend_label.setText("")
            else:
                g_dates = parse_chart_dates(g_dates)
                ax.plot(
                    g_dates,
                    g_vals,
                    marker="o",
                    markersize=5,
                    linewidth=2,
                    color=success,
                    label="Оценка",
                )
                ax.set_ylim(1.5, 5.5)
                ax.set_yticks([2, 3, 4, 5])
                ax.set_yticklabels(["неуд", "удовл", "хор", "отл"])
                ax.set_ylabel("Оценка")
                self._set_trend(g_vals, "оценки")
                drew = True
        else:
            t_dates = []
            t_vals = []
            n_vals = []
            for s in sessions:
                actual = parse_time_seconds(s.session_time)
                need = parse_time_seconds(s.norm_time)
                if actual is None and need is None:
                    continue
                t_dates.append(s.session_date)
                t_vals.append(actual if actual is not None else float("nan"))
                n_vals.append(need if need is not None else float("nan"))
            if not t_dates:
                ax.text(
                    0.5,
                    0.5,
                    "Нет данных по времени",
                    ha="center",
                    va="center",
                    color="#7a8fa3",
                )
                ax.set_axis_off()
                self.trend_label.setText(
                    "Укажите время норматива и фактическое время ученика."
                )
            else:
                t_dates = parse_chart_dates(t_dates)
                ax.plot(
                    t_dates,
                    n_vals,
                    marker="s",
                    markersize=4,
                    linestyle="--",
                    color=accent,
                    label="Норматив",
                )
                ax.plot(
                    t_dates,
                    t_vals,
                    marker="o",
                    markersize=5,
                    linewidth=2,
                    color=warm,
                    label="Время ученика",
                )
                ax.set_ylabel("Секунды")
                usable = [v for v in t_vals if v == v]
                if len(usable) >= 2:
                    delta = usable[-1] - usable[0]
                    if delta < -0.01:
                        self.trend_label.setText(
                            f"Тренд времени ученика: ускорение ({delta:.1f} сек)"
                        )
                    elif delta > 0.01:
                        self.trend_label.setText(
                            f"Тренд времени ученика: замедление (+{delta:.1f} сек)"
                        )
                    else:
                        self.trend_label.setText(
                            "Тренд времени ученика: без существенных изменений"
                        )
                else:
                    self.trend_label.setText("Для тренда нужно минимум 2 фактических времени")
                drew = True

        if drew:
            ax.set_xlabel("Дата")
            apply_date_axis(ax)
            ax.grid(True, axis="y", alpha=0.25, color="#a8bcd0", linestyle=":")
            legend = ax.legend(loc="best", fontsize=8, frameon=True, fancybox=True)
            legend.get_frame().set_facecolor("#ffffff")
            legend.get_frame().set_edgecolor("#dde5ef")
            legend.get_frame().set_alpha(0.95)
            self.figure.tight_layout()
        self.chart.draw()

        avg = sum(scores) / len(scores)
        last = scores[-1]
        passed = sum(1 for s in sessions if s.passed == 1)
        failed = sum(1 for s in sessions if s.passed == 0)
        hit_pairs = [
            (s.hits, s.shots_count)
            for s in sessions
            if s.hits is not None and s.shots_count is not None
        ]
        hit_txt = ""
        if hit_pairs:
            last_h, last_n = hit_pairs[-1]
            hit_txt = f" · Последние попадания: {last_h:g}/{last_n}"
        self.stats.setText(
            f"Стрельб: {len(sessions)} · Средний: {avg:.1f} · Последний: {last:.1f}"
            f" · Сдал: {passed} · Не сдал: {failed}{hit_txt}"
        )

    def _set_trend(self, values: list[float], label: str) -> None:
        if len(values) >= 2:
            delta = values[-1] - values[0]
            if delta > 0.01:
                self.trend_label.setText(
                    f"Тренд {label}: улучшение (+{delta:.1f}) от первой к последней стрельбе"
                )
            elif delta < -0.01:
                self.trend_label.setText(
                    f"Тренд {label}: ухудшение ({delta:.1f}) от первой к последней стрельбе"
                )
            else:
                self.trend_label.setText(f"Тренд {label}: без существенных изменений")
        else:
            self.trend_label.setText("Для тренда нужно минимум 2 стрельбы")

    def _reload_sessions(self) -> None:
        self.sessions_table.setRowCount(0)
        if not self.student:
            return
        sessions = list(reversed(self.db.list_sessions(self.student.id)))
        self.sessions_table.setRowCount(len(sessions))
        for r, s in enumerate(sessions):
            passed = "—"
            if s.passed == 1:
                passed = "сдал"
            elif s.passed == 0:
                passed = "не сдал"
            values = [
                s.session_date,
                s.session_type or "—",
                f"{s.score:.1f}",
                f"{s.hits:g}" if s.hits is not None else "—",
                str(s.shots_count) if s.shots_count is not None else "—",
                s.norm_time or "—",
                s.session_time or "—",
                s.exercise or "—",
                s.target or "—",
                s.weapon or "—",
                s.grade or "—",
                passed,
                s.semester or "—",
                s.note or "",
            ]
            for c, val in enumerate(values):
                item = QTableWidgetItem(val)
                if c == 0:
                    item.setData(Qt.ItemDataRole.UserRole, s.id)
                self.sessions_table.setItem(r, c, item)
        self.sessions_table.resizeColumnsToContents()

    def _add_session(self) -> None:
        if not self.student:
            return
        dlg = SessionDialog(self.db, self.user, self)
        if dlg.exec() != SessionDialog.DialogCode.Accepted:
            return
        data = dlg.payload()
        self.db.add_session(
            student_id=self.student.id,
            created_by=self.user.id,
            **data,
        )
        self._draw_chart()
        self._reload_sessions()
        self.student_changed.emit()

    def _delete_session(self) -> None:
        row = self.sessions_table.currentRow()
        if row < 0 or not self.student:
            return
        item = self.sessions_table.item(row, 0)
        if not item:
            return
        sid = item.data(Qt.ItemDataRole.UserRole)
        if (
            QMessageBox.question(self, "Удаление", "Удалить выбранную запись стрельбы?")
            != QMessageBox.StandardButton.Yes
        ):
            return
        self.db.delete_session(sid)
        self._draw_chart()
        self._reload_sessions()
        self.student_changed.emit()

    def _edit_student(self) -> None:
        if not self.student:
            return
        from app.ui.student_dialog import StudentDialog

        dlg = StudentDialog(self.db, self.user, self.student, self)
        if dlg.exec() != StudentDialog.DialogCode.Accepted:
            return
        updated = self.db.get_student(self.student.id)
        self.set_student(updated)
        self.student_changed.emit()

    def _iter_student_media(self, kind: str | None = None) -> list[tuple[MediaItem, str]]:
        if not self.student:
            return []
        items: list[tuple[MediaItem, str]] = []
        for remark in self.db.list_remarks(self.student.id):
            stamp = remark.created_at[:16].replace("T", " ")
            for media in self.db.list_media(remark.id):
                if kind and media.kind != kind:
                    continue
                items.append((media, stamp))
        return items

    def _reload_remarks(self) -> None:
        self.remarks_list.clear()
        self.media_list.clear()
        self.preview.clear()
        self.preview.setText("Превью фото")
        if not self.student:
            return
        for remark in self.db.list_remarks(self.student.id):
            item = QListWidgetItem(
                f"{remark.created_at[:16].replace('T', ' ')} · {remark.author_name}\n{remark.text[:120]}"
            )
            item.setData(Qt.ItemDataRole.UserRole, remark.id)
            self.remarks_list.addItem(item)
        self._reload_photos()
        self._reload_audio()

    def _reload_photos(self) -> None:
        self.photos_list.clear()
        self.photo_preview.clear()
        self.photo_preview.setText("Выберите фото слева")
        photos = self._iter_student_media("photo")
        if not photos:
            self.photos_empty.setText("Пока нет фотографий для этого ученика.")
            return
        self.photos_empty.setText(f"Всего фото: {len(photos)}")
        for media, stamp in photos:
            name = media.original_name or Path(media.file_path).name
            item = QListWidgetItem(f"📷 {stamp} · {name}")
            item.setData(Qt.ItemDataRole.UserRole, media)
            self.photos_list.addItem(item)
        if self.photos_list.count() > 0:
            self.photos_list.setCurrentRow(0)

    def _reload_audio(self) -> None:
        self.audio_list.clear()
        audios = self._iter_student_media("audio")
        if not audios:
            self.audio_hint.setText(
                "Пока нет голосовых записей. Нажмите «Запись голоса», затем сохраните."
            )
            return
        for media, stamp in audios:
            name = media.original_name or Path(media.file_path).name
            item = QListWidgetItem(f"🎧 {stamp} · {name}")
            item.setData(Qt.ItemDataRole.UserRole, media)
            self.audio_list.addItem(item)
        pending = ""
        if self._pending_audio:
            pending = f" Есть несохранённая запись: {self._pending_audio.name}."
        self.audio_hint.setText(
            f"Всего записей: {len(audios)}. Двойной клик — открыть в плеере.{pending}"
        )

    def _on_remark_selected(self, current: QListWidgetItem | None, _prev) -> None:
        self.media_list.clear()
        self.preview.clear()
        self.preview.setText("Превью фото")
        if not current:
            return
        remark_id = current.data(Qt.ItemDataRole.UserRole)
        for media in self.db.list_media(remark_id):
            icon = "📷" if media.kind == "photo" else "🎧"
            item = QListWidgetItem(f"{icon} {media.original_name or media.file_path}")
            item.setData(Qt.ItemDataRole.UserRole, media)
            self.media_list.addItem(item)
            if media.kind == "photo" and Path(media.file_path).exists():
                self._show_preview(self.preview, media.file_path, 320, 220)

    def _on_photo_selected(self, current: QListWidgetItem | None, _prev) -> None:
        self.photo_preview.clear()
        self.photo_preview.setText("Выберите фото слева")
        if not current:
            return
        media = current.data(Qt.ItemDataRole.UserRole)
        if media and media.kind == "photo":
            self._show_preview(self.photo_preview, media.file_path, 900, 700)

    def _show_preview(self, label: QLabel, path: str, max_w: int, max_h: int) -> None:
        if not Path(path).exists():
            label.setText("Файл не найден")
            return
        pix = QPixmap(path)
        if pix.isNull():
            label.setText("Не удалось открыть изображение")
            return
        avail_w = max(label.width(), max_w // 2)
        avail_h = max(label.height(), max_h // 2)
        label.setPixmap(
            pix.scaled(
                min(avail_w, max_w),
                min(avail_h, max_h),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def _sync_record_buttons(self) -> None:
        recording = self.recorder.is_recording
        text = "⏹ Стоп" if recording else "🎙 Запись голоса"
        obj = "Danger" if recording else "Secondary"
        for btn in (self.rec_btn, self.audio_rec_btn):
            btn.setText(text)
            btn.setObjectName(obj)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _toggle_record(self) -> None:
        if not self.student:
            return
        if not self.recorder.is_recording:
            try:
                self.recorder.start()
            except Exception as exc:
                QMessageBox.warning(
                    self,
                    "Микрофон",
                    f"Не удалось начать запись.\n{exc}\n\n"
                    "Проверьте микрофон и пакет sounddevice.",
                )
                return
            self._sync_record_buttons()
        else:
            path = self.recorder.stop()
            self._sync_record_buttons()
            if path:
                self._pending_audio = path
                self._update_pending_label()
                self._reload_audio()

    def _add_photo(self) -> None:
        """Сразу сохраняет фото в БД — раньше файл копировался, но не привязывался без «Сохранить»."""
        if not self.student:
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Фото",
            "",
            "Изображения (*.png *.jpg *.jpeg *.webp *.bmp);;Все файлы (*)",
        )
        if not path:
            return
        try:
            stored, original = store_photo(path)
        except Exception as exc:
            QMessageBox.warning(self, "Фото", f"Не удалось скопировать файл:\n{exc}")
            return

        text = self.remark_text.toPlainText().strip() or f"Фото: {original}"
        remark = self.db.add_remark(self.student.id, text, self.user.id)
        self.db.add_media(remark.id, "photo", str(stored), original)
        if self._pending_audio:
            self.db.add_media(
                remark.id,
                "audio",
                str(self._pending_audio),
                self._pending_audio.name,
            )
            self._pending_audio = None
        self.remark_text.clear()
        self._pending_photos = []
        self._update_pending_label()
        self._reload_remarks()
        if self.remarks_list.count() > 0:
            self.remarks_list.setCurrentRow(0)
        self.tabs.setCurrentIndex(3)
        QMessageBox.information(self, "Фото", "Фото сохранено и прикреплено к замечанию.")

    def _update_pending_label(self) -> None:
        parts = []
        if self._pending_audio:
            parts.append("голос")
        if self._pending_photos:
            parts.append(f"фото: {len(self._pending_photos)}")
        self.pending_label.setText(
            ("К замечанию будет приложено: " + ", ".join(parts)) if parts else ""
        )

    def _save_remark(self) -> None:
        if not self.student:
            return
        text = self.remark_text.toPlainText().strip()
        if not text and not self._pending_audio and not self._pending_photos:
            QMessageBox.warning(self, "Замечание", "Введите текст или приложите медиа.")
            return
        remark = self.db.add_remark(
            self.student.id, text or "(голосовое/фото без текста)", self.user.id
        )
        if self._pending_audio:
            self.db.add_media(
                remark.id,
                "audio",
                str(self._pending_audio),
                self._pending_audio.name,
            )
            self._pending_audio = None
        for path, original in self._pending_photos:
            self.db.add_media(remark.id, "photo", str(path), original)
        self._pending_photos = []
        self.remark_text.clear()
        self._update_pending_label()
        self._reload_remarks()

    def _save_pending_audio_remark(self) -> None:
        if not self.student:
            return
        if not self._pending_audio:
            QMessageBox.information(
                self,
                "Аудио",
                "Сначала запишите голос кнопкой «Запись голоса».",
            )
            return
        remark = self.db.add_remark(
            self.student.id,
            self.remark_text.toPlainText().strip() or "(голосовое замечание)",
            self.user.id,
        )
        self.db.add_media(
            remark.id,
            "audio",
            str(self._pending_audio),
            self._pending_audio.name,
        )
        self._pending_audio = None
        self.remark_text.clear()
        self._update_pending_label()
        self._reload_remarks()
        QMessageBox.information(self, "Аудио", "Голосовая запись сохранена.")

    def _open_media(self, item: QListWidgetItem) -> None:
        media = item.data(Qt.ItemDataRole.UserRole)
        if media and Path(media.file_path).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(media.file_path)))

    def _open_selected_photo(self) -> None:
        item = self.photos_list.currentItem()
        if item:
            self._open_media(item)

    def _open_selected_audio(self) -> None:
        item = self.audio_list.currentItem()
        if item:
            self._open_media(item)
