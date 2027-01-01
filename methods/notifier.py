"""Non-blocking background task runner & completion notification popup (pure PyQt6)."""

from __future__ import annotations

import time
from typing import Callable
from PyQt6 import QtCore, QtGui, QtWidgets


class BackgroundTask(QtCore.QThread):
    """Run a heavy computation off the Qt main thread and emit timing & result."""

    finished_ok = QtCore.pyqtSignal(object, float)
    failed = QtCore.pyqtSignal(object)

    def __init__(self, fn: Callable, *args, parent=None, **kwargs):
        super().__init__(parent)
        self._fn = fn
        self._args = args
        self._kwargs = kwargs

    def run(self):
        t0 = time.perf_counter()
        try:
            res = self._fn(*self._args, **self._kwargs)
            elapsed = time.perf_counter() - t0
            self.finished_ok.emit(res, elapsed)
        except Exception as exc:
            self.failed.emit(exc)


class ToastPopup(QtWidgets.QFrame):
    """Theme-matched floating completion notification banner."""

    def __init__(self, title: str, message: str, dark: bool = True, parent=None):
        super().__init__(parent, QtCore.Qt.WindowType.ToolTip | QtCore.Qt.WindowType.FramelessWindowHint)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setObjectName("toastPopup")

        if dark:
            self.setStyleSheet(
                """
                QFrame#toastPopup {
                    background-color: #141A24;
                    border: 2px solid #FBB03B;
                    border-radius: 10px;
                }
                QLabel#toastTitle { color: #FBB03B; font-weight: 700; font-size: 12px; }
                QLabel#toastMsg   { color: #E6EDF3; font-size: 11px; }
                QPushButton#toastCloseBtn {
                    background: transparent;
                    color: #94A3B8;
                    border: none;
                    border-radius: 7px;
                    min-width: 14px;
                    max-width: 14px;
                    min-height: 14px;
                    max-height: 14px;
                    padding: 0px;
                    margin: 0px;
                    font-size: 10px;
                    font-weight: 700;
                }
                QPushButton#toastCloseBtn:hover {
                    background-color: rgba(251, 176, 59, 0.22);
                    color: #FBB03B;
                }
                """
            )
        else:
            self.setStyleSheet(
                """
                QFrame#toastPopup {
                    background-color: #FFFFFF;
                    border: 2px solid #ed6ea0;
                    border-radius: 10px;
                }
                QLabel#toastTitle { color: #D64B82; font-weight: 700; font-size: 12px; }
                QLabel#toastMsg   { color: #0F172A; font-size: 11px; }
                QPushButton#toastCloseBtn {
                    background: transparent;
                    color: #64748B;
                    border: none;
                    border-radius: 7px;
                    min-width: 14px;
                    max-width: 14px;
                    min-height: 14px;
                    max-height: 14px;
                    padding: 0px;
                    margin: 0px;
                    font-size: 10px;
                    font-weight: 700;
                }
                QPushButton#toastCloseBtn:hover {
                    background-color: rgba(237, 110, 160, 0.18);
                    color: #D64B82;
                }
                """
            )

        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 12, 10)
        lay.setSpacing(4)

        hdr = QtWidgets.QHBoxLayout()
        hdr.setSpacing(6)
        t_lbl = QtWidgets.QLabel(title)
        t_lbl.setObjectName("toastTitle")
        hdr.addWidget(t_lbl)
        hdr.addStretch()
        close_btn = QtWidgets.QPushButton("×")
        close_btn.setObjectName("toastCloseBtn")
        close_btn.setFixedSize(14, 14)
        close_btn.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        close_btn.setToolTip("Dismiss")
        close_btn.clicked.connect(self.close)
        hdr.addWidget(close_btn, alignment=QtCore.Qt.AlignmentFlag.AlignTop)
        lay.addLayout(hdr)

        m_lbl = QtWidgets.QLabel(message)
        m_lbl.setObjectName("toastMsg")
        m_lbl.setWordWrap(True)
        lay.addWidget(m_lbl)

        self.setFixedWidth(340)
        self.adjustSize()

        # Position in bottom-right of parent window (or screen)
        if parent is not None and parent.window() is not None:
            geo = parent.window().frameGeometry()
            self.move(geo.right() - self.width() - 20, geo.bottom() - self.height() - 24)
        else:
            scr = QtWidgets.QApplication.primaryScreen()
            if scr is not None:
                geo = scr.availableGeometry()
                self.move(geo.right() - self.width() - 24, geo.bottom() - self.height() - 24)

        QtCore.QTimer.singleShot(5000, self.close)


_TRAY_ICON: QtWidgets.QSystemTrayIcon | None = None
_ACTIVE_TOASTS: list[ToastPopup] = []


def cleanup_notifications():
    """Hide and destroy tray icon & active toast popups so QApplication can exit cleanly."""
    global _TRAY_ICON
    for toast in list(_ACTIVE_TOASTS):
        try:
            toast.close()
        except RuntimeError:
            pass
    _ACTIVE_TOASTS.clear()

    if _TRAY_ICON is not None:
        try:
            _TRAY_ICON.hide()
            _TRAY_ICON.deleteLater()
        except RuntimeError:
            pass
        _TRAY_ICON = None


def notify_task_finished(
    parent: QtWidgets.QWidget | None,
    title: str,
    message: str,
    elapsed_sec: float,
    dark: bool = True,
    threshold_sec: float = 1.0,
    force: bool = False,
):
    """Show an in-app toast popup + desktop notification whenever a process runs long."""
    if not force and elapsed_sec < threshold_sec:
        return

    full_msg = f"{message} (completed in {elapsed_sec:.2f}s)"
    toast = ToastPopup(title, full_msg, dark=dark, parent=parent)
    _ACTIVE_TOASTS.append(toast)
    toast.destroyed.connect(lambda _obj=None, t=toast: _ACTIVE_TOASTS.remove(t) if t in _ACTIVE_TOASTS else None)
    toast.show()
    if parent is not None:
        parent._active_toast = toast

    try:
        QtWidgets.QApplication.beep()
        if QtWidgets.QSystemTrayIcon.isSystemTrayAvailable():
            global _TRAY_ICON
            if _TRAY_ICON is None:
                app_inst = QtWidgets.QApplication.instance()
                _TRAY_ICON = QtWidgets.QSystemTrayIcon(QtGui.QIcon("paints/star.png"), parent=app_inst)
                _TRAY_ICON.show()
            _TRAY_ICON.showMessage(title, full_msg, QtWidgets.QSystemTrayIcon.MessageIcon.Information, 4500)
    except Exception:
        pass
