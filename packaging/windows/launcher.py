"""Punto de entrada del .exe de Windows (PyInstaller)."""

import sys

from notification_checker.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
