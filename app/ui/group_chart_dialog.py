from __future__ import annotations

from collections import defaultdict

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QVBoxLayout,
)

from app.db import Database
from app.services.grading import grade_to_rank, parse_time_seconds
from app.ui.chart_view import InteractiveChart, apply_date_axis, parse_chart_dates


class GroupChartDialog(QDialog):
    def __init__(self, db: Database, group_id: int, group_name: str, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.group_id = group_id
        self.setWindowTitle(f"Графики взвода · {group_name}")
        self.setMinimumSize(900, 620)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 14)
        layout.setSpacing(10)
        intro = QLabel(
            "Тенденции взвода по датам: средний результат, попадания "
            "(надо / факт), оценки и время (норматив / факт)."
        )
        intro.setObjectName("Subtitle")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self.metric = QComboBox()
        self.metric.addItem("Результат (очки)", "score")
        self.metric.addItem("Попадания: надо / факт", "hits")
        self.metric.addItem("Оценки", "grades")
        self.metric.addItem("Время: норматив / факт", "time")
        self.metric.currentIndexChanged.connect(self._draw)
        layout.addWidget(self.metric)

        self.chart = InteractiveChart(figsize=(8, 4.5))
        self.figure = self.chart.figure
        self.canvas = self.chart.canvas
        layout.addWidget(self.chart, 1)
        hint = QLabel(
            "Колесо мыши — зум · двойной клик — сброс · кнопки сверху: панорама / рамка / сохранить"
        )
        hint.setObjectName("Subtitle")
        layout.addWidget(hint)

        self.trend = QLabel("")
        self.trend.setObjectName("Subtitle")
        self.trend.setWordWrap(True)
        layout.addWidget(self.trend)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)

        self._draw()

    def _style_axes(self, ax) -> None:
        ax.set_facecolor("#f7fafc")
        for spine in ax.spines.values():
            spine.set_color("#d5dee8")
        ax.tick_params(colors="#5a738a", labelsize=8)
        ax.xaxis.label.set_color("#5a738a")
        ax.yaxis.label.set_color("#5a738a")

    def _draw(self) -> None:
        self.figure.clear()
        self.figure.patch.set_facecolor("#ffffff")
        ax = self.figure.add_subplot(111)
        self._style_axes(ax)
        primary, accent, success, warm = "#3d6f9c", "#c45c5c", "#3d8f68", "#9a7348"
        sessions = self.db.list_sessions_for_group(self.group_id)
        if not sessions:
            ax.text(
                0.5,
                0.5,
                "Нет данных стрельб по взводу",
                ha="center",
                va="center",
                color="#7a8fa3",
            )
            ax.set_axis_off()
            self.trend.setText("")
            self.chart.draw()
            return

        metric = self.metric.currentData()
        by_date: dict[str, list] = defaultdict(list)
        for s in sessions:
            by_date[s.session_date].append(s)
        date_keys = sorted(by_date.keys())
        dates = parse_chart_dates(date_keys)
        drew = False

        if metric == "score":
            values = [
                sum(s.score for s in by_date[d]) / len(by_date[d]) for d in date_keys
            ]
            ax.plot(
                dates,
                values,
                marker="o",
                markersize=5,
                linewidth=2.2,
                color=primary,
                label="Средний результат",
            )
            ax.fill_between(dates, values, alpha=0.14, color=primary)
            ax.set_ylabel("Очки")
            self._set_trend(values, "результата")
            drew = True
        elif metric == "hits":
            hits = []
            need = []
            plot_keys = []
            for d in date_keys:
                hit_vals = [s.hits for s in by_date[d] if s.hits is not None]
                need_vals = [
                    float(s.shots_count)
                    for s in by_date[d]
                    if s.shots_count is not None
                ]
                if not hit_vals and not need_vals:
                    continue
                plot_keys.append(d)
                hits.append(sum(hit_vals) / len(hit_vals) if hit_vals else None)
                need.append(sum(need_vals) / len(need_vals) if need_vals else None)
            if not plot_keys:
                ax.text(
                    0.5,
                    0.5,
                    "Нет данных по попаданиям",
                    ha="center",
                    va="center",
                    color="#7a8fa3",
                )
                ax.set_axis_off()
                self.trend.setText("Заполните попадания и «сколько надо» в стрельбах.")
            else:
                plot_dates = parse_chart_dates(plot_keys)
                if any(v is not None for v in need):
                    ax.plot(
                        plot_dates,
                        [v if v is not None else float("nan") for v in need],
                        marker="s",
                        markersize=4,
                        linestyle="--",
                        color=accent,
                        label="Надо (средн.)",
                    )
                if any(v is not None for v in hits):
                    ax.plot(
                        plot_dates,
                        [v if v is not None else float("nan") for v in hits],
                        marker="o",
                        markersize=5,
                        linewidth=2,
                        color=primary,
                        label="Попал (средн.)",
                    )
                ax.set_ylabel("Попадания")
                usable = [v for v in hits if v is not None]
                self._set_trend(usable, "попаданий")
                drew = True
        elif metric == "grades":
            values = []
            plot_keys = []
            for d in date_keys:
                ranks = []
                for s in by_date[d]:
                    rank = grade_to_rank(s.grade)
                    if rank is None and s.journal_grade is not None:
                        rank = float(s.journal_grade)
                    if rank is not None:
                        ranks.append(rank)
                if ranks:
                    plot_keys.append(d)
                    values.append(sum(ranks) / len(ranks))
            if not plot_keys:
                ax.text(
                    0.5,
                    0.5,
                    "Нет оценок для графика",
                    ha="center",
                    va="center",
                    color="#7a8fa3",
                )
                ax.set_axis_off()
                self.trend.setText("")
            else:
                plot_dates = parse_chart_dates(plot_keys)
                ax.plot(
                    plot_dates,
                    values,
                    marker="o",
                    markersize=5,
                    linewidth=2,
                    color=success,
                    label="Средняя оценка",
                )
                ax.set_ylim(1.5, 5.5)
                ax.set_yticks([2, 3, 4, 5])
                ax.set_yticklabels(["неуд", "удовл", "хор", "отл"])
                ax.set_ylabel("Оценка")
                self._set_trend(values, "оценки")
                drew = True
        else:  # time
            plot_keys = []
            actual_avgs = []
            norm_avgs = []
            for d in date_keys:
                actuals = [
                    t
                    for t in (
                        parse_time_seconds(s.session_time) for s in by_date[d]
                    )
                    if t is not None
                ]
                norms = [
                    t
                    for t in (parse_time_seconds(s.norm_time) for s in by_date[d])
                    if t is not None
                ]
                if not actuals and not norms:
                    continue
                plot_keys.append(d)
                actual_avgs.append(
                    sum(actuals) / len(actuals) if actuals else float("nan")
                )
                norm_avgs.append(sum(norms) / len(norms) if norms else float("nan"))
            if not plot_keys:
                ax.text(
                    0.5,
                    0.5,
                    "Нет данных по времени",
                    ha="center",
                    va="center",
                    color="#7a8fa3",
                )
                ax.set_axis_off()
                self.trend.setText(
                    "Укажите время норматива и фактическое время учеников."
                )
            else:
                plot_dates = parse_chart_dates(plot_keys)
                ax.plot(
                    plot_dates,
                    norm_avgs,
                    marker="s",
                    markersize=4,
                    linestyle="--",
                    color=accent,
                    label="Норматив (средн.)",
                )
                ax.plot(
                    plot_dates,
                    actual_avgs,
                    marker="o",
                    markersize=5,
                    linewidth=2,
                    color=warm,
                    label="Время учеников (средн.)",
                )
                ax.set_ylabel("Секунды")
                usable = [v for v in actual_avgs if v == v]
                if len(usable) >= 2:
                    delta = usable[-1] - usable[0]
                    if delta < -0.01:
                        self.trend.setText(
                            f"Тренд времени: ускорение ({delta:.1f} сек) от первой к последней дате"
                        )
                    elif delta > 0.01:
                        self.trend.setText(
                            f"Тренд времени: замедление (+{delta:.1f} сек) от первой к последней дате"
                        )
                    else:
                        self.trend.setText("Тренд времени: без существенных изменений")
                else:
                    self.trend.setText("Для тренда нужно минимум 2 даты")
                drew = True

        if drew:
            ax.set_xlabel("Дата")
            apply_date_axis(ax)
            ax.grid(True, axis="y", alpha=0.25, color="#a8bcd0", linestyle=":")
            if ax.get_legend_handles_labels()[0]:
                legend = ax.legend(loc="best", fontsize=8, frameon=True, fancybox=True)
                legend.get_frame().set_facecolor("#ffffff")
                legend.get_frame().set_edgecolor("#dde5ef")
            self.figure.tight_layout()
        self.chart.draw()

    def _set_trend(self, values: list[float], label: str) -> None:
        if len(values) >= 2:
            delta = values[-1] - values[0]
            if delta > 0.01:
                self.trend.setText(
                    f"Тренд {label}: улучшение (+{delta:.1f}) от первой к последней дате"
                )
            elif delta < -0.01:
                self.trend.setText(
                    f"Тренд {label}: ухудшение ({delta:.1f}) от первой к последней дате"
                )
            else:
                self.trend.setText(f"Тренд {label}: без существенных изменений")
        else:
            self.trend.setText("Для тренда нужно минимум 2 даты со значениями")
