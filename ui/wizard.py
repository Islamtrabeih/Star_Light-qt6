from PyQt6 import QtCore, QtGui, QtWidgets


def circle_image(imgdata, imgtype='png', size=100):
    image = QtGui.QImage.fromData(imgdata, imgtype)
    # convert image to 32-bit ARGB (adds an alpha
    # channel ie transparency factor):
    image.convertToFormat(QtGui.QImage.Format.Format_ARGB32)
    # Crop image to a square:
    imgsize = min(image.width(), image.height())
    rect = QtCore.QRect(
        int((image.width() - imgsize) / 2),
        int((image.height() - imgsize) / 2),
        imgsize,
        imgsize,)
    image = image.copy(rect)
    # Create the output image with the same dimensions
    # and an alpha channel and make it completely transparent:
    out_img = QtGui.QImage(imgsize, imgsize, QtGui.QImage.Format.Format_ARGB32)
    out_img.fill(QtCore.Qt.GlobalColor.transparent)
    # Create a texture brush and paint a circle
    brush = QtGui.QBrush(image)
    painter = QtGui.QPainter(out_img)
    painter.setBrush(brush)
    # Don't draw an outline
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.drawEllipse(0, 0, imgsize, imgsize)
    painter.end()
    pr = QtGui.QWindow().devicePixelRatio()
    pm = QtGui.QPixmap.fromImage(out_img)
    pm.setDevicePixelRatio(pr)
    size *= pr
    pm = pm.scaled(int(size), int(size), QtCore.Qt.AspectRatioMode.KeepAspectRatio, QtCore.Qt.TransformationMode.SmoothTransformation)
    return pm


class MagicWizard(QtWidgets.QWizard):
    def __init__(self, parent=None):
        super(MagicWizard, self).__init__(parent)
        self.addPage(Page1(self))
        self.addPage(Page2(self))
        self.setWindowTitle("Star_Light Project")
        self.resize(640, 480)


class Page1(QtWidgets.QWizardPage):
    def __init__(self, parent=None):
        super(Page1, self).__init__(parent)
        self.gridLayout_3 = QtWidgets.QGridLayout(self)
        self.gridLayout_3.setContentsMargins(0, 0, 0, 0)
        spacerItem = QtWidgets.QSpacerItem(20, 68, QtWidgets.QSizePolicy.Policy.Minimum, QtWidgets.QSizePolicy.Policy.Expanding)
        self.gridLayout_3.addItem(spacerItem, 0, 0, 1, 1)
        self.gridLayout_2 = QtWidgets.QGridLayout()
        self.label = QtWidgets.QLabel()
        with open("paints/tabs/Atmosphere.png", "rb") as f:
            imgdata_1 = f.read()
        with open("paints/tabs/Solar.png", "rb") as f:
            imgdata_2 = f.read()
        with open("paints/tabs/Orbit.png", "rb") as f:
            imgdata_3 = f.read()
        with open("paints/tabs/Image.png", "rb") as f:
            imgdata_4 = f.read()
        self.label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.label.setPixmap(circle_image(imgdata_1))
        self.gridLayout_2.addWidget(self.label, 0, 0, 1, 1)
        self.label_2 = QtWidgets.QLabel()
        self.label_2.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.label_2.setPixmap(circle_image(imgdata_2))
        self.gridLayout_2.addWidget(self.label_2, 0, 1, 1, 1)
        self.label_3 = QtWidgets.QLabel()
        self.label_3.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.label_3.setPixmap(circle_image(imgdata_3))
        self.gridLayout_2.addWidget(self.label_3, 0, 2, 1, 1)
        self.label_4 = QtWidgets.QLabel()
        self.label_4.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.label_4.setPixmap(circle_image(imgdata_4))
        self.gridLayout_2.addWidget(self.label_4, 0, 3, 1, 1)
        self.gridLayout_3.addLayout(self.gridLayout_2, 1, 0, 1, 2)
        self.gridLayout = QtWidgets.QGridLayout()
        self.pushButton = QtWidgets.QPushButton("Atmosphere")
        self.gridLayout.addWidget(self.pushButton, 0, 0, 1, 1)
        self.pushButton_2 = QtWidgets.QPushButton("Solar Activity")
        self.gridLayout.addWidget(self.pushButton_2, 0, 1, 1, 1)
        self.pushButton_3 = QtWidgets.QPushButton("Orbit")
        self.gridLayout.addWidget(self.pushButton_3, 0, 2, 1, 1)
        self.pushButton_4 = QtWidgets.QPushButton("Image Processing")
        self.gridLayout.addWidget(self.pushButton_4, 0, 3, 1, 1)
        self.gridLayout_3.addLayout(self.gridLayout, 3, 0, 1, 2)
        spacerItem2 = QtWidgets.QSpacerItem(20, 40, QtWidgets.QSizePolicy.Policy.Minimum, QtWidgets.QSizePolicy.Policy.Expanding)
        self.gridLayout_3.addItem(spacerItem2, 4, 0, 1, 1)


class Page2(QtWidgets.QWizardPage):
    def __init__(self, parent=None):
        super(Page2, self).__init__(parent)


if __name__ == '__main__':
    import sys
    app = QtWidgets.QApplication(sys.argv)
    wizard = MagicWizard()
    wizard.show()
    sys.exit(app.exec())
