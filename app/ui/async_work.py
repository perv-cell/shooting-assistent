from __future__ import annotations

from collections.abc import Callable
from typing import Any, Optional

from PySide6.QtCore import QObject, Qt, QThread, Signal, Slot


class _Worker(QObject):
    finished = Signal(object)
    failed = Signal(object)

    def __init__(self, fn: Callable[[], Any]) -> None:
        super().__init__()
        self._fn = fn

    @Slot()
    def run(self) -> None:
        try:
            self.finished.emit(self._fn())
        except Exception as exc:  # noqa: BLE001 — отдаём в UI-поток
            self.failed.emit(exc)


class _UiReceiver(QObject):
    """Приёмник в UI-потоке: слоты всегда выполняются здесь, не в worker."""

    def __init__(
        self,
        parent: QObject,
        thread: QThread,
        on_success: Callable[[Any], None],
        on_error: Callable[[BaseException], None],
    ) -> None:
        super().__init__(parent)
        self._thread = thread
        self._on_success = on_success
        self._on_error = on_error
        self._done = False

    @Slot(object)
    def on_finished(self, result: object) -> None:
        if self._done:
            return
        self._done = True
        self._thread.quit()
        self._on_success(result)

    @Slot(object)
    def on_failed(self, exc: object) -> None:
        if self._done:
            return
        self._done = True
        self._thread.quit()
        self._on_error(exc if isinstance(exc, BaseException) else RuntimeError(str(exc)))


def run_async(
    parent: QObject,
    fn: Callable[[], Any],
    *,
    on_success: Callable[[Any], None],
    on_error: Callable[[BaseException], None],
) -> QThread:
    """Выполнить fn в фоне; on_success/on_error всегда в потоке parent (UI)."""
    thread = QThread(parent)
    worker = _Worker(fn)
    worker.moveToThread(thread)
    receiver = _UiReceiver(parent, thread, on_success, on_error)

    thread.started.connect(worker.run)
    worker.finished.connect(receiver.on_finished, Qt.ConnectionType.QueuedConnection)
    worker.failed.connect(receiver.on_failed, Qt.ConnectionType.QueuedConnection)

    def _cleanup() -> None:
        worker.deleteLater()
        receiver.deleteLater()
        thread.deleteLater()

    thread.finished.connect(_cleanup)

    # удерживаем ссылки до завершения потока
    thread._worker = worker  # type: ignore[attr-defined]
    thread._receiver = receiver  # type: ignore[attr-defined]
    thread.start()
    return thread
