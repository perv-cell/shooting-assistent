from __future__ import annotations

from datetime import datetime

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.dates import AutoDateLocator, num2date
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QSizePolicy, QVBoxLayout, QWidget

_DATE_FORMATS = (
    "%Y-%m-%d",
    "%d.%m.%Y",
    "%d/%m/%Y",
    "%Y.%m.%d",
    "%d-%m-%Y",
    "%Y/%m/%d",
)


def parse_chart_date(value) -> datetime:
    if isinstance(value, datetime):
        return value
    text = str(value).strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return datetime.fromisoformat(text)


def parse_chart_dates(values) -> list[datetime]:
    return [parse_chart_date(v) for v in values]


def apply_date_axis(ax) -> None:
    """Подписи дат не слипаются: при отдалении прореживаются, при зуме — детальнее."""
    locator = AutoDateLocator(minticks=3, maxticks=8)
    ax.xaxis.set_major_locator(locator)

    def _format_date(value, _pos=None) -> str:
        try:
            dt = num2date(value)
        except Exception:
            return ""
        # Чем ближе зум — тем подробнее подпись, но дата всегда читаема.
        try:
            span_days = abs(ax.get_xlim()[1] - ax.get_xlim()[0])
        except Exception:
            span_days = 30
        if span_days <= 14:
            return dt.strftime("%d.%m.%Y")
        if span_days <= 120:
            return dt.strftime("%d.%m.%y")
        if span_days <= 800:
            return dt.strftime("%m.%y")
        return dt.strftime("%Y")

    ax.xaxis.set_major_formatter(FuncFormatter(_format_date))
    ax.tick_params(axis="x", labelsize=8)
    for label in ax.get_xticklabels():
        label.set_rotation(28)
        label.set_horizontalalignment("right")
    ax.grid(True, axis="x", alpha=0.18, color="#a8bcd0", linestyle=":")


class SoftNavigationToolbar(NavigationToolbar2QT):
    """Компактная панель: домой, назад/вперёд, панорама, зум, сохранить."""

    toolitems = [
        t
        for t in NavigationToolbar2QT.toolitems
        if t[0] in {"Home", "Back", "Forward", "Pan", "Zoom", "Save"}
    ]


class InteractiveChart(QWidget):
    """Интерактивный matplotlib-график: зум, панорама, колесо мыши, растягивание."""

    def __init__(self, figsize=(6, 3.2), parent=None) -> None:
        super().__init__(parent)
        self.figure = Figure(figsize=figsize, tight_layout=True)
        self.figure.patch.set_facecolor("#ffffff")
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.canvas.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.canvas.setMinimumHeight(240)
        self.toolbar = SoftNavigationToolbar(self.canvas, self)
        self.toolbar.setMovable(False)
        self.toolbar.setFloatable(False)
        self.toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.toolbar.setToolTip(
            "Колесо мыши — зум · двойной клик — сброс · Pan / Zoom — двигать и выделять область"
        )
        self.toolbar.setStyleSheet(
            """
            QToolBar {
                background: #f5f8fb;
                border: 1px solid #dde5ef;
                border-radius: 10px;
                spacing: 2px;
                padding: 2px 4px;
                max-height: 34px;
            }
            QToolButton {
                background: transparent;
                border: none;
                border-radius: 6px;
                padding: 4px;
            }
            QToolButton:hover { background: #e8eef5; }
            QToolButton:checked { background: #dceaf6; }
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(self.toolbar)
        layout.addWidget(self.canvas, 1)

        self.canvas.mpl_connect("scroll_event", self._on_scroll)
        self.canvas.mpl_connect("button_press_event", self._on_double_click_home)

    def clear(self) -> None:
        self.figure.clear()
        self.figure.patch.set_facecolor("#ffffff")

    def draw(self) -> None:
        self.canvas.draw_idle()
        self._capture_home_view()

    def add_subplot(self, *args, **kwargs):
        return self.figure.add_subplot(*args, **kwargs)

    def _capture_home_view(self) -> None:
        """После смены данных Home / двойной клик возвращают к актуальному виду."""
        try:
            self.toolbar.update()
            stack = getattr(self.toolbar, "_nav_stack", None)
            if stack is not None:
                stack.clear()
            self.toolbar.push_current()
        except Exception:
            pass

    def _on_scroll(self, event) -> None:
        ax = event.inaxes
        if ax is None or event.xdata is None or event.ydata is None:
            return
        scale = 0.8 if event.button == "up" else 1.25
        xlim = ax.get_xlim()
        ylim = ax.get_ylim()
        xdata, ydata = event.xdata, event.ydata

        def zoom_range(lo: float, hi: float, center: float) -> tuple[float, float]:
            new_lo = center - (center - lo) * scale
            new_hi = center + (hi - center) * scale
            return new_lo, new_hi

        ax.set_xlim(*zoom_range(*xlim, xdata))
        ax.set_ylim(*zoom_range(*ylim, ydata))
        # После зума пересчитать плотность подписей дат
        try:
            apply_date_axis(ax)
        except Exception:
            pass
        self.canvas.draw_idle()

    def _on_double_click_home(self, event) -> None:
        if event.dblclick and event.inaxes is not None:
            self.toolbar.home()
