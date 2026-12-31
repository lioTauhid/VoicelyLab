"""The main window: the sidebar, and one screen at a time beside it."""

import ctypes
import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QGuiApplication, QKeySequence
from PySide6.QtWidgets import QApplication, QMainWindow, QStackedWidget, QWidget

from .. import APP_NAME, paths
from . import processes, theme, widgets
from .clone_screen import CloneScreen
from .library import Library
from .models import Models
from .models_screen import ModelsScreen
from .new_voice import NewVoice
from .options import Options
from .settings_screen import SettingsScreen, open_folder
from .sidebar import TOP, Sidebar
from .voices_screen import VoicesScreen

MAC = sys.platform == "darwin"


def _hide_title(window: QWidget) -> None:
    """Mission Control and screen readers need the title, but macOS would also write it over the screen.
    Qt has no word for that, so this says it in the Mac's own language: view.window.titleVisibility = hidden."""
    if QGuiApplication.platformName() != "cocoa":
        return
    objc, pointer = ctypes.CDLL("/usr/lib/libobjc.dylib"), ctypes.c_void_p
    objc.sel_registerName.restype = pointer
    ask = ctypes.CFUNCTYPE(pointer, pointer, pointer)(("objc_msgSend", objc))
    tell = ctypes.CFUNCTYPE(None, pointer, pointer, ctypes.c_long)(("objc_msgSend", objc))
    tell(ask(int(window.winId()), objc.sel_registerName(b"window")), objc.sel_registerName(b"setTitleVisibility:"), 1)


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(1120, 640)
        self.options = Options(self)
        theme.set_appearance(self.options.get("appearance"))
        self.downloader = processes.Downloader(self)
        self.runner = processes.Runner(self)
        self.library = Library(self.downloader, self.options.get("voice"))
        models = Models(self.downloader, self.runner, self.options)

        self.sidebar = Sidebar(self.library)
        self.clone = CloneScreen(self.library, models, self.runner, self.options)
        self.new_voice = NewVoice(self.library)
        self.voices = VoicesScreen(self.library)
        self.models = ModelsScreen(models)
        self.settings = SettingsScreen(self.options, self.library)
        self._screens = {
            "clone": self.clone,
            "new": self.new_voice,
            "voices": self.voices,
            "models": self.models,
            "settings": self.settings,
        }
        self._stack = QStackedWidget()
        for screen in self._screens.values():
            self._stack.addWidget(screen)
        content = QWidget()
        content.setLayout(widgets.row(self.sidebar, (self._stack, 1), gap=0))
        self.setCentralWidget(content)
        self._build_menu()
        if MAC:
            self._use_title_bar(content)

        self.sidebar.go.connect(self.go)
        self.sidebar.picked.connect(self._use_voice)
        self.voices.used.connect(self._use_voice)
        for screen in (self.clone.new_voice, self.voices.new):
            screen.connect(lambda: self.go("new"))
        for screen in (self.new_voice.back, self.new_voice.saved):
            screen.connect(lambda: self.go("clone"))
        self.library.listed.connect(self._remember_voice)
        QApplication.instance().focusChanged.connect(self._keep_focus_near)
        self._restore()
        self.go("clone")

    # ----- layout -----

    def _use_title_bar(self, content: QWidget) -> None:
        """Let the window begin at its very top, with the three buttons of the Mac over the sidebar."""
        self.setWindowFlag(Qt.WindowType.ExpandedClientAreaHint)
        self.setWindowFlag(Qt.WindowType.NoTitleBarBackgroundHint)
        # Qt would keep everything out of the title bar. The window lets go of that rule and `content`
        # takes the whole area, which every widget inside it then counts as safe.
        self.setAttribute(Qt.WidgetAttribute.WA_ContentsMarginsRespectsSafeArea, False)
        content.setAttribute(Qt.WidgetAttribute.WA_LayoutOnEntireRect)
        _hide_title(self)

    def _build_menu(self) -> None:
        """On a Mac these stand in the bar at the top of the screen. Elsewhere only their keys work."""
        actions = (
            ("New voice", "Ctrl+N", lambda: self.go("new")),
            ("Open samples folder", "", lambda: open_folder(paths.results_dir())),
            ("Open models folder", "", lambda: open_folder(paths.models_dir())),
            ("Settings…", "Ctrl+,", lambda: self.go("settings")),
        )
        for title, key, act in actions:
            action = QAction(title, self, shortcut=QKeySequence(key), triggered=lambda _=False, act=act: act())
            action.setMenuRole(
                QAction.MenuRole.PreferencesRole if title.startswith("Settings") else QAction.MenuRole.NoRole
            )
            self.addAction(action)
        if MAC:
            self.menuBar().addMenu("File").addActions(self.actions())

    def mousePressEvent(self, event):
        """What no button wants, near the top: the user takes hold of the window there."""
        if MAC and event.position().y() < TOP and event.button() == Qt.MouseButton.LeftButton:
            self.windowHandle().startSystemMove()

    def mouseDoubleClickEvent(self, event):
        if MAC and event.position().y() < TOP:
            self.showNormal() if self.isMaximized() else self.showMaximized()

    # ----- going around -----

    def go(self, name: str) -> None:
        """Show a screen. Without any voice there is nothing to clone yet, so adding one comes first."""
        first = name == "clone" and self.library.voice is None
        screen = self._screens["new" if first else name]
        self._stack.setCurrentWidget(screen)
        (self.clone.text if screen is self.clone else screen).setFocus()
        self.sidebar.show_screen(name)

    def _keep_focus_near(self, before: QWidget | None, now: QWidget | None) -> None:
        """Many buttons vanish when they are clicked. The keyboard then stays with what they stood in;
        Qt would hand it to the next button, wherever that is."""
        if before is not None and now is not None and before.window() is self and not before.isVisible():
            place = before.parentWidget()
            while place is not None and not place.isVisible():
                place = place.parentWidget()
            if place is not None:
                place.setFocus()

    def _use_voice(self, voice) -> None:
        self.library.choose(voice)
        self.go("clone")

    def _remember_voice(self) -> None:
        self.options.put("voice", self.library.voice.id if self.library.voice else "")

    # ----- opening and closing -----

    def _restore(self) -> None:
        area = self.screen().availableGeometry()
        self.resize(min(1280, area.width() - 40), min(800, area.height() - 60))
        if geometry := self.options.file.value("geometry"):
            self.restoreGeometry(geometry)

    def closeEvent(self, event):
        self.options.file.setValue("geometry", self.saveGeometry())
        self.clone.shut()
        self.new_voice.shut()
        widgets.Sound.stop_all()
        self.downloader.stop_all()
        self.runner.blockSignals(True)
        self.runner.cancel()
        self.runner.unload()
        processes.end_all(self)
        event.accept()
        # Not at once: when ⌘Q is what closes it, a Mac would end the app here, before its settings are saved.
        QTimer.singleShot(0, QApplication.quit)
