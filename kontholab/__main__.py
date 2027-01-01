"""Start the app with: python -m kontholab"""

import logging
import sys


def main() -> int:
    if "--self-check" in sys.argv[1:]:
        from . import selfcheck

        return selfcheck.main()

    from PySide6.QtCore import QLockFile
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication, QMessageBox

    from . import APP_NAME, paths
    from .ui import setup_screen, theme
    from .ui.window import Window

    # Without a terminal there is nowhere to print to, so unexpected errors go to a file.
    logging.basicConfig(filename=paths.logs_dir() / "app.log", filemode="w", encoding="utf-8")
    sys.excepthook = lambda *error: logging.error("Unexpected error", exc_info=error)

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setDesktopFileName(APP_NAME.lower())  # by this, Linux finds the app's icon
    app.setStyle("Fusion")
    icon = paths.PROJECT_ROOT / "kontholab" / "ui" / "icon.png"
    if sys.platform != "darwin":  # a Mac takes the icon from the app bundle
        app.setWindowIcon(QIcon(str(icon)))

    # Two copies would overwrite each other's downloads.
    lock = QLockFile(str(paths.data_dir() / "app.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        QMessageBox.information(None, APP_NAME, f"{APP_NAME} is already open.")
        return 0

    app.styleHints().colorSchemeChanged.connect(lambda _: theme.apply(app))
    window = None

    def open_window() -> None:
        nonlocal window
        window = Window()
        window.show()

    if setup_screen.needed():
        setup = setup_screen.Setup()
        setup.done.connect(open_window)
        setup.show()
    else:
        open_window()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
