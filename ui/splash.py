"""Theme-matched PyQt6 Splash Screen with live SHA-256 project file checksum checker."""

from __future__ import annotations

import configparser
import os
from pathlib import Path
from PyQt6 import QtCore, QtGui, QtWidgets

from methods.integrity import MANIFEST_FILENAME, REQUIRED_DIRS, compute_sha256, load_manifest


class SplashScreen(QtWidgets.QWidget):
    """Frameless PyQt6 splash screen matching active Dark/Light theme & verifying SHA-256 checksums."""

    finished_ok = QtCore.pyqtSignal()
    aborted = QtCore.pyqtSignal()

    def __init__(self, root_dir: str | Path = ".", parent: QtWidgets.QWidget | None = None):
        super().__init__(parent)
        self.root = Path(root_dir).resolve()
        self.dark = self._read_dark_mode()

        self.setFixedSize(560, 290)
        self.setWindowFlag(QtCore.Qt.WindowType.FramelessWindowHint)
        self.setWindowFlag(QtCore.Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        if (self.root / "paints/star.png").exists():
            self.setWindowIcon(QtGui.QIcon(str(self.root / "paints/star.png")))

        self._missing_dirs: list[str] = []
        self._missing_files: list[str] = []
        self._modified_files: list[str] = []
        self._errors: list[str] = []

        self._stage = "dirs"
        self._items: list[tuple[str, str | None]] = []
        self._index = 0
        self._total = 1

        self._build_ui()
        self._center_on_screen()

        self._timer = QtCore.QTimer(self)
        self._timer.timeout.connect(self._step_verification)
        self._timer.start(15)

    def _read_dark_mode(self) -> bool:
        cfg = configparser.ConfigParser()
        cfg.read(str(self.root / "ui/conf.ini"))
        if "Config1" in cfg:
            return cfg["Config1"].get("darkmode", "True") == "True"
        return True

    def _center_on_screen(self):
        screen = QtWidgets.QApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            self.move(
                geo.center().x() - self.width() // 2,
                geo.center().y() - self.height() // 2,
            )

    def _build_ui(self):
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)

        self.card = QtWidgets.QFrame(self)
        self.card.setObjectName("splashCard")
        if self.dark:
            card_css = """
            QFrame#splashCard {
                background-color: qlineargradient(
                    spread:pad, x1:0, y1:0, x2:1, y2:1,
                    stop:0 #07080A, stop:1 #161B26
                );
                border: 2px solid #2A3548;
                border-radius: 16px;
            }
            QLabel#titleLbl { color: #FBB03B; font-size: 28px; font-weight: 700; }
            QLabel#statusLbl { color: #E6EDF3; font-size: 13px; font-weight: 600; }
            QLabel#detailLbl { color: #94A3B8; font-size: 11px; }
            QProgressBar {
                background-color: #161B22;
                color: #F8FAFC;
                border: 1px solid #2E3440;
                border-radius: 10px;
                height: 22px;
                text-align: center;
                font-size: 12px;
                font-weight: 600;
            }
            QProgressBar::chunk {
                border-radius: 9px;
                background-color: qlineargradient(
                    spread:pad, x1:0, y1:0.5, x2:1, y2:0.5,
                    stop:0 #ed6ea0, stop:1 #FBB03B
                );
            }
            """
        else:
            card_css = """
            QFrame#splashCard {
                background-color: qlineargradient(
                    spread:pad, x1:0, y1:0, x2:1, y2:1,
                    stop:0 #FFFFFF, stop:1 #F1F5F9
                );
                border: 2px solid #CBD5E1;
                border-radius: 16px;
            }
            QLabel#titleLbl { color: #D64B82; font-size: 28px; font-weight: 700; }
            QLabel#statusLbl { color: #0F172A; font-size: 13px; font-weight: 600; }
            QLabel#detailLbl { color: #475569; font-size: 11px; }
            QProgressBar {
                background-color: #E2E8F0;
                color: #0F172A;
                border: 1px solid #CBD5E1;
                border-radius: 10px;
                height: 22px;
                text-align: center;
                font-size: 12px;
                font-weight: 600;
            }
            QProgressBar::chunk {
                border-radius: 9px;
                background-color: qlineargradient(
                    spread:pad, x1:0, y1:0.5, x2:1, y2:0.5,
                    stop:0 #ed6ea0, stop:1 #FBB03B
                );
            }
            """
        self.card.setStyleSheet(card_css)

        lay = QtWidgets.QVBoxLayout(self.card)
        lay.setContentsMargins(24, 18, 24, 18)
        lay.setSpacing(8)

        # Hero banner logo using paints/star_Layer.png
        logo_path = self.root / "paints/star_Layer.png"
        if logo_path.exists():
            logo_lbl = QtWidgets.QLabel(self.card)
            logo_lbl.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            pix = QtGui.QPixmap(str(logo_path)).scaled(
                320, 118,
                QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                QtCore.Qt.TransformationMode.SmoothTransformation,
            )
            logo_lbl.setPixmap(pix)
            lay.addWidget(logo_lbl)
        else:
            self.labelTitle = QtWidgets.QLabel("Star-Light", self.card)
            self.labelTitle.setObjectName("titleLbl")
            self.labelTitle.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(self.labelTitle)

        subtitle = QtWidgets.QLabel("Astronomical Forecasting, Orbit Analysis & Live Satellite Tracking", self.card)
        subtitle.setObjectName("detailLbl")
        subtitle.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(subtitle)

        lay.addSpacing(6)

        self.labelDescription = QtWidgets.QLabel("Checking project directories...", self.card)
        self.labelDescription.setObjectName("statusLbl")
        self.labelDescription.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.labelDescription)

        self.labelLoading = QtWidgets.QLabel("Initializing SHA-256 integrity verifier...", self.card)
        self.labelLoading.setObjectName("detailLbl")
        self.labelLoading.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.labelLoading)

        self.progressBar = QtWidgets.QProgressBar(self.card)
        self.progressBar.setRange(0, 100)
        self.progressBar.setValue(0)
        self.progressBar.setFormat("%p%")
        lay.addWidget(self.progressBar)

        outer.addWidget(self.card)

    def _step_verification(self):
        if self._stage == "dirs":
            self.labelDescription.setText("Checking Project Directories...")
            manifest_file = self.root / MANIFEST_FILENAME
            if not manifest_file.exists():
                self._missing_files.append(MANIFEST_FILENAME)
                req_dirs = REQUIRED_DIRS
                self._items = []
            else:
                try:
                    manifest = load_manifest(self.root, manifest_file)
                    req_dirs = manifest.get("required_dirs", REQUIRED_DIRS)
                    mutable = [(rel, None) for rel in manifest.get("mutable_files", [])]
                    hashed = [(rel, digest) for rel, digest in manifest.get("files", {}).items()]
                    self._items = mutable + hashed
                except Exception as exc:
                    self._errors.append(f"Failed to read {MANIFEST_FILENAME}: {exc}")
                    req_dirs = REQUIRED_DIRS
                    self._items = []

            self._missing_dirs = [d for d in req_dirs if not (self.root / d).is_dir()]
            self._total = max(1, len(self._items))
            self._index = 0
            self.progressBar.setValue(10)
            self._stage = "hashes"
            self.labelDescription.setText(f"Verifying SHA-256 Checksums ({len(self._items)} files)...")
            return

        if self._stage == "hashes":
            batch_size = 10
            end = min(self._index + batch_size, len(self._items))
            while self._index < end:
                rel, expected_hash = self._items[self._index]
                self._index += 1
                self.labelLoading.setText(f"SHA-256: {rel}")
                fpath = self.root / rel
                if not fpath.is_file():
                    self._missing_files.append(rel)
                elif expected_hash is not None:
                    try:
                        if compute_sha256(fpath) != expected_hash:
                            self._modified_files.append(rel)
                    except OSError as exc:
                        self._errors.append(f"{rel}: {exc}")

            pct = 10 + int(85 * (self._index / self._total))
            self.progressBar.setValue(min(95, pct))

            if self._index >= len(self._items):
                self._stage = "done"
            return

        self._timer.stop()
        self.progressBar.setValue(100)
        has_issues = bool(self._missing_dirs or self._missing_files or self._modified_files or self._errors)

        if has_issues:
            self.labelDescription.setText("Integrity Check Warning")
            self.labelLoading.setText("Some project files are missing or modified.")
            details = []
            if self._missing_dirs:
                details.append("Missing directories:\n  - " + "\n  - ".join(self._missing_dirs[:10]))
            if self._missing_files:
                details.append("Missing files:\n  - " + "\n  - ".join(self._missing_files[:10]))
            if self._modified_files:
                details.append("Modified SHA-256 checksums:\n  - " + "\n  - ".join(self._modified_files[:10]))
            if self._errors:
                details.append("Errors:\n  - " + "\n  - ".join(self._errors[:5]))

            msg = QtWidgets.QMessageBox(self)
            msg.setIcon(QtWidgets.QMessageBox.Icon.Warning)
            msg.setWindowTitle("Star-Light Integrity Check")
            msg.setText("Project file integrity check detected differences.")
            msg.setInformativeText("\n\n".join(details))
            msg.setStandardButtons(
                QtWidgets.QMessageBox.StandardButton.Ignore
                | QtWidgets.QMessageBox.StandardButton.Abort
            )
            msg.setDefaultButton(QtWidgets.QMessageBox.StandardButton.Abort)
            choice = msg.exec()
            self.close()
            if choice == QtWidgets.QMessageBox.StandardButton.Ignore:
                self.finished_ok.emit()
            else:
                self.aborted.emit()
        else:
            self.labelDescription.setText("All Project Checksums Verified!")
            self.labelLoading.setText(f"Verified {len(self._items)} files (SHA-256 OK). Launching Star-Light...")
            QtCore.QTimer.singleShot(220, self._complete)

    def _complete(self):
        self.close()
        self.finished_ok.emit()


if __name__ == "__main__":
    import sys

    app = QtWidgets.QApplication(sys.argv)
    splash = SplashScreen(os.getcwd())
    splash.finished_ok.connect(app.quit)
    splash.aborted.connect(app.quit)
    splash.show()
    sys.exit(app.exec())
