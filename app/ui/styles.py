from __future__ import annotations

import sys

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QWidget

STYLESHEET = """
QWidget {
    font-size: 12px;
    color: #243447;
}
QMainWindow, QDialog {
    background: #ebf1f7;
}
QToolTip {
    background: #2a4a6a;
    color: #ffffff;
    border: none;
    border-radius: 8px;
    padding: 6px 10px;
}

/* --- Cards / panels --- */
QFrame#Card, QGroupBox, QFrame#Panel {
    background: #ffffff;
    border: 1px solid #dde5ef;
    border-radius: 14px;
}
QFrame#Card, QFrame#Panel {
    padding: 4px;
}
QGroupBox {
    margin-top: 14px;
    padding: 16px 14px 14px 14px;
    font-weight: 600;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 8px;
    color: #3d5266;
    background: #ffffff;
}

/* --- Buttons --- */
QPushButton {
    background: #3d6f9c;
    color: #ffffff;
    border: none;
    border-radius: 10px;
    padding: 6px 12px;
    font-size: 12px;
    font-weight: 500;
    min-height: 28px;
}
QPushButton:hover {
    background: #4a82b5;
}
QPushButton:pressed {
    background: #335f87;
}
QPushButton:disabled {
    background: #b8c9d8;
    color: #f5f8fb;
}
QPushButton#Secondary {
    background: #ffffff;
    color: #3d6f9c;
    border: 1.5px solid #b8cfe3;
}
QPushButton#Secondary:hover {
    background: #f3f8fc;
    border-color: #3d6f9c;
    color: #335f87;
}
QPushButton#Secondary:pressed {
    background: #e8f1f8;
}
QPushButton#Secondary:disabled {
    background: #f7f9fb;
    color: #a0b4c6;
    border-color: #d5e0ea;
}
QPushButton#Danger {
    background: #c45c5c;
    color: #ffffff;
}
QPushButton#Danger:hover {
    background: #d46b6b;
}
QPushButton#Danger:pressed {
    background: #a84c4c;
}
QPushButton#Danger:disabled {
    background: #d4a8a8;
}
QPushButton#Ghost {
    background: transparent;
    color: #5a738a;
    border: none;
    font-weight: 500;
}
QPushButton#Ghost:hover {
    background: #e8eef5;
    color: #3d6f9c;
}

/* --- Inputs --- */
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit {
    background: #ffffff;
    border: 1.5px solid #d0dae6;
    border-radius: 10px;
    padding: 7px 10px;
    selection-background-color: #3d6f9c;
    selection-color: #ffffff;
}
QLineEdit:hover, QTextEdit:hover, QPlainTextEdit:hover, QComboBox:hover,
QSpinBox:hover, QDoubleSpinBox:hover, QDateEdit:hover {
    border-color: #a8bfd4;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus,
QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus {
    border-color: #3d6f9c;
    background: #fafcfe;
}
QComboBox::drop-down {
    border: none;
    width: 26px;
}
QComboBox QAbstractItemView {
    background: #ffffff;
    border: 1px solid #dde5ef;
    border-radius: 8px;
    selection-background-color: #dceaf6;
    selection-color: #243447;
    padding: 4px;
    outline: none;
}

/* --- Lists / tables --- */
QListWidget, QTableWidget, QTreeWidget {
    background: #ffffff;
    border: 1px solid #dde5ef;
    border-radius: 12px;
    outline: none;
    padding: 4px;
    alternate-background-color: #f7fafc;
}
QListWidget::item, QTreeWidget::item {
    border-radius: 8px;
    padding: 7px 10px;
    margin: 1px 2px;
}
QListWidget::item:hover, QTreeWidget::item:hover {
    background: #eef4fa;
}
QListWidget::item:selected, QTableWidget::item:selected, QTreeWidget::item:selected {
    background: #dceaf6;
    color: #243447;
}
QTableWidget {
    gridline-color: #e8eef5;
    selection-background-color: #dceaf6;
    selection-color: #243447;
}
QTableWidget::item {
    padding: 4px 6px;
}
QHeaderView::section {
    background: #f3f7fb;
    border: none;
    border-bottom: 1px solid #dde5ef;
    border-right: 1px solid #e8eef5;
    padding: 8px 10px;
    font-weight: 600;
    color: #3d5266;
}

/* --- Labels --- */
QLabel#Title {
    font-size: 21px;
    font-weight: 700;
    color: #2a4a6a;
    letter-spacing: 0.2px;
}
QLabel#Subtitle {
    color: #6b7f93;
}
QLabel#FieldLabel {
    color: #4a6074;
    font-weight: 600;
    font-size: 12px;
    padding-bottom: 2px;
}
QLabel#StatsBanner {
    background: #f3f7fb;
    border: 1px solid #dde5ef;
    border-radius: 10px;
    padding: 10px 12px;
    color: #3d5266;
}
QLabel#Preview {
    background: #f5f8fb;
    border: 1.5px dashed #c5d3e0;
    border-radius: 12px;
    color: #7a8fa3;
}
QLabel#StatusChip, QLabel#StatusChipOffline, QLabel#StatusChipOnline {
    border-radius: 999px;
    padding: 6px 14px;
    font-weight: 600;
    font-size: 12px;
}
QLabel#StatusChipOffline {
    background: #eef2f6;
    color: #5a6b7d;
    border: 1px solid #d5dde8;
}
QLabel#StatusChipOnline {
    background: #e5f4ec;
    color: #2f6f4e;
    border: 1px solid #b7dfc8;
}
QLabel#StatusBannerOffline, QLabel#StatusBannerOnline {
    border-radius: 10px;
    padding: 10px 12px;
    font-weight: 600;
}
QLabel#StatusBannerOffline {
    background: #eef2f6;
    color: #5a6b7d;
    border: 1px solid #d5dde8;
}
QLabel#StatusBannerOnline {
    background: #e5f4ec;
    color: #2f6f4e;
    border: 1px solid #b7dfc8;
}

/* --- Chrome --- */
QStatusBar {
    background: #ffffff;
    border-top: 1px solid #dde5ef;
    color: #6b7f93;
    padding: 2px 6px;
}
QSplitter::handle {
    background: #d5dee8;
    border-radius: 2px;
}
QSplitter::handle:horizontal {
    width: 3px;
    margin: 12px 4px;
}
QSplitter::handle:vertical {
    height: 3px;
    margin: 4px 12px;
}
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 4px 2px;
}
QScrollBar::handle:vertical {
    background: #c5d3e0;
    border-radius: 5px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover {
    background: #a8bcd0;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
QScrollBar:horizontal {
    background: transparent;
    height: 10px;
    margin: 2px 4px;
}
QScrollBar::handle:horizontal {
    background: #c5d3e0;
    border-radius: 5px;
    min-width: 28px;
}
QScrollBar::handle:horizontal:hover {
    background: #a8bcd0;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
}
QTabWidget::pane {
    border: 1px solid #dde5ef;
    border-radius: 12px;
    background: #ffffff;
    top: -1px;
    padding: 2px;
}
QTabWidget#ModeTabs::pane {
    border-top-left-radius: 0;
}
QTabBar::tab {
    background: #e8eef5;
    border: 1px solid transparent;
    border-radius: 10px 10px 0 0;
    padding: 7px 14px;
    margin: 0 3px 0 0;
    color: #5a738a;
    font-size: 12px;
    font-weight: 500;
    min-width: 64px;
}
QTabBar::tab:hover {
    background: #dceaf6;
    color: #335f87;
}
QTabBar::tab:selected {
    background: #ffffff;
    color: #2a4a6a;
    border: 1px solid #dde5ef;
    border-bottom-color: #ffffff;
}
QTabBar#ModeTabs::tab {
    padding: 8px 16px;
}
QProgressBar {
    border: none;
    border-radius: 8px;
    background: #e2eaf2;
    text-align: center;
    color: #2a4a6a;
    height: 14px;
}
QProgressBar::chunk {
    border-radius: 8px;
    background: #3d6f9c;
}
"""


def apply_theme(app: QApplication) -> None:
    # На Windows pt+DPI часто раздувает подписи на кнопках до обрезки —
    # фиксируем размер в пикселях для предсказуемой вёрстки.
    if sys.platform == "win32":
        font = QFont("Segoe UI")
        font.setPixelSize(12)
    else:
        font = QFont("Segoe UI", 10)
        if not font.exactMatch():
            font = QFont("DejaVu Sans", 10)
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    app.setFont(font)
    app.setStyleSheet(STYLESHEET)


def refresh_widget_style(widget: QWidget) -> None:
    """Переприменить стили после смены objectName."""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()
