from PyQt6 import QtCore, QtGui, QtWidgets
import sys, webbrowser


def circle_image(imgdata, imgtype='svg', size=100):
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


class Ui_Form(object):
    def setupUi(self, Form):
        Form.resize(640, 480)
        Form.setMinimumSize(QtCore.QSize(640, 480))
        Form.setMaximumSize(QtCore.QSize(640, 480))
        self.layoutWidget = QtWidgets.QWidget(Form)
        self.layoutWidget.setGeometry(QtCore.QRect(10, 50, 621, 221))
        self.gridLayout = QtWidgets.QGridLayout(self.layoutWidget)
        self.gridLayout.setContentsMargins(0, 0, 0, 0)
        with open("paints/creators/pi.svg", "rb") as f:
            imgdata_1 = f.read()
        with open("paints/creators/pi-l.svg", "rb") as f:
            imgdata_2 = f.read()
        with open("paints/creators/telegram.svg", "rb") as f:
            telegram_1 = f.read()
        with open("paints/creators/reddit.svg", "rb") as f:
            facebook_1 = f.read()
        with open("paints/creators/github.svg", "rb") as f:
            github_1 = f.read()
        self.islam_image = QtWidgets.QLabel(self.layoutWidget)
        self.islam_image.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.islam_image.setPixmap(circle_image(imgdata_1))
        self.gridLayout.addWidget(self.islam_image, 0, 0, 1, 1)
        self.rahma_image = QtWidgets.QLabel(self.layoutWidget)
        self.rahma_image.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.rahma_image.setPixmap(circle_image(imgdata_2))
        self.gridLayout.addWidget(self.rahma_image, 0, 1, 1, 1)
        self.islam_name = QtWidgets.QLabel(self.layoutWidget)
        self.islam_name.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        self.islam_name.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.islam_name.setWordWrap(False)
        self.gridLayout.addWidget(self.islam_name, 1, 0, 1, 1)
        self.rahma_name = QtWidgets.QLabel(self.layoutWidget)
        self.rahma_name.setLayoutDirection(QtCore.Qt.LayoutDirection.LeftToRight)
        self.rahma_name.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.gridLayout.addWidget(self.rahma_name, 1, 1, 1, 1)
        self.layoutWidget1 = QtWidgets.QWidget(Form)
        self.layoutWidget1.setGeometry(QtCore.QRect(345, 280, 85, 68))
        self.gridLayout_2 = QtWidgets.QGridLayout(self.layoutWidget1)
        self.gridLayout_2.setContentsMargins(0, 0, 0, 0)
        self.label_6 = QtWidgets.QLabel(self.layoutWidget1)
        self.label_6.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignTrailing | QtCore.Qt.AlignmentFlag.AlignVCenter)
        self.gridLayout_2.addWidget(self.label_6, 0, 0, 1, 1)
        self.rahma_university = QtWidgets.QLabel(self.layoutWidget1)
        self.rahma_university.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignTrailing | QtCore.Qt.AlignmentFlag.AlignVCenter)
        self.gridLayout_2.addWidget(self.rahma_university, 1, 0, 1, 1)
        self.rahma_email = QtWidgets.QLabel(self.layoutWidget1)
        self.rahma_email.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignTrailing | QtCore.Qt.AlignmentFlag.AlignVCenter)
        self.gridLayout_2.addWidget(self.rahma_email, 2, 0, 1, 1)
        self.layoutWidget2 = QtWidgets.QWidget(Form)
        self.layoutWidget2.setGeometry(QtCore.QRect(445, 280, 200, 68))
        self.gridLayout_4 = QtWidgets.QGridLayout(self.layoutWidget2)
        self.gridLayout_4.setContentsMargins(0, 0, 0, 0)
        self.label_15 = QtWidgets.QLabel(self.layoutWidget2)
        self.gridLayout_4.addWidget(self.label_15, 0, 0, 1, 1)
        self.ainshams_university = QtWidgets.QLabel(self.layoutWidget2)
        self.gridLayout_4.addWidget(self.ainshams_university, 1, 0, 1, 1)
        self.rahma_e = QtWidgets.QLabel(self.layoutWidget2)
        self.gridLayout_4.addWidget(self.rahma_e, 2, 0, 1, 1)
        self.layoutWidget3 = QtWidgets.QWidget(Form)
        self.layoutWidget3.setGeometry(QtCore.QRect(20, 280, 85, 68))
        self.gridLayout_3 = QtWidgets.QGridLayout(self.layoutWidget3)
        self.gridLayout_3.setContentsMargins(0, 0, 0, 0)
        self.label_2 = QtWidgets.QLabel(self.layoutWidget3)
        self.label_2.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignTrailing | QtCore.Qt.AlignmentFlag.AlignVCenter)
        self.gridLayout_3.addWidget(self.label_2, 0, 0, 1, 1)
        self.islam_university = QtWidgets.QLabel(self.layoutWidget3)
        self.islam_university.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignTrailing | QtCore.Qt.AlignmentFlag.AlignVCenter)
        self.gridLayout_3.addWidget(self.islam_university, 1, 0, 1, 1)
        self.islam_email = QtWidgets.QLabel(self.layoutWidget3)
        self.islam_email.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignTrailing | QtCore.Qt.AlignmentFlag.AlignVCenter)
        self.gridLayout_3.addWidget(self.islam_email, 2, 0, 1, 1)
        self.layoutWidget4 = QtWidgets.QWidget(Form)
        self.layoutWidget4.setGeometry(QtCore.QRect(115, 280, 200, 68))
        self.gridLayout_5 = QtWidgets.QGridLayout(self.layoutWidget4)
        self.gridLayout_5.setContentsMargins(0, 0, 0, 0)
        self.label_12 = QtWidgets.QLabel(self.layoutWidget4)
        self.gridLayout_5.addWidget(self.label_12, 0, 0, 1, 1)
        self.azhar_university = QtWidgets.QLabel(self.layoutWidget4)
        self.gridLayout_5.addWidget(self.azhar_university, 1, 0, 1, 1)
        self.islam_e = QtWidgets.QLabel(self.layoutWidget4)
        self.gridLayout_5.addWidget(self.islam_e, 2, 0, 1, 1)

        self.widget = QtWidgets.QWidget(Form)
        self.widget.setGeometry(QtCore.QRect(245, 390, 150, 61))
        self.gridLayout_6 = QtWidgets.QGridLayout(self.widget)
        self.gridLayout_6.setContentsMargins(0, 0, 0, 0)
        self.telegram = QtWidgets.QLabel(self.widget)
        def gotelegram(self):
            webbrowser.open('http://google.com')
        self.telegram.mousePressEvent = gotelegram
        self.telegram.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor))
        self.telegram.setPixmap(circle_image(telegram_1, imgtype='svg', size=50))
        self.telegram.setOpenExternalLinks(True)
        self.telegram.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.gridLayout_6.addWidget(self.telegram, 0, 0, 1, 1)
        self.reddit = QtWidgets.QLabel(self.widget)
        def goreddit(self):
            webbrowser.open('http://google.com')
        self.reddit.mousePressEvent = goreddit
        self.reddit.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor))
        self.reddit.setPixmap(circle_image(facebook_1, imgtype='svg', size=50))
        self.reddit.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.reddit.setOpenExternalLinks(True)
        self.gridLayout_6.addWidget(self.reddit, 0, 1, 1, 1)
        self.gethub = QtWidgets.QLabel(self.widget)
        def gogethub(self):
            webbrowser.open('https://github.com/Islamtrabeih/Star_Light')
        self.gethub.mousePressEvent = gogethub
        self.gethub.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor))
        self.gethub.setPixmap(circle_image(github_1, imgtype='svg', size=50))
        self.gethub.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.gethub.setOpenExternalLinks(True)
        self.gridLayout_6.addWidget(self.gethub, 0, 2, 1, 1)

        self.retranslateUi(Form)
        QtCore.QMetaObject.connectSlotsByName(Form)


    def retranslateUi(self, Form):
        _translate = QtCore.QCoreApplication.translate
        Form.setWindowTitle(_translate("Form", "Creators"))
        self.islam_name.setText(_translate("Form", "Islam Trabeih"))
        self.rahma_name.setText(_translate("Form", "Rahma Ashraf"))
        self.label_6.setText(_translate("Form", "Specialization:"))
        self.rahma_university.setText(_translate("Form", "University:"))
        self.rahma_email.setText(_translate("Form", "Email:"))
        self.label_15.setText(_translate("Form", "Physicist"))
        self.ainshams_university.setText(_translate("Form", "Ain-Shams University, Egypt"))
        self.rahma_e.setText(_translate("Form", "Rahmaashraf64@gmail.com"))
        self.label_2.setText(_translate("Form", "Specialization:"))
        self.islam_university.setText(_translate("Form", "University:"))
        self.islam_email.setText(_translate("Form", "Email:"))
        self.label_12.setText(_translate("Form", "Astronomy Scientist"))
        self.azhar_university.setText(_translate("Form", "Al-Azhar University, Egypt"))
        self.islam_e.setText(_translate("Form", "Islamtrabeih@azhar.edu.eg"))


if __name__ == "__main__":
    app = QtWidgets.QApplication(sys.argv)
    Form = QtWidgets.QWidget()
    ui = Ui_Form()
    ui.setupUi(Form)
    Form.show()
    sys.exit(app.exec())
