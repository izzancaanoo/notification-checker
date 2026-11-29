"""Punto de entrada: `python -m notification_checker` o `notification-checker`."""

from __future__ import annotations

import importlib
import logging
import os
import sys
from pathlib import Path


def main() -> int:
    logging.basicConfig(
        level=logging.DEBUG if os.environ.get("NC_DEBUG") else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )
    from PySide6.QtGui import QFont, QIcon
    from PySide6.QtWidgets import QApplication

    from . import APP_ID, APP_NAME
    from .storage import SecretStore, StateFile
    from .ui.main_window import MainWindow
    from .ui.theme import FONT_FAMILIES, stylesheet

    from PySide6.QtCore import QCoreApplication, Qt

    # El navegador integrado (Facebook personal) necesita esto antes de crear la app.
    QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    try:
        importlib.import_module("PySide6.QtWebEngineWidgets")
    except ImportError:
        pass

    app = QApplication(sys.argv)
    app.setApplicationName(APP_ID)
    app.setApplicationDisplayName(APP_NAME)
    app.setDesktopFileName(APP_ID)  # asocia el icono en Wayland
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "assets" / "icon.svg")))
    font = QFont()
    font.setFamilies(FONT_FAMILIES)
    font.setPointSizeF(10.5)
    font.setHintingPreference(QFont.PreferNoHinting)
    app.setFont(font)
    app.setStyle("Fusion")
    app.setStyleSheet(stylesheet())

    window = MainWindow(SecretStore(), StateFile())
    window.resize(1240, 800)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
