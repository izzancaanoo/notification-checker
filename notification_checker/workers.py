"""Ejecuta funciones bloqueantes (red, OAuth) en un QThreadPool sin congelar la UI."""

from __future__ import annotations

import itertools
import logging
from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot

log = logging.getLogger(__name__)


class _Signals(QObject):
    done = Signal(int, object)
    failed = Signal(int, object)


class _Job(QRunnable):
    def __init__(self, job_id: int, fn: Callable[[], Any], signals: _Signals) -> None:
        super().__init__()
        self.job_id, self.fn, self.signals = job_id, fn, signals

    def run(self) -> None:
        try:
            result = self.fn()
        except Exception as exc:  # se entrega al hilo principal
            log.debug("Tarea %s falló", self.job_id, exc_info=True)
            self.signals.failed.emit(self.job_id, exc)
        else:
            self.signals.done.emit(self.job_id, result)


class TaskRunner(QObject):
    """Las callbacks se ejecutan siempre en el hilo principal (conexión en cola)."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._signals = _Signals(self)
        self._signals.done.connect(self._on_done)
        self._signals.failed.connect(self._on_failed)
        self._callbacks: dict[int, tuple] = {}
        self._ids = itertools.count(1)
        self.pool = QThreadPool.globalInstance()

    def run(self, fn: Callable[[], Any], on_done: Callable[[Any], None] | None = None,
            on_fail: Callable[[Exception], None] | None = None) -> None:
        job_id = next(self._ids)
        self._callbacks[job_id] = (on_done, on_fail)
        self.pool.start(_Job(job_id, fn, self._signals))

    @Slot(int, object)
    def _on_done(self, job_id: int, result: Any) -> None:
        on_done, _ = self._callbacks.pop(job_id, (None, None))
        if on_done:
            on_done(result)

    @Slot(int, object)
    def _on_failed(self, job_id: int, exc: Exception) -> None:
        _, on_fail = self._callbacks.pop(job_id, (None, None))
        if on_fail:
            on_fail(exc)
        else:
            log.warning("Tarea en segundo plano falló: %s", exc)
