from PyQt6 import QtCore, QtGui, QtWidgets
import sys
from version import __version__


def _image(imgdata, imgtype='png', size=350):
    image = QtGui.QImage.fromData(imgdata, imgtype)
    pr = QtGui.QWindow().devicePixelRatio()
    pixmap = QtGui.QPixmap.fromImage(image)
    pixmap.setDevicePixelRatio(pr)
    size *= pr
    pixmap = pixmap.scaled(int(size), int(size), QtCore.Qt.AspectRatioMode.KeepAspectRatio, QtCore.Qt.TransformationMode.SmoothTransformation)
    return pixmap


class Ui_Form(object):
    def setupUi(self, Form):
        Form.setWindowTitle("About Star-Light")
        Form.resize(600, 300)
        Form.setMinimumSize(QtCore.QSize(600, 300))
        Form.setMaximumSize(QtCore.QSize(600, 300))
        self.layoutWidget = QtWidgets.QWidget(Form)
        self.layoutWidget.setGeometry(QtCore.QRect(10, 30, 630, 250))
        self.gridLayout = QtWidgets.QGridLayout(self.layoutWidget)
        self.gridLayout.setContentsMargins(0, 0, 0, 0)
        with open("paints/star_Layer.png", "rb") as f:
            self.imgdata = f.read()
        self.islam_image = QtWidgets.QLabel(self.layoutWidget)
        self.islam_image.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.islam_image.setPixmap(_image(self.imgdata))

        self.gridLayout.addWidget(self.islam_image, 0, 0, 1, 2)
        with open("paints/html/back_.jpg", "rb") as f:
            self.imgdata2 = f.read()
        self.islam_image2 = QtWidgets.QLabel(self.layoutWidget)
        self.islam_image2.setPixmap(_image(self.imgdata2, imgtype="jpg"))
        self.islam_image2.setGeometry(0, 0, 100, 300)

        self.version = QtWidgets.QLabel("Version: ", self.layoutWidget)
        self.version.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight)
        self.gridLayout.addWidget(self.version, 1, 0, 1, 1)
        self._version = QtWidgets.QLabel(__version__, self.layoutWidget)
        self._version.setAlignment(QtCore.Qt.AlignmentFlag.AlignLeft)
        self.gridLayout.addWidget(self._version, 1, 1, 1, 1)
        self.intro = QtWidgets.QLabel("Star_Light: ", self.layoutWidget)
        self.intro.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight)
        self.gridLayout.addWidget(self.intro, 2, 0, 1, 1)
        self._intro = QtWidgets.QLabel("Astronomical Calculations and Forecasting", self.layoutWidget)
        self._intro.setAlignment(QtCore.Qt.AlignmentFlag.AlignLeft)
        self.gridLayout.addWidget(self._intro, 2, 1, 1, 1)
        self._qt = QtWidgets.QLabel("Qt: ", self.layoutWidget)
        self._qt.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight)
        self.gridLayout.addWidget(self._qt, 3, 0, 1, 1)
        self.__qt = QtWidgets.QLabel(f"PyQt6 {QtCore.PYQT_VERSION_STR} (Qt {QtCore.QT_VERSION_STR})", self.layoutWidget)
        self.__qt.setAlignment(QtCore.Qt.AlignmentFlag.AlignLeft)
        self.gridLayout.addWidget(self.__qt, 3, 1, 1, 1)
        self.author1 = QtWidgets.QLabel("Author: ", self.layoutWidget)
        self.author1.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight)
        self.gridLayout.addWidget(self.author1, 4, 0, 1, 1)
        self._author1 = QtWidgets.QLabel("Islam Reda Ahmed \nRahma Ashraf Khalil", self.layoutWidget)
        self._author1.setAlignment(QtCore.Qt.AlignmentFlag.AlignLeft)
        self.gridLayout.addWidget(self._author1, 4, 1, 1, 1)

        QtCore.QMetaObject.connectSlotsByName(Form)


if __name__ == "__main__":
    app = QtWidgets.QApplication(sys.argv)
    Form = QtWidgets.QWidget()
    uiclass = Ui_Form()
    uiclass.setupUi(Form)
    Form.show()
    sys.exit(app.exec())
