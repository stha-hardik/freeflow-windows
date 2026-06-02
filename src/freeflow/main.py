"""Entry point — initialises the Qt application and launches FreeFlowApp."""

import sys


def main() -> None:
    from freeflow.utils.logger import configure_logging
    configure_logging()

    from PyQt6.QtWidgets import QApplication
    from freeflow.app import FreeFlowApp

    qt_app = QApplication(sys.argv)
    qt_app.setQuitOnLastWindowClosed(False)

    freeflow = FreeFlowApp(qt_app)
    freeflow.start()

    sys.exit(qt_app.exec())


if __name__ == "__main__":
    main()
